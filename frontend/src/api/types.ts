// Mirrors backend/app/schemas.py.

export interface Clinic {
  id: number;
  slug: string;
  name: string;
  patient_count: number;
}

export interface PatientSummary {
  name: string | null;
  birth_date: string | null;
  sex: string | null;
  payer_name: string | null;
  member_id: string | null;
  mrn: string | null;
}

export interface PatientListItem {
  id: number;
  clinic_id: number;
  summary: PatientSummary;
}

export interface PatientDetail extends PatientListItem {
  /** The record exactly as the clinic stores it. */
  data: Record<string, unknown>;
  /** Canonical key -> value, read through the clinic's links. */
  canonical: Record<string, unknown>;
}

export type CanonicalCategory = "patient" | "coverage" | "prescriber" | "provider" | "diagnosis" | "request";

export interface CanonicalField {
  key: string;
  label: string;
  description: string;
  value_type: ValueType;
  category: CanonicalCategory;
  /** "seed", or "review" when a reviewer approved it from an LLM proposal. */
  source: "seed" | "review";
}

export interface CanonicalFieldCreate {
  key: string;
  label: string;
  description: string;
  value_type: ValueType;
  category: CanonicalCategory;
  /** The template field that proposed it; it gets linked to the new field. */
  template_field_id?: number;
}

export type ValueType = "string" | "date" | "phone" | "email" | "code" | "text";

// ----------------------------------------------------------------------------- templates

export type TemplateStatus = "processing" | "needs_review" | "ready" | "failed";

export type FieldType = "text" | "checkbox" | "radio" | "dropdown" | "listbox" | "signature";

/** [x0, y0, x1, y1] in points on the displayed page, origin top left. */
export type Rect = [number, number, number, number];

export interface ProposedCanonicalField {
  key: string;
  label: string;
  description: string;
  value_type: ValueType;
  category: CanonicalCategory;
}

export interface TemplateField {
  id: number;
  /** Reading order from 1. The same number tagged the field on the page image the LLM labeled. */
  number: number;
  pdf_field_name: string;
  field_type: FieldType;
  page: number;
  rect: Rect;
  widgets: { page: number; rect: Rect; export_value: string | null }[];
  options: { value: string; label: string }[];
  export_values: string[];
  max_len: number | null;
  flags: string[];
  format_action: string | null;
  tooltip: string | null;
  nearby_text: string | null;
  label: string;
  description: string;
  section: string;
  canonical_key: string | null;
  proposed_canonical_field: ProposedCanonicalField | null;
  option_labels: Record<string, string>;
  confidence: number | null;
  reviewed: boolean;
}

export type TemplateFieldUpdate = Partial<
  Pick<TemplateField, "label" | "description" | "section" | "canonical_key" | "option_labels" | "reviewed">
> & {
  /** Send null to reject a proposal. */
  proposed_canonical_field?: null;
};

export interface TemplateSummary {
  id: number;
  payer: string;
  name: string;
  version: number;
  filename: string;
  status: TemplateStatus;
  pdf_kind: string;
  page_count: number;
  error: string | null;
  field_count: number;
  linked_count: number;
  proposal_count: number;
  reviewed_count: number;
  created_at: string;
  updated_at: string;
}

export interface TemplateDetail extends TemplateSummary {
  pages: { index: number; width: number; height: number }[];
  fields: TemplateField[];
  ingest_meta: Record<string, unknown>;
  /** Set when the PDF is one of the sample forms; such templates can be saved as answer keys. */
  sample_form_id: string | null;
}

export interface AnswerKeySaved {
  form_id: string;
  path: string;
  fields: number;
}

// ----------------------------------------------------------------------------- fills (nothing about a fill is saved)

export interface FillField {
  id: number;
  number: number;
  pdf_field_name: string;
  field_type: FieldType;
  page: number;
  widgets: { page: number; rect: Rect; export_value: string | null }[];
  label: string;
  section: string;
  description: string;
  canonical_key: string | null;
  canonical_label: string | null;
  /** The canonical field's category. "request" fields are typed in at fill time. */
  category: CanonicalCategory | null;
  options: { value: string; label: string }[];
  export_values: string[];
  option_labels: Record<string, string>;
  max_len: number | null;
  flags: string[];
  /** What to start with: text, a dropdown option's value, or the state name of the box to tick. */
  value: string | null;
  from_record: boolean;
  /** The record's value when it can't go in as is: boxes the user ticks, or a dropdown value no option matches. */
  record_value: string | null;
  note: string | null;
}

export interface FillPreview {
  template: {
    id: number;
    payer: string;
    name: string;
    version: number;
    page_count: number;
    pages: { index: number; width: number; height: number }[];
  };
  patient: PatientListItem;
  fields: FillField[];
}

export interface FilledPdf {
  blob: Blob;
  filename: string;
  pageCount: number;
  /** Fields whose text didn't fit and is printed in full on a continuation sheet at the end. */
  continuedFields: number;
}
