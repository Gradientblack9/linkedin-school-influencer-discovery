"""Check the demo contract and traceability for authorized imports and CSV."""

import csv
from io import StringIO
import json
from pathlib import Path
import unittest

from discovery import DataError, csv_export, discover, validate_dataset
from ranking import SemanticRanker


DATA = Path(__file__).resolve().parent / "data"


class DiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ranker = SemanticRanker(DATA / "rubric.json")
        cls.demo = validate_dataset(json.loads((DATA / "demo.json").read_text(encoding="utf-8")))

    def test_demo_preserves_all_engagements_for_five_newest_posts(self):
        result = discover(self.demo, "  k12  b2b sales  ", self.ranker)
        self.assertEqual(result["mode"], "test")
        self.assertEqual(result["match_count"], 6)
        self.assertEqual(len(result["posts"]), 5)
        dates = [post["date"] for post in result["posts"]]
        self.assertEqual(dates, sorted(dates, reverse=True))
        self.assertEqual(sum(post["imported_comment_count"] for post in result["posts"]), 17)
        people = {person["name"]: person for person in result["people"]}
        self.assertEqual(len(people), 10)
        self.assertEqual(len(people["Test commenter A"]["engagements"]), 3)
        self.assertEqual(people["Test commenter A"]["indicators"], ["Multi-school or network experience"])
        self.assertGreater(
            people["Test commenter B"]["relevance_score"], people["Test commenter F"]["relevance_score"]
        )

        rows = list(csv.DictReader(StringIO(csv_export(result))))
        self.assertEqual(len(rows), 17)
        self.assertEqual(
            {(row["post_url"], row["profile_url"]) for row in rows},
            {
                (engagement["post_url"], person["profile_url"])
                for person in result["people"] for engagement in person["engagements"]
            },
        )

    def test_authorized_import_deduplicates_urls_and_preserves_coverage(self):
        p1 = "https://www.linkedin.com/posts/fixture-one"
        p2 = "https://www.linkedin.com/posts/fixture-two"
        profile = "https://www.linkedin.com/in/example"
        records = [
            {
                "url": p1, "author": "Example", "date": "2026-11-25", "text": "School topic",
                "comment_count": 4,
                "comments": [
                    {"profile_url": profile + "/?tracking=test", "name": "Test identity", "text": "=test"},
                    {"profile_url": profile, "name": "Test identity", "text": "Another comment"},
                ],
            },
            {
                "url": p2, "author": "Example", "date": "2026-11-27", "text": "School topic",
                "comments": [
                    {"profile_url": "https://in.linkedin.com/in/Example", "name": "Test identity", "role": "Headteacher"},
                ],
            },
        ]
        dataset = validate_dataset({"mode": "authorized", "source": "Unit test only", "posts": records})
        result = discover(dataset, "school topic", self.ranker)
        self.assertEqual(len(result["people"]), 1)
        self.assertEqual(result["people"][0]["role"], "Headteacher")
        self.assertEqual(result["posts"][1]["source_comment_count"], 4)
        self.assertEqual(result["posts"][1]["imported_comment_count"], 2)
        self.assertIsNone(result["posts"][0]["source_comment_count"])
        rows = list(csv.DictReader(StringIO(csv_export(result))))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["comments"], "'=test\nAnother comment")

    def test_returns_an_empty_result_and_rejects_a_blank_query(self):
        result = discover(self.demo, "a phrase with no matches", self.ranker)
        self.assertEqual(result["posts"], [])
        self.assertEqual(result["people"], [])
        with self.assertRaises(DataError):
            discover(self.demo, " ", self.ranker)


if __name__ == "__main__":
    unittest.main()
