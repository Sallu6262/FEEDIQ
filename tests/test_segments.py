import unittest

from feediq.features import Candidate, History
from feediq.segments import segment, vector


class SegmentTests(unittest.TestCase):
    def test_sparse_history_and_new_categories(self):
        history = History()
        self.assertIsNone(segment(history, {}))
        history.observe(Candidate(1, None), 0.6, 1)
        self.assertIsNone(segment(history, {}))
        values = vector(history, [1, 2], history)
        self.assertEqual(len(values), 7)
        self.assertAlmostEqual(values[-2], 0.6)
