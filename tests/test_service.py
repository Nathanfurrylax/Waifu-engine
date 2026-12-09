import unittest

from backend.services.errors import NotFoundError, ValidationError
from backend.services.recommendation_service import RecommendationService
from backend.services.repository import InMemoryRepository
from database.seed_data import sample_characters

U1, U2 = "user-1", "user-2"


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.repo = InMemoryRepository(sample_characters())
        self.svc = RecommendationService(self.repo)

    def test_favorites_are_idempotent_and_private(self):
        self.svc.add_favorite(U1, "char_001")
        self.svc.add_favorite(U1, "char_001")
        self.assertEqual(len(self.repo.list_events(U1)), 1)
        self.assertEqual([c.id for c in self.svc.list_favorites(U1)], ["char_001"])
        self.assertEqual(self.svc.list_favorites(U2), [])
        self.svc.remove_favorite(U1, "char_001")
        self.assertEqual(self.svc.list_favorites(U1), [])

    def test_validation(self):
        with self.assertRaises(NotFoundError):
            self.svc.add_favorite(U1, "nope")
        for bad in (0, 11, "9", True, 3.5):
            with self.assertRaises(ValidationError):
                self.svc.rate(U1, "char_001", bad)
        with self.assertRaises(ValidationError):
            self.svc.feedback(U1, "char_001", "love")

    def test_rating_created_then_updated(self):
        self.svc.rate(U1, "char_001", 8)
        self.svc.rate(U1, "char_001", 5)
        self.svc.rate(U1, "char_001", 5)                      # identique : ignoré
        types = [e.event_type for e in self.repo.list_events(U1)]
        self.assertEqual(types, ["rating_created", "rating_updated"])

    def test_recommendations_cache_and_invalidation(self):
        self.svc.add_favorite(U1, "char_001")
        a = self.svc.recommendations(U1, limit=10)
        self.assertFalse(a["meta"]["cached"])
        b = self.svc.recommendations(U1, limit=10)
        self.assertTrue(b["meta"]["cached"])
        self.assertEqual([r.id for r in a["items"]], [r.id for r in b["items"]])
        self.svc.add_favorite(U1, "char_002")                 # modification -> recalcul
        c = self.svc.recommendations(U1, limit=10)
        self.assertFalse(c["meta"]["cached"])
        self.assertNotIn("char_002", [r.character_id for r in c["items"]])

    def test_refresh_shows_new_items(self):
        self.svc.add_favorite(U1, "char_001")
        a = {r.character_id for r in self.svc.recommendations(U1, limit=5)["items"]}
        b = {r.character_id for r in self.svc.recommendations(U1, limit=5, refresh=True)["items"]}
        self.assertFalse(a & b)

    def test_users_are_isolated(self):
        self.svc.add_favorite(U1, "char_001")
        self.svc.feedback(U2, "char_001", "dislike")
        p1, p2 = self.svc.profile(U1), self.svc.profile(U2)
        self.assertEqual(p1["favorites"], 1)
        self.assertEqual(p2["favorites"], 0)
        self.assertTrue(any(t["trait"] == "archetype:kuudere" for t in p1["top_traits"]))
        self.assertTrue(any(t["trait"] == "archetype:kuudere" for t in p2["avoided_traits"]))

    def test_manual_weights(self):
        prof = self.svc.update_weights(U1, {"archetype:genki": 3})
        self.assertEqual(prof["manual_weights"], {"archetype:genki": 3.0})
        self.assertTrue(any(t["trait"] == "archetype:genki" for t in prof["top_traits"]))
        with self.assertRaises(ValidationError):
            self.svc.update_weights(U1, {"archetype:genki": 9})
        with self.assertRaises(ValidationError):
            self.svc.update_weights(U1, {"bad key": 1})
        self.assertEqual(self.svc.update_weights(U1, {"archetype:genki": None})["manual_weights"], {})

    def test_explanation_and_history(self):
        self.svc.add_favorite(U1, "char_001")
        recs = self.svc.recommendations(U1, limit=5)["items"]
        ex = self.svc.explanation(U1, recs[0].id)
        self.assertEqual(ex["recommendation"].id, recs[0].id)
        with self.assertRaises(NotFoundError):
            self.svc.explanation(U2, recs[0].id)               # la recommandation d'un autre est introuvable
        self.assertEqual(len(self.svc.history(U1)), 5)

    def test_create_custom_character_extracts_traits_and_embeds(self):
        c = self.svc.create_character("Test", "A calm kuudere elf with purple hair")
        self.assertIsNotNone(c.embedding)
        keys = {t.key for t in c.traits}
        self.assertIn("archetype:kuudere", keys)
        with self.assertRaises(ValidationError):
            self.svc.create_character("  ")

    def test_discord_user_resolution_is_stable(self):
        self.assertEqual(self.repo.resolve_discord_user("123"), self.repo.resolve_discord_user("123"))
        self.assertNotEqual(self.repo.resolve_discord_user("123"), self.repo.resolve_discord_user("456"))


if __name__ == "__main__":
    unittest.main()
