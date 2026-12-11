import csv
import io
import tarfile
import tempfile
import unittest
from pathlib import Path

from feediq.audit import BASIC, LOGS, fingerprint
from feediq.clean import clean


class CleaningTests(unittest.TestCase):
    def test_file_local_identity_targets_and_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "sample.tar.gz"
            header = "user_id,video_id,time_ms,duration_ms,play_time_ms,tab,is_like,long_view,is_rand,is_follow\n"
            zero = "1,2,10,1000,0,1,0,0,0,0\n"
            replay = "1,2,11,1000,2000,1,1,1,0,0\n"
            # Same user, item, time and engagement. An auxiliary source field differs.
            distinct = "1,2,10,1000,0,1,0,0,0,1\n"
            invalid = "1,2,12,0,0,1,0,0,0,0\n"
            long_only = "1,2,13,30000,18000,1,0,1,0,0\n"
            tables = {
                BASIC: "video_id,video_type\n2,NORMAL\n3,AD\n",
                LOGS[0]: header + zero + replay + zero + distinct + invalid * 2 + long_only,
                LOGS[1]: header + zero,
                LOGS[2]: header + "1,3,14,1000,0,1,0,0,1,0\n",
            }
            with tarfile.open(archive, "w:gz") as tar:
                for name, data in tables.items():
                    member = tarfile.TarInfo(f"KuaiRand-Pure/data/{name}")
                    payload = data.encode()
                    member.size = len(payload)
                    tar.addfile(member, io.BytesIO(payload))
            original = fingerprint(archive)
            report = clean(archive, root)
            self.assertEqual(fingerprint(archive), original)
            first = report["sources"][LOGS[0]]
            self.assertEqual(first["counts"]["excess_exact_rows"], 2)
            self.assertEqual(first["counts"]["excluded_duration"], 2)
            self.assertEqual(first["counts"]["eligible_duplicates_removed"], 1)
            before = first["engagement"]["eligible_before_dedup"]["all"]
            after = first["engagement"]["eligible_after_dedup"]["all"]
            self.assertEqual((before["rows"], after["rows"]), (5, 4))
            self.assertEqual((before["like_rate"], after["like_rate"]), (1/5, 1/4))
            self.assertEqual((after["completion_rate"], after["long_view_rate"]), (1/4, 2/4))
            self.assertEqual(after["mean_capped_watch_ratio"], 0.4)
            self.assertEqual(after["label_disagreements"], 0)
            self.assertIsNone(report["sources"][LOGS[2]]["engagement"]["eligible_after_dedup"]["all"]["like_rate"])
            with (root / "eligible_interactions.csv").open(newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual([r["source_row"] for r in rows], ["1", "2", "4", "7", "1"])
            self.assertEqual([float(r["capped_watch_ratio"]) for r in rows], [0, 1, 0, 0.6, 0])
            self.assertEqual(rows[-1]["source_log"], LOGS[1])
            self.assertEqual(clean(archive, root), report)
