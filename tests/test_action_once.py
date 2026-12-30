"""One order per number, for more than fleets: shipyard, defense, Timekeeper, exchange, scrapyard, alliance donation.

A request may arrive although the phone already gave it up. Sent again with the same ``request_id`` it must not
build, spend or boost a second time. Runs on SQLite, and on PostgreSQL with GC_DEADLOCK_TEST_BACKEND=postgres and
GC_TEST_POSTGRES_URL.
"""

from __future__ import annotations

import threading
import time
import uuid
from types import SimpleNamespace

import pytest

import game.models as models
from game.alliance import create_alliance
from game.db import db
from game.planet_evolution.repository import set_active_planet_id
from game.timekeeper import credit
from tests.test_fleet import _grant_ship_test_prereqs
from tests.test_fleet_send_once import game as game  # noqa: F401 - the fixture

RES = "UPDATE planets SET metal = ?, crystal = ? WHERE player_id = ?;"
# address, order, what counts as "done once more", what makes it refused and possible again
ACTIONS = {
    "shipyard": ("/api/shipyard/build", {"ship_key": "falcon_interceptor", "amount": 1},
                 "SELECT COALESCE(SUM(amount), 0) AS n FROM shipyard_queue WHERE player_id = ?;", (RES, 0, 0), (RES, 400000, 400000)),
    "defense": ("/api/defense/build", {"defense_key": "slug_launcher", "amount": 2},
                "SELECT COALESCE(SUM(amount), 0) / 2 AS n FROM defense_queue WHERE player_id = ?;", (RES, 0, 0), (RES, 400000, 400000)),
    "timekeeper": ("/api/timekeeper/apply", {"domain": "build", "mode": "partial", "seconds": 60}, "timekeeper", "timekeeper", "timekeeper"),
    "timekeeper_research": ("/api/timekeeper/apply", {"domain": "research", "mode": "partial", "seconds": 60}, "timekeeper", "timekeeper", "timekeeper"),
    "exchange": ("/api/exchange", {"from": "metal", "to": "crystal", "amount": 1000},
                 "SELECT COUNT(*) AS n FROM exchange_log WHERE player_id = ?;", (RES, 0, 0), (RES, 400000, 400000)),
    "scrapyard": ("/api/trader/scrapyard", {"ship_key": "mule_courier", "amount": 1},
                  "SELECT 200 - SUM(amount) AS n FROM planet_ships WHERE player_id = ? AND ship_key IN ('mule_courier', 'x');",
                  ("UPDATE planet_ships SET ship_key = 'x' WHERE player_id = ?;",), ("UPDATE planet_ships SET ship_key = 'mule_courier' WHERE player_id = ?;",)),
    "donation": ("/api/alliance/donate", {"resource": "metal", "amount": 100},
                 "SELECT COUNT(*) AS n FROM alliance_donations WHERE player_id = ?;", (RES, 0, 0), (RES, 400000, 400000)),
}
BALANCE = "UPDATE timekeeper_balances SET balance_sec = ? WHERE player_id = ?;"


@pytest.fixture(params=list(ACTIONS))
def act(request, game):  # noqa: F811
    url, order, count, refuse, allow = ACTIONS[request.param]
    if count == "timekeeper":
        count, refuse, allow = "SELECT COUNT(*) AS n FROM timekeeper_transactions WHERE player_id = ? AND delta_sec < 0;", (BALANCE, 0), (BALANCE, 36000)

    def player():
        p = game.player(ships=100)
        conn = db()
        cur = conn.cursor()
        for pid in (p.home, p.colony):
            _grant_ship_test_prereqs(cur, pid, p.uid)
            cur.execute("UPDATE planet_buildings SET orbital_shipyard = 5, defense_factory = 5 WHERE planet_id = ?;", (pid,))
            now = time.time()
            cur.execute("INSERT INTO build_queue (planet_id, building_type, start_time, finish_time) VALUES (?, 'metal_mine', ?, ?);", (pid, now - 10, now + 90000))
        cur.execute("INSERT INTO research_queue (user_id, tech_key, start_at, finish_at) VALUES (?, 'mining_tech', ?, ?);", (p.uid, now - 10, now + 90000))
        cur.execute(RES, (400000, 400000, p.uid))
        credit(p.uid, 36000, "test", conn=conn)
        conn.commit()
        tag = uuid.uuid4().hex[:5].upper()
        create_alliance(tag, f"Once {tag}", p.uid, conn=conn)
        conn.commit()
        set_active_planet_id(p.uid, p.home, conn=conn)
        conn.commit()
        conn.close()
        main = p.login()

        def send(number=None, by=main, **extra):
            return by.post(url, json={**order, **extra, **({} if number is None else {"request_id": number})})

        def done():
            conn = db()
            try:
                return int(conn.execute(count, (p.uid,)).fetchone()["n"])
            finally:
                conn.close()

        return SimpleNamespace(uid=p.uid, colony=p.colony, login=p.login, sql=p.sql, send=send, done=done,
                               refuse=lambda: p.sql(refuse[0], *refuse[1:], p.uid), allow=lambda: p.sql(allow[0], *allow[1:], p.uid))

    return SimpleNamespace(player=player, name=request.param, app=game.app)


def test_same_number_again_does_it_once(act):
    p = act.player()
    first, again = p.send("n1").get_json(), p.send("n1").get_json()
    assert first["ok"], first.get("reason") or first.get("error")
    assert again["ok"] and again["replayed"] is True and "replayed" not in first
    assert p.done() == 1
    assert set(first) <= set(again), "the page gets everything it got the first time"
    for part in ("data", "job"):
        if isinstance(first.get(part), dict):
            assert set(first[part]) - {"balances"} <= set(again[part])
    other = p.send("n2").get_json()
    assert other["ok"] and "replayed" not in other and p.done() == 2


def test_the_answer_comes_even_if_the_order_would_now_be_refused(act):
    p = act.player()
    assert p.send("n1").get_json()["ok"]
    before = p.done()
    p.refuse()
    again = p.send("n1").get_json()
    assert again["ok"] and again["replayed"] is True and p.done() == before
    fresh = p.send("n2").get_json()
    assert fresh["ok"] is False


def test_parallel_requests_do_it_once(act):
    p = act.player()
    clients = [p.login() for _ in range(5)]
    for turn in range(2):
        before, gate, got = p.done(), threading.Barrier(len(clients)), []

        def run(by):
            gate.wait()
            got.append(p.send(f"same-{turn}", by=by))

        threads = [threading.Thread(target=run, args=(c,)) for c in clients]
        [t.start() for t in threads]
        [t.join(60) for t in threads]
        assert len(got) == len(clients) and all(r.status_code == 200 for r in got), [(r.status_code, (r.get_json() or {}).get("reason")) for r in got]
        assert p.done() == before + 1
        assert sum(not r.get_json().get("replayed") for r in got) == 1


def test_whoever_overlooked_the_first_rolls_back(act, monkeypatch):
    """Both looked before either had stored the number: the second one leaves nothing behind."""
    p = act.player()
    assert p.send("race").get_json()["ok"]
    look, blind = models.find_action_in_tx, [True]
    monkeypatch.setattr(models, "find_action_in_tx", lambda *a: None if blind and blind.pop() else look(*a))
    second = p.send("race").get_json()
    assert not blind and second["ok"] and second["replayed"] is True and p.done() == 1


def test_a_refused_attempt_does_not_burn_the_number(act):
    p = act.player()
    p.refuse()
    refused = p.send("n1").get_json()
    assert refused["ok"] is False and "replayed" not in refused
    p.allow()
    sent = p.send("n1").get_json()
    assert sent["ok"] and "replayed" not in sent and p.done() == 1


def test_the_number_of_another_player_or_action_means_nothing(act):
    a, b = act.player(), act.player()
    act.app.save_idempotent_action(a.uid, "shared", {"ok": True, "container": 1})
    for p in (a, b):
        body = p.send("shared").get_json()
        assert body["ok"] and "replayed" not in body and p.done() == 1


@pytest.mark.parametrize("number", [None, "", "  "])
def test_without_a_number_every_request_counts(act, number):
    p = act.player()
    for n in (1, 2):
        body = p.send(number).get_json()
        assert body["ok"] and "replayed" not in body and p.done() == n
    conn = db()
    assert conn.execute("SELECT COUNT(*) AS n FROM action_idempotency WHERE user_id = ?;", (p.uid,)).fetchone()["n"] == 0
    conn.close()


def test_the_number_still_counts_after_switching_the_colony(act):
    p = act.player()
    assert p.send("n1").get_json()["ok"]
    conn = db()
    set_active_planet_id(p.uid, p.colony, conn=conn)
    conn.commit()
    conn.close()
    again = p.send("n1").get_json()
    assert again["ok"] and again["replayed"] is True and p.done() == 1
