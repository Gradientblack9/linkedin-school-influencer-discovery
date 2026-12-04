# EDXSO School Influencer Discovery

Search for a phrase in a dataset of LinkedIn posts, review the five newest matches, and rank their commenters by relevance to school-network outreach. Every ranked result includes the posts that contributed to it, and both exports preserve those links.

## Run locally

From this folder in PowerShell, using Python 3.10 or newer:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open [the local dashboard](http://127.0.0.1:8000). If the port is in use, pass `--port 8001` and open the address printed in the terminal. After NumPy is installed, the app runs offline without credentials.

The dashboard opens with a search for `K12 B2B Sales`. It selects **5 of 6** matching test posts, reviews **17** comment records, and ranks **10** unique commenters. The test data contains anonymous fixtures with reserved `example.test` URLs. Another phrase to try is `teacher development`.

## Import an authorized dataset

Choose **Import JSON** to load a file of up to 5 MB. The structure is the same as [data/demo.json](data/demo.json). Provide post metadata and comments from a source you are authorized to use. The source label appears in the results and exports.

| Record | Fields |
| --- | --- |
| Dataset | `mode` is `authorized` for a real import or `test` for fixtures. Supply a short `source` description and a `posts` array. |
| Post | Supply `url`, `author`, `date` in `YYYY-MM-DD` format, full `text`, and a `comments` array. Optionally provide `comment_count` as the total count reported by the source. |
| Comment | Supply `profile_url` and `name`. Include `role`, `organization`, `location`, and comment `text` when available. |

Authorized imports use HTTPS LinkedIn post URLs and `/in/` profile URLs. Test imports use HTTPS `example.test/posts/…` and `example.test/people/…` URLs. Use one post record per URL, with one array entry per imported comment, including replies where available. If a source shows more comments than the import contains, the dashboard flags the gap. If the count is unavailable, the dashboard displays that uncertainty.

Use **Export JSON** for ranked profiles and nested engagements. Use **Export CSV** for a flat file with a row per post and commenter pair, including an empty commenter row for posts without comments.

## Demo walkthrough · about 6 minutes

1. **0:00–0:45** — Open the app, identify the test dataset, and run `K12 B2B Sales`.
2. **0:45–1:45** — Show the newest five posts, author, date, snippet, and imported comment counts. Explain why the older sixth match was omitted.
3. **1:45–3:30** — Open Test commenter A. Follow its links to three source posts and show that the person appears once in the ranking. Compare a school leadership result with a generic sales result.
4. **3:30–4:30** — Explain the local semantic model. Open a result to show its evidence and point out a profile with incomplete metadata.
5. **4:30–5:30** — Download both formats and show the post and profile URLs for a repeat commenter.
6. **5:30–6:00** — Show the import control and explain that live LinkedIn discovery would use an authorized provider. Run `teacher development` to show that phrase input is configurable.

See the [technical note](TECHNICAL_NOTE.md) for architecture, ranking, and the path to live data.
