"""Check the bot inbox; turn each trusted reply into a published Bear Blog post."""
import os
import re
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from config import POST_FOOTER, TIMEZONE
from lib import email_template, images
from lib.bear import Bear, BearError
from lib.compose import (ComposeError, decode_flowed, match_photos, parse_reply,
                         post_fields, render_body)
from lib.mail_io import Inbox, env, send_mail, sender_is_trusted

# Accepts the current domain and the one used by digests sent before Nov 29, 2026.
DIGEST_ID_RE = re.compile(r"<digest\.\d{4}-\d{2}-\d{2}\.([^.>]+)\.[0-9a-f]+@(?:khoaly\.xyz|khoa-blog-bot)>")


def plain_text(msg) -> str:
    """Your typed text: the text/plain part (decoding format=flowed), else the HTML part."""
    for part in msg.walk():
        if part.get_content_type() == "text/plain" and not part.get_filename():
            text = part.get_content()
            params = dict(part.get_params() or [])
            if params.get("format", "").lower() == "flowed":
                text = decode_flowed(text, params.get("delsp", "").lower() == "yes")
            return text
    for part in msg.walk():
        if part.get_content_type() == "text/html":
            soup = BeautifulSoup(part.get_content(), "html.parser")
            for q in soup.select("blockquote, .gmail_quote"):
                q.decompose()
            for br in soup.find_all("br"):
                br.replace_with("\n")
            return soup.get_text("\n")
    return ""


SUBJECT_TAG_RE = re.compile(r"Daily prompt, [^:]*: #(\S+)")


def digest_tags(msg) -> tuple[bool, list[str]]:
    """Is this a reply to a digest, and which tag did that digest's prompt carry?"""
    refs = f"{msg.get('In-Reply-To', '')} {msg.get('References', '')}"
    m = DIGEST_ID_RE.search(refs) or SUBJECT_TAG_RE.search(str(msg.get("Subject", "")))
    return (True, [m.group(1)]) if m else (False, [])


def handle(msg, bear: Bear) -> tuple[str, str]:
    """Publish one reply. Returns the confirmation email as (plain text, HTML)."""
    is_reply, tags = digest_tags(msg)
    draft = parse_reply(plain_text(msg), subject=str(msg.get("Subject", "")),
                        is_reply_to_digest=is_reply, default_tags=tags)
    photos = images.photo_parts(msg)
    match_photos(draft, len(photos))

    urls = []
    for n, (_, data) in enumerate(photos, 1):
        urls.append(bear.upload(f"{draft.link}-{n}.jpg", images.prepare(data)))

    now = datetime.now(ZoneInfo(TIMEZONE))
    live = os.environ.get("DRAFT_ONLY", "").lower() not in ("1", "true")
    post = bear.create_post(post_fields(draft, render_body(draft, urls, POST_FOOTER),
                                        now.isoformat(timespec="seconds"), publish=live))
    url, edit_url = post["url"], bear.edit_url(post.get("uid", ""))

    status = "Published" if live else "Saved as DRAFT (test mode)"
    lines = [f"{status}: {url}", f"Edit in Bear: {edit_url}", "", f"Title: {draft.title}",
             f"Tags: {', '.join(draft.tags) or '(none)'}", f"Photos: {len(urls)}",
             f"Discover feed: {'listed' if draft.discoverable else 'not listed'}"]
    if draft.warnings:
        lines += ["", "Worth a look:"] + [f"- {w}" for w in draft.warnings]
    html = email_template.render_published(
        date_label=f"{now:%a %d %b %Y}", title=draft.title, url=url, edit_url=edit_url,
        tags=draft.tags, photos=len(urls), discoverable=draft.discoverable,
        published_at=f"{now:%a %d %b %Y}, {now:%I:%M %p}".replace(", 0", ", "),
        warnings=draft.warnings, draft=not live)
    return "\n".join(lines), html


def not_posted_email(subject: str, problem: str) -> tuple[str, str]:
    text = f"Nothing was published.\n\nProblem: {problem}\n\nFix it and send the reply again."
    html = email_template.render_not_posted(
        date_label=f"{datetime.now(ZoneInfo(TIMEZONE)):%a %d %b %Y}", reply_subject=subject, problem=problem)
    return text, html


def main():
    my_email = env("MY_EMAIL")
    inbox = Inbox()
    bear = None
    try:
        for uid, msg in inbox.unseen():
            subject = str(msg.get("Subject", ""))
            ok, why = sender_is_trusted(msg, my_email)
            inbox.mark_seen(uid)           # claim it first so a crash never double-posts
            if not ok:
                print("[skip] a message failed the sender check")   # no details: logs are public
                continue
            try:
                if bear is None:
                    bear = Bear(env("BEAR_API_KEY"))
                text, html = handle(msg, bear)
                inbox.mark_seen(uid, flagged=True)
                send_mail(f"Posted: {subject}", text, html, in_reply_to=msg.get("Message-ID"))
                print("[ok] one reply processed")
            except Exception as e:  # always tell Khoa; never fail silently
                known = isinstance(e, (ComposeError, BearError))
                problem = str(e) if known else f"Unexpected {type(e).__name__}: {e}"
                text, html = not_posted_email(subject, problem)
                send_mail(f"Not posted: {subject}", text, html, in_reply_to=msg.get("Message-ID"))
                print(f"[error] {type(e).__name__} (details emailed)", file=sys.stderr)
    finally:
        inbox.close()


if __name__ == "__main__":
    main()
