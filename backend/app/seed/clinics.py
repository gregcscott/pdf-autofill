"""The two synthetic test clinics.

They store the same kind of information under different names and structure, so the canonical links
are exercised. Values are form-ready in both (see people.py). Messier values come with M4.

- Clinic A, Riverside Family Medicine: a flat, abbreviated snake_case export.
- Clinic B, Lakeshore Specialty Partners: nested, camelCase, lists for coverage and conditions.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.seed.people import Person


def _compact(record: dict[str, Any]) -> dict[str, Any]:
    """Drop missing values so absent data is absent, not null."""
    return {k: v for k, v in record.items() if v not in (None, "", [], {})}


@dataclass(frozen=True)
class ClinicDef:
    slug: str
    name: str
    seed: int
    specialties: list[str]
    json_schema: dict[str, Any]
    links: dict[str, str]  # canonical key -> source path
    to_record: Callable[[Person], dict[str, Any]]


# --------------------------------------------------------------------------- Clinic A (flat)

_A_REQUIRED = [
    "mrn", "pt_first_nm", "pt_last_nm", "pt_full_nm", "pt_dob", "pt_sex", "pt_addr1", "pt_city", "pt_st",
    "pt_zip", "pt_phone", "ins_payer_nm", "ins_plan_nm", "ins_member_no", "prov_first_nm", "prov_last_nm",
    "prov_full_nm", "prov_npi", "dx1_cd", "dx1_desc",
]
_A_OPTIONAL = [
    "pt_mid_nm", "pt_addr2", "pt_email", "pt_allergies", "current_meds", "ins_group_no", "ins_rx_bin",
    "ins_rx_pcn", "ins2_payer_nm", "ins2_member_no", "prov_specialty", "prov_practice_nm", "prov_phone",
    "prov_fax", "prov_addr1", "prov_city", "prov_st", "prov_zip", "dx2_cd", "dx2_desc",
]

CLINIC_A_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Riverside Family Medicine patient export",
    "type": "object",
    "properties": {
        **{k: {"type": "string", "minLength": 1} for k in _A_REQUIRED + _A_OPTIONAL},
        "prov_npi": {"type": "string", "pattern": r"^\d{10}$"},
        "pt_dob": {"type": "string", "pattern": r"^\d{2}/\d{2}/\d{4}$"},
        "pt_st": {"type": "string", "pattern": r"^[A-Z]{2}$"},
    },
    "required": _A_REQUIRED,
    "additionalProperties": False,
}


def _clinic_a_record(p: Person) -> dict[str, Any]:
    primary = p.coverages[0]
    secondary = p.coverages[1] if len(p.coverages) > 1 else None
    rx = p.prescriber
    dx2 = p.diagnoses[1] if len(p.diagnoses) > 1 else (None, None)
    return _compact(
        {
            "mrn": p.mrn,
            "pt_first_nm": p.given,
            "pt_mid_nm": p.middle,
            "pt_last_nm": p.family,
            "pt_full_nm": p.full_name,
            "pt_dob": p.birth_date,
            "pt_sex": p.sex,
            "pt_addr1": p.line1,
            "pt_addr2": p.line2,
            "pt_city": p.city,
            "pt_st": p.state,
            "pt_zip": p.postal_code,
            "pt_phone": p.phone,
            "pt_email": p.email,
            "pt_allergies": p.allergies,
            "current_meds": p.current_medications,
            "ins_payer_nm": primary.payer_name,
            "ins_plan_nm": primary.plan_name,
            "ins_member_no": primary.member_id,
            "ins_group_no": primary.group_number,
            "ins_rx_bin": primary.rx_bin,
            "ins_rx_pcn": primary.rx_pcn,
            "ins2_payer_nm": secondary.payer_name if secondary else None,
            "ins2_member_no": secondary.member_id if secondary else None,
            "prov_first_nm": rx.given,
            "prov_last_nm": rx.family,
            "prov_full_nm": rx.full_name,
            "prov_npi": rx.npi,
            "prov_specialty": rx.specialty,
            "prov_practice_nm": rx.practice.name,
            "prov_phone": rx.practice.phone,
            "prov_fax": rx.practice.fax,
            "prov_addr1": rx.practice.line1,
            "prov_city": rx.practice.city,
            "prov_st": rx.practice.state,
            "prov_zip": rx.practice.postal_code,
            "dx1_cd": p.diagnoses[0][0],
            "dx1_desc": p.diagnoses[0][1],
            "dx2_cd": dx2[0],
            "dx2_desc": dx2[1],
        }
    )


CLINIC_A_LINKS: dict[str, str] = {
    "patient.mrn": "mrn",
    "patient.name.full": "pt_full_nm",
    "patient.name.given": "pt_first_nm",
    "patient.name.middle": "pt_mid_nm",
    "patient.name.family": "pt_last_nm",
    "patient.birth_date": "pt_dob",
    "patient.sex": "pt_sex",
    "patient.address.line1": "pt_addr1",
    "patient.address.line2": "pt_addr2",
    "patient.address.city": "pt_city",
    "patient.address.state": "pt_st",
    "patient.address.postal_code": "pt_zip",
    "patient.phone": "pt_phone",
    "patient.email": "pt_email",
    "patient.allergies": "pt_allergies",
    "patient.current_medications": "current_meds",
    "coverage.payer_name": "ins_payer_nm",
    "coverage.plan_name": "ins_plan_nm",
    "coverage.member_id": "ins_member_no",
    "coverage.group_number": "ins_group_no",
    "coverage.rx_bin": "ins_rx_bin",
    "coverage.rx_pcn": "ins_rx_pcn",
    "coverage.secondary.payer_name": "ins2_payer_nm",
    "coverage.secondary.member_id": "ins2_member_no",
    "prescriber.name.full": "prov_full_nm",
    "prescriber.name.given": "prov_first_nm",
    "prescriber.name.family": "prov_last_nm",
    "prescriber.npi": "prov_npi",
    "prescriber.specialty": "prov_specialty",
    "prescriber.organization_name": "prov_practice_nm",
    "prescriber.phone": "prov_phone",
    "prescriber.fax": "prov_fax",
    "prescriber.address.line1": "prov_addr1",
    "prescriber.address.city": "prov_city",
    "prescriber.address.state": "prov_st",
    "prescriber.address.postal_code": "prov_zip",
    "diagnosis.primary.icd10": "dx1_cd",
    "diagnosis.primary.description": "dx1_desc",
    "diagnosis.secondary.icd10": "dx2_cd",
    "diagnosis.secondary.description": "dx2_desc",
}

# --------------------------------------------------------------------------- Clinic B (nested)

_STR = {"type": "string", "minLength": 1}

CLINIC_B_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Lakeshore Specialty Partners patient record",
    "type": "object",
    "$defs": {
        "humanName": {
            "type": "object",
            "properties": {"text": _STR, "given": _STR, "middle": _STR, "family": _STR},
            "required": ["text", "given", "family"],
            "additionalProperties": False,
        },
        "address": {
            "type": "object",
            "properties": {
                "line": {"type": "array", "items": _STR, "minItems": 1, "maxItems": 2},
                "city": _STR,
                "state": {"type": "string", "pattern": r"^[A-Z]{2}$"},
                "postalCode": _STR,
            },
            "required": ["line", "city", "state", "postalCode"],
            "additionalProperties": False,
        },
        "coverage": {
            "type": "object",
            "properties": {
                "priority": {"type": "integer", "minimum": 1},
                "payer": _STR,
                "plan": _STR,
                "memberId": _STR,
                "groupNumber": _STR,
                "pharmacy": {
                    "type": "object",
                    "properties": {"bin": _STR, "pcn": _STR},
                    "additionalProperties": False,
                },
            },
            "required": ["priority", "payer", "memberId"],
            "additionalProperties": False,
        },
    },
    "properties": {
        "mrn": _STR,
        "name": {"$ref": "#/$defs/humanName"},
        "birthDate": {"type": "string", "pattern": r"^\d{2}/\d{2}/\d{4}$"},
        "gender": _STR,
        "address": {"$ref": "#/$defs/address"},
        "contact": {
            "type": "object",
            "properties": {"phone": _STR, "email": _STR},
            "required": ["phone"],
            "additionalProperties": False,
        },
        "allergyNotes": _STR,
        "medicationSummary": _STR,
        "coverages": {"type": "array", "items": {"$ref": "#/$defs/coverage"}, "minItems": 1},
        "careTeam": {
            "type": "object",
            "properties": {
                "provider": {
                    "type": "object",
                    "properties": {
                        "name": {"$ref": "#/$defs/humanName"},
                        "npi": {"type": "string", "pattern": r"^\d{10}$"},
                        "specialty": _STR,
                    },
                    "required": ["name", "npi"],
                    "additionalProperties": False,
                },
                "organization": {
                    "type": "object",
                    "properties": {
                        "name": _STR,
                        "phone": _STR,
                        "fax": _STR,
                        "address": {"$ref": "#/$defs/address"},
                    },
                    "required": ["name"],
                    "additionalProperties": False,
                },
            },
            "required": ["provider"],
            "additionalProperties": False,
        },
        "conditions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"code": _STR, "display": _STR},
                "required": ["code", "display"],
                "additionalProperties": False,
            },
            "minItems": 1,
        },
    },
    "required": ["mrn", "name", "birthDate", "gender", "address", "contact", "coverages", "careTeam", "conditions"],
    "additionalProperties": False,
}


def _clinic_b_record(p: Person) -> dict[str, Any]:
    rx = p.prescriber
    org = rx.practice
    return _compact(
        {
            "mrn": p.mrn,
            "name": _compact({"text": p.full_name, "given": p.given, "middle": p.middle, "family": p.family}),
            "birthDate": p.birth_date,
            "gender": p.sex,
            "address": {
                "line": [line for line in (p.line1, p.line2) if line],
                "city": p.city,
                "state": p.state,
                "postalCode": p.postal_code,
            },
            "contact": _compact({"phone": p.phone, "email": p.email}),
            "allergyNotes": p.allergies,
            "medicationSummary": p.current_medications,
            "coverages": [
                _compact(
                    {
                        "priority": n + 1,
                        "payer": c.payer_name,
                        "plan": c.plan_name,
                        "memberId": c.member_id,
                        "groupNumber": c.group_number,
                        "pharmacy": {"bin": c.rx_bin, "pcn": c.rx_pcn},
                    }
                )
                for n, c in enumerate(p.coverages)
            ],
            "careTeam": {
                "provider": {
                    "name": {"text": rx.full_name, "given": rx.given, "family": rx.family},
                    "npi": rx.npi,
                    "specialty": rx.specialty,
                },
                "organization": {
                    "name": org.name,
                    "phone": org.phone,
                    "fax": org.fax,
                    "address": {
                        "line": [org.line1],
                        "city": org.city,
                        "state": org.state,
                        "postalCode": org.postal_code,
                    },
                },
            },
            "conditions": [{"code": code, "display": desc} for code, desc in p.diagnoses],
        }
    )


CLINIC_B_LINKS: dict[str, str] = {
    "patient.mrn": "mrn",
    "patient.name.full": "name.text",
    "patient.name.given": "name.given",
    "patient.name.middle": "name.middle",
    "patient.name.family": "name.family",
    "patient.birth_date": "birthDate",
    "patient.sex": "gender",
    "patient.address.line1": "address.line[0]",
    "patient.address.line2": "address.line[1]",
    "patient.address.city": "address.city",
    "patient.address.state": "address.state",
    "patient.address.postal_code": "address.postalCode",
    "patient.phone": "contact.phone",
    "patient.email": "contact.email",
    "patient.allergies": "allergyNotes",
    "patient.current_medications": "medicationSummary",
    "coverage.payer_name": "coverages[0].payer",
    "coverage.plan_name": "coverages[0].plan",
    "coverage.member_id": "coverages[0].memberId",
    "coverage.group_number": "coverages[0].groupNumber",
    "coverage.rx_bin": "coverages[0].pharmacy.bin",
    "coverage.rx_pcn": "coverages[0].pharmacy.pcn",
    "coverage.secondary.payer_name": "coverages[1].payer",
    "coverage.secondary.member_id": "coverages[1].memberId",
    "prescriber.name.full": "careTeam.provider.name.text",
    "prescriber.name.given": "careTeam.provider.name.given",
    "prescriber.name.family": "careTeam.provider.name.family",
    "prescriber.npi": "careTeam.provider.npi",
    "prescriber.specialty": "careTeam.provider.specialty",
    "prescriber.organization_name": "careTeam.organization.name",
    "prescriber.phone": "careTeam.organization.phone",
    "prescriber.fax": "careTeam.organization.fax",
    "prescriber.address.line1": "careTeam.organization.address.line[0]",
    "prescriber.address.city": "careTeam.organization.address.city",
    "prescriber.address.state": "careTeam.organization.address.state",
    "prescriber.address.postal_code": "careTeam.organization.address.postalCode",
    "diagnosis.primary.icd10": "conditions[0].code",
    "diagnosis.primary.description": "conditions[0].display",
    "diagnosis.secondary.icd10": "conditions[1].code",
    "diagnosis.secondary.description": "conditions[1].display",
}

# --------------------------------------------------------------------------- Registry

CLINICS: list[ClinicDef] = [
    ClinicDef(
        slug="riverside-family-medicine",
        name="Riverside Family Medicine",
        seed=1101,
        specialties=["Family Medicine", "Internal Medicine"],
        json_schema=CLINIC_A_SCHEMA,
        links=CLINIC_A_LINKS,
        to_record=_clinic_a_record,
    ),
    ClinicDef(
        slug="lakeshore-specialty-partners",
        name="Lakeshore Specialty Partners",
        seed=2202,
        specialties=["Rheumatology", "Dermatology", "Gastroenterology", "Neurology"],
        json_schema=CLINIC_B_SCHEMA,
        links=CLINIC_B_LINKS,
        to_record=_clinic_b_record,
    ),
]
