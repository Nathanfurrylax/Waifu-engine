"""Import contrôlé des catalogues externes dans le repository courant."""
from __future__ import annotations

from recommendation_engine.feature_extraction import extract_traits_from_text
from recommendation_engine.models import Character

from ..integrations.jikan import JikanClient
from ..integrations.anilist import AniListClient
from ..integrations.canelacho import CanelachoClient


class CatalogImporter:
    def __init__(self, repository, embedder_service):
        self.repository = repository
        self.service = embedder_service
        self.jikan = JikanClient()
        self.anilist = AniListClient()
        self.canelacho = CanelachoClient()

    @staticmethod
    def _character(name: str, description: str, image: str | None, source: str,
                   external_id: str | int, url: str | None = None) -> Character | None:
        name = (name or "").strip()
        if not name or external_id is None:
            return None
        description = (description or "")[:5000]
        traits = extract_traits_from_text(description) if description else []
        if url:
            description = (description + "\n\nSource: " + url).strip()
        return Character("", name, description, traits, None, source, str(external_id), image)

    @classmethod
    def _normalize_jikan(cls, row: dict) -> Character | None:
        images = row.get("images") or {}
        jpg = images.get("jpg") or {}
        return cls._character(row.get("name") or row.get("name_kanji"), row.get("about") or "",
                              jpg.get("large_image_url") or jpg.get("image_url"),
                              "jikan", row.get("mal_id"), row.get("url"))

    @classmethod
    def _normalize_anilist(cls, row: dict) -> Character | None:
        names = row.get("name") or {}
        image = row.get("image") or {}
        return cls._character(names.get("full") or names.get("native"), row.get("description") or "",
                              image.get("large"), "anilist", row.get("id"), row.get("siteUrl"))

    @classmethod
    def _normalize_canelacho(cls, row: dict) -> Character | None:
        name = row.get("fullName") or " ".join(x for x in [row.get("firstName"), row.get("lastName")] if x)
        description_parts = [row.get("anime"), row.get("village"), row.get("element"),
                             row.get("status"), row.get("description"), row.get("powers")]
        description = " · ".join(str(x) for x in description_parts if x)
        image = row.get("image") or row.get("imageUrl") or row.get("image_url")
        return cls._character(name, description, image, "canelacho", row.get("id"))

    def _search_rows(self, query: str, limit: int, provider: str) -> tuple[list[Character | None], dict]:
        if provider == "jikan":
            payload = self.jikan.search_characters(query, limit=limit)
            return [self._normalize_jikan(x) for x in payload.get("data", [])], payload.get("pagination") or {}
        if provider == "anilist":
            payload = self.anilist.search_characters(query, per_page=limit)
            return [self._normalize_anilist(x) for x in payload.get("characters", [])], payload.get("pageInfo") or {}
        if provider == "canelacho":
            payload = self.canelacho.search_characters(query, limit=limit)
            return [self._normalize_canelacho(x) for x in payload.get("data", [])], payload.get("pagination") or {}
        raise ValueError("Fournisseur catalogue non pris en charge.")

    @staticmethod
    def _preview(character: Character | None) -> dict | None:
        if character is None:
            return None
        return {"name": character.name, "description": character.description, "image_url": character.image_url,
                "source": character.source, "external_id": character.external_id,
                "traits": [{"category": t.category, "value": t.value, "confidence": t.confidence}
                           for t in character.traits], "trait_count": len(character.traits)}

    def search(self, query: str, limit: int = 20, provider: str = "jikan") -> dict:
        query = (query or "").strip()
        if not query:
            raise ValueError("Une recherche est obligatoire.")
        limit = min(max(int(limit), 1), 25)
        rows, pagination = self._search_rows(query, limit, provider)
        return {"source": provider, "query": query, "items": [p for row in rows if (p := self._preview(row))],
                "has_next_page": bool(pagination.get("has_next_page") or pagination.get("hasNextPage"))}

    def import_one(self, query: str, provider: str, external_id: str) -> dict:
        rows, _ = self._search_rows((query or "").strip(), 25, provider)
        selected = next((row for row in rows if row and row.external_id == str(external_id)), None)
        if selected is None:
            raise ValueError("Ce personnage n'est plus présent dans les résultats du fournisseur. Relance la recherche.")
        saved = self.repository.upsert_character(selected)
        self.service._embed(saved)
        return {"id": saved.id, "name": saved.name, "source": saved.source, "external_id": saved.external_id,
                "image_url": saved.image_url, "traits": [{"category": t.category, "value": t.value,
                "confidence": t.confidence, "provenance": t.provenance} for t in saved.traits],
                "trait_count": len(saved.traits), "embedding_saved": saved.embedding is not None,
                "embedding_dimensions": len(saved.embedding or [])}

    def _persist(self, rows: list[Character | None], source: str, query: str, pagination: dict | None = None) -> dict:
        imported, skipped = [], 0
        for character in rows:
            if character is None:
                skipped += 1
                continue
            saved = self.repository.upsert_character(character)
            self.service._embed(saved)
            imported.append({"id": saved.id, "name": saved.name, "source": saved.source,
                             "external_id": saved.external_id, "image_url": saved.image_url})
        return {"source": source, "query": query, "imported": len(imported), "skipped": skipped,
                "has_next_page": bool((pagination or {}).get("has_next_page")), "items": imported}

    def search_and_import(self, query: str, limit: int = 20, provider: str = "jikan") -> dict:
        query = (query or "").strip()
        if not query:
            raise ValueError("Une recherche est obligatoire.")
        limit = min(max(int(limit), 1), 25)
        rows, pagination = self._search_rows(query, limit, provider)
        return self._persist(rows, provider, query, pagination)
