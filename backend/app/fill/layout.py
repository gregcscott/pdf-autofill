"""Fit a value into a form field's box (PLAN.md §3, long text).

Text shrinks down to MIN_FONT_SIZE. If it still doesn't fit, as much as fits is shown, ending with a marker that
points to the extra page where the full text is printed. Pure functions: `measure` gives a string's width in points
at a font size, so these don't depend on a particular font.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

Measure = Callable[[str, float], float]

MIN_FONT_SIZE = 6.0
MAX_AUTO_SIZE = 12.0  # fields whose font size is 0 ("auto") in the PDF
MAX_AUTO_MULTILINE_SIZE = 10.0
LEADING = 1.15  # line height, as a multiple of the font size
_STEP = 0.5
ELLIPSIS = "…"


@dataclass
class TextLayout:
    size: float
    lines: list[str]
    overflow: bool = False  # didn't fit at the minimum size: the last line ends with `marker`
    marker: str = ""


def start_size(da_size: float | None, box_height: float, multiline: bool) -> float:
    """The font size to try first: the PDF's own size if it sets one, never taller than the box."""
    if da_size and da_size > 0:
        size = min(da_size, box_height - 1)
    elif multiline:
        size = MAX_AUTO_MULTILINE_SIZE
    else:
        size = min(MAX_AUTO_SIZE, (box_height - 2) * 0.8)
    return max(MIN_FONT_SIZE, round(size, 2))


def fit_single_line(
    text: str, width: float, height: float, da_size: float | None, measure: Measure, markers: Sequence[str]
) -> TextLayout:
    text = " ".join(text.split())
    size = start_size(da_size, height, multiline=False)
    natural = measure(text, size)
    if natural <= width:
        return TextLayout(size, [text])
    # Width scales with size, so the size that fits can be computed rather than searched for.
    fitted = int(size * width / natural * 10) / 10
    if fitted >= MIN_FONT_SIZE:
        return TextLayout(fitted, [text])
    line, marker = cut_to_fit(text, width, MIN_FONT_SIZE, measure, markers)
    return TextLayout(MIN_FONT_SIZE, [line], overflow=True, marker=marker)


def fit_multiline(
    text: str, width: float, height: float, da_size: float | None, measure: Measure, markers: Sequence[str]
) -> TextLayout:
    size = start_size(da_size, height, multiline=True)
    while True:
        lines = wrap(text, width, size, measure)
        if block_height(len(lines), size) <= height:
            return TextLayout(size, lines)
        if size <= MIN_FONT_SIZE:
            break
        size = max(MIN_FONT_SIZE, size - _STEP)

    room = max(1, int((height - 1.1 * MIN_FONT_SIZE) / (LEADING * MIN_FONT_SIZE)) + 1)
    kept = lines[: room - 1]
    rest = " ".join(lines[room - 1 :])
    line, marker = cut_to_fit(rest, width, MIN_FONT_SIZE, measure, markers)
    return TextLayout(MIN_FONT_SIZE, [*kept, line], overflow=True, marker=marker)


def fit_comb(text: str, cells: int, cell_width: float, height: float, da_size: float | None, measure: Measure) -> TextLayout:
    """One character per cell. Characters past the last cell are dropped (the preview warns about this)."""
    chars = "".join(text.split())[:cells]
    size = start_size(da_size, height, multiline=False)
    widest = max((measure(ch, size) for ch in chars), default=0)
    if widest > cell_width - 1 > 0:
        size = max(MIN_FONT_SIZE, int(size * (cell_width - 1) / widest * 10) / 10)
    return TextLayout(size, [chars])


def block_height(line_count: int, size: float) -> float:
    """Height of a block of lines, from the top of the first line to the bottom of the last."""
    return 1.1 * size + (line_count - 1) * LEADING * size if line_count else 0.0


def wrap(text: str, width: float, size: float, measure: Measure) -> list[str]:
    """Greedy word wrap. Keeps the text's own line breaks, and breaks words too long for a line."""
    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}" if line else word
            if measure(candidate, size) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
            line = word
            while measure(line, size) > width and len(line) > 1:
                cut = _longest_prefix(line, width, size, measure)
                lines.append(line[:cut])
                line = line[cut:]
        lines.append(line)
    while len(lines) > 1 and not lines[-1]:
        lines.pop()
    return lines


def cut_to_fit(text: str, width: float, size: float, measure: Measure, markers: Sequence[str]) -> tuple[str, str]:
    """As many whole words of `text` as fit on one line followed by "… marker", or as many characters if not even
    one word fits. `markers` go from longest to shortest: the longest that leaves room for a word (or a few
    characters) is used; in a box too narrow for any text, the longest that fits on its own. Returns the line and
    the marker used."""
    words = text.split()
    attempts = [(_shown_before(words, f"{ELLIPSIS} {m}", width, size, measure), m) for m in markers]
    useful = [(shown, m) for shown, m in attempts if shown and (" " in shown or shown in words or len(shown) >= 4)]
    for shown, marker in useful or [(shown, m) for shown, m in attempts if shown]:
        return f"{shown}{ELLIPSIS} {marker}", marker
    marker = next((m for m in markers if measure(m, size) <= width), markers[-1])
    return marker, marker


def _shown_before(words: list[str], tail: str, width: float, size: float, measure: Measure) -> str:
    """The words that fit before `tail`, or the start of the first word if no whole word does."""
    shown = ""
    for word in words:
        candidate = f"{shown} {word}" if shown else word
        if measure(f"{candidate}{tail}", size) > width:
            break
        shown = candidate
    if not shown and words:
        room = width - measure(tail, size)
        if room > 0 and measure(words[0][:1], size) <= room:
            shown = words[0][: _longest_prefix(words[0], room, size, measure)]
    return shown


def _longest_prefix(text: str, width: float, size: float, measure: Measure) -> int:
    lo, hi = 1, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if measure(text[:mid], size) <= width:
            lo = mid
        else:
            hi = mid - 1
    return lo
