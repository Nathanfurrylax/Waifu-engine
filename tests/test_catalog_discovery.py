from backend.services.catalog_importer import CatalogImporter
from backend.services.repository import InMemoryRepository
from recommendation_engine.models import Character


class EmbedService:
    def __init__(self, repo):
        self.repo = repo
    def _embed(self, character):
        vector = [0.1, 0.2, 0.3]
        self.repo.save_embedding(character.id, "test-model", vector)
        character.embedding = vector


def test_external_search_is_preview_only_and_import_saves_character_and_embedding():
    repo = InMemoryRepository()
    service = EmbedService(repo)
    importer = CatalogImporter(repo, service)
    importer.anilist.search_characters = lambda *args, **kwargs: {
        "characters": [{
            "id": 812,
            "name": {"full": "Test Waifu"},
            "description": "A calm and kind girl who loves books.",
            "image": {"large": "https://images.example/test.webp"},
            "siteUrl": "https://anilist.co/character/812"
        }],
        "pageInfo": {"hasNextPage": False}
    }

    preview = importer.search("Test Waifu", provider="anilist")
    assert preview["items"][0]["external_id"] == "812"
    assert preview["items"][0]["name"] == "Test Waifu"
    assert repo.all_characters() == []

    imported = importer.import_one("Test Waifu", "anilist", "812")
    assert imported["name"] == "Test Waifu"
    assert imported["embedding_saved"] is True
    assert imported["embedding_dimensions"] == 3
    assert imported["trait_count"] >= 0
    assert len(repo.all_characters()) == 1
    assert repo.has_embedding(imported["id"], "test-model") is True
