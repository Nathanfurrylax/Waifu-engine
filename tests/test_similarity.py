import unittest

from recommendation_engine.feature_extraction import (extract_traits_from_text, normalize_value, to_features)
from recommendation_engine.models import Character, Trait
from recommendation_engine.similarity import cosine, trait_similarity
from recommendation_engine.embeddings import HashingEmbedder
from recommendation_engine.ranking import global_score


def feat(*traits):
    return to_features(Character("x", "x", traits=list(traits)))


class SimilarityTests(unittest.TestCase):
    def test_identical_and_different(self):
        a = feat(Trait("archetype", "kuudere"), Trait("personality", "calm"))
        b = feat(Trait("archetype", "kuudere"), Trait("personality", "calm"))
        c = feat(Trait("archetype", "genki"), Trait("personality", "energetic"))
        self.assertAlmostEqual(trait_similarity(a, b)[0], 1.0)
        self.assertLess(trait_similarity(a, c)[0], 0.01)

    def test_unknown_is_not_a_difference(self):
        a = feat(Trait("archetype", "kuudere"), Trait("personality", "calm"), Trait("appearance", "purple_hair"))
        full = feat(Trait("archetype", "kuudere"), Trait("personality", "calm"), Trait("appearance", "purple_hair"))
        partial = feat(Trait("archetype", "kuudere"), Trait("personality", "calm"))   # cheveux inconnus
        s_full, c_full, _ = trait_similarity(a, full)
        s_part, c_part, _ = trait_similarity(a, partial)
        self.assertAlmostEqual(s_part, s_full)          # même similarité...
        self.assertLess(c_part, c_full)                 # ...mais confiance réduite

    def test_no_comparable_group_returns_none(self):
        a = feat(Trait("archetype", "kuudere"))
        b = feat(Trait("universe", "fantasy"))
        self.assertIsNone(trait_similarity(a, b)[0])

    def test_normalization_and_aliases(self):
        self.assertEqual(normalize_value("Énergique"), "energetic")
        self.assertEqual(normalize_value("Purple Hair"), "purple_hair")
        f = feat(Trait("Personnalité", "Calme"))
        self.assertIn("personality:calm", f["personality"])

    def test_global_score_ignores_missing_components(self):
        self.assertEqual(global_score(1, 1, 1, 1), 100.0)
        self.assertEqual(global_score(None, None, 0.5, None), 50.0)
        self.assertEqual(global_score(None, None, None, None), 0.0)

    def test_embeddings(self):
        e = HashingEmbedder()
        a, b, c = e.encode("calme intelligente kuudere"), e.encode("kuudere calme"), e.encode("energetic playful genki")
        self.assertGreater(cosine(a, b), cosine(a, c))
        self.assertAlmostEqual(cosine(a, a), 1.0, places=5)
        self.assertEqual(len(a), 384)

    def test_text_extraction(self):
        traits = extract_traits_from_text("A calm kuudere girl with purple hair, an elf.")
        keys = {t.key for t in traits}
        self.assertTrue({"archetype:kuudere", "personality:calm", "appearance:purple_hair", "species:elf"} <= keys)
        self.assertTrue(all(t.provenance == "auto" and t.confidence < 1 for t in traits))


if __name__ == "__main__":
    unittest.main()
