"""HTML for the daily digest.

Layout system adapted from a commercial newsletter template Khoa supplied:
600 px table layout, #F8F8F8 / #1E1E1E palette, Arial type scale (h1 48/-2px,
b1 18px), solid black CTA button, light/dark mode and mobile media queries.
All of that brand's logo, copy, images, links and tracking pixels are removed.
"""
import html
from urllib.parse import quote

BRAND = "KhoaLy.Convo"
INK, PAPER, PAGE, MUTED, RULE = "#1E1E1E", "#F8F8F8", "#EEEEEE", "#717171", "#D6D6D6"
FONT = "Arial, Helvetica, sans-serif"

STYLE = f"""
<style type="text/css">
  body, table, td, p, a, h1, h2, h3, h4 {{ -webkit-text-size-adjust:100% !important; -ms-text-size-adjust:100%; }}
  table, td {{ mso-table-lspace:0pt; mso-table-rspace:0pt; border-collapse:collapse !important; }}
  img {{ border:0; height:auto; line-height:100%; outline:none; text-decoration:none; -ms-interpolation-mode:bicubic; }}
  body {{ height:100% !important; margin:0 !important; padding:0 !important; width:100% !important; background-color:{PAGE} !important; -webkit-font-smoothing:antialiased !important; }}
  a[x-apple-data-detectors] {{ color:inherit !important; font-size:inherit !important; font-family:inherit !important; font-weight:inherit !important; line-height:inherit !important; }}
  h1 {{ font-family:{FONT}; font-size:48px; line-height:98%; font-weight:700; letter-spacing:-2px; color:{INK}; margin:0; mso-line-height-alt:50px; }}
  h3 {{ font-family:{FONT}; font-size:28px; line-height:98%; font-weight:700; letter-spacing:-1px; color:{INK}; margin:0; }}
  h4 {{ font-family:{FONT}; font-size:22px; line-height:110%; font-weight:700; letter-spacing:-0.5px; color:{INK}; margin:0; }}
  p {{ font-family:{FONT}; color:{INK}; margin:0 !important; padding:0 !important; }}
  .b1 {{ font-size:18px; line-height:124%; }}
  .b2 {{ font-size:16px; line-height:130%; }}
  .eyebrow {{ font-size:13px; line-height:122%; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; }}
  .b3 {{ font-size:12px; line-height:122%; }}
  /* No global "a {{ color ... !important }}": in Gmail it overrode the button's white text. */
  a {{ color:{INK}; text-decoration:underline; }}
  a.title-link {{ text-decoration:none !important; }}
  /* Pseudo-classes get their own rules: some clients drop a whole rule they can't parse. */
  a.button-text {{ color:{PAPER} !important; text-decoration:none !important; }}
  a.button-text:visited {{ color:{PAPER} !important; }}
  a.secondary-cta-link {{ color:{INK} !important; text-decoration:none !important; }}
  a.secondary-cta-link:visited {{ color:{INK} !important; }}
  .button:hover {{ background-color:{MUTED} !important; }}
  pre {{ font-family:Menlo, Consolas, monospace; font-size:13px; line-height:150%; white-space:pre-wrap; margin:0; color:{INK}; }}
  :root {{ color-scheme:light dark; supported-color-schemes:light dark; }}
  @media (prefers-color-scheme: dark) {{
    body, .full-wrap {{ background-color:#2B2B2B !important; }}
    .module, .content, .main-body-wrap {{ background-color:{INK} !important; }}
    .howto {{ background-color:#2B2B2B !important; }}
    h1, h3, h4, p, td, pre {{ color:{PAPER} !important; }}
    a, a.secondary-cta-link {{ color:{PAPER} !important; }}
    .button {{ background-color:{PAPER} !important; }}
    a.button-text, .button-label {{ color:{INK} !important; }}
    .rule {{ border-color:#444444 !important; }}
  }}
  @media screen and (max-width:599px) {{
    .main-body-wrap, .module, .content-wrap {{ width:100% !important; max-width:100% !important; }}
    .content {{ padding-left:20px !important; padding-right:20px !important; }}
    h1 {{ font-size:36px !important; }}
    h3 {{ font-size:24px !important; }}
    h4 {{ font-size:19px !important; }}
    .b1 {{ font-size:16px !important; }}
    .b2 {{ font-size:15px !important; }}
    .button-wrap {{ width:100% !important; }}
  }}
</style>"""


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def module(inner: str, *, top_rule: bool = True, pad: str = "40px 0 40px 0", cls: str = "module",
           bg: str = PAPER) -> str:
    rule = f"border-top:1px solid {INK};" if top_rule else ""
    return f"""
<tr><td align="center" class="{cls}" bgcolor="{bg}" style="background-color:{bg}; padding:0;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" class="content-wrap">
    <tr><td align="left" class="content" style="padding:{pad.split()[0]} 40px {pad.split()[2]} 40px;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
        <tr><td class="rule" style="{rule} padding-top:{'24px' if top_rule else '0'};">{inner}</td></tr>
      </table>
    </td></tr>
  </table>
</td></tr>"""


def eyebrow(text: str) -> str:
    return f'<p class="eyebrow" style="font-family:{FONT}; font-size:13px; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; color:{INK}; padding-bottom:12px !important;">{esc(text)}</p>'


def button(label: str, href: str) -> str:
    return f"""
<table role="presentation" cellpadding="0" cellspacing="0" border="0" class="button-wrap" style="background-color:{INK};">
  <tr><td align="center" class="button" style="padding:18px 28px; background-color:{INK};">
    <a class="button-text" href="{esc(href)}" style="font-family:{FONT}; font-size:16px; font-weight:600; line-height:100%; color:{PAPER}; text-decoration:none; display:inline-block;" target="_blank"><span class="button-label" style="color:{PAPER}; text-decoration:none;">{esc(label)}</span></a>
  </td></tr>
</table>"""


def item_block(item: dict, cta: str, last: bool = False) -> str:
    gap = "0" if last else "28px"
    return f"""
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
  <tr><td style="padding:0 0 {gap} 0;">
    <p class="b3" style="font-family:{FONT}; font-size:12px; font-weight:700; color:{MUTED}; padding-bottom:6px !important;">{esc(item['source'])}</p>
    <h4 style="font-family:{FONT}; font-size:22px; line-height:110%; font-weight:700; letter-spacing:-0.5px; color:{INK}; margin:0 0 8px 0;"><a class="title-link" href="{esc(item['link'])}" target="_blank" style="color:{INK}; text-decoration:none;">{esc(item['title'])}</a></h4>
    <p class="b2" style="font-family:{FONT}; font-size:16px; line-height:130%; color:{INK}; padding-bottom:10px !important;">{esc(item.get('summary', ''))}</p>
    <a class="secondary-cta-link" href="{esc(item['link'])}" target="_blank" style="font-family:{FONT}; font-size:14px; font-weight:700; color:{INK}; text-decoration:none;">{esc(cta)} &rarr;</a>
  </td></tr>
</table>"""


SECTIONS = [
    ("ted", "Listen", "TED Talks Daily", "Listen"),
    ("science", "Read", "Science and sustainability", "Read the article"),
    ("bear", "From the Bear community", "Posts on Bear Discover", "Read the post"),
    ("carnival", "IndieWeb Carnival", "This month's theme", "Read the prompt"),
]


def render(*, date_label: str, tag: str, headline: str, subline: str, sections: dict,
           bot_email: str, subject: str, site_url: str = "https://khoaly.xyz") -> str:
    reply_body = f"title: \ntags: {tag}\n\n"
    mailto = f"mailto:{bot_email}?subject={quote('Re: ' + subject)}&body={quote(reply_body)}"

    hero = f"""
{eyebrow(f"Today's prompt  ·  #{tag}")}
<h1 style="font-family:{FONT}; font-size:48px; line-height:98%; font-weight:700; letter-spacing:-2px; color:{INK}; margin:0 0 20px 0;">{esc(headline)}</h1>
{f'<p class="b1" style="font-family:{FONT}; font-size:18px; line-height:124%; color:{INK}; padding-bottom:28px !important;">{esc(subline)}</p>' if subline else '<div style="height:8px; line-height:8px; font-size:8px;">&nbsp;</div>'}
{button("Write today's post", mailto)}
<p class="b3" style="font-family:{FONT}; font-size:12px; color:{MUTED}; padding-top:12px !important;">Or simply reply to this email. Your reply publishes to khoaly.xyz as written.</p>"""

    blocks = [module(hero, top_rule=False, pad="40px 0 48px 0")]
    for key, kicker, title, cta in SECTIONS:
        items = sections.get(key) or []
        if not items:
            continue
        body = eyebrow(kicker) + f'<h3 style="font-family:{FONT}; font-size:28px; line-height:98%; font-weight:700; letter-spacing:-1px; color:{INK}; margin:0 0 24px 0;">{esc(title)}</h3>'
        body += "".join(item_block(it, cta, last=(i == len(items) - 1)) for i, it in enumerate(items))
        blocks.append(module(body))

    howto = f"""
{eyebrow("How to reply")}
<pre>title: Your post title
tags: {esc(tag)}

Write your post here, in your own words.

[photo: Caption for the first photo]
[photo: Second photo | Alt text for screen readers]

Photos on consecutive lines share one polaroid row.
A blank line starts a new row.</pre>"""
    blocks.append(module(howto, top_rule=False, pad="28px 0 28px 0", cls="module howto", bg=PAGE))

    blocks.append(footer_block("One prompt every morning at 7.", site_url))
    preheader = f"{headline} {subline}".strip()
    return page(title=f"Daily prompt, {date_label}", date_label=date_label, preheader=preheader, blocks=blocks)


def footer_block(line: str, site_url: str = "https://khoaly.xyz") -> str:
    footer = f"""
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
  <td align="left" valign="top"><p class="b3" style="font-family:{FONT}; font-size:12px; font-weight:700; color:{INK};">{BRAND}</p>
    <p class="b3" style="font-family:{FONT}; font-size:12px; color:{INK};">{esc(line)}</p></td>
  <td align="right" valign="top"><a href="{esc(site_url)}" target="_blank" style="font-family:{FONT}; font-size:12px; color:{INK};">Visit khoaly.xyz</a></td>
</tr></table>"""
    return module(footer, pad="20px 0 30px 0")


def page(*, title: str, date_label: str, preheader: str, blocks: list[str]) -> str:
    """The shared frame: wordmark and date header, content blocks, light/dark/mobile styles."""
    preheader = esc(preheader)
    return f"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark"><meta name="supported-color-schemes" content="light dark">
<meta name="format-detection" content="telephone=no, date=no, address=no, email=no">
<title>{esc(title)}</title>{STYLE}
</head>
<body id="body" style="margin:0; padding:0; background-color:{PAGE};" bgcolor="{PAGE}">
<div style="display:none; max-height:0; overflow:hidden;">{preheader}&#8204;&nbsp;&#8204;&nbsp;&#8204;&nbsp;&#8204;&nbsp;&#8204;&nbsp;&#8204;&nbsp;</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" class="full-wrap" bgcolor="{PAGE}" style="background-color:{PAGE};">
  <tr><td align="center" style="padding:24px 0 50px 0;">
    <table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" class="main-body-wrap" bgcolor="{PAPER}" style="width:600px; max-width:600px; background-color:{PAPER};">
      <tr><td align="left" class="content" style="padding:28px 40px 0 40px; background-color:{PAPER};">
        <!-- Header shares the .content padding, so it lines up with the body on desktop and phone. -->
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
          <td align="left" valign="middle" style="padding:0;"><p style="font-family:{FONT}; font-size:22px; font-weight:700; letter-spacing:-0.5px; color:{INK}; text-align:left;">{BRAND}</p></td>
          <td align="right" valign="middle" style="padding:0;"><p class="b3" style="font-family:{FONT}; font-size:12px; color:{INK}; text-align:right;">{esc(date_label)}</p></td>
        </tr></table>
      </td></tr>
      {''.join(blocks)}
    </table>
  </td></tr>
</table>
</body></html>"""


# --- Confirmation emails ------------------------------------------------------------

def _h1(text: str) -> str:
    return (f'<h1 style="font-family:{FONT}; font-size:48px; line-height:98%; font-weight:700; '
            f'letter-spacing:-2px; color:{INK}; margin:0 0 20px 0;">{esc(text)}</h1>')


def _b1(text: str, pad: str = "28px") -> str:
    return (f'<p class="b1" style="font-family:{FONT}; font-size:18px; line-height:124%; color:{INK}; '
            f'padding-bottom:{pad} !important;">{text}</p>')


def _secondary(label: str, href: str) -> str:
    return (f'<p style="padding-top:16px !important;"><a class="secondary-cta-link" href="{esc(href)}" target="_blank" '
            f'style="font-family:{FONT}; font-size:14px; font-weight:700; color:{INK}; text-decoration:none;">'
            f'{esc(label)} &rarr;</a></p>')


def _rows(rows: list[tuple[str, str]]) -> str:
    cells = "".join(
        f'<tr><td valign="top" style="padding:0 16px 10px 0; width:110px;"><p class="b3" style="font-family:{FONT}; '
        f'font-size:12px; font-weight:700; color:{MUTED};">{esc(k)}</p></td>'
        f'<td valign="top" style="padding:0 0 10px 0;"><p class="b2" style="font-family:{FONT}; font-size:16px; '
        f'line-height:130%; color:{INK};">{esc(v)}</p></td></tr>' for k, v in rows)
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{cells}</table>'


def _bullets(items: list[str]) -> str:
    return "".join(f'<p class="b2" style="font-family:{FONT}; font-size:16px; line-height:130%; color:{INK}; '
                   f'padding-bottom:8px !important;">&bull;&nbsp; {esc(i)}</p>' for i in items)


def render_published(*, date_label: str, title: str, url: str, edit_url: str, tags: list[str],
                     photos: int, discoverable: bool, published_at: str, warnings: list[str],
                     draft: bool = False) -> str:
    status = "Saved as draft (test mode)" if draft else "Published"
    tag_line = "  ·  " + " ".join(f"#{t}" for t in tags) if tags else ""
    lead = ("Your reply is saved as a Bear draft. Open it to check, then publish from Bear."
            if draft else f'Your reply is live on <a href="{esc(url)}" target="_blank" style="color:{INK};">'
                          f'{esc(url.replace("https://", "").rstrip("/"))}</a>.')
    hero = (eyebrow(status + tag_line) + _h1(title) + _b1(lead)
            + button("View post" if not draft else "Open draft", url) + _secondary("Edit in Bear", edit_url))
    blocks = [module(hero, top_rule=False, pad="40px 0 48px 0")]
    details = _rows([
        ("Tags", ", ".join(tags) or "None"),
        ("Photos", str(photos)),
        ("Discover feed", "Listed" if discoverable else "Not listed"),
        ("Published" if not draft else "Saved", published_at),
    ])
    blocks.append(module(eyebrow("Details") + details))
    if warnings:
        blocks.append(module(eyebrow("Worth a look") + _bullets(warnings)))
    blocks.append(footer_block("Sent when a reply becomes a post."))
    return page(title=f"{status}: {title}", date_label=date_label,
                preheader=f"{status}: {title}", blocks=blocks)


def render_not_posted(*, date_label: str, reply_subject: str, problem: str) -> str:
    hero = (eyebrow("Not published") + _h1("Your post didn't go out")
            + _b1("Nothing was published. Fix the problem below and send your reply again.", pad="0"))
    blocks = [module(hero, top_rule=False, pad="40px 0 40px 0")]
    blocks.append(module(eyebrow("Problem") + _b1(esc(problem), pad="20px")
                         + _rows([("Your reply", reply_subject or "(no subject)")])))
    blocks.append(module(eyebrow("Reminder") + f"<pre>title: Your post title\ntags: a, b\n\n"
                         f"Your post...\n\n[photo: Caption]</pre>", top_rule=False,
                         pad="28px 0 28px 0", cls="module howto", bg=PAGE))
    blocks.append(footer_block("Sent when a reply could not be published."))
    return page(title="Not published", date_label=date_label,
                preheader=f"Not published: {problem}", blocks=blocks)
