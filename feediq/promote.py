"""Compare the protected Vercel deployment to the trusted candidate before promotion."""

import argparse
import json
import math
import re
import shutil
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from feediq.bundle import load_bundle
from feediq.features import Candidate, History, features
from feediq.stage import stage


def check(site, deployment):
    if not re.fullmatch(r"https://[a-z0-9-]+\.vercel\.app", deployment):
        raise ValueError("Expected an HTTPS Vercel deployment URL")
    (model_path,) = (site / "runtime/models").iterdir()
    model = load_bundle(model_path)
    cli = shutil.which("vercel.cmd") or shutil.which("vercel")
    if not cli:
        raise RuntimeError("Install and authenticate the Vercel CLI first")

    def request(path, data=None):
        command = [cli, "curl", "/api/" + path, "--deployment", deployment,
                   "--", "-fsS", "--max-time", "60"]
        with TemporaryDirectory() as tmp:
            if data is not None:
                payload = Path(tmp) / "body.json"
                payload.write_text(json.dumps(data), encoding="utf-8")
                command.extend(["-H", "Content-Type: application/json", "--data-binary", "@" + str(payload)])
            return json.loads(subprocess.check_output(command, cwd=site))

    if request("health") != {"ready": True, "model_version": model_path.name}:
        raise ValueError("Unexpected active model")
    for duration in (8485, None):
        row = features(Candidate(17, duration), History(), model.population, model.schema)
        expected = model.predict([row])[0]
        result = request("predict", {"category": 17, "duration_ms": duration})
        if result.pop("model_version") != model_path.name or result.keys() != expected.keys():
            raise ValueError("Wrong prediction version or output schema")
        for key, value in expected.items():
            if value is None:
                if result[key] is not None:
                    raise ValueError("Missing duration should yield null seconds")
            elif not math.isclose(result[key], value, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError(f"Prediction mismatch for {key}")
    session = request("sessions", {"interests": [17]})
    if session["model_version"] != model_path.name or not session["current"]["media_url"].startswith("https://"):
        raise ValueError("Hosted session is missing the release or video URL")
    print("Verified deployment", deployment, "with model", model_path.name, flush=True)
    return cli


def deploy(receipt, project):
    """Build an isolated site, then promote only the checked, immutable deployment."""
    if not re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+", project):
        raise ValueError("Use the Vercel team slug and project name separated by /")
    team, name = project.split("/")
    cli = shutil.which("vercel.cmd") or shutil.which("vercel")
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not cli or not npm:
        raise RuntimeError("The release host needs npm and the authenticated Vercel CLI")
    start = time.monotonic()
    subprocess.run([npm, "run", "build"], cwd="frontend", check=True)
    site = stage(receipt, receipt.parent / "site")
    subprocess.run([cli, "link", "--yes", "--scope", team, "--project", name], cwd=site, check=True)
    output = subprocess.check_output([cli, "deploy", "--prod", "--skip-domain", "--yes", "--scope", team],
                                     cwd=site, text=True).strip()
    url = json.loads(output)["deployment"]["url"] if output.startswith("{") else output
    check(site, url)
    subprocess.run([cli, "promote", url, "--yes"], cwd=site, check=True)
    result = {"deployment": url, "seconds": round(time.monotonic() - start, 2)}
    (receipt.parent / "deployment.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("deployment")
    parser.add_argument("--promote", action="store_true")
    args = parser.parse_args()
    executable = check(args.site, args.deployment)
    if args.promote:
        subprocess.run([executable, "promote", args.deployment, "--yes"], cwd=args.site, check=True)
