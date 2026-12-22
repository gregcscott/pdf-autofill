import pytest

from app.config import settings
from app.ingest import labeling
from app.ingest.extract import extract_form
from app.ingest.labeling import (
    CanonicalChoice,
    HeuristicLabeler,
    LabelingError,
    PageRequest,
    ReplayLabeler,
    page_text,
    response_schema,
    system_prompt,
)
from app.ingest.render import add_nearby_text
from app.ingest.service import apply_labels, get_labeler, label_form
from app.models import TemplateField
from app.seed.canonical import CANONICAL_FIELDS
from tests.pdfs import make_form

CANONICAL = [CanonicalChoice(f.key, f.label, f.value_type, f.category, f.description) for f in CANONICAL_FIELDS]
KEYS = {c.key for c in CANONICAL}


@pytest.fixture(scope="module")
def form_data():
    data = make_form()
    form = extract_form(data)
    add_nearby_text(data, form.fields)
    return data, form


def test_app_never_builds_a_real_client_in_tests():
    assert settings.llm_mode == "fake"
    assert isinstance(get_labeler(), HeuristicLabeler)
    with pytest.raises(AssertionError, match="must not create a real Anthropic client"):
        labeling.AnthropicLabeler("claude-opus-5-5", "high", 10)


def test_schema_only_allows_known_canonical_keys():
    schema = response_schema(CANONICAL)
    key_choices = schema["properties"]["fields"]["items"]["properties"]["canonical_field"]["anyOf"]
    assert set(key_choices[0]["enum"]) == KEYS
    assert key_choices[1] == {"type": "null"}


def test_system_prompt_lists_the_schema_and_is_stable():
    prompt = system_prompt(CANONICAL)
    assert all(c.key in prompt for c in CANONICAL)
    assert prompt == system_prompt(list(CANONICAL))  # cacheable: same input, same bytes


def test_page_text_lists_fields_with_their_numbers(form_data):
    _, form = form_data
    request = PageRequest(
        form_title="Payer: Form",
        page_index=0,
        page_count=2,
        image_png=b"",
        fields=[
            labeling.FieldForLabeling(
                number=2, field_type="radio", pdf_field_name="sex", nearby_text="left: Sex:", export_values=["M", "F"]
            )
        ],
    )
    text = page_text(request)
    assert "Page 1 of 2" in text and '"number": 2' in text and '"checkbox_states"' in text


def test_label_form_labels_every_page_with_fields(form_data):
    data, form = form_data
    results, meta = label_form(HeuristicLabeler(), "Payer: Form", data, form, CANONICAL)
    assert sorted(results) == [0, 1]
    numbers = sorted(label.number for r in results.values() for label in r.labels.fields)
    assert numbers == list(range(1, len(form.fields) + 1))
    assert meta["pages_labeled"] == 2 and meta["labeler"] == "heuristic"


def test_heuristic_labels_come_from_tooltips_then_nearby_text(form_data):
    data, form = form_data
    results, _ = label_form(HeuristicLabeler(), "Payer: Form", data, form, CANONICAL)
    labels = {label.number: label for r in results.values() for label in r.labels.fields}
    assert labels[1].label == "Patient full name"  # tooltip
    assert labels[3].label == "Urgent review"  # caption to the right of the checkbox
    assert labels[1].canonical_field is None


def test_label_form_names_the_pages_that_failed(form_data):
    data, form = form_data
    replay = ReplayLabeler({0: {"fields": []}})  # nothing saved for page 2
    with pytest.raises(LabelingError, match="Page 2"):
        label_form(replay, "Payer: Form", data, form, CANONICAL)


def test_malformed_response_is_a_labeling_error():
    with pytest.raises(LabelingError, match="expected shape"):
        labeling.parse_labels({"fields": [{"label": "no number"}]})


def _rows(n: int) -> list[TemplateField]:
    return [TemplateField(position=i, pdf_field_name=f"f{i}", export_values=[], tooltip=f"tip {i}") for i in range(n)]


def _result(*fields: dict) -> dict[int, labeling.PageResult]:
    raw = {"fields": list(fields)}
    return {0: labeling.PageResult(labels=labeling.parse_labels(raw), raw=raw)}


def test_apply_labels_links_and_clamps():
    rows = _rows(2)
    apply_labels(
        rows,
        _result(
            {"number": 1, "label": " Patient name ", "canonical_field": "patient.name.full", "confidence": 1.7},
            {"number": 2, "label": "Nonsense", "canonical_field": "not.a.key", "confidence": -1},
        ),
        KEYS,
    )
    assert (rows[0].label, rows[0].canonical_key, rows[0].confidence) == ("Patient name", "patient.name.full", 1.0)
    assert (rows[1].canonical_key, rows[1].confidence) == (None, 0.0)


def test_apply_labels_keeps_valid_proposals_only():
    proposal = {"label": "Preferred language", "description": "", "value_type": "string", "category": "patient"}
    rows = _rows(3)
    apply_labels(
        rows,
        _result(
            {"number": 1, "label": "a", "proposed_canonical_field": {**proposal, "key": "patient.preferred_language"}},
            {"number": 2, "label": "b", "proposed_canonical_field": {**proposal, "key": "patient.name.full"}},
            {"number": 3, "label": "c", "proposed_canonical_field": {**proposal, "key": "Bad Key"}},
        ),
        KEYS,
    )
    assert rows[0].proposed_canonical_field["key"] == "patient.preferred_language"
    assert rows[1].canonical_key == "patient.name.full" and rows[1].proposed_canonical_field is None
    assert rows[2].proposed_canonical_field is None


def test_apply_labels_leaves_skipped_fields_for_review():
    rows = _rows(2)
    apply_labels(rows, _result({"number": 1, "label": "a"}), KEYS)
    assert rows[1].label == "tip 1" and rows[1].confidence == 0.0


def test_option_labels_only_for_real_states():
    rows = _rows(1)
    rows[0].export_values = ["M", "F"]
    apply_labels(
        rows,
        _result(
            {
                "number": 1,
                "label": "Sex",
                "option_labels": [
                    {"export_value": "M", "label": "Male"},
                    {"export_value": "X", "label": "Invented"},
                ],
            }
        ),
        KEYS,
    )
    assert rows[0].option_labels == {"M": "Male"}
