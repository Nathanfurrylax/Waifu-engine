"""Diversification MMR (Maximal Marginal Relevance)."""
from __future__ import annotations


def mmr(candidates: list, sim, k: int, lam: float = 0.7, selected: list | None = None) -> list:
    """Choisit k candidats en maximisant pertinence ET différence avec ceux déjà retenus.

    candidates : objets avec .id et .relevance (0..100)
    sim(id_a, id_b) -> 0..1
    selected : candidats déjà retenus ailleurs (comptent dans la redondance)
    """
    pool = list(candidates)
    chosen: list = []
    reference = list(selected or [])
    while pool and len(chosen) < k:
        def value(c):
            redundancy = max((sim(c.id, s.id) for s in reference + chosen), default=0.0)
            return lam * (c.relevance / 100.0) - (1 - lam) * redundancy
        best = max(pool, key=value)
        chosen.append(best)
        pool.remove(best)
    return chosen
