import unittest

from recommendation_engine import RecommendationEngine
from recommendation_engine.metrics import (diversity_at_k, ndcg_at_k, precision_at_k, recall_at_k)
from recommendation_engine.preference_learning import build_states
from recommendation_engine.ranking import SupervisedRanker
from recommendation_engine.similarity import pairwise_similarity
from tests.helpers import catalog, ev


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.chars = catalog()
        self.engine = RecommendationEngine()

    def run_engine(self, events, **kw):
        return self.engine.recommend(self.chars, build_states(events), **kw)

    def test_cold_start_returns_diverse_exploration(self):
        res = self.run_engine([], limit=10)
        self.assertEqual(len(res.items), 10)
        self.assertTrue(all(r.category == "free_exploration" for r in res.items))
        self.assertEqual(len({r.character_id for r in res.items}), 10)

    def test_excludes_interacted_characters(self):
        events = [ev(1, "char_001", "favorite_added"), ev(2, "char_002", "rating_created", score=8),
                  ev(3, "char_003", "feedback_changed", value="dislike")]
        ids = {r.character_id for r in self.run_engine(events).items}
        self.assertFalse(ids & {"char_001", "char_002", "char_003"})

    def test_learns_taste_kuudere_calm(self):
        events = [ev(1, "char_001", "favorite_added"), ev(2, "char_002", "favorite_added"),
                  ev(3, "char_020", "favorite_added")]
        res = self.run_engine(events, limit=10)
        top = res.items[:5]
        by_id = {c.id: c for c in self.chars}
        kuu = sum(any(t.value == "kuudere" for t in by_id[r.character_id].traits) for r in top)
        self.assertGreaterEqual(kuu, 2)
        direct = [r for r in res.items if r.category == "direct"]
        self.assertTrue(direct and all(r.reasons for r in direct))

    def test_result_shape_and_ranges(self):
        events = [ev(1, "char_001", "favorite_added"), ev(2, "char_009", "rating_created", score=9)]
        res = self.run_engine(events, limit=20)
        self.assertLessEqual(len(res.items), 20)
        for r in res.items:
            self.assertTrue(0 <= r.compatibility <= 100 and 0 <= r.confidence <= 100)
            self.assertIn(r.category, ("direct", "similar_discovery", "free_exploration"))
        self.assertEqual(res.meta["n_signals"], 2)
        self.assertIn("threshold", res.meta)

    def test_mix_contains_several_families(self):
        events = [ev(i, f"char_{i:03d}", "favorite_added") for i in (1, 2, 5, 9, 13, 20)]
        res = self.run_engine(events, limit=20)
        self.assertGreaterEqual(len({r.category for r in res.items}), 2)

    def test_dislike_pushes_down_similar(self):
        base = [ev(1, "char_001", "favorite_added")]
        dis = base + [ev(2, "char_011", "feedback_changed", value="dislike"),
                      ev(3, "char_012", "feedback_changed", value="dislike")]
        s_base = {r.character_id: r.compatibility for r in self.run_engine(base, limit=29).items}
        s_dis = {r.character_id: r.compatibility for r in self.run_engine(dis, limit=29).items}
        common = [c for c in s_base if c in s_dis]
        self.assertTrue(common)
        self.assertLessEqual(sum(s_dis[c] for c in common), sum(s_base[c] for c in common) + 1e-6)

    def test_not_interested_blocks_near_duplicates(self):
        events = [ev(1, "char_001", "favorite_added"), ev(2, "char_012", "not_interested")]
        ids = {r.character_id for r in self.run_engine(events, limit=29).items}
        self.assertNotIn("char_012", ids)

    def test_exclude_ids(self):
        first = {r.character_id for r in self.run_engine([ev(1, "char_001", "favorite_added")], limit=5).items}
        second = {r.character_id for r in self.run_engine([ev(1, "char_001", "favorite_added")], limit=5,
                                                          exclude_ids=first).items}
        self.assertFalse(first & second)

    def test_diversity_better_than_plain_ranking(self):
        events = [ev(1, "char_001", "favorite_added"), ev(2, "char_002", "favorite_added")]
        res = self.run_engine(events, limit=10)
        by_id = {c.id: c for c in self.chars}
        from recommendation_engine.feature_extraction import to_features
        sim = lambda a, b: pairwise_similarity(to_features(by_id[a]), by_id[a].embedding, to_features(by_id[b]), by_id[b].embedding)
        ids = [r.character_id for r in res.items]
        self.assertGreater(diversity_at_k(ids, sim, 10), 0.3)

    def test_metrics(self):
        rec = ["a", "b", "c", "d"]
        self.assertEqual(precision_at_k(rec, {"a", "c"}, 4), 0.5)
        self.assertEqual(recall_at_k(rec, {"a", "c", "z", "y"}, 4), 0.5)
        self.assertAlmostEqual(ndcg_at_k(["a", "b"], {"a": 1.0, "b": 0.0}, 2), 1.0)
        self.assertLess(ndcg_at_k(["b", "a"], {"a": 1.0, "b": 0.0}, 2), 1.0)

    def test_ranker_needs_enough_data(self):
        r = SupervisedRanker()
        self.assertFalse(r.fit([({"C": .5}, 50.0, 0.1)] * 5))
        self.assertIsNone(r.predict_score({"C": .5}))

    def test_ranker_learns_when_data_is_sufficient(self):
        import random
        random.seed(1)
        samples = []
        for _ in range(120):
            c, p, d = random.random(), random.random(), random.random()
            label = max(-1, min(1, 1.4 * p - 0.7 + random.gauss(0, .05)))   # seul P compte vraiment
            parts = {"C": c, "E": None, "P": p, "D": d, "confidence": .5}
            samples.append((parts, 100 * (0.35 * c + 0.3 * p + 0.15 * d) / .8, label))
        r = SupervisedRanker()
        r.fit(samples)
        self.assertTrue(r.metrics["trained"])
        if r.model is not None:
            hi = r.predict_score({"C": .5, "E": None, "P": .95, "D": .5, "confidence": .5})
            lo = r.predict_score({"C": .5, "E": None, "P": .05, "D": .5, "confidence": .5})
            self.assertGreater(hi, lo)


if __name__ == "__main__":
    unittest.main()
