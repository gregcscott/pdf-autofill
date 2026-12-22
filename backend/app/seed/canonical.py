"""Canonical schema v1: the seeded fields.

Names follow FHIR R4 where a counterpart exists. Common variants (full name as well as given and family
name) are separate fields because v1 inserts values as is. Reviewers add more by approving LLM proposals
during template review; those live only in the database (canonical_fields.source = "review").

Categories: patient, coverage, prescriber, provider, diagnosis, request. "prescriber" is the prescribing or
requesting provider; "provider" holds the other providers a form asks about (servicing provider or facility,
primary care provider). "request" fields describe a single prior auth request (drug, procedure, urgency). No
clinic links them: the user types them in at fill time.

v0 had 51 fields. M1 added the fields the sample forms ask for most often (see samples/forms).
"""

from typing import NamedTuple

CATEGORIES = ["patient", "coverage", "prescriber", "provider", "diagnosis", "request"]
VALUE_TYPES = ["string", "date", "phone", "email", "code", "text"]


class CanonicalFieldDef(NamedTuple):
    key: str
    label: str
    value_type: str  # one of VALUE_TYPES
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
    CanonicalFieldDef("patient.address.full", "Patient full address", "string", "patient", "Street, city, state and ZIP on one line"),
    CanonicalFieldDef("patient.phone", "Patient phone", "phone", "patient"),
    CanonicalFieldDef("patient.email", "Patient email", "email", "patient"),
    CanonicalFieldDef("patient.height", "Patient height", "string", "patient", "With units, as stored"),
    CanonicalFieldDef("patient.weight", "Patient weight", "string", "patient", "With units, as stored"),
    CanonicalFieldDef("patient.allergies", "Patient allergies", "text", "patient"),
    CanonicalFieldDef("patient.current_medications", "Patient current medications", "text", "patient"),
    # Coverage
    CanonicalFieldDef("coverage.payer_name", "Primary insurance name", "string", "coverage"),
    CanonicalFieldDef("coverage.plan_name", "Primary insurance plan", "string", "coverage"),
    CanonicalFieldDef("coverage.member_id", "Primary member ID", "string", "coverage", "Also called subscriber or insurance ID"),
    CanonicalFieldDef("coverage.group_number", "Primary group number", "string", "coverage"),
    CanonicalFieldDef("coverage.rx_bin", "Pharmacy BIN", "string", "coverage", "Six-digit pharmacy benefit routing number"),
    CanonicalFieldDef("coverage.rx_pcn", "Pharmacy PCN", "string", "coverage", "Processor control number"),
    CanonicalFieldDef("coverage.rx_group", "Pharmacy group (RxGRP)", "string", "coverage"),
    CanonicalFieldDef("coverage.subscriber.name", "Subscriber name", "string", "coverage", "Policy holder, when not the patient"),
    CanonicalFieldDef("coverage.subscriber.relationship", "Patient's relationship to subscriber", "string", "coverage"),
    CanonicalFieldDef("coverage.payer_phone", "Insurance prior authorization phone", "phone", "coverage", "The payer department the form is sent to"),
    CanonicalFieldDef("coverage.payer_fax", "Insurance prior authorization fax", "phone", "coverage", "The payer department the form is sent to"),
    CanonicalFieldDef("coverage.secondary.payer_name", "Secondary insurance name", "string", "coverage"),
    CanonicalFieldDef("coverage.secondary.member_id", "Secondary member ID", "string", "coverage"),
    CanonicalFieldDef("coverage.secondary.group_number", "Secondary group number", "string", "coverage"),
    # Prescriber / requesting provider
    CanonicalFieldDef("prescriber.name.full", "Prescriber full name", "string", "prescriber"),
    CanonicalFieldDef("prescriber.name.given", "Prescriber first name", "string", "prescriber"),
    CanonicalFieldDef("prescriber.name.family", "Prescriber last name", "string", "prescriber"),
    CanonicalFieldDef("prescriber.npi", "Prescriber NPI", "code", "prescriber", "10-digit National Provider Identifier"),
    CanonicalFieldDef("prescriber.dea", "Prescriber DEA number", "code", "prescriber"),
    CanonicalFieldDef("prescriber.state_license", "Prescriber state license number", "string", "prescriber"),
    CanonicalFieldDef("prescriber.tax_id", "Prescriber or practice tax ID (TIN)", "code", "prescriber"),
    CanonicalFieldDef("prescriber.specialty", "Prescriber specialty", "string", "prescriber"),
    CanonicalFieldDef("prescriber.organization_name", "Practice or facility name", "string", "prescriber"),
    CanonicalFieldDef("prescriber.phone", "Prescriber phone", "phone", "prescriber"),
    CanonicalFieldDef("prescriber.fax", "Prescriber fax", "phone", "prescriber"),
    CanonicalFieldDef("prescriber.email", "Prescriber email", "email", "prescriber"),
    CanonicalFieldDef("prescriber.contact.name", "Office contact name", "string", "prescriber", "Person at the practice handling the request"),
    CanonicalFieldDef("prescriber.contact.phone", "Office contact phone", "phone", "prescriber"),
    CanonicalFieldDef("prescriber.address.line1", "Prescriber street address", "string", "prescriber"),
    CanonicalFieldDef("prescriber.address.city", "Prescriber city", "string", "prescriber"),
    CanonicalFieldDef("prescriber.address.state", "Prescriber state", "string", "prescriber"),
    CanonicalFieldDef("prescriber.address.postal_code", "Prescriber ZIP code", "string", "prescriber"),
    CanonicalFieldDef("prescriber.address.full", "Prescriber full address", "string", "prescriber", "Street, city, state and ZIP on one line"),
    # Other providers
    CanonicalFieldDef("servicing_provider.name", "Servicing provider or facility name", "string", "provider", "Where the service is performed"),
    CanonicalFieldDef("servicing_provider.npi", "Servicing provider or facility NPI", "code", "provider"),
    CanonicalFieldDef("servicing_provider.specialty", "Servicing provider specialty", "string", "provider"),
    CanonicalFieldDef("servicing_provider.phone", "Servicing provider phone", "phone", "provider"),
    CanonicalFieldDef("servicing_provider.fax", "Servicing provider fax", "phone", "provider"),
    CanonicalFieldDef("servicing_provider.address.full", "Servicing provider full address", "string", "provider"),
    CanonicalFieldDef("primary_care_provider.name", "Primary care provider name", "string", "provider"),
    CanonicalFieldDef("primary_care_provider.phone", "Primary care provider phone", "phone", "provider"),
    CanonicalFieldDef("primary_care_provider.fax", "Primary care provider fax", "phone", "provider"),
    # Diagnosis
    CanonicalFieldDef("diagnosis.primary.icd10", "Primary diagnosis code (ICD-10)", "code", "diagnosis"),
    CanonicalFieldDef("diagnosis.primary.description", "Primary diagnosis description", "string", "diagnosis"),
    CanonicalFieldDef("diagnosis.secondary.icd10", "Secondary diagnosis code (ICD-10)", "code", "diagnosis"),
    CanonicalFieldDef("diagnosis.secondary.description", "Secondary diagnosis description", "string", "diagnosis"),
    CanonicalFieldDef("diagnosis.icd_version", "ICD version", "string", "diagnosis", "Usually 10"),
    # Request (typed in at fill time)
    CanonicalFieldDef("request.urgency", "Request urgency", "string", "request", "Standard or expedited/urgent"),
    CanonicalFieldDef("request.urgency_reason", "Reason for urgent review", "text", "request"),
    CanonicalFieldDef("request.type", "Request type", "string", "request", "Initial request, or renewal/continuation"),
    CanonicalFieldDef("request.date", "Request date", "date", "request", "Date the form is completed or signed"),
    CanonicalFieldDef("request.previous_authorization_number", "Previous authorization number", "string", "request"),
    CanonicalFieldDef("request.medication.name", "Requested medication name", "string", "request"),
    CanonicalFieldDef("request.medication.strength", "Requested medication strength", "string", "request"),
    CanonicalFieldDef("request.medication.ndc", "Requested medication NDC", "code", "request"),
    CanonicalFieldDef("request.medication.hcpcs", "Requested medication HCPCS code", "code", "request", "J-code for drugs given in a clinic"),
    CanonicalFieldDef("request.medication.route", "Route of administration", "string", "request"),
    CanonicalFieldDef("request.medication.frequency", "Dosing frequency", "string", "request"),
    CanonicalFieldDef("request.medication.quantity", "Requested quantity", "string", "request"),
    CanonicalFieldDef("request.medication.days_supply", "Requested days' supply", "string", "request"),
    CanonicalFieldDef("request.medication.directions", "Directions for use", "text", "request"),
    CanonicalFieldDef("request.medication.refills", "Refills", "string", "request"),
    CanonicalFieldDef("request.medication.duration", "Expected length of therapy", "string", "request"),
    CanonicalFieldDef("request.medication.start_date", "Medication start date", "date", "request", "When the patient started or will start the drug"),
    CanonicalFieldDef("request.medication.prior_therapies", "Medications tried and failed", "text", "request", "Drugs tried, dates and outcomes"),
    CanonicalFieldDef("request.procedure.cpt", "Requested procedure code (CPT/HCPCS)", "code", "request"),
    CanonicalFieldDef("request.procedure.description", "Requested procedure description", "string", "request"),
    CanonicalFieldDef("request.service.start_date", "Requested start date of service", "date", "request"),
    CanonicalFieldDef("request.service.end_date", "Requested end date of service", "date", "request"),
    CanonicalFieldDef("request.service.setting", "Service setting", "string", "request", "Inpatient, outpatient, office, home"),
    CanonicalFieldDef("request.service.quantity", "Requested units or visits", "string", "request"),
    CanonicalFieldDef("request.clinical_rationale", "Clinical rationale", "text", "request"),
    CanonicalFieldDef("request.additional_information", "Additional information", "text", "request", "Other details for the reviewer"),
]
