"""Vercel entry point for the staged FastAPI application and Vite site."""

import os
from pathlib import Path

from fastapi.responses import RedirectResponse

from feediq.api import create_app

root = Path(__file__).resolve().parent
os.environ["FEEDIQ_RANKING_DIR"] = str(root / "runtime/ranking")
(model_dir,) = (root / "runtime/models").iterdir()
app = create_app(model_dir)
app.root_path = "/api"


@app.get("/", include_in_schema=False)
def homepage():
    return RedirectResponse("/index.html")
