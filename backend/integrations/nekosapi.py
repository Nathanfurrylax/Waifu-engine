"""Client NekosAPI v4. Images SFW uniquement : le filtre rating=safe est imposé côté serveur."""
from __future__ import annotations
from typing import Any
import httpx

class NekosAPIError(RuntimeError):
    pass

class NekosAPIClient:
    BASE_URL = "https://api.nekosapi.com/v4"
    def __init__(self, timeout: float = 12.0, client: Any = None):
        self.timeout, self.client = timeout, client

    def search_images(self, tags: list[str] | None = None, limit: int = 10, offset: int = 0) -> dict:
        params = {"rating": "safe", "limit": min(100, max(1, limit)), "offset": max(0, offset)}
        if tags:
            params["tags"] = ",".join(t.strip() for t in tags if t.strip())
        try:
            if self.client:
                response = self.client.get(f"{self.BASE_URL}/images", params=params, timeout=self.timeout)
            else:
                response = httpx.get(f"{self.BASE_URL}/images", params=params, timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise NekosAPIError(f"NekosAPI indisponible : {exc}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise NekosAPIError("Réponse NekosAPI inattendue.")
        return payload

    def random_images(self, tags: list[str] | None = None, limit: int = 10) -> dict:
        params = {"rating": "safe", "limit": min(100, max(1, limit))}
        if tags:
            params["tags"] = ",".join(t.strip() for t in tags if t.strip())
        try:
            if self.client:
                response = self.client.get(f"{self.BASE_URL}/images/random", params=params, timeout=self.timeout)
            else:
                response = httpx.get(f"{self.BASE_URL}/images/random", params=params, timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise NekosAPIError(f"NekosAPI indisponible : {exc}") from exc
        if not isinstance(payload, (dict, list)):
            raise NekosAPIError("Réponse NekosAPI inattendue.")
        return payload
