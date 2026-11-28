"""Mail helpers: sending (Cloudflare Email Service, Gmail SMTP fallback),
reading the bot's Gmail inbox over IMAP, and sender verification.

Sending: when CF_ACCOUNT_ID and CF_API_TOKEN are set, mail goes out through
Cloudflare Email Service from SENDER_EMAIL (e.g. convo@khoaly.xyz), signed with
khoaly.xyz's own DKIM key. Replies go to the bot's Gmail inbox via Reply-To.
Gmail SMTP is used only if Cloudflare is not configured, or as a last resort if
the Cloudflare request fails. Gmail did not sign every submission from GitHub's
servers, which caused 550 5.7.30 bounces.

Reading: the bot account needs 2-Step Verification and a Google App Password.
"""
import email
import imaplib
import os
import re
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.policy import default as default_policy
from email.utils import formatdate, make_msgid, parseaddr

import requests

IMAP_HOST = "imap.gmail.com"
CF_SEND_URL = "https://api.cloudflare.com/client/v4/accounts/{account}/email/sending/send"
SENDER_NAME = "KhoaLy.Convo"
SMTP_HOST = "smtp.gmail.com"


class ConfigError(RuntimeError):
    """A required GitHub secret is missing. A normal Exception (not SystemExit), so the
    publish loop can catch it and email a "Not posted" message instead of dying silently."""


def env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"The GitHub secret {name} is not set (repo Settings -> Secrets -> Actions).")
    return value


# --- Sending -----------------------------------------------------------------

class SendError(RuntimeError):
    pass


def send_mail(subject: str, text: str, html: str | None = None, *,
              msg_id: str | None = None, in_reply_to: str | None = None) -> str:
    """Send one email to MY_EMAIL. Returns the Message-ID the sending service reports."""
    if os.environ.get("CF_ACCOUNT_ID", "").strip() and os.environ.get("CF_API_TOKEN", "").strip():
        try:
            return _send_cloudflare(subject, text, html, in_reply_to=in_reply_to)
        except Exception as e:  # deliver something rather than nothing
            print(f"[warn] Cloudflare send failed ({type(e).__name__}); falling back to Gmail SMTP",
                  file=sys.stderr)
    return _send_gmail(subject, text, html, msg_id=msg_id, in_reply_to=in_reply_to)


def _send_cloudflare(subject, text, html, *, in_reply_to=None) -> str:
    """Cloudflare sets Date, Message-ID and the MIME structure itself, so they are not sent.
    Only allowlisted headers (In-Reply-To, References) are passed."""
    sender = env("SENDER_EMAIL")
    payload = {
        "to": env("MY_EMAIL"),
        "from": {"address": sender, "name": SENDER_NAME},
        "reply_to": env("BOT_EMAIL"),          # replies land in the bot's Gmail inbox
        "subject": subject,
        "text": text,
    }
    if html:
        payload["html"] = html
    if in_reply_to:
        payload["headers"] = {"In-Reply-To": in_reply_to, "References": in_reply_to}

    url = CF_SEND_URL.format(account=env("CF_ACCOUNT_ID"))
    headers = {"Authorization": f"Bearer {env('CF_API_TOKEN')}"}
    r = requests.post(url, json=payload, headers=headers, timeout=30)
    body = _json(r)
    if _schema_error(r, body) and isinstance(payload["from"], dict):
        # The docs only show "from" as a plain address; retry that way if the named form is refused.
        payload["from"] = sender
        r = requests.post(url, json=payload, headers=headers, timeout=30)
        body = _json(r)
    if r.status_code != 200 or not body.get("success"):
        codes = [e.get("code") for e in body.get("errors") or []]
        raise SendError(f"Cloudflare send failed: HTTP {r.status_code}, codes {codes}")
    result = body.get("result") or {}
    if result.get("permanent_bounces"):
        raise SendError("Cloudflare reported a permanent bounce for the recipient")
    return result.get("message_id", "")


def _json(r) -> dict:
    try:
        return r.json() or {}
    except ValueError:
        return {}


def _schema_error(r, body) -> bool:
    return r.status_code == 400 and any(e.get("code") == 10001 for e in body.get("errors") or [])


def _send_gmail(subject, text, html, *, msg_id=None, in_reply_to=None) -> str:
    bot, password, me = env("BOT_EMAIL"), env("BOT_APP_PASSWORD"), env("MY_EMAIL")
    msg = EmailMessage()
    msg["From"] = f"{SENDER_NAME} <{bot}>"
    msg["To"] = me
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)      # required header; never leave it for servers to add
    msg["Message-ID"] = msg_id or make_msgid(domain="khoaly.xyz")
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    # Quoted-printable keeps every line 7-bit ASCII and short.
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
