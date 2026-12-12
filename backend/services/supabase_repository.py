"""Implémentation Supabase/PostgreSQL (supabase-py v2, clé de service côté serveur uniquement).

⚠️ Non testée automatiquement dans ce dépôt (nécessite un projet Supabase) :
lance-la d'abord sur un projet de test avec database/schema.sql appliqué.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Optional

from recommendation_engine.models import Character, Event, Recommendation, Trait, TraitWeight

from .repository import Repository, Session

_CHAR_SELECT = ("id,name,description,image_url,source,external_id,"
                "character_traits(intensity,confidence,provenance,traits(category,value))")
_PAGE = 1000


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class SupabaseRepository(Repository):
    def __init__(self, url: str, service_key: str):
        from supabase import create_client
        self.db = create_client(url, service_key)
        self.embedding_model = "hashing-v1"
        self._trait_ids: dict = {}
        self._trait_keys: dict = {}

    def use_embedding_model(self, name: str) -> None:
        self.embedding_model = name

    def _t(self, name: str):
        return self.db.table(name)

    def _pages(self, query_factory):
        start, rows = 0, []
        while True:
            chunk = query_factory().range(start, start + _PAGE - 1).execute().data
            rows += chunk
            if len(chunk) < _PAGE:
                return rows
            start += _PAGE

    # ------------------------------------------------------------- traits
    def _load_traits(self) -> None:
        rows = self._pages(lambda: self._t("traits").select("id,category,value").order("id"))
        self._trait_ids = {f"{r['category']}:{r['value']}": r["id"] for r in rows}
        self._trait_keys = {v: k for k, v in self._trait_ids.items()}

    def _ensure_traits(self, keys) -> None:
        if not self._trait_ids:
            self._load_traits()
        missing = [k for k in set(keys) if k not in self._trait_ids]
        if missing:
            rows = [{"category": k.split(":", 1)[0], "value": k.split(":", 1)[1]} for k in missing]
            self._t("traits").upsert(rows, on_conflict="category,value").execute()
            self._load_traits()

    # ---------------------------------------------------------- catalogue
    def _to_char(self, row: dict, emb: Optional[dict] = None) -> Character:
        traits = [Trait(ct["traits"]["category"], ct["traits"]["value"], ct["intensity"], ct["confidence"], ct["provenance"])
                  for ct in row.get("character_traits") or [] if ct.get("traits")]
        return Character(row["id"], row["name"], row.get("description") or "", traits,
                         (emb or {}).get(row["id"]), row.get("source") or "custom",
                         row.get("external_id"), row.get("image_url"))

    def _embeddings(self) -> dict:
        rows = self._pages(lambda: self._t("character_embeddings").select("character_id,embedding")
                           .eq("model_name", self.embedding_model).order("character_id"))
        return {r["character_id"]: (json.loads(r["embedding"]) if isinstance(r["embedding"], str) else r["embedding"])
                for r in rows}

    def list_characters(self, q=None, limit=50, offset=0):
        query = self._t("characters").select(_CHAR_SELECT).order("name")
        if q:
            query = query.ilike("name", "%" + q.replace("%", r"\%").replace("_", r"\_") + "%")
        return [self._to_char(r) for r in query.range(offset, offset + limit - 1).execute().data]

    def all_characters(self):
        rows = self._pages(lambda: self._t("characters").select(_CHAR_SELECT).order("id"))
        emb = self._embeddings()
        return [self._to_char(r, emb) for r in rows]

    def get_character(self, character_id):
        try:
            uuid.UUID(character_id)
        except ValueError:
            return None
        rows = self._t("characters").select(_CHAR_SELECT).eq("id", character_id).limit(1).execute().data
        return self._to_char(rows[0]) if rows else None

    def upsert_character(self, character):
        row = {"name": character.name, "description": character.description, "image_url": character.image_url,
               "source": character.source, "external_id": character.external_id}
        if character.id:
            row["id"] = character.id
        if character.external_id:
            saved = self._t("characters").upsert(row, on_conflict="source,external_id").execute().data[0]
        else:
            saved = self._t("characters").upsert(row).execute().data[0]
        character.id = saved["id"]
        self._ensure_traits(t.key for t in character.traits)
        self._t("character_traits").delete().eq("character_id", character.id).execute()
        if character.traits:
            self._t("character_traits").insert([
                {"character_id": character.id, "trait_id": self._trait_ids[t.key], "intensity": t.intensity,
                 "confidence": t.confidence, "provenance": t.provenance} for t in character.traits]).execute()
        return character

    def save_embedding(self, character_id, model_name, vector):
        self._t("character_embeddings").upsert(
            {"character_id": character_id, "model_name": model_name, "embedding": vector},
            on_conflict="character_id,model_name").execute()

    def has_embedding(self, character_id, model_name):
        rows = (self._t("character_embeddings").select("character_id").eq("character_id", character_id)
                .eq("model_name", model_name).limit(1).execute().data)
        return bool(rows)

    # ------------------------------------------------------- interactions
    def record_event(self, user_id, character_id, event_type, payload):
        row = self._t("interaction_events").insert(
            {"user_id": user_id, "character_id": character_id, "event_type": event_type, "payload": payload}
        ).execute().data[0]
        key = {"user_id": user_id, "character_id": character_id}
        if event_type == "favorite_added":
            self._t("favorites").upsert(key, on_conflict="user_id,character_id").execute()
        elif event_type == "favorite_removed":
            self._t("favorites").delete().eq("user_id", user_id).eq("character_id", character_id).execute()
        elif event_type in ("rating_created", "rating_updated"):
            self._t("ratings").upsert({**key, "score": payload["score"]}, on_conflict="user_id,character_id").execute()
        elif event_type in ("feedback_changed", "not_interested"):
            value = payload.get("value", "not_interested")
            self._t("feedback").upsert({**key, "value": value}, on_conflict="user_id,character_id").execute()
        return Event(user_id, character_id, event_type, payload, _ts(row["created_at"]), row["id"])

    def list_events(self, user_id):
        rows = self._pages(lambda: self._t("interaction_events").select("*").eq("user_id", user_id).order("id"))
        return [Event(r["user_id"], r["character_id"], r["event_type"], r["payload"] or {}, _ts(r["created_at"]), r["id"])
                for r in rows]

    # ------------------------------------------------------------- profil
    def load_trait_weights(self, user_id):
        if not self._trait_keys:
            self._load_traits()
        rows = self._pages(lambda: self._t("user_trait_weights").select("*").eq("user_id", user_id).order("trait_id"))
        return {self._trait_keys[r["trait_id"]]: TraitWeight(r["weight"], r["confidence"], r["positive_count"], r["negative_count"])
                for r in rows if r["trait_id"] in self._trait_keys}

    def save_trait_weights(self, user_id, weights):
        if not weights:
            return
        self._ensure_traits(weights.keys())
        rows = [{"user_id": user_id, "trait_id": self._trait_ids[k], "weight": w.weight, "confidence": w.confidence,
                 "positive_count": w.positive_count, "negative_count": w.negative_count} for k, w in weights.items()]
        for i in range(0, len(rows), 500):
            self._t("user_trait_weights").upsert(rows[i:i + 500], on_conflict="user_id,trait_id").execute()

    def get_preferences(self, user_id):
        rows = self._t("user_preferences").select("profile").eq("user_id", user_id).limit(1).execute().data
        return dict(rows[0]["profile"]) if rows else {}

    def set_preferences(self, user_id, prefs):
        self._t("user_preferences").upsert({"user_id": user_id, "profile": prefs}, on_conflict="user_id").execute()

    # ----------------------------------------------------- recommandations
    @staticmethod
    def _to_rec(r: dict) -> Recommendation:
        return Recommendation(r["character_id"], r["compatibility"], r["confidence"], r["category"], r["reasons"] or [],
                              r.get("text") or [], r.get("parts") or {}, r.get("model_version") or "1.0.0", r["id"])

    def save_session(self, user_id, items, meta):
        s = self._t("recommendation_sessions").insert({"user_id": user_id, "meta": meta}).execute().data[0]
        if items:
            rows = [{"user_id": user_id, "session_id": s["id"], "character_id": r.character_id, "position": i,
                     "compatibility": r.compatibility, "confidence": r.confidence, "category": r.category,
                     "reasons": r.reasons, "text": r.text, "parts": r.parts, "model_version": r.model_version}
                    for i, r in enumerate(items)]
            saved = self._t("recommendations").insert(rows).execute().data
            for rec, row in zip(items, saved):
                rec.id = row["id"]
        return Session(s["id"], user_id, _ts(s["created_at"]), list(items), dict(meta))

    def latest_session(self, user_id):
        rows = (self._t("recommendation_sessions").select("*").eq("user_id", user_id)
                .order("created_at", desc=True).limit(1).execute().data)
        if not rows:
            return None
        s = rows[0]
        recs = (self._t("recommendations").select("*").eq("session_id", s["id"]).order("position").execute().data)
        return Session(s["id"], user_id, _ts(s["created_at"]), [self._to_rec(r) for r in recs], s.get("meta") or {})

    def history(self, user_id, limit=100):
        rows = (self._t("recommendations").select("*").eq("user_id", user_id)
                .order("created_at", desc=True).limit(limit).execute().data)
        return [(_ts(r["created_at"]), self._to_rec(r)) for r in reversed(rows)]

    def get_recommendation(self, user_id, rec_id):
        try:
            uuid.UUID(rec_id)
        except ValueError:
            return None
        rows = self._t("recommendations").select("*").eq("id", rec_id).eq("user_id", user_id).limit(1).execute().data
        return self._to_rec(rows[0]) if rows else None

    def record_rec_event(self, user_id, rec_id, event_type):
        self._t("recommendation_events").insert({"recommendation_id": rec_id, "event_type": event_type}).execute()

    # --------------------------------------------------- identités externes
    def resolve_discord_user(self, discord_id):
        rows = self._t("discord_links").select("user_id").eq("discord_id", discord_id).limit(1).execute().data
        if rows:
            return rows[0]["user_id"]
        created = self.db.auth.admin.create_user({"email": f"discord-{discord_id}@users.invalid", "email_confirm": True,
                                                   "user_metadata": {"discord_id": discord_id}})
        uid = created.user.id
        try:
            self._t("discord_links").insert({"discord_id": discord_id, "user_id": uid}).execute()
        except Exception:                                  # course : un autre appel a créé le lien
            rows = self._t("discord_links").select("user_id").eq("discord_id", discord_id).limit(1).execute().data
            if rows:
                return rows[0]["user_id"]
            raise
        return uid
