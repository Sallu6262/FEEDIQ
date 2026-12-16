"""FastAPI session endpoints backed by the private PostgreSQL store."""

import json
import os
import random
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

import joblib
from fastapi import APIRouter, HTTPException, Request
from psycopg import OperationalError
from pydantic import BaseModel, ConfigDict, Field

from feediq import store
from feediq.media import GROUPS, TITLES
from feediq.features import Candidate, History, features
from feediq.hybrid import hybrid, upcoming
from feediq.ranking import CategoryRanker
from feediq.segments import segment

router = APIRouter()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewSession(Input):
    profile_id: int | None = None
    interests: list[int] = Field(default_factory=list, max_length=100)


class Interests(Input):
    revision: int = Field(ge=0)
    interests: list[int] = Field(max_length=100)


class Playback(Input):
    event_id: UUID
    sequence: int = Field(ge=1, le=2**63-1)
    impression: UUID
    watch_ms: int = Field(ge=0, le=2**53-1)
    rewatches: int = Field(ge=0, le=2**31-1)
    liked: bool
    advance: bool = False


def load_ranking(directory):
    path = Path(directory)
    settings = json.loads((path / "ranking-config.json").read_text())
    artifact = path / "segments.joblib"
    from feediq.audit import fingerprint
    if fingerprint(artifact) != settings["segments_sha256"]:
        raise ValueError("Ranker fingerprint mismatch")
    return CategoryRanker(joblib.load(artifact), settings["duration_means"]), settings


@contextmanager
def database(request):
    if not getattr(request.app.state, "ranking", None) or not os.getenv("FEEDIQ_DATABASE_URL"):
        raise HTTPException(503, "Session service unavailable")
    try:
        with store.connect() as db:
            yield db
    except store.Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except OperationalError as exc:
        raise HTTPException(503, "Session database unavailable") from exc


def render(db, app, state):
    model = app.state.bundle
    ranker, settings = app.state.ranking
    entries = store.catalogue(db)
    if not entries:
        raise HTTPException(503, "Catalogue is empty")
    uid = state["profile_id"]
    row = db.execute("SELECT history FROM feediq.profiles WHERE id=%s", (uid,)).fetchone()
    history = History.from_record(row["history"]) if row else History()
    historical_count = history.total.count
    historical_likes = history.total.likes
    observed = store.observations(db, state["id"])
    _, totals = store.summarize(observed)
    for obs in observed:
        history.observe(Candidate(obs["category"], obs["duration_ms"]),
                        min(1, obs["watch_ms"] / obs["duration_ms"]), int(obs["liked"]))
    candidates = [Candidate(r["category"], r["duration_ms"]) for r in entries]
    predictions = model.predict(features(c, history, model.population, model.schema) for c in candidates)
    interests = state["interests"] if uid is None else ()
    signals = ranker.scores(uid, candidates, interests, history)
    label = segment(history, ranker.fitted)
    source, weights = settings["recipe"]
    items, scores, cards = {}, {}, {}
    for entry, p, affinity in zip(entries, predictions, signals[source], strict=True):
        item = entry["id"]
        items[item] = entry["category"]
        score = float(hybrid(p["capped_watch_ratio"], p["long_view_probability"], affinity, weights))
        scores[item] = score
        cards[item] = {**entry, **p, "title": TITLES.get(item, item),
                       "category_name": GROUPS.get(entry["category"], (str(entry["category"]),))[0], "score": score, "category_signal": float(affinity)}
    counts = {cat: stats.count for cat, stats in history.categories.items()}
    rng = random.Random(f"{state['id']}/{state['revision']}")
    queue, reset = upcoming(items, scores, state["current_item"], state["seen"], counts, rng)
    return dict(session_id=state["id"], revision=state["revision"], impression=state["impression"],
                model_version=app.state.version, recipe=settings["winner"], interests=state["interests"],
                current=cards.get(state["current_item"]), upcoming=[cards[i] for i in queue],
                cycle_reset=reset, session_totals=totals, historical_totals=dict(impressions=historical_count,
                likes=historical_likes), segment=label, segment_status="insufficient_history" if label is None else "assigned",
                category_watch_affinity=dict(zip(ranker.categories, ranker.preferences(history).tolist())))


def check_interests(app, interests):
    if not set(interests).issubset(app.state.ranking[0].categories):
        raise ValueError("Unknown interest category")
    return sorted(set(interests))


@router.get("/session-options")
def session_options(request: Request):
    with database(request) as db:
        profiles = db.execute("SELECT id FROM feediq.profiles ORDER BY id").fetchall()
        return {"profiles": [row["id"] for row in profiles],
                "categories": request.app.state.ranking[0].categories,
                "category_names": {key: group[0] for key, group in GROUPS.items()}}


def opening_clip(queue, interests):
    # Exploration can move a lower-scoring match ahead of a stronger one.
    matches = (card for card in queue if card["category"] in interests)
    return max(matches, key=lambda card: card["score"], default=queue[0])


@router.post("/sessions")
def create_session(input: NewSession, request: Request):
    with database(request) as db:
        state = store.create(db, input.profile_id, check_interests(request.app, input.interests), None)
        initial = render(db, request.app, state)
        interests = state["interests"] if input.profile_id is None else ()
        first = opening_clip(initial["upcoming"], interests)["id"]
        db.execute("UPDATE feediq.sessions SET current_item=%s WHERE id=%s", (first, state["id"]))
        return render(db, request.app, store.session(db, state["id"]))


@router.patch("/sessions/{sid}/interests")
def set_interests(sid: UUID, input: Interests, request: Request):
    with database(request) as db:
        state = store.session(db, sid)
        if state["revision"] != input.revision:
            raise store.Conflict("Stale revision")
        db.execute("UPDATE feediq.sessions SET interests=%s, revision=revision+1 WHERE id=%s",
                   (check_interests(request.app, input.interests), sid))
        return render(db, request.app, store.session(db, sid))


@router.post("/sessions/{sid}/events")
def post_event(sid: UUID, input: Playback, request: Request):
    with database(request) as db:
        state = store.session(db, sid)
        body = input.model_dump(mode="json", exclude={"event_id"})
        changed = store.record(db, state, input.event_id, body)
        if changed and input.advance:
            snapshot = render(db, request.app, store.session(db, sid))
            next_id = snapshot["upcoming"][0]["id"] if snapshot["upcoming"] else state["current_item"]
            seen = [] if snapshot["cycle_reset"] else state["seen"]
            db.execute("UPDATE feediq.sessions SET current_item=%s, impression=%s, seen=%s WHERE id=%s",
                       (next_id, uuid4(), list(dict.fromkeys([*seen, state["current_item"]])), sid))
        return render(db, request.app, store.session(db, sid))


@router.get("/sessions/{sid}/feed")
@router.get("/sessions/{sid}/dashboard")
def snapshot(sid: UUID, request: Request):
    with database(request) as db:
        return render(db, request.app, store.session(db, sid))


if __name__ == "__main__":
    from feediq.audit import fingerprint
    from feediq.segments import ROOT
    report = json.loads(Path("reports/hybrid.json").read_text())
    winner = report["winner"]
    recipe = report["recipes"].get(winner, [winner, [0, 0, 1]])
    settings = dict(winner=winner, recipe=recipe, segments_sha256=fingerprint(ROOT / "segments.joblib"),
                    duration_means=json.loads(Path("reports/ranking.json").read_text())["duration_means"])
    (ROOT / "ranking-config.json").write_text(json.dumps(settings, indent=2))
