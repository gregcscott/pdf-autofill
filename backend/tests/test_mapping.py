import pytest

from app.mapping import InvalidPath, canonical_values, parse_path, resolve_path

RECORD = {
    "name": {"given": "Ana", "family": "Ruiz"},
    "address": {"line": ["1 Main St"]},
    "coverages": [{"memberId": "W123"}, {"memberId": "U456"}],
    "empty": "",
}


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("name", ["name"]),
        ("name.given", ["name", "given"]),
        ("coverages[1].memberId", ["coverages", 1, "memberId"]),
        ("address.line[0]", ["address", "line", 0]),
    ],
)
def test_parse_path(path, expected):
    assert parse_path(path) == expected


@pytest.mark.parametrize("path", ["", ".name", "name.", "a..b", "[0]", "a[x]", "a]b", "a[0"])
def test_parse_path_rejects_malformed(path):
    with pytest.raises(InvalidPath):
        parse_path(path)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("name.given", "Ana"),
        ("coverages[0].memberId", "W123"),
        ("coverages[1].memberId", "U456"),
        ("address.line[0]", "1 Main St"),
        ("address.line[1]", None),  # index past the end
        ("coverages[5].memberId", None),
        ("name.middle", None),  # missing key
        ("name.given.first", None),  # descending into a string
        ("name[0]", None),  # indexing a dict
    ],
)
def test_resolve_path(path, expected):
    assert resolve_path(RECORD, path) == expected


def test_canonical_values_skips_missing_and_empty():
    links = [("patient.name.given", "name.given"), ("patient.name.middle", "name.middle"), ("x", "empty")]
    assert canonical_values(RECORD, links) == {"patient.name.given": "Ana"}
