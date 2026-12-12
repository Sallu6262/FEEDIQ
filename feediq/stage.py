"""Build an allowlisted Vercel upload from a checked local training receipt."""

import argparse
import json
import shutil
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from feediq.audit import fingerprint
from feediq.bundle import verify
from feediq.gates import verdict
from feediq.sessions import load_ranking


def stage(receipt, target):
    evidence = json.loads(receipt.read_text())
    archive = Path("artifacts/releases") / (evidence["archive_sha256"] + ".tar")
    if fingerprint(archive) != evidence["archive_sha256"]:
        raise ValueError("Archive differs from the recorded training run")
    version = evidence["bundle"]
    if len(version) != 64 or any(c not in "0123456789abcdef" for c in version):
        raise ValueError("Invalid candidate identifier")
    if target.exists():
        raise FileExistsError("Use a fresh staging directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as temporary:
        root = Path(temporary) / "site"
        runtime = root / "runtime"
        model = runtime / "models" / version
        ranking = runtime / "ranking"
        with tarfile.open(archive) as source:
            for path in (model / "models.pkl", model / "manifest.json",
                         ranking / "segments.joblib", ranking / "ranking-config.json"):
                member = source.getmember(path.relative_to(runtime).as_posix())
                if not member.isfile():
                    raise ValueError("Release contains a non-file asset")
                source.extract(member, runtime, filter="data")
        verify(model)
        load_ranking(ranking)
        manifest = json.loads((model / "manifest.json").read_bytes())
        gates = manifest["gates"]
        limits = json.loads(Path("reports/gate_limits.json").read_bytes())
        checked = verdict(gates["average_precision"], gates["mae"], gates["max_total_variation"], limits)
        if checked != gates or checked != evidence["gates"] or checked["status"] == "block":
            raise ValueError("Release evidence does not pass the current gates")
        for name in ("app.py", "vercel.json"):
            shutil.copyfile(Path("deploy") / name, root / name)
        (root / "feediq").mkdir()
        for module in ("__init__", "api", "audit", "bundle", "features", "hybrid", "media",
                       "ranking", "segments", "sessions", "splits", "store", "train"):
            file = Path("feediq") / (module + ".py")
            shutil.copyfile(file, root / file)
        dist = Path("frontend/dist")
        assets = root / "public/assets"
        assets.mkdir(parents=True)
        shutil.copyfile(dist / "index.html", root / "public/index.html")
        for file in (dist / "assets").iterdir():
            if file.suffix in {".css", ".js"}:
                shutil.copyfile(file, assets / file.name)
        requirements = subprocess.check_output([
            "uv", "export", "--locked", "--no-dev", "--no-hashes", "--no-emit-project",
            "--offline", "--cache-dir", ".uv-cache", "--format", "requirements-txt"
        ])
        (root / "requirements.txt").write_bytes(requirements)
        (root / ".python-version").write_text("3.12\n")
        (root / ".vercelignore").write_text(".env*\n.gitignore\n__pycache__/\n*.pyc\n")
        root.rename(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("target", type=Path)
    print(stage(**vars(parser.parse_args())))
