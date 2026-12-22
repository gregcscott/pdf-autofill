import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { api, ApiError } from "../api/client";
import type { TemplateStatus } from "../api/types";
import { useLoad } from "../useLoad";
import { ErrorBox } from "./PatientsPage";

export const STATUS_LABELS: Record<TemplateStatus, string> = {
  processing: "Processing",
  needs_review: "Needs review",
  ready: "Ready",
  failed: "Failed",
};

export function StatusBadge({ status }: { status: TemplateStatus }) {
  return <span className={`badge status-${status}`}>{STATUS_LABELS[status]}</span>;
}

const FILTERS: { key: TemplateStatus | "all"; label: string }[] = [
  { key: "all", label: "All" },
  { key: "needs_review", label: "Needs review" },
  { key: "ready", label: "Ready" },
  { key: "failed", label: "Failed" },
];

export function TemplatesPage() {
  const templates = useLoad(() => api.listTemplates(), []);
  const [filter, setFilter] = useState<TemplateStatus | "all">("all");
  const [query, setQuery] = useState("");
  const [uploading, setUploading] = useState(false);
  const navigate = useNavigate();

  const counts = useMemo(() => {
    const c: Record<string, number> = { all: templates.data?.length ?? 0 };
    for (const t of templates.data ?? []) c[t.status] = (c[t.status] ?? 0) + 1;
    return c;
  }, [templates.data]);

  const visible = useMemo(() => {
    const q = query.toLowerCase();
    return (templates.data ?? []).filter(
      (t) =>
        (filter === "all" || t.status === filter) &&
        (!q || `${t.payer} ${t.name} ${t.filename}`.toLowerCase().includes(q)),
    );
  }, [templates.data, filter, query]);

  return (
    <div className="stack">
      {uploading && <UploadPanel onClose={() => setUploading(false)} />}
      <section className="panel">
        <header className="panel-header">
          <div className="header-group">
            <h1>Template library</h1>
            <div className="chips" role="tablist">
              {FILTERS.map((f) => (
                <button key={f.key} role="tab" aria-selected={filter === f.key} onClick={() => setFilter(f.key)}>
                  {f.label} <span className="count">{counts[f.key] ?? 0}</span>
                </button>
              ))}
            </div>
          </div>
          <div className="header-group">
            <input type="search" placeholder="Search payer or form…" value={query} onChange={(e) => setQuery(e.target.value)} />
            {!uploading && (
              <button className="button primary" onClick={() => setUploading(true)}>
                Upload a form
              </button>
            )}
          </div>
        </header>
        {templates.error && <ErrorBox error={templates.error} />}
        {templates.loading && !templates.data ? (
          <p className="muted pad">Loading templates…</p>
        ) : visible.length === 0 ? (
          <div className="pad muted">
            {templates.data?.length ? "No templates match." : "No templates yet. Upload a blank fillable PDF form from a payer to start the library."}
          </div>
        ) : (
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>Form</th>
                  <th>Payer</th>
                  <th>Version</th>
                  <th>Status</th>
                  <th>Linked fields</th>
                  <th>Reviewed</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((t) => (
                  <tr key={t.id} onClick={() => navigate(`/templates/${t.id}`)}>
                    <td>
                      <Link to={`/templates/${t.id}`} className="row-link" onClick={(e) => e.stopPropagation()}>
                        {t.name}
                      </Link>
                      <div className="muted small">{t.filename}</div>
                    </td>
                    <td>{t.payer}</td>
                    <td>v{t.version}</td>
                    <td>
                      <StatusBadge status={t.status} />
                      {t.proposal_count > 0 && t.status === "needs_review" && (
                        <span className="badge warn" title="Proposed canonical fields waiting for a decision">
                          {t.proposal_count} proposed
                        </span>
                      )}
                    </td>
                    <td>
                      <Progress value={t.linked_count} total={t.field_count} />
                    </td>
                    <td>
                      <Progress value={t.reviewed_count} total={t.field_count} />
                    </td>
                    <td className="muted">{formatDate(t.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function Progress({ value, total }: { value: number; total: number }) {
  const pct = total ? Math.round((100 * value) / total) : 0;
  return (
    <span className="progress" title={`${value} of ${total}`}>
      <span className="progress-bar">
        <span style={{ width: `${pct}%` }} />
      </span>
      <span className="small">
        {value}/{total}
      </span>
    </span>
  );
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** "precertification-request-for-prescription-drugs.pdf" -> "Precertification request for prescription drugs" */
function nameFromFile(filename: string): string {
  const base = filename.replace(/\.pdf$/i, "").replace(/[-_]+/g, " ").trim();
  return base ? base[0].toUpperCase() + base.slice(1) : "";
}

const STEPS = [
  { after: 0, text: "Uploading and saving the PDF" },
  { after: 2, text: "Reading the form's fields" },
  { after: 4, text: "Labeling each page with Claude. This usually takes under two minutes." },
];

function UploadPanel({ onClose }: { onClose: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [payer, setPayer] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<{ message: string; templateId?: number } | null>(null);
  const navigate = useNavigate();
  const started = useRef(0);

  useEffect(() => {
    if (!busy) return;
    started.current = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started.current) / 1000)), 500);
    return () => clearInterval(timer);
  }, [busy]);

  const choose = (f: File | null) => {
    setFile(f);
    setError(null);
    if (f && !name) setName(nameFromFile(f.name));
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setElapsed(0);
    setError(null);
    try {
      const template = await api.uploadTemplate(file, payer.trim(), name.trim());
      navigate(`/templates/${template.id}`);
    } catch (err) {
      const templateId = err instanceof ApiError && typeof err.detail.template_id === "number" ? err.detail.template_id : undefined;
      setError({ message: err instanceof Error ? err.message : String(err), templateId });
      setBusy(false);
    }
  };

  const step = [...STEPS].reverse().find((s) => elapsed >= s.after) ?? STEPS[0];

  return (
    <section className="panel">
      <header className="panel-header">
        <h2>Upload a blank form</h2>
        {!busy && (
          <button className="icon-button" onClick={onClose} aria-label="Close">
            ×
          </button>
        )}
      </header>
      {busy ? (
        <div className="pad upload-progress" aria-live="polite">
          <div className="spinner" aria-hidden />
          <div>
            <strong>{step.text}</strong>
            <div className="muted small">
              {file?.name} · {elapsed}s
            </div>
          </div>
        </div>
      ) : (
        <form className="pad upload-form" onSubmit={submit}>
          <p className="muted small">
            Fillable (AcroForm) PDFs only. Blank forms only: never upload a form with patient information on it.
          </p>
          <label className="field">
            <span>PDF file</span>
            <input type="file" accept="application/pdf,.pdf" required onChange={(e) => choose(e.target.files?.[0] ?? null)} />
          </label>
          <div className="row">
            <label className="field grow">
              <span>Payer</span>
              <input type="text" required maxLength={200} placeholder="e.g. Aetna" value={payer} onChange={(e) => setPayer(e.target.value)} />
            </label>
            <label className="field grow">
              <span>Form name</span>
              <input type="text" required maxLength={300} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
          </div>
          {error && (
            <div className="error" role="alert">
              {error.message}{" "}
              {error.templateId !== undefined && <Link to={`/templates/${error.templateId}`}>Open the existing template</Link>}
            </div>
          )}
          <div className="row">
            <button className="button primary" type="submit" disabled={!file || !payer.trim() || !name.trim()}>
              Upload and label
            </button>
            <span className="muted small">Labeling sends the blank form to the Anthropic API.</span>
          </div>
        </form>
      )}
    </section>
  );
}
