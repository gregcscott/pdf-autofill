"""Fill a template PDF with final values and flatten it (PLAN.md §3).

How a page is flattened, widget by widget:
- The widget's own appearance is drawn into the page: a checkbox or radio button's "on" state when it's ticked
  (so ticks look exactly as the form's author made them), a text field's blank appearance (borders, background).
  A widget without one gets its border and background drawn from its /MK settings instead.
- Values are drawn on top in Liberation Sans, embedded, which covers accented and Vietnamese names. Text shrinks
  to fit, down to a minimum size. Text that still doesn't fit is cut off with a marker, and printed in full on a
  continuation page added at the end.
- Every widget is then removed, with the AcroForm, so the result can't be edited. Push buttons (print, reset) and
  hidden widgets disappear. Signature fields are left blank.

Values are drawn with reportlab onto overlay pages that pypdf merges into the form's pages.
"""

import io
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    IndirectObject,
    NameObject,
    StreamObject,
)
from reportlab.lib.colors import Color, CMYKColor
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from app.config import settings
from app.fill.layout import (
    LEADING,
    TextLayout,
    fit_comb,
    fit_multiline,
    fit_single_line,
    wrap,
)
from app.ingest.extract import WidgetInfo, field_options, full_field_name, read_widget, widget_on_state
from app.pdf.kind import inherited

FONT = "FillSans"
FONT_BOLD = "FillSans-Bold"

_MULTILINE = 1 << 12
_COMB = 1 << 24
# Where to find text that didn't fit, longest first: narrow boxes get a shorter one. Text is laid out before the
# continuation sheet's page numbers are known, with 999 standing in; real page numbers are no wider.
_MARKERS = ["(full text on page {page})", "(see p. {page})", "(p. {page})"]
_SIZING_PAGE = 999


class FillError(RuntimeError):
    pass


@dataclass
class FieldFill:
    """A final value for one field: text, a dropdown option's value, or the state name of the box to tick."""

    value: str
    label: str = ""  # names the field on the continuation page


@dataclass
class FilledPdf:
    data: bytes
    continued: list[str]  # labels of the fields printed in full on a continuation page
    page_count: int


@dataclass
class _Overflow:
    field_name: str
    label: str
    page: int  # 0-based page of the first widget that overflowed
    text: str
    continuation_page: int = 0  # 1-based page number in the output


@dataclass
class _Drawing:
    """What to draw for one widget on the overlay: its border and background, and its text."""

    info: WidgetInfo
    box: bool  # draw the border and background from /MK (the widget has no appearance stream to use)
    layout: TextLayout | None = None
    comb_cells: int = 0
    align: int = 0
    color: Color | None = None
    overflow: _Overflow | None = None


@dataclass
class _PagePlan:
    drawings: list[_Drawing] = field(default_factory=list)
    appearances: list[tuple[IndirectObject, list[float]]] = field(default_factory=list)  # stream ref, rect


# --------------------------------------------------------------------------- fonts and text


@lru_cache
def _fonts() -> TTFont:
    folder = Path(settings.fill_font_dir)
    regular, bold = folder / "LiberationSans-Regular.ttf", folder / "LiberationSans-Bold.ttf"
    if not regular.exists() or not bold.exists():
        raise FillError(f"The fill font isn't installed: {regular} (Debian package fonts-liberation).")
    font = TTFont(FONT, str(regular))
    pdfmetrics.registerFont(font)
    pdfmetrics.registerFont(TTFont(FONT_BOLD, str(bold)))
    return font


def _sizing_markers() -> list[str]:
    return [m.format(page=_SIZING_PAGE) for m in _MARKERS]


def measure(text: str, size: float, font: str = FONT) -> float:
    return pdfmetrics.stringWidth(text, font, size)


_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u2028\u2029\ufeff]")


def clean_text(text: str) -> str:
    """NFC (so accented letters are single characters the font has), no control characters, and '?' for any
    character the font can't draw."""
    font = _fonts()
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    text = _CONTROL.sub("", text)
    covered = font.face.charToGlyph
    return "".join(ch if ch == "\n" or ord(ch) in covered else "?" for ch in text)


# --------------------------------------------------------------------------- PDF helpers


def _numbers(value) -> list[float]:
    return [float(v) for v in value.get_object()] if value is not None else []


def _color(components: list[float]) -> Color | None:
    match len(components):
        case 1:
            return Color(components[0], components[0], components[0])
        case 3:
            return Color(*components)
        case 4:
            return CMYKColor(*components)
    return None


def _da_font_size_and_color(da: str | None) -> tuple[float | None, Color | None]:
    """Font size and fill color from a default appearance string such as "/Helv 0 Tf 0 g"."""
    if not da:
        return None, None
    size = None
    if m := re.search(r"/\S+\s+([\d.]+)\s+Tf", da):
        size = float(m.group(1))
    color = None
    if m := re.search(r"([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+k\b", da):
        color = _color([float(g) for g in m.groups()])
    elif m := re.search(r"([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+rg\b", da):
        color = _color([float(g) for g in m.groups()])
    elif m := re.search(r"([\d.]+)\s+g\b", da):
        color = _color([float(m.group(1))])
    return size, color


def _appearance(widget: DictionaryObject, state: str | None) -> IndirectObject | None:
    """The widget's normal appearance stream: for buttons, the one for `state` ("Off" or an on-state name)."""
    ap = widget.get("/AP")
    normal = ap.get_object().raw_get("/N") if ap is not None and "/N" in ap.get_object() else None
    if normal is None:
        return None
    obj = normal.get_object()
    if isinstance(obj, StreamObject):
        return normal if state is None and isinstance(normal, IndirectObject) else None
    if state is None or not isinstance(obj, DictionaryObject) or f"/{state}" not in obj:
        return None
    ref = obj.raw_get(f"/{state}")
    return ref if isinstance(ref, IndirectObject) else None


def _appearance_matrix(stream: StreamObject, rect: list[float]) -> list[float] | None:
    """Place an appearance stream on its widget rect (PDF 32000-1, 12.5.5): the stream's bounding box, after its own
    /Matrix, is scaled and moved onto the rect. `Do` applies /Matrix itself."""
    bbox = _numbers(stream.get("/BBox")) or [0, 0, rect[2] - rect[0], rect[3] - rect[1]]
    a, b, c, d, e, f = _numbers(stream.get("/Matrix")) or [1, 0, 0, 1, 0, 0]
    corners = [(x, y) for x in (bbox[0], bbox[2]) for y in (bbox[1], bbox[3])]
    xs = [a * x + c * y + e for x, y in corners]
    ys = [b * x + d * y + f for x, y in corners]
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    if width <= 0 or height <= 0:
        return None
    sx, sy = (rect[2] - rect[0]) / width, (rect[3] - rect[1]) / height
    return [sx, 0, 0, sy, rect[0] - min(xs) * sx, rect[1] - min(ys) * sy]


def _page_resources(page: DictionaryObject) -> DictionaryObject:
    node = page
    for _ in range(50):
        if node is None:
            break
        if "/Resources" in node:
            return node["/Resources"].get_object()
        parent = node.get("/Parent")
        node = parent.get_object() if parent is not None else None
    return DictionaryObject()


def _draw_appearances(writer: PdfWriter, page_index: int, appearances: list[tuple[IndirectObject, list[float]]],
                      default_resources) -> None:
    """Draw widget appearance streams into the page's content, after the original content."""
    page = writer.pages[page_index]
    resources = DictionaryObject(_page_resources(page))
    xobjects = DictionaryObject(resources["/XObject"].get_object()) if "/XObject" in resources else DictionaryObject()
    ops: list[str] = []
    for n, (ref, rect) in enumerate(appearances):
        stream = ref.get_object()
        matrix = _appearance_matrix(stream, rect)
        if matrix is None:
            continue
        stream[NameObject("/Type")] = NameObject("/XObject")
        stream[NameObject("/Subtype")] = NameObject("/Form")
        if "/Resources" not in stream and default_resources is not None:
            # Some forms leave fonts like /ZaDb for the viewer to find in the AcroForm's /DR.
            stream[NameObject("/Resources")] = default_resources
        name = f"/FillAp{page_index}_{n}"
        xobjects[NameObject(name)] = ref
        ops.append(f"q {' '.join(f'{v:.4f}' for v in matrix)} cm {name} Do Q")
    if not ops:
        return
    resources[NameObject("/XObject")] = xobjects
    page[NameObject("/Resources")] = resources

    contents = page.get_contents()
    original = contents.get_data() if contents is not None else b""
    stream = DecodedStreamObject()
    stream.set_data(b"q\n" + original + b"\nQ\n" + "\n".join(ops).encode() + b"\n")
    page[NameObject("/Contents")] = writer._add_object(stream)


# --------------------------------------------------------------------------- planning


def _plan_widget(info: WidgetInfo, fill: FieldFill | None, acroform: DictionaryObject, page_index: int,
                 overflows: dict[str, _Overflow], plan: _PagePlan) -> None:
    widget, field_obj = info.widget, info.field

    if info.field_type in ("checkbox", "radio"):
        # The on state's name comes from the appearance dictionary, so a box without one can't be ticked.
        on_state = widget_on_state(widget)
        ticked = fill is not None and on_state is not None and fill.value == on_state
        ref = _appearance(widget, on_state if ticked else "Off")
        if ref is not None:
            plan.appearances.append((ref, info.rect))
        elif "/AP" not in widget:
            plan.drawings.append(_Drawing(info, box=True))
        return

    # Text, dropdowns, lists and signatures: the blank appearance (unless the template itself had a value, which it
    # would show), then the value on top.
    blank = _appearance(widget, None) if inherited(field_obj, "/V") in (None, "") else None
    if blank is not None:
        plan.appearances.append((blank, info.rect))
    drawing = _Drawing(info, box=blank is None)
    if fill is not None and fill.value and info.field_type != "signature":
        text = fill.value
        if info.field_type in ("dropdown", "listbox"):
            text = next((o["label"] for o in field_options(field_obj) if o["value"] == text), text)
        _lay_out_text(drawing, clean_text(text), fill, acroform, page_index, overflows)
    if drawing.box or drawing.layout is not None:
        plan.drawings.append(drawing)


def _border_width(widget: DictionaryObject) -> float:
    mk = widget.get("/MK")
    if mk is None or not _numbers(mk.get_object().get("/BC")):
        return 0.0
    if "/BS" in widget:
        return float(widget["/BS"].get_object().get("/W", 1))
    border = _numbers(widget.get("/Border"))
    return border[2] if len(border) >= 3 else 1.0


def _local_box(info: WidgetInfo) -> tuple[float, float, int]:
    """The widget's width and height as its text reads, after its /MK /R rotation, and the rotation."""
    mk = info.widget.get("/MK")
    rotation = int(mk.get_object().get("/R", 0)) % 360 if mk is not None else 0
    w, h = info.rect[2] - info.rect[0], info.rect[3] - info.rect[1]
    return (h, w, rotation) if rotation in (90, 270) else (w, h, rotation)


def _lay_out_text(drawing: _Drawing, text: str, fill: FieldFill, acroform: DictionaryObject, page_index: int,
                  overflows: dict[str, _Overflow]) -> None:
    info = drawing.info
    da = info.widget.get("/DA") or inherited(info.field, "/DA") or acroform.get("/DA")
    da_size, color = _da_font_size_and_color(str(da) if da is not None else None)
    drawing.color = color
    drawing.align = int(info.widget.get("/Q", inherited(info.field, "/Q") or acroform.get("/Q", 0)))
    width, height, _ = _local_box(info)
    border = _border_width(info.widget)
    pad_x, pad_y = border + 2, border + 1
    inner_w, inner_h = max(1.0, width - 2 * pad_x), max(1.0, height - 2 * pad_y)

    max_len = inherited(info.field, "/MaxLen")
    if info.field_type == "text" and info.ff & _COMB and max_len:
        drawing.comb_cells = int(max_len)
        drawing.layout = fit_comb(text, int(max_len), width / int(max_len), height, da_size, measure)
        return
    if info.field_type == "text" and info.ff & _MULTILINE:
        layout = fit_multiline(text, inner_w, inner_h, da_size, measure, _sizing_markers())
    else:
        layout = fit_single_line(text, inner_w, inner_h + 2, da_size, measure, _sizing_markers())
    drawing.layout = layout
    if layout.overflow:
        name = full_field_name(info.field)
        if name not in overflows:
            overflows[name] = _Overflow(name, fill.label or name, page_index, text)
        drawing.overflow = overflows[name]


# --------------------------------------------------------------------------- drawing


def _draw(c: Canvas, d: _Drawing) -> None:
    info = d.info
    x0, y0, x1, y1 = info.rect
    width, height, rotation = _local_box(info)
    c.saveState()
    match rotation:
        case 90:
            c.translate(x1, y0)
        case 180:
            c.translate(x1, y1)
        case 270:
            c.translate(x0, y1)
        case _:
            c.translate(x0, y0)
    if rotation:
        c.rotate(rotation)

    if d.box:
        _draw_box(c, info.widget, width, height)
    if d.layout is not None and d.layout.lines:
        c.setFillColor(d.color or Color(0, 0, 0))
        path = c.beginPath()
        path.rect(0, 0, width, height)
        c.clipPath(path, stroke=0, fill=0)
        _draw_text(c, d, width, height)
    c.restoreState()


def _draw_box(c: Canvas, widget: DictionaryObject, width: float, height: float) -> None:
    mk = widget.get("/MK")
    mk = mk.get_object() if mk is not None else DictionaryObject()
    background = _color(_numbers(mk.get("/BG")))
    if background is not None:
        c.setFillColor(background)
        c.rect(0, 0, width, height, stroke=0, fill=1)
    border_color = _color(_numbers(mk.get("/BC")))
    bw = _border_width(widget)
    if border_color is None or bw <= 0:
        return
    style = str(widget["/BS"].get_object().get("/S", "/S")) if "/BS" in widget else "/S"
    c.setStrokeColor(border_color)
    c.setLineWidth(bw)
    if style == "/U":
        c.line(0, bw / 2, width, bw / 2)
        return
    if style == "/D":
        dash = _numbers(widget["/BS"].get_object().get("/D")) or [3]
        c.setDash(dash)
    c.rect(bw / 2, bw / 2, width - bw, height - bw, stroke=1, fill=0)


def _draw_text(c: Canvas, d: _Drawing, width: float, height: float) -> None:
    layout = d.layout
    assert layout is not None
    face = _fonts().face
    ascent, descent = face.ascent / 1000, face.descent / 1000  # descent is negative
    size = layout.size
    lines = list(layout.lines)
    if layout.overflow and d.overflow is not None and lines[-1].endswith(layout.marker):
        template = _MARKERS[_sizing_markers().index(layout.marker)]
        lines[-1] = lines[-1][: -len(layout.marker)] + template.format(page=d.overflow.continuation_page)
    c.setFont(FONT, size)

    if d.comb_cells:
        cell = width / d.comb_cells
        baseline = (height - (ascent - descent) * size) / 2 - descent * size
        for n, ch in enumerate(lines[0]):
            c.drawCentredString((n + 0.5) * cell, baseline, ch)
        return

    border = _border_width(d.info.widget)
    pad_x, pad_y = border + 2, border + 1
    if d.info.field_type == "text" and d.info.ff & _MULTILINE:
        baselines = [height - pad_y - ascent * size - n * LEADING * size for n in range(len(lines))]
    else:
        baselines = [(height - (ascent - descent) * size) / 2 - descent * size]
    for line, baseline in zip(lines, baselines, strict=False):
        line_width = measure(line, size)
        if d.align == 1:
            x = (width - line_width) / 2
        elif d.align == 2:
            x = width - pad_x - line_width
        else:
            x = pad_x
        c.drawString(x, baseline, line)


# --------------------------------------------------------------------------- continuation pages

_SHEET_MARGIN = 54
_SHEET_TEXT_SIZE = 10
_SHEET_LEADING = 13


def _continuation_pages(items: list[_Overflow], first_page: int, title: str, header: str | None) -> list[list[tuple]]:
    """Lay out the continuation sheet. Each page is a list of (font, size, x, y, text) to draw. Sets each item's
    continuation_page."""
    width, height = letter
    text_width = width - 2 * _SHEET_MARGIN
    pages: list[list[tuple]] = []
    y = 0.0

    def new_page() -> None:
        nonlocal y
        pages.append([])
        y = height - _SHEET_MARGIN
        heading = "Continuation sheet" if len(pages) == 1 else "Continuation sheet (continued)"
        add(FONT_BOLD, 13, heading, 18)
        add(FONT, 9, title, 12)
        if header:
            add(FONT, 9, header, 12)
        y -= 10

    def add(font: str, size: float, text: str, leading: float) -> None:
        nonlocal y
        pages[-1].append((font, size, _SHEET_MARGIN, y - size, text))
        y -= leading

    new_page()
    for item in items:
        lines = wrap(item.text, text_width, _SHEET_TEXT_SIZE, measure)
        heading = f"{item.label} (page {item.page + 1})"
        if y - 16 - _SHEET_LEADING < _SHEET_MARGIN:
            new_page()
        add(FONT_BOLD, _SHEET_TEXT_SIZE, heading, 16)
        item.continuation_page = first_page + len(pages) - 1
        for line in lines:
            if y - _SHEET_LEADING < _SHEET_MARGIN:
                new_page()
            add(FONT, _SHEET_TEXT_SIZE, line, _SHEET_LEADING)
        y -= 10
    return pages


# --------------------------------------------------------------------------- entry point


def fill_pdf(data: bytes, values: dict[str, FieldFill], *, title: str, header: str | None = None) -> FilledPdf:
    """Fill the fields named in `values` (by full PDF field name), flatten every page, and add a continuation sheet
    if any text didn't fit. `title` and `header` (e.g. the patient's name) head the continuation sheet."""
    _fonts()
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(""):
        raise FillError("The template PDF is password protected.")
    writer = PdfWriter(clone_from=reader)
    root = writer._root_object
    acroform = root["/AcroForm"].get_object() if "/AcroForm" in root else DictionaryObject()
    default_resources = acroform.raw_get("/DR") if "/DR" in acroform else None

    plans: list[_PagePlan] = []
    overflows: dict[str, _Overflow] = {}
    for page_index, page in enumerate(writer.pages):
        plan = _PagePlan()
        plans.append(plan)
        if "/Annots" not in page:
            continue
        kept = ArrayObject()
        for ref in page["/Annots"].get_object():
            annot = ref.get_object()
            if not isinstance(annot, DictionaryObject) or annot.get("/Subtype") != "/Widget":
                kept.append(ref)
                continue
            info = read_widget(annot)
            if info is not None:
                _plan_widget(info, values.get(full_field_name(info.field)), acroform, page_index, overflows, plan)
        if kept:
            page[NameObject("/Annots")] = kept
        else:
            del page["/Annots"]

    page_count = len(writer.pages)
    sheet = _continuation_pages(list(overflows.values()), page_count + 1, title, header) if overflows else []

    for page_index, plan in enumerate(plans):
        if plan.appearances:
            _draw_appearances(writer, page_index, plan.appearances, default_resources)

    buffer = io.BytesIO()
    canvas = Canvas(buffer, invariant=1, pageCompression=1)
    drawn_pages = []
    for page_index, plan in enumerate(plans):
        if not plan.drawings:
            continue
        box = writer.pages[page_index].mediabox
        canvas.setPageSize((max(float(box.right), 1), max(float(box.top), 1)))
        for drawing in plan.drawings:
            _draw(canvas, drawing)
        canvas.showPage()
        drawn_pages.append(page_index)
    for lines in sheet:
        canvas.setPageSize(letter)
        for font, size, x, y, text in lines:
            canvas.setFont(font, size)
            canvas.drawString(x, y, text)
        canvas.showPage()
    if drawn_pages or sheet:
        canvas.save()
        overlay = PdfReader(io.BytesIO(buffer.getvalue()))
        for n, page_index in enumerate(drawn_pages):
            writer.pages[page_index].merge_page(overlay.pages[n])
        for n in range(len(sheet)):
            writer.add_page(overlay.pages[len(drawn_pages) + n])

    if "/AcroForm" in root:
        del root["/AcroForm"]
    for page in writer.pages:
        page.compress_content_streams()
    writer.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
    out = io.BytesIO()
    writer.write(out)
    return FilledPdf(data=out.getvalue(), continued=[o.label for o in overflows.values()], page_count=len(writer.pages))
