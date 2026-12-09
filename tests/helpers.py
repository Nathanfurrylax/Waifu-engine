from datetime import datetime, timedelta, timezone

from recommendation_engine.embeddings import HashingEmbedder
from recommendation_engine.feature_extraction import character_text
from recommendation_engine.models import Event
from database.seed_data import sample_characters

_T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


def catalog(with_embeddings: bool = True):
    chars = sample_characters()
    if with_embeddings:
        emb = HashingEmbedder()
        for c in chars:
            c.embedding = emb.encode(character_text(c))
    return chars


def ev(i: int, cid: str, etype: str, **payload) -> Event:
    return Event("u1", cid, etype, payload, _T0 + timedelta(minutes=i), id=i)
