"""Embeddings : repli déterministe sans dépendance + sentence-transformers en option."""
from __future__ import annotations

import math
import re
import unicodedata
import zlib

DEFAULT_DIM = 384  # = vector(384) dans schema.sql (all-MiniLM / paraphrase-multilingual-MiniLM)


class HashingEmbedder:
    """Embedding lexical par hachage (mots + trigrammes). Déterministe, hors-ligne.

    Sert au développement, aux tests et de repli ; en production, préférer
    SentenceTransformerEmbedder pour de vraies similarités sémantiques.
    """
    name = "hashing-v1"

    def __init__(self, dim: int = DEFAULT_DIM):
        self.dim = dim

    def _tokens(self, text: str):
        t = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
        words = re.findall(r"[a-z0-9]+", t)
        yield from words
        for w in words:
            w = f"#{w}#"
            for i in range(len(w) - 2):
                yield w[i:i + 3]

    def encode(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for tok in self._tokens(text):
            h = zlib.crc32(tok.encode())
            sign = 1.0 if (zlib.crc32(b"s" + tok.encode()) & 1) else -1.0
            vec[h % self.dim] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else vec

    def encode_many(self, texts):
        return [self.encode(t) for t in texts]


class SentenceTransformerEmbedder:
    """Embeddings sémantiques (pip install sentence-transformers)."""

    def __init__(self, model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"):
        from sentence_transformers import SentenceTransformer  # import tardif
        self.name = model_name
        self._model = SentenceTransformer(model_name)
        self.dim = self._model.get_sentence_embedding_dimension()

    def encode(self, text: str) -> list[float]:
        return self._model.encode(text, normalize_embeddings=True).tolist()

    def encode_many(self, texts):
        return self._model.encode(list(texts), normalize_embeddings=True).tolist()


def get_embedder(name: str = "hashing"):
    """'hashing' (défaut) ou un nom de modèle sentence-transformers. Repli sur hashing si indisponible."""
    if name in ("", "hashing", "hashing-v1"):
        return HashingEmbedder()
    try:
        return SentenceTransformerEmbedder(name)
    except Exception:
        return HashingEmbedder()
