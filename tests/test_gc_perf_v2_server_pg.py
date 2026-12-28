"""GC-PERF-V2-SERVER-001 on a real PostgreSQL: the request store changes the work, never the answer.

Every read of the V2 page is asked three ways at one frozen moment (store off, on, on again) and has to
come back equal, also once the reads go out as a bundle. Then orders are placed with the store on and the next read has to show them.
Runs in .github/workflows/pg-navigation-performance.yml.
"""

from __future__ import annotations

import importlib
import json
import re
import time
import uuid

import pytest

from tests.pg_fixtures import requires_postgres

READS = (
    "/api/planets",
    "/api/game-state?include_panel=1&panel_page=buildings",
    "/api/game-state?include_panel=1&panel_page=buildings&slim=1",
    "/api/fleet/state",
    "/api/shipyard",
    "/api/defense/state",
    "/api/troops/state",
    "/api/v2/research",
    "/api/world-boss",
    "/api/v2/page/messages",
    "/api/v2/page/inventory",
    "/api/v2/page/ranking",
    "/api/v2/page/empire",
)
# Not part of the state: new in every answer.
NOISE = ("request_id", "server_ms", "csrf_token", "duration_ms", "elapsed_ms")


def _clean(value):
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if k not in NOISE}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def _differences(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for k in sorted(set(a) | set(b), key=str) for d in _differences(a.get(k), b.get(k), f"{path}.{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in _differences(x, y, f"{path}[{i}]")]
    return [] if a == b else [(path, str(a)[:80], str(b)[:80])]


@pytest.fixture
def client(pg_parity_db, monkeypatch):
    monkeypatch.setenv("GC_EMBEDDED_CRON", "0")
    monkeypatch.setenv("GC_V2_WORLD", "on")
    from game.bootstrap import bootstrap_application
    from game.db import db
    from game.models import create_user

    bootstrap_application(skip_migration_check=True)
    import app as app_module

    importlib.reload(app_module)
    app_module.app.config["TESTING"] = True
    ok, reason, user = create_user("v2pgpilot", "V2Pg!Pass99xx")
    assert ok and user, reason
    client = app_module.app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = int(user["id"])
    assert client.get("/v2").status_code == 200
    conn = db()
    conn.execute("UPDATE planets SET metal = 40000, crystal = 40000 WHERE player_id = ?;", (int(user["id"]),))
    conn.commit()
    conn.close()
    return client


def _get(client, path):
    response = client.get(path)
    assert response.status_code == 200, (path, response.status_code, response.get_data(as_text=True)[:300])
    return _clean(json.loads(response.get_data(as_text=True)))


@requires_postgres
def test_answers_are_equal_with_and_without_the_store(client, monkeypatch):
    for path in READS:  # first visits may store unlocks
        _get(client, path)
    now = time.time() + 2
    monkeypatch.setattr(time, "time", lambda: now)
    wrong = {}
    for path in READS:
        monkeypatch.setenv("GC_PG_REQUEST_READS", "off")
        _get(client, path)
        plain = _get(client, path)
        monkeypatch.setenv("GC_PG_REQUEST_READS", "on")
        for _ in range(5):  # from the third call on the process reads ahead
            found = _differences(plain, _get(client, path))
            if found:
                wrong[path] = found[:5]
    assert wrong == {}


def _page(client, path):
    response = client.get(path)
    assert response.status_code == 200, (path, response.status_code)
    text = re.sub(r"[A-Za-z0-9_\-]{40,}(\.[A-Za-z0-9_\-]+)*", "TOKEN", response.get_data(as_text=True))
    text = re.sub(r'"(request_id|server_ms|duration_ms|elapsed_ms)":\s*("[^"]*"|[\d.]+)', "", text)
    return [line.strip() for line in text.splitlines() if line.strip()]


@requires_postgres
def test_classic_pages_are_equal_with_and_without_the_store(client, monkeypatch):
    from game.pg_request_reads import PAGES

    pages = [f"{page}?classic=1" for page in sorted(PAGES)]  # without it the V2 page answers
    pages = [page for page in pages if client.get(page).status_code == 200]  # some send a new player elsewhere
    assert len(pages) >= 30, pages
    now = time.time() + 2
    monkeypatch.setattr(time, "time", lambda: now)
    wrong = {}
    for path in pages:
        monkeypatch.setenv("GC_PG_REQUEST_READS", "off")
        _page(client, path)
        plain = _page(client, path)
        if plain != _page(client, path):  # differs by itself (random tip, news time)
            wrong[path] = "not stable"
            continue
        monkeypatch.setenv("GC_PG_REQUEST_READS", "on")
        for _ in range(4):
            found = [pair for pair in zip(plain, _page(client, path)) if pair[0] != pair[1]]
            if found:
                wrong[path] = [(a[:120], b[:120]) for a, b in found[:3]]
    assert wrong == {}


@requires_postgres
def test_classic_research_needs_far_fewer_round_trips(client, monkeypatch):
    from game import db_pg, pg_request_reads
    import psycopg

    sent, bundled = [], []
    execute, ahead = psycopg.Cursor.execute, db_pg.PgConnection.read_ahead
    monkeypatch.setattr(psycopg.Cursor, "execute", lambda self, *a, **k: (sent.append(1), execute(self, *a, **k))[1])
    monkeypatch.setattr(db_pg.PgConnection, "read_ahead", lambda self, keys, store: (bundled.append(len(keys)), ahead(self, keys, store))[1])
    trips = {}
    for mode in ("off", "on"):
        monkeypatch.setenv("GC_PG_REQUEST_READS", mode)
        for _ in range(4):
            sent.clear()
            bundled.clear()
            assert client.get("/research?classic=1").status_code == 200
        trips[mode] = len(sent) - sum(bundled) + len(bundled)
    assert trips["on"] < trips["off"] * 0.4, trips


@requires_postgres
def test_known_reads_travel_together_and_a_broken_one_does_no_harm(client, monkeypatch):
    from game import db_pg, pg_request_reads

    path = "/api/game-state?include_panel=1&panel_page=buildings&slim=1"
    monkeypatch.setattr(pg_request_reads, "_HABITS", type(pg_request_reads._HABITS)())
    sent, bundles = [], []
    ahead = db_pg.PgConnection.read_ahead

    def count_bundle(self, keys, store):
        done = ahead(self, keys, store)
        bundles.append((len(keys), done))
        return done

    import psycopg

    execute = psycopg.Cursor.execute
    monkeypatch.setattr(db_pg.PgConnection, "read_ahead", count_bundle)
    monkeypatch.setattr(psycopg.Cursor, "execute", lambda self, *a, **k: (sent.append(1), execute(self, *a, **k))[1])
    _get(client, path)
    sent.clear()
    _get(client, path)
    alone = len(sent)
    assert not bundles
    sent.clear()
    _get(client, path)
    assert bundles and all(done for _n, done in bundles)
    trips = len(sent) - sum(n for n, _done in bundles)
    print(f"round trips {alone} -> {trips}, bundles {bundles}")
    assert trips < alone * 0.6

    # a read that can not work any more (as after a migration): the answer still comes, learning starts again
    name = next(iter(pg_request_reads._HABITS))
    for wave in pg_request_reads._HABITS[name]:
        wave[("SELECT nothing FROM no_such_table;", (), ())] = 9
    bundles.clear()
    _get(client, path)
    assert bundles[0][1] is False
    assert not any("no_such_table" in key[0] for wave in pg_request_reads._HABITS.get(name, []) for key in wave)
    _get(client, path)


@requires_postgres
def test_orders_show_at_once_and_idle_poll_is_short(client):
    page = client.get("/v2").get_data(as_text=True)
    token = page.split('name="csrf-token" content="')[1].split('"')[0] if 'name="csrf-token"' in page else ""
    order = client.post(
        "/api/buildings/upgrade",
        json={"building_type": "solar_plant", "request_id": uuid.uuid4().hex},
        headers={"X-CSRF-Token": token, "X-CSRFToken": token},
    )
    assert order.status_code == 200 and order.get_json()["ok"], order.get_data(as_text=True)[:300]
    state = _get(client, "/api/game-state?include_panel=1&panel_page=buildings&slim=1")
    jobs = (state.get("build_queue") or {}).get("mini_queue_jobs") or []
    assert [job["owner_key"] for job in jobs] == ["solar_plant"]
    since = state["poll_version"]
    idle = client.get(f"/api/game-state?slim=1&since={since}")
    assert idle.status_code == 200
    assert len(idle.get_data()) < 1000, idle.get_data(as_text=True)[:400]
