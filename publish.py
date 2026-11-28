"""Check the bot inbox; turn each trusted reply into a published Bear Blog post."""
import os
import re
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from config import TIMEZONE
from lib import images
from lib.bear import Bear, BearError
from lib.compose import (ComposeError, decode_flowed, match_photos, parse_reply,
                         render_body, render_header)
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


def handle(msg, bear: Bear) -> str:
    is_reply, tags = digest_tags(msg)
    draft = parse_reply(plain_text(msg), subject=str(msg.get("Subject", "")),
                        is_reply_to_digest=is_reply, default_tags=tags)
    photos = images.photo_parts(msg)
    match_photos(draft, len(photos))

    urls = []
    for n, (_, data) in enumerate(photos, 1):
        urls.append(bear.upload(f"{draft.link}-{n}.jpg", images.prepare(data)))

    now = datetime.now(ZoneInfo(TIMEZONE)).strftime("%Y-%m-%d %H:%M")
    live = os.environ.get("DRAFT_ONLY", "").lower() not in ("1", "true")
    url = bear.create_post(render_header(draft, now), render_body(draft, urls), publish=live)

    lines = [f"{'Published' if live else 'Saved as DRAFT (test mode)'}: {url}", "", f"Title: {draft.title}",
             f"Tags: {', '.join(draft.tags) or '(none)'}", f"Photos: {len(urls)}"]
    if draft.warnings:
        lines += ["", "Warnings:"] + [f"- {w}" for w in draft.warnings]
    lines += ["", "To fix anything, edit the post in your Bear dashboard."]
    return "\n".join(lines)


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
                    bear = Bear()
                    bear.login(env("BEAR_EMAIL"), env("BEAR_PASSWORD"))
                report = handle(msg, bear)
                inbox.mark_seen(uid, flagged=True)
                send_mail(f"Posted: {subject}", report, in_reply_to=msg.get("Message-ID"))
                print("[ok] one reply processed")
            except Exception as e:  # always tell Khoa; never fail silently
                known = isinstance(e, (ComposeError, BearError))
                problem = str(e) if known else f"Unexpected {type(e).__name__}: {e}"
                send_mail(f"Not posted: {subject}",
                          f"Nothing was published.\n\nProblem: {problem}\n\n"
                          "Fix it and send the reply again.",
                          in_reply_to=msg.get("Message-ID"))
                print(f"[error] {type(e).__name__} (details emailed)", file=sys.stderr)
    finally:
        inbox.close()


if __name__ == "__main__":
    main()
