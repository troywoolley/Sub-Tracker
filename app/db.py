"""SQLite storage (R7). One file, data/tracker.db, kept out of git.

subcontractors  one row per subcontractor
documents       one row per uploaded file, with its SHA-256 (E3) and stored path (R10)
records         one row per policy, license, certificate, or W-9 read from a document.
                Renewals add new rows; nothing is overwritten (N1). The user can archive
                a record (hidden, kept, restorable) or delete it. A document and its stored
                file are deleted only when its last record is.
"""
import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS subcontractors (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE COLLATE NOCASE
);
CREATE TABLE IF NOT EXISTS documents (
    id                INTEGER PRIMARY KEY,
    subcontractor_id  INTEGER NOT NULL REFERENCES subcontractors(id),
    doc_type          TEXT NOT NULL,
    original_name     TEXT NOT NULL,
    stored_name       TEXT NOT NULL,
    sha256            TEXT NOT NULL UNIQUE,
    uploaded_at       TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE IF NOT EXISTS records (
    id                  INTEGER PRIMARY KEY,
    document_id         INTEGER NOT NULL REFERENCES documents(id),
    subcontractor_id    INTEGER NOT NULL REFERENCES subcontractors(id),
    record_type         TEXT NOT NULL,
    number              TEXT,
    carrier             TEXT,
    issuing_authority   TEXT,
    coverage_amounts    TEXT,
    each_occurrence     INTEGER,
    general_aggregate   INTEGER,
    other_limits        TEXT,
    effective_date      TEXT,
    expiration_date     TEXT,
    legal_name          TEXT,
    business_name       TEXT,
    tax_classification  TEXT,
    tax_id              TEXT,
    tax_id_type         TEXT,
    signature_date      TEXT,
    archived            INTEGER NOT NULL DEFAULT 0
);
"""

RECORD_FIELDS = ["record_type", "number", "carrier", "issuing_authority", "coverage_amounts",
                 "each_occurrence", "general_aggregate", "other_limits",
                 "effective_date", "expiration_date", "legal_name", "business_name",
                 "tax_classification", "tax_id", "tax_id_type", "signature_date"]


def connect(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    # Databases made before the GL limit fields existed: add the columns.
    have = {r["name"] for r in con.execute("PRAGMA table_info(records)")}
    for col, kind in [("each_occurrence", "INTEGER"), ("general_aggregate", "INTEGER"),
                      ("other_limits", "TEXT"), ("archived", "INTEGER NOT NULL DEFAULT 0")]:
        if col not in have:
            con.execute(f"ALTER TABLE records ADD COLUMN {col} {kind}")
    return con


def find_document_by_hash(con, sha):
    return con.execute("SELECT * FROM documents WHERE sha256 = ?", (sha,)).fetchone()


def subcontractor_names(con):
    return [r["name"] for r in con.execute("SELECT name FROM subcontractors ORDER BY name")]


def save_document(con, sub_name, doc_type, original_name, stored_name, sha, records):
    """Write one confirmed upload in a single transaction. Returns the document id."""
    with con:
        con.execute("INSERT OR IGNORE INTO subcontractors(name) VALUES (?)", (sub_name,))
        sub_id = con.execute("SELECT id FROM subcontractors WHERE name = ?", (sub_name,)).fetchone()["id"]
        cur = con.execute(
            "INSERT INTO documents(subcontractor_id, doc_type, original_name, stored_name, sha256) "
            "VALUES (?, ?, ?, ?, ?)", (sub_id, doc_type, original_name, stored_name, sha))
        doc_id = cur.lastrowid
        for rec in records:
            row = {f: rec.get(f) for f in RECORD_FIELDS}
            if row["coverage_amounts"] is not None:
                row["coverage_amounts"] = json.dumps(row["coverage_amounts"])
            con.execute(
                f"INSERT INTO records(document_id, subcontractor_id, {', '.join(RECORD_FIELDS)}) "
                f"VALUES (?, ?, {', '.join('?' for _ in RECORD_FIELDS)})",
                (doc_id, sub_id, *[row[f] for f in RECORD_FIELDS]))
    return doc_id


def all_records(con):
    rows = con.execute("""
        SELECT r.*, s.name AS subcontractor, d.original_name, d.uploaded_at, d.doc_type
        FROM records r
        JOIN subcontractors s ON s.id = r.subcontractor_id
        JOIN documents d ON d.id = r.document_id
        ORDER BY s.name, r.record_type, r.expiration_date, r.id""").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["coverage_amounts"] = json.loads(d["coverage_amounts"]) if d["coverage_amounts"] else []
        out.append(d)
    return out


def set_archived(con, record_id, archived):
    with con:
        con.execute("UPDATE records SET archived = ? WHERE id = ?", (1 if archived else 0, record_id))


def delete_record(con, record_id):
    """Delete one record. If it was its document's last record, delete the document row too
    and return its stored file name so the caller can remove the file; otherwise None."""
    with con:
        row = con.execute("SELECT document_id FROM records WHERE id = ?", (record_id,)).fetchone()
        if row is None:
            return None
        con.execute("DELETE FROM records WHERE id = ?", (record_id,))
        left = con.execute("SELECT COUNT(*) FROM records WHERE document_id = ?", (row["document_id"],)).fetchone()[0]
        if left:
            return None
        doc = con.execute("SELECT stored_name, subcontractor_id FROM documents WHERE id = ?",
                          (row["document_id"],)).fetchone()
        con.execute("DELETE FROM documents WHERE id = ?", (row["document_id"],))
        # A subcontractor with nothing left on file drops off the coverage grid.
        con.execute("DELETE FROM subcontractors WHERE id = ? AND NOT EXISTS "
                    "(SELECT 1 FROM documents WHERE subcontractor_id = ?)",
                    (doc["subcontractor_id"], doc["subcontractor_id"]))
        return doc["stored_name"]


def all_archived(con, document_id):
    """True if every record from this document is archived."""
    n, archived = con.execute("SELECT COUNT(*), COALESCE(SUM(archived), 0) FROM records WHERE document_id = ?",
                              (document_id,)).fetchone()
    return n > 0 and n == archived


def get_document(con, doc_id):
    return con.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
