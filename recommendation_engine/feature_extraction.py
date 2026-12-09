"""Normalisation des traits et extraction de caractéristiques.

Un personnage devient des « features » : {groupe: {clé_trait: (intensité, confiance)}}.
Un groupe absent = inconnu (jamais compté comme une différence).
"""
from __future__ import annotations

import re
import unicodedata

from .models import Character, Trait

GROUP_WEIGHTS = {
    "personality": 0.25, "appearance": 0.20, "archetype": 0.20,
    "behavior": 0.15, "universe": 0.10, "role": 0.10,
}

CATEGORY_GROUP = {
    "personality": "personality", "temperament": "personality",
    "appearance": "appearance", "style": "appearance", "species": "appearance",
    "archetype": "archetype",
    "relational": "behavior", "abilities": "behavior",
    "universe": "universe", "role": "role",
}

CATEGORY_ALIASES = {
    "personnalite": "personality", "temperament": "temperament", "archetype": "archetype",
    "apparence": "appearance", "espece": "species", "capacites": "abilities",
    "relationnel": "relational", "comportement": "relational", "behavior": "relational",
    "univers": "universe", "role": "role", "roles": "role",
}

VALUE_ALIASES = {
    "calme": "calm", "timide": "shy", "energique": "energetic", "gentille": "kind",
    "determinee": "determined", "froide": "cold", "protectrice": "protective",
    "independante": "independent", "joueuse": "playful", "loyale": "loyal",
    "heroine": "heroine", "rivale": "rival", "antagoniste": "antagonist",
    "intelligente": "intelligent", "mysterieuse": "mysterious",
}

# Mots-clés pour l'extraction automatique depuis un texte (EN/FR, sans accents).
_KEYWORDS = {
    "archetype": {a: [a] for a in ("tsundere", "kuudere", "dandere", "yandere", "deredere")},
    "personality": {
        "calm": ["calm", "calme"], "shy": ["shy", "timide"], "energetic": ["energetic", "cheerful", "energique", "joyeuse"],
        "kind": ["kind", "gentle", "gentille", "douce"], "cold": ["cold", "aloof", "froide", "distante"],
        "playful": ["playful", "joueuse"], "intelligent": ["intelligent", "smart", "clever", "brillante"],
        "determined": ["determined", "determinee"], "mysterious": ["mysterious", "mysterieuse"],
    },
    "relational": {
        "protective": ["protective", "protectrice"], "independent": ["independent", "independante"],
        "loyal": ["loyal", "loyale"],
    },
    "species": {
        "elf": ["elf", "elfe"], "demon": ["demon", "demone"], "android": ["android", "androide", "robot"],
        "vampire": ["vampire"], "catgirl": ["catgirl", "neko"],
    },
}
_COLORS = {
    "purple": ["purple", "violet", "violette", "violets", "mauve"], "blue": ["blue", "bleu", "bleue", "bleus"],
    "pink": ["pink", "rose", "roses"], "blonde": ["blonde", "blond", "blondes", "yellow", "jaune"],
    "black": ["black", "noir", "noire", "noirs"], "white": ["white", "silver", "blanc", "blanche", "argent"],
    "red": ["red", "rouge", "rouges"], "green": ["green", "vert", "verte"], "brown": ["brown", "brun", "brune", "marron"],
    "orange": ["orange"],
}


def _strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def normalize_value(value: str) -> str:
    v = re.sub(r"[^a-z0-9]+", "_", _strip_accents(value).lower()).strip("_")
    return VALUE_ALIASES.get(v, v)


def normalize_category(category: str) -> str:
    c = re.sub(r"[^a-z0-9]+", "_", _strip_accents(category).lower()).strip("_")
    return CATEGORY_ALIASES.get(c, c)


def normalize_trait(t: Trait) -> Trait:
    return Trait(normalize_category(t.category), normalize_value(t.value),
                 max(0.0, min(1.0, t.intensity)), max(0.0, min(1.0, t.confidence)), t.provenance)


def to_features(character: Character) -> dict:
    """Features groupées. Les catégories inconnues du référentiel sont ignorées."""
    out: dict = {}
    for raw in character.traits:
        t = normalize_trait(raw)
        group = CATEGORY_GROUP.get(t.category)
        if group is None or not t.value:
            continue
        slot = out.setdefault(group, {})
        prev = slot.get(t.key)
        if prev is None or t.intensity > prev[0]:
            slot[t.key] = (t.intensity, t.confidence)
    return out


def trait_keys(features: dict) -> set:
    return {k for g in features.values() for k in g}


def data_quality(features: dict) -> float:
    """Part des critères renseignés × confiance moyenne : qualité de la fiche (0..1)."""
    if not features:
        return 0.0
    coverage = sum(GROUP_WEIGHTS.get(g, 0.0) for g in features) / sum(GROUP_WEIGHTS.values())
    confs = [c for g in features.values() for (_, c) in g.values()]
    return coverage * (sum(confs) / len(confs))


def character_text(character: Character) -> str:
    """Texte servant aux embeddings : description + traits lisibles."""
    traits = " ".join(t.value.replace("_", " ") for t in character.traits)
    return f"{character.description} {traits}".strip()


def extract_traits_from_text(text: str, confidence: float = 0.6) -> list[Trait]:
    """Extraction automatique simple (mots-clés) depuis une description. Provenance 'auto'."""
    if not text:
        return []
    t = " " + re.sub(r"[^a-z0-9]+", " ", _strip_accents(text).lower()) + " "
    found: list[Trait] = []
    for cat, table in _KEYWORDS.items():
        for value, words in table.items():
            if any(f" {w} " in t for w in words):
                found.append(Trait(cat, value, 1.0, confidence, "auto"))
    for color, words in _COLORS.items():
        for w in words:
            if re.search(rf" {w} (hair|haired)\b", t) or re.search(rf" cheveux {w} ", t) or re.search(rf" cheveux (longs |courts )?{w} ", t):
                found.append(Trait("appearance", f"{color}_hair", 1.0, confidence, "auto"))
                break
    seen, unique = set(), []
    for tr in found:
        if tr.key not in seen:
            seen.add(tr.key)
            unique.append(tr)
    return unique
