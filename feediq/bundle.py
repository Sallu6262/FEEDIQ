"""Publish and load trusted, immutable FeedIQ model directories."""

import hashlib
import json
import math
import pickle
import platform
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from feediq.audit import fingerprint
from feediq.features import FeatureRow, FeatureSchema, History


def runtime_versions():
    return {"python": platform.python_version(),
            **{name: version(name) for name in ("scikit-learn", "numpy", "scipy", "joblib")}}


def save_bundle(root, models, metadata):
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as staging:
        directory = Path(staging) / "bundle"
        directory.mkdir()
        with (directory / "models.pkl").open("wb") as stream:
            pickle.dump(models, stream, protocol=5)
        manifest = {**metadata, "format": 1, "runtime": runtime_versions(),
                    "model_sha256": fingerprint(directory / "models.pkl")}
        raw = (json.dumps(manifest, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
        (directory / "manifest.json").write_bytes(raw)
        target = root / hashlib.sha256(raw).hexdigest()
        try:
            directory.rename(target)
        except OSError:
            if not target.is_dir():
                raise
            load_bundle(target)
        return target


class ModelBundle:
    def __init__(self, manifest, models):
        self.manifest = manifest
        self.schema = FeatureSchema(**manifest["schema"])
        self.population = History.from_record(manifest["population_at_training_cutoff"])
        self.classifier, self.regressor = models
        if list(self.schema.columns) != manifest["encoded_columns"]:
            raise ValueError("Bundle feature order differs from the runtime schema")
        if any(m.n_features_in_ != len(self.schema.columns) for m in models):
            raise ValueError("Bundle model width differs from feature schema")
        if list(self.classifier.classes_) != [0, 1]:
            raise ValueError("Expected binary long-view classes 0 and 1")

    def predict(self, rows):
        rows = list(rows)
        if not rows:
            return []
        matrix = [self.schema.encode(row) for row in rows]
        probabilities = self.classifier.predict_proba(matrix)[:, 1]
        ratios = self.regressor.predict(matrix).clip(0.0, 1.0)
        return [{"long_view_probability": float(p), "capped_watch_ratio": float(r),
                 "expected_capped_watch_seconds": None if row.duration_missing else float(r * row.duration_seconds)}
                for row, p, r in zip(rows, probabilities, ratios, strict=True)]


def load_bundle(directory):
    """Load only a locally built or otherwise trusted bundle. Pickle executes code."""
    directory = Path(directory)
    raw = (directory / "manifest.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != directory.name:
        raise ValueError("Bundle manifest fingerprint mismatch")
    manifest = json.loads(raw)
    trained = manifest.get("runtime", {})
    current = runtime_versions()
    # Managed runtimes choose the CPython patch. The numerical libraries must
    # match exactly, and a patch change requires successful prediction replay.
    python = trained.get("python", "")
    if (manifest.get("format") != 1 or trained != {**current, "python": python}
            or python.split(".")[:2] != current["python"].split(".")[:2]):
        raise ValueError("Incompatible bundle format or dependency versions")
    model_file = directory / "models.pkl"
    if fingerprint(model_file) != manifest["model_sha256"]:
        raise ValueError("Bundle model fingerprint mismatch")
    with model_file.open("rb") as stream:
        bundle = ModelBundle(manifest, pickle.load(stream))
    if python != current["python"]:
        if not manifest.get("reload_cases"):
            raise ValueError("Python patch differs and bundle has no reload cases")
        verify_cases(bundle)
    return bundle


def verify(directory):
    return verify_cases(load_bundle(directory))


def verify_cases(bundle):
    cases = bundle.manifest["reload_cases"]
    results = bundle.predict([FeatureRow(**case["features"]) for case in cases])
    for result, case in zip(results, cases, strict=True):
        for key, expected in case["expected"].items():
            actual = result[key]
            if actual != expected and (actual is None or expected is None or
                                       not math.isclose(actual, expected, abs_tol=1e-12, rel_tol=1e-12)):
                raise ValueError(f"Reloaded prediction differs for {key}")
    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Verify predictions from a trusted local FeedIQ bundle")
    parser.add_argument("directory", type=Path)
    print(json.dumps(verify(parser.parse_args().directory), indent=2))
