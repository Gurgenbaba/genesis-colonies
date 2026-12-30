"""GC-FLEET-EVADE-001: the stationed fleet may leave when a hostile attack arrives.

Per planet the owner picks ``defend`` (default), ``evade_stronger`` or ``evade_always``. The decision
falls when the attack arrives, inside the arrival transaction and before the fight. Without enough fuel
or another own planet the fleet stays and fights. Flag: ``GC_FLEET_EVADE``. Rules and figures:
``docs/GC_COMBAT_TYPES.md``.

Lock order: the attacked planet, then the attack's movement row, then everything the fight needs
(GC-PG-DEADLOCK-190: planet before player and account rows). No other planet is locked.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, Mapping, Optional, Tuple

# ---- all numbers -----------------------------------------------------------
MODE_DEFEND = "defend"
MODE_STRONGER = "evade_stronger"
MODE_ALWAYS = "evade_always"
MODES: Tuple[str, ...] = (MODE_DEFEND, MODE_STRONGER, MODE_ALWAYS)

STRONGER_BY_PCT = 50  # evade_stronger: attacker more than this much stronger than fleet plus defences
FUEL_FACTOR = {MODE_STRONGER: 2, MODE_ALWAYS: 5}  # times the normal fuel of the same flight
START_SPEED_PERCENT = 100
# Attacks below either limit never start the fleet, so tiny waves cannot burn its fuel.
MIN_ATTACK_STRENGTH_PCT = 10  # attacker's strength as share of fleet plus defences
MIN_ATTACK_DAMAGE_PCT = 2  # attacker's firepower over a whole fight as share of shields plus hulls
# ----------------------------------------------------------------------------

FAIL_NO_PLANET = "no_planet"
FAIL_NO_FUEL = "not_enough_fuel"

logger = logging.getLogger(__name__)

Parts = Tuple[int, int]


def should_evade(mode: str, attacker: Parts, defender: Parts) -> bool:
    """``(total attack, total shield + hull)`` per side, research included -> does the fleet leave?"""
    from .combat import DEFAULT_MAX_ROUNDS
    from .combat_types import strength_ratio

    if mode not in FUEL_FACTOR:
        return False
    percent = round(strength_ratio(attacker, defender) * 100, 4)
    if percent < MIN_ATTACK_STRENGTH_PCT:
        return False
    if attacker[0] * DEFAULT_MAX_ROUNDS * 100 < defender[1] * MIN_ATTACK_DAMAGE_PCT:
        return False
    return mode == MODE_ALWAYS or percent > 100 + STRONGER_BY_PCT


# --------------------------------------------------------------------------- setting


def enabled_for(player_id: int | None) -> bool:
    from .config import is_fleet_evade_enabled_for

    return is_fleet_evade_enabled_for(player_id)


def schema_ready(conn) -> bool:
    from .db import tables_exist

    return tables_exist(conn, ("planet_fleet_evade", "fleet_evade_events"))


def get_mode(planet_id: int, player_id: int, *, conn) -> str:
    row = conn.execute(
        "SELECT mode FROM planet_fleet_evade WHERE planet_id = ? AND player_id = ? LIMIT 1;",
        (int(planet_id), int(player_id)),
    ).fetchone()
    mode = str(row["mode"]) if row else MODE_DEFEND
    return mode if mode in MODES else MODE_DEFEND


def set_mode(player_id: int, planet_id: int, mode: Any, *, conn) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    if not enabled_for(player_id) or not schema_ready(conn):
        return False, "fleet_evade_disabled", None
    if not isinstance(mode, str) or mode not in MODES:
        return False, "invalid_evade_mode", None
    if not _own_planet(player_id, planet_id, conn=conn):
        return False, "planet_not_found", None
    conn.execute(
        """
        INSERT INTO planet_fleet_evade (planet_id, player_id, mode, updated_at) VALUES (?, ?, ?, ?)
        ON CONFLICT(planet_id) DO UPDATE SET
            player_id = excluded.player_id, mode = excluded.mode, updated_at = excluded.updated_at;
        """,
        (int(planet_id), int(player_id), mode, int(time.time())),
    )
    return True, "", planet_view(player_id, planet_id, conn=conn)


def _own_planet(player_id: int, planet_id: int, *, conn) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT * FROM planets WHERE id = ? AND player_id = ? LIMIT 1;", (int(planet_id), int(player_id))
    ).fetchone()
    return dict(row) if row else None


# --------------------------------------------------------------------------- emergency start


def _project_production(planet: Mapping[str, Any], *, conn) -> Dict[str, Any]:
    """Planet with the production since its last update, not saved."""
    from .resources import update_planet_resources

    return update_planet_resources(dict(planet), conn=conn, skip_queue_finish=True, persist=False)[0]


def _nearest_own_planet(planet: Mapping[str, Any], *, conn) -> Optional[Dict[str, Any]]:
    from .fleet import _origin_coords
    from .fleet_calc import calculate_distance
    from .models import get_planets_by_player

    here = _origin_coords(dict(planet))
    options = []
    for other in get_planets_by_player(int(planet["player_id"]), conn=conn):
        if int(other["id"]) == int(planet["id"]):
            continue
        distance = calculate_distance(here, _origin_coords(other))
        if distance > 0:
            options.append((distance, int(other["id"]), other))
    return min(options, key=lambda o: o[:2])[2] if options else None


def plan_start(planet: Mapping[str, Any], ships: Mapping[str, int], *, conn) -> Optional[Dict[str, Any]]:
    """Normal flight to the nearest own planet; ``None`` = there is no other planet."""
    from .fleet import _origin_coords, preview_fleet_flight

    target = _nearest_own_planet(planet, conn=conn)
    if target is None:
        return None
    coords = _origin_coords(target)
    flight = preview_fleet_flight(
        origin_planet=dict(planet),
        target_galaxy=coords[0],
        target_system=coords[1],
        target_position=coords[2],
        ships=ships,
        resources={},
        speed_percent=START_SPEED_PERCENT,
        player_id=int(planet["player_id"]),
        mission_type="deploy",
        conn=conn,
    )
    return {
        "target_planet_id": int(target["id"]),
        "target_name": str(target.get("name") or ""),
        "target_coords": ":".join(str(c) for c in coords),
        "coords": coords,
        "distance": int(flight["distance"]),
        "flight_seconds": int(flight["flight_seconds"]),
        "normal_fuel": max(1, int(flight["fuel_cost"])),
    }


def _pay_fuel(planet: Mapping[str, Any], cost: int, *, conn) -> Tuple[bool, int]:
    """Debit the planet; production since the last update counts. Returns ``(paid, fuel there)``.

    Production is only booked if the stored fuel is too low, and then without the directive and
    evolution hooks: those take account rows of the defender, which two players attacking each other
    at the same moment would lock in opposite order.
    """
    from .fleet import _debit_planet_resources
    from .models import save_planet

    have = int(planet.get("fuel_cells") or 0)
    if have < cost:
        projected = _project_production(planet, conn=conn)
        have = int(projected.get("fuel_cells") or 0)
        if have < cost:
            return False, have
        save_planet(projected, conn=conn)
    return bool(_debit_planet_resources(int(planet["id"]), {"fuel_cells": cost}, conn=conn)), have


def _insert_movement(planet: Mapping[str, Any], ships: Mapping[str, int], plan, fuel: int, *, conn, now: float) -> int:
    """An ordinary visible ``deploy`` flight: it is stationed at the target when it arrives."""
    from .fleet import _json_dumps, build_outbound_timing

    timing = build_outbound_timing(departure_at=int(now), duration_seconds=plan["flight_seconds"])
    cur = conn.execute(
        """
        INSERT INTO fleet_movements (
            player_id, origin_planet_id, target_planet_id,
            target_galaxy, target_system, target_position,
            mission_type, status, departure_at, arrival_at, return_at, holding_until,
            ships_json, resources_json, fuel_cost, speed_percent, distance, flight_seconds,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'deploy', 'outbound', ?, ?, NULL, NULL, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (
            int(planet["player_id"]),
            int(planet["id"]),
            plan["target_planet_id"],
            *plan["coords"],
            timing["departure_at"],
            timing["arrival_at"],
            _json_dumps(dict(ships)),
            _json_dumps({}),
            int(fuel),
            START_SPEED_PERCENT,
            plan["distance"],
            plan["flight_seconds"],
            now,
            now,
        ),
    )
    return int(cur.lastrowid)


def on_attack_arrival(movement: Mapping[str, Any], *, defender_id: int, conn, now: float) -> Dict[str, Any]:
    """Let the stationed fleet leave if its owner wants that. Call before the fight reads the planet.

    Returns ``{}`` (fleet stays by rule), ``{"evade": {...}}`` (gone) or ``{"evade_failed": {...}}``
    (wanted to leave but could not). An error is undone and means: the fleet stays and fights. A
    lock conflict is raised instead, then the whole attack is tried again (GC-COMBAT-ONCE-002).
    """
    from .db import is_retryable_db_error

    if not enabled_for(defender_id) or not schema_ready(conn):
        return {}
    point = f"gc_fleet_evade_{int(movement['id'])}"
    conn.execute(f"SAVEPOINT {point}")
    try:
        out = _evade(movement, defender_id=int(defender_id), conn=conn, now=now)
        conn.execute(f"RELEASE SAVEPOINT {point}")
        return out
    except Exception as exc:
        conn.execute(f"ROLLBACK TO SAVEPOINT {point}")
        conn.execute(f"RELEASE SAVEPOINT {point}")
        if is_retryable_db_error(exc):
            raise
        logger.exception("fleet evade failed, fleet stays attack=%s", movement["id"])
        return {}


def _evade(movement: Mapping[str, Any], *, defender_id: int, conn, now: float) -> Dict[str, Any]:
    from .combat import side_strength_parts
    from .db import lock_planet_for_update
    from .fleet import deduct_planet_ships, get_planet_ships
    from .models import get_planet_defense

    attack_id, planet_id = int(movement["id"]), int(movement["target_planet_id"])
    lock_planet_for_update(conn, planet_id)
    mode = get_mode(planet_id, defender_id, conn=conn)
    planet = _own_planet(defender_id, planet_id, conn=conn)
    ships = {k: int(v) for k, v in get_planet_ships(planet_id, conn=conn).items() if int(v or 0) > 0}
    if mode == MODE_DEFEND or not planet or not ships:
        return {}
    done = conn.execute(
        "SELECT 1 FROM fleet_evade_events WHERE attack_movement_id = ? LIMIT 1;", (attack_id,)
    ).fetchone()
    if done:
        return {}
    attacker, defender = side_strength_parts(
        movement.get("ships") or {},
        ships,
        get_planet_defense(planet_id, conn=conn),
        attacker_player_id=int(movement["player_id"]),
        defender_player_id=defender_id,
        attacker_planet_id=int(movement["origin_planet_id"]),
        defender_planet_id=planet_id,
        conn=conn,
    )
    if not should_evade(mode, attacker, defender):
        return {}

    plan = plan_start(planet, ships, conn=conn)
    if plan is None:
        return {"evade_failed": {"mode": mode, "reason": FAIL_NO_PLANET}}
    fuel = plan["normal_fuel"] * FUEL_FACTOR[mode]
    paid, have = _pay_fuel(planet, fuel, conn=conn)
    if not paid:
        return {"evade_failed": {"mode": mode, "reason": FAIL_NO_FUEL, "fuel_needed": fuel, "fuel_have": have}}
    ok, reason = deduct_planet_ships(planet_id, ships, conn=conn)
    if not ok:
        raise RuntimeError(f"evade deduct failed: {reason}")
    evade_id = _insert_movement(planet, ships, plan, fuel, conn=conn, now=now)
    conn.execute(
        """
        INSERT INTO fleet_evade_events (
            attack_movement_id, planet_id, player_id, evade_movement_id, mode, created_at
        ) VALUES (?, ?, ?, ?, ?, ?);
        """,
        (attack_id, planet_id, defender_id, evade_id, mode, int(now)),
    )
    return {"evade": {"mode": mode, "ships": ships, "fuel": fuel, "target_coords": plan["target_coords"]}}


def rehome_escaped_fleets(conn, *, planet_id: int, homeworld_id: int) -> None:
    """Before a colony is deleted: escaped fleets belong to the homeworld and simply fly on.

    Deleting a planet deletes every flight that started there (foreign key cascade), so the wipe
    that follows an escape would otherwise destroy the fleet after all.
    """
    from .db import table_exists

    if not table_exists(conn, "fleet_evade_events"):
        return
    conn.execute(
        """
        UPDATE fleet_movements SET origin_planet_id = ?
        WHERE origin_planet_id = ? AND status IN ('outbound', 'returning')
          AND id IN (SELECT evade_movement_id FROM fleet_evade_events);
        """,
        (int(homeworld_id), int(planet_id)),
    )


# --------------------------------------------------------------------------- display


def report_block(evade: Mapping[str, Any], *, perspective: str) -> Dict[str, Any]:
    """Both sides learn that the fleet escaped; only its owner learns where to."""
    return {k: v for k, v in dict(evade).items() if perspective == "defender" or k != "target_coords"}


def report_line(evade: Mapping[str, Any], *, perspective: str, locale: str | None) -> str:
    from .i18n import fmt_int, tr

    count = fmt_int(sum(int(v) for v in (evade.get("ships") or {}).values()))
    if perspective == "defender":
        return tr(
            "fleet_evade_report_defender",
            "Your fleet escaped: %(count)s ships are flying to %(coords)s. Fuel used: %(fuel)s.",
            locale=locale,
            count=count,
            coords=str(evade.get("target_coords") or ""),
            fuel=fmt_int(int(evade.get("fuel") or 0)),
        )
    return tr(
        "fleet_evade_report_attacker",
        "The stationed fleet escaped before the fight: %(count)s ships.",
        locale=locale,
        count=count,
    )


def failed_line(failed: Mapping[str, Any], *, locale: str | None) -> str:
    from .i18n import fmt_int, tr

    if failed.get("reason") == FAIL_NO_PLANET:
        return tr(
            "fleet_evade_report_no_planet",
            "Your fleet could not escape: you have no other planet.",
            locale=locale,
        )
    return tr(
        "fleet_evade_report_no_fuel",
        "Your fleet could not escape: it needed %(need)s fuel, only %(have)s was there.",
        locale=locale,
        need=fmt_int(int(failed.get("fuel_needed") or 0)),
        have=fmt_int(int(failed.get("fuel_have") or 0)),
    )


def catalog() -> Dict[str, Any]:
    return {
        "modes": [
            {
                "key": mode,
                "fuel_factor": FUEL_FACTOR.get(mode),
                "name_key": f"fleet_evade_mode_{mode}",
                "hint_key": f"fleet_evade_hint_{mode}",
            }
            for mode in MODES
        ],
        "rules": {
            "stronger_by_pct": STRONGER_BY_PCT,
            "min_attack_strength_pct": MIN_ATTACK_STRENGTH_PCT,
            "min_attack_damage_pct": MIN_ATTACK_DAMAGE_PCT,
        },
    }


def planet_view(player_id: int, planet_id: int, *, conn) -> Optional[Dict[str, Any]]:
    """Mode of an own planet and what an emergency start of the fleet there would cost right now."""
    from .fleet import get_planet_ships

    planet = _own_planet(player_id, planet_id, conn=conn)
    if not planet:
        return None
    ships = {k: int(v) for k, v in get_planet_ships(int(planet_id), conn=conn).items() if int(v or 0) > 0}
    fuel_have = int(_project_production(planet, conn=conn).get("fuel_cells") or 0)
    plan = plan_start(planet, ships, conn=conn) if ships else None
    no_planet = _nearest_own_planet(planet, conn=conn) is None
    starts = {}
    for mode, factor in FUEL_FACTOR.items():
        cost = plan["normal_fuel"] * factor if plan else None
        starts[mode] = {
            "fuel_cost": cost,
            "enough": bool(plan and fuel_have >= cost),
            "problem": FAIL_NO_PLANET if no_planet else FAIL_NO_FUEL if plan and fuel_have < cost else None,
        }
    return {
        "planet_id": int(planet_id),
        "mode": get_mode(planet_id, player_id, conn=conn),
        "ships": sum(ships.values()),
        "fuel_have": fuel_have,
        "target": {k: plan[k] for k in ("target_planet_id", "target_name", "target_coords", "flight_seconds")}
        if plan
        else None,
        "emergency_start": starts,
    }


def forget_player(conn, player_id: int) -> None:
    from .db import table_exists

    for table in ("planet_fleet_evade", "fleet_evade_events"):
        if table_exists(conn, table):
            conn.execute(f"DELETE FROM {table} WHERE player_id = ?;", (int(player_id),))
