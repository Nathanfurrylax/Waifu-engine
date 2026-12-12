"""Client public Canelacho Anime Characters API (GET uniquement, sans clé)."""
from __future__ import annotations
from typing import Any
import httpx

class CanelachoError(RuntimeError):
    pass

class CanelachoClient:
    BASE_URL = "https://anime-api.canelacho.com/api/v1"
    def __init__(self, timeout: float = 12.0, client: Any = None):
        self.timeout, self.client = timeout, client

    def search_characters(self, anime: str, limit: int = 25, page: int = 1) -> dict:
        if not anime or not anime.strip():
            raise ValueError("Le nom d'un anime est obligatoire pour Canelacho.")
        params = {"anime": anime.strip(), "limit": min(100, max(1, limit)), "page": max(1, page)}
        try:
            if self.client:
                response = self.client.get(f"{self.BASE_URL}/characters/search", params=params, timeout=self.timeout)
            else:
                response = httpx.get(f"{self.BASE_URL}/characters/search", params=params, timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CanelachoError(f"Canelacho indisponible : {exc}") from exc
        if not isinstance(payload, dict) or not payload.get("success") or not isinstance(payload.get("data"), list):
            raise CanelachoError("Réponse Canelacho inattendue.")
        return payload
