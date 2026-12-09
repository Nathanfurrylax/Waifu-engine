from __future__ import annotations


def char_out(c, traits: bool = True) -> dict:
    out = {"id": c.id, "name": c.name, "description": c.description,
           "image_url": c.image_url, "source": c.source}
    if traits:
        out["traits"] = [{"category": t.category, "value": t.value, "intensity": t.intensity,
                          "confidence": t.confidence, "provenance": t.provenance} for t in c.traits]
    return out


def rec_out(r, character=None) -> dict:
    out = {"id": r.id, "character_id": r.character_id, "compatibility": r.compatibility,
           "confidence": r.confidence, "category": r.category, "reasons": r.reasons,
           "text": r.text, "model_version": r.model_version}
    if character is not None:
        out["character"] = char_out(character, traits=False)
    return out
