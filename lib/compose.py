"""Turn an email reply into a Bear Blog post: header, markdown body, photo slots.

Pure functions only (no network), so everything here is unit-tested.

Reply format:

    title: My post title          <- required (or use the email subject on a new email)
    tags: AI, whatever            <- optional; overrides the digest's tag
    link: custom-slug             <- optional
    discoverable: false           <- optional; keeps this post off Bear's Discover feed

    Your text, in your own words.

    [photo: Wild turkey roaming the street]
    [photo: Caption | Longer alt text for screen readers]

    More text.

Attachments fill the [photo: ...] markers in the order they were attached.
Markers on consecutive lines share one polaroid row; a blank line starts a new row.
"""
import html
import re
import unicodedata
from dataclasses import dataclass, field

HEADER_KEYS = {"title", "tags", "link", "meta_description", "lang", "discoverable"}   # Bear API field names
MARKER_RE = re.compile(r"\[photo(?::\s*([^\]]*))?\]", re.IGNORECASE)
# Gmail's plain-text stand-in for a photo pasted into the body of an email.
INLINE_RE = re.compile(r"\[image:[^\]]*\]", re.IGNORECASE)
REPLY_CUT_PATTERNS = [
    re.compile(r"^-{2,}\s*Reply above this line\s*-{2,}\s*$", re.I | re.M),
    re.compile(r"^On [^\n]*(\n[^\n]*)?wrote:\s*$", re.M),          # Gmail / Apple Mail
    re.compile(r"^Le [^\n]*(\n[^\n]*)?a écrit\s*:\s*$", re.M),     # French clients
    re.compile(r"^Vào [^\n]*(\n[^\n]*)?đã viết:\s*$", re.M),       # Vietnamese clients
    re.compile(r"^-{3,}\s*Original Message\s*-{3,}", re.I | re.M),
    re.compile(r"^_{10,}\s*$\n^From:", re.M),                        # Outlook
    re.compile(r"^--\s*$", re.M),                                    # signature delimiter
    re.compile(r"^Sent from my \w+", re.M),
    re.compile(r"^Get Outlook for \w+", re.M),
]
BARE_URL_RE = re.compile(r"(?<![(<\"'=\]])\bhttps?://[^\s<>()\[\]]+")


@dataclass
class Draft:
    title: str = ""
    tags: list[str] = field(default_factory=list)
    link: str = ""
    discoverable: bool = True          # listed on Bear's Discover feed unless "discoverable: false"
    extra_header: dict = field(default_factory=dict)
    body: str = ""                     # markdown with {{PHOTO_GROUP_n}} placeholders
    photo_groups: list = field(default_factory=list)   # [[(caption, alt), ...], ...]
    inline_slots: list = field(default_factory=list)   # (group, index) of Gmail [image: ...] slots
    warnings: list[str] = field(default_factory=list)

    @property
    def photo_count(self) -> int:
        return sum(len(g) for g in self.photo_groups)


class ComposeError(ValueError):
    pass


# --- Text cleanup --------------------------------------------------------------

def decode_flowed(text: str, delsp: bool = False) -> str:
    """RFC 3676 format=flowed: a line ending in a space continues on the next line."""
    out, buf = [], ""
    for line in text.split("\n"):
        if line.startswith(" "):           # space-stuffing
            line = line[1:]
        if line.endswith(" ") and line.strip() and line.strip() != "--":
            buf += line[:-1] if delsp else line
        else:
            out.append(buf + line)
            buf = ""
    if buf:
        out.append(buf)
    return "\n".join(out)


def strip_quoted(text: str) -> str:
    """Keep only what you typed: drop the quoted digest, '>' lines and signatures."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    cut = len(text)
    for pat in REPLY_CUT_PATTERNS:
        m = pat.search(text)
        if m:
            cut = min(cut, m.start())
    text = text[:cut]
    lines = [ln for ln in text.split("\n") if not ln.lstrip().startswith(">")]
    return "\n".join(lines).strip()


def autolink(text: str) -> str:
    """Bear's markdown does not link bare URLs, so wrap them as <https://...>."""
    def repl(m):
        url = m.group(0)
        trail = ""
        while url and url[-1] in ".,;:!?'\"":
            trail = url[-1] + trail
            url = url[:-1]
        return f"<{url}>{trail}"
    return BARE_URL_RE.sub(repl, text)


def slugify(value: str) -> str:
    """Same rule as Django's slugify, which Bear uses (Phở -> pho)."""
    value = unicodedata.normalize("NFKD", value.replace("đ", "d").replace("Đ", "D"))
    value = value.encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^\w\s-]", "", value.lower())
    return re.sub(r"[-\s]+", "-", value).strip("-_")


def clean_subject(subject: str) -> str:
    return re.sub(r"^\s*((re|fwd?|aw|tr)\s*:\s*)+", "", subject or "", flags=re.I).strip()


# --- Main parse ----------------------------------------------------------------

def parse_reply(text: str, *, subject: str = "", is_reply_to_digest: bool = False,
                default_tags: list[str] | None = None) -> Draft:
    draft = Draft()
    text = strip_quoted(text)

    # 1. Header lines at the top ("key: value"), blank lines before them allowed.
    lines = text.split("\n")
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    while i < len(lines):
        m = re.match(r"^\s*([A-Za-z_]+)\s*:\s*(.*)$", lines[i])
        if not m or m.group(1).lower() not in HEADER_KEYS:
            break
        key, value = m.group(1).lower(), m.group(2).strip()
        if key == "title":
            draft.title = value
        elif key == "tags":
            draft.tags = [t.strip().lstrip("#") for t in value.split(",") if t.strip()]
        elif key == "link":
            draft.link = slugify(value)
        elif key == "discoverable":
            draft.discoverable = value.strip().lower() not in ("false", "no", "off", "0")
        else:
            draft.extra_header[key] = value
        i += 1
    body = "\n".join(lines[i:]).strip()

    # 2. Title: header line, else the subject of a fresh (non-digest) email.
    if not draft.title and not is_reply_to_digest:
        draft.title = clean_subject(subject)
    if not draft.title:
        raise ComposeError("No title. Add a first line like:  title: My post title")
    if not body:
        raise ComposeError("The post body is empty.")
    if not draft.tags:
        draft.tags = list(default_tags or [])
    if not draft.link:
        draft.link = slugify(draft.title)

    # 3. Links, then photo markers -> placeholders, grouping adjacent markers.
    body = autolink(body)
    draft.body, draft.photo_groups, draft.inline_slots = _extract_photo_groups(body)
    return draft


def _extract_photo_groups(body: str):
    """Replace runs of photo markers with {{PHOTO_GROUP_n}} placeholders.

    Two kinds of marker: your own [photo: caption], and Gmail's [image: name], which
    Gmail writes where a photo was pasted into the body. Markers on consecutive lines
    share one polaroid row.
    """
    groups, out, current, inline = [], [], None, []

    def slot(caption_alt, is_inline):
        nonlocal current
        if current is None:
            current = []
            groups.append(current)
            out.append(f"{{{{PHOTO_GROUP_{len(groups) - 1}}}}}")
        if is_inline:
            inline.append((len(groups) - 1, len(current)))
        current.append(caption_alt)

    for line in body.split("\n"):
        stripped = line.strip()
        tokens = sorted(
            [(m.start(), _caption_alt(m.group(1)), False) for m in MARKER_RE.finditer(stripped)] +
            [(m.start(), ("", ""), True) for m in INLINE_RE.finditer(stripped)])
        text = INLINE_RE.sub("", MARKER_RE.sub("", stripped)).strip()
        if tokens and not text:
            for _, caption_alt, is_inline in tokens:
                slot(caption_alt, is_inline)
            continue
        if MARKER_RE.search(stripped):      # [photo: ...] mixed into a sentence
            raise ComposeError(
                f"Put each [photo: ...] marker on its own line. Found one inside: \"{stripped[:60]}\"")
        if current is not None:
            out.append("")
        current = None
        if INLINE_RE.search(stripped):      # Gmail put a pasted photo mid-sentence: text, then photo
            out.append(INLINE_RE.sub("", line).rstrip())
            for _ in INLINE_RE.finditer(stripped):
                slot(("", ""), True)
            current = None
            out.append("")
            continue
        out.append(line)
    return "\n".join(out).strip(), groups, inline


def _caption_alt(raw: str | None) -> tuple[str, str]:
    raw = (raw or "").strip()
    if "|" in raw:
        caption, alt = (p.strip() for p in raw.split("|", 1))
    else:
        caption = alt = raw
    return caption, alt


# --- Rendering -------------------------------------------------------------------

def polaroid_section(photos: list[tuple[str, str, str]]) -> str:
    """photos: [(url, caption, alt)] -> the exact HTML your .tiny-photos CSS expects."""
    items = []
    for url, caption, alt in photos:
        span = f"\n      <span>{html.escape(caption)}</span>" if caption else ""
        items.append(
            "    <li>\n"
            f'      <p><img src="{html.escape(url, quote=True)}" alt="{html.escape(alt, quote=True)}"></p>'
            f"{span}\n"
            "    </li>")
    return '<section class="tiny-photos">\n  <ul>\n' + "\n".join(items) + "\n  </ul>\n</section>"


def render_body(draft: Draft, urls: list[str], footer: str = "") -> str:
    if len(urls) != draft.photo_count:
        raise ComposeError(f"{draft.photo_count} photo markers but {len(urls)} uploaded photos")
    body, k = draft.body, 0
    for n, group in enumerate(draft.photo_groups):
        photos = []
        for caption, alt in group:
            photos.append((urls[k], caption, alt))
            k += 1
        html_block = "\n" + polaroid_section(photos) + "\n" if photos else ""
        body = body.replace(f"{{{{PHOTO_GROUP_{n}}}}}", html_block)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    if footer and footer.strip() not in body:
        body += "\n\n" + footer.strip()
    return body + "\n"


def post_fields(draft: Draft, body: str, published_date: str, publish: bool = True) -> dict:
    """Fields for Bear's API (POST post/). published_date is ISO 8601 with a timezone."""
    fields = {
        "title": draft.title[:200],          # Bear's limit
        "content": body,
        "slug": draft.link,
        "publish": publish,
        "published_date": published_date,
        "tags": draft.tags,
        "discoverable": draft.discoverable,
    }
    for key, value in draft.extra_header.items():   # meta_description, lang
        if value:
            fields[key] = value
    return fields


def match_photos(draft: Draft, n_attachments: int) -> None:
    """Reconcile markers with attachments. Extra photos go in a final row; too few is an error.

    Gmail [image: ...] slots count only when they are needed: if your [photo: ...] markers
    alone match the number of photos, Gmail's slots are dropped (your markers decide the
    placement and captions). If both kinds together match, both are used, in order.
    """
    own = draft.photo_count - len(draft.inline_slots)
    if draft.inline_slots and own + len(draft.inline_slots) != n_attachments:
        drop = set(draft.inline_slots)
        draft.photo_groups = [[ca for i, ca in enumerate(g) if (n, i) not in drop]
                              for n, g in enumerate(draft.photo_groups)]
        draft.inline_slots = []
    if n_attachments < draft.photo_count:
        raise ComposeError(
            f"Your reply has {draft.photo_count} [photo] markers but only {n_attachments} photos attached.")
    extra = n_attachments - draft.photo_count
    if extra:
        draft.photo_groups.append([("", "")] * extra)
        draft.body += f"\n\n{{{{PHOTO_GROUP_{len(draft.photo_groups) - 1}}}}}"
        draft.warnings.append(
            f"{extra} photo(s) had no [photo: ...] marker, so they were added at the end without captions.")
    for group in draft.photo_groups:
        for caption, alt in group:
            if not alt:
                draft.warnings.append("A photo has no caption or alt text; screen readers will skip it.")
                return
