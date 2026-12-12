"""Private PostgreSQL state for FeedIQ. Each write serializes on one session row."""

import json
import os
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from feediq.features import Candidate, History


class Conflict(ValueError):
    pass


def connect():
    return psycopg.connect(os.environ["FEEDIQ_DATABASE_URL"], row_factory=dict_row, connect_timeout=5)


def migrate(db):
    db.execute(Path("migrations/001_sessions.sql").read_text())


def seed(db, profiles, catalogue):
    with db.cursor() as cur:
        cur.executemany("INSERT INTO feediq.profiles VALUES (%s,%s) ON CONFLICT DO NOTHING",
                        [(u, Jsonb(asdict(h))) for u, h in profiles.items()])
        cur.executemany("INSERT INTO feediq.catalogue VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                        [(r["id"], r["category"], r["duration_ms"], r.get("media_url")) for r in catalogue])


def catalogue(db):
    return db.execute("SELECT * FROM feediq.catalogue ORDER BY id").fetchall()


def create(db, profile, interests, first):
    if profile is not None and not db.execute("SELECT 1 FROM feediq.profiles WHERE id=%s", (profile,)).fetchone():
        raise KeyError("Unknown profile")
    return db.execute("""INSERT INTO feediq.sessions(id, profile_id, interests, current_item, impression)
                         VALUES (%s,%s,%s,%s,%s) RETURNING *""",
                      (uuid4(), profile, interests, first, uuid4())).fetchone()


def session(db, sid):
    row = db.execute("SELECT * FROM feediq.sessions WHERE id=%s FOR UPDATE", (sid,)).fetchone()
    if row is None:
        raise KeyError("Unknown session")
    return row


def observations(db, sid):
    return db.execute("""SELECT o.*, c.category, c.duration_ms FROM feediq.observations o
                         JOIN feediq.catalogue c ON c.id=o.item_id WHERE session_id=%s""", (sid,)).fetchall()


def summarize(rows):
    history = History()
    watch_ms = skips = completions = rewatches = 0
    for row in rows:
        play, duration = row["watch_ms"], row["duration_ms"]
        history.observe(Candidate(row["category"], duration), min(1, play / duration), int(row["liked"]))
        watch_ms += play
        skips += row["advanced"] and play < min(3000, duration)
        completions += play >= duration
        rewatches += row["rewatches"]
    return history, dict(impressions=len(rows), watch_ms=watch_ms, skips=skips, completions=completions,
                         rewatches=rewatches, likes=history.total.likes)


def record(db, state, event_id, payload):
    """Caller holds the session lock until the event and queue transition commit."""
    sid = state["id"]
    prior = db.execute("SELECT payload FROM feediq.events WHERE session_id=%s AND event_id=%s",
                       (sid, event_id)).fetchone()
    if prior:
        if prior["payload"] != payload:
            raise Conflict("Event ID already used with different content")
        return False
    if payload["sequence"] != state["revision"] + 1 or str(state["impression"]) != payload["impression"]:
        raise Conflict("Stale revision or impression")
    previous = db.execute("""SELECT watch_ms, rewatches FROM feediq.observations
                             WHERE session_id=%s AND impression=%s""", (sid, state["impression"])).fetchone()
    duration = db.execute("SELECT duration_ms FROM feediq.catalogue WHERE id=%s",
                          (state["current_item"],)).fetchone()["duration_ms"]
    play, repeats = payload["watch_ms"], payload["rewatches"]
    if (play < 0 or repeats < 0 or (repeats and play < (1 + repeats) * duration) or
            previous and (play < previous["watch_ms"] or repeats < previous["rewatches"])):
        raise ValueError("Inconsistent cumulative playback")
    db.execute("""INSERT INTO feediq.observations VALUES (%s,%s,%s,%s,%s,%s,%s)
                  ON CONFLICT (session_id, impression) DO UPDATE SET watch_ms=excluded.watch_ms,
                  liked=excluded.liked, rewatches=excluded.rewatches, advanced=excluded.advanced""",
               (sid, state["impression"], state["current_item"], play, payload["liked"], repeats, payload["advance"]))
    db.execute("INSERT INTO feediq.events VALUES (%s,%s,%s,%s)",
               (sid, event_id, payload["sequence"], Jsonb(payload)))
    db.execute("UPDATE feediq.sessions SET revision=revision+1 WHERE id=%s", (sid,))
    return True


if __name__ == "__main__":
    import argparse
    import joblib
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogue", type=Path, help="JSON array of distinct demo IDs, categories and durations")
    parser.add_argument("--segments", type=Path, help="Trusted local M12 artifact to seed historical profiles")
    args = parser.parse_args()
    profiles = {}
    if args.segments:
        fitted = joblib.load(args.segments)
        for label in sorted(set(fitted["labels"].values())):
            uid = next(u for u, k in fitted["labels"].items() if k == label)
            profiles[uid] = fitted["histories"][uid]
    with connect() as db:
        migrate(db)
        seed(db, profiles, json.loads(args.catalogue.read_text()) if args.catalogue else [])
