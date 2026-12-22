"""Read the fillable fields of an AcroForm PDF: structure only, no meaning (PLAN.md §2.2 A).

Everything the PDF says about a field is kept, even where v1 doesn't use it yet, so later milestones (validation,
mapping expressions) don't need templates uploaded again.
"""

import io
import logging
from dataclasses import dataclass, field
from typing import Any

from pypdf import PdfReader
from pypdf.generic import DictionaryObject

from app.pdf.kind import inherited

# /Ff field flag bits (PDF 32000-1, tables 221, 226, 228 and 230).
_COMMON_FLAGS = {1: "read_only", 2: "required", 4: "no_export"}
_TEXT_FLAGS = {
    1 << 12: "multiline",
    1 << 13: "password",
    1 << 20: "file_select",
    1 << 22: "do_not_spell_check",
    1 << 23: "do_not_scroll",
    1 << 24: "comb",
    1 << 25: "rich_text",
}
_BUTTON_FLAGS = {1 << 14: "no_toggle_to_off", 1 << 25: "radios_in_unison"}
_CHOICE_FLAGS = {1 << 18: "editable", 1 << 19: "sort", 1 << 21: "multi_select", 1 << 26: "commit_on_change"}
_RADIO = 1 << 15
_PUSHBUTTON = 1 << 16
_COMBO = 1 << 17

_HIDDEN_ANNOT = 2  # annotation /F bit


@dataclass
class PageGeometry:
    """How a page is displayed: its crop box and rotation, and the resulting size in points."""

    crop_box: list[float]
    rotation: int

    @property
    def width(self) -> float:
        w = self.crop_box[2] - self.crop_box[0]
        h = self.crop_box[3] - self.crop_box[1]
        return h if self.rotation in (90, 270) else w

    @property
    def height(self) -> float:
        w = self.crop_box[2] - self.crop_box[0]
        h = self.crop_box[3] - self.crop_box[1]
        return w if self.rotation in (90, 270) else h

    def to_view(self, rect: list[float]) -> list[float]:
        """PDF rect [x0, y0, x1, y1] (origin bottom left) -> displayed rect in points (origin top left)."""
        cx0, cy0, cx1, cy1 = self.crop_box
        w, h = cx1 - cx0, cy1 - cy0

        def point(x: float, y: float) -> tuple[float, float]:
            u, v = x - cx0, cy1 - y  # unrotated, origin top left
            match self.rotation:
                case 90:
                    return h - v, u
                case 180:
                    return w - u, h - v
                case 270:
                    return v, w - u
                case _:
                    return u, v

        (ax, ay), (bx, by) = point(rect[0], rect[1]), point(rect[2], rect[3])
        return [round(min(ax, bx), 2), round(min(ay, by), 2), round(max(ax, bx), 2), round(max(ay, by), 2)]

    def as_json(self) -> dict[str, Any]:
        return {
            "width": round(self.width, 2),
            "height": round(self.height, 2),
            "crop_box": self.crop_box,
            "rotation": self.rotation,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "PageGeometry":
        return cls(crop_box=list(data["crop_box"]), rotation=int(data["rotation"]))


@dataclass
class Widget:
    page: int
    rect: list[float]  # PDF coordinates
    export_value: str | None = None  # checkbox/radio "on" state


@dataclass
class ExtractedField:
    pdf_field_name: str
    field_type: str  # text | checkbox | radio | dropdown | listbox | signature
    widgets: list[Widget]
    options: list[dict[str, str]] = field(default_factory=list)
    max_len: int | None = None
    flags: list[str] = field(default_factory=list)
    format_action: str | None = None
    tooltip: str | None = None
    nearby_text: str | None = None

    @property
    def page(self) -> int:
        return self.widgets[0].page

    @property
    def rect(self) -> list[float]:
        return self.widgets[0].rect

    @property
    def export_values(self) -> list[str]:
        values: list[str] = []
        for w in self.widgets:
            if w.export_value and w.export_value not in values:
                values.append(w.export_value)
        return values


@dataclass
class ExtractedForm:
    pages: list[PageGeometry]
    fields: list[ExtractedField]  # in reading order


class ExtractionError(ValueError):
    pass


def _text(value: Any) -> str | None:
    if value is None:
        return None
    value = value.get_object()
    if hasattr(value, "get_data"):  # JavaScript can be a stream
        value = value.get_data().decode("latin-1", "replace")
    text = str(value).strip()
    return text or None


def full_field_name(obj: DictionaryObject) -> str:
    parts: list[str] = []
    seen = 0
    while obj is not None and seen < 50:
        if "/T" in obj:
            parts.append(str(obj["/T"]))
        parent = obj.get("/Parent")
        obj = parent.get_object() if parent is not None else None
        seen += 1
    return ".".join(reversed(parts))


def field_type_of(ft: str, ff: int) -> str | None:
    if ft == "/Tx":
        return "text"
    if ft == "/Btn":
        if ff & _PUSHBUTTON:
            return None  # print / reset buttons: nothing to fill
        return "radio" if ff & _RADIO else "checkbox"
    if ft == "/Ch":
        return "dropdown" if ff & _COMBO else "listbox"
    if ft == "/Sig":
        return "signature"
    return None


def _flags(field_type: str, ff: int) -> list[str]:
    table = dict(_COMMON_FLAGS)
    if field_type == "text":
        table |= _TEXT_FLAGS
    elif field_type in ("checkbox", "radio"):
        table |= _BUTTON_FLAGS
    elif field_type in ("dropdown", "listbox"):
        table |= _CHOICE_FLAGS
    return [name for bit, name in table.items() if ff & bit]


def field_options(field_obj: DictionaryObject) -> list[dict[str, str]]:
    opts = inherited(field_obj, "/Opt")
    if opts is None:
        return []
    result = []
    for item in opts.get_object():
        item = item.get_object()
        if isinstance(item, list) and len(item) >= 2:
            result.append({"value": str(item[0].get_object()), "label": str(item[1].get_object())})
        else:
            result.append({"value": str(item), "label": str(item)})
    return result


def widget_on_state(widget: DictionaryObject) -> str | None:
    ap = widget.get("/AP")
    normal = ap.get_object().get("/N") if ap is not None else None
    normal = normal.get_object() if normal is not None else None
    if isinstance(normal, DictionaryObject):
        for state in normal:
            if state != "/Off":
                return str(state).lstrip("/")
    return None


def _format_action(field_obj: DictionaryObject, widget: DictionaryObject) -> str | None:
    for obj in (field_obj, widget):
        aa = obj.get("/AA")
        if aa is None:
            continue
        fmt = aa.get_object().get("/F")
        if fmt is not None:
            js = _text(fmt.get_object().get("/JS"))
            if js:
                return js
    return None


@dataclass
class WidgetInfo:
    widget: DictionaryObject
    field: DictionaryObject  # the terminal field the widget belongs to (often the widget itself)
    field_type: str
    ff: int  # field flags, inherited
    rect: list[float]  # PDF coordinates, normalized so x0 < x1 and y0 < y1


def read_widget(annot: Any) -> WidgetInfo | None:
    """The fillable field behind a visible widget annotation, or None for anything else: other annotations, hidden
    or zero-size widgets, push buttons. Extraction reads these widgets, and filling draws them."""
    if not isinstance(annot, DictionaryObject) or annot.get("/Subtype") != "/Widget":
        return None
    if int(annot.get("/F", 0)) & _HIDDEN_ANNOT or "/Rect" not in annot:
        return None
    r = [float(v) for v in annot["/Rect"]]
    rect = [min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])]
    if rect[2] - rect[0] < 1 or rect[3] - rect[1] < 1:
        return None

    if "/T" in annot:
        field_obj = annot
    elif annot.get("/Parent") is not None:
        field_obj = annot["/Parent"].get_object()
    else:
        return None

    ft = inherited(field_obj, "/FT")
    ff = int(inherited(field_obj, "/Ff") or 0)
    field_type = field_type_of(str(ft), ff) if ft is not None else None
    if field_type is None:
        return None
    return WidgetInfo(widget=annot, field=field_obj, field_type=field_type, ff=ff, rect=rect)


def _ref_key(obj: DictionaryObject) -> tuple[int, int] | int:
    ref = getattr(obj, "indirect_reference", None)
    return (ref.idnum, ref.generation) if ref is not None else id(obj)


def extract_form(data: bytes) -> ExtractedForm:
    """Read every fillable field, with all its widgets, in reading order (page, then top to bottom, left to right)."""
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(""):
        raise ExtractionError("The PDF is password protected.")

    pages: list[PageGeometry] = []
    fields: dict[Any, ExtractedField] = {}

    for page_index, page in enumerate(reader.pages):
        box = [float(v) for v in page.cropbox]
        geometry = PageGeometry(
            crop_box=[min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])],
            rotation=int(page.rotation or 0) % 360,
        )
        pages.append(geometry)

        for annot_ref in page.get("/Annots") or []:
            info = read_widget(annot_ref.get_object())
            if info is None:
                continue
            widget, field_obj, field_type, ff = info.widget, info.field, info.field_type, info.ff
            rect = info.rect

            key = _ref_key(field_obj)
            entry = Widget(
                page=page_index,
                rect=[round(v, 2) for v in rect],
                export_value=widget_on_state(widget) if field_type in ("checkbox", "radio") else None,
            )
            if key in fields:
                fields[key].widgets.append(entry)
                if fields[key].format_action is None:
                    fields[key].format_action = _format_action(field_obj, widget)
                continue

            max_len = inherited(field_obj, "/MaxLen")
            fields[key] = ExtractedField(
                pdf_field_name=full_field_name(field_obj),
                field_type=field_type,
                widgets=[entry],
                options=field_options(field_obj) if field_type in ("dropdown", "listbox") else [],
                max_len=int(max_len) if max_len is not None else None,
                flags=_flags(field_type, ff),
                format_action=_format_action(field_obj, widget),
                tooltip=_text(field_obj.get("/TU")),
            )

    # Two separate fields can share a name only in broken PDFs; keep the first so names stay unique per template.
    unique: dict[str, ExtractedField] = {}
    for f in fields.values():
        unique.setdefault(f.pdf_field_name, f)

    return ExtractedForm(pages=pages, fields=_reading_order(list(unique.values()), pages))


def _reading_order(fields: list[ExtractedField], pages: list[PageGeometry]) -> list[ExtractedField]:
    """Page by page, lines top to bottom, left to right within a line. Boxes whose tops are within 6pt share a line."""
    tops = {id(f): pages[f.page].to_view(f.rect) for f in fields}
    ordered: list[ExtractedField] = []
    for page in sorted({f.page for f in fields}):
        on_page = sorted((f for f in fields if f.page == page), key=lambda f: tops[id(f)][1])
        line: list[ExtractedField] = []
        for f in on_page:
            if line and tops[id(f)][1] - tops[id(line[0])][1] > 6:
                ordered.extend(sorted(line, key=lambda g: tops[id(g)][0]))
                line = []
            line.append(f)
        ordered.extend(sorted(line, key=lambda g: tops[id(g)][0]))
    return ordered
