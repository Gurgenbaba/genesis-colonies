"""Combat types, honour points and fleet evade on a real PostgreSQL, all three flags on.

Needs a migrated, disposable PostgreSQL (.github/workflows/fairness-pg.yml):

    GC_FAIRNESS_TEST_BACKEND=postgres GC_TEST_POSTGRES_URL=postgresql://... pytest <this file>

``GC_FAIRNESS_TEST_BACKEND=sqlite`` runs the same steps on a temporary SQLite file. That checks the
test itself, not the row locks. Without the variable everything here is skipped.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time

import pytest

import game.db as gdb
from game import combat_honor as ch
from game import combat_types as ct
from game import fleet_evade as fe
from game.db import db
from game.fleet import add_planet_ships, get_planet_ships, process_fleet_tick, send_fleet
from game.models import init_db
from game.presence_store import set_presence_last_seen
from tests.test_combat_types import _new_player, _reports, _send

BACKEND = os.environ.get("GC_FAIRNESS_TEST_BACKEND", "").strip().lower()
URL = os.environ.get("GC_TEST_POSTGRES_URL", "").strip()
pytestmark = pytest.mark.skipif(
    BACKEND != "sqlite" and (BACKEND != "postgres" or not URL),
    reason="needs GC_FAIRNESS_TEST_BACKEND=postgres + GC_TEST_POSTGRES_URL",
)
TABLES = (
    "planet_combat_types",
    "player_combat_intel",
    "player_combat_honor",
    "combat_honor_fights",
    "planet_fleet_evade",
    "fleet_evade_events",
)
FLEET = {"falcon_interceptor": 20, "ironclad_frigate": 3}
STRONG = {k: v * 3 for k, v in FLEET.items()}
ROUNDS = 6


class _LockTrouble(logging.Handler):
    """Optional steps of a fight log and swallow their errors; lock trouble there counts as well."""

    WORDS = ("deadlock", "lock timeout", "current transaction is aborted", "fleet evade failed")

    def __init__(self, level):
        super().__init__(level)
        self.seen = []

    def emit(self, record):
        text = f"{record.getMessage()} {record.exc_info[1] if record.exc_info else ''}"
        if any(word in text.lower() for word in self.WORDS):
            self.seen.append(text)


@pytest.fixture
def world(tmp_path, monkeypatch):
    from tests.pg_fixtures import close_pg_pool, wipe_postgres_game_data_direct

    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SECRET_KEY", "fairness-pg-test-secret-key-not-for-production")
    monkeypatch.setenv("GC_FLEET_WORKER_MAX_MS", "60000")
    for flag in ("GC_COMBAT_TYPES", "GC_COMBAT_HONOR", "GC_FLEET_EVADE"):
        monkeypatch.setenv(flag, "on")
    if BACKEND == "postgres":
        import psycopg

        close_pg_pool()
        monkeypatch.setenv("GC_DB_BACKEND", "postgres")
        monkeypatch.setenv("DATABASE_URL", URL)
        monkeypatch.setenv("GC_PG_POOL_MAX", "16")
        monkeypatch.setenv("GC_PG_LOCK_TIMEOUT", "15s")
        wipe_postgres_game_data_direct(URL)
        # The wipe restarts the ids; these tables use movement or player ids without a foreign key.
        with psycopg.connect(URL, autocommit=True) as raw:
            raw.execute(f"TRUNCATE TABLE {', '.join(TABLES)}, combat_hall_of_fame CASCADE;")
        init_db()
    else:
        import migrate

        monkeypatch.setenv("GC_DB_BACKEND", "sqlite")
        monkeypatch.setenv("GC_DB_PATH", str(tmp_path / "fairness.db"))
        gdb._DB_PATH = None
        init_db()
        migrate.main()
    conn = db()
    players = [_new_player(conn, f"Pilot{i}") for i in range(3)]
    log = _LockTrouble(level=logging.WARNING)
    logging.getLogger().addHandler(log)
    yield conn, *players
    logging.getLogger().removeHandler(log)
    conn.rollback()
    conn.close()
    close_pg_pool()
    gdb._DB_PATH = None
    assert log.seen == []


def _score(conn, player, total):
    conn.execute(
        """
        INSERT INTO player_scores (player_id, score_total) VALUES (?, ?)
        ON CONFLICT(player_id) DO UPDATE SET score_total = excluded.score_total;
        """,
        (player[0], str(total)),
    )
    set_presence_last_seen(conn, player[0], last_seen=int(time.time()))  # inactive players never cost honour
    conn.commit()


def _colony(conn, player, offset=3):
    home = conn.execute("SELECT galaxy, system FROM planets WHERE id = ?;", (player[1],)).fetchone()
    pid = int(
        conn.execute(
            """
            INSERT INTO planets (player_id, name, galaxy, system, position, metal, crystal, fuel_cells, last_update)
            VALUES (?, 'Haven', ?, ?, 14, 0, 0, 0, ?);
            """,
            (player[0], int(home["galaxy"]), int(home["system"]) + (offset if int(home["system"]) < 250 else -offset), time.time()),
        ).lastrowid
    )
    conn.execute("INSERT INTO planet_buildings (planet_id) VALUES (?) ON CONFLICT DO NOTHING;", (pid,))
    conn.commit()
    return pid


def _stock(conn, player, ships, *, planet=None, fuel=1_000_000, mode="defend"):
    """Exactly these ships on the planet, a known fuel stock and the escape mode."""
    pid = planet or player[1]
    conn.execute("DELETE FROM planet_ships WHERE planet_id = ?;", (pid,))
    add_planet_ships(pid, player[0], ships, conn=conn)
    conn.execute("UPDATE planets SET fuel_cells = ?, last_update = ? WHERE id = ?;", (fuel, time.time(), pid))
    ok, reason, _ = fe.set_mode(player[0], pid, mode, conn=conn)
    assert ok, reason
    conn.commit()


def _launch(conn, attacker, target, ships, **kw):
    """Attack that is due but not resolved yet. ``target`` = (player id, planet id)."""
    ok, reason, result = _send(conn, attacker, target, dict(ships), **kw)
    assert ok, reason
    fleet_id = int(result["fleet"]["id"])
    conn.execute("UPDATE fleet_movements SET arrival_at = ? WHERE id = ?;", (int(time.time()) - 5, fleet_id))
    conn.commit()
    return fleet_id


def _tick(player_id):
    """One worker pass with its own connection and one short transaction per movement."""
    out = process_fleet_tick(player_id=player_id)
    assert out["errors"] == []
    return out["processed_arrivals"]


def _together(*jobs):
    """Start all jobs at the same moment; every error is a failure."""
    barrier, results, problems = threading.Barrier(len(jobs)), [None] * len(jobs), []

    def run(index, job):
        try:
            barrier.wait(timeout=20)
            results[index] = job()
        except Exception as exc:  # noqa: BLE001 - reported below
            problems.append(repr(exc))

    threads = [threading.Thread(target=run, args=item, daemon=True) for item in enumerate(jobs)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not any(thread.is_alive() for thread in threads), "a job hangs"
    assert problems == []
    return results


def _deadlocks():
    if BACKEND != "postgres":
        return 0
    conn = db()
    try:
        conn.execute("SELECT pg_stat_force_next_flush();")
        conn.commit()
        row = conn.execute("SELECT deadlocks AS n FROM pg_stat_database WHERE datname = current_database();")
        return int(row.fetchone()["n"])
    finally:
        conn.close()


def _count(conn, sql, params=()):
    value = int(conn.execute(sql, params).fetchone()["n"])
    conn.commit()
    return value


def _flights(conn, player):
    rows = conn.execute(
        "SELECT ships_json, fuel_cost, target_planet_id FROM fleet_movements"
        " WHERE player_id = ? AND mission_type = 'deploy' ORDER BY id;",
        (player[0],),
    ).fetchall()
    conn.commit()
    return [dict(r) for r in rows]


def _report_of(player, fleet_id):
    found = [meta for _, meta in _reports(player[0]) if int(meta.get("fleet_id") or 0) == fleet_id]
    assert len(found) == 1, "exactly one report per attack and side"
    return found[0]


def _clear_flights(conn):
    conn.execute("DELETE FROM fleet_movements;")
    conn.commit()


def _planet_stock(conn, planet_id):
    row = conn.execute("SELECT metal, crystal, fuel_cells FROM planets WHERE id = ?;", (planet_id,)).fetchone()
    conn.commit()
    return {k: int(row[k]) for k in ("metal", "crystal", "fuel_cells")}


# ------------------------------------------------------------------ one after the other


def test_the_backend_is_the_wanted_one_and_fully_migrated(world):
    conn, *_ = world
    from pathlib import Path

    if BACKEND == "postgres":
        assert "PostgreSQL" in str(conn.execute("SELECT version() AS v;").fetchone()["v"])
    done = {str(r["name"]) for r in conn.execute("SELECT name FROM migration_history;").fetchall()}
    files = {p.name for p in (Path(__file__).resolve().parents[1] / "migrations").glob("*.sql")}
    assert {n for n in files if n[:3] in ("192", "193", "194", "195")} <= done
    assert files <= done
    assert ct.schema_ready(conn) and ch.schema_ready(conn) and fe.schema_ready(conn)


def test_types_from_the_setting_to_the_report(world):
    conn, me, other, _ = world
    ok, reason, planet = ct.set_planet_types(other[0], other[1], "missile", "mirror", conn=conn)
    assert ok, reason
    conn.commit()
    assert (planet["weapon"], planet["shield"]) == ("missile", "mirror")
    assert ct.set_planet_types(other[0], other[1], "beam", "mirror", conn=conn)[1] == "combat_types_cooldown"
    conn.rollback()
    _stock(conn, other, FLEET)
    fleet_id = _launch(conn, me, other, FLEET, combat_weapon="missile", combat_shield="interceptor")
    assert _tick(me[0]) == 1
    mine, theirs = _report_of(me, fleet_id), _report_of(other, fleet_id)
    assert mine["winner"] == "attacker" == theirs["winner"]
    assert mine["combat_types"]["attacker_matchup"] == "strong"
    assert mine["combat_types"]["defender"] == {"weapon": "missile", "shield": "mirror"}
    assert _tick(me[0]) == 0


def test_intel_from_a_lost_fight_is_used_up_by_the_next_attack(world):
    conn, me, other, _ = world
    _stock(conn, other, {k: v * 4 for k, v in FLEET.items()})
    lost = _launch(conn, me, other, FLEET)
    _tick(me[0])
    source = next(i for i, meta in _reports(me[0]) if int(meta.get("fleet_id") or 0) == lost)
    granted, reason = ct.grant_intel(me[0], other[0], 3, conn=conn, source=source)
    assert granted, reason
    conn.commit()
    assert ct.get_intel(me[0], other[0], conn=conn)["level"] == 3
    conn.commit()
    _launch(conn, me, other, FLEET, combat_weapon="beam", combat_shield="mirror")
    _tick(me[0])
    assert ct.get_intel(me[0], other[0], conn=conn) is None


def test_honour_falls_until_the_titan_comes(world):
    conn, me, other, _ = world
    seen = []
    for _ in range(4):
        _score(conn, me, 10_000)
        _score(conn, other, 3_000)
        _stock(conn, other, FLEET)
        fleet_id = _launch(conn, me, other, STRONG)
        assert _tick(me[0]) == 1
        seen.append((_report_of(me, fleet_id)["honor"], _report_of(other, fleet_id).get("honor")))
        _clear_flights(conn)
    assert [mine["after"] for mine, _ in seen] == [-10, -20, -30, 0]
    assert [mine["titan"] is not None for mine, _ in seen] == [False, False, False, True]
    assert seen[3][1] == {"titan": seen[3][0]["titan"]} and seen[0][1] is None
    assert ch.get_honor(me[0], conn=conn) == 0
    assert ch.attack_preview(me[0], other[0], conn=conn)["honor"] == 0


def test_fleet_escapes_and_arrives(world):
    conn, me, other, _ = world
    haven = _colony(conn, other)
    _stock(conn, other, FLEET, mode="evade_stronger")
    fleet_id = _launch(conn, me, other, STRONG)
    assert _tick(me[0]) == 1
    (flight,) = _flights(conn, other)
    mine, theirs = _report_of(me, fleet_id), _report_of(other, fleet_id)
    assert json.loads(flight["ships_json"]) == FLEET == theirs["evade"]["ships"]
    assert theirs["evade"]["fuel"] == int(flight["fuel_cost"]) and "target_coords" not in mine["evade"]
    loot = int(mine["loot"].get("fuel_cells") or 0)
    assert _planet_stock(conn, other[1])["fuel_cells"] == 1_000_000 - int(flight["fuel_cost"]) - loot
    conn.execute("UPDATE fleet_movements SET arrival_at = 1 WHERE mission_type = 'deploy';")
    conn.commit()
    assert _tick(other[0]) == 1
    assert get_planet_ships(haven, conn=conn) == FLEET and not get_planet_ships(other[1], conn=conn)
    view = fe.planet_view(other[0], haven, conn=conn)
    assert view["ships"] == sum(FLEET.values()) and view["emergency_start"]["evade_always"]["enough"] is False


def test_without_fuel_the_fleet_stays_and_fights(world):
    conn, me, other, _ = world
    _colony(conn, other)
    _stock(conn, other, FLEET, mode="evade_always", fuel=0)
    fleet_id = _launch(conn, me, other, STRONG)
    assert _tick(me[0]) == 1
    theirs = _report_of(other, fleet_id)
    assert not _flights(conn, other) and theirs["defending_ships"] == FLEET
    assert theirs["evade_failed"]["reason"] == "not_enough_fuel"


# ------------------------------------------------------------------ at the same moment


@pytest.mark.parametrize("mode", ["defend", "evade_always"])
def test_two_workers_resolve_the_same_attack_once(world, mode):
    conn, me, other, _ = world
    _colony(conn, other)
    before = _deadlocks()
    for _ in range(ROUNDS):
        _score(conn, me, 10_000)
        _score(conn, other, 3_000)
        _stock(conn, other, FLEET, mode=mode)
        conn.execute("DELETE FROM player_combat_honor;")
        conn.execute("UPDATE planets SET metal = 50000, crystal = 50000 WHERE id = ?;", (other[1],))
        conn.commit()
        fleet_id = _launch(conn, me, other, STRONG)
        start = _planet_stock(conn, other[1])
        done = _together(*[lambda: _tick(me[0])] * 4)
        assert sum(done) == 1
        mine = _report_of(me, fleet_id)
        _report_of(other, fleet_id)
        assert ch.get_honor(me[0], conn=conn) == -ch.HONOR_LOSS
        flights = _flights(conn, other)
        assert len(flights) == (0 if mode == "defend" else 1)
        spent = {"fuel_cells": sum(int(f["fuel_cost"]) for f in flights)}
        end = _planet_stock(conn, other[1])
        for key, had in start.items():  # robbed once, fuel paid once
            assert end[key] == had - int(mine["loot"].get(key) or 0) - spent.get(key, 0)
        if mode == "defend":
            left = get_planet_ships(other[1], conn=conn)
            assert left == {k: v - mine["defender_losses"].get(k, 0) for k, v in FLEET.items() if v > mine["defender_losses"].get(k, 0)}
        _clear_flights(conn)
    assert _deadlocks() == before


def test_attack_lands_while_the_owner_sends_the_same_fleet(world):
    conn, me, other, _ = world
    haven = _colony(conn, other)
    home, target = (
        dict(conn.execute("SELECT galaxy, system, position FROM planets WHERE id = ?;", (pid,)).fetchone())
        for pid in (other[1], haven)
    )
    assert home != target
    before = _deadlocks()

    def owner_sends():
        return send_fleet(
            player_id=other[0],
            origin_planet_id=other[1],
            target_galaxy=int(target["galaxy"]),
            target_system=int(target["system"]),
            target_position=int(target["position"]),
            mission_type="deploy",
            ships=dict(FLEET),
        )[:2]

    for _ in range(ROUNDS):
        _stock(conn, other, FLEET, mode="evade_always")
        fleet_id = _launch(conn, me, other, STRONG)
        (sent, reason), done = _together(owner_sends, lambda: _tick(me[0]))
        assert done == 1 and (sent or reason == "not_enough_ships"), reason
        escaped = "evade" in _report_of(other, fleet_id)
        assert sent != escaped  # exactly one of the two took the fleet
        (flight,) = _flights(conn, other)
        assert json.loads(flight["ships_json"]) == FLEET
        assert not get_planet_ships(other[1], conn=conn)
        _clear_flights(conn)
    assert _deadlocks() == before


def test_two_attackers_hit_an_escaping_fleet(world):
    conn, me, other, third = world
    _colony(conn, other)
    before = _deadlocks()
    for _ in range(ROUNDS):
        _stock(conn, other, FLEET, mode="evade_always")
        ids = [_launch(conn, player, other, STRONG) for player in (me, third)]
        assert _together(lambda: _tick(me[0]), lambda: _tick(third[0])) == [1, 1]
        assert sum("evade" in _report_of(other, i) for i in ids) == 1
        (flight,) = _flights(conn, other)
        assert json.loads(flight["ships_json"]) == FLEET and not get_planet_ships(other[1], conn=conn)
        marks = ",".join("?" for _ in ids)
        assert _count(
            conn, f"SELECT COUNT(*) AS n FROM fleet_evade_events WHERE attack_movement_id IN ({marks});", ids
        ) == 1
        _clear_flights(conn)
    assert _deadlocks() == before


def test_two_attackers_hit_a_defending_fleet_and_no_loss_is_forgotten(world):
    conn, me, other, third = world
    garrison = {k: v * 4 for k, v in FLEET.items()}
    before = _deadlocks()
    for _ in range(ROUNDS):
        _stock(conn, other, garrison)
        ids = [_launch(conn, player, other, FLEET) for player in (me, third)]
        assert _together(lambda: _tick(me[0]), lambda: _tick(third[0])) == [1, 1]
        reports = [_report_of(other, i) for i in ids]
        left = get_planet_ships(other[1], conn=conn)
        for key, had in garrison.items():
            assert left.get(key, 0) == had - sum(int(r["defender_losses"].get(key, 0)) for r in reports)
        assert any(r["defending_ships"] != garrison for r in reports)  # the second one met what was left
        _clear_flights(conn)
    assert _deadlocks() == before


def test_two_bad_attacks_at_once_meet_one_titan(world):
    conn, me, other, _ = world
    haven = _colony(conn, other)
    before = _deadlocks()
    for _ in range(ROUNDS):
        _score(conn, me, 10_000)
        _score(conn, other, 3_000)
        conn.execute("DELETE FROM combat_honor_fights;")
        conn.execute("DELETE FROM player_combat_honor;")
        conn.execute("INSERT INTO player_combat_honor (player_id, honor, updated_at) VALUES (?, -30, 1);", (me[0],))
        conn.commit()
        ids = []
        for planet in (other[1], haven):
            _stock(conn, other, FLEET, planet=planet)
            ids.append(_launch(conn, me, (other[0], planet), STRONG))
        assert sum(_together(lambda: _tick(me[0]), lambda: _tick(me[0]))) == 2
        blocks = [_report_of(me, i)["honor"] for i in ids]
        assert sum(b["titan"] is not None for b in blocks) == 1
        assert sorted(b["after"] for b in blocks) == [-ch.HONOR_LOSS, 0]
        assert ch.get_honor(me[0], conn=conn) == -ch.HONOR_LOSS
        _clear_flights(conn)
    assert _deadlocks() == before
