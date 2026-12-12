import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from feediq.api import MAX_BYTES, REFERENCE, create_app
from feediq.bundle import load_bundle, save_bundle
from feediq.features import Candidate, FeatureSchema, History, features
from feediq.train import fit
from test_bundle import record


def make_fixture_bundle(root):
    schema = FeatureSchema((1,), 8.0)
    population = History()
    population.observe(Candidate(1, 10000), 0.8, 1)
    contract = dict(schema=asdict(schema), encoded_columns=list(schema.columns),
                    population_at_training_cutoff=asdict(population))
    samples = {"train": [record(i, i, "train", i % 2) for i in range(1, 15)],
               "validation": [record(i, i, "validation", i % 2) for i in range(15, 20)]}
    models, details = fit(samples, contract)
    return save_bundle(root, models, {**contract, **details})



class ServingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.directory = make_fixture_bundle(Path(tmp.name))

    def check_parity(self, directory):
        model = load_bundle(directory)
        category = model.schema.categories[0]
        inputs = [Candidate(category, 12500), Candidate(99999, None), Candidate(None, None)]
        expected = model.predict([features(c, History(), model.population, model.schema) for c in inputs])
        with patch("feediq.api.load_bundle", wraps=load_bundle) as loader:
            with TestClient(create_app(directory)) as client:
                self.assertTrue(client.get("/health").json()["ready"])
                info = client.get("/model-info").json()
                self.assertEqual(info["model_version"], directory.name)
                self.assertEqual(info["validation_metrics"], model.manifest["validation_metrics"])
                csv_data = f"category,duration_ms\n{category},12500\n99999,\n,\n"
                batch = client.post("/predict-batch", files={"file": ("test.csv", csv_data)}).json()
                self.assertEqual(batch["model_version"], directory.name)
                self.assertEqual(len(batch["predictions"]), len(inputs))
                for c, offline, result in zip(inputs, expected, batch["predictions"], strict=True):
                    body = {"category": c.category}
                    if c.duration_ms is not None:
                        body["duration_ms"] = c.duration_ms
                    single = client.post("/predict", json=body).json()
                    self.assertEqual(single.pop("model_version"), directory.name)
                    for key, value in offline.items():
                        if value is None:
                            self.assertIsNone(single[key])
                            self.assertIsNone(result[key])
                        else:
                            self.assertAlmostEqual(value, single[key], places=12)
                            self.assertAlmostEqual(value, result[key], places=12)
                loader.assert_called_once_with(directory)

    def test_parity(self):
        self.check_parity(self.directory)

    def test_recorded_m06_bundle_parity(self):
        directory = Path("artifacts/models") / json.loads(REFERENCE.read_text())["bundle_id"]
        if not directory.exists():
            self.skipTest("Recorded local development bundle absent")
        self.check_parity(directory)

    def test_model_unavailable(self):
        with TestClient(create_app(self.directory / "missing")) as client:
            for url in ("/health", "/model-info"):
                self.assertEqual(client.get(url).status_code, 503)
            self.assertEqual(client.post("/predict", json={"category": 1}).status_code, 503)
            response = client.post("/predict-batch", files={"file": ("a.csv", "category\n1")})
            self.assertEqual(response.status_code, 503)

    def test_validation_and_limits(self):
        with TestClient(create_app(self.directory)) as client:
            for body in ({}, {"category": True}, {"category": 1, "duration_ms": -1},
                         {"category": "1"}, {"category": 1, "unexpected": 1}):
                self.assertEqual(client.post("/predict", json=body).status_code, 422)
            response = client.post("/predict", content='{"category":1,"duration_ms":1e999}',
                                   headers={"content-type": "application/json"})
            self.assertEqual(response.status_code, 422)
            for data in ("category", "category,category\n1,2", "extra\n1", "category\n1,2",
                         "category,duration_ms\n1,NaN", b"category\n\xff"):
                self.assertEqual(client.post("/predict-batch", files={"file": ("x.csv", data)}).status_code, 422)
            for data in (b"x" * MAX_BYTES, "category\n" + "1\n" * 1001):
                with self.assertLogs("uvicorn.error", level="INFO") as logs:
                    response = client.post("/predict-batch", files={"file": ("x.csv", data)})
                self.assertEqual(response.status_code, 413)
                event = json.loads(logs.records[-1].getMessage())
                self.assertEqual((event["status"], event["model_version"]), (413, self.directory.name))
