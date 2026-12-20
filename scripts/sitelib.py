"""Shared helpers for the updater, the page builder and the weekly digest.

Standard library only, so the page builder runs without installing anything.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
DATA = ROOT / "data"


def load_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def site_config() -> dict:
    return load_json(CONTENT / "site.json", {})


def site_url() -> str:
    """Public address of the site, without a trailing slash. Empty if unknown."""
    cfg = site_config()
    url = os.environ.get("SITE_URL") or cfg.get("url") or ""
    if not url and cfg.get("custom_domain"):
        url = f"https://{cfg['custom_domain']}"
    return url.rstrip("/")


def categories() -> list[dict]:
    return load_json(CONTENT / "categories.json", {}).get("categories", [])


def category_names() -> list[str]:
    return [c["name"] for c in categories()]


def keyword_rules() -> list[tuple[str, list[str]]]:
    """(category, keywords) in the order the keyword sorter should try them."""
    cfg = load_json(CONTENT / "categories.json", {})
    by_name = {c["name"]: c for c in cfg.get("categories", [])}
    order = cfg.get("keyword_order") or list(by_name)
    return [(name, by_name[name].get("keywords", [])) for name in order if name in by_name]


def category_slug(name: str) -> str:
    for c in categories():
        if c["name"] == name:
            return c["slug"]
    return slugify(name)


def slugify(text: str, max_len: int = 70) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    if len(text) > max_len:
        text = text[:max_len].rsplit("-", 1)[0]
    return text or "alert"


def alert_path(post: dict) -> str:
    """Path of an alert's own page, relative to the site root. Stable for a given post."""
    return f"alerts/{slugify(post['title'])}-{post['id'][:6]}.html"


def alert_url(post: dict) -> str:
    base = site_url()
    return f"{base}/{alert_path(post)}" if base else post.get("source_url", "")
