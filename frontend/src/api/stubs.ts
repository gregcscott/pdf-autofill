// Stub responses for building screens before the API exists (npm run dev:stubs).
import { ApiError, type Api } from "./client";
import type {
  CanonicalField,
  CanonicalFieldCreate,
  Clinic,
  FieldType,
  FillField,
  FillPreview,
  PatientDetail,
  Rect,
  TemplateDetail,
  TemplateField,
  TemplateSummary,
} from "./types";

const clinics: Clinic[] = [
  { id: 1, slug: "lakeshore-specialty-partners", name: "Lakeshore Specialty Partners", patient_count: 2 },
  { id: 2, slug: "riverside-family-medicine", name: "Riverside Family Medicine", patient_count: 1 },
];

const patients: PatientDetail[] = [
  {
    id: 101,
    clinic_id: 1,
    summary: {
      name: "José Núñez Peña",
      birth_date: "03/14/1971",
      sex: "Male",
      payer_name: "Aetna",
      member_id: "W1234567890",
      mrn: "02000001",
    },
    data: {
      mrn: "02000001",
      name: { text: "José Núñez Peña", given: "José", family: "Núñez Peña" },
      birthDate: "03/14/1971",
      gender: "Male",
      coverages: [{ priority: 1, payer: "Aetna", memberId: "W1234567890" }],
    },
    canonical: {
      "patient.mrn": "02000001",
      "patient.name.full": "José Núñez Peña",
      "patient.name.given": "José",
      "patient.name.family": "Núñez Peña",
      "patient.birth_date": "03/14/1971",
      "patient.sex": "Male",
      "coverage.payer_name": "Aetna",
      "coverage.member_id": "W1234567890",
    },
  },
  {
    id: 102,
    clinic_id: 1,
    summary: {
      name: "Hương Nguyễn",
      birth_date: "11/02/1988",
      sex: "Female",
      payer_name: "Cigna",
      member_id: "U0098765432",
      mrn: "02000002",
    },
    data: { mrn: "02000002", name: { text: "Hương Nguyễn", given: "Hương", family: "Nguyễn" } },
    canonical: { "patient.name.full": "Hương Nguyễn", "patient.mrn": "02000002" },
  },
  {
    id: 201,
    clinic_id: 2,
    summary: {
      name: "Dana Whitaker",
      birth_date: "07/30/1959",
      sex: "Female",
      payer_name: "Humana",
      member_id: "H5550001111",
      mrn: "01000001",
    },
    data: { mrn: "01000001", pt_first_nm: "Dana", pt_last_nm: "Whitaker", pt_full_nm: "Dana Whitaker" },
    canonical: { "patient.name.full": "Dana Whitaker", "patient.mrn": "01000001" },
  },
];

const cf = (key: string, label: string, category: CanonicalField["category"], value_type: CanonicalField["value_type"] = "string"): CanonicalField => ({
  key,
  label,
  description: "",
  value_type,
  category,
  source: "seed",
});

const canonicalFields: CanonicalField[] = [
  cf("patient.mrn", "Patient medical record number", "patient"),
  cf("patient.name.full", "Patient full name", "patient"),
  cf("patient.name.given", "Patient first name", "patient"),
  cf("patient.name.family", "Patient last name", "patient"),
  { ...cf("patient.birth_date", "Patient date of birth", "patient", "date"), description: "MM/DD/YYYY" },
  cf("patient.sex", "Patient sex", "patient"),
  cf("patient.phone", "Patient phone", "patient", "phone"),
  cf("coverage.payer_name", "Primary insurance name", "coverage"),
  cf("coverage.member_id", "Primary member ID", "coverage"),
  cf("coverage.group_number", "Primary group number", "coverage"),
  cf("prescriber.name.full", "Prescriber full name", "prescriber"),
  cf("prescriber.npi", "Prescriber NPI", "prescriber", "code"),
  cf("prescriber.phone", "Prescriber phone", "prescriber", "phone"),
  cf("prescriber.fax", "Prescriber fax", "prescriber", "phone"),
  cf("servicing_provider.name", "Servicing provider or facility name", "provider"),
  cf("diagnosis.primary.icd10", "Primary diagnosis code (ICD-10)", "diagnosis", "code"),
  cf("request.urgency", "Request urgency", "request"),
  cf("request.date", "Request date", "request", "date"),
  cf("request.medication.name", "Requested medication name", "request"),
  cf("request.clinical_rationale", "Clinical rationale", "request", "text"),
];

// ----------------------------------------------------------------------------- templates

let nextId = 1000;

function field(
  number: number,
  name: string,
  field_type: FieldType,
  rect: Rect,
  label: string,
  canonical_key: string | null,
  confidence: number,
  extra: Partial<TemplateField> = {},
): TemplateField {
  return {
    id: nextId++,
    number,
    pdf_field_name: name,
    field_type,
    page: 0,
    rect,
    widgets: [{ page: 0, rect, export_value: field_type === "checkbox" ? "On" : null }],
    options: [],
    export_values: field_type === "checkbox" ? ["On"] : [],
    max_len: null,
    flags: [],
    format_action: null,
    tooltip: null,
    nearby_text: null,
    label,
    description: "",
    section: "",
    canonical_key,
    proposed_canonical_field: null,
    option_labels: {},
    confidence,
    reviewed: false,
    ...extra,
  };
}

function demoFields(): TemplateField[] {
  const sexWidgets = [
    { page: 0, rect: [470, 236, 478, 244] as Rect, export_value: "_M_On" },
    { page: 0, rect: [500, 236, 508, 244] as Rect, export_value: "_F_On" },
  ];
  return [
    field(1, "Date", "text", [458, 100, 558, 113], "Request date", "request.date", 0.92, { tooltip: "Date", nearby_text: "left: Date:" }),
    field(2, "Urgent", "checkbox", [72, 138, 80, 146], "Urgent review requested", "request.urgency", 0.84, { section: "Request" }),
    field(3, "Name", "text", [110, 235, 300, 249], "Patient name", "patient.name.full", 0.95, { section: "Patient Information", tooltip: "Name", nearby_text: "left: Name:" }),
    field(4, "DOB", "text", [330, 235, 440, 249], "Patient date of birth", "patient.birth_date", 0.97, { section: "Patient Information" }),
    field(5, "RadioButton", "radio", sexWidgets[0].rect, "Patient sex", "patient.sex", 0.88, {
      section: "Patient Information",
      widgets: sexWidgets,
      export_values: ["_M_On", "_F_On"],
      option_labels: { _M_On: "Male", _F_On: "Female" },
    }),
    field(6, "Medicaid Assistance Number", "text", [172, 254, 320, 268], "Medicaid ID number", "coverage.member_id", 0.9, { section: "Patient Information" }),
    field(7, "Language", "text", [380, 254, 540, 268], "Preferred language", null, 0.45, {
      section: "Patient Information",
      proposed_canonical_field: {
        key: "patient.preferred_language",
        label: "Patient preferred language",
        description: "Language the patient prefers for communication",
        value_type: "string",
        category: "patient",
      },
    }),
    field(8, "Name-0", "text", [110, 330, 330, 344], "Prescriber name", "prescriber.name.full", 0.93, { section: "Prescriber Information" }),
    field(9, "NPI", "text", [360, 330, 480, 344], "Prescriber NPI", "prescriber.npi", 0.99, { section: "Prescriber Information" }),
    field(10, "Fax", "text", [360, 352, 480, 366], "Prescriber fax", "prescriber.fax", 0.55, { section: "Prescriber Information" }),
    field(11, "Medication", "text", [140, 430, 330, 444], "Medication", "request.medication.name", 0.91, { section: "Prescription Information" }),
    field(12, "Rationale", "text", [190, 480, 560, 520], "Rationale for this request", "request.clinical_rationale", 0.8, {
      section: "Prescription Information",
      flags: ["multiline"],
    }),
    field(13, "Attest1", "checkbox", [72, 570, 80, 578], "Attests the medication is not part of a clinical trial", null, 0.9, { section: "Attestation" }),
    field(14, "Prescribers Signature", "signature", [150, 700, 340, 716], "Prescriber signature", null, 0.98, { section: "Signature" }),
  ];
}

function summarize(t: TemplateDetail): TemplateDetail {
  return {
    ...t,
    field_count: t.fields.length,
    linked_count: t.fields.filter((f) => f.canonical_key).length,
    proposal_count: t.fields.filter((f) => f.proposed_canonical_field && !f.canonical_key).length,
    reviewed_count: t.fields.filter((f) => f.reviewed).length,
  };
}

function makeTemplate(id: number, payer: string, name: string, status: TemplateDetail["status"]): TemplateDetail {
  const now = new Date().toISOString();
  return summarize({
    id,
    payer,
    name,
    version: 1,
    filename: `${name.toLowerCase().replace(/\W+/g, "-")}.pdf`,
    status,
    pdf_kind: "acroform",
    page_count: 1,
    error: status === "failed" ? "Labeling failed. Page 1: The labeling request timed out." : null,
    field_count: 0,
    linked_count: 0,
    proposal_count: 0,
    reviewed_count: 0,
    created_at: now,
    updated_at: now,
    pages: [{ index: 0, width: 612, height: 792 }],
    fields: demoFields(),
    ingest_meta: { labeler: "stub", model: "stub" },
    sample_form_id: id === 1 ? "maryland-medicaid-general" : null,
  });
}

const templates: TemplateDetail[] = [
  makeTemplate(1, "Maryland Medicaid", "General Prior Authorization Form", "needs_review"),
  makeTemplate(2, "Texas Department of Insurance", "Standard PA Request: Prescription Drugs", "ready"),
  makeTemplate(3, "Aetna", "Precertification Request for Prescription Medications", "failed"),
];

function findTemplate(id: number): TemplateDetail {
  const t = templates.find((x) => x.id === id);
  if (!t) throw new ApiError(404, "Template not found");
  return t;
}

function toSummary(t: TemplateDetail): TemplateSummary {
  const { pages: _p, fields: _f, ingest_meta: _m, sample_form_id: _s, ...summary } = t;
  return summary;
}

/** A gray sketch of a form page, with a line under each field, standing in for the rendered PDF page. */
function stubPageSvg(t: TemplateDetail): string {
  const lines = t.fields
    .flatMap((f) => f.widgets)
    .map(({ rect: [x0, , x1, y1] }) => `<line x1="${x0}" y1="${y1}" x2="${x1}" y2="${y1}" stroke="#999" />`)
    .join("");
  const captions = t.fields
    .map((f) => `<text x="${Math.max(8, f.rect[0] - 4)}" y="${f.rect[1] - 3}" font-size="7" fill="#555">${f.label}</text>`)
    .join("");
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 612 792"><rect width="612" height="792" fill="white"/>` +
    `<text x="72" y="60" font-size="16" font-weight="bold">${t.name}</text>` +
    `<text x="72" y="78" font-size="10" fill="#555">${t.payer} (stub page image)</text>${lines}${captions}</svg>`
  );
}

const delay = <T,>(value: T, ms = 150): Promise<T> =>
  new Promise((resolve) => setTimeout(() => resolve(structuredClone(value)), ms));

export const stubApi: Api = {
  listClinics: () => delay(clinics),
  listPatients: (clinicId) =>
    delay(patients.filter((p) => p.clinic_id === clinicId).map(({ id, clinic_id, summary }) => ({ id, clinic_id, summary }))),
  getPatient: (id) => {
    const patient = patients.find((p) => p.id === id);
    return patient ? delay(patient) : Promise.reject(new Error("Patient not found"));
  },
  listCanonicalFields: () => delay(canonicalFields),
  createCanonicalField: async (body: CanonicalFieldCreate) => {
    if (canonicalFields.some((f) => f.key === body.key)) throw new ApiError(409, `The canonical field ${body.key} already exists.`);
    const { template_field_id, ...rest } = body;
    const created: CanonicalField = { ...rest, source: "review" };
    canonicalFields.push(created);
    for (const t of templates) {
      for (const f of t.fields) {
        if (f.id === template_field_id) {
          f.canonical_key = body.key;
          f.proposed_canonical_field = null;
        }
      }
      Object.assign(t, summarize(t));
    }
    return delay(created);
  },

  listTemplates: (status) => delay(templates.filter((t) => !status || t.status === status).map(toSummary)),
  uploadTemplate: async (file, payer, name) => {
    if (!file.name.toLowerCase().endsWith(".pdf")) throw new ApiError(422, "That file isn't a PDF.");
    const t = makeTemplate(Math.max(...templates.map((x) => x.id)) + 1, payer, name, "needs_review");
    t.filename = file.name;
    templates.push(t);
    return delay(t, 2500);
  },
  getTemplate: async (id) => delay(findTemplate(id)),
  retryIngestion: async (id) => {
    const t = findTemplate(id);
    Object.assign(t, { status: "needs_review", error: null });
    return delay(t, 2000);
  },
  updateField: async (templateId, fieldId, update) => {
    const t = findTemplate(templateId);
    const f = t.fields.find((x) => x.id === fieldId);
    if (!f) throw new ApiError(404, "Field not found");
    if (update.canonical_key) f.proposed_canonical_field = null;
    Object.assign(f, update);
    Object.assign(t, summarize(t));
    return delay(f);
  },
  approveTemplate: async (id) => {
    const t = findTemplate(id);
    const pending = t.fields.filter((f) => f.proposed_canonical_field && !f.canonical_key);
    if (pending.length) {
      throw new ApiError(409, `${pending.length} proposed canonical field(s) still need a decision (field ${pending.map((f) => f.number).join(", ")}).`);
    }
    t.fields.forEach((f) => (f.reviewed = true));
    Object.assign(t, summarize({ ...t, status: "ready" }));
    return delay(t);
  },
  deleteTemplate: async (id) => {
    templates.splice(templates.indexOf(findTemplate(id)), 1);
    return delay(undefined);
  },
  saveAnswerKey: async (id) => {
    const t = findTemplate(id);
    if (!t.sample_form_id) throw new ApiError(404, "Not a sample form.");
    return delay({ form_id: t.sample_form_id, path: `samples/answer-keys/${t.sample_form_id}.json`, fields: t.fields.length });
  },
  pageImageUrl: (templateId) => `data:image/svg+xml;charset=utf-8,${encodeURIComponent(stubPageSvg(findTemplate(templateId)))}`,

  previewFill: async (templateId, patientId) => {
    const t = findTemplate(templateId);
    if (t.status !== "ready") throw new ApiError(409, "Only templates marked ready can be filled. Finish reviewing this one first.");
    const patient = patients.find((p) => p.id === patientId);
    if (!patient) throw new ApiError(404, "Patient not found");
    const preview: FillPreview = {
      template: { id: t.id, payer: t.payer, name: t.name, version: t.version, page_count: t.page_count, pages: t.pages },
      patient: { id: patient.id, clinic_id: patient.clinic_id, summary: patient.summary },
      fields: t.fields.map((f) => stubFillField(f, patient)),
    };
    return delay(preview, 300);
  },
  fillPdf: async (templateId, values) => {
    const t = findTemplate(templateId);
    const lines = t.fields.filter((f) => values[f.id]).map((f) => `${f.number}. ${f.label}: ${values[f.id]}`);
    const blob = new Blob([stubPdf([`${t.payer}: ${t.name} (stub PDF)`, ...lines])], { type: "application/pdf" });
    return delay({ blob, filename: `${t.payer} ${t.name} (filled).pdf`, pageCount: 1, continuedFields: 0 }, 800);
  },
};

/** Same rules as backend/app/fill/service.py: text goes in as is, dropdowns only on an exact match, boxes never. */
function stubFillField(f: TemplateField, patient: PatientDetail): FillField {
  const linked = canonicalFields.find((c) => c.key === f.canonical_key);
  const raw = f.canonical_key ? patient.canonical[f.canonical_key] : undefined;
  const text = raw == null || raw === "" ? null : String(raw);
  let value: string | null = null;
  let record_value: string | null = null;
  if (text && (f.field_type === "checkbox" || f.field_type === "radio")) record_value = text;
  else if (text && f.field_type !== "signature") value = text;
  return {
    id: f.id,
    number: f.number,
    pdf_field_name: f.pdf_field_name,
    field_type: f.field_type,
    page: f.page,
    widgets: f.widgets,
    label: f.label,
    section: f.section,
    description: f.description,
    canonical_key: f.canonical_key,
    canonical_label: linked?.label ?? null,
    category: linked?.category ?? null,
    options: f.options,
    export_values: f.export_values,
    option_labels: f.option_labels,
    max_len: f.max_len,
    flags: f.flags,
    value,
    from_record: value !== null,
    record_value,
    note: null,
  };
}

/** A one-page PDF listing the given lines (ASCII only), standing in for a filled form. */
function stubPdf(lines: string[]): string {
  const escape = (s: string) => s.replace(/[^\x20-\x7e]/g, "?").replace(/[\\()]/g, "\\$&");
  const text = lines.map((line, i) => `BT /F1 10 Tf 54 ${740 - i * 14} Td (${escape(line)}) Tj ET`).join("\n");
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    `<< /Length ${text.length} >>\nstream\n${text}\nendstream`,
  ];
  let out = "%PDF-1.4\n";
  const offsets = objects.map((body, i) => {
    const offset = out.length;
    out += `${i + 1} 0 obj\n${body}\nendobj\n`;
    return offset;
  });
  const xref = out.length;
  out += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  out += offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("");
  out += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return out;
}
