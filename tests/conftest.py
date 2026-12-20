import email.message
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

from lib import pull  # noqa: E402


class FakeResponse:
    """What urlopen returns: a body, the URL the request ended at, and headers."""

    def __init__(self, body: str | bytes, url: str, **headers):
        self.body, self.url = body if isinstance(body, bytes) else body.encode("utf-8"), url
        self.headers = email.message.Message()
        self.headers["Content-Type"] = "application/pdf" if isinstance(body, bytes) else "text/html; charset=utf-8"
        for key, value in headers.items():
            self.headers[key.replace("_", "-")] = value

    def read(self):
        return self.body

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


_FACES = {
    "F1": "Helvetica", "F2": "Helvetica-Bold", "F3": "Helvetica-Oblique", "F4": "ABCDEF+WPTypographicSymbols", "F5": "Courier",
    "F6": "(drawn)",
}


def make_pdf(*pages: list[tuple], form: bool = False) -> bytes:
    """A small PDF, one list of marks per page. Positions are in points from the bottom left
    corner of a 612 by 792 page, as a PDF counts them.

      ("text", x, y, "words")            Helvetica 11; add size=, face= ("F2" bold, "F3" italic,
                                         "F4" a face of symbols, "F5" Courier, "F6" a face the
                                         file draws itself and gives no characters for: its
                                         one glyph is "\x01") and colour=(r, g, b)
      ("rule", x0, y, x1)                a filled rectangle 0.6 points thick from x0 to x1; add
                                         colour=(r, g, b) for one that is not black
      ("image", x, y, width, height)     a one-pixel picture drawn that large
      ("link", x0, y0, x1, y1, "https://www.example.gov/")
      ("note", x0, y0, x1, y1, "words")  a text note attached to the page
      ("ops", "BT ... ET")               drawing commands, written into the page as they are
    """
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    def stream(data: bytes, extra: str = "") -> bytes:
        return f"<< /Length {len(data)}{extra} >>\nstream\n".encode() + data + b"\nendstream"

    catalog, tree = add(b""), add(b"")
    def face_object(face: str) -> bytes:
        if face == "(drawn)":  # a box where a letter would be, and nothing that says which letter
            glyph = add(stream(b"600 0 0 0 500 700 d1 0 0 500 700 re f"))
            return (
                "<< /Type /Font /Subtype /Type3 /FontBBox [0 0 600 700] /FontMatrix [0.001 0 0 0.001 0 0] "
                f"/CharProcs << /g1 {glyph} 0 R >> /Encoding << /Type /Encoding /Differences [1 /g1] >> "
                "/FirstChar 1 /LastChar 1 /Widths [600] /Resources << >> >>"
            ).encode()
        body = f"/Type /Font /Subtype /Type1 /BaseFont /{face} /Encoding /WinAnsiEncoding"
        if "+" in face:  # a face the file brings along: it says what the face is called and how wide its glyphs are
            body += (
                f" /FirstChar 32 /LastChar 126 /Widths [{' '.join(['600'] * 95)}] /FontDescriptor << /Type /FontDescriptor "
                f"/FontName /{face} /Flags 32 /FontBBox [0 -200 1000 900] /ItalicAngle 0 /Ascent 900 /Descent -200 "
                "/CapHeight 700 /StemV 80 >>"
            )
        return f"<< {body} >>".encode()

    fonts = {name: add(face_object(face)) for name, face in _FACES.items()}
    picture = add(stream(b"\x80", " /Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceGray /BitsPerComponent 8"))
    kids = []
    for marks in pages:
        ops, annots = [], []
        for kind, *rest in marks:
            if kind == "text":
                x, y, words, *more = rest
                opts = more[0] if more else {}
                r, g, b = opts.get("colour", (0, 0, 0))
                words = words.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                ops.append(f"BT {r} {g} {b} rg /{opts.get('face', 'F1')} {opts.get('size', 11)} Tf 1 0 0 1 {x} {y} Tm ({words}) Tj ET")
            elif kind == "rule":
                x0, y, x1, *more = rest
                r, g, b = (more[0] if more else {}).get("colour", (0, 0, 0))
                ops.append(f"{r} {g} {b} rg {x0} {y} {x1 - x0} 0.6 re f")
            elif kind == "image":
                x, y, w, h = rest
                ops.append(f"q {w} 0 0 {h} {x} {y} cm /Im1 Do Q")
            elif kind == "link":
                *box, target = rest
                annots.append(add(f"<< /Type /Annot /Subtype /Link /Rect [{' '.join(map(str, box))}] /A << /S /URI /URI ({target}) >> >>".encode()))
            elif kind == "note":
                *box, words = rest
                annots.append(add(f"<< /Type /Annot /Subtype /Text /Rect [{' '.join(map(str, box))}] /Contents ({words}) >>".encode()))
            elif kind == "ops":
                ops.append(rest[0])
            else:
                raise ValueError(kind)
        content = add(stream("\n".join(ops).encode("cp1252")))
        font_refs = " ".join(f"/{name} {n} 0 R" for name, n in fonts.items())
        annot_refs = f" /Annots [{' '.join(f'{n} 0 R' for n in annots)}]" if annots else ""
        kids.append(add(
            f"<< /Type /Page /Parent {tree} 0 R /MediaBox [0 0 612 792] /Contents {content} 0 R{annot_refs} "
            f"/Resources << /Font << {font_refs} >> /XObject << /Im1 {picture} 0 R >> >> >>".encode()
        ))
    field = add(b"<< /FT /Tx /T (name) /V (typed in) >>") if form else None
    objects[tree - 1] = f"<< /Type /Pages /Kids [{' '.join(f'{n} 0 R' for n in kids)}] /Count {len(kids)} >>".encode()
    objects[catalog - 1] = f"<< /Type /Catalog /Pages {tree} 0 R{f' /AcroForm << /Fields [{field} 0 R] >>' if form else ''} >>".encode()

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


class FakeWeb(dict):
    """Pages by URL. A value is the page text, a file's bytes, a FakeResponse, an HTTP status, or an exception
    to raise. It may also be a function with no arguments that returns one of those: a page
    that is not the same on each request. A URL that is not there answers 404, like a site
    with no such page."""

    def __init__(self):
        super().__init__()
        self.requests = []  # every Request that reached the network
        self.slept = []  # every pause, in seconds
        self.now = 1000.0

    @property
    def fetched(self):
        return [r.full_url for r in self.requests]

    def urlopen(self, req, timeout=None):
        self.requests.append(req)
        url = req.full_url
        page = self.get(url, 404)
        if callable(page):
            page = page()
        if isinstance(page, int):
            raise urllib.error.HTTPError(url, page, "Not Found" if page == 404 else "Error", email.message.Message(), None)
        if isinstance(page, Exception):
            raise page
        return page if isinstance(page, FakeResponse) else FakeResponse(page, url)

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def web(monkeypatch, tmp_path_factory):
    """Stand in for the network and the clock. No test reaches a real site."""
    fake = FakeWeb()
    monkeypatch.delenv("LAWLIBRARY_HTTP_CACHE", raising=False)
    monkeypatch.delenv("LAWLIBRARY_USER_AGENT", raising=False)
    # The time of the last request to each site is kept on disk, so each test gets its own.
    monkeypatch.setenv("LAWLIBRARY_FETCH_STATE", str(tmp_path_factory.mktemp("fetch-state")))
    monkeypatch.setattr(pull.urllib.request, "urlopen", fake.urlopen)
    monkeypatch.setattr(pull.time, "sleep", fake.sleep)
    monkeypatch.setattr(pull, "_clock", lambda: fake.now)
    monkeypatch.setattr(pull, "_ROBOTS", {})
    return fake
