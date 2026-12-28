"""GC-V2-PERF-004: scripts, styles and meshes stay in the browser until their content changes."""

import re
from pathlib import Path

import pytest

from app import app
from game import static_assets
from game.static_assets import FOREVER, asset, fingerprint

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"


@pytest.fixture()
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_address_carries_the_content_and_may_be_kept(client):
    with app.test_request_context("/"):
        urls = [asset(name) for name in ("v2/world.js", "v2/world.css", "main.js", "v2/meshes/ships.bin")]
        assert asset("v2/no_such_file.js") == "/static/v2/no_such_file.js"
        assert fingerprint("../app.py") == ""
    for url in urls:
        assert re.search(r"\?v=[0-9a-f]{12}$", url), url
        answer = client.get(url)
        assert answer.status_code == 200 and answer.headers["Cache-Control"] == FOREVER
        again = client.get(url, headers={"If-None-Match": answer.headers["ETag"]})
        assert again.status_code == 304 and again.headers["Cache-Control"] == FOREVER


@pytest.mark.parametrize("query", ["", "?v=", "?v=0.5.9.175", "?v=000000000000"])
def test_other_addresses_are_never_pinned(client, query):
    """A server that still has the old file must not have it kept under the new address."""
    assert "immutable" not in (client.get("/static/v2/world.js" + query).headers.get("Cache-Control") or "")


def test_new_content_is_a_new_address(tmp_path, monkeypatch):
    monkeypatch.setattr(static_assets, "_KNOWN", {})
    monkeypatch.setattr(app, "static_folder", str(tmp_path))
    with app.test_request_context("/"):
        (tmp_path / "a.js").write_text("one", encoding="utf-8")
        first = fingerprint("a.js")
        (tmp_path / "a.js").write_text("three", encoding="utf-8")
        assert first and fingerprint("a.js") != first


def test_a_file_needs_no_session(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 1
        sess.permanent = True
    answer = client.get("/static/v2/world.js")
    assert "Set-Cookie" not in answer.headers
    assert "cookie" not in (answer.headers.get("Vary") or "").lower()


def test_templates_use_the_fingerprint():
    wrong = [f"{path.name}: {hit}" for path in TEMPLATES.rglob("*.html")
             for hit in re.findall(r"url_for\(['\"]static['\"][^)]*\.(?:js|css|bin)['\"][^)]*\)", path.read_text(encoding="utf-8"))]
    assert not wrong
