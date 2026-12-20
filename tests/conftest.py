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

    def __init__(self, body: str, url: str, **headers):
        self.body, self.url = body.encode("utf-8"), url
        self.headers = email.message.Message()
        self.headers["Content-Type"] = "text/html; charset=utf-8"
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


class FakeWeb(dict):
    """Pages by URL. A value is the page text, a FakeResponse, an HTTP status, or an exception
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
