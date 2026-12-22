"""Sample forms and their answer keys (PLAN.md §6, §9).

An answer key is a hand-checked record of which canonical field each form field should link to. The way to make
one: upload the sample form, correct every link on the review screen, mark it ready, then save it as an answer key.
`make eval` measures fresh labeling runs against the keys.

Keys live in samples/answer-keys/<form id>.json and are committed. They hold field names and canonical keys only.
"""

import json
from datetime import date
from pathlib import Path
from typing import Any

from app.config import settings
from app.models import Template


def samples_dir() -> Path | None:
    if settings.samples_dir:
        return Path(settings.samples_dir)
    repo_samples = Path(__file__).resolve().parents[2] / "samples"
    return repo_samples if repo_samples.is_dir() else None


def manifest() -> list[dict[str, Any]]:
    base = samples_dir()
    path = base / "forms" / "manifest.json" if base else None
    return json.loads(path.read_text()) if path and path.exists() else []


def sample_form_id(sha256: str) -> str | None:
    return next((e["id"] for e in manifest() if e.get("sha256") == sha256), None)


def answer_key_path(form_id: str) -> Path:
    base = samples_dir()
    if base is None:
        raise FileNotFoundError("samples/ isn't available here")
    return base / "answer-keys" / f"{form_id}.json"


def answer_key_from_template(form_id: str, template: Template) -> dict[str, Any]:
    return {
        "form_id": form_id,
        "sha256": template.sha256,
        "checked_on": date.today().isoformat(),
        "source": f"Reviewed template {template.payer}: {template.name} (version {template.version})",
        "fields": {
            f.pdf_field_name: {"canonical_key": f.canonical_key, "label": f.label}
            for f in sorted(template.fields, key=lambda f: f.position)
        },
    }


def save_answer_key(form_id: str, template: Template) -> Path:
    path = answer_key_path(form_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(answer_key_from_template(form_id, template), indent=2, ensure_ascii=False) + "\n")
    return path


def load_answer_keys() -> dict[str, dict[str, Any]]:
    base = samples_dir()
    folder = base / "answer-keys" if base else None
    if folder is None or not folder.is_dir():
        return {}
    return {p.stem: json.loads(p.read_text()) for p in sorted(folder.glob("*.json"))}
