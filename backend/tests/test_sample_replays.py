"""Replay saved real labeling runs of the sample forms (tests/fixtures/labeling/), for free.

Skips forms whose PDF isn't downloaded (`make forms`) or has changed since the run was recorded.
"""

import hashlib
import json

import pytest

from app.eval import FIXTURES_DIR, Score, replay_labeler, run_form, score
from app.ingest.labeling import CanonicalChoice
from app.models import TemplateField
from app.samples import load_answer_keys, manifest, samples_dir
from app.seed.canonical import CANONICAL_FIELDS

FIXTURES = sorted(FIXTURES_DIR.glob("*.json"))


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_replayed_run_labels_every_field(path):
    fixture = json.loads(path.read_text())
    entry = next((e for e in manifest() if e["id"] == fixture["form_id"]), None)
    pdf = samples_dir() / "forms" / entry["file"] if entry else None
    if pdf is None or not pdf.exists():
        pytest.skip("sample PDF not downloaded (run `make forms`)")
    data = pdf.read_bytes()
    if hashlib.sha256(data).hexdigest() != fixture["sha256"]:
        pytest.skip("the sample PDF changed since this run was recorded")

    key = load_answer_keys().get(fixture["form_id"])
    keys = {f.key for f in CANONICAL_FIELDS}
    if key:  # keys approved in review aren't in the seed list
        keys |= {f["canonical_key"] for f in key["fields"].values() if f["canonical_key"]}
    canonical = [CanonicalChoice(k, k, "string", k.split(".")[0]) for k in sorted(keys)]

    run = run_form(replay_labeler(fixture), entry, data, canonical)
    assert run.rows and all(r.label for r in run.rows)
    if key:
        assert score(run.rows, key).fields > 0


def _row(n, name, got, proposed=None):
    return TemplateField(position=n, pdf_field_name=name, canonical_key=got, proposed_canonical_field=proposed, label=name)


def test_score_counts_each_kind_of_outcome():
    key = {
        "fields": {
            "a": {"canonical_key": "patient.name.full"},
            "b": {"canonical_key": None},
            "c": {"canonical_key": "patient.sex"},
            "d": {"canonical_key": "patient.phone"},
            "e": {"canonical_key": None},
            "f": {"canonical_key": "patient.language"},
        }
    }
    rows = [
        _row(0, "a", "patient.name.full"),  # right link
        _row(1, "b", None),  # rightly unlinked
        _row(2, "c", "patient.birth_date"),  # wrong link
        _row(3, "d", None),  # missed
        _row(4, "e", "request.date"),  # false link
        _row(5, "f", None, {"key": "patient.language"}),  # missed, but proposed the right new field
        _row(6, "not_in_key", "patient.mrn"),
    ]
    s = score(rows, key)
    assert (s.fields, s.correct, s.linkable, s.linked_correctly, s.predicted_links) == (6, 2, 4, 1, 3)
    assert (s.false_links, s.wrong_links, s.missed_links) == (1, 1, 2)
    assert (s.proposals, s.proposals_matching_key) == (1, 1)
    assert len(s.mistakes) == 4
    assert s.rates() == {"accuracy": 33.3, "link_recall": 25.0, "link_precision": 33.3}

    total = Score()
    total.add(s)
    total.add(s)
    assert total.fields == 12 and total.mistakes == []
