"""Offline tests: email parsing, polaroid HTML, photo cleaning, sender checks, and a
full reply -> post run against a fake Bear server. Run:  python -m pytest -q"""
import io
import json
import threading
from email.message import EmailMessage
from email.policy import default as default_policy
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from PIL import Image

import digest
import publish
from lib import bear as bear_mod
from lib import compose, images
from lib.mail_io import sender_is_trusted

ME = "khoa@example.com"
GOOD_AUTH = ("mx.google.com; dkim=pass header.i=@example.com header.s=s1; "
             "spf=pass smtp.mailfrom=khoa@example.com; dmarc=pass (p=NONE) header.from=example.com")


def jpeg_with_gps(w=3000, h=2000, orientation=6) -> bytes:
    im = Image.new("RGB", (w, h), (200, 50, 50))
    exif = Image.Exif()
    exif[0x0112] = orientation                      # rotate 90 on display
    exif[0x8825] = {1: "N", 2: (29.0, 37.0, 0.0)}   # GPS IFD
    exif[0x010F] = "Apple"
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def make_reply(body, photos=(), subject="Re: Daily prompt, Tue 25 Nov: #today-I-learned",
               sender=ME, auth=GOOD_AUTH, in_reply_to="<digest.2026-11-25.today-I-learned.ab12cd34@khoa-blog-bot>"):
    m = EmailMessage()
    m["From"] = f"Khoa Ly <{sender}>"
    m["To"] = "bot@gmail.com"
    m["Subject"] = subject
    m["Message-ID"] = "<reply1@example.com>"
    if in_reply_to:
        m["In-Reply-To"] = in_reply_to
    if auth:
        m["Authentication-Results"] = auth
    m.set_content(body)
    for name, data in photos:
        m.add_attachment(data, maintype="image", subtype="jpeg", filename=name)
    return message_from_bytes(m.as_bytes(), policy=default_policy)


QUOTED = """title: Why coffee grounds clump
tags: today-I-learned, coffee

Today I learned something about coffee. See https://example.com/grounds.

[photo: My espresso puck | A dense espresso puck on a wooden counter]

[photo: Wet grounds]
[photo: Dry grounds]

I like my coffee whole.

Sent from my iPhone

On Tue, Nov 25, 2026 at 7:05 AM Blog Bot <bot@gmail.com> wrote:
> Good morning, Khoa.
> TODAY'S PROMPT  #today-I-learned
"""


# --- compose -------------------------------------------------------------------------

def test_parse_strips_quote_signature_and_reads_header():
    d = compose.parse_reply(QUOTED, is_reply_to_digest=True, default_tags=["today-I-learned"])
    assert d.title == "Why coffee grounds clump"
    assert d.tags == ["today-I-learned", "coffee"]           # tags line overrides default
    assert d.link == "why-coffee-grounds-clump"
    assert "Sent from my iPhone" not in d.body and "Good morning" not in d.body
    assert "<https://example.com/grounds>." in d.body        # bare URL linked, period kept outside
    assert [len(g) for g in d.photo_groups] == [1, 2]         # adjacent markers share a row
    assert d.photo_groups[0][0] == ("My espresso puck", "A dense espresso puck on a wooden counter")


def test_default_tag_from_digest_when_no_tags_line():
    d = compose.parse_reply("title: Hi\n\nBody", is_reply_to_digest=True, default_tags=["AI"])
    assert d.tags == ["AI"]


def test_reply_to_digest_without_title_is_rejected():
    with pytest.raises(compose.ComposeError, match="No title"):
        compose.parse_reply("Just some text", subject="Re: Daily prompt", is_reply_to_digest=True)


def test_fresh_email_uses_subject_as_title():
    d = compose.parse_reply("Body text", subject="Phở in the rain", is_reply_to_digest=False)
    assert d.title == "Phở in the rain" and d.link == "pho-in-the-rain"


def test_marker_inside_sentence_is_rejected():
    with pytest.raises(compose.ComposeError, match="own line"):
        compose.parse_reply("title: T\n\nLook [photo: x] here")


def test_polaroid_html_matches_existing_posts_exactly():
    html = compose.polaroid_section([("https://cdn/x.webp", "Wild turkey roaming the street",
                                      "A wild turkey on the street of Cambridge")])
    assert html == (
        '<section class="tiny-photos">\n  <ul>\n    <li>\n'
        '      <p><img src="https://cdn/x.webp" alt="A wild turkey on the street of Cambridge"></p>\n'
        '      <span>Wild turkey roaming the street</span>\n    </li>\n  </ul>\n</section>')


def test_caption_is_html_escaped():
    html = compose.polaroid_section([("u", "Fish & <chips>", 'say "hi"')])
    assert "Fish &amp; &lt;chips&gt;" in html and 'alt="say &quot;hi&quot;"' in html


def test_too_few_photos_is_error_and_extra_photos_go_last():
    d = compose.parse_reply("title: T\n\n[photo: a]\n\ntext")
    with pytest.raises(compose.ComposeError, match="only 0 photos"):
        compose.match_photos(d, 0)
    d = compose.parse_reply("title: T\n\n[photo: a]\n\ntext")
    compose.match_photos(d, 3)
    assert [len(g) for g in d.photo_groups] == [1, 2] and d.warnings


def test_header_uses_crlf_for_bear():
    d = compose.parse_reply("title: T\ntags: a, b\n\nbody")
    assert compose.render_header(d, "2026-11-25 08:00") == \
        "title: T\r\nlink: t\r\npublished_date: 2026-11-25 08:00\r\ntags: a, b"


def test_format_flowed_is_joined():
    assert compose.decode_flowed("one long \nline\n\nnext") == "one long line\n\nnext"


# --- images ----------------------------------------------------------------------------

def test_prepare_removes_gps_rotates_and_resizes():
    out = images.prepare(jpeg_with_gps())
    im = Image.open(io.BytesIO(out))
    assert im.format == "JPEG"
    assert dict(im.getexif()) == {}                 # no EXIF at all, so no GPS
    assert "exif" not in im.info and "icc_profile" not in im.info
    assert im.size == (1200, 1800)                  # rotated to portrait, then 1200 wide


def test_prepare_handles_heic():
    from pillow_heif import from_pillow
    buf = io.BytesIO()
    from_pillow(Image.new("RGB", (800, 600), "blue")).save(buf, quality=80)
    assert Image.open(io.BytesIO(images.prepare(buf.getvalue()))).size == (800, 600)


# --- sender trust ------------------------------------------------------------------------

def test_trusted_sender():
    assert sender_is_trusted(make_reply("x"), ME)[0]


@pytest.mark.parametrize("kw", [
    {"sender": "someone@else.com"},
    {"auth": None},
    {"auth": "mx.google.com; dkim=fail; spf=softfail; dmarc=fail header.from=example.com"},
    {"auth": "evil.example; dmarc=pass header.from=example.com"},
])
def test_untrusted_senders_rejected(kw):
    assert not sender_is_trusted(make_reply("x", **kw), ME)[0]


def test_digest_tag_recovered_from_message_id_and_subject():
    assert publish.digest_tags(make_reply("x")) == (True, ["today-I-learned"])
    assert publish.digest_tags(make_reply("x", in_reply_to=None)) == (True, ["today-I-learned"])
    assert publish.digest_tags(make_reply("x", subject="Weekend notes", in_reply_to=None)) == (False, [])


# --- end to end against a fake Bear --------------------------------------------------------

class FakeBear(BaseHTTPRequestHandler):
    posts, uploads = [], []

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="text/html", headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        if self.path.startswith("/khoa/dashboard/posts/abc/"):
            post = FakeBear.posts[-1]
            slug = [l for l in post["header_content"].split("\r\n") if l.startswith("link:")][0][5:].strip()
            return self._send(200, f"<b>link:</b> {slug}<br>")
        self._send(200, '<input type="hidden" name="csrfmiddlewaretoken" value="tok123">',
                   headers={"Set-Cookie": "sessionid=s; Path=/"})

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        raw = self.rfile.read(length)
        if self.path == "/accounts/login/":
            return self._send(302, "", headers={"Location": "/dashboard/"})
        if self.path == "/khoa/dashboard/upload-image/":
            assert self.headers["X-CSRFToken"] == "tok123"
            FakeBear.uploads.append(raw)
            n = len(FakeBear.uploads)
            return self._send(200, json.dumps({"urls": [f"https://cdn.test/khoa/p{n}.webp"]}), "application/json")
        if self.path == "/khoa/dashboard/posts/new/":
            from urllib.parse import parse_qs
            form = {k: v[0] for k, v in parse_qs(raw.decode()).items()}
            FakeBear.posts.append(form)
            return self._send(302, "", headers={"Location": "/khoa/dashboard/posts/abc/"})


def test_full_reply_becomes_post(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), FakeBear)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(bear_mod, "BEAR_BASE", f"http://127.0.0.1:{server.server_port}")

    photos = [(f"IMG_{i}.jpg", jpeg_with_gps()) for i in range(3)]
    msg = make_reply(QUOTED, photos)
    b = bear_mod.Bear()
    b.login("e", "p")
    report = publish.handle(msg, b)
    server.shutdown()

    post = FakeBear.posts[-1]
    assert post["publish"] == "true"
    assert "title: Why coffee grounds clump" in post["header_content"]
    assert "tags: today-I-learned, coffee" in post["header_content"]
    body = post["body_content"]
    assert body.count('<section class="tiny-photos">') == 2
    assert body.index("p1.webp") < body.index("p2.webp") < body.index("p3.webp")
    assert "<span>Wet grounds</span>" in body and "Sent from my iPhone" not in body
    assert all(b"GPS" not in u and b"Apple" not in u for u in FakeBear.uploads)
    assert report.startswith("Published: https://khoaly.xyz/why-coffee-grounds-clump/")
    print("\n----- body sent to Bear -----\n" + body)


# --- digest ------------------------------------------------------------------------------

def test_digest_build_offline(monkeypatch):
    from datetime import datetime, timezone
    fake = {
        "ted": [{"source": "TED Talks Daily", "title": "Why intuition is the heart of music",
                 "link": "http://go.ted.com/x", "summary": "s", "published": datetime.now(timezone.utc)}],
        "science": [
            {"source": "Grist", "title": "Celebrity gossip", "link": "g1", "summary": "", "published": None},
            {"source": "Grist", "title": "Recycling plastic into fuel", "link": "g2",
             "summary": "circular carbon", "published": None}],
        "bear": [], "carnival": [],
    }
    monkeypatch.setattr(digest, "fetch", lambda name, url: next(
        v for k, v in fake.items() if any(u == url for _, u in digest.FEEDS[k])))
    now = datetime.now(timezone.utc)
    sci = digest.choose("science", seen=set(), now=now)
    assert sci[0]["title"] == "Recycling plastic into fuel"      # keyword ranking
    assert digest.choose("science", seen={"g2"}, now=now)[0]["link"] == "g1"
    text, html = digest.build("2026-11-25", "AI", "Prompt?", {"ted": fake["ted"], "science": sci})
    assert "Reply above this line" in text and "#AI" in text and "<h3>" in html
