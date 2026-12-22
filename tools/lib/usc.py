"""Read a title of the United States Code, or the appendix of one, from the HTML file the Office
of the Law Revision Counsel of the House of Representatives offers for download:

    https://uscode.house.gov/download.html

Each title is one ZIP archive that holds one file, which ``fetch_source`` reads like a page. The
file is a run of items. An item is a division (a part, a chapter, a rule set) or a unit (a
section, a rule, a form), and it opens with comments that name it and its place:

    <!-- documentid:28A_Rule_1 ... currentthrough:20261210_119-162not155 ... -->
    <!-- expcite:TITLE 28-APPENDIX!@!FEDERAL RULES OF CIVIL PROCEDURE!@!TITLE I. ...!@!Rule 1 -->

Inside an item every piece stands in a named field (``<!-- field-start:statute -->``). The
``statute`` field is the operative text. Everything else that is not a heading or a table of
contents is a note: source credits, committee notes, amendment notes, footnotes.

``items()`` takes the file apart, and ``body()`` turns the fields of one item into the lines of a
document. A field, a paragraph class or a heading that is not known here stops the puller.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

from .pull import LayoutError, html_to_paragraphs, notes_heading, plain_text, strip_tags

# The bounds of the items in a file.
START_MARKER = "<body"
END_MARKER = "</body>"
ITEM = "<!-- documentid:"
_NAME = re.compile(r"<!-- expcite:(.*?) -->")
_CURRENT = re.compile(r"currentthrough:(\S+)")
_FIELD = re.compile(r"<!-- field-start:([\w-]+) -->")
_COMMENT = re.compile(r"(?s)<!--.*?-->")
_CONVERTED = re.compile(r"<!-- CONVERSION-DATETIME:(\d{8})\d* -->")
_THROUGH = re.compile(r"<!-- SEARCHABLE-LAWS-ENACTED-THROUGH:(.*?) -->")

# A list of the sections or rules of a division: rows of two columns inside one block.
_TOC = re.compile(r'(?s)<div class="analysis">\s*(?:<div><div [^>]*>.*?</div><div [^>]*>.*?</div></div>\s*)*</div>')
# The h3 or h4 lines that stand between the lists of a longer table of contents, and its spacers.
_TOC_HEAD = re.compile(r'(?s)<h[1-6] class="(?:analysis-subhead|note-head|analysis-head)">.*?</h[1-6]>')

_HEADS = re.compile(
    r'(?s)<(h[1-6]) class="(?:section|title|item|large-item|part|chapter|subchapter|subpart|usc-title|form)-head">(.*?)</\1>'
)
# The fields that hold a heading: of a unit in force, of one that is not, and of a division.
UNIT_HEADS = ("head", "repealedhead", "omittedhead")
HEAD_FIELDS = (*UNIT_HEADS, "structuralhead", "largeitemhead", "titlehead", "formimagecreditandhead")
# How a paragraph that is operative text is marked. A statute field that holds another kind of
# paragraph is looked at before it is read as law.
_OPERATIVE = re.compile(r"^(?:statutory-body|usc28a[Ff]orm|presidential-signature|formula|analysis-subhead|intabledata|note-body-block|signature)")
_CREDIT = re.compile(r'(?s)<p class="rules-form-source-credit">.*?</p>')

MARKUP: dict[str, str] = {
    "a": "Links are the anchors of footnote marks (an address that begins with #). Only their text is kept.",
    "i": "Italics set captions inside a provision, case names, titles and similar words. They are kept as plain text.",
    "sup": "Superscripts carry the footnote marks in the text and in the footnotes. The mark stays as a digit in the "
           "text, and the footnote itself is kept under a notes heading. A mark on a heading is left out of the heading.",
    "table": "A table is kept as paragraphs, one per row, with the cells separated by a vertical bar.",
    "img": "The source sets some matter as pictures, which hold no text. They are not reproduced.",
}


@dataclass
class Item:
    """One division or unit. ``path`` is its place, from the title down, as the source names it."""

    path: list[str]
    html: str  # everything after the comments that name it, without the lists of a table of contents
    fields: list[tuple[str, str]] = field(default_factory=list)
    images: int = 0

    @property
    def name(self) -> str:
        return self.path[-1]

    @property
    def unit(self) -> bool:
        """True for a section, a rule or a form, and False for a division. A unit that was
        repealed or omitted has a heading of its own kind and no field for operative text."""
        return any(name in UNIT_HEADS or name == "statute" for name, _ in self.fields)

    @property
    def raw_head(self) -> str:
        """The heading the source prints, tags and all, or '' when it prints none."""
        for name, text in self.fields:
            if name in HEAD_FIELDS:
                m = _HEADS.search(text)
                if m:
                    return m.group(2)
        return ""

    @property
    def head(self) -> str:
        """The heading's text, without the mark of a footnote."""
        return " ".join(strip_tags(re.sub(r"(?s)<sup>.*?</sup>", "", self.raw_head)).split())

    @property
    def head_marks(self) -> list[str]:
        """The footnote marks on the heading, which our heading leaves out."""
        return [strip_tags(m).strip() for m in re.findall(r"(?s)<sup>(.*?)</sup>", self.raw_head)]


def release(text: str) -> dict[str, str]:
    """What the file says about its own date: ``through`` (the laws it takes in, in its words),
    ``current`` (the mark every item carries) and ``converted`` (the day the file was made)."""
    marks = set(_CURRENT.findall(text))
    if len(marks) != 1:
        raise LayoutError(f"the items carry {len(marks)} different 'currentthrough' marks: {sorted(marks)[:4]}")
    through, converted = _THROUGH.search(text), _CONVERTED.search(text)
    if not through or not converted:
        raise LayoutError("the file does not say which laws it takes in, or when it was made")
    return {"through": through.group(1), "current": marks.pop(), "converted": converted.group(1)}


def currency_note(release: dict[str, str], printed: str = "") -> str:
    """What the file says about how current it is, for a document and its corpus."""
    through, current = release["through"], release["current"]
    note = f'The file says it takes in the laws "{through}", and every item in it carries the mark "currentthrough:{current}".'
    return note + (f' The rules print "{printed}".' if printed else "")


def _without_toc(name: str, text: str) -> str:
    """A field of a division without its table of contents. The ``analysis`` field holds one, and
    in one place of the federal rules a committee's note as well, which stays."""
    text = _TOC.sub("", text)
    if name != "analysis":
        return text
    if "<div" not in text and "[" in plain_text(text):
        return text  # no list at all: a line such as "[Abrogated (Apr. 29, 2015, eff. Dec. 1, 2015).]"
    rest = _TOC_HEAD.sub("", text)
    if not plain_text(_COMMENT.sub("", rest)).strip():
        return "".join(_COMMENT.findall(text))
    if 'class="note-body"' not in rest:
        raise LayoutError(f"text in a table of contents: {plain_text(rest)[:80]!r}")
    return text


def items(text: str) -> list[Item]:
    """Every item, in order. ``text`` is the body of the file, which the puller bounds with
    ``between(source.text, START_MARKER, END_MARKER)``: a file cut short has no end marker."""
    out: list[Item] = []
    for piece in text.split(ITEM)[1:]:
        named = _NAME.search(piece)
        if not named:
            raise LayoutError(f"an item without a name: {piece[:80]!r}")
        path = [" ".join(html.unescape(p).split()) for p in named.group(1).split("!@!")]
        parts = _FIELD.split(piece[named.end() :])
        if plain_text(_COMMENT.sub("", parts[0])).strip():
            raise LayoutError(f"text outside the fields of {path[-1]!r}: {plain_text(parts[0])[:80]!r}")
        fields = list(zip(parts[1::2], parts[2::2]))
        if not any(n in UNIT_HEADS or n == "statute" for n, _ in fields):
            # A division. In a unit a list is part of a note (the list of a set of rules, say) and stays.
            fields = [(n, _without_toc(n, t)) for n, t in fields]
        if out and path == out[-1].path and out[-1].unit and not any(n == "head" for n, _ in fields):
            # The file breaks one rule's notes in two at a line set as a heading. They are read as one.
            fields = [*out[-1].fields, *[("continued-note", t) for _, t in fields]]
            out.pop()
        kept = "".join(f"<!-- field-start:{n} -->{t}" for n, t in fields)
        out.append(Item(path, kept, fields, len(re.findall(r"<img\b", kept))))
    if not out:
        raise LayoutError("no items in the file")
    return out


def _paragraphs(text: str) -> list[str]:
    """Paragraphs of a field. A subheading inside it is a paragraph of its own."""
    return html_to_paragraphs(re.sub(r"(?is)<(/?)h[1-6]\b[^>]*>", r"<\1p>", text))


def body(item: Item) -> list[str]:
    """The lines under an item's heading: its operative text, then a notes heading and its notes."""
    text: list[str] = []
    notes: list[str] = []
    for name, content in item.fields:
        if name in HEAD_FIELDS:
            if name == "structuralhead" and not _HEADS.search(content):
                raise LayoutError(f"{item.name}: a division without a heading")
            rest = _HEADS.sub("", content, count=1)
            notes += _paragraphs(rest)
            continue
        if name == "statute":
            content, end, after = content.partition("<!-- field-end:statute -->")
            if not end or plain_text(_COMMENT.sub("", after)).strip():
                raise LayoutError(f"{item.name}: text after the end of the statute field")
            if notes:
                raise LayoutError(f"{item.name}: operative text after notes")
            credits = _CREDIT.findall(content)
            if credits and plain_text(content[content.index(credits[0]) + len(credits[0]) :]).strip():
                raise LayoutError(f"{item.name}: text after the credit of a form")
            content = _CREDIT.sub("", content)
            for cls in re.findall(r'<(?:p|h[1-6]) class="([^"]*)"', content):
                if not _OPERATIVE.match(cls) and not (cls == "note-body" and "Form" in item.name):
                    raise LayoutError(f"{item.name}: a paragraph of class {cls!r} in the operative text")
            text += _paragraphs(content)
            notes += [p for c in credits for p in _paragraphs(c)]
            continue
        paras = _paragraphs(content)
        if "Form" in item.name and not text and not notes and 'class="usc28aForm' in content:
            text += paras  # the file keeps the body of one form in a note field, under an empty statute field
        elif name == "analysis" and not item.unit and not notes and paras and all(p.startswith("[") for p in paras):
            text += paras  # all the source prints under the division: that it was abrogated
        else:
            notes += paras
    return text + ([notes_heading(), *notes] if notes else [])


_DIVISION = re.compile(r"^(TITLE|ARTICLE|PART|CHAPTER|SUBCHAPTER) ([IVXLC]+|\d*[A-Z]?)(?:\.\s|\u2014)\s*(.+)$")
_CLOSED = re.compile(r"^\[(TITLE|ARTICLE|PART|CHAPTER|SUBCHAPTER) ([IVXLC]+|\d*[A-Z]?)\u2014.+\]$")
_UNIT = re.compile(r"^(\[?)(?:(Rule|Form) (\d+(?:\.\d+)?[A-Z]?|[A-Z])|(\u00a7{1,2}) ?(\d+[^.]*))\. (.+)$")


def division_lines(item: Item) -> list[str]:
    """A division: ``## Title I. SCOPE OF RULES; FORM OF ACTION`` and its notes. A division that
    is closed ("[CHAPTER 9-REPEALED]") keeps its bracketed line as its text."""
    if item.unit:
        raise LayoutError(f"operative text under the division {item.name!r}")
    head = item.head
    closed, m = _CLOSED.match(head), _DIVISION.match(head)
    if closed:
        return [f"## {closed.group(1).capitalize()} {closed.group(2)}", head, *body(item)]
    if head.startswith("[") or not head:
        raise LayoutError(f"a division heading of an unknown shape: {head[:80]!r}")
    return [f"## {m.group(1).capitalize()} {m.group(2)}. {m.group(3)}" if m else f"## {head}", *body(item)]


def unit_lines(item: Item, prefix: str = "") -> list[str]:
    """A section, rule or form: ``### Section 81. Alabama``, its text and its notes. When its
    heading gives only its status ("[Reserved]", "[Section 142. Repealed. ...]"), the heading is
    the number alone and the line the source prints is the text."""
    if not item.unit:
        raise LayoutError(f"{item.name!r} is not a unit")
    head = item.head
    m = _UNIT.match(head)
    if not m:
        raise LayoutError(f"a unit heading of an unknown shape: {head[:80]!r}")
    bracket, word, number, sections, range_, catch = m.groups()
    ident = f"{prefix}{word} {number}" if word else f"{'Sections' if len(sections) > 1 else 'Section'} {range_}"
    lines = body(item)
    if bracket or catch[0] in "[(":
        return [f"### {ident}", head, *lines]
    if (not lines or lines[0].startswith("#")) and not item.images:
        raise LayoutError(f"{ident} has a caption and no text")
    return [f"### {ident}. {catch}", *lines]


def left_out(parts: list[Item]) -> list[str]:
    """The footnote marks that stand on headings, which ``build_document`` is told about."""
    return [mark for item in parts for mark in item.head_marks]


def check_text(parts: list[Item]) -> str:
    """The text a reader of the file sees, for the verbatim check. A comment can stand inside a
    word, so comments go before the words are read."""
    return " ".join(plain_text(_COMMENT.sub("", item.html)) for item in parts)


def document_lines(parts: list[Item], prefix: str = "") -> tuple[list[str], int]:
    """The lines of a document made of these items, and the number of its units. An item that
    prints nothing is passed by. The Code has two sections 1932 in one chapter: the second of
    two units with one number says so in its heading, so that each has an address of its own."""
    lines: list[str] = []
    seen: set[str] = set()
    units = 0
    for item in parts:
        if not check_text([item]).strip() and not item.images:
            continue
        if not item.unit:
            lines += division_lines(item)
            continue
        new = unit_lines(item, prefix)
        ident, dot, catch = new[0].partition(". ")
        if ident in seen:
            ident = f"{ident} (second)"
            if ident in seen:
                raise LayoutError(f"{item.name!r} stands three times in one document")
            new[0] = ident + dot + catch
        seen.add(ident)
        lines += new
        units += 1
    return lines, units
