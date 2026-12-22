// Review a labeled template: check each field's label and canonical link against the page, decide on proposed
// canonical fields, then mark the template ready.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { api } from "../api/client";
import type {
  CanonicalCategory,
  CanonicalField,
  ProposedCanonicalField,
  TemplateDetail,
  TemplateField,
  TemplateFieldUpdate,
} from "../api/types";
import { ErrorBox } from "./PatientsPage";
import { StatusBadge, formatDate } from "./TemplatesPage";

/** Below this the LLM wasn't sure; such fields are flagged for a closer look. */
const LOW_CONFIDENCE = 0.7;

const CATEGORY_TITLES: Record<CanonicalCategory, string> = {
  patient: "Patient",
  coverage: "Insurance",
  prescriber: "Prescriber",
  provider: "Other providers",
  diagnosis: "Diagnosis",
  request: "Request (typed in at fill time)",
};

const TYPE_LABELS: Record<TemplateField["field_type"], string> = {
  text: "Text",
  checkbox: "Checkbox",
  radio: "Radio buttons",
  dropdown: "Dropdown",
  listbox: "List",
  signature: "Signature",
};

type Filter = "all" | "unreviewed" | "proposals" | "low" | "unlinked";

const FILTERS: { key: Filter; label: string; test: (f: TemplateField) => boolean }[] = [
  { key: "all", label: "All", test: () => true },
  { key: "unreviewed", label: "To review", test: (f) => !f.reviewed },
  { key: "proposals", label: "Proposals", test: (f) => isProposal(f) },
  { key: "low", label: "Low confidence", test: (f) => isLowConfidence(f) },
  { key: "unlinked", label: "Not linked", test: (f) => !f.canonical_key },
];

const isProposal = (f: TemplateField) => !!f.proposed_canonical_field && !f.canonical_key;
const isLowConfidence = (f: TemplateField) => f.confidence !== null && f.confidence < LOW_CONFIDENCE;

function fieldState(f: TemplateField): "proposal" | "linked" | "low" | "unlinked" {
  if (isProposal(f)) return "proposal";
  if (isLowConfidence(f)) return "low";
  return f.canonical_key ? "linked" : "unlinked";
}

export function TemplateReviewPage() {
  const id = Number(useParams().id);
  const [template, setTemplate] = useState<TemplateDetail>();
  const [loadError, setLoadError] = useState<Error>();
  const [canonicalFields, setCanonicalFields] = useState<CanonicalField[]>([]);
  const [selectedId, setSelectedId] = useState<number>();
  const [filter, setFilter] = useState<Filter>("all");
  const [actionError, setActionError] = useState<string>();
  const [busy, setBusy] = useState<string>();

  const reload = useCallback(async () => {
    try {
      setTemplate(await api.getTemplate(id));
      setLoadError(undefined);
    } catch (err) {
      setLoadError(err instanceof Error ? err : new Error(String(err)));
    }
  }, [id]);

  useEffect(() => {
    setTemplate(undefined);
    void reload();
  }, [reload]);

  const loadCanonical = useCallback(
    () => api.listCanonicalFields().then(setCanonicalFields, (err: Error) => setActionError(`Couldn't load canonical fields: ${err.message}`)),
    [],
  );

  useEffect(() => {
    void loadCanonical();
  }, [loadCanonical]);

  const fields = template?.fields ?? [];
  const selected = fields.find((f) => f.id === selectedId);
  const visible = useMemo(() => fields.filter(FILTERS.find((f) => f.key === filter)!.test), [fields, filter]);

  const replaceField = (updated: TemplateField) =>
    setTemplate((t) => {
      if (!t) return t;
      const next = t.fields.map((f) => (f.id === updated.id ? updated : f));
      return {
        ...t,
        fields: next,
        linked_count: next.filter((f) => f.canonical_key).length,
        proposal_count: next.filter(isProposal).length,
        reviewed_count: next.filter((f) => f.reviewed).length,
      };
    });

  const save = async (field: TemplateField, update: TemplateFieldUpdate) => {
    replaceField({ ...field, ...update, ...(update.canonical_key ? { proposed_canonical_field: null } : {}) });
    try {
      replaceField(await api.updateField(id, field.id, update));
      setActionError(undefined);
    } catch (err) {
      setActionError(`Couldn't save field ${field.number}: ${err instanceof Error ? err.message : err}`);
      void reload();
    }
  };

  const step = useCallback(
    (direction: 1 | -1, onlyUnreviewed = false) => {
      const list = onlyUnreviewed ? fields.filter((f) => !f.reviewed && f.id !== selectedId) : visible;
      if (!list.length) return;
      const current = fields.findIndex((f) => f.id === selectedId);
      const next =
        direction === 1
          ? (list.find((f) => fields.indexOf(f) > current) ?? list[0])
          : ([...list].reverse().find((f) => fields.indexOf(f) < current) ?? list[list.length - 1]);
      setSelectedId(next.id);
    },
    [fields, visible, selectedId],
  );

  // Keep the selected field's row in view in the list, e.g. after clicking its box on the page.
  useEffect(() => {
    if (selectedId === undefined) return;
    document.querySelector(`[data-row="${selectedId}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [selectedId]);

  // j / k (or arrow keys) move between fields when not typing.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "j" || e.key === "ArrowDown") {
        e.preventDefault();
        step(1);
      } else if (e.key === "k" || e.key === "ArrowUp") {
        e.preventDefault();
        step(-1);
      } else if (e.key === "Escape") {
        setSelectedId(undefined);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step]);

  const run = async (label: string, action: () => Promise<void>) => {
    setBusy(label);
    setActionError(undefined);
    try {
      await action();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(undefined);
    }
  };

  if (loadError) return <ErrorBox error={loadError} />;
  if (!template) return <p className="muted pad">Loading template…</p>;

  return (
    <div className="review">
      <ReviewHeader template={template} busy={busy} run={run} setTemplate={setTemplate} setActionError={setActionError} />
      {template.status === "failed" && (
        <div className="error" role="alert">
          <strong>Ingestion failed.</strong> {template.error} The PDF is saved, so you can retry without uploading it again.
        </div>
      )}
      {actionError && (
        <div className="error" role="alert">
          {actionError}
        </div>
      )}
      {fields.length > 0 && (
        <div className="review-body">
          <PageViewer template={template} selectedId={selectedId} onSelect={setSelectedId} />
          <section className="panel field-panel">
            <header className="panel-header field-panel-header">
              <div className="chips" role="tablist">
                {FILTERS.map((f) => (
                  <button key={f.key} role="tab" aria-selected={filter === f.key} onClick={() => setFilter(f.key)}>
                    {f.label} <span className="count">{fields.filter(f.test).length}</span>
                  </button>
                ))}
              </div>
              <span className="muted small" title="Keyboard: j / k or arrow keys move between fields, Esc closes">
                j / k to move
              </span>
            </header>
            <div className="field-list">
              {visible.length === 0 && <p className="muted pad">Nothing here.</p>}
              {visible.map((f, i) => (
                <div key={f.id}>
                  {f.section && f.section !== visible[i - 1]?.section && <div className="section-heading">{f.section}</div>}
                  <FieldRow
                    field={f}
                    canonical={canonicalFields}
                    selected={f.id === selectedId}
                    onSelect={() => setSelectedId(f.id === selectedId ? undefined : f.id)}
                  />
                  {f.id === selectedId && selected && (
                    <FieldEditor
                      key={f.id}
                      field={selected}
                      canonical={canonicalFields}
                      onSave={(update) => save(selected, update)}
                      onReviewedNext={async () => {
                        await save(selected, { reviewed: true });
                        step(1, true);
                      }}
                      onApproveProposal={(proposal) =>
                        run("proposal", async () => {
                          await api.createCanonicalField({ ...proposal, template_field_id: selected.id });
                          await Promise.all([loadCanonical(), reload()]);
                        })
                      }
                    />
                  )}
                </div>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

function ReviewHeader({
  template,
  busy,
  run,
  setTemplate,
  setActionError,
}: {
  template: TemplateDetail;
  busy: string | undefined;
  run: (label: string, action: () => Promise<void>) => Promise<void>;
  setTemplate: (t: TemplateDetail) => void;
  setActionError: (message: string | undefined) => void;
}) {
  const navigate = useNavigate();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [savedKey, setSavedKey] = useState<string>();
  const t = template;
  const meta = t.ingest_meta as { model?: string; seconds?: number };

  return (
    <section className="panel review-header">
      <div className="review-title">
        <Link to="/templates" className="muted small">
          ← Template library
        </Link>
        <h1>
          {t.name} <span className="muted">v{t.version}</span>
        </h1>
        <div className="muted small">
          {t.payer} · {t.filename} · {t.page_count} page{t.page_count === 1 ? "" : "s"} · uploaded {formatDate(t.created_at)}
          {meta.model ? ` · labeled by ${meta.model}${meta.seconds ? ` in ${meta.seconds}s` : ""}` : ""}
        </div>
      </div>
      <div className="review-stats">
        <StatusBadge status={t.status} />
        <span>
          <strong>{t.linked_count}</strong> of {t.field_count} linked
        </span>
        <span>
          <strong>{t.reviewed_count}</strong> reviewed
        </span>
        {t.proposal_count > 0 && (
          <span className="badge warn">
            {t.proposal_count} proposal{t.proposal_count === 1 ? "" : "s"} to decide
          </span>
        )}
      </div>
      <div className="review-actions">
        <a className="button" href={`/api/templates/${t.id}/pdf`} target="_blank" rel="noreferrer">
          Open PDF
        </a>
        {(t.status === "failed" || t.status === "processing") && (
          <button
            className="button primary"
            disabled={!!busy}
            onClick={() => run("retry", async () => setTemplate(await api.retryIngestion(t.id)))}
          >
            {busy === "retry" ? "Retrying… (up to two minutes)" : "Retry ingestion"}
          </button>
        )}
        {t.status === "ready" && t.sample_form_id && (
          <button
            className="button"
            disabled={!!busy}
            title={`Save these links as the answer key for sample form ${t.sample_form_id}, used by make eval`}
            onClick={() =>
              run("key", async () => {
                const saved = await api.saveAnswerKey(t.id);
                setSavedKey(`Saved ${saved.fields} fields to ${saved.path}`);
              })
            }
          >
            Save as answer key
          </button>
        )}
        {t.status === "needs_review" && (
          <button
            className="button primary"
            disabled={!!busy}
            title={t.proposal_count ? "Decide on every proposed canonical field first" : undefined}
            onClick={() => run("approve", async () => setTemplate(await api.approveTemplate(t.id)))}
          >
            Mark ready
          </button>
        )}
        {confirmDelete ? (
          <>
            <button
              className="button danger"
              disabled={!!busy}
              onClick={() =>
                run("delete", async () => {
                  await api.deleteTemplate(t.id);
                  navigate("/templates");
                })
              }
            >
              Delete template
            </button>
            <button className="button" onClick={() => setConfirmDelete(false)}>
              Keep
            </button>
          </>
        ) : (
          <button
            className="button subtle"
            onClick={() => {
              setActionError(undefined);
              setConfirmDelete(true);
            }}
          >
            Delete…
          </button>
        )}
      </div>
      {savedKey && <div className="notice">{savedKey}</div>}
    </section>
  );
}

function PageViewer({
  template,
  selectedId,
  onSelect,
}: {
  template: TemplateDetail;
  selectedId: number | undefined;
  onSelect: (id: number) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const [imageWidth, setImageWidth] = useState(1000);

  // Ask for images about as wide as they're shown, in steps so resizing doesn't refetch constantly.
  useEffect(() => {
    const el = container.current;
    if (!el) return;
    const measure = () => {
      const wanted = el.clientWidth * (window.devicePixelRatio || 1);
      setImageWidth(Math.min(2400, Math.max(600, Math.ceil(wanted / 400) * 400)));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // Bring the selected field into view when it's chosen from the list.
  useEffect(() => {
    if (selectedId === undefined) return;
    container.current
      ?.querySelector(`[data-field="${selectedId}"]`)
      ?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [selectedId]);

  return (
    <div className="page-viewer" ref={container}>
      <div className="legend small">
        <span className="swatch is-linked" /> Linked
        <span className="swatch is-low" /> Low confidence
        <span className="swatch is-proposal" /> Proposed new field
        <span className="swatch is-unlinked" /> Not linked
      </div>
      {template.pages.map((page) => {
        const widgets = template.fields.flatMap((f) =>
          f.widgets.map((w, i) => ({ field: f, rect: w.rect, page: w.page, key: `${f.id}-${i}`, first: i === 0 })),
        );
        return (
          <div key={page.index} className="page" style={{ aspectRatio: `${page.width} / ${page.height}` }}>
            <img src={api.pageImageUrl(template.id, page.index, imageWidth)} alt={`Page ${page.index + 1}`} loading="lazy" />
            {widgets
              .filter((w) => w.page === page.index)
              .map(({ field: f, rect, key, first }) => (
                <button
                  key={key}
                  data-field={first && f.page === page.index ? f.id : undefined}
                  className={`overlay is-${fieldState(f)}${f.id === selectedId ? " selected" : ""}${f.reviewed ? " reviewed" : ""}`}
                  style={{
                    left: `${(rect[0] / page.width) * 100}%`,
                    top: `${(rect[1] / page.height) * 100}%`,
                    width: `${((rect[2] - rect[0]) / page.width) * 100}%`,
                    height: `${((rect[3] - rect[1]) / page.height) * 100}%`,
                  }}
                  title={`${f.number}. ${f.label || f.pdf_field_name}`}
                  onClick={() => onSelect(f.id)}
                >
                  <span className="overlay-tag">{f.number}</span>
                </button>
              ))}
            <div className="page-number small">Page {page.index + 1}</div>
          </div>
        );
      })}
    </div>
  );
}

function FieldRow({
  field: f,
  canonical,
  selected,
  onSelect,
}: {
  field: TemplateField;
  canonical: CanonicalField[];
  selected: boolean;
  onSelect: () => void;
}) {
  const linked = canonical.find((c) => c.key === f.canonical_key);
  const state = fieldState(f);
  return (
    <button className={`field-row-button${selected ? " selected" : ""}`} onClick={onSelect} aria-expanded={selected} data-row={f.id}>
      <span className={`number-tag is-${state}`}>{f.number}</span>
      <span className="field-row-main">
        <span className="field-row-label">{f.label || <span className="muted">{f.pdf_field_name}</span>}</span>
        <span className="field-row-link small">
          {state === "proposal" ? (
            <span className="text-warn">Proposes {f.proposed_canonical_field?.key}</span>
          ) : linked ? (
            <span title={linked.key}>→ {linked.label}</span>
          ) : f.canonical_key ? (
            <span>→ {f.canonical_key}</span>
          ) : (
            <span className="muted">Not linked</span>
          )}
        </span>
      </span>
      <span className="field-row-meta small">
        {isLowConfidence(f) && <span className="text-danger">{Math.round((f.confidence ?? 0) * 100)}%</span>}
        {f.reviewed && (
          <span className="check" aria-label="Reviewed" title="Reviewed">
            ✓
          </span>
        )}
      </span>
    </button>
  );
}

function FieldEditor({
  field: f,
  canonical,
  onSave,
  onReviewedNext,
  onApproveProposal,
}: {
  field: TemplateField;
  canonical: CanonicalField[];
  onSave: (update: TemplateFieldUpdate) => void;
  onReviewedNext: () => void;
  onApproveProposal: (proposal: ProposedCanonicalField) => void;
}) {
  const [label, setLabel] = useState(f.label);
  const [section, setSection] = useState(f.section);
  const [description, setDescription] = useState(f.description);
  const grouped = useMemo(() => {
    const groups = new Map<CanonicalCategory, CanonicalField[]>();
    for (const c of canonical) groups.set(c.category, [...(groups.get(c.category) ?? []), c]);
    return groups;
  }, [canonical]);
  const linked = canonical.find((c) => c.key === f.canonical_key);

  const saveText = (name: "label" | "section" | "description", value: string) => {
    if (value.trim() !== f[name]) onSave({ [name]: value });
  };

  return (
    <div className="field-editor">
      <label className="field">
        <span>Label</span>
        <input type="text" value={label} onChange={(e) => setLabel(e.target.value)} onBlur={() => saveText("label", label)} />
      </label>

      <label className="field">
        <span>Canonical field</span>
        <select value={f.canonical_key ?? ""} onChange={(e) => onSave({ canonical_key: e.target.value || null })}>
          <option value="">Not linked</option>
          {[...grouped.entries()].map(([category, members]) => (
            <optgroup key={category} label={CATEGORY_TITLES[category] ?? category}>
              {members.map((c) => (
                <option key={c.key} value={c.key}>
                  {c.label} ({c.key})
                </option>
              ))}
            </optgroup>
          ))}
        </select>
        {linked?.description && <span className="muted small">{linked.description}</span>}
        {f.confidence !== null && (
          <span className={`small ${isLowConfidence(f) ? "text-danger" : "muted"}`}>
            LLM confidence {Math.round(f.confidence * 100)}%
          </span>
        )}
      </label>

      {isProposal(f) && f.proposed_canonical_field && (
        <ProposalCard
          proposal={f.proposed_canonical_field}
          existingKeys={canonical.map((c) => c.key)}
          onApprove={onApproveProposal}
          onReject={() => onSave({ proposed_canonical_field: null })}
        />
      )}

      {f.export_values.length > 0 && (
        <fieldset className="field">
          <span>What each option means</span>
          {f.export_values.map((value) => (
            <OptionLabel
              key={value}
              value={value}
              label={f.option_labels[value] ?? ""}
              onSave={(text) => onSave({ option_labels: { ...f.option_labels, [value]: text } })}
            />
          ))}
        </fieldset>
      )}

      <div className="row">
        <label className="field grow">
          <span>Section</span>
          <input type="text" value={section} onChange={(e) => setSection(e.target.value)} onBlur={() => saveText("section", section)} />
        </label>
      </div>
      <label className="field">
        <span>Description</span>
        <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} onBlur={() => saveText("description", description)} />
      </label>

      <details className="tech">
        <summary className="small">From the PDF</summary>
        <dl className="small">
          <dt>Name</dt>
          <dd className="mono">{f.pdf_field_name}</dd>
          <dt>Type</dt>
          <dd>
            {TYPE_LABELS[f.field_type]}
            {f.field_type === "signature" && " (always left blank)"}
          </dd>
          {f.tooltip && (
            <>
              <dt>Tooltip</dt>
              <dd>{f.tooltip}</dd>
            </>
          )}
          {f.nearby_text && (
            <>
              <dt>Nearby text</dt>
              <dd>{f.nearby_text}</dd>
            </>
          )}
          {f.options.length > 0 && (
            <>
              <dt>Options</dt>
              <dd>{f.options.map((o) => o.label).join(", ")}</dd>
            </>
          )}
          {f.max_len !== null && (
            <>
              <dt>Max length</dt>
              <dd>{f.max_len}</dd>
            </>
          )}
          {f.flags.length > 0 && (
            <>
              <dt>Flags</dt>
              <dd>{f.flags.join(", ")}</dd>
            </>
          )}
          {f.format_action && (
            <>
              <dt>Format</dt>
              <dd className="mono">{f.format_action}</dd>
            </>
          )}
          {f.widgets.length > 1 && (
            <>
              <dt>Appears</dt>
              <dd>
                {f.widgets.length} times, on page{new Set(f.widgets.map((w) => w.page)).size > 1 ? "s" : ""}{" "}
                {[...new Set(f.widgets.map((w) => w.page + 1))].join(", ")}
              </dd>
            </>
          )}
        </dl>
      </details>

      <div className="row editor-actions">
        <label className="checkbox">
          <input type="checkbox" checked={f.reviewed} onChange={(e) => onSave({ reviewed: e.target.checked })} /> Reviewed
        </label>
        <button className="button primary" onClick={onReviewedNext}>
          Reviewed, next
        </button>
      </div>
    </div>
  );
}

function OptionLabel({ value, label, onSave }: { value: string; label: string; onSave: (text: string) => void }) {
  const [text, setText] = useState(label);
  return (
    <div className="option-row">
      <span className="mono small">{value}</span>
      <input type="text" value={text} onChange={(e) => setText(e.target.value)} onBlur={() => text.trim() !== label && onSave(text)} />
    </div>
  );
}

function ProposalCard({
  proposal,
  existingKeys,
  onApprove,
  onReject,
}: {
  proposal: ProposedCanonicalField;
  existingKeys: string[];
  onApprove: (proposal: ProposedCanonicalField) => void;
  onReject: () => void;
}) {
  const [key, setKey] = useState(proposal.key);
  const [label, setLabel] = useState(proposal.label);
  const validKey = /^[a-z0-9_]+(\.[a-z0-9_]+)+$/.test(key);
  const taken = existingKeys.includes(key);

  return (
    <div className="proposal">
      <div className="proposal-title">
        <strong>Proposed new canonical field</strong>
        <span className="muted small">
          {CATEGORY_TITLES[proposal.category]} · {proposal.value_type}
        </span>
      </div>
      <p className="small">
        No existing canonical field fits, so the LLM suggests adding one. Add it to the schema and link this field, link an existing field
        above instead, or reject it.
      </p>
      {proposal.description && <p className="muted small">{proposal.description}</p>}
      <div className="row">
        <label className="field grow">
          <span>Key</span>
          <input type="text" className="mono" value={key} onChange={(e) => setKey(e.target.value.trim())} />
        </label>
        <label className="field grow">
          <span>Label</span>
          <input type="text" value={label} onChange={(e) => setLabel(e.target.value)} />
        </label>
      </div>
      {!validKey && <div className="small text-danger">Keys are lowercase words joined by dots, like patient.preferred_language.</div>}
      {taken && <div className="small text-danger">That key already exists: link it with the canonical field menu above.</div>}
      <div className="row">
        <button className="button primary" disabled={!validKey || taken || !label.trim()} onClick={() => onApprove({ ...proposal, key, label: label.trim() })}>
          Add to schema and link
        </button>
        <button className="button" onClick={onReject}>
          Reject
        </button>
      </div>
    </div>
  );
}
