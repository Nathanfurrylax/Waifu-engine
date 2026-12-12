"""Client AniList GraphQL : recherche de personnages, sans clé API pour les requêtes publiques."""
from __future__ import annotations
from typing import Any
import httpx

class AniListError(RuntimeError):
    pass

class AniListClient:
    URL = "https://graphql.anilist.co"
    QUERY = """
    query ($search: String, $page: Int, $perPage: Int) {
      Page(page: $page, perPage: $perPage) {
        pageInfo { currentPage hasNextPage }
        characters(search: $search, sort: FAVOURITES_DESC) {
          id
          name { full native }
          description(asHtml: false)
          image { large }
          siteUrl
          favourites
          media(perPage: 5, sort: POPULARITY_DESC) {
            nodes { title { romaji english } type }
          }
        }
      }
    }
    """
    def __init__(self, timeout: float = 15.0, client: Any = None):
        self.timeout, self.client = timeout, client

    def search_characters(self, query: str, page: int = 1, per_page: int = 25) -> dict:
        if not query or not query.strip():
            raise ValueError("Une recherche AniList est obligatoire.")
        payload = {"query": self.QUERY, "variables": {
            "search": query.strip(), "page": max(1, page), "perPage": min(25, max(1, per_page))
        }}
        try:
            if self.client:
                response = self.client.post(self.URL, json=payload, timeout=self.timeout)
            else:
                response = httpx.post(self.URL, json=payload, timeout=self.timeout,
                                      headers={"Content-Type": "application/json", "Accept": "application/json"})
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise AniListError(f"AniList indisponible : {exc}") from exc
        if data.get("errors") or not isinstance(data.get("data", {}).get("Page", {}).get("characters"), list):
            raise AniListError("Réponse AniList invalide ou erreur GraphQL.")
        return data["data"]["Page"]
