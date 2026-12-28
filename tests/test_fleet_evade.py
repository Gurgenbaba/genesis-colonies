"""GC-FLEET-EVADE-001: the stationed fleet leaves before a fight (docs/GC_COMBAT_TYPES.md)."""
from __future__ import annotations

import inspect
import json
import sqlite3
import time

import pytest

import game.fleet as fleet_module
from game import combat_honor as ch
from game import fleet_evade as fe
from game.fleet import (
    add_planet_ships,
    build_fleet_send_preview,
    get_planet_ships,
    list_active_movements,
    preview_fleet_flight,
    process_fleet_tick,
)
from game.messages import get_message, list_messages
from game.models import get_planets_by_player, set_planet_defense
from tests.test_combat_honor import _score
from tests.test_combat_types import _arrive, _reports, _send
from tests.test_combat_types import world as types_world  # noqa: F401  (fixture)

FLEET = {"falcon_interceptor": 20, "ironclad_frigate": 3}
SAME = dict(FLEET)
STRONG = {k: v * 3 for k, v in FLEET.items()}
TINY = {"falcon_interceptor": 1}
WALLS = {"slug_launcher": 5}


@pytest.fixture
def world(types_world, monkeypatch):  # noqa: F811
    monkeypatch.setenv("GC_COMBAT_TYPES", "off")
    monkeypatch.setenv("GC_FLEET_EVADE", "on")
    return types_world


def _colony(conn, player, system_offset=3):
    home = next(p for p in get_planets_by_player(player[0], conn=conn) if int(p["id"]) == player[1])
    cur = conn.execute(
        """
        INSERT INTO planets (player_id, name, galaxy, system, position, metal, crystal, last_update)
        VALUES (?, 'Haven', ?, ?, ?, 0, 0, ?);
        """,
        (player[0], home["galaxy"], int(home["system"]) + (system_offset if int(home["system"]) < 250 else -system_offset), 14, time.time()),
    )
    pid = int(cur.lastrowid)
    conn.execute("INSERT INTO planet_buildings (planet_id) VALUES (?);", (pid,))
    conn.commit()
    return pid


def _setup(conn, other, mode, *, ships=FLEET, fuel=1_000_000, defense=None):
    add_planet_ships(other[1], other[0], ships, conn=conn)
    if defense:
        set_planet_defense(other[1], defense, conn=conn)
    conn.execute("UPDATE planets SET fuel_cells = ?, last_update = ? WHERE id = ?;", (fuel, time.time(), other[1]))
    ok, reason, _ = fe.set_mode(other[0], other[1], mode, conn=conn)
    assert ok, reason
    conn.commit()


def _attack(conn, me, other, ships):
    ok, reason, result = _send(conn, me, other, dict(ships))
    assert ok, reason
    fleet_id = result["fleet"]["id"]
    _arrive(conn, me, fleet_id)
    status = conn.execute("SELECT status FROM fleet_movements WHERE id = ?;", (fleet_id,)).fetchone()["status"]
    assert status == "returning"
    conn.execute("DELETE FROM fleet_movements WHERE id = ?;", (fleet_id,))  # frees the slot
    conn.commit()
    return fleet_id


def _flights(conn, player):
    rows = conn.execute(
        "SELECT * FROM fleet_movements WHERE player_id = ? AND mission_type = 'deploy' ORDER BY id;", (player[0],)
    ).fetchall()
    return [dict(r) for r in rows]


def _fuel(conn, planet_id):
    return int(conn.execute("SELECT fuel_cells FROM planets WHERE id = ?;", (planet_id,)).fetchone()["fuel_cells"])


def _normal_fuel(conn, other, target_id, ships=FLEET):
    planets = {int(p["id"]): p for p in get_planets_by_player(other[0], conn=conn)}
    target = planets[target_id]
    return preview_fleet_flight(
        origin_planet=planets[other[1]],
        target_galaxy=target["galaxy"],
        target_system=target["system"],
        target_position=target["position"],
        ships=ships,
        resources={},
        speed_percent=100,
        player_id=other[0],
        mission_type="deploy",
        conn=conn,
    )


# ------------------------------------------------------------------ rule


def test_rule_borders():
    base = (1000, 1000)

    def side(share):
        return (round(1000 * share), round(1000 * share))

    for share in (0.5, 1.0, 1.5):
        assert not fe.should_evade("evade_stronger", side(share), base)
        assert fe.should_evade("evade_always", side(share), base)
    assert fe.should_evade("evade_stronger", side(1.51), base)
    assert not fe.should_evade("evade_always", side(0.09), base)
    assert fe.should_evade("evade_always", side(0.11), base)
    assert not fe.should_evade("defend", side(50), base)
    # Unarmed haulers: strength 0, so any gun is "infinitely" stronger. One fighter still is no reason.
    haulers = (0, 1_000_000)
    assert not fe.should_evade("evade_always", (100, 100), haulers)
    assert fe.should_evade("evade_stronger", (100_000, 100_000), haulers)


def test_strength_decides_not_the_number_of_ships(world):
    conn, me, other = world
    _colony(conn, other)
    _setup(conn, other, "evade_stronger", ships={"ironclad_frigate": 20})
    _attack(conn, me, other, {"falcon_interceptor": 30})  # more hulls, but weaker
    assert not _flights(conn, other)


# ------------------------------------------------------------------ real attacks


@pytest.mark.parametrize("mode", ["evade_stronger", "evade_always"])
def test_fleet_leaves_and_nothing_is_lost(world, mode):
    conn, me, other = world
    haven = _colony(conn, other)
    _colony(conn, other, system_offset=40)  # farther away
    _setup(conn, other, mode, defense=WALLS)
    normal = _normal_fuel(conn, other, haven)
    _attack(conn, me, other, STRONG)

    (flight,) = _flights(conn, other)
    cost = normal["fuel_cost"] * fe.FUEL_FACTOR[mode]
    assert flight["target_planet_id"] == haven and flight["origin_planet_id"] == other[1]
    assert flight["status"] == "outbound" and flight["fuel_cost"] == cost > 0
    assert flight["flight_seconds"] == normal["flight_seconds"]
    assert json.loads(flight["ships_json"]) == FLEET
    assert get_planet_ships(other[1], conn=conn) == {}
    assert int(flight["id"]) in [int(m["id"]) for m in list_active_movements(other[0], conn=conn)]

    mine, theirs = _reports(me[0])[0][1], _reports(other[0])[0][1]
    assert not mine.get("defending_ships") and mine["defender_losses"].keys() <= WALLS.keys()
    # The attack goes on: loot is taken from the planet; fuel = start - emergency start - loot.
    assert mine["winner"] == "attacker" and sum(mine["loot"].values()) > 0
    assert _fuel(conn, other[1]) == 1_000_000 - cost - int(mine["loot"].get("fuel_cells") or 0)
    assert theirs["evade"] == {
        "mode": mode,
        "ships": FLEET,
        "fuel": cost,
        "target_coords": theirs["evade"]["target_coords"],
    }
    assert mine["evade"] == {k: v for k, v in theirs["evade"].items() if k != "target_coords"}

    coords = theirs["evade"]["target_coords"]
    assert coords and coords in _body(other[0]) and coords not in _body(me[0])
    assert coords not in json.dumps(mine)
    hof = conn.execute("SELECT report_metadata_json AS m FROM combat_hall_of_fame;").fetchall()
    assert all('"evade' not in str(r["m"]) for r in hof)

    _arrive(conn, other, flight["id"])
    assert get_planet_ships(haven, conn=conn) == FLEET
    assert get_planet_ships(other[1], conn=conn) == {}


def _body(uid):
    newest = max(int(m["id"]) for m in list_messages(uid, category="combat")["data"]["messages"])
    return get_message(uid, newest, mark_read=False)["data"]["message"]["body"]


def test_stronger_mode_stays_against_an_equal_attacker(world):
    conn, me, other = world
    _colony(conn, other)
    _setup(conn, other, "evade_stronger")
    _attack(conn, me, other, SAME)
    assert not _flights(conn, other) and _fuel(conn, other[1]) <= 1_000_000
    assert "evade" not in _reports(other[0])[0][1] and "evade_failed" not in _reports(other[0])[0][1]


@pytest.mark.parametrize("missing", ["fuel", "planet"])
def test_without_fuel_or_planet_the_fleet_fights(world, missing):
    conn, me, other = world
    haven = _colony(conn, other) if missing == "fuel" else None
    fuel = _normal_fuel(conn, other, haven)["fuel_cost"] * 5 - 1 if haven else 1_000_000
    _setup(conn, other, "evade_always", fuel=fuel)
    _attack(conn, me, other, STRONG)
    assert not _flights(conn, other)
    mine, theirs = _reports(me[0])[0][1], _reports(other[0])[0][1]
    assert theirs["defender_losses"] and theirs["defending_ships"] == FLEET
    assert theirs["evade_failed"]["reason"] == ("not_enough_fuel" if haven else "no_planet")
    assert "evade_failed" not in mine and "evade" not in mine and "evade" not in theirs
    assert "escape" not in _body(me[0]) and _body(other[0]) != _body(me[0])


def test_production_since_the_last_visit_counts_as_fuel(world, monkeypatch):
    conn, me, other = world
    haven = _colony(conn, other)
    _setup(conn, other, "evade_always", fuel=10)
    cost = _normal_fuel(conn, other, haven)["fuel_cost"] * 5
    monkeypatch.setattr(fe, "_project_production", lambda planet, conn: {**planet, "fuel_cells": cost + 100})
    _attack(conn, me, other, STRONG)
    assert len(_flights(conn, other)) == 1
    loot = _reports(me[0])[0][1]["loot"].get("fuel_cells") or 0
    assert _fuel(conn, other[1]) == 100 - loot


def test_repeated_tiny_attacks_burn_no_fuel(world):
    conn, me, other = world
    _colony(conn, other)
    _setup(conn, other, "evade_always")
    for _ in range(6):
        _attack(conn, me, other, TINY)
    assert not _flights(conn, other)
    assert _fuel(conn, other[1]) >= 1_000_000
    assert not conn.execute("SELECT 1 FROM fleet_evade_events;").fetchall()


def test_two_attacks_landing_together_start_one_flight(world):
    conn, me, other = world
    _colony(conn, other)
    _setup(conn, other, "evade_always")
    for _ in range(2):
        assert _send(conn, me, other, dict(STRONG))[0]
    conn.execute(
        "UPDATE fleet_movements SET arrival_at = ? WHERE mission_type = 'attack';", (time.time() - 1,)
    )
    conn.commit()
    for _ in range(3):  # repeated ticks change nothing
        process_fleet_tick(player_id=me[0], conn=conn)
        conn.commit()
    (flight,) = _flights(conn, other)
    assert json.loads(flight["ships_json"]) == FLEET
    assert len(conn.execute("SELECT 1 FROM fleet_evade_events;").fetchall()) == 1
    assert get_planet_ships(other[1], conn=conn) == {}


def test_retry_of_the_same_attack_does_not_start_again(world):
    conn, me, other = world
    _colony(conn, other)
    _setup(conn, other, "evade_always")
    _, _, result = _send(conn, me, other, dict(STRONG))
    movement = dict(result["fleet"])
    call = dict(defender_id=other[0], conn=conn, now=time.time())
    conn.execute("BEGIN IMMEDIATE;")
    assert "evade" in fe.on_attack_arrival(movement, **call)
    add_planet_ships(other[1], other[0], FLEET, conn=conn)  # even if a new fleet stands there
    assert fe.on_attack_arrival(movement, **call) == {}
    conn.commit()
    assert len(_flights(conn, other)) == 1


def test_an_error_undoes_everything_and_the_fleet_fights(world, monkeypatch):
    conn, me, other = world
    _colony(conn, other)
    _setup(conn, other, "evade_always")

    def broken(*_a, **_k):
        raise RuntimeError("boom")

    monkeypatch.setattr(fe, "_insert_movement", broken)
    _attack(conn, me, other, STRONG)
    theirs = _reports(other[0])[0][1]
    assert not _flights(conn, other) and theirs["defending_ships"] == FLEET
    looted = _reports(me[0])[0][1]["loot"].get("fuel_cells") or 0
    assert _fuel(conn, other[1]) + looted >= 1_000_000


def test_a_lock_conflict_delays_the_attack_instead_of_costing_the_escape(world, monkeypatch):
    conn, me, other = world
    _colony(conn, other)
    _setup(conn, other, "evade_always")
    original = fe._insert_movement

    def conflict(*_a, **_k):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(fe, "_insert_movement", conflict)
    ok, reason, result = _send(conn, me, other, dict(STRONG))
    assert ok, reason
    fleet_id = result["fleet"]["id"]
    _arrive(conn, me, fleet_id)
    status = "SELECT status FROM fleet_movements WHERE id = ?;"
    assert conn.execute(status, (fleet_id,)).fetchone()["status"] == "outbound"
    assert not _flights(conn, other) and get_planet_ships(other[1], conn=conn) == FLEET
    monkeypatch.setattr(fe, "_insert_movement", original)
    _arrive(conn, me, fleet_id)
    assert len(_flights(conn, other)) == 1 and not get_planet_ships(other[1], conn=conn)


def test_only_ships_leave_and_a_planet_without_ships_does_nothing(world):
    conn, me, other = world
    _colony(conn, other)
    _setup(conn, other, "evade_always", ships={}, defense=WALLS)
    _attack(conn, me, other, STRONG)
    assert not _flights(conn, other)
    assert _reports(other[0])[0][1]["defending_defense"] == WALLS


def test_attacker_gets_no_hint_before_the_fight(world):
    conn, me, other = world
    _colony(conn, other)
    c = conn.execute("SELECT galaxy, system, position FROM planets WHERE id = ?;", (other[1],)).fetchone()
    origin = next(p for p in get_planets_by_player(me[0], conn=conn) if int(p["id"]) == me[1])
    add_planet_ships(me[1], me[0], STRONG, conn=conn)
    conn.commit()

    def look():
        shown = build_fleet_send_preview(
            player_id=me[0],
            origin_planet=dict(origin),
            target_galaxy=c["galaxy"],
            target_system=c["system"],
            target_position=c["position"],
            mission_type="attack",
            ships=dict(STRONG),
            resources={},
            speed_percent=100,
            conn=conn,
        )
        ok, reason, result = _send(conn, me, other, {"veil_probe": 30}, mission="spy")
        assert ok, reason
        _arrive(conn, me, result["fleet"]["id"])
        report = _reports(me[0], "espionage")[0][1]
        return shown, report

    _setup(conn, other, "defend")
    before = look()
    fe.set_mode(other[0], other[1], "evade_always", conn=conn)
    conn.commit()
    after = look()
    assert before[0].keys() == after[0].keys() and before[1].keys() == after[1].keys()
    assert "evade" not in json.dumps(after, default=str)


# ------------------------------------------------------------------ flag, honour, API


def test_flag_off_and_allow_list(world, monkeypatch):
    conn, me, other = world
    _colony(conn, other)
    _setup(conn, other, "evade_always")
    monkeypatch.setenv("GC_FLEET_EVADE", "off")
    queries = []
    conn.set_trace_callback(queries.append)
    _attack(conn, me, other, SAME)
    conn.set_trace_callback(None)
    assert not [q for q in queries if "evade" in q] and not _flights(conn, other)
    monkeypatch.setenv("GC_FLEET_EVADE", "test")
    monkeypatch.setenv("GC_FLEET_EVADE_USER_IDS", str(me[0]))
    assert fe.enabled_for(me[0]) and not fe.enabled_for(other[0])
    _attack(conn, me, other, SAME)
    assert not _flights(conn, other)
    assert fe.set_mode(other[0], other[1], "defend", conn=conn)[1] == "fleet_evade_disabled"


@pytest.mark.parametrize("flag", ["off", "on"])
def test_defending_fleet_fights_exactly_as_before(world, monkeypatch, flag):
    """Same units and seed: the report equals the plain engine, with the flag off and on."""
    from game.combat import (
        attacker_stacks_from_fleet,
        battle_rng_for_movement,
        defender_stacks_from_planet,
        simulate_battle,
    )

    conn, me, other = world
    _setup(conn, other, "defend", defense=WALLS)
    monkeypatch.setenv("GC_FLEET_EVADE", flag)
    fleet_id = _attack(conn, me, other, STRONG)
    plain = simulate_battle(
        attacker_stacks_from_fleet(STRONG),
        defender_stacks_from_planet(FLEET, WALLS),
        rng=battle_rng_for_movement(fleet_id),
        attacker_player_id=me[0],
        defender_player_id=other[0],
        attacker_planet_id=me[1],
        defender_planet_id=other[1],
        conn=conn,
    )
    report = _reports(me[0])[0][1]
    assert (report["winner"], report["attacker_losses"], report["defender_losses"]) == (
        plain.winner,
        plain.attacker_losses,
        plain.defender_losses,
    )


def test_honour_bad_attack_still_costs_but_nothing_is_earned(world, monkeypatch):
    conn, me, other = world
    monkeypatch.setenv("GC_COMBAT_HONOR", "on")
    _colony(conn, other)
    _setup(conn, other, "evade_always", defense=WALLS)
    _score(conn, me, 10_000)
    _score(conn, other, 3_000)
    _attack(conn, me, other, STRONG)
    report = _reports(me[0])[0][1]
    assert report["evade"] and report["honor"]["change"] == -ch.HONOR_LOSS
    conn.execute("DELETE FROM fleet_movements;")
    set_planet_defense(other[1], WALLS, conn=conn)
    add_planet_ships(other[1], other[0], FLEET, conn=conn)
    _score(conn, me, 10_000)
    _score(conn, other, 9_000)
    _attack(conn, me, other, STRONG)
    report = _reports(me[0])[0][1]
    assert report["evade"] and report["honor"]["target"] == "equal_or_stronger" and report["honor"]["change"] == 0


def test_titan_does_not_come_for_an_empty_planet(world, monkeypatch):
    conn, me, other = world
    monkeypatch.setenv("GC_COMBAT_HONOR", "on")
    _colony(conn, other)
    _setup(conn, other, "evade_always")
    _score(conn, me, 10_000)
    _score(conn, other, 3_000)
    conn.execute("INSERT INTO player_combat_honor VALUES (?, -50, 1);", (me[0],))
    conn.commit()
    _attack(conn, me, other, STRONG)
    honor = _reports(me[0])[0][1]["honor"]
    assert honor["titan"] is None and honor["after"] == -60  # no cheap reset to 0


def test_api_reads_and_sets_the_mode(world, monkeypatch):
    conn, me, other = world
    import app as app_module

    client = app_module.app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = other[0]
    url = f"/api/fleet-evade?planet_id={other[1]}"
    add_planet_ships(other[1], other[0], FLEET, conn=conn)
    conn.commit()
    data = client.get(url).get_json()["data"]
    assert [m["key"] for m in data["modes"]] == list(fe.MODES)
    assert data["planet"]["mode"] == "defend" and data["planet"]["target"] is None
    assert data["planet"]["emergency_start"]["evade_always"]["problem"] == "no_planet"

    haven = _colony(conn, other)
    normal = _normal_fuel(conn, other, haven)["fuel_cost"]
    conn.execute("UPDATE planets SET fuel_cells = ?, last_update = ? WHERE id = ?;", (normal * 3, time.time(), other[1]))
    conn.commit()
    post = client.post("/api/fleet-evade/planet", json={"planet_id": other[1], "mode": "evade_stronger"})
    planet = post.get_json()["data"]["planet"]
    assert post.status_code == 200 and planet["mode"] == "evade_stronger"
    assert planet["target"]["target_planet_id"] == haven
    starts = planet["emergency_start"]
    assert starts["evade_stronger"] == {"fuel_cost": normal * 2, "enough": True, "problem": None}
    assert starts["evade_always"] == {"fuel_cost": normal * 5, "enough": False, "problem": "not_enough_fuel"}

    for body in ({"planet_id": other[1], "mode": "run"}, {"planet_id": other[1]}, {"planet_id": other[1], "mode": 1}):
        assert client.post("/api/fleet-evade/planet", json=body).status_code == 400
    foreign = client.post("/api/fleet-evade/planet", json={"planet_id": me[1], "mode": "defend"})
    assert foreign.status_code == 404 and client.get(f"/api/fleet-evade?planet_id={me[1]}").status_code == 404
    monkeypatch.setenv("GC_FLEET_EVADE", "off")
    assert client.get(url).status_code == 404


def test_wipe_and_locks(world):
    conn, me, other = world
    _setup(conn, other, "evade_always")
    fe.forget_player(conn, other[0])
    assert fe.get_mode(other[1], other[0], conn=conn) == "defend"
    # GC-PG-DEADLOCK-190: the planet is locked before anything of it is read, and only that one.
    handler = inspect.getsource(fleet_module._handle_attack_arrival)
    assert handler.index("_lock_attack_for_resolution(") < handler.index("_target_planet_snapshot(")
    locks = inspect.getsource(fleet_module._lock_attack_for_resolution)
    assert locks.index("lock_planet_for_update(") < locks.index("_lock_movement_for_status(")
    source = inspect.getsource(fe._evade)
    assert source.index("lock_planet_for_update(conn, planet_id)") < source.index("get_mode(")
    assert source.count("lock_planet_for_update(conn") == 1 and "lock_player" not in source


def test_colony_destroyed_after_the_escape_keeps_the_fleet(world):
    """Planet breaker on the emptied colony: the flight goes on and is stationed at its target."""
    conn, me, other = world
    colony = _colony(conn, other)
    conn.execute("UPDATE planets SET is_homeworld = 1 WHERE id = ?;", (other[1],))
    conn.execute("UPDATE planets SET fuel_cells = 1000000 WHERE id = ?;", (colony,))
    add_planet_ships(colony, other[0], FLEET, conn=conn)
    assert fe.set_mode(other[0], colony, "evade_always", conn=conn)[0]
    conn.commit()
    ok, reason, result = _send(conn, me, (other[0], colony), {**STRONG, "planet_breaker": 1})
    assert ok, reason
    _arrive(conn, me, result["fleet"]["id"])
    assert not conn.execute("SELECT 1 FROM planets WHERE id = ?;", (colony,)).fetchone()
    (flight,) = _flights(conn, other)
    assert flight["status"] == "outbound" and flight["target_planet_id"] == other[1]
    _arrive(conn, other, flight["id"])
    assert get_planet_ships(other[1], conn=conn) == FLEET
