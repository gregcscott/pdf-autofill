import io
import re
import uuid

import pytest
from pypdf import PdfReader

from app.fill.service import preview_value
from app.ingest.labeling import ReplayLabeler
from app.models import TemplateField
from tests.test_templates_api import replay_responses, upload


@pytest.fixture
def ready_template(client, labeler) -> dict:
    """tests/pdfs.make_form(), labeled, with the state dropdown linked to the patient's state, and marked ready."""
    labeler[0] = ReplayLabeler(replay_responses(f"patient.lang_{uuid.uuid4().hex[:8]}"))
    t = upload(client).json()
    state = t["fields"][3]
    url = f"/api/templates/{t['id']}/fields/{state['id']}"
    assert client.patch(url, json={"canonical_key": "patient.address.state"}).status_code == 200
    approved = client.post(f"/api/templates/{t['id']}/approve")
    assert approved.status_code == 200, approved.text
    return approved.json()


def first_patient(client, slug: str) -> dict:
    clinic = next(c for c in client.get("/api/clinics").json() if c["slug"] == slug)
    patient = client.get("/api/patients", params={"clinic_id": clinic["id"]}).json()[0]
    return client.get(f"/api/patients/{patient['id']}").json()


def preview(client, template_id: int, patient_id: int):
    return client.post("/api/fills/preview", json={"template_id": template_id, "patient_id": patient_id})


@pytest.mark.parametrize("slug", ["riverside-family-medicine", "lakeshore-specialty-partners"])
def test_preview_looks_up_values_through_each_clinics_links(client, ready_template, slug):
    patient = first_patient(client, slug)
    response = preview(client, ready_template["id"], patient["id"])
    assert response.status_code == 200, response.text
    p = response.json()
    assert p["template"]["id"] == ready_template["id"] and len(p["template"]["pages"]) == 2
    assert p["patient"]["summary"] == patient["summary"]

    name, sex, urgent, state, signature, notes = p["fields"]
    assert name["value"] == patient["canonical"]["patient.name.full"] and name["from_record"]
    assert name["canonical_label"] == "Patient full name" and name["category"] == "patient"
    assert [w["page"] for w in name["widgets"]] == [0, 1]

    # Boxes are ticked by the user in v1: the record's value is only a hint.
    assert sex["value"] is None and sex["record_value"] == patient["canonical"]["patient.sex"]
    assert sex["option_labels"] == {"M": "Male", "F": "Female"}

    assert urgent["category"] == "request" and urgent["value"] is None  # typed in at fill time
    assert signature["value"] is None and notes["value"] is None

    patient_state = patient["canonical"]["patient.address.state"]
    if patient_state in ("TX", "CA"):
        assert state["value"] == patient_state
    else:
        assert state["value"] is None and state["record_value"] == patient_state
        assert "isn't one of this list's options" in state["note"]


def test_preview_and_fill_need_a_ready_template(client, labeler):
    labeler[0] = ReplayLabeler(replay_responses(f"patient.lang_{uuid.uuid4().hex[:8]}"))
    t = upload(client).json()
    patient = first_patient(client, "riverside-family-medicine")
    response = preview(client, t["id"], patient["id"])
    assert response.status_code == 409 and "ready" in response.json()["detail"]
    assert client.post("/api/fills/pdf", json={"template_id": t["id"], "values": {}}).status_code == 409


def test_unknown_template_or_patient(client, ready_template):
    assert preview(client, 999_999, 1).status_code == 404
    assert preview(client, ready_template["id"], 999_999).status_code == 404
    assert client.post("/api/fills/pdf", json={"template_id": 999_999, "values": {}}).status_code == 404


def test_fill_returns_a_flattened_pdf_and_saves_nothing(client, ready_template, storage):
    patient = first_patient(client, "lakeshore-specialty-partners")
    fields = preview(client, ready_template["id"], patient["id"]).json()["fields"]
    name, sex, urgent, state, _signature, notes = fields
    values = {
        name["id"]: name["value"],
        sex["id"]: "F",
        urgent["id"]: "Yes",
        state["id"]: "TX",
        notes["id"]: "Requested for a flare. " * 400,
    }
    stored_before = dict(storage.objects)

    response = client.post("/api/fills/pdf", json={"template_id": ready_template["id"], "values": values})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store"
    assert re.search(r'attachment; filename="Test Payer Form [0-9a-f]+ \(filled\)\.pdf"', response.headers["content-disposition"])
    assert response.headers["x-continued-fields"] == "1"

    pdf = PdfReader(io.BytesIO(response.content))
    assert "/AcroForm" not in pdf.trailer["/Root"]
    assert len(pdf.pages) == int(response.headers["x-page-count"]) >= 3
    assert name["value"] in pdf.pages[0].extract_text()
    assert "Texas" in pdf.pages[0].extract_text()
    sheet = pdf.pages[2].extract_text()
    assert "Continuation sheet" in sheet and f"Patient: {name['value']}" in sheet
    assert storage.objects == stored_before  # nothing about a fill is saved


@pytest.mark.parametrize(
    ("index", "value", "message"),
    [
        (1, "Female", "isn't one of its states (M, F)"),
        (3, "NY", "isn't one of its options"),
        (4, "Dr. Smith", "always left blank"),
    ],
)
def test_values_that_cannot_go_in_the_pdf_are_rejected(client, ready_template, index, value, message):
    field = ready_template["fields"][index]
    response = client.post("/api/fills/pdf", json={"template_id": ready_template["id"], "values": {field["id"]: value}})
    assert response.status_code == 422 and message in response.json()["detail"]


def test_fields_of_another_template_are_rejected(client, ready_template):
    response = client.post("/api/fills/pdf", json={"template_id": ready_template["id"], "values": {999_999: "x"}})
    assert response.status_code == 422 and "isn't part of this template" in response.json()["detail"]


def test_blank_values_are_left_out(client, ready_template):
    values = {f["id"]: "" for f in ready_template["fields"]}
    response = client.post("/api/fills/pdf", json={"template_id": ready_template["id"], "values": values})
    assert response.status_code == 200 and response.headers["x-continued-fields"] == "0"


def _field(field_type: str, **kw) -> TemplateField:
    defaults = {"options": [], "flags": [], "export_values": [], "label": "", "tooltip": None, "pdf_field_name": "f"}
    return TemplateField(field_type=field_type, **{**defaults, **kw})


def test_preview_values_go_in_as_stored():
    assert preview_value(_field("text"), "03/14/1971") == ("03/14/1971", None, None)
    assert preview_value(_field("text"), 42) == ("42", None, None)
    assert preview_value(_field("text"), None) == (None, None, None)
    value, hint, note = preview_value(_field("text"), ["a", "b"])
    assert value is None and hint == '["a", "b"]' and note


def test_dropdowns_fill_only_on_an_exact_option_match():
    states = _field("dropdown", options=[{"value": "TX", "label": "Texas"}, {"value": "CA", "label": "California"}])
    assert preview_value(states, "TX")[0] == "TX"
    assert preview_value(states, "Texas")[0] == "TX"  # matching the label fills the option's value
    assert preview_value(states, "tx")[:2] == (None, "tx")
    editable = _field("dropdown", options=states.options, flags=["editable"])
    assert preview_value(editable, "NM")[0] == "NM"


def test_boxes_and_signatures_are_never_prefilled():
    assert preview_value(_field("checkbox", export_values=["Yes"]), "Yes") == (None, "Yes", None)
    assert preview_value(_field("radio", export_values=["M", "F"]), "Female") == (None, "Female", None)
    assert preview_value(_field("signature"), "Dr. Smith") == (None, None, None)
