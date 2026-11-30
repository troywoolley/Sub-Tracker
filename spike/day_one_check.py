"""Day-one risk check (R11, R12).

Sends the two spike documents to the model running in LM Studio through
LangChain, times each call against R12 (20 seconds), and scores the fields
against the answer key.

- clean_coi.pdf: text is pulled from the PDF with PyMuPDF and sent as text.
- photo_coi.jpg: the image is sent to the vision model.

Run:  .venv/bin/python spike/make_spike_docs.py
      .venv/bin/python spike/day_one_check.py [model-id]
"""
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path
import io
import re
from typing import Optional

import pymupdf
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from PIL import Image
from pydantic import BaseModel, Field

BASE_URL = "http://localhost:1234/v1"
OUT = Path(__file__).parent / "out"
MAX_SIDE = 1024


class Policy(BaseModel):
    # The model copies text as printed; code turns it into categories and numbers.
    type_of_insurance: str = Field(description="the TYPE OF INSURANCE text exactly as printed in this row")
    carrier: Optional[str] = Field(description="insurance company for this policy, or null if unreadable")
    policy_number: Optional[str]
    limits: list[str] = Field(description="each line of the LIMITS column for this row, exactly as printed")
    effective_date: Optional[str] = Field(description="as printed, or null if unreadable")
    expiration_date: Optional[str] = Field(description="as printed, or null if unreadable")


class Certificate(BaseModel):
    insured_name: Optional[str] = Field(description="the company in the INSURED box. Not the producer, not the certificate holder.")
    policies: list[Policy]


SYSTEM = ("You read certificates of insurance. Extract only what is printed. "
          "If a value cannot be read, use null. Never guess a value or a date. "
          "List each policy separately.")


def pick_model():
    with urllib.request.urlopen(BASE_URL + "/models", timeout=5) as r:
        ids = [m["id"] for m in json.load(r)["data"]]
    vision = [i for i in ids if "vl" in i.lower() or "vision" in i.lower()]
    return (vision or ids)[0], ids


def extract(llm, path):
    if path.suffix == ".pdf":
        text = "\n".join(p.get_text() for p in pymupdf.open(path))
        content = [{"type": "text", "text": "Certificate text:\n" + text}]
    else:
        img = Image.open(path).convert("RGB")
        img.thumbnail((MAX_SIDE, MAX_SIDE))  # fewer image tokens -> faster
        buf = io.BytesIO(); img.save(buf, "JPEG", quality=90)
        b64 = base64.b64encode(buf.getvalue()).decode()
        content = [{"type": "text", "text": "Extract the certificate in this image."},
                   {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]
    t0 = time.perf_counter()
    result = llm.invoke([SystemMessage(SYSTEM), HumanMessage(content=content)])
    return result, time.perf_counter() - t0


def iso_date(v):
    """Dates are normalized in code, not by the model: MM/DD/YYYY -> YYYY-MM-DD."""
    if not v:
        return None
    m = re.fullmatch(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*", v)
    return f"{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}" if m else v.strip()


def policy_category(label):
    l = (label or "").lower()
    if "general" in l or "cgl" in l:
        return "general_liability"
    if "worker" in l or "comp" in l:
        return "workers_comp"
    if "auto" in l:
        return "auto"
    if "umbrella" in l or "excess" in l:
        return "umbrella"
    return "other"


def dollars(lines):
    out = []
    for line in lines:
        for m in re.findall(r"\$\s*([\d,]+)", line):
            out.append(int(m.replace(",", "")))
    return out


def score(got, want):
    """Return (matched, total, misses) over every answer-key field."""
    g = got.model_dump()
    checks = [("subcontractor_name", g["insured_name"], want["subcontractor_name"])]
    by_type = {}
    for p in g["policies"]:
        p["coverage_amounts"] = dollars(p["limits"])
        by_type[policy_category(p["type_of_insurance"])] = p
    for wp in want["policies"]:
        gp = by_type.get(wp["policy_type"], {})
        for f in ("carrier", "policy_number"):
            checks.append((f"{wp['policy_type']}.{f}", gp.get(f), wp[f]))
        for f in ("effective_date", "expiration_date"):
            checks.append((f"{wp['policy_type']}.{f}", iso_date(gp.get(f)), wp[f]))
        checks.append((f"{wp['policy_type']}.coverage_amounts",
                       sorted(gp.get("coverage_amounts") or []), sorted(wp["coverage_amounts"])))
    norm = lambda v: v.strip().lower().rstrip(".") if isinstance(v, str) else v
    misses = [(n, a, b) for n, a, b in checks if norm(a) != norm(b)]
    return len(checks) - len(misses), len(checks), misses


def main():
    model, all_ids = pick_model() if len(sys.argv) < 2 else (sys.argv[1], None)
    print(f"model: {model}" + (f"   (loaded: {all_ids})" if all_ids else ""))
    llm = ChatOpenAI(base_url=BASE_URL, api_key="lm-studio", model=model,
                     temperature=0, timeout=120).with_structured_output(
                         Certificate, method="json_schema")
    key = {k["file"]: k for k in json.loads((OUT / "answer_key.json").read_text())}
    for name in ("clean_coi.pdf", "photo_coi.jpg"):
        times, scores = [], []
        for _ in range(3):
            got, t = extract(llm, OUT / name)
            times.append(t); scores.append(score(got, key[name]))
        verdict = "PASS" if max(times) <= 20 else "FAIL"
        print(f"\n{name}: " + ", ".join(f"{t:.1f}s" for t in times) + f"  -> R12 {verdict}")
        for i, (ok, total, misses) in enumerate(scores, 1):
            print(f"  run {i}: {ok}/{total} fields ({100*ok/total:.0f}%)")
            for n, a, b in misses:
                print(f"    MISS {n}: got {a!r}, want {b!r}")


if __name__ == "__main__":
    main()
