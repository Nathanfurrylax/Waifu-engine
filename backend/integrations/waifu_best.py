"""Client Waifu.best : récupération d'images depuis l'endpoint public SFW par défaut."""
from __future__ import annotations
from typing import Any
import httpx

class WaifuBestError(RuntimeError):
    pass

class WaifuBestClient:
    BASE_URL = "https://api.waifu.best"
    def __init__(self, timeout: float = 12.0, client: Any = None):
        self.timeout, self.client = timeout, client

    def images(self, tags: list[str] | None = None) -> dict | list:
        # La documentation présente GET /images comme exemple de récupération SFW.
        # Aucun paramètre de contenu explicite/NSFW n'est envoyé.
        params = {"IncludedTags": ",".join(tags)} if tags else None
        try:
            if self.client:
                response = self.client.get(f"{self.BASE_URL}/images", params=params, timeout=self.timeout)
            else:
                response = httpx.get(f"{self.BASE_URL}/images", params=params, timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise WaifuBestError(f"Waifu.best indisponible : {exc}") from exc
        if not isinstance(payload, (dict, list)):
            raise WaifuBestError("Réponse Waifu.best inattendue.")
        return payload
