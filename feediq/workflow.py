"""Bounded Prefect retraining of the frozen supervised recipe."""

import argparse
import json
import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

from prefect import flow, task
from prefect.cache_policies import NO_CACHE
from prefect.runtime import task_run
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from feediq.bundle import ModelBundle, save_bundle, verify
from feediq.classification import matrices
from feediq.features import Candidate, History, features
from feediq.gates import evaluate, validate
from feediq.train import SEED, development_sample


def retry_io(task, task_run, state):
    try:
        state.result()
    except OSError:
        return True
    except Exception:
        pass
    return False


@task(retries=2, retry_delay_seconds=1, retry_condition_fn=retry_io, cache_policy=NO_CACHE)
def ingest(train_limit, validation_limit, fault):
    if fault == "transient" and task_run.run_count == 1:
        raise OSError("Injected transient read failure")
    if fault == "permanent":
        raise ValueError("Injected permanent input failure")
    samples, contract, _ = development_sample(Path.cwd(), train_limit, validation_limit)
    return samples, contract, task_run.run_count


@task(cache_policy=NO_CACHE)
def prepare(samples, contract):
    for rows in samples.values():
        validate(rows)
    return matrices(samples, contract)["train"]


@task(cache_policy=NO_CACHE)
def train(matrix, rows):
    classifier = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, random_state=SEED))
    regressor = RandomForestRegressor(n_estimators=40, max_depth=10, min_samples_leaf=25,
                                      n_jobs=2, random_state=SEED)
    classifier.fit(matrix, [int(r["long_view"]) for r in rows])
    regressor.fit(matrix, [float(r["capped_watch_ratio"]) for r in rows])
    return classifier, regressor


@task(cache_policy=NO_CACHE)
def gate(models, samples, contract):
    limits = json.loads(Path("reports/gate_limits.json").read_text())
    result = evaluate(ModelBundle(contract, models), samples, limits)
    if result["status"] == "block":
        raise ValueError("Candidate blocked: " + json.dumps(result))
    return result, limits


@task(cache_policy=NO_CACHE)
def save(models, contract, result, limits, sizes):
    bundle = ModelBundle(contract, models)
    cases = [features(c, History(), bundle.population, bundle.schema)
             for c in (Candidate(bundle.schema.categories[0], 15000), Candidate(None, None))]
    metadata = {**contract, "seed": SEED, "purpose": "M16 retraining candidate",
                "selected_models": ["logistic", "forest"], "sample_rows": sizes,
                "validation_metrics": {"average_precision": result["average_precision"], "mae": result["mae"]},
                "gates": result, "gate_limits": limits,
                "reload_cases": [dict(features=r._asdict(), expected=p)
                                 for r, p in zip(cases, bundle.predict(cases), strict=True)]}
    directory = save_bundle(Path("artifacts/candidates"), models, metadata)
    verify(directory)
    return directory.name


def configure_email(path=Path(".env.alerts")):
    keys = {"FEEDIQ_SMTP_HOST", "FEEDIQ_SMTP_USER", "FEEDIQ_SMTP_PASSWORD", "FEEDIQ_ALERT_TO"}
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() in keys:
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))
    if any(not os.getenv(key) for key in keys):
        raise ValueError("Missing required private SMTP settings")


def deliver(message):
    msg = EmailMessage()
    sender = os.environ["FEEDIQ_SMTP_USER"]
    msg["From"] = sender
    msg["To"] = os.environ["FEEDIQ_ALERT_TO"]
    msg["Subject"] = "FeedIQ training " + message.split(":")[0]
    msg.set_content(message)
    with smtplib.SMTP(os.environ["FEEDIQ_SMTP_HOST"], 587, timeout=20) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(sender, os.environ["FEEDIQ_SMTP_PASSWORD"])
        refused = smtp.send_message(msg)
        if refused:
            raise RuntimeError("SMTP server refused one or more alert recipients")
        print("SMTP accepted: " + msg["Subject"], flush=True)


@flow(name="FeedIQ supervised training", persist_result=False)
def training_flow(train_limit=50000, validation_limit=10000, fault="none", notify=False):
    try:
        samples, contract, attempts = ingest(train_limit, validation_limit, fault)
        matrix = prepare(samples, contract)
        models = train(matrix, samples["train"])
        result, limits = gate(models, samples, contract)
        version = save(models, contract, result, limits, {p: len(rows) for p, rows in samples.items()})
    except Exception as exc:
        if notify:
            deliver(f"FAILED: {type(exc).__name__}. Inspect the Prefect flow run for details.")
        raise
    if notify:
        deliver(f"SUCCEEDED: candidate {version}; validation MAE {result['mae']:.4f}.")
    return dict(bundle_id=version, ingest_attempts=attempts, gates=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-limit", type=int, default=50000)
    parser.add_argument("--validation-limit", type=int, default=10000)
    parser.add_argument("--fault", choices=["none", "transient", "permanent"], default="none")
    parser.add_argument("--notify", action="store_true")
    args = parser.parse_args()
    if args.notify:
        configure_email()
    print(json.dumps(training_flow(**vars(args))))
