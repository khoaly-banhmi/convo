# khoaly.xyz blog bot

A daily email with a writing prompt and things to read, listen to, and watch. Reply to it, and your reply becomes a published post on khoaly.xyz, with photos framed as polaroids. No AI, no paid services: Python on GitHub Actions plus a Gmail account.

## How it works

| Job | When | What it does |
|---|---|---|
| `digest.py` | 7 AM College Station time, daily | Emails you one prompt (rotating through your tags) and two rotating sections: TED Talks Daily + science, then science + Bear Discover, then Bear Discover + TED. A new IndieWeb Carnival theme is added the first day it appears. Never repeats an item; at most 2 items per source. |
| `publish.py` | Every 30 minutes | Reads new mail in the bot inbox. Only accepts mail **from your address that passes Gmail's DMARC/DKIM check**. Turns it into a Bear post, publishes it, and emails you the link. |

## Writing a post

Tap **Write today's post** in the digest (it opens a reply with the subject and tags filled in), or just reply:

```
title: Why sausage splits lengthwise
tags: today-I-learned

Your post, exactly as you want it published. Markdown works.

[photo: Wild turkey roaming the street | A wild turkey on the street of Cambridge]

[photo: Howdy, from MIT]
[photo: The Great Dome]

More text.
```

- **title:** is required on a reply. (On a brand-new email to the bot, the subject is the title.)
- **tags:** is optional. Without it, the post gets the tag of the prompt you replied to.
- **link:** is optional (custom URL slug). Otherwise it is made from the title.
- **discoverable:** posts are listed on Bear's Discover feed by default. Add `discoverable: false` to keep one post off it.
- **Photos:** attach them, and put one `[photo: caption]` marker per photo, each on its own line, where it should appear. Photos fill the markers in the order attached. Markers on consecutive lines share one polaroid row; a blank line starts a new row. Use `caption | alt text` when the screen-reader description should differ from the caption.
- **Pasting photos into the email body also works.** Gmail marks each pasted photo as `[image: image.png]`, and the photo goes in that spot, without a caption. To caption pasted photos, also write one `[photo: caption]` marker per photo: when your markers match the number of photos, they decide placement and captions.
- Extra photos without markers go at the end, uncaptioned, and the confirmation email warns you. Fewer photos than markers stops the post.

Every photo is rotated upright, **stripped of all metadata including GPS location**, converted from HEIC if needed, and resized to 1200 px (the size Bear stores anyway). It is wrapped in the same HTML your `.tiny-photos` CSS already styles:

```html
<section class="tiny-photos">
  <ul>
    <li>
      <p><img src="..." alt="..."></p>
      <span>caption</span>
    </li>
  </ul>
</section>
```

Your words are not edited. The only changes are formatting: quoted text and "Sent from my iPhone" are removed, and bare URLs become links (Bear's markdown does not link them on its own).

After each reply you get a confirmation email in the digest's style: **Published** (with View post and Edit in Bear links, tags, photo count, Discover status and anything worth checking) or **Not published** (with the problem to fix).

Every post ends with your "Reply to this post" block (`POST_FOOTER` in `config.py`), copied from your Bear post template. Bear applies that template only in its own editor, so the bot adds it to posts made through the API.

## One-time setup (about 20 minutes)

### 1. Bot Gmail account
1. Create a new Gmail account for the bot (e.g. `khoaly.blogbot@gmail.com`).
2. Turn on **2-Step Verification**: myaccount.google.com → Security.
3. Create an **App Password**: myaccount.google.com/apppasswords → name it "blog bot" → copy the 16-character code.
4. From your own email, send the bot one message, then in the bot inbox mark it "Not spam" if needed. In your own inbox, add the bot address to contacts so digests don't land in spam.

### 2. GitHub repository
1. Create a **public** repository (e.g. `khoaly-blog-bot`) and upload every file in this folder, including `.github/workflows/`. Public repos get unlimited free Actions minutes; your passwords are never in the code.
2. **Settings → Secrets and variables → Actions → New repository secret**, add five:

| Secret | Value |
|---|---|
| `BOT_EMAIL` | the bot Gmail address |
| `BOT_APP_PASSWORD` | the 16-character app password |
| `MY_EMAIL` | the address you will reply from (only this address can publish) |
| `SENDER_EMAIL` | the address the bot sends from, on your domain: `convo@khoaly.xyz` |
| `CF_ACCOUNT_ID` | your Cloudflare account ID (section 3 below) |
| `CF_API_TOKEN` | a Cloudflare API token with **Email Sending: Edit** (section 3 below) |
| `BEAR_API_KEY` | a Bear API key: Bear dashboard → **Settings → API** → generate. Works for one blog; revoke it there anytime. |

3. **Settings → Actions → General → Workflow permissions**: choose "Read and write permissions" (the digest saves `state.json`).

### 3. Send from khoaly.xyz with Cloudflare Email Service (free)

Gmail did not sign every email the bot sent from GitHub's servers, and Gmail rejects unsigned mail (`550 5.7.30`). Sending through Cloudflare signs every message with khoaly.xyz's own DKIM key. On Cloudflare's free plan, Email Sending can only send to **verified destination addresses** in your account, which is exactly what this bot needs.

1. **Onboard the domain:** Cloudflare dashboard → **Compute → Email Service → Email Sending → Onboard Domain** → `khoaly.xyz` → **Done**. Cloudflare adds the sending records on the `cf-bounce` subdomain. Your existing Email Routing and DMARC records are not changed.
2. **Verify your inbox as a destination:** **Email Routing → Destination addresses** → add the `MY_EMAIL` address (if it isn't listed) and click the link Cloudflare emails you.
3. **Create an API token:** **My Profile → API Tokens → Create Token → Create Custom Token** → permission **Account · Email Sending · Edit** → your account → create, and copy the token.
4. **Find your account ID:** on any domain's Overview page, right column, **Account ID**.
5. Add `SENDER_EMAIL`, `CF_ACCOUNT_ID` and `CF_API_TOKEN` as GitHub secrets (table above).
6. *(Optional)* **Email Routing → Routing rules:** forward `convo@khoaly.xyz` to the bot Gmail, in case a mail client ignores Reply-To.

Emails then come from `KhoaLy.Convo <convo@khoaly.xyz>`, with Reply-To set to the bot's Gmail, so your replies still land in the bot inbox. If Cloudflare is not set up, or a send to it fails, the bot falls back to Gmail SMTP.

### 4. Test safely
1. **Actions → Daily digest → Run workflow**, tick *force*. A digest should arrive within a minute.
2. Reply with a short test post and one photo.
3. **Actions → Publish replies → Run workflow**, tick *draft_only*. The post is saved as a **draft** in your Bear dashboard and you get a confirmation email. Check the polaroid, then delete the draft.
4. After that, the schedules run on their own and replies publish live.

## Things to know

- **Publishing uses Bear's official API** ([docs.bearblog.dev/api](https://docs.bearblog.dev/api/), launched November 2026, upgraded blogs only). Bear's dashboard login is behind a Cloudflare bot check that blocks servers like GitHub's; the API is not. Limits: 60 requests a minute and 100 photo uploads a day. If a post fails, you get a "Not posted" email with the reason, and your text stays in that thread, so nothing is lost.
- **Don't read new mail in the bot inbox.** The bot processes unread mail; opening a reply there first marks it read and it will be skipped.
- **Run logs are public** in a public repo. The scripts log only "ok / skipped / error" with no subjects, addresses or post text; details go to your email. GitHub also hides any secret value that appears in a log.
- **Cloudflare's daily limit:** new Cloudflare accounts start with a conservative daily sending quota that grows over time. One digest plus a few confirmations a day is well within it.
- **Changing your Google password revokes the app password.** Create a new one and update `BOT_APP_PASSWORD`.
- **Timing:** GitHub can delay scheduled runs, typically by a few minutes and occasionally longer.
- **Editing prompts, feeds, keywords:** `prompts.py` and `config.py`. Commit, and the next run uses them.
- **Digest design:** `lib/email_template.py` (wordmark, colors, sections). To see a change without sending, run `python digest.py --preview preview.html` with `BOT_EMAIL` set, and open the file.
- **TED links** open a TED search for the talk title, because the TED Talks Daily feed links every episode to the same general page.

## Tests

```
pip install -r requirements.txt pytest
python -m pytest -q
```

25 offline tests cover reply parsing, the polaroid HTML, GPS removal, HEIC, sender verification, a full reply-to-post run against a fake Bear server, and the digest's rotation, per-source cap, TED links and branding.
