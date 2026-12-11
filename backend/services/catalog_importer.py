"""Import contrôlé des personnages externes dans le repository courant."""
from __future__ import annotations

from recommendation_engine.feature_extraction import extract_traits_from_text
from recommendation_engine.models import Character

from ..integrations.jikan import JikanClient


class CatalogImporter:
    def __init__(self, repository, embedder_service):
        self.repository = repository
        self.service = embedder_service
        self.jikan = JikanClient()

    @staticmethod
    def _normalize_jikan(row: dict) -> Character | None:
        mal_id = row.get("mal_id")
        name = (row.get("name") or row.get("name_kanji") or "").strip()
        if not mal_id or not name:
            return None
        images = row.get("images") or {}
        jpg = images.get("jpg") or {}
        image = jpg.get("image_url") or jpg.get("large_image_url")
        about = (row.get("about") or "").strip()
        description = about[:5000]
        traits = extract_traits_from_text(description) if description else []
        return Character("", name, description, traits, None, "jikan", str(mal_id), image)

    def search_and_import(self, query: str, limit: int = 20) -> dict:
        query = (query or "").strip()
        if not query:
            raise ValueError("Une recherche est obligatoire.")
        limit = min(max(int(limit), 1), 25)
        payload = self.jikan.search_characters(query, limit=limit)
        imported, skipped = [], 0
        for row in payload.get("data", []):
            character = self._normalize_jikan(row)
            if character is None:
                skipped += 1
                continue
            saved = self.repository.upsert_character(character)
            # Génère l'embedding immédiatement pour rendre le personnage recommandable.
            self.service._embed(saved)
            imported.append({"id": saved.id, "name": saved.name, "source": saved.source,
                             "external_id": saved.external_id, "image_url": saved.image_url})
        pagination = payload.get("pagination") or {}
        return {"source": "jikan", "query": query, "imported": len(imported), "skipped": skipped,
                "has_next_page": bool(pagination.get("has_next_page")), "items": imported}
