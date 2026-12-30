"""One order per number, for more than fleets: building, research, shipyard, defense, troops, Timekeeper, inventory, trade, alliance donation.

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
from game.inventory import grant_inventory_item
from game.planet_evolution.repository import set_active_planet_id
from game.timekeeper import credit
from tests.test_fleet import _grant_ship_test_prereqs
from tests.test_fleet_send_once import game as game  # noqa: F401 - the fixture

RES = "UPDATE planets SET metal = ?, crystal = ? WHERE player_id = ?;"
# address, order, what counts as "done once more", what makes it refused and possible again
ACTIONS = {
    "build": ("/api/buildings/upgrade", {"building_type": "crystal_mine", "levels": 2},
              "SELECT COUNT(*) / 2 AS n FROM build_queue q JOIN planets p ON p.id = q.planet_id WHERE p.player_id = ? AND q.building_type = 'crystal_mine';",
              (RES, 0, 0), (RES, 400000, 400000)),
    "research": ("/api/research/start", {"tech_key": "energy_tech", "levels": 2},
                 "SELECT COUNT(*) / 2 AS n FROM research_queue WHERE user_id = ? AND tech_key = 'energy_tech';", (RES, 0, 0), (RES, 400000, 400000)),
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
HIDE = "UPDATE player_inventory_items SET item_key = ? WHERE item_key = ? AND user_id = ?;"
SPENT = "SELECT (5000 - amount) / {} AS n FROM player_inventory_items WHERE user_id = ? AND item_key IN ('{}', 'x');"
# address, order, the item that is spent, what counts as "done once more"
ITEMS = {
    "open": ("/api/inventory/open-container", {"item_key": "container_epic", "amount": 2}, "container_epic", "SELECT COUNT(*) AS n FROM container_open_log WHERE user_id = ?;"),
    "use": ("/api/inventory/use-item", {"item_key": "resource_pack_crytite", "amount": 2}, "resource_pack_crytite", SPENT.format(2, "resource_pack_crytite")),
    "craft": ("/api/inventory/craft", {"recipe_key": "dna_core_common", "amount": 2}, "fragment_dna_common", SPENT.format(100, "fragment_dna_common")),
    "swap": ("/api/inventory/exchange", {"recipe_key": "dna_core_common_to_rare", "amount": 2}, "dna_core_common", SPENT.format(10, "dna_core_common")),
    "collector": ("/api/collector-exchange/redeem", {"offer_key": "xeno_dna_common_research_booster"}, "fragment_dna_common",
                  "SELECT COUNT(*) AS n FROM collector_exchange_log WHERE user_id = ?;"),
    "case_battle": ("/api/case-battles/create", {"cases": ["container_epic"], "mode": "standard", "visibility": "public"}, "container_epic",
                    "SELECT COUNT(*) AS n FROM case_battles WHERE creator_id = ?;"),
}
ACTIONS.update({kind: (url, order, count, (HIDE, "x", item), (HIDE, item, "x")) for kind, (url, order, item, count) in ITEMS.items()})
ACTIONS["troops"] = ("/api/troops/train", {"troop_key": "militia", "amount": 2},
                     "SELECT COALESCE(SUM(amount), 0) / 2 AS n FROM troop_queue WHERE player_id = ?;", (RES, 0, 0), (RES, 400000, 400000))
BALANCE = "UPDATE timekeeper_balances SET balance_sec = ? WHERE player_id = ?;"


@pytest.fixture(params=list(ACTIONS))
def act(request, game):  # noqa: F811
    url, order, count, refuse, allow = ACTIONS[request.param]
    if count == "timekeeper":
        count, refuse, allow = "SELECT COUNT(*) AS n FROM timekeeper_transactions WHERE player_id = ? AND delta_sec < 0;", (BALANCE, 0), (BALANCE, 36000)

    def player():
        p = game.player(ships=100)
        models.save_game_settings(queue_limit=9, research_queue_limit=9)
        conn = db()
        cur = conn.cursor()
        for pid in (p.home, p.colony):
            _grant_ship_test_prereqs(cur, pid, p.uid)
            cur.execute("UPDATE planet_buildings SET orbital_shipyard = 5, defense_factory = 5, barracks = 5 WHERE planet_id = ?;", (pid,))
            now = time.time()
            cur.execute("INSERT INTO build_queue (planet_id, building_type, start_time, finish_time) VALUES (?, 'metal_mine', ?, ?);", (pid, now - 10, now + 90000))
        cur.execute("INSERT INTO research_queue (user_id, tech_key, start_at, finish_at) VALUES (?, 'mining_tech', ?, ?);", (p.uid, now - 10, now + 90000))
        cur.execute(RES, (400000, 400000, p.uid))
        credit(p.uid, 36000, "test", conn=conn)
        if request.param in ITEMS:
            assert grant_inventory_item(p.uid, ITEMS[request.param][2], 5000, conn=conn)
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


@pytest.mark.parametrize("kind", ["shipyard", "defense"])
def test_looking_at_a_queue_writes_nothing(game, kind):  # noqa: F811
    """Unchanged times are not written again: on PostgreSQL those row locks deadlocked with a build."""
    from game.defense import list_defense_queue_rows, sync_defense_queue_finish_times
    from game.shipyard_queue import list_shipyard_queue_rows, sync_shipyard_queue_finish_times

    p, (url, order, *_rest) = game.player(ships=100), ACTIONS[kind]
    conn = db()
    cur = conn.cursor()
    _grant_ship_test_prereqs(cur, p.home, p.uid)
    cur.execute("UPDATE planet_buildings SET orbital_shipyard = 5, defense_factory = 5, barracks = 5 WHERE planet_id = ?;", (p.home,))
    cur.execute(RES, (400000, 400000, p.uid))
    conn.commit()
    set_active_planet_id(p.uid, p.home, conn=conn)
    conn.commit()
    client = p.login()
    for amount in (30, 20, 10):
        assert client.post(url, json={**order, "amount": amount}).get_json()["ok"]
    conn.commit()
    rows = lambda: (list_shipyard_queue_rows if kind == "shipyard" else list_defense_queue_rows)(p.home, conn=conn)
    sync = (lambda c: sync_shipyard_queue_finish_times(p.home, 5, conn=c)) if kind == "shipyard" else (lambda c: sync_defense_queue_finish_times(p.home, conn=c))
    before = rows()
    assert len(before) == 3
    writes = []

    class Watch:
        def __init__(self, inner):
            self.inner = inner

        def __getattr__(self, name):
            return getattr(self.inner, name)

        def cursor(self):
            return Watch(self.inner.cursor())

        def execute(self, sql, params=()):
            if sql.lstrip().upper().startswith(("UPDATE", "INSERT", "DELETE")):
                writes.append(sql)
            return self.inner.execute(sql, params)

    sync(Watch(conn))
    assert writes == [] and rows() == before
    # A real shift still reaches the jobs behind.
    table = f"{kind}_queue"
    conn.execute(f"UPDATE {table} SET started_at = started_at + 500, finish_at = finish_at + 500 WHERE id = ?;", (int(before[2]["id"]),))
    sync(Watch(conn))
    assert len(writes) == 1 and abs(float(rows()[2]["finish_at"]) - float(before[2]["finish_at"])) < 1
    conn.rollback()
    conn.close()
