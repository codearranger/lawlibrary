"""The puller rails: bounding, markup accounting, extraction, the verbatim check, writing."""

import json
from pathlib import Path

import pytest
from conftest import FakeResponse
from helpers import build_tree, corpus, read_yaml

from lib import pull
from lib.pull import (
    BOLD,
    ITALIC,
    FetchError,
    LayoutError,
    Source,
    annotated_paragraphs,
    between,
    build_document,
    expect_edges,
    fetch_source,
    html_to_paragraphs,
    marked_spans,
    markup_census,
    plain_text,
    require_handled,
    robots_allowed,
    same_page,
    split_by_headings,
    strip_tags,
    user_agent,
    verbatim_check,
    verbatim_notice,
    write_corpus,
)
from lib.library import read_document

PAGE = (Path(__file__).parent / "fixtures" / "statute.html").read_text(encoding="utf-8")
START, END = '<div id="content">', "<footer>"
FRAGMENT = between(PAGE, START, END)

PARAGRAPHS = [
    "Example Code",
    "Chapter 1 General Provisions",
    "Section 1. Short title",
    "This code may be cited as the Example Code.",
    "Section 2. Definitions",
    "In this code:",
    '1. "Court" means a court of record.',
    '2. "Person" includes a corporation.',
    "History: Amended 1999.",
    "Chapter 2 Fees",
    "Section 3. Filing fees",
    "The clerk collects the fees in the table.1",
    "Filing | Fee",
    "Complaint | $240",
    "Answer & counterclaim | $50",
    "A fee of ~~$20~~ $25 applies to copies.",
    "Copies are certified on request.",
]


# ----------------------------------------------------------------------------- bounding


def test_between_returns_the_bounded_fragment():
    assert FRAGMENT.startswith(START)
    assert "Site footer" not in FRAGMENT and "Home" not in FRAGMENT


def test_between_refuses_a_missing_marker():
    with pytest.raises(LayoutError, match="start marker not found"):
        between(PAGE, '<div id="main">', END)
    # The case that once leaked a site footer into a document: the end marker is gone.
    with pytest.raises(LayoutError, match="end marker not found"):
        between(PAGE.replace(END, "<div>"), START, END)


def test_between_looks_for_the_end_after_the_start():
    assert between("END a START b END c", "START", "END") == "START b "


# ----------------------------------------------------------------------------- markup


def test_markup_census_counts_meaningful_tags():
    assert markup_census(FRAGMENT) == {"a": 1, "i": 1, "sup": 1, "table": 1, "s": 1}
    assert markup_census('<a name="x">anchor without href</a> <A HREF="/y">link</A>') == {"a": 1}
    assert markup_census("<p>plain <b>bold</b> <span>x</span></p>") == {}


def test_require_handled_refuses_markup_the_puller_has_not_accounted_for():
    with pytest.raises(LayoutError, match=r"<i> x1.*<s> x1.*<sup> x1.*<table> x1"):
        require_handled(FRAGMENT, {"a": "Links are dropped; the text is kept."})


def test_require_handled_returns_only_what_occurs():
    handled = {t: f"{t} handled" for t in ("a", "i", "s", "sup", "table", "ins", "img")}
    assert require_handled(FRAGMENT, handled) == {t: f"{t} handled" for t in ("a", "i", "s", "sup", "table")}
    assert require_handled("<p>plain</p>", {}) == {}


# ----------------------------------------------------------------------------- extraction


def test_html_to_paragraphs_on_the_fixture():
    assert html_to_paragraphs(FRAGMENT) == PARAGRAPHS


def test_links_are_kept_only_when_the_puller_asks():
    kept = html_to_paragraphs(FRAGMENT, link=lambda href, text: "https://law.example" + href)
    assert kept[7] == '2. "Person" includes a [corporation](https://law.example/codes/3#corp).'
    dropped = html_to_paragraphs(FRAGMENT, link=lambda href, text: None)
    assert dropped == PARAGRAPHS


def test_link_function_sees_href_and_text():
    seen = []
    html_to_paragraphs('<p>See <a href="/r/7">Rule  7</a>.</p>', link=lambda href, text: seen.append((href, text)))
    assert seen == [("/r/7", "Rule 7")]


def test_struck_text_is_marked_or_left_plain():
    assert html_to_paragraphs("<p>fee of <del>$20</del> $25</p>") == ["fee of ~~$20~~ $25"]
    assert html_to_paragraphs("<p>fee of <strike>$20</strike> $25</p>", strike=False) == ["fee of $20 $25"]


def test_a_span_across_paragraphs_is_marked_in_each():
    assert html_to_paragraphs("<del><p>One.</p><p>Two.</p></del>") == ["~~One.~~", "~~Two.~~"]


def test_lists_keep_their_numbering():
    html = '<ol><li>first</li><li>second</li></ol><ol class="lower-alpha"><li>x</li><li>y</li></ol><ul><li>dot</li></ul>'
    assert html_to_paragraphs(html) == ["1. first", "2. second", "a. x", "b. y", "- dot"]


def test_a_table_row_is_one_paragraph():
    html = "<table><tr><td><p>Filing</p><p>of complaint</p></td><td>Fee<br>due</td></tr><tr><td>A</td><td>B</td></tr></table>"
    assert html_to_paragraphs(html) == ["Filing of complaint | Fee due", "A | B"]


def test_br_is_a_paragraph_break_outside_tables():
    assert html_to_paragraphs("<p>(a) One.<br>(b) Two.</p>") == ["(a) One.", "(b) Two."]


def test_white_space_entities_and_invisible_characters():
    html = "<p>Art.&nbsp;1 &amp; 2\n\n  cont\u00adinued\u200b here\ufeff.</p><script>var x = '<p>no</p>';</script><style>p{}</style>"
    assert html_to_paragraphs(html) == ["Art. 1 & 2 continued here."]
    assert plain_text(html) == "Art. 1 & 2 continued here."
    assert strip_tags("<b>Art.&nbsp;1</b>  \n x") == "Art. 1 x"


def test_marks_show_where_the_source_used_a_tag():
    paras = html_to_paragraphs("<p><b>Sec. 1.</b> Text <i>as amended</i>.</p>", mark={"i": ITALIC, "b": BOLD})
    (text, italic), = marked_spans(paras, ITALIC)
    assert italic == ["as amended"]
    (clean, bold), = marked_spans([text], BOLD)
    assert (clean, bold) == ("Sec. 1. Text as amended.", ["Sec. 1."])


def test_annotated_paragraphs_report_italic_and_bold():
    paras = annotated_paragraphs(FRAGMENT)
    assert [p.text for p in paras] == PARAGRAPHS
    assert [p.text for p in paras if p.italic] == ["History: Amended 1999."]
    para, = annotated_paragraphs("<p><strong>220.10</strong> <b>Title.</b> Body <em>note</em></p>")
    assert (para.text, para.bold, para.italic) == ("220.10 Title. Body note", ["220.10", "Title."], ["note"])


def test_split_by_headings():
    parts = split_by_headings(FRAGMENT, ("h2", "h3"))
    assert [(tag, head) for tag, head, _ in parts] == [
        ("", ""),
        ("h2", "Chapter 1 General Provisions"),
        ("h3", "Section 1. Short title"),
        ("h3", "Section 2. Definitions"),
        ("h2", "Chapter 2 Fees"),
        ("h3", "Section 3. Filing fees"),
    ]
    assert "Example Code" in parts[0][2]
    assert html_to_paragraphs(parts[2][2]) == ["This code may be cited as the Example Code."]


# ----------------------------------------------------------------------------- verbatim check

SOURCE_TEXT = plain_text(FRAGMENT)
BODY = [p for p in PARAGRAPHS if not p.startswith(("Example Code", "Chapter", "Section"))]


def test_verbatim_check_passes_for_faithful_text():
    stats = verbatim_check(SOURCE_TEXT, BODY, min_coverage=0.6)
    assert stats["document_words"] < stats["source_words"]  # headings were left out
    # The longest run of source words not in the document is the three headings at the top:
    # "Example Code", "Chapter 1 General Provisions", "Section 1. Short title".
    assert stats["longest_gap"] == 10
    with pytest.raises(LayoutError, match="10 consecutive source words are missing.*example code chapter 1"):
        verbatim_check(SOURCE_TEXT, BODY, min_coverage=0.6, max_gap=9)


def test_verbatim_check_ignores_what_the_extractor_adds():
    # List markers and link targets are ours; the words inside them are not source words.
    paras = ['1. "Court" means a court of record.', '2. "Person" includes a [corporation](https://law.example/codes/3#corp).']
    source = '"Court" means a court of record. "Person" includes a corporation.'
    assert verbatim_check(source, paras)["coverage"] == 1.0


def test_an_altered_sentence_fails():
    altered = [p.replace("court of record", "court of law") for p in BODY]
    with pytest.raises(LayoutError, match="'law'.*invented, altered or reordered"):
        verbatim_check(SOURCE_TEXT, altered, min_coverage=0.6)


def test_an_invented_sentence_fails():
    with pytest.raises(LayoutError, match="not in the source"):
        verbatim_check(SOURCE_TEXT, BODY + ["This section is repealed."], min_coverage=0.6)


def test_reordered_text_fails():
    swapped = [BODY[1], BODY[0], *BODY[2:]]
    with pytest.raises(LayoutError, match="invented, altered or reordered"):
        verbatim_check(SOURCE_TEXT, swapped, min_coverage=0.6)


def test_a_dropped_passage_fails():
    source = " ".join(f"word{n}" for n in range(200))
    kept = [" ".join(f"word{n}" for n in range(200) if not 60 <= n < 110)]
    with pytest.raises(LayoutError, match="50 consecutive source words are missing.*word60"):
        verbatim_check(source, kept)
    assert verbatim_check(source, kept, max_gap=50, min_coverage=0.7)["longest_gap"] == 50


def test_low_coverage_fails_even_without_one_long_gap():
    source = " ".join(f"word{n}" for n in range(300))
    thin = [" ".join(f"word{n}" for n in range(300) if n % 3 == 0)]
    with pytest.raises(LayoutError, match="33.3% of the source words"):
        verbatim_check(source, thin)


def test_empty_sides_fail():
    with pytest.raises(LayoutError, match="source fragment has no text"):
        verbatim_check("", ["text"])
    with pytest.raises(LayoutError, match="document has no text"):
        verbatim_check("text", [])


def test_expect_edges():
    lines = ["## Preamble", "We the People ordain.", "### Article 1", "Done in Convention."]
    expect_edges(lines, first="We the People", last="Convention.")
    with pytest.raises(LayoutError, match="does not begin with"):
        expect_edges(lines, first="Whereas")
    with pytest.raises(LayoutError, match="does not end with"):
        expect_edges(lines, last="Site footer.")


# ----------------------------------------------------------------------------- fetching

URL = "https://law.example.gov/code"
ROBOTS = "https://law.example.gov/robots.txt"


def test_fetch_source_records_validators(web):
    web[URL] = FakeResponse(PAGE, URL, ETag='"abc"', Last_Modified="Thu, 11 Jan 2024 00:04:18 GMT")
    source = fetch_source(URL)
    assert source.text == PAGE
    assert (source.etag, source.last_modified, source.final_url) == ('"abc"', "2024-01-11T00:04:18Z", None)
    assert web.fetched == [ROBOTS, URL]  # the site's rules are read before its pages
    assert {r.get_header("User-agent") for r in web.requests} == {"lawlibrary-puller/0.2"}


def test_user_agent_is_generic_unless_set(monkeypatch):
    monkeypatch.delenv("LAWLIBRARY_USER_AGENT", raising=False)
    assert user_agent() == pull.DEFAULT_USER_AGENT
    assert "@" not in user_agent() and "github" not in user_agent().lower()
    monkeypatch.setenv("LAWLIBRARY_USER_AGENT", "example-agent/1.0")
    assert user_agent() == "example-agent/1.0"


def test_a_page_robots_txt_disallows_is_not_fetched(web):
    web[ROBOTS] = "User-agent: *\nDisallow: /private/\n"
    web[URL] = PAGE
    web["https://law.example.gov/private/draft"] = "Draft."
    assert fetch_source(URL).text == PAGE
    with pytest.raises(LayoutError, match="robots.txt on law.example.gov does not allow this client"):
        fetch_source("https://law.example.gov/private/draft")
    assert web.fetched == [ROBOTS, URL]  # robots.txt is read once; the disallowed page never
    assert robots_allowed(URL) and not robots_allowed("https://law.example.gov/private/draft")


def test_rules_addressed_to_this_client_are_followed(web):
    web[ROBOTS] = "User-agent: lawlibrary-puller\nDisallow: /\n\nUser-agent: *\nDisallow:\n"
    web[URL] = PAGE
    with pytest.raises(LayoutError, match="does not allow this client"):
        fetch_source(URL)


def test_a_site_without_robots_txt_disallows_nothing(web):
    web[URL] = PAGE  # robots.txt answers 404
    assert fetch_source(URL).text == PAGE
    assert web.fetched == [ROBOTS, URL] and web.slept == []  # the 404 is final: no retry, no backoff


@pytest.mark.parametrize("answer", [503, OSError("connection refused")])
def test_a_site_whose_rules_cannot_be_read_is_left_alone(web, answer):
    web[ROBOTS] = answer
    web[URL] = PAGE
    with pytest.raises(FetchError, match="could not read https://law.example.gov/robots.txt, so nothing is fetched"):
        fetch_source(URL)
    assert URL not in web.fetched


def test_crawl_delay_and_delay_space_out_requests_to_one_site(web):
    web[ROBOTS] = "User-agent: *\nCrawl-delay: 10\n"
    web[URL] = PAGE
    web[URL + "/2"] = PAGE
    web["https://other.example.gov/a"] = PAGE
    fetch_source(URL)
    assert web.slept == [10]  # after robots.txt, before the first page
    web.now += 4  # the puller spends four seconds parsing
    fetch_source(URL + "/2")
    assert web.slept == [10, 6]
    fetch_source("https://other.example.gov/a")  # another site, with no robots.txt: no pause
    fetch_source("https://other.example.gov/a", delay=0.5)
    assert web.slept == [10, 6, 0.5]
    web.now += 60
    fetch_source(URL, delay=0.5)  # long enough ago already
    assert web.slept == [10, 6, 0.5]


def test_a_redirect_to_another_page_is_refused(web):
    # Some sites answer a client they do not like with a redirect to an error page that returns 200.
    url = "https://www.courts.example.gov/court_rules/"
    web[url] = FakeResponse("<h1>Error</h1>", "https://www.courts.example.gov/error.html")
    with pytest.raises(LayoutError, match="redirects to https://www.courts.example.gov/error.html"):
        fetch_source(url)
    assert web.fetched.count(url) == 1  # a refusal is not retried
    moved = fetch_source(url, allow_redirect=True)
    assert moved.final_url == "https://www.courts.example.gov/error.html"


def test_same_page_ignores_scheme_www_and_final_slash():
    assert same_page("http://example.gov/a", "https://www.example.gov/a/")
    assert same_page("https://example.gov/a?x=1", "https://example.gov/a?x=1")
    assert not same_page("https://example.gov/a", "https://example.gov/error.html")
    assert not same_page("https://example.gov/a?x=1", "https://example.gov/a")
    assert not same_page("https://example.gov/a", "https://example.org/a")


def test_network_and_server_errors_are_retried_with_backoff(web):
    web[URL] = OSError("connection reset")
    with pytest.raises(FetchError, match="could not fetch https://law.example.gov/code: connection reset") as caught:
        fetch_source(URL)
    assert web.fetched.count(URL) == 3 and web.slept == [1, 2]
    assert caught.value.status is None and isinstance(caught.value, RuntimeError)
    web[URL] = 503
    with pytest.raises(FetchError) as caught:
        fetch_source(URL, retries=2)
    assert caught.value.status == 503 and web.fetched.count(URL) == 5


def test_a_missing_page_is_final(web, capsys):
    with pytest.raises(FetchError, match="HTTP Error 404") as caught:
        fetch_source(URL)
    assert caught.value.status == 404
    assert web.fetched == [ROBOTS, URL] and web.slept == []
    assert capsys.readouterr().err == f"  fetch failed {URL}: HTTP Error 404: Not Found\n"  # and no noise about robots.txt


def test_fetch_source_uses_the_development_cache(web, tmp_path, monkeypatch):
    web[URL] = PAGE
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    assert fetch_source(URL).text == PAGE
    assert web.fetched == [ROBOTS, URL]
    del web[URL]
    monkeypatch.setattr(pull, "_ROBOTS", {})
    assert fetch_source(URL).text == PAGE  # served from the cache: no request at all
    assert web.fetched == [ROBOTS, URL]
    cached, = (tmp_path / "cache").iterdir()
    assert json.loads(cached.read_text())["url"] == URL


# ----------------------------------------------------------------------------- writing

LINES = [
    "## Chapter 1 General Provisions",
    "### Section 1. Short title",
    "This code may be cited as the Example Code.",
    "### Section 2. Definitions",
    "In this code:",
    '1. "Court" means a court of record.',
    '2. "Person" includes a corporation.',
    "#### Notes (not operative text)",
    "History: Amended 1999.",
    "## Chapter 2 Fees",
    "### Section 3. Filing fees",
    "The clerk collects the fees in the table.1",
    "Filing | Fee",
    "Complaint | $240",
    "Answer & counterclaim | $50",
    "A fee of ~~$20~~ $25 applies to copies.",
    "Copies are certified on request.",
]


def _draft(lib, corpus_id="xx/corpora/code", lines=LINES, sources=None, **kwargs):
    return build_document(
        lib / corpus_id,
        "code",
        title="Example Code",
        citation="Ex. Code",
        doc_type="code",
        text_status="consolidated",
        language="en",
        sources=sources or [Source("https://law.example.gov/code", PAGE, etag='"abc"', last_modified="2024-01-11T00:04:18Z")],
        fragments=[FRAGMENT],
        lines=lines,
        header=["Source: https://law.example.gov/code"],
        notice=verbatim_notice("the Example Legislature"),
        min_coverage=0.6,
        library_dir=lib,
        **kwargs,
    )


def test_build_document_fingerprints_and_counts(tmp_path):
    lib = build_tree(tmp_path)
    draft = _draft(lib, source_updated="2024-01-10", currency_note="Current through 2024.")
    fm = draft.frontmatter
    assert fm["id"] == "xx/corpora/code/code"
    assert (fm["jurisdiction"], fm["corpus"], fm.get("court")) == ("xx", "xx/corpora/code", None)
    assert (fm["divisions"], fm["units"], fm["verbatim"]) == (2, 3, True)
    assert (fm["source_updated"], fm["currency_note"]) == ("2024-01-10", "Current through 2024.")
    assert (fm["source_etag"], fm["source_last_modified"]) == ('"abc"', "2024-01-11T00:04:18Z")
    assert len(fm["source_sha256"]) == 64
    assert "source_urls" not in fm and "source_pages" not in fm
    assert draft.body.startswith("# Example Code\n\n- Citation: Ex. Code\n- Source: https://law.example.gov/code\n- Retrieved: ")
    assert not draft.path.exists()  # nothing is written until write_corpus


def test_build_document_for_a_court_and_for_many_sources(tmp_path):
    lib = build_tree(tmp_path)
    court_corpus = "xx/north/alpha-county/courts/trial-court/corpora/orders"
    two = [Source("https://law.example.gov/a", ""), Source("https://law.example.gov/b", "")]
    fm = _draft(lib, court_corpus, sources=two).frontmatter
    assert fm["jurisdiction"] == "xx/north/alpha-county"
    assert fm["court"] == "xx/north/alpha-county/courts/trial-court"
    assert fm["source_urls"] == ["https://law.example.gov/a", "https://law.example.gov/b"]
    assert "source_etag" not in fm
    many = [Source(f"https://law.example.gov/{n}", "") for n in range(6)]
    fm = _draft(lib, sources=many).frontmatter
    assert fm["source_pages"] == 6 and "source_urls" not in fm
    assert fm["source_url"] == "https://law.example.gov/0"


def test_build_document_can_leave_out_volatile_validators(tmp_path):
    fm = _draft(build_tree(tmp_path), record_validators=False).frontmatter
    assert "source_etag" not in fm and "source_last_modified" not in fm


def test_build_document_runs_the_verbatim_check(tmp_path):
    lib = build_tree(tmp_path)
    altered = [line.replace("court of record", "court of law") for line in LINES]
    with pytest.raises(LayoutError, match="invented, altered or reordered"):
        _draft(lib, lines=altered)
    with pytest.raises(LayoutError, match="would read as a heading"):
        _draft(lib, lines=[*LINES, "#1 is the first item"])


def test_write_corpus_writes_everything_or_nothing(tmp_path):
    lib = build_tree(tmp_path)
    cdir = corpus(tmp_path, "xx/corpora/code", type="code", title="Example Code")
    (cdir / "old.md").write_text("---\nid: x\n---\n\n# Old\n", encoding="utf-8")
    with pytest.raises(LayoutError, match="no documents to write"):
        write_corpus(cdir, [], status="complete")
    assert (cdir / "old.md").exists()

    write_corpus(cdir, [_draft(lib)], status="complete", text_status="consolidated", source_updated=None,
                 unit_heading=r"^Section \d+\. .+$", markup={"s": "Kept as ~~struck~~."})
    assert not (cdir / "old.md").exists()  # a document the puller no longer produces is removed
    fm, body = read_document(cdir / "code.md")
    assert fm["units"] == 3 and "### Section 3. Filing fees" in body
    meta = read_yaml(cdir / "corpus.yaml")
    assert meta["documents"] == ["code.md"] and meta["status"] == "complete"
    assert meta["retrieved"] == fm["retrieved"]
    # corpus.yaml keeps its usual key order, with documents last.
    keys = list(meta)
    assert keys.index("license") < keys.index("text_status") < keys.index("status") < keys.index("unit_heading")
    assert keys[-1] == "documents"


def test_run_turns_a_refusal_into_exit_1(capsys):
    def main():
        raise LayoutError("end marker not found: '<footer>'")

    assert pull.run(main) == 1
    assert "REFUSING TO WRITE: end marker not found" in capsys.readouterr().err
    assert pull.run(lambda: 0) == 0
