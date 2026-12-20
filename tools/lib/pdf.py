"""Reading the text of a PDF, with the rails a page of HTML gets.

A PDF holds glyphs at positions on a page. It has no paragraphs, and what looks like markup
is a drawing. Four things follow.

  Two readings.   ``read_pdf`` reads the file with pdfminer.six, which says where every glyph
                  and every drawn rule is, and builds the lines of each page from that. It
                  reads the same file again with pypdf, which shares no code with the first.
                  A page the two read differently is reported, and ``pdf_text`` refuses it.
                  The second reading is also what ``verbatim_check`` compares a document with.
                  A file does not say where a word ends either: each library works that out
                  in its own way. A word the two split differently is reported
                  (``split_differently``), and ``pdf_text`` refuses the file.
                  Both readings depend on the release of each library, so the reader runs
                  only with the two releases that ``LIBRARIES`` names.
  Marks are drawings.  Struck text is ordinary text with a rule drawn across it, and inserted
                  text is ordinary text with a rule under it. Read without the rules, a
                  redline gives deleted words as if they were in force. The census finds the
                  rules by where they lie, and a struck run is written ``~~like this~~``.
                  A rule that cannot be seen is no mark: a file made from a table often
                  draws the borders of its cells in white, under every line of the text.
                  A link is a rectangle laid over the page with an address behind it: the
                  words under it are written ``[like this](address)``.
  Paragraphs are a guess.  A line says where it starts, how far it is from the line above, its
                  type size and whether it is bold. The puller says which lines start a
                  paragraph, since that differs from one family of documents to the next. No
                  check can see a wrong paragraph break: white space is not compared.
  A glyph has a name.  The file says in a table of its own which character each glyph is, and
                  both libraries read that table. For a face of symbols the table is sometimes
                  wrong: the page shows a section sign and the file calls it an apostrophe.
                  No reading can see that, since both take the same wrong character. The
                  census counts the glyphs of such faces (``symbol_faces``), and whoever
                  writes or reviews a puller looks at the page. A file can also draw a glyph
                  and give no character for it at all. Such a glyph is counted and written
                  as the sign for a character that is not known, and ``pdf_text`` refuses the
                  file: a file set wholly in such faces holds no text a reader can take.

What is refused outright: a file that does not end the way a PDF ends (a download cut short),
an encrypted file (its publisher restricts what a reader may do with it), a page that is a
picture of a page (a scan, whose text layer is character recognition and not the publisher's
text), and a file the two libraries do not count the same pages in.

One column of text per page is assumed: lines are read from the top of the page down. A page
set in columns is read wrongly here, and the two readings then disagree on the order.
"""

from __future__ import annotations

import collections
import io
import logging
import re
import statistics
from dataclasses import dataclass, field
from typing import Callable, Iterable, Sequence

# What the census counts. Each kind that occurs must be accounted for by the puller.
CENSUS = ("struck", "underlined", "coloured", "italic", "raised", "symbol", "image", "link", "note", "form", "rule")

WHAT = {
    "struck": "glyphs with a rule drawn through them: in a redline, text that is deleted",
    "underlined": "glyphs with a rule drawn under them: in a redline, text that is added",
    "coloured": "glyphs drawn in a colour other than black or a tone near it",
    "italic": "letters set in an italic face",
    "raised": "small glyphs set above the line, such as footnote marks",
    "symbol": "glyphs in a face of symbols. The file says which character each is, and there it is sometimes wrong: "
    "compare each with the page",
    "image": "pictures on a page (a seal, a signature, a scanned exhibit)",
    "link": "links laid over a page. The words under a link to an address are written [like this](address)",
    "note": "notes, highlights or stamps attached to a page; they are not in the text",
    "form": "form fields; what is typed into a field is not in the text",
    "rule": "ruled lines that touch no text, such as a separator or the grid of a table",
}

STRIKE = "~~"
# A link as it is written into a line: [words](address). The words may hold one pair of
# square brackets.
_LINK_MARK = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\(([^)\s]*)\)")

# A rule this thin, in points, is a line and not a box.
_THIN = 2.0
# Where a rule lies in a glyph's box, from its bottom (0) to its top (1): under the text or
# through it. Measured on Word and Acrobat output, an underline lies near 0.2 and a strike
# near 0.55.
_UNDER = (-0.25, 0.30)
_THROUGH = (0.30, 0.85)
# The brightest part of a colour that still reads as black, from 0 (black) to 1.
_DARK = 0.3
# The darkest part of a colour that cannot be told from the white of the page.
_PALE = 0.97

_LIGATURES = {
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st",
}
# Layout, not text: no-break space, soft hyphen, zero width space, byte order mark.
_LAYOUT = {0x00A0: " ", 0x00AD: None, 0x200B: None, 0xFEFF: None, **{ord(k): v for k, v in _LIGATURES.items()}}

_BOLD = re.compile(r"(?i)bold|black|heavy")
_ITALIC = re.compile(r"(?i)italic|oblique")
# A face whose name says that it holds symbols and not letters.
_SYMBOL = re.compile(r"(?i)symbol|dingbat|wingding|webding|wpmath|wpiconic|wpbox|mtextra|marlett")
# A file that takes fewer different letters and digits than this from a face sets no words in it.
_LETTERS = 3
# What the first library writes for a glyph the file gives no character for: the file draws
# the glyph and does not say which character it is.
_NAMELESS = re.compile(r"\(cid:\d+\)")
NAMELESS = "\ufffd"  # how such a glyph is written in a line: the sign for a character that is not known
# The six letters and the plus sign a file puts before the name of a face it holds only part of.
_SUBSET = re.compile(r"^[A-Z]{6}\+")
_STYLE = re.compile(r"(?i)bold|italic|oblique|regular|roman|light|medium|black|heavy|semi|demi|narrow|condensed")


class PdfError(RuntimeError):
    """The file cannot be read as the publisher's text. ``pull`` turns it into a LayoutError."""


# What a reading finds depends on the two libraries as much as on the file. An older release
# of the second one ended words in other places than the page shows, in three files of court
# rules, and the release named here does not. ``requirements.txt`` names the same releases,
# and a test holds the two lists together. A change of either release is a change of the
# reader: every PDF the library holds is then read again from its file.
LIBRARIES = {"pdfminer.six": "20260107", "pypdf": "7.4.2"}


class ReaderError(RuntimeError):
    """This machine has another release of a library than the reader is checked with. It
    says nothing about any file."""


def require_libraries() -> None:
    """Stop unless this machine has the releases that ``LIBRARIES`` names."""
    from importlib import metadata

    for name, wanted in LIBRARIES.items():
        try:
            found = metadata.version(name)
        except metadata.PackageNotFoundError:
            found = None
        if found != wanted:
            has = f"{name} {found}" if found else f"no {name}"
            raise ReaderError(
                f"this machine has {has}, and the PDF reader is checked with {name} {wanted}. What a reading finds "
                "depends on the release, so nothing is read: run pip install -r requirements.txt"
            )


@dataclass
class Line:
    """One line of a page, as a reader sees it."""

    page: int  # counted from 1
    text: str  # white space squeezed; struck runs written ~~like this~~, linked words [like this](address)
    indent: float  # where the first glyph starts, in points from the left edge of the page
    right: float  # where the last glyph ends
    top: float  # from the top edge of the page down to the top of the line, in points
    size: float  # the commonest type size on the line, in points
    gap: float | None  # white space between this line and the one above it; None at the top of a page
    bold: bool  # every letter and digit is in a bold face
    italic: bool  # every letter is in an italic face
    struck: int = 0  # glyphs a rule is drawn through
    underlined: int = 0  # glyphs a rule is drawn under
    coloured: int = 0  # glyphs in a colour other than black or a tone near it
    slanted: int = 0  # letters in an italic face
    raised: int = 0  # glyphs set smaller than the line's type and above its base line
    symbol: int = 0  # glyphs in a face of symbols: see ``symbol_faces``
    nameless: int = 0  # glyphs the file gives no character for, each written as ``NAMELESS``
    words: str | None = None  # the glyphs alone, as the reader found them; None on a line made by hand
    first: float = 0.0  # how wide the first word is, in points
    faces: dict[str, str] = field(default_factory=dict)  # each face on the line, with the glyphs set in it

    @property
    def plain(self) -> str:
        """The text without strike marks and link marks."""
        return self.words if self.words is not None else unmarked(self.text)


@dataclass
class Link:
    """One link laid over a page."""

    page: int
    target: str | None  # the address behind it; None when it leads to a place in the file itself
    words: str  # the words under it, which the line carries as [words](target); "" when it lies on no text


@dataclass
class PdfRead:
    """What ``read_pdf`` found in one file."""

    pages: int
    lines: list[Line]
    check_pages: list[str]  # each page's text as the second library reads it
    census: dict[str, int]
    disagreements: list[str] = field(default_factory=list)  # pages the two libraries read differently
    empty_pages: list[int] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    # Each face of symbols, with the characters the file gives for its glyphs and how often.
    symbols: dict[str, dict[str, int]] = field(default_factory=dict)
    nameless: int = 0  # glyphs the file gives no character for
    # Words the two libraries split differently, on pages where they read the same characters.
    split_words: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        """The text for searching and for quotes: each page as one run of text, a blank line
        between pages. Lines are joined as ``join`` joins them, so a passage that runs over
        the end of a line can be found. A struck run stays marked, since a quote may not
        rest on it. Link marks are left out: a quote is words, not addresses."""
        return "\n\n".join(
            unlinked(join([line for line in self.lines if line.page == number]))
            for number in sorted({line.page for line in self.lines})
        )

    @property
    def check_text(self) -> str:
        return "\n".join(self.check_pages)


def normal(text: str) -> str:
    """Take typesetting out of extracted text: ligature glyphs become their letters, a no-break
    space becomes a space, and invisible characters go."""
    return text.translate(_LAYOUT)


def _squeeze(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _dense(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _spaced(text: str) -> list[bool]:
    """For each character of ``text`` that is not white space, whether white space stands
    before it."""
    out: list[bool] = []
    seen = False
    for ch in text:
        if ch.isspace():
            seen = True
        else:
            out.append(seen)
            seen = False
    return out


def split_differently(first: str, second: str) -> list[tuple[str, str]]:
    """Words that two readings of the same characters split differently: each as the first
    reading has it and as the second has it.

    A PDF does not say where a word ends. Each library works it out from where the glyphs
    stand, in its own way. A space between two letters or digits that only one of them finds
    makes two words of one, or one of two, and no check can say which the page shows. A space
    next to a punctuation mark changes no word and is not counted."""
    a = _dense(first)
    if a != _dense(second):
        raise ValueError("the two readings do not hold the same characters")
    one, two = _spaced(first), _spaced(second)
    found: dict[tuple[int, int], tuple[str, str]] = {}
    for n in range(1, len(a)):
        if one[n] == two[n] or not (a[n - 1].isalnum() and a[n].isalnum()):
            continue
        # The word runs as far, each way, as letters and digits go without a space both readings have.
        lo, hi = n - 1, n + 1
        while lo > 0 and a[lo - 1].isalnum() and not (one[lo] and two[lo]):
            lo -= 1
        while hi < len(a) and a[hi].isalnum() and not (one[hi] and two[hi]):
            hi += 1
        found[(lo, hi)] = tuple(  # type: ignore[assignment]
            "".join((" " if spaced[i] and i > lo else "") + a[i] for i in range(lo, hi)) for spaced in (one, two)
        )
    return list(found.values())


def face_name(fontname: str | None) -> str:
    """The name of a face as a person knows it: without the prefix of a face held in part."""
    return _SUBSET.sub("", fontname or "") or "(no name)"


def _family(face: str) -> str:
    """What the name of a face has in common with the names of its bold and italic forms."""
    name = _STYLE.sub("", re.sub(r"[^A-Za-z]", "", face)).lower()
    return re.sub(r"(?:ps)?mt$|ps$", "", name)


def symbol_faces(seen: dict[str, collections.Counter]) -> set[str]:
    """Which faces of a file hold symbols and not the letters of its words.

    ``seen`` maps each face to the characters the file gives for the glyphs set in it, white
    space aside. A face is one of symbols when its name says so. It is also one when the file
    takes hardly a letter from it (fewer than three different letters and digits), unless it
    is the bold or italic form of a face the file sets words in: a full stop in italic type
    is no symbol.

    This finds the faces where a wrong character has been seen. It cannot find every one. A
    file can call a glyph of any face by a wrong character, and only a look at the page shows
    that.
    """

    def worded(face: str) -> bool:
        return len({ch for ch in seen[face] if ch.isalnum()}) >= _LETTERS

    families = {_family(face) for face in seen if worded(face) and not _SYMBOL.search(face)}
    return {face for face in seen if _SYMBOL.search(face) or (not worded(face) and _family(face) not in families)}


def given(counts: dict[str, int]) -> str:
    """The characters a file gives for the glyphs of a face, each with its code and how often."""
    return ", ".join(f"{ch} (U+{ord(ch):04X}) x{n}" if len(ch) == 1 else f"{ch} x{n}" for ch, n in counts.items())


def _tone(colour) -> tuple | None:
    """A colour as parts from 0 (dark) to 1 (light), however the file says it: gray, RGB or
    CMYK. None for a colour that is not given in numbers, such as a pattern."""
    if isinstance(colour, (int, float)):
        colour = (colour,)
    if not isinstance(colour, (tuple, list)) or not all(isinstance(v, (int, float)) for v in colour):
        return None
    if len(colour) in (1, 3):
        return tuple(colour)
    if len(colour) == 4:
        c, m, y, k = colour
        return ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
    return None


def _black(colour) -> bool:
    """True for black and for a tone so dark it reads as black. Text pasted from a web page is
    often a very dark gray."""
    if colour is None:
        return True
    tone = _tone(colour)
    return tone is not None and max(tone) <= _DARK


def _unseen(shape) -> bool:
    """True for a drawn shape that leaves no trace on a white page: one that is neither
    filled nor stroked, or whose paint is white. A page with a dark ground is not allowed
    for: law is printed black on white."""
    paints = []
    if getattr(shape, "fill", False):
        paints.append(getattr(shape, "non_stroking_color", None))
    if getattr(shape, "stroke", False):
        paints.append(getattr(shape, "stroking_color", None))
    tones = [_tone(paint) for paint in paints]
    return all(tone is not None and min(tone) >= _PALE for tone in tones)


def unlinked(text: str) -> str:
    """``text`` with each ``[words](address)`` written as its words alone."""
    return _LINK_MARK.sub(r"\1", text)


def unmarked(text: str) -> str:
    """``text`` without link marks and strike marks."""
    return unlinked(text).replace(STRIKE, "")


def _target(address: str) -> str:
    """An address as it is written inside a link mark, which ends at a space or a bracket."""
    return address.strip().replace(" ", "%20").replace("(", "%28").replace(")", "%29")


def reads_as_a_mark(text: str) -> bool:
    """Whether ``text`` holds the characters this module writes its own marks with. A line of
    a page that prints them cannot be told from a line with a struck run or a link."""
    return STRIKE in text or bool(_LINK_MARK.search(text))


def _marked(glyphs: list[tuple[str, bool, int | None]], targets: Sequence[str] = ()) -> tuple[str, list[tuple[int, str]]]:
    """Join glyphs into text. A struck run is written ``~~like this~~`` and the words under
    link number ``n`` ``[like this](targets[n])``, with a struck run inside a link marked
    inside it. A space belongs to a run when the glyphs on both sides of it do.

    Also returns each run of linked words with the number of its link. The marks are never
    read back out of the text: a page may print brackets of its own."""
    struck: list[bool | None] = [None if ch.isspace() else flag for ch, flag, _ in glyphs]
    linked: list[int | None] = [link for _, _, link in glyphs]
    known = [n for n, flag in enumerate(struck) if flag is not None]
    for a, b in zip(known, known[1:]):
        for n in range(a + 1, b):
            struck[n] = bool(struck[a] and struck[b])
            linked[n] = linked[a] if linked[a] == linked[b] else None
    for n, flag in enumerate(struck):
        if flag is None:  # white space before the first glyph or after the last
            struck[n], linked[n] = False, None
    out: list[str] = []
    runs: list[tuple[int, str]] = []
    under: list[str] = []
    inside = False
    link: int | None = None

    def close() -> None:
        out.append(f"]({targets[link]})")
        runs.append((link, _squeeze("".join(under))))
        under.clear()

    for (ch, _, _), flag, target in zip(glyphs, struck, linked):
        if target != link:
            if inside:
                out.append(STRIKE)
                inside = False
            if link is not None:
                close()
            if target is not None:
                out.append("[")
            link = target
        if bool(flag) != inside:
            out.append(STRIKE)
            inside = not inside
        out.append(ch)
        if link is not None:
            under.append(ch)
    if inside:
        out.append(STRIKE)
    if link is not None:
        close()
    return _squeeze("".join(out)), runs


def _layouts(data: bytes):
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LAParams

    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    return extract_pages(io.BytesIO(data), laparams=LAParams(all_texts=True))


def _walk(layout):
    """Every text line, picture and drawn shape of a page, whatever it is nested in."""
    from pdfminer.layout import LTCurve, LTFigure, LTImage, LTTextBox, LTTextLine

    pieces, pictures, shapes = [], [], []
    stack = [layout]
    while stack:
        for obj in stack.pop():
            if isinstance(obj, LTTextLine):
                pieces.append(obj)
            elif isinstance(obj, LTImage):
                pictures.append(obj)
            elif isinstance(obj, LTCurve):  # LTLine and LTRect are curves too
                shapes.append(obj)
            elif isinstance(obj, (LTTextBox, LTFigure)):
                stack.append(obj)
    return pieces, pictures, shapes


def _page_lines(number: int, layout, census: collections.Counter, links: Sequence[tuple] = ()) -> list[Line]:
    """The lines of one page. ``links`` holds ``(x0, y0, x1, y1, target, found)`` for each link
    to an address on the page, in the page's own coordinates; the words found under a link
    are added to its ``found`` list."""
    from pdfminer.layout import LTChar

    pieces, pictures, shapes = _walk(layout)
    area = float(layout.width * layout.height) or 1.0
    for picture in pictures:
        if picture.width * picture.height >= 0.5 * area:
            raise PdfError(
                f"page {number} is a picture of a page (a scan). Its text layer, if it has one, was made by "
                "character recognition and is not the publisher's text. Leave a stub that points to the file"
            )
    census["image"] += len(pictures)
    rules = [s for s in shapes if s.height <= _THIN and s.width >= 1.0 and not _unseen(s)]
    used: set[int] = set()

    rows: list[list] = []
    for piece in sorted((p for p in pieces if p.get_text().strip()), key=lambda p: (-(p.y0 + p.y1) / 2, p.x0)):
        if rows:
            first = rows[-1][0]
            overlap = min(first.y1, piece.y1) - max(first.y0, piece.y0)
            if overlap >= 0.5 * min(first.height, piece.height):
                rows[-1].append(piece)
                continue
        rows.append([piece])

    lines: list[Line] = []
    above: float | None = None
    for row in rows:
        row.sort(key=lambda p: p.x0)
        glyphs: list[tuple[str, bool, int | None]] = []
        chars = []
        nameless = 0
        first_word: list = []  # the glyphs before the first space
        for piece in row:
            if glyphs:
                glyphs.append((" ", False, None))
            for obj in piece:
                text = normal(obj.get_text())
                if not isinstance(obj, LTChar) or not text.strip():
                    glyphs.append((" ", False, None))
                    continue
                if _NAMELESS.fullmatch(text):
                    text = NAMELESS
                    nameless += 1
                if len(first_word) == len(chars) and (not glyphs or not glyphs[-1][0].isspace() or not chars):
                    first_word.append(obj)
                struck = under = False
                for n, rule in enumerate(rules):
                    if not rule.x0 - 0.5 <= (obj.x0 + obj.x1) / 2 <= rule.x1 + 0.5 or obj.height <= 0:
                        continue
                    where = ((rule.y0 + rule.y1) / 2 - obj.y0) / obj.height
                    if _THROUGH[0] < where <= _THROUGH[1]:
                        struck = True
                        used.add(n)
                    elif _UNDER[0] <= where <= _UNDER[1]:
                        under = True
                        used.add(n)
                x, y = (obj.x0 + obj.x1) / 2, (obj.y0 + obj.y1) / 2
                over = next((n for n, (x0, y0, x1, y1, *_) in enumerate(links) if x0 <= x <= x1 and y0 <= y <= y1), None)
                glyphs.append((text, struck, over))
                chars.append((obj, text, struck, under))
        if not chars:
            continue
        # Each link is known by its number while the line is put together, so that two links
        # to one address that lie side by side stay two.
        marked, runs = _marked(glyphs, [_target(link[4]) for link in links])
        for n, words in runs:
            links[n][5].append(words)
        sizes = collections.Counter(round(c.size, 1) for c, *_ in chars)
        size = sizes.most_common(1)[0][0]
        base = statistics.median(c.y0 for c, *_ in chars if round(c.size, 1) == size)
        letters = [c for c, text, *_ in chars if text.isalnum()]
        alpha = [c for c, text, *_ in chars if text.isalpha()]
        italic = sum(1 for c in alpha if _ITALIC.search(c.fontname or ""))
        faces: dict[str, str] = {}
        for c, text, *_ in chars:
            if text != NAMELESS:  # there is no character to hold against the page
                faces[face_name(c.fontname)] = faces.get(face_name(c.fontname), "") + text
        line = Line(
            page=number,
            text=marked,
            words=_squeeze("".join(ch for ch, *_ in glyphs)),
            first=round(max(c.x1 for c in first_word) - min(c.x0 for c in first_word), 1),
            indent=round(min(c.x0 for c, *_ in chars), 1),
            right=round(max(c.x1 for c, *_ in chars), 1),
            top=round(layout.height - max(c.y1 for c, *_ in chars), 1),
            size=size,
            gap=None,
            bold=bool(letters) and all(_BOLD.search(c.fontname or "") for c in letters),
            italic=bool(alpha) and italic == len(alpha),
            struck=sum(1 for _, _, struck, _ in chars if struck),
            underlined=sum(1 for _, _, _, under in chars if under),
            coloured=sum(1 for c, *_ in chars if not _black(getattr(getattr(c, "graphicstate", None), "ncolor", None))),
            slanted=italic,
            raised=sum(1 for c, *_ in chars if c.size < 0.85 * size and c.y0 > base + 0.15 * size),
            nameless=nameless,
            faces=faces,
        )
        bottom = min(c.y0 for c, *_ in chars)
        if above is not None:
            line.gap = round(above - max(c.y1 for c, *_ in chars), 1)
        above = bottom
        census["struck"] += line.struck
        census["underlined"] += line.underlined
        census["coloured"] += line.coloured
        census["italic"] += line.slanted
        census["raised"] += line.raised
        lines.append(line)
    census["rule"] += sum(1 for n, rule in enumerate(rules) if n not in used and rule.width >= 12.0)
    return lines


def read_pdf(data: bytes) -> PdfRead:
    """Read a PDF twice and report what it holds. Raises PdfError for a file that cannot be
    the publisher's text: see the top of this module. Raises ReaderError on a machine that
    has another release of one of the two libraries."""
    require_libraries()
    import pypdf
    from pypdf.errors import PyPdfError

    if not data[:1024].lstrip(b"\xef\xbb\xbf \t\r\n\x00").startswith(b"%PDF-"):
        raise PdfError("the file does not begin the way a PDF does")
    if not data.rstrip(b" \t\r\n\x00").endswith(b"%%EOF"):
        raise PdfError("the file does not end the way a PDF ends: the download was cut short, or this is not the whole file")
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise PdfError(
                "the file is encrypted. Its publisher restricts what a reader may do with it, so it is not read: "
                "leave a stub and let a person decide"
            )
        check_pages = [normal(page.extract_text() or "") for page in reader.pages]
        census: collections.Counter = collections.Counter()
        root = reader.trailer["/Root"]
        form = root.get("/AcroForm")
        fields = form.get_object().get("/Fields") if form is not None else None
        census["form"] += len(fields.get_object()) if fields is not None else 0
        # Each link: the page it lies on, its rectangle in the coordinates the first reading
        # uses, the address behind it, and the words the first reading finds under it.
        laid: list[tuple[int, tuple[float, float, float, float] | None, str | None, list[str]]] = []
        for number, page in enumerate(reader.pages, 1):
            annots = page.get("/Annots")
            for annot in annots.get_object() if annots is not None else []:
                annot = annot.get_object()
                subtype = str(annot.get("/Subtype"))
                if subtype == "/Link":
                    census["link"] += 1
                    action = annot.get("/A")
                    action = action.get_object() if action is not None else {}
                    address = action.get("/URI") if str(action.get("/S")) == "/URI" else None
                    rect = None
                    if annot.get("/Rect") is not None and not page.rotation % 360:
                        # The first reading counts from the corner of the page; the file counts from
                        # wherever the page's box begins. A turned page is left alone.
                        left, bottom = float(page.mediabox.left), float(page.mediabox.bottom)
                        xa, ya, xb, yb = (float(v) for v in annot["/Rect"])
                        rect = (min(xa, xb) - left, min(ya, yb) - bottom, max(xa, xb) - left, max(ya, yb) - bottom)
                    laid.append((number, rect, None if address is None else str(address), []))
                elif subtype not in ("/Widget", "/Popup"):
                    census["note"] += 1
    except PyPdfError as exc:
        raise PdfError(f"the file cannot be read as a PDF: {exc}") from None

    lines: list[Line] = []
    empty: list[int] = []
    count = 0
    try:
        for count, layout in enumerate(_layouts(data), 1):
            here = [(*rect, address, found) for number, rect, address, found in laid if number == count and rect and address]
            found = _page_lines(count, layout, census, here)
            if not found:
                empty.append(count)
            lines += found
    except PdfError as exc:
        # A file can be unreadable twice over. What was found before the page that stops the
        # reading is said too, or a stub would name the lesser reason alone.
        nameless = sum(line.nameless for line in lines)
        if nameless:
            raise PdfError(
                f"{exc}. On the pages before it the file draws {nameless:,} glyph(s) and gives no character for them, "
                "so the text of those pages cannot be taken from the file either"
            ) from None
        raise
    except Exception as exc:  # noqa: BLE001 - pdfminer raises many kinds of error on a damaged file
        raise PdfError(f"the file cannot be read as a PDF: {type(exc).__name__}: {exc}") from None
    if count != len(check_pages):
        raise PdfError(f"one library counts {count} pages in the file and the other {len(check_pages)}")

    # Which faces hold symbols is known only once the whole file is read.
    seen: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for line in lines:
        for face, glyphs in line.faces.items():
            seen[face].update(glyphs)
    odd = symbol_faces(seen)
    for line in lines:
        line.symbol = sum(len(glyphs) for face, glyphs in line.faces.items() if face in odd)
        census["symbol"] += line.symbol

    disagreements: list[str] = []
    split: list[str] = []
    for number, second in enumerate(check_pages, 1):
        first = " ".join(line.plain for line in lines if line.page == number)
        a, b = _dense(first), _dense(second)
        if a == b:
            split += [f"page {number}: one library reads {x!r}, the other {y!r}" for x, y in split_differently(first, second)]
            continue
        if sorted(first.split()) == sorted(second.split()):
            disagreements.append(f"page {number}: the two readings hold the same words in a different order (columns, or a table)")
            continue
        at = next((n for n, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        disagreements.append(
            f"page {number}: the two readings differ after {a[max(0, at - 40):at]!r}: one reads {a[at:at + 40]!r}, the other {b[at:at + 40]!r}"
        )
    return PdfRead(
        pages=count,
        lines=lines,
        check_pages=check_pages,
        census={kind: census[kind] for kind in CENSUS if census[kind]},
        disagreements=disagreements,
        empty_pages=empty,
        links=[Link(page=number, target=address, words=" ".join(found)) for number, _, address, found in laid],
        symbols={face: dict(seen[face].most_common()) for face in sorted(odd)},
        nameless=sum(line.nameless for line in lines),
        split_words=split,
    )


def without_furniture(read: PdfRead, furniture: Sequence[str]) -> tuple[list[Line], list[str], list[str]]:
    """Take running heads, running feet and page numbers out of both readings.

    ``furniture`` holds patterns, each of which must match a whole line. A line is furniture
    only at the top or the bottom of its page, with no other text between it and the edge. A
    pattern that matches nothing is refused, and so is one that also matches a line in the
    body of a page: tighten it. The second reading must carry the same words at an edge of
    the same page.

    A line next to furniture that matches a pattern is furniture too, so a loose pattern can
    take text with it. The report gives the lines each pattern took, up to three different
    ones: read it.

    Returns the lines that are left, the second reading's pages without the furniture, and
    one line of report for each pattern.
    """
    patterns = [re.compile(p) for p in furniture]
    hits = collections.Counter()
    taken: dict[int, list[str]] = collections.defaultdict(list)
    kept: list[Line] = []
    check_pages = list(read.check_pages)

    def which(line: Line) -> int | None:
        return next((n for n, p in enumerate(patterns) if p.fullmatch(line.plain)), None)

    for number in range(1, read.pages + 1):
        page = [line for line in read.lines if line.page == number]
        head: list[Line] = []
        foot: list[Line] = []
        while page and which(page[0]) is not None:
            head.append(page.pop(0))
        while page and which(page[-1]) is not None:
            foot.insert(0, page.pop())
        for line in page:
            n = which(line)
            if n is not None:
                raise PdfError(
                    f"page {number}: the line {line.plain[:60]!r} matches the furniture pattern {furniture[n]!r} but has "
                    "text between it and both edges of the page. Tighten the pattern"
                )
        text = check_pages[number - 1].strip()
        for line, top in [(l, True) for l in head] + [(l, False) for l in reversed(foot)]:
            hits[which(line)] += 1
            if line.plain not in taken[which(line)]:
                taken[which(line)].append(line.plain)
            words = r"\s*".join(re.escape(ch) for ch in _dense(line.plain))
            at_start = re.match(r"\s*" + words, text)
            at_end = re.search(words + r"\s*\Z", text)
            first, second = (at_start, at_end) if top else (at_end, at_start)
            found = first or second
            if not found:
                raise PdfError(
                    f"page {number}: the first reading has the furniture line {line.plain[:60]!r} at an edge of the page "
                    "and the second reading does not"
                )
            text = (text[: found.start()] + text[found.end():]).strip()
        check_pages[number - 1] = text
        if page and page[0].gap is not None:
            page[0].gap = None  # the line above it is gone
        kept += page
    report = []
    for n, pattern in enumerate(furniture):
        if not hits[n]:
            raise PdfError(f"the furniture pattern {pattern!r} matches no line at the top or bottom of a page")
        shown = ", ".join(repr(text[:60]) for text in taken[n][:3]) + (", ..." if len(taken[n]) > 3 else "")
        report.append(f"{hits[n]} line(s) matching {pattern!r}: {shown}")
    return kept, check_pages, report


def room_left(previous: Line, line: Line, right: float) -> bool:
    """Whether the first word of ``line`` would have fitted at the end of ``previous``, in a
    block of text whose lines may run as far as ``right`` (points from the left edge of the
    page). Running text is broken only where the next word does not fit, so room left over
    means the break was made on purpose: a paragraph ends there, or a line was broken by
    hand. The right edge of the widest line of the block is a safe value for ``right``. Do
    not use this across blocks that are set to different widths."""
    return previous.right + 0.25 * line.size + line.first + 0.5 <= right


def paragraphs(lines: Iterable[Line], starts: Callable[[Line | None, Line], bool]) -> list[list[Line]]:
    """Group lines into paragraphs. ``starts(previous, line)`` says whether ``line`` begins a
    new one; ``previous`` is None for the first line."""
    out: list[list[Line]] = []
    previous: Line | None = None
    for line in lines:
        if previous is None or starts(previous, line):
            out.append([])
        out[-1].append(line)
        previous = line
    return out


_BROKEN_WORD = re.compile(r"[^\W\d_]-$")


def ends_in_hyphen(line: Line) -> bool:
    """Whether the line ends in a letter and a hyphen: a word broken at the end of the line,
    or a hyphenated word that happens to stand there. The file does not say which."""
    return bool(_BROKEN_WORD.search(line.plain))

# Two links to one address with nothing but white space between them: one link cut by a line end.
_SAME_LINK = re.compile(r"\]\(([^)\s]*)\)(\s*)\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\(\1\)")


def join(lines: Sequence[Line]) -> str:
    """The text of one paragraph. Lines are joined with a space. A line that ends in a letter
    and a hyphen is joined to a line that starts with a small letter without one: the hyphen
    stays, since the file does not say whether it belongs to the word. A struck run, or a
    link, that goes on over the end of a line is written as one."""
    text = ""
    for line in lines:
        piece = line.text
        if not text:
            text = piece
        elif _BROKEN_WORD.search(unmarked(text)) and unmarked(piece)[:1].islower():
            text += piece
        else:
            text += " " + piece
    while True:
        joined = _SAME_LINK.sub(r"\2\3](\1)", text)
        if joined == text:
            break
        text = joined
    return _squeeze(re.sub(re.escape(STRIKE) + r"(\s*)" + re.escape(STRIKE), r"\1", text))
