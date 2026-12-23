"""Measure labeling accuracy against the hand-checked answer keys (PLAN.md §9).

    python -m app.eval            # live: PAID Anthropic API calls. Asks before sending anything.
    python -m app.eval --replay   # free: scores the saved responses in tests/fixtures/labeling/

`make eval` and `make eval-replay` run these. Only a person runs the live one: Claude prepares it but never runs it.

A live run labels every sample form that has an answer key (or the forms named with --forms), scores the result,
writes a report to samples/eval-results/, and saves the model's responses to tests/fixtures/labeling/ so the tests
can replay them for free.
"""

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from app.config import settings
from app.ingest.extract import extract_form
from app.ingest.labeling import PROMPT_VERSION, AnthropicLabeler, CanonicalChoice, Labeler, ReplayLabeler
from app.ingest.render import add_nearby_text
from app.ingest.service import field_row, apply_labels, label_form
from app.models import TemplateField
from app.samples import load_answer_keys, manifest, samples_dir

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "labeling"


@dataclass
class Score:
    fields: int = 0  # fields in the answer key
    correct: int = 0  # predicted link (or no link) matches the key
    linkable: int = 0  # the key links them
    linked_correctly: int = 0
    predicted_links: int = 0
    false_links: int = 0  # linked, but the key says no link
    wrong_links: int = 0  # linked to a different field
    missed_links: int = 0  # not linked, but the key links them
    proposals: int = 0
    proposals_matching_key: int = 0
    mistakes: list[dict[str, Any]] = field(default_factory=list)

    def add(self, other: "Score") -> None:
        for name in self.__dataclass_fields__:
            if name != "mistakes":
                setattr(self, name, getattr(self, name) + getattr(other, name))

    def rates(self) -> dict[str, float | None]:
        def pct(n: int, d: int) -> float | None:
            return round(100 * n / d, 1) if d else None

        return {
            "accuracy": pct(self.correct, self.fields),
            "link_recall": pct(self.linked_correctly, self.linkable),
            "link_precision": pct(self.linked_correctly, self.predicted_links),
        }


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value}%"


def score(rows: list[TemplateField], key: dict[str, Any]) -> Score:
    expected = key["fields"]
    s = Score()
    for row in rows:
        if row.pdf_field_name not in expected:
            continue
        want = expected[row.pdf_field_name]["canonical_key"]
        got = row.canonical_key
        s.fields += 1
        s.correct += got == want
        s.linkable += want is not None
        s.predicted_links += got is not None
        if want is not None and got == want:
            s.linked_correctly += 1
        elif want is None and got is not None:
            s.false_links += 1
        elif want is not None and got is not None:
            s.wrong_links += 1
        elif want is not None:
            s.missed_links += 1
        if row.proposed_canonical_field:
            s.proposals += 1
            s.proposals_matching_key += row.proposed_canonical_field["key"] == want
        if got != want:
            s.mistakes.append(
                {
                    "field": row.position + 1,
                    "pdf_field_name": row.pdf_field_name,
                    "label": row.label,
                    "expected": want,
                    "predicted": got,
                    "proposed": (row.proposed_canonical_field or {}).get("key"),
                    "confidence": row.confidence,
                }
            )
    return s


@dataclass
class FormRun:
    form_id: str
    rows: list[TemplateField]
    raw_pages: dict[int, dict[str, Any]]
    meta: dict[str, Any]


def run_form(labeler: Labeler, entry: dict[str, Any], data: bytes, canonical: list[CanonicalChoice]) -> FormRun:
    form = extract_form(data)
    add_nearby_text(data, form.fields)
    results, meta = label_form(labeler, f"{entry['publisher']}: {entry['title']}", data, form, canonical)
    rows = [field_row(n, f) for n, f in enumerate(form.fields)]
    apply_labels(rows, results, {c.key for c in canonical})
    return FormRun(entry["id"], rows, {p: r.raw for p, r in results.items()}, meta)


def save_fixture(run: FormRun, sha256: str) -> Path:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    path = FIXTURES_DIR / f"{run.form_id}.json"
    payload = {
        "form_id": run.form_id,
        "sha256": sha256,
        "model": run.meta.get("model"),
        "prompt_version": PROMPT_VERSION,
        "recorded_on": datetime.now().date().isoformat(),
        "pages": {str(p): raw for p, raw in sorted(run.raw_pages.items())},
    }
    path.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n")
    return path


def load_fixture(form_id: str) -> dict[str, Any] | None:
    path = FIXTURES_DIR / f"{form_id}.json"
    return json.loads(path.read_text()) if path.exists() else None


def replay_labeler(fixture: dict[str, Any]) -> ReplayLabeler:
    return ReplayLabeler({int(p): raw for p, raw in fixture["pages"].items()}, model=fixture.get("model") or "replay")


def _canonical_from_db() -> list[CanonicalChoice]:
    from app.db import SessionLocal
    from app.ingest.service import canonical_choices

    with SessionLocal() as session:
        choices = canonical_choices(session)
    if not choices:
        sys.exit("The database has no canonical fields. Run `make seed` first.")
    return choices


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--forms", nargs="+", help="sample form ids (default: every form with an answer key)")
    parser.add_argument("--replay", action="store_true", help="score saved responses instead of calling the API")
    parser.add_argument("--yes", action="store_true", help="don't ask before making paid calls")
    parser.add_argument("--no-save", action="store_true", help="don't save responses as test fixtures")
    args = parser.parse_args()

    base = samples_dir()
    if base is None:
        sys.exit("samples/ not found.")
    keys = load_answer_keys()
    entries = {e["id"]: e for e in manifest() if e.get("kind") == "acroform"}
    form_ids = args.forms or sorted(keys)
    if not form_ids:
        sys.exit(
            "No answer keys yet. Make one by reviewing a sample form in the app, marking it ready, and choosing "
            "'Save as answer key'. Or name forms with --forms to record responses without scoring."
        )

    jobs: list[tuple[dict[str, Any], bytes]] = []
    for form_id in form_ids:
        entry = entries.get(form_id)
        if entry is None:
            sys.exit(f"{form_id} isn't a fillable form in samples/forms/manifest.json.")
        path = base / "forms" / entry["file"]
        if not path.exists():
            sys.exit(f"{path} is missing. Run `make forms`.")
        jobs.append((entry, path.read_bytes()))

    canonical = _canonical_from_db()

    if not args.replay:
        pages = sum(len({f.page for f in extract_form(data).fields}) for _, data in jobs)
        fields = sum(len(extract_form(data).fields) for _, data in jobs)
        print(f"Live labeling: {len(jobs)} forms, {pages} pages, {fields} fields.")
        print(f"Model {settings.llm_model}, effort {settings.llm_effort}, prompt {PROMPT_VERSION}.")
        print(f"This sends {pages} paid requests to the Anthropic API.")
        if not args.yes and input("Continue? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Nothing sent.")
            return 1

    total = Score()
    report_forms = []
    usage: dict[str, int] = {}
    for entry, data in jobs:
        sha256 = hashlib.sha256(data).hexdigest()
        if args.replay:
            fixture = load_fixture(entry["id"])
            if fixture is None:
                print(f"{entry['id']}: no saved responses, skipped")
                continue
            if fixture["sha256"] != sha256:
                print(f"{entry['id']}: saved responses are for a different version of the PDF, skipped")
                continue
            labeler: Labeler = replay_labeler(fixture)
        else:
            labeler = AnthropicLabeler(settings.llm_model, settings.llm_effort, settings.llm_timeout_seconds)

        run = run_form(labeler, entry, data, canonical)
        for k, v in run.meta.get("usage", {}).items():
            usage[k] = usage.get(k, 0) + v
        if not args.replay and not args.no_save:
            print(f"{entry['id']}: saved responses to {save_fixture(run, sha256).relative_to(FIXTURES_DIR.parents[2])}")

        key = keys.get(entry["id"])
        if key is None:
            print(f"{entry['id']}: labeled {len(run.rows)} fields; no answer key, not scored")
            continue
        s = score(run.rows, key)
        total.add(s)
        rates = s.rates()
        print(
            f"{entry['id']:42} accuracy {_pct(rates['accuracy'])}  link recall {_pct(rates['link_recall'])}  "
            f"link precision {_pct(rates['link_precision'])}  ({s.fields} fields, {len(s.mistakes)} mistakes)"
        )
        report_forms.append({"form_id": entry["id"], **s.__dict__, **rates, "meta": run.meta})

    if not report_forms:
        return 0
    rates = total.rates()
    print(
        f"\nAll forms: accuracy {_pct(rates['accuracy'])}  link recall {_pct(rates['link_recall'])}  "
        f"link precision {_pct(rates['link_precision'])}  over {total.fields} fields "
        f"(false links {total.false_links}, wrong links {total.wrong_links}, missed {total.missed_links})"
    )
    if args.replay:
        return 0

    results_dir = base / "eval-results"
    results_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M")
    report_path = results_dir / f"{stamp}-{settings.llm_model}-{settings.llm_effort}.json"
    summary = {k: v for k, v in total.__dict__.items() if k != "mistakes"}
    report = {
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "model": settings.llm_model,
        "effort": settings.llm_effort,
        "prompt_version": PROMPT_VERSION,
        "usage": usage,
        "total": {**summary, **rates},
        "forms": report_forms,
    }
    report_path.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    print(f"Report: samples/eval-results/{report_path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
