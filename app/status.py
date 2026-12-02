"""Which records are current, which requirements are missing (R9), and the
Google Calendar reminder links (R8)."""
import csv
import io
from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import urlencode

from .normalize import RECORD_LABELS

REMINDER_DAYS = 45
NO_EXPIRATION_OK = {"w9", "certificate_of_incorporation"}

# Required Documents section of the spec. The last one is satisfied by either type.
REQUIREMENTS = [
    ("W-9", {"w9"}),
    ("General liability", {"general_liability"}),
    ("Workers' comp", {"workers_comp"}),
    ("Business license or certificate of incorporation", {"business_license", "certificate_of_incorporation"}),
]


def record_statuses(records, today):
    """id -> 'current' | 'expired' | 'replaced' | 'no expiration date'.

    Within one subcontractor and record type, the record with the latest
    expiration date (then latest effective date, then latest upload) is the one
    in force. Older ones stay in the database (N1) and show as replaced or expired."""
    groups = defaultdict(list)
    for r in records:
        groups[(r["subcontractor_id"], r["record_type"])].append(r)
    status = {}
    for group in groups.values():
        newest = max(group, key=lambda r: (r["expiration_date"] or "", r["effective_date"] or "",
                                           r["signature_date"] or "", r["id"]))
        for r in group:
            exp = r["expiration_date"]
            if exp and date.fromisoformat(exp) < today:
                status[r["id"]] = "expired"
            elif r is not newest:
                status[r["id"]] = "replaced"
            elif exp:
                status[r["id"]] = "current"
            elif r["record_type"] in NO_EXPIRATION_OK:
                status[r["id"]] = "current"
            else:
                status[r["id"]] = "no expiration date"
    return status


def calendar_link(subcontractor, record_type, number, expiration_date, days=REMINDER_DAYS):
    """Google Calendar 'new event' link, all day, `days` before expiration.
    Nothing is sent anywhere until the user clicks it."""
    exp = date.fromisoformat(expiration_date)
    remind = exp - timedelta(days=days)
    label = RECORD_LABELS.get(record_type, record_type)
    params = {
        "action": "TEMPLATE",
        "text": f"Renew {subcontractor} - {label} (expires {exp:%m/%d/%Y})",
        "dates": f"{remind:%Y%m%d}/{remind + timedelta(days=1):%Y%m%d}",
        "details": (f"{label} {number or ''} for {subcontractor} expires {exp:%m/%d/%Y}. "
                    f"Ask for an updated document."),
    }
    return "https://calendar.google.com/calendar/render?" + urlencode(params)


def summary(records, sub_names, today):
    """Rows for the home page and the export: every record with its status,
    plus one 'missing' row per requirement with no current record."""
    status = record_statuses(records, today)
    rows = []
    by_sub = defaultdict(list)
    for r in records:
        by_sub[r["subcontractor"]].append(r)
    for sub in sorted(set(sub_names) | set(by_sub), key=str.lower):
        recs = by_sub.get(sub, [])
        for r in recs:
            rows.append({
                "subcontractor": sub,
                "status": status[r["id"]],
                "item": RECORD_LABELS.get(r["record_type"], r["record_type"]),
                "record": r,
                "reminder_date": ((date.fromisoformat(r["expiration_date"]) - timedelta(days=REMINDER_DAYS)).isoformat()
                                  if r["expiration_date"] else None),
                "calendar_link": (calendar_link(sub, r["record_type"], r["number"], r["expiration_date"])
                                  if r["expiration_date"] and status[r["id"]] == "current" else None),
            })
        for label, types in REQUIREMENTS:
            if not any(r["record_type"] in types and status[r["id"]] == "current" for r in recs):
                on_file = [r for r in recs if r["record_type"] in types]
                note = "nothing on file"
                if on_file:
                    note = "on file but not current (" + ", ".join(sorted({status[r["id"]] for r in on_file})) + ")"
                rows.append({"subcontractor": sub, "status": "missing", "item": label,
                             "record": None, "note": note, "reminder_date": None, "calendar_link": None})
    return rows


def requirement_grid(rows):
    """subcontractor -> {requirement label: 'current' | 'missing'} for the overview table."""
    grid = {}
    for row in rows:
        grid.setdefault(row["subcontractor"], {label: "current" for label, _ in REQUIREMENTS})
        if row["status"] == "missing":
            grid[row["subcontractor"]][row["item"]] = "missing"
    return grid


EXPORT_COLUMNS = ["Subcontractor", "Status", "Item", "Number", "Carrier or issuer",
                  "Each occurrence", "General aggregate", "Other limits", "Coverage", "Effective", "Expires", "Reminder date", "Source document", "Note"]


def export_csv(rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(EXPORT_COLUMNS)
    for row in rows:
        r = row["record"] or {}
        w.writerow([
            row["subcontractor"], row["status"], row["item"],
            r.get("number") or (r.get("tax_id_type") or ""),
            r.get("carrier") or r.get("issuing_authority") or "",
            f"${r['each_occurrence']:,}" if r.get("each_occurrence") is not None else "",
            f"${r['general_aggregate']:,}" if r.get("general_aggregate") is not None else "",
            r.get("other_limits") or "",
            "; ".join(f"${a:,}" for a in r.get("coverage_amounts") or []),
            r.get("effective_date") or r.get("signature_date") or "",
            r.get("expiration_date") or "",
            row.get("reminder_date") or "",
            r.get("original_name") or "",
            row.get("note", ""),
        ])
    return buf.getvalue()
