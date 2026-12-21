"""Kind detection on small PDFs built in the test, so it doesn't depend on the downloaded samples."""

import io
import json
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, TextStringObject

from app.pdf.kind import PdfKind, inspect_pdf

SAMPLES = Path(__file__).resolve().parents[2] / "samples" / "forms"


def _pdf(text: str | None = None, field: bool = False, xfa: bool = False) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    if text:
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
        )
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    if field or xfa:
        widget = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Annot"),
                NameObject("/Subtype"): NameObject("/Widget"),
                NameObject("/FT"): NameObject("/Tx"),
                NameObject("/T"): TextStringObject("Patient Name"),
                NameObject("/Rect"): ArrayObject([NumberObject(n) for n in (72, 600, 300, 620)]),
            }
        )
        ref = writer._add_object(widget)
        page[NameObject("/Annots")] = ArrayObject([ref])
        acroform = DictionaryObject({NameObject("/Fields"): ArrayObject([ref])})
        if xfa:
            acroform[NameObject("/XFA")] = ArrayObject([])
        writer._root_object[NameObject("/AcroForm")] = writer._add_object(acroform)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_fillable_form_is_acroform():
    info = inspect_pdf(_pdf(text="Prior Authorization Request", field=True))
    assert info.kind is PdfKind.ACROFORM
    assert info.widget_count == 1
    assert info.field_types == {"Tx": 1}


def test_xfa_wins_over_acroform_fields():
    assert inspect_pdf(_pdf(field=True, xfa=True)).kind is PdfKind.XFA


def test_text_without_fields_is_flat():
    text = "Prior Authorization Request Form. Patient name, date of birth and member ID go here."
    assert inspect_pdf(_pdf(text=text)).kind is PdfKind.FLAT


def test_no_text_and_no_fields_is_scanned():
    assert inspect_pdf(_pdf()).kind is PdfKind.SCANNED


def _manifest() -> list[dict]:
    path = SAMPLES / "manifest.json"
    return json.loads(path.read_text()) if path.exists() else []


@pytest.mark.parametrize("entry", _manifest(), ids=lambda e: e["id"])
def test_downloaded_samples_still_match_manifest(entry):
    path = SAMPLES / entry["file"]
    if not path.exists():
        pytest.skip("sample PDFs not downloaded (run `make forms`)")
    assert inspect_pdf(path.read_bytes()).kind.value == entry["kind"]
