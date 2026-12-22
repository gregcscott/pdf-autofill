import { stubApi } from "./stubs";
import type {
  AnswerKeySaved,
  CanonicalField,
  CanonicalFieldCreate,
  Clinic,
  FilledPdf,
  FillPreview,
  PatientDetail,
  PatientListItem,
  TemplateDetail,
  TemplateField,
  TemplateFieldUpdate,
  TemplateStatus,
  TemplateSummary,
} from "./types";

/** Everything the UI needs from the backend. Each feature adds methods here first, with a stub. */
export interface Api {
  listClinics(): Promise<Clinic[]>;
  listPatients(clinicId: number): Promise<PatientListItem[]>;
  getPatient(id: number): Promise<PatientDetail>;
  listCanonicalFields(): Promise<CanonicalField[]>;
  createCanonicalField(body: CanonicalFieldCreate): Promise<CanonicalField>;

  listTemplates(status?: TemplateStatus): Promise<TemplateSummary[]>;
  /** Uploads and ingests a PDF. Synchronous: takes up to a minute or two. */
  uploadTemplate(file: File, payer: string, name: string): Promise<TemplateDetail>;
  getTemplate(id: number): Promise<TemplateDetail>;
  retryIngestion(id: number): Promise<TemplateDetail>;
  updateField(templateId: number, fieldId: number, update: TemplateFieldUpdate): Promise<TemplateField>;
  approveTemplate(id: number): Promise<TemplateDetail>;
  deleteTemplate(id: number): Promise<void>;
  saveAnswerKey(id: number): Promise<AnswerKeySaved>;
  pageImageUrl(templateId: number, page: number, width: number): string;

  /** Every field of a ready template with the value it starts with for this patient. Saves nothing. */
  previewFill(templateId: number, patientId: number): Promise<FillPreview>;
  /** Fill with the final values (field id -> value) and get the flattened PDF. Saves nothing. */
  fillPdf(templateId: number, values: Record<number, string>): Promise<FilledPdf>;
}

export class ApiError extends Error {
  readonly status: number;
  /** Extra details some errors carry, e.g. the existing template's id for a duplicate upload. */
  readonly detail: Record<string, unknown>;

  constructor(status: number, message: string, detail: Record<string, unknown> = {}) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

async function errorFrom(response: Response): Promise<ApiError> {
  let message = `${response.status} ${response.statusText}`;
  let detail: Record<string, unknown> = {};
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") {
      message = body.detail;
    } else if (Array.isArray(body.detail)) {
      // FastAPI validation errors
      message = body.detail.map((d: { msg?: string }) => d.msg).join("; ");
    } else if (body.detail && typeof body.detail === "object") {
      detail = body.detail as Record<string, unknown>;
      if (typeof detail.message === "string") message = detail.message;
    }
  } catch {
    // not JSON; keep the status text
  }
  return new ApiError(response.status, message, detail);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, init);
  if (!response.ok) throw await errorFrom(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** The filename from a Content-Disposition header, preferring the UTF-8 form. */
function filenameFrom(disposition: string | null, fallback: string): string {
  const utf8 = disposition?.match(/filename\*=UTF-8''([^;]+)/i);
  if (utf8) return decodeURIComponent(utf8[1]);
  return disposition?.match(/filename="([^"]+)"/i)?.[1] ?? fallback;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

const httpApi: Api = {
  listClinics: () => request("/clinics"),
  listPatients: (clinicId) => request(`/patients?clinic_id=${clinicId}`),
  getPatient: (id) => request(`/patients/${id}`),
  listCanonicalFields: () => request("/canonical-fields"),
  createCanonicalField: (body) => request("/canonical-fields", json("POST", body)),

  listTemplates: (status) => request(status ? `/templates?status=${status}` : "/templates"),
  uploadTemplate: (file, payer, name) => {
    const form = new FormData();
    form.append("file", file);
    form.append("payer", payer);
    form.append("name", name);
    return request("/templates", { method: "POST", body: form });
  },
  getTemplate: (id) => request(`/templates/${id}`),
  retryIngestion: (id) => request(`/templates/${id}/ingest`, { method: "POST" }),
  updateField: (templateId, fieldId, update) =>
    request(`/templates/${templateId}/fields/${fieldId}`, json("PATCH", update)),
  approveTemplate: (id) => request(`/templates/${id}/approve`, { method: "POST" }),
  deleteTemplate: (id) => request(`/templates/${id}`, { method: "DELETE" }),
  saveAnswerKey: (id) => request(`/templates/${id}/answer-key`, { method: "POST" }),
  pageImageUrl: (templateId, page, width) => `/api/templates/${templateId}/pages/${page}.png?width=${width}`,

  previewFill: (templateId, patientId) =>
    request("/fills/preview", json("POST", { template_id: templateId, patient_id: patientId })),
  fillPdf: async (templateId, values) => {
    const response = await fetch("/api/fills/pdf", json("POST", { template_id: templateId, values }));
    if (!response.ok) throw await errorFrom(response);
    return {
      blob: await response.blob(),
      filename: filenameFrom(response.headers.get("Content-Disposition"), "filled-form.pdf"),
      pageCount: Number(response.headers.get("X-Page-Count") ?? 0),
      continuedFields: Number(response.headers.get("X-Continued-Fields") ?? 0),
    };
  },
};

/** Set VITE_API_STUBS=1 (npm run dev:stubs) to build screens before their API exists. */
export const usingStubs = import.meta.env.VITE_API_STUBS === "1";

export const api: Api = usingStubs ? stubApi : httpApi;
