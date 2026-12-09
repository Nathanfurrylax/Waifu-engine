"""Comparaison de personnages : traits (Dice pondéré) et embeddings (cosinus)."""
from __future__ import annotations

import math
from typing import Optional

from .feature_extraction import GROUP_WEIGHTS

try:  # numpy accélère le cosinus mais n'est pas obligatoire
    import numpy as _np
except Exception:  # pragma: no cover
    _np = None


def group_similarity(a: Optional[dict], b: Optional[dict]):
    """Coefficient de Dice pondéré par l'intensité (moins sévère que Jaccard quand les
    fiches n'ont pas le même nombre de traits). (None, 0.0) si un côté est inconnu."""
    if not a or not b:
        return None, 0.0
    keys = set(a) | set(b)
    inter = sum(min(a.get(k, (0.0, 0.0))[0], b.get(k, (0.0, 0.0))[0]) for k in keys)
    total = sum(v[0] for v in a.values()) + sum(v[0] for v in b.values())
    sim = 2 * inter / total if total else 0.0
    conf = (sum(v[1] for v in a.values()) + sum(v[1] for v in b.values())) / (len(a) + len(b))
    return sim, conf


def trait_similarity(fa: dict, fb: dict, weights: dict = GROUP_WEIGHTS):
    """(similarité 0..1 | None, confiance 0..1, similarité par groupe).

    Les groupes inconnus d'un côté sont exclus du calcul : ils réduisent la
    confiance (via la couverture) mais ne baissent jamais la similarité.
    """
    num = den = conf = 0.0
    per_group: dict = {}
    for group, w in weights.items():
        sim, c = group_similarity(fa.get(group), fb.get(group))
        if sim is None:
            continue
        per_group[group] = sim
        num += w * sim
        den += w
        conf += w * c
    if den == 0:
        return None, 0.0, per_group
    coverage = den / sum(weights.values())
    return num / den, (conf / den) * coverage, per_group


def cosine(a, b) -> float:
    if a is None or b is None:
        return 0.0
    if _np is not None:
        va, vb = _np.asarray(a, dtype=float), _np.asarray(b, dtype=float)
        na, nb = _np.linalg.norm(va), _np.linalg.norm(vb)
        return float(va @ vb / (na * nb)) if na and nb else 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def pairwise_similarity(fa: dict, ea, fb: dict, eb) -> float:
    """Similarité entre deux candidats (sert à la diversification MMR)."""
    sim, _, _ = trait_similarity(fa, fb)
    parts = []
    if sim is not None:
        parts.append(sim)
    if ea is not None and eb is not None:
        parts.append(max(0.0, cosine(ea, eb)))
    return sum(parts) / len(parts) if parts else 0.0
