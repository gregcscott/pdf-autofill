from app.seed.canonical import CANONICAL_FIELDS, CATEGORIES
from app.seed.run import DEFAULT_PATIENTS_PER_CLINIC


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_list_clinics(client):
    clinics = client.get("/api/clinics").json()
    assert [c["slug"] for c in clinics] == ["lakeshore-specialty-partners", "riverside-family-medicine"]
    assert all(c["patient_count"] == DEFAULT_PATIENTS_PER_CLINIC for c in clinics)


def test_patient_list_summaries_come_through_links(client):
    for clinic in client.get("/api/clinics").json():
        patients = client.get("/api/patients", params={"clinic_id": clinic["id"]}).json()
        assert len(patients) == DEFAULT_PATIENTS_PER_CLINIC
        for p in patients:
            s = p["summary"]
            assert s["name"] and s["birth_date"] and s["member_id"] and s["payer_name"] and s["mrn"]


def test_patient_detail_has_raw_record_and_canonical_values(client):
    clinics = {c["slug"]: c for c in client.get("/api/clinics").json()}
    lakeshore = clinics["lakeshore-specialty-partners"]
    first = client.get("/api/patients", params={"clinic_id": lakeshore["id"]}).json()[0]

    detail = client.get(f"/api/patients/{first['id']}").json()
    assert detail["summary"] == first["summary"]
    # Raw record keeps the clinic's nested shape...
    assert detail["data"]["coverages"][0]["memberId"] == detail["canonical"]["coverage.member_id"]
    # ...and the canonical view uses canonical keys.
    assert detail["canonical"]["patient.name.full"] == first["summary"]["name"]


def test_patient_list_requires_clinic(client):
    assert client.get("/api/patients").status_code == 422


def test_unknown_patient_is_404(client):
    assert client.get("/api/patients/999999").status_code == 404


def _seeded(client):
    return [f for f in client.get("/api/canonical-fields").json() if f["source"] == "seed"]


def test_canonical_fields(client):
    fields = _seeded(client)
    assert len(fields) == len(CANONICAL_FIELDS)
    assert {f["category"] for f in fields} == set(CATEGORIES)


def test_canonical_fields_keep_schema_order(client):
    assert [f["key"] for f in _seeded(client)] == [f.key for f in CANONICAL_FIELDS]
