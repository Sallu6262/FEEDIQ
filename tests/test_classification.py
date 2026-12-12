import unittest

import numpy as np
from sklearn.metrics import f1_score

from feediq.classification import evaluate, f1_threshold


class ClassificationTests(unittest.TestCase):
    def test_threshold_and_calibration_with_ties(self):
        y = np.array([0, 1, 0, 1])
        scores = np.array([0, 0.25, 0.25, 1.0])
        threshold = f1_threshold(y, scores)
        result = evaluate(y, scores, threshold)
        self.assertEqual(result["f1"], max(f1_score(y, scores >= t) for t in scores))
        self.assertEqual(sum(b["rows"] for b in result["calibration_bins"]), len(y))
        self.assertEqual(result["calibration_bins"][-1]["observed"], 1.0)
