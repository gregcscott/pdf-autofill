// Fill a form: pick a patient and a ready template, check and edit every value, then download the filled PDF.
// Nothing about a fill is saved (PLAN.md §5): values and edits live only in this page.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { api } from "../api/client";
import type { FilledPdf, FillField, FillPreview } from "../api/types";
import { useClinic } from "../clinic";
import { useLoad } from "../useLoad";
import { usePageImageWidth } from "../usePageImageWidth";
import { ErrorBox } from "./PatientsPage";

type Values = Record<number, string>;

const isBox = (f: FillField) => f.field_type === "checkbox" || f.field_type === "radio";
const isRequest = (f: FillField) => f.category === "request";

/** How a field stands: from the record, edited here, blank, an unticked box, or a signature (always blank). */
type Status = "record" | "edited" | "blank" | "unticked" | "signature";

function statusOf(f: FillField, value: string, original: string): Status {
  if (f.field_type === "signature") return "signature";
  if (value !== original) return "edited";
  if (!value) return isBox(f) ? "unticked" : "blank";
  return "record";
}

const STATUS_CLASS: Record<Status, string> = {
  record: "is-linked",
  edited: "is-edited",
  blank: "is-blank",
  unticked: "is-unlinked",
  signature: "is-unlinked",
};

type Filter = "all" | "blank" | "request" | "boxes" | "edited";

const FILTERS: { key: Filter; label: string; test: (f: FillField, status: Status) => boolean }[] = [
  { key: "all", label: "All", test: () => true },
  { key: "blank", label: "Blank", test: (_f, s) => s === "blank" },
  { key: "request", label: "Request details", test: (f) => isRequest(f) },
  { key: "boxes", label: "Boxes", test: (f) => isBox(f) },
  { key: "edited", label: "Edited", test: (_f, s) => s === "edited" },
];

function optionLabel(f: FillField, exportValue: string): string {
  return f.option_labels[exportValue] || exportValue;
}

/** What a field shows on the page for a value: a dropdown shows its option's label. */
function displayText(f: FillField, value: string): string {
  if (f.field_type === "dropdown" || f.field_type === "listbox") {
    return f.options.find((o) => o.value === value)?.label ?? value;
  }
  return value;
}

export function FillPage() {
  const { clinic, error: clinicError } = useClinic();
  const [params, setParams] = useSearchParams();
  const patientId = Number(params.get("patient")) || undefined;
  const templateId = Number(params.get("template")) || undefined;

  const patients = useLoad(() => (clinic ? api.listPatients(clinic.id) : Promise.resolve([])), [clinic?.id]);
  const templates = useLoad(() => api.listTemplates("ready"), []);

  // The patient must belong to the clinic picked in the top bar.
  const patientInClinic = patients.data?.some((p) => p.id === patientId) ?? false;
  const templateReady = templates.data?.some((t) => t.id === templateId) ?? false;

  const choose = (name: "patient" | "template", id: string) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (id) next.set(name, id);
        else next.delete(name);
        return next;
      },
      { replace: true },
    );

  if (clinicError) return <ErrorBox error={clinicError} />;

  return (
    <div className="review">
      <section className="panel fill-picker">
        <label className="field">
          <span>Patient</span>
          <select value={patientInClinic ? patientId : ""} onChange={(e) => choose("patient", e.target.value)}>
            <option value="">{patients.loading && !patients.data ? "Loading patients…" : "Choose a patient"}</option>
            {(patients.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.summary.name ?? `Patient ${p.id}`} · {p.summary.birth_date ?? "no date of birth"} · {p.summary.payer_name ?? "no insurance"}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Form</span>
          <select value={templateReady ? templateId : ""} onChange={(e) => choose("template", e.target.value)}>
            <option value="">{templates.loading && !templates.data ? "Loading forms…" : "Choose a form"}</option>
            {(templates.data ?? []).map((t) => (
              <option key={t.id} value={t.id}>
                {t.payer}: {t.name} (v{t.version})
              </option>
            ))}
          </select>
        </label>
        <p className="muted small fill-privacy">
          Nothing about a fill is saved: values and edits stay on this page until you download the PDF or leave.
        </p>
      </section>

      {patients.error && <ErrorBox error={patients.error} />}
      {templates.error && <ErrorBox error={templates.error} />}
      {templates.data && templates.data.length === 0 && (
        <div className="notice">
          No forms are ready to fill yet. Review one in the <Link to="/templates">template library</Link> and mark it ready.
        </div>
      )}

      {patientInClinic && templateReady && patientId && templateId ? (
        <FillEditor key={`${templateId}-${patientId}`} templateId={templateId} patientId={patientId} />
      ) : (
        templates.data?.length !== 0 && (
          <section className="panel empty-state">
            <h1>Fill a form</h1>
            <p>
              Choose a patient from {clinic?.name ?? "this clinic"} and a form. Values come from the patient's record; check them, type in
              the request details, tick the boxes, then download the filled PDF.
            </p>
          </section>
        )
      )}
    </div>
  );
}

function FillEditor({ templateId, patientId }: { templateId: number; patientId: number }) {
  const preview = useLoad(() => api.previewFill(templateId, patientId), [templateId, patientId]);
  const fields = useMemo(() => preview.data?.fields ?? [], [preview.data]);
  const original = useMemo(() => Object.fromEntries(fields.map((f) => [f.id, f.value ?? ""])) as Values, [fields]);
  const [values, setValues] = useState<Values>({});
  const [selectedId, setSelectedId] = useState<number>();
  const [filter, setFilter] = useState<Filter>("all");
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string>();
  const [downloaded, setDownloaded] = useState<FilledPdf & { url: string }>();

  useEffect(() => setValues(original), [original]);

  const valueOf = useCallback((f: FillField) => values[f.id] ?? "", [values]);
  const statuses = useMemo(
    () => new Map(fields.map((f) => [f.id, statusOf(f, values[f.id] ?? "", original[f.id] ?? "")])),
    [fields, values, original],
  );
  const edited = fields.some((f) => statuses.get(f.id) === "edited");

  // Edits are lost on leaving: warn before closing or reloading the tab.
  useEffect(() => {
    if (!edited) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [edited]);

  // Release the last download's blob when leaving.
  const lastUrl = useRef<string>(undefined);
  useEffect(() => () => {
    if (lastUrl.current) URL.revokeObjectURL(lastUrl.current);
  }, []);

  /** Set a value. Typing into a text field also updates the other text fields linked to the same canonical field
   * that still show the same value, so a request detail asked for twice is typed once. */
  const setValue = (f: FillField, next: string) =>
    setValues((prev) => {
      const out = { ...prev, [f.id]: next };
      if (f.field_type === "text" && f.canonical_key) {
        for (const other of fields) {
          if (other.id !== f.id && other.field_type === "text" && other.canonical_key === f.canonical_key && (prev[other.id] ?? "") === (prev[f.id] ?? "")) {
            out[other.id] = next;
          }
        }
      }
      return out;
    });

  const download = async () => {
    setDownloading(true);
    setDownloadError(undefined);
    try {
      const sent = Object.fromEntries(Object.entries(values).filter(([, v]) => v !== ""));
      const result = await api.fillPdf(templateId, sent);
      const url = URL.createObjectURL(result.blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = result.filename;
      link.click();
      if (lastUrl.current) URL.revokeObjectURL(lastUrl.current);
      lastUrl.current = url;
      setDownloaded({ ...result, url });
    } catch (err) {
      setDownloadError(err instanceof Error ? err.message : String(err));
    } finally {
      setDownloading(false);
    }
  };

  const select = (id: number) => {
    setSelectedId(id);
    const row = document.querySelector<HTMLElement>(`[data-fill-row="${id}"]`);
    row?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    row?.querySelector<HTMLElement>("input:not([type=radio]):not([type=checkbox]), textarea, select")?.focus({ preventScroll: true });
  };

  if (preview.error) return <ErrorBox error={preview.error} />;
  if (!preview.data) return <p className="muted pad">Looking up values…</p>;

  const p = preview.data;
  const visible = fields.filter((f) => FILTERS.find((x) => x.key === filter)!.test(f, statuses.get(f.id)!));
  const count = (s: Status) => fields.filter((f) => statuses.get(f.id) === s).length;
  const filled = fields.filter((f) => valueOf(f) !== "").length;

  return (
    <>
      <section className="panel review-header">
        <div className="review-title">
          <h1>
            {p.patient.summary.name ?? `Patient ${p.patient.id}`} <span className="muted">·</span> {p.template.name}
          </h1>
          <div className="muted small">
            {p.template.payer} · v{p.template.version} · born {p.patient.summary.birth_date ?? "—"} · member ID{" "}
            {p.patient.summary.member_id ?? "—"} · MRN {p.patient.summary.mrn ?? "—"}
          </div>
        </div>
        <div className="review-stats">
          <span>
            <strong>{filled}</strong> of {fields.length} filled
          </span>
          {count("blank") > 0 && <span className="badge warn">{count("blank")} blank</span>}
          {count("edited") > 0 && <span>{count("edited")} edited</span>}
        </div>
        <div className="review-actions">
          <button className="button primary" disabled={downloading} onClick={download}>
            {downloading ? "Filling…" : "Download PDF"}
          </button>
          <button className="button" disabled={!edited || downloading} onClick={() => setValues(original)}>
            Undo all edits
          </button>
          <span className="muted small fill-hint">
            Values go in exactly as shown. Tick boxes yourself: the record's value is shown as a hint. Signatures stay blank.
          </span>
        </div>
        {downloaded && (
          <div className="notice">
            Downloaded <strong>{downloaded.filename}</strong>, {downloaded.pageCount} page{downloaded.pageCount === 1 ? "" : "s"}.
            {downloaded.continuedFields > 0 &&
              ` ${downloaded.continuedFields} field${downloaded.continuedFields === 1 ? "" : "s"} didn't fit and ${downloaded.continuedFields === 1 ? "is" : "are"} printed in full on a continuation sheet at the end.`}{" "}
            <a href={downloaded.url} target="_blank" rel="noreferrer">
              Open it
            </a>
          </div>
        )}
      </section>
      {downloadError && (
        <div className="error" role="alert">
          <strong>Couldn't fill the PDF.</strong> {downloadError}
        </div>
      )}

      <div className="review-body">
        <FillPages preview={p} values={values} statuses={statuses} selectedId={selectedId} onSelect={select} />
        <section className="panel field-panel">
          <header className="panel-header field-panel-header">
            <div className="chips" role="tablist">
              {FILTERS.map((f) => (
                <button key={f.key} role="tab" aria-selected={filter === f.key} onClick={() => setFilter(f.key)}>
                  {f.label} <span className="count">{fields.filter((x) => f.test(x, statuses.get(x.id)!)).length}</span>
                </button>
              ))}
            </div>
          </header>
          <div className="field-list">
            {visible.length === 0 && <p className="muted pad">Nothing here.</p>}
            {visible.map((f, i) => (
              <div key={f.id}>
                {f.section && f.section !== visible[i - 1]?.section && <div className="section-heading">{f.section}</div>}
                <FillRow
                  field={f}
                  value={valueOf(f)}
                  original={original[f.id] ?? ""}
                  status={statuses.get(f.id)!}
                  selected={f.id === selectedId}
                  onFocus={() => setSelectedId(f.id)}
                  onChange={(v) => setValue(f, v)}
                />
              </div>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}

function FillRow({
  field: f,
  value,
  original,
  status,
  selected,
  onFocus,
  onChange,
}: {
  field: FillField;
  value: string;
  original: string;
  status: Status;
  selected: boolean;
  onFocus: () => void;
  onChange: (value: string) => void;
}) {
  const comb = f.flags.includes("comb");
  const tooLong = f.max_len !== null && f.field_type === "text" && value.length > f.max_len;

  return (
    <div className={`fill-row${selected ? " selected" : ""}`} data-fill-row={f.id} onFocus={onFocus}>
      <div className="fill-row-head">
        <span className={`number-tag ${STATUS_CLASS[status]}`}>{f.number}</span>
        <span className="fill-row-label" title={f.pdf_field_name}>
          {f.label || f.pdf_field_name}
        </span>
        <span className="fill-row-link small muted" title={f.canonical_key ?? undefined}>
          {isRequest(f) ? "Request detail" : f.canonical_label ? `← ${f.canonical_label}` : "Not linked"}
        </span>
      </div>
      <FieldInput field={f} value={value} onChange={onChange} />
      {(tooLong || f.record_value || f.note || status === "edited") && (
        <div className="fill-row-notes small">
          {tooLong && (
            <span className="text-warn">
              {comb
                ? `Only the first ${f.max_len} characters fit in this field's boxes.`
                : `Longer than the ${f.max_len} characters this field allows.`}
            </span>
          )}
          {f.record_value && (
            <span className="muted">
              Patient record: <strong>{f.record_value}</strong>
              {f.note ? `. ${f.note}` : ""}
            </span>
          )}
          {!f.record_value && f.note && <span className="muted">{f.note}</span>}
          {status === "edited" && (
            <span>
              <span className="text-edited">Edited</span>
              {" · "}
              <button className="link-button" onClick={() => onChange(original)}>
                {original ? `Undo (was "${displayText(f, original)}")` : "Undo"}
              </button>
            </span>
          )}
        </div>
      )}
    </div>
  );
}

function FieldInput({ field: f, value, onChange }: { field: FillField; value: string; onChange: (value: string) => void }) {
  const placeholder = isRequest(f) ? "Type the request detail" : "Blank";

  switch (f.field_type) {
    case "signature":
      return <div className="muted small">Signatures are always left blank.</div>;

    case "text":
      return f.flags.includes("multiline") ? (
        <textarea rows={3} value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
      ) : (
        <input type="text" value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
      );

    case "dropdown":
    case "listbox":
      if (f.flags.includes("editable")) {
        return (
          <>
            <input type="text" list={`options-${f.id}`} value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
            <datalist id={`options-${f.id}`}>
              {f.options.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </datalist>
          </>
        );
      }
      return (
        <select value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">Blank</option>
          {f.options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      );

    case "checkbox":
      if (f.export_values.length === 1) {
        const state = f.export_values[0];
        return (
          <label className="checkbox">
            <input type="checkbox" checked={value === state} onChange={(e) => onChange(e.target.checked ? state : "")} />
            {f.option_labels[state] ? optionLabel(f, state) : "Ticked"}
          </label>
        );
      }
      return <Choices field={f} value={value} onChange={onChange} />;

    case "radio":
      return <Choices field={f} value={value} onChange={onChange} />;
  }
}

/** Radio buttons, or a checkbox field whose boxes each have their own state: at most one is ticked. */
function Choices({ field: f, value, onChange }: { field: FillField; value: string; onChange: (value: string) => void }) {
  return (
    <div className="choices">
      {f.export_values.map((state) => (
        <label key={state} className="checkbox">
          <input type="radio" name={`field-${f.id}`} checked={value === state} onChange={() => onChange(state)} />
          {optionLabel(f, state)}
        </label>
      ))}
      <label className="checkbox muted">
        <input type="radio" name={`field-${f.id}`} checked={value === ""} onChange={() => onChange("")} />
        None
      </label>
    </div>
  );
}

function FillPages({
  preview,
  values,
  statuses,
  selectedId,
  onSelect,
}: {
  preview: FillPreview;
  values: Values;
  statuses: Map<number, Status>;
  selectedId: number | undefined;
  onSelect: (id: number) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const imageWidth = usePageImageWidth(container);
  const t = preview.template;

  useEffect(() => {
    if (selectedId === undefined) return;
    container.current?.querySelector(`[data-field="${selectedId}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [selectedId]);

  return (
    <div className="page-viewer" ref={container}>
      <div className="legend small">
        <span className="swatch is-linked" /> From the record
        <span className="swatch is-edited" /> Edited
        <span className="swatch is-blank" /> Blank
        <span className="swatch is-unlinked" /> Unticked box or signature
      </div>
      {t.pages.map((page) => (
        <div key={page.index} className="page fill-page" style={{ aspectRatio: `${page.width} / ${page.height}` }}>
          <img src={api.pageImageUrl(t.id, page.index, imageWidth)} alt={`Page ${page.index + 1}`} loading="lazy" />
          {preview.fields.flatMap((f) =>
            f.widgets
              .map((w, i) => ({ w, i }))
              .filter(({ w }) => w.page === page.index)
              .map(({ w, i }) => {
                const value = values[f.id] ?? "";
                const [x0, y0, x1, y1] = w.rect;
                const height = y1 - y0;
                const multiline = f.flags.includes("multiline");
                // Font sizes in points, turned into a share of the page's width so they scale with the image.
                const fontPt = multiline ? Math.min(8, height * 0.6) : Math.min(10, height * 0.72);
                let shown = "";
                if (isBox(f)) shown = value && value === w.export_value ? "✓" : "";
                else if (f.field_type !== "signature") shown = displayText(f, value);
                return (
                  <button
                    key={`${f.id}-${i}`}
                    data-field={i === 0 ? f.id : undefined}
                    className={`overlay fill-overlay ${STATUS_CLASS[statuses.get(f.id) ?? "blank"]}${f.id === selectedId ? " selected" : ""}${isBox(f) ? " box" : ""}`}
                    style={{
                      left: `${(x0 / page.width) * 100}%`,
                      top: `${(y0 / page.height) * 100}%`,
                      width: `${((x1 - x0) / page.width) * 100}%`,
                      height: `${(height / page.height) * 100}%`,
                      fontSize: `${(fontPt / page.width) * 100}cqw`,
                    }}
                    title={`${f.number}. ${f.label || f.pdf_field_name}${shown && !isBox(f) ? `: ${shown}` : ""}`}
                    onClick={() => onSelect(f.id)}
                  >
                    {shown && <span className={`overlay-value${multiline ? " multiline" : ""}`}>{shown}</span>}
                  </button>
                );
              }),
          )}
          <div className="page-number small">Page {page.index + 1}</div>
        </div>
      ))}
    </div>
  );
}
