"""Helpers shared by pullers: polite fetching, HTML-to-text, document writing."""

from __future__ import annotations

import html
import re
import sys
import time
import urllib.request
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import yaml

from .library import CORPUS_FILE, load_yaml

USER_AGENT = "lawlibrary/0.1 (+https://github.com/codearranger/lawlibrary)"


def fetch(url: str, *, encoding: str | None = None, retries: int = 3, timeout: int = 60) -> str:
    """GET a URL and return decoded text. Retries with backoff on network errors."""
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                enc = encoding or resp.headers.get_content_charset() or "utf-8"
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                return raw.decode("cp1252", errors="replace")
        except Exception as exc:  # noqa: BLE001 - report and retry any fetch failure
            last = exc
            print(f"  fetch failed ({attempt + 1}/{retries}) {url}: {exc}", file=sys.stderr)
            time.sleep(2 ** attempt)
    raise RuntimeError(f"could not fetch {url}: {last}")


_BLOCK_TAGS = {
    "p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
    "table", "ul", "ol", "section", "article", "hr", "blockquote",
}


class _TextExtractor(HTMLParser):
    """Convert an HTML fragment into paragraphs of plain text.

    Block-level tags become paragraph breaks; ``<li>`` items inside an
    ``<ol>`` are numbered (or lettered for ``list-style lower-alpha``) so
    enumerated treaty paragraphs keep their numbers.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.lists: list[list] = []  # stack of [kind, counter]
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
            return
        if tag in _BLOCK_TAGS:
            self.parts.append("\n\n")
        if tag == "ol":
            cls = dict(attrs).get("class") or ""
            self.lists.append(["alpha" if "latin" in cls or "alpha" in cls else "num", 0])
        elif tag == "ul":
            self.lists.append(["bullet", 0])
        elif tag == "li" and self.lists:
            lst = self.lists[-1]
            lst[1] += 1
            if lst[0] == "num":
                self.parts.append(f"{lst[1]}. ")
            elif lst[0] == "alpha":
                self.parts.append(f"{chr(ord('a') + lst[1] - 1)}. ")
            else:
                self.parts.append("- ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
            return
        if tag in ("ol", "ul") and self.lists:
            self.lists.pop()
        if tag in _BLOCK_TAGS:
            self.parts.append("\n\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_paragraphs(fragment: str) -> list[str]:
    """Return non-empty, whitespace-normalized paragraphs from an HTML fragment."""
    parser = _TextExtractor()
    parser.feed(fragment)
    text = "".join(parser.parts).replace("\xa0", " ")
    paras = []
    for chunk in re.split(r"\n\s*\n", text):
        chunk = re.sub(r"\s+", " ", chunk).strip()
        if chunk:
            paras.append(chunk)
    return paras


def strip_tags(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).replace("\xa0", " ").strip()


def today() -> str:
    return date.today().isoformat()


def write_document(path: Path, frontmatter: dict, body: str) -> None:
    """Write a Markdown document with YAML frontmatter."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fm = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True, width=1000).strip()
    path.write_text(f"---\n{fm}\n---\n\n{body.rstrip()}\n", encoding="utf-8")
    print(f"  wrote {path} ({path.stat().st_size:,} bytes)")


def verbatim_notice(source_name: str) -> str:
    return (
        f"> Verbatim text from {source_name}. Headings are added for navigation;\n"
        "> the text under each heading is reproduced as published. NOT LEGAL ADVICE:\n"
        "> verify against the official source before relying on it."
    )


def update_corpus(corpus_dir: Path, **fields) -> None:
    """Update fields in corpus.yaml in place, keeping key order."""
    cfile = corpus_dir / CORPUS_FILE
    data = load_yaml(cfile)
    data.update(fields)
    cfile.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8"
    )
    print(f"  updated {cfile}")


def split_by_headings(fragment: str, tags: tuple[str, ...] = ("h2", "h3")) -> list[tuple[str, str, str]]:
    """Split an HTML fragment at the given heading tags.

    Returns ``(tag, heading_text, following_html)`` tuples in document order. Content before
    the first heading is returned with tag ``""``.
    """
    pattern = re.compile(
        r"<(" + "|".join(tags) + r")\b[^>]*>(.*?)</\1\s*>", re.IGNORECASE | re.DOTALL
    )
    out: list[tuple[str, str, str]] = []
    pos = 0
    cur_tag, cur_head = "", ""
    for m in pattern.finditer(fragment):
        out.append((cur_tag, cur_head, fragment[pos : m.start()]))
        cur_tag, cur_head = m.group(1).lower(), strip_tags(m.group(2))
        pos = m.end()
    out.append((cur_tag, cur_head, fragment[pos:]))
    return [o for o in out if o[0] or o[2].strip()]
