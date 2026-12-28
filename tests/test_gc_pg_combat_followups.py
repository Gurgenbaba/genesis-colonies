"""GC-COMBAT-ONCE-002: retry instead of a lost fleet, kept kills, one box per lot, no lost damage.

Same backends, world and gates as ``test_gc_pg_combat_resolve_once.py`` and the same workflow.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time

import pytest

import game.fleet as fleet
from game.db import begin_write_transaction, commit, db, lock_planet_for_update, rollback
from game.fleet import get_planet_ships, process_fleet_tick
from tests.test_gc_pg_combat_resolve_once import (
    BACKEND,
    FLEET,
    STRONG,
    _bid,
    _deadlocks,
    _debris,
    _gate,
    _kills,
    _launch,
    _LockTrouble,
    _report,
    _rows,
    _stock,
    _stock_of,
    _tick,
    _together,
    pytestmark,  # noqa: F401 - the same skip rule
    world,  # noqa: F401 - fixture
)


def _expected_trouble():
    """This test made the lock trouble itself; the fixture must not report it."""
    for handler in logging.getLogger().handlers:
        if isinstance(handler, _LockTrouble):
            handler.seen.clear()


def _status(conn, fleet_id):
    return _rows(conn, "SELECT status FROM fleet_movements WHERE id = ?;", (fleet_id,))[0]["status"]


def _deadlock():
    if BACKEND == "postgres":
        import psycopg

        return psycopg.errors.DeadlockDetected("deadlock detected")
    return sqlite3.OperationalError("database is locked")


def _booked(conn, me, other):
    """Everything a fight changes."""
    ships = get_planet_ships(other[1], conn=conn)
    return ships, _stock_of(conn, other[1]), _debris(conn, other[1]), _kills(conn, me), _kills(conn, other)


# ------------------------------------------------------------------ (1) retry instead of failed


def _break(monkeypatch, error):
    """The fight breaks after ships, debris and kills were booked. Returns the switch."""
    import game.combat as combat

    original, state = combat.apply_combat_loot, {"broken": True, "calls": 0}

    def loot(*args, **kwargs):
        if state["broken"]:
            state["calls"] += 1
            raise error()
        return original(*args, **kwargs)

    monkeypatch.setattr(combat, "apply_combat_loot", loot)
    return state


def test_a_lock_conflict_never_costs_the_fleet(world, monkeypatch):  # noqa: F811
    conn, me, other = world
    monkeypatch.setattr(fleet, "MOVEMENT_ATTEMPT_PAUSE_SEC", 0.0)
    _stock(conn, other, FLEET)
    fleet_id = _launch(conn, me, other[1], STRONG)
    start = _booked(conn, me, other)
    state = _break(monkeypatch, _deadlock)
    for _ in range(fleet.MOVEMENT_MAX_ATTEMPTS + 3):
        assert process_fleet_tick(player_id=me[0])["errors"]
        assert _status(conn, fleet_id) == "outbound"
        assert _booked(conn, me, other) == start
    assert state["calls"] == fleet.MOVEMENT_MAX_ATTEMPTS + 3
    state["broken"] = False
    assert _tick(me[0]) == 1
    assert _status(conn, fleet_id) == "returning"
    _report(me, fleet_id)
    _expected_trouble()


@pytest.mark.skipif(BACKEND != "postgres", reason="needs row locks")
def test_a_real_lock_timeout_is_tried_again(world, monkeypatch):  # noqa: F811
    conn, me, other = world
    _stock(conn, other, FLEET)
    fleet_id = _launch(conn, me, other[1], STRONG)
    original = fleet._load_movement_row

    def impatient(own, movement_id):
        own.execute("SET LOCAL lock_timeout = '300ms';")
        return original(own, movement_id)

    monkeypatch.setattr(fleet, "_load_movement_row", impatient)
    holder = db()
    try:
        begin_write_transaction(holder)
        lock_planet_for_update(holder, other[1])
        result = []
        thread = threading.Thread(target=lambda: result.append(process_fleet_tick(player_id=me[0])))
        thread.start()
        thread.join(timeout=30)
        assert result and result[0]["errors"]
    finally:
        rollback(holder)
        holder.close()
    assert _status(conn, fleet_id) == "outbound"
    assert _tick(me[0]) == 1
    assert _status(conn, fleet_id) == "returning"
    _report(me, fleet_id)
    _expected_trouble()


@pytest.mark.parametrize("shared", [False, True])
def test_a_broken_fight_ends_after_the_last_attempt(world, monkeypatch, shared):  # noqa: F811
    conn, me, other = world

    def tick():
        out = process_fleet_tick(player_id=me[0], conn=conn if shared else None)
        conn.commit()
        assert out["errors"]

    _stock(conn, other, FLEET)
    fleet_id = _launch(conn, me, other[1], STRONG)
    start = _booked(conn, me, other)
    _break(monkeypatch, lambda: RuntimeError("broken for this test"))
    for _ in range(fleet.MOVEMENT_MAX_ATTEMPTS + 3):  # a burst of polls counts once
        tick()
    assert _status(conn, fleet_id) == "outbound"
    monkeypatch.setattr(fleet, "MOVEMENT_ATTEMPT_PAUSE_SEC", 0.0)
    for _ in range(fleet.MOVEMENT_MAX_ATTEMPTS - 2):
        tick()
    assert _status(conn, fleet_id) == "outbound"
    tick()
    assert _status(conn, fleet_id) == "failed"
    assert _booked(conn, me, other) == start
    assert _rows(conn, "SELECT key FROM runtime_state WHERE key LIKE ?;", ("fleet_attempts:%",)) == []


def test_a_returning_fleet_survives_a_lock_conflict(world, monkeypatch):  # noqa: F811
    conn, me, other = world
    _stock(conn, other, {})
    _stock(conn, me, {})
    fleet_id = _launch(conn, me, other[1], FLEET)
    assert _tick(me[0]) == 1
    conn.execute("UPDATE fleet_movements SET return_at = ? WHERE id = ?;", (int(time.time()) - 5, fleet_id))
    conn.commit()
    original = fleet._handle_return

    def conflict(*args, **kwargs):
        original(*args, **kwargs)
        raise _deadlock()

    monkeypatch.setattr(fleet, "_handle_return", conflict)
    assert process_fleet_tick(player_id=me[0])["errors"]
    assert _status(conn, fleet_id) == "returning" and not get_planet_ships(me[1], conn=conn)
    conn.commit()
    monkeypatch.setattr(fleet, "_handle_return", original)
    assert process_fleet_tick(player_id=me[0])["processed_returns"] == 1
    assert get_planet_ships(me[1], conn=conn) == FLEET
    _expected_trouble()


# ------------------------------------------------------------------ (2) the refresh keeps kills


def test_a_fight_during_the_score_refresh_is_not_erased(world, monkeypatch):  # noqa: F811
    """Old code: read the kills, calculate, write the old number back."""
    import game.ranking_core as ranking
    from game.scoring import increment_destroyed_raw

    conn, me, _ = world
    increment_destroyed_raw(me[0], 1000, conn=conn)
    conn.commit()
    original = ranking.compute_player_scores

    def compute(player_id, conn=None):
        scores = original(player_id, conn=conn)
        own = db()
        try:
            begin_write_transaction(own)
            increment_destroyed_raw(player_id, 234, conn=own)
            commit(own)
        finally:
            own.close()
        return scores

    monkeypatch.setattr(ranking, "compute_player_scores", compute)
    worker = db()
    try:
        ranking.refresh_player_score(me[0], conn=worker)
        worker.commit()
    finally:
        worker.close()
    (row,) = _rows(
        conn, "SELECT score_destroyed_raw, score_destroyed FROM player_scores WHERE player_id = ?;", (me[0],)
    )
    assert (int(row["score_destroyed_raw"]), int(row["score_destroyed"])) == (1234, 1234)


# ------------------------------------------------------------------ (3) + (5) auction house


def _lot(conn, *, ends_in=3600, bidder=None):
    now = int(time.time())
    lot = int(
        conn.execute(
            """
            INSERT INTO auction_house_listings (
                box_key, currency, start_price, current_bid, current_bidder_id, current_bid_planet_id,
                starts_at, ends_at, status, created_at
            ) VALUES ('generic_supply_container', 'metal', 1000, ?, ?, ?, ?, ?, 'active', ?);
            """,
            (1000 if bidder else 0, *(bidder or (None, None)), now - 7200, now + ends_in, now - 7200),
        ).lastrowid
    )
    conn.commit()
    return lot


def test_two_workers_hand_out_one_box_per_lot(world, monkeypatch):  # noqa: F811
    """Old code: grant first, close the lot afterwards - both workers granted."""
    import game.auction_house as auction

    conn, me, other = world
    lots = {_lot(conn, ends_in=-10, bidder=player): player[0] for player in (other, me)}
    conn.execute("DELETE FROM lootbox_inventory;")
    conn.commit()
    before = _deadlocks()
    _gate(monkeypatch, auction, "_grant_won_box")
    assert sum(_together(auction.finish_due_auctions, auction.finish_due_auctions)) == len(lots)
    boxes = _rows(conn, "SELECT player_id FROM lootbox_inventory;")
    assert sorted(int(b["player_id"]) for b in boxes) == sorted(lots.values())
    assert _deadlocks() == before


def test_two_first_bids_on_one_lot(world, monkeypatch):  # noqa: F811
    """Old code: both saw a lot without a bid; the first payer lost the metal without a refund."""
    import game.auction_house as auction

    conn, me, other = world
    lot = _lot(conn)
    start = [int(_stock_of(conn, player[1])["metal"]) for player in (me, other)]
    before = _deadlocks()
    _gate(monkeypatch, auction, "_debit_planet_resource")
    low, high = _together(lambda: _bid(auction, me, lot, 2000), lambda: _bid(auction, other, lot, 3000))
    assert high[:2] == (True, "bid_placed")
    assert low[:2] in ((True, "bid_placed"), (False, "bid_too_low"))
    (row,) = _rows(
        conn, "SELECT current_bid, current_bidder_id FROM auction_house_listings WHERE id = ?;", (lot,)
    )
    assert (int(row["current_bid"]), int(row["current_bidder_id"])) == (3000, other[0])
    end = [int(_stock_of(conn, player[1])["metal"]) for player in (me, other)]
    assert end == [start[0], start[1] - 3000]
    assert _deadlocks() == before


# ------------------------------------------------------------------ (4) hit points under the lock


def _target(conn, kind):
    if kind == "pirate_base":
        from game.pirates.bases import spawn_pirate_base

        out = spawn_pirate_base(conn, galaxy=1, faction_key="crimson_corsairs", announce=False, force=True)
        table = "pirate_bases"
        conn.execute(
            "UPDATE pirate_bases SET max_hp = 1000000, current_hp = 1000000, fleet_stacks_json = ?;",
            (json.dumps({"falcon_interceptor": 200}),),
        )
    else:
        from game.world_boss import spawn_world_boss

        out = spawn_world_boss("ancient_leviathan", conn=conn, announce=False, force=True)
        table = "world_boss_events"
    assert out["ok"], out
    conn.commit()
    return table, _rows(conn, f"SELECT * FROM {table} WHERE status = 'active';")[0]


def _hp(conn, table, target_id):
    return int(_rows(conn, f"SELECT current_hp FROM {table} WHERE id = ?;", (target_id,))[0]["current_hp"])


@pytest.mark.parametrize("kind", ["pirate_base", "world_boss"])
def test_two_fleets_hit_a_base_or_boss_and_no_damage_is_lost(world, monkeypatch, kind):  # noqa: F811
    """Old code: both read the same hit points, the second write replaced the first one."""
    import game.combat as combat

    conn, me, other = world
    table, target = _target(conn, kind)
    ids = [_launch(conn, me, other[1], STRONG), _launch(conn, other, me[1], STRONG)]
    conn.execute(
        f"""
        UPDATE fleet_movements
        SET target_planet_id = NULL, target_galaxy = ?, target_system = ?, target_position = ?
        WHERE id IN ({", ".join(str(i) for i in ids)});
        """,
        (target["galaxy"], target["system"], target["position"]),
    )
    conn.commit()
    before = _deadlocks()
    _gate(monkeypatch, combat, "simulate_battle")
    assert _together(lambda: _tick(me[0]), lambda: _tick(other[0])) == [1, 1]
    names = ("pirate_base_contributions", "base_id") if kind == "pirate_base" else (
        "world_boss_contributions",
        "event_id",
    )
    hits = [int(r["damage"]) for r in _rows(conn, f"SELECT damage FROM {names[0]} WHERE {names[1]} = ?;", (target["id"],))]
    assert len(hits) == 2 and min(hits) > 0
    assert int(target["current_hp"]) - _hp(conn, table, target["id"]) == sum(hits)
    for player, fleet_id in zip((me, other), ids):
        _report(player, fleet_id)
    assert _deadlocks() == before


def test_two_instant_strikes_credit_only_their_own_damage(world, monkeypatch):  # noqa: F811
    """Old code: the damage of the other strike was credited a second time."""
    import game.world_boss as boss

    conn, me, other = world
    table, target = _target(conn, "world_boss")
    for player in (me, other):
        _stock(conn, player, STRONG)
    before = _deadlocks()
    _gate(monkeypatch, boss, "can_player_attack_boss")

    def strike(player):
        own = db()
        try:
            begin_write_transaction(own)
            out = boss.execute_instant_attack(player[0], int(target["id"]), STRONG, planet_id=player[1], conn=own)
            commit(own)
            return int(out["attack"]["damage"]) if out["ok"] else out["error"]
        except Exception:
            rollback(own)
            raise
        finally:
            own.close()

    hits = _together(lambda: strike(me), lambda: strike(other))
    assert all(isinstance(hit, int) and hit > 0 for hit in hits), hits
    assert int(target["current_hp"]) - _hp(conn, table, target["id"]) == sum(hits)
    assert _deadlocks() == before
