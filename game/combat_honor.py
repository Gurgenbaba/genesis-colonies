"""GC-COMBAT-HONOR-001: honour points for attacks, and the titan that helps bullied players.

Attacking a clearly weaker active player costs honour, attacking an equal or stronger one earns
some. Whoever is below ``TITAN_THRESHOLD`` and attacks a clearly weaker active player again meets a
titan on the defender's side; after that fight the honour is back to 0.

Who is weaker is decided by the total score, exactly the numbers the noob protection compares
(``game.fleet.get_noob_protection_status``). It is fixed when the fleet leaves, so the attacker gets
what the warning said. Flag: ``GC_COMBAT_HONOR``. Numbers and figures: ``docs/GC_COMBAT_TYPES.md``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Tuple

# ---- all numbers -----------------------------------------------------------
HONOR_MIN = -100
HONOR_MAX = 30
HONOR_LOSS = 10  # attack on a clearly weaker active player
HONOR_GAIN = 5  # attack on an equal or stronger active player
WEAKER_BELOW_PCT = 50  # defender's score below this share of the attacker's score = clearly weaker
EQUAL_FROM_PCT = 80  # from this share on = equal or stronger; between the two nothing happens
GAIN_MIN_STRENGTH = 0.5  # fleet must have this share of the defender's fighting strength to earn
GAIN_PAIR_COOLDOWN_SECONDS = 24 * 3600  # one gain per opponent and day

TITAN_THRESHOLD = -25  # below this (after three bad attacks from 0) the next one meets the titan
TITAN_TANK_PCT = 40  # share of the attacker's hits that the titan takes
TITAN_BOOST_PCT = 50  # extra hits of the defending side
TITAN_MIN_DEFENDER_STRENGTH = 0.08  # defender / attacker; below that the titan waits for a real fight
TITAN_MIN_FLEET_PCT = 50  # of the biggest fleet that cost honour since the last titan
TITAN_BOSS_KEYS: Tuple[str, ...] = ("ancient_leviathan", "void_titan", "planet_eater", "rogue_ai_nexus")
# ----------------------------------------------------------------------------

TARGET_WEAKER = "weaker"
TARGET_EQUAL = "equal_or_stronger"
TARGET_OTHER = "other"  # in between, inactive or not a player: no change
TARGETS = (TARGET_WEAKER, TARGET_EQUAL, TARGET_OTHER)


@dataclass(frozen=True)
class TitanAid:
    """What ``simulate_battle`` needs. ``ready`` = the titan comes if the defender can fight at all."""

    ready: bool = False
    boss_key: str = ""

    def joins(self, strength_ratio: float) -> bool:
        return self.ready and float(strength_ratio) * TITAN_MIN_DEFENDER_STRENGTH <= 1.0

    @property
    def attacker_hits(self) -> float:
        return 1.0 - TITAN_TANK_PCT / 100.0

    @property
    def defender_hits(self) -> float:
        return 1.0 + TITAN_BOOST_PCT / 100.0


def classify(attacker_score: int, defender_score: int, *, defender_active: bool) -> str:
    if not defender_active or int(attacker_score) <= 0:
        return TARGET_OTHER
    if int(defender_score) * 100 < int(attacker_score) * WEAKER_BELOW_PCT:
        return TARGET_WEAKER
    if int(defender_score) * 100 >= int(attacker_score) * EQUAL_FROM_PCT:
        return TARGET_EQUAL
    return TARGET_OTHER


def clamp(value: int) -> int:
    return max(HONOR_MIN, min(HONOR_MAX, int(value)))


def plan_titan(before: int, target: str, *, key: int = 0, fleet_big_enough: bool = True) -> TitanAid:
    """The titan's readiness for one fight; the same rule for real fights and the simulator."""
    ready = target == TARGET_WEAKER and int(before) < TITAN_THRESHOLD and bool(fleet_big_enough)
    return TitanAid(ready=ready, boss_key=TITAN_BOSS_KEYS[int(key) % len(TITAN_BOSS_KEYS)] if ready else "")


def settle(before: int, target: str, result: Any, *, aid: TitanAid, may_gain: bool = True) -> Dict[str, Any]:
    """Honour before/after one fight as stored in ``metadata["honor"]``."""
    before = clamp(before)
    titan = None
    if getattr(result, "titan_joined", False):
        titan = {"tank_pct": TITAN_TANK_PCT, "boost_pct": TITAN_BOOST_PCT, "boss_key": aid.boss_key}
        after = 0
    elif target == TARGET_WEAKER:
        after = clamp(before - HONOR_LOSS)
    elif (
        target == TARGET_EQUAL
        and may_gain
        and getattr(result, "rounds", None)
        and float(getattr(result, "strength_ratio", None) or 0.0) >= GAIN_MIN_STRENGTH
    ):
        after = clamp(before + HONOR_GAIN)
    else:
        after = before
    return {"before": before, "change": after - before, "after": after, "target": target, "titan": titan}


def credited_attacker_losses(losses: Mapping[str, int], honor: Mapping[str, Any] | None) -> Dict[str, int]:
    """Attacker losses that count as the defender's kills: without the share shot by the titan."""
    if not (honor or {}).get("titan"):
        return dict(losses or {})
    boost = int(honor["titan"]["boost_pct"])
    return {k: int(v) * 100 // (100 + boost) for k, v in dict(losses or {}).items() if int(v) * 100 // (100 + boost)}


def report_block(honor: Mapping[str, Any], *, perspective: str) -> Optional[Dict[str, Any]]:
    """The attacker sees everything; the defender only learns that a titan helped."""
    if perspective == "attacker":
        return dict(honor)
    return {"titan": dict(honor["titan"])} if honor.get("titan") else None


# --------------------------------------------------------------------------- storage


def enabled_for(player_id: int | None) -> bool:
    from .config import is_combat_honor_enabled_for

    return is_combat_honor_enabled_for(player_id)


def schema_ready(conn) -> bool:
    from .db import tables_exist

    return tables_exist(conn, ("player_combat_honor", "combat_honor_fights"))


def _active(player_id: int, conn) -> bool:
    return enabled_for(player_id) and schema_ready(conn)


def get_honor(player_id: int, *, conn) -> int:
    row = conn.execute(
        "SELECT honor FROM player_combat_honor WHERE player_id = ? LIMIT 1;", (int(player_id),)
    ).fetchone()
    return clamp(int(row["honor"] or 0)) if row else 0


def _classify_players(attacker_id: int, defender_id: int, *, conn) -> str:
    from .combat_types import is_npc
    from .fleet import get_noob_protection_status

    if attacker_id == defender_id or is_npc(attacker_id, conn=conn) or is_npc(defender_id, conn=conn):
        return TARGET_OTHER
    info = get_noob_protection_status(attacker_id, defender_id, conn=conn)
    return classify(
        info["attacker_score"], info["defender_score"], defender_active=not info.get("defender_inactive")
    )


def _fleet_value(ships: Mapping[str, int]) -> int:
    from .combat_types import units_value

    return units_value(ships)


def _biggest_bad_fleet(player_id: int, *, conn, before_movement: int | None = None) -> int:
    """Largest fleet value that cost honour since the last titan. Text column: values may be huge."""
    rows = conn.execute(
        """
        SELECT movement_id, fleet_value, target, honor_change, titan, resolved_at FROM combat_honor_fights
        WHERE player_id = ? ORDER BY movement_id DESC LIMIT 200;
        """,
        (int(player_id),),
    ).fetchall()
    resets = [int(r["resolved_at"] or 0) for r in rows if int(r["titan"] or 0)]
    since = max(resets, default=0)
    biggest = 0
    for row in rows:
        if str(row["target"]) != TARGET_WEAKER or int(row["movement_id"]) == int(before_movement or 0):
            continue
        done = int(row["resolved_at"] or 0)
        if done >= since and int(row["honor_change"] or 0) < 0:
            biggest = max(biggest, int(row["fleet_value"] or 0))
    return biggest


def _big_enough(value: int, biggest: int) -> bool:
    return int(value) * 100 >= int(biggest) * TITAN_MIN_FLEET_PCT


def note_attack_sent(
    movement_id: int, *, attacker_id: int, target_planet_id: Any, ships: Mapping[str, int], conn
) -> bool:
    """Fix who is weaker at departure. Fleets without this row (older ones) never touch honour."""
    if not target_planet_id or not _active(attacker_id, conn):
        return False
    row = conn.execute("SELECT player_id FROM planets WHERE id = ? LIMIT 1;", (int(target_planet_id),)).fetchone()
    defender_id = int(row["player_id"] or 0) if row else 0
    if defender_id <= 0:
        return False
    target = _classify_players(int(attacker_id), defender_id, conn=conn)
    if target == TARGET_OTHER:
        return False
    conn.execute(
        """
        INSERT INTO combat_honor_fights (
            movement_id, player_id, target_player_id, target, fleet_value, created_at
        ) VALUES (?, ?, ?, ?, ?, ?);
        """,
        (int(movement_id), int(attacker_id), defender_id, target, str(_fleet_value(ships)), int(time.time())),
    )
    return True


@dataclass(frozen=True)
class OpenFight:
    movement_id: int
    player_id: int
    target_player_id: int
    target: str
    before: int
    may_gain: bool
    aid: TitanAid


def open_fight(
    movement_id: int,
    *,
    attacker_id: int,
    defender_id: int,
    conn,
    now: float | None = None,
    fleet_escaped: bool = False,
) -> Optional[OpenFight]:
    """Read the plan of an arriving attack inside the arrival transaction; ``None`` = not involved.

    ``fleet_escaped`` (GC-FLEET-EVADE-001): a bad attack stays a bad attack, but nobody earns honour
    against a fleet that was not there.
    """
    if int(defender_id) <= 0 or not _active(attacker_id, conn):
        return None
    row = conn.execute(
        """
        SELECT target, fleet_value FROM combat_honor_fights
        WHERE movement_id = ? AND player_id = ? AND target_player_id = ? AND resolved_at IS NULL LIMIT 1;
        """,
        (int(movement_id), int(attacker_id), int(defender_id)),
    ).fetchone()
    if not row:
        return None
    ts = int(now if now is not None else time.time())
    # Take the row lock first: two fleets of one player landing together must not both see the
    # old value (one titan, one reset).
    conn.execute(
        """
        INSERT INTO player_combat_honor (player_id, honor, updated_at) VALUES (?, 0, ?)
        ON CONFLICT(player_id) DO UPDATE SET updated_at = excluded.updated_at;
        """,
        (int(attacker_id), ts),
    )
    before = get_honor(attacker_id, conn=conn)
    target = str(row["target"])
    may_gain = not fleet_escaped
    if target == TARGET_EQUAL and may_gain:
        may_gain = not conn.execute(
            """
            SELECT 1 FROM combat_honor_fights
            WHERE player_id = ? AND target_player_id = ? AND honor_change > 0 AND resolved_at > ? LIMIT 1;
            """,
            (int(attacker_id), int(defender_id), ts - GAIN_PAIR_COOLDOWN_SECONDS),
        ).fetchone()
    big = target != TARGET_WEAKER or _big_enough(
        int(row["fleet_value"] or 0), _biggest_bad_fleet(attacker_id, conn=conn, before_movement=movement_id)
    )
    return OpenFight(
        movement_id=int(movement_id),
        player_id=int(attacker_id),
        target_player_id=int(defender_id),
        target=target,
        before=before,
        may_gain=may_gain,
        aid=plan_titan(before, target, key=int(movement_id), fleet_big_enough=big),
    )


def close_fight(fight: OpenFight, result: Any, *, conn, now: float | None = None) -> Optional[Dict[str, Any]]:
    """Book the honour of one fight, exactly once, in the caller's transaction."""
    ts = int(now if now is not None else time.time())
    block = settle(fight.before, fight.target, result, aid=fight.aid, may_gain=fight.may_gain)
    cur = conn.execute(
        """
        UPDATE combat_honor_fights
        SET honor_change = ?, honor_after = ?, titan = ?, resolved_at = ?
        WHERE movement_id = ? AND resolved_at IS NULL;
        """,
        (block["change"], block["after"], 1 if block["titan"] else 0, ts, fight.movement_id),
    )
    if int(cur.rowcount or 0) != 1:
        return None
    conn.execute(
        "UPDATE player_combat_honor SET honor = ?, updated_at = ? WHERE player_id = ?;",
        (block["after"], ts, fight.player_id),
    )
    return block


# --------------------------------------------------------------------------- display


def rules() -> Dict[str, Any]:
    return {
        "min": HONOR_MIN,
        "max": HONOR_MAX,
        "loss": HONOR_LOSS,
        "gain": HONOR_GAIN,
        "weaker_below_pct": WEAKER_BELOW_PCT,
        "equal_from_pct": EQUAL_FROM_PCT,
        "titan_threshold": TITAN_THRESHOLD,
        "titan_tank_pct": TITAN_TANK_PCT,
        "titan_boost_pct": TITAN_BOOST_PCT,
    }


def own_status(player_id: int, *, conn) -> Optional[Dict[str, Any]]:
    if not _active(player_id, conn):
        return None
    honor = get_honor(player_id, conn=conn)
    return {"honor": honor, "titan_ready": honor < TITAN_THRESHOLD, "rules": rules()}


def attack_preview(
    player_id: int, target_player_id: Any, *, conn, ships: Mapping[str, int] | None = None
) -> Optional[Dict[str, Any]]:
    """Own honour and what this attack would do to it, for the screen before sending.

    ``expected_before`` already counts the attacks that are still flying, so several fleets sent
    at once cannot walk into the titan without a warning.
    """
    if not target_player_id or not _active(player_id, conn):
        return None
    honor = expected = get_honor(player_id, conn=conn)
    pending = conn.execute(
        """
        SELECT f.target FROM combat_honor_fights f
        JOIN fleet_movements m ON m.id = f.movement_id
        WHERE f.player_id = ? AND f.resolved_at IS NULL AND m.status = 'outbound'
        ORDER BY m.arrival_at, m.id;
        """,
        (int(player_id),),
    ).fetchall()
    for row in pending:  # gains are not promised, only losses are counted ahead
        if str(row["target"]) == TARGET_WEAKER:
            expected = clamp(expected - HONOR_LOSS)
    target = _classify_players(int(player_id), int(target_player_id), conn=conn)
    big = not ships or _big_enough(_fleet_value(ships), _biggest_bad_fleet(player_id, conn=conn))
    titan = plan_titan(expected, target, fleet_big_enough=big).ready
    change = {TARGET_WEAKER: -HONOR_LOSS, TARGET_EQUAL: HONOR_GAIN}.get(target, 0)
    warning = "titan" if titan else {TARGET_WEAKER: "loss", TARGET_EQUAL: "gain"}.get(target)
    return {
        "honor": honor,
        "expected_before": expected,
        "target": target,
        "change": 0 - expected if titan else clamp(expected + change) - expected,
        "titan_expected": titan,
        "warning": warning,
        "warning_key": f"combat_honor_warning_{warning}" if warning else None,
        "rules": rules(),
    }


def forget_player(conn, player_id: int) -> None:
    from .db import table_exists

    pid = int(player_id)
    if table_exists(conn, "player_combat_honor"):
        conn.execute("DELETE FROM player_combat_honor WHERE player_id = ?;", (pid,))
    if table_exists(conn, "combat_honor_fights"):
        conn.execute("DELETE FROM combat_honor_fights WHERE player_id = ? OR target_player_id = ?;", (pid, pid))
