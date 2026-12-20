# Scam Watch

A public, news-style site that tracks new scams reported by trusted sources (FTC, FBI IC3, CISA, CFPB and security researchers) and explains each one in plain English.

It runs itself. Every 3 hours a GitHub Action:

1. Reads the feeds listed in `scripts/sources.json`.
2. Skips anything it has already seen or that is older than 30 days.
3. Keeps items that are about scams, uses the source's own headline and excerpt, and sorts each into a category by keywords. (Optional: with AI summaries on, Claude decides what counts as a scam warning and writes a plain-English summary, red flags and what to do.)
4. Saves the posts to `data/posts.json`.
5. Runs `scripts/build_site.py`, which turns the data into plain HTML pages in `_site/` and republishes them on GitHub Pages.

## How the site is put together

Search engines and link previews read plain HTML, so every page is written out ahead of time (no JavaScript needed to read it):

| Page | What it is for |
|---|---|
| `/` | Latest 20 alerts, search, category filters, "Browse scams by type" |
| `/alerts/<title>-<id>.html` | One page per alert, with red flags, what to do, related alerts, and its own share link |
| `/scams/<type>.html` | A guide page per scam type (red flags, how to protect yourself) plus every alert of that type |
| `/alerts/` | Archive of every alert by month |
| `stories.html`, `help.html`, `404.html` | Community stories, help after a scam, not-found page |
| `sitemap.xml`, `robots.txt`, `feed.xml` | For search engines and RSS readers; feed items link to the alert pages |

Each page has a canonical link, Open Graph and Twitter card tags (with `assets/og-image.png`), and schema.org data (NewsArticle and breadcrumbs).

Where things live, so a change is made in one place:

| To change | Edit |
|---|---|
| Header, navigation, footer, `<head>` tags | `templates/layout.html` |
| Home, stories, help and 404 page text | `templates/pages/*.html` (the `<!-- {...} -->` block at the top sets the title and description) |
| Alert, scam-type and archive pages | `templates/alert.html`, `templates/category.html`, `templates/archive.html` |
| The alert card used everywhere | `templates/partials/card.html` and `partials/actions.html` |
| Scam types, their keywords and guide text | `content/categories.json` (the updater, site and pages all read it) |
| Site name, address, search-console and analytics codes | `content/site.json` |
| Feature switches (comments, stories form, email digest) | `assets/config.js` |
| Styles | `assets/style.css` |
| Card buttons (got this too, share, comments) | `assets/actions.js`; home-page search and filters are `assets/app.js` |

Old links of the form `/#post=<id>` still work: they forward to the alert's own page.

## One-time setup

1. **Settings → Pages → Source: GitHub Actions.**
2. **Actions → "Update alerts and publish site" → Run workflow** to fill the site for the first time.

To turn on AI summaries later, add a repository secret (Settings → Secrets and variables → Actions) named `ANTHROPIC_API_KEY` with a key from the Claude Console. Nothing else changes.

Optional repository variables (same settings page, Variables tab):

| Variable | What it does | Default |
|---|---|---|
| `CLAUDE_MODEL` | Model used to write posts | `claude-opus-5-5` |
| `SITE_URL` | Public address used in links, the sitemap and the RSS feed | `https://<owner>.github.io/<repo>` |

## Getting found (one-time, free)

1. **Google Search Console**: add the site, choose the "HTML tag" check, and paste the `content="..."` value into `google_site_verification` in `content/site.json`. Then submit `sitemap.xml` under Sitemaps.
2. **Bing Webmaster Tools**: same idea with `bing_site_verification` (it can also import from Google).
3. **Visitor counts**: make a free [GoatCounter](https://www.goatcounter.com) site and put its code (the `xxx` in `xxx.goatcounter.com`) in `goatcounter`. No cookies, so no cookie banner is needed.
4. **Your own domain** (optional, helps a lot with search): buy a domain, put it in `custom_domain`, and point its DNS at GitHub Pages. The build writes the `CNAME` file for you. `robots.txt` only counts at the root of a domain, so it starts working once the site has its own domain.

## When something breaks

- A source that is down or changes its feed is skipped, and the rest still run. `data/status.json` shows which sources worked on the last run.
- If every source fails, or (with AI summaries on) every post fails to write, the run fails and GitHub emails you.
- To add or remove a source, edit `scripts/sources.json`.

## Running it locally

```bash
pip install -r requirements.txt
ANTHROPIC_API_KEY=... python scripts/update.py   # optional: fetch new alerts
python scripts/build_site.py                     # standard library only
python -m http.server -d _site                   # then open http://localhost:8000
```

## Community features

Settings for these live in `assets/config.js`. Anything left empty is hidden on the site.

- **"I got this too"**: counts are kept by the free [Abacus](https://abacus.jasoncameron.dev) counter service. Works out of the box.
- **"Protect your family" sharing**: uses the phone's share sheet, or text, email, WhatsApp, Facebook and copy-link buttons. Each alert has its own page and link (`alerts/<title>-<id>.html`).
- **Help page** (`help.html`): what to do after a scam, where to report it, and support lines.
- **Comments**: [giscus](https://giscus.app) stores comments as GitHub Discussions in this repo. Turn on Discussions, install the giscus app, make an "Alerts" category, and paste its `categoryId` into `config.js`.
- **Community stories** (`stories.html`): visitors fill in a Google Form. Stories show up only after you approve them:
  1. Make a Google Form with a "Story" question (plus optional "Title", "Name to show", "Type of scam").
  2. In the responses sheet, add a column called `Approved`.
  3. Add a second tab called `Published` with `=FILTER(Form_Responses_1!A:E, Form_Responses_1!F:F="yes")` (adjust the columns so contact details are left out), and copy the header row above it.
  4. File → Share → Publish to web → choose the `Published` tab and CSV. Save that link as the repository variable `STORIES_CSV_URL`.
  5. Put the form's share link in `storyFormUrl` in `config.js`. Type `yes` in the Approved column to publish a story within 3 hours. Approved stories are written into `stories.html` as plain HTML, so search engines can read them.
- **Weekly email digest**: a signup box on the home page sends subscribers to [Buttondown](https://buttondown.com) (free up to 100 subscribers). Put your Buttondown username in `buttondownUser`, and add your Buttondown API key as the secret `BUTTONDOWN_API_KEY`. Every Monday morning `.github/workflows/weekly-digest.yml` emails that week's alerts. Weeks with no new alerts are skipped.
