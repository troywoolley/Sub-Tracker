"""R11 accuracy (and R3 classification, R12 timing) against the mock answer key.

Runs every mock document through the same extraction and clean-up the app uses,
compares each field with mock_data/answer_key.json, and writes
reports/accuracy-report-<model>.md. Clean and scanned/photo results are reported separately.

Run:  .venv/bin/python scripts/accuracy.py [model]   (default qwen/qwen3-vl-8b)
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.extract import Extractor  # noqa: E402
from app.normalize import to_review  # noqa: E402

KEY = ROOT / "mock_data" / "answer_key.json"
DOCS = ROOT / "mock_data" / "documents"
DEFAULT_MODEL = "qwen/qwen3-vl-8b"
LIMIT_SECONDS = 20
TARGET = 0.98


def same(a, b):
    def norm(v):
        if isinstance(v, str):
            return re.sub(r"\s+", " ", v).strip().rstrip(".").lower()
        if isinstance(v, list):
            return sorted(v)
        return v
    return norm(a) == norm(b)


def compare(key, review):
    """Returns a list of (field, expected, got, ok)."""
    out = []
    t = key["doc_type"]
    recs = review["records"]
    if t == "insurance_certificate":
        out.append(("subcontractor_name", key["subcontractor_name"], review["subcontractor_name"]))
        by_type = {}
        for r in recs:
            by_type.setdefault(r["record_type"], r)
        for kp in key["policies"]:
            g = by_type.get(kp["policy_type"], {})
            pt = kp["policy_type"]
            out += [(f"{pt}.carrier", kp["carrier"], g.get("carrier")),
                    (f"{pt}.policy_number", kp["policy_number"], g.get("number"))]
            if pt == "general_liability":
                out += [(f"{pt}.{f}", kp[f], g.get(f))
                        for f in ["each_occurrence", "general_aggregate", "other_limits"]]
            else:
                out.append((f"{pt}.coverage_amounts", kp["coverage_amounts"], g.get("coverage_amounts")))
            out += [
                    (f"{pt}.effective_date", kp["effective_date"], g.get("effective_date")),
                    (f"{pt}.expiration_date", kp["expiration_date"], g.get("expiration_date"))]
        extra = len(recs) - len(key["policies"])
        if extra > 0:
            out.append(("extra policies", 0, extra))
    elif t in ("business_license", "certificate_of_incorporation"):
        g = recs[0] if recs else {}
        out += [("subcontractor_name", key["subcontractor_name"], review["subcontractor_name"]),
                ("issuing_authority", key["issuing_authority"], g.get("issuing_authority")),
                ("document_type", key["document_type"], g.get("record_type")),
                ("document_number", key["document_number"], g.get("number")),
                ("effective_date", key["effective_date"], g.get("effective_date")),
                ("expiration_date", key["expiration_date"], g.get("expiration_date"))]
    elif t == "w9":
        g = recs[0] if recs else {}
        for f in ["legal_name", "business_name", "tax_classification", "tax_id", "tax_id_type", "signature_date"]:
            out.append((f, key[f], g.get(f)))
    return [(f, e, g, same(e, g)) for f, e, g in out]


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL
    keys = json.loads(KEY.read_text())
    x = Extractor("http://localhost:1234/v1", model)
    x.check_server()
    results = []
    for k in keys:
        if k["doc_type"] == "unsupported_file_type":
            continue  # rejected by file type before the model (R2); covered by the tests
        ex, seconds, text = x.extract(DOCS / k["file"])
        review = to_review(ex, text)
        expected_type = "other" if k["doc_type"] == "not_supported" else k["doc_type"]
        fields = compare(k, review) if expected_type != "other" else []
        results.append({"file": k["file"], "kind": k["kind"], "expected_type": expected_type,
                        "got_type": review["doc_type"], "seconds": seconds, "fields": fields})
        ok = sum(f[3] for f in fields)
        print(f"{k['file']:46} {seconds:5.1f}s  {review['doc_type']:28} {ok}/{len(fields)}", flush=True)
    write_report(results, model)


def pct(n, d):
    return f"{100 * n / d:.1f}%" if d else "n/a"


def write_report(results, model):
    report = ROOT / "reports" / f"accuracy-report-{model.split('/')[-1]}.md"
    groups = {"Clean (digital PDF)": [r for r in results if r["kind"] == "clean"],
              "Scans and photos": [r for r in results if r["kind"] in ("scan", "photo")]}
    sub_docs = [r for r in results if r["expected_type"] != "other"]
    lines = [f"# Accuracy report", "",
             f"Run {datetime.now():%Y-%m-%d %H:%M}, model {model} in LM Studio. "
             f"{len(sub_docs)} subcontractor documents plus {len(results) - len(sub_docs)} non-document.", ""]

    lines += ["## R11: fields matching the answer key (target 98%)", "",
              "| Group | Documents | Fields matched | Accuracy | Meets 98%? |", "|---|---|---|---|---|"]
    all_ok = all_n = 0
    for name, rs in groups.items():
        rs = [r for r in rs if r["expected_type"] != "other"]
        ok = sum(f[3] for r in rs for f in r["fields"])
        n = sum(len(r["fields"]) for r in rs)
        all_ok += ok
        all_n += n
        lines.append(f"| {name} | {len(rs)} | {ok}/{n} | {pct(ok, n)} | {'yes' if n and ok / n >= TARGET else 'no'} |")
    lines.append(f"| **All** | {len(sub_docs)} | {all_ok}/{all_n} | {pct(all_ok, all_n)} | "
                 f"{'yes' if all_n and all_ok / all_n >= TARGET else 'no'} |")

    right = sum(r["got_type"] == r["expected_type"] for r in results)
    lines += ["", f"## R3: document type", "", f"{right}/{len(results)} classified correctly.", ""]
    wrong = [r for r in results if r["got_type"] != r["expected_type"]]
    for r in wrong:
        lines.append(f"- {r['file']}: expected {r['expected_type']}, got {r['got_type']}")

    slow = [r for r in results if r["seconds"] > LIMIT_SECONDS]
    times = sorted(r["seconds"] for r in results)
    lines += ["", f"## R12: time per document (limit {LIMIT_SECONDS} s)", "",
              f"{len(results) - len(slow)}/{len(results)} within the limit. "
              f"Fastest {times[0]:.1f} s, median {times[len(times) // 2]:.1f} s, slowest {times[-1]:.1f} s.", ""]

    lines += ["## Every miss", "", "| File | Field | Expected | Got |", "|---|---|---|---|"]
    misses = [(r["file"], f, e, g) for r in results for f, e, g, ok in r["fields"] if not ok]
    for file, f, e, g in misses:
        lines.append(f"| {file} | {f} | {e} | {g} |")
    if not misses:
        lines.append("| (none) | | | |")

    lines += ["", "## Per document", "", "| File | Kind | Type read | Seconds | Fields |", "|---|---|---|---|---|"]
    for r in results:
        ok = sum(f[3] for f in r["fields"])
        lines.append(f"| {r['file']} | {r['kind']} | {r['got_type']} | {r['seconds']:.1f} | "
                     f"{ok}/{len(r['fields'])} |")
    report.parent.mkdir(exist_ok=True)
    report.write_text("\n".join(lines) + "\n")
    print(f"\nR11 all: {pct(all_ok, all_n)}   R3: {right}/{len(results)}   "
          f"R12: {len(results) - len(slow)}/{len(results)} within {LIMIT_SECONDS} s   -> {report}")


if __name__ == "__main__":
    main()
