"""Build the two day-one test documents.

1. clean_coi.pdf  - a digital certificate of insurance (lookalike, not ACORD 25)
2. photo_coi.jpg  - a different COI, printed-and-photographed look: tilted,
                    blurred, uneven light, JPEG noise.

All companies are made up. The answer key is written to answer_key.json.
"""
import json
import random
from pathlib import Path

import pymupdf as fitz
from PIL import Image, ImageEnhance, ImageFilter

HERE = Path(__file__).parent
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)


def coi_pdf(path, d):
    """Draw a simple one-page certificate of insurance."""
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    y = 50

    def text(x, y, s, size=10, bold=False):
        page.insert_text((x, y), s, fontsize=size,
                         fontname="helv" if not bold else "hebo")

    text(160, y, "CERTIFICATE OF LIABILITY INSURANCE", 15, True)
    y += 20
    text(220, y, f"Date issued: {d['issued']}", 9)
    y += 25
    page.draw_rect(fitz.Rect(40, y, 572, y + 70), width=0.8)
    text(50, y + 15, "PRODUCER", 8, True)
    text(50, y + 30, d["producer"], 10)
    text(320, y + 15, "INSURED", 8, True)
    text(320, y + 30, d["insured"], 10)
    text(320, y + 45, d["insured_addr"], 9)
    y += 85
    text(50, y, "INSURER(S) AFFORDING COVERAGE", 8, True)
    for letter, carrier in d["insurers"].items():
        y += 14
        text(60, y, f"INSURER {letter}: {carrier}", 9)
    y += 25
    cols = [45, 68, 215, 310, 380, 450]
    heads = ["LTR", "TYPE OF INSURANCE", "POLICY NUMBER", "EFF DATE", "EXP DATE", "LIMITS"]
    page.draw_rect(fitz.Rect(40, y - 12, 572, y + 6), width=0.8)
    for x, h in zip(cols, heads):
        text(x, y, h, 8, True)
    for p in d["policies"]:
        y += 22
        text(cols[0], y, p["ltr"], 9)
        text(cols[1], y, p["type_label"], 9)
        text(cols[2], y, p["number"], 9)
        text(cols[3], y, p["effective"], 9)
        text(cols[4], y, p["expiration"], 9)
        for i, lim in enumerate(p["limit_lines"]):
            text(cols[5], y + i * 12, lim, 8)
        y += 12 * max(0, len(p["limit_lines"]) - 1)
        page.draw_line((40, y + 8), (572, y + 8), width=0.4)
    y += 40
    text(50, y, "CERTIFICATE HOLDER", 8, True)
    text(50, y + 14, d["holder"], 10)
    text(320, y, "AUTHORIZED REPRESENTATIVE", 8, True)
    text(320, y + 14, d["rep"], 10)
    doc.save(path)
    doc.close()


CLEAN = {
    "issued": "11/12/2026",
    "producer": "Harbor Point Insurance Agency, Franklin TN",
    "insured": "Redbud Electric LLC",
    "insured_addr": "418 Mill Creek Rd, Nashville TN 37211",
    "insurers": {"A": "Cumberland Mutual Casualty Co.",
                 "B": "Tri-State Workers Indemnity Co."},
    "policies": [
        {"ltr": "A", "type_label": "Commercial General Liability",
         "number": "CGL-4471902", "effective": "03/01/2026",
         "expiration": "03/01/2027",
         "limit_lines": ["Each Occurrence $1,000,000",
                         "General Aggregate $2,000,000"]},
        {"ltr": "B", "type_label": "Workers Compensation",
         "number": "WC-88123-26", "effective": "01/15/2026",
         "expiration": "01/15/2027",
         "limit_lines": ["E.L. Each Accident $500,000"]},
    ],
    "holder": "Sample General Contractor LLC, Brentwood TN",
    "rep": "J. Abernathy",
}

PHOTO = {
    "issued": "10/03/2026",
    "producer": "Ridgeline Risk Partners, Murfreesboro TN",
    "insured": "Stone Hollow Masonry Inc",
    "insured_addr": "77 Quarry Ln, Lebanon TN 37087",
    "insurers": {"A": "Highland Plains Insurance Co.",
                 "B": "Volunteer State Comp Fund"},
    "policies": [
        {"ltr": "A", "type_label": "Commercial General Liability",
         "number": "HPG-2209-551", "effective": "06/30/2026",
         "expiration": "06/30/2027",
         "limit_lines": ["Each Occurrence $2,000,000",
                         "General Aggregate $4,000,000"]},
        {"ltr": "B", "type_label": "Workers Compensation",
         "number": "VSC-104387", "effective": "09/01/2026",
         "expiration": "09/01/2027",
         "limit_lines": ["E.L. Each Accident $1,000,000"]},
    ],
    "holder": "Sample General Contractor LLC, Brentwood TN",
    "rep": "M. Ostrowski",
}


def to_photo(pdf_path, jpg_path, seed=7):
    """Render the PDF and make it look like a phone photo of a printout."""
    random.seed(seed)
    doc = fitz.open(pdf_path)
    pix = doc[0].get_pixmap(dpi=150)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    doc.close()
    img = img.rotate(-2.5, expand=True, fillcolor=(120, 110, 95))  # tilted on a desk
    img = img.filter(ImageFilter.GaussianBlur(1.1))
    # uneven light: darken toward one corner
    shade = Image.linear_gradient("L").rotate(35, expand=False).resize(img.size)
    dark = ImageEnhance.Brightness(img).enhance(0.72)
    img = Image.composite(img, dark, shade)
    img = ImageEnhance.Color(img).enhance(0.6)
    img = img.resize((int(img.width * 0.8), int(img.height * 0.8)))
    img.save(jpg_path, "JPEG", quality=55)


def key(d, source):
    def iso(s):
        m, dd, yy = s.split("/")
        return f"{yy}-{m}-{dd}"
    pols = []
    for p in d["policies"]:
        ptype = "general_liability" if "General" in p["type_label"] else "workers_comp"
        amounts = []
        for line in p["limit_lines"]:
            amounts.append(int(line.split("$")[1].replace(",", "")))
        pols.append({"policy_type": ptype,
                     "carrier": d["insurers"][p["ltr"]],
                     "policy_number": p["number"],
                     "coverage_amounts": amounts,
                     "effective_date": iso(p["effective"]),
                     "expiration_date": iso(p["expiration"])})
    return {"file": source, "doc_type": "insurance_certificate",
            "subcontractor_name": d["insured"], "policies": pols}


if __name__ == "__main__":
    coi_pdf(OUT / "clean_coi.pdf", CLEAN)
    coi_pdf(OUT / "_photo_src.pdf", PHOTO)
    to_photo(OUT / "_photo_src.pdf", OUT / "photo_coi.jpg")
    (OUT / "_photo_src.pdf").unlink()
    answer = [key(CLEAN, "clean_coi.pdf"), key(PHOTO, "photo_coi.jpg")]
    (OUT / "answer_key.json").write_text(json.dumps(answer, indent=2))
    print("wrote", sorted(p.name for p in OUT.iterdir()))
