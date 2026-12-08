"""Scam Watch updater.

Reads trusted feeds, finds new scam alerts, writes a plain-English post for each
one with Claude, and saves everything to data/posts.json for the site to show.

Run by GitHub Actions on a schedule. Safe to run by hand too:
    ANTHROPIC_API_KEY=... python scripts/update.py
Without an API key it still works, using each source's own headline and excerpt.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Literal

import feedparser
import requests
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
POSTS_FILE = DATA / "posts.json"
STATE_FILE = DATA / "state.json"
STATUS_FILE = DATA / "status.json"
FEED_FILE = ROOT / "feed.xml"
SOURCES_FILE = Path(__file__).resolve().parent / "sources.json"

SITE_URL = os.environ.get("SITE_URL", "").rstrip("/")
MODEL = os.environ.get("CLAUDE_MODEL") or "claude-opus-5-5"
MAX_NEW_PER_RUN = int(os.environ.get("MAX_NEW_PER_RUN", "30"))
MAX_PER_SOURCE = int(os.environ.get("MAX_PER_SOURCE", "10"))
LOOKBACK_DAYS = int(os.environ.get("LOOKBACK_DAYS", "30"))
MAX_POSTS_KEPT = 2000
USER_AGENT = "ScamWatchBot/1.0 (+public scam-awareness site)"

CATEGORIES = [
    "Phishing (email & text)",
    "Phone & robocalls",
    "Impersonation",
    "Investment & crypto",
    "Shopping & delivery",
    "Jobs & money-making",
    "Romance & social",
    "Identity theft & data breaches",
    "Other",
]
Category = Literal[
    "Phishing (email & text)",
    "Phone & robocalls",
    "Impersonation",
    "Investment & crypto",
    "Shopping & delivery",
    "Jobs & money-making",
    "Romance & social",
    "Identity theft & data breaches",
    "Other",
]


class ScamPost(BaseModel):
    is_scam_alert: bool = Field(
        description="True only if the article warns the public about a scam, fraud or con aimed at people or small businesses."
    )
    title: str = Field(description="Clear headline under 90 characters, no clickbait.")
    summary: str = Field(description="2-3 plain-English sentences: what the scam is and who it targets.")
    category: Category
    red_flags: list[str] = Field(description="Up to 4 short signs that someone is facing this scam.")
    what_to_do: list[str] = Field(description="Up to 3 short, practical steps to stay safe or respond.")


SYSTEM_PROMPT = """You write posts for Scam Watch, a public site that helps everyday people recognize current scams.

You are given one article from a trusted source. Decide whether it is a warning about a scam or fraud aimed at the public. Vulnerability patches, malware analysis aimed at IT teams, arrests with no lesson for the public, and agency news are not scam alerts.

If it is a scam alert, write the post using only facts in the article. Do not invent numbers, names, dates or phone numbers. Write for a general reader at about an 8th grade level. Be calm and factual, never alarmist. If the article is not a scam alert, set is_scam_alert to false and fill the other fields briefly."""


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def make_id(link: str, title: str) -> str:
    key = (link or "").split("#")[0].split("?utm")[0].strip().lower() or title.lower()
    return hashlib.sha1(key.encode()).hexdigest()[:16]


def norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", title.lower()).strip()


def clean_text(raw: str) -> str:
    text = BeautifulSoup(raw or "", "html.parser").get_text(" ")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def entry_date(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        value = entry.get(key)
        if value:
            return datetime(*value[:6], tzinfo=timezone.utc)
    return None


def fetch_article_text(url: str) -> str:
    """Best-effort: pull the article's paragraphs so the summary has more to go on."""
    try:
        resp = requests.get(url, timeout=20, headers={"User-Agent": USER_AGENT})
        resp.raise_for_status()
    except requests.RequestException:
        return ""
    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form"]):
        tag.decompose()
    root = soup.find("article") or soup.find("main") or soup
    paras = [p.get_text(" ", strip=True) for p in root.find_all(["p", "li"])]
    text = " ".join(p for p in paras if len(p) > 40)
    return text[:8000]


def read_source(source: dict) -> list[dict]:
    resp = requests.get(source["url"], timeout=30, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    if not feed.entries:
        raise ValueError("feed returned no entries")
    items = []
    for entry in feed.entries:
        title = clean_text(entry.get("title", ""))
        link = entry.get("link", "")
        if not title or not link:
            continue
        items.append(
            {
                "title": title,
                "link": link,
                "excerpt": clean_text(entry.get("summary", ""))[:1500],
                "published": entry_date(entry),
            }
        )
    return items


# ---------- writing the post ----------

KEYWORDS = [
    ("Investment & crypto", ["crypto", "bitcoin", "investment", "trading", "pig butchering"]),
    ("Romance & social", ["romance", "dating", "sextortion", "social media"]),
    ("Jobs & money-making", ["job", "employment", "work-from-home", "task scam", "recruit"]),
    ("Shopping & delivery", ["shopping", "delivery", "package", "online store", "ticket", "gift card", "holiday"]),
    ("Phone & robocalls", ["robocall", "phone call", "caller", "voicemail"]),
    ("Impersonation", ["imperson", "pretend", "posing as", "irs", "social security", "tech support", "government"]),
    ("Identity theft & data breaches", ["identity", "breach", "data leak", "stolen data"]),
    ("Phishing (email & text)", ["phishing", "smishing", "text message", "email", "toll"]),
]


def guess_category(text: str) -> str:
    lower = text.lower()
    for cat, words in KEYWORDS:
        if any(w in lower for w in words):
            return cat
    return "Other"


SCAM_WORDS = [
    "scam", "fraud", "phishing", "smishing", "imperson", "fake", "con artist", "swindl",
    "extort", "sextortion", "ransom", "steal your", "stole", "identity theft", "gift card",
    "wire money", "romance", "robocall", "too good to be true", "pig butchering", "spoof",
]


def looks_like_scam_alert(item: dict, source: dict) -> bool:
    """Without AI, keep an item only if it clearly talks about a scam.
    Sources marked "all_scams": true in sources.json skip this check."""
    if source.get("all_scams"):
        return True
    text = (item["title"] + " " + item["excerpt"]).lower()
    return any(w in text for w in SCAM_WORDS)


def write_without_ai(item: dict) -> dict:
    text = item["excerpt"] or item["title"]
    summary = text if len(text) <= 400 else text[:400].rsplit(" ", 1)[0] + "…"
    return {
        "is_scam_alert": True,
        "title": item["title"],
        "summary": summary,
        "category": guess_category(item["title"] + " " + text),
        "red_flags": [],
        "what_to_do": [],
    }


def write_with_ai(client, item: dict, source_name: str) -> dict | None:
    body = item["excerpt"]
    article = fetch_article_text(item["link"])
    if article:
        body = article
    prompt = (
        f"Source: {source_name}\nOriginal headline: {item['title']}\nLink: {item['link']}\n\n"
        f"Article text:\n{body or '(only the headline is available)'}"
    )
    response = client.messages.parse(
        model=MODEL,
        max_tokens=4000,
        system=SYSTEM_PROMPT,
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": prompt}],
        output_format=ScamPost,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        return None
    post = response.parsed_output.model_dump()
    post["red_flags"] = post["red_flags"][:4]
    post["what_to_do"] = post["what_to_do"][:3]
    return post


# ---------- site feed ----------

def write_rss(posts: list[dict]) -> None:
    link = SITE_URL or "https://example.com"
    items = []
    for p in posts[:50]:
        pub = format_datetime(datetime.fromisoformat(p["published"]))
        items.append(
            "<item>"
            f"<title>{html.escape(p['title'])}</title>"
            f"<link>{html.escape(p['source_url'])}</link>"
            f"<guid isPermaLink=\"false\">{p['id']}</guid>"
            f"<pubDate>{pub}</pubDate>"
            f"<category>{html.escape(p['category'])}</category>"
            f"<description>{html.escape(p['summary'])}</description>"
            "</item>"
        )
    FEED_FILE.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
        "<title>Scam Watch</title>"
        f"<link>{html.escape(link)}</link>"
        "<description>The latest scam alerts from trusted sources, in plain English.</description>"
        + "".join(items)
        + "</channel></rss>\n",
        encoding="utf-8",
    )


# ---------- community stories ----------

STORIES_FILE = DATA / "stories.json"


def update_stories() -> None:
    """Copy approved stories from the published Google Sheet tab (CSV) into data/stories.json.
    Only rows on that tab are published, so unapproved stories and contact details never reach the site."""
    import csv
    import io

    url = os.environ.get("STORIES_CSV_URL", "").strip()
    if not url:
        return
    try:
        resp = requests.get(url, timeout=30, headers={"User-Agent": USER_AGENT})
        resp.raise_for_status()
        rows = list(csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig"))))
    except Exception as exc:
        print(f"::warning::Could not read approved stories: {exc}")
        return

    def pick(row: dict, *words: str) -> str:
        for key, value in row.items():
            if key and any(w in key.lower() for w in words):
                return (value or "").strip()
        return ""

    stories = []
    for row in rows:
        story = pick(row, "story", "what happened")
        if not story:
            continue
        when = pick(row, "timestamp", "date")
        try:
            when_iso = datetime.strptime(when, "%m/%d/%Y %H:%M:%S").replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            when_iso = now_utc().isoformat()
        stories.append(
            {
                "id": hashlib.sha1((when + story[:200]).encode()).hexdigest()[:12],
                "title": pick(row, "title", "headline")[:120],
                "story": story[:4000],
                "name": pick(row, "name", "signed")[:60] or "Anonymous",
                "type": pick(row, "type", "kind", "category")[:60],
                "date": when_iso,
            }
        )
    stories.sort(key=lambda x: x["date"], reverse=True)
    save_json(STORIES_FILE, stories)
    print(f"Published {len(stories)} approved stories.")


# ---------- main ----------

def main() -> int:
    config = load_json(SOURCES_FILE, {"sources": []})
    posts: list[dict] = load_json(POSTS_FILE, [])
    state = load_json(STATE_FILE, {"seen": []})
    seen = set(state.get("seen", [])) | {p["id"] for p in posts}
    seen_titles = {norm_title(p["title"]) for p in posts}

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    client = None
    if api_key:
        import anthropic

        client = anthropic.Anthropic()
    else:
        print("ANTHROPIC_API_KEY is not set, so posts use each source's own headline and excerpt.")

    cutoff = now_utc() - timedelta(days=LOOKBACK_DAYS)
    health = []
    candidates = []
    run_ids: set[str] = set()
    run_titles: set[str] = set()
    for source in config["sources"]:
        try:
            items = read_source(source)
            health.append({"name": source["name"], "ok": True, "items": len(items)})
        except Exception as exc:  # one bad source must not stop the run
            print(f"::warning::Skipped {source['name']}: {exc}")
            health.append({"name": source["name"], "ok": False, "error": str(exc)[:200]})
            continue
        fresh = []
        for item in items:
            item_id = make_id(item["link"], item["title"])
            title_key = norm_title(item["title"])
            if item_id in seen or item_id in run_ids or title_key in seen_titles or title_key in run_titles:
                continue
            if item["published"] and item["published"] < cutoff:
                continue
            run_ids.add(item_id)
            run_titles.add(title_key)
            if not client and not looks_like_scam_alert(item, source):
                continue
            item["id"] = item_id
            item["source"] = source["name"]
            fresh.append(item)
        fresh.sort(key=lambda i: i["published"] or now_utc(), reverse=True)
        candidates.extend(fresh[:MAX_PER_SOURCE])

    candidates.sort(key=lambda i: i["published"] or now_utc(), reverse=True)
    candidates = candidates[:MAX_NEW_PER_RUN]

    added, skipped, ai_errors = 0, 0, 0
    for item in candidates:
        try:
            post = write_with_ai(client, item, item["source"]) if client else write_without_ai(item)
        except Exception as exc:
            ai_errors += 1
            print(f"::warning::Could not write post for {item['link']}: {exc}")
            continue  # not marked seen, so it is retried next run
        seen.add(item["id"])
        if post is None or not post.pop("is_scam_alert", True):
            skipped += 1
            continue
        published = item["published"] or now_utc()
        posts.append(
            {
                "id": item["id"],
                **post,
                "source": item["source"],
                "source_url": item["link"],
                "published": published.isoformat(),
                "added": now_utc().isoformat(),
            }
        )
        seen_titles.add(norm_title(item["title"]))
        added += 1

    posts.sort(key=lambda p: p["published"], reverse=True)
    posts = posts[:MAX_POSTS_KEPT]
    save_json(POSTS_FILE, posts)
    save_json(STATE_FILE, {"seen": sorted(seen)[-20000:]})
    save_json(
        STATUS_FILE,
        {
            "last_run": now_utc().isoformat(),
            "added": added,
            "skipped_not_scams": skipped,
            "errors": ai_errors,
            "ai_summaries": bool(client),
            "sources": health,
        },
    )
    write_rss(posts)
    update_stories()
    print(f"Added {added} posts, skipped {skipped} non-scam items, {ai_errors} errors.")

    if not any(h["ok"] for h in health):
        print("::error::Every source failed. Check scripts/sources.json.")
        return 1
    if candidates and ai_errors == len(candidates):
        print("::error::Every post failed to write. Check the ANTHROPIC_API_KEY secret.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
