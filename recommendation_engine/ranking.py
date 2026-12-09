"""Calcul des scores C, E, P, D et du score global S, + ranking supervisé optionnel."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .feature_extraction import GROUP_WEIGHTS, data_quality
from .models import ScoreParts
from .preference_learning import weight_to_affinity
from .similarity import cosine, trait_similarity

SCORE_COEF = {"C": 0.35, "E": 0.20, "P": 0.30, "D": 0.15}
EXPLORATION_GROUPS = ("archetype", "universe", "role", "appearance")


@dataclass
class Ref:
    """Personnage de référence (apprécié ou non) servant de comparaison."""
    id: str
    name: str
    feat: dict
    emb: Optional[list]
    signal: float


def global_score(C, E, P, D) -> float:
    """S = 0.35C + 0.20E + 0.30P + 0.15D sur 0..100.

    Un composant inconnu (None) est retiré et les coefficients restants sont
    renormalisés : un manque d'information n'est pas une mauvaise note.
    """
    vals = {"C": C, "E": E, "P": P, "D": D}
    used = {k: v for k, v in vals.items() if v is not None}
    if not used:
        return 0.0
    total = sum(SCORE_COEF[k] for k in used)
    s = sum(SCORE_COEF[k] * v for k, v in used.items()) / total
    return round(100 * max(0.0, min(1.0, s)), 2)


def _weighted_top(pairs: list, k: int):
    """pairs: [(similarité, Ref)] -> moyenne pondérée par le signal des k plus proches."""
    top = sorted(pairs, key=lambda x: -x[0])[:k]
    den = sum(r.signal for _, r in top)
    if not top or den <= 0:
        return None, []
    return sum(s * r.signal for s, r in top) / den, [(r.id, round(s, 4)) for s, r in top]


def compute_parts(cand_feat: dict, cand_emb, liked: list, disliked: list, weights: dict,
                  explored_keys: set, maturity: float, k: int = 3) -> ScoreParts:
    parts = ScoreParts()

    # C : similarité de traits avec les favoris les plus proches (gère plusieurs goûts)
    pairs, confs = [], []
    for r in liked:
        sim, conf, _ = trait_similarity(cand_feat, r.feat)
        if sim is not None:
            pairs.append((sim, r))
            confs.append((sim, conf))
    C, nearest = _weighted_top(pairs, k)
    if C is not None:
        worst = 0.0                                    # pénalité si proche d'un personnage détesté
        for r in disliked:
            sim, _, _ = trait_similarity(cand_feat, r.feat)
            if sim is not None and sim > 0.4:
                worst = max(worst, 0.6 * (sim - 0.4) * abs(r.signal))
        C = max(0.0, C - worst)
    parts.C, parts.nearest = C, nearest

    # E : similarité sémantique (embeddings)
    if cand_emb is not None:
        epairs = [(max(0.0, cosine(cand_emb, r.emb)), r) for r in liked if r.emb is not None]
        parts.E, _ = _weighted_top(epairs, k)

    # P : correspondance avec le profil appris (poids de traits)
    num = den = 0.0
    for group in cand_feat.values():
        for key, (intensity, conf) in group.items():
            w = weights[key].weight if key in weights else 1.0
            num += weight_to_affinity(w) * intensity * conf
            den += intensity * conf
    parts.P = num / den if den else None

    # D : potentiel de découverte = part de traits jamais explorés × affinité
    cand_keys = {key for g in EXPLORATION_GROUPS for key in cand_feat.get(g, {})}
    if cand_keys:
        new = {key for key in cand_keys if key not in explored_keys}
        parts.new_keys = sorted(new)
        familiarity = parts.P if parts.P is not None else 0.5
        parts.D = (len(new) / len(cand_keys)) * (0.4 + 0.6 * familiarity)

    # Confiance : qualité des données × maturité du profil (distincte de la compatibilité)
    if confs:
        top_conf = [c for _, c in sorted(confs, key=lambda x: -x[0])[:k]]
        data = sum(top_conf) / len(top_conf)
    else:
        data = data_quality(cand_feat)
    parts.confidence = round(data * (0.4 + 0.6 * maturity), 4)
    parts.score = global_score(parts.C, parts.E, parts.P, parts.D)
    return parts


class SupervisedRanker:
    """Ranking supervisé (LightGBM si installé, sinon HistGradientBoosting de scikit-learn).

    N'est adopté que s'il bat le score pondéré (corrélation de Spearman) sur un
    jeu de validation chronologique non utilisé pour l'entraînement.
    """
    MIN_SAMPLES = 50

    def __init__(self):
        self.model = None
        self.cols = None            # colonnes utilisables (une colonne 100 % vide est écartée)
        self.metrics: dict = {}

    @staticmethod
    def vectorize(parts: dict) -> list:
        nan = float("nan")
        return [parts.get(k) if parts.get(k) is not None else nan for k in ("C", "E", "P", "D", "confidence")]

    @staticmethod
    def _spearman(a, b) -> float:
        import numpy as np
        if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
            return float("nan")
        ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
        return float(np.corrcoef(ra, rb)[0, 1])

    def fit(self, samples: list) -> bool:
        """samples chronologiques : [(parts_dict, score_base_0_100, signal_-1_1)]."""
        if len(samples) < self.MIN_SAMPLES:
            self.metrics = {"trained": False, "reason": "pas assez de données", "n": len(samples)}
            return False
        import numpy as np
        cut = int(len(samples) * 0.8)
        X = np.array([self.vectorize(s[0]) for s in samples], dtype=float)
        cols = [j for j in range(X.shape[1]) if not np.isnan(X[:, j]).all()]
        if not cols:
            self.metrics = {"trained": False, "reason": "aucune variable exploitable", "n": len(samples)}
            return False
        X = X[:, cols]
        base = np.array([s[1] for s in samples], dtype=float)
        y = np.array([s[2] for s in samples], dtype=float)
        try:
            from lightgbm import LGBMRegressor
            model = LGBMRegressor(n_estimators=120, learning_rate=0.05, num_leaves=8, min_child_samples=5, verbose=-1)
        except Exception:
            from sklearn.ensemble import HistGradientBoostingRegressor
            model = HistGradientBoostingRegressor(max_iter=120, max_depth=3, learning_rate=0.05)
        model.fit(X[:cut], y[:cut])
        rho_model = self._spearman(model.predict(X[cut:]), y[cut:])
        rho_base = self._spearman(base[cut:], y[cut:])
        adopted = bool(rho_model == rho_model and (rho_base != rho_base or rho_model > rho_base))
        self.metrics = {"trained": True, "adopted": adopted, "n": len(samples),
                        "spearman_model": rho_model, "spearman_baseline": rho_base}
        if adopted:
            model.fit(X, y)                      # ré-entraîne sur tout l'historique
            self.model, self.cols = model, cols
        else:
            self.model, self.cols = None, None
        return adopted

    def predict_score(self, parts: dict) -> Optional[float]:
        """Score 0..100 prédit, ou None si aucun modèle adopté."""
        if self.model is None:
            return None
        import numpy as np
        x = np.array([self.vectorize(parts)], dtype=float)[:, self.cols]
        y = float(self.model.predict(x)[0])
        return round(100 * (max(-1.0, min(1.0, y)) + 1) / 2, 2)
