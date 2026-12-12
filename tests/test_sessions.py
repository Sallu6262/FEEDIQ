import json
import os
import statistics
import tempfile
import unittest
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

import joblib
from fastapi.testclient import TestClient
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from feediq import store
from feediq.api import create_app
from feediq.audit import fingerprint
from feediq.features import Candidate, History
from feediq.segments import vector
from test_api import make_fixture_bundle


def demo_fixture(root):
    model_path = make_fixture_bundle(root)
    profiles = {}
    for uid in (501, 502):
        history = History()
        for _ in range(6):
            history.observe(Candidate(1, 10000), 0.5 if uid == 501 else 0.9, int(uid == 502))
        profiles[uid] = history
    pop = profiles[501]
    matrix = [vector(h, [1], pop) for h in profiles.values()]
    scaler = StandardScaler().fit(matrix)
    model = KMeans(n_clusters=2, n_init=1, random_state=351).fit(scaler.transform(matrix))
    fitted = dict(histories=profiles, labels=dict(zip(profiles, model.labels_.tolist())), model=model,
                  scaler=scaler, population=pop, categories=[1])
    joblib.dump(fitted, root / "segments.joblib")
    (root / "ranking-config.json").write_text(json.dumps(dict(winner="cluster_hybrid",
        recipe=["cluster_neighbours", [0.6, 0.25, 0.15]], duration_means={},
        segments_sha256=fingerprint(root / "segments.joblib"))))
    return model_path, profiles


@unittest.skipUnless(os.getenv("FEEDIQ_TEST_DATABASE_URL"), "Requires isolated PostgreSQL")
class SessionTests(unittest.TestCase):
    def test_historical_and_onboarded_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model, profiles = demo_fixture(root)
            self.replay(model, root, profiles, [dict(id=f"test-clip-{i}", category=1, duration_ms=10000+i)
                                                for i in range(4)])

    def replay(self, model, root, profiles, catalogue):
        timings = []
        with patch.dict(os.environ, FEEDIQ_RANKING_DIR=str(root),
                        FEEDIQ_DATABASE_URL=os.environ["FEEDIQ_TEST_DATABASE_URL"]):
            with store.connect() as db:
                store.migrate(db)
                store.seed(db, profiles, catalogue)
            with TestClient(create_app(model)) as client:
                category = catalogue[0]["category"]
                for uid in (None, next(iter(profiles))):
                    response = client.post("/sessions", json=dict(profile_id=uid, interests=[category]))
                    self.assertEqual(response.status_code, 200, response.text)
                    before = response.json()
                    base = "/sessions/" + before["session_id"]
                    initial = profiles[uid].total.count if uid is not None else 0
                    self.assertEqual(before["historical_totals"]["impressions"], initial)
                    self.assertEqual(before["session_totals"]["impressions"], 0)
                    item = before["current"]
                    body = dict(event_id=str(uuid4()), sequence=1, impression=before["impression"],
                                watch_ms=item["duration_ms"], rewatches=0, liked=True)
                    start = perf_counter()
                    response = client.post(base + "/events", json=body)
                    timings.append(1000 * (perf_counter() - start))
                    self.assertEqual(response.status_code, 200, response.text)
                    after = response.json()
                    self.assertEqual(after["current"]["id"], item["id"])
                    cat = str(item["category"])
                    if cat in before["category_watch_affinity"]:
                        previous = profiles[uid].categories.get(item["category"]) if uid is not None else None
                        evidence = previous.count if previous else 0
                        expected = (before["category_watch_affinity"][cat] * (5 + evidence) + 1) / (6 + evidence)
                        self.assertAlmostEqual(after["category_watch_affinity"][cat], expected)
                    for card in after["upcoming"]:
                        self.assertAlmostEqual(card["score"], 0.6 * card["capped_watch_ratio"] +
                                               0.25 * card["long_view_probability"] + 0.15 * card["category_signal"])
                    self.assertEqual(after["session_totals"], dict(impressions=1, watch_ms=item["duration_ms"],
                                         completions=1, skips=0, likes=1, rewatches=0))
                    self.assertEqual(after["model_version"], model.name)
                    self.assertEqual(client.post(base+"/events", json=body).json(), after)
                    self.assertEqual(client.get(base+"/dashboard").json(), after)
                    changed = client.patch(base+"/interests", json=dict(revision=1, interests=[])).json()
                    self.assertEqual(changed["revision"], 2)
                    stale = client.patch(base+"/interests", json=dict(revision=1, interests=[category]))
                    self.assertEqual(stale.status_code, 409)
                    next_body = dict(body, event_id=str(uuid4()), sequence=3, advance=True, liked=False)
                    advanced = client.post(base+"/events", json=next_body).json()
                    self.assertNotEqual(advanced["current"]["id"], item["id"])
                    self.assertEqual((advanced["session_totals"]["impressions"],advanced["session_totals"]["likes"]),(1,0))
                    self.assertEqual(client.get(base+"/feed").json()["impression"], advanced["impression"])
                for _ in range(12):
                    start = perf_counter()
                    self.assertEqual(client.get(base+"/dashboard").status_code, 200)
                    timings.append(1000*(perf_counter()-start))
        return timings


if __name__ == "__main__":
    import csv
    from feediq.segments import ROOT
    fitted = joblib.load(ROOT / "segments.joblib")
    uid = next(iter(fitted["labels"]))
    sample = {}
    with Path("data/derived/interaction_features.csv").open() as stream:
        for row in csv.DictReader(stream):
            if row["partition"] == "train" and int(row["category"]) > 0 and not int(row["duration_missing"]):
                key = "historical-demo-" + row["video_id"]
                sample[key] = dict(id=key, category=int(row["category"]),
                                   duration_ms=round(float(row["duration_seconds"])*1000))
                if len(sample) == 15:
                    break
    version = json.loads(Path("reports/release_candidate.json").read_text())["bundle_id"]
    model_dir = Path(os.getenv("FEEDIQ_MODEL_DIR", Path("artifacts/candidates") / version))
    times = SessionTests().replay(model_dir, ROOT, {uid:fitted["histories"][uid]},
                                  list(sample.values()))
    import subprocess
    if os.name == "nt":
        output = subprocess.check_output(["powershell", "-NoProfile", "-Command",
                                         f"(Get-Process -Id {os.getpid()}).PeakWorkingSet64"])
        peak = int(output) / (1024 ** 2)
    else:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    report = dict(model_version=model_dir.name, metadata_sample=len(sample), historical_events=fitted["histories"][uid].total.count,
                  timed_requests=len(times), median_ms=statistics.median(times),
                  p95_ms=sorted(times)[int(0.95*len(times)+0.999)-1],
                  integration_process_peak_mib=peak)
    print(json.dumps(report))
