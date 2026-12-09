"""Orchestrateur : favoris + feedback -> profil -> scores -> seuil -> exploration -> MMR."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .dynamic_threshold import dynamic_threshold
from .exploration import Candidate, classify, mix_counts, relevance, select
from .explanations import build_explanation
from .feature_extraction import to_features, trait_keys
from .models import DEFAULT_MIX, Character, Recommendation
from .preference_learning import (DISLIKED_MAX, LIKED_MIN, cluster_tastes, learn_trait_weights,
                                  maturity, positive_keys, signals)
from .ranking import Ref, SupervisedRanker, compute_parts
from .similarity import pairwise_similarity, trait_similarity

NOT_INTERESTED_BLOCK = 0.85      # similarité au-delà de laquelle on évite de reproposer


@dataclass
class RecommendationResult:
    items: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    weights: dict = field(default_factory=dict)


class RecommendationEngine:
    VERSION = "1.0.0"

    def __init__(self, ranker: Optional[SupervisedRanker] = None, mmr_lambda: float = 0.7):
        self.ranker = ranker
        self.mmr_lambda = mmr_lambda

    def recommend(self, characters: list, states: dict, limit: int = 20, mix: dict | None = None,
                  manual_weights: dict | None = None, exclude_ids: set | None = None,
                  ranker: Optional[SupervisedRanker] = None) -> RecommendationResult:
        mix = mix or DEFAULT_MIX
        ranker = ranker or self.ranker
        by_id: dict = {c.id: c for c in characters}
        feats = {c.id: to_features(c) for c in characters}
        sig = signals(states)
        mat = maturity(len(sig))
        weights = learn_trait_weights(states, by_id, manual_weights)

        def ref(cid: str) -> Ref:
            c = by_id[cid]
            return Ref(cid, c.name, feats[cid], c.embedding, sig[cid])

        liked = [ref(cid) for cid, s in sig.items() if s >= LIKED_MIN and cid in by_id]
        disliked = [ref(cid) for cid, s in sig.items() if s <= DISLIKED_MAX and cid in by_id]
        blocked = [feats[cid] for cid, st in states.items() if st.not_interested and cid in by_id]
        explored: set = set()
        for cid in sig:
            if cid in feats:
                explored |= trait_keys(feats[cid])
        positive = positive_keys(weights)

        interacted = {cid for cid, st in states.items() if st.interacted}
        skip = interacted | set(exclude_ids or ())
        scored: list = []
        for c in characters:
            if c.id in skip:
                continue
            f = feats[c.id]
            if any((s := trait_similarity(f, bf)[0]) is not None and s >= NOT_INTERESTED_BLOCK for bf in blocked):
                continue                                        # anti-insistance
            parts = compute_parts(f, c.embedding, liked, disliked, weights, explored, mat)
            if ranker is not None:
                predicted = ranker.predict_score({"C": parts.C, "E": parts.E, "P": parts.P, "D": parts.D,
                                                  "confidence": parts.confidence})
                if predicted is not None:
                    parts.score = round(0.5 * parts.score + 0.5 * predicted, 2)
            family = classify(parts, trait_keys(f), positive)
            scored.append(Candidate(c.id, family, parts.score, relevance(family, parts), parts, f, c.embedding))

        thr = dynamic_threshold(len(sig), [x.score for x in scored], target=limit)
        free_min = max(30.0, thr - 20.0)
        kept = [x for x in scored if x.score >= (free_min if x.family == "free_exploration" else thr)]

        cache: dict = {}
        index = {x.id: x for x in kept}

        def sim(a: str, b: str) -> float:
            key = (a, b) if a < b else (b, a)
            if key not in cache:
                xa, xb = index[a], index[b]
                cache[key] = pairwise_similarity(xa.feat, xa.emb, xb.feat, xb.emb)
            return cache[key]

        chosen = select(kept, limit, mix, sim, self.mmr_lambda)
        refs = {r.id: r for r in liked}
        items = []
        for x in chosen:
            per_group, near_name = {}, None
            if x.parts.nearest:
                nid = x.parts.nearest[0][0]
                near_name = by_id[nid].name
                _, _, per_group = trait_similarity(x.feat, refs[nid].feat)
            shared = sorted(trait_keys(x.feat) & positive)
            reasons, text = build_explanation(x.family, per_group, near_name, shared, x.parts.new_keys)
            items.append(Recommendation(
                character_id=x.id, compatibility=round(x.score, 1),
                confidence=round(x.parts.confidence * 100, 1), category=x.family,
                reasons=reasons, text=text,
                parts={"C": x.parts.C, "E": x.parts.E, "P": x.parts.P, "D": x.parts.D,
                       "confidence": x.parts.confidence, "score": x.parts.score},
                model_version=self.VERSION))

        clusters = cluster_tastes([(r.id, r.feat, r.signal) for r in liked])
        meta = {"threshold": thr, "maturity": round(mat, 3), "n_signals": len(sig),
                "n_candidates": len(scored), "n_selected": len(items),
                "mix": mix_counts(limit, mix), "taste_clusters": clusters,
                "ranker": (ranker.metrics if ranker else None)}
        return RecommendationResult(items, meta, weights)
