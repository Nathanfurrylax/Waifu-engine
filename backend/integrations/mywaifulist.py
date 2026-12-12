"""Client MyWaifuList. Nécessite une clé API développeur fournie par le service."""
from __future__ import annotations
import httpx

class MyWaifuListError(RuntimeError):
    pass

class MyWaifuListClient:
    BASE_URL = "https://mywaifulist.moe/api/v1"
    def __init__(self, api_key: str = "", timeout: float = 12.0):
        self.api_key, self.timeout = api_key, timeout

    def request(self, path: str, params: dict | None = None) -> dict:
        if not self.api_key:
            raise MyWaifuListError("MyWaifuList nécessite une clé API développeur (MYWAIFULIST_API_KEY).")
        # La documentation impose apikey et le handshake Cloudflare uwu: owo.
        try:
            response = httpx.get(f"{self.BASE_URL}/{path.lstrip('/')}", params=params, timeout=self.timeout,
                                 headers={"apikey": self.api_key, "uwu": "owo", "Accept": "application/json"})
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise MyWaifuListError(f"MyWaifuList indisponible : {exc}") from exc
        if not isinstance(payload, dict):
            raise MyWaifuListError("Réponse MyWaifuList inattendue.")
        return payload
