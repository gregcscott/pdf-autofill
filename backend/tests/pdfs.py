"""Small synthetic AcroForm PDFs for tests, so they don't depend on the downloaded sample forms.

`make_form()` builds a two-page form with one of each field type:

page 1  "Patient Name:"  [patient_name]   text, required, max length 40, tooltip, date format action
        "Sex:"  (o) M  (o) F             radio group "sex" with two widgets
        [x] "Urgent review"               checkbox "urgent"
        "State:" [state v]               dropdown with options
        [Print]                           push button (ignored)
        [hidden]                          hidden widget (ignored)
        [prescriber_signature]            signature
page 2  (rotated 90 degrees)
        [patient_name] again              second widget of the same field
        "Notes:" [notes]                  multiline text
"""

import io

from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    TextStringObject,
)


# A ticked box draws a solid black square over its whole 10 x 10 box; unticked, nothing.
ON_APPEARANCE = b"0 g 0 0 10 10 re f"


def _name(n: str) -> NameObject:
    return NameObject(n)


def _rect(*values: float) -> ArrayObject:
    return ArrayObject([NumberObject(v) for v in values])


class _Builder:
    def __init__(self) -> None:
        self.writer = PdfWriter()
        self.fields = ArrayObject()
        font = DictionaryObject(
            {_name("/Type"): _name("/Font"), _name("/Subtype"): _name("/Type1"), _name("/BaseFont"): _name("/Helvetica")}
        )
        self.font_ref = self.writer._add_object(font)

    def page(self, text_lines: list[tuple[float, float, str]], rotate: int = 0):
        page = self.writer.add_blank_page(width=612, height=792)
        if rotate:
            page[_name("/Rotate")] = NumberObject(rotate)
        page[_name("/Resources")] = DictionaryObject(
            {_name("/Font"): DictionaryObject({_name("/F1"): self.font_ref})}
        )
        ops = "".join(f"BT /F1 10 Tf {x} {y} Td ({t}) Tj ET\n" for x, y, t in text_lines)
        stream = DecodedStreamObject()
        stream.set_data(ops.encode())
        page[_name("/Contents")] = self.writer._add_object(stream)
        page[_name("/Annots")] = ArrayObject()
        return page

    def _appearance(self, content: bytes = b"") -> object:
        stream = DecodedStreamObject()
        stream.set_data(content)
        stream[_name("/Type")] = _name("/XObject")
        stream[_name("/Subtype")] = _name("/Form")
        stream[_name("/BBox")] = _rect(0, 0, 10, 10)
        return self.writer._add_object(stream)

    def widget(self, page, rect, **entries):
        widget = DictionaryObject(
            {_name("/Type"): _name("/Annot"), _name("/Subtype"): _name("/Widget"), _name("/Rect"): _rect(*rect)}
        )
        for k, v in entries.items():
            widget[_name(f"/{k}")] = v
        ref = self.writer._add_object(widget)
        page["/Annots"].append(ref)
        return widget, ref

    def states(self, on: str) -> DictionaryObject:
        return DictionaryObject(
            {
                _name("/N"): DictionaryObject(
                    {_name(f"/{on}"): self._appearance(ON_APPEARANCE), _name("/Off"): self._appearance()}
                )
            }
        )

    def field(self, page, rect, name: str, ft: str, **entries):
        widget, ref = self.widget(page, rect, T=TextStringObject(name), FT=_name(ft), **entries)
        self.fields.append(ref)
        return widget, ref

    def parent(self, name: str, ft: str, **entries):
        parent = DictionaryObject({_name("/T"): TextStringObject(name), _name("/FT"): _name(ft), _name("/Kids"): ArrayObject()})
        for k, v in entries.items():
            parent[_name(f"/{k}")] = v
        ref = self.writer._add_object(parent)
        self.fields.append(ref)
        return parent, ref

    def kid(self, page, parent, parent_ref, rect, **entries):
        widget, ref = self.widget(page, rect, Parent=parent_ref, **entries)
        parent["/Kids"].append(ref)
        return widget

    def finish(self) -> bytes:
        acroform = DictionaryObject({_name("/Fields"): self.fields})
        self.writer._root_object[_name("/AcroForm")] = self.writer._add_object(acroform)
        buffer = io.BytesIO()
        self.writer.write(buffer)
        return buffer.getvalue()


def make_form(title: str = "Test Prior Authorization Form") -> bytes:
    """A two-page form with every field type. Different titles give different bytes (and sha256)."""
    b = _Builder()
    p1 = b.page(
        [
            (72, 760, title),
            (72, 704, "Patient Name:"),
            (72, 664, "Sex:"),
            (136, 664, "M"),
            (186, 664, "F"),
            (96, 624, "Urgent review"),
            (72, 584, "State:"),
            (72, 504, "Prescriber signature:"),
        ]
    )
    p2 = b.page([(72, 704, "Notes:")], rotate=90)

    # Patient name: text field with widgets on both pages.
    name, name_ref = b.parent(
        "patient_name",
        "/Tx",
        TU=TextStringObject("Patient full name"),
        Ff=NumberObject(2),  # required
        MaxLen=NumberObject(40),
        AA=DictionaryObject(
            {_name("/F"): DictionaryObject({_name("/S"): _name("/JavaScript"), _name("/JS"): TextStringObject('AFDate_FormatEx("mm/dd/yyyy");')})}
        ),
    )
    b.kid(p1, name, name_ref, (150, 700, 400, 716))
    b.kid(p2, name, name_ref, (150, 740, 400, 756))

    sex, sex_ref = b.parent("sex", "/Btn", Ff=NumberObject(1 << 15 | 1 << 14))
    b.kid(p1, sex, sex_ref, (120, 662, 130, 672), AP=b.states("M"))
    b.kid(p1, sex, sex_ref, (170, 662, 180, 672), AP=b.states("F"))

    b.field(p1, (80, 622, 90, 632), "urgent", "/Btn", AP=b.states("Yes"))
    b.field(
        p1,
        (120, 580, 220, 596),
        "state",
        "/Ch",
        Ff=NumberObject(1 << 17),
        Opt=ArrayObject([ArrayObject([TextStringObject("TX"), TextStringObject("Texas")]), TextStringObject("CA")]),
    )
    b.field(p1, (400, 580, 460, 596), "print", "/Btn", Ff=NumberObject(1 << 16))
    b.field(p1, (400, 540, 460, 556), "hidden_field", "/Tx", F=NumberObject(2))
    b.field(p1, (200, 500, 400, 516), "prescriber_signature", "/Sig")
    b.field(p2, (120, 640, 500, 716), "notes", "/Tx", Ff=NumberObject(1 << 12))
    return b.finish()


def make_flat_pdf() -> bytes:
    b = _Builder()
    b.page([(72, 700, "Prior Authorization Request Form. Patient name, date of birth and member ID go here.")])
    buffer = io.BytesIO()
    b.writer.write(buffer)
    return buffer.getvalue()


def make_xfa_pdf() -> bytes:
    b = _Builder()
    p = b.page([(72, 700, "XFA form")])
    b.field(p, (100, 600, 300, 620), "x", "/Tx")
    acroform = DictionaryObject({_name("/Fields"): b.fields, _name("/XFA"): ArrayObject()})
    b.writer._root_object[_name("/AcroForm")] = b.writer._add_object(acroform)
    buffer = io.BytesIO()
    b.writer.write(buffer)
    return buffer.getvalue()


def make_fill_form() -> bytes:
    """A one-page form for filling edge cases:

    [member_id]   comb text, 10 cells, black border from /MK and no appearance stream (drawn from /MK when flattened)
    [short]       a tiny text box, too small for most values
    [notes]       multiline text in blue (DA "0 0 1 rg")
    [sideways]    text whose widget is rotated 90 degrees (/MK /R 90)
    a link annotation, which flattening keeps
    """
    b = _Builder()
    p = b.page([(72, 760, "Fill edge cases"), (72, 704, "Member ID:"), (72, 654, "Short:"), (72, 604, "Notes:")])
    b.field(
        p,
        (150, 700, 350, 720),
        "member_id",
        "/Tx",
        Ff=NumberObject(1 << 24),
        MaxLen=NumberObject(10),
        MK=DictionaryObject({_name("/BC"): ArrayObject([NumberObject(0), NumberObject(0), NumberObject(0)])}),
        DA=TextStringObject("/Helv 0 Tf 0 g"),
    )
    b.field(p, (150, 650, 190, 662), "short", "/Tx", DA=TextStringObject("/Helv 10 Tf 0 g"))
    b.field(
        p, (150, 500, 450, 615), "notes", "/Tx", Ff=NumberObject(1 << 12), DA=TextStringObject("/Helv 10 Tf 0 0 1 rg")
    )
    b.field(
        p,
        (500, 300, 520, 500),
        "sideways",
        "/Tx",
        MK=DictionaryObject({_name("/R"): NumberObject(90)}),
        DA=TextStringObject("/Helv 10 Tf 0 g"),
    )
    link = DictionaryObject(
        {_name("/Type"): _name("/Annot"), _name("/Subtype"): _name("/Link"), _name("/Rect"): _rect(72, 100, 200, 120)}
    )
    p["/Annots"].append(b.writer._add_object(link))
    return b.finish()
