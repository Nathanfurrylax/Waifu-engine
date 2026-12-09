"""Familles de recommandations, mix d'exploration (40/35/25) et sélection."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .diversification import mmr
from .models import DEFAULT_MIX, DIRECT, FAMILIES, FREE, NEIGHBOR, ScoreParts

DIRECT_MIN_C = 0.40  # avec Dice : même archétype + quelques traits communs
_FALLBACK = {DIRECT: (NEIGHBOR, FREE), NEIGHBOR: (FREE, DIRECT), FREE: (NEIGHBOR, DIRECT)}


@dataclass
class Candidate:
    id: str
    family: str
    score: float                  # compatibilité 0..100
    relevance: float              # pertinence utilisée par MMR (dépend de la famille)
    parts: ScoreParts
    feat: dict = field(default_factory=dict)
    emb: Optional[list] = None


def classify(parts: ScoreParts, cand_keys: set, positive: set) -> str:
    """direct : très proche des favoris ; voisine : traits en commun mais nouveau archétype/univers ;
    libre : sort des habitudes."""
    if parts.C is not None and parts.C >= DIRECT_MIN_C:
        return DIRECT
    if parts.C is not None and (cand_keys & positive) and parts.new_keys:
        return NEIGHBOR
    return FREE


def relevance(family: str, parts: ScoreParts) -> float:
    if family == FREE:   # l'exploration libre est classée surtout sur le potentiel de découverte
        d = parts.D if parts.D is not None else 0.0
        return 0.6 * 100 * d + 0.4 * parts.score
    return parts.score


def mix_counts(limit: int = 20, mix: dict = DEFAULT_MIX) -> dict:
    """20 -> {direct: 8, similar_discovery: 7, free_exploration: 5}."""
    total = sum(mix.values()) or 1.0
    d = round(limit * mix.get(DIRECT, 0) / total)
    n = round(limit * mix.get(NEIGHBOR, 0) / total)
    n = min(n, limit - d)
    return {DIRECT: d, NEIGHBOR: n, FREE: max(0, limit - d - n)}


def select(cands: list, limit: int, mix: dict, sim, lam: float = 0.7) -> list:
    """Respecte le mix par famille avec MMR partagé, puis comble les manques."""
    pools = {f: sorted((c for c in cands if c.family == f), key=lambda c: -c.relevance) for f in FAMILIES}
    counts = mix_counts(limit, mix)
    chosen: list = []
    for fam in FAMILIES:
        picked = mmr(pools[fam], sim, counts[fam], lam, selected=chosen)
        chosen += picked
        pools[fam] = [c for c in pools[fam] if c not in picked]
    for fam in FAMILIES:                                   # comble les familles incomplètes
        missing = counts[fam] - sum(1 for c in chosen if c.family == fam)
        for src in _FALLBACK[fam]:
            if missing <= 0:
                break
            picked = mmr(pools[src], sim, missing, lam, selected=chosen)
            chosen += picked
            pools[src] = [c for c in pools[src] if c not in picked]
            missing -= len(picked)
    return _interleave(chosen)


def _interleave(chosen: list) -> list:
    by = {f: sorted((c for c in chosen if c.family == f), key=lambda c: -c.score) for f in FAMILIES}
    out = []
    while any(by.values()):
        for f in FAMILIES:
            if by[f]:
                out.append(by[f].pop(0))
    return out


def adapt_mix(mix: dict, stats: dict, step: float = 0.05, min_share: float = 0.10, min_shown: int = 10) -> dict:
    """Ajuste les proportions selon les réactions. stats = {famille: (montrées, appréciées)}."""
    rates = {f: (stats[f][1] / stats[f][0]) for f in FAMILIES if f in stats and stats[f][0] >= min_shown}
    if len(rates) < 2:
        return dict(mix)
    best, worst = max(rates, key=rates.get), min(rates, key=rates.get)
    if best == worst or rates[best] - rates[worst] < 0.1 or mix[worst] - step < min_share:
        return dict(mix)
    new = dict(mix)
    new[best] += step
    new[worst] -= step
    total = sum(new.values())
    return {f: round(v / total, 4) for f, v in new.items()}
