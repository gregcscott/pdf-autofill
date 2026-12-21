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

export type CanonicalCategory = "patient" | "coverage" | "prescriber" | "diagnosis" | "request";

export interface CanonicalField {
  key: string;
  label: string;
  description: string;
  value_type: string;
  category: CanonicalCategory;
}
