"""Offline tests: email parsing, polaroid HTML, photo cleaning, sender checks, and a
full reply -> post run against a fake Bear server. Run:  python -m pytest -q"""
import io
import re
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


def test_post_fields_for_bear_api():
    d = compose.parse_reply("title: T\ntags: a, b\nmeta_description: Short summary\n\nbody")
    f = compose.post_fields(d, "body\n", "2026-11-25T08:00:00-06:00", publish=True)
    assert f == {"title": "T", "content": "body\n", "slug": "t", "publish": True,
                 "published_date": "2026-11-25T08:00:00-06:00", "tags": ["a", "b"],
                 "discoverable": True, "meta_description": "Short summary"}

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

class FakeBearAPI(BaseHTTPRequestHandler):
    """Mimics docs.bearblog.dev/api: Bearer key, POST media/ (multipart) and POST post/ (JSON)."""
    posts, uploads, auth = [], [], []

    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        FakeBearAPI.auth.append(self.headers.get("Authorization"))
        if self.headers.get("Authorization") != "Bearer good-key":
            return self._json(401, {"error": "Unauthorized"})
        if self.path == "/khoa/api/v1/media/":
            assert self.headers["Content-Type"].startswith("multipart/form-data")
            assert b'name="file"' in raw
            FakeBearAPI.uploads.append(raw)
            n = len(FakeBearAPI.uploads)
            return self._json(200, {"id": n, "url": f"https://cdn.test/khoa/p{n}.webp", "name": f"p{n}.webp"})
        if self.path == "/khoa/api/v1/post/":
            fields = json.loads(raw)
            FakeBearAPI.posts.append(fields)
            return self._json(200, {"uid": "abc", "url": f"https://khoaly.xyz/{fields['slug']}/", **fields})
        self._json(404, {"error": "Not found"})


@pytest.fixture
def fake_api(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), FakeBearAPI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(bear_mod, "BEAR_BASE", f"http://127.0.0.1:{server.server_port}")
    yield
    server.shutdown()


def test_full_reply_becomes_post(fake_api):
    photos = [(f"IMG_{i}.jpg", jpeg_with_gps()) for i in range(3)]
    report, html = publish.handle(make_reply(QUOTED, photos), bear_mod.Bear("good-key"))

    post = FakeBearAPI.posts[-1]
    assert post["publish"] is True and post["title"] == "Why coffee grounds clump"
    assert post["tags"] == ["today-I-learned", "coffee"] and post["slug"] == "why-coffee-grounds-clump"
    assert re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$", post["published_date"])
    body = post["content"]
    assert body.count('<section class="tiny-photos">') == 2
    assert body.index("p1.webp") < body.index("p2.webp") < body.index("p3.webp")
    assert "<span>Wet grounds</span>" in body and "Sent from my iPhone" not in body
    assert all(b"GPS" not in u and b"Apple" not in u for u in FakeBearAPI.uploads)
    assert report.startswith("Published: https://khoaly.xyz/why-coffee-grounds-clump/")


def test_bad_api_key_gives_clear_error(fake_api):
    with pytest.raises(bear_mod.BearError, match="BEAR_API_KEY"):
        publish.handle(make_reply("title: T\n\nbody"), bear_mod.Bear("wrong"))


# --- digest ------------------------------------------------------------------------------

from datetime import datetime, timezone

NOW = datetime(2026, 11, 29, 7, 5, tzinfo=timezone.utc)


def item(source, title, link, summary="", order=0, published=None):
    return {"source": source, "title": title, "link": link, "summary": summary,
            "published": published, "order": order}


FAKE = {
    "ted": [item("TED Talks Daily", "Want to be happy? Be grateful | David Steindl-Rast", "https://audiocollective.ted.com/", published=NOW),
            item("TED Talks Daily", "How to weave a cultural legacy | Cohen Bradley (re-release)", "https://audiocollective.ted.com/", published=NOW)],
    "science": [item("Grist", "Food prices and sustainability", "g1", "sustainable food"),
                item("Grist", "Recycling plastic into fuel", "g2", "circular carbon"),
                item("Grist", "Carbon capture in Texas", "g3", "co2 capture"),
                item("Quanta Magazine", "Dark matter hunt", "q1", "")],
    "bear": [item("Bear Discover", "AI needs a coffee", "b1")],
    "carnival": [item("IndieWeb Carnival", "", "c1", "This month's prompt is Where you at? Hosted by someone.", order=0),
                 item("IndieWeb Carnival", "", "c0", "Last month's prompt.", order=1)],
}


@pytest.fixture
def fake_feeds(monkeypatch):
    def fetch(name, url):
        kind = next(k for k, feeds in digest.FEEDS.items() if any(u == url for _, u in feeds))
        return [dict(i) for i in FAKE[kind] if i["source"] == name or kind != "science" or
                (name, i["source"]) in {("Grist", "Grist"), ("Quanta Magazine", "Quanta Magazine")}]
    monkeypatch.setattr(digest, "fetch", fetch)
    monkeypatch.setenv("BOT_EMAIL", "bot@example.com")


def test_science_caps_two_per_source(fake_feeds):
    picks = digest.choose("science", seen=set())
    assert [p["source"] for p in picks].count("Grist") == 2
    assert any(p["source"] == "Quanta Magazine" for p in picks)


def test_ted_links_are_unique_and_survive_dedup(fake_feeds):
    first = digest.choose("ted", seen=set())
    assert len({p["link"] for p in first}) == 2
    assert all(p["link"].startswith("https://www.ted.com/search?q=") for p in first)
    assert "re-release" not in first[1]["link"]
    seen = {first[0]["link"]}
    assert [p["link"] for p in digest.choose("ted", seen)] == [first[1]["link"]]


def test_carnival_title_from_text_and_shown_once(fake_feeds):
    c = digest.choose("carnival", seen=set())
    assert c[0]["title"].startswith("This month's prompt is Where you at?")
    assert digest.choose("carnival", seen={"c1"}) == []        # never falls back to an older theme


def test_rotation_two_sections_per_day(fake_feeds):
    kinds = []
    for d in range(3):
        from datetime import timedelta
        now = NOW + timedelta(days=d)
        *_, sections = digest.build(now, {"seen_links": ["c1"]})
        kinds.append(tuple(k for k, v in sections.items() if v))
    assert sorted(kinds) == sorted(digest.ROTATION) and all(len(k) == 2 for k in kinds)


def test_split_prompt():
    assert digest.split_prompt("One? Two three.") == ("One?", "Two three.")
    assert digest.split_prompt("Only one sentence?") == ("Only one sentence?", "")


def test_email_html_brand_button_and_no_tracking(fake_feeds):
    _, subject, text, html, _ = digest.build(NOW, {"seen_links": []})
    assert "KhoaLy.Convo" in html and "Khoa Ly<" not in html
    assert "mailto:bot@example.com?subject=Re%3A%20Daily%20prompt" in html
    assert "emltrk" not in html and "MillerKnoll" not in html and "pardot" not in html
    assert "Reply above this line" in text
    assert publish.SUBJECT_TAG_RE.search("Re: " + subject)      # the button's subject still tags the post


def test_button_text_stays_light_in_gmail():
    """Gmail showed dark text on the black button; the label must carry its own color."""
    from lib import email_template as t
    html = t.render(date_label="d", tag="AI", headline="H?", subline="", sections={},
                    bot_email="b@example.com", subject="Daily prompt, x: #AI")
    assert f'<span class="button-label" style="color:{t.PAPER};' in html
    assert "u + #body a" not in html and "#MessageViewBody a" not in html
    assert f"a {{ color:{t.INK} !important" not in html


def test_outgoing_mail_is_7bit_clean_and_dated(monkeypatch):
    """A digest bounced with 550 5.7.30 (DKIM did not pass). Outgoing mail must have a
    Date header and an all-ASCII, short-line body so nothing is re-encoded after signing."""
    import smtplib
    from lib import mail_io
    sent = {}

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def login(self, *a): pass
        def send_message(self, msg): sent["raw"] = msg.as_bytes(); sent["msg"] = msg

    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.delenv("CF_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CF_API_TOKEN", raising=False)
    for k, v in {"BOT_EMAIL": "bot@gmail.com", "BOT_APP_PASSWORD": "x", "MY_EMAIL": "me@gmail.com"}.items():
        monkeypatch.setenv(k, v)
    mail_io.send_mail("Daily prompt", "TED Talks Daily  ·  month’s café", "<p>month’s · café</p>")
    raw = sent["raw"]
    assert sent["msg"]["Date"]
    assert all(b < 128 for b in raw)                                   # 7-bit clean
    assert max(len(line) for line in raw.split(b"\n")) <= 78 + 2
    assert [p["Content-Transfer-Encoding"] for p in sent["msg"].iter_parts()] == ["quoted-printable"] * 2


def test_new_message_id_domain_still_tags_replies():
    m = make_reply("x", subject="Weekend notes", in_reply_to="<digest.2026-11-29.AI.0a1b2c3d@khoaly.xyz>")
    assert publish.digest_tags(m) == (True, ["AI"])


# --- Cloudflare sending -----------------------------------------------------------

class FakeResp:
    def __init__(self, code, body):
        self.status_code, self._body = code, body

    def json(self):
        return self._body


OK = {"success": True, "errors": [], "result": {"message_id": "<cf@khoaly.xyz>", "delivered": ["me@gmail.com"],
                                                  "permanent_bounces": [], "queued": []}}


@pytest.fixture
def cf_env(monkeypatch):
    for k, v in {"BOT_EMAIL": "khoaly.convo@gmail.com", "BOT_APP_PASSWORD": "x", "MY_EMAIL": "me@gmail.com",
                 "SENDER_EMAIL": "convo@khoaly.xyz", "CF_ACCOUNT_ID": "acc123", "CF_API_TOKEN": "tok"}.items():
        monkeypatch.setenv(k, v)


def test_cloudflare_payload(monkeypatch, cf_env):
    from lib import mail_io
    calls = []
    monkeypatch.setattr(mail_io.requests, "post", lambda url, **kw: calls.append((url, kw)) or FakeResp(200, OK))
    mid = mail_io.send_mail("Posted: x", "text", "<p>html</p>", msg_id="<ignored@khoaly.xyz>", in_reply_to="<r@gmail.com>")
    url, kw = calls[0]
    body = kw["json"]
    assert url == "https://api.cloudflare.com/client/v4/accounts/acc123/email/sending/send"
    assert kw["headers"]["Authorization"] == "Bearer tok"
    assert body["from"] == {"address": "convo@khoaly.xyz", "name": "KhoaLy.Convo"}
    assert body["to"] == "me@gmail.com" and body["reply_to"] == "khoaly.convo@gmail.com"
    assert body["headers"] == {"In-Reply-To": "<r@gmail.com>", "References": "<r@gmail.com>"}
    # Cloudflare rejects platform-controlled headers, so none may be sent.
    assert not {"Date", "Message-ID", "MIME-Version"} & set(body.get("headers", {}))
    assert mid == "<cf@khoaly.xyz>"


def test_cloudflare_retries_plain_from_on_schema_error(monkeypatch, cf_env):
    from lib import mail_io
    replies = [FakeResp(400, {"success": False, "errors": [{"code": 10001}]}), FakeResp(200, OK)]
    sent = []
    monkeypatch.setattr(mail_io.requests, "post", lambda url, **kw: sent.append(dict(kw["json"])) or replies.pop(0))
    mail_io.send_mail("s", "t")
    assert sent[1]["from"] == "convo@khoaly.xyz"


def test_cloudflare_failure_falls_back_to_gmail(monkeypatch, cf_env):
    from lib import mail_io
    import smtplib
    used = {}

    class FakeSMTP:
        def __init__(self, *a, **k): used["gmail"] = True
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def login(self, *a): pass
        def send_message(self, msg): pass

    monkeypatch.setattr(mail_io.requests, "post", lambda url, **kw: FakeResp(429, {"success": False, "errors": [{"code": 10004}]}))
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    mail_io.send_mail("s", "t")
    assert used.get("gmail")


def test_reply_to_cloudflare_digest_is_tagged_by_subject():
    """Cloudflare sets its own Message-ID, so replies are tagged from the subject line."""
    m = make_reply("x", subject="Re: Daily prompt, Sun 29 Nov: #vietnam", in_reply_to="<abc@cloudflare.net>")
    assert publish.digest_tags(m) == (True, ["vietnam"])


def test_missing_secret_is_a_catchable_error(monkeypatch):
    """A deleted secret crashed publish.py with SystemExit and no email; it must be an Exception."""
    from lib import mail_io
    monkeypatch.delenv("BEAR_API_KEY", raising=False)
    with pytest.raises(Exception, match="BEAR_API_KEY is not set"):
        mail_io.env("BEAR_API_KEY")
    assert issubclass(mail_io.ConfigError, Exception)


# --- Gmail pasted photos and the post footer ---------------------------------------

def _render(text, n_photos, footer=""):
    d = compose.parse_reply(text)
    compose.match_photos(d, n_photos)
    return d, compose.render_body(d, [f"u{i}" for i in range(1, n_photos + 1)], footer)


def test_gmail_pasted_photo_goes_where_it_was_pasted():
    d, body = _render("title: T\n\nBefore the photo.\n\n[image: image.png]\n\nAfter the photo.", 1)
    assert "[image:" not in body and not d.warnings[:0]
    assert body.index("Before") < body.index('src="u1"') < body.index("After")
    assert body.count("tiny-photos") == 1                     # not added a second time at the end


def test_own_markers_win_over_gmail_marks():
    text = "title: T\n\n[image: image.png]\n[photo: My caption]\n\nText."
    d, body = _render(text, 1)
    assert "[image:" not in body and "<span>My caption</span>" in body and body.count("<li>") == 1


def test_mixed_markers_fill_in_order():
    d, body = _render("title: T\n\n[photo: First]\n\nMiddle\n\n[image: image.png]", 2)
    assert body.index("First") < body.index("Middle") < body.index('src="u2"')


def test_gmail_mark_inside_a_sentence():
    d, body = _render("title: T\n\nLook at this [image: image.png] view.", 1)
    assert "[image:" not in body and "Look at this" in body and 'src="u1"' in body


def test_footer_added_once_with_bear_variable_intact():
    from config import POST_FOOTER
    _, body = _render("title: T\n\nBody.", 0, POST_FOOTER)
    assert body.rstrip().endswith(
        '<div class="reply-email">\n'
        '  <a href="mailto:hello@khoaly.xyz?subject=Re:%20{{ post_title }}">Reply to this post</a>\n'
        '</div>')
    assert "___" not in body
    _, again = _render("title: T\n\nBody.\n\n" + POST_FOOTER, 0, POST_FOOTER)
    assert again.count("reply-email") == 1


def test_published_post_gets_footer(fake_api):
    publish.handle(make_reply("title: T\n\nbody"), bear_mod.Bear("good-key"))
    assert FakeBearAPI.posts[-1]["content"].rstrip().endswith("</div>")
    assert "{{ post_title }}" in FakeBearAPI.posts[-1]["content"]


def test_gmail_style_email_with_pasted_photo(fake_api):
    """multipart/related with an inline image, as Gmail sends a photo pasted into the body."""
    m = EmailMessage()
    m["From"], m["To"] = f"Khoa <{ME}>", "bot@gmail.com"
    m["Subject"] = "Re: Daily prompt, Sat 28 Nov: #photography"
    m["Authentication-Results"] = GOOD_AUTH
    m.set_content("title: Weekend walk\n\nI walked downtown.\n\n[image: image.png]\n\nThe end.\n")
    m.add_alternative('<div>I walked downtown.</div><img src="cid:ii_1">', subtype="html")
    m.get_payload()[1].add_related(jpeg_with_gps(), maintype="image", subtype="jpeg",
                                   cid="<ii_1>", filename="image.png", disposition="inline")
    msg = message_from_bytes(m.as_bytes(), policy=default_policy)
    report, _ = publish.handle(msg, bear_mod.Bear("good-key"))
    body = FakeBearAPI.posts[-1]["content"]
    assert "[image:" not in body and body.count("<li>") == 1
    assert body.index("downtown") < body.index("tiny-photos") < body.index("The end")
    assert FakeBearAPI.posts[-1]["tags"] == ["photography"] and "Worth a look" in report  # no caption warning



# --- discoverable and styled confirmation emails -----------------------------------

def test_discoverable_default_true_and_opt_out():
    assert compose.parse_reply("title: T\n\nb").discoverable is True
    assert compose.parse_reply("title: T\ndiscoverable: false\n\nb").discoverable is False
    assert compose.parse_reply("title: T\ndiscoverable: no\n\nb").discoverable is False
    d = compose.parse_reply("title: T\ndiscoverable: false\n\nbody")
    assert "discoverable" not in d.body
    assert compose.post_fields(d, "b", "2026-11-28T15:00:00-06:00")["discoverable"] is False


def test_published_email_is_styled_with_links(fake_api):
    text, html = publish.handle(make_reply("title: Weekend walk\n\nbody"), bear_mod.Bear("good-key"))
    assert FakeBearAPI.posts[-1]["discoverable"] is True
    assert "KhoaLy.Convo" in html and "Weekend walk" in html and "View post" in html
    assert "https://khoaly.xyz/weekend-walk/" in html
    assert "/khoa/dashboard/posts/abc/" in html and "Edit in Bear" in html
    assert "Listed" in html and "Discover feed: listed" in text
    assert "button-label" in html                      # same Gmail-safe button as the digest


def test_not_posted_email_is_styled():
    text, html = publish.not_posted_email("Re: Daily prompt", "No title. Add a first line like:  title: X")
    assert "Not published" in html and "No title." in html and "Re: Daily prompt" in html
    assert text.startswith("Nothing was published.")
