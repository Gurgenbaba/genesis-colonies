"""Items are spent once, also when several orders of one player arrive in the same moment.

Runs on SQLite, and on PostgreSQL with GC_DEADLOCK_TEST_BACKEND=postgres and GC_TEST_POSTGRES_URL.
"""

from __future__ import annotations

import threading
import time

from game.db import begin_write_transaction, commit, db
from game.inventory import consume_inventory_item, grant_inventory_item, inventory_amount
from tests.test_fleet_send_once import game as game  # noqa: F401 - the fixture


def _give(uid, **items):
    conn = db()
    for key, amount in items.items():
        assert grant_inventory_item(uid, key, amount, conn=conn)
    conn.commit()
    conn.close()


def _stock(uid, key):
    conn = db()
    try:
        return inventory_amount(uid, key, conn=conn)
    finally:
        conn.close()


def _at_once(clients, url, body):
    gate, got = threading.Barrier(len(clients)), []

    def run(n, client):
        gate.wait()
        got.append(client.post(url, json={**body, "request_id": f"n{n}"}))

    threads = [threading.Thread(target=run, args=q) for q in enumerate(clients)]
    [t.start() for t in threads]
    [t.join(60) for t in threads]
    assert len(got) == len(clients) and all(r.status_code < 500 for r in got), [(r.status_code, (r.get_json() or {}).get("reason")) for r in got]
    return sum(bool(r.get_json()["ok"]) for r in got)


def test_three_boxes_open_three_times(game):  # noqa: F811
    p = game.player()
    _give(p.uid, container_epic=3)
    assert _at_once([p.login() for _ in range(6)], "/api/inventory/open-container", {"item_key": "container_epic", "amount": 1}) == 3
    assert _stock(p.uid, "container_epic") == 0


def test_the_free_box_opens_once(game):  # noqa: F811
    p = game.player()
    p.sql("DELETE FROM player_inventory_items WHERE user_id = ? AND item_key = 'container_basic';", p.uid)
    p.sql("UPDATE players SET basic_container_timer_started_at = ?, basic_container_next_free_at = ? WHERE id = ?;", time.time() - 90000, time.time() - 10, p.uid)
    assert _at_once([p.login() for _ in range(5)], "/api/inventory/open-container", {"item_key": "container_basic", "amount": 1}) == 1


def test_material_for_two_cores_makes_two(game):  # noqa: F811
    p = game.player()
    _give(p.uid, fragment_dna_common=120)
    assert _at_once([p.login() for _ in range(5)], "/api/inventory/craft", {"recipe_key": "dna_core_common", "amount": 1}) == 2
    assert (_stock(p.uid, "fragment_dna_common"), _stock(p.uid, "dna_core_common")) == (20, 2)


def _while_open(uid, first, second):
    """``second`` starts while the transaction of ``first`` is still open."""
    out = {}
    a = db()
    begin_write_transaction(a)
    out["first"] = first(a)

    def run():
        b = db()
        try:
            begin_write_transaction(b)
            out["second"] = second(b)
            commit(b)
        finally:
            b.close()

    t = threading.Thread(target=run)
    t.start()
    time.sleep(0.4)
    commit(a)
    a.close()
    t.join(30)
    return out["first"], out["second"]


def test_the_last_piece_is_spent_once(game):  # noqa: F811
    p = game.player()
    _give(p.uid, container_rare=5)
    take = lambda n: lambda c: consume_inventory_item(p.uid, "container_rare", n, conn=c)  # noqa: E731
    assert _while_open(p.uid, take(1), take(2)) == (True, True) and _stock(p.uid, "container_rare") == 2
    assert _while_open(p.uid, take(2), take(1)) == (True, False) and _stock(p.uid, "container_rare") == 0


def test_a_grant_survives_the_last_piece_being_spent(game):  # noqa: F811
    p = game.player()
    _give(p.uid, container_rare=1)
    assert _while_open(p.uid, lambda c: consume_inventory_item(p.uid, "container_rare", 1, conn=c),
                       lambda c: grant_inventory_item(p.uid, "container_rare", 4, conn=c)) == (True, True)
    assert _stock(p.uid, "container_rare") == 4


def test_the_won_item_comes_with_its_picture(game):  # noqa: F811
    p = game.player()
    _give(p.uid, container_epic=1)
    body = p.login().post("/api/inventory/open-container", json={"item_key": "container_epic", "amount": 1}).get_json()
    assert body["ok"] and body["rewards"] and all(r["image"].startswith("img/") for r in body["rewards"]), "the window showed an emoji"


def test_every_item_has_a_picture_that_exists():
    from pathlib import Path

    from game.inventory_catalog import ITEM_CATALOG

    static = Path(__file__).resolve().parents[1] / "static"
    bare = [k for k, v in ITEM_CATALOG.items() if k != "placeholder_special_item" and not (v.get("image") and (static / v["image"]).is_file())]
    assert not bare


def test_two_rewards_at_once_both_count(game):  # noqa: F811
    from game.alliance import _grant_alliance_xp, create_alliance
    from game.battle_pass import credit_xp

    p = game.player()
    conn = db()
    create_alliance("PARX", "Parallel XP", p.uid, conn=conn)
    conn.commit()
    aid = int(conn.execute("SELECT id FROM alliances WHERE tag = 'PARX';").fetchone()["id"])
    before = int(conn.execute("SELECT alliance_xp FROM alliances WHERE id = ?;", (aid,)).fetchone()["alliance_xp"] or 0)
    assert credit_xp(p.uid, 5, conn=conn)["granted"], "a season is running"
    conn.commit()
    conn.close()
    a, b = _while_open(p.uid, lambda c: credit_xp(p.uid, 100, conn=c), lambda c: credit_xp(p.uid, 30, conn=c))
    assert (a["xp"], b["xp"]) == (105, 135)
    _while_open(p.uid, lambda c: _grant_alliance_xp(c, aid, 100), lambda c: _grant_alliance_xp(c, aid, 30))
    conn = db()
    assert int(conn.execute("SELECT alliance_xp FROM alliances WHERE id = ?;", (aid,)).fetchone()["alliance_xp"]) == before + 130
    conn.close()
