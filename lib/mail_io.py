"""Gmail IMAP/SMTP helpers and sender verification.

The bot account needs 2-Step Verification and a Google App Password.
"""
import email
import imaplib
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.policy import default as default_policy
from email.utils import formatdate, make_msgid, parseaddr

IMAP_HOST = "imap.gmail.com"
SMTP_HOST = "smtp.gmail.com"


def env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"Missing required environment variable: {name}")
    return value


# --- Sending -----------------------------------------------------------------

def send_mail(subject: str, text: str, html: str | None = None, *,
              msg_id: str | None = None, in_reply_to: str | None = None) -> str:
    bot, password, me = env("BOT_EMAIL"), env("BOT_APP_PASSWORD"), env("MY_EMAIL")
    msg = EmailMessage()
    msg["From"] = f"KhoaLy.Convo <{bot}>"
    msg["To"] = me
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)      # required header; never leave it for servers to add
    msg["Message-ID"] = msg_id or make_msgid(domain="khoa-blog-bot")
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    # Quoted-printable keeps every line 7-bit ASCII and short, so no server along
    # the way re-encodes the body after Gmail has DKIM-signed it.
    msg.set_content(text, cte="quoted-printable")
    if html:
        msg.add_alternative(html, subtype="html", cte="quoted-printable")
    with smtplib.SMTP_SSL(SMTP_HOST, 465, context=ssl.create_default_context()) as s:
        s.login(bot, password)
        s.send_message(msg)
    return msg["Message-ID"]


# --- Receiving ---------------------------------------------------------------

class Inbox:
    def __init__(self):
        self.imap = imaplib.IMAP4_SSL(IMAP_HOST)
        self.imap.login(env("BOT_EMAIL"), env("BOT_APP_PASSWORD"))
        self.imap.select("INBOX")

    def unseen(self):
        """Yield (uid, EmailMessage) for unread mail, without marking it read."""
        typ, data = self.imap.uid("search", None, "UNSEEN")
        for uid in (data[0] or b"").split():
            typ, parts = self.imap.uid("fetch", uid, "(BODY.PEEK[])")
            raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
            if raw:
                yield uid, email.message_from_bytes(raw, policy=default_policy)

    def mark_seen(self, uid, flagged: bool = False):
        self.imap.uid("store", uid, "+FLAGS", r"(\Seen)")
        if flagged:
            self.imap.uid("store", uid, "+FLAGS", r"(\Flagged)")

    def close(self):
        try:
            self.imap.logout()
        except Exception:
            pass


# --- Sender verification -------------------------------------------------------

def sender_is_trusted(msg, my_email: str) -> tuple[bool, str]:
    """True only if From is my_email AND Gmail's own check says DMARC or aligned DKIM passed.

    Gmail prepends its Authentication-Results header, so the first one is the
    one Gmail wrote; anything below it could have been forged by the sender.
    """
    _, addr = parseaddr(str(msg.get("From", "")))
    if addr.lower() != my_email.lower():
        return False, f"sender {addr or '(none)'} is not the allowed address"

    results = msg.get_all("Authentication-Results") or []
    if not results:
        return False, "no Authentication-Results header"
    top = str(results[0]).lower()
    if not top.strip().startswith("mx.google.com"):
        return False, "top Authentication-Results header is not from Gmail"

    domain = addr.split("@")[-1].lower()
    if re.search(rf"dmarc=pass\b[^;]*header\.from={re.escape(domain)}\b", top):
        return True, "dmarc=pass"
    if re.search(rf"dkim=pass\b[^;]*header\.i=@?([\w.-]*\.)?{re.escape(domain)}\b", top):
        return True, "dkim=pass"
    return False, "DMARC/DKIM did not pass"
