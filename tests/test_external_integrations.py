from __future__ import annotations

import pytest

from backend.integrations.anilist import AniListClient
from backend.integrations.canelacho import CanelachoClient
from backend.integrations.nekosapi import NekosAPIClient
from backend.integrations.mywaifulist import MyWaifuListClient, MyWaifuListError
from backend.services.catalog_importer import CatalogImporter
from backend.services.repository import InMemoryRepository


class Response:
    def __init__(self, payload):
        self.payload = payload
    def raise_for_status(self):
        return None
    def json(self):
        return self.payload


class FakeHTTP:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []
    def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return Response(self.payload)
    def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return Response(self.payload)


def test_nekosapi_always_requests_safe_rating():
    fake = FakeHTTP({"items": [{"id": "img-1", "url": "https://cdn.example/img.webp"}], "count": 1})
    result = NekosAPIClient(client=fake).search_images(["kemonomimi"], limit=5)
    assert result["count"] == 1
    assert fake.calls[0][2]["params"]["rating"] == "safe"
    assert fake.calls[0][2]["params"]["tags"] == "kemonomimi"


def test_anilist_graphql_search_payload():
    fake = FakeHTTP({"data": {"Page": {"pageInfo": {"hasNextPage": False}, "characters": [{"id": 42}]}}})
    result = AniListClient(client=fake).search_characters("Frieren", per_page=10)
    assert result["characters"][0]["id"] == 42
    assert fake.calls[0][0] == "POST"
    assert fake.calls[0][2]["json"]["variables"]["search"] == "Frieren"


def test_canelacho_search_uses_anime_filter():
    fake = FakeHTTP({"success": True, "data": [{"id": 1, "fullName": "Test Hero"}]})
    result = CanelachoClient(client=fake).search_characters("Naruto", limit=8)
    assert result["data"][0]["fullName"] == "Test Hero"
    assert fake.calls[0][2]["params"]["anime"] == "Naruto"


def test_catalog_importer_normalizes_and_persists_anilist():
    repo = InMemoryRepository()
    class Service:
        def _embed(self, character):
            character.embedding = [0.0]
    importer = CatalogImporter(repo, Service())
    importer.anilist.search_characters = lambda *a, **k: {
        "characters": [{"id": 99, "name": {"full": "Example Character"},
                        "description": "Calm and kind.", "image": {"large": "https://img.example/a.jpg"},
                        "siteUrl": "https://anilist.co/character/99"}],
        "pageInfo": {"hasNextPage": False}
    }
    result = importer.search_and_import("Example", provider="anilist")
    assert result["imported"] == 1
    saved = repo.all_characters()[0]
    assert saved.name == "Example Character"
    assert saved.source == "anilist"
    assert saved.external_id == "99"


def test_mywaifulist_requires_developer_key():
    with pytest.raises(MyWaifuListError):
        MyWaifuListClient().request("characters")
