"""Accès aux données : interface + implémentation en mémoire (dev et tests)."""
from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from recommendation_engine.models import Character, Event, Recommendation, TraitWeight, utcnow


@dataclass
class Session:
    id: str
    user_id: str
    created_at: datetime
    items: list = field(default_factory=list)       # list[Recommendation]
    meta: dict = field(default_factory=dict)


class Repository(ABC):
    def use_embedding_model(self, name: str) -> None:
        """Indique quel modèle d'embeddings charger avec les personnages (optionnel)."""

    # --- catalogue -----------------------------------------------------
    @abstractmethod
    def list_characters(self, q: Optional[str] = None, limit: int = 50, offset: int = 0) -> list: ...
    @abstractmethod
    def all_characters(self) -> list: ...
    @abstractmethod
    def get_character(self, character_id: str) -> Optional[Character]: ...
    @abstractmethod
    def upsert_character(self, character: Character) -> Character: ...
    @abstractmethod
    def save_embedding(self, character_id: str, model_name: str, vector: list) -> None: ...
    @abstractmethod
    def has_embedding(self, character_id: str, model_name: str) -> bool: ...

    # --- interactions --------------------------------------------------
    @abstractmethod
    def record_event(self, user_id: str, character_id: str, event_type: str, payload: dict) -> Event: ...
    @abstractmethod
    def list_events(self, user_id: str) -> list: ...

    # --- profil --------------------------------------------------------
    @abstractmethod
    def load_trait_weights(self, user_id: str) -> dict: ...
    @abstractmethod
    def save_trait_weights(self, user_id: str, weights: dict) -> None: ...
    @abstractmethod
    def get_preferences(self, user_id: str) -> dict: ...
    @abstractmethod
    def set_preferences(self, user_id: str, prefs: dict) -> None: ...

    # --- recommandations -----------------------------------------------
    @abstractmethod
    def save_session(self, user_id: str, items: list, meta: dict) -> Session: ...
    @abstractmethod
    def latest_session(self, user_id: str) -> Optional[Session]: ...
    @abstractmethod
    def history(self, user_id: str, limit: int = 100) -> list: ...      # [(created_at, Recommendation)]
    @abstractmethod
    def get_recommendation(self, user_id: str, rec_id: str) -> Optional[Recommendation]: ...
    @abstractmethod
    def record_rec_event(self, user_id: str, rec_id: str, event_type: str) -> None: ...

    # --- identités externes --------------------------------------------
    @abstractmethod
    def resolve_discord_user(self, discord_id: str) -> str: ...


class InMemoryRepository(Repository):
    def __init__(self, characters: Optional[list] = None):
        self.characters: dict = {c.id: c for c in (characters or [])}
        self.embeddings: dict = {}
        self.events: dict = {}
        self.weights: dict = {}
        self.prefs: dict = {}
        self.sessions: dict = {}
        self.rec_events: list = []
        self.discord: dict = {}
        self._eid = 0

    def list_characters(self, q=None, limit=50, offset=0):
        items = sorted(self.characters.values(), key=lambda c: c.name.lower())
        if q:
            ql = q.lower()
            items = [c for c in items if ql in c.name.lower()]
        return items[offset:offset + limit]

    def all_characters(self):
        return list(self.characters.values())

    def get_character(self, character_id):
        return self.characters.get(character_id)

    def upsert_character(self, character):
        if not character.id:
            character.id = str(uuid.uuid4())
        self.characters[character.id] = character
        return character

    def save_embedding(self, character_id, model_name, vector):
        self.embeddings[(character_id, model_name)] = vector
        if character_id in self.characters:
            self.characters[character_id].embedding = vector

    def has_embedding(self, character_id, model_name):
        return (character_id, model_name) in self.embeddings

    def record_event(self, user_id, character_id, event_type, payload):
        self._eid += 1
        ev = Event(user_id, character_id, event_type, dict(payload), utcnow(), self._eid)
        self.events.setdefault(user_id, []).append(ev)
        return ev

    def list_events(self, user_id):
        return list(self.events.get(user_id, []))

    def load_trait_weights(self, user_id):
        return dict(self.weights.get(user_id, {}))

    def save_trait_weights(self, user_id, weights):
        self.weights[user_id] = dict(weights)

    def get_preferences(self, user_id):
        return dict(self.prefs.get(user_id, {}))

    def set_preferences(self, user_id, prefs):
        self.prefs[user_id] = dict(prefs)

    def save_session(self, user_id, items, meta):
        for r in items:
            r.id = r.id or str(uuid.uuid4())
        s = Session(str(uuid.uuid4()), user_id, utcnow(), list(items), dict(meta))
        self.sessions.setdefault(user_id, []).append(s)
        return s

    def latest_session(self, user_id):
        sessions = self.sessions.get(user_id, [])
        return sessions[-1] if sessions else None

    def history(self, user_id, limit=100):
        rows = [(s.created_at, r) for s in self.sessions.get(user_id, []) for r in s.items]
        return rows[-limit:]

    def get_recommendation(self, user_id, rec_id):
        for s in self.sessions.get(user_id, []):
            for r in s.items:
                if r.id == rec_id:
                    return r
        return None

    def record_rec_event(self, user_id, rec_id, event_type):
        self.rec_events.append((user_id, rec_id, event_type, utcnow()))

    def resolve_discord_user(self, discord_id):
        if discord_id not in self.discord:
            self.discord[discord_id] = str(uuid.uuid5(uuid.NAMESPACE_URL, f"discord:{discord_id}"))
        return self.discord[discord_id]
