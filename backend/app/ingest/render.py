"""Page images and nearby text, with pypdfium2 (BSD/Apache).

- Review screen: plain page images; the browser draws the field overlays.
- Labeling: page images with every field outlined and numbered, so the LLM can match numbers to what it sees.
  Positions come from the PDF, never from the model.
"""

import io
import re
import threading
from collections.abc import Iterable

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont

from app.ingest.extract import ExtractedField, PageGeometry

# pdfium isn't thread-safe; labeling renders pages while other requests may render review images.
_PDFIUM_LOCK = threading.Lock()

# Claude reads images up to about this many pixels on the long edge without downscaling them.
LABELING_LONG_EDGE = 1568

_OUTLINE = (220, 38, 38)
_TAG_BG = (220, 38, 38)
_TAG_TEXT = (255, 255, 255)


def render_page(data: bytes, page_index: int, width_px: int) -> Image.Image:
    """Render one page (crop box, rotation applied) at the given pixel width."""
    with _PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(data)
        try:
            page = pdf[page_index]
            scale = width_px / page.get_width()  # pdfium reports the displayed (rotated) size
            image = page.render(scale=scale, may_draw_forms=True).to_pil().convert("RGB")
            page.close()
        finally:
            pdf.close()
    return image


def page_png(data: bytes, page_index: int, width_px: int) -> bytes:
    buffer = io.BytesIO()
    render_page(data, page_index, width_px).save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def labeling_image(
    data: bytes, geometry: PageGeometry, page_index: int, numbered: Iterable[tuple[int, ExtractedField]]
) -> bytes:
    """The page with each field's widgets on it outlined and tagged with the field's number. Returns PNG bytes."""
    long_edge = max(geometry.width, geometry.height)
    width_px = round(geometry.width * LABELING_LONG_EDGE / long_edge)
    image = render_page(data, page_index, width_px)
    scale = image.width / geometry.width
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=max(11, round(7 * scale)))

    for number, f in numbered:
        for w in f.widgets:
            if w.page != page_index:
                continue
            x0, y0, x1, y1 = (v * scale for v in geometry.to_view(w.rect))
            draw.rectangle([x0, y0, x1, y1], outline=_OUTLINE, width=2)
            tag = str(number)
            left, top, right, bottom = draw.textbbox((0, 0), tag, font=font)
            tw, th = right - left + 4, bottom - top + 2
            # Put the tag just above the box's top-left corner, or inside it at the top of the page.
            tx, ty = x0, y0 - th if y0 - th >= 0 else y0
            draw.rectangle([tx, ty, tx + tw, ty + th], fill=_TAG_BG)
            draw.text((tx + 2 - left, ty + 1 - top), tag, fill=_TAG_TEXT, font=font)

    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def _clean(text: str) -> str:
    text = re.sub(r"_{2,}|\.{4,}", " ", text.replace("\ufffe", "").replace("\x02", ""))  # blank lines to write on
    return re.sub(r"\s+", " ", text).strip()


def add_nearby_text(data: bytes, fields: list[ExtractedField]) -> None:
    """Set each field's nearby_text to the printed text around its first widget: to the left and above, and for
    checkboxes and radio buttons also to the right, where their captions usually are."""
    with _PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(data)
        try:
            pages: dict[int, tuple[pdfium.PdfPage, pdfium.PdfTextPage]] = {}
            for f in fields:
                if f.page not in pages:
                    page = pdf[f.page]
                    pages[f.page] = (page, page.get_textpage())
                text_page = pages[f.page][1]
                x0, y0, x1, y1 = f.rect
                parts = []
                # Keep the text closest to the field: the end of what's on the left, the start of what's on the right.
                left = _clean(text_page.get_text_bounded(x0 - 200, y0 - 1, x0 - 0.5, y1 + 1))[-80:]
                if left:
                    parts.append(f"left: {left}")
                if f.field_type in ("checkbox", "radio"):
                    right = _clean(text_page.get_text_bounded(x1 + 0.5, y0 - 1, x1 + 200, y1 + 1))[:80]
                    if right:
                        parts.append(f"right: {right}")
                above = _clean(text_page.get_text_bounded(x0 - 4, y1, x1 + 4, y1 + 12))[:80]
                if above:
                    parts.append(f"above: {above}")
                f.nearby_text = " | ".join(parts) or None
            for page, text_page in pages.values():
                text_page.close()
                page.close()
        finally:
            pdf.close()
