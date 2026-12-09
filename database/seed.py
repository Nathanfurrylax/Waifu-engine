"""Remplit le catalogue.

  python -m database.seed                       # 30 personnages fictifs (Supabase si configuré, sinon rien à faire)
  python -m database.seed --anilist "kuudere"   # importe depuis AniList (réseau requis)

Les traits importés d'AniList sont extraits automatiquement depuis la description
(provenance « auto », confiance 0.6) : à relire/compléter manuellement.
"""
from __future__ import annotations

import argparse
import json
import urllib.request

from backend.core.config import Settings
from backend.main import build_repository
from backend.services.recommendation_service import RecommendationService
from database.seed_data import sample_characters
from recommendation_engine.embeddings import get_embedder

ANILIST = "https://graphql.anilist.co"
QUERY = """query($search:String,$page:Int){Page(page:$page,perPage:25){characters(search:$search,sort:FAVOURITES_DESC){
id name{full} description(asHtml:false) image{large}}}}"""


def fetch_anilist(search: str, pages: int = 1) -> list[dict]:
    out = []
    for page in range(1, pages + 1):
        body = json.dumps({"query": QUERY, "variables": {"search": search, "page": page}}).encode()
        req = urllib.request.Request(ANILIST, body, {"Content-Type": "application/json", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            out += json.load(resp)["data"]["Page"]["characters"]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--anilist", help="terme de recherche AniList")
    ap.add_argument("--pages", type=int, default=1)
    args = ap.parse_args()
    settings = Settings.from_env()
    repo = build_repository(settings)
    svc = RecommendationService(repo, embedder=get_embedder(settings.embedder))
    if args.anilist:
        for c in fetch_anilist(args.anilist, args.pages):
            svc.create_character(c["name"]["full"], (c.get("description") or "")[:4000], None,
                                (c.get("image") or {}).get("large"), "anilist", str(c["id"]))
            print("importé :", c["name"]["full"])
    else:
        for c in sample_characters():
            c.id = ""                                   # laisse la base générer l'UUID
            svc.create_character(c.name, c.description, c.traits)
            print("ajouté :", c.name)


if __name__ == "__main__":
    main()
