"""Client for Bear Blog's official API (docs.bearblog.dev/api, launched November 2026).

Base URL:  https://bearblog.dev/<subdomain>/api/v1/
Auth:      Authorization: Bearer <API key>   (Dashboard -> Settings -> API; upgraded blogs only)
Used here: POST media/  (multipart "file")  -> {"url": ...}
           POST post/   (JSON)              -> {"uid", "url", ...}
Limits:    60 requests/minute, 100 uploads/day. Errors are JSON: {"error": "message"},
           and a failed request saves nothing.

The bot used to log in through the dashboard like a browser. Bear's dashboard is now
behind a Cloudflare bot check that blocks servers such as GitHub's; the API is not.
"""
import time

import requests

from config import BEAR_BASE, BEAR_SUBDOMAIN

UA = "khoa-blog-bot/1.0 (+https://khoaly.xyz)"


class BearError(RuntimeError):
    pass


class Bear:
    def __init__(self, api_key: str):
        self.base = f"{BEAR_BASE}/{BEAR_SUBDOMAIN}/api/v1/"
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {api_key}", "User-Agent": UA})

    def _request(self, method: str, path: str, **kw) -> dict:
        for attempt in range(2):
            r = self.s.request(method, self.base + path, timeout=60, **kw)
            if r.status_code == 429 and attempt == 0:      # rate limited: wait as told, retry once
                time.sleep(min(int(r.headers.get("Retry-After", "5") or 5), 60))
                continue
            break
        try:
            body = r.json()
        except ValueError:
            body = {}
        if r.status_code >= 400:
            hint = {401: " Check the BEAR_API_KEY secret.",
                    403: " The Bear API needs an upgraded blog."}.get(r.status_code, "")
            raise BearError(f"Bear API {r.status_code}: {body.get('error', 'no details')}.{hint}")
        return body

    def upload(self, filename: str, data: bytes) -> str:
        """Upload one photo; Bear resizes it to 1200 px and converts it to WebP."""
        body = self._request("POST", "media/", files={"file": (filename, data, "image/jpeg")})
        if not body.get("url"):
            raise BearError("Bear accepted the photo but returned no URL.")
        return body["url"]

    def create_post(self, fields: dict) -> dict:
        """Create a post from API fields; return Bear's response (uid, url, ...)."""
        body = self._request("POST", "post/", json=fields)
        if not body.get("url"):
            raise BearError("Bear saved the post but returned no URL.")
        return body

    def edit_url(self, uid: str) -> str:
        """The post's page in Bear's dashboard editor."""
        return f"{BEAR_BASE}/{BEAR_SUBDOMAIN}/dashboard/posts/{uid}/"
