"""Tests T1-T6 from the spec, run against the real local model."""
import subprocess
import sys
from urllib.parse import parse_qs, urlparse

from conftest import (ROOT, confirm, export, flashes, review_form, rows, upload,
                      upload_and_confirm)


def test_t1_multi_policy_certificate(app, client):
    """R4, E2: GL, workers' comp, and auto on one certificate -> three entries,
    each with its own policy number and expiration date."""
    upload_and_confirm(client, "07_stone_hollow_coi_gl_wc_auto.pdf")
    recs = rows(app, "SELECT record_type, number, expiration_date FROM records ORDER BY id")
    assert len(recs) == 3
    assert {r["record_type"] for r in recs} == {"general_liability", "workers_comp", "auto"}
    by_type = {r["record_type"]: r for r in recs}
    assert by_type["general_liability"]["number"] == "HPG-2209-551"
    assert by_type["workers_comp"]["number"] == "VSC-104387"
    assert by_type["auto"]["number"] == "HPA-7781-020"
    assert by_type["general_liability"]["expiration_date"] == "2027-06-30"
    assert by_type["workers_comp"]["expiration_date"] == "2027-09-01"
    assert by_type["auto"]["expiration_date"] == "2027-06-30"
    assert len({r["number"] for r in recs}) == 3
    gl = rows(app, "SELECT each_occurrence, general_aggregate, other_limits FROM records "
                   "WHERE record_type = 'general_liability'")
    assert gl == [{"each_occurrence": 2000000, "general_aggregate": 4000000, "other_limits": None}]


def test_t2_cancel_edit_and_restart(app, client):
    """R6, R7."""
    # (a) Cancel on the review screen: nothing is written.
    _, token = upload(client, "01_woolley_plumbing_coi.pdf")
    assert token
    client.post(f"/review/{token}/cancel")
    assert rows(app, "SELECT * FROM records") == []
    assert rows(app, "SELECT * FROM documents") == []
    assert list(app.config["PENDING_DIR"].iterdir()) == []

    # (b) Edit a field and confirm: only the edited value is saved.
    _, token = upload(client, "01_woolley_plumbing_coi.pdf")
    form = review_form(client, token).values
    gl = next(k[:2] for k, v in form.items() if k.endswith(".record_type") and v == "general_liability")
    assert form[f"{gl}.number"] == "GL-1234"
    confirm(client, token, {f"{gl}.number": "GL-9999"})
    numbers = [r["number"] for r in rows(app, "SELECT number FROM records")]
    assert "GL-9999" in numbers
    assert "GL-1234" not in numbers

    # (c) Close the app completely and reopen it in a new process: the record is still there.
    code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); from app import create_app; "
            f"c = create_app(data_dir={str(app.config['DATA_DIR'])!r}, extractor=object()).test_client(); "
            f"print(c.get('/documents').get_data(as_text=True))")
    page = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert "GL-9999" in page
    assert "Woolley Plumbing LLC" in page


def test_t3_export_statuses_and_calendar_link(app, client):
    """R8, R9: one current policy, one already expired, one sub missing workers' comp."""
    upload_and_confirm(client, "04_redbud_electric_coi.pdf")        # current
    upload_and_confirm(client, "13_cedar_ridge_coi_2025_expired.pdf")  # expired 2026-06-30
    upload_and_confirm(client, "10_bluebird_drywall_coi_gl_only.pdf")  # no workers' comp
    out = export(client)

    def find(sub, item, status=None):
        return [r for r in out if r["Subcontractor"] == sub and r["Item"] == item
                and (status is None or r["Status"] == status)]

    assert find("Redbud Electric Inc", "General liability", "current")
    assert find("Cedar Ridge Roofing LLC", "General liability", "expired")
    assert find("Bluebird Drywall LLC", "Workers' comp", "missing")
    assert not find("Bluebird Drywall LLC", "Workers' comp", "current")

    # Calendar link for the current GL policy (expires 2027-05-01): 45 days before is 2027-03-17.
    page = client.get("/documents").get_data(as_text=True)
    links = [l for l in page.split('"') if l.startswith("https://calendar.google.com/")]
    redbud_gl = [l for l in links if "Redbud" in parse_qs(urlparse(l.replace("&amp;", "&")).query)["text"][0]
                 and "General liability" in parse_qs(urlparse(l.replace("&amp;", "&")).query)["text"][0]]
    assert len(redbud_gl) == 1
    q = parse_qs(urlparse(redbud_gl[0].replace("&amp;", "&")).query)
    assert q["dates"][0].startswith("20270317/")
    assert "Redbud Electric Inc" in q["text"][0] and "General liability" in q["text"][0]


def test_t4_blacked_out_date_is_blank_and_flagged(app, client):
    """N2: the GL expiration date is blacked out on the scan."""
    _, token = upload(client, "18_pine_hill_coi_blacked_out_scan.jpg")
    form = review_form(client, token)
    gl = next(k[:2] for k, v in form.values.items() if k.endswith(".record_type") and v == "general_liability")
    assert form.values[f"{gl}.expiration_date"] == ""
    assert f"{gl}.expiration_date" in form.flagged
    confirm(client, token)  # the user doesn't enter a date
    gl_rec = rows(app, "SELECT expiration_date FROM records WHERE record_type = 'general_liability'")
    assert gl_rec == [{"expiration_date": None}]


def test_t4_date_saved_only_when_user_enters_it(tmp_path, extractor):
    from app import create_app
    from conftest import TODAY
    app = create_app(data_dir=tmp_path / "second", today=TODAY, extractor=extractor)
    client = app.test_client()
    _, token = upload(client, "18_pine_hill_coi_blacked_out_scan.jpg")
    form = review_form(client, token).values
    gl = next(k[:2] for k, v in form.items() if k.endswith(".record_type") and v == "general_liability")
    confirm(client, token, {f"{gl}.expiration_date": "2027-10-01"})
    assert rows(app, "SELECT expiration_date FROM records WHERE record_type = 'general_liability'") == \
        [{"expiration_date": "2027-10-01"}]


def test_t5_duplicate_and_renewal(app, client):
    """E3, N1."""
    # (a) Same file twice: alert, and nothing added the second time.
    upload_and_confirm(client, "01_woolley_plumbing_coi.pdf")
    before = rows(app, "SELECT COUNT(*) AS n FROM records")[0]["n"]
    resp, token = upload(client, "01_woolley_plumbing_coi.pdf")
    assert token is None
    assert "already uploaded" in flashes(client)
    assert rows(app, "SELECT COUNT(*) AS n FROM records")[0]["n"] == before
    assert rows(app, "SELECT COUNT(*) AS n FROM documents")[0]["n"] == 1

    # (b) Renewal for the same sub and policy type: both kept, only the newer one current.
    upload_and_confirm(client, "13_cedar_ridge_coi_2025_expired.pdf")
    upload_and_confirm(client, "14_cedar_ridge_coi_2026_renewal_scan.jpg")
    gl = rows(app, """SELECT r.number, r.expiration_date FROM records r JOIN subcontractors s
                      ON s.id = r.subcontractor_id WHERE s.name = 'Cedar Ridge Roofing LLC'
                      AND r.record_type = 'general_liability' ORDER BY r.expiration_date""")
    # Identified by expiration date, not policy number: reading the number off the scan
    # is extraction accuracy (R11), which the accuracy script measures separately.
    assert [g["expiration_date"] for g in gl] == ["2026-06-30", "2027-06-30"]
    out = [r for r in export(client) if r["Subcontractor"] == "Cedar Ridge Roofing LLC"
           and r["Item"] == "General liability" and r["Expires"]]
    status = {r["Expires"]: r["Status"] for r in out}
    assert status == {"2027-06-30": "current", "2026-06-30": "expired"}


def test_t6_non_document_rejected(app, client):
    """E4: a restaurant receipt is rejected with a message and adds nothing."""
    resp, token = upload(client, "21_restaurant_receipt_photo.jpg")
    assert token is None
    assert "doesn't look like" in flashes(client)
    assert rows(app, "SELECT * FROM records") == []
    assert rows(app, "SELECT * FROM documents") == []
    assert list(app.config["PENDING_DIR"].iterdir()) == []


def test_r2_wrong_file_type_rejected(app, client):
    """R2 acceptance: a .docx is rejected before it reaches the model."""
    resp, token = upload(client, "22_subcontractor_notes.docx")
    assert token is None
    assert "only PDF, JPG, PNG, and HEIC" in flashes(client)


# ------------------------------------------------------------ updates, Dec 2026

def test_gl_limits_sorted_into_fields(app, client):
    """GL: each occurrence and general aggregate in their own fields; every other GL limit,
    including rented premises (each occurrence) and products-completed ops (an aggregate),
    in Other limits with its label."""
    upload_and_confirm(client, "04_redbud_electric_coi.pdf")
    gl = rows(app, "SELECT each_occurrence, general_aggregate, other_limits, coverage_amounts FROM records "
                   "WHERE record_type = 'general_liability'")[0]
    assert gl["each_occurrence"] == 1000000
    assert gl["general_aggregate"] == 2000000
    other = gl["other_limits"]
    for part in ["Rented Prem (Ea occurrence): $100,000", "Med Exp (Any one person): $5,000",
                 "Personal & Adv Injury: $1,000,000", "Products - Comp/Op Agg: $2,000,000"]:
        assert part in other
    assert gl["coverage_amounts"] is None
    wc = rows(app, "SELECT coverage_amounts FROM records WHERE record_type = 'workers_comp'")[0]
    assert wc["coverage_amounts"] == "[500000]"
    out = [r for r in export(client) if r["Item"] == "General liability"][0]
    assert out["Each occurrence"] == "$1,000,000" and out["General aggregate"] == "$2,000,000"
    assert "Med Exp (Any one person): $5,000" in out["Other limits"]


def test_gl_limit_edit_on_review_screen(app, client):
    _, token = upload(client, "10_bluebird_drywall_coi_gl_only.pdf")
    form = review_form(client, token).values
    assert form["r0.each_occurrence"] == "1,000,000"
    assert form["r0.general_aggregate"] == "2,000,000"
    assert form["r0.other_limits"] == "Med Exp (Any one person): $10,000"
    confirm(client, token, {"r0.general_aggregate": "3,000,000"})
    assert rows(app, "SELECT general_aggregate FROM records")[0]["general_aggregate"] == 3000000


def test_tabs_and_documents_page_has_no_missing_rows(app, client):
    """Home tab: upload and coverage grid. Documents tab: only documents on file.
    The CSV export keeps the missing rows (R8)."""
    upload_and_confirm(client, "10_bluebird_drywall_coi_gl_only.pdf")  # no workers' comp
    home = client.get("/").get_data(as_text=True)
    assert "Coverage by subcontractor" in home and 'class="missing"' in home
    assert "All documentation <a" not in home
    docs = client.get("/documents").get_data(as_text=True)
    assert "BSI-GL-60231" in docs
    assert 'class="missing"' not in docs and "nothing on file" not in docs
    assert 'id="search"' in docs and 'class="sortable"' in docs
    assert any(r["Status"] == "missing" for r in export(client))


def test_gl_limits_unit():
    from app.normalize import gl_limits
    assert gl_limits(["$1,000,000 each occurrence", "$2,000,000 aggregate"]) == (1000000, 2000000, None)
    assert gl_limits(["Each Occurrence $1,000,000", "Damage to Rented Premises (Ea occurrence) $100,000",
                      "Products - Comp/Op Agg $2,000,000", "General Aggregate $2,000,000"]) == \
        (1000000, 2000000, "Damage to Rented Premises (Ea occurrence): $100,000; Products - Comp/Op Agg: $2,000,000")
    assert gl_limits(["$1,000,000", "$2,000,000"]) == (None, None, "$1,000,000; $2,000,000")


# ------------------------------------------------------------ archive and delete (update #6)

def record_id(app, record_type):
    return rows(app, "SELECT id FROM records WHERE record_type = ?", record_type)[0]["id"]


def test_archive_hides_record_and_restore_brings_it_back(app, client):
    upload_and_confirm(client, "04_redbud_electric_coi.pdf")
    wc = record_id(app, "workers_comp")
    client.post(f"/records/{wc}/archive")

    def wc_status():
        return [r["Status"] for r in export(client) if r["Item"] == "Workers' comp"]
    assert wc_status() == ["missing"]  # archived counts as not on file
    cell = "<td>WC-88123-26</td>"  # the table cell, not the flash message
    assert cell not in client.get("/documents").get_data(as_text=True)
    shown = client.get("/documents?archived=1").get_data(as_text=True)
    assert cell in shown and "Restore" in shown
    assert rows(app, "SELECT archived FROM records WHERE id = ?", wc) == [{"archived": 1}]

    client.post(f"/records/{wc}/restore")
    assert wc_status() == ["current"]
    assert cell in client.get("/documents").get_data(as_text=True)


def test_delete_single_record_keeps_file_until_last_record(app, client):
    upload_and_confirm(client, "01_woolley_plumbing_coi.pdf")
    doc_dir = app.config["DOC_DIR"]
    assert len(list(doc_dir.iterdir())) == 1

    client.post(f"/records/{record_id(app, 'general_liability')}/delete")
    assert [r["record_type"] for r in rows(app, "SELECT record_type FROM records")] == ["workers_comp"]
    assert len(list(doc_dir.iterdir())) == 1  # the workers' comp record still uses the file
    _, token = upload(client, "01_woolley_plumbing_coi.pdf")
    assert token is None  # still a duplicate

    client.post(f"/records/{record_id(app, 'workers_comp')}/delete")
    assert rows(app, "SELECT * FROM records") == []
    assert rows(app, "SELECT * FROM documents") == []
    assert rows(app, "SELECT * FROM subcontractors") == []
    assert list(doc_dir.iterdir()) == []
    _, token = upload(client, "01_woolley_plumbing_coi.pdf")
    assert token  # can be uploaded again


def test_archived_file_is_still_a_duplicate(app, client):
    upload_and_confirm(client, "03_woolley_plumbing_license.pdf")
    client.post(f"/records/{record_id(app, 'business_license')}/archive")
    _, token = upload(client, "03_woolley_plumbing_license.pdf")
    assert token is None
    assert "Its records are archived" in flashes(client)
