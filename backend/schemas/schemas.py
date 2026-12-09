"""Validation des entrées (Pydantic v2)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class TraitIn(BaseModel):
    category: str = Field(min_length=2, max_length=30)
    value: str = Field(min_length=1, max_length=60)
    intensity: float = Field(1.0, ge=0, le=1)
    confidence: float = Field(1.0, ge=0, le=1)


class CharacterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=4000)
    image_url: Optional[str] = Field(None, max_length=500, pattern=r"^https?://")
    traits: list[TraitIn] = Field(default_factory=list, max_length=60)


class RatingIn(BaseModel):
    score: int = Field(ge=1, le=10)


class FeedbackIn(BaseModel):
    value: Literal["like", "neutral", "dislike", "not_interested"]


class WeightsIn(BaseModel):
    """{"archetype:kuudere": 2.5, "universe:fantasy": null}  (null = retirer l'ajustement)."""
    weights: dict[str, Optional[float]] = Field(max_length=100)
