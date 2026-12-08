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

## Community features

Settings for these live in `assets/config.js`. Anything left empty is hidden on the site.

- **"I got this too"**: counts are kept by the free [Abacus](https://abacus.jasoncameron.dev) counter service. Works out of the box.
- **"Protect your family" sharing**: uses the phone's share sheet, or text, email, WhatsApp, Facebook and copy-link buttons. Each alert has its own link (`#post=<id>`).
- **Help page** (`help.html`): what to do after a scam, where to report it, and support lines.
- **Comments**: [giscus](https://giscus.app) stores comments as GitHub Discussions in this repo. Turn on Discussions, install the giscus app, make an "Alerts" category, and paste its `categoryId` into `config.js`.
- **Community stories** (`stories.html`): visitors fill in a Google Form. Stories show up only after you approve them:
  1. Make a Google Form with a "Story" question (plus optional "Title", "Name to show", "Type of scam").
  2. In the responses sheet, add a column called `Approved`.
  3. Add a second tab called `Published` with `=FILTER(Form_Responses_1!A:E, Form_Responses_1!F:F="yes")` (adjust the columns so contact details are left out), and copy the header row above it.
  4. File → Share → Publish to web → choose the `Published` tab and CSV. Save that link as the repository variable `STORIES_CSV_URL`.
  5. Put the form's share link in `storyFormUrl` in `config.js`. Type `yes` in the Approved column to publish a story within 3 hours.
- **Weekly email digest**: a signup box on the home page sends subscribers to [Buttondown](https://buttondown.com) (free up to 100 subscribers). Put your Buttondown username in `buttondownUser`, and add your Buttondown API key as the secret `BUTTONDOWN_API_KEY`. Every Monday morning `.github/workflows/weekly-digest.yml` emails that week's alerts. Weeks with no new alerts are skipped.
