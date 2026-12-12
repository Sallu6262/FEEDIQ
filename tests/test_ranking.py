import unittest

from feediq.ranking import CategoryRanker, metrics
from feediq.features import Candidate, History


class RankingTests(unittest.TestCase):
    def test_new_viewer_onboarding_and_unknown_category(self):
        pop = History()
        pop.observe(Candidate(1, None), 0.5, 0)
        fitted = dict(population=pop, histories={1: pop}, labels={1: 0}, categories=[1])
        ranker = CategoryRanker(fitted, {})
        result = ranker.scores(2, [Candidate(1, None), Candidate(999, None)], interests=[1])
        self.assertGreater(result["content"][0], result["content"][1])
        self.assertEqual(result["neighbours"].tolist(), result["content"].tolist())

    def test_ranking_metric_denominators(self):
        rows = [{"long_view": int(i == 0), "category": i, "video_id": i} for i in range(5)]
        result = metrics({1: rows}, {1: [5, 4, 3, 2, 1]})
        self.assertEqual((result["ndcg"], result["recall"]), (1, 1))
        self.assertEqual(result["coverage"], 0.6)
