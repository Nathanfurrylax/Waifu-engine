"""Démo sans serveur ni base :  python demo.py"""
from backend.services.recommendation_service import RecommendationService
from backend.services.repository import InMemoryRepository
from database.seed_data import sample_characters

svc, U = RecommendationService(InMemoryRepository(sample_characters())), "demo"
by = {c.id: c for c in svc.repo.all_characters()}
print("— Démarrage à froid (aucun favori) : exploration pure")
for r in svc.recommendations(U, 5)["items"]:
    print(f"  {by[r.character_id].name:18} {r.category:18} {r.compatibility:5.1f} %  conf {r.confidence:4.1f} %")
for cid in ("char_001", "char_002", "char_020"):
    svc.add_favorite(U, cid)
svc.rate(U, "char_013", 2)
svc.feedback(U, "char_007", "dislike")
print("\n— Après 3 favoris (kuudere calmes), une note 2/10 et un « je n'aime pas »")
out = svc.recommendations(U, 10)
for r in out["items"]:
    print(f"  {by[r.character_id].name:18} {r.category:18} {r.compatibility:5.1f} %  conf {r.confidence:4.1f} %  | {' '.join(r.text[:1])}")
print("\nMeta :", {k: out["meta"][k] for k in ("threshold", "maturity", "n_signals", "mix")})
