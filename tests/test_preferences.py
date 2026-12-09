import unittest

from recommendation_engine.preference_learning import (build_states, cluster_tastes, learn_trait_weights,
                                                      maturity, signals, state_signal)
from recommendation_engine.feature_extraction import to_features
from recommendation_engine.dynamic_threshold import dynamic_threshold
from recommendation_engine.exploration import adapt_mix, mix_counts
from recommendation_engine.models import DEFAULT_MIX
from tests.helpers import catalog, ev


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self.chars = {c.id: c for c in catalog(False)}

    def test_change_of_mind_not_double_counted(self):
        events = [ev(1, "char_001", "favorite_added"), ev(2, "char_001", "rating_created", score=9),
                  ev(3, "char_001", "rating_updated", score=3), ev(4, "char_001", "favorite_removed")]
        st = build_states(events)["char_001"]
        self.assertFalse(st.favorite)
        self.assertEqual(st.rating, 3)
        self.assertLess(state_signal(st), 0)
        self.assertEqual(len(signals(build_states(events))), 1)

    def test_replay_order_independent_of_input_order(self):
        events = [ev(1, "char_001", "favorite_added"), ev(2, "char_001", "favorite_removed")]
        self.assertFalse(build_states(reversed(events))["char_001"].favorite)

    def test_signal_ranges(self):
        from recommendation_engine.models import CharacterState as S
        self.assertEqual(state_signal(S(favorite=True)), 1.0)
        self.assertAlmostEqual(state_signal(S(rating=10)), 1.0)
        self.assertAlmostEqual(state_signal(S(rating=1)), -1.0)
        self.assertEqual(state_signal(S(feedback="neutral")), 0.0)
        self.assertIsNone(state_signal(S()))
        self.assertLess(state_signal(S(not_interested=True)), 0)

    def test_weights_go_up_and_down(self):
        events = [ev(1, "char_001", "favorite_added"), ev(2, "char_002", "favorite_added"),
                  ev(3, "char_007", "feedback_changed", value="dislike")]
        w = learn_trait_weights(build_states(events), self.chars)
        self.assertGreater(w["archetype:kuudere"].weight, 1.5)
        self.assertLess(w["archetype:yandere"].weight, 1.0)
        for tw in w.values():
            self.assertTrue(0 <= tw.weight <= 3 and 0 <= tw.confidence <= 1)

    def test_manual_override(self):
        w = learn_trait_weights({}, self.chars, {"archetype:kuudere": 2.5})
        self.assertEqual(w["archetype:kuudere"].weight, 2.5)

    def test_clusters_split_distinct_tastes(self):
        liked = [(cid, to_features(self.chars[cid]), 1.0) for cid in ("char_001", "char_002", "char_009")]
        clusters = cluster_tastes(liked)
        self.assertGreaterEqual(len(clusters), 2)

    def test_dynamic_threshold(self):
        scores = [90 - i for i in range(60)]
        self.assertLess(dynamic_threshold(0, [60] * 30), dynamic_threshold(40, [60] * 30) + 1)
        self.assertGreater(dynamic_threshold(40, scores), dynamic_threshold(0, [58] * 30))
        self.assertLess(dynamic_threshold(40, [50, 45, 44]), 55)     # peu de candidats -> abaissé
        self.assertGreaterEqual(dynamic_threshold(40, [10]), 40.0)

    def test_mix_counts_and_adaptation(self):
        self.assertEqual(mix_counts(20), {"direct": 8, "similar_discovery": 7, "free_exploration": 5})
        stats = {"direct": (20, 2), "similar_discovery": (20, 8), "free_exploration": (20, 14)}
        new = adapt_mix(DEFAULT_MIX, stats)
        self.assertGreater(new["free_exploration"], DEFAULT_MIX["free_exploration"])
        self.assertLess(new["direct"], DEFAULT_MIX["direct"])
        self.assertAlmostEqual(sum(new.values()), 1.0, places=3)
        self.assertEqual(adapt_mix(DEFAULT_MIX, {"direct": (3, 1)}), DEFAULT_MIX)

    def test_maturity(self):
        self.assertEqual(maturity(0), 0.0)
        self.assertEqual(maturity(60), 1.0)


if __name__ == "__main__":
    unittest.main()
