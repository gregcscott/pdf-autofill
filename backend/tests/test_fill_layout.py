from app.fill.layout import (
    MIN_FONT_SIZE,
    block_height,
    cut_to_fit,
    fit_comb,
    fit_multiline,
    fit_single_line,
    start_size,
    wrap,
)

MARKERS = ["(full text on page 999)", "(see p. 999)", "(p. 999)"]


def measure(text: str, size: float) -> float:
    """Every character is half as wide as the font size."""
    return len(text) * size * 0.5


def test_start_size_uses_the_pdf_size_but_never_taller_than_the_box():
    assert start_size(10, 20, multiline=False) == 10
    assert start_size(10, 8, multiline=False) == 7  # box height - 1
    assert start_size(0, 14, multiline=False) == 9.6  # auto: 80% of the box, less padding
    assert start_size(0, 40, multiline=False) == 12  # auto is capped
    assert start_size(None, 100, multiline=True) == 10
    assert start_size(0, 3, multiline=False) == MIN_FONT_SIZE


def test_single_line_that_fits_keeps_its_size():
    layout = fit_single_line("José Núñez", 200, 14, 10, measure, MARKERS)
    assert (layout.size, layout.lines, layout.overflow) == (10, ["José Núñez"], False)


def test_single_line_shrinks_to_fit():
    text = "x" * 40  # 200pt at size 10
    layout = fit_single_line(text, 160, 14, 10, measure, MARKERS)
    assert layout.lines == [text] and not layout.overflow
    assert MIN_FONT_SIZE <= layout.size <= 8 and measure(text, layout.size) <= 160


def test_single_line_joins_lines():
    assert fit_single_line("123 Main St\nApt 4", 500, 14, 10, measure, MARKERS).lines == ["123 Main St Apt 4"]


def test_single_line_too_long_even_at_the_minimum_size_is_cut_with_a_marker():
    text = "word " * 60
    layout = fit_single_line(text, 150, 14, 10, measure, MARKERS)
    assert layout.overflow and layout.size == MIN_FONT_SIZE
    assert layout.lines[0].endswith("… (full text on page 999)") and layout.marker == MARKERS[0]
    assert measure(layout.lines[0], MIN_FONT_SIZE) <= 150


def test_narrow_boxes_get_a_shorter_marker():
    line, marker = cut_to_fit("Bartholomew-Featherstonehaugh", 45, 6, measure, MARKERS)
    assert marker == "(p. 999)" and line.startswith("Bar") and line.endswith("… (p. 999)")
    assert cut_to_fit("Bartholomew", 26, 6, measure, MARKERS) == ("(p. 999)", "(p. 999)")


def test_multiline_wraps_and_shrinks_until_it_fits():
    text = "lorem ipsum dolor sit amet " * 8
    layout = fit_multiline(text, 200, 60, 10, measure, MARKERS)
    assert not layout.overflow and len(layout.lines) > 1
    assert block_height(len(layout.lines), layout.size) <= 60
    assert all(measure(line, layout.size) <= 200 for line in layout.lines)


def test_multiline_overflow_fills_the_box_then_marks_the_last_line():
    text = "lorem ipsum dolor sit amet " * 100
    layout = fit_multiline(text, 200, 40, 10, measure, MARKERS)
    assert layout.overflow and layout.size == MIN_FONT_SIZE
    assert block_height(len(layout.lines), MIN_FONT_SIZE) <= 40
    assert layout.lines[-1].endswith(layout.marker)


def test_wrap_keeps_line_breaks_and_breaks_long_words():
    assert wrap("one two\n\nthree", 1000, 10, measure) == ["one two", "", "three"]
    assert wrap("a" * 25, 50, 10, measure) == ["a" * 10, "a" * 10, "a" * 5]


def test_comb_puts_one_character_per_cell_and_drops_the_rest():
    layout = fit_comb("W 1234 5678 999", 10, 12, 20, 0, measure)
    assert layout.lines == ["W123456789"]
    assert measure("W", layout.size) <= 11
