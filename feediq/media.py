"""Student-supplied demo clips, grouped by the fitted KuaiRand first-level IDs."""

import os
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter()
# Milliseconds measured from decoded browser metadata for the supplied MP4s.
GROUPS = {
    20: ("Animation", [("cartoon-adventure", "Cartoon adventure", 28463),
                       ("cartoon-comedy", "Animated comedy", 11249),
                       ("fantasy-animation", "Fantasy animation", 11652)]),
    7: ("Sports", [("basketball", "Basketball", 38393), ("football", "Football", 35072),
                   ("cricket", "Cricket", 39623)]),
    17: ("Pets", [("cute-cats", "Cute cats", 45333), ("playful-dogs", "Playful dogs", 26587),
                  ("funny-animals", "Funny animals", 8485)]),
    2: ("Music", [("instrumental-performance", "Instrumental performance", 15604),
                  ("piano", "Piano performance", 35499), ("drum", "Drum performance", 12619)]),
    9: ("Comedy", [("funny-situation", "Funny situation", 9009), ("visual-comedy", "Visual comedy", 11006),
                   ("unexpected-ending", "Unexpected funny ending", 10923)]),
}
TITLES = {"demo-" + slug: title for _, clips in GROUPS.values() for slug, title, _ in clips}


def catalogue(supabase_ref=None):
    base = "/api/media/"
    if supabase_ref is not None:
        if not re.fullmatch("[a-z0-9]{20}", supabase_ref):
            raise ValueError("Expected a Supabase project reference")
        base = f"https://{supabase_ref}.supabase.co/storage/v1/object/public/feediq-videos/"
    return [dict(id="demo-" + slug, category=category, duration_ms=duration, media_url=base + slug + ".mp4")
            for category, (_, clips) in GROUPS.items() for slug, _, duration in clips]


@router.get("/media/{slug}.mp4")
def clip(slug: str):
    if "demo-" + slug not in TITLES:
        raise HTTPException(404, "Unknown clip")
    path = Path(os.environ.get("FEEDIQ_MEDIA_DIR", "media")) / (slug + ".mp4")
    if not path.is_file():
        raise HTTPException(404, "Clip unavailable")
    return FileResponse(path, media_type="video/mp4")


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supabase-ref", help="Build URLs for the public demo video bucket")
    print(json.dumps(catalogue(parser.parse_args().supabase_ref), indent=2))
