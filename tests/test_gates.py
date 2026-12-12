import json
import sys
import unittest
from pathlib import Path

from feediq.gates import evaluate
from test_bundle import record


class FixturePredictor:
    def __init__(self, degraded=False):
        self.degraded = degraded

    def predict(self, rows):
        return [dict(long_view_probability=0.5 if self.degraded else float(r.user_count % 2),
                     capped_watch_ratio=0.5 if self.degraded else 0.2 + 0.6 * (r.user_count % 2))
                for r in rows]


def check_fixture(fault=None):
    samples = {p: [record(i, i, p, i % 2) for i in range(20)] for p in ("train", "validation")}
    if fault == "schema":
        del samples["validation"][0]["category"]
    if fault in ("drift", "warn"):
        for row in samples["validation"][:2 if fault == "warn" else 10]:
            row["category"] = 999
    limits = json.loads(Path("reports/gate_limits.json").read_text())
    return evaluate(FixturePredictor(fault == "performance"), samples, limits)


class GateTests(unittest.TestCase):
    def test_promotion_verdicts(self):
        for fault, expected in [(None, "pass"), ("warn", "warn"), ("drift", "block"),
                                ("schema", "block"), ("performance", "block")]:
            with self.subTest(fault=fault):
                self.assertEqual(check_fixture(fault)["status"], expected)


if __name__ == "__main__":
    result = check_fixture(sys.argv[1] if len(sys.argv) > 1 else None)
    print(json.dumps(result))
    sys.exit(int(result["status"] == "block"))
