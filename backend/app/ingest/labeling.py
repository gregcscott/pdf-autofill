"""Field meaning from the LLM (PLAN.md §2.2 B), behind one small interface.

Every LLM call in the app goes through a `Labeler`:
- `AnthropicLabeler` makes real, paid calls. Only the running app (a user uploading a form) and `make eval`, run by
  the user, use it.
- `ReplayLabeler` returns saved responses, `HeuristicLabeler` labels from tooltips and nearby text. Tests use these,
  so `make test` is free and gives the same result every run. `LLM_MODE=fake` uses the heuristic one in the app.

The LLM sees blank forms and field names only, never patient data.
"""

import base64
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel, Field, ValidationError

from app.seed.canonical import CATEGORIES, VALUE_TYPES

# Bump when the prompt or response schema changes, so saved responses and eval results say what produced them.
PROMPT_VERSION = "2026-12-21.1"

CANONICAL_KEY_PATTERN = r"^[a-z0-9_]+(\.[a-z0-9_]+)+$"


@dataclass(frozen=True)
class CanonicalChoice:
    key: str
    label: str
    value_type: str
    category: str
    description: str = ""


@dataclass
class FieldForLabeling:
    number: int  # what the field is tagged with on the page image; the reviewer sees the same number
    field_type: str
    pdf_field_name: str
    tooltip: str | None = None
    nearby_text: str | None = None
    export_values: list[str] = field(default_factory=list)
    options: list[str] = field(default_factory=list)
    max_len: int | None = None
    flags: list[str] = field(default_factory=list)


@dataclass
class PageRequest:
    form_title: str
    page_index: int
    page_count: int
    image_png: bytes  # the page with every field outlined and numbered
    fields: list[FieldForLabeling]


class ProposedField(BaseModel):
    key: str
    label: str
    description: str
    value_type: str
    category: str


class OptionLabel(BaseModel):
    export_value: str
    label: str


class FieldLabel(BaseModel):
    number: int
    label: str
    description: str = ""
    section: str = ""
    canonical_field: str | None = None
    confidence: float | None = None  # always set by the model; None from the heuristic labeler
    proposed_canonical_field: ProposedField | None = None
    option_labels: list[OptionLabel] = Field(default_factory=list)


class PageLabels(BaseModel):
    fields: list[FieldLabel]


@dataclass
class PageResult:
    labels: PageLabels
    raw: dict[str, Any]  # the model's JSON output, saved for replay in tests
    usage: dict[str, int] = field(default_factory=dict)
    model: str = ""
    seconds: float = 0.0


class LabelingError(RuntimeError):
    pass


class Labeler(Protocol):
    name: str

    def label_page(self, request: PageRequest, canonical: list[CanonicalChoice]) -> PageResult: ...


# --------------------------------------------------------------------------- prompt and schema


def response_schema(canonical: list[CanonicalChoice]) -> dict[str, Any]:
    """JSON schema for structured outputs. canonical_field is an enum, so the model can only pick real keys."""
    nullable_key = {"anyOf": [{"type": "string", "enum": sorted(c.key for c in canonical)}, {"type": "null"}]}
    proposal = {
        "type": "object",
        "properties": {
            "key": {"type": "string"},
            "label": {"type": "string"},
            "description": {"type": "string"},
            "value_type": {"type": "string", "enum": VALUE_TYPES},
            "category": {"type": "string", "enum": CATEGORIES},
        },
        "required": ["key", "label", "description", "value_type", "category"],
        "additionalProperties": False,
    }
    option = {
        "type": "object",
        "properties": {"export_value": {"type": "string"}, "label": {"type": "string"}},
        "required": ["export_value", "label"],
        "additionalProperties": False,
    }
    field_schema = {
        "type": "object",
        "properties": {
            "number": {"type": "integer"},
            "label": {"type": "string"},
            "description": {"type": "string"},
            "section": {"type": "string"},
            "canonical_field": nullable_key,
            "confidence": {"type": "number"},
            "proposed_canonical_field": {"anyOf": [proposal, {"type": "null"}]},
            "option_labels": {"type": "array", "items": option},
        },
        "required": [
            "number",
            "label",
            "description",
            "section",
            "canonical_field",
            "confidence",
            "proposed_canonical_field",
            "option_labels",
        ],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"fields": {"type": "array", "items": field_schema}},
        "required": ["fields"],
        "additionalProperties": False,
    }


_INSTRUCTIONS = """\
You label the fillable fields of blank US prior authorization forms published by health insurers. A clinic will
later fill these forms automatically from its patient records, so each field needs a clear label and, where one
fits, a link to a field of our canonical schema.

You get one page at a time: an image of the page with every fillable field outlined in red and tagged with its
number, and a list of those fields with what the PDF says about them (internal name, tooltip, printed text near
the box, checkbox states, dropdown options). The printed form is the authority; internal names are often
meaningless or wrong.

For every listed field return:

- label: what a person filling the form would call it, as short as is clear. For checkboxes and radio buttons
  include the question and the option, e.g. "Patient sex: Female" or "Urgent review requested". Fix obvious
  typos; keep the form's wording otherwise.
- description: one short sentence on what goes in the field, if the label doesn't make it obvious. Otherwise "".
- section: the heading of the form section the field is in, as printed (e.g. "Patient Information"), or "".
- canonical_field: the canonical key whose value, inserted exactly as stored, would fill this field. Or null.
- confidence: from 0 to 1, how sure you are that canonical_field (or leaving it null) is right.
- proposed_canonical_field: see below. Usually null.
- option_labels: for checkboxes and radio buttons, what each listed checkbox state means when selected, e.g.
  {"export_value": "_F_On", "label": "Female"}. An empty list for other field types.

Return exactly one entry per listed field, using its number, and no others.

Linking rules:
1. Link only when the field asks for exactly that information about the right party. Patient, subscriber or
   insured, prescriber or requesting provider, servicing provider or facility, and primary care provider are
   different parties. On medical forms the requesting provider is the prescriber.
2. Values are inserted as is, with no reformatting, splitting or joining. A field that wants part of a value
   (separate MM / DD / YYYY boxes, an area code) gets null. A single box for street, city, state and ZIP links
   to the matching ".address.full" field. A box for both first and last name links to ".name.full".
3. Repeated table rows: link the first row only, and the second row too where the schema has a "secondary"
   field (e.g. diagnosis codes). Later rows get null.
4. Checkboxes and radio buttons link to the canonical field whose value decides them (the "Female" box and the
   "Male" box both link to patient.sex; "Urgent" and "Standard" review boxes link to request.urgency; "Initial"
   and "Renewal" link to request.type). The label and option_labels say which value each one stands for.
   Yes/No answers to clinical questions get null.
5. Signature fields get null. The date next to the prescriber's signature, or a "today's date" field, links to
   request.date.
6. The insurer the form is sent to is coverage.payer_name ("Issuer name", "Submitted to", "Plan name"), and its
   phone and fax are coverage.payer_phone and coverage.payer_fax.
7. Clinical questions, attestations and criteria checklists get null unless a request.* field matches exactly
   (e.g. a free-text "clinical rationale" or "medications tried" box).

Proposing a new canonical field: only when canonical_field is null and the field asks for a reusable fact that
many prior authorization forms ask for and a clinic might store (for example the patient's preferred language).
Never for one-off clinical questions, attestations, signatures, later table rows or partial values. The key is
lower snake_case segments joined by dots, starting with the category's prefix (patient., coverage.,
prescriber., servicing_provider. or primary_care_provider., diagnosis., request.), following the style of the
existing keys. value_type is one of: string, date, phone, email, code, text (long free text).

The canonical schema (key | label | type | notes):
"""


def system_prompt(canonical: list[CanonicalChoice]) -> str:
    lines = [_INSTRUCTIONS]
    for category in CATEGORIES:
        members = [c for c in canonical if c.category == category]
        if not members:
            continue
        lines.append(f"\n[{category}]")
        for c in members:
            notes = f" | {c.description}" if c.description else ""
            lines.append(f"{c.key} | {c.label} | {c.value_type}{notes}")
    return "\n".join(lines)


def page_text(request: PageRequest) -> str:
    fields = []
    for f in request.fields:
        entry: dict[str, Any] = {"number": f.number, "type": f.field_type, "pdf_name": f.pdf_field_name}
        if f.tooltip:
            entry["tooltip"] = f.tooltip
        if f.nearby_text:
            entry["nearby_text"] = f.nearby_text
        if f.export_values:
            entry["checkbox_states"] = f.export_values
        if f.options:
            entry["options"] = f.options
        if f.max_len:
            entry["max_length"] = f.max_len
        if f.flags:
            entry["flags"] = f.flags
        fields.append(entry)
    return (
        f"Form: {request.form_title}\n"
        f"Page {request.page_index + 1} of {request.page_count}. Fields on this page:\n"
        f"{json.dumps(fields, ensure_ascii=False, indent=1)}"
    )


# --------------------------------------------------------------------------- implementations


class AnthropicLabeler:
    """Real labeling with Claude. Every call costs money: see PLAN.md §9."""

    name = "anthropic"

    def __init__(self, model: str, effort: str, timeout_seconds: float):
        import anthropic  # imported here so tests never construct a real client by accident

        self._anthropic = anthropic
        self.model = model
        self.effort = effort
        # Each attempt gets the full timeout; the SDK retries twice on timeouts, rate limits and server errors.
        self.client = anthropic.Anthropic(timeout=anthropic.Timeout(timeout_seconds, connect=10.0), max_retries=2)

    def label_page(self, request: PageRequest, canonical: list[CanonicalChoice]) -> PageResult:
        anthropic = self._anthropic
        started = time.monotonic()
        try:
            with self.client.beta.messages.stream(
                model=self.model,
                max_tokens=64000,
                # Same system prompt for every page and form: cache it.
                system=[{"type": "text", "text": system_prompt(canonical), "cache_control": {"type": "ephemeral"}}],
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": base64.standard_b64encode(request.image_png).decode("ascii"),
                                },
                            },
                            {"type": "text", "text": page_text(request)},
                        ],
                    }
                ],
                output_config={
                    "effort": self.effort,
                    "format": {"type": "json_schema", "schema": response_schema(canonical)},
                },
                # If a safety classifier declines the request, retry it on the model Anthropic recommends.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                message = stream.get_final_message()
        except anthropic.AuthenticationError as exc:
            raise LabelingError("The Anthropic API key is missing or invalid.") from exc
        except anthropic.RateLimitError as exc:
            raise LabelingError("Rate limited by the Anthropic API. Try again in a minute.") from exc
        except anthropic.APITimeoutError as exc:
            raise LabelingError("The labeling request timed out.") from exc
        except anthropic.APIStatusError as exc:
            raise LabelingError(f"Anthropic API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise LabelingError("Couldn't reach the Anthropic API.") from exc

        if message.stop_reason == "refusal":
            raise LabelingError("The model declined to label this page.")
        if message.stop_reason == "max_tokens":
            raise LabelingError("The labeling response was cut off (max_tokens).")
        text = next((b.text for b in message.content if b.type == "text"), None)
        if text is None:
            raise LabelingError("The labeling response had no text.")
        raw = json.loads(text)
        usage = message.usage
        return PageResult(
            labels=parse_labels(raw),
            raw=raw,
            usage={
                "input_tokens": usage.input_tokens or 0,
                "output_tokens": usage.output_tokens or 0,
                "cache_creation_input_tokens": usage.cache_creation_input_tokens or 0,
                "cache_read_input_tokens": usage.cache_read_input_tokens or 0,
            },
            model=message.model,
            seconds=round(time.monotonic() - started, 2),
        )


class ReplayLabeler:
    """Returns saved model output, keyed by page index. For tests."""

    name = "replay"

    def __init__(self, pages: dict[int, dict[str, Any]], model: str = "replay"):
        self.pages = pages
        self.model = model

    def label_page(self, request: PageRequest, canonical: list[CanonicalChoice]) -> PageResult:
        if request.page_index not in self.pages:
            raise LabelingError(f"No saved response for page {request.page_index + 1}.")
        raw = self.pages[request.page_index]
        return PageResult(labels=parse_labels(raw), raw=raw, model=self.model)


class HeuristicLabeler:
    """Labels from the tooltip or nearby printed text, links nothing. No API calls: for tests and LLM_MODE=fake."""

    name = "heuristic"

    def label_page(self, request: PageRequest, canonical: list[CanonicalChoice]) -> PageResult:
        labels = []
        for f in request.fields:
            label = f.tooltip or _nearby_caption(f) or _humanize(f.pdf_field_name)
            labels.append(
                FieldLabel(
                    number=f.number,
                    label=label[:120],
                    option_labels=[OptionLabel(export_value=v, label=_humanize(v)) for v in f.export_values],
                )
            )
        result = PageLabels(fields=labels)
        return PageResult(labels=result, raw=result.model_dump(), model="heuristic")


def _nearby_caption(f: FieldForLabeling) -> str | None:
    if not f.nearby_text:
        return None
    parts = dict(p.split(": ", 1) for p in f.nearby_text.split(" | ") if ": " in p)
    side = parts.get("right") if f.field_type in ("checkbox", "radio") else parts.get("left")
    return (side or parts.get("above") or "").strip(" :") or None


def _humanize(name: str) -> str:
    return re.sub(r"[_\s]+", " ", name.split(".")[-1]).strip() or name


def parse_labels(raw: dict[str, Any]) -> PageLabels:
    try:
        return PageLabels.model_validate(raw)
    except ValidationError as exc:
        raise LabelingError(f"The labeling response didn't match the expected shape: {exc.errors()[0]['msg']}") from exc
