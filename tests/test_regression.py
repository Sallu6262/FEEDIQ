import unittest

import numpy as np

from feediq.regression import evaluate, group_errors


class RegressionTests(unittest.TestCase):
    def test_clipping_and_slice_denominators(self):
        y = np.array([0.0, 0.25, 1.0])
        raw = np.array([-1.0, 0.5, 2.0])
        measured = evaluate(y, raw)
        self.assertAlmostEqual(measured["mae"], 0.25 / 3)
        self.assertEqual(measured["raw_range"], [-1.0, 2.0])
        groups = group_errors(y, raw.clip(0, 1), ["missing", "short", "short"])
        self.assertEqual(groups["short"]["rows"], 2)
        self.assertAlmostEqual(groups["short"]["mae"], 0.125)
