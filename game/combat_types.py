"""GC-COMBAT-TYPES-001: selectable weapon and shield types for player-versus-player combat.

Pure rules first (counter circle, gain curve, battle outcome of the choice), storage helpers below.
Numbers and their calculated reasons: ``docs/GC_COMBAT_TYPES.md``. Flag: ``GC_COMBAT_TYPES``.

The rule in one paragraph: every matchup of one side's weapon with the other side's shield has at
most one side that profits. A strong weapon makes its owner land more hits, a weak weapon makes the
shield's owner take fewer hits. How much depends only on the profiting side's strength compared
with the enemy, so the weaker side always profits more than the stronger one.
"""

from __future__ import annotations

import json
import logging
import math
import secrets
import time
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Tuple

logger = logging.getLogger(__name__)

# Index i: WEAPON_TYPES[i] is strong against SHIELD_TYPES[i], weak against SHIELD_TYPES[i + 1].
WEAPON_TYPES: Tuple[str, ...] = ("missile", "pulse", "beam")
SHIELD_TYPES: Tuple[str, ...] = ("mirror", "interceptor", "damper")

MATCH_STRONG = "strong"
MATCH_WEAK = "weak"
MATCH_NEUTRAL = "neutral"
MATCH_OPEN = "open"  # weapon chosen, enemy has no shield type set
MATCH_BLOCKED = "blocked"  # no weapon type set, enemy has a shield type
MATCH_NONE = "none"  # neither side chose

# Gain of the profiting side by its strength (own / enemy), linear between the points.
GAIN_CURVE: Tuple[Tuple[float, float], ...] = ((0.80, 1.35), (1.00, 1.15), (1.25, 1.05))
# Against an enemy who set nothing: this share of the gain, fading out for the stronger side.
OPEN_GAIN_SHARE = 0.5
OPEN_FADE: Tuple[float, float] = (1.00, 1.10)
# Weak-point intel: extra gain per level on a right choice, only for the clearly weaker holder.
INTEL_GAIN_PER_LEVEL = 0.04
INTEL_FADE: Tuple[float, float] = (0.60, 0.85)
INTEL_MAX_LEVEL = 3

# Below this strength a lost attack does not tell the attacker the defender's types.
REVEAL_MIN_STRENGTH = 0.5

PLANET_CHANGE_COOLDOWN_SECONDS = 6 * 3600

INTEL_TTL_SECONDS = 72 * 3600
INTEL_WINDOW_SECONDS = 7 * 24 * 3600
INTEL_MAX_GRANTS_PER_WINDOW = 3
INTEL_MIN_LOST_SHARE = 0.5
INTEL_MIN_FORCE_SHARE = 0.05
INTEL_MAX_FORCE_SHARE = 0.80


@dataclass(frozen=True)
class BattleTypes:
    """Choices of both sides for one battle. ``None`` = nothing chosen."""

    attacker_weapon: Optional[str] = None
    attacker_shield: Optional[str] = None
    defender_weapon: Optional[str] = None
    defender_shield: Optional[str] = None
    attacker_intel_level: int = 0

    @property
    def any_set(self) -> bool:
        return bool(
            self.attacker_weapon or self.attacker_shield or self.defender_weapon or self.defender_shield
        )


def parse_choice(value: Any, allowed: Tuple[str, ...]) -> Tuple[bool, Optional[str]]:
    """``(valid, key)``; empty, ``None`` and ``"none"`` mean "nothing chosen"."""
    if value is None:
        return True, None
    if not isinstance(value, str):
        return False, None
    key = value.strip().lower()
    if key in ("", "none"):
        return True, None
    return (True, key) if key in allowed else (False, None)


def matchup(weapon: Optional[str], shield: Optional[str]) -> str:
    """Outcome from the weapon owner's point of view."""
    if not weapon and not shield:
        return MATCH_NONE
    if not shield:
        return MATCH_OPEN
    if not weapon:
        return MATCH_BLOCKED
    step = (SHIELD_TYPES.index(shield) - WEAPON_TYPES.index(weapon)) % 3
    return (MATCH_STRONG, MATCH_WEAK, MATCH_NEUTRAL)[step]


def _fade(value: float, bounds: Tuple[float, float]) -> float:
    """1 up to the lower bound, 0 from the upper bound on, linear between."""
    low, high = bounds
    return max(0.0, min(1.0, (high - value) / (high - low)))


def choice_gain(strength: float, *, open_enemy: bool = False, intel_level: int = 0) -> float:
    """Factor (>= 1) for the side that profits; ``strength`` = own strength / enemy strength."""
    s = max(0.0, float(strength))
    gain = GAIN_CURVE[-1][1]
    if s <= GAIN_CURVE[0][0]:
        gain = GAIN_CURVE[0][1]
    else:
        for (x0, y0), (x1, y1) in zip(GAIN_CURVE, GAIN_CURVE[1:]):
            if s <= x1:
                gain = y0 + (y1 - y0) * (s - x0) / (x1 - x0)
                break
    if open_enemy:
        return 1.0 + (gain - 1.0) * OPEN_GAIN_SHARE * _fade(s, OPEN_FADE)
    level = max(0, min(INTEL_MAX_LEVEL, int(intel_level or 0)))
    return gain + INTEL_GAIN_PER_LEVEL * level * _fade(s, INTEL_FADE)


def _hit_factor(match: str, *, shooter: float, target: float, shooter_intel: int, target_intel: int) -> float:
    if match == MATCH_STRONG:
        return choice_gain(shooter, intel_level=shooter_intel)
    if match == MATCH_WEAK:
        return 1.0 / choice_gain(target, intel_level=target_intel)
    if match == MATCH_OPEN:
        return choice_gain(shooter, open_enemy=True)
    if match == MATCH_BLOCKED:
        return 1.0 / choice_gain(target, open_enemy=True)
    return 1.0


def resolve_battle_types(types: BattleTypes, *, strength_ratio: float) -> Dict[str, Any]:
    """Hit factors of both sides. ``strength_ratio`` = attacker strength / defender strength."""
    atk = max(1e-6, min(1e6, float(strength_ratio)))
    dfn = 1.0 / atk
    intel = int(types.attacker_intel_level or 0)
    atk_match = matchup(types.attacker_weapon, types.defender_shield)
    def_match = matchup(types.defender_weapon, types.attacker_shield)
    return {
        "attacker": {"weapon": types.attacker_weapon, "shield": types.attacker_shield},
        "defender": {"weapon": types.defender_weapon, "shield": types.defender_shield},
        "attacker_matchup": atk_match,
        "defender_matchup": def_match,
        "attacker_hit_factor": round(
            _hit_factor(atk_match, shooter=atk, target=dfn, shooter_intel=intel, target_intel=0), 4
        ),
        "defender_hit_factor": round(
            _hit_factor(def_match, shooter=dfn, target=atk, shooter_intel=0, target_intel=intel), 4
        ),
        "strength_ratio": round(atk, 4),
        "attacker_intel_level": intel,
    }


def strength_ratio(attacker: Tuple[int, int], defender: Tuple[int, int]) -> float:
    """Attacker / defender strength from ``(total attack, total shield + hull)`` per side.

    Strength is the square root of firepower times staying power: twice the same fleet is exactly
    twice as strong. A side that cannot shoot at all has strength 0.
    """

    def _log(side: Tuple[int, int]) -> Optional[float]:
        fire, tank = side
        if fire <= 0 or tank <= 0:
            return None
        return (math.log(fire) + math.log(tank)) / 2.0

    a, d = _log(attacker), _log(defender)
    if a is None and d is None:
        return 1.0
    if a is None:
        return 1e-6
    if d is None:
        return 1e6
    return math.exp(max(-13.0, min(13.0, a - d)))


# --------------------------------------------------------------------------- storage

_FLEET_COLUMNS = ("combat_weapon", "combat_shield", "combat_target_weapon", "combat_target_shield")


def enabled() -> bool:
    from .config import combat_types_enabled

    return combat_types_enabled()


def schema_ready(conn) -> bool:
    from .db import table_columns, tables_exist

    return tables_exist(conn, ("planet_combat_types", "player_combat_intel")) and set(
        _FLEET_COLUMNS
    ) <= table_columns(conn, "fleet_movements")


def _active(conn) -> bool:
    return enabled() and schema_ready(conn)


def is_npc(player_id: int, *, conn) -> bool:
    from .combat_balance_bots import is_combat_balance_bot_player
    from .pirates.accounts import is_pirate_bot_player

    return is_pirate_bot_player(int(player_id), conn=conn) or is_combat_balance_bot_player(
        int(player_id), conn=conn
    )


def _planet_row(planet_id: int, owner_id: int, *, conn) -> Dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM planet_combat_types WHERE planet_id = ? AND player_id = ? LIMIT 1;",
        (int(planet_id), int(owner_id)),
    ).fetchone()
    return dict(row) if row else {}


def types_catalog() -> Dict[str, Any]:
    """Static description of the circle and the numbers, for UIs."""
    return {
        "weapons": [
            {
                "key": w,
                "name_key": f"combat_type_weapon_{w}",
                "strong_against": SHIELD_TYPES[i],
                "weak_against": SHIELD_TYPES[(i + 1) % 3],
            }
            for i, w in enumerate(WEAPON_TYPES)
        ],
        "shields": [
            {
                "key": s,
                "name_key": f"combat_type_shield_{s}",
                "strong_against": WEAPON_TYPES[(i - 1) % 3],
                "weak_against": WEAPON_TYPES[i],
            }
            for i, s in enumerate(SHIELD_TYPES)
        ],
        "rules": {
            "gain_curve": [list(point) for point in GAIN_CURVE],
            "open_gain_share": OPEN_GAIN_SHARE,
            "intel_gain_per_level": INTEL_GAIN_PER_LEVEL,
            "planet_change_cooldown_seconds": PLANET_CHANGE_COOLDOWN_SECONDS,
            "reveal_min_strength": REVEAL_MIN_STRENGTH,
        },
    }


def get_planet_types(planet_id: int, player_id: int, *, conn, now: float | None = None) -> Dict[str, Any]:
    """The owner's view of one planet's setting."""
    ts = int(now if now is not None else time.time())
    row = _planet_row(planet_id, player_id, conn=conn)
    changeable_at = int(row.get("changeable_at") or 0)
    return {
        "planet_id": int(planet_id),
        "weapon": row.get("weapon"),
        "shield": row.get("shield"),
        "changed_at": int(row.get("changed_at") or 0) or None,
        "changeable_at": changeable_at if changeable_at > ts else None,
        "can_change": changeable_at <= ts,
    }


def set_planet_types(
    player_id: int, planet_id: int, weapon: Any, shield: Any, *, conn, now: float | None = None
) -> Tuple[bool, str, Dict[str, Any]]:
    """Set both types of an own planet. Runs inside the caller's write transaction."""
    if not enabled():
        return False, "combat_types_disabled", {}
    if not schema_ready(conn):
        return False, "combat_types_unavailable", {}
    ok_w, new_weapon = parse_choice(weapon, WEAPON_TYPES)
    ok_s, new_shield = parse_choice(shield, SHIELD_TYPES)
    if not ok_w or not ok_s:
        return False, "invalid_combat_type", {}
    from .db import lock_planet_for_update

    lock_planet_for_update(conn, int(planet_id))
    owned = conn.execute(
        "SELECT id FROM planets WHERE id = ? AND player_id = ? LIMIT 1;", (int(planet_id), int(player_id))
    ).fetchone()
    if not owned:
        return False, "planet_not_found", {}

    ts = int(now if now is not None else time.time())
    row = _planet_row(planet_id, player_id, conn=conn)
    if row.get("weapon") == new_weapon and row.get("shield") == new_shield:
        return True, "", get_planet_types(planet_id, player_id, conn=conn, now=ts)
    if int(row.get("changeable_at") or 0) > ts:
        return False, "combat_types_cooldown", get_planet_types(planet_id, player_id, conn=conn, now=ts)

    def _hint(old: Any, new: Optional[str], old_hint: Any, allowed: Tuple[str, ...]) -> Optional[str]:
        # The type a spy may rule out. Kept while the choice stays, or two spies would know it all.
        if new is None:
            return None
        if old == new and old_hint:
            return str(old_hint)
        return secrets.choice([x for x in allowed if x != new])

    conn.execute(
        """
        INSERT INTO planet_combat_types (
            planet_id, player_id, weapon, shield, weapon_ruled_out, shield_ruled_out,
            changed_at, changeable_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(planet_id) DO UPDATE SET
            player_id = excluded.player_id, weapon = excluded.weapon, shield = excluded.shield,
            weapon_ruled_out = excluded.weapon_ruled_out, shield_ruled_out = excluded.shield_ruled_out,
            changed_at = excluded.changed_at, changeable_at = excluded.changeable_at;
        """,
        (
            int(planet_id),
            int(player_id),
            new_weapon,
            new_shield,
            _hint(row.get("weapon"), new_weapon, row.get("weapon_ruled_out"), WEAPON_TYPES),
            _hint(row.get("shield"), new_shield, row.get("shield_ruled_out"), SHIELD_TYPES),
            ts,
            ts + PLANET_CHANGE_COOLDOWN_SECONDS,
        ),
    )
    return True, "", get_planet_types(planet_id, player_id, conn=conn, now=ts)


def store_fleet_choice(
    movement_id: int,
    *,
    attacker_id: int,
    target_planet_id: Any,
    weapon: Optional[str],
    shield: Optional[str],
    conn,
) -> bool:
    """Attach both sides' choices to a departing attack (flag on, player targets only).

    The defender's setting is copied at departure, so changing it can never react to a fleet that is
    already on its way.
    """
    if not target_planet_id or not _active(conn):
        return False
    target = conn.execute(
        "SELECT player_id FROM planets WHERE id = ? LIMIT 1;", (int(target_planet_id),)
    ).fetchone()
    defender_id = int(target["player_id"] or 0) if target else 0
    if defender_id <= 0 or defender_id == int(attacker_id):
        return False
    row = _planet_row(int(target_planet_id), defender_id, conn=conn)
    values = (weapon, shield, row.get("weapon"), row.get("shield"))
    if not any(values):
        return False
    if is_npc(attacker_id, conn=conn) or is_npc(defender_id, conn=conn):
        return False
    conn.execute(
        """
        UPDATE fleet_movements
        SET combat_weapon = ?, combat_shield = ?, combat_target_weapon = ?, combat_target_shield = ?
        WHERE id = ?;
        """,
        (*values, int(movement_id)),
    )
    return True


def battle_types_for_movement(
    movement_id: int, *, attacker_id: int, defender_id: int, conn
) -> Optional[BattleTypes]:
    """Types of an arriving attack; ``None`` for flag off, older fleets and fights without a choice."""
    if int(defender_id) <= 0 or not _active(conn):
        return None
    row = conn.execute(
        """
        SELECT combat_weapon, combat_shield, combat_target_weapon, combat_target_shield, departure_at
        FROM fleet_movements WHERE id = ? LIMIT 1;
        """,
        (int(movement_id),),
    ).fetchone()
    if not row:
        return None

    def _known(value: Any, allowed: Tuple[str, ...]) -> Optional[str]:
        ok, key = parse_choice(value, allowed)
        return key if ok else None

    types = BattleTypes(
        attacker_weapon=_known(row["combat_weapon"], WEAPON_TYPES),
        attacker_shield=_known(row["combat_shield"], SHIELD_TYPES),
        defender_weapon=_known(row["combat_target_weapon"], WEAPON_TYPES),
        defender_shield=_known(row["combat_target_shield"], SHIELD_TYPES),
        # Intel must have been there when the fleet left: it helps planning, not fleets in flight.
        attacker_intel_level=_intel_level_at(attacker_id, defender_id, int(row["departure_at"] or 0), conn=conn),
    )
    return types if types.any_set else None


def after_battle(
    result: Any,
    *,
    attacker_id: int,
    defender_id: int,
    target_planet_id: int,
    conn,
    now: float | None = None,
    fleet_escaped: bool = False,
) -> Optional[Dict[str, Any]]:
    """Use up intel after a real fight; let the defender re-set types the attacker has now seen.

    Returns ``{"level": n}`` if the WINNER held intel against the loser. That goes into the loser's
    report and is the only way anybody learns that their weak point was read.
    """
    if int(defender_id) <= 0 or not getattr(result, "rounds", None) or not _active(conn):
        return None
    seen_at = int(now if now is not None else time.time())
    winner = str(getattr(result, "winner", "") or "")
    revealed = 0
    if fleet_escaped:
        winner = ""  # GC-FLEET-EVADE-001: the holder did not meet the fleet, so the intel is kept
    if winner == "attacker":
        used = int((getattr(result, "combat_types", None) or {}).get("attacker_intel_level") or 0)
        revealed = used or _intel_level_at(attacker_id, defender_id, seen_at, conn=conn)
    elif winner == "defender":
        revealed = _intel_level_at(defender_id, attacker_id, seen_at, conn=conn)
    if not fleet_escaped:
        conn.execute(
            "UPDATE player_combat_intel SET expires_at = 0 WHERE player_id = ? AND target_player_id = ?;",
            (int(attacker_id), int(defender_id)),
        )
    info = getattr(result, "combat_types", None)
    if info and types_revealed(info, winner=str(getattr(result, "winner", "") or "")):
        ts = int(now if now is not None else time.time())
        conn.execute(
            """
            UPDATE planet_combat_types SET changeable_at = ?
            WHERE planet_id = ? AND player_id = ? AND changeable_at > ?;
            """,
            (ts, int(target_planet_id), int(defender_id), ts),
        )
    return {"level": revealed} if revealed else None


def types_revealed(info: Mapping[str, Any], *, winner: str) -> bool:
    """Whether the attacker learns the defender's types: by winning or by a serious attack."""
    return winner == "attacker" or float(info.get("strength_ratio") or 0.0) >= REVEAL_MIN_STRENGTH


def report_block(info: Mapping[str, Any], *, winner: str, perspective: str) -> Dict[str, Any]:
    """``metadata["combat_types"]`` of a combat report. A one-ship scout attack learns nothing."""
    block = {key: (dict(val) if isinstance(val, Mapping) else val) for key, val in dict(info).items()}
    block["defender_hidden"] = False
    if perspective == "defender" and winner != "attacker" and int(block.get("attacker_intel_level") or 0):
        # Secret until the holder wins: show the fight as if there had been no intel.
        plain = resolve_battle_types(
            BattleTypes(
                block["attacker"]["weapon"],
                block["attacker"]["shield"],
                block["defender"]["weapon"],
                block["defender"]["shield"],
            ),
            strength_ratio=float(block["strength_ratio"]),
        )
        block.update({k: plain[k] for k in ("attacker_hit_factor", "defender_hit_factor", "attacker_intel_level")})
    if perspective == "attacker" and not types_revealed(info, winner=winner):
        block.update(
            defender={"weapon": None, "shield": None},
            attacker_matchup=None,
            defender_matchup=None,
            attacker_hit_factor=None,
            defender_hit_factor=None,
            defender_hidden=True,
        )
    return block


def spy_block(planet_id: int, owner_id: int, *, viewer_id: int, conn) -> Optional[Dict[str, Any]]:
    """What a spy report tells: whether a type is set, and one type that it is NOT."""
    if int(owner_id) <= 0 or not _active(conn):
        return None
    row = _planet_row(planet_id, owner_id, conn=conn)
    exact = int(viewer_id) == int(owner_id) or bool(get_intel(viewer_id, owner_id, conn=conn))

    def _side(key: str) -> Dict[str, Any]:
        chosen = row.get(key)
        return {
            "set": bool(chosen),
            "type": chosen if exact else None,
            "ruled_out": row.get(f"{key}_ruled_out") if chosen and not exact else None,
        }

    return {"exact": exact, "weapon": _side("weapon"), "shield": _side("shield")}


def spy_lines(block: Mapping[str, Any], tr) -> list[str]:
    lines: list[str] = []
    for key in ("weapon", "shield"):
        side = dict(block.get(key) or {})
        label = tr(f"combat_types_{key}_label", key.capitalize())
        if not side.get("set"):
            text = tr("combat_types_spy_unset", "nothing set")
        elif side.get("type"):
            text = tr(f"combat_type_{key}_{side['type']}", str(side["type"]))
        else:
            ruled_out = str(side.get("ruled_out") or "")
            text = tr("combat_types_spy_not", "not %(type)s", type=tr(f"combat_type_{key}_{ruled_out}", ruled_out))
        lines.append(f"{label}: {text}")
    return lines


# --------------------------------------------------------------------------- weak-point intel


def _intel_level_at(player_id: int, target_player_id: int, at: int, *, conn) -> int:
    row = conn.execute(
        """
        SELECT level FROM player_combat_intel
        WHERE player_id = ? AND target_player_id = ? AND created_at <= ? AND expires_at > ? LIMIT 1;
        """,
        (int(player_id), int(target_player_id), int(at), int(at)),
    ).fetchone()
    return max(0, min(INTEL_MAX_LEVEL, int(row["level"] or 0))) if row else 0


def get_intel(player_id: int, target_player_id: int, *, conn, now: float | None = None) -> Optional[Dict[str, Any]]:
    """Active intel of ``player_id`` against exactly ``target_player_id``, or ``None``."""
    if not _active(conn):
        return None
    ts = int(now if now is not None else time.time())
    level = _intel_level_at(player_id, target_player_id, ts, conn=conn)
    if not level:
        return None
    row = conn.execute(
        """
        SELECT source_report, created_at, expires_at FROM player_combat_intel
        WHERE player_id = ? AND target_player_id = ? LIMIT 1;
        """,
        (int(player_id), int(target_player_id)),
    ).fetchone()
    return {
        "player_id": int(player_id),
        "target_player_id": int(target_player_id),
        "level": level,
        "source_report": int(row["source_report"]),
        "created_at": int(row["created_at"]),
        "expires_at": int(row["expires_at"]),
    }


def units_value(*stocks: Any) -> int:
    from .defense_defs import get_defense, is_known_defense_key
    from .fleet_defs import get_ship

    total = 0
    for stock in stocks:
        for key, qty in dict(stock or {}).items():
            spec = (get_defense(str(key)) if is_known_defense_key(str(key)) else get_ship(str(key))) or {}
            cost = sum(int(v or 0) for v in (spec.get("build_cost") or {}).values())
            total += max(0, int(qty or 0)) * cost
    return total


def _lost_fight_error(player_id: int, target_player_id: int, report_id: int, *, conn, ts: int) -> str:
    """Empty string if the report proves a real, clearly lost fight against exactly this opponent."""
    row = conn.execute(
        """
        SELECT metadata_json, created_at FROM player_messages
        WHERE id = ? AND recipient_player_id = ? AND category = 'combat' LIMIT 1;
        """,
        (int(report_id), int(player_id)),
    ).fetchone()
    if not row:
        return "source_not_found"
    try:
        meta = json.loads(str(row["metadata_json"] or "{}"))
    except ValueError:
        return "source_not_found"
    if int(row["created_at"] or 0) < ts - INTEL_WINDOW_SECONDS:
        return "source_too_old"
    attacker, defender = int(meta.get("attacker_id") or 0), int(meta.get("defender_id") or 0)
    planet_force = (meta.get("defending_ships"), meta.get("defending_defense"))
    if (attacker, defender) == (int(player_id), int(target_player_id)):
        won_by_target = meta.get("winner") == "defender"
        own, own_lost, enemy = (
            units_value(meta.get("attacking_ships")),
            units_value(meta.get("attacker_losses")),
            units_value(*planet_force),
        )
    elif (attacker, defender) == (int(target_player_id), int(player_id)):
        won_by_target = meta.get("winner") == "attacker"
        own, own_lost, enemy = (
            units_value(*planet_force),
            units_value(meta.get("defender_losses")),
            units_value(meta.get("attacking_ships")),
        )
    else:
        return "source_other_opponent"
    if not won_by_target:
        return "source_not_lost"
    if own < enemy * INTEL_MIN_FORCE_SHARE or own_lost < own * INTEL_MIN_LOST_SHARE or own <= 0:
        return "source_not_a_real_fight"
    if own > enemy * INTEL_MAX_FORCE_SHARE:
        return "not_weaker"
    return ""


def grant_intel(
    player_id: int,
    target_player_id: int,
    level: int,
    *,
    conn,
    source: int,
    now: float | None = None,
) -> Tuple[bool, str]:
    """Give ``player_id`` weak-point intel against ``target_player_id``. ``(granted, reason)``.

    ``source`` is the id of the holder's OWN combat report (``player_messages.id``) of the lost fight.
    The report is checked here, so the caller cannot hand out intel without a real defeat. Call it
    inside a write transaction. Guards against two accounts feeding each other: one grant per
    opponent and week, no grant in both directions within a week, three grants per week in total.
    """
    if not enabled():
        return False, "disabled"
    if not schema_ready(conn):
        return False, "unavailable"
    try:
        pid, target, lvl, report_id = int(player_id), int(target_player_id), int(level), int(source)
    except (TypeError, ValueError):
        return False, "invalid"
    if pid <= 0 or target <= 0 or pid == target or not 1 <= lvl <= INTEL_MAX_LEVEL:
        return False, "invalid"
    if is_npc(pid, conn=conn) or is_npc(target, conn=conn):
        return False, "not_a_player"
    ts = int(now if now is not None else time.time())
    error = _lost_fight_error(pid, target, report_id, conn=conn, ts=ts)
    if error:
        return False, error

    since = ts - INTEL_WINDOW_SECONDS
    rows = conn.execute(
        """
        SELECT player_id, target_player_id FROM player_combat_intel
        WHERE created_at > ? AND (player_id = ? OR (player_id = ? AND target_player_id = ?));
        """,
        (since, pid, target, pid),
    ).fetchall()
    own = [int(r["target_player_id"]) for r in rows if int(r["player_id"]) == pid]
    if target in own:
        return False, "pair_cooldown"
    if len(rows) > len(own):
        return False, "mutual_blocked"
    if len(own) >= INTEL_MAX_GRANTS_PER_WINDOW:
        return False, "weekly_limit"
    cur = conn.execute(
        """
        INSERT INTO player_combat_intel (
            player_id, target_player_id, level, source_report, created_at, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(player_id, target_player_id) DO UPDATE SET
            level = excluded.level, source_report = excluded.source_report,
            created_at = excluded.created_at, expires_at = excluded.expires_at
        WHERE player_combat_intel.created_at <= ?;
        """,
        (pid, target, lvl, report_id, ts, ts + INTEL_TTL_SECONDS, since),
    )
    return (True, "") if int(cur.rowcount or 0) > 0 else (False, "pair_cooldown")


def target_view(player_id: int, target_planet_id: int, *, conn, now: float | None = None) -> Dict[str, Any]:
    """Planning help for an attack: the opponent's current types, only for holders of intel."""
    target = conn.execute(
        "SELECT player_id FROM planets WHERE id = ? LIMIT 1;", (int(target_planet_id),)
    ).fetchone()
    owner = int(target["player_id"] or 0) if target else 0
    intel = get_intel(player_id, owner, conn=conn, now=now) if owner > 0 and owner != int(player_id) else None
    if not intel:
        return {"planet_id": int(target_planet_id), "intel": None, "types": None}
    row = _planet_row(target_planet_id, owner, conn=conn)
    return {
        "planet_id": int(target_planet_id),
        "intel": {"level": intel["level"], "expires_at": intel["expires_at"]},
        "types": {"weapon": row.get("weapon"), "shield": row.get("shield")},
    }


def forget_player(conn, player_id: int) -> None:
    """Account wipe or deletion: drop settings and intel from and about this player."""
    from .db import table_exists

    pid = int(player_id)
    if table_exists(conn, "planet_combat_types"):
        conn.execute("DELETE FROM planet_combat_types WHERE player_id = ?;", (pid,))
    if table_exists(conn, "player_combat_intel"):
        conn.execute(
            "DELETE FROM player_combat_intel WHERE player_id = ? OR target_player_id = ?;", (pid, pid)
        )
