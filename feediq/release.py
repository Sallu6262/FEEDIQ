"""Package a trusted gated candidate and its private serving assets for M19."""

import argparse
import json
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from feediq.audit import fingerprint
from feediq.bundle import verify
from feediq.gates import verdict
from feediq.media import catalogue
from feediq.sessions import load_ranking


def package(candidate, ranking, media, output):
    verify(candidate)
    manifest = json.loads((candidate / "manifest.json").read_bytes())
    limits = json.loads(Path("reports/gate_limits.json").read_bytes())
    gates = manifest["gates"]
    expected = verdict(gates["average_precision"], gates["mae"], gates["max_total_variation"], limits)
    if manifest["gate_limits"] != limits or gates != expected or expected["status"] == "block":
        raise ValueError("Candidate does not satisfy the frozen release gates")
    load_ranking(ranking)
    files = {
        f"models/{candidate.name}/{name}": candidate / name for name in ("manifest.json", "models.pkl")
    }
    for name in ("ranking-config.json", "segments.joblib"):
        files["ranking/" + name] = ranking / name
    for clip in catalogue():
        name = Path(clip["media_url"]).name
        files["media/" + name] = media / name

    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as temporary:
        staging = Path(temporary) / "release.tar"
        with tarfile.open(staging, "w", format=tarfile.USTAR_FORMAT) as archive:
            for name, path in sorted(files.items()):
                if not path.is_file() or path.is_symlink() or not path.stat().st_size:
                    raise ValueError(f"Missing or invalid release asset: {name}")
                member = tarfile.TarInfo(name)
                member.size = path.stat().st_size
                member.mode = 0o444
                with path.open("rb") as stream:
                    archive.addfile(member, stream)
        target = output / (fingerprint(staging) + ".tar")
        staging.replace(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--ranking", type=Path, default=Path("artifacts/experiments"))
    parser.add_argument("--media", type=Path, default=Path("media"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/releases"))
    print(package(**vars(parser.parse_args())))
