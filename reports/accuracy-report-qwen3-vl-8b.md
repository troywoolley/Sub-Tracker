# Accuracy report

Run 2026-12-02 17:29, model qwen/qwen3-vl-8b in LM Studio. 20 subcontractor documents plus 1 non-document.

## R11: fields matching the answer key (target 98%)

| Group | Documents | Fields matched | Accuracy | Meets 98%? |
|---|---|---|---|---|
| Clean (digital PDF) | 13 | 113/113 | 100.0% | yes |
| Scans and photos | 7 | 62/63 | 98.4% | yes |
| **All** | 20 | 175/176 | 99.4% | yes |

## R3: document type

21/21 classified correctly.


## R12: time per document (limit 20 s)

17/21 within the limit. Fastest 5.3 s, median 15.4 s, slowest 28.8 s.

## Every miss

| File | Field | Expected | Got |
|---|---|---|---|
| 14_cedar_ridge_coi_2026_renewal_scan.jpg | general_liability.policy_number | MTB-GL-26-204 | MTB-GL-26-04 |

## Per document

| File | Kind | Type read | Seconds | Fields |
|---|---|---|---|---|
| 01_woolley_plumbing_coi.pdf | clean | insurance_certificate | 12.5 | 13/13 |
| 02_woolley_plumbing_w9.pdf | clean | w9 | 14.4 | 6/6 |
| 03_woolley_plumbing_license.pdf | clean | business_license | 8.4 | 6/6 |
| 04_redbud_electric_coi.pdf | clean | insurance_certificate | 18.8 | 13/13 |
| 05_redbud_electric_w9_photo.jpg | photo | w9 | 15.7 | 6/6 |
| 06_redbud_electric_incorporation.pdf | clean | certificate_of_incorporation | 7.3 | 6/6 |
| 07_stone_hollow_coi_gl_wc_auto.pdf | clean | insurance_certificate | 28.8 | 18/18 |
| 08_stone_hollow_w9.pdf | clean | w9 | 17.0 | 6/6 |
| 09_stone_hollow_incorporation_scan.png | scan | certificate_of_incorporation | 15.4 | 6/6 |
| 10_bluebird_drywall_coi_gl_only.pdf | clean | insurance_certificate | 12.8 | 8/8 |
| 11_bluebird_drywall_license_photo.jpg | photo | business_license | 14.4 | 6/6 |
| 12_bluebird_drywall_w9.pdf | clean | w9 | 16.3 | 6/6 |
| 13_cedar_ridge_coi_2025_expired.pdf | clean | insurance_certificate | 14.4 | 13/13 |
| 14_cedar_ridge_coi_2026_renewal_scan.jpg | scan | insurance_certificate | 21.4 | 12/13 |
| 15_delgado_painting_w9_ssn.pdf | clean | w9 | 15.6 | 6/6 |
| 16_delgado_painting_license_scan.png | scan | business_license | 14.9 | 6/6 |
| 17_delgado_painting_coi_letter_photo.heic | photo | insurance_certificate | 22.2 | 13/13 |
| 18_pine_hill_coi_blacked_out_scan.jpg | scan | insurance_certificate | 22.3 | 13/13 |
| 19_pine_hill_w9.pdf | clean | w9 | 15.5 | 6/6 |
| 20_pine_hill_incorporation.pdf | clean | certificate_of_incorporation | 6.8 | 6/6 |
| 21_restaurant_receipt_photo.jpg | photo | other | 5.3 | 0/0 |
