# FeedIQ

FeedIQ is a CS351 Entertainment & Media project for personalized short-video ranking. The models predict long views and capped watch ratio, segment audience preferences and score upcoming videos.

[Open FeedIQ](https://feediq-cs351.vercel.app/). Choose **New viewer**, pick a topic and select **Start watching**. Use **Feed** for playback and **Insights** for predictions, activity, viewer affinities and the ranked queue. The theme button switches between light and dark mode. [Model readiness](https://feediq-cs351.vercel.app/api/health)

[Project report](reports/final_report.md) · [PDF report](reports/final_report.pdf) · [Final evaluation](reports/final_evaluation.json) · [Release and rollback evidence](FeedIQ_Project_Tracker.md)

## Contribute to the frontend on Windows

After accepting the GitHub collaborator invite, open PowerShell with Git and Node.js 24 installed. If you already cloned this repository, open its root and replace the first two lines with `git pull --ff-only origin main` to get the new command. If Git reports conflicting local changes, preserve them before updating.

```powershell
git clone https://github.com/Sallu6262/FEEDIQ.git
cd FEEDIQ
git switch -c frontend-redesign
cd frontend
npm.cmd ci
npm.cmd run dev:demo
```

Open the local URL printed by Vite. Your local UI uses the live API, models and videos. Actions create real demo sessions. No secrets or local Python setup are needed. On later visits, run just `npm.cmd run dev:demo` from `frontend`. The normal `dev` command still uses a local API.

After editing, press Ctrl+C in the same terminal. Check that the staged files contain only your intended frontend changes.

```powershell
npm.cmd run build
git add .
git diff --cached --stat
git commit -m "Update FeedIQ frontend"
git push -u origin frontend-redesign
```

On GitHub, choose **Compare & pull request** with base `main`, request review from **Sallu6262** and click **Create pull request**. Leave merging to the owner.

## Four-minute instructor demo

1. **Show the opening choice.** Select **New viewer** and **Sports**, then **Start watching**. Feed opens with the highest-scoring Sports clip. Read the watch ratio, expected capped seconds and long-view probability from the overlay. Use the theme button to show both appearances.
2. **Collect feedback.** Like the clip, advance with Next, then skip the next clip within two seconds. Open **Insights**. Check the observed impressions, likes, visible watch time and short skips. Return to **Feed** and let a short clip finish twice using Play for the second pass. One impression can include a completion and a rewatch.
3. **Explain personalization.** Compare the five smoothed affinities with the category signals and scores in **Up next**. The opening topic bonus falls by one fifth per observed impression. After five, normal ranking takes over. Reload to start a separate session with viewer 0 or 114 and compare historical and live totals. Use the report to compare held-out ranking results with the live opening rule.
4. **Show deployment.** Open readiness and the [release checks](https://github.com/Sallu6262/FEEDIQ/actions/runs/49006335752). Trace GitHub checks, the private Prefect run and Vercel promotion. Show the rollback evidence and the report's retry and email results.

To reproduce a prediction and a fresh session from a clean checkout, run this PowerShell example. It uses the live demo and requires no local data or credentials.

```powershell
$api = 'https://feediq-cs351.vercel.app/api'
$health = Invoke-RestMethod "$api/health"
$prediction = Invoke-RestMethod "$api/predict" -Method Post -ContentType 'application/json' -Body '{"category":17,"duration_ms":8485}'
$session = Invoke-RestMethod "$api/sessions" -Method Post -ContentType 'application/json' -Body '{"interests":[17]}'
if (!$health.ready -or $health.model_version -ne $prediction.model_version -or $session.model_version -ne $prediction.model_version) { throw 'Inconsistent release' }
$prediction
$session.current | Select-Object title, category_name, duration_ms, capped_watch_ratio
```

The Pets example predicts about 5.78 capped watch seconds. The session opens with the highest-scoring Pets clip. Its duration can differ from the prediction example. Keep session IDs private.

## Run the environment checks

From the repository root, use uv with the pinned Python version and dependency lock.

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
```

The environment checks work without the historical dataset. For data modules, place the supplied `KuaiRand-Pure.tar.gz` and `filtered_categories.csv` at the repository root. Git ignores both inputs. The archive contains its own license.

## Reproduce the source audit

```sh
uv run --locked python -m feediq.audit
```

Use `--archive PATH` and `--categories PATH` for inputs stored elsewhere. The command reads the compressed source, checks joins and prints JSON. [The reference audit](reports/source_audit.json) includes file fingerprints, per-table counts, timestamp ranges in milliseconds, category coverage and exact repeated rows within each log.

## Rebuild the eligible interactions

```sh
uv run --locked python -m feediq.clean
```

The command writes `data/derived/eligible_interactions.csv` (about 287 MB) and prints the aggregate audit as JSON. It reads the original archive and replaces the derived CSV after successfully processing all three sources. Use `--output-dir PATH` for another destination. The [engagement audit](reports/engagement_audit.json) records counts, hashes and before/after rates by source and duration. See the [final report](reports/final_report.md) for eligibility, engagement changes and dataset limitations.

See the [module plan](FeedIQ_Implementation_Modules.md) for acceptance criteria and the [project tracker](FeedIQ_Project_Tracker.md) for current evidence and the next step.

## Reproduce the evaluation split

```sh
uv run --locked python -m feediq.splits
```

The command checks the eligible CSV against its M03 fingerprint and prints the [frozen split manifest](reports/evaluation_splits.json). Its two millisecond cutoffs apply to the combined standard logs. To assign a row, construct `feediq.splits.Boundaries` with the manifest's `validation_start_ms` and `test_start_ms`, then call `partition(source_log, time_ms)`. Each source row stays in the original eligible CSV. Downstream feature generation must process events in timestamp order and apply simultaneous feedback as a group.

## Rebuild model inputs

```sh
uv run --locked python -m feediq.replay
```

Run after M03 with both raw inputs at the repository root. The command checks input fingerprints, writes `data/derived/interaction_features.csv` (366 MB on the supplied data) and prints the [feature contract](reports/feature_contract.json). Keep space for a temporary copy when rebuilding. The table contains provenance and targets alongside the compact predictors.

For training, read the desired partition and pass each CSV record through `schema.encode(FeatureRow.from_record(record))`. For serving, pass candidate catalogue metadata, viewer history and the frozen population history to `features`, then use the same `schema.encode`. Load the schema with `FeatureSchema(**contract["schema"])` and the population history with `History.from_record(contract["population_at_training_cutoff"])`. A new viewer starts with `History()`. The encoded column list defines the exact model inputs.

## Train and verify the first model bundle

```sh
uv run --locked python -m feediq.train
```

Run from the repository root after rebuilding M03 and M05. Training uses the latest 50,000 standard training exposures and the first 10,000 standard validation exposures, preserves boundary timestamp groups, and excludes training feedback unavailable at the cutoff. Adjust these development budgets with `--train-limit` and `--validation-limit`.

The command fits both models, saves their trained scalers, reference values, schema, priors, code revision, fingerprints and validation metrics, and launches a new process to check two predictions. The last line gives the immutable directory under `artifacts/models/`. To verify it again, run `uv run --locked python -m feediq.bundle DIRECTORY` with that printed path. M07 can load it once with `load_bundle(directory)` and call `predict(rows)` with M05 feature rows. The loader checks the runtime versions and hashes before reading the trusted local pickle. Versioned model binaries remain local. [Recorded development run](reports/development_baseline.json)

## Serve the development bundle

From the repository root, start the API with the locked environment.

```sh
uv run --locked uvicorn feediq.api:app --no-access-log
```

Startup loads the immutable directory named by the recorded M06 report once per
worker. For a regenerated bundle, set `FEEDIQ_MODEL_DIR` to the trusted local
directory printed by training before starting the server. Restart to switch versions.

```sh
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/model-info
curl -H "Content-Type: application/json" -d '{"category":1,"duration_ms":12500}' http://127.0.0.1:8000/predict
curl -F "file=@candidates.csv" http://127.0.0.1:8000/predict-batch
```

Use a positive integer category ID or JSON `null` for unknown. A known duration
is a finite positive number in milliseconds. Omit it or use `null` when missing.
CSV accepts the same columns, with blank cells for missing values. For example,
save the following as `candidates.csv`.

```csv
category,duration_ms
1,12500
1,
```

Both endpoints score a new viewer using the bundle's frozen population history.
Each result includes long-view probability, capped watch ratio and expected capped
watch seconds. Missing duration yields null seconds. The batch returns predictions
in input order, with one model version for the whole response. Malformed candidates
or columns return HTTP 422. The API returns 413 above 1,000 rows or 1 MiB per POST
(including multipart framing), and 503 when the bundle is unavailable. Request
logs include the endpoint, status, elapsed milliseconds and loaded model version.

## Run the serving container

Build from the repository root. The build context includes the serving code,
locked dependencies and the compact baseline report. Mount the trusted model
directory read-only at runtime. For example, on a Docker host with a POSIX shell:

```sh
docker build -t feediq-api .
version=2cd60d63be2039d90233ef85598a5161d3497fe0fa6575f4881e961179827bca
docker run --rm -p 127.0.0.1:8000:8000 \
  --mount "type=bind,src=$PWD/artifacts/models/$version,dst=/models/$version,readonly" \
  -e "FEEDIQ_MODEL_DIR=/models/$version" feediq-api
```

The container runs as UID 65532. Grant it read access to the mounted manifest and
model and traversal access to the mounted directory. Use the health and prediction
commands above against port 8000.

**FeedIQ checks** runs on pull requests and pushes to main. It checks Python syntax, runs the unit, API and fixture validation suite, builds on hosted Ubuntu, mounts
a temporary trained test bundle and compares an HTTP prediction to its offline
reference. The job summary records image bytes and elapsed time from container
launch to the first successful readiness probe. After the smoke test succeeds,
the main-branch workflow pushes the image to `ghcr.io/sallu6262/feediq:sha-<full-commit>`.

To verify the publication gate, manually dispatch **FeedIQ checks** on main with
`rehearse_failure` enabled. The runner creates one intentionally failing test in
its temporary checkout. The build, HTTP smoke test and publication steps must skip.

## Run the container stack

Build the frontend and prepare the demo catalogue, ranking files and a gated
candidate as described below. On a Docker host with Compose v2, set
`FEEDIQ_PG_PASSWORD` privately to a fresh password for the isolated Compose
database. Set `FEEDIQ_MODEL_ID` to the selected candidate directory name.

```sh
npm ci --prefix frontend
npm run build --prefix frontend
docker compose build api
docker compose up -d --wait database
docker compose run --rm --no-deps api python -m feediq.store --segments /ranking/segments.joblib --catalogue /catalogue.json
docker compose up -d --wait api web
```

Open [the container demo](http://127.0.0.1:5180). Nginx serves the compiled
site and forwards API calls to FastAPI. Use `docker compose down` to stop
the stack and keep its PostgreSQL volume. For a separate training run, give
the container user write access to `artifacts/candidates`, then run
`docker compose run --build --rm train`. Prefect runs its temporary server
and the training flow together inside that container. Select the resulting
bundle ID and recreate the API to promote a verified candidate.

The hosted [Compose check](scripts/check-compose.sh) generates isolated fixture
inputs, runs Prefect training, seeds the database and checks a real session
update through the web proxy. Fixture scores only exercise the release gates.

## Reproduce the development experiments

Run `uv run --locked python -m feediq.MODULE` from the repository root, replacing
`MODULE` in turn with `classification`, `regression`, `segments`, `ranking`,
`hybrid` and `gates`. These commands use the local M03/M05 inputs. The JSON
reports contain aggregate results; fitted objects and viewer histories stay
under the ignored `artifacts/` directory.

## Reproduce the final evaluation

After the experiments, run `uv run --locked python -m feediq.sessions` to write the ranking configuration. Run ordinary supervised retraining below and use its trusted candidate ID. From the repository root, replace BUNDLE_ID and run

```sh
uv run --locked python -m feediq.evaluate artifacts/candidates/BUNDLE_ID --output artifacts/evaluation.json
```

The evaluator checks the replay hash and partition counts, then scores the full standard test and forward random subsets with the frozen models. Compare the aggregate metrics with [the release results](reports/final_evaluation.json). A fresh training run may yield a different bundle ID. Never load a pickle or joblib file from an untrusted source.

## Rehearse supervised retraining

```sh
uv run --locked --group orchestration python -m feediq.workflow --fault transient
uv run --locked --group orchestration python -m feediq.workflow --fault permanent
```

The first command retries a failed read and fits a candidate on the M06 sample.
The second command exits with an error before saving. Omit `--fault` for an
ordinary run. Prefect starts a temporary local server by default. Point
`PREFECT_HOME` at a private local directory for its run database.

For real email delivery, configure the sender's STARTTLS host (port 587),
login address, SMTP app password and recipient in a private `.env.alerts` file
using `FEEDIQ_SMTP_HOST`, `FEEDIQ_SMTP_USER`, `FEEDIQ_SMTP_PASSWORD` and
`FEEDIQ_ALERT_TO`. Use `uv run --locked --group orchestration python -m feediq.workflow --notify`.
Add `--fault permanent` to test failure email. Keep the sender credential local.

## Persistent demo data

Use a dedicated PostgreSQL database and set the backend-only `FEEDIQ_DATABASE_URL`.
Run `uv run --locked python -m feediq.store --segments artifacts/experiments/segments.joblib --catalogue catalogue.json`
to apply the schema and seed a profile per fitted segment. The catalogue is a JSON
array with distinct demo IDs, numeric category, positive duration in milliseconds
and optional media URL. Keep private deployment values outside Git. The schema
lives in the private `feediq` namespace. Use `FEEDIQ_TEST_DATABASE_URL` only
for a disposable database when running integration tests.

## Run the live session API

After the experiments and database seeding, run `uv run --locked python -m feediq.sessions`
to prepare the trusted ranking configuration under `artifacts/experiments`.
Set `FEEDIQ_RANKING_DIR` to that directory, `FEEDIQ_MODEL_DIR` to the gated
candidate directory, and `FEEDIQ_DATABASE_URL` to the private database. Start
Uvicorn as above. Inside Docker mount the model and ranker directories read-only.

In the interactive API docs at `/docs`, create a session with `POST /sessions`
and a JSON object containing `interests` (an array of category IDs) and an optional
seeded `profile_id`. Keep the returned UUID private. The response contains
the current impression, revision, next items, prediction components, historical
counts and session totals. Read the same snapshot at `/sessions/{id}/feed` or
`/sessions/{id}/dashboard`. Patch interests using the last returned revision.

Post cumulative playback to `/sessions/{id}/events` using a new `event_id` UUID,
the returned `impression`, `sequence` equal to revision plus one, active visible
`watch_ms`, completed additional `rewatches`, the current `liked` state, and
`advance` when intentionally moving on. Repeat the same event ID for retries.
A stale sequence or impression returns HTTP 409. Each response includes the
refreshed queue and dashboard.

## Preview Feed and Insights

On the prepared Windows project laptop, run this from the repository root after
a reboot or to check the running demo:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start-local.ps1
```

The launcher reuses the local demo database and starts any missing services on
loopback. It checks that the selected trained bundle is ready through the
frontend proxy and that the session API can reach PostgreSQL.

For the demo configured on the project laptop, open [FeedIQ locally](http://127.0.0.1:5174),
select **Start watching**. Like a clip and open **Insights** to see the
observed count update. The frontend forwards API calls to FastAPI on port 8001,
which loads the model, serves the clips and saves session activity in local PostgreSQL.
The link works on this computer while those services are running. To use these
ports when restarting Vite, set `FEEDIQ_API_ORIGIN=http://127.0.0.1:8001`
and run `npm run dev --prefix frontend -- --host 127.0.0.1 --port 5174 --strictPort`.

With the configured session API listening on 127.0.0.1:8000, run these commands
from the repository root and open the local URL printed by Vite.

```sh
npm ci --prefix frontend
npm run dev --prefix frontend
```

Choose a historical profile or a new viewer. The five demo topics are Animation, Comedy, Music, Pets and Sports. A new viewer can also choose **No preference**. Historical viewers use their existing profiles. The API accepts multiple interests and picks the highest score across matching clips. With no match, the global top clip opens the session.

Use **Feed** to pause, resume, mute, like or advance. Swipe up or scroll down over the player to advance. **Insights** pauses playback and saves newly watched time. Returning to Feed keeps the impression and its like state. The **Session JSON** link shows the current revision and queue. Keep that link private. Run `npm run build --prefix frontend` to create `frontend/dist`.

## Instructor demo rollout

Vercel Hobby serves the compiled site and FastAPI in Seoul. PostgreSQL and the
15 public demo clips live in the dedicated Supabase project. The deployment
uses a private build directory with a verified model and ranker. Only the
compiled site is placed in the public directory. The independent Docker
image is published to GHCR after the Compose check.

### Dispatch training to the project laptop

Use a clean checkout of the intended main-branch commit on the machine with the
private M03/M05 inputs and the 15 clips. From the repository root, run
`uv run --locked --group orchestration python -m feediq.training_worker`.
In GitHub Actions, dispatch **Request FeedIQ training** on **main** as the
repository owner (or use `gh workflow run training.yml --ref main`).
GitHub runs the checks and publishes the commit-tagged serving image. The
laptop polls using its authenticated GitHub CLI, accepts a successful request
for its exact checkout, then runs the existing Prefect training and validation
recipe and packages the private gated candidate. Each invocation handles one
request and exits. An exclusive per-run directory prevents duplicate training.
See `artifacts/training-requests/<run-id>/completed.json` for the Prefect run,
candidate, gates and archive hash. After an interrupted or failed request, fix
the cause and dispatch a new run. The live demo keeps its selected model until
a release is promoted. The GitHub job result covers the hosted checks; the
local receipt records the training outcome.

### Promote a gated release

On an authenticated release machine with Node dependencies installed, add
`--deploy TEAM/PROJECT` to the worker command to enable Vercel promotion.
The worker builds the site, verifies the archive, selects only the required
server files and stages a production build without assigning the public domain.
It compares JSON predictions with the offline candidate for a known and a
missing duration and opens a database-backed session before promotion.
The run directory contains the deployment URL and elapsed seconds in
`deployment.json`. To restore a previous checked deployment from a linked
directory, use `vercel promote PREVIOUS_DEPLOYMENT_URL --yes`. Check public
readiness, the model version and a session after switching.
The runtime checks the exact ML dependency versions and Python major/minor.
Python patch differences require the recorded reload predictions to match.

### Redeploy the interface with an existing release

Build the frontend, then use `python -m feediq.stage RECEIPT FRESH_SITE_DIRECTORY` from the project root with the private completed training receipt and its matching archive. Keep the new site under ignored `artifacts/`. Staging validates the archive, model, ranker and gates before copying the current serving code and compiled assets. Record the current deployment for rollback.

From the staged site, link the existing Vercel project and run `vercel deploy --prod --skip-domain --yes`. From the repository root, run `python -m feediq.promote SITE_DIRECTORY DEPLOYMENT_URL` to check readiness, prediction parity and a session. Verify the assets and topic choices on that deployment. Repeat the check with `--promote` and verify the public URL signed out. This path reuses the verified bundle without another Prefect run.

### Deploy the private release

To stage the private runtime files locally, pass the trusted candidate directory
from a successful training run to `uv run --locked python -m feediq.release <candidate-directory>`.
The command checks the recorded gates against the frozen limits, verifies the
bundle's reload predictions, checks the ranker fingerprint and packages the 15
named clips. The SHA-256 filename under `artifacts/releases/` identifies the
exact archive. Keep it private. For rollout or rollback, verify its SHA-256,
extract to a versioned directory on private storage and configure
`FEEDIQ_MODEL_DIR` to its `models/<bundle-id>`, `FEEDIQ_RANKING_DIR` to its
`ranking` and `FEEDIQ_MEDIA_DIR` to its `media`. Record this hash together with
the Git commit and image digest for each deployment.

1. Confirm the Vercel Hobby account and Supabase Free project. Authenticate
   locally with `vercel login` and `npx supabase login`. Keep all tokens and
   database URLs in private provider settings or ignored local files.
2. Upload only the 15 catalogue MP4s to the dedicated public-read
   `feediq-videos` bucket. Keep the raw dataset, ranking files and model
   private. From PowerShell, generate the hosted catalogue with
   `python -m feediq.media --supabase-ref <project-ref> | Set-Content -Encoding ascii artifacts/hosted-catalogue.json`.
   Check every URL for byte-range playback before switching the database.
3. Use the Supabase session pooler with TLS and a migration login for
   `python -m feediq.store --segments artifacts/experiments/segments.joblib --catalogue artifacts/hosted-catalogue.json`.
   Create a dedicated `feediq_runtime` database login, then apply
   [runtime grants](migrations/002_runtime_grants.sql) as schema owner. Use
   only that restricted login for the running API. [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)
4. Deploy the selected Python service with its verified private model and
   ranking configuration. Route the Vercel frontend's `/api/*` requests to it.
   Verify the active version, a prediction with missing duration, a new
   session, video playback and its Insights update from a signed-out browser.
   Rehearse rollback with the previous code and matching artifacts.

### Register the supplied demo videos

Keep the 15 named MP4s under the repository's ignored `media/` directory. Use a
dedicated demo database so test fixture items do not enter the live queue. From
PowerShell, with the environment variables described above configured, run:

```powershell
uv run --locked python -m feediq.media | Set-Content -Encoding ascii artifacts/demo-catalogue.json
uv run --locked python -m feediq.store --segments artifacts/experiments/segments.joblib --catalogue artifacts/demo-catalogue.json
```

The demo metadata maps each filename to its measured duration and one fitted
category. Titles follow the student's list. Feed serves a clip through
the API proxy at `/api/media/<name>.mp4`. In a container, mount the approved
MP4 directory read-only at `/app/media`. To point the local Vite proxy to a
different backend port, set `FEEDIQ_API_ORIGIN` before starting Vite.
