import csv
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

from feediq.evaluate import evaluate_rows, exposure_rows


class EvaluationTests(unittest.TestCase):
    def test_random_cutoff_and_first_view_per_candidate(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "features.csv"
            with path.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow("time_ms partition user_id video_id category duration_missing duration_seconds long_view capped_watch_ratio".split())
                for t, partition, uid, vid, label in (
                    (1, "train", 1, 3, 1), (2, "random", 2, 5, 1),
                    (3, "test", 2, 5, 1), (3, "random", 2, 5, 0),
                    (4, "random", 2, 5, 1), (5, "random", 1, 3, 1),
                ):
                    writer.writerow((t, partition, uid, vid, 7, 0, 10, label, label))
            groups = defaultdict(dict)
            rows = list(exposure_rows(path, "random", {"test_start_ms": 3}, groups))
        self.assertEqual([r["time_ms"] for r in rows], ["3", "4", "5"])
        self.assertEqual([r["cold_user"] for r in rows], [True, True, False])
        self.assertEqual([r["cold_video"] for r in rows], [True, True, False])
        self.assertEqual(groups[2][5]["long_view"], "0")

    def test_duration_boundaries_and_prior_feedback(self):
        class Constant:
            def predict(self, rows):
                return [dict(long_view_probability=0.5, capped_watch_ratio=0.5) for row in rows]

        rows = [dict(category=7, duration_seconds=duration, duration_missing=missing,
                     user_count=i, category_count=0, user_watch_ratio=0, category_watch_ratio=0,
                     category_like_rate=0, population_history_available=1,
                     cold_user=i < 2, cold_video=False, long_view=1, capped_watch_ratio=0.75)
                for i, (duration, missing) in enumerate([(5, 0), (15, 0), (16, 0), (30, 0), (15, 1)])]
        scores = evaluate_rows(rows, Constant())
        self.assertEqual(scores["all"]["mae"], 0.25)
        self.assertIsNone(scores["all"]["roc_auc"])
        self.assertEqual(scores["no_prior_feedback"]["rows"], 1)
        self.assertEqual(scores["viewer_absent_from_train"]["rows"], 2)
        self.assertEqual(scores["video_absent_from_train"], {"rows": 0})
        self.assertEqual(scores["duration_5_to_15s"]["rows"], 2)
        self.assertEqual(scores["duration_over_15_to_30s"]["rows"], 2)
