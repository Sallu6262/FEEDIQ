"""Handle one successful main-branch Actions training request on the private data host."""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from feediq.release import package


REPO = "Sallu6262/FEEDIQ"
RECEIPTS = Path("artifacts/training-requests")


def revision():
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all"], text=True).strip():
        raise RuntimeError("Commit the checkout changes before processing a training request")
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def train_request(run, commit):
    from feediq.workflow import training_flow

    run_id = int(run["databaseId"])
    receipt = RECEIPTS / str(run_id)
    try:
        receipt.mkdir()
    except FileExistsError:
        return False
    evidence = {"github_run": run["url"], "commit": commit}
    try:
        state = training_flow(return_state=True)
        evidence["prefect_run_id"] = str(state.state_details.flow_run_id)
        result = state.result()
        candidate = Path("artifacts/candidates") / result["bundle_id"]
        archive = package(candidate, Path("artifacts/experiments"), Path("media"), Path("artifacts/releases"))
        evidence.update(bundle=candidate.name, archive_sha256=archive.stem, gates=result["gates"])
    except BaseException as exc:
        evidence["error"] = type(exc).__name__
        (receipt / "failed.json").write_text(json.dumps(evidence, indent=2))
        raise
    (receipt / "completed.json").write_text(json.dumps(evidence, indent=2))
    print(json.dumps(evidence), flush=True)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deploy", metavar="TEAM/PROJECT", help="Promote a checked Vercel release after training")
    options = parser.parse_args()
    commit = revision()
    RECEIPTS.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("PREFECT_HOME", str(Path("artifacts/prefect").resolve()))
    args = ["gh", "run", "list", "-R", REPO, "--workflow", "training.yml", "--branch", "main",
            "--commit", commit, "--event", "workflow_dispatch", "--user", REPO.split("/")[0],
            "--status", "success", "--json", "databaseId,url"]
    print(f"Waiting for a checked training request at {commit[:8]}", flush=True)
    while True:
        query = subprocess.run(args, text=True, capture_output=True)
        if query.returncode == 0:
            for run in reversed(json.loads(query.stdout)):
                if revision() != commit:
                    raise RuntimeError("Checkout changed while waiting for the training request")
                if train_request(run, commit):
                    if options.deploy:
                        from feediq.promote import deploy
                        if revision() != commit:
                            raise RuntimeError("Checkout changed during training. Release stopped.")
                        deploy(RECEIPTS / str(run["databaseId"]) / "completed.json", options.deploy)
                    return
        else:
            print("Cannot read training requests. Check gh authentication and connectivity.", flush=True)
        time.sleep(15)


if __name__ == "__main__":
    main()
