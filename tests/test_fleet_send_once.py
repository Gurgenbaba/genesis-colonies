"""One launch per number: /api/fleet/send with a request_id never launches twice.

Runs on SQLite. With GC_DEADLOCK_TEST_BACKEND=postgres and GC_TEST_POSTGRES_URL the same tests run on PostgreSQL.
"""

from __future__ import annotations

import importlib
import os
import threading
from types import SimpleNamespace

import pytest

import game.db as gdb
from game.db import db
from game.fleet import get_planet_ships
from game.models import FLEET_SEND_REMEMBER_SEC, create_user, ensure_player_and_homeworld, get_planets_by_player, init_db
from tests.test_fleet import _fund_planet, _planet_coords, _policy_safe_username, _second_colony, _seed_ships

PG = os.environ.get("GC_DEADLOCK_TEST_BACKEND") == "postgres" and bool(os.environ.get("GC_TEST_POSTGRES_URL"))


@pytest.fixture()
def game(tmp_path, monkeypatch):
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    if PG:
        from tests.pg_fixtures import close_pg_pool, wipe_postgres_game_data_direct

        url = os.environ["GC_TEST_POSTGRES_URL"]
        close_pg_pool()
        monkeypatch.setenv("GC_DB_BACKEND", "postgres")
        monkeypatch.setenv("DATABASE_URL", url)
        wipe_postgres_game_data_direct(url)
        init_db()
    else:
        monkeypatch.setenv("GC_DB_PATH", str(tmp_path / "once.db"))
        gdb._DB_PATH = None
        init_db()
        import migrate

        migrate.main()
    import app as app_module

    importlib.reload(app_module)
    app_module.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    def player(ships=6):
        name = _policy_safe_username("once")
        ok, why, user = create_user(name, "test-pass-123")
        assert ok, why
        uid = int(user["id"])
        conn = db()
        ensure_player_and_homeworld(uid, player_name="Admiral", conn=conn)
        home = int(get_planets_by_player(uid, conn=conn)[0]["id"])
        colony = _second_colony(uid, conn=conn)
        for pid in (home, colony):
            _fund_planet(conn.cursor(), pid)
            _seed_ships(pid, uid, {"mule_courier": ships}, conn=conn)
        spots = {home: _planet_coords(home, conn=conn), colony: _planet_coords(colony, conn=conn)}
        conn.commit()
        conn.close()

        def login():
            client = app_module.app.test_client()
            client.post("/login", data={"username": name, "password": "test-pass-123"})
            return client

        client = login()

        def send(number=None, origin=home, count=1, by=client, **extra):
            g, s, p = spots[colony if origin == home else home]
            order = {"origin_planet_id": origin, "target_galaxy": g, "target_system": s, "target_position": p,
                     "mission_type": "transport", "ships": {"mule_courier": count}, "resources": {"metal": 10}, "speed_percent": 100, **extra}
            if number is not None:
                order["request_id"] = number
            return by.post("/api/fleet/send", json=order)

        def flying():
            conn = db()
            try:
                return [int(r["id"]) for r in conn.execute("SELECT id FROM fleet_movements WHERE player_id = ? ORDER BY id;", (uid,)).fetchall()]
            finally:
                conn.close()

        def sql(q, *a):
            conn = db()
            try:
                conn.execute(q, a)
                conn.commit()
            finally:
                conn.close()

        def ships_at(pid=home):
            conn = db()
            try:
                return get_planet_ships(pid, conn=conn).get("mule_courier", 0)
            finally:
                conn.close()

        return SimpleNamespace(uid=uid, home=home, colony=colony, send=send, flying=flying, ships=ships_at, login=login, sql=sql)

    yield SimpleNamespace(player=player, app=app_module)
    if PG:
        close_pg_pool()
    else:
        gdb._DB_PATH = None


def test_same_number_again_returns_the_first_launch(game):
    p = game.player()
    first, again = p.send("n1").get_json(), p.send("n1").get_json()
    assert first["ok"] and again["ok"]
    assert not first.get("replayed") and again["replayed"] is True
    assert again["data"] == first["data"] and again["data"]["fleet"]["id"] == p.flying()[0]
    assert again["state"]["ok"] is True, "the answer still carries the present state"
    assert len(p.flying()) == 1 and p.ships() == 5
    other = p.send("n2").get_json()
    assert other["ok"] and not other.get("replayed") and len(p.flying()) == 2


def test_a_request_that_arrives_much_later_is_still_known(game):
    p = game.player()
    assert p.send("late").get_json()["ok"]
    # Any other action of the player cleans up old numbers; the launch has to survive that.
    game.app.save_idempotent_action(p.uid, "something", {"ok": True})
    p.sql("UPDATE action_idempotency SET created_at = created_at - ? WHERE user_id = ?;", FLEET_SEND_REMEMBER_SEC - 60, p.uid)
    game.app.save_idempotent_action(p.uid, "something-else", {"ok": True})
    assert p.send("late").get_json()["replayed"] is True and len(p.flying()) == 1
    p.sql("UPDATE action_idempotency SET created_at = created_at - 120 WHERE user_id = ?;", p.uid)
    again = p.send("late").get_json()
    assert again["ok"] and not again.get("replayed") and len(p.flying()) == 2, "numbers are not kept forever"
    assert p.send("late").get_json()["replayed"] is True, "the renewed number counts for the new launch"


@pytest.mark.parametrize("two_planets", [False, True])
def test_parallel_requests_launch_one_fleet(game, two_planets):
    p = game.player(ships=30)
    clients = [p.login() for _ in range(6)]
    for turn in range(3):
        before, gate, got = len(p.flying()), threading.Barrier(len(clients)), []

        def run(i, by):
            gate.wait()
            got.append(p.send(f"same-{turn}", origin=p.colony if two_planets and i % 2 else p.home, by=by))

        threads = [threading.Thread(target=run, args=(i, c)) for i, c in enumerate(clients)]
        [t.start() for t in threads]
        [t.join(60) for t in threads]
        assert len(got) == len(clients) and all(r.status_code < 500 for r in got), [r.status_code for r in got]
        assert len(p.flying()) == before + 1
        done = [r.get_json() for r in got if r.get_json()["ok"]]
        assert sum(not d.get("replayed") for d in done) == 1
        assert {d["data"]["fleet"]["id"] for d in done} == {p.flying()[-1]}
        # A request may at worst have been told to try again; doing so launches nothing.
        refused = [r.get_json().get("error") for r in got if not r.get_json()["ok"]]
        assert set(refused) <= {"lock_busy"}, refused
        assert p.send(f"same-{turn}").get_json()["replayed"] is True and len(p.flying()) == before + 1


def test_the_other_planet_was_first(game, monkeypatch):
    """Both looked up the number before either had stored it: the loser rolls back completely."""
    p = game.player()
    assert p.send("race").get_json()["ok"]
    look, blind = game.app.find_action_in_tx, [True]
    monkeypatch.setattr(game.app, "find_action_in_tx", lambda *a: None if blind and blind.pop() else look(*a))
    second = p.send("race", origin=p.colony).get_json()
    assert second["ok"] and second["replayed"] is True
    assert len(p.flying()) == 1 and p.ships(p.colony) == 6, "nothing left the second planet"


def test_refused_because_the_first_launch_took_everything(game, monkeypatch):
    """The parallel launch used the last ships (or slot): the answer is that launch, not a refusal."""
    p = game.player(ships=1)
    assert p.send("last").get_json()["ok"]
    look, blind = game.app.find_action_in_tx, [True]
    monkeypatch.setattr(game.app, "find_action_in_tx", lambda *a: None if blind and blind.pop() else look(*a))
    again = p.send("last").get_json()
    assert again["ok"] and again["replayed"] is True and len(p.flying()) == 1
    assert p.send("other").get_json()["ok"] is False, "another order is still refused"


def test_a_refused_attempt_does_not_burn_the_number(game):
    p = game.player()
    p.sql("UPDATE planets SET fuel_cells = 0 WHERE id = ?;", p.home)
    refused = p.send("fuel").get_json()
    assert refused["ok"] is False and p.flying() == []
    p.sql("UPDATE planets SET fuel_cells = 50000 WHERE id = ?;", p.home)
    sent = p.send("fuel").get_json()
    assert sent["ok"] and not sent.get("replayed") and len(p.flying()) == 1


def test_the_number_of_another_player_means_nothing(game):
    a, b = game.player(), game.player()
    one, two = a.send("shared").get_json(), b.send("shared").get_json()
    assert one["ok"] and two["ok"] and not two.get("replayed")
    assert len(a.flying()) == len(b.flying()) == 1 and one["data"]["fleet"]["id"] != two["data"]["fleet"]["id"]


def test_the_number_of_another_action_means_nothing(game):
    p = game.player()
    game.app.save_idempotent_action(p.uid, "n1", {"ok": True, "container": 1})
    sent = p.send("n1").get_json()
    assert sent["ok"] and sent["data"]["fleet"] and len(p.flying()) == 1


@pytest.mark.parametrize("number", [None, "", "   "])
def test_without_a_number_every_request_launches(game, number):
    p = game.player()
    for n in (1, 2):
        body = p.send(number).get_json()
        assert body["ok"] and "replayed" not in body and len(p.flying()) == n
    conn = db()
    assert conn.execute("SELECT COUNT(*) AS n FROM action_idempotency WHERE user_id = ?;", (p.uid,)).fetchone()["n"] == 0
    conn.close()


def test_very_long_numbers_work_too(game):
    p = game.player()
    assert p.send("x" * 5000).get_json()["ok"] and p.send("x" * 5000).get_json()["replayed"] and len(p.flying()) == 1
    assert not p.send("x" * 4999 + "y").get_json().get("replayed")
