"""Build the mock document set and its answer key.

Every company, person, policy, license, and tax ID here is made up. Tax IDs
use number ranges that are never issued (SSN area 000; unassigned EIN prefixes).
The certificate layouts are lookalikes, not the ACORD 25 form.

Output:
  mock_data/documents/   20 subcontractor documents, plus a receipt (E4) and a .docx (R2)
  mock_data/answer_key.json

Run:  .venv/bin/python mock_data/make_mock_data.py [output folder]
"""
import json
import random
import sys
import zipfile
from pathlib import Path

import pillow_heif
import pymupdf
from PIL import Image, ImageEnhance, ImageFilter

pillow_heif.register_heif_opener()

HERE = Path(__file__).parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE  # another folder, to build without overwriting
DOCS = OUT / "documents"
HOLDER = "Sample General Contractor LLC, 500 Commerce Way, Brentwood TN 37027"
FOOTER = "MOCK DOCUMENT - fictitious names and numbers, made for software testing only."


# ---------------------------------------------------------------- helpers

def iso(mdy):
    """'03/01/2027' -> '2027-03-01'; None stays None."""
    if mdy is None:
        return None
    m, d, y = mdy.split("/")
    return f"{y}-{m}-{d}"


def dollars(lines):
    out = []
    for line in lines:
        if "$" in line:
            out.append(int(line.split("$")[1].split()[0].replace(",", "")))
    return out


class Page:
    """Thin wrapper over a PyMuPDF page for drawing text and boxes."""

    def __init__(self, width=612, height=792):
        self.doc = pymupdf.open()
        self.page = self.doc.new_page(width=width, height=height)

    def text(self, x, y, s, size=10, font="helv"):
        self.page.insert_text((x, y), s, fontsize=size, fontname=font)

    def center(self, y, s, size=10, font="helv"):
        w = pymupdf.get_text_length(s, fontname=font, fontsize=size)
        self.text((self.page.rect.width - w) / 2, y, s, size, font)

    def rect(self, x0, y0, x1, y1, width=0.8, fill=None):
        self.page.draw_rect(pymupdf.Rect(x0, y0, x1, y1), width=width,
                            color=(0, 0, 0), fill=fill)

    def line(self, x0, y0, x1, y1, width=0.4):
        self.page.draw_line((x0, y0), (x1, y1), width=width)

    def footer(self):
        self.center(self.page.rect.height - 24, FOOTER, 7, "heit")

    def save_pdf(self, path):
        self.footer()
        self.doc.save(path)

    def to_image(self, dpi=150):
        self.footer()
        pix = self.page.get_pixmap(dpi=dpi)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


# ---------------------------------------------------------------- degradations

def as_scan(img, seed, angle=1.2):
    """Flatbed-scanner look: grayscale, slightly crooked, soft, speckled."""
    rnd = random.Random(seed)
    img = img.convert("L")
    img = img.rotate(rnd.choice([-1, 1]) * angle, expand=True, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(0.7))
    noise = Image.effect_noise(img.size, 28)
    img = Image.blend(img, noise, 0.10)
    img = ImageEnhance.Contrast(img).enhance(0.85)
    return img.convert("RGB")


def as_photo(img, seed, angle=2.5):
    """Phone-photo look: printout on a desk, tilted, uneven light, JPEG mush."""
    rnd = random.Random(seed)
    img = img.rotate(rnd.choice([-1, 1]) * angle, expand=True, fillcolor=(120, 110, 95))
    img = img.filter(ImageFilter.GaussianBlur(1.0))
    # smooth light falloff: rotate an oversized gradient, then crop to the image
    big = Image.linear_gradient("L").resize((img.width * 2, img.height * 2))
    big = big.rotate(rnd.randint(20, 70))
    shade = big.crop((img.width // 2, img.height // 2, img.width * 3 // 2, img.height * 3 // 2))
    shade = shade.point(lambda v: 90 + v * 165 // 255)  # never fully dark
    dark = ImageEnhance.Brightness(img).enhance(0.65)
    img = Image.composite(img, dark, shade)
    img = ImageEnhance.Color(img).enhance(0.6)
    return img.resize((int(img.width * 0.8), int(img.height * 0.8)))


# ---------------------------------------------------------------- document drawings

def draw_coi_table(d, blackout=()):
    """Certificate of liability insurance, table layout.
    blackout: indexes of policies whose expiration date is covered in black."""
    p = Page()
    p.center(50, "CERTIFICATE OF LIABILITY INSURANCE", 15, "hebo")
    p.center(68, f"Date issued: {d['issued']}", 9)
    p.text(40, 88, "This certificate is issued as a matter of information only and confers no rights "
           "upon the certificate holder.", 7, "heit")
    y = 98
    p.rect(40, y, 572, y + 70)
    p.text(50, y + 15, "PRODUCER", 8, "hebo")
    p.text(50, y + 30, d["producer"], 10)
    p.text(320, y + 15, "INSURED", 8, "hebo")
    p.text(320, y + 30, d["insured"], 10)
    p.text(320, y + 45, d["insured_addr"], 9)
    y += 85
    p.text(50, y, "INSURER(S) AFFORDING COVERAGE", 8, "hebo")
    for letter, carrier in d["insurers"].items():
        y += 14
        p.text(60, y, f"INSURER {letter}: {carrier}", 9)
    y += 25
    cols = [45, 68, 215, 310, 380, 450]
    p.rect(40, y - 12, 572, y + 6)
    for x, h in zip(cols, ["LTR", "TYPE OF INSURANCE", "POLICY NUMBER", "EFF DATE", "EXP DATE", "LIMITS"]):
        p.text(x, y, h, 8, "hebo")
    for i, pol in enumerate(d["policies"]):
        y += 22
        p.text(cols[0], y, pol["ltr"], 9)
        p.text(cols[1], y, pol["label"], 9)
        p.text(cols[2], y, pol["number"], 9)
        p.text(cols[3], y, pol["eff"], 9)
        p.text(cols[4], y, pol["exp"], 9)
        if i in blackout:
            p.rect(cols[4] - 4, y - 11, cols[4] + 60, y + 4, width=0, fill=(0, 0, 0))
        for j, lim in enumerate(pol["limits"]):
            p.text(cols[5], y + j * 12, lim, 8)
        y += 12 * max(0, len(pol["limits"]) - 1)
        p.line(40, y + 8, 572, y + 8)
    y += 40
    p.text(50, y, "CERTIFICATE HOLDER", 8, "hebo")
    p.text(50, y + 14, HOLDER, 9)
    p.text(50, y + 40, "CANCELLATION: Should any of the above policies be cancelled before the expiration "
           "date, notice will be delivered per policy provisions.", 7, "heit")
    p.text(370, y + 75, "AUTHORIZED REPRESENTATIVE", 8, "hebo")
    p.text(370, y + 92, d["rep"], 12, "tiit")
    return p


def draw_coi_letter(d):
    """Evidence of insurance written as a letter from the agency (non-standard form)."""
    p = Page()
    p.text(60, 60, d["producer"], 13, "hebo")
    p.text(60, 76, d["producer_addr"], 9)
    p.text(60, 120, d["issued_long"], 10)
    p.text(60, 145, "To: " + HOLDER, 10)
    p.text(60, 180, "RE: EVIDENCE OF INSURANCE", 11, "hebo")
    p.text(60, 205, "This letter confirms that the coverage below is in force for our named insured:", 10)
    p.text(80, 225, d["insured"], 11, "hebo")
    p.text(80, 240, d["insured_addr"], 10)
    y = 275
    for pol in d["policies"]:
        p.text(60, y, pol["label"], 11, "hebo")
        p.text(80, y + 16, f"Insurer: {d['insurers'][pol['ltr']]}", 10)
        p.text(80, y + 31, f"Policy number: {pol['number']}", 10)
        p.text(80, y + 46, f"Policy period: {pol['eff']} to {pol['exp']}", 10)
        p.text(80, y + 61, "Limits: " + "; ".join(pol["limits"]), 10)
        y += 90
    p.text(60, y + 10, "Please contact our office with any questions about this coverage.", 10)
    p.text(60, y + 50, "Sincerely,", 10)
    p.text(60, y + 75, d["rep"], 14, "tiit")
    p.text(60, y + 92, d["rep_title"], 9)
    return p


def draw_license(d):
    p = Page()
    p.rect(30, 30, 582, 520, width=2.5)
    p.rect(38, 38, 574, 512, width=0.6)
    p.center(80, d["authority"].upper(), 13, "hebo")
    p.center(100, d["office"], 10)
    p.center(150, d["title"], 22, "tibo")
    p.center(195, "This certifies that", 11, "tiit")
    p.center(225, d["name"], 18, "hebo")
    p.center(245, d["addr"], 10)
    p.center(275, "is licensed to conduct the business described below within this jurisdiction,", 10)
    p.center(290, "subject to all applicable ordinances.", 10)
    y = 330
    for label, val in [("License Number", d["number"]), ("Classification", d["classification"]),
                       ("Issue Date", d["eff"]), ("Expiration Date", d["exp"])]:
        p.text(140, y, label + ":", 11, "hebo")
        p.text(280, y, val, 11)
        y += 24
    p.text(350, 480, "Licensing Official", 9)
    p.line(330, 465, 520, 465, 0.6)
    p.text(80, 480, "POST IN A CONSPICUOUS PLACE", 8, "hebo")
    return p


def draw_incorporation(d):
    p = Page()
    p.rect(30, 30, 582, 700, width=2)
    p.center(80, d["authority"].upper(), 14, "hebo")
    p.center(98, d["office"], 10)
    p.center(160, "CERTIFICATE OF INCORPORATION", 20, "tibo")
    lines = [
        "The undersigned, as the official charged with the filing of corporate records,",
        "hereby certifies that the charter of the corporation named below was filed in",
        "this office and that the corporation is duly incorporated under the laws of this State.",
    ]
    y = 210
    for line in lines:
        p.center(y, line, 10)
        y += 16
    p.center(285, d["name"], 18, "hebo")
    y = 340
    for label, val in [("Control Number", d["number"]), ("Date of Incorporation", d["eff"]),
                       ("Entity Type", "For-profit corporation"), ("Duration", "Perpetual"),
                       ("Principal Office", d["addr"])]:
        p.text(130, y, label + ":", 11, "hebo")
        p.text(290, y, val, 11)
        y += 24
    p.text(130, 520, f"Witness my hand and seal of office on {d['eff']}.", 10, "tiit")
    p.line(330, 600, 520, 600, 0.6)
    p.text(375, 615, "Secretary of State", 9)
    return p


W9_CLASSES = [
    "Individual/sole proprietor or single-member LLC",
    "C corporation",
    "S corporation",
    "Partnership",
    "Trust/estate",
    "Limited liability company (enter tax class C, S, or P)",
]


def draw_w9(d):
    """Lookalike of a taxpayer ID request form. Checked box is a printed 'X'."""
    p = Page()
    p.text(40, 50, "Form W-9 (mock)", 9, "hebo")
    p.center(55, "Request for Taxpayer Identification Number and Certification", 13, "hebo")
    p.center(72, "Give form to the requester. Do not send to the tax authority.", 8, "heit")
    p.line(40, 82, 572, 82, 1)
    p.text(40, 100, "1  Name of entity/individual (as shown on your income tax return)", 8)
    p.text(55, 116, d["legal_name"], 11)
    p.line(40, 122, 572, 122)
    p.text(40, 138, "2  Business name/disregarded entity name, if different from above", 8)
    p.text(55, 154, d["business_name"] or "", 11)
    p.line(40, 160, 572, 160)
    p.text(40, 176, "3  Federal tax classification. Check only ONE of the following boxes.", 8)
    y = 194
    for c in W9_CLASSES:
        p.rect(55, y - 9, 65, y + 1, width=0.6)
        if c == d["class_box"]:
            p.text(56.5, y - 0.5, "X", 10, "hebo")
        label = c
        if c.startswith("Limited") and d.get("llc_class"):
            label = c + "   Tax class: " + d["llc_class"]
        p.text(72, y, label, 9)
        y += 15
    p.line(40, y, 572, y)
    p.text(40, y + 16, "4  Address (number, street, city, state, ZIP)", 8)
    p.text(55, y + 32, d["addr"], 10)
    y += 50
    p.text(40, y, "Part I   Taxpayer Identification Number (TIN)", 10, "hebo")
    p.text(40, y + 18, "Social security number", 8)
    p.rect(40, y + 22, 200, y + 42, width=0.6)
    p.text(300, y + 18, "Employer identification number", 8)
    p.rect(300, y + 22, 460, y + 42, width=0.6)
    if d["tin_type"] == "SSN":
        p.text(55, y + 37, d["tin"], 12, "cour")
    else:
        p.text(315, y + 37, d["tin"], 12, "cour")
    p.text(230, y + 37, "or", 9, "heit")
    y += 70
    p.text(40, y, "Part II   Certification", 10, "hebo")
    p.text(40, y + 16, "Under penalties of perjury, I certify that the number shown on this form is my correct "
           "taxpayer identification number.", 7)
    y += 50
    p.text(40, y, "Sign Here", 9, "hebo")
    p.text(100, y, "Signature of U.S. person:", 8)
    p.text(200, y - 2, d["signer"], 15, "tiit")
    p.line(195, y + 4, 400, y + 4, 0.6)
    p.text(420, y, "Date:", 8)
    p.text(448, y, d["signed"], 10)
    p.line(445, y + 4, 540, y + 4, 0.6)
    return p


def draw_receipt():
    p = Page(width=260, height=520)
    lines = [("THE RUSTY SKILLET DINER", 12, "cobo"), ("221 Main St, Franklin TN", 8, "cour"),
             ("Table 7   Server: Dee", 8, "cour"), ("11/14/2026  12:41 PM", 8, "cour"), ("", 8, "cour"),
             ("2  Meat & Three        $27.98", 9, "cour"), ("1  Fried Green Tom.     $8.50", 9, "cour"),
             ("3  Sweet Tea            $8.97", 9, "cour"), ("1  Chess Pie            $6.25", 9, "cour"),
             ("", 8, "cour"), ("   Subtotal            $51.70", 9, "cour"),
             ("   Tax 9.75%            $5.04", 9, "cour"), ("   TOTAL               $56.74", 10, "cobo"),
             ("", 8, "cour"), ("VISA ****0000", 8, "cour"), ("Thank you! Come again!", 9, "cobo")]
    y = 40
    for s, size, font in lines:
        p.center(y, s, size, font)
        y += size + 8
    return p


# ---------------------------------------------------------------- the data set

def coi(issued, producer, insured, addr, insurers, policies, rep="J. Abernathy"):
    return {"issued": issued, "producer": producer, "insured": insured, "insured_addr": addr,
            "insurers": insurers, "policies": policies, "rep": rep}


def pol(ltr, kind, label, number, eff, exp, limits):
    return {"ltr": ltr, "kind": kind, "label": label, "number": number,
            "eff": eff, "exp": exp, "limits": limits}


GL = "Commercial General Liability"
WC = "Workers Compensation"
AU = "Automobile Liability"
GL_LIM = ["Each Occurrence $1,000,000", "General Aggregate $2,000,000"]
# The full set of GL limits a real certificate lists. Rented premises is "each occurrence"
# and products-completed ops is an aggregate, but neither is the main limit: both are "other".
GL_LIM_FULL = ["Each Occurrence $1,000,000", "Rented Prem (Ea occurrence) $100,000",
               "Med Exp (Any one person) $5,000", "Personal & Adv Injury $1,000,000",
               "General Aggregate $2,000,000", "Products - Comp/Op Agg $2,000,000"]


def gl_key(limits):
    """Answer key for GL limits, from how the mock lines are written."""
    occ = agg = None
    other = []
    for line in limits:
        label, amount = line.split("$")[0].strip(), int(line.split("$")[1].split()[0].replace(",", ""))
        if not label:  # letter style: "$1,000,000 each occurrence"
            label = line.split(None, 1)[1]
        if label.lower() in ("each occurrence",):
            occ = amount
        elif label.lower() in ("general aggregate", "aggregate"):
            agg = amount
        else:
            other.append(f"{label}: ${amount:,}")
    return {"each_occurrence": occ, "general_aggregate": agg, "other_limits": "; ".join(other) or None}


def build():
    """Returns a list of (filename, kind, drawing, finish, key)."""
    items = []

    def add(fname, kind, page, key, finish=None):
        items.append((fname, kind, page, finish, key))

    def coi_key(d, blackout=()):
        return {"doc_type": "insurance_certificate", "subcontractor_name": d["insured"],
                "policies": [{"policy_type": p["kind"], "carrier": d["insurers"][p["ltr"]],
                              "policy_number": p["number"],
                              **(gl_key(p["limits"]) if p["kind"] == "general_liability"
                                 else {"coverage_amounts": dollars(p["limits"])}),
                              "effective_date": iso(p["eff"]),
                              "expiration_date": None if i in blackout else iso(p["exp"])}
                             for i, p in enumerate(d["policies"])]}

    def lic_key(d, doc_type):
        return {"doc_type": doc_type, "subcontractor_name": d["name"], "issuing_authority": d["authority"],
                "document_type": doc_type, "document_number": d["number"],
                "effective_date": iso(d["eff"]), "expiration_date": iso(d.get("exp"))}

    def w9_key(d, classification):
        return {"doc_type": "w9", "legal_name": d["legal_name"], "business_name": d["business_name"],
                "tax_classification": classification, "tax_id": d["tin"], "tax_id_type": d["tin_type"],
                "signature_date": iso(d["signed"])}

    # 1. Woolley Plumbing LLC - the spec's example. Fully covered.
    d = coi("02/20/2026", "Harpeth Valley Insurance Group, Franklin TN", "Woolley Plumbing LLC",
            "1200 Riverside Dr, Nashville TN 37206",
            {"A": "Cumberland Mutual Casualty Co.", "B": "Tri-State Workers Indemnity Co."},
            [pol("A", "general_liability", GL, "GL-1234", "03/01/2026", "03/01/2027", GL_LIM),
             pol("B", "workers_comp", WC, "WC-5678", "01/15/2026", "01/15/2027", ["E.L. Each Accident $500,000"])])
    add("01_woolley_plumbing_coi.pdf", "clean", draw_coi_table(d), coi_key(d))
    d = {"legal_name": "Woolley Plumbing LLC", "business_name": None, "class_box": W9_CLASSES[5],
         "llc_class": "P", "addr": "1200 Riverside Dr, Nashville TN 37206", "tin_type": "EIN",
         "tin": "07-4418230", "signer": "Dale Woolley", "signed": "02/18/2026"}
    add("02_woolley_plumbing_w9.pdf", "clean", draw_w9(d), w9_key(d, "LLC - partnership"))
    d = {"authority": "Metropolitan Government of Nashville and Davidson County", "office": "Business License Office",
         "title": "Business License", "name": "Woolley Plumbing LLC", "addr": "1200 Riverside Dr, Nashville TN 37206",
         "number": "BTL-2026-018342", "classification": "Contractor - Plumbing", "eff": "01/02/2026", "exp": "12/31/2026"}
    add("03_woolley_plumbing_license.pdf", "clean", draw_license(d), lic_key(d, "business_license"))

    # 2. Redbud Electric Inc. Fully covered; W-9 is a phone photo.
    d = coi("04/28/2026", "Harpeth Valley Insurance Group, Franklin TN", "Redbud Electric Inc",
            "418 Mill Creek Rd, Nashville TN 37211",
            {"A": "Cumberland Mutual Casualty Co.", "B": "Tri-State Workers Indemnity Co."},
            [pol("A", "general_liability", GL, "CGL-4471902", "05/01/2026", "05/01/2027", GL_LIM_FULL),
             pol("B", "workers_comp", WC, "WC-88123-26", "05/01/2026", "05/01/2027", ["E.L. Each Accident $500,000"])])
    add("04_redbud_electric_coi.pdf", "clean", draw_coi_table(d), coi_key(d))
    d = {"legal_name": "Redbud Electric Inc", "business_name": None, "class_box": W9_CLASSES[2],
         "addr": "418 Mill Creek Rd, Nashville TN 37211", "tin_type": "EIN", "tin": "17-2093381",
         "signer": "Alana Reyes", "signed": "04/22/2026"}
    add("05_redbud_electric_w9_photo.jpg", "photo", draw_w9(d), w9_key(d, "S corporation"),
        lambda im: as_photo(im, 5))
    d = {"authority": "State of Tennessee", "office": "Department of State, Division of Business Services",
         "name": "Redbud Electric Inc", "addr": "418 Mill Creek Rd, Nashville TN 37211",
         "number": "001284733", "eff": "08/14/2019"}
    add("06_redbud_electric_incorporation.pdf", "clean", draw_incorporation(d),
        lic_key(d, "certificate_of_incorporation"))

    # 3. Stone Hollow Masonry Inc. GL + WC + auto on one certificate (T1, E2).
    d = coi("10/03/2026", "Ridgeline Risk Partners, Murfreesboro TN", "Stone Hollow Masonry Inc",
            "77 Quarry Ln, Lebanon TN 37087",
            {"A": "Highland Plains Insurance Co.", "B": "Volunteer State Comp Fund"},
            [pol("A", "general_liability", GL, "HPG-2209-551", "06/30/2026", "06/30/2027",
                 ["Each Occurrence $2,000,000", "General Aggregate $4,000,000"]),
             pol("B", "workers_comp", WC, "VSC-104387", "09/01/2026", "09/01/2027", ["E.L. Each Accident $1,000,000"]),
             pol("A", "auto", AU, "HPA-7781-020", "06/30/2026", "06/30/2027", ["Combined Single Limit", "$1,000,000"])],
            rep="M. Ostrowski")
    add("07_stone_hollow_coi_gl_wc_auto.pdf", "clean", draw_coi_table(d), coi_key(d))
    d = {"legal_name": "Stone Hollow Masonry Inc", "business_name": None, "class_box": W9_CLASSES[1],
         "addr": "77 Quarry Ln, Lebanon TN 37087", "tin_type": "EIN", "tin": "28-6610457",
         "signer": "Gus Petrakis", "signed": "07/09/2026"}
    add("08_stone_hollow_w9.pdf", "clean", draw_w9(d), w9_key(d, "C corporation"))
    d = {"authority": "State of Tennessee", "office": "Department of State, Division of Business Services",
         "name": "Stone Hollow Masonry Inc", "addr": "77 Quarry Ln, Lebanon TN 37087",
         "number": "000938112", "eff": "03/03/2015"}
    add("09_stone_hollow_incorporation_scan.png", "scan", draw_incorporation(d),
        lic_key(d, "certificate_of_incorporation"), lambda im: as_scan(im, 9))

    # 4. Bluebird Drywall LLC. GL only: missing workers' comp (T3).
    d = coi("08/12/2026", "Brentwood Commercial Insurance, Brentwood TN", "Bluebird Drywall LLC",
            "2310 Nolensville Pike, Nashville TN 37211",
            {"A": "Brentwood Specialty Insurance Co."},
            [pol("A", "general_liability", GL, "BSI-GL-60231", "08/15/2026", "08/15/2027",
                 GL_LIM + ["Med Exp (Any one person) $10,000"])],
            rep="K. Whitfield")
    add("10_bluebird_drywall_coi_gl_only.pdf", "clean", draw_coi_table(d), coi_key(d))
    d = {"authority": "City of Franklin", "office": "Revenue Office", "title": "Business License",
         "name": "Bluebird Drywall LLC", "addr": "2310 Nolensville Pike, Nashville TN 37211",
         "number": "BL-24-07719", "classification": "Contractor - Drywall", "eff": "07/01/2026", "exp": "06/30/2027"}
    add("11_bluebird_drywall_license_photo.jpg", "photo", draw_license(d), lic_key(d, "business_license"),
        lambda im: as_photo(im, 11))
    d = {"legal_name": "Marcus Bell", "business_name": "Bluebird Drywall LLC", "class_box": W9_CLASSES[0],
         "addr": "2310 Nolensville Pike, Nashville TN 37211", "tin_type": "EIN", "tin": "49-3307126",
         "signer": "Marcus Bell", "signed": "08/10/2026"}
    add("12_bluebird_drywall_w9.pdf", "clean", draw_w9(d), w9_key(d, "Individual/sole proprietor or single-member LLC"))

    # 5. Cedar Ridge Roofing LLC. Expired certificate, then its renewal (T3, T5, N1).
    ins = {"A": "Middle Tennessee Builders Mutual", "B": "Tri-State Workers Indemnity Co."}
    d = coi("06/25/2025", "Harpeth Valley Insurance Group, Franklin TN", "Cedar Ridge Roofing LLC",
            "950 Old Hickory Blvd, Brentwood TN 37027", ins,
            [pol("A", "general_liability", GL, "MTB-GL-25-118", "06/30/2025", "06/30/2026", GL_LIM),
             pol("B", "workers_comp", WC, "WCB-55102", "06/30/2025", "06/30/2026", ["E.L. Each Accident $500,000"])])
    add("13_cedar_ridge_coi_2025_expired.pdf", "clean", draw_coi_table(d), coi_key(d))
    d = coi("06/26/2026", "Harpeth Valley Insurance Group, Franklin TN", "Cedar Ridge Roofing LLC",
            "950 Old Hickory Blvd, Brentwood TN 37027", ins,
            [pol("A", "general_liability", GL, "MTB-GL-26-204", "06/30/2026", "06/30/2027", GL_LIM),
             pol("B", "workers_comp", WC, "WCB-61877", "06/30/2026", "06/30/2027", ["E.L. Each Accident $500,000"])])
    add("14_cedar_ridge_coi_2026_renewal_scan.jpg", "scan", draw_coi_table(d), coi_key(d),
        lambda im: as_scan(im, 14, angle=1.8))

    # 6. Henry Delgado dba Delgado Painting. Sole proprietor, SSN W-9, letter-style certificate.
    d = {"legal_name": "Henry Delgado", "business_name": "Delgado Painting", "class_box": W9_CLASSES[0],
         "addr": "14 Elm St, Murfreesboro TN 37130", "tin_type": "SSN", "tin": "000-48-2291",
         "signer": "Henry Delgado", "signed": "09/03/2026"}
    add("15_delgado_painting_w9_ssn.pdf", "clean", draw_w9(d), w9_key(d, "Individual/sole proprietor or single-member LLC"))
    d = {"authority": "City of Murfreesboro", "office": "Finance Department", "title": "Business License",
         "name": "Henry Delgado dba Delgado Painting", "addr": "14 Elm St, Murfreesboro TN 37130",
         "number": "MB-2026-3381", "classification": "Contractor - Painting", "eff": "03/15/2026", "exp": "03/14/2027"}
    add("16_delgado_painting_license_scan.png", "scan", draw_license(d), lic_key(d, "business_license"),
        lambda im: as_scan(im, 16))
    d = {"producer": "Rutherford Insurance Associates", "producer_addr": "88 Broad St, Murfreesboro TN 37130",
         "issued_long": "April 2, 2026", "insured": "Henry Delgado dba Delgado Painting",
         "insured_addr": "14 Elm St, Murfreesboro TN 37130",
         "insurers": {"A": "Stones River Casualty Co.", "B": "Volunteer State Comp Fund"},
         "policies": [pol("A", "general_liability", "General Liability", "RIA-30418-GL", "04/01/2026", "04/01/2027",
                          ["$1,000,000 each occurrence", "$2,000,000 aggregate"]),
                      pol("B", "workers_comp", "Workers Compensation", "TNWC-0099812", "04/01/2026", "04/01/2027",
                          ["$500,000 each accident"])],
         "rep": "Dana Whitlow", "rep_title": "Account Manager"}
    add("17_delgado_painting_coi_letter_photo.heic", "photo", draw_coi_letter(d), coi_key(d),
        lambda im: as_photo(im, 17, angle=3.0))

    # 7. Pine Hill HVAC Inc. GL expiration date blacked out on a scan (N2, T4).
    d = coi("09/24/2026", "Ridgeline Risk Partners, Murfreesboro TN", "Pine Hill HVAC Inc",
            "3 Industrial Ct, Smyrna TN 37167",
            {"A": "Cumberland Mutual Casualty Co.", "B": "Volunteer State Comp Fund"},
            [pol("A", "general_liability", GL, "PHH-GL-77310", "10/01/2026", "10/01/2027", GL_LIM),
             pol("B", "workers_comp", WC, "PHH-WC-77311", "10/01/2026", "10/01/2027", ["E.L. Each Accident $1,000,000"])],
            rep="M. Ostrowski")
    add("18_pine_hill_coi_blacked_out_scan.jpg", "scan", draw_coi_table(d, blackout=(0,)),
        coi_key(d, blackout=(0,)), lambda im: as_scan(im, 18))
    d = {"legal_name": "Pine Hill HVAC Inc", "business_name": None, "class_box": W9_CLASSES[2],
         "addr": "3 Industrial Ct, Smyrna TN 37167", "tin_type": "EIN", "tin": "69-1450093",
         "signer": "Rosa Kim", "signed": "09/28/2026"}
    add("19_pine_hill_w9.pdf", "clean", draw_w9(d), w9_key(d, "S corporation"))
    d = {"authority": "State of Tennessee", "office": "Department of State, Division of Business Services",
         "name": "Pine Hill HVAC Inc", "addr": "3 Industrial Ct, Smyrna TN 37167",
         "number": "001502276", "eff": "11/02/2021"}
    add("20_pine_hill_incorporation.pdf", "clean", draw_incorporation(d), lic_key(d, "certificate_of_incorporation"))

    # E4: not one of the four types.
    add("21_restaurant_receipt_photo.jpg", "photo", draw_receipt(), {"doc_type": "not_supported"},
        lambda im: as_photo(im, 21, angle=4.0))
    return items


def write_docx(path):
    """Smallest valid .docx, for the R2 'wrong file type is rejected' check."""
    ct = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/'
          'content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
          'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName='
          '"/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.'
          'document.main+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
            'officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    body = ('<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
            'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Mock subcontractor notes. Not a supported '
            'upload type.</w:t></w:r></w:p></w:body></w:document>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", body)


def main():
    DOCS.mkdir(exist_ok=True)
    for old in DOCS.iterdir():
        old.unlink()
    key = []
    for fname, kind, page, finish, k in build():
        path = DOCS / fname
        if fname.endswith(".pdf"):
            page.save_pdf(path)
        else:
            img = finish(page.to_image())
            if fname.endswith(".heic"):
                img.save(path, quality=70)
            elif fname.endswith(".png"):
                img.save(path)
            else:
                img.save(path, "JPEG", quality=60 if kind == "photo" else 75)
        key.append({"file": fname, "kind": kind, **k})
    write_docx(DOCS / "22_subcontractor_notes.docx")
    key.append({"file": "22_subcontractor_notes.docx", "kind": "clean", "doc_type": "unsupported_file_type"})
    (OUT / "answer_key.json").write_text(json.dumps(key, indent=2) + "\n")
    print(f"wrote {len(key)} files to {DOCS}")


if __name__ == "__main__":
    main()
