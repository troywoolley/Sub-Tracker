"""Turn the model's as-printed values into clean fields for the review screen.

Anything blank or unreadable is left blank and flagged (N2). For digital PDFs,
values the model returns are also checked against the PDF's own text, and any
value not found there is flagged.
"""
import re
from datetime import datetime

POLICY_TYPES = {
    "general_liability": "General liability",
    "workers_comp": "Workers' comp",
    "auto": "Auto liability",
    "umbrella": "Umbrella / excess",
    "other_insurance": "Other insurance",
}
DOC_LABELS = {
    "business_license": "Business license",
    "certificate_of_incorporation": "Certificate of incorporation",
    "w9": "W-9",
}
RECORD_LABELS = {**POLICY_TYPES, **DOC_LABELS}

W9_CLASSES = [
    "Individual/sole proprietor or single-member LLC",
    "C corporation",
    "S corporation",
    "Partnership",
    "Trust/estate",
    "LLC - C corporation",
    "LLC - S corporation",
    "LLC - partnership",
]

UNREADABLE = "Could not be read on the document. Check it and fill it in, or leave it blank."


def policy_category(label):
    s = (label or "").lower()
    if "general" in s or "cgl" in s:
        return "general_liability"
    if "worker" in s or "comp" in s:
        return "workers_comp"
    if "auto" in s:
        return "auto"
    if "umbrella" in s or "excess" in s:
        return "umbrella"
    return "other_insurance"


DATE_FORMATS = ["%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%b. %d, %Y"]


def parse_date(raw):
    """Printed date -> 'YYYY-MM-DD', or None if it can't be read as a date."""
    if not raw:
        return None
    s = raw.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def dollars(lines):
    out = []
    for line in lines or []:
        for m in re.findall(r"\$\s*([\d,]+)", line):
            digits = m.replace(",", "")
            if digits:
                out.append(int(digits))
    return out


def gl_limits(lines):
    """GL limit lines as printed -> (each_occurrence, general_aggregate, other_limits).

    Sorted by label, in Python. "Damage to Rented Premises (Ea occurrence)" is not the
    each-occurrence limit, and "Products - Comp/Op Agg" is not the general aggregate;
    both go to other_limits with every other labeled limit, as "Label: $amount; ..."."""
    occ = agg = None
    other = []
    for line in lines or []:
        for m in re.finditer(r"\$\s*([\d,]+)", line):
            digits = m.group(1).replace(",", "")
            if not digits:
                continue
            amount = int(digits)
            label = re.sub(r"\$\s*[\d,]+", " ", line)
            label = re.sub(r"\s+", " ", label).strip(" :-;,")
            s = label.lower()
            side = "rent" in s or "premises" in s or "product" in s or "completed" in s
            if occ is None and "occurrence" in s and not side:
                occ = amount
            elif agg is None and "aggregate" in s and not side:
                agg = amount
            else:
                other.append(f"{label}: ${amount:,}" if label else f"${amount:,}")
    return occ, agg, "; ".join(other) or None


def w9_class(checked, llc_class):
    s = (checked or "").lower()
    if not s:
        return None
    if "individual" in s or "sole" in s or "single-member" in s:
        return W9_CLASSES[0]
    if "limited liability" in s or s.startswith("llc"):
        c = (llc_class or "").strip().upper()[:1]
        return {"C": W9_CLASSES[5], "S": W9_CLASSES[6], "P": W9_CLASSES[7]}.get(c)
    if s.startswith("c corp") or s == "c corporation":
        return W9_CLASSES[1]
    if s.startswith("s corp") or s == "s corporation":
        return W9_CLASSES[2]
    if "partnership" in s:
        return W9_CLASSES[3]
    if "trust" in s or "estate" in s:
        return W9_CLASSES[4]
    return None


def tax_id(ssn, ein):
    """Returns (tax_id, 'SSN' | 'EIN' | None, problem or None)."""
    ssn_d = re.sub(r"\D", "", ssn or "")
    ein_d = re.sub(r"\D", "", ein or "")
    if ssn_d and ein_d:
        return None, None, "Both the SSN and EIN boxes have a number. Check which one applies."
    if ssn_d:
        if len(ssn_d) != 9:
            return None, "SSN", f"SSN printed as '{ssn}' is not 9 digits."
        return f"{ssn_d[:3]}-{ssn_d[3:5]}-{ssn_d[5:]}", "SSN", None
    if ein_d:
        if len(ein_d) != 9:
            return None, "EIN", f"EIN printed as '{ein}' is not 9 digits."
        return f"{ein_d[:2]}-{ein_d[2:]}", "EIN", None
    return None, None, UNREADABLE


def _squash(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def to_review(ex, pdf_text=None):
    """Extraction -> {'doc_type', 'subcontractor_name', 'records': [...], 'flags': {...}}.

    flags maps a field key ('subcontractor_name' or 'r0.expiration_date') to a reason."""
    flags = {}
    records = []
    text = _squash(pdf_text) if pdf_text else None

    def check(key, raw, value):
        """Blank -> flag. On a digital PDF, a value not in the text -> flag."""
        if value in (None, "", []):
            flags[key] = UNREADABLE if not raw else f"Printed as '{raw}', which could not be read as a value."
        elif text is not None and raw and _squash(raw) not in text:
            flags[key] = f"'{raw}' was not found in the document's text. Check it against the document."

    t = ex.kind
    if t == "insurance_certificate" and ex.insurance:
        ins = ex.insurance
        name = (ins.insured or "").strip() or None
        check("subcontractor_name", ins.insured, name)
        for i, p in enumerate(ins.policies):
            k = f"r{i}."
            rec = {"record_type": policy_category(p.type),
                   "carrier": (p.insurer or "").strip() or None,
                   "number": (p.number or "").strip() or None,
                   "effective_date": parse_date(p.eff),
                   "expiration_date": parse_date(p.exp)}
            check(k + "carrier", p.insurer, rec["carrier"])
            check(k + "number", p.number, rec["number"])
            check(k + "effective_date", p.eff, rec["effective_date"])
            check(k + "expiration_date", p.exp, rec["expiration_date"])
            if rec["record_type"] == "general_liability":
                occ, agg, other = gl_limits(p.limits)
                rec.update(each_occurrence=occ, general_aggregate=agg, other_limits=other)
                if occ is None:
                    flags[k + "each_occurrence"] = UNREADABLE
                if agg is None:
                    flags[k + "general_aggregate"] = UNREADABLE
            else:
                rec["coverage_amounts"] = dollars(p.limits)
                if not rec["coverage_amounts"]:
                    flags[k + "coverage_amounts"] = UNREADABLE
            records.append(rec)
        if not records:
            flags["records"] = "No policies could be read on this certificate."
    elif t in ("business_license", "certificate_of_incorporation") and ex.license:
        lic = ex.license
        name = (lic.name or "").strip() or None
        check("subcontractor_name", lic.name, name)
        rec = {"record_type": t,
               "issuing_authority": (lic.issuer or "").strip() or None,
               "number": (lic.number or "").strip() or None,
               "effective_date": parse_date(lic.eff),
               "expiration_date": parse_date(lic.exp)}
        check("r0.issuing_authority", lic.issuer, rec["issuing_authority"])
        check("r0.number", lic.number, rec["number"])
        check("r0.effective_date", lic.eff, rec["effective_date"])
        # A certificate of incorporation normally has no expiration; a license should.
        if lic.exp or t == "business_license":
            check("r0.expiration_date", lic.exp, rec["expiration_date"])
        records.append(rec)
    elif t == "w9" and ex.w9:
        w = ex.w9
        legal = (w.line1 or "").strip() or None
        business = (w.line2 or "").strip() or None
        name = business or legal
        tid, tid_type, problem = tax_id(w.ssn, w.ein)
        rec = {"record_type": "w9", "legal_name": legal, "business_name": business,
               "tax_classification": w9_class(w.box, w.llc),
               "tax_id": tid, "tax_id_type": tid_type,
               "signature_date": parse_date(w.signed)}
        check("r0.legal_name", w.line1, legal)
        if business:
            check("r0.business_name", w.line2, business)
        if rec["tax_classification"] is None:
            flags["r0.tax_classification"] = UNREADABLE
        if problem:
            flags["r0.tax_id"] = problem
        else:
            check("r0.tax_id", w.ssn or w.ein, tid)
        check("r0.signature_date", w.signed, rec["signature_date"])
        records.append(rec)
    else:
        t = "other"
        name = None
    return {"doc_type": t, "subcontractor_name": name, "records": records, "flags": flags}
