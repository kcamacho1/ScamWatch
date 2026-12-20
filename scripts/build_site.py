"""Build the public site into _site/ from templates/, content/ and data/.

Every alert gets its own page, every scam type gets a guide page, and the home
page, archive, sitemap, robots.txt and RSS feed are written as plain HTML/XML
that search engines can read without running JavaScript.

Standard library only. Run it after scripts/update.py, or by hand:
    python scripts/build_site.py && python -m http.server -d _site
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sitelib  # noqa: E402

ROOT = sitelib.ROOT
TEMPLATES = ROOT / "templates"
OUT = ROOT / "_site"
HOME_CARDS = 20
RELATED = 5
RSS_ITEMS = 50

NAV = [("index", "./", "Latest alerts"), ("stories", "stories.html", "Community stories"), ("help", "help.html", "Got scammed? Get help")]


# ---------- tiny template engine ----------

def e(value) -> str:
    return html.escape(str(value or ""), quote=True)


def render(template: str, ctx: dict) -> str:
    """Replace {{ name }} with ctx[name]. Values must already be escaped.
    {{ root }} is left in place when not given; write_page fills it per page."""

    def sub(m):
        key = m.group(1)
        if key == "root" and key not in ctx:
            return m.group(0)
        if key not in ctx:
            raise KeyError(f"template needs '{key}' but it was not provided")
        return str(ctx[key])

    return re.sub(r"{{\s*(\w+)\s*}}", sub, template)


def load_template(name: str) -> tuple[dict, str]:
    """Read a template. An optional leading <!-- {json} --> block holds page settings."""
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    m = re.match(r"\s*<!--\s*(\{.*?\})\s*-->\n?", text, re.S)
    if not m:
        return {}, text
    return json.loads(m.group(1)), text[m.end():]


def json_script(data) -> str:
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


# ---------- helpers ----------

def fmt_date(iso: str) -> str:
    d = datetime.fromisoformat(iso)
    return f"{d:%b} {d.day}, {d.year}"


def clip(text: str, n: int = 158) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= n:
        return text
    cut = text[: n - 1].rsplit(" ", 1)[0]
    return cut if cut.endswith((".", "!", "?")) else cut.rstrip(",;:") + "…"


def cat_path(name: str) -> str:
    return f"scams/{sitelib.category_slug(name)}.html"


def ul(items) -> str:
    return "\n".join(f"          <li>{e(i)}</li>" for i in items)


class Site:
    def __init__(self) -> None:
        self.cfg = sitelib.site_config()
        self.url = sitelib.site_url()
        self.base_path = (urlparse(self.url).path.rstrip("/") + "/") if self.url else "/"
        self.layout = load_template("layout.html")[1]
        self.card_t = load_template("partials/card.html")[1]
        self.actions_t = load_template("partials/actions.html")[1]
        self.digest_t = load_template("partials/digest.html")[1]
        self.categories = sitelib.categories()
        self.cat_by_name = {c["name"]: c for c in self.categories}
        self.posts = sitelib.load_json(sitelib.DATA / "posts.json", [])
        self.stories = sitelib.load_json(sitelib.DATA / "stories.json", [])
        self.status = sitelib.load_json(sitelib.DATA / "status.json", {}) or {}
        for p in self.posts:
            p["path"] = sitelib.alert_path(p)
        self.counts = Counter(p["category"] for p in self.posts)
        self.pages: list[tuple[str, str]] = []  # (path, lastmod) for the sitemap

    # ----- shared pieces -----

    def abs_url(self, path: str) -> str:
        path = "" if path in ("", "index.html") else path.removesuffix("index.html")
        return f"{self.url}/{path}" if self.url else ""

    def head(self, path: str, title: str, description: str, og_type: str, jsonld: list, noindex: bool) -> str:
        lines = []
        url = self.abs_url(path)
        if noindex:
            lines.append('<meta name="robots" content="noindex">')
        if url:
            lines.append(f'<link rel="canonical" href="{e(url)}">')
            lines.append(f'<meta property="og:url" content="{e(url)}">')
        lines += [
            f'<meta property="og:site_name" content="{e(self.cfg.get("name", "Scam Watch"))}">',
            f'<meta property="og:type" content="{og_type}">',
            f'<meta property="og:title" content="{e(title)}">',
            f'<meta property="og:description" content="{e(description)}">',
            '<meta name="twitter:card" content="summary_large_image">',
        ]
        if self.url:
            img = f"{self.url}/assets/og-image.png"
            lines += [f'<meta property="og:image" content="{e(img)}">', '<meta property="og:image:width" content="1200">',
                      '<meta property="og:image:height" content="630">', f'<meta name="twitter:image" content="{e(img)}">']
        for key, name in (("google_site_verification", "google-site-verification"), ("bing_site_verification", "msvalidate.01")):
            if self.cfg.get(key):
                lines.append(f'<meta name="{name}" content="{e(self.cfg[key])}">')
        for block in jsonld:
            lines.append(f'<script type="application/ld+json">{json_script(block)}</script>')
        return "\n".join("  " + l for l in lines)

    def nav(self, current: str, root: str) -> str:
        out = []
        for key, href, label in NAV:
            cur = ' aria-current="page"' if key == current else ""
            out.append(f'        <a href="{root}{href}"{cur}>{label}</a>')
        return "\n".join(out)

    def footer_categories(self, root: str) -> str:
        return "\n".join(f'          <li><a href="{root}{cat_path(c["name"])}">{e(c["name"])}</a></li>' for c in self.categories)

    def updated(self) -> str:
        run = self.status.get("last_run")
        if not run:
            return ""
        d = datetime.fromisoformat(run)
        return f'<p class="updated">Last checked <time datetime="{e(run)}">{fmt_date(run)}</time> at {d:%H:%M} UTC</p>'

    def analytics(self) -> str:
        code = self.cfg.get("goatcounter")
        if not code:
            return ""
        return f'  <script data-goatcounter="https://{e(code)}.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>'

    def digest(self, form_id: str) -> str:
        return render(self.digest_t, {"form_id": form_id})

    def breadcrumbs(self, *items: tuple[str, str]) -> dict:
        return {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": name, **({"item": self.abs_url(path)} if self.url else {})}
                for i, (name, path) in enumerate(items)
            ],
        }

    def card(self, p: dict, root: str) -> str:
        lists = ""
        if p.get("red_flags") or p.get("what_to_do"):
            cols = ""
            for heading, key in (("Red flags", "red_flags"), ("What to do", "what_to_do")):
                if p.get(key):
                    cols += f"<div><h3>{heading}</h3><ul>" + "".join(f"<li>{e(i)}</li>" for i in p[key]) + "</ul></div>"
            lists = f'        <details><summary>How to spot it and what to do</summary><div class="cols">{cols}</div></details>'
        return render(self.card_t, {
            "id": e(p["id"]), "root": root, "path": e(p["path"]), "title": e(p["title"]), "summary": e(p["summary"]),
            "category": e(p["category"]), "category_path": e(cat_path(p["category"])), "published": e(p["published"]),
            "date": fmt_date(p["published"]), "source": e(p["source"]), "source_url": e(p["source_url"]),
            "details": lists, "actions": render(self.actions_t, {"root": root}),
        })

    # ----- writing pages -----

    def write_page(self, path: str, meta: dict, content: str, *, title: str, description: str,
                   og_type: str = "website", jsonld: list | None = None, lastmod: str | None = None) -> None:
        depth = path.count("/")
        root = self.base_path if meta.get("absolute_root") else "../" * depth
        content = content.replace("{{ root }}", root)
        page = render(self.layout, {
            "title": e(title), "description": e(description), "root": root,
            "head": self.head(path, title, description, og_type, jsonld or [], meta.get("noindex", False)),
            "nav": self.nav(meta.get("nav", ""), root), "updated": self.updated(),
            "main_class": e(meta.get("main_class", "")), "content": content,
            "footer_categories": self.footer_categories(root), "analytics": self.analytics(),
            "scripts": "\n".join(f'  <script src="{root}assets/{s}"></script>' for s in meta.get("scripts", [])),
        })
        target = OUT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding="utf-8")
        if not meta.get("noindex"):
            self.pages.append((path, lastmod or self.status.get("last_run") or datetime.now(timezone.utc).isoformat()))

    def build_home(self) -> None:
        meta, body = load_template("pages/index.html")
        grid = "\n".join(
            f'        <li><a href="{cat_path(c["name"])}"><strong>{e(c["name"])}</strong>'
            f'<span>{self.counts.get(c["name"], 0)} alerts</span></a></li>'
            for c in self.categories
        )
        content = render(body, {
            "latest_cards": "\n".join(self.card(p, "") for p in self.posts[:HOME_CARDS]) or '      <li class="empty">No alerts yet. Check back soon.</li>',
            "digest_box": self.digest("home"), "category_grid": grid,
        })
        site = {"@context": "https://schema.org", "@type": "WebSite", "name": self.cfg.get("name", "Scam Watch"),
                "description": self.cfg.get("description", ""), **({"url": self.url + "/"} if self.url else {})}
        self.write_page("index.html", meta, content, title=meta["title"], description=meta["description"], jsonld=[site])

    def build_simple(self, name: str, extra: dict | None = None) -> None:
        meta, body = load_template(f"pages/{name}")
        content = render(body, extra or {}) if extra is not None else body
        self.write_page(name, meta, content, title=meta["title"], description=meta["description"])

    def build_stories(self) -> None:
        if self.stories:
            items = []
            for s in self.stories:
                paras = "".join(f"<p>{e(p)}</p>" for p in re.split(r"\n+", s["story"]) if p.strip())
                tag = f'<span class="tag">{e(s["type"])}</span>' if s.get("type") else ""
                h = f"<h2>{e(s['title'])}</h2>" if s.get("title") else ""
                items.append(f'      <li class="post story"><div class="meta">{tag}<time datetime="{e(s["date"])}">{fmt_date(s["date"])}</time>'
                             f'<span>{e(s.get("name") or "Anonymous")}</span></div>{h}{paras}</li>')
            listing = "\n".join(items)
        else:
            listing = '      <li class="empty">No stories yet. Yours could be the first to help someone.</li>'
        self.build_simple("stories.html", {"stories_list": listing})

    def build_alerts(self) -> None:
        meta, body = load_template("alert.html")
        by_cat = defaultdict(list)
        for p in self.posts:
            by_cat[p["category"]].append(p)
        for p in self.posts:
            related = [r for r in by_cat[p["category"]] if r["id"] != p["id"]][:RELATED]
            if len(related) < RELATED:
                related += [r for r in self.posts if r["id"] != p["id"] and r not in related][: RELATED - len(related)]
            # The alert's own red flags and steps, or else the general advice for its scam type.
            guide = self.cat_by_name.get(p["category"], {})
            kind = p["category"].lower() if p["category"] != "Other" else "these"
            lists = ""
            for heading, key, fallback, fb_heading in (("Red flags", "red_flags", "red_flags", f"Red flags for {kind} scams"),
                                                       ("What to do", "what_to_do", "tips", "How to protect yourself")):
                items, h = (p[key], heading) if p.get(key) else (guide.get(fallback, []), fb_heading)
                if items:
                    lists += f'      <section class="alert-list"><h2>{e(h)}</h2><ul>' + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul></section>\n"
            content = render(body, {
                "id": e(p["id"]), "title": e(p["title"]), "summary": e(p["summary"]), "category": e(p["category"]),
                "category_lower": e(p["category"].lower()) if p["category"] != "Other" else "recent",
                "category_path": e(cat_path(p["category"])), "published": e(p["published"]), "date": fmt_date(p["published"]),
                "source": e(p["source"]), "source_url": e(p["source_url"]), "body_lists": lists,
                "actions": render(self.actions_t, {"root": "{{ root }}"}),
                "post_json": json_script({"id": p["id"], "title": p["title"], "summary": p["summary"], "path": p["path"]}),
                "related": "\n".join(f'        <li><a href="{{{{ root }}}}{e(r["path"])}">{e(r["title"])}</a> <span class="muted">· {fmt_date(r["published"])}</span></li>' for r in related),
                "digest_box": self.digest("alert"),
            })
            article = {
                "@context": "https://schema.org", "@type": "NewsArticle", "headline": p["title"][:110],
                "description": p["summary"], "datePublished": p["published"], "dateModified": p.get("added", p["published"]),
                "articleSection": p["category"], "isBasedOn": p["source_url"],
                "author": {"@type": "Organization", "name": "Scam Watch", **({"url": self.url + "/"} if self.url else {})},
                "publisher": {"@type": "Organization", "name": "Scam Watch"},
                **({"mainEntityOfPage": self.abs_url(p["path"]), "image": [f"{self.url}/assets/og-image.png"]} if self.url else {}),
            }
            crumbs = self.breadcrumbs(("Scam Watch", ""), (p["category"], cat_path(p["category"])), (p["title"], p["path"]))
            self.write_page(p["path"], meta, content, title=f"{p['title']} | Scam Watch", description=clip(p["summary"]),
                            og_type="article", jsonld=[article, crumbs], lastmod=p.get("added", p["published"]))

    def build_categories(self) -> None:
        meta, body = load_template("category.html")
        for c in self.categories:
            posts = [p for p in self.posts if p["category"] == c["name"]]
            path = cat_path(c["name"])
            content = render(body, {
                "heading": e(f'{c["seo_title"]}: latest alerts and how to spot them'), "intro": e(c["intro"]),
                "red_flags": ul(c.get("red_flags", [])), "tips": ul(c.get("tips", [])),
                "name_lower": e(c["name"].lower()) if c["name"] != "Other" else "other",
                "count": len(posts),
                "cards": "\n".join(self.card(p, "{{ root }}") for p in posts) or '      <li class="empty">No alerts in this category yet.</li>',
                "digest_box": self.digest("cat"),
            })
            crumbs = self.breadcrumbs(("Scam Watch", ""), (c["name"], path))
            page = {"@context": "https://schema.org", "@type": "CollectionPage", "name": c["seo_title"], "description": c["intro"]}
            self.write_page(path, meta, content, title=f'{c["seo_title"]}: latest alerts and red flags | Scam Watch',
                            description=clip(c["intro"]), jsonld=[page, crumbs],
                            lastmod=posts[0].get("added", posts[0]["published"]) if posts else None)

    def build_archive(self) -> None:
        meta, body = load_template("archive.html")
        months = defaultdict(list)
        for p in self.posts:
            months[datetime.fromisoformat(p["published"]).strftime("%B %Y")].append(p)
        blocks = []
        for month, posts in months.items():
            items = "\n".join(
                f'        <li><time datetime="{e(p["published"])}">{fmt_date(p["published"])}</time> '
                f'<a href="{{{{ root }}}}{e(p["path"])}">{e(p["title"])}</a> <span class="muted">· {e(p["category"])}</span></li>'
                for p in posts)
            blocks.append(f'    <section class="month"><h2>{month}</h2>\n      <ul>\n{items}\n      </ul>\n    </section>')
        content = render(body, {"months": "\n".join(blocks) or "    <p>No alerts yet.</p>"})
        self.write_page("alerts/index.html", meta, content, title="All scam alerts, newest first | Scam Watch",
                        description="Every scam alert Scam Watch has published, from the FTC, FBI and other trusted sources.")

    # ----- data and feeds -----

    def write_feed_json(self) -> None:
        """Pre-rendered cards for the home page's search and filters (app.js)."""
        data = {
            "categories": [{"name": c["name"], "count": self.counts.get(c["name"], 0)} for c in self.categories],
            "posts": [{
                "id": p["id"], "category": p["category"], "published": p["published"], "path": p["path"],
                "title": p["title"], "summary": p["summary"],
                "hay": " ".join([p["title"], p["summary"], p["category"], p["source"], *p.get("red_flags", []), *p.get("what_to_do", [])]).lower(),
                "html": self.card(p, ""),
            } for p in self.posts],
        }
        (OUT / "data").mkdir(parents=True, exist_ok=True)
        (OUT / "data" / "feed.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def write_rss(self) -> None:
        link = self.url or "https://example.com"
        items = []
        for p in self.posts[:RSS_ITEMS]:
            url = f"{link}/{p['path']}"
            items.append(
                "<item>"
                f"<title>{e(p['title'])}</title><link>{e(url)}</link><guid isPermaLink=\"true\">{e(url)}</guid>"
                f"<pubDate>{format_datetime(datetime.fromisoformat(p['published']))}</pubDate>"
                f"<category>{e(p['category'])}</category><source url=\"{e(p['source_url'])}\">{e(p['source'])}</source>"
                f"<description>{e(p['summary'])}</description></item>"
            )
        (OUT / "feed.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            f"<title>Scam Watch</title><link>{e(link)}/</link>"
            f'<atom:link href="{e(link)}/feed.xml" rel="self" type="application/rss+xml"/>'
            "<description>The latest scam alerts from trusted sources, in plain English.</description><language>en-us</language>"
            + "".join(items) + "</channel></rss>\n",
            encoding="utf-8",
        )

    def write_sitemap_and_robots(self) -> None:
        if not self.url:
            print("SITE_URL is not set, so sitemap.xml and robots.txt were skipped.")
            return
        urls = "".join(f"<url><loc>{e(self.abs_url(path))}</loc><lastmod>{lastmod[:10]}</lastmod></url>" for path, lastmod in self.pages)
        (OUT / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + urls + "</urlset>\n",
            encoding="utf-8")
        (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {self.url}/sitemap.xml\n", encoding="utf-8")

    def copy_static(self) -> None:
        shutil.copytree(ROOT / "assets", OUT / "assets")
        (OUT / "data").mkdir(parents=True, exist_ok=True)
        for name in ("posts.json", "stories.json", "status.json"):
            if (sitelib.DATA / name).exists():
                shutil.copy(sitelib.DATA / name, OUT / "data" / name)
        (OUT / ".nojekyll").write_text("")
        if self.cfg.get("custom_domain"):
            (OUT / "CNAME").write_text(self.cfg["custom_domain"] + "\n")

    def build(self) -> None:
        if OUT.exists():
            shutil.rmtree(OUT)
        OUT.mkdir()
        self.copy_static()
        self.build_home()
        self.build_stories()
        self.build_simple("help.html")
        self.build_simple("404.html")
        self.build_categories()
        self.build_alerts()
        self.build_archive()
        self.write_feed_json()
        self.write_rss()
        self.write_sitemap_and_robots()
        print(f"Built {len(self.pages)} pages into {OUT.relative_to(ROOT)}/ ({len(self.posts)} alerts).")


if __name__ == "__main__":
    Site().build()
