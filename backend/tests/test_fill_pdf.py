import io
import re

import pytest
from pypdf import PdfReader

from app.fill.pdf import FieldFill, clean_text, fill_pdf
from app.ingest.extract import extract_form
from app.ingest.render import render_page
from app.samples import manifest, samples_dir
from tests.pdfs import make_fill_form, make_form


def read(data: bytes) -> PdfReader:
    return PdfReader(io.BytesIO(data))


def text_of(data: bytes, page: int) -> str:
    return re.sub(r"\s+", " ", read(data).pages[page].extract_text())


def darkness(data: bytes, page: int, rect: list[float]) -> float:
    """Share of dark pixels inside a PDF rect on an unrotated page, rendered at 2 pixels per point."""
    image = render_page(data, page, 1224).convert("L")
    x0, y0, x1, y1 = rect
    box = image.crop((round(x0 * 2) + 2, round((792 - y1) * 2) + 2, round(x1 * 2) - 2, round((792 - y0) * 2) - 2))
    histogram = box.histogram()
    return sum(histogram[:128]) / sum(histogram)


def test_fills_text_ticks_boxes_and_flattens():
    filled = fill_pdf(
        make_form(),
        {
            "patient_name": FieldFill("Hương Thị Nguyễn", "Patient name"),
            "sex": FieldFill("F"),
            "urgent": FieldFill("Yes"),
            "state": FieldFill("TX"),
            "prescriber_signature": FieldFill("should never be drawn"),
        },
        title="Test form",
    )
    out = read(filled.data)
    assert "/AcroForm" not in out.trailer["/Root"]
    assert all(a.get_object().get("/Subtype") != "/Widget" for p in out.pages for a in p.get("/Annots") or [])
    assert filled.page_count == 2 and filled.continued == []

    page1 = text_of(filled.data, 0)
    assert "Hương Thị Nguyễn" in page1  # embedded font, so the text extracts as typed
    assert "Texas" in page1  # a dropdown shows its option's label
    assert "should never be drawn" not in page1
    assert "Hương Thị Nguyễn" in text_of(filled.data, 1)  # the field's second widget, on the rotated page

    assert darkness(filled.data, 0, [170, 662, 180, 672]) > 0.9  # F ticked, with the form's own appearance
    assert darkness(filled.data, 0, [120, 662, 130, 672]) < 0.05  # M not
    assert darkness(filled.data, 0, [80, 622, 90, 632]) > 0.9  # urgent


def test_unfilled_form_still_flattens():
    filled = fill_pdf(make_form(), {}, title="Blank")
    out = read(filled.data)
    assert "/AcroForm" not in out.trailer["/Root"] and len(out.pages) == 2
    assert darkness(filled.data, 0, [80, 622, 90, 632]) < 0.05


def test_long_text_shrinks_then_continues_on_an_extra_page():
    notes = " ".join(f"Sentence {n} about the patient's history and prior therapies." for n in range(200))
    filled = fill_pdf(
        make_fill_form(),
        {
            "notes": FieldFill(notes, "Clinical notes"),
            "short": FieldFill("Bartholomew-Featherstonehaugh", "Last name"),
            "member_id": FieldFill("W123456789XYZ"),
        },
        title="Payer: Fill test",
        header="Patient: Zoë Ångström",
    )
    assert filled.continued == ["Last name", "Clinical notes"]
    assert filled.page_count >= 3  # the form page, then the continuation sheet

    page1 = text_of(filled.data, 0)
    assert "(full text on page 2)" in page1 or "(see p. 2)" in page1 or "(p. 2)" in page1
    assert "W123456789" in page1.replace(" ", "") and "XYZ" not in page1  # comb: one character per cell, no more

    sheet = " ".join(text_of(filled.data, n) for n in range(1, filled.page_count))
    assert "Continuation sheet" in sheet and "Payer: Fill test" in sheet and "Patient: Zoë Ångström" in sheet
    assert "Clinical notes (page 1)" in sheet and "Last name (page 1)" in sheet
    assert "Sentence 199 about the patient's history" in sheet  # the full text
    assert "Bartholomew-Featherstonehaugh" in sheet


def test_text_that_fits_stays_on_the_form():
    filled = fill_pdf(
        make_fill_form(),
        {"notes": FieldFill("Tried methotrexate for 6 months.\nStopped for elevated liver enzymes."), "sideways": FieldFill("Sideways")},
        title="t",
    )
    assert filled.page_count == 1 and filled.continued == []
    page = text_of(filled.data, 0)
    assert "Tried methotrexate for 6 months." in page and "Stopped for elevated liver enzymes." in page
    assert "Sideways" in page


def test_flattening_draws_borders_and_keeps_other_annotations():
    filled = fill_pdf(make_fill_form(), {}, title="t")
    page = read(filled.data).pages[0]
    assert [a.get_object()["/Subtype"] for a in page["/Annots"]] == ["/Link"]
    border = render_page(filled.data, 0, 1224).convert("L").getpixel((150 * 2 + 1, (792 - 710) * 2))
    assert border < 100  # the member ID box's left border, drawn from /MK


def test_clean_text_normalizes_and_replaces_what_the_font_cannot_draw():
    assert clean_text("Jose\u0301\tNu\u0301n\u0303ez\x07") == "José Núñez"
    assert clean_text("漢字 ok") == "?? ok"
    assert clean_text("line 1\r\nline 2") == "line 1\nline 2"


ACROFORM_SAMPLES = [e for e in manifest() if e.get("kind") == "acroform"]


@pytest.mark.parametrize("entry", ACROFORM_SAMPLES, ids=lambda e: e["id"])
def test_every_sample_form_fills_and_flattens(entry):
    pdf = samples_dir() / "forms" / entry["file"]
    if not pdf.exists():
        pytest.skip("sample PDF not downloaded (run `make forms`)")
    data = pdf.read_bytes()
    form = extract_form(data)
    values = {}
    for f in form.fields:
        if f.field_type == "text":
            values[f.pdf_field_name] = FieldFill("José Núñez Peña 03/14/1971", f.pdf_field_name)
        elif f.field_type in ("checkbox", "radio") and f.export_values:
            values[f.pdf_field_name] = FieldFill(f.export_values[0])
        elif f.field_type == "dropdown" and f.options:
            values[f.pdf_field_name] = FieldFill(f.options[0]["value"])

    filled = fill_pdf(data, values, title=entry["title"])
    out = read(filled.data)
    assert "/AcroForm" not in out.trailer["/Root"]
    assert len(out.pages) >= entry["pages"]
    assert not any(a.get_object().get("/Subtype") == "/Widget" for p in out.pages for a in p.get("/Annots") or [])
    assert "Núñez" in " ".join(p.extract_text() for p in out.pages)
