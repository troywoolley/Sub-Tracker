"""Read an uploaded file and ask the local model (LM Studio, through LangChain)
what kind of document it is and what it says.

The model copies values exactly as printed. Turning them into dates, dollar
amounts, and categories happens in normalize.py, in plain Python. The day-one
check showed the model is more accurate that way.
"""
import base64
import io
import json
import time
import urllib.request
from pathlib import Path
from typing import Literal, Optional

import pillow_heif
import pymupdf
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from PIL import Image
from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated

pillow_heif.register_heif_opener()

ALLOWED_SUFFIXES = {".pdf", ".jpg", ".jpeg", ".png", ".heic"}

# Short keys on purpose: the model writes about 18 tokens a second on an M3,
# so every token in the answer counts against the 20-second limit (R12).
# The field guidance lives in the system prompt, where the model can read it.

class Policy(BaseModel):
    type: str
    insurer: Optional[str]
    number: Optional[str]
    limits: list[Annotated[str, StringConstraints(pattern=r"^.*\$[0-9][0-9,]*.*$")]]
    eff: Optional[str]
    exp: Optional[str]


class Insurance(BaseModel):
    insured: Optional[str]
    policies: list[Policy]


class License(BaseModel):
    name: Optional[str]
    issuer: Optional[str]
    number: Optional[str]
    eff: Optional[str]
    exp: Optional[str]


class W9(BaseModel):
    line1: Optional[str]
    line2: Optional[str]
    box: Optional[str]
    llc: Optional[str]
    ssn: Optional[str]
    ein: Optional[str]
    signed: Optional[str]


class Extraction(BaseModel):
    kind: Literal["insurance_certificate", "business_license",
                  "certificate_of_incorporation", "w9", "other"]
    insurance: Optional[Insurance]
    license: Optional[License]
    w9: Optional[W9]


SYSTEM = """You read documents a general contractor collects from subcontractors.

kind is one of:
- insurance_certificate: a certificate or letter showing insurance coverage
- business_license: a city, county, or state business or contractor license
- certificate_of_incorporation: a state certificate that a corporation was formed
- w9: a request for taxpayer identification number (Form W-9)
- other: anything else, such as a receipt or invoice. Leave every section null.

Fill only the section for that kind; the others are null.

insurance: insured = the named INSURED (not the producer or agency, not the
certificate holder). One entry in policies per policy: type = type of insurance
as printed; insurer = that policy's insurance company; number = policy number;
limits = one entry per limit line for that policy, label and amount as printed,
like "Each Occurrence $1,000,000" or "Med Exp (Any one person) $5,000"; eff and exp =
effective and expiration dates as printed.

license (business license or certificate of incorporation): name = business it
was issued to; issuer = the jurisdiction that issued it, as named at the top, such
as "State of ..." or "City of ...", not the department or office; number = license,
control, or charter number; eff = issue date or date of incorporation;
exp = expiration date, null if it has none.

w9: line1 = name on line 1; line2 = business name on line 2, null if empty;
box = the text next to the ONE classification box marked with an X; llc = C, S,
or P if written for the LLC box, else null; ssn and ein = the number in each
box as printed, null if that box is empty; signed = the date by the signature.

Copy every value exactly as printed. If a value is missing, unreadable, or
blacked out, use null. Never guess, infer, or make up a value or a date."""


class ModelUnavailable(Exception):
    pass


class Extractor:
    def __init__(self, base_url, model, max_side=1024, timeout=120):
        self.base_url = base_url
        self.model = model
        self.max_side = max_side
        self.llm = ChatOpenAI(base_url=base_url, api_key="lm-studio", model=model,
                              temperature=0, timeout=timeout).with_structured_output(
                                  Extraction, method="json_schema")

    def check_server(self):
        """Raise ModelUnavailable with a plain message if LM Studio isn't ready."""
        try:
            with urllib.request.urlopen(self.base_url + "/models", timeout=5) as r:
                ids = [m["id"] for m in json.load(r)["data"]]
        except Exception:
            raise ModelUnavailable("LM Studio's local server isn't running. Open LM Studio, "
                                   "load the model, and start the server on port 1234.")
        if self.model not in ids:
            raise ModelUnavailable(f"LM Studio is running but doesn't list the model {self.model}.")

    def extract(self, path):
        """Returns (Extraction, seconds, pdf_text_or_None)."""
        path = Path(path)
        content, text = self._content(path)
        self.check_server()
        t0 = time.perf_counter()
        result = self.llm.invoke([SystemMessage(SYSTEM), HumanMessage(content=content)])
        return result, time.perf_counter() - t0, text

    def _content(self, path):
        if path.suffix.lower() == ".pdf":
            doc = pymupdf.open(path)
            text = "\n".join(page.get_text() for page in doc)
            pix = doc[0].get_pixmap(dpi=150)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            if text.strip() and "taxpayer identification" not in text.lower():
                # digital PDF: send the text, which is fast and exact
                return [{"type": "text", "text": "Document text:\n" + text}], text
            if text.strip():
                # W-9: which box is checked is visible on the page but not in the text
                return [{"type": "text", "text": "Document text:\n" + text},
                        self._image_part(img)], text
            # scanned PDF with no text layer: read the image
        else:
            img = Image.open(path).convert("RGB")
        return [{"type": "text", "text": "Read this document."}, self._image_part(img)], None

    def _image_part(self, img):
        img = img.copy()
        img.thumbnail((self.max_side, self.max_side))  # bigger images broke the 20 s limit
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=90)
        b64 = base64.b64encode(buf.getvalue()).decode()
        return {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
