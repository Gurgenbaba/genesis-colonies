"""GC-V2-PERF-006: the 3D library comes from our own server, texts of the classic pages stay in the browser."""

import gzip
import hashlib
import json
import re
from pathlib import Path

import pytest

from app import app
from game import static_assets
from game.i18n import SUPPORTED_LOCALES, get_locale_dict
from game.static_assets import FOREVER, texts_url

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def words_of(body: bytes) -> dict:
    inner = re.fullmatch(r"window\.GC_LOCALE = JSON\.parse\((.*)\);", body.decode("utf-8"), re.S).group(1)
    return json.loads(json.loads(inner))


def test_library_is_the_official_file():
    """sha256 of build/three.min.js in the npm package three 0.147.0 (package sha512 checked on download)."""
    data = (ROOT / "static/vendor/three-0.147.0.min.js").read_bytes()
    assert hashlib.sha256(data).hexdigest() == "f34446bf875b5fb0dcd93819ffe1d9e182d46634ee855f5d904c6c4ac7cdbc95"
    assert "MIT License" in (ROOT / "static/vendor/three-0.147.0.LICENSE.txt").read_text(encoding="utf-8")
    for page in (ROOT / "templates").rglob("*.html"):
        assert "cdn.jsdelivr" not in page.read_text(encoding="utf-8"), page


@pytest.mark.parametrize("locale", sorted(SUPPORTED_LOCALES))
def test_texts_are_complete_and_kept(client, locale):
    with app.test_request_context("/"):
        url = texts_url(locale)
    answer = client.get(url, headers={"Accept-Encoding": "gzip"})
    assert answer.status_code == 200 and answer.headers["Cache-Control"] == FOREVER
    assert answer.mimetype == "text/javascript" and "Set-Cookie" not in answer.headers
    assert words_of(gzip.decompress(answer.data)) == get_locale_dict(locale)
    assert client.get(url, headers={"If-None-Match": answer.headers["ETag"]}).status_code == 304


def test_texts_without_gzip_or_with_an_old_address(client):
    answer = client.get("/texts/de.js?v=000000000000")
    assert "Content-Encoding" not in answer.headers and "immutable" not in answer.headers["Cache-Control"]
    assert words_of(answer.data) == get_locale_dict("de")
    assert client.get("/texts/xx.js").status_code == 404


def test_a_changed_text_is_a_new_address(monkeypatch):
    with app.test_request_context("/"):
        first = texts_url("de")
        changed = {**get_locale_dict("de"), "academy": "anders </script> \u2028"}
        monkeypatch.setattr(static_assets, "get_locale_dict", lambda _locale: changed)
        second = texts_url("de")
        body = gzip.decompress(static_assets._texts("de")[1])
    static_assets._TEXTS.clear()
    assert first != second and words_of(body)["academy"] == changed["academy"]


def test_classic_page_loads_the_texts_by_address(client):
    page = client.get("/login").get_data(as_text=True)
    base = (ROOT / "templates/base.html").read_text(encoding="utf-8")
    assert "texts_url(GC_LOCALE)" in base and "T_DATA" not in base
    assert "Genesis-Akademie" not in page or len(page) < 300_000
