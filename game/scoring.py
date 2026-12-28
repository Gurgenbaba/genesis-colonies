"""Empire score helpers — combat destruction prestige, military aggregate."""

from __future__ import annotations

from typing import Dict, Mapping


def compute_destroyed_raw_from_losses(losses: Mapping[str, int]) -> int:
    """Lifetime combat prestige points from eliminated units (canonical resource_score).

    Sums raw metal/crystal/fuel_cells across *all* destroyed units first and
    floors once at the end (same aggregate-then-floor approach as
    ``add_score_from_cost_dicts``), instead of flooring each unit's own build
    cost individually and multiplying by quantity. The per-unit-floor variant
    silently scored 0 prestige for any unit whose cost sits below a single
    divisor (e.g. sentinel_turret at 250 metal / 125 crystal) no matter how
    many were destroyed — losing real "resource wealth destroyed" signal
    (GC-STABILIZE-002).
    """
    from .defense_defs import is_known_defense_key, unit_build_cost
    from .fleet_defs import canonical_ship_key, get_ship
    from .resource_score import normalize_cost_dict, score_from_resources
    from .troop_defs import is_known_troop_key, troop_train_cost

    total_metal = 0
    total_crystal = 0
    total_fuel = 0
    for raw_key, raw_qty in losses.items():
        lost = max(0, int(raw_qty))
        if lost <= 0:
            continue
        key = str(raw_key)
        if is_known_defense_key(key):
            cost = unit_build_cost(key)
        elif is_known_troop_key(key):
            cost = troop_train_cost(key)
        else:
            spec = get_ship(canonical_ship_key(key)) or {}
            cost = spec.get("build_cost") or {}
        normalized = normalize_cost_dict(cost)
        total_metal += normalized["metal"] * lost
        total_crystal += normalized["crystal"] * lost
        total_fuel += normalized["fuel_cells"] * lost
    return max(0, int(score_from_resources(total_metal, total_crystal, total_fuel)))


def get_destroyed_raw(player_id: int, *, conn) -> int:
    """Cumulative destroyed-unit raw score persisted on ``player_scores``."""
    from .db import column_exists

    if not column_exists(conn, "player_scores", "score_destroyed_raw"):
        return 0
    cur = conn.cursor()
    cur.execute(
        "SELECT score_destroyed_raw FROM player_scores WHERE player_id = ? LIMIT 1;",
        (int(player_id),),
    )
    row = cur.fetchone()
    if not row:
        return 0
    try:
        return max(0, int(row["score_destroyed_raw"] or 0))
    except (TypeError, ValueError):
        return 0


def increment_destroyed_raw(player_id: int, delta: int, *, conn) -> None:
    """Add combat destruction credit with arbitrary-precision Python arithmetic."""
    from .db import column_exists
    from .ranking import backfill_player_score_rows

    add = max(0, int(delta))
    if add <= 0:
        return
    if not column_exists(conn, "player_scores", "score_destroyed_raw"):
        return

    backfill_player_score_rows(conn=conn)
    row = conn.execute(
        "SELECT score_destroyed_raw FROM player_scores WHERE player_id = ? LIMIT 1;",
        (int(player_id),),
    ).fetchone()
    current = max(0, int(row["score_destroyed_raw"] or 0)) if row else 0
    new_value = str(current + add)

    cur = conn.cursor()
    cur.execute(
        "UPDATE player_scores SET score_destroyed_raw = ? WHERE player_id = ?;",
        (new_value, int(player_id)),
    )
    if cur.rowcount <= 0:
        cur.execute(
            """
            INSERT INTO player_scores (
                player_id, score_total, score_buildings, score_research,
                score_destroyed_raw, updated_at
            )
            VALUES (?, '0', '0', '0', ?, strftime('%s','now'));
            """,
            (int(player_id), new_value),
        )


def _lock_score_rows(player_ids, *, conn) -> None:
    """Both score rows of a fight, by ascending player id, before the read-add-write below.

    Also without a credit for one side: a later phase of the same fight may add it, and then the
    second row would be locked out of order. SQLite serializes writers and needs nothing.
    """
    from .db import get_db_backend

    ids = sorted({int(p) for p in player_ids if int(p) > 0})
    if get_db_backend() != "postgres" or not ids:
        return
    marks = ",".join("?" for _ in ids)
    conn.execute(
        f"SELECT player_id FROM player_scores WHERE player_id IN ({marks}) "
        "ORDER BY player_id FOR NO KEY UPDATE;",
        tuple(ids),
    ).fetchall()


def record_combat_outcome(
    *,
    attacker_id: int,
    defender_id: int,
    attacker_losses: Mapping[str, int],
    defender_losses: Mapping[str, int],
    conn,
) -> None:
    """Credit destroyed-unit raw score to each side for units they eliminated.

    GC-COMBAT-ONCE-001: always by ascending player id. Attacker first deadlocked when two players
    hit each other at the same moment.
    """
    atk_id = int(attacker_id)
    def_id = int(defender_id)
    _lock_score_rows((atk_id, def_id), conn=conn)
    credits = {}
    if atk_id > 0 and sum((defender_losses or {}).values()) > 0:
        credits[atk_id] = compute_destroyed_raw_from_losses(defender_losses)
    if def_id > 0 and def_id != atk_id and sum((attacker_losses or {}).values()) > 0:
        credits[def_id] = compute_destroyed_raw_from_losses(attacker_losses)
    for player_id in sorted(credits):
        increment_destroyed_raw(player_id, credits[player_id], conn=conn)


def compute_combat_score(fleet_score: int, defense_score: int) -> int:
    """Active military ranking component (fleet + planetary defense)."""
    return max(0, int(fleet_score or 0)) + max(0, int(defense_score or 0))


def compute_military_score(
    fleet_score: int,
    defense_score: int,
    destroyed_score: int = 0,
) -> int:
    """Combined military ranking: active force + combat destruction credit."""
    return compute_combat_score(fleet_score, defense_score) + max(
        0, int(destroyed_score or 0)
    )


def attach_military_score(scores: Dict[str, int]) -> Dict[str, int]:
    """Return a copy with combat_score, destroyed_score, and military_score."""
    out = dict(scores)
    fleet = int(out.get("fleet_score") or out.get("score_fleet") or 0)
    defense = int(out.get("defense_score") or out.get("score_defense") or 0)
    destroyed = int(out.get("destroyed_score") or 0)
    out["combat_score"] = int(out.get("combat_score") or compute_combat_score(fleet, defense))
    out["destroyed_score"] = destroyed
    out["military_score"] = compute_military_score(fleet, defense, destroyed)
    return out
