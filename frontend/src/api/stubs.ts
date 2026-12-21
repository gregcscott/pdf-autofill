// Stub responses for building screens before the API exists (npm run dev:stubs).
import type { Api } from "./client";
import type { CanonicalField, Clinic, PatientDetail } from "./types";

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

const canonicalFields: CanonicalField[] = [
  { key: "patient.mrn", label: "Patient medical record number", description: "", value_type: "string", category: "patient" },
  { key: "patient.name.full", label: "Patient full name", description: "", value_type: "string", category: "patient" },
  { key: "patient.name.given", label: "Patient first name", description: "", value_type: "string", category: "patient" },
  { key: "patient.name.family", label: "Patient last name", description: "", value_type: "string", category: "patient" },
  { key: "patient.birth_date", label: "Patient date of birth", description: "MM/DD/YYYY", value_type: "date", category: "patient" },
  { key: "patient.sex", label: "Patient sex", description: "", value_type: "string", category: "patient" },
  { key: "coverage.payer_name", label: "Primary insurance name", description: "", value_type: "string", category: "coverage" },
  { key: "coverage.member_id", label: "Primary member ID", description: "", value_type: "string", category: "coverage" },
  { key: "request.medication.name", label: "Requested medication name", description: "", value_type: "string", category: "request" },
];

const delay = <T,>(value: T): Promise<T> => new Promise((resolve) => setTimeout(() => resolve(structuredClone(value)), 150));

export const stubApi: Api = {
  listClinics: () => delay(clinics),
  listPatients: (clinicId) =>
    delay(patients.filter((p) => p.clinic_id === clinicId).map(({ id, clinic_id, summary }) => ({ id, clinic_id, summary }))),
  getPatient: (id) => {
    const patient = patients.find((p) => p.id === id);
    return patient ? delay(patient) : Promise.reject(new Error("Patient not found"));
  },
  listCanonicalFields: () => delay(canonicalFields),
};
