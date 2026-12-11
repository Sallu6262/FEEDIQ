# FeedIQ implementation modules

**Target submission · Friday, 18 December 2026**  
**Domain · Entertainment & Media**  
**Live status · [FeedIQ project tracker](FeedIQ_Project_Tracker.md)**

FeedIQ answers two questions for an unseen short video. How much of it is this viewer likely to watch, and how likely is a long view? The recommender uses those estimates and prior category preferences to order the next videos. Each real interaction updates the viewer's profile. Model parameters change only when the offline training workflow publishes a new version.

The course statement defines the engineering deliverables. On 12 December the student confirmed that a relevant subset of tasks is permitted and selected the algorithms in the [discussion blueprint](FeedIQ_Codex_Implementation_Blueprint.md). Discuss any addition, removal or substitution with the student before implementation.

| Confirmed task | Approved algorithms |
|---|---|
| Long-view classification | Logistic Regression, Decision Tree Classifier, Random Forest Classifier |
| Capped watch-ratio regression | Linear Regression, Decision Tree Regressor, Random Forest Regressor |
| Audience clustering | K-Means |
| Recommendation | Content-based ranking, category-level cosine collaborative filtering, hybrid ranking |

Use the blueprint's prevalence and mean/category reference scores when comparing learned models.

## Working sequence

Each numbered row is one implementation session with one observable result. Start with a small, chronological sample of the real data. Carry that sample all the way to a containerized prediction before investing in full-data experiments. Use tiny deterministic fixtures for edge cases. A fixture run establishes wiring, while reported model performance requires the real evaluation split.

### A. Establish the data and evaluation contract

| ID | Depends on | Deliverable | Acceptance check |
|---|---|---|---|
| M01 | Plan agreed | Set up a Git working tree, reproducible Python environment, test command and ignore rules for raw inputs, generated data, media and secrets. Check Docker access and identify a runner for image builds. | From a clean environment run the first smoke test. Record interpreter and runner versions, data paths, available memory and disk. Verify Git would exclude the archive and local secrets. |
| M02 | M01 | Read archive members locally, fingerprint inputs, validate required columns, units and file provenance. Reproduce the blueprint counts and the join from video metadata to categories. | Write an audit with counts per source, unique keys, unmatched IDs, durations, unknown category IDs, duplicate counts and peak resource use. A broken join or missing column fails the fixture test. |
| M03 | M02 | Produce the eligible interaction table. Start with normal videos, feed tab 1, positive interaction duration and nonnegative play time. Define capped watch ratio and verify the source definition of long_view. Inspect exact duplicates before deciding how to treat them. | Reconcile raw, excluded and retained counts per log. Hand-check a zero play, a replay above duration and an invalid duration. Report engagement by exposure source and duration before and after filtering. |
| M04 | M03 | Freeze chronological train/validation/test boundaries from standard traffic and reserve random exposures for a separate evaluation. Define cold-user, unseen-item and short-duration slices. | Record cutoffs, counts, label prevalence and overlap audit. Equal timestamps stay together. A deliberately misplaced event fails the split test. Keep final test outcomes out of selection. |
| M05 | M04 | Implement one offline/online feature contract. Inputs include category, available candidate duration and strictly earlier user/category counts and smoothed engagement. Fit preprocessing on training rows. Use prefix-only or independently frozen priors when constructing training examples. | Hand-calculated dated events give identical offline and serving inputs. Changing a current, simultaneous or future outcome cannot alter the current features. New profiles, unseen categories and missing metadata yield valid inputs. |

### B. Make one model deployable early

| ID | Depends on | Deliverable | Acceptance check |
|---|---|---|---|
| M06 | M05 | Train simple reference predictors and a first fitted model on a bounded real sample. Save preprocessing, category map, priors and model in an immutable versioned bundle with schema, fingerprint, split, seed, code and metrics. | Reload in a fresh process and reproduce the same predictions on a fixed input. A missing or incompatible bundle fails explicitly. Label these as development results. |
| M07 | M06 | Serve one numeric/categorical JSON prediction and a CSV batch upload through FastAPI. Load the bundle once. Add structured request logs, readiness and model version. | Single and CSV requests for the same example agree with offline inference, including capped seconds. Invalid values, incompatible columns, oversized upload and missing model produce controlled errors. |
| M08 | M07 | Build the API Dockerfile, establish an image registry and test a deployment destination once agreed. Keep training data outside the serving image. | Run the image from a clean start, check readiness and make a real prediction over HTTP. Record image size and cold start. At the destination, establish how CI can roll out an image and reach its health endpoint. |
| M09 | M08 | Add the first GitHub Actions workflow for code checks, unit/API tests, fixture data validation, image build and container smoke test. | Record one passing run and evidence that a failing test prevents release. This workflow gains the ML gates in M15 and the deployment job in M19. |

### C. Select models and evaluate personalization

| ID | Depends on | Deliverable | Acceptance check |
|---|---|---|---|
| M10 | M06 | Classify long views. Compare prevalence, logistic regression, decision tree and random forest on the same split with bounded training budgets. | Record train/validation PR-AUC, prevalence, ROC-AUC where defined, F1 at a validation-selected threshold, calibration and training cost. Document the selection even if the simpler model wins. |
| M11 | M06 | Regress capped watch ratio. Compare a training-set mean/category baseline, linear regression, decision tree regressor and random forest regressor. | Log train/validation MAE, RMSE and R², errors by duration and category, and prediction range. Compare gaps for overfitting or underfitting and record the winning version. |
| M12 | M05 | Cluster historical viewers with K-Means on scaled engagement and category affinities. Create audience summaries for existing profiles and an explicit insufficient-history state. | Compare candidate cluster counts on training data using sizes, silhouette on a bounded sample and seed stability. Describe segments from observed centroids. Test sparse and new profiles. |
| M13 | M05 | Implement the content ranking baseline and category-level collaborative filtering. Score new item IDs using category and duration. Use onboarding interests and population fallback for a new viewer. | On observed validation exposures compare population, personal content and neighbour rankings with the same candidates, relevance rule and minimum group size. Log eligible users, NDCG@K, Recall@K, coverage and diversity where defined. |
| M14 | M10–M13 | Compare a hybrid combining predicted watch ratio, long-view probability and category affinity against M13. Test whether neighbours or cluster restriction help. Freeze the selected recipe and bounded repeat/exploration policy. | Compare on identical validation groups, including cold and short-video slices. Verify current playback stays fixed, exhaustion has a defined reset and a never-seen demo item gets a score. Document exposure bias and reasons for each chosen signal. |

Choose hyperparameters on validation data within the measured compute budget. Keep likes as observed feedback. Treat the supplied long-view label separately from completion. Historical rows identify exposures, so offline ranking must state which candidates had observed outcomes. Keep randomized exposures separate from product exploration and report their overlapping calendar window. The historical evidence supports an offline comparison. A claim about the causal effect on new viewers would need a different experiment.

### D. Connect the ML lifecycle and live state

| ID | Depends on | Deliverable | Acceptance check |
|---|---|---|---|
| M15 | M09–M14 | Add automated integrity, drift and model-performance gates with Deepchecks or a documented equivalent. Define thresholds on training/validation evidence and distinguish a warning from a release blocker. | Good fixtures pass. Corrupt schema, induced distribution shift and degraded predictions each trigger the expected result. CI runs the checks and prevents promotion on a blocking failure. Save the result with the candidate. |
| M16 | M15 | Compose ingestion, validation, features, training, evaluation and versioned saving into a Prefect flow. Add retries for transient errors, terminal failure handling and success/failure notifications through one agreed channel. | Run a small real workflow, inject a transient failure and a permanent one. Capture retry, recovery, terminal failure and actual alert delivery for both success and failure. A failed run preserves the approved bundle. |
| M17 | M05, M12 | Persist profiles, sessions, demo catalogue and observed events. Seed a small set of historical profiles from cutoff-safe summaries. Start new profiles with zero events. Agree on telemetry definitions before fixing the schema. | With two isolated sessions, submit an event twice and concurrently. Counts advance once, survive restart and reconcile with stored events. Test out-of-order events and like toggles. Record historical and session totals separately. |
| M18 | M07, M14, M17 | Add session creation, feed, dashboard, interest changes and event endpoints. Each accepted watch updates the profile and returns the latest upcoming queue, scores, reasons and model version. | Replay a real-data integration example for a historical viewer and an onboarded viewer. Verify counts and affinity changes by hand, stable current item and stale-response protection. Record API latency and memory. |
| M19 | M08, M09, M15, M16, M18 | Finish CI/CD. Add a manual or data-change training trigger through Actions to Prefect with access to full inputs. Promote a gated immutable bundle, publish its matching image, deploy and smoke-test it. Containerize runtime services and the Prefect worker/server where self-hosted. | Follow one real trigger through training, release and a prediction on the deployed service. Record commit, run, bundle, image and environment. Rehearse failed smoke check and rollback to the prior release. Exercise the local container path too. Compose is an optional course bonus. |
| M20 | M14–M19 | Freeze the release recipe and run the final full-data evaluation. Assemble the GitHub repository, reproducible README, report and demo walkthrough. Collect report evidence as each earlier module lands. | Evaluate the untouched standard test and eligible random-exposure samples with history available at prediction time. Log sample sizes, cold-start results, short-video errors, release timings and orchestration outcomes. Reproduce a prediction and a session from the README, then check the rubric below. |

### E. Optional frontend after the technical deliverables

All three modes read the same session, active item, queue revision and model version. These modules can ship individually. A runnable API walkthrough in M20 gives the project a demo even if media or UI time runs short.

| ID | Depends on | Deliverable | Acceptance check |
|---|---|---|---|
| M21 | M18, playable media for feed tests | Add profile selection and a shared session client. Register original/licensed clips with distinct demo IDs, real durations and category mappings. The blueprint proposes three clips each for animation, sports, pets, music and comedy. | One real clip plays. New and historical profiles initialize from the API, switching profiles clears old state, and unavailable media is handled. Dashboard work can proceed against real API sessions before the full catalogue arrives. |
| M22 | M18, session client | **Dashboard mode.** Show predicted watch ratio/seconds and long-view probability, model version, queue reasons, audience segment and changes in viewer affinities. Show observed history and session activity separately, with metric denominators. | Create an empty session, ingest a known observation through the API and verify the dashboard refreshes to the exact new values. Label predictions and handle insufficient evidence. |
| M23 | M21 | **Casual mode.** Full-height video scroll with autoplay of the active video, mute/pause and like. Send measured active playback on exit, with event IDs and sequence numbers. | In a real browser play, pause, background, resume, like and scroll. Inactive time is excluded, each watch is counted once and only the active item plays. |
| M24 | M22, M23 | **Hybrid mode.** Keep the feed on the left and live dashboard on the right, with a compact-screen mode switch. Reuse the same player and dashboard components. | Watch and skip on the left. Verify the matching session revision, profile and next-item scores on the right without restarting the active clip. Test slow responses and switching between all three modes. |

## Deadline checkpoints

| Target date | Evidence to have in hand |
|---|---|
| Dec 12–13 | Agree scope and destination constraints. Complete the data contract on a bounded sample, start the audit and obtain the first replayable model prediction. |
| Dec 14 | Serve the baseline in Docker and run the first GitHub check. Start the independent supervised comparisons. Confirm access to a deployment runner and notification channel. |
| Dec 15 | Record validation comparisons for the four tasks, select a ranking recipe and establish release gates. |
| Dec 16 | Run Prefect including failure recovery. Exercise both profile types through the live event API. |
| Dec 17 | Complete a deployment and rollback rehearsal, freeze the models, run final evaluation and draft the report from saved evidence. |
| Dec 18 | Verify submission from a clean checkout and finish the report. Start optional UI only with technical delivery secured and time available. |

These are planning targets. If a checkpoint slips, discuss reducing experiment breadth or UI scope first. Resolve account access early since a local container smoke test alone leaves the deployment job unverified.

## Submission cross-check

| Course deliverable | Where it is produced | Evidence for the report or repository |
|---|---|---|
| Domain, problem, multiple ML tasks and experiments | M02–M05, M10–M14, M20 | Entertainment & Media introduction, target definitions, baseline vs selected models, data quality and fit observations, limitations and future work |
| FastAPI and training scripts | M06–M07, M10–M14, M18 | Reproducible training, numeric JSON and file input examples, real outputs, logs and model-loading behavior |
| ML testing and Prefect | M15–M16, M19 | Integrity, drift and performance reports, Prefect flow diagram, retry and both notification outcomes, measured recovery behavior |
| Containerization and GitHub Actions | M08–M09, M19 | Dockerfile, container workflow, workflow YAML, code/data/test gates, trigger, deployment and rollback records |
| Complete report and repository | M20 | Architecture diagram, separate end-to-end methodology diagram, experiment comparison, container/CI/CD/Prefect explanations, deployment timing comparison under equivalent conditions, reliability observations, README and GitHub link. Report an inconclusive comparison honestly. |
