#!/usr/bin/env bash
set -euo pipefail

export FEEDIQ_FILES="$PWD/artifacts/compose-check"
export FEEDIQ_PG_PASSWORD
FEEDIQ_PG_PASSWORD=$(openssl rand -hex 24)
export FEEDIQ_IMAGE="$IMAGE"
export COMPOSE_PROJECT_NAME="feediq-ci-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
trap 'docker compose --profile training down -v' EXIT
PYTHONPATH=. uv run --locked python tests/compose_fixture.py
docker compose build train
docker compose run --rm --user "$(id -u):$(id -g)" train
export FEEDIQ_MODEL_ID
FEEDIQ_MODEL_ID=$(python -c 'from pathlib import Path; (manifest,) = Path("artifacts/compose-check/artifacts/candidates").glob("*/manifest.json"); print(manifest.parent.name)')
docker compose up -d --wait database
docker compose run --rm --no-deps api python -m feediq.store --segments /ranking/segments.joblib --catalogue /catalogue.json
docker compose up -d --wait --wait-timeout 120 --no-build api web
url=http://127.0.0.1:5180
curl -fsS --retry 5 --retry-connrefused "$url/" | grep -q FeedIQ
curl -fsS "$url/api/health" | jq -e --arg version "$FEEDIQ_MODEL_ID" '.ready and .model_version == $version'
session=$(curl -fsS -H 'Content-Type: application/json' -d '{}' "$url/api/sessions")
sid=$(jq -er '.session_id' <<<"$session")
event=$(jq -c --arg id "$(cat /proc/sys/kernel/random/uuid)" '{event_id:$id, impression, sequence:1, watch_ms:500, rewatches:0, liked:true, advance:true}' <<<"$session")
curl -fsS -H 'Content-Type: application/json' -d "$event" "$url/api/sessions/$sid/events" | jq -e '.revision == 1'
curl -fsS "$url/api/sessions/$sid/dashboard" | jq -e --arg version "$FEEDIQ_MODEL_ID" '.model_version == $version and .session_totals.likes == 1 and .session_totals.skips == 1'
