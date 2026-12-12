import random
import unittest

from feediq.hybrid import hybrid, upcoming


class QueueTests(unittest.TestCase):
    def test_never_seen_item_and_bounded_cycle_reset(self):
        items = {"playing": 1, "seen": 2, "brand-new": 3}
        scores = {i: hybrid(0.7, 0.4, 0.2, [0.6, 0.25, 0.15]) for i in items}
        queue, reset = upcoming(items, scores, "playing", {"seen"}, {}, random.Random(1))
        self.assertEqual((queue, reset), (["brand-new"], False))
        queue, reset = upcoming(items, scores, "playing", set(items), {}, random.Random(1))
        self.assertTrue(reset)
        self.assertEqual(set(queue), {"seen", "brand-new"})
