# Accuracy report

Run 2026-11-30 16:55, model qwen/qwen3-vl-4b in LM Studio. 20 subcontractor documents plus 1 non-document.

## R11: fields matching the answer key (target 98%)

| Group | Documents | Fields matched | Accuracy | Meets 98%? |
|---|---|---|---|---|
| Clean (digital PDF) | 13 | 102/103 | 99.0% | yes |
| Scans and photos | 7 | 53/57 | 93.0% | no |
| **All** | 20 | 155/160 | 96.9% | no |

## R3: document type

21/21 classified correctly.


## R12: time per document (limit 20 s)

21/21 within the limit. Fastest 2.7 s, median 7.3 s, slowest 11.2 s.

## Every miss

| File | Field | Expected | Got |
|---|---|---|---|
| 03_woolley_plumbing_license.pdf | effective_date | 2026-01-02 | 2926-01-02 |
| 18_pine_hill_coi_blacked_out_scan.jpg | subcontractor_name | Pine Hill HVAC Inc | Pine Hill HVAC Inc
3 Industrial Ct, Smyrna TN 37167 |
| 18_pine_hill_coi_blacked_out_scan.jpg | general_liability.carrier | Cumberland Mutual Casualty Co. | A: Cumberland Mutual Casualty Co. |
| 18_pine_hill_coi_blacked_out_scan.jpg | general_liability.expiration_date | None | 2027-10-01 |
| 18_pine_hill_coi_blacked_out_scan.jpg | workers_comp.carrier | Volunteer State Comp Fund | B: Volunteer State Comp Fund |

## Per document

| File | Kind | Type read | Seconds | Fields |
|---|---|---|---|---|
| 01_woolley_plumbing_coi.pdf | clean | insurance_certificate | 7.3 | 11/11 |
| 02_woolley_plumbing_w9.pdf | clean | w9 | 8.3 | 6/6 |
| 03_woolley_plumbing_license.pdf | clean | business_license | 3.6 | 5/6 |
| 04_redbud_electric_coi.pdf | clean | insurance_certificate | 7.3 | 11/11 |
| 05_redbud_electric_w9_photo.jpg | photo | w9 | 6.5 | 6/6 |
| 06_redbud_electric_incorporation.pdf | clean | certificate_of_incorporation | 2.7 | 6/6 |
| 07_stone_hollow_coi_gl_wc_auto.pdf | clean | insurance_certificate | 10.1 | 16/16 |
| 08_stone_hollow_w9.pdf | clean | w9 | 8.0 | 6/6 |
| 09_stone_hollow_incorporation_scan.png | scan | certificate_of_incorporation | 6.2 | 6/6 |
| 10_bluebird_drywall_coi_gl_only.pdf | clean | insurance_certificate | 4.8 | 6/6 |
| 11_bluebird_drywall_license_photo.jpg | photo | business_license | 6.7 | 6/6 |
| 12_bluebird_drywall_w9.pdf | clean | w9 | 7.9 | 6/6 |
| 13_cedar_ridge_coi_2025_expired.pdf | clean | insurance_certificate | 7.7 | 11/11 |
| 14_cedar_ridge_coi_2026_renewal_scan.jpg | scan | insurance_certificate | 10.6 | 11/11 |
| 15_delgado_painting_w9_ssn.pdf | clean | w9 | 7.6 | 6/6 |
| 16_delgado_painting_license_scan.png | scan | business_license | 6.7 | 6/6 |
| 17_delgado_painting_coi_letter_photo.heic | photo | insurance_certificate | 10.5 | 11/11 |
| 18_pine_hill_coi_blacked_out_scan.jpg | scan | insurance_certificate | 11.2 | 7/11 |
| 19_pine_hill_w9.pdf | clean | w9 | 7.6 | 6/6 |
| 20_pine_hill_incorporation.pdf | clean | certificate_of_incorporation | 2.9 | 6/6 |
| 21_restaurant_receipt_photo.jpg | photo | other | 2.7 | 0/0 |
