"""Minimal Bear Blog client.

Bear Blog has no official API. This sends the same requests the dashboard
editor sends (read from Bear's open-source code, github.com/HermanMartinus/bearblog):
  login         POST /accounts/login/                       (django-allauth: login, password)
  upload photo  POST /<subdomain>/dashboard/upload-image/   -> {"urls": [...]}
  new post      POST /<subdomain>/dashboard/posts/new/      header_content, body_content, publish
If Bear changes its dashboard, these may break; the script then emails you the error.
"""
import re

import requests

from config import BEAR_BASE, BEAR_SUBDOMAIN, SITE_URL, TIMEZONE

UA = "khoa-blog-bot/1.0 (+https://khoaly.xyz)"


class BearError(RuntimeError):
    pass


class Bear:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        # Bear reads this cookie to interpret published_date in your local time.
        self.s.cookies.set("timezone", TIMEZONE, domain="bearblog.dev")

    def _csrf(self, html: str) -> str:
        m = re.search(r'name="csrfmiddlewaretoken"\s+value="([^"]+)"', html)
        if not m:
            raise BearError("Could not find a CSRF token; Bear's page layout may have changed.")
        return m.group(1)

    def _post(self, path, **kw):
        url = BEAR_BASE + path
        headers = kw.pop("headers", {})
        headers["Referer"] = url
        return self.s.post(url, headers=headers, timeout=60, **kw)

    def login(self, email: str, password: str) -> None:
        page = self.s.get(f"{BEAR_BASE}/accounts/login/", timeout=30)
        token = self._csrf(page.text)
        r = self._post("/accounts/login/", data={
            "csrfmiddlewaretoken": token, "login": email, "password": password, "remember": "on"})
        check = self.s.get(f"{BEAR_BASE}/{BEAR_SUBDOMAIN}/dashboard/", timeout=30)
        if check.status_code != 200 or "/accounts/login" in check.url:
            hint = " (Bear may now require a captcha)" if "captcha" in r.text.lower() else ""
            raise BearError(f"Bear login failed{hint}. Check BEAR_EMAIL / BEAR_PASSWORD.")

    def _editor_token(self) -> str:
        page = self.s.get(f"{BEAR_BASE}/{BEAR_SUBDOMAIN}/dashboard/posts/new/", timeout=30)
        if page.status_code != 200 or "/accounts/login" in page.url:
            raise BearError("Not logged in to Bear.")
        return self._csrf(page.text)

    def upload(self, filename: str, data: bytes) -> str:
        token = self._editor_token()
        r = self._post(f"/{BEAR_SUBDOMAIN}/dashboard/upload-image/",
                       headers={"X-CSRFToken": token},
                       files={"file": (filename, data, "image/jpeg")})
        try:
            payload = r.json()
        except ValueError:
            raise BearError(f"Photo upload failed (HTTP {r.status_code}).")
        if r.status_code != 200 or not payload.get("urls"):
            raise BearError(f"Photo upload failed: {payload.get('error', r.status_code)}")
        return payload["urls"][0]

    def create_post(self, header: str, body: str, publish: bool = True) -> str:
        """Create the post; return its public URL as Bear actually saved it."""
        token = self._editor_token()
        r = self._post(f"/{BEAR_SUBDOMAIN}/dashboard/posts/new/", data={
            "csrfmiddlewaretoken": token,
            "header_content": header,
            "body_content": body,
            "publish": "true" if publish else "false",
        }, allow_redirects=True)
        m = re.search(r'<p class="message error">(.*?)</p>', r.text, re.S)
        errors = [re.sub(r"<[^>]+>", " ", m.group(1)).strip()] if m else []
        if "/dashboard/posts/new/" in r.url or errors:
            raise BearError("Bear did not save the post. " + (errors[0].strip() if errors else ""))
        slug = re.search(r"<b>link:</b>\s*([^<\s]+)", r.text)
        if not slug:
            raise BearError("Post saved, but its link could not be read from the editor page.")
        return f"{SITE_URL}/{slug.group(1)}/"
