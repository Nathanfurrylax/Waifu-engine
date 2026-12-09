"""Seuil de compatibilité dynamique (0..100)."""
from __future__ import annotations


def dynamic_threshold(n_signals: int, scores: list, target: int = 20,
                      floor: float = 40.0, ceiling: float = 92.0, step: float = 2.5) -> float:
    """Souple pour un profil débutant (~55), plus sélectif pour un profil avancé (~82).

    - beaucoup de candidats au-dessus du seuil de base -> on monte (sélection plus exigeante) ;
    - trop peu de candidats -> on descend par paliers jusqu'à `floor`.
    """
    if not scores:
        return floor
    maturity = min(1.0, n_signals / 30)
    thr = 55.0 + 27.0 * maturity
    ordered = sorted(scores, reverse=True)
    keep_max = 3 * target
    if len(ordered) > keep_max and ordered[keep_max - 1] > thr:
        thr = ordered[keep_max - 1]
    thr = min(thr, ceiling)
    while thr > floor and sum(s >= thr for s in scores) < target:
        thr -= step
    return round(max(floor, thr), 1)
