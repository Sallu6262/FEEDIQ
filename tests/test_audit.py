import io
import tarfile
import tempfile
import unittest
from pathlib import Path

from feediq.audit import BASIC, LOGS, STATS, USERS, audit


class SourceAuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.archive = Path(temp.name) / "sample.tar.gz"
        self.categories = Path(temp.name) / "categories.csv"
        self.category_header = (
            "final_video_id,first_level_category_id,second_level_category_id,"
            "third_level_category_id,fourth_level_category_id\n"
        )
        self.categories.write_text(self.category_header + "12,7,-124,,3\n", encoding="utf-8")
        header = "user_id,video_id,time_ms,duration_ms,play_time_ms,long_view,is_like,is_rand,tab\n"
        event = "2,12,1000,2000,1000,0,0,0,1\n"
        tables = {
            BASIC: "video_id,video_type,video_duration\n12,NORMAL,2000\n",
            STATS: "video_id\n12\n",
            USERS: "user_id\n2\n",
            **{name: header + event * 2 for name in LOGS},
        }
        with tarfile.open(self.archive, "w:gz") as tar:
            for name, data in tables.items():
                payload = data.encode()
                info = tarfile.TarInfo(f"KuaiRand-Pure/data/{name}")
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))

    def test_counts_duplicates_without_removing_exposures(self):
        result = audit(self.archive, self.categories)
        self.assertEqual(result["interaction_rows"], 6)
        self.assertEqual(result["tables"][LOGS[0]]["exact_duplicate_rows"], 1)
        levels = result["tables"]["categories.csv"]["missing_or_nonpositive_category_ids"]
        self.assertEqual(levels["second_level_category_id"], 1)
        self.assertEqual(levels["third_level_category_id"], 1)

    def test_missing_column_fails(self):
        self.categories.write_text("final_video_id\n12\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "first_level_category_id"):
            audit(self.archive, self.categories)

    def test_equal_sized_tables_with_mismatched_ids_fail(self):
        self.categories.write_text(self.category_header + "13,7,1,2,3\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "1 left-only, 1 right-only"):
            audit(self.archive, self.categories)
