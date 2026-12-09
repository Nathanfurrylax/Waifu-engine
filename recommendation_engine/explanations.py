"""Explications lisibles d'une recommandation."""
from __future__ import annotations

from .models import DIRECT, FREE, NEIGHBOR

GROUP_LABELS = {
    "personality": "Personnalité", "appearance": "Style visuel", "archetype": "Archétype",
    "behavior": "Comportement", "universe": "Univers", "role": "Rôle",
}


def build_explanation(family: str, per_group: dict, nearest_name: str | None,
                      shared: list, new_keys: list) -> tuple:
    """-> (reasons [{trait, similarity}], text [str])."""
    reasons = [{"trait": g, "similarity": round(s, 2)}
               for g, s in sorted(per_group.items(), key=lambda x: -x[1]) if s > 0]
    text = []
    for g, s in sorted(per_group.items(), key=lambda x: -x[1])[:3]:
        if s >= 0.5:
            text.append(f"{GROUP_LABELS.get(g, g)} proche de tes favoris.")
    if nearest_name and family in (DIRECT, NEIGHBOR):
        text.append(f"Ressemble surtout à {nearest_name}.")
    if shared:
        text.append("Traits que tu apprécies : " + ", ".join(k.split(":")[1].replace("_", " ") for k in shared[:3]) + ".")
    if family == NEIGHBOR and new_keys:
        text.append("Une nouveauté proche de tes goûts : " + ", ".join(k.split(":")[1].replace("_", " ") for k in new_keys[:2]) + ".")
    if family == FREE:
        names = ", ".join(k.split(":")[1].replace("_", " ") for k in new_keys[:3])
        text.append("Sort de tes habitudes" + (f" ({names})" if names else "") + " pour découvrir de nouveaux goûts.")
    return reasons, text
