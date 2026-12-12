"""Logique métier : interactions, profil, recommandations (indépendante de FastAPI)."""
from __future__ import annotations

import re
from typing import Optional

from recommendation_engine import RecommendationEngine
from recommendation_engine.embeddings import get_embedder
from recommendation_engine.exploration import adapt_mix
from recommendation_engine.feature_extraction import character_text, extract_traits_from_text, to_features
from recommendation_engine.models import (DEFAULT_MIX, FAMILIES, FEEDBACK_VALUES, Character, Trait)
from recommendation_engine.preference_learning import (LIKED_MIN, build_states, learn_trait_weights,
                                                      maturity, signals, state_signal)
from recommendation_engine.ranking import SupervisedRanker

from .errors import NotFoundError, ValidationError
from .repository import Repository

_TRAIT_KEY = re.compile(r"^[a-z_]{2,30}:[a-z0-9_]{1,60}$")


class RecommendationService:
    def __init__(self, repo: Repository, engine: Optional[RecommendationEngine] = None, embedder=None):
        self.repo = repo
        self.engine = engine or RecommendationEngine()
        self.embedder = embedder or get_embedder("hashing")
        self.repo.use_embedding_model(self.embedder.name)
        self._rankers: dict = {}
        self._catalog_importer = None

    # ------------------------------------------------------------ catalogue
    def search_characters(self, q: Optional[str] = None, limit: int = 50, offset: int = 0) -> list:
        return self.repo.list_characters(q, max(1, min(limit, 200)), max(0, offset))

    def import_jikan_characters(self, query: str, limit: int = 20) -> dict:
        """Compatibilité : importe depuis Jikan."""
        return self.import_catalog_characters("jikan", query, limit)

    def _catalog(self):
        if self._catalog_importer is None:
            from .catalog_importer import CatalogImporter
            self._catalog_importer = CatalogImporter(self.repo, self)
        return self._catalog_importer

    def search_external_characters(self, provider: str, query: str, limit: int = 20) -> dict:
        return self._catalog().search(query, limit, provider)

    def import_external_character(self, provider: str, query: str, external_id: str) -> dict:
        return self._catalog().import_one(query, provider, external_id)

    def import_catalog_characters(self, provider: str, query: str, limit: int = 20) -> dict:
        """Recherche puis importe un fournisseur de catalogue autorisé."""
        return self._catalog().search_and_import(query, limit, provider)

    def verify_catalog_character(self, character_id: str) -> dict:
        character = self.get_character(character_id)
        return {"id": character.id, "name": character.name, "source": character.source,
                "traits_saved": len(character.traits), "embedding_saved": self.repo.has_embedding(character.id, self.embedder.name),
                "embedding_dimensions": len(character.embedding or []) if character.embedding else None}

    def get_character(self, character_id: str) -> Character:
        c = self.repo.get_character(character_id)
        if c is None:
            raise NotFoundError("Personnage introuvable.")
        return c

    def create_character(self, name: str, description: str = "", traits: Optional[list] = None,
                         image_url: Optional[str] = None, source: str = "custom",
                         external_id: Optional[str] = None) -> Character:
        name = (name or "").strip()
        if not name:
            raise ValidationError("Le nom est obligatoire.")
        traits = list(traits or [])
        if not traits:                                   # extraction automatique depuis la description
            traits = extract_traits_from_text(description)
        c = self.repo.upsert_character(Character("", name, description, traits, None, source, external_id, image_url))
        self._embed(c)
        return c

    def _embed(self, c: Character) -> None:
        vec = self.embedder.encode(character_text(c))
        self.repo.save_embedding(c.id, self.embedder.name, vec)
        c.embedding = vec

    def _ensure_embeddings(self, chars: list) -> None:
        for c in chars:
            if c.embedding is None:
                self._embed(c)

    # --------------------------------------------------------- interactions
    def _states(self, user_id: str) -> dict:
        return build_states(self.repo.list_events(user_id))

    def add_favorite(self, user_id: str, character_id: str) -> None:
        self.get_character(character_id)
        if not self._states(user_id).get(character_id, _Empty).favorite:
            self.repo.record_event(user_id, character_id, "favorite_added", {})
        self._after_interaction(user_id)

    def remove_favorite(self, user_id: str, character_id: str) -> None:
        self.get_character(character_id)
        if self._states(user_id).get(character_id, _Empty).favorite:
            self.repo.record_event(user_id, character_id, "favorite_removed", {})
        self._after_interaction(user_id)

    def rate(self, user_id: str, character_id: str, score: int) -> None:
        self.get_character(character_id)
        if not isinstance(score, int) or isinstance(score, bool) or not 1 <= score <= 10:
            raise ValidationError("La note doit être un entier entre 1 et 10.")
        existing = self._states(user_id).get(character_id, _Empty).rating
        if existing == score:
            return
        self.repo.record_event(user_id, character_id, "rating_updated" if existing else "rating_created", {"score": score})
        self._after_interaction(user_id)

    def feedback(self, user_id: str, character_id: str, value: str) -> None:
        self.get_character(character_id)
        if value not in FEEDBACK_VALUES + ("not_interested",):
            raise ValidationError("Valeur de feedback invalide.")
        self.repo.record_event(user_id, character_id, "feedback_changed", {"value": value})
        self._after_interaction(user_id)

    def list_favorites(self, user_id: str) -> list:
        states = self._states(user_id)
        out = []
        for cid, st in states.items():
            if st.favorite and (c := self.repo.get_character(cid)):
                out.append(c)
        return sorted(out, key=lambda c: c.name.lower())

    def my_state(self, user_id: str, character_id: str):
        return self._states(user_id).get(character_id)

    def _after_interaction(self, user_id: str) -> None:
        """Mise à jour du profil à chaque interaction (poids de traits persistés)."""
        by_id = {c.id: c for c in self.repo.all_characters()}
        manual = self.repo.get_preferences(user_id).get("manual_weights", {})
        weights = learn_trait_weights(self._states(user_id), by_id, manual)
        self.repo.save_trait_weights(user_id, weights)

    # ------------------------------------------------------- recommandations
    def recommendations(self, user_id: str, limit: int = 20, refresh: bool = False) -> dict:
        limit = max(1, min(limit, 50))
        events = self.repo.list_events(user_id)
        session = self.repo.latest_session(user_id)
        catalog_size = len(self.repo.all_characters())
        fresh = (session is not None and session.meta.get("n_events") == len(events)
                 and session.meta.get("n_catalog") == catalog_size)
        if session and fresh and not refresh:
            return {"items": session.items[:limit], "meta": {**session.meta, "cached": True}}

        chars = self.repo.all_characters()
        self._ensure_embeddings(chars)
        states = build_states(events)
        prefs = self.repo.get_preferences(user_id)
        mix = self._current_mix(user_id, prefs, states)
        manual = prefs.get("manual_weights", {})
        if refresh:
            self._maybe_train(user_id, states)
        ranker = self._rankers.get(user_id)

        exclude = {r.character_id for r in session.items} if (session and fresh and refresh) else set()
        result = self.engine.recommend(chars, states, limit, mix, manual, exclude, ranker)
        if exclude and len(result.items) < limit:        # catalogue épuisé : on repart sans exclusion
            result = self.engine.recommend(chars, states, limit, mix, manual, set(), ranker)

        saved = self.repo.save_session(user_id, result.items, {**result.meta, "n_events": len(events), "n_catalog": len(chars)})
        for r in saved.items:
            self.repo.record_rec_event(user_id, r.id, "shown")
        self.repo.save_trait_weights(user_id, result.weights)
        return {"items": saved.items, "meta": {**result.meta, "cached": False}}

    def explanation(self, user_id: str, rec_id: str) -> dict:
        rec = self.repo.get_recommendation(user_id, rec_id)
        if rec is None:
            raise NotFoundError("Recommandation introuvable.")
        self.repo.record_rec_event(user_id, rec_id, "opened")
        return {"recommendation": rec, "character": self.get_character(rec.character_id)}

    def history(self, user_id: str, limit: int = 100) -> list:
        return self.repo.history(user_id, max(1, min(limit, 500)))

    # --------------------------------------------------------------- profil
    def profile(self, user_id: str) -> dict:
        states = self._states(user_id)
        sig = signals(states)
        by_id = {c.id: c for c in self.repo.all_characters()}
        manual = self.repo.get_preferences(user_id).get("manual_weights", {})
        weights = learn_trait_weights(states, by_id, manual)
        ranked = sorted(weights.items(), key=lambda kv: kv[1].weight)

        def row(kv):
            k, w = kv
            return {"trait": k, "weight": w.weight, "confidence": w.confidence,
                    "positive": w.positive_count, "negative": w.negative_count}

        liked = [cid for cid, s in sig.items() if s >= LIKED_MIN and cid in by_id]
        from recommendation_engine.preference_learning import cluster_tastes
        clusters = cluster_tastes([(cid, to_features(by_id[cid]), sig[cid]) for cid in liked])
        session = self.repo.latest_session(user_id)
        return {
            "n_signals": len(sig), "maturity": round(maturity(len(sig)), 3),
            "favorites": sum(1 for s in states.values() if s.favorite),
            "ratings": sum(1 for s in states.values() if s.rating is not None),
            "top_traits": [row(kv) for kv in reversed(ranked[-10:]) if kv[1].weight > 1.0],
            "avoided_traits": [row(kv) for kv in ranked[:10] if kv[1].weight < 1.0],
            "taste_groups": [[by_id[c].name for c in cl] for cl in clusters],
            "mix": self.repo.get_preferences(user_id).get("mix", DEFAULT_MIX),
            "manual_weights": manual,
            "threshold": session.meta.get("threshold") if session else None,
        }

    def update_weights(self, user_id: str, weights: dict) -> dict:
        prefs = self.repo.get_preferences(user_id)
        manual = dict(prefs.get("manual_weights", {}))
        for key, value in weights.items():
            if not _TRAIT_KEY.match(key):
                raise ValidationError(f"Clé de trait invalide : {key!r} (format catégorie:valeur).")
            if value is None:
                manual.pop(key, None)
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 3:
                raise ValidationError("Un poids doit être un nombre entre 0 et 3.")
            manual[key] = float(value)
        prefs["manual_weights"] = manual
        self.repo.set_preferences(user_id, prefs)
        self._after_interaction(user_id)
        return self.profile(user_id)

    # ---------------------------------------------------------- apprentissage
    def _current_mix(self, user_id: str, prefs: dict, states: dict) -> dict:
        mix = prefs.get("mix") or dict(DEFAULT_MIX)
        stats = {f: [0, 0] for f in FAMILIES}
        seen = set()
        for _, rec in self.repo.history(user_id, 500):
            if rec.character_id in seen or rec.category not in stats:
                continue
            st = states.get(rec.character_id)
            if st is None or not st.interacted:
                continue
            seen.add(rec.character_id)
            stats[rec.category][0] += 1
            stats[rec.category][1] += (state_signal(st) or 0) >= 0.3
        new = adapt_mix(mix, {f: tuple(v) for f, v in stats.items()})
        if new != mix:
            prefs["mix"] = new
            self.repo.set_preferences(user_id, prefs)
        return new

    def _maybe_train(self, user_id: str, states: dict) -> None:
        samples, seen = [], set()
        for _, rec in reversed(self.repo.history(user_id, 500)):
            st = states.get(rec.character_id)
            sig = state_signal(st) if st else None
            if rec.character_id in seen or sig is None or not rec.parts:
                continue
            seen.add(rec.character_id)
            samples.append((rec.parts, rec.parts.get("score", 0.0), sig))
        samples.reverse()
        ranker = self._rankers.get(user_id) or SupervisedRanker()
        ranker.fit(samples)
        self._rankers[user_id] = ranker


class _EmptyState:
    favorite = False
    rating = None


_Empty = _EmptyState()
