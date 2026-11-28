"""Send the daily digest: one writing prompt + things to read, listen to, and watch.

Runs on a schedule; sends at most once per local day, on the first run at or
after DIGEST_HOUR. Run with --force to send now (for testing).
"""
import html
import re
import secrets
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import feedparser
import requests

from config import (CARNIVAL_MAX_AGE_DAYS, DIGEST_HOUR, FEEDS, ITEMS_PER_SECTION,
                    KEYWORDS, TIMEZONE)
from lib import state as st
from lib.mail_io import send_mail
from prompts import pick_prompt

UA = "khoa-blog-bot/1.0 (+https://khoaly.xyz)"
SECTION_TITLES = {
    "ted": "Listen: TED Talks Daily",
    "science": "Read: science and sustainability",
    "bear": "Read: from the Bear community",
    "carnival": "This month's IndieWeb Carnival",
}


def fetch(name: str, url: str) -> list[dict]:
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=25)
        r.raise_for_status()
        feed = feedparser.parse(r.content)      # tolerant of malformed XML (Bear Discover)
    except Exception as e:  # one broken feed must not stop the digest
        print(f"[warn] {name}: {e}", file=sys.stderr)
        return []
    items = []
    for e in feed.entries:
        published = e.get("published_parsed") or e.get("updated_parsed")
        summary = re.sub(r"<[^>]+>", " ", e.get("summary", ""))
        items.append({
            "source": name,
            "title": html.unescape(e.get("title", "(untitled)")).strip(),
            "link": e.get("link", ""),
            "summary": re.sub(r"\s+", " ", html.unescape(summary)).strip(),
            "published": datetime(*published[:6], tzinfo=timezone.utc) if published else None,
        })
    return items


def score(item: dict) -> int:
    text = f"{item['title']} {item['summary']}".lower()
    return sum(1 for k in KEYWORDS if k in text)


def choose(kind: str, seen: set[str], now: datetime) -> list[dict]:
    items = [i for name, url in FEEDS[kind] for i in fetch(name, url)]
    items = [i for i in items if i["link"] and i["link"] not in seen]
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    items.sort(key=lambda i: i["published"] or oldest, reverse=True)
    if kind == "science":
        items.sort(key=score, reverse=True)      # stable: keyword hits first, then newest
    if kind == "carnival":
        cutoff = now - timedelta(days=CARNIVAL_MAX_AGE_DAYS)
        items = [i for i in items if i["published"] and i["published"] >= cutoff]
    return items[:ITEMS_PER_SECTION[kind]]


def build(today, tag, prompt, sections):
    text = [f"Good morning, Khoa.", "", f"TODAY'S PROMPT  #{tag}", prompt, ""]
    body = [f"<p>Good morning, Khoa.</p><h2 style='margin-bottom:4px'>Today's prompt "
            f"<span style='color:#888;font-weight:normal'>#{html.escape(tag)}</span></h2>"
            f"<p style='font-size:17px'>{html.escape(prompt)}</p>"]
    for kind, items in sections.items():
        if not items:
            continue
        text.append(SECTION_TITLES[kind].upper())
        body.append(f"<h3>{SECTION_TITLES[kind]}</h3><ul>")
        for i in items:
            blurb = i["summary"][:220] + ("..." if len(i["summary"]) > 220 else "")
            text += [f"- {i['title']} ({i['source']})", f"  {i['link']}"]
            body.append(f"<li><a href='{html.escape(i['link'], quote=True)}'>{html.escape(i['title'])}</a> "
                        f"<span style='color:#888'>({html.escape(i['source'])})</span>"
                        f"<br><small>{html.escape(blurb)}</small></li>")
        text.append("")
        body.append("</ul>")
    howto = (
        "HOW TO REPLY\n"
        "First line:  title: Your post title\n"
        f"Optional:    tags: ...   (default for this prompt: {tag})\n"
        "Then a blank line and your post. Attach photos and mark where each goes with\n"
        "[photo: caption]  or  [photo: caption | alt text]. Markers on consecutive\n"
        "lines share one polaroid row. Your reply publishes to khoaly.xyz as written.\n\n"
        "---- Reply above this line ----")
    text.append(howto)
    body.append("<hr><pre style='font-size:12px;color:#666;white-space:pre-wrap'>"
                + html.escape(howto) + "</pre>")
    return "\n".join(text), "".join(body)


def main():
    force = "--force" in sys.argv
    now = datetime.now(ZoneInfo(TIMEZONE))
    today = now.date().isoformat()
    state = st.load()
    if not force and (now.hour < DIGEST_HOUR or state.get("last_digest") == today):
        print("Not time for a digest; nothing to do.")
        return

    tag, prompt = pick_prompt(now.date().toordinal())
    seen = set(state.get("seen_links", []))
    sections = {kind: choose(kind, seen, now) for kind in FEEDS}

    text, body = build(today, tag, prompt, sections)
    # The Message-ID carries the prompt's tag, so a reply can be tagged without any stored state.
    msg_id = f"<digest.{today}.{tag}.{secrets.token_hex(4)}@khoa-blog-bot>"
    send_mail(f"Daily prompt, {now:%a %d %b}: #{tag}", text, body, msg_id=msg_id)

    for items in sections.values():
        state.setdefault("seen_links", []).extend(i["link"] for i in items)
    state["last_digest"] = today
    st.save(state)
    print(f"Digest sent for {today} (#{tag}).")


if __name__ == "__main__":
    main()
