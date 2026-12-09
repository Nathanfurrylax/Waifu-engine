"""Client HTTP du bot vers l'API (le bot n'accède jamais directement à la base)."""
from __future__ import annotations

import os

import httpx


class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


class ApiClient:
    def __init__(self, base_url: str | None = None, bot_key: str | None = None):
        self.base_url = (base_url or os.environ.get("API_URL", "http://localhost:8000")).rstrip("/")
        self.bot_key = bot_key or os.environ["BOT_API_KEY"]
        self._http = httpx.AsyncClient(base_url=self.base_url, timeout=20)

    async def call(self, method: str, path: str, discord_id: int | str, **kw):
        headers = {"X-Bot-Key": self.bot_key, "X-Discord-Id": str(discord_id)}
        r = await self._http.request(method, path, headers=headers, **kw)
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail", r.text)
            except Exception:
                detail = r.text
            raise ApiError(r.status_code, str(detail))
        return r.json()

    async def close(self):
        await self._http.aclose()
