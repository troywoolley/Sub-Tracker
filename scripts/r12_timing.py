"""R12 acceptance check: 3 mock documents, including one scan, each read in 20 s or less.

For a fair number, restart the Mac and open only LM Studio (model loaded, server on)
before running. The first call warms the model up and is not counted.

Run:  .venv/bin/python scripts/r12_timing.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.extract import Extractor  # noqa: E402

DOCS = ROOT / "mock_data" / "documents"
FILES = ["01_woolley_plumbing_coi.pdf",            # clean certificate, 2 policies
         "05_redbud_electric_w9_photo.jpg",        # phone photo
         "18_pine_hill_coi_blacked_out_scan.jpg"]  # scan
LIMIT = 20

x = Extractor("http://localhost:1234/v1", "qwen/qwen3-vl-8b")
x.check_server()
x.extract(DOCS / "06_redbud_electric_incorporation.pdf")  # warm-up, not counted
worst = 0
for f in FILES:
    _, seconds, _ = x.extract(DOCS / f)
    worst = max(worst, seconds)
    print(f"{f:42} {seconds:5.1f} s  {'ok' if seconds <= LIMIT else 'OVER'}")
print(f"\nR12 {'PASS' if worst <= LIMIT else 'FAIL'}: slowest {worst:.1f} s (limit {LIMIT} s)")
