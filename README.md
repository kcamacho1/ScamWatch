# Scam Watch

A public, news-style site that tracks new scams reported by trusted sources (FTC, FBI IC3, CISA, CFPB and security researchers) and explains each one in plain English.

It runs itself. Every 3 hours a GitHub Action:

1. Reads the feeds listed in `scripts/sources.json`.
2. Skips anything it has already seen or that is older than 30 days.
3. Keeps items that are about scams, uses the source's own headline and excerpt, and sorts each into a category by keywords. (Optional: with AI summaries on, Claude decides what counts as a scam warning and writes a plain-English summary, red flags and what to do.)
4. Saves the posts to `data/posts.json`, updates `feed.xml`, and republishes the site on GitHub Pages.

The site itself (`index.html`, `assets/`) is plain HTML, CSS and JavaScript with no build step. It has search, category filters and newest/oldest sorting, and search and filters are kept in the URL so links can be shared.

## One-time setup

1. **Settings → Pages → Source: GitHub Actions.**
2. **Actions → "Update alerts and publish site" → Run workflow** to fill the site for the first time.

To turn on AI summaries later, add a repository secret (Settings → Secrets and variables → Actions) named `ANTHROPIC_API_KEY` with a key from the Claude Console. Nothing else changes.

Optional repository variables (same settings page, Variables tab):

| Variable | What it does | Default |
|---|---|---|
| `CLAUDE_MODEL` | Model used to write posts | `claude-opus-5-5` |
| `SITE_URL` | Public address used in the RSS feed | `https://<owner>.github.io/<repo>` |

## When something breaks

- A source that is down or changes its feed is skipped, and the rest still run. `data/status.json` shows which sources worked on the last run.
- If every source fails, or (with AI summaries on) every post fails to write, the run fails and GitHub emails you.
- To add or remove a source, edit `scripts/sources.json`.

## Running it locally

```bash
pip install -r requirements.txt
ANTHROPIC_API_KEY=... python scripts/update.py
python -m http.server   # then open http://localhost:8000
```
