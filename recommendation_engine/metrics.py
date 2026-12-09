"""Indicateurs de qualité : Precision@K, Recall@K, NDCG@K, Diversity@K, Coverage, Novelty, Feedback Rate."""
from __future__ import annotations

import math


def precision_at_k(recommended: list, relevant: set, k: int) -> float:
    top = recommended[:k]
    return sum(1 for r in top if r in relevant) / len(top) if top else 0.0


def recall_at_k(recommended: list, relevant: set, k: int) -> float:
    return sum(1 for r in recommended[:k] if r in relevant) / len(relevant) if relevant else 0.0


def ndcg_at_k(recommended: list, gains: dict, k: int) -> float:
    """gains: {character_id: gain >= 0} (ex. signal positif)."""
    dcg = sum(gains.get(r, 0.0) / math.log2(i + 2) for i, r in enumerate(recommended[:k]))
    ideal = sorted(gains.values(), reverse=True)[:k]
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def diversity_at_k(recommended: list, sim, k: int) -> float:
    """1 - similarité moyenne entre paires (sim(a, b) -> 0..1)."""
    top = recommended[:k]
    pairs = [(a, b) for i, a in enumerate(top) for b in top[i + 1:]]
    return 1 - sum(sim(a, b) for a, b in pairs) / len(pairs) if pairs else 0.0


def coverage(recommended_ids: set, catalog_size: int) -> float:
    return len(recommended_ids) / catalog_size if catalog_size else 0.0


def novelty(recommended: list, popularity: dict, k: int) -> float:
    """popularity: {id: part des utilisateurs l'ayant déjà vu (0..1)} ; plus bas = plus nouveau."""
    top = recommended[:k]
    return sum(1 - popularity.get(r, 0.0) for r in top) / len(top) if top else 0.0


def feedback_rate(shown: int, evaluated: int) -> float:
    return evaluated / shown if shown else 0.0
