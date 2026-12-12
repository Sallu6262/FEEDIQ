import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from dataclasses import asdict
from pathlib import Path

from feediq.bundle import load_bundle, save_bundle
from feediq.features import FeatureRow, FeatureSchema, History
from feediq.splits import Boundaries, RANDOM, STANDARD
from feediq.train import delayed_training_labels, fit, sample_records


def record(t, ordinal, part, label=0, source=STANDARD[0]):
    row = FeatureRow(1, 10.0, 0, ordinal, ordinal, 0.3, 0.2, 0.1, 1)
    return {**row._asdict(), "source_log": source, "source_row": str(ordinal),
            "long_view": str(label), "capped_watch_ratio": str(0.2 + label * 0.6),
            "partition": part, "time_ms": str(t)}


class DevelopmentBundleTests(unittest.TestCase):
    def test_sample_preserves_ties_and_excludes_unavailable_and_reserved_outcomes(self):
        bounds = Boundaries(10, 20)
        rows = [record(1, 1, "train"), record(8, 2, "train"), record(8, 3, "train"),
                record(9, 4, "train"), record(10, 5, "validation"), record(10, 6, "validation"),
                record(10, 7, "random", source=RANDOM), record(20, 8, "test")]
        with tempfile.TemporaryDirectory() as tmp:
            eligible = Path(tmp) / "eligible.csv"
            eligible.write_text("source_log,source_row,time_ms,play_time_ms\n"
                                f"{STANDARD[0]},4,9,1\n{STANDARD[0]},3,8,1\n{RANDOM},7,1,20\n")
            delayed = delayed_training_labels(eligible, 10)
        sample = sample_records(rows, bounds, 4, delayed, 2, 1)
        self.assertEqual([r["source_row"] for r in sample["train"]], ["2", "3"])
        self.assertEqual([r["source_row"] for r in sample["validation"]], ["5", "6"])

    def test_bundle_roundtrip_integrity_and_compatibility(self):
        schema = FeatureSchema((1,), 10.0)
        contract = dict(schema=asdict(schema), encoded_columns=list(schema.columns),
                        population_at_training_cutoff=asdict(History()))
        samples = {"train": [record(i, i, "train", i % 2) for i in range(1, 15)],
                   "validation": [record(i, i, "validation", i % 2) for i in range(15, 20)]}
        models, details = fit(samples, contract)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = save_bundle(root, models, {**contract, **details})
            predictions = json.loads(subprocess.check_output(
                [sys.executable, "-m", "feediq.bundle", str(directory)], text=True))
            self.assertEqual(len(predictions), 2)
            self.assertIsNone(predictions[1]["expected_capped_watch_seconds"])
            self.assertEqual(directory, save_bundle(root, models, {**contract, **details}))
            with self.assertRaises(FileNotFoundError):
                load_bundle(root / "missing")
            manifest = json.loads((directory / "manifest.json").read_bytes())
            with patch("feediq.bundle.platform.python_version", return_value="3.12.999"):
                load_bundle(directory)
                predictions[0]["long_view_probability"] += 0.1
                with patch("feediq.bundle.ModelBundle.predict", return_value=predictions):
                    with self.assertRaisesRegex(ValueError, "Reloaded prediction differs"):
                        load_bundle(directory)
            with patch("feediq.bundle.platform.python_version", return_value="3.13.0"):
                with self.assertRaisesRegex(ValueError, "Incompatible"):
                    load_bundle(directory)
            manifest["format"] = -1
            raw = json.dumps(manifest).encode()
            unsupported = root / hashlib.sha256(raw).hexdigest()
            unsupported.mkdir()
            (unsupported / "manifest.json").write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "Incompatible"):
                load_bundle(unsupported)
            (directory / "models.pkl").write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "model fingerprint"):
                load_bundle(directory)
