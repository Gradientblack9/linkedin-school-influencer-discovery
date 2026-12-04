"""Validate an imported dataset, discover posts, and export ranked commenters."""

import csv
from datetime import date
from io import StringIO
import re
import unicodedata
from urllib.parse import urlsplit

from ranking import SemanticRanker


class DataError(ValueError):
    """An invalid query or import that the user can correct."""


def field(record, key, path, *, required=False, limit=4000):
    value = record.get(key, "")
    if not isinstance(value, str) or len(value) > limit:
        raise DataError(f"{path}.{key} must be text up to {limit} characters.")
    value = value.strip()
    if required and not value:
        raise DataError(f"{path}.{key} is required.")
    return value


def canonical_url(value, kind, is_test, path):
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        if url.scheme != "https" or url.username or url.password or url.port or re.search(r"\s", value):
            raise ValueError
    except ValueError:
        raise DataError(f"{path} must be an HTTPS {kind} URL.") from None
    clean_path = url.path.rstrip("/")
    if is_test:
        valid_hosts = {"example.test", "www.example.test"}
        pattern = r"/people/[a-z0-9-]+" if kind == "profile" else r"/posts/[a-z0-9-]+"
        valid = host in valid_hosts and re.fullmatch(pattern, clean_path)
        host = "example.test"
    else:
        valid_host = host == "linkedin.com" or bool(re.fullmatch(r"[a-z]{2,3}\.linkedin\.com", host))
        pattern = r"/in/[\w%.-]+" if kind == "profile" else r"/(?:posts/[^/]+|feed/update/[^/]+|pulse/[^/]+)"
        valid = valid_host and re.fullmatch(pattern, clean_path)
        host = "www.linkedin.com"
    if not valid:
        expected = "an example.test fixture URL" if is_test else f"a LinkedIn {kind} URL"
        raise DataError(f"{path} must be {expected}.")
    return f"https://{host}{clean_path}"


def records(value, path):
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise DataError(f"{path} must be a list of objects.")
    return value


def validate_dataset(raw):
    if not isinstance(raw, dict) or raw.get("mode") not in ("test", "authorized"):
        raise DataError('Dataset mode must be "test" or "authorized".')
    is_test = raw["mode"] == "test"
    source = field(raw, "source", "dataset", required=True, limit=300)
    posts = []
    seen = set()
    for index, post in enumerate(records(raw.get("posts"), "posts"), start=1):
        path = f"Post {index}"
        post_url = canonical_url(field(post, "url", path), "post", is_test, f"{path}.url")
        if post_url in seen:
            raise DataError(f"{path} repeats a post URL. Combine its comments into one post record.")
        seen.add(post_url)
        published = field(post, "date", path)
        try:
            if date.fromisoformat(published).isoformat() != published:
                raise ValueError
        except ValueError:
            raise DataError(f"{path}.date must use YYYY-MM-DD.") from None
        comments = []
        for number, comment in enumerate(records(post.get("comments"), f"{path}.comments"), start=1):
            origin = f"{path}, comment {number}"
            profile_url = canonical_url(
                field(comment, "profile_url", origin), "profile", is_test, f"{origin}.profile_url"
            )
            comments.append({
                "profile_url": profile_url,
                "name": field(comment, "name", origin, required=True, limit=160),
                "role": field(comment, "role", origin, limit=250),
                "organization": field(comment, "organization", origin, limit=160),
                "location": field(comment, "location", origin, limit=160),
                "text": field(comment, "text", origin),
            })
        declared = post.get("comment_count")
        if declared is not None and (type(declared) is not int or declared < len(comments)):
            raise DataError(f"{path}.comment_count must be an integer at least as large as its imported count.")
        posts.append({
            "url": post_url,
            "author": field(post, "author", path, required=True, limit=160),
            "date": published,
            "text": field(post, "text", path, required=True, limit=25000),
            "comment_count": declared,
            "comments": comments,
        })
    return {"mode": raw["mode"], "source": source, "posts": posts}


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def discover(dataset, phrase, ranker: SemanticRanker):
    if not isinstance(phrase, str) or not phrase.strip() or len(phrase) > 200:
        raise DataError("Enter a search phrase between 1 and 200 characters.")
    phrase = phrase.strip()
    match = re.compile(r"(?<!\w)" + re.escape(normalize(phrase)) + r"(?!\w)")
    candidates = [post for post in dataset["posts"] if match.search(normalize(post["text"]))]
    candidates.sort(key=lambda post: (post["date"], post["url"]), reverse=True)

    posts, people = [], {}
    for post in candidates[:5]:
        url = post["url"]
        comment_count = len(post["comments"])
        posts.append({
            "url": url,
            "author": post["author"],
            "date": post["date"],
            "snippet": post["text"][:240] + ("…" if len(post["text"]) > 240 else ""),
            "imported_comment_count": comment_count,
            "source_comment_count": post["comment_count"],
        })
        for comment in post["comments"]:
            profile_key = comment["profile_url"].casefold()
            person = people.setdefault(profile_key, {
                "profile_url": comment["profile_url"],
                "name": comment["name"],
                "role": "",
                "organization": "",
                "location": "",
                "engagements": {},
            })
            for key in ("role", "organization", "location"):
                if not person[key]:
                    person[key] = comment[key]
            excerpts = person["engagements"].setdefault(url, [])
            if comment["text"] and comment["text"] not in excerpts:
                excerpts.append(comment["text"])

    ranked = []
    for person in people.values():
        engagements = person["engagements"]
        analysis = ranker.analyze(person, engagements)
        ranked.append({
            **person,
            **analysis,
            "engagements": [
                {"post_url": url, "comments": excerpts} for url, excerpts in engagements.items()
            ],
        })
    ranked.sort(key=lambda person: (-person["relevance_score"], person["name"].casefold(), person["profile_url"]))
    for index, person in enumerate(ranked, start=1):
        person["rank"] = index
    return {
        "phrase": phrase,
        "mode": dataset["mode"],
        "source": dataset["source"],
        "match_count": len(candidates),
        "posts": posts,
        "people": ranked,
        "ranking_method": ranker.method,
    }


def csv_export(result):
    columns = [
        "phrase", "mode", "source", "post_url", "post_author", "post_date", "post_snippet",
        "imported_comment_count", "source_comment_count", "rank", "name", "profile_url",
        "role", "organization", "location", "relevance_score", "indicators", "explanation",
        "evidence", "evidence_post_url", "comments",
    ]

    def safe_cell(value):
        if isinstance(value, str) and (
            value[:1] in ("\t", "\r", "\n") or value.lstrip().startswith(("=", "+", "-", "@"))
        ):
            return "'" + value
        return value

    people_by_post = {post["url"]: [] for post in result["posts"]}
    for person in result["people"]:
        for engagement in person["engagements"]:
            people_by_post[engagement["post_url"]].append((person, engagement))

    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()
    for post in result["posts"]:
        base = {
            **{key: result[key] for key in ("phrase", "mode", "source")},
            "post_url": post["url"],
            "post_author": post["author"],
            "post_date": post["date"],
            "post_snippet": post["snippet"],
            **{key: post[key] for key in ("imported_comment_count", "source_comment_count")},
        }
        rows = people_by_post[post["url"]]
        if not rows:
            writer.writerow({key: safe_cell(value) for key, value in base.items()})
        for person, engagement in rows:
            row = {
                **base,
                **{key: person[key] for key in (
                    "rank", "name", "profile_url", "role", "organization", "location",
                    "relevance_score", "explanation", "evidence", "evidence_post_url",
                )},
                "indicators": " | ".join(person["indicators"]),
                "comments": "\n".join(engagement["comments"]),
            }
            writer.writerow({key: safe_cell(value) for key, value in row.items()})
    return output.getvalue()
