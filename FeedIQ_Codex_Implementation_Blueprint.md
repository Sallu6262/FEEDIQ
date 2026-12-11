# FeedIQ

**Short-video recommendation & audience intelligence**

Codex implementation brief \| Working specification \| 12 December 2026

## Purpose and project context

Build a real, end-to-end machine learning system for short-video personalization in the Entertainment & Media domain. FeedIQ combines an Instagram Reels/TikTok-style playable feed, an explainable live recommendation dashboard, and a complete MLOps pipeline. The emphasis is machine learning experiments, evaluation and deployment, not replicating an entire social network.

Course: CS351 Artificial Intelligence, GIKI. Instructor: Dr. Ali Imran Sandhu. Submission deadline: Friday, 18 December 2026. The written brief lists seven ML task types; the student reports that the instructor permits selecting only those that suit the dataset. We therefore plan classification, regression, clustering and recommendation. Reconfirm the instructor clarification if necessary; do not silently drop the written engineering requirements.

## Read this before writing code

- Treat this document as the agreed direction, not an immutable specification. Inspect the existing repository, files, hardware and environment first. Reproduce the EDA and challenge any weak assumptions or conflicting requirements.

- Start by presenting a concise implementation plan: proposed module boundaries, dependencies, risks, acceptance criteria and deployment feasibility. Ask focused questions when a decision affects scope, cost, UX, data integrity or ML validity. Explain the alternatives and recommendation; obtain approval before material changes.

- You may merge, split or reorder the modules, replace a tool with a justified equivalent, or propose better model/feature choices. Keep decisions and their reasons in a living project log. Prefer simple proven approaches and course-aligned algorithms.

- Implement one module at a time; run tests, show results and explain what was learned before proceeding. Do not claim successful training, evaluation, deployment or latency without actual evidence. Never create fake dashboard predictions, metrics or logs.

## Agreed priorities

1\. Valid data and leakage-free ML → 2. Reliable recommendation and cold start → 3. Required MLOps → 4. Polished demo and free deployment. No paid services without explicit approval. Keep a working local Docker fallback.

## Inputs to provide Codex

CS351_Project_Statement_ML_Engineering(4).pdf; KuaiRand-Pure.tar(1).gz (or the equivalent KuaiRand-Pure.tar.gz); filtered_categories.csv; this document; 15 original generated MP4 videos when ready. No need to download the full captions or category dataset again.

# 2. Verified data & EDA

Sources: the supplied archive and filtered_categories.csv. The following descriptive counts and rates were re-computed from the actual files for this brief; rates are pre-deduplication and not training results.

| **File in KuaiRand-Pure/data**     | **Rows**  | **Columns** |
|------------------------------------|-----------|-------------|
| log_standard_4_08_to_4_21_pure.csv | 1,141,112 | 19          |
| log_standard_4_22_to_5_08_pure.csv | 295,497   | 19          |
| log_random_4_22_to_5_08_pure.csv   | 1,186,059 | 19          |
| user_features_pure.csv             | 27,285    | 31          |
| video_features_basic_pure.csv      | 7,583     | 12          |
| video_features_statistic_pure.csv  | 7,583     | 52          |

Total interactions: 2,622,668. Join basic video_id to filtered_categories.final_video_id: 7,583/7,583 matches, zero duplicated category IDs. The category file includes four hierarchy levels with names, IDs and confidence scores. Positive category IDs: L1 7,571 (99.84%), L2 6,493 (85.63%), L3 2,849 (37.57%), L4 527 (6.95%). Treat unknown IDs (e.g. -124) as unknown, not categories of interest.

Video types: 7,506 NORMAL, 76 AD, 1 UNKNOWN. Basic video_duration is missing for 239 videos; known median 81.17 seconds, range 5–1,177.72 seconds. 780 NORMAL videos have duration 5–15 s inclusive. Most L1 labels: Film/TV 1,202; anime/animation 744; gaming 739; food 518; sports 353; comedy 348; music 315. English names are working translations.

## Observed engagement

| **Metric**              | **Early standard** | **Random exposure** |
|-------------------------|--------------------|---------------------|
| Eligible interactions   | 806,539            | 1,129,651           |
| Like rate               | 2.16%              | 0.47%               |
| Long-view rate          | 39.23%             | 8.75%               |
| Completion rate         | 17.94%             | 3.36%               |
| Mean capped watch ratio | 37.13%             | 12.83%              |
| Watch \< 2 seconds      | 22.23%             | 47.19%              |

Eligibility: NORMAL videos, tab=1, duration_ms \> 0, play_time_ms ≥ 0. Rates = positive count / eligible rows; capped watch ratio = mean(min(play_time_ms/duration_ms, 1)). The early standard log has 15,609 exact duplicate rows before filtering, later standard 6,378, random 10. Investigate event semantics before deduplication; log all cleaning decisions.

Early standard: liked/unliked mean capped watch ratio = 67.38%/36.46%. Mean raw watch seconds across duration bins ≤15, 15–30, 30–60, 60–120, \>120 s = 8.20, 12.63, 18.85, 31.32, 43.85; mean capped ratios = 58.41%, 48.50%, 41.20%, 35.16%, 21.72%. Likes are rare; raw watch time favours long videos, ratio can favour short ones. Differences between exposure groups are descriptive, not causal. Recompute after final filters and assess by duration.

# 3. Catalogue & feature engineering

## Playable content: 15 original demo videos

| **L1 category (ID)** | **Normal / 5–15 s** | **Three suggested video concepts**           |
|----------------------|---------------------|----------------------------------------------|
| Anime/animation (20) | 738 / 91            | Cartoon adventure; animated comedy; fantasy  |
| Sports (7)           | 353 / 61            | Basketball; football; cricket                |
| Pets (17)            | 184 / 40            | Cats; dogs; funny animals                    |
| Music (2)            | 314 / 33            | Instrumental; piano; drums                   |
| Comedy (9)           | 339 / 17            | Funny situation; visual gag; surprise ending |

Generate three per category using Gemini, ideally varied 15–30 second vertical 9:16 MP4s (720p; H.264/AAC where practical). Aim around 8 MB each for free hosting; use actual measured duration. Keep a clear primary category and original/licensed audio and visuals. Ideas are flexible; confirm category IDs and real L2 taxonomy before assigning subcategories. Do not infer L2 from the original numerical tag field. No captions/NLP required.

Keep raw datasets immutable. Historical catalogue entries are metadata only (no original video URLs). Create a separate demo catalogue with unique namespaced IDs, category ID, optional L2 ID, duration_ms, title, storage path/URL, thumbnail, source, playable flag and real view/like counts initially zero. Never fabricate history or use title/thumbnail as training predictors without equivalent training features. Use historical catalogue for offline evaluation and demo catalogue for playable serving.

## Minimal features and targets

| **Feature group**   | **Treatment**                                                                                                                                                                                            |
|---------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Video context       | L1 category, duration; evaluate L2 as optional. One-hot encode categories; handle unknowns.                                                                                                              |
| Historical user     | Prior global watch ratio, per-category watch ratio, per-category like rate, prior category exposure count, total past interactions. Optionally prior like rate or duration-bucket features if validated. |
| Identifiers/context | user_id/video_id for joins, history and CF; time_ms for chronology; is_rand/tab for evaluation/filtering; not arbitrary numeric model inputs.                                                            |
| Targets             | long_view (classification); capped watch ratio (regression). Actual watch seconds, likes, skip, completion and optional rewatches for feedback/analytics.                                                |
| Exclude initially   | Anonymous one-hot user features, social counts, creator/music IDs, upload/visibility/resolution, ad-specific features, aggregate popularity stats; unavailable or leakage-prone.                         |

Clean missing values thoughtfully: use valid interaction duration for labels, verify consistency with basic video duration, recover metadata using defensible pre-prediction data or train-only imputation and missing indicators; drop invalid targets. Standardize units, category mappings, timestamps and IDs. Preserve raw logs, audit missingness, exact duplicates and outliers; document treatment of unknown labels and ads.

Compute historical features using strictly earlier interactions (group tied timestamps to avoid leakage). Fit encoders, imputers, scaling, priors and clusters only on training data. Use the same feature builder at training and serving time. Current interaction outcomes must never appear in its own features.

# 4. Cold start & learning objectives

## Two user experiences

| **Existing anonymized dataset profile**                                                                                              | **New profile**                                                                                                                       |
|--------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------|
| Historical behaviour derived from prior KuaiRand events; select an eligible anonymized ID or a small curated set of actual profiles. | Select one or more interests from the five playable categories; no fabricated historical events.                                      |
| Initialize features and cluster from legitimate past history; separately track new session behaviour.                                | Initialize count features to 0, ratio/like-rate features to training-only population or category priors; provisional/unknown cluster. |
| Update user statistics through demo interactions.                                                                                    | Gradually personalize after real watches, likes and skips.                                                                            |

Use smoothing for sparse histories, e.g. (sum of observed watch ratios + α × training prior) / (n + α), with the analogous approach to like rates. α is a tunable hyperparameter, not an agreed constant. Counts and missing-history flags distinguish no evidence from genuine zero engagement. For onboarding interests, use them as explicit ranking preferences or priors, not fake likes/watch events or unseen model features. As training logs lack onboarding selections, do not pretend that they are supervised features. Train on chronologically constructed early histories, and simulate cold starts by hiding prior events in a controlled evaluation.

## Model outputs and definitions

Regression target = min(play_time_ms / duration_ms, 1), with valid positive duration. Clamp served predictions to \[0,1\]. Expected capped watch time in seconds = predicted ratio × candidate duration_ms / 1000. This is not expected total watch time including loops; track rewatches separately if needed. Long-view classification uses the supplied long_view label; verify its documented semantics and positive prevalence. Do not equate it with completion.

Real session telemetry: observed watch seconds (active playing time, excluding pause/background), capped completion ratio, completion indicator, like event/state and skip (proposed \<2 seconds, with denominator explicitly defined). Decide and document treatment of loops, scrubbing, duplicate events and changes of likes. A live dashboard must label historical versus session data and actual versus predicted data.

## Which models to implement

| **Task**       | **Candidates**                                                                | **Evaluation**                                                                 |
|----------------|-------------------------------------------------------------------------------|--------------------------------------------------------------------------------|
| Classification | Logistic Regression; Decision Tree; Random Forest                             | PR-AUC, ROC-AUC, F1; compare prevalence baseline, calibration and thresholds   |
| Regression     | Linear Regression; Decision Tree Regressor; Random Forest Regressor           | MAE, RMSE, R²; compare mean/category baseline and error by duration            |
| Clustering     | K-Means on scaled viewer preference/engagement vectors                        | Silhouette score, cluster sizes, stability, interpretability                   |
| Recommendation | Content-based baseline; category-level cosine collaborative filtering; hybrid | NDCG@K, Recall@K where candidate relevance is observed; coverage and diversity |

No Gradient Boosting, ANN, SVM, PCA, association mining, RL or forecasting initially. Course alignment and measurable value matter. Select models through validation, not assumptions; tune a small search space with reproducible seeds and bounded memory/CPU. Save baseline and winning results even if a simple model wins.

# 5. Recommendation & evaluation design

## Ranking and audience intelligence

- Content-based baseline: score candidate categories using historical preferences, explicit onboarding interests and duration-compatible features. Use a popularity/population prior baseline for cold starts.

- Train K-Means on historical viewer category watch/like profiles and global engagement features. Compare sensible k values; label clusters only after inspecting centroids. Assign a provisional segment when history is sparse. Cluster membership is an audience insight, not a ground-truth identity.

- Category-level collaborative filtering: build user-by-category preference vectors (with smoothing and evidence counts). Retrieve similar users with cosine similarity; aggregate neighbours’ category engagement. Compare all-user neighbours versus within-cluster neighbours; clustering may help efficiency or quality but can also hurt. Fallback to population/content signals if evidence is sparse. Item-level CF is optional, not needed for unseen demo IDs.

- Hybrid ranker: score unseen playable candidates using predicted ratio, long-view probability and category-level relevance. Validate normalized combinations and compare against simple baselines. Model fitting learns feature relationships, not the product objective; we choose capped watch ratio as the primary objective, long view as secondary and likes as supplementary evidence. Ranker weights and thresholds remain empirical.

- Exploration: primarily show high-ranked videos, sometimes expose an underexplored category favoured by similar users, and rarely use true random exploration to avoid a filter bubble. Starting 80/15/5 split is only illustrative. Select policy through evaluation and document the limitations of offline policy comparison. Do not overwrite KuaiRand’s random-exposure labels. With 15 items, prevent immediate repeats; define when the finite catalogue resets.

## Leakage-free evaluation protocol

Student preference: use most data for training. Proposed initial chronological 85/5/10 train/validation/test on eligible standard events; retrain on 90% after selection if appropriate. Preserve earlier-to-later ordering, not random rows. Codex may choose a date-based split (e.g. early standard training/validation, later standard test) if better for temporal integrity. Record actual dates, row counts, and why. Freeze held-out users/videos before fitting and keep separate cold-start test cases; test new users with priors and unseen items with content features.

Keep the random-exposure log as independent evaluation, using only history before each event. Random and standard logs overlap in calendar time; inspect event duplication, exposure context and assignment before comparing. For ranking, use observed candidate/relevance sets or a clearly documented sampled evaluation. Unobserved items are not necessarily negatives. Do not claim unbiased full-catalogue ranking metrics or causal lift without appropriate exposure assumptions and propensities.

Assess short-video slices (5–15 s and 15–30 s), category coverage, unseen users/items, class imbalance, model calibration and drift. Compare metrics by split and duration; record sample sizes. Use held-out test sets only once after selection. Log training time, memory, model artifact size, inference p50/p95, and meaningful model errors. No results have yet been trained or benchmarked.

# 6. Live application & API flow

Architecture: local offline dataset → reproducible features → trained/versioned models + user/category summaries → FastAPI in-memory inference → hybrid ranking → React feed and dashboard. Runtime events flow from React back to FastAPI and Supabase; update session features and scores, not model parameters, during browsing. Prefect retraining is a separate offline workflow.

## Frontend requirements (React + Vite + Zustand)

- Onboarding: choose new profile (select interests) or existing KuaiRand profile (show real anonymized historical preferences). Start a session; support switching/resetting without mixing profiles.

- Three modes: Feed only (vertical scroll, active video autoplay, mute/pause, like, skip); Dashboard only; Split screen (feed left, live dashboard right). Responsive layout; on small screens offer mode toggles. Do not build social graphs, messaging or full comment systems.

- Dashboard: current video predicted capped watch ratio, predicted capped seconds, long-view probability; current upcoming queue with actual score/reason signals; historical vs current-session category affinities; cluster description and confidence/evidence if available; observed watch time, completion rate, like rate, skip rate, interaction counts. Show measured/derived/predicted labels, denominators, no-history states and model version. Optional Model Lab for real experiment comparison and system health. User controls interests only, not weights or algorithms.

## Real-time implementation

Record playback locally using active visibility and playback events. Update observed statistics immediately in shared frontend state. Send meaningful events (scroll/exit, like, completion) with a unique event ID and session sequence to API; debounce optional progress updates. Backend validates/idempotently persists, updates aggregates, scores the batch of candidates and returns new state, predictions and ranking in one response. Discard stale responses using sequence/version. Keep current playback stable; rerank upcoming items only. Prefetch next videos without excessive bandwidth. Aim for responsive UI and warm API p95 \<200 ms as a stretch target; measure end-to-end, not guarantee it. Avoid WebSockets/Redis initially.

## Proposed FastAPI contract (Codex may improve)

| **Endpoint**                           | **Purpose**                                                                               |
|----------------------------------------|-------------------------------------------------------------------------------------------|
| POST /sessions                         | Create new or historical-profile session; validate interest selections                    |
| PATCH /sessions/{id}/interests         | Update explicit interests; recompute queue                                                |
| POST /sessions/{id}/events             | Record actual interaction; return fresh dashboard and queue                               |
| GET /sessions/{id}/feed and /dashboard | Retrieve ranked playable items and current analytics                                      |
| POST /predict; POST /predict-batch     | JSON numeric/categorical features and CSV file upload inference; validate schema and size |
| GET /health; GET /model-info           | Readiness, model version, real metrics and artifact metadata                              |

Load fitted preprocessing and selected models once at startup; use structured logging, request validation and controlled errors. Batch-score candidates. Handle unavailable models and network failures visibly; never silently return fabricated predictions.

# 7. Storage, deployment & operating costs

## Preferred deployment topology

| **Component** | **Preferred service and rationale**                                                                                                                        |
|---------------|------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Frontend      | Netlify static React/Vite build. Configure SPA routing, API base URL and CORS.                                                                             |
| Backend       | Fly.io Dockerized FastAPI; verify plan, RAM, CPU, cost and health checks before deploying. Render Free is a backup if appropriate.                         |
| Database      | Supabase PostgreSQL (required preference, replaces SQLite). Use pooled/server-side connection where appropriate.                                           |
| Videos        | Supabase Storage public demo bucket for non-sensitive original media or signed URLs if needed; browser retrieves MP4 directly, not via API.                |
| Offline work  | Local training, local Prefect server/worker or approved free equivalent, versioned artifacts. CI uses small fixtures; full training on adequate resources. |

## Database design: keep it small

Proposed tables: profiles (new/existing, external historical ID, selected interests); sessions; video_catalogue; interaction_events (unique event ID, timestamps, play duration, like/skip); user_category_stats and user_stats (counts/sums, history vs session); optional model_versions/experiment_runs metadata. Maintain category lookup and minimal audience summaries. Choose transactions, indexes and migrations; use idempotency and sensible session isolation. Keep full raw historical logs and large feature matrices local or in training artifacts, not the 500 MB hosted DB. Export only the profile/category summaries needed for demo; verify DB and artifact size.

Use environment variables and secret management; no service role key, database URL, Fly token or notification secret in frontend or Git. Frontend can use public media URLs only; backend performs protected data operations. Use appropriate row-level security if exposing Supabase directly, restrict CORS, validate session access, avoid public raw user logs, and comply with data/media licensing.

## Free-tier assessment (checked 12 December 2026)

- Fly.io announced \$5 of monthly usage on 23 Nov 2026. Official changelog says usage over \$5 moves to Pay As You Go; it is not a guaranteed hard zero-cost ceiling. Verify account plan, payment method, machine pricing, monitoring and stop policy before use. Single small machine, compact models, no training on serving VM. Never enable paid usage without approval. \[3\]

- Netlify Free: 300 credits/month hard limit on current credit-based plan. Deploys, requests and bandwidth consume credits; verify account plan. \[4\]

- Supabase Free: 500 MB DB, 1 GB file storage, 5 GB cached + 5 GB uncached egress/month (separate quotas). 15 × 8 MB ≈ 120 MB storage; full feed transfer ≈120 MB per complete viewing pass before caching/overhead. Track bandwidth and per-file limits; do not stream from Fly. \[5\]

- Render backup: free 512 MB RAM and spin-down after 15 minutes; benchmark memory first. Local Docker Compose is the no-paid-hosting fallback. Public hosting and warm latency are conditional, not verified yet. \[6\]

# 8. MLOps & course deliverables

## Prefect workflow (required)

Ingest immutable raw inputs → validate file/schema/joins → clean and create leakage-free features → prepare versioned splits → train baseline/candidates, K-Means and CF → evaluate and compare → run ML quality gates → save model bundle and metadata → notify success/failure. Use tasks/flows with dependencies, sensible retries for transient failures, meaningful errors and logged timings. Add on-demand and appropriate scheduled/data-change retraining. Use Discord/email/Slack notifications via configured secret; do not pretend notifications were delivered. Preserve prior approved version if a new run fails.

## Model versioning & automated tests

Version model bundles (joblib, trusted artifacts only), fitted preprocessing, feature schema, category mappings, priors, cluster/scaler, CF summaries, ranking config, data fingerprint, split IDs, code commit, metrics and dependency versions. Record reproducible seeds. Load one approved immutable bundle; promote only after validation and support rollback. Store artifacts outside source control or in a suitable artifact registry/storage; check size and permissions.

| **Test layer** | **Minimum checks**                                                                                                                                                                                                                     |
|----------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Data integrity | Schema, key coverage, uniqueness/duplicates, category unknowns, duration/range, target prevalence, train/test isolation.                                                                                                               |
| Unit/API       | Feature smoothing and chronology, zero-history cases, ratio/clamping, ranking/fallback, payload/CSV validation, idempotency, health and model load.                                                                                    |
| ML testing     | Deepchecks or justified equivalent (e.g. documented statistical drift tests + Pytest gates). Compare current/reference feature distributions, unseen category rate, missingness and performance against validation-derived thresholds. |
| Integration    | Real session → event → persistent stats → updated ranking/dashboard; failure and stale response handling; both profile types.                                                                                                          |
| Resource       | Training duration, model memory/size, warm/cold latency, database size, video egress estimate.                                                                                                                                         |

## GitHub Actions + Docker

CI on pull requests/push: lint/code checks, unit/API/ML fixture tests, data validation, Docker build and smoke tests. Full training trigger (manual/scheduled/approved data update) invokes Prefect with real data on a suitable runner or local worker; persist run evidence and model version. CD: after checks and promotion, build/tag image, push to registry if required, deploy backend using Fly CLI (or approved alternative), run smoke checks, roll back or block on failure. Netlify builds frontend from approved branch. Never run heavy training on each push. Document local Compose services (API, Prefect server/worker and frontend; Supabase cloud or optional local Supabase).

## Submission checklist from the brief \[1\]

GitHub repo: FastAPI app, training scripts, Prefect workflow, automated tests, Dockerfile, optional Compose, GitHub Actions YAML. Report: introduction and domain/problem, EDA and methodology flow diagram, architecture diagram, ML experiments and comparisons, data quality/overfit/underfit observations, containerization workflow, CI/CD, Prefect orchestration, measured reliability and deployment improvements, final limitations and future work. Include real run screenshots/logs and reproducible commands.

# 9. Suggested module plan & handoff

Codex should first propose its own improved module plan if warranted. The sequence below is a suggested dependency order, not a mandatory folder layout. Each module should have an executable acceptance check and recorded decisions before moving on.

| **Module**                     | **Scope / definition of done**                                                                                                                                                          |
|--------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 0\. Discovery & planning       | Inspect repository, attached data, assignment, hardware, free-tier account constraints. Propose module structure, decisions/questions, rough milestones and risks; agree before coding. |
| 1\. Data foundation            | Reproduce EDA, validate join, clean and audit; create chronological and cold-start splits, shared feature builder, data fingerprints and tests.                                         |
| 2\. Supervised ML              | Train classification/regression baselines and tree/forest candidates; compare validation, choose models, log real metrics and save artifacts.                                           |
| 3\. Audience intelligence      | Fit K-Means; characterize clusters; build cosine neighbours, evaluate with/without clusters, smoothing and cold-start fallbacks.                                                        |
| 4\. Ranking engine             | Build content baseline and hybrid scorer; compare ranking and exploration policies; ensure unseen demo items can be scored.                                                             |
| 5\. Backend & storage          | Supabase schema/migrations, session and event API, batch inference, real state updates, secure configuration and API tests.                                                             |
| 6\. Frontend & demo media      | Generate/upload approved videos, catalogue, onboarding, all three views, actual video playback and meaningful analytics.                                                                |
| 7\. Integration & performance  | Connect events to model scores, verify no fake stats, measure latency/memory, fix synchronization and cold-start UX.                                                                    |
| 8\. Prefect & ML testing       | Automate full pipeline, retries, alerts, versioning, data/drift/performance gates; integrate existing tests.                                                                            |
| 9\. Containers & CI/CD         | Docker/Compose, GitHub Actions, controlled deployment and smoke/rollback evidence, zero-cost verification.                                                                              |
| 10\. Final validation & report | Freeze test evaluation, compare versions, record limitations, architecture and run evidence; demo script and README.                                                                    |

## Open decisions for experiments or discussion

Final category L2 usage; precise event definitions; deduplication and temporal split; smoothing strength; class weighting and thresholds; cluster k, neighbour count and similarity settings; ranker weighting and exploration rate; model/feature budgets; artifact storage; chosen deployment plan and cost controls. Ask the student on material product or cost choices; use reasoned ML experiments for technical hyperparameters.

Hard scope guard: do not expand to full social networking, paid hosting, deep learning or large unneeded data. If deadline pressure arises, protect the validated end-to-end pipeline and required deliverables; propose scope reductions rather than silently removing requirements.

# 10. Sources & reproducibility notes

This brief is based on the student’s project decisions in discussion, direct inspection of the provided dataset files, and official service documentation. Quantitative EDA on page 2 and the counts on page 3 were reproduced from the attached CSVs in this turn. Other architecture and model choices are proposed, not proven performance claims.

## Primary sources

\[1\] CS351_Project_Statement_ML_Engineering(4).pdf, pages 1–3 (attached course brief). The student’s reported instructor clarification about ML task count is not independently documented in that PDF.

\[2\] KuaiRand project documentation and dataset files: https://github.com/chongminggao/KuaiRand  
Official repository documents the final_video_id join. The supplied archive contains a CC BY-SA 4.0 license; preserve attribution and verify terms for supplementary data and redistributed derivatives. Dataset archive and filtered_categories.csv are the direct source of EDA.

## Hosting documentation (checked 12 December 2026)

\[3\] Fly.io, Introducing the Free plan, 23 November 2026: https://fly.io/changelog/introducing-the-free-plan/  
Pricing: https://fly.io/pricing/  
Account-specific cost and hard spending controls are not confirmed; verify before deployment.

\[4\] Netlify, Credit-based pricing plans: https://docs.netlify.com/manage/billing/billing-for-credit-based-plans/credit-based-pricing-plans/  
Pricing: https://www.netlify.com/pricing/

\[5\] Supabase pricing: https://supabase.com/pricing  
Storage: https://supabase.com/docs/guides/storage/pricing  
Egress: https://supabase.com/docs/guides/storage/serving/bandwidth

\[6\] Render, free services: https://render.com/docs/free  
Compute plans: https://render.com/docs/compute-plans

## Suggested repository documentation

README: setup, data paths, local run, training workflow, deployment, environment variables (names only), test commands and demo walkthrough. docs/decision-log.md: agreed changes and rationale. reports/eda and reports/experiments: computed artifacts and evaluation. Keep a machine-readable experiment manifest with actual metrics and data fingerprints. Use .gitignore for raw data, videos, secrets and generated large artifacts. Provide sample configurations and a lightweight test dataset.

## First response requested from Codex

Read this entire brief and inspect the actual repository/data. Give me your understanding of the project, identify anything you would improve, propose the best module breakdown with dependencies and acceptance tests, flag risks and any missing inputs, and ask only the questions that materially affect implementation. Do not start building until we agree on the revised plan. After agreement, implement and verify module by module, explaining the decisions and real results along the way.
