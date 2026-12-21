"""Canonical schema v0.

Names follow FHIR R4 where a counterpart exists. Common variants (full name as well as given and family
name) are separate fields because v1 inserts values as is. M1 adds fields as reviewers approve
LLM proposals.

Categories: patient, coverage, prescriber, diagnosis, request. "request" fields describe a single prior auth
request (drug, procedure, urgency). No clinic links them: the user types them in at fill time.
"""

from typing import NamedTuple


class CanonicalFieldDef(NamedTuple):
    key: str
    label: str
    value_type: str  # string | date | phone | email | code | text
    category: str
    description: str = ""


CANONICAL_FIELDS: list[CanonicalFieldDef] = [
    # Patient
    CanonicalFieldDef("patient.mrn", "Patient medical record number", "string", "patient"),
    CanonicalFieldDef("patient.name.full", "Patient full name", "string", "patient", "Given name followed by family name"),
    CanonicalFieldDef("patient.name.given", "Patient first name", "string", "patient"),
    CanonicalFieldDef("patient.name.middle", "Patient middle name", "string", "patient"),
    CanonicalFieldDef("patient.name.family", "Patient last name", "string", "patient"),
    CanonicalFieldDef("patient.birth_date", "Patient date of birth", "date", "patient", "MM/DD/YYYY"),
    CanonicalFieldDef("patient.sex", "Patient sex", "string", "patient"),
    CanonicalFieldDef("patient.address.line1", "Patient street address", "string", "patient"),
    CanonicalFieldDef("patient.address.line2", "Patient address line 2", "string", "patient"),
    CanonicalFieldDef("patient.address.city", "Patient city", "string", "patient"),
    CanonicalFieldDef("patient.address.state", "Patient state", "string", "patient", "Two-letter state code"),
    CanonicalFieldDef("patient.address.postal_code", "Patient ZIP code", "string", "patient"),
    CanonicalFieldDef("patient.phone", "Patient phone", "phone", "patient"),
    CanonicalFieldDef("patient.email", "Patient email", "email", "patient"),
    CanonicalFieldDef("patient.allergies", "Patient allergies", "text", "patient"),
    CanonicalFieldDef("patient.current_medications", "Patient current medications", "text", "patient"),
    # Coverage
    CanonicalFieldDef("coverage.payer_name", "Primary insurance name", "string", "coverage"),
    CanonicalFieldDef("coverage.plan_name", "Primary insurance plan", "string", "coverage"),
    CanonicalFieldDef("coverage.member_id", "Primary member ID", "string", "coverage", "Also called subscriber or insurance ID"),
    CanonicalFieldDef("coverage.group_number", "Primary group number", "string", "coverage"),
    CanonicalFieldDef("coverage.rx_bin", "Pharmacy BIN", "string", "coverage", "Six-digit pharmacy benefit routing number"),
    CanonicalFieldDef("coverage.rx_pcn", "Pharmacy PCN", "string", "coverage", "Processor control number"),
    CanonicalFieldDef("coverage.secondary.payer_name", "Secondary insurance name", "string", "coverage"),
    CanonicalFieldDef("coverage.secondary.member_id", "Secondary member ID", "string", "coverage"),
    # Prescriber / requesting provider
    CanonicalFieldDef("prescriber.name.full", "Prescriber full name", "string", "prescriber"),
    CanonicalFieldDef("prescriber.name.given", "Prescriber first name", "string", "prescriber"),
    CanonicalFieldDef("prescriber.name.family", "Prescriber last name", "string", "prescriber"),
    CanonicalFieldDef("prescriber.npi", "Prescriber NPI", "code", "prescriber", "10-digit National Provider Identifier"),
    CanonicalFieldDef("prescriber.specialty", "Prescriber specialty", "string", "prescriber"),
    CanonicalFieldDef("prescriber.organization_name", "Practice or facility name", "string", "prescriber"),
    CanonicalFieldDef("prescriber.phone", "Prescriber phone", "phone", "prescriber"),
    CanonicalFieldDef("prescriber.fax", "Prescriber fax", "phone", "prescriber"),
    CanonicalFieldDef("prescriber.address.line1", "Prescriber street address", "string", "prescriber"),
    CanonicalFieldDef("prescriber.address.city", "Prescriber city", "string", "prescriber"),
    CanonicalFieldDef("prescriber.address.state", "Prescriber state", "string", "prescriber"),
    CanonicalFieldDef("prescriber.address.postal_code", "Prescriber ZIP code", "string", "prescriber"),
    # Diagnosis
    CanonicalFieldDef("diagnosis.primary.icd10", "Primary diagnosis code (ICD-10)", "code", "diagnosis"),
    CanonicalFieldDef("diagnosis.primary.description", "Primary diagnosis description", "string", "diagnosis"),
    CanonicalFieldDef("diagnosis.secondary.icd10", "Secondary diagnosis code (ICD-10)", "code", "diagnosis"),
    CanonicalFieldDef("diagnosis.secondary.description", "Secondary diagnosis description", "string", "diagnosis"),
    # Request (typed in at fill time)
    CanonicalFieldDef("request.urgency", "Request urgency", "string", "request", "Standard or expedited/urgent"),
    CanonicalFieldDef("request.medication.name", "Requested medication name", "string", "request"),
    CanonicalFieldDef("request.medication.strength", "Requested medication strength", "string", "request"),
    CanonicalFieldDef("request.medication.ndc", "Requested medication NDC", "code", "request"),
    CanonicalFieldDef("request.medication.quantity", "Requested quantity", "string", "request"),
    CanonicalFieldDef("request.medication.days_supply", "Requested days' supply", "string", "request"),
    CanonicalFieldDef("request.medication.directions", "Directions for use", "text", "request"),
    CanonicalFieldDef("request.procedure.cpt", "Requested procedure code (CPT/HCPCS)", "code", "request"),
    CanonicalFieldDef("request.procedure.description", "Requested procedure description", "string", "request"),
    CanonicalFieldDef("request.service.start_date", "Requested start date of service", "date", "request"),
    CanonicalFieldDef("request.clinical_rationale", "Clinical rationale", "text", "request"),
]
