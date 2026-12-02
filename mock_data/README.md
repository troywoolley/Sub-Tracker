# Mock data

Every company, person, policy, license number, and tax ID in this folder is made
up. Tax IDs use ranges that are never issued (SSN area 000, unassigned EIN
prefixes). Certificates are lookalikes, not the ACORD 25 form. Each document
carries a "MOCK DOCUMENT" footer.

Rebuild with `.venv/bin/python mock_data/make_mock_data.py`. The answer key is
`answer_key.json`; `kind` is clean, scan, or photo so R11 can be scored
separately for each.

## Set at a glance

20 subcontractor documents (8 insurance certificates, 6 W-9s, 3 business
licenses, 3 certificates of incorporation; 13 clean PDFs, 4 scans, 3 photos)
plus two files that must be rejected.

| Subcontractor | Documents | What it tests |
|---|---|---|
| Woolley Plumbing LLC | COI (GL + WC), W-9 (EIN, LLC-P), Nashville license | The spec's example; fully covered |
| Redbud Electric Inc | COI (GL + WC), W-9 photo, certificate of incorporation | Fully covered; W-9 from a photo; GL lists all six limits, so four go to Other limits |
| Stone Hollow Masonry Inc | COI (GL + WC + auto), W-9, incorporation scan (PNG) | T1 / E2: three policies on one certificate |
| Bluebird Drywall LLC | COI (GL only), Franklin license photo, W-9 (single-member LLC) | T3: missing workers' comp; GL has one extra limit (Med Exp) |
| Cedar Ridge Roofing LLC | 2025 COI (expired 6/30/2026), 2026 renewal scan | T3 expired; T5 / N1 renewal keeps both; no W-9 or license on file |
| Henry Delgado dba Delgado Painting | W-9 with SSN, Murfreesboro license scan (PNG), letter-style COI photo (HEIC) | SSN labeling; non-standard certificate; HEIC (R2) |
| Pine Hill HVAC Inc | COI scan with GL expiration blacked out, W-9, incorporation | T4 / N2: blank, flagged date |
| (none) | `21_restaurant_receipt_photo.jpg` | T6 / E4: not one of the four types |
| (none) | `22_subcontractor_notes.docx` | R2: wrong file type rejected |

T5's duplicate case reuses any file uploaded twice.

Note on the blacked-out case: it is a scan on purpose. A black box drawn over
a digital PDF still leaves the date in the text layer.
