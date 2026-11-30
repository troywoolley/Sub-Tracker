"""Shared test setup. The tests use the real model in LM Studio, so LM Studio
must be running with qwen/qwen3-vl-8b loaded. Each file is read by the model
once per test run and reused, since the same file gives the same result."""
import csv
import html
import io
import sqlite3
import sys
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from app.extract import Extractor, ModelUnavailable  # noqa: E402

DOCS = ROOT / "mock_data" / "documents"
TODAY = date(2026, 11, 30)  # fixed, so "expired" and "current" don't drift over time


class CachingExtractor:
    def __init__(self):
        self.inner = Extractor("http://localhost:1234/v1", "qwen/qwen3-vl-8b")
        self.cache = {}

    def extract(self, path):
        key = Path(path).read_bytes()
        if key not in self.cache:
            self.cache[key] = self.inner.extract(path)
        return self.cache[key]


@pytest.fixture(scope="session")
def extractor():
    x = CachingExtractor()
    try:
        x.inner.check_server()
    except ModelUnavailable as e:
        pytest.fail(str(e))
    return x


@pytest.fixture
def app(tmp_path, extractor):
    return create_app(data_dir=tmp_path, today=TODAY, extractor=extractor)


@pytest.fixture
def client(app):
    return app.test_client()


# ------------------------------------------------------------ helpers

def upload(client, name):
    """Upload a mock document. Returns (response, review token or None)."""
    path = DOCS / name
    with open(path, "rb") as f:
        resp = client.post("/upload", data={"file": (f, name)}, content_type="multipart/form-data")
    loc = resp.headers.get("Location", "")
    token = loc.rsplit("/", 1)[1] if "/review/" in loc else None
    return resp, token


class FormReader(HTMLParser):
    """Collects what a browser would submit from the review form, unedited."""

    def __init__(self):
        super().__init__()
        self.values, self.flagged, self._select, self._div_flag = {}, set(), None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div":
            self._div_flag.append("flag" in (a.get("class") or "").split())
        elif tag == "input" and a.get("name") and a.get("type") != "file":
            self.values[a["name"]] = a.get("value", "")
            if any(self._div_flag):
                self.flagged.add(a["name"])
        elif tag == "select":
            self._select = a["name"]
            self.values[a["name"]] = ""
            if any(self._div_flag):
                self.flagged.add(a["name"])
        elif tag == "option" and self._select and "selected" in a:
            self.values[self._select] = a.get("value", "")

    def handle_endtag(self, tag):
        if tag == "div" and self._div_flag:
            self._div_flag.pop()
        elif tag == "select":
            self._select = None


def review_form(client, token):
    page = client.get(f"/review/{token}")
    assert page.status_code == 200
    reader = FormReader()
    reader.feed(page.get_data(as_text=True))
    return reader


def confirm(client, token, edits=None):
    values = review_form(client, token).values
    values.update(edits or {})
    return client.post(f"/review/{token}/confirm", data=values)


def upload_and_confirm(client, name, edits=None):
    resp, token = upload(client, name)
    assert token, f"{name} was not accepted: {resp.status_code} {flashes(client)}"
    confirm(client, token, edits)


def flashes(client):
    return html.unescape(client.get("/").get_data(as_text=True))


def rows(app, sql, *args):
    con = sqlite3.connect(app.config["DB_PATH"])
    con.row_factory = sqlite3.Row
    con.executescript("")  # tables may not exist yet if nothing was saved
    try:
        return [dict(r) for r in con.execute(sql, args)]
    except sqlite3.OperationalError:
        return []


def export(client):
    text = client.get("/export.csv").get_data(as_text=True)
    return list(csv.DictReader(io.StringIO(text)))
