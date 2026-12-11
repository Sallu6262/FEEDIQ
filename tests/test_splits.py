import csv
import tempfile
import unittest
from pathlib import Path

from feediq.audit import LOGS, fingerprint
from feediq.splits import Boundaries, build_manifest, choose_boundaries, validate_partitions


class EvaluationSplitTests(unittest.TestCase):
    def test_ties_at_boundaries_are_never_split(self):
        times = [1] * 85 + [2] * 5 + [3] * 10
        bounds = choose_boundaries(reversed(times))
        self.assertEqual(bounds, Boundaries(2, 3))
        for source in LOGS[:2]:
            self.assertEqual([bounds.partition(source, t) for t in (1, 2, 3)],
                             ["train", "validation", "test"])
        self.assertEqual(choose_boundaries([1] * 98 + [2, 3]), bounds)
        with self.assertRaisesRegex(ValueError, "Three distinct"):
            choose_boundaries([1, 1, 2])

    def test_mixed_sources_overlap_and_cold_slices(self):
        early, late, random = LOGS
        rows = [
            (late, 0, 3, 22, 8, 15000, 1),
            (early, 0, 1, 11, 7, 30000, 0),
            (late, 0, 1, 11, 7, 30000, 0),
            (early, 0, 2, 11, 8, 15001, 1),
            (random, 1, 1, 55, 9, 5000, 0),
            (random, 1, 3, 22, 8, 15000, 1),
            (random, 1, 4, 33, 9, 30001, 0),
        ]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "eligible.csv"
            def write(events):
                with path.open("w", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(("source_log", "is_rand", "time_ms", "user_id",
                                     "video_id", "duration_ms", "long_view"))
                    writer.writerows(events)
            write(rows)
            manifest = build_manifest(path, fingerprint(path))
            p = manifest["partitions"]
            self.assertEqual([p[k]["rows"] for k in ("train", "validation", "test", "random")], [2, 1, 1, 3])
            self.assertEqual(manifest["random_forward_evaluation"]["rows"], 1)
            self.assertEqual(manifest["overlap"]["standard_files_shared_user_video_time_keys"], 1)
            self.assertEqual(manifest["overlap"]["random_rows_matching_standard_user_video_time"], 1)
            self.assertEqual(p["test"]["user_absent_from_train"], 1)
            self.assertEqual(p["validation"]["video_absent_from_train"], 1)
            self.assertEqual(p["test"]["duration_5_to_15s"], 1)
            self.assertEqual(p["validation"]["duration_over_15_to_30s"], 1)
            p["train"]["last_ms"] = p["validation"]["first_ms"]
            with self.assertRaisesRegex(ValueError, "overlap"):
                validate_partitions(p)
            p["train"]["last_ms"] = 1
            p["train"]["source_counts"][random] = 1
            with self.assertRaisesRegex(ValueError, "misplaced"):
                validate_partitions(p)
            write(rows + [(random, 1, 200, 22, 7, 2000, 1)] * 100)
            self.assertEqual(build_manifest(path, fingerprint(path))["test_start_ms"], 3)
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                build_manifest(path, manifest["eligible_csv_sha256"])
            write(rows + [(random, 0, 3, 22, 8, 15000, 1)])
            with self.assertRaisesRegex(ValueError, "flag and source"):
                build_manifest(path, fingerprint(path))
