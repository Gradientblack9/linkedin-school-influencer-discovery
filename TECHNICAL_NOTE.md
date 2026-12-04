# Technical note

## Architecture and retrieval

The browser submits the phrase and optional JSON dataset to `POST /api/discover` on a loopback Python server. The server validates the records, compares the normalized phrase with full post text, sorts matches by publication date, and selects the five newest available matches. Phrase matching normalizes case, Unicode, and whitespace. The dashboard and exports expose the total number of matches in the dataset through the result summary and JSON.

The pipeline groups comments by normalized profile URL, removes tracking parameters, and preserves each post URL and its available comment excerpts. For repeated profiles it prefers the newest available value for each professional field. A missing field stays empty. Where a source total is supplied, the dashboard compares that count with the imported count. Coverage reflects the contents of the import and the counts supplied by its source.

The built-in data demonstrates the full workflow with labeled fixtures. A real run requires an authorized import containing both the post and commenter records. A production retrieval adapter would use an approved integration or licensed provider with explicit access to phrase search, post metadata, profile identifiers, and paginated comment data. The adapter can return the same dataset structure, along with source counts and provenance.

## Semantic ranking

`data/rubric.json` contains short training examples for five relevant professional categories and one general-context category. The ranker fits log-scaled TF–IDF features to the training corpus and applies truncated singular value decomposition (SVD) to create a 16-dimensional latent semantic space. This lets related words contribute through learned patterns of co-occurrence.

For each profile, the model embeds the role and organization together, then embeds each available comment separately. It compares each embedding with the rubric examples by cosine similarity. For each target category it subtracts 62% of the strongest positive similarity to a general-context example, clips the result to 0–1, then weights the result by 1.0 for professional context or 0.72 for a comment. It selects the strongest evidence, scales that score to 0–100, and exposes the best category as an inferred indicator when the weighted score reaches 35. The results show the evidence text and its source post when applicable. Score ties sort by name and URL.

## Limitations and data handling

The scores are heuristic similarity scores. The small English training corpus can miss unfamiliar job titles and overestimate comments that mention school concepts. A comment can indicate topic familiarity even when the person’s role is unknown. Roles, organizations, and locations come from the dataset, and the model’s indicator is a separate inference. A live rollout should evaluate the ranking with independently labeled profiles before using it for outreach.

The server binds to localhost. Uploaded records are processed in memory and stay in the browser session until reset, reload, or close. Exports are explicitly downloaded by the user. Keep real imports and exports outside version control, retain only the fields needed for outreach, and decide retention and consent requirements for the chosen data source before deployment.

## Setup

Install the NumPy dependency and run `python app.py` as described in the [README](README.md). The ranking model fits locally at startup and uses the bundled corpus.
