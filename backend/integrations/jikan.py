"""Client Jikan API v4 avec cache mémoire et limitation de débit simple."""
from __future__ import annotations

import threading
import time
from typing import Any

import httpx


class JikanError(RuntimeError):
    pass


class JikanClient:
    BASE_URL = "https://api.jikan.moe/v4"
    _lock = threading.Lock()
    _last_request = 0.0

    def __init__(self, timeout: float = 12.0):
        self.timeout = timeout

    @classmethod
    def _throttle(cls) -> None:
        # Jikan recommande de rester sous 3 requêtes par seconde.
        with cls._lock:
            wait = 0.36 - (time.monotonic() - cls._last_request)
            if wait > 0:
                time.sleep(wait)
            cls._last_request = time.monotonic()

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict:
        self._throttle()
        try:
            response = httpx.get(f"{self.BASE_URL}{path}", params=params, timeout=self.timeout,
                                 headers={"User-Agent": "WaifuRecommendationEngine/1.0"})
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise JikanError(f"Jikan indisponible : {exc}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise JikanError("Réponse Jikan inattendue.")
        return payload

    def search_characters(self, query: str, limit: int = 25, page: int = 1) -> dict:
        return self._get("/characters", {"q": query, "limit": min(max(limit, 1), 25), "page": max(page, 1)})
