"""
GC-541 — Inventory item use & craft (server-authoritative).
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .db import lock_planet_for_update, table_exists
from .inventory_catalog import (
    BOOSTER_QUEUE_TARGET,
    BOOSTER_TIME_SECONDS,
    CRAFT_RECIPES,
    EXCHANGE_RECIPES,
    datacore_boost_seconds,
    datacore_fallback_any,
    datacore_preferred_tech_keys,
    exchange_recipes_for_material,
    is_research_datacore_item,
    item_catalog_entry,
    item_is_collectible,
    item_is_craft_material,
    item_is_exchange_material,
    item_is_usable,
    is_known_item_key,
    resolve_item_use_kind,
)
from .inventory import (
    _credit_planet_resources,
    _debit_inventory_item,
    _inventory_amount,
    grant_inventory_item,
    inventory_schema_ready,
)

Effect = Dict[str, Any]

_INVENTORY_FINISH_PASSES = 5


def _finish_inventory_due_work(
    conn,
    user_id: int,
    *,
    planet_id: Optional[int] = None,
    source: str = "inventory_use",
    domains: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Finish due queue work and surface the final queue-engine result.

    Existing inventory callers may ignore the return value. Mutation paths such
    as Timekeeper use it to prevent consuming value when a due delivery failed.
    """
    from .queue_engine import finish_due_work
    from .queue_poll import player_has_due_queue_work

    uid = int(user_id)
    pid = int(planet_id) if planet_id is not None else None
    last_result: Dict[str, Any] = {"ok": True, "errors": []}
    for pass_idx in range(_INVENTORY_FINISH_PASSES):
        # GC-FLEET-PG-ABORT-001: inventory/Timekeeper settles economy queues
        # only. Fleet movement completion belongs to the dedicated Fleet owner;
        # running it here widens the planet lock and races expedition holding.
        result = finish_due_work(
            uid,
            pid,
            conn=conn,
            source=source if pass_idx == 0 else f"{source}_retry",
            recalc_ranks=False,
            update_scores=False,
            manage_transaction=False,
            include_fleet=False,
            include_relocations=False,
            queue_domains=set(domains) if domains else None,
        )
        if isinstance(result, dict):
            last_result = result
            if result.get("skipped_locked_planets"):
                # Another transaction is finishing this player's queues: nothing was delivered here,
                # so no value may be consumed on top of it.
                last_result = {
                    **result,
                    "ok": False,
                    "errors": [*(result.get("errors") or []), "queue_busy"],
                }
        # Domain-targeted finishers already loop their own due head(s). Do not
        # keep retrying because an unrelated queue on the same planet is due.
        if domains:
            break
        if pid is not None:
            if not player_has_due_queue_work(uid, conn=conn, planet_id=pid):
                break
        elif not player_has_due_queue_work(uid, conn=conn):
            break
    return last_result


def unlocks_schema_ready(conn) -> bool:
    return table_exists(conn, "player_unlocks")


def _clamp_amount(amount: int, owned: int, *, max_use: int = 100) -> int:
    return max(1, min(int(amount), int(owned), int(max_use)))


def _effect_message(effect: Effect) -> Dict[str, Any]:
    kind = str(effect.get("kind") or "")
    if kind == "resource":
        key = str(effect.get("resource_key") or "")
        return {
            "message_key": f"inv_effect_resource_{key}" if key else "inv_effect_resource",
            "message_params": {"amount": int(effect.get("amount") or 0)},
        }
    if kind == "timekeeper_credit":
        sec = int(effect.get("seconds_credited") or 0)
        minutes = max(1, int(round(sec / 60)))
        return {
            "message_key": "inv_effect_timekeeper_credit",
            "message_params": {
                "seconds": sec,
                "minutes": minutes,
                "label": str(effect.get("label") or ""),
            },
        }
    if kind == "time_boost":
        target = str(effect.get("target") or "build")
        sec = int(effect.get("seconds_reduced") or effect.get("seconds_credited") or 0)
        minutes = max(1, int(round(sec / 60)))
        return {
            "message_key": f"inv_effect_{target}_boost",
            "message_params": {"minutes": minutes, "seconds": sec},
        }
    if kind == "planet_xp":
        return {
            "message_key": "inv_effect_planet_xp",
            "message_params": {"xp": int(effect.get("xp_gained") or 0)},
        }
    if kind == "production_grant":
        return {
            "message_key": "inv_effect_production_grant",
            "message_params": {
                "metal": int(effect.get("metal") or 0),
                "crystal": int(effect.get("crystal") or 0),
            },
        }
    if kind == "research_instant":
        return {
            "message_key": "inv_effect_research_instant",
            "message_params": {"tech_key": str(effect.get("tech_key") or "")},
        }
    if kind == "blueprint_unlock":
        return {
            "message_key": "inv_effect_blueprint_unlock",
            "message_params": {"unlock_key": str(effect.get("unlock_key") or "")},
        }
    if kind == "craft":
        return {
            "message_key": "inv_effect_craft",
            "message_params": {
                "output_key": str(effect.get("output_key") or ""),
                "amount": int(effect.get("amount") or 0),
            },
        }
    if kind == "exchange":
        return {
            "message_key": "inv_effect_exchange",
            "message_params": {
                "input_amount": int(effect.get("input_amount") or 0),
                "input_key": str(effect.get("input_key") or ""),
                "output_amount": int(effect.get("output_amount") or 0),
                "output_key": str(effect.get("output_key") or ""),
            },
        }
    if kind == "active_boost":
        rem = int(effect.get("remaining_seconds") or 0)
        if rem <= 0:
            expires = float(effect.get("expires_at") or 0)
            if expires > 0:
                rem = max(0, int(expires - time.time()))
        if rem <= 0:
            rem = int(effect.get("duration_seconds") or 0)
        hours = max(1, int(round(rem / 3600.0))) if rem >= 1800 else max(1, int(effect.get("duration_seconds") or 3600) // 3600)
        return {
            "message_key": "inv_effect_active_boost",
            "message_params": {
                "effect_key": str(effect.get("effect_key") or ""),
                "hours": hours,
                "remaining_seconds": rem,
            },
        }
    return {"message_key": "inv_effect_generic", "message_params": {}}


def _shift_queue_times(
    conn,
    *,
    table: str,
    id_col: str,
    start_col: str,
    finish_col: str,
    rows: List[Mapping[str, Any]],
    reduction_sec: float,
    now: float,
) -> float:
    """Legacy helper — prefer ``_apply_full_queue_time_shift`` for time boosters."""
    if not rows or reduction_sec <= 0:
        return 0.0
    first = rows[0]
    finish = float(first[finish_col] or 0)
    if finish <= now:
        return 0.0
    remaining = finish - now
    actual = min(float(reduction_sec), remaining)
    if actual <= 0:
        return 0.0

    cur = conn.cursor()
    new_finish = finish - actual
    # GC-PERF-TK-001: also shift the head start column. Shipyard/defense client
    # remaining is derived from started_at (+ sync_* rewrites finish_at from that);
    # finish-only boosts looked like no-ops after state rebuild.
    old_start = float(first[start_col] or 0)
    if old_start > 0:
        cur.execute(
            f"UPDATE {table} SET {start_col} = ?, {finish_col} = ? WHERE {id_col} = ?;",
            (old_start - actual, new_finish, int(first[id_col])),
        )
    else:
        cur.execute(
            f"UPDATE {table} SET {finish_col} = ? WHERE {id_col} = ?;",
            (new_finish, int(first[id_col])),
        )
    for row in rows[1:]:
        old_start = float(row[start_col] or 0)
        old_finish = float(row[finish_col] or 0)
        cur.execute(
            f"UPDATE {table} SET {start_col} = ?, {finish_col} = ? WHERE {id_col} = ?;",
            (old_start - actual, old_finish - actual, int(row[id_col])),
        )
    return actual

def apply_active_head_queue_time_boost(
    conn,
    *,
    rows: List[Mapping[str, Any]],
    boost_seconds: int,
    now: float,
    table: str,
    id_col: str,
    start_col: str,
    finish_col: str,
    target: str,
) -> Optional[Effect]:
    """
    Reduce only the active (head) job by up to ``boost_seconds``.

    Queued rows cascade earlier by the effective shift — same as legacy
    ``_shift_queue_times``, but Timekeeper must never treat the full queue
    remaining as one apply target (inventory full-queue boosters unchanged).
    """
    if not rows:
        return None
    boost = max(0, int(boost_seconds))
    if boost <= 0:
        return None
    actual = _shift_queue_times(
        conn,
        table=table,
        id_col=id_col,
        start_col=start_col,
        finish_col=finish_col,
        rows=rows,
        reduction_sec=float(boost),
        now=now,
    )
    if actual <= 0:
        return None
    return {
        "kind": "time_boost",
        "target": target,
        "seconds_reduced": boost,
        "seconds_shifted": int(actual),
    }


def _apply_full_queue_time_shift(
    conn,
    *,
    rows: List[Mapping[str, Any]],
    boost_seconds: int,
    now: float,
    table: str,
    id_col: str,
    start_col: str,
    finish_col: str,
    target: str,
) -> Optional[Effect]:
    """Shift an entire queue earlier — same contract as build boosters."""
    if not rows:
        return None
    boost = max(0, int(boost_seconds))
    if boost <= 0:
        return None

    last_finish = float(rows[-1][finish_col] or 0)
    first_finish = float(rows[0][finish_col] or 0)
    remaining = max(0.0, last_finish - now)
    if remaining <= 0 and first_finish <= now:
        first_start = float(rows[0][start_col] or 0)
        remaining = max(1.0, first_finish - first_start)
    effective_shift = min(float(boost), remaining)
    if effective_shift <= 0:
        return None

    cur = conn.cursor()
    for row in rows:
        start = float(row[start_col] or 0)
        finish = float(row[finish_col] or 0)
        cur.execute(
            f"UPDATE {table} SET {start_col} = ?, {finish_col} = ? WHERE {id_col} = ?;",
            (start - effective_shift, finish - effective_shift, int(row[id_col])),
        )

    return {
        "kind": "time_boost",
        "target": target,
        "seconds_reduced": boost,
        "seconds_shifted": int(effective_shift),
    }


def apply_build_queue_booster(
    conn,
    user_id: int,
    planet_id: int,
    boost_seconds: int,
    *,
    now: Optional[float] = None,
) -> Optional[Effect]:
    """
    Apply a build-time booster to the full build queue on ``planet_id``.

    Shifts every queued job earlier by ``effective_shift`` where:
      effective_shift = min(boost_seconds, last_finish_time - now)

    The booster is considered fully applied when the queue had jobs; callers
    report ``seconds_reduced`` as the nominal ``boost_seconds`` even when the
    queue had less remaining time than the booster duration.
    """
    from .models import get_build_queue_rows

    ts = float(now if now is not None else time.time())
    pid = int(planet_id)
    uid = int(user_id)
    boost = max(0, int(boost_seconds))
    if boost <= 0:
        return None

    _finish_inventory_due_work(conn, uid, planet_id=pid, source="inventory_use")
    rows = list(get_build_queue_rows(pid, conn=conn))
    effect = _apply_full_queue_time_shift(
        conn,
        rows=rows,
        boost_seconds=boost,
        now=ts,
        table="build_queue",
        id_col="id",
        start_col="start_time",
        finish_col="finish_time",
        target="build",
    )
    if not effect:
        return None

    _finish_inventory_due_work(conn, uid, planet_id=pid, source="inventory_use")
    return effect


def apply_research_queue_booster(
    conn,
    user_id: int,
    boost_seconds: int,
    *,
    now: Optional[float] = None,
) -> Optional[Effect]:
    """Apply a research booster to the full account research queue."""
    from .models import get_research_queue_rows

    ts = float(now if now is not None else time.time())
    uid = int(user_id)
    boost = max(0, int(boost_seconds))
    if boost <= 0:
        return None

    _finish_inventory_due_work(conn, uid, source="inventory_use")
    rows = list(get_research_queue_rows(uid, conn=conn))
    effect = _apply_full_queue_time_shift(
        conn,
        rows=rows,
        boost_seconds=boost,
        now=ts,
        table="research_queue",
        id_col="id",
        start_col="start_at",
        finish_col="finish_at",
        target="research",
    )
    if not effect:
        return None

    _finish_inventory_due_work(conn, uid, source="inventory_use")
    return effect


def apply_datacore_research_boost(
    conn,
    user_id: int,
    item_key: str,
    *,
    now: Optional[float] = None,
) -> Optional[Effect]:
    """
    Reduce account research queue when a matching tech is queued (or any research
    when ``fallback_any`` is set on the datacore spec).
    """
    from .models import get_research_queue_rows

    key = str(item_key)
    boost = datacore_boost_seconds(key)
    if boost <= 0:
        return None

    preferred = set(datacore_preferred_tech_keys(key))
    fallback = datacore_fallback_any(key)

    ts = float(now if now is not None else time.time())
    uid = int(user_id)

    _finish_inventory_due_work(conn, uid, source="inventory_use")
    rows = list(get_research_queue_rows(uid, conn=conn))
    if not rows:
        return None

    techs_in_queue = {str(r["tech_key"]) for r in rows}
    if preferred and preferred & techs_in_queue:
        pass
    elif fallback:
        pass
    else:
        return None

    effect = _apply_full_queue_time_shift(
        conn,
        rows=rows,
        boost_seconds=boost,
        now=ts,
        table="research_queue",
        id_col="id",
        start_col="start_at",
        finish_col="finish_at",
        target="research",
    )
    if not effect:
        return None

    _finish_inventory_due_work(conn, uid, source="inventory_use")
    return effect


def datacore_has_usable_target(user_id: int, item_key: str, *, conn) -> bool:
    from .models import get_research_queue_rows

    key = str(item_key)
    if not is_research_datacore_item(key):
        return True

    preferred = set(datacore_preferred_tech_keys(key))
    fallback = datacore_fallback_any(key)
    uid = int(user_id)

    rows = list(get_research_queue_rows(uid, conn=conn))
    if not rows:
        return False
    if not preferred:
        return True
    techs_in_queue = {str(r["tech_key"]) for r in rows}
    if preferred & techs_in_queue:
        return True
    return bool(fallback)


def apply_shipyard_queue_booster(
    conn,
    user_id: int,
    planet_id: int,
    boost_seconds: int,
    *,
    now: Optional[float] = None,
) -> Optional[Effect]:
    """Apply a shipyard booster to the full shipyard queue on ``planet_id``."""
    from .shipyard_queue import list_shipyard_queue_rows, shipyard_queue_table_ready

    if not shipyard_queue_table_ready(conn):
        return None

    ts = float(now if now is not None else time.time())
    uid = int(user_id)
    pid = int(planet_id)
    boost = max(0, int(boost_seconds))
    if boost <= 0:
        return None

    _finish_inventory_due_work(conn, uid, planet_id=pid, source="inventory_use")
    rows = list(list_shipyard_queue_rows(pid, conn=conn))
    effect = _apply_full_queue_time_shift(
        conn,
        rows=rows,
        boost_seconds=boost,
        now=ts,
        table="shipyard_queue",
        id_col="id",
        start_col="started_at",
        finish_col="finish_at",
        target="shipyard",
    )
    if not effect:
        return None

    _finish_inventory_due_work(conn, uid, planet_id=pid, source="inventory_use")
    return effect


def _is_time_booster_item(item_key: str) -> bool:
    return str(item_key or "") in BOOSTER_TIME_SECONDS


def _time_booster_target(item_key: str) -> Optional[str]:
    if not _is_time_booster_item(item_key):
        return None
    return str(BOOSTER_QUEUE_TARGET.get(str(item_key)) or "build")


def _time_booster_fail_reason(item_key: str) -> str:
    target = _time_booster_target(item_key)
    if target == "build":
        return "no_build_queue"
    if target == "research":
        return "no_research_queue"
    if target == "shipyard":
        return "no_shipyard_queue"
    return "no_effect_target"


def _datacore_fail_reason(item_key: str) -> str:
    return "no_matching_research"


def _use_fail_reason(item_key: str) -> str:
    if _is_time_booster_item(item_key):
        return "timekeeper_unavailable"
    if is_research_datacore_item(item_key):
        return _datacore_fail_reason(item_key)
    if resolve_item_use_kind(str(item_key or "")) == "research_instant":
        return "no_research_queue"
    return "no_effect_target"


def time_booster_has_active_queue(
    user_id: int,
    planet_id: int,
    item_key: str,
    *,
    conn,
) -> bool:
    target = _time_booster_target(item_key)
    if not target:
        return True
    return _queue_has_jobs(user_id, planet_id, target, conn=conn)


def _queue_has_jobs(user_id: int, planet_id: int, target: str, *, conn) -> bool:
    from .models import get_build_queue_rows, get_research_queue_rows

    if target == "build":
        return bool(get_build_queue_rows(int(planet_id), conn=conn))
    if target == "research":
        return bool(get_research_queue_rows(int(user_id), conn=conn))
    if target == "shipyard":
        from .shipyard_queue import list_shipyard_queue_rows, shipyard_queue_table_ready

        if not shipyard_queue_table_ready(conn):
            return False
        return bool(list_shipyard_queue_rows(int(planet_id), conn=conn))
    return False


def _is_build_booster_item(item_key: str) -> bool:
    return _time_booster_target(item_key) == "build"


def _apply_build_time_boost(
    planet_id: int,
    user_id: int,
    seconds: int,
    *,
    conn,
    now: Optional[float] = None,
) -> Optional[Effect]:
    return apply_build_queue_booster(
        conn,
        int(user_id),
        int(planet_id),
        int(seconds),
        now=now,
    )


def _apply_research_time_boost(
    user_id: int,
    seconds: int,
    *,
    conn,
    now: Optional[float] = None,
) -> Optional[Effect]:
    return apply_research_queue_booster(
        conn,
        int(user_id),
        int(seconds),
        now=now,
    )


def _apply_shipyard_time_boost(
    planet_id: int,
    user_id: int,
    seconds: int,
    *,
    conn,
    now: Optional[float] = None,
) -> Optional[Effect]:
    return apply_shipyard_queue_booster(
        conn,
        int(user_id),
        int(planet_id),
        int(seconds),
        now=now,
    )


def _apply_time_boost(
    target: str,
    seconds: int,
    *,
    user_id: int,
    planet_id: int,
    conn,
) -> Optional[Effect]:
    if target == "build":
        return _apply_build_time_boost(planet_id, user_id, seconds, conn=conn)
    if target == "research":
        return _apply_research_time_boost(user_id, seconds, conn=conn)
    if target == "shipyard":
        return _apply_shipyard_time_boost(planet_id, user_id, seconds, conn=conn)
    return None


def _apply_resource_effect(
    planet_id: int,
    effect: Mapping[str, Any],
    *,
    conn,
) -> Effect:
    metal = int(effect.get("metal") or 0)
    crystal = int(effect.get("crystal") or 0)
    fuel = int(effect.get("fuel_cells") or 0)
    _credit_planet_resources(planet_id, metal=metal, crystal=crystal, fuel_cells=fuel, conn=conn)
    if metal > 0:
        return {"kind": "resource", "resource_key": "metal", "amount": metal}
    if crystal > 0:
        return {"kind": "resource", "resource_key": "crystal", "amount": crystal}
    return {"kind": "resource", "resource_key": "fuel_cells", "amount": fuel}


def _apply_planet_xp_effect(
    planet_id: int,
    xp: int,
    *,
    conn,
) -> Effect:
    from .planet_evolution.planet_level import add_planet_xp

    result = add_planet_xp(int(planet_id), int(xp), conn, reason="inventory_item")
    return {
        "kind": "planet_xp",
        "xp_gained": int(result.get("xp_gained") or 0),
        "planet_level": int(result.get("planet_level") or 1),
        "planet_xp": int(result.get("planet_xp") or 0),
    }


def _apply_production_grant(
    user_id: int,
    planet_id: int,
    effect: Mapping[str, Any],
    *,
    conn,
) -> Effect:
    from .logic import get_building_production_per_hour
    from .models import get_planet_buildings, get_research_levels

    pct = float(effect.get("pct") or 0) / 100.0
    hours = float(effect.get("hours") or 1)
    buildings = get_planet_buildings(int(planet_id), conn=conn)
    research = get_research_levels(user_id=int(user_id), conn=conn)
    prod = get_building_production_per_hour(buildings, 1.0, research=research)
    metal_amt = int(prod.get("metal_mine", 0) or 0)
    crystal_amt = int(prod.get("crystal_mine", 0) or 0)
    grant_metal = max(0, int(metal_amt * pct * hours))
    grant_crystal = max(0, int(crystal_amt * pct * hours))
    if grant_metal <= 0 and grant_crystal <= 0:
        grant_metal = max(1000, int(10_000 * pct))
        grant_crystal = max(500, int(5_000 * pct))
    _credit_planet_resources(
        planet_id,
        metal=grant_metal,
        crystal=grant_crystal,
        conn=conn,
    )
    return {
        "kind": "production_grant",
        "metal": grant_metal,
        "crystal": grant_crystal,
        "pct": int(effect.get("pct") or 0),
        "hours": hours,
    }


def _apply_research_instant(user_id: int, *, conn) -> Optional[Effect]:
    from .models import get_research_queue_rows
    from .queue_engine import finish_due_work_once, finish_player_research_jobs

    finish_due_work_once(
        int(user_id),
        conn=conn,
        source="inventory_use",
        dedup=False,
        manage_transaction=False,
    )
    rows = get_research_queue_rows(int(user_id), conn=conn)
    if not rows:
        return None
    head = rows[0]
    tech_key = str(head["tech_key"])
    now = time.time()
    finish_at = float(head["finish_at"] or 0)
    if finish_at <= now:
        finish_player_research_jobs(int(user_id), conn, now)
        return {"kind": "research_instant", "tech_key": tech_key}
    cur = conn.cursor()
    cur.execute(
        "UPDATE research_queue SET finish_at = ? WHERE id = ?;",
        (now, int(head["id"])),
    )
    finish_player_research_jobs(int(user_id), conn, now)
    return {"kind": "research_instant", "tech_key": tech_key}


def _apply_blueprint_unlock(
    user_id: int,
    item_key: str,
    spec: Mapping[str, Any],
    *,
    conn,
) -> Optional[Effect]:
    if not unlocks_schema_ready(conn):
        return None
    unlock_key = str(spec.get("unlock_key") or item_key)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id FROM player_unlocks
        WHERE user_id = ? AND unlock_key = ? LIMIT 1;
        """,
        (int(user_id), unlock_key),
    )
    if cur.fetchone():
        return None
    now = float(time.time())
    cur.execute(
        """
        INSERT INTO player_unlocks (user_id, unlock_key, source_item_key, created_at)
        VALUES (?, ?, ?, ?);
        """,
        (int(user_id), unlock_key, str(item_key), now),
    )
    return {"kind": "blueprint_unlock", "unlock_key": unlock_key, "source_item_key": str(item_key)}


def _resolve_use_spec(item_key: str) -> Tuple[Optional[str], Dict[str, Any]]:
    key = str(item_key)
    if item_is_collectible(key) or item_is_craft_material(key) or item_is_exchange_material(key):
        return None, {}
    meta = item_catalog_entry(key)
    kind = resolve_item_use_kind(key)
    if not kind or kind in ("collectible", "craft_material", "exchange_material"):
        return None, {}
    effect = dict(meta.get("use_effect") or {})
    if key in BOOSTER_TIME_SECONDS:
        kind = "time_boost"
        from .inventory_catalog import BOOSTER_QUEUE_TARGET

        effect = {
            "target": BOOSTER_QUEUE_TARGET.get(key, "build"),
            "seconds": int(BOOSTER_TIME_SECONDS[key]),
        }
    return kind, effect


def _apply_single_use(
    user_id: int,
    planet_id: int,
    item_key: str,
    *,
    conn,
) -> Optional[Effect]:
    kind, effect = _resolve_use_spec(item_key)
    if not kind:
        return None
    spec = (item_catalog_entry(item_key).get("use_effect") or {}) if kind != "time_boost" else effect

    if kind == "resource":
        return _apply_resource_effect(planet_id, effect, conn=conn)
    if kind == "planet_xp":
        return _apply_planet_xp_effect(planet_id, int(effect.get("xp") or 0), conn=conn)
    if kind == "time_boost":
        from .timekeeper import credit_from_booster_item

        credited = credit_from_booster_item(user_id, item_key, conn=conn)
        if credited is None:
            return None
        return credited
    if kind == "research_datacore":
        return apply_datacore_research_boost(conn, user_id, item_key)
    if kind == "production_grant":
        return _apply_production_grant(user_id, planet_id, effect, conn=conn)
    if kind == "research_instant":
        return _apply_research_instant(user_id, conn=conn)
    if kind == "blueprint":
        full_spec = dict(ITEM_CATALOG.get(item_key) or {})
        return _apply_blueprint_unlock(user_id, item_key, full_spec, conn=conn)
    if kind in (
        "research_pct_boost",
        "energy_pct_boost",
        "fleet_speed_pct_boost",
        "expedition_loot_pct_boost",
        "container_luck_boost",
        "production_pct_boost",
    ):
        from .inventory_boosters import activate_inventory_booster

        return activate_inventory_booster(user_id, item_key, conn=conn)
    return None


# Late import to avoid circular ref in blueprint branch
from .inventory_catalog import ITEM_CATALOG  # noqa: E402


def deposit_timekeeper_domain(
    user_id: int,
    domain: str,
    *,
    conn,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """One-click deposit of all legacy time boosters for a domain into Timekeeper."""
    if not inventory_schema_ready(conn):
        return False, "inventory_unavailable", None
    from .timekeeper import deposit_legacy_domain

    ok, reason, result = deposit_legacy_domain(int(user_id), domain, conn=conn)
    if not ok or not result:
        return ok, reason, None
    effect = dict(result.get("effect") or {})
    effect.update(_effect_message(effect))
    out = dict(result)
    out["effect"] = effect
    out["effects"] = [effect]
    return True, "item_use_ok", out


def use_inventory_item(
    user_id: int,
    planet_id: int,
    item_key: str,
    amount: int = 1,
    *,
    conn,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    if not inventory_schema_ready(conn):
        return False, "inventory_unavailable", None

    key = str(item_key or "").strip()
    if not is_known_item_key(key):
        return False, "invalid_item", None

    from game.inventory_classification import item_is_locked_planned

    if item_is_locked_planned(key):
        return False, "item_locked_planned", None
    if not item_is_usable(key):
        return False, "item_not_usable", None

    owned = _inventory_amount(user_id, key, conn=conn)
    use_count = _clamp_amount(amount, owned)
    if use_count <= 0 or owned < use_count:
        return False, "insufficient_items", None

    lock_planet_for_update(conn, int(planet_id))
    effects: List[Effect] = []
    consumed = 0

    for _ in range(use_count):
        effect = _apply_single_use(user_id, planet_id, key, conn=conn)
        if effect is None:
            break
        if not _debit_inventory_item(user_id, key, 1, conn=conn):
            break
        consumed += 1
        effects.append(effect)

    if consumed <= 0:
        fail_reason = _use_fail_reason(key)
        return False, fail_reason, None

    merged = _merge_effects(effects)
    return True, "item_use_ok", {
        "item_key": key,
        "consumed": consumed,
        "effects": effects,
        "effect": merged,
    }


def _merge_effects(effects: List[Effect]) -> Effect:
    if not effects:
        return {}
    if len(effects) == 1:
        out = dict(effects[0])
        out.update(_effect_message(out))
        return out
    kind = str(effects[0].get("kind") or "")
    if kind == "timekeeper_credit":
        total = sum(int(e.get("seconds_credited") or 0) for e in effects)
        out = {
            "kind": "timekeeper_credit",
            "seconds_credited": total,
            "count": len(effects),
            "balance_sec": int(effects[-1].get("balance_sec") or 0),
            "label": str(effects[-1].get("label") or ""),
        }
        out.update(_effect_message(out))
        return out
    if kind == "time_boost":
        total = sum(int(e.get("seconds_reduced") or 0) for e in effects)
        out = {
            "kind": "time_boost",
            "target": str(effects[0].get("target") or "build"),
            "seconds_reduced": total,
            "count": len(effects),
        }
        out.update(_effect_message(out))
        return out
    if kind == "resource":
        out = dict(effects[-1])
        out["amount"] = sum(int(e.get("amount") or 0) for e in effects)
        out["count"] = len(effects)
        out.update(_effect_message(out))
        return out
    if kind == "planet_xp":
        out = dict(effects[-1])
        out["xp_gained"] = sum(int(e.get("xp_gained") or 0) for e in effects)
        out["count"] = len(effects)
        out.update(_effect_message(out))
        return out
    out = dict(effects[-1])
    out["count"] = len(effects)
    out.update(_effect_message(out))
    return out


def exchange_inventory_item(
    user_id: int,
    recipe_key: str,
    amount: int = 1,
    *,
    conn,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    if not inventory_schema_ready(conn):
        return False, "inventory_unavailable", None

    rkey = str(recipe_key or "").strip()
    recipe = EXCHANGE_RECIPES.get(rkey)
    if not recipe:
        return False, "invalid_recipe", None

    input_key = str(recipe.get("input_key") or "")
    input_each = int(recipe.get("input_amount") or 0)
    output_key = str(recipe.get("output_key") or "")
    output_each = int(recipe.get("output_amount") or 1)
    if input_each <= 0 or not input_key or not output_key:
        return False, "invalid_recipe", None

    exchange_count = max(1, min(int(amount), 100))
    total_input = input_each * exchange_count
    total_output = output_each * exchange_count

    owned = _inventory_amount(user_id, input_key, conn=conn)
    if owned < total_input:
        return False, "insufficient_materials", None

    if not _debit_inventory_item(user_id, input_key, total_input, conn=conn):
        return False, "insufficient_materials", None

    grant_inventory_item(user_id, output_key, total_output, conn=conn)

    effect: Effect = {
        "kind": "exchange",
        "recipe_key": rkey,
        "input_key": input_key,
        "input_amount": total_input,
        "output_key": output_key,
        "output_amount": total_output,
    }
    effect.update(_effect_message(effect))
    return True, "exchange_ok", {
        "recipe_key": rkey,
        "exchanged": exchange_count,
        "exchange": {
            "input_key": input_key,
            "input_amount": total_input,
            "output_key": output_key,
            "output_amount": total_output,
        },
        "effect": effect,
    }


def craft_inventory_item(
    user_id: int,
    recipe_key: str,
    amount: int = 1,
    *,
    conn,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    if not inventory_schema_ready(conn):
        return False, "inventory_unavailable", None

    rkey = str(recipe_key or "").strip()
    recipe = CRAFT_RECIPES.get(rkey)
    if not recipe:
        return False, "invalid_recipe", None

    craft_count = max(1, min(int(amount), 100))
    requires = dict(recipe.get("requires") or {})
    output_key = str(recipe.get("output_key") or rkey)
    output_each = int(recipe.get("output_amount") or 1)

    for mat_key, per_craft in requires.items():
        needed = int(per_craft) * craft_count
        owned = _inventory_amount(user_id, mat_key, conn=conn)
        if owned < needed:
            return False, "insufficient_materials", None

    for mat_key, per_craft in requires.items():
        needed = int(per_craft) * craft_count
        if not _debit_inventory_item(user_id, mat_key, needed, conn=conn):
            return False, "insufficient_materials", None

    total_out = output_each * craft_count
    grant_inventory_item(user_id, output_key, total_out, conn=conn)

    effect: Effect = {
        "kind": "craft",
        "recipe_key": rkey,
        "output_key": output_key,
        "amount": total_out,
    }
    effect.update(_effect_message(effect))
    return True, "craft_ok", {
        "recipe_key": rkey,
        "crafted": craft_count,
        "output_key": output_key,
        "output_amount": total_out,
        "effect": effect,
    }


def enrich_inventory_item_row(
    row: Mapping[str, Any],
    *,
    user_id: Optional[int] = None,
    planet_id: Optional[int] = None,
    conn=None,
) -> Dict[str, Any]:
    """Attach use/craft/exchange/collectible metadata for UI."""
    out = dict(row)
    key = str(out.get("item_key") or "")
    owned = int(out.get("amount") or 0)
    from game.inventory_classification import classify_inventory_item
    from game.inventory_catalog import (
        ITEM_CATALOG,
        craft_recipes_for_material,
        resolve_item_use_role,
    )

    classification = classify_inventory_item(key)
    out.update(classification)
    role = classification.get("use_role") or resolve_item_use_role(key)
    if role:
        out["use_role"] = role
    out["collectible"] = bool(classification.get("collectible"))
    out["craft_material"] = item_is_craft_material(key)
    out["exchange_material"] = item_is_exchange_material(key)
    out["trade_material"] = bool(classification.get("trade_material"))
    out["locked_planned"] = bool(classification.get("locked_planned"))
    out["instant_use"] = bool(classification.get("instant_use"))
    out["duration_effect"] = bool(classification.get("duration_effect"))
    out["usable"] = bool(classification.get("usable"))
    use_kind = classification.get("use_kind") or resolve_item_use_kind(key)
    if use_kind:
        out["use_kind"] = use_kind
    if classification.get("use_hint_key"):
        out["use_hint_key"] = str(classification["use_hint_key"])

    spec = ITEM_CATALOG.get(key) or {}
    if spec.get("exchange_endgame"):
        out["exchange_endgame"] = True

    if _is_time_booster_item(key):
        from .timekeeper import schema_ready as timekeeper_schema_ready

        out["timekeeper_deposit"] = True
        out["booster_seconds"] = int(BOOSTER_TIME_SECONDS.get(key) or 0)
        if not timekeeper_schema_ready(conn):
            out["usable"] = False
            out["use_block_reason"] = "timekeeper_unavailable"

    if (
        is_research_datacore_item(key)
        and user_id is not None
        and conn is not None
    ):
        if not datacore_has_usable_target(int(user_id), key, conn=conn):
            out["usable"] = False
            out["use_block_reason"] = _datacore_fail_reason(key)

    recipes = craft_recipes_for_material(key)
    if recipes:
        progress: List[Dict[str, Any]] = []
        for rec in recipes:
            progress.append(
                {
                    "recipe_key": rec["recipe_key"],
                    "output_key": rec["output_key"],
                    "name_key": rec["name_key"],
                    "owned": owned,
                    "required": int(rec["required_amount"]),
                    "can_craft": owned >= int(rec["required_amount"]),
                }
            )
        out["craft_progress"] = progress
        out["can_craft"] = any(p["can_craft"] for p in progress)

    exchange_recipes = exchange_recipes_for_material(key)
    if exchange_recipes:
        ex_progress: List[Dict[str, Any]] = []
        for rec in exchange_recipes:
            req = int(rec["input_amount"])
            ex_progress.append(
                {
                    "recipe_key": rec["recipe_key"],
                    "input_key": rec["input_key"],
                    "output_key": rec["output_key"],
                    "name_key": rec["name_key"],
                    "owned": owned,
                    "required": req,
                    "output_amount": int(rec["output_amount"]),
                    "can_exchange": owned >= req,
                }
            )
        out["exchange_progress"] = ex_progress
        out["can_exchange"] = any(p["can_exchange"] for p in ex_progress)

    if (
        classification.get("prestige_only")
        and user_id is not None
        and conn is not None
    ):
        from game.collector_catalog import prestige_milestone_for_item
        from game.collector_exchange import get_lifetime_stats

        milestone = prestige_milestone_for_item(key)
        if milestone:
            lifetime = int(
                (get_lifetime_stats(int(user_id), conn=conn).get(key) or {}).get(
                    "lifetime_acquired"
                )
                or 0
            )
            required = int(milestone.get("threshold") or 0)
            unlocked = lifetime >= required > 0
            reward = milestone.get("unlock_reward") or {}
            out["prestige_progress"] = {
                "badge_key": str(milestone.get("badge_key") or ""),
                "badge_name_key": str(
                    milestone.get("badge_name_key")
                    or f"playercard_badge_{milestone.get('badge_key')}"
                ),
                "owned": lifetime,
                "required": required,
                "unlocked": unlocked,
                "progress_pct": min(100, int((lifetime * 100) // required)) if required > 0 else 0,
                "reward_key": str(reward.get("reward_key") or ""),
                "reward_amount": int(reward.get("amount") or 0),
            }
            out["use_hint_key"] = (
                "inv_hint_collector_prestige_done"
                if unlocked
                else "inv_hint_collector_prestige"
            )

    return out
