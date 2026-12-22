import pytest

from app.ingest.extract import PageGeometry, extract_form
from app.ingest.render import add_nearby_text, labeling_image, page_png
from tests.pdfs import make_form


@pytest.fixture(scope="module")
def form():
    data = make_form()
    extracted = extract_form(data)
    add_nearby_text(data, extracted.fields)
    return extracted


def by_name(form, name):
    return next(f for f in form.fields if f.pdf_field_name == name)


def test_reads_every_fillable_field_in_reading_order(form):
    assert [f.pdf_field_name for f in form.fields] == [
        "patient_name",
        "sex",
        "urgent",
        "state",
        "prescriber_signature",
        "notes",
    ]


def test_skips_push_buttons_and_hidden_widgets(form):
    names = {f.pdf_field_name for f in form.fields}
    assert "print" not in names and "hidden_field" not in names


def test_field_types(form):
    assert {f.pdf_field_name: f.field_type for f in form.fields} == {
        "patient_name": "text",
        "sex": "radio",
        "urgent": "checkbox",
        "state": "dropdown",
        "prescriber_signature": "signature",
        "notes": "text",
    }


def test_text_field_structure(form):
    name = by_name(form, "patient_name")
    assert name.tooltip == "Patient full name"
    assert name.max_len == 40
    assert name.flags == ["required"]
    assert name.format_action == 'AFDate_FormatEx("mm/dd/yyyy");'
    assert by_name(form, "notes").flags == ["multiline"]


def test_field_on_two_pages_has_both_widgets(form):
    name = by_name(form, "patient_name")
    assert [w.page for w in name.widgets] == [0, 1]
    assert name.page == 0 and name.rect == [150.0, 700.0, 400.0, 716.0]


def test_checkbox_and_radio_states(form):
    assert by_name(form, "urgent").export_values == ["Yes"]
    sex = by_name(form, "sex")
    assert sex.export_values == ["M", "F"]
    assert [w.export_value for w in sex.widgets] == ["M", "F"]


def test_dropdown_options(form):
    assert by_name(form, "state").options == [{"value": "TX", "label": "Texas"}, {"value": "CA", "label": "CA"}]


def test_nearby_text(form):
    assert by_name(form, "patient_name").nearby_text == "left: Patient Name:"
    assert by_name(form, "urgent").nearby_text == "right: Urgent review"
    assert "right: M F" in by_name(form, "sex").nearby_text


def test_page_geometry_includes_rotation(form):
    assert [p.as_json()["rotation"] for p in form.pages] == [0, 90]
    assert (form.pages[1].width, form.pages[1].height) == (792, 612)


@pytest.mark.parametrize(
    ("rotation", "expected"),
    [
        (0, [10, 692, 110, 742]),  # 100 x 50 box, 50pt below the top
        (90, [50, 10, 100, 110]),
        (180, [502, 50, 602, 100]),
        (270, [692, 502, 742, 602]),
    ],
)
def test_to_view_handles_rotation(rotation, expected):
    geometry = PageGeometry(crop_box=[0, 0, 612, 792], rotation=rotation)
    assert geometry.to_view([10, 50, 110, 100]) == expected


def test_to_view_handles_crop_box_offset():
    geometry = PageGeometry(crop_box=[20, 30, 632, 822], rotation=0)
    assert geometry.to_view([30, 80, 130, 130]) == [10, 692, 110, 742]


def test_page_images_render():
    data = make_form()
    png = page_png(data, 0, 400)
    assert png.startswith(b"\x89PNG")
    form = extract_form(data)
    numbered = [(n, f) for n, f in enumerate(form.fields, 1) if f.page == 0]
    assert labeling_image(data, form.pages[0], 0, numbered).startswith(b"\x89PNG")
