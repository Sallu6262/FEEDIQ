# FeedIQ project tracker

**Last updated · 12 December 2026, hosted Compose verification passed and Supabase catalogue prepared**

**Next implementation · M19. Sign in to Vercel and Supabase, verify the free plans, and confirm where Python inference runs. Automate promotion and exercise rollout and rollback before M20 evaluation.**

**Progress · Core 17/20 verified locally. Optional frontend 4/4 verified. Build target is one day. Course deadline is 15 December 2026. Student submits when ready.**

## Resume here

1. Read this file and the relevant row of [the module plan](FeedIQ_Implementation_Modules.md). Consult the [discussion blueprint](FeedIQ_Codex_Implementation_Blueprint.md) for dataset and product context. The course statement is at `E:\downloads\CS351_Project_Statement_ML_Engineering.pdf` on the original machine.
2. Check the working tree and evidence for the current module, including uncommitted work. If this tracker and the files disagree, reconcile them and record what you verified.
3. Pick the earliest ready core module. Finish its acceptance check and update this file in the same change. If interrupted, record the exact last command, result, changed paths, remaining check and next action so someone can resume mid-module.
4. Discuss proposed algorithm additions, substitutions or removals with the student before changing the confirmed list in the module plan. Tune ordinary experimental parameters against validation data. Update the plan and tracker when scope or dependencies change.
5. After completing and testing a module, commit and push it to the student's public repository, [Sallu6262/FEEDIQ](https://github.com/Sallu6262/FEEDIQ). Check the resulting Actions run. Keep raw inputs, media and secrets out of Git.

## Starting evidence

| Item | Verified in this workspace |
|---|---|
| Assignment | Read all three pages. The student corrected the course deadline to 15 December 2026. Required work includes GitHub Actions continuous delivery, Prefect retries and notifications, automated ML checks, containerized services, experiments and a report. |
| Data archive | `KuaiRand-Pure.tar.gz` opens and contains a license, loader, three interaction logs and three feature tables. All three log headers contain 19 fields, including timestamp, long_view, play time, duration, like, tab and random-exposure flag. |
| Category join | Read both ID columns. The basic video table and `filtered_categories.csv` each have 7,583 rows and 7,583 unique IDs. All 7,583 match. Full EDA, duplicate policy, split boundaries and model results await implementation. |
| Repository and tools | The folder initially contained the blueprint, archive and category CSV. Git reported no repository. The shell resolves Python 3.15.0. Docker CLI was absent from PATH and the standard Docker Desktop CLI location. M01 must verify a compatible interpreter and available container runner. |
| Media and helper script | No MP4s or `filter_categories.py` appeared in the workspace inventory. The supplied category CSV is sufficient for the initial audit. Media is needed for playback tests in M21/M23. |

## Module ledger

All rows start as **Queued**. Use **Active**, **Blocked** or **Verified** per ID as work progresses. Replace the dash with the command/run, result and artifact or commit where evidence lives. The date in the heading and the next action above should always describe the latest handoff.

| ID | Module | State | Evidence / remaining check |
|---|---|---|---|
| M01 | Environment and Git | Verified | Fresh Python 3.12.14 environment, locked dependencies and two passing smoke tests. Git ignore checks passed. The [hosted Python and Docker run](https://github.com/Sallu6262/FEEDIQ/actions/runs/48872121440) passed on Ubuntu 24.04 for commit `970b9ea`. |
| M02 | Source and join audit | Verified | [Full source audit](reports/source_audit.json). Repeated full runs matched. Five local tests passed, including missing-column, broken-join and duplicate fixtures. |
| M03 | Eligibility and labels | Verified | Six tests passed locally. Verified input hashes, derived fingerprint, watch ratios and row reconciliation across all 2,153,679 retained rows. [Engagement audit](reports/engagement_audit.json) and [working final report](reports/final_report.md). |
| M04 | Evaluation splits | Verified | [Frozen manifest](reports/evaluation_splits.json). Eight local tests passed. Independently reconciled every source count against M03 and both cutoffs against their rank in standard traffic. |
| M05 | Historical and serving features | Verified | [Shared feature contract](reports/feature_contract.json). All M04 row counts reconciled. Twelve local tests passed including parity, missing metadata, tied timestamps and delayed feedback. |
| M06 | Reproducible baseline bundle | Verified | [Real development run](reports/development_baseline.json). Fourteen local tests passed. Two fresh-process prediction checks and an independent recomputation of all validation metrics passed. |
| M07 | FastAPI prediction and CSV | Verified | All 18 local tests passed, including parity with the recorded M06 bundle to 12 decimal places, missing duration, startup load count, validation, upload limits and HTTP 503. |
| M08 | Container and deployment preflight | Active | [Hosted preflight](https://github.com/Sallu6262/FEEDIQ/actions/runs/48957214439) passed. Image and registry verified. Destination rollout and remote health check deferred by student. |
| M09 | Initial GitHub CI | Verified | [Passing run](https://github.com/Sallu6262/FEEDIQ/actions/runs/48964214006) and [failure rehearsal](https://github.com/Sallu6262/FEEDIQ/actions/runs/48964306819) on the same SHA. |
| M10 | Long-view classification | Verified | [Classifier experiment](reports/classification.json). Logistic regression won on validation average precision (0.52485). |
| M11 | Watch-ratio regression | Verified | [Regressor experiment](reports/regression.json). Forest achieved validation MAE 0.27080, RMSE 0.3348 and R-squared 0.2137. |
| M12 | Audience clustering | Verified | [Cutoff-safe audience summaries](reports/segments.json). Compared k=2 through 5, selected k=2 by silhouette. Seed stability ARI 1.0. |
| M13 | Content and neighbour ranking | Verified | [Ranking metrics](reports/ranking.json). Content led the four baselines on long-view NDCG@3 (0.46977). |
| M14 | Hybrid comparison and ranking policy | Verified | [Hybrid comparison](reports/hybrid.json). Cluster-neighbour hybrid won graded NDCG@3 (0.70438). Queue reset and new-item tests passed. |
| M15 | Automated ML release gates | Verified | [Candidate outcome](reports/release_candidate.json) and [frozen limits](reports/gate_limits.json). Schema, shift, degraded predictions and warning fixtures exercised. |
| M16 | Prefect training, retries and alerts | Verified | Permanent failure and recovered success emails verified in the recipient inbox on 12 Dec. See rehearsal evidence below. |
| M17 | Persistent profiles and events | Verified | PostgreSQL 18 integration passed concurrent duplicate delivery, stale sequence rejection, isolation and like toggles. Two committed event rows matched across a database restart. |
| M18 | Live feed and dashboard API | Verified | Real M16 candidate, training-cutoff viewer and new viewer checked against PostgreSQL. Dashboard counts, affinities, score composition, stale edits, duplicate events and next-item transition passed. |
| M19 | Training trigger and deployed release | Active | [Actions training request](https://github.com/Sallu6262/FEEDIQ/actions/runs/48988001228) triggered a gated local Prefect run. New candidate served an HTTP prediction. Local rollback passed. [Docker Compose stack passed](https://github.com/Sallu6262/FEEDIQ/actions/runs/49003760328). Automated promotion, target rollout and rollback remain pending. |
| M20 | Final evaluation and submission | Queued | — |
| M21 | Frontend session and playable catalogue | Verified | All 15 supplied MP4s played in Chromium through the local API. Three per category, measured durations reconciled to within 1 ms, expected seconds matched the session predictions. |
| M22 | Dashboard mode | Verified | Chromium showed 1/1 completion and one like after an actual API event; switching to viewer 0 showed zero live impressions and six historical. No viewport overflow at 390 px. |
| M23 | Casual video feed | Verified | Chromium autoplay, pause/resume, likes, wheel advance, skip and visibility checks passed on the local catalogue. |
| M24 | Hybrid mode | Verified | Desktop and compact layouts preserved the active impression across mode changes. Chromium verified delayed responses, replay counts, short skips and displayed queue scores against the session API. |

## Decisions and discussion points

| When | Topic | Current direction and decision owner |
|---|---|---|
| 12 Dec, requested | Priority | Student prioritizes technical delivery. Dashboard, casual and hybrid UI are later work if time allows. The core API still needs to demonstrate real session updates. |
| 12 Dec, confirmed | ML scope | Instructor permits a relevant subset. Student approved the blueprint's classification, regression, K-Means clustering and recommendation algorithms. The module plan names every candidate. Discuss any change first. |
| 12 Dec, confirmed | Repository | Use Sallu6262/FEEDIQ and push each completed module. The repository was empty, the default branch is main, and the current account has push access. |
| Before M08 | Execution and deployment | Use GitHub-hosted Ubuntu 24.04 for image builds. Windows and the Ubuntu WSL distribution lack a Docker CLI. Public deployment requirements and hosting remain open. Verify cost and access with the student before committing to a host. |
| 12 Dec, confirmed | Schedule | Complete the technical build within one day. The student corrected the course deadline to 15 Dec and will submit when ready. The active plan supersedes the earlier discussion schedule. |
| 12 Dec, latest decision | Demo hosting | Start the free deployment. Use Vercel for the frontend and Supabase project `feediq` for database and media. Confirm the Python inference location because Supabase Edge Functions use Deno. Keep the local demo available. |
| 12 Dec, confirmed | Exact duplicates | Apply full-row equality within each individual file. Preserve distinct repeats and original data. Record sensitivity and the missing-impression-ID limitation in the report. |
| M04–M05 | Data decisions | Establish chronological cutoffs and candidate-duration availability. Keep unknown categories identifiable. |
| Before M16 | Alerts | Student selects an available Discord/email/Slack destination for actual success/failure tests. Record configuration names and delivery evidence. Keep secret values outside this file. |
| Before M17 | Persistence and telemetry | Blueprint favors Supabase/PostgreSQL. Confirm storage destination and definitions for active playback, skip, completion, rewatches and likes before creating the schema. |
| Before M21 | Demo clips | Confirm available original/licensed clips and categories. Keep demo video IDs distinct from historical IDs. No asset upload is needed for the ML experiments. |

## Latest handoff

**12 Dec · M01.** Initialized main and connected origin. Pinned CPython 3.12.14, resolved scikit-learn 1.10.0 with uv 0.12.15 and committed the dependency lock as part of the module. Local command `uv run --cache-dir .uv-cache --locked python -m unittest discover -s tests -v` passed two environment checks. The GitHub workflow repeats them and reports the Docker client and server versions. Training starts in M06.

**Resource check.** Windows reported 31.7 GiB physical RAM, 8.6 GiB available RAM and 2.9 GiB free on the workspace drive before dependency installation. For M02, read the archive incrementally and retain compact audit results. Inputs are the archive and category CSV listed above. Recheck free space before writing feature matrices.

**12 Dec · M02.** Ran `uv run --locked python -m feediq.audit` on the six original archive tables and supplied filtered taxonomy extract. Recorded both SHA-256 fingerprints. All 2,622,668 exposures join to viewer and video metadata. All 7,583 video IDs have a category row, with 12 unknown first-level IDs. The full audit used a measured 268.2 MiB peak working set on Windows in a 19.5-second run. CI can exercise the same audit entry point on generated test fixtures. Raw inputs remain local.

**12 Dec · M03.** Ran `uv run --locked python -m feediq.clean`; local output is `data/derived/eligible_interactions.csv`. Of 21,997 excess exact rows, one was eligible. Comparing the supplied long-view label with its published rule uncovered 4,147 disagreements. Preserve the source labels. Reproduce the aggregate and interpretation using the M03 links above. For M04, use actual timestamps because the standard files overlap at their boundary. Derive validation/test boundaries from standard traffic only and keep equal-time groups together.

**12 Dec · M04.** Ran `uv run --locked python -m feediq.splits` and froze the two standard cutoffs with the M03 input hash. Standard train/validation/test have 870,423/51,202/102,403 rows. Reserve all random exposures. Final forward random evaluation has 757,196 rows. See the [evaluation design](reports/final_report.md#evaluation-design) for dates, prevalence and cold slices. For M05, use these frozen cutoffs, fit preprocessing on standard training only, and give every equal-time interaction the same prior history for its viewer. Validate offline/serving parity on dated fixtures before fitting the first M06 bundle.

**12 Dec · M05.** Ran `uv run --locked python -m feediq.replay`. The local `data/derived/interaction_features.csv` contains chronological compact rows. Use the [README training and serving instructions](README.md#rebuild-model-inputs) to obtain the same 47 numeric predictors in either path. Only the training partition contributes population priors. Feedback availability uses exposure time plus played milliseconds. Treat the initial smoothing weight of five as provisional. M06 should use the train and validation partitions, record sample boundaries, bundle the shared schema and priors, and keep final test and random outcomes reserved.

**12 Dec · M06.** Trained Logistic Regression and Linear Regression on 49,996 recent training records. Measured results on 10,000 standard validation events. The development bundle is at `artifacts/models/2cd60d63be2039d90233ef85598a5161d3497fe0fa6575f4881e961179827bca` on the original machine. A fresh checkout can regenerate a bundle with the [training instructions](README.md#train-and-verify-the-first-model-bundle). For M07, use `feediq.bundle.load_bundle` and its shared schema and priors. Assert JSON and CSV predictions agree with the offline bundle, including capped seconds for known duration and a null seconds estimate for missing duration.

**12 Dec · M07.** Ran `uv run --cache-dir .uv-cache --locked python -m unittest discover -s tests -v` on the original machine. All 18 passed. The FastAPI JSON and multipart routes matched offline M06 inference for a known duration, an unseen category with omitted duration and an unknown category. Both missing-duration predictions returned null seconds. CI builds a small fixture bundle for the same parity checks. See the [API commands and input examples](README.md#serve-the-development-bundle). Next, implement M08's Dockerfile and clean-start smoke test on GitHub-hosted Ubuntu 24.04. Measure image size and cold start, then confirm deployment destination, access and cost with the student before provisioning.

**12 Dec · M08.** All 18 local tests passed. The [hosted Ubuntu container preflight](https://github.com/Sallu6262/FEEDIQ/actions/runs/48957214439) built commit `f3b15c2`, mounted a fixture bundle read-only and checked an HTTP prediction against the offline reference. The image measured 332,892,561 bytes and reached HTTP readiness in 3,211 ms with the image already present. GHCR published `ghcr.io/sallu6262/feediq@sha256:a18e689480f16bbdee6220471917b22be4d42e80f4f239acccf92d77a6a777a0`. Student deferred host selection and provisioning. The course statement requires an automated deployment pipeline and leaves the provider and public URL unspecified. M09 can proceed using the verified container and registry. Before M19, agree on the destination, access and spending limit, then deploy a trusted bundle and check its health and prediction endpoints there.

**12 Dec · Deployment direction.** Student prefers the previous Fly.io account for the backend, Supabase for the database and Netlify for the public instructor-facing frontend. Aim for near-zero cost and discuss any proposed spend before provisioning. Student will supply clips and grant access when needed. Continue offline modules first.

**12 Dec · M09.** Positive run published the verified image. In the requested rehearsal the tests failed and GitHub skipped build, container smoke test and publication. Pull requests run with read-only permissions.

**12 Dec · M10.** Reproduce with `uv run --locked python -m feediq.classification`. Trained on the same 49,996 eligible rows as M06, scored 10,000 validation exposures and retained the winner in ignored artifacts/experiments. Compared calibration, fit times and F1 at validation-selected thresholds. All 19 tests passed.

**12 Dec · M11.** Reproduce with `uv run --locked python -m feediq.regression`. Same rows and splits as M10. Scores use served predictions clipped to [0,1]. Report includes raw and served ranges and duration/category slices. Twenty local tests passed.

**12 Dec · M12.** Run `uv run --locked python -m feediq.segments` before ranking. The ignored segments.joblib contains training-cutoff viewer histories, scaler, K-Means and assignments. Five completed standard exposures are required. Sparse and unseen users return no segment; the unit suite passed.

**12 Dec · M13.** Run `uv run --locked python -m feediq.ranking` after M12. All 3,213 eligible viewers had five or more distinct observed validation videos. Of these, 2,762 had a relevant long view. Unit checks cover unseen categories, onboarding and ranking denominators.

**12 Dec · M14.** Run `uv run --locked python -m feediq.hybrid` after M10-M13. Score new items by metadata. Current playback is excluded from the upcoming queue. Repeat eligibility resets only on exhaustion; at most one exploration substitution among upcoming items is allowed.

**12 Dec · M15.** Run `uv run --locked python -m feediq.gates` after M10-M11. A passing immutable candidate is saved in artifacts/candidates, with schema, priors, gate verdict and reload checks. CI validates the recorded candidate metrics and runs corruption tests before image publication. All 25 local tests passed.

**12 Dec · M16 and M17 decisions.** Email alerts use private SMTP settings. Supabase/PostgreSQL is the chosen store. KuaiRand logs have no swipe or end-event column. Use its short-play condition (play below the lesser of 3 s and duration) for historical short plays, and count a live skip only on an intentional advance in that window. Completion uses active visible watch time reaching duration once per impression. Each additional complete playback counts as a rewatch. Likes are toggles. Store raw duration and watch time for recalculation. [KuaiRand field definitions](https://kuairand.com/)

**M16 rehearsal evidence.** Prefect flow `camouflaged-flounder` recovered on ingestion attempt two, passed the gates (AP 0.52485, MAE 0.27080) and verified candidate `86a9ebd197edb68af6c18f5969d6412aeffda2248cc581330d2ce9b575d07fae`. Flow `sincere-tamarin` failed on the injected permanent input error before training or saving. Run the two notification checks after the student supplies SMTP settings. Continue independently with M17.

**12 Dec · M17.** Seeded one real cutoff-safe profile per M12 segment in an isolated local PostgreSQL instance. Ran `python -m unittest discover -s tests -p test_store.py -v` with FEEDIQ_TEST_DATABASE_URL. CI provides PostgreSQL for these tests. Core count excludes M08 and M16.

**12 Dec · M18.** Actual DB/API replay used 15 sampled training-video metadata records and a historical viewer with six prior events. Fourteen local in-process HTTP timings measured 94.96 ms median and 199.67 ms p95. Peak integration-process working set was 409.10 MiB, including fixture setup and test client. The replay used the independently retrained M16 candidate 86a9ebd1. CI exercises the same paths using a generated bundle. Remaining external checks are the real email inbox, target deployment and playable clips.

**12 Dec · M21/M22.** The React dashboard uses real API snapshots. Built the production site and checked new/historical switching in Chromium. Preview with the [dashboard instructions](README.md#preview-the-dashboard). The session API [passed hosted CI](https://github.com/Sallu6262/FEEDIQ/actions/runs/48966443190). Of 870,419 standard feedback records available at the training cutoff, 276,443 meet KuaiRand's short-play rule, 155,151 reach duration and 155,130 exceed it. Historical observations do not identify intentional swipes or exact replay counts. Next external steps: configure the SMTP sender, supply licensed clips and agree on the Fly budget and account before M19. The [rollout guide](README.md#instructor-demo-rollout) lists the account-side steps.

**M20 report preparation.** Verified successful [dashboard CI for 566e26e](https://github.com/Sallu6262/FEEDIQ/actions/runs/48967412322). Added architecture, methodology and Prefect diagrams to the working report with CI, database restart and browser evidence. Final evaluation remains reserved until the release recipe is frozen. Next external check is M16 success and failure email delivery after private SMTP setup and authorization.

**12 Dec · M16 inbox evidence.** Prefect run `emerald-muskrat` took the permanent-input failure path. Run `cordial-penguin` recovered on ingestion attempt two, passed the gates (AP 0.52485, MAE 0.27080), and verified candidate `2942bebe28a28d4e183804a63e3566afc74e11e098526a91fa5a81b2044c8f6b`. SMTP accepted both alerts. A read-only inbox check matched the failure and candidate-specific success messages at 18:53:00 and 18:54:10 PKT. The workflow now loads private SMTP settings directly to support a space-grouped app password.

**12 Dec · M21.** Used the student's named clip groups and the frozen first-level taxonomy: Animation 20, Sports 7, Pets 17, Music 2 and Comedy 9. The demo catalogue uses separate IDs and durations from 8,485 to 45,333 ms. In Chromium, an onboarded Pets session played Funny animals, and an independent new session verified all 15 clips and prediction units. The media stays local. Backend 8001 and dashboard 5174 use a dedicated PostgreSQL demo database.

**12 Dec · M23.** Verified the rotated SMTP credential using TLS authentication only. Chromium on the real demo database recorded 3,003 ms of active playback for a like and the same count for the later unlike after a pause. A separate immediate advance recorded exactly one skip. Wheel advance changed the impression with one player mounted. A simulated hidden-tab event in Chromium paused playback and media time stayed fixed during the hidden interval. The automation browser kept both tabs visible on tab switching.

**12 Dec · M24.** [M23 CI passed](https://github.com/Sallu6262/FEEDIQ/actions/runs/48983769179). At 1280 px and 390 px the same player and impression survived mode switches, including a 1.3-second delayed event response. The compact Analytics panel paused hidden playback. A complete 8,485 ms clip and a full second pass produced 16,970 ms and one rewatch. A subsequent short advance produced one skip. At revision 4 the first upcoming score was 0.603 in both the dashboard and API. The production build passed. Local unittest discovered 28 tests with two database-dependent skips. M19 is the next core release step. See the [instructor deployment guide](README.md#instructor-demo-rollout).

**12 Dec · M19 staging.** [M24 CI passed](https://github.com/Sallu6262/FEEDIQ/actions/runs/48984329109). Running `python -m feediq.release` twice on the M16 candidate `2942bebe…` produced the same 36,526,080-byte private archive, SHA-256 `383a35fd7f6d00f003dbdc60184e7c4680e44d28ba8b347bf5e230f62093438a`. Extracted into a fresh temporary directory and verified bundle reload predictions, readiness with the expected version, missing-duration prediction, ranker startup and HTTP 206 range reads on all 15 supplied clips. Remote deployment and rollback await account access.

**12 Dec · Local demo and rollback.** A new Chromium session on port 5174 played Funny animals and recorded one like at revision 1 via the local API on port 8001. On a separate loopback port, the prior release `86a9ebd1` served a prediction and HTTP 206 media. A deliberately missing media directory on candidate `2942bebe` produced HTTP 404 despite healthy predictions. Restarting with the original release restored the same prediction and HTTP 206 media. Process start through smoke checks took 5.86 s, 5.84 s and 6.95 s respectively. These measurements cover local Uvicorn processes. The [staging CI](https://github.com/Sallu6262/FEEDIQ/actions/runs/48984711307) also passed.

**12 Dec · M19 local acceptance.** Ran all 28 tests with the real M06 baseline and the isolated `feediq_checks` database, zero skips. The Windows launcher started a fresh API and frontend on alternate ports, then verified the normal demo on 5174. Live JSON and CSV agreed with the offline demo bundle to 1e-12 for category 17 with 8,485 ms and with missing duration. Chromium played Funny animals, recorded a like, and advanced to Funny situation at revision 2. The local demo uses gated bundle `86a9ebd1` on loopback.

The [manual Actions request](https://github.com/Sallu6262/FEEDIQ/actions/runs/48988001228) at `3dcd6bc` passed checks and published image digest `sha256:19a39b82f47a3d22b8f4da1bc966bf6df4ce43a431461fa7d4aca0cac2b9196b`. Local Prefect run `brilliant-jackal` (`c13ec2bd-9897-4130-84dc-5c75512a75af`) consumed the approved development sample, passed validation AP 0.52485 and MAE 0.27080, and reproduced candidate `2942bebe` and archive `383a35fd`. Verified the receipt and archive hash and started a separate HTTP service from that candidate. It predicted 5.7774 capped watch seconds for the 8.485-second Pets clip. [Push CI](https://github.com/Sallu6262/FEEDIQ/actions/runs/48987985694) also passed.

**12 Dec ? M19 containers and hosting preparation.** All 28 local tests passed. The first Compose check rejected a test event missing its required rewatch count and skipped publication. After correcting the request, commit `de0886a` passed the hosted stack check in 1m56s including the surrounding CI job. Docker is unavailable on the laptop. The generated remote catalogue preserved each clip's duration, category and filename. A transaction on the isolated local test database verified the dedicated runtime grants for session creation, event recording, dashboard totals and denial of catalogue updates. Vercel CLI authentication expired and Supabase CLI needs sign-in. Remote data transfer, public release, verification and rollback await account access. Keep M20 held-out data reserved until the release recipe is frozen.
