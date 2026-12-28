"""GC-PERF-V2-SERVER-001: request reads, late savepoints, slim state, gzip. No PostgreSQL needed."""
from __future__ import annotations

import gzip
from types import SimpleNamespace

import pytest
from flask import Flask, Response, g, jsonify

from game import pg_request_reads as reads
from game.db_pg import PgConnection


class RawCursor:
    def __init__(self, raw):
        self.raw, self.rowcount, self.description, self.rows = raw, 1, None, []

    def execute(self, sql, params=None, prepare=None):
        raw = self.raw
        raw.sent.append(sql if params is None else (sql, tuple(params)))
        if raw.fail and raw.fail in sql:
            raw.info.transaction_status = 3
            raise RuntimeError("boom")
        if sql.startswith("ROLLBACK TO"):
            raw.info.transaction_status = 2
        elif raw.info.transaction_status == 0 and not raw.autocommit:
            raw.info.transaction_status = 2
        self.rows = [{"n": len(raw.sent)}]
        return self

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None

    def fetchall(self):
        out, self.rows = self.rows, []
        return out

    def close(self):
        pass


class RawConn:
    def __init__(self):
        self.sent, self.fail, self.autocommit = [], "", False
        self.info = SimpleNamespace(transaction_status=0)

    def cursor(self, row_factory=None):
        return RawCursor(self)

    def commit(self):
        self.info.transaction_status = 0

    rollback = commit


@pytest.fixture
def pg(monkeypatch):
    monkeypatch.delenv("GC_PG_REQUEST_READS", raising=False)
    app = Flask(__name__)
    with app.test_request_context("/api/x"):
        raw = RawConn()
        conn = PgConnection(raw)
        g.gc_pg_request_connection = conn
        reads.enable_for_request(conn)
        yield conn, raw


PLANET = "SELECT metal FROM planets WHERE id = ?;"
SETTINGS = "SELECT key, value FROM game_settings;"


def test_same_read_is_sent_once_and_types_matter(pg):
    conn, raw = pg
    first = conn.execute(PLANET, (1,)).fetchone()["n"]
    assert conn.execute(PLANET, (1,)).fetchone()["n"] == first
    conn.execute(PLANET, (2,))
    conn.execute(PLANET, (1.0,))
    assert len(raw.sent) == 3


@pytest.mark.parametrize(
    "between",
    [
        "UPDATE planets SET metal = 1 WHERE id = 1",
        "SELECT id FROM planets WHERE id = 1 FOR UPDATE",
        "SELECT pg_advisory_xact_lock(1)",
        "DELETE FROM build_queue WHERE id = 1",
        "WITH x AS (UPDATE planets SET metal = 1 RETURNING id) SELECT * FROM x",
    ],
)
def test_lock_or_write_reads_again(pg, between):
    conn, raw = pg
    conn.execute(PLANET, (1,))
    conn.execute(between)
    conn.execute(PLANET, (1,))
    assert len(raw.sent) == 3


def test_foreign_write_and_lock_keep_what_they_can_not_change(pg):
    conn, raw = pg
    conn.execute(PLANET, (1,))
    conn.execute(SETTINGS)
    conn.execute("INSERT INTO runtime_state (key) VALUES ('a')")
    conn.execute(PLANET, (1,))  # another table was written
    conn.execute("SELECT id FROM planets WHERE id = 1 FOR UPDATE")
    conn.execute(SETTINGS)  # no lock protects the settings
    assert len(raw.sent) == 4


@pytest.mark.parametrize("end", ["commit", "rollback"])
def test_end_of_transaction_reads_again(pg, end):
    conn, raw = pg
    conn.execute(PLANET, (1,))
    getattr(conn, end)()
    conn.execute(PLANET, (1,))
    assert len(raw.sent) == 2


def test_savepoint_around_known_reads_is_never_sent(pg):
    conn, raw = pg
    conn.execute(PLANET, (1,))
    conn.execute("SAVEPOINT a")
    conn.execute(PLANET, (1,))
    conn.execute("RELEASE SAVEPOINT a")
    conn.execute(SETTINGS)
    assert len(raw.sent) == 2


def test_savepoint_goes_out_before_the_write_and_can_be_rewound(pg):
    conn, raw = pg
    conn.execute(PLANET, (1,))
    conn.execute("SAVEPOINT a")
    conn.execute("SAVEPOINT b")
    raw.fail = "UPDATE"
    with pytest.raises(RuntimeError):
        conn.execute("UPDATE planets SET metal = 1")
    raw.fail = ""
    conn.execute("ROLLBACK TO SAVEPOINT b")
    conn.execute("RELEASE SAVEPOINT b")
    conn.execute("UPDATE planets SET metal = 2")
    assert raw.sent[1:] == [
        "SAVEPOINT a; SAVEPOINT b",
        "UPDATE planets SET metal = 1",
        "ROLLBACK TO SAVEPOINT b",
        "RELEASE SAVEPOINT b",
        "UPDATE planets SET metal = 2",
    ]


def test_reused_savepoint_is_set_anew_after_a_write(pg):
    conn, raw = pg
    conn.execute(PLANET, (1,))
    for name, player in (("a", 1), ("b", 2)):
        conn.execute(f"SAVEPOINT {name}")
        conn.execute("SELECT name FROM players WHERE id = ?", (player,))
        conn.execute(f"RELEASE SAVEPOINT {name}")
    assert [s for s in raw.sent if isinstance(s, str)] == ["SAVEPOINT a"]  # b marks the same state
    conn.execute("SAVEPOINT c")
    conn.execute("UPDATE planets SET metal = 1")
    conn.execute("RELEASE SAVEPOINT c")
    conn.execute("SAVEPOINT d")
    raw.fail = "crystal"
    with pytest.raises(RuntimeError):
        conn.execute("UPDATE planets SET crystal = 1")
    raw.fail = ""
    conn.execute("ROLLBACK TO SAVEPOINT d")
    # rewinding d must not take the finished write of c with it
    tail = raw.sent[raw.sent.index("UPDATE planets SET metal = 1") + 1:]
    assert "SAVEPOINT d" in tail[0] and tail[-1] == "ROLLBACK TO SAVEPOINT d"


def test_prime_answers_single_reads_also_for_missing_rows(pg, monkeypatch):
    conn, raw = pg
    sql = "SELECT * FROM planet_buildings WHERE planet_id = ?;"
    monkeypatch.setattr(RawCursor, "fetchall", lambda self: [{"gc_prime_id": 1, "planet_id": 1, "metal_mine": 4}])
    reads.prime(conn, sql, [1, 2])
    assert len(raw.sent) == 1 and "IN (%s,%s)" in raw.sent[0][0]
    assert dict(conn.execute(sql, (1,)).fetchone()) == {"planet_id": 1, "metal_mine": 4}
    assert conn.execute(sql, (2,)).fetchone() is None
    assert len(raw.sent) == 1


def test_single_reads_leave_no_transaction(pg):
    conn, raw = pg
    with conn.single_reads():
        conn.execute(PLANET, (1,))
    assert raw.info.transaction_status == 0 and raw.autocommit is False
    conn.execute("UPDATE planets SET metal = 1")
    with conn.single_reads():  # inside a transaction nothing changes
        assert raw.autocommit is False


def test_switch_off_and_scope(monkeypatch):
    app = Flask(__name__)
    for path, kwargs, wanted in (
        ("/api/x", {}, True),
        ("/v2", {}, True),
        ("/overview", {}, True),
        ("/research", {}, True),
        ("/research", {"method": "POST"}, False),
        ("/research_start/mining", {}, False),
        ("/upgrade/metal_mine", {}, False),
        ("/shop/return", {}, False),
        ("/login", {}, False),
        ("/admin", {}, False),
        ("/api/x", {"method": "POST"}, False),
        ("/api/admin/x", {}, False),
        ("/api/ws", {"headers": {"Upgrade": "websocket"}}, False),
    ):
        with app.test_request_context(path, **kwargs):
            assert reads.wanted_for_request() is wanted
    monkeypatch.setenv("GC_PG_REQUEST_READS", "off")
    with app.test_request_context("/api/x"):
        conn = PgConnection(RawConn())
        g.gc_pg_request_connection = conn
        reads.enable_for_request(conn)
        assert not conn._gc_saves_round_trips


def test_every_listed_page_exists_and_can_be_read():
    import app as app_module

    rules = {rule.rule: rule.methods for rule in app_module.app.url_map.iter_rules()}
    assert not [page for page in reads.PAGES if "GET" not in rules.get(page, ())]


def test_gzip_only_where_it_is_safe(monkeypatch):
    from flask import request

    from game.http_gzip import compress_response

    monkeypatch.delenv("GC_HTTP_GZIP", raising=False)
    app = Flask(__name__)
    big = {"a": "x" * 5000}
    app.add_url_rule("/api/big", "big", lambda: jsonify(big), methods=["GET", "POST"])
    app.add_url_rule("/api/small", "small", lambda: jsonify(a=1))
    app.add_url_rule("/page", "page", lambda: Response("<p>" + "x" * 5000, mimetype="text/html"))
    app.after_request(lambda r: compress_response(request, r))
    client, gz = app.test_client(), {"Accept-Encoding": "gzip"}
    packed = client.get("/api/big", headers=gz)
    assert packed.headers["Content-Encoding"] == "gzip" and "Accept-Encoding" in packed.headers["Vary"]
    assert app.json.loads(gzip.decompress(packed.data)) == big
    assert int(packed.headers["Content-Length"]) == len(packed.data)
    assert client.get("/api/big").get_json() == big
    assert client.post("/api/big", headers=gz).headers["Content-Encoding"] == "gzip"  # planet switch
    for path in ("/api/small", "/page"):
        assert "Content-Encoding" not in client.get(path, headers=gz).headers


def test_gzip_of_static_files_keeps_revalidation(monkeypatch, tmp_path):
    from flask import request

    from game.http_gzip import compress_response

    monkeypatch.delenv("GC_HTTP_GZIP", raising=False)
    (tmp_path / "a.js").write_text("let a = 1;\n" * 500)
    app = Flask(__name__, static_folder=str(tmp_path), static_url_path="/static")
    app.after_request(lambda r: compress_response(request, r))
    client, gz = app.test_client(), {"Accept-Encoding": "gzip"}
    for _ in range(2):
        r = client.get("/static/a.js", headers=gz)
        assert gzip.decompress(r.data) == (tmp_path / "a.js").read_bytes()
    assert client.get("/static/a.js", headers={**gz, "If-None-Match": r.headers["ETag"]}).status_code == 304
    assert client.get("/static/a.js").data == (tmp_path / "a.js").read_bytes()
    part = client.get("/static/a.js", headers={**gz, "Range": "bytes=0-9"})
    assert part.status_code == 206 and "Content-Encoding" not in part.headers


def test_players_with_other_languages_do_not_unload_each_other(monkeypatch):
    from game import i18n

    i18n.clear_locale_cache()
    first = {loc: i18n.get_locale_dict(loc) for loc in ("de", "fr", "ru")}
    monkeypatch.setattr(i18n.json, "load", lambda _fh: pytest.fail("a language file was read again"))
    for loc in ("fr", "de", "ru", "de", "fr"):
        assert i18n.get_locale_dict(loc) is first[loc]


def test_changed_language_file_is_read_again(monkeypatch):
    from game import i18n

    i18n.clear_locale_cache()
    before = i18n.get_locale_dict("fr")
    real = i18n._locale_mtime
    monkeypatch.setattr(i18n, "_locale_mtime", lambda loc: real(loc) + 5)
    after = i18n.get_locale_dict("fr")
    assert after is not before and after == before
    i18n.clear_locale_cache()


def _call(app, monkeypatch, bundles, ids=(1, 2, 3, 4, 5, 6), lock=False, path="/api/x?since=1", player=7):
    """One request that reads the same planets as ever; returns what was sent one by one."""
    from flask import session

    def read_ahead(self, keys, store):
        bundles.append([key[1][0] for key in keys])
        for key in keys:
            store[key] = (reads.time.perf_counter(), None, 1, [{"n": 0}])
        return True

    monkeypatch.setattr(PgConnection, "read_ahead", read_ahead)
    with app.test_request_context(path):
        session["user_id"] = player
        raw = RawConn()
        conn = PgConnection(raw)
        g.gc_pg_request_connection = conn
        reads.enable_for_request(conn)
        for i in ids:
            conn.execute(PLANET, (i,))
        if lock:
            conn.execute("SELECT pg_advisory_xact_lock(1)")
            for i in ids:
                conn.execute(PLANET, (i,))
        reads.keep_habit()
        return raw.sent


@pytest.fixture
def habits(monkeypatch):
    monkeypatch.delenv("GC_PG_REQUEST_READS", raising=False)
    monkeypatch.delenv("GC_PG_READ_AHEAD", raising=False)
    monkeypatch.setattr(reads, "_HABITS", type(reads._HABITS)())
    app = Flask(__name__)
    app.secret_key = "test"
    return app


def test_third_call_reads_ahead_also_behind_a_lock(habits, monkeypatch):
    bundles = []
    assert len(_call(habits, monkeypatch, bundles, lock=True)) == 13
    assert len(_call(habits, monkeypatch, bundles, lock=True, path="/api/x?since=2")) == 13
    assert bundles == []
    sent = _call(habits, monkeypatch, bundles, lock=True)
    assert bundles == [[3, 4, 5, 6], [1, 2, 3, 4, 5, 6]]  # the second bundle leaves after the lock, never before
    assert len(sent) == 3


def test_only_what_two_calls_in_a_row_needed_is_read_ahead(habits, monkeypatch):
    bundles = []
    _call(habits, monkeypatch, bundles, ids=(1, 2, 3, 4, 5, 6, 100))
    _call(habits, monkeypatch, bundles, ids=(1, 2, 3, 4, 5, 6, 200))
    _call(habits, monkeypatch, bundles, ids=(1, 2, 3, 4, 5, 6, 300))
    assert bundles == [[3, 4, 5, 6]]
    _call(habits, monkeypatch, bundles, player=8)  # another player knows nothing of it
    assert len(bundles) == 1


def test_idle_poll_stays_one_read_and_keeps_the_habit(habits, monkeypatch):
    bundles = []
    for _ in range(2):
        _call(habits, monkeypatch, bundles)
    for _ in range(3):
        assert len(_call(habits, monkeypatch, bundles, ids=(1,))) == 1
    assert bundles == []
    _call(habits, monkeypatch, bundles)
    assert bundles == [[3, 4, 5, 6]]


def test_read_ahead_switch_and_limit(habits, monkeypatch):
    bundles = []
    for player in range(1, reads.MAX_HABITS + 9):
        _call(habits, monkeypatch, bundles, player=player)
    assert len(reads._HABITS) == reads.MAX_HABITS
    monkeypatch.setenv("GC_PG_READ_AHEAD", "off")
    for _ in range(4):
        _call(habits, monkeypatch, bundles)
    assert bundles == []
