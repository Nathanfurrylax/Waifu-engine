"""Apprentissage des préférences à partir du journal d'événements.

Principe : l'état courant est rejoué depuis le journal (dernier événement valide
gagne), puis les poids de traits sont recalculés *depuis zéro*. Une évaluation
modifiée ou un favori retiré n'est donc jamais compté deux fois.
"""
from __future__ import annotations

import math
from typing import Iterable

from .feature_extraction import to_features
from .models import Character, CharacterState, Event, TraitWeight
from .similarity import trait_similarity

FEEDBACK_SIGNAL = {"like": 0.6, "neutral": 0.0, "dislike": -0.8}
NOT_INTERESTED_SIGNAL = -0.5
LIKED_MIN = 0.2
DISLIKED_MAX = -0.3
MATURITY_FULL = 30            # nombre de signaux pour un profil « avancé »


def build_states(events: Iterable[Event]) -> dict:
    """Rejoue le journal (trié par date) -> {character_id: CharacterState}."""
    states: dict = {}
    for ev in sorted(events, key=lambda e: (e.created_at, e.id or 0)):
        st = states.setdefault(ev.character_id, CharacterState())
        t = ev.event_type
        if t == "favorite_added":
            st.favorite = True
        elif t == "favorite_removed":
            st.favorite = False
        elif t in ("rating_created", "rating_updated"):
            score = int(ev.payload.get("score", 0))
            st.rating = score if 1 <= score <= 10 else st.rating
        elif t == "feedback_changed":
            value = ev.payload.get("value")
            if value == "not_interested":
                st.not_interested, st.feedback = True, None
            elif value in FEEDBACK_SIGNAL:
                st.feedback, st.not_interested = value, False
            elif value is None:
                st.feedback = None
        elif t == "not_interested":
            st.not_interested = True
    return states


def state_signal(st: CharacterState):
    """Signal global dans [-1, 1], ou None s'il n'y a aucun avis exploitable."""
    parts = []
    if st.rating is not None:
        parts.append((st.rating - 5.5) / 4.5)           # 1 -> -1, 10 -> +1
    if st.feedback is not None:
        parts.append(FEEDBACK_SIGNAL[st.feedback])
    if st.not_interested:
        parts.append(NOT_INTERESTED_SIGNAL)
    base = sum(parts) / len(parts) if parts else None
    if st.favorite:                                       # favori = signal positif fort
        return 1.0 if base is None else (1.0 + base) / 2
    if base is None or (st.feedback == "neutral" and len(parts) == 1):
        return base
    return base


def signals(states: dict) -> dict:
    return {cid: s for cid, st in states.items() if (s := state_signal(st)) is not None}


def maturity(n_signals: int) -> float:
    return min(1.0, n_signals / MATURITY_FULL)


def learn_trait_weights(states: dict, characters: dict, manual: dict | None = None) -> dict:
    """{clé_trait: TraitWeight}. Poids 0..3 (1 = neutre), confiance croissante avec les preuves."""
    acc: dict = {}
    for cid, s in signals(states).items():
        char = characters.get(cid)
        if char is None:
            continue
        for group in to_features(char).values():
            for key, (intensity, conf) in group.items():
                a = acc.setdefault(key, [0.0, 0, 0, 0])      # somme, n, positifs, négatifs
                a[0] += s * intensity * conf
                a[1] += 1
                a[2] += s > 0.1
                a[3] += s < -0.1
    weights = {}
    for key, (total, n, pos, neg) in acc.items():
        avg = total / n
        shrink = n / (n + 2)
        w = max(0.0, min(3.0, 1.0 + 2.0 * avg * shrink))
        weights[key] = TraitWeight(round(w, 4), round(1 - math.exp(-n / 4), 4), int(pos), int(neg))
    for key, w in (manual or {}).items():                    # ajustements manuels prioritaires
        base = weights.get(key, TraitWeight())
        weights[key] = TraitWeight(max(0.0, min(3.0, float(w))), 1.0, base.positive_count, base.negative_count)
    return weights


def weight_to_affinity(w: float) -> float:
    """Poids 0..3 -> affinité 0..1 (1.0 = neutre = 0.5)."""
    return 0.5 * w if w <= 1 else min(1.0, 0.5 + 0.25 * (w - 1))


def positive_keys(weights: dict, threshold: float = 1.3) -> set:
    return {k for k, w in weights.items() if w.weight >= threshold}


def cluster_tastes(liked: list, threshold: float = 0.35) -> list:
    """Regroupe les favoris en « goûts » (clustering glouton par similarité de traits).

    liked : [(character_id, features, signal)] -> liste de listes d'identifiants.
    """
    clusters: list = []
    for cid, feat, _ in sorted(liked, key=lambda x: -x[2]):
        for cl in clusters:
            sim, _, _ = trait_similarity(feat, cl["seed"])
            if sim is not None and sim >= threshold:
                cl["ids"].append(cid)
                break
        else:
            clusters.append({"seed": feat, "ids": [cid]})
    return [c["ids"] for c in clusters]
