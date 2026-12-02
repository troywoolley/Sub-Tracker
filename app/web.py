"""Pages: home (upload, coverage by subcontractor), all documentation (records, export),
review, source documents."""
import hashlib
import io
import re
import secrets
import shutil
from pathlib import Path

from flask import (Blueprint, Response, abort, current_app, flash, redirect, render_template,
                   request, send_file, url_for)
from PIL import Image

from . import db, today_for
from .extract import ALLOWED_SUFFIXES, ModelUnavailable
from .normalize import DOC_LABELS, POLICY_TYPES, RECORD_LABELS, W9_CLASSES, to_review
from .status import REQUIREMENTS, export_csv, requirement_grid, summary

bp = Blueprint("main", __name__)


@bp.app_template_filter("amounts")
def amounts_filter(values):
    """[1000000, 2000000] -> '1,000,000; 2,000,000' for the review form. One number -> '1,000,000'."""
    if values is None:
        return ""
    if isinstance(values, int):
        return f"{values:,}"
    return "; ".join(f"{int(v):,}" for v in values)


def con():
    return db.connect(current_app.config["DB_PATH"])


def pending():
    return current_app.extensions["pending"]


# ------------------------------------------------------------------ home

@bp.get("/")
def index():
    c = con()
    rows = summary(db.all_records(c), db.subcontractor_names(c), today_for(current_app))
    return render_template("index.html", tab="home", grid=requirement_grid(rows),
                           requirements=[label for label, _ in REQUIREMENTS],
                           allowed=", ".join(sorted(ALLOWED_SUFFIXES)))


@bp.get("/documents")
def documents():
    """Only documents on file. What's missing shows in the coverage grid on the home page;
    the CSV export still lists it (R8)."""
    c = con()
    rows = summary(db.all_records(c), db.subcontractor_names(c), today_for(current_app))
    return render_template("documents.html", tab="documents",
                           rows=[r for r in rows if r["record"] is not None])


@bp.get("/export.csv")
def export():
    c = con()
    rows = summary(db.all_records(c), db.subcontractor_names(c), today_for(current_app))
    name = f"subcontractor-status-{today_for(current_app).isoformat()}.csv"
    return Response(export_csv(rows), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={name}"})


# ------------------------------------------------------------------ upload and review

@bp.post("/upload")
def upload():
    f = request.files.get("file")
    if not f or not f.filename:
        flash("Choose a file to upload.", "error")
        return redirect(url_for("main.index"))
    suffix = Path(f.filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:  # R2
        flash(f"{f.filename} was not added: only PDF, JPG, PNG, and HEIC files are accepted.", "error")
        return redirect(url_for("main.index"))
    data = f.read()
    sha = hashlib.sha256(data).hexdigest()
    existing = db.find_document_by_hash(con(), sha)
    if existing or any(p["sha"] == sha for p in pending().values()):  # E3
        when = f" on {existing['uploaded_at']}" if existing else ""
        flash(f"{f.filename} was not added: this exact file was already uploaded{when}.", "error")
        return redirect(url_for("main.index"))

    token = secrets.token_urlsafe(12)
    path = current_app.config["PENDING_DIR"] / f"{token}{suffix}"
    path.write_bytes(data)
    try:
        ex, seconds, pdf_text = current_app.extensions["extractor"].extract(path)
    except ModelUnavailable as e:
        path.unlink(missing_ok=True)
        flash(str(e), "error")
        return redirect(url_for("main.index"))
    review = to_review(ex, pdf_text)
    if review["doc_type"] == "other":  # E4
        path.unlink(missing_ok=True)
        flash(f"{f.filename} was not added: it doesn't look like an insurance certificate, business "
              f"license, certificate of incorporation, or W-9.", "error")
        return redirect(url_for("main.index"))

    names = db.subcontractor_names(con())
    review["subcontractor_name"], review["matched"] = match_subcontractor(review["subcontractor_name"], names)
    pending()[token] = {"sha": sha, "path": path, "original_name": f.filename,
                        "review": review, "seconds": seconds}
    return redirect(url_for("main.review", token=token))


def match_subcontractor(name, existing):
    """Suggest an existing subcontractor when the names clearly refer to the same one
    (same name, or one contains the other). The user can change it on the review screen."""
    if not name:
        return name, None
    key = re.sub(r"[^a-z0-9 ]", "", name.lower())
    for e in existing:
        ek = re.sub(r"[^a-z0-9 ]", "", e.lower())
        if key == ek or (len(ek) > 5 and ek in key) or (len(key) > 5 and key in ek):
            return e, e
    return name, None


@bp.get("/review/<token>")
def review(token):
    p = pending().get(token) or abort(404)
    return render_template("review.html", token=token, p=p, r=p["review"],
                           names=db.subcontractor_names(con()),
                           policy_types=POLICY_TYPES, doc_labels=DOC_LABELS, record_labels=RECORD_LABELS,
                           w9_options=[(c, c) for c in W9_CLASSES],
                           type_label={"insurance_certificate": "an insurance certificate",
                                       "business_license": "a business license",
                                       "certificate_of_incorporation": "a certificate of incorporation",
                                       "w9": "a W-9"}[p["review"]["doc_type"]])


@bp.get("/review/<token>/file")
def pending_file(token):
    p = pending().get(token) or abort(404)
    return send_viewable(p["path"])


@bp.post("/review/<token>/cancel")
def cancel(token):  # R6: nothing is written
    p = pending().pop(token, None)
    if p:
        p["path"].unlink(missing_ok=True)
        flash(f"Canceled. {p['original_name']} was not added.", "info")
    return redirect(url_for("main.index"))


@bp.post("/review/<token>/confirm")
def confirm(token):
    p = pending().get(token) or abort(404)
    form = request.form
    sub = form.get("subcontractor_name", "").strip()
    if not sub:
        flash("Enter the subcontractor's name before saving.", "error")
        return redirect(url_for("main.review", token=token))
    records = []
    for i, original in enumerate(p["review"]["records"]):
        records.append(read_record_form(form, i, original["record_type"]))
    c = con()
    if db.find_document_by_hash(c, p["sha"]):
        flash("This exact file was already saved.", "error")
        return redirect(url_for("main.index"))
    stored = f"{p['sha'][:16]}{p['path'].suffix}"
    shutil.move(p["path"], current_app.config["DOC_DIR"] / stored)
    db.save_document(c, sub, p["review"]["doc_type"], p["original_name"], stored, p["sha"], records)
    pending().pop(token)
    flash(f"Saved {p['original_name']} for {sub}: {len(records)} record(s).", "info")
    return redirect(url_for("main.index"))


def read_record_form(form, i, default_type):
    """What the user confirmed on the review screen; blanks stay blank (N2)."""
    def val(name):
        v = form.get(f"r{i}.{name}", "").strip()
        return v or None
    rec = {"record_type": val("record_type") or default_type}
    for name in ["number", "carrier", "issuing_authority", "effective_date", "expiration_date",
                 "legal_name", "business_name", "tax_classification", "tax_id", "tax_id_type", "signature_date",
                 "other_limits"]:
        rec[name] = val(name)
    for name in ["each_occurrence", "general_aggregate"]:
        digits = re.sub(r"\D", "", val(name) or "")
        rec[name] = int(digits) if digits else None
    amounts = val("coverage_amounts")
    if amounts is not None or f"r{i}.coverage_amounts" in form:
        rec["coverage_amounts"] = [int(a.replace(",", "")) for a in re.findall(r"\d[\d,]*", amounts or "")]
    return rec


# ------------------------------------------------------------------ source documents (R10)

@bp.get("/source/<int:doc_id>")
def source(doc_id):
    d = db.get_document(con(), doc_id) or abort(404)
    return send_viewable(current_app.config["DOC_DIR"] / d["stored_name"], d["original_name"])


def send_viewable(path, download_name=None):
    """Browsers can't show HEIC, so convert it to JPEG for viewing."""
    path = Path(path)
    if path.suffix.lower() == ".heic":
        buf = io.BytesIO()
        Image.open(path).convert("RGB").save(buf, "JPEG", quality=90)
        buf.seek(0)
        return send_file(buf, mimetype="image/jpeg")
    return send_file(path, download_name=download_name)
