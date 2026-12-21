import { stubApi } from "./stubs";
import type { CanonicalField, Clinic, PatientDetail, PatientListItem } from "./types";

/** Everything the UI needs from the backend. Each feature adds methods here first, with a stub. */
export interface Api {
  listClinics(): Promise<Clinic[]>;
  listPatients(clinicId: number): Promise<PatientListItem[]>;
  getPatient(id: number): Promise<PatientDetail>;
  listCanonicalFields(): Promise<CanonicalField[]>;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`/api${path}`);
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // not JSON; keep the status text
    }
    throw new ApiError(response.status, message);
  }
  return (await response.json()) as T;
}

const httpApi: Api = {
  listClinics: () => getJson("/clinics"),
  listPatients: (clinicId) => getJson(`/patients?clinic_id=${clinicId}`),
  getPatient: (id) => getJson(`/patients/${id}`),
  listCanonicalFields: () => getJson("/canonical-fields"),
};

/** Set VITE_API_STUBS=1 (npm run dev:stubs) to build screens before their API exists. */
export const usingStubs = import.meta.env.VITE_API_STUBS === "1";

export const api: Api = usingStubs ? stubApi : httpApi;
