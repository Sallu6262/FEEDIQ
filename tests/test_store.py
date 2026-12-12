import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

from feediq import store
from feediq.features import Candidate, History


@unittest.skipUnless(os.getenv("FEEDIQ_TEST_DATABASE_URL"), "Requires the isolated PostgreSQL test database")
class StoreTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, FEEDIQ_DATABASE_URL=os.environ["FEEDIQ_TEST_DATABASE_URL"])
        env.start()
        self.addCleanup(env.stop)
        historical = History()
        historical.observe(Candidate(1, 10000), 0.8, 1)
        with store.connect() as db:
            store.migrate(db)
            store.seed(db, {101: historical}, [dict(id="fixture-1", category=1, duration_ms=10000)])
            self.a = store.create(db, 101, [], "fixture-1")
            self.b = store.create(db, None, [1], "fixture-1")

    def test_concurrent_duplicates_isolation_order_and_like_toggles(self):
        sid, event = self.a["id"], uuid4()
        body = dict(sequence=1, impression=str(self.a["impression"]), watch_ms=1500, liked=True,
                    rewatches=0, advance=False)

        def write(eid, payload):
            with store.connect() as db:
                return store.record(db, store.session(db, sid), eid, payload)

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: write(event, body), range(2)))
        self.assertEqual(sorted(outcomes), [False, True])
        with self.assertRaises(store.Conflict):
            write(event, dict(body, liked=False))
        with self.assertRaises(store.Conflict):
            write(uuid4(), dict(body, sequence=3))
        write(uuid4(), dict(body, sequence=2, liked=False, advance=True))
        with store.connect() as db:
            h, totals = store.summarize(store.observations(db, sid))
            self.assertEqual((h.total.count, totals["skips"], totals["likes"]), (1, 1, 0))
            self.assertEqual(store.observations(db, self.b["id"]), [])
            self.assertEqual(store.session(db, sid)["revision"], 2)
            profile = db.execute("SELECT history FROM feediq.profiles WHERE id=101").fetchone()
            self.assertEqual(profile["history"]["total"]["count"], 1)


class PlaybackTests(unittest.TestCase):
    def test_short_play_boundary_completion_and_rewatch(self):
        rows = [dict(category=1, liked=False, advanced=True, duration_ms=10000, watch_ms=3000, rewatches=0),
                dict(category=1, liked=True, advanced=True, duration_ms=2000, watch_ms=4000, rewatches=1)]
        _, totals = store.summarize(rows)
        self.assertEqual((totals["skips"], totals["completions"], totals["rewatches"]), (0, 1, 1))
