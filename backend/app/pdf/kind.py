"""Work out which kind of PDF a file is: acroform, xfa, flat or scanned (see PLAN.md §2.1).

M1 uses this at upload to accept AcroForm files and reject the rest with a clear message.
"""

import io
import logging
from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum

from pypdf import PdfReader
from pypdf.generic import DictionaryObject

# Below this many extracted characters per page we treat the file as an image scan.
MIN_TEXT_CHARS_PER_PAGE = 40


class PdfKind(StrEnum):
    ACROFORM = "acroform"
    XFA = "xfa"
    FLAT = "flat"
    SCANNED = "scanned"


@dataclass
class PdfInspection:
    kind: PdfKind
    pages: int
    encrypted: bool
    widget_count: int
    field_types: dict[str, int] = field(default_factory=dict)
    text_chars: int = 0


def _inherited(obj: DictionaryObject, key: str):
    """Field attributes such as /FT can be set on a parent field rather than the widget itself."""
    seen = 0
    while obj is not None and seen < 50:
        if key in obj:
            return obj[key]
        parent = obj.get("/Parent")
        obj = parent.get_object() if parent is not None else None
        seen += 1
    return None


def inspect_pdf(data: bytes) -> PdfInspection:
    # pypdf logs warnings for the many slightly malformed PDFs payers publish; they aren't actionable here.
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    encrypted = reader.is_encrypted
    if encrypted:
        reader.decrypt("")  # forms are often "encrypted" with an empty password to restrict editing

    acroform = reader.trailer["/Root"].get("/AcroForm")
    acroform = acroform.get_object() if acroform is not None else None
    has_xfa = acroform is not None and "/XFA" in acroform

    types: Counter[str] = Counter()
    for page in reader.pages:
        for annot in page.get("/Annots") or []:
            annot = annot.get_object()
            if annot.get("/Subtype") == "/Widget":
                types[str(_inherited(annot, "/FT") or "unknown").lstrip("/")] += 1
    widgets = sum(types.values())

    text_chars = sum(len((page.extract_text() or "").strip()) for page in reader.pages)
    pages = len(reader.pages)

    if has_xfa:
        kind = PdfKind.XFA
    elif widgets:
        kind = PdfKind.ACROFORM
    elif text_chars >= MIN_TEXT_CHARS_PER_PAGE * max(pages, 1):
        kind = PdfKind.FLAT
    else:
        kind = PdfKind.SCANNED

    return PdfInspection(
        kind=kind,
        pages=pages,
        encrypted=encrypted,
        widget_count=widgets,
        field_types=dict(types),
        text_chars=text_chars,
    )
