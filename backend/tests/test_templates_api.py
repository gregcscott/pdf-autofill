import json
import uuid

import pytest

from app.config import settings
from app.ingest.labeling import LabelingError, ReplayLabeler
from tests.pdfs import make_flat_pdf, make_form, make_xfa_pdf

PROPOSAL = {
    "key": "patient.preferred_language",
    "label": "Patient preferred language",
    "description": "",
    "value_type": "string",
    "category": "patient",
}


def replay_responses(proposal_key: str = PROPOSAL["key"]) -> dict[int, dict]:
    """What the model might say about tests/pdfs.make_form()."""
    return {
        0: {
            "fields": [
                {"number": 1, "label": "Patient name", "section": "Patient", "canonical_field": "patient.name.full", "confidence": 0.95},
                {
                    "number": 2,
                    "label": "Patient sex",
                    "canonical_field": "patient.sex",
                    "confidence": 0.9,
                    "option_labels": [{"export_value": "M", "label": "Male"}, {"export_value": "F", "label": "Female"}],
                },
                {"number": 3, "label": "Urgent review", "canonical_field": "request.urgency", "confidence": 0.8},
                {"number": 4, "label": "Language", "confidence": 0.4, "proposed_canonical_field": {**PROPOSAL, "key": proposal_key}},
                {"number": 5, "label": "Prescriber signature", "confidence": 0.99},
            ]
        },
        1: {"fields": [{"number": 6, "label": "Notes", "canonical_field": "request.additional_information", "confidence": 0.7}]},
    }


def upload(client, data: bytes | None = None, payer="Test Payer", name=None):
    return client.post(
        "/api/templates",
        files={"file": ("form.pdf", data if data is not None else make_form(uuid.uuid4().hex), "application/pdf")},
        data={"payer": payer, "name": name or f"Form {uuid.uuid4().hex[:8]}"},
    )


@pytest.fixture
def replayed(labeler):
    labeler[0] = ReplayLabeler(replay_responses(f"patient.lang_{uuid.uuid4().hex[:8]}"))
    return labeler


def test_upload_extracts_labels_and_stores_the_pdf(client, storage, replayed):
    response = upload(client)
    assert response.status_code == 201, response.text
    t = response.json()
    assert t["status"] == "needs_review"
    assert t["version"] == 1 and t["page_count"] == 2 and t["pdf_kind"] == "acroform"
    assert [f["number"] for f in t["fields"]] == [1, 2, 3, 4, 5, 6]
    assert (t["field_count"], t["linked_count"], t["proposal_count"], t["reviewed_count"]) == (6, 4, 1, 0)
    assert t["ingest_meta"]["labeler"] == "replay"
    assert len(storage.objects) == 1

    name, sex = t["fields"][0], t["fields"][1]
    assert name["canonical_key"] == "patient.name.full" and name["section"] == "Patient"
    assert name["rect"] == [150.0, 76.0, 400.0, 92.0]  # displayed coordinates, origin top left
    assert [w["page"] for w in name["widgets"]] == [0, 1]
    assert sex["option_labels"] == {"M": "Male", "F": "Female"}
    assert t["fields"][3]["proposed_canonical_field"]["label"] == PROPOSAL["label"]


def test_same_payer_and_name_gets_the_next_version(client, replayed):
    name = f"Versioned {uuid.uuid4().hex[:8]}"
    assert upload(client, name=name).json()["version"] == 1
    assert upload(client, name=name).json()["version"] == 2


def test_exact_duplicate_is_rejected_with_the_existing_id(client):
    data = make_form(uuid.uuid4().hex)
    first = upload(client, data).json()
    response = upload(client, data)
    assert response.status_code == 409
    assert response.json()["detail"]["template_id"] == first["id"]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (make_flat_pdf(), "no fillable fields"),
        (make_xfa_pdf(), "XFA"),
        (b"hello", "isn't a PDF"),
    ],
)
def test_unsupported_files_are_rejected_and_not_saved(client, storage, data, message):
    response = upload(client, data)
    assert response.status_code == 422
    assert message in response.json()["detail"]
    assert storage.objects == {}


def test_payer_and_name_are_required(client):
    assert upload(client, payer="  ").status_code == 422


def test_too_large_upload(client, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_bytes", 100)
    assert upload(client).status_code == 413


class FailingLabeler:
    name = "failing"

    def label_page(self, request, canonical):
        raise LabelingError("The labeling request timed out.")


def test_labeling_failure_keeps_pdf_and_fields_and_can_be_retried(client, labeler):
    labeler[0] = FailingLabeler()
    t = upload(client).json()
    assert t["status"] == "failed"
    assert "Page 1: The labeling request timed out." in t["error"]
    assert t["field_count"] == 6  # structure kept

    labeler[0] = ReplayLabeler(replay_responses(f"patient.lang_{uuid.uuid4().hex[:8]}"))
    retried = client.post(f"/api/templates/{t['id']}/ingest")
    assert retried.status_code == 200
    assert retried.json()["status"] == "needs_review" and retried.json()["error"] is None
    assert retried.json()["linked_count"] == 4


def test_retry_only_for_failed_templates(client, replayed):
    t = upload(client).json()
    assert client.post(f"/api/templates/{t['id']}/ingest").status_code == 409


def test_list_templates_with_counts(client, replayed):
    t = upload(client).json()
    listed = {x["id"]: x for x in client.get("/api/templates").json()}
    assert listed[t["id"]]["field_count"] == 6
    assert listed[t["id"]]["proposal_count"] == 1
    assert all(x["status"] == "needs_review" for x in client.get("/api/templates", params={"status": "needs_review"}).json())


def test_edit_a_field(client, replayed):
    t = upload(client).json()
    field = t["fields"][4]
    url = f"/api/templates/{t['id']}/fields/{field['id']}"

    edited = client.patch(url, json={"label": " Signature of prescriber ", "reviewed": True}).json()
    assert edited["label"] == "Signature of prescriber" and edited["reviewed"] is True

    linked = client.patch(url, json={"canonical_key": "prescriber.name.full"}).json()
    assert linked["canonical_key"] == "prescriber.name.full" and linked["label"] == "Signature of prescriber"

    assert client.patch(url, json={"canonical_key": None}).json()["canonical_key"] is None
    assert client.patch(url, json={"canonical_key": "no.such.key"}).status_code == 422
    assert client.patch(f"/api/templates/{t['id']}/fields/999999", json={"label": "x"}).status_code == 404


def test_linking_an_existing_field_resolves_a_proposal(client, replayed):
    t = upload(client).json()
    field = t["fields"][3]
    updated = client.patch(f"/api/templates/{t['id']}/fields/{field['id']}", json={"canonical_key": "patient.email"}).json()
    assert updated["proposed_canonical_field"] is None


def test_reject_a_proposal(client, replayed):
    t = upload(client).json()
    field = t["fields"][3]
    rejected = client.patch(f"/api/templates/{t['id']}/fields/{field['id']}", json={"proposed_canonical_field": None})
    assert rejected.json()["proposed_canonical_field"] is None
    assert client.get(f"/api/templates/{t['id']}").json()["proposal_count"] == 0


def test_approve_a_proposal_creates_the_field_and_links_it(client, replayed):
    t = upload(client).json()
    field = t["fields"][3]
    proposal = field["proposed_canonical_field"]
    created = client.post("/api/canonical-fields", json={**proposal, "template_field_id": field["id"]})
    assert created.status_code == 201, created.text
    assert created.json()["source"] == "review"

    detail = client.get(f"/api/templates/{t['id']}").json()
    assert detail["fields"][3]["canonical_key"] == proposal["key"]
    assert detail["fields"][3]["proposed_canonical_field"] is None
    keys = [f["key"] for f in client.get("/api/canonical-fields").json()]
    assert keys[-1] == proposal["key"]  # after the seeded fields

    again = client.post("/api/canonical-fields", json={**proposal, "template_field_id": field["id"]})
    assert again.status_code == 409


def test_new_canonical_keys_are_validated(client):
    bad = {**PROPOSAL, "key": "Not A Key"}
    assert client.post("/api/canonical-fields", json=bad).status_code == 422
    assert client.post("/api/canonical-fields", json={**PROPOSAL, "category": "nope"}).status_code == 422


def test_approve_needs_every_proposal_decided(client, replayed):
    t = upload(client).json()
    blocked = client.post(f"/api/templates/{t['id']}/approve")
    assert blocked.status_code == 409
    assert "field 4" in blocked.json()["detail"]

    client.patch(f"/api/templates/{t['id']}/fields/{t['fields'][3]['id']}", json={"proposed_canonical_field": None})
    approved = client.post(f"/api/templates/{t['id']}/approve").json()
    assert approved["status"] == "ready"
    assert approved["reviewed_count"] == approved["field_count"]


def test_cannot_approve_a_failed_template(client, labeler):
    labeler[0] = FailingLabeler()
    t = upload(client).json()
    assert client.post(f"/api/templates/{t['id']}/approve").status_code == 409


def test_page_images_and_pdf(client, replayed):
    t = upload(client).json()
    image = client.get(f"/api/templates/{t['id']}/pages/1.png", params={"width": 400})
    assert image.status_code == 200 and image.headers["content-type"] == "image/png"
    assert image.content.startswith(b"\x89PNG")
    assert client.get(f"/api/templates/{t['id']}/pages/2.png").status_code == 404
    pdf = client.get(f"/api/templates/{t['id']}/pdf")
    assert pdf.content.startswith(b"%PDF-")


def test_delete_removes_template_and_pdf(client, storage, replayed):
    t = upload(client).json()
    assert client.delete(f"/api/templates/{t['id']}").status_code == 204
    assert client.get(f"/api/templates/{t['id']}").status_code == 404
    assert storage.objects == {}


def test_save_answer_key_for_a_sample_form(client, replayed, tmp_path, monkeypatch):
    data = make_form(uuid.uuid4().hex)
    t = upload(client, data).json()
    assert t["sample_form_id"] is None

    import hashlib

    (tmp_path / "forms").mkdir()
    (tmp_path / "forms" / "manifest.json").write_text(
        json.dumps([{"id": "test-form", "sha256": hashlib.sha256(data).hexdigest()}])
    )
    monkeypatch.setattr(settings, "samples_dir", str(tmp_path))
    assert client.get(f"/api/templates/{t['id']}").json()["sample_form_id"] == "test-form"

    assert client.post(f"/api/templates/{t['id']}/answer-key").status_code == 409  # not ready yet
    client.patch(f"/api/templates/{t['id']}/fields/{t['fields'][3]['id']}", json={"proposed_canonical_field": None})
    client.post(f"/api/templates/{t['id']}/approve")

    saved = client.post(f"/api/templates/{t['id']}/answer-key")
    assert saved.status_code == 200, saved.text
    key = json.loads((tmp_path / "answer-keys" / "test-form.json").read_text())
    assert key["fields"]["patient_name"] == {"canonical_key": "patient.name.full", "label": "Patient name"}
    assert key["fields"]["prescriber_signature"]["canonical_key"] is None
