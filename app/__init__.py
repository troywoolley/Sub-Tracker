"""Subcontractor insurance and license tracker: a local web app."""
import os
import shutil
from datetime import date
from pathlib import Path

from flask import Flask

from .extract import Extractor

ROOT = Path(__file__).resolve().parent.parent


def create_app(data_dir=None, today=None, extractor=None):
    """data_dir: where the database and stored documents live (default ./data).
    today: fixed date for tests; None means the real date.
    extractor: anything with .extract(path) -> (Extraction, seconds, pdf_text)."""
    data_dir = Path(data_dir or os.environ.get("SUBTRACKER_DATA", ROOT / "data"))
    app = Flask(__name__)
    app.config.update(
        DATA_DIR=data_dir,
        DB_PATH=data_dir / "tracker.db",
        DOC_DIR=data_dir / "documents",
        PENDING_DIR=data_dir / "pending",
        TODAY=today,
        MAX_CONTENT_LENGTH=30 * 1024 * 1024,
        SECRET_KEY=os.urandom(16),
    )
    app.config["DOC_DIR"].mkdir(parents=True, exist_ok=True)
    # Anything left in pending/ is an upload that was never confirmed: nothing to keep.
    shutil.rmtree(app.config["PENDING_DIR"], ignore_errors=True)
    app.config["PENDING_DIR"].mkdir(parents=True)
    app.extensions["extractor"] = extractor or Extractor(
        base_url=os.environ.get("SUBTRACKER_LMSTUDIO_URL", "http://localhost:1234/v1"),
        model=os.environ.get("SUBTRACKER_MODEL", "qwen/qwen3-vl-8b"))
    app.extensions["pending"] = {}

    from .web import bp
    app.register_blueprint(bp)
    return app


def today_for(app):
    return app.config["TODAY"] or date.today()
