import json
import unittest
from dataclasses import asdict

from feediq.features import Candidate, FeatureRow, FeatureSchema, History, features
from feediq.replay import Event, replay
from feediq.splits import Boundaries


class FeatureTests(unittest.TestCase):
    def setUp(self):
        self.candidates = {1: Candidate(7, 1000), 2: Candidate(8, 3000)}
        self.schema = FeatureSchema.fit(self.candidates.values())
        self.bounds = Boundaries(10000, 20000)

    def rows(self, events):
        return [row for _, _, row in replay(events, self.candidates, self.bounds,
                                             self.schema, History())]

    def test_offline_and_serving_parity_with_hand_calculated_smoothing(self):
        first = Event(1, 0, 1, 10, 1, 500, 1000, 1, 0)
        other = Event(2, 0, 2, 20, 1, 0, 1000, 0, 0)
        current = Event(1000, 0, 3, 10, 1, 1000, 1000, 1, 1)
        offline = self.rows([first, other, current])[-1]
        # Two realized watches give population ratio 0.25 and like rate 0.5.
        expected = FeatureRow(7, 1.0, 0, 1, 1, (0.5 + 5*0.25)/6,
                              (0.5 + 5*0.25)/6, (1 + 5*0.5)/6, 1)
        self.assertEqual(offline, expected)
        viewer, pop = History(), History()
        viewer.observe(self.candidates[1], 0.5, 1)
        pop.observe(self.candidates[1], 0.5, 1)
        pop.observe(self.candidates[1], 0.0, 0)
        restored = History.from_record(json.loads(json.dumps(asdict(pop))))
        served = features(self.candidates[1], viewer, restored, self.schema)
        stored = FeatureRow.from_record({k: str(v) for k, v in offline._asdict().items()})
        self.assertEqual(self.schema.encode(served), self.schema.encode(stored))

    def test_current_tied_future_and_unfinished_feedback(self):
        first = Event(100, 0, 1, 10, 1, 0, 1000, 0, 0)
        tied = first._replace(source_row=2, like=1)
        future = first._replace(time_ms=101, source_row=3)
        original = self.rows([first, tied, future])
        changed = self.rows([first._replace(play_ms=500, like=1), tied._replace(play_ms=700),
                             future._replace(play_ms=1800)])
        self.assertEqual(original[:2], changed[:2])
        self.assertEqual(original[2].user_count, 2)
        self.assertEqual(changed[2].user_count, 0)
        ends_at_600 = first._replace(play_ms=500)
        arrives_at_600 = future._replace(time_ms=600)
        self.assertEqual(self.rows([ends_at_600, arrives_at_600])[-1].user_count, 0)
        self.assertEqual(self.rows([ends_at_600, arrives_at_600._replace(time_ms=601)])[-1].user_count, 1)
        with self.assertRaisesRegex(ValueError, "chronological"):
            self.rows([future, first])

    def test_random_feedback_isolated_and_training_priors_frozen(self):
        early = Event(1, 0, 1, 10, 1, 1000, 1000, 1, 1)
        random = early._replace(time_ms=2000, source=2, play_ms=0, like=0)
        late_training = early._replace(time_ms=9900, play_ms=100, like=0)
        val = early._replace(time_ms=10000, source=1, play_ms=0, like=0)
        later = val._replace(time_ms=20001, user=25)
        pop = History()
        events = [early, random, late_training, val, later]
        results = list(replay(events, self.candidates, self.bounds, self.schema, pop))
        self.assertEqual(results[3][2].user_count, 1)
        self.assertEqual(pop.total.count, 1)
        self.assertEqual(results[-1][2].category_like_rate, 1.0)
        self.assertEqual(self.rows(events)[-1], self.rows([early, late_training, val, later])[-1])

    def test_cold_start_unseen_category_and_missing_duration(self):
        pop = History()
        pop.observe(self.candidates[1], 0.5, 1)
        for candidate in (Candidate(555, None), Candidate(None, float("nan")), Candidate(-124, 0)):
            row = features(candidate, History(), pop, self.schema)
            self.assertEqual(row, FeatureRow(0, 2.0, 1, 0, 0, 0.5, 0.5, 1.0, 1))
            vector = dict(zip(self.schema.columns, self.schema.encode(row), strict=True))
            self.assertEqual((vector["category_unknown"], vector["category_7"], vector["category_8"]), (1, 0, 0))
        row = features(self.candidates[2], History(), History(), self.schema)
        self.assertEqual(row.population_history_available, 0)
        self.assertEqual(row.category_like_rate, 0.0)
