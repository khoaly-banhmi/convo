"""Send the daily digest: one writing prompt + a rotating pair of sections.

Rotation (keeps each email short):
  day 1: Listen (TED) + Read (science)
  day 2: Read (science) + Bear community
  day 3: Bear community + Listen (TED)
The IndieWeb Carnival section is added only on the day a new monthly theme
first appears, so you see each theme once.

Runs on a schedule; sends at most once per local day, on the first run at or
after DIGEST_HOUR. Run with --force to send now, --preview FILE to write the
HTML to a file without sending.
"""
import html
import re
import secrets
import sys
from datetime import datetime, timezone
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

import feedparser
import requests

from config import DIGEST_HOUR, FEEDS, ITEMS_PER_SECTION, KEYWORDS, MAX_PER_SOURCE, TIMEZONE
from lib import email_template
from lib import state as st
from lib.mail_io import env, send_mail
from prompts import pick_prompt

UA = "khoa-blog-bot/1.0 (+https://khoaly.xyz)"
ROTATION = [("ted", "science"), ("science", "bear"), ("bear", "ted")]


def clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def shorten(text: str, limit: int = 200) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "..."


def fetch(name: str, url: str) -> list[dict]:
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=25)
        r.raise_for_status()
        feed = feedparser.parse(r.content)      # tolerant of malformed XML (Bear Discover)
    except Exception as e:  # one broken feed must not stop the digest
        print(f"[warn] {name}: {type(e).__name__}", file=sys.stderr)
        return []
    items = []
    for order, e in enumerate(feed.entries):
        published = e.get("published_parsed") or e.get("updated_parsed")
        content = e.get("content", [{}])[0].get("value", "") if e.get("content") else ""
        items.append({
            "source": name,
            "title": clean(e.get("title", "")),
            "link": e.get("link", ""),
            "summary": clean(e.get("summary", "") or content),
            "published": datetime(*published[:6], tzinfo=timezone.utc) if published else None,
            "order": order,
        })
    return items


def score(item: dict) -> int:
    text = f"{item['title']} {item['summary']}".lower()
    return sum(1 for k in KEYWORDS if k in text)


def fix_up(kind: str, item: dict) -> dict:
    """Source-specific repairs for feeds with missing or unhelpful fields."""
    if kind == "ted":
        # The TED Talks Daily feed links every episode to TED's general audio page,
        # so link to a search for the talk instead.
        talk = item["title"].split("|")[0].replace("(re-release)", "").strip()
        item["link"] = "https://www.ted.com/search?q=" + quote_plus(talk)
        if item["published"]:
            item["source"] = f"TED Talks Daily  ·  {item['published']:%a %d %b}"
    if kind == "carnival":
        # Carnival posts have no titles and share one date; use the post text instead.
        item["source"] = "IndieWeb Carnival"
        if not item["title"]:
            first = re.split(r"(?<=[.!?])\s", item["summary"], maxsplit=1)[0]
            item["title"] = shorten(first, 90) or "This month's prompt"
    return item


def choose(kind: str, seen: set[str]) -> list[dict]:
    # Repair links first: dedup must use the final link (TED's raw links are all identical).
    items = [fix_up(kind, i) for name, url in FEEDS[kind] for i in fetch(name, url)]
    if kind == "carnival":
        # Only the current theme (first in the feed; its dates are unreliable). Once it has
        # been sent, show nothing, rather than reaching back to an older month's theme.
        current = sorted(items, key=lambda i: i["order"])[:1]
        return [dict(i, summary=shorten(i["summary"])) for i in current
                if i["link"] and i["link"] not in seen]
    items = [i for i in items if i["link"] and i["link"] not in seen]
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    items.sort(key=lambda i: i["published"] or oldest, reverse=True)
    if kind == "science":
        items.sort(key=score, reverse=True)      # stable: keyword hits first, then newest
    picked, per_source = [], {}
    for i in items:
        if per_source.get(i["source"], 0) >= MAX_PER_SOURCE:
            continue
        per_source[i["source"]] = per_source.get(i["source"], 0) + 1
        picked.append(dict(i, summary=shorten(i["summary"])))
        if len(picked) == ITEMS_PER_SECTION[kind]:
            break
    return picked


def split_prompt(prompt: str) -> tuple[str, str]:
    """First sentence becomes the big headline, the rest the line under it."""
    parts = re.split(r"(?<=[.?!])\s+", prompt.strip(), maxsplit=1)
    return parts[0], (parts[1] if len(parts) > 1 else "")


def plain_text(tag, prompt, sections) -> str:
    lines = ["KhoaLy.Convo", "", f"TODAY'S PROMPT  #{tag}", prompt, ""]
    for key, kicker, title, _ in email_template.SECTIONS:
        for n, i in enumerate(sections.get(key) or []):
            if n == 0:
                lines.append(f"{kicker.upper()}: {title}")
            lines += [f"- {i['title']} ({i['source']})", f"  {i['link']}"]
        if sections.get(key):
            lines.append("")
    lines += [
        "HOW TO REPLY",
        "title: Your post title",
        f"tags: {tag}",
        "",
        "Then your post. Attach photos and mark each spot with [photo: caption]",
        "or [photo: caption | alt text]. Consecutive lines share one polaroid row.",
        "",
        "---- Reply above this line ----",
    ]
    return "\n".join(lines)


def build(now, state, force_all=False):
    day = now.date().toordinal()
    tag, prompt = pick_prompt(day)
    seen = set(state.get("seen_links", []))
    kinds = ["ted", "science", "bear"] if force_all else list(ROTATION[day % len(ROTATION)])
    sections = {k: choose(k, seen) for k in kinds}
    sections["carnival"] = choose("carnival", seen)          # only non-empty when the theme is new
    headline, subline = split_prompt(prompt)
    subject = f"Daily prompt, {now:%a %d %b}: #{tag}"
    html_body = email_template.render(
        date_label=f"{now:%a %d %b %Y}", tag=tag, headline=headline, subline=subline,
        sections=sections, bot_email=env("BOT_EMAIL"), subject=subject)
    return tag, subject, plain_text(tag, prompt, sections), html_body, sections


def main():
    args = sys.argv[1:]
    now = datetime.now(ZoneInfo(TIMEZONE))
    today = now.date().isoformat()
    state = st.load()

    if "--preview" in args:
        out = args[args.index("--preview") + 1]
        *_, html_body, _ = build(now, state)
        open(out, "w").write(html_body)
        print(f"Preview written to {out}")
        return

    if "--force" not in args and (now.hour < DIGEST_HOUR or state.get("last_digest") == today):
        print("Not time for a digest; nothing to do.")
        return

    tag, subject, text, html_body, sections = build(now, state)
    # The Message-ID carries the prompt's tag, so a reply can be tagged without any stored state.
    # Right side is a real domain you own (RFC 5322 expects a domain here).
    msg_id = f"<digest.{today}.{tag}.{secrets.token_hex(4)}@khoaly.xyz>"
    send_mail(subject, text, html_body, msg_id=msg_id)

    for items in sections.values():
        state.setdefault("seen_links", []).extend(i["link"] for i in items)
    state["last_digest"] = today
    st.save(state)
    print("Digest sent.")


if __name__ == "__main__":
    main()
