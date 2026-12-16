import unittest

from feediq.ranking import CategoryRanker, metrics
from feediq.features import Candidate, History
from feediq.sessions import opening_clip


class RankingTests(unittest.TestCase):
    def test_opening_clip_uses_best_match_even_after_exploration(self):
        cards = [{"category": c, "score": s} for c, s in [(1, .9), (2, .4), (3, .7), (2, .6)]]
        self.assertIs(opening_clip(cards, [2]), cards[3])
        self.assertIs(opening_clip(cards, [2, 3]), cards[2])
        self.assertIs(opening_clip(cards, []), cards[0])
        self.assertIs(opening_clip(cards, [4]), cards[0])

    def test_interest_fades_over_five_impressions(self):
        pop = History()
        clip = Candidate(1, None)
        pop.observe(clip, .5, 0)
        history = History()
        fitted = dict(population=pop, histories={1: pop, 2: history}, labels={1: 0}, categories=[1])
        ranker = CategoryRanker(fitted, {})
        for factor in (1, .8, .6, .4, .2, 0, 0):
            scores = ranker.scores(2, [clip], [1])
            self.assertAlmostEqual(scores["content"][0], .5 + .2 * factor)
            history.observe(clip, .5, 0)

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
