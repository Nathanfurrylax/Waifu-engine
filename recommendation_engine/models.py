"""Structures de données partagées par le moteur (aucune dépendance externe)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

DIRECT = "direct"
NEIGHBOR = "similar_discovery"
FREE = "free_exploration"
FAMILIES = (DIRECT, NEIGHBOR, FREE)
DEFAULT_MIX = {DIRECT: 0.40, NEIGHBOR: 0.35, FREE: 0.25}

EVENT_TYPES = (
    "favorite_added", "favorite_removed", "rating_created", "rating_updated",
    "feedback_changed", "not_interested",
)
FEEDBACK_VALUES = ("like", "neutral", "dislike")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Trait:
    category: str
    value: str
    intensity: float = 1.0
    confidence: float = 1.0
    provenance: str = "manual"          # manual | api | auto

    @property
    def key(self) -> str:
        return f"{self.category}:{self.value}"


@dataclass
class Character:
    id: str
    name: str
    description: str = ""
    traits: list[Trait] = field(default_factory=list)
    embedding: Optional[list[float]] = None
    source: str = "custom"              # custom | anilist | myanimelist
    external_id: Optional[str] = None
    image_url: Optional[str] = None


@dataclass
class Event:
    user_id: str
    character_id: str
    event_type: str
    payload: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=utcnow)
    id: Optional[int] = None


@dataclass
class CharacterState:
    """État courant d'un personnage pour un utilisateur (rejoué depuis le journal)."""
    favorite: bool = False
    rating: Optional[int] = None
    feedback: Optional[str] = None      # like | neutral | dislike
    not_interested: bool = False

    @property
    def interacted(self) -> bool:
        return self.favorite or self.rating is not None or self.feedback is not None or self.not_interested


@dataclass
class TraitWeight:
    weight: float = 1.0                 # 0..3 (1 = neutre)
    confidence: float = 0.0             # 0..1
    positive_count: int = 0
    negative_count: int = 0


@dataclass
class ScoreParts:
    C: Optional[float] = None           # similarité des caractéristiques (0..1)
    E: Optional[float] = None           # similarité sémantique (0..1)
    P: Optional[float] = None           # correspondance avec le profil appris (0..1)
    D: Optional[float] = None           # potentiel de découverte (0..1)
    confidence: float = 0.0             # 0..1
    score: float = 0.0                  # 0..100
    nearest: list = field(default_factory=list)   # [(character_id, similarité)]
    new_keys: list = field(default_factory=list)  # traits jamais explorés par l'utilisateur


@dataclass
class Recommendation:
    character_id: str
    compatibility: float                # 0..100
    confidence: float                   # 0..100
    category: str
    reasons: list = field(default_factory=list)
    text: list = field(default_factory=list)
    parts: dict = field(default_factory=dict)
    model_version: str = "1.0.0"
    id: Optional[str] = None
