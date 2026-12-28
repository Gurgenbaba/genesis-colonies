"""
Galactic ranking service – single source of truth for scores and ranks.

Score persistence is refreshed live after gameplay mutations (``score_events``) and
periodically by ``ranking_worker`` (10-minute safety net). Gameplay reads ``player_scores`` snapshots only.

Progression score (``total_score``) = buildings + research + fleet + defense + evolution.
Liquid resources remain a separate ``resource_score`` wealth dimension and never increase progression rank.

``destroyed_score`` = lifetime combat prestige — **excluded** from ``total_score``.
``combat_score`` = fleet_score + defense_score (active military).
``military_score`` = combat_score + destroyed_score (display / military tab only).
"""

from __future__ import annotations

import logging
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .db import (
    begin_write_transaction,
    column_exists,
    commit,
    db,
    get_db_backend,
    rollback,
    table_exists,
)

logger = logging.getLogger(__name__)

RANKING_INACTIVE_AFTER_SEC = 3 * 24 * 3600

# player_id -> (timestamp, normalized score dict)
_CACHE: Dict[int, Tuple[float, Dict[str, int]]] = {}
CACHE_TTL_SECONDS: float = 2.0

# Serialize full rank snapshots (SQLite write safety under parallel requests).
_RANKING_LOCK = threading.RLock()



def _safe_int(value: Any, *, default: int = 0) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    if n < 0:
        return 0
    if n > MAX_SCORE:
        return MAX_SCORE
    return n


def _sanitize_scores(scores: Dict[str, Any]) -> Dict[str, int]:
    resources = _safe_int(scores.get("resource_score", scores.get("score_resources", 0)))
    building = _safe_int(scores.get("building_score", scores.get("score_buildings", 0)))
    research = _safe_int(scores.get("research_score", scores.get("score_research", 0)))
    fleet = _safe_int(scores.get("fleet_score", scores.get("score_fleet", 0)))
    defense = _safe_int(scores.get("defense_score", scores.get("score_defense", 0)))
    destroyed = _safe_int(scores.get("destroyed_score", scores.get("score_destroyed", 0)))
    evolution = _safe_int(scores.get("evolution_score", scores.get("score_planet_evolution", 0)))
    from .scoring import compute_combat_score, compute_military_score

    combat = _safe_int(
        scores.get("combat_score", scores.get("score_combat", compute_combat_score(fleet, defense)))
    )
    from .production_formula import endgame_economy_mode

    if endgame_economy_mode() == "active":
        total = _safe_int(building + research + fleet + defense + evolution)
    else:
        total = _safe_int(resources + building + research + fleet + defense + evolution)
    destroyed_raw = _safe_int(scores.get("destroyed_raw", scores.get("score_destroyed_raw", 0)))

    return {
        "total_score": total,
        "resource_score": resources,
        "building_score": building,
        "research_score": research,
        "fleet_score": fleet,
        "defense_score": defense,
        "combat_score": combat,
        "destroyed_score": destroyed,
        "destroyed_raw": destroyed_raw,
        "military_score": compute_military_score(fleet, defense, destroyed),
        "evolution_score": evolution,
    }


def invalidate_player_score_cache(player_id: int) -> None:
    try:
        _CACHE.pop(int(player_id), None)
    except Exception:
        pass


def invalidate_all_score_cache() -> None:
    try:
        _CACHE.clear()
    except Exception:
        pass


def _zero_scores() -> Dict[str, int]:
    return _sanitize_scores({})


def _compute_fleet_score(player_id: int, conn) -> int:
    """Fleet wealth score from hull build costs (canonical resource_score)."""
    from .fleet import get_player_owned_ship_counts
    from .resource_score import score_from_cost_dict
    from .shipyard import _unit_build_cost

    total = 0
    for ship_key, qty in get_player_owned_ship_counts(int(player_id), conn=conn).items():
        count = int(qty or 0)
        if count <= 0:
            continue
        unit = score_from_cost_dict(_unit_build_cost(str(ship_key)))
        if unit <= 0:
            continue
        total += unit * count
    return _safe_int(total)


def _compute_defense_score(player_id: int, conn) -> int:
    """Defense + ground-troop wealth score from unit costs (canonical resource_score)."""
    from .defense_defs import unit_build_cost
    from .models import get_player_defense_counts
    from .resource_score import score_from_cost_dict
    from .troop_defs import troop_score_value
    from .troops import get_player_troop_counts

    total = 0
    for defense_key, qty in get_player_defense_counts(int(player_id), conn=conn).items():
        count = int(qty or 0)
        if count <= 0:
            continue
        unit = score_from_cost_dict(unit_build_cost(str(defense_key)))
        if unit <= 0:
            continue
        total += unit * count
    for troop_key, qty in get_player_troop_counts(int(player_id), conn=conn).items():
        count = int(qty or 0)
        if count <= 0:
            continue
        unit = troop_score_value(str(troop_key))
        if unit <= 0:
            continue
        total += unit * count
    return _safe_int(total)


def _compute_building_score(player_id: int, conn) -> int:
    from .buildings import BUILDING_ORDER
    from .economy_balance import cumulative_upgrade_resource_totals
    from .models import get_planet_buildings, get_planets_by_player
    from .production_formula import endgame_economy_mode
    from .progression_valuation import building_progression_resources_v2
    from .resource_score import score_from_cost_dict

    total_metal = 0
    total_crystal = 0
    total_fuel = 0
    for planet in get_planets_by_player(int(player_id), conn=conn):
        planet_id = int(planet["id"])
        buildings = get_planet_buildings(planet_id, conn=conn)

        nodebuster_profiles = None
        try:
            from .mine_evolution.ruleset import is_nodebuster_ruleset
            if is_nodebuster_ruleset():
                from .mine_evolution.nodebuster import get_profiles_for_planet
                nodebuster_profiles = get_profiles_for_planet(planet_id, conn=conn)
        except Exception:
            nodebuster_profiles = None

        for key in BUILDING_ORDER:
            level = int(buildings.get(key, 0) or 0)
            if nodebuster_profiles is not None:
                try:
                    from .mine_evolution.nodebuster import score_level
                    level = score_level(
                        planet_id,
                        str(key),
                        level,
                        conn=conn,
                        profiles=nodebuster_profiles,
                    )
                except Exception:
                    pass
            if level <= 0:
                continue
            if endgame_economy_mode() == "active":
                m, c, f = building_progression_resources_v2(str(key), level)
                total_metal += int(m)
                total_crystal += int(c)
                total_fuel += int(f)
            else:
                totals = cumulative_upgrade_resource_totals(key, level)
                total_metal += int(totals.get("metal") or 0)
                total_crystal += int(totals.get("crystal") or 0)
                total_fuel += int(totals.get("fuel_cells") or 0)
    return score_from_cost_dict(
        {"metal": total_metal, "crystal": total_crystal, "fuel_cells": total_fuel}
    )


def _compute_research_score(player_id: int, conn) -> int:
    from .models import get_research_levels
    from .production_formula import endgame_economy_mode
    from .progression_valuation import research_progression_resources_v2
    from .research import RESEARCH_TECHS, cumulative_research_resource_totals
    from .resource_score import score_from_cost_dict

    total_metal = 0
    total_crystal = 0
    total_fuel = 0
    levels = get_research_levels(int(player_id), conn=conn)
    for tech_key in RESEARCH_TECHS:
        level = int(levels.get(tech_key, 0) or 0)
        if level <= 0:
            continue
        if endgame_economy_mode() == "active":
            m, c, f = research_progression_resources_v2(str(tech_key), level)
            total_metal += int(m)
            total_crystal += int(c)
            total_fuel += int(f)
        else:
            totals = cumulative_research_resource_totals(tech_key, level)
            total_metal += int(totals.get("metal") or 0)
            total_crystal += int(totals.get("crystal") or 0)
            total_fuel += int(totals.get("fuel_cells") or 0)
    return score_from_cost_dict(
        {"metal": total_metal, "crystal": total_crystal, "fuel_cells": total_fuel}
    )


def _compute_resources_score(player_id: int, conn) -> int:
    from .models import get_planets_by_player
    from .resource_score import score_from_resources

    total_metal = 0
    total_crystal = 0
    total_fuel = 0
    for planet in get_planets_by_player(int(player_id), conn=conn):
        total_metal += int(planet.get("metal") or 0)
        total_crystal += int(planet.get("crystal") or 0)
        total_fuel += int(planet.get("fuel_cells") or 0)
    return score_from_resources(total_metal, total_crystal, total_fuel)


def compute_player_scores(
    player_id: int,
    conn=None,
) -> Dict[str, int]:
    """
    Central score calculation. Returns component scores and total_score as their sum.
    """
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True

    try:
        from .scoring import compute_combat_score, get_destroyed_raw

        resource_score = _compute_resources_score(int(player_id), conn)
        building_score = _compute_building_score(int(player_id), conn)
        research_score = _compute_research_score(int(player_id), conn)
        fleet_score = _compute_fleet_score(int(player_id), conn)
        defense_score = _compute_defense_score(int(player_id), conn)
        destroyed_raw = get_destroyed_raw(int(player_id), conn=conn)
        destroyed_score = _safe_int(destroyed_raw)
        combat_score = compute_combat_score(fleet_score, defense_score)
        evolution_score = 0
        try:
            from .planet_evolution.scoring import compute_player_evolution_score

            evolution_score = compute_player_evolution_score(int(player_id), conn)
        except Exception:
            evolution_score = 0

        return _sanitize_scores(
            {
                "resource_score": resource_score,
                "building_score": building_score,
                "research_score": research_score,
                "fleet_score": fleet_score,
                "defense_score": defense_score,
                "combat_score": combat_score,
                "destroyed_score": destroyed_score,
                "destroyed_raw": destroyed_raw,
                "evolution_score": evolution_score,
            }
        )
    finally:
        if owns_conn:
            conn.close()


def _normalize_db_row(row: Optional[dict]) -> Dict[str, int]:
    if not row:
        return _zero_scores()
    keys = row.keys() if hasattr(row, "keys") else ()
    building = _safe_int(row.get("score_buildings", 0))
    research = _safe_int(row.get("score_research", 0))
    resources = (
        _safe_int(row.get("score_resources", 0)) if "score_resources" in keys else 0
    )
    fleet = _safe_int(row.get("score_fleet", 0)) if "score_fleet" in keys else 0
    defense = _safe_int(row.get("score_defense", 0)) if "score_defense" in keys else 0
    evolution = (
        _safe_int(row.get("score_planet_evolution", 0))
        if "score_planet_evolution" in keys
        else 0
    )
    destroyed = _safe_int(row.get("score_destroyed", 0)) if "score_destroyed" in keys else 0
    combat = _safe_int(row.get("score_combat", 0)) if "score_combat" in keys else 0
    destroyed_raw = (
        _safe_int(row.get("score_destroyed_raw", 0)) if "score_destroyed_raw" in keys else 0
    )
    result = _sanitize_scores(
        {
            "resource_score": resources,
            "building_score": building,
            "research_score": research,
            "fleet_score": fleet,
            "defense_score": defense,
            "combat_score": combat,
            "destroyed_score": destroyed,
            "destroyed_raw": destroyed_raw,
            "evolution_score": evolution,
        }
    )
    return result


def format_scores_for_playercard(normalized: Dict[str, int]) -> Dict[str, int]:
    """Map internal normalized scores to PlayerCard template/API field names."""
    fleet = int(normalized.get("fleet_score", 0) or 0)
    defense = int(normalized.get("defense_score", 0) or 0)
    destroyed = int(normalized.get("destroyed_score", 0) or 0)
    combat = int(normalized.get("combat_score", 0) or 0)
    military = int(normalized.get("military_score", 0) or 0)
    return {
        "score_total": int(normalized.get("total_score", 0) or 0),
        "score_resources": int(normalized.get("resource_score", 0) or 0),
        "score_buildings": int(normalized.get("building_score", 0) or 0),
        "score_research": int(normalized.get("research_score", 0) or 0),
        "score_fleet": fleet,
        "score_defense": defense,
        "score_combat": combat,
        "score_destroyed": destroyed,
        "score_military": military,
        "score_planet_evolution": int(normalized.get("evolution_score", 0) or 0),
        # Backward-compatible aliases (ranking/HUD internals)
        "total_score": int(normalized.get("total_score", 0) or 0),
        "resource_score": int(normalized.get("resource_score", 0) or 0),
        "building_score": int(normalized.get("building_score", 0) or 0),
        "research_score": int(normalized.get("research_score", 0) or 0),
        "fleet_score": fleet,
        "defense_score": defense,
        "combat_score": combat,
        "destroyed_score": destroyed,
        "military_score": military,
        "evolution_score": int(normalized.get("evolution_score", 0) or 0),
    }


def _normalize_payload(data: Optional[dict]) -> Dict[str, int]:
    if not data:
        return _zero_scores()
    if "total_score" in data or "building_score" in data:
        return _sanitize_scores(data)
    return _sanitize_scores(
        {
            "building_score": data.get("score_buildings", 0),
            "research_score": data.get("score_research", 0),
            "fleet_score": data.get("score_fleet", 0),
            "defense_score": data.get("score_defense", 0),
        }
    )


def _total_score_sql(conn) -> str:
    from .production_formula import endgame_economy_mode

    parts = []
    if endgame_economy_mode() != "active" and column_exists(conn, "player_scores", "score_resources"):
        parts.append("COALESCE(ps.score_resources, '0')")
    parts.extend(
        [
            "COALESCE(ps.score_buildings, '0')",
            "COALESCE(ps.score_research, '0')",
        ]
    )
    if column_exists(conn, "player_scores", "score_fleet"):
        parts.append("COALESCE(ps.score_fleet, '0')")
        parts.append("COALESCE(ps.score_defense, '0')")
    if column_exists(conn, "player_scores", "score_planet_evolution"):
        parts.append("COALESCE(ps.score_planet_evolution, '0')")
    return "(" + " + ".join(parts) + ")"


def upsert_player_scores(
    player_id: int,
    scores: Dict[str, int],
    conn=None,
) -> None:
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True

    clean = _sanitize_scores(scores)
    cur = conn.cursor()
    has_extended = column_exists(conn, "player_scores", "score_fleet")
    has_evolution = column_exists(conn, "player_scores", "score_planet_evolution")
    has_combat = column_exists(conn, "player_scores", "score_combat")
    has_resources = column_exists(conn, "player_scores", "score_resources")

    if has_extended and has_evolution and has_combat and has_resources:
        cur.execute(
            """
            INSERT INTO player_scores (
                player_id, score_total, score_resources, score_buildings, score_research,
                score_fleet, score_defense, score_planet_evolution,
                score_destroyed_raw, score_combat, score_destroyed, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, strftime('%s','now'))
            ON CONFLICT(player_id) DO UPDATE SET
                score_total = excluded.score_total,
                score_resources = excluded.score_resources,
                score_buildings = excluded.score_buildings,
                score_research = excluded.score_research,
                score_fleet = excluded.score_fleet,
                score_defense = excluded.score_defense,
                score_planet_evolution = excluded.score_planet_evolution,
                score_destroyed_raw = excluded.score_destroyed_raw,
                score_combat = excluded.score_combat,
                score_destroyed = excluded.score_destroyed,
                updated_at = excluded.updated_at
            """,
            (
                int(player_id),
                clean["total_score"],
                clean["resource_score"],
                clean["building_score"],
                clean["research_score"],
                clean["fleet_score"],
                clean["defense_score"],
                clean["evolution_score"],
                clean.get("destroyed_raw", 0),
                clean["combat_score"],
                clean["destroyed_score"],
            ),
        )
    elif has_extended and has_evolution and has_combat:
        cur.execute(
            """
            INSERT INTO player_scores (
                player_id, score_total, score_buildings, score_research,
                score_fleet, score_defense, score_planet_evolution,
                score_destroyed_raw, score_combat, score_destroyed, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, strftime('%s','now'))
            ON CONFLICT(player_id) DO UPDATE SET
                score_total = excluded.score_total,
                score_buildings = excluded.score_buildings,
                score_research = excluded.score_research,
                score_fleet = excluded.score_fleet,
                score_defense = excluded.score_defense,
                score_planet_evolution = excluded.score_planet_evolution,
                score_destroyed_raw = excluded.score_destroyed_raw,
                score_combat = excluded.score_combat,
                score_destroyed = excluded.score_destroyed,
                updated_at = excluded.updated_at
            """,
            (
                int(player_id),
                clean["total_score"],
                clean["building_score"],
                clean["research_score"],
                clean["fleet_score"],
                clean["defense_score"],
                clean["evolution_score"],
                clean.get("destroyed_raw", 0),
                clean["combat_score"],
                clean["destroyed_score"],
            ),
        )
    elif has_extended and has_evolution:
        cur.execute(
            """
            INSERT INTO player_scores (
                player_id, score_total, score_buildings, score_research,
                score_fleet, score_defense, score_planet_evolution, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, strftime('%s','now'))
            ON CONFLICT(player_id) DO UPDATE SET
                score_total = excluded.score_total,
                score_buildings = excluded.score_buildings,
                score_research = excluded.score_research,
                score_fleet = excluded.score_fleet,
                score_defense = excluded.score_defense,
                score_planet_evolution = excluded.score_planet_evolution,
                updated_at = excluded.updated_at
            """,
            (
                int(player_id),
                clean["total_score"],
                clean["building_score"],
                clean["research_score"],
                clean["fleet_score"],
                clean["defense_score"],
                clean["evolution_score"],
            ),
        )
    elif has_extended:
        cur.execute(
            """
            INSERT INTO player_scores (
                player_id, score_total, score_buildings, score_research,
                score_fleet, score_defense, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, strftime('%s','now'))
            ON CONFLICT(player_id) DO UPDATE SET
                score_total = excluded.score_total,
                score_buildings = excluded.score_buildings,
                score_research = excluded.score_research,
                score_fleet = excluded.score_fleet,
                score_defense = excluded.score_defense,
                updated_at = excluded.updated_at
            """,
            (
                int(player_id),
                clean["total_score"],
                clean["building_score"],
                clean["research_score"],
                clean["fleet_score"],
                clean["defense_score"],
            ),
        )
    else:
        cur.execute(
            """
            INSERT INTO player_scores (player_id, score_total, score_buildings, score_research, updated_at)
            VALUES (?, ?, ?, ?, strftime('%s','now'))
            ON CONFLICT(player_id) DO UPDATE SET
                score_total = excluded.score_total,
                score_buildings = excluded.score_buildings,
                score_research = excluded.score_research,
                updated_at = excluded.updated_at
            """,
            (
                int(player_id),
                clean["total_score"],
                clean["building_score"],
                clean["research_score"],
            ),
        )

    if owns_conn:
        conn.commit()
        conn.close()


def refresh_player_score(player_id: int, conn=None) -> Dict[str, int]:
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True

    try:
        scores = compute_player_scores(int(player_id), conn=conn)
        upsert_player_scores(int(player_id), scores, conn=conn, keep_kills=True)
        invalidate_player_score_cache(int(player_id))
        return scores
    finally:
        if owns_conn:
            conn.close()


def repair_player_score_totals(player_id: int, conn=None) -> bool:
    """
    Fix legacy score_total (e.g. old weighted formula) without recomputing components.
    Returns True if a row was repaired.
    """
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True

    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM player_scores WHERE player_id = ?", (int(player_id),))
        row = cur.fetchone()
        if not row:
            return False
        row_dict = dict(row)
        keys = row_dict.keys() if hasattr(row_dict, "keys") else ()
        building = _safe_int(row_dict.get("score_buildings", 0))
        research = _safe_int(row_dict.get("score_research", 0))
        resources = (
            _safe_int(row_dict.get("score_resources", 0)) if "score_resources" in keys else 0
        )
        fleet = _safe_int(row_dict.get("score_fleet", 0)) if "score_fleet" in keys else 0
        defense = _safe_int(row_dict.get("score_defense", 0)) if "score_defense" in keys else 0
        evolution = (
            _safe_int(row_dict.get("score_planet_evolution", 0))
            if "score_planet_evolution" in keys
            else 0
        )
        destroyed_raw = (
            _safe_int(row_dict.get("score_destroyed_raw", 0))
            if "score_destroyed_raw" in keys
            else 0
        )
        from .scoring import compute_combat_score

        combat = compute_combat_score(fleet, defense)
        destroyed_score = _safe_int(destroyed_raw)
        computed = _sanitize_scores(
            {
                "resource_score": resources,
                "building_score": building,
                "research_score": research,
                "fleet_score": fleet,
                "defense_score": defense,
                "combat_score": combat,
                "destroyed_score": destroyed_score,
                "destroyed_raw": destroyed_raw,
                "evolution_score": evolution,
            }
        )
        stored_total = _safe_int(row["score_total"])
        if stored_total == computed["total_score"]:
            return False
        upsert_player_scores(int(player_id), computed, conn=conn, keep_kills=True)
        if owns_conn:
            conn.commit()
        return True
    finally:
        if owns_conn:
            conn.close()


def on_player_score_changed(player_id: int, conn=None) -> Dict[str, int]:
    """
    Legacy gameplay hook — no live score recompute (ranking worker every 10 min).

    Invalidates in-process cache only; returns last persisted snapshot.
    Admin / worker use ``recompute_and_upsert_score`` or ``recalculate_all_rankings``.
    """
    invalidate_player_score_cache(int(player_id))
    return read_player_scores(int(player_id), conn=conn)


def _ensure_score_rows(conn) -> int:
    cur = conn.cursor()
    now = int(time.time())
    cur.execute(
        """
        INSERT INTO player_scores (player_id, score_total, score_buildings, score_research, updated_at)
        SELECT p.id, 0, 0, 0, ?
        FROM players p
        WHERE NOT EXISTS (SELECT 1 FROM player_scores s WHERE s.player_id = p.id)
        """,
        (now,),
    )
    return int(cur.rowcount or 0)


def ensure_player_score_row(player_id: int, conn=None) -> None:
    """Ensure a single player has a zeroed player_scores row (e.g. after registration)."""
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO player_scores (player_id, score_total, score_buildings, score_research, updated_at)
            VALUES (?, '0', '0', '0', ?)
            ON CONFLICT(player_id) DO NOTHING;
            """,
            (int(player_id), int(time.time())),
        )
        if owns_conn:
            conn.commit()
    finally:
        if owns_conn:
            conn.close()


def _resources_score_select(conn) -> str:
    if column_exists(conn, "player_scores", "score_resources"):
        return "COALESCE(ps.score_resources, '0') AS score_resources"
    return "0 AS score_resources"


def _fleet_defense_select(conn) -> str:
    if column_exists(conn, "player_scores", "score_fleet"):
        return "COALESCE(ps.score_fleet, '0') AS score_fleet, COALESCE(ps.score_defense, '0') AS score_defense"
    return "0 AS score_fleet, 0 AS score_defense"


def _evolution_score_select(conn) -> str:
    if column_exists(conn, "player_scores", "score_planet_evolution"):
        return "COALESCE(ps.score_planet_evolution, '0') AS score_planet_evolution"
    return "0 AS score_planet_evolution"


def _vacation_mode_select(conn) -> str:
    if column_exists(conn, "players", "vacation_mode_active"):
        return "COALESCE(p.vacation_mode_active, 0) AS vacation_mode_active"
    return "0 AS vacation_mode_active"


def _last_seen_select(conn) -> str:
    if column_exists(conn, "players", "last_seen"):
        from .presence_store import effective_last_seen_scalar_sql

        return f"{effective_last_seen_scalar_sql(player_alias='p')} AS last_seen"
    return "0 AS last_seen"


def ranking_inactive_from_last_seen(last_seen: int, *, now: Optional[int] = None) -> bool:
    """True when player has no recent activity (3+ days since last_seen)."""
    seen = int(last_seen or 0)
    if seen <= 0:
        return True
    now_i = int(now if now is not None else time.time())
    return (now_i - seen) >= RANKING_INACTIVE_AFTER_SEC


def is_player_inactive(
    player_row: Any,
    *,
    now: Optional[int] = None,
) -> bool:
    """True when player row has no recent activity (ranking/galaxy inactive threshold)."""
    if player_row is None:
        return True
    if isinstance(player_row, (int, float)):
        last_seen = int(player_row)
    elif isinstance(player_row, dict):
        last_seen = int(player_row.get("last_seen") or 0)
    else:
        last_seen = int(getattr(player_row, "last_seen", 0) or 0)
    return ranking_inactive_from_last_seen(last_seen, now=now)


def is_player_id_inactive(player_id: int, *, conn, now: Optional[int] = None) -> bool:
    """Server-side inactive check using backend-appropriate canonical presence."""
    from .presence_store import get_effective_last_seen

    last_seen = get_effective_last_seen(conn, int(player_id))
    return ranking_inactive_from_last_seen(last_seen, now=now)


def player_last_seen_by_ids(
    player_ids: Sequence[int],
    *,
    conn,
) -> Dict[int, int]:
    """Batch read backend-appropriate effective presence (missing ids → 0)."""
    from .presence_store import get_effective_last_seen_by_ids

    return get_effective_last_seen_by_ids(conn, player_ids)


def inactive_player_ids(
    player_ids: Sequence[int],
    *,
    conn,
    now: Optional[int] = None,
) -> Set[int]:
    """Ids whose ``last_seen`` is past the ranking inactive threshold (bulk)."""
    seen = player_last_seen_by_ids(player_ids, conn=conn)
    return {
        pid
        for pid, last_seen in seen.items()
        if ranking_inactive_from_last_seen(last_seen, now=now)
    }


def _combat_ranking_select(conn) -> str:
    if column_exists(conn, "player_scores", "score_combat"):
        return (
            "COALESCE(ps.score_combat, '0') AS score_combat, "
            "COALESCE(ps.score_destroyed, '0') AS score_destroyed"
        )
    return "0 AS score_combat, 0 AS score_destroyed"


def _fetch_all_score_rows(conn) -> List[Dict[str, Any]]:
    _ensure_score_rows(conn)
    cur = conn.cursor()
    extra = _fleet_defense_select(conn)
    resources_sel = _resources_score_select(conn)
    evo = _evolution_score_select(conn)
    combat_sel = _combat_ranking_select(conn)
    cur.execute(
        f"""
        SELECT
            p.id AS player_id,
            p.name AS commander_name,
            COALESCE(ps.score_total, '0') AS score_total,
            {resources_sel},
            COALESCE(ps.score_buildings, '0') AS score_buildings,
            COALESCE(ps.score_research, '0') AS score_research,
            {extra},
            {evo},
            {combat_sel}
        FROM players p
        LEFT JOIN player_scores ps ON ps.player_id = p.id
        ORDER BY p.id ASC
        """
    )
    rows = []
    for r in cur.fetchall():
        d = dict(r)
        scores = _normalize_db_row(d)
        rows.append(
            {
                "player_id": int(d["player_id"]),
                "commander_name": d.get("commander_name") or "—",
                **scores,
            }
        )
    return rows



def _recalculate_ranks_postgres_set_based(conn) -> int:
    """Rewrite all current rank columns with one PostgreSQL UPDATE.

    ``player_scores.score_*`` are decimal TEXT for arbitrary-precision score
    semantics. PostgreSQL NUMERIC preserves those values exactly while window
    functions eliminate the previous one-UPDATE-per-player round trips.

    Ordering intentionally mirrors the mature Python ranking path exactly.
    """
    _ensure_score_rows(conn)
    cur = conn.cursor()
    # GC-COMBAT-ONCE-001: the UPDATE below visits the rows in join order; a fight locks two of them
    # by ascending player id. Take them all in that order first.
    cur.execute("SELECT player_id FROM player_scores ORDER BY player_id FOR NO KEY UPDATE;")
    cur.execute(
        """
        WITH scored AS (
            SELECT
                p.id AS player_id,
                GREATEST(CAST(COALESCE(ps.score_buildings, '0') AS NUMERIC), 0) AS building_score,
                GREATEST(CAST(COALESCE(ps.score_research, '0') AS NUMERIC), 0) AS research_score,
                GREATEST(CAST(COALESCE(ps.score_fleet, '0') AS NUMERIC), 0) AS fleet_score,
                GREATEST(CAST(COALESCE(ps.score_defense, '0') AS NUMERIC), 0) AS defense_score,
                GREATEST(CAST(COALESCE(ps.score_planet_evolution, '0') AS NUMERIC), 0) AS evolution_score,
                GREATEST(CAST(COALESCE(ps.score_combat, '0') AS NUMERIC), 0) AS combat_score,
                GREATEST(CAST(COALESCE(ps.score_destroyed, '0') AS NUMERIC), 0) AS destroyed_score
            FROM players p
            INNER JOIN player_scores ps ON ps.player_id = p.id
        ),
        effective AS (
            SELECT
                player_id,
                building_score,
                research_score,
                fleet_score,
                combat_score,
                destroyed_score,
                (building_score + research_score + fleet_score + defense_score + evolution_score) AS total_score,
                (fleet_score + defense_score + destroyed_score) AS military_score
            FROM scored
        ),
        ranked AS (
            SELECT
                player_id,
                CAST(ROW_NUMBER() OVER (
                    ORDER BY total_score DESC, building_score DESC, research_score DESC, player_id ASC
                ) AS INTEGER) AS rank_total,
                CAST(ROW_NUMBER() OVER (
                    ORDER BY building_score DESC, research_score DESC, player_id ASC
                ) AS INTEGER) AS rank_building,
                CAST(ROW_NUMBER() OVER (
                    ORDER BY research_score DESC, building_score DESC, player_id ASC
                ) AS INTEGER) AS rank_research,
                CAST(ROW_NUMBER() OVER (
                    ORDER BY fleet_score DESC, building_score DESC, player_id ASC
                ) AS INTEGER) AS rank_fleet,
                CAST(ROW_NUMBER() OVER (
                    ORDER BY combat_score DESC, fleet_score DESC, player_id ASC
                ) AS INTEGER) AS rank_combat,
                CAST(ROW_NUMBER() OVER (
                    ORDER BY destroyed_score DESC, fleet_score DESC, player_id ASC
                ) AS INTEGER) AS rank_destroyed,
                CAST(ROW_NUMBER() OVER (
                    ORDER BY military_score DESC, fleet_score DESC, player_id ASC
                ) AS INTEGER) AS rank_military
            FROM effective
        )
        UPDATE player_scores ps
        SET
            rank_total = ranked.rank_total,
            rank_building = ranked.rank_building,
            rank_research = ranked.rank_research,
            rank_fleet = ranked.rank_fleet,
            rank_combat = ranked.rank_combat,
            rank_destroyed = ranked.rank_destroyed,
            rank_military = ranked.rank_military
        FROM ranked
        WHERE ps.player_id = ranked.player_id;
        """
    )
    return max(0, int(cur.rowcount or 0))

def recalculate_ranks(conn=None) -> int:
    """Assign rank_total / rank_building / rank_research from current score columns (atomic)."""
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True

    if not column_exists(conn, "player_scores", "rank_total"):
        if owns_conn:
            conn.close()
        return 0

    def _apply() -> int:
        has_rank_fleet = column_exists(conn, "player_scores", "rank_fleet")
        has_rank_combat = column_exists(conn, "player_scores", "rank_combat")
        if get_db_backend() == "postgres" and has_rank_combat:
            return _recalculate_ranks_postgres_set_based(conn)

        rows = _fetch_all_score_rows(conn)
        total_sorted = sorted(
            rows,
            key=lambda r: (
                -r["total_score"],
                -r["building_score"],
                -r["research_score"],
                r["player_id"],
            ),
        )
        building_sorted = sorted(
            rows,
            key=lambda r: (-r["building_score"], -r["research_score"], r["player_id"]),
        )
        research_sorted = sorted(
            rows,
            key=lambda r: (-r["research_score"], -r["building_score"], r["player_id"]),
        )
        fleet_sorted = sorted(
            rows,
            key=lambda r: (-r["fleet_score"], -r["building_score"], r["player_id"]),
        )
        combat_sorted = sorted(
            rows,
            key=lambda r: (-r.get("combat_score", 0), -r["fleet_score"], r["player_id"]),
        )
        destroyed_sorted = sorted(
            rows,
            key=lambda r: (-r.get("destroyed_score", 0), -r["fleet_score"], r["player_id"]),
        )
        military_sorted = sorted(
            rows,
            key=lambda r: (-r.get("military_score", 0), -r["fleet_score"], r["player_id"]),
        )

        rank_total_map = {r["player_id"]: idx for idx, r in enumerate(total_sorted, start=1)}
        rank_building_map = {r["player_id"]: idx for idx, r in enumerate(building_sorted, start=1)}
        rank_research_map = {r["player_id"]: idx for idx, r in enumerate(research_sorted, start=1)}
        rank_fleet_map = {r["player_id"]: idx for idx, r in enumerate(fleet_sorted, start=1)}
        rank_combat_map = {r["player_id"]: idx for idx, r in enumerate(combat_sorted, start=1)}
        rank_destroyed_map = {r["player_id"]: idx for idx, r in enumerate(destroyed_sorted, start=1)}
        rank_military_map = {r["player_id"]: idx for idx, r in enumerate(military_sorted, start=1)}

        cur = conn.cursor()
        for row in rows:
            pid = row["player_id"]
            if has_rank_combat:
                cur.execute(
                    """
                    UPDATE player_scores
                    SET rank_total = ?, rank_building = ?, rank_research = ?, rank_fleet = ?,
                        rank_combat = ?, rank_destroyed = ?, rank_military = ?
                    WHERE player_id = ?
                    """,
                    (
                        rank_total_map.get(pid),
                        rank_building_map.get(pid),
                        rank_research_map.get(pid),
                        rank_fleet_map.get(pid),
                        rank_combat_map.get(pid),
                        rank_destroyed_map.get(pid),
                        rank_military_map.get(pid),
                        pid,
                    ),
                )
            elif has_rank_fleet:
                cur.execute(
                    """
                    UPDATE player_scores
                    SET rank_total = ?, rank_building = ?, rank_research = ?, rank_fleet = ?
                    WHERE player_id = ?
                    """,
                    (
                        rank_total_map.get(pid),
                        rank_building_map.get(pid),
                        rank_research_map.get(pid),
                        rank_fleet_map.get(pid),
                        pid,
                    ),
                )
            else:
                cur.execute(
                    """
                    UPDATE player_scores
                    SET rank_total = ?, rank_building = ?, rank_research = ?
                    WHERE player_id = ?
                    """,
                    (
                        rank_total_map.get(pid),
                        rank_building_map.get(pid),
                        rank_research_map.get(pid),
                        pid,
                    ),
                )
        return len(rows)

    try:
        with _RANKING_LOCK:
            if owns_conn:
                begin_write_transaction(conn)
            count = _apply()
            if owns_conn:
                commit(conn)
            return count
    except Exception:
        if owns_conn:
            rollback(conn)
        raise
    finally:
        if owns_conn:
            conn.close()


def recalculate_all_rankings(
    *,
    refresh_scores: bool = True,
    conn=None,
) -> Dict[str, Any]:
    """
    Recompute all player scores (optional) and refresh rank columns.
    Admin/debug entry point; cron-ready.
    """
    started = time.perf_counter()
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True

    errors: List[str] = []
    players_updated = 0

    try:
        with _RANKING_LOCK:
            if owns_conn:
                begin_write_transaction(conn)

            _ensure_score_rows(conn)
            cur = conn.cursor()
            cur.execute("SELECT id FROM players ORDER BY id ASC")
            player_ids = [int(r[0]) for r in cur.fetchall()]

            if refresh_scores:
                for pid in player_ids:
                    try:
                        refresh_player_score(pid, conn=conn)
                        players_updated += 1
                    except Exception as exc:
                        errors.append(f"player {pid}: {exc}")
                        logger.exception("ranking refresh failed for player %s", pid)
            else:
                for pid in player_ids:
                    try:
                        if repair_player_score_totals(pid, conn=conn):
                            players_updated += 1
                    except Exception as exc:
                        errors.append(f"player {pid}: {exc}")

            rank_count = recalculate_ranks(conn=conn)
            invalidate_all_score_cache()

            if owns_conn:
                commit(conn)

        duration_ms = int((time.perf_counter() - started) * 1000)
        result = {
            "ok": len(errors) == 0,
            "players_updated": players_updated,
            "ranks_assigned": rank_count,
            "duration_ms": duration_ms,
            "errors": errors,
        }
        logger.info(
            "recalculate_all_rankings: players=%s ranks=%s duration_ms=%s errors=%s",
            players_updated,
            rank_count,
            duration_ms,
            len(errors),
        )
        return result
    except Exception as exc:
        if owns_conn:
            try:
                rollback(conn)
            except Exception:
                pass
        logger.exception("recalculate_all_rankings failed")
        return {
            "ok": False,
            "players_updated": players_updated,
            "ranks_assigned": 0,
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "errors": [str(exc)],
        }
    finally:
        if owns_conn:
            conn.close()


def backfill_player_score_rows(conn=None) -> int:
    """
    Idempotent INSERT for players missing player_scores rows.
    Call from migrations, init_db, registration — never from ranking GET / player-card GET.
    """
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        inserted = _ensure_score_rows(conn)
        if owns_conn:
            conn.commit()
        return inserted
    finally:
        if owns_conn:
            conn.close()


def ensure_ranking_snapshot(
    conn=None,
    *,
    current_player_id: Optional[int] = None,
    write: bool = False,
) -> None:
    """
    Legacy name — ranking GET must stay read-only (write=False, default).

    write=True: admin/cron maintenance (seed rows, recalc missing ranks, optional repair).
    """
    if not write:
        return

    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True

    try:
        _ensure_score_rows(conn)
        if owns_conn:
            conn.commit()
        if column_exists(conn, "player_scores", "rank_total"):
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM player_scores WHERE rank_total IS NULL")
            missing = int(cur.fetchone()[0])
            if missing > 0:
                recalculate_ranks(conn=conn)
        if current_player_id is not None:
            repair_player_score_totals(int(current_player_id), conn=conn)
        if owns_conn:
            conn.commit()
    finally:
        if owns_conn:
            conn.close()


def get_player_score_row(player_id: int, conn=None) -> Optional[Dict[str, Any]]:
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    cur = conn.cursor()
    cur.execute("SELECT * FROM player_scores WHERE player_id = ?", (int(player_id),))
    row = cur.fetchone()
    if owns_conn:
        conn.close()
    return dict(row) if row else None


def player_score_totals_by_ids(
    player_ids: Sequence[int],
    *,
    conn,
) -> Dict[int, int]:
    """Batch read ``score_total`` from ``player_scores`` (missing ids → 0)."""
    ids = sorted({int(p) for p in player_ids if int(p) > 0})
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    cur = conn.cursor()
    cur.execute(
        f"SELECT player_id, score_total FROM player_scores WHERE player_id IN ({placeholders});",
        tuple(ids),
    )
    out = {pid: 0 for pid in ids}
    for row in cur.fetchall():
        out[int(row["player_id"])] = max(0, int(row["score_total"] or 0))
    return out


def get_player_score_cached(
    player_id: int,
    force_recompute: bool = False,
    *,
    read_only: bool = False,
    conn=None,
) -> Dict[str, int]:
    """
    Cached score read for HUD/header. Keys: total, buildings, research (+ fleet/defense when present).
    """
    if not player_id:
        return {
            "total": 0,
            "resources": 0,
            "buildings": 0,
            "research": 0,
            "fleet": 0,
            "defense": 0,
            "combat": 0,
            "destroyed": 0,
            "military": 0,
            "evolution": 0,
        }

    pid = int(player_id)
    now = time.time()

    def _to_legacy(s: Dict[str, int]) -> Dict[str, int]:
        return {
            "total": int(s.get("total_score", 0)),
            "resources": int(s.get("resource_score", 0)),
            "buildings": int(s.get("building_score", 0)),
            "research": int(s.get("research_score", 0)),
            "fleet": int(s.get("fleet_score", 0)),
            "defense": int(s.get("defense_score", 0)),
            "combat": int(s.get("combat_score", 0)),
            "destroyed": int(s.get("destroyed_score", 0)),
            "military": int(s.get("military_score", 0)),
            "evolution": int(s.get("evolution_score", 0)),
        }

    if force_recompute:
        invalidate_player_score_cache(pid)
        out = _to_legacy(refresh_player_score(pid, conn=conn))
        _CACHE[pid] = (now, out)
        return out

    cached = _CACHE.get(pid)
    if cached:
        ts, data = cached
        if (now - ts) <= CACHE_TTL_SECONDS:
            return data

    row = get_player_score_row(pid, conn=conn)
    if not row:
        out = _to_legacy(_zero_scores())
    else:
        out = _to_legacy(_normalize_db_row(row))

    _CACHE[pid] = (now, out)
    return out


def _ranking_social_select_and_join(conn) -> Tuple[str, str]:
    """Extra SELECT columns + JOIN clauses for player cards and alliances (single query)."""
    select_parts: List[str] = []
    join_parts: List[str] = []

    if table_exists(conn, "player_cards"):
        select_parts.extend(
            [
                "pc.avatar_url AS card_avatar_url",
                "COALESCE(pc.updated_at, 0) AS card_updated_at",
                "pc.title AS card_title",
                "pc.theme AS card_theme",
                "COALESCE(pc.is_public, 1) AS card_is_public",
                "pc.selected_badge_1 AS card_badge_1",
                "pc.selected_badge_2 AS card_badge_2",
                "pc.selected_badge_3 AS card_badge_3",
            ]
        )
        if column_exists(conn, "player_cards", "name_style"):
            select_parts.append("COALESCE(pc.name_style, 'none') AS card_name_style")
        else:
            select_parts.append("'none' AS card_name_style")
        join_parts.append("LEFT JOIN player_cards pc ON pc.player_id = p.id")
        if table_exists(conn, "player_card_badges"):
            select_parts.extend(
                [
                    "b1.badge_key AS badge1_badge_key",
                    "b1.rarity AS badge1_rarity",
                    "b1.name_i18n_key AS badge1_key",
                    "b2.badge_key AS badge2_badge_key",
                    "b2.rarity AS badge2_rarity",
                    "b2.name_i18n_key AS badge2_key",
                    "b3.badge_key AS badge3_badge_key",
                    "b3.rarity AS badge3_rarity",
                    "b3.name_i18n_key AS badge3_key",
                ]
            )
            join_parts.extend(
                [
                    "LEFT JOIN player_card_badges b1 ON b1.id = pc.selected_badge_1 AND b1.is_active = 1",
                    "LEFT JOIN player_card_badges b2 ON b2.id = pc.selected_badge_2 AND b2.is_active = 1",
                    "LEFT JOIN player_card_badges b3 ON b3.id = pc.selected_badge_3 AND b3.is_active = 1",
                ]
            )
        else:
            select_parts.extend(
                [
                    "NULL AS badge1_badge_key", "NULL AS badge1_rarity", "NULL AS badge1_key",
                    "NULL AS badge2_badge_key", "NULL AS badge2_rarity", "NULL AS badge2_key",
                    "NULL AS badge3_badge_key", "NULL AS badge3_rarity", "NULL AS badge3_key",
                ]
            )
    else:
        select_parts.extend(
            [
                "NULL AS card_avatar_url",
                "NULL AS card_title",
                "NULL AS card_theme",
                "1 AS card_is_public",
                "'none' AS card_name_style",
                "NULL AS card_badge_1",
                "NULL AS card_badge_2",
                "NULL AS card_badge_3",
                "NULL AS badge1_badge_key", "NULL AS badge1_rarity", "NULL AS badge1_key",
                "NULL AS badge2_badge_key", "NULL AS badge2_rarity", "NULL AS badge2_key",
                "NULL AS badge3_badge_key", "NULL AS badge3_rarity", "NULL AS badge3_key",
            ]
        )

    if table_exists(conn, "alliance_members") and table_exists(conn, "alliances"):
        select_parts.extend(
            [
                "a.id AS alliance_id",
                "a.tag AS alliance_tag",
                "a.name AS alliance_name",
            ]
        )
        join_parts.extend(
            [
                """LEFT JOIN (
                    SELECT player_id, MIN(alliance_id) AS alliance_id
                    FROM alliance_members
                    GROUP BY player_id
                ) am ON am.player_id = p.id""",
                "LEFT JOIN alliances a ON a.id = am.alliance_id",
            ]
        )
    else:
        select_parts.extend(
            [
                "NULL AS alliance_id",
                "NULL AS alliance_tag",
                "NULL AS alliance_name",
            ]
        )

    return ",\n            ".join(select_parts), "\n        ".join(join_parts)


def _avatar_initial_from_name(name: Any) -> str:
    from .player_display import commander_display_name

    label = commander_display_name(str(name or ""))
    if not label:
        return "?"
    return label[0].upper()


def _badge_from_row(raw: Dict[str, Any], slot: int) -> Optional[Dict[str, str]]:
    badge_key = raw.get(f"badge{slot}_badge_key")
    name_key = raw.get(f"badge{slot}_key")
    if not badge_key and not name_key:
        return None
    from .playercard import badge_image_static_path

    key = str(badge_key or "")
    return {
        "badge_key": key,
        "image_url": badge_image_static_path(key) if key else "",
        "rarity": str(raw.get(f"badge{slot}_rarity") or "common"),
        "name_key": str(name_key or ""),
    }


def enrich_ranking_social_fields(raw: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize player-card and alliance fields for ranking API / templates.
    Avatar URL is only exposed when the profile is public and passes validation.
    """
    from .playercard import resolve_avatar_display, sanitize_text_field, validate_theme, TITLE_MAX, validate_name_style

    from .player_display import commander_display_name, commander_lookup_name

    lookup = commander_lookup_name(raw.get("commander_name"))
    name = commander_display_name(lookup)
    initial = _avatar_initial_from_name(lookup)
    pub_raw = raw.get("card_is_public")
    is_public = bool(int(pub_raw)) if pub_raw is not None else True
    card_updated_at = int(raw.get("card_updated_at") or 0)

    avatar_url = ""
    show_avatar = False
    if is_public:
        raw_url = str(raw.get("card_avatar_url") or "").strip()
        if raw_url:
            try:
                pid = int(raw.get("player_id") or 0)
            except (TypeError, ValueError):
                pid = 0
            avatar_url, show_avatar = resolve_avatar_display(
                raw_url,
                card_updated_at,
                player_id=pid if pid > 0 else None,
            )

    title = sanitize_text_field(raw.get("card_title"), TITLE_MAX) if is_public else ""
    theme = validate_theme(raw.get("card_theme")) if raw.get("card_theme") is not None else "cyan"
    # Name style is a social status signal — always exposed (even if card is private).
    name_style = validate_name_style(raw.get("card_name_style"))

    alliance_id: Optional[int] = None
    try:
        if raw.get("alliance_id") is not None:
            alliance_id = int(raw["alliance_id"])
            if alliance_id <= 0:
                alliance_id = None
    except (TypeError, ValueError):
        alliance_id = None

    alliance_tag = str(raw.get("alliance_tag") or "").strip() if alliance_id else ""
    alliance_name = str(raw.get("alliance_name") or "").strip() if alliance_id else ""

    badges: List[Dict[str, str]] = []
    if is_public:
        for slot in (1, 2, 3):
            badge = _badge_from_row(raw, slot)
            if badge:
                badges.append(badge)

    return {
        "avatar_url": avatar_url,
        "avatar_initial": initial,
        "show_avatar": show_avatar,
        "title": title,
        "theme": theme,
        "name_style": name_style,
        "profile_is_public": is_public,
        "alliance_id": alliance_id,
        "alliance_tag": alliance_tag,
        "alliance_name": alliance_name,
        "badges": badges,
    }


def _world_boss_damage_select(conn) -> str:
    """Lifetime World Boss damage — ranking dimension, not wealth score."""
    if not table_exists(conn, "world_boss_contributions"):
        return "0 AS world_boss_damage"
    return """COALESCE((
        SELECT SUM(c.damage) FROM world_boss_contributions c WHERE c.player_id = p.id
    ), 0) AS world_boss_damage"""


def get_player_world_boss_damage(player_id: int, conn=None) -> int:
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        if not table_exists(conn, "world_boss_contributions"):
            return 0
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COALESCE(SUM(damage), 0) AS d
            FROM world_boss_contributions
            WHERE player_id = ?
            """,
            (int(player_id),),
        )
        row = cur.fetchone()
        return _safe_int(row["d"] if row else 0)
    finally:
        if owns_conn:
            conn.close()


def get_sorted_alliance_ranking_entries(
    limit: int = 100,
    offset: int = 0,
    conn=None,
) -> List[Dict[str, Any]]:
    """
    Alliance ranking by sum of member player wealth scores (total_score).
    Distinct from alliance_xp progression.
    """
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        if not (
            table_exists(conn, "alliances")
            and table_exists(conn, "alliance_members")
            and table_exists(conn, "player_scores")
        ):
            return []
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                a.id AS alliance_id,
                a.tag AS alliance_tag,
                a.name AS alliance_name,
                COUNT(am.player_id) AS member_count,
                COALESCE(SUM(CAST(COALESCE(ps.score_total, '0') AS NUMERIC)), 0) AS alliance_score
            FROM alliances a
            INNER JOIN alliance_members am ON am.alliance_id = a.id
            LEFT JOIN player_scores ps ON ps.player_id = am.player_id
            GROUP BY a.id
            ORDER BY alliance_score DESC, a.id ASC
            LIMIT ? OFFSET ?
            """,
            (int(limit), int(offset)),
        )
        rows = cur.fetchall()
        out: List[Dict[str, Any]] = []
        base_rank = int(offset)
        for idx, raw in enumerate(rows, start=1):
            d = dict(raw)
            out.append(
                {
                    "rank": base_rank + idx,
                    "alliance_id": int(d["alliance_id"]),
                    "alliance_tag": str(d.get("alliance_tag") or "").strip(),
                    "alliance_name": str(d.get("alliance_name") or "").strip(),
                    "member_count": int(d.get("member_count") or 0),
                    "alliance_score": _safe_int(d.get("alliance_score")),
                    "is_current_alliance": False,
                }
            )
        return out
    finally:
        if owns_conn:
            conn.close()


def get_player_alliance_ranking_snapshot(
    player_id: int,
    conn=None,
) -> Dict[str, Any]:
    """Current player's alliance rank + points (member score sum), or empty if none."""
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        empty = {
            "alliance_id": None,
            "alliance_tag": "",
            "alliance_name": "",
            "alliance_score": 0,
            "alliance_rank": None,
            "total_alliances": 0,
            "member_count": 0,
        }
        if not (
            table_exists(conn, "alliances")
            and table_exists(conn, "alliance_members")
            and table_exists(conn, "player_scores")
        ):
            return empty
        cur = conn.cursor()
        cur.execute(
            """
            SELECT a.id AS alliance_id, a.tag AS alliance_tag, a.name AS alliance_name
            FROM alliance_members am
            INNER JOIN alliances a ON a.id = am.alliance_id
            WHERE am.player_id = ?
            LIMIT 1
            """,
            (int(player_id),),
        )
        mine = cur.fetchone()
        cur.execute("SELECT COUNT(*) AS cnt FROM alliances")
        total_alliances = int(cur.fetchone()["cnt"])
        if not mine:
            return {**empty, "total_alliances": total_alliances}
        aid = int(mine["alliance_id"])
        cur.execute(
            """
            SELECT
                COUNT(am.player_id) AS member_count,
                COALESCE(SUM(CAST(COALESCE(ps.score_total, '0') AS NUMERIC)), 0) AS alliance_score
            FROM alliance_members am
            LEFT JOIN player_scores ps ON ps.player_id = am.player_id
            WHERE am.alliance_id = ?
            """,
            (aid,),
        )
        agg = cur.fetchone()
        my_score = _safe_int(agg["alliance_score"] if agg else 0)
        member_count = int(agg["member_count"] if agg else 0)
        cur.execute(
            """
            SELECT COUNT(*) AS better
            FROM (
                SELECT
                    a.id AS alliance_id,
                    COALESCE(SUM(CAST(COALESCE(ps.score_total, '0') AS NUMERIC)), 0) AS alliance_score
                FROM alliances a
                INNER JOIN alliance_members am ON am.alliance_id = a.id
                LEFT JOIN player_scores ps ON ps.player_id = am.player_id
                GROUP BY a.id
            ) ranked
            WHERE ranked.alliance_score > ?
               OR (ranked.alliance_score = ? AND ranked.alliance_id < ?)
            """,
            (my_score, my_score, aid),
        )
        better = int(cur.fetchone()["better"])
        return {
            "alliance_id": aid,
            "alliance_tag": str(mine["alliance_tag"] or "").strip(),
            "alliance_name": str(mine["alliance_name"] or "").strip(),
            "alliance_score": my_score,
            "alliance_rank": better + 1,
            "total_alliances": total_alliances,
            "member_count": member_count,
        }
    finally:
        if owns_conn:
            conn.close()


def _get_sorted_ranking_entries_enriched_sql(
    limit: int = 100,
    offset: int = 0,
    conn=None,
) -> List[Dict[str, Any]]:
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True

    cur = conn.cursor()
    extra = _fleet_defense_select(conn)
    resources_sel = _resources_score_select(conn)
    evo = _evolution_score_select(conn)
    combat_sel = _combat_ranking_select(conn)
    vacation_sel = _vacation_mode_select(conn)
    last_seen_sel = _last_seen_select(conn)
    wb_sel = _world_boss_damage_select(conn)
    total_expr = _total_score_sql(conn)
    social_select, social_join = _ranking_social_select_and_join(conn)
    pirate_filter_sql = ""
    pirate_filter_params: tuple[str, ...] = ()
    try:
        from .pirates.accounts import PIRATE_BOT_USERNAMES
        from .pirates.settings import is_pirates_ai_hard_disabled

        if is_pirates_ai_hard_disabled():
            hidden = tuple(sorted(str(name) for name in PIRATE_BOT_USERNAMES))
            if hidden:
                pirate_filter_sql = (
                    " AND NOT EXISTS (SELECT 1 FROM users pu "
                    "WHERE pu.id = p.id AND pu.username IN ("
                    + ",".join("?" for _ in hidden)
                    + "))"
                )
                pirate_filter_params = hidden
    except Exception:
        pirate_filter_sql = ""
        pirate_filter_params = ()

    rank_select = ""
    if column_exists(conn, "player_scores", "rank_total"):
        rank_select = ", ps.rank_total, ps.rank_building, ps.rank_research"
        if column_exists(conn, "player_scores", "rank_fleet"):
            rank_select += ", ps.rank_fleet"
    cur.execute(
        f"""
        SELECT
            p.id AS player_id,
            p.name AS commander_name,
            COALESCE(ps.score_total, '0') AS score_total,
            {resources_sel},
            COALESCE(ps.score_buildings, '0') AS score_buildings,
            COALESCE(ps.score_research, '0') AS score_research,
            {extra},
            {evo},
            {combat_sel},
            {vacation_sel},
            {last_seen_sel},
            {wb_sel},
            COALESCE(ps.updated_at, 0) AS score_updated_at{rank_select},
            {social_select}
        FROM players p
        LEFT JOIN player_scores ps ON ps.player_id = p.id
        {social_join}
        WHERE NOT EXISTS (
            SELECT 1 FROM users u
            WHERE u.id = p.id
              AND u.username IN ('gc_combat_bot_alpha', 'gc_combat_bot_beta')
        )
        {pirate_filter_sql}
        ORDER BY {total_expr} DESC,
                 COALESCE(ps.score_buildings, '0') DESC,
                 COALESCE(ps.score_research, '0') DESC,
                 p.id ASC
        LIMIT ? OFFSET ?
        """,
        tuple(pirate_filter_params) + (int(limit), int(offset)),
    )
    rows = cur.fetchall()

    out: List[Dict[str, Any]] = []
    base_rank = int(offset)
    now_i = int(time.time())
    for idx, raw in enumerate(rows, start=1):
        d = dict(raw)
        scores = _normalize_db_row(d)
        rank = base_rank + idx
        social = enrich_ranking_social_fields(d)
        from .player_display import commander_display_name, commander_lookup_name

        raw_name = d.get("commander_name") or "—"
        last_seen = int(d.get("last_seen") or 0)
        out.append(
            {
                "rank": rank,
                "player_id": int(d["player_id"]),
                "commander_name": commander_lookup_name(raw_name),
                "commander_display": commander_display_name(raw_name),
                "is_current_player": False,
                "rank_total": int(d["rank_total"]) if d.get("rank_total") is not None else None,
                "rank_building": int(d["rank_building"]) if d.get("rank_building") is not None else None,
                "rank_research": int(d["rank_research"]) if d.get("rank_research") is not None else None,
                "rank_fleet": int(d["rank_fleet"]) if d.get("rank_fleet") is not None else None,
                "vacation_active": bool(int(d.get("vacation_mode_active") or 0)),
                "last_seen": last_seen,
                "inactive": ranking_inactive_from_last_seen(last_seen, now=now_i),
                "world_boss_damage": _safe_int(d.get("world_boss_damage")),
                **scores,
                **social,
            }
        )
    try:
        from .pirates.accounts import pirate_ai_profiles_by_ids

        profiles = pirate_ai_profiles_by_ids([e["player_id"] for e in out], conn=conn)
    except Exception:
        profiles = {}
    for e in out:
        ai = profiles.get(int(e["player_id"]))
        if not ai:
            e["is_ai"] = False
            continue
        e["is_ai"] = True
        e["inactive"] = False
        e["player_mode"] = ai.get("player_mode")
        e["ai_kind"] = ai.get("ai_kind")
        e["ai_faction_key"] = ai.get("faction_key")
        e["ai_personality"] = ai.get("personality")
        e["ai_mode_key"] = ai.get("mode_key")
        e["ai_badge_key"] = ai.get("badge_key")
        e["ai_badge_title_key"] = ai.get("badge_title_key")
        e["title"] = e.get("title") or "AI"
    if owns_conn:
        conn.close()
    return out


def get_player_rank_from_snapshot(player_id: int, conn=None) -> Tuple[Optional[int], int]:
    """
    Live rank lookup using the same ordering as get_sorted_ranking_entries.
    Never trusts stale rank_total columns — rank is derived from effective totals.
    """
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True

    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS cnt FROM players")
    total_players = int(cur.fetchone()["cnt"])

    total_expr = _total_score_sql(conn)
    cur.execute(
        f"""
        SELECT {total_expr} AS eff_total,
               COALESCE(ps.score_buildings, '0') AS score_buildings,
               COALESCE(ps.score_research, '0') AS score_research
        FROM players p
        LEFT JOIN player_scores ps ON ps.player_id = p.id
        WHERE p.id = ?
        """,
        (int(player_id),),
    )
    me = cur.fetchone()
    if not me:
        if owns_conn:
            conn.close()
        return None, total_players

    my_total = _safe_int(me["eff_total"])
    my_build = _safe_int(me["score_buildings"])
    my_res = _safe_int(me["score_research"])

    cur.execute(
        f"""
        SELECT COUNT(*) AS better
        FROM players p
        LEFT JOIN player_scores ps ON ps.player_id = p.id
        WHERE ({total_expr} > ?)
           OR ({total_expr} = ? AND COALESCE(ps.score_buildings, '0') > ?)
           OR ({total_expr} = ? AND COALESCE(ps.score_buildings, '0') = ? AND COALESCE(ps.score_research, '0') > ?)
           OR ({total_expr} = ? AND COALESCE(ps.score_buildings, '0') = ? AND COALESCE(ps.score_research, '0') = ?
               AND p.id < ?)
        """,
        (
            my_total,
            my_total,
            my_build,
            my_total,
            my_build,
            my_res,
            my_total,
            my_build,
            my_res,
            int(player_id),
        ),
    )
    better = int(cur.fetchone()["better"])
    if owns_conn:
        conn.close()
    return better + 1, total_players


def get_playercard_ranking_snapshot(
    player_id: int,
    conn=None,
) -> Dict[str, Any]:
    """
    Single read-only snapshot for PlayerCard: scores + rank from canonical ranking logic.
    """
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        scores = format_scores_for_playercard(read_player_scores(int(player_id), conn=conn))
        try:
            category_ranks = get_player_category_ranks(int(player_id), conn=conn)
        except sqlite3.OperationalError:
            # A busy database costs the card its ranks, not the whole card.
            logger.debug(
                "playercard category ranks unavailable (player_id=%s)",
                player_id,
                exc_info=True,
            )
            row = conn.execute("SELECT COUNT(*) AS cnt FROM player_scores").fetchone()
            category_ranks = {"total_players": int(row["cnt"] or 0)}
        rank = category_ranks.get("total")
        total_players = int(category_ranks.get("total_players") or 0)
        if rank is None:
            try:
                rank, total_players = get_player_rank_from_snapshot(int(player_id), conn=conn)
            except sqlite3.OperationalError:
                logger.debug(
                    "playercard ranking snapshot rank unavailable (player_id=%s)",
                    player_id,
                    exc_info=True,
                )
                rank = None
        return {
            "rank": rank,
            "total_players": total_players,
            **scores,
            "rank_defense": category_ranks.get("defense"),
            "rank_fleet": category_ranks.get("fleet"),
            "rank_military": category_ranks.get("military"),
        }
    finally:
        if owns_conn:
            conn.close()


def get_player_category_ranks(
    player_id: int,
    conn=None,
    *,
    skip_live_total: bool = False,
) -> Dict[str, Any]:
    """Return snapshot ranks per score category for the current player."""
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True

    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS cnt FROM player_scores")
    total_players = int(cur.fetchone()["cnt"])
    ranks: Dict[str, Any] = {"total_players": total_players}

    has_fleet = column_exists(conn, "player_scores", "score_fleet")
    has_evo = column_exists(conn, "player_scores", "score_planet_evolution")
    if has_fleet and has_evo:
        cur.execute(
            "SELECT score_buildings, score_research, score_fleet, score_defense, score_planet_evolution FROM player_scores WHERE player_id = ?",
            (int(player_id),),
        )
    elif has_fleet:
        cur.execute(
            "SELECT score_buildings, score_research, score_fleet, score_defense FROM player_scores WHERE player_id = ?",
            (int(player_id),),
        )
    elif has_evo:
        cur.execute(
            "SELECT score_buildings, score_research, score_planet_evolution FROM player_scores WHERE player_id = ?",
            (int(player_id),),
        )
    else:
        cur.execute(
            "SELECT score_buildings, score_research FROM player_scores WHERE player_id = ?",
            (int(player_id),),
        )
    score_row = cur.fetchone()
    if not score_row:
        if owns_conn:
            conn.close()
        return ranks

    keys = score_row.keys() if hasattr(score_row, "keys") else ()
    my_build = _safe_int(score_row["score_buildings"])
    my_res = _safe_int(score_row["score_research"])
    my_fleet = _safe_int(score_row["score_fleet"]) if "score_fleet" in keys else 0
    my_def = _safe_int(score_row["score_defense"]) if "score_defense" in keys else 0
    my_combat = _safe_int(score_row["score_combat"]) if "score_combat" in keys else 0
    my_destroyed = _safe_int(score_row["score_destroyed"]) if "score_destroyed" in keys else 0
    my_evo = _safe_int(score_row["score_planet_evolution"]) if "score_planet_evolution" in keys else 0

    cur.execute(
        """
        SELECT COUNT(*) AS better
        FROM players p
        LEFT JOIN player_scores ps ON ps.player_id = p.id
        WHERE COALESCE(ps.score_buildings, '0') > ?
           OR (COALESCE(ps.score_buildings, '0') = ? AND COALESCE(ps.score_research, '0') > ?)
           OR (COALESCE(ps.score_buildings, '0') = ? AND COALESCE(ps.score_research, '0') = ? AND p.id < ?)
        """,
        (my_build, my_build, my_res, my_build, my_res, int(player_id)),
    )
    ranks["building"] = int(cur.fetchone()["better"]) + 1

    cur.execute(
        """
        SELECT COUNT(*) AS better
        FROM players p
        LEFT JOIN player_scores ps ON ps.player_id = p.id
        WHERE COALESCE(ps.score_research, '0') > ?
           OR (COALESCE(ps.score_research, '0') = ? AND COALESCE(ps.score_buildings, '0') > ?)
           OR (COALESCE(ps.score_research, '0') = ? AND COALESCE(ps.score_buildings, '0') = ? AND p.id < ?)
        """,
        (my_res, my_res, my_build, my_res, my_build, int(player_id)),
    )
    ranks["research"] = int(cur.fetchone()["better"]) + 1

    if column_exists(conn, "player_scores", "score_fleet"):
        cur.execute(
            """
            SELECT COUNT(*) AS better
            FROM players p
            LEFT JOIN player_scores ps ON ps.player_id = p.id
            WHERE COALESCE(ps.score_fleet, '0') > ?
               OR (COALESCE(ps.score_fleet, '0') = ? AND COALESCE(ps.score_buildings, '0') > ?)
               OR (COALESCE(ps.score_fleet, '0') = ? AND COALESCE(ps.score_buildings, '0') = ? AND p.id < ?)
            """,
            (my_fleet, my_fleet, my_build, my_fleet, my_build, int(player_id)),
        )
        ranks["fleet"] = int(cur.fetchone()["better"]) + 1

    if not skip_live_total:
        try:
            live_total_rank, live_total_players = get_player_rank_from_snapshot(
                int(player_id), conn=conn
            )
            if live_total_rank is not None:
                ranks["total"] = int(live_total_rank)
            ranks["total_players"] = int(live_total_players)
        except sqlite3.OperationalError:
            logger.debug(
                "category rank live total unavailable (player_id=%s)",
                player_id,
                exc_info=True,
            )

    if column_exists(conn, "player_scores", "score_defense"):
        cur.execute(
            """
            SELECT COUNT(*) AS better FROM player_scores
            WHERE CAST(COALESCE(score_defense, '0') AS NUMERIC) > ?
               OR (CAST(COALESCE(score_defense, '0') AS NUMERIC) = ? AND player_id < ?)
            """,
            (my_def, my_def, int(player_id)),
        )
        ranks["defense"] = int(cur.fetchone()["better"]) + 1

    if column_exists(conn, "player_scores", "score_combat"):
        cur.execute(
            """
            SELECT COUNT(*) AS better FROM player_scores
            WHERE CAST(COALESCE(score_combat, '0') AS NUMERIC) > ?
               OR (CAST(COALESCE(score_combat, '0') AS NUMERIC) = ? AND player_id < ?)
            """,
            (my_combat, my_combat, int(player_id)),
        )
        ranks["combat"] = int(cur.fetchone()["better"]) + 1

    if column_exists(conn, "player_scores", "score_destroyed"):
        cur.execute(
            """
            SELECT COUNT(*) AS better FROM player_scores
            WHERE CAST(COALESCE(score_destroyed, '0') AS NUMERIC) > ?
               OR (CAST(COALESCE(score_destroyed, '0') AS NUMERIC) = ? AND player_id < ?)
            """,
            (my_destroyed, my_destroyed, int(player_id)),
        )
        ranks["destroyed"] = int(cur.fetchone()["better"]) + 1

    if column_exists(conn, "player_scores", "rank_military"):
        cur.execute(
            "SELECT rank_military FROM player_scores WHERE player_id = ?",
            (int(player_id),),
        )
        row = cur.fetchone()
        if row and row["rank_military"] is not None:
            ranks["military"] = int(row["rank_military"])
    elif column_exists(conn, "player_scores", "score_combat") and column_exists(
        conn, "player_scores", "score_destroyed"
    ):
        my_mil = my_combat + my_destroyed
        cur.execute(
            """
            SELECT COUNT(*) AS better FROM player_scores
            WHERE (
                    CAST(COALESCE(score_combat, '0') AS NUMERIC)
                    + CAST(COALESCE(score_destroyed, '0') AS NUMERIC)
                  ) > ?
               OR (
                    (
                      CAST(COALESCE(score_combat, '0') AS NUMERIC)
                      + CAST(COALESCE(score_destroyed, '0') AS NUMERIC)
                    ) = ?
                    AND player_id < ?
                  )
            """,
            (my_mil, my_mil, int(player_id)),
        )
        ranks["military"] = int(cur.fetchone()["better"]) + 1
    elif column_exists(conn, "player_scores", "score_fleet") and column_exists(
        conn, "player_scores", "score_defense"
    ):
        my_mil = my_fleet + my_def
        cur.execute(
            """
            SELECT COUNT(*) AS better FROM player_scores
            WHERE (
                    CAST(COALESCE(score_fleet, '0') AS NUMERIC)
                    + CAST(COALESCE(score_defense, '0') AS NUMERIC)
                  ) > ?
               OR (
                    (
                      CAST(COALESCE(score_fleet, '0') AS NUMERIC)
                      + CAST(COALESCE(score_defense, '0') AS NUMERIC)
                    ) = ?
                    AND player_id < ?
                  )
            """,
            (my_mil, my_mil, int(player_id)),
        )
        ranks["military"] = int(cur.fetchone()["better"]) + 1

    if column_exists(conn, "player_scores", "score_planet_evolution"):
        cur.execute(
            """
            SELECT COUNT(*) AS better FROM player_scores
            WHERE CAST(COALESCE(score_planet_evolution, '0') AS NUMERIC) > ?
               OR (CAST(COALESCE(score_planet_evolution, '0') AS NUMERIC) = ? AND player_id < ?)
            """,
            (my_evo, my_evo, int(player_id)),
        )
        ranks["evolution"] = int(cur.fetchone()["better"]) + 1

    if owns_conn:
        conn.close()
    return ranks


def _current_player_payload(
    current_player_id: int,
    top_players: List[Dict[str, Any]],
    *,
    top_alliances: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    pid = int(current_player_id)
    my_scores = get_player_score_cached(pid, read_only=True)
    in_top = next((r for r in top_players if int(r["player_id"]) == pid), None)

    conn = db()
    try:
        wb_damage = (
            _safe_int(in_top.get("world_boss_damage"))
            if in_top is not None
            else get_player_world_boss_damage(pid, conn=conn)
        )
        ally_snap = get_player_alliance_ranking_snapshot(pid, conn=conn)
        if top_alliances and ally_snap.get("alliance_id"):
            in_ally_top = next(
                (
                    r
                    for r in top_alliances
                    if int(r.get("alliance_id") or 0) == int(ally_snap["alliance_id"])
                ),
                None,
            )
            if in_ally_top is not None:
                ally_snap = {
                    **ally_snap,
                    "alliance_rank": int(in_ally_top["rank"]),
                    "alliance_score": _safe_int(in_ally_top.get("alliance_score")),
                    "member_count": int(in_ally_top.get("member_count") or 0),
                }

        category_ranks = get_player_category_ranks(
            pid, conn=conn, skip_live_total=in_top is not None
        )
        ally_extra = {
            "world_boss_damage": wb_damage,
            "alliance_id": ally_snap.get("alliance_id"),
            "alliance_tag": ally_snap.get("alliance_tag") or "",
            "alliance_name": ally_snap.get("alliance_name") or "",
            "alliance_score": int(ally_snap.get("alliance_score") or 0),
            "alliance_rank": ally_snap.get("alliance_rank"),
            "total_alliances": int(ally_snap.get("total_alliances") or 0),
            "alliance_member_count": int(ally_snap.get("member_count") or 0),
        }
        if in_top is not None:
            my_rank = int(in_top["rank"])
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) AS cnt FROM players")
            total_players = int(cur.fetchone()["cnt"])
            category_ranks = {
                **category_ranks,
                "total": my_rank,
                "total_players": total_players,
            }
            return {
                "rank": my_rank,
                "total_players": total_players,
                "total_score": int(in_top["total_score"]),
                "building_score": int(in_top["building_score"]),
                "research_score": int(in_top["research_score"]),
                "fleet_score": int(in_top["fleet_score"]),
                "defense_score": int(in_top["defense_score"]),
                "combat_score": int(in_top.get("combat_score", 0)),
                "destroyed_score": int(in_top.get("destroyed_score", 0)),
                "military_score": int(in_top.get("military_score", 0)),
                "evolution_score": int(in_top.get("evolution_score", 0)),
                "ranks": category_ranks,
                **ally_extra,
            }

        my_rank = category_ranks.get("total")
        total_players = int(category_ranks.get("total_players") or 0)
        if my_rank is None:
            my_rank, total_players = get_player_rank_from_snapshot(pid, conn=conn)
            total_players = int(total_players or 0)
            category_ranks = {
                **category_ranks,
                "total": my_rank,
                "total_players": total_players,
            }

        return {
            "rank": my_rank,
            "total_players": total_players,
            "total_score": int(my_scores.get("total", 0)),
            "building_score": int(my_scores.get("buildings", 0)),
            "research_score": int(my_scores.get("research", 0)),
            "fleet_score": int(my_scores.get("fleet", 0)),
            "defense_score": int(my_scores.get("defense", 0)),
            "combat_score": int(my_scores.get("combat", 0)),
            "destroyed_score": int(my_scores.get("destroyed", 0)),
            "military_score": int(my_scores.get("military", 0)),
            "evolution_score": int(my_scores.get("evolution", 0)),
            "ranks": category_ranks,
            **ally_extra,
        }
    finally:
        conn.close()


def _log_ranking_top_debug(top: List[Dict[str, Any]], *, limit: int = 20) -> None:
    if not logger.isEnabledFor(logging.DEBUG):
        return
    for row in top[:limit]:
        logger.debug(
            "ranking top: rank=%s player=%s total_score=%s rank_total=%s",
            row.get("rank"),
            row.get("commander_name"),
            row.get("total_score"),
            row.get("rank_total"),
        )


def _build_ranking_api_payload_raw(
    current_player_id: int,
    *,
    limit: int = 100,
    refresh: bool = False,
) -> Dict[str, Any]:
    """
    Single payload for /api/ranking and server-rendered fallback.

    refresh=False (default): read snapshot from DB, no full universe recompute.
    refresh=True: admin/cron – full recompute via recalculate_all_rankings().
    """
    if refresh:
        recalculate_all_rankings(refresh_scores=True)
    # Normal GET: read-only snapshot (LEFT JOIN players); no _ensure_score_rows here.

    top = get_sorted_ranking_entries(limit=limit, offset=0)
    _log_ranking_top_debug(top)
    for row in top:
        row["is_current_player"] = int(row["player_id"]) == int(current_player_id)

    top_alliances = get_sorted_alliance_ranking_entries(limit=limit, offset=0)
    current = _current_player_payload(
        int(current_player_id), top, top_alliances=top_alliances
    )
    cur_aid = current.get("alliance_id")
    if cur_aid:
        for row in top_alliances:
            if int(row.get("alliance_id") or 0) == int(cur_aid):
                row["is_current_alliance"] = True

    return {
        "ok": True,
        "current_player": current,
        "top_players": top,
        "top_alliances": top_alliances,
        "server_time": int(time.time()),
    }


# Backward-compatible aliases for legacy imports
def get_ranking_rows(limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
    entries = get_sorted_ranking_entries(limit=limit, offset=offset)
    legacy: List[Dict[str, Any]] = []
    for e in entries:
        legacy.append(
            {
                "player_id": e["player_id"],
                "nickname": e["commander_name"],
                "score_total": e["total_score"],
                "score_buildings": e["building_score"],
                "score_research": e["research_score"],
            }
        )
    return legacy


def get_player_rank(
    player_id: int,
    conn=None,
) -> Tuple[Optional[int], int]:
    """
    Read-only rank lookup. Never seeds player_scores (no _ensure_score_rows).
  On SQLite lock, returns (None, total_players) instead of raising.
    """
    try:
        return get_player_rank_from_snapshot(int(player_id), conn=conn)
    except sqlite3.OperationalError:
        logger.warning(
            "get_player_rank skipped (database locked), player_id=%s",
            player_id,
            exc_info=True,
        )
        owns_conn = False
        if conn is None:
            conn = db()
            owns_conn = True
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) AS cnt FROM players")
            total = int(cur.fetchone()["cnt"])
            return None, total
        except Exception:
            return None, 0
        finally:
            if owns_conn and conn is not None:
                conn.close()


def read_player_scores(
    player_id: int,
    conn=None,
) -> Dict[str, int]:
    """Read score components without creating rows or recomputing (normalized keys)."""
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT
                COALESCE(ps.score_total, '0') AS score_total,
                {_resources_score_select(conn)},
                COALESCE(ps.score_buildings, '0') AS score_buildings,
                COALESCE(ps.score_research, '0') AS score_research,
                {_fleet_defense_select(conn)},
                {_evolution_score_select(conn)},
                {_combat_ranking_select(conn)},
                {("COALESCE(ps.score_destroyed_raw, '0') AS score_destroyed_raw" if column_exists(conn, "player_scores", "score_destroyed_raw") else "0 AS score_destroyed_raw")}
            FROM players p
            LEFT JOIN player_scores ps ON ps.player_id = p.id
            WHERE p.id = ?
            LIMIT 1;
            """,
            (int(player_id),),
        )
        row = cur.fetchone()
        if not row:
            return _zero_scores()
        return _normalize_db_row(dict(row))
    finally:
        if owns_conn:
            conn.close()


def read_player_scores_for_playercard(
    player_id: int,
    conn=None,
) -> Dict[str, int]:
    """Read-only scores using PlayerCard field names (score_total, score_buildings, …)."""
    return format_scores_for_playercard(read_player_scores(int(player_id), conn=conn))


def recompute_and_upsert_score(
    player_id: int,
    conn=None,
    *,
    recalc_ranks: bool = True,
) -> Dict[str, int]:
    scores = refresh_player_score(int(player_id), conn=conn)
    if recalc_ranks:
        recalculate_ranks(conn=conn)
    invalidate_player_score_cache(int(player_id))
    return {
        "score_total": scores["total_score"],
        "score_buildings": scores["building_score"],
        "score_research": scores["research_score"],
        "score_fleet": scores["fleet_score"],
        "score_defense": scores["defense_score"],
        "score_military": scores["military_score"],
    }
# ============================================================================
# GC-SCORE-BIGNUM — canonical arbitrary-precision score semantics
# Keep this in the single ranking owner so every legacy call resolves these
# globals dynamically; do not split score semantics into a parallel module.
# ============================================================================
JS_MAX_SAFE_INTEGER = 9_007_199_254_740_991
_SQL_ALL_ROWS_LIMIT = 2_147_483_647


def _safe_int(value: Any, *, default: int = 0) -> int:
    """Parse a non-negative score with no gameplay ceiling."""
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return max(0, n)


def _sanitize_scores(scores: Dict[str, Any]) -> Dict[str, int]:
    """Normalize components and derive progression-only total score."""
    resources = _safe_int(scores.get("resource_score", scores.get("score_resources", 0)))
    building = _safe_int(scores.get("building_score", scores.get("score_buildings", 0)))
    research = _safe_int(scores.get("research_score", scores.get("score_research", 0)))
    fleet = _safe_int(scores.get("fleet_score", scores.get("score_fleet", 0)))
    defense = _safe_int(scores.get("defense_score", scores.get("score_defense", 0)))
    destroyed = _safe_int(scores.get("destroyed_score", scores.get("score_destroyed", 0)))
    evolution = _safe_int(scores.get("evolution_score", scores.get("score_planet_evolution", 0)))
    from .scoring import compute_combat_score, compute_military_score

    combat = _safe_int(
        scores.get("combat_score", scores.get("score_combat", compute_combat_score(fleet, defense)))
    )
    destroyed_raw = _safe_int(scores.get("destroyed_raw", scores.get("score_destroyed_raw", 0)))
    total = building + research + fleet + defense + evolution
    return {
        "total_score": total,
        "resource_score": resources,
        "building_score": building,
        "research_score": research,
        "fleet_score": fleet,
        "defense_score": defense,
        "combat_score": combat,
        "destroyed_score": destroyed,
        "destroyed_raw": destroyed_raw,
        "military_score": compute_military_score(fleet, defense, destroyed),
        "evolution_score": evolution,
    }


def _score_db_value(value: Any) -> str:
    return str(_safe_int(value))


def _score_json_value(value: Any) -> int | str:
    n = _safe_int(value)
    return n if n <= JS_MAX_SAFE_INTEGER else str(n)


def _json_safe_bigints(value: Any) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return value if -JS_MAX_SAFE_INTEGER <= value <= JS_MAX_SAFE_INTEGER else str(value)
    if isinstance(value, list):
        return [_json_safe_bigints(v) for v in value]
    if isinstance(value, tuple):
        return tuple(_json_safe_bigints(v) for v in value)
    if isinstance(value, dict):
        return {k: _json_safe_bigints(v) for k, v in value.items()}
    return value


def format_scores_for_playercard(normalized: Dict[str, int]) -> Dict[str, Any]:
    values = {
        "score_total": normalized.get("total_score", 0),
        "score_resources": normalized.get("resource_score", 0),
        "score_buildings": normalized.get("building_score", 0),
        "score_research": normalized.get("research_score", 0),
        "score_fleet": normalized.get("fleet_score", 0),
        "score_defense": normalized.get("defense_score", 0),
        "score_combat": normalized.get("combat_score", 0),
        "score_destroyed": normalized.get("destroyed_score", 0),
        "score_military": normalized.get("military_score", 0),
        "score_planet_evolution": normalized.get("evolution_score", 0),
        "total_score": normalized.get("total_score", 0),
        "resource_score": normalized.get("resource_score", 0),
        "building_score": normalized.get("building_score", 0),
        "research_score": normalized.get("research_score", 0),
        "fleet_score": normalized.get("fleet_score", 0),
        "defense_score": normalized.get("defense_score", 0),
        "combat_score": normalized.get("combat_score", 0),
        "destroyed_score": normalized.get("destroyed_score", 0),
        "military_score": normalized.get("military_score", 0),
        "evolution_score": normalized.get("evolution_score", 0),
    }
    return {key: _score_json_value(value) for key, value in values.items()}


def _total_score_sql(conn) -> str:
    """Select persisted total only; never coerce decimal score TEXT in SQL."""
    return "COALESCE(ps.score_total, '0')"


def upsert_player_scores(
    player_id: int, scores: Dict[str, int], conn=None, *, keep_kills: bool = False
) -> None:
    """Persist score fields as decimal TEXT without sqlite3 int64 bindings.

    ``keep_kills`` (GC-COMBAT-ONCE-002): an existing row keeps its ``score_destroyed_raw``. Only
    fights add to it; a refresh that writes back what it read earlier erases the fights in between.
    """
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        clean = _sanitize_scores(scores)
        stored = {key: _score_db_value(value) for key, value in clean.items()}
        field_map = [
            ("score_total", "total_score"),
            ("score_resources", "resource_score"),
            ("score_buildings", "building_score"),
            ("score_research", "research_score"),
            ("score_fleet", "fleet_score"),
            ("score_defense", "defense_score"),
            ("score_planet_evolution", "evolution_score"),
            ("score_destroyed_raw", "destroyed_raw"),
            ("score_combat", "combat_score"),
            ("score_destroyed", "destroyed_score"),
        ]
        active = [(column, key) for column, key in field_map if column_exists(conn, "player_scores", column)]
        columns = [column for column, _ in active]
        params = [int(player_id)] + [stored[key] for _, key in active]
        insert_columns = ", ".join(["player_id", *columns, "updated_at"])
        placeholders = ", ".join(["?"] * (1 + len(columns)) + ["strftime('%s','now')"])
        source = {column: f"excluded.{column}" for column in columns}
        if keep_kills and "score_destroyed_raw" in source:
            for column in ("score_destroyed_raw", "score_destroyed"):  # the score is the raw value
                source[column] = "player_scores.score_destroyed_raw"
        updates = ", ".join(
            [f"{column}={source[column]}" for column in columns] + ["updated_at=excluded.updated_at"]
        )
        conn.execute(
            f"INSERT INTO player_scores ({insert_columns}) VALUES ({placeholders}) "
            f"ON CONFLICT(player_id) DO UPDATE SET {updates}",
            tuple(params),
        )
        if owns_conn:
            conn.commit()
    finally:
        if owns_conn:
            conn.close()


def _all_score_rows_exact(conn) -> List[Dict[str, Any]]:
    """Pure read of every score row; ranking GET paths must never seed/write rows."""
    resources_sel = _resources_score_select(conn)
    fleet_defense_sel = _fleet_defense_select(conn)
    evolution_sel = _evolution_score_select(conn)
    combat_sel = _combat_ranking_select(conn)
    pirate_filter_sql = ""
    pirate_filter_params: tuple[str, ...] = ()
    try:
        from .pirates.accounts import PIRATE_BOT_USERNAMES
        from .pirates.settings import is_pirates_ai_hard_disabled

        if is_pirates_ai_hard_disabled():
            hidden = tuple(sorted(str(name) for name in PIRATE_BOT_USERNAMES))
            if hidden:
                pirate_filter_sql = (
                    " WHERE NOT EXISTS (SELECT 1 FROM users pu "
                    "WHERE pu.id = p.id AND pu.username IN ("
                    + ",".join("?" for _ in hidden)
                    + "))"
                )
                pirate_filter_params = hidden
    except Exception:
        pirate_filter_sql = ""
        pirate_filter_params = ()

    destroyed_raw_sel = (
        "COALESCE(ps.score_destroyed_raw, '0') AS score_destroyed_raw"
        if column_exists(conn, "player_scores", "score_destroyed_raw")
        else "0 AS score_destroyed_raw"
    )
    rows = conn.execute(
        f"""
        SELECT
            p.id AS player_id,
            p.name AS commander_name,
            COALESCE(ps.score_total, '0') AS score_total,
            {resources_sel},
            COALESCE(ps.score_buildings, '0') AS score_buildings,
            COALESCE(ps.score_research, '0') AS score_research,
            {fleet_defense_sel},
            {evolution_sel},
            {combat_sel},
            {destroyed_raw_sel}
        FROM players p
        LEFT JOIN player_scores ps ON ps.player_id = p.id
        {pirate_filter_sql}
        ORDER BY p.id ASC
        """,
        tuple(pirate_filter_params),
    ).fetchall()
    out: List[Dict[str, Any]] = []
    for raw in rows:
        d = dict(raw)
        normalized = _normalize_db_row(d)
        out.append({
            "player_id": int(d["player_id"]),
            "commander_name": d.get("commander_name") or "—",
            **normalized,
        })
    return out


def get_sorted_ranking_entries(limit: int = 100, offset: int = 0, conn=None) -> List[Dict[str, Any]]:
    """Reuse mature enrichment, then sort the complete set with Python ints."""
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        rows = _get_sorted_ranking_entries_enriched_sql(limit=_SQL_ALL_ROWS_LIMIT, offset=0, conn=conn)
        rows.sort(key=lambda r: (
            -_safe_int(r.get("total_score")),
            -_safe_int(r.get("building_score")),
            -_safe_int(r.get("research_score")),
            int(r.get("player_id") or 0),
        ))
        for idx, row in enumerate(rows, start=1):
            row["rank"] = idx
        start = max(0, int(offset))
        return rows[start:start + max(0, int(limit))]
    finally:
        if owns_conn:
            conn.close()


def _player_rank_in_sql(player_id: int, conn) -> Tuple[Optional[int], int]:
    """Same order as below, counted by PostgreSQL (NUMERIC is exact) instead of loading every player."""

    def number(column: str) -> str:
        if not column_exists(conn, "player_scores", column):
            return "0"
        return f"GREATEST(0, CAST(COALESCE(ps.{column}, '0') AS NUMERIC))"

    hidden_sql, hidden = "", ()
    from .pirates.accounts import PIRATE_BOT_USERNAMES
    from .pirates.settings import is_pirates_ai_hard_disabled

    if is_pirates_ai_hard_disabled() and PIRATE_BOT_USERNAMES:
        hidden = tuple(sorted(str(name) for name in PIRATE_BOT_USERNAMES))
        hidden_sql = (
            "WHERE NOT EXISTS (SELECT 1 FROM users pu WHERE pu.id = p.id AND pu.username IN ("
            + ",".join("?" for _ in hidden)
            + "))"
        )
    row = conn.execute(
        f"""
        WITH parts AS (
            SELECT p.id AS player_id,
                   {number("score_buildings")} AS building,
                   {number("score_research")} AS research,
                   {number("score_fleet")} + {number("score_defense")} + {number("score_planet_evolution")} AS other
            FROM players p
            LEFT JOIN player_scores ps ON ps.player_id = p.id
            {hidden_sql}
        ), me AS (
            SELECT * FROM parts WHERE player_id = ?
        )
        SELECT COUNT(*) AS total_players,
               COUNT(me.player_id) AS found,
               COALESCE(SUM(CASE
                   WHEN a.building + a.research + a.other > me.building + me.research + me.other THEN 1
                   WHEN a.building + a.research + a.other < me.building + me.research + me.other THEN 0
                   WHEN a.building > me.building THEN 1
                   WHEN a.building < me.building THEN 0
                   WHEN a.research > me.research THEN 1
                   WHEN a.research < me.research THEN 0
                   WHEN a.player_id < me.player_id THEN 1
                   ELSE 0
               END), 0) AS better
        FROM parts a
        LEFT JOIN me ON 1 = 1;
        """,
        (*hidden, int(player_id)),
    ).fetchone()
    return (int(row["better"]) + 1 if int(row["found"]) else None), int(row["total_players"])


def get_player_rank_from_snapshot(player_id: int, conn=None) -> Tuple[Optional[int], int]:
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        if get_db_backend() == "postgres":
            conn.execute("SAVEPOINT gc_rank")
            try:
                found = _player_rank_in_sql(int(player_id), conn)
                conn.execute("RELEASE SAVEPOINT gc_rank")
                return found
            except Exception:  # e.g. a score that is no number: the slow way skips it
                logger.warning("rank in SQL failed, reading all scores", exc_info=True)
                conn.execute("ROLLBACK TO SAVEPOINT gc_rank")
                conn.execute("RELEASE SAVEPOINT gc_rank")
        rows = _all_score_rows_exact(conn)
        rows.sort(key=lambda r: (-r["total_score"], -r["building_score"], -r["research_score"], r["player_id"]))
        pid = int(player_id)
        for idx, row in enumerate(rows, start=1):
            if row["player_id"] == pid:
                return idx, len(rows)
        return None, len(rows)
    finally:
        if owns_conn:
            conn.close()


def get_player_category_ranks(player_id: int, conn=None, *, skip_live_total: bool = False) -> Dict[str, Any]:
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        rows = _all_score_rows_exact(conn)
        pid = int(player_id)
        ranks: Dict[str, Any] = {"total_players": len(rows)}
        if not any(row["player_id"] == pid for row in rows):
            return ranks

        def assign(name: str, key) -> None:
            for idx, row in enumerate(sorted(rows, key=key), start=1):
                if row["player_id"] == pid:
                    ranks[name] = idx
                    return

        assign("building", lambda r: (-r["building_score"], -r["research_score"], r["player_id"]))
        assign("research", lambda r: (-r["research_score"], -r["building_score"], r["player_id"]))
        assign("fleet", lambda r: (-r["fleet_score"], -r["building_score"], r["player_id"]))
        assign("defense", lambda r: (-r["defense_score"], r["player_id"]))
        assign("combat", lambda r: (-r.get("combat_score", 0), -r["fleet_score"], r["player_id"]))
        assign("destroyed", lambda r: (-r.get("destroyed_score", 0), -r["fleet_score"], r["player_id"]))
        assign("military", lambda r: (-r.get("military_score", 0), -r["fleet_score"], r["player_id"]))
        assign("evolution", lambda r: (-r.get("evolution_score", 0), r["player_id"]))
        if not skip_live_total:
            assign("total", lambda r: (-r["total_score"], -r["building_score"], -r["research_score"], r["player_id"]))
        return ranks
    finally:
        if owns_conn:
            conn.close()


def get_sorted_alliance_ranking_entries(limit: int = 100, offset: int = 0, conn=None) -> List[Dict[str, Any]]:
    """Aggregate member score TEXT in Python; SQLite never SUMs huge scores."""
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        if not (table_exists(conn, "alliances") and table_exists(conn, "alliance_members") and table_exists(conn, "player_scores")):
            return []
        rows = conn.execute(
            """
            SELECT a.id AS alliance_id, a.tag AS alliance_tag, a.name AS alliance_name,
                   am.player_id AS player_id, COALESCE(ps.score_total, '0') AS score_total
            FROM alliances a
            INNER JOIN alliance_members am ON am.alliance_id = a.id
            LEFT JOIN player_scores ps ON ps.player_id = am.player_id
            ORDER BY a.id ASC, am.player_id ASC
            """
        ).fetchall()
        grouped: Dict[int, Dict[str, Any]] = {}
        for raw in rows:
            d = dict(raw)
            aid = int(d["alliance_id"])
            item = grouped.setdefault(aid, {
                "alliance_id": aid,
                "alliance_tag": str(d.get("alliance_tag") or "").strip(),
                "alliance_name": str(d.get("alliance_name") or "").strip(),
                "member_count": 0,
                "alliance_score": 0,
                "is_current_alliance": False,
            })
            item["member_count"] += 1
            item["alliance_score"] += _safe_int(d.get("score_total"))
        ordered = sorted(grouped.values(), key=lambda r: (-r["alliance_score"], r["alliance_id"]))
        for idx, row in enumerate(ordered, start=1):
            row["rank"] = idx
        start = max(0, int(offset))
        return ordered[start:start + max(0, int(limit))]
    finally:
        if owns_conn:
            conn.close()


def get_player_alliance_ranking_snapshot(player_id: int, conn=None) -> Dict[str, Any]:
    owns_conn = False
    if conn is None:
        conn = db()
        owns_conn = True
    try:
        empty = {"alliance_id": None, "alliance_tag": "", "alliance_name": "", "alliance_score": 0,
                 "alliance_rank": None, "total_alliances": 0, "member_count": 0}
        if not (table_exists(conn, "alliances") and table_exists(conn, "alliance_members")):
            return empty
        mine = conn.execute(
            """SELECT a.id AS alliance_id, a.tag AS alliance_tag, a.name AS alliance_name
               FROM alliance_members am INNER JOIN alliances a ON a.id = am.alliance_id
               WHERE am.player_id = ? LIMIT 1""",
            (int(player_id),),
        ).fetchone()
        all_rows = get_sorted_alliance_ranking_entries(limit=_SQL_ALL_ROWS_LIMIT, offset=0, conn=conn)
        if not mine:
            return {**empty, "total_alliances": len(all_rows)}
        aid = int(mine["alliance_id"])
        row = next((r for r in all_rows if int(r["alliance_id"]) == aid), None)
        if row is None:
            return {**empty, "alliance_id": aid, "alliance_tag": str(mine["alliance_tag"] or ""),
                    "alliance_name": str(mine["alliance_name"] or ""), "total_alliances": len(all_rows)}
        return {
            "alliance_id": aid,
            "alliance_tag": row["alliance_tag"],
            "alliance_name": row["alliance_name"],
            "alliance_score": row["alliance_score"],
            "alliance_rank": row["rank"],
            "total_alliances": len(all_rows),
            "member_count": row["member_count"],
        }
    finally:
        if owns_conn:
            conn.close()


def build_ranking_api_payload(current_player_id: int, *, limit: int = 100, refresh: bool = False) -> Dict[str, Any]:
    """Lossless JSON transport: JS-unsafe Python ints become decimal strings."""
    return _json_safe_bigints(
        _build_ranking_api_payload_raw(int(current_player_id), limit=limit, refresh=refresh)
    )
