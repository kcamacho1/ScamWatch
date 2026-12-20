"""Send the weekly Scam Watch email through Buttondown.

Runs from .github/workflows/weekly-digest.yml. Does nothing unless the
BUTTONDOWN_API_KEY secret is set, and skips the week if there are no new alerts.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sitelib  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SITE_URL = sitelib.site_url()


def main() -> int:
    key = os.environ.get("BUTTONDOWN_API_KEY")
    if not key:
        print("BUTTONDOWN_API_KEY is not set, so no digest was sent.")
        return 0
    posts = json.loads((ROOT / "data" / "posts.json").read_text(encoding="utf-8"))
    since = datetime.now(timezone.utc) - timedelta(days=7)
    week = [p for p in posts if datetime.fromisoformat(p["published"]) >= since]
    if not week:
        print("No new alerts this week, so no digest was sent.")
        return 0

    lines = [
        f"Here are the {len(week)} newest scams reported this week. Forward this to someone you care about.",
        "",
    ]
    for p in week[:15]:
        link = sitelib.alert_url(p)
        lines += [f"## [{p['title']}]({link})", f"*{p['category']} · {p['source']}*", "", p["summary"], ""]
    if len(week) > 15:
        lines.append(f"[See all {len(week)} alerts on Scam Watch]({SITE_URL or p['source_url']})")
        lines.append("")
    lines += [
        "---",
        f"Were you scammed? You're not alone. [Here's what to do next]({SITE_URL}/help.html).",
    ]
    subject = f"Scam Watch: {len(week)} scams to watch for this week"
    resp = requests.post(
        "https://api.buttondown.com/v1/emails",
        headers={
            "Authorization": f"Token {key}",
            "X-API-Version": "2026-04-01",
            "X-Buttondown-Live-Dangerously": "true",
        },
        json={"subject": subject, "body": "\n".join(lines), "status": "about_to_send"},
        timeout=60,
    )
    if resp.status_code >= 300:
        print(f"::error::Buttondown said {resp.status_code}: {resp.text[:500]}")
        return 1
    print(f"Sent digest with {len(week)} alerts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
