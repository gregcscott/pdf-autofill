import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { api } from "../api/client";
import type { CanonicalCategory, CanonicalField, PatientListItem } from "../api/types";
import { useClinic } from "../clinic";
import { useLoad } from "../useLoad";

const CATEGORIES: { key: CanonicalCategory; title: string }[] = [
  { key: "patient", title: "Patient" },
  { key: "coverage", title: "Insurance" },
  { key: "prescriber", title: "Prescriber" },
  { key: "provider", title: "Other providers" },
  { key: "diagnosis", title: "Diagnosis" },
];

function matches(p: PatientListItem, query: string): boolean {
  if (!query) return true;
  const q = query.toLowerCase();
  return Object.values(p.summary).some((v) => v?.toLowerCase().includes(q));
}

export function PatientsPage() {
  const { clinic, error: clinicError } = useClinic();
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState("");
  const selectedId = Number(params.get("patient")) || undefined;

  const patients = useLoad(() => (clinic ? api.listPatients(clinic.id) : Promise.resolve([])), [clinic?.id]);
  const visible = useMemo(() => (patients.data ?? []).filter((p) => matches(p, query)), [patients.data, query]);

  const select = (id: number | undefined) => setParams(id ? { patient: String(id) } : {}, { replace: true });

  if (clinicError) return <ErrorBox error={clinicError} />;

  return (
    <div className="split">
      <section className="panel">
        <header className="panel-header">
          <h1>Patients</h1>
          <input
            type="search"
            placeholder="Search name, member ID, MRN…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </header>
        {patients.error && <ErrorBox error={patients.error} />}
        {patients.loading && !patients.data ? (
          <p className="muted pad">Loading patients…</p>
        ) : visible.length === 0 ? (
          <p className="muted pad">{query ? "No patients match." : "No patients yet. Run make seed."}</p>
        ) : (
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Date of birth</th>
                  <th>Sex</th>
                  <th>Insurance</th>
                  <th>Member ID</th>
                  <th>MRN</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((p) => (
                  <tr
                    key={p.id}
                    className={p.id === selectedId ? "selected" : undefined}
                    onClick={() => select(p.id === selectedId ? undefined : p.id)}
                  >
                    <td>{p.summary.name ?? "—"}</td>
                    <td>{p.summary.birth_date ?? "—"}</td>
                    <td>{p.summary.sex ?? "—"}</td>
                    <td>{p.summary.payer_name ?? "—"}</td>
                    <td className="mono">{p.summary.member_id ?? "—"}</td>
                    <td className="mono">{p.summary.mrn ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {selectedId && <PatientDetailPanel id={selectedId} onClose={() => select(undefined)} />}
    </div>
  );
}

function PatientDetailPanel({ id, onClose }: { id: number; onClose: () => void }) {
  const [tab, setTab] = useState<"canonical" | "record">("canonical");
  const patient = useLoad(() => api.getPatient(id), [id]);
  const fields = useLoad(() => api.listCanonicalFields(), []);

  const byCategory = useMemo(() => {
    const groups = new Map<CanonicalCategory, CanonicalField[]>();
    for (const f of fields.data ?? []) groups.set(f.category, [...(groups.get(f.category) ?? []), f]);
    return groups;
  }, [fields.data]);

  return (
    <aside className="panel detail">
      <header className="panel-header">
        <h2>{patient.data?.summary.name ?? "Patient"}</h2>
        <div className="header-group">
          <Link className="button primary" to={`/fill?patient=${id}`}>
            Fill a form
          </Link>
          <button className="icon-button" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>
      </header>
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === "canonical"} onClick={() => setTab("canonical")}>
          Canonical view
        </button>
        <button role="tab" aria-selected={tab === "record"} onClick={() => setTab("record")}>
          Clinic record
        </button>
      </div>
      {patient.error && <ErrorBox error={patient.error} />}
      {fields.error && <ErrorBox error={fields.error} />}
      {patient.data && tab === "canonical" && (
        <div className="pad">
          <p className="muted small">
            Values read from this clinic's record through its canonical field links. This is what autofill will use.
          </p>
          {CATEGORIES.map(({ key, title }) => (
            <div key={key} className="field-group">
              <h3>{title}</h3>
              <dl>
                {(byCategory.get(key) ?? []).map((f) => {
                  const value = patient.data?.canonical[f.key];
                  return (
                    <div key={f.key} className="field-row">
                      <dt title={f.key}>{f.label}</dt>
                      <dd className={value == null ? "muted" : undefined}>{value == null ? "—" : String(value)}</dd>
                    </div>
                  );
                })}
              </dl>
            </div>
          ))}
          <p className="muted small">Request details (drug, procedure, urgency) are typed in at fill time.</p>
        </div>
      )}
      {patient.data && tab === "record" && (
        <div className="pad">
          <p className="muted small">The record exactly as this clinic stores it.</p>
          <pre className="json">{JSON.stringify(patient.data.data, null, 2)}</pre>
        </div>
      )}
      {patient.loading && !patient.data && <p className="muted pad">Loading…</p>}
    </aside>
  );
}

export function ErrorBox({ error }: { error: Error }) {
  return (
    <div className="error" role="alert">
      <strong>Something went wrong.</strong> {error.message}
    </div>
  );
}
