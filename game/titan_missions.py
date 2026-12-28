"""GC-TITAN-001: steerable missions with a tamed titan.

The player flies, the server decides: it hands out a seeded flight, repeats it from the recorded inputs
(:mod:`game.titan_sim`), grades it and pays the loot. The browser never reports a result.

Off by default (``GC_TITAN_MISSIONS``). The older timed companion missions stay as they are.
All numbers a player can win are in ``LOOT``; nothing here changes fleets, fights or prices elsewhere.
"""

from __future__ import annotations

import json
import logging
import os
import random
import secrets
import time
from typing import Any, Dict, List, Mapping, Optional

from .db import table_exists
from .titan_sim import FIELD_X, FIELD_Y, TICKS_PER_SEC, replay

logger = logging.getLogger(__name__)

TITANS = ("ancient_leviathan", "planet_eater", "rogue_ai_nexus", "void_titan")
MAX_TIER, MAX_LEVEL = 10, 10
TRACKS = ("weapon", "armor", "engine", "core")
UPGRADE_COST = (40, 70, 110, 160, 220, 290, 370, 460, 560, 670)  # shards for level 1..10
SALVAGE_WINDOW_SEC = 72 * 3600
LOG_LIMIT = 4 * 2600
RUN_TTL_SEC = 45 * 60

# Mounted parts: one per slot, all visible on the model.
MODS: Dict[str, Dict[str, Any]] = {
    "twin_cannon": {"slot": "gun", "cost": 120},
    "beam_lance": {"slot": "gun", "cost": 260},
    "missile_rack": {"slot": "gun", "cost": 260},
    "armor_plates": {"slot": "hull", "cost": 120},
    "shield_ring": {"slot": "hull", "cost": 260},
    "repair_drones": {"slot": "hull", "cost": 260},
    "thrusters": {"slot": "drive", "cost": 120},
    "phase_fins": {"slot": "drive", "cost": 260},
    "storm_reactor": {"slot": "core", "cost": 260},
    "salvage_magnet": {"slot": "core", "cost": 120},
}
SLOTS = ("gun", "hull", "drive", "core")

MISSIONS: Dict[str, Dict[str, Any]] = {
    "convoy": {"len": 1800, "boss": "cruiser", "waves": (("freighter", 2, 3), ("scout", 3, 5), ("raider", 2, 3), ("rock", 1, 2))},
    "rift": {"len": 1800, "boss": "wild", "waves": (("rock", 3, 5), ("rock", 3, 5), ("scout", 3, 4), ("raider", 1, 3))},
    "nest": {"len": 1900, "boss": "mother", "waves": (("raider", 2, 4), ("scout", 4, 6), ("gunship", 1, 2), ("gunship", 1, 1))},
    "salvage": {"len": 1500, "boss": "scavenger", "waves": (("wreck", 2, 3), ("scout", 3, 4), ("rock", 1, 3), ("raider", 1, 3))},
}


def _kind(hp, r, val, en, dmg=0, fire=0, pat=1, z=6000, life=240, ax=0, ay=0, per=120, vz=300, drop=0, rock=0, boss=0):
    return {"hp": hp, "r": r, "val": val, "en": en, "dmg": dmg, "fire": fire, "pat": pat, "z": z, "life": life,
            "ax": ax, "ay": ay, "per": per, "vz": vz, "drop": drop, "rock": rock, "boss": boss}


KINDS: Dict[str, Dict[str, int]] = {
    "scout": _kind(36, 170, 10, 45, 13, 54, 1, 5500, 200, 700, 300, 110, 340),
    "raider": _kind(95, 230, 22, 80, 16, 48, 2, 6400, 260, 800, 340, 150, 300, 1),
    "gunship": _kind(200, 330, 45, 150, 19, 52, 3, 7400, 340, 500, 260, 200, 260, 2),
    "freighter": _kind(170, 380, 30, 90, 13, 80, 1, 6800, 300, 320, 160, 240, 260, 3),
    "wreck": _kind(90, 330, 15, 60, 10, 0, 1, 5200, 240, 260, 200, 260, 280, 4),
    "rock": _kind(60, 240, 4, 25, 18, vz=230, rock=1),
    "cruiser": _kind(1350, 560, 160, 300, 18, 34, 9, 7200, 99999, 1700, 420, 230, 200, 8, 0, 1),
    "wild": _kind(1350, 520, 160, 300, 19, 32, 9, 6600, 99999, 1800, 620, 200, 200, 8, 0, 1),
    "mother": _kind(1500, 620, 180, 300, 19, 32, 9, 7600, 99999, 1500, 380, 250, 200, 10, 0, 1),
    "scavenger": _kind(1100, 500, 140, 300, 17, 36, 9, 6800, 99999, 1700, 520, 210, 200, 8, 0, 1),
}

# Everything a flight can pay. ``minutes`` = minutes of the active colony's own production.
FULL_RUNS_PER_DAY = 5
LOOT: Dict[str, Dict[str, int]] = {
    "S": {"shards": 45, "tokens": 2, "minutes": 30, "ships": 20, "intel": 3},
    "A": {"shards": 33, "tokens": 1, "minutes": 20, "ships": 15, "intel": 2},
    "B": {"shards": 22, "tokens": 0, "minutes": 12, "ships": 10, "intel": 1},
    "C": {"shards": 12, "tokens": 0, "minutes": 6, "ships": 5, "intel": 0},
    "D": {"shards": 4, "tokens": 0, "minutes": 0, "ships": 0, "intel": 0},
}
LATE_SHARDS_PCT = 25  # shards from the sixth finished flight of the day on, everything else pays nothing then
TIER_SHARDS_PCT = 35  # more shards per difficulty step
GRADES = (("S", 92), ("A", 80), ("B", 62), ("C", 40), ("D", 0))
CAP_DEAD = 61


def titan_missions_mode() -> str:
    """``GC_TITAN_MISSIONS``: ``off`` (default) | ``test`` (only ``GC_TITAN_MISSIONS_USER_IDS``) | ``on``."""
    raw = str(os.environ.get("GC_TITAN_MISSIONS", "off") or "off").strip().lower()
    if raw in ("1", "true", "yes", "on", "all"):
        return "on"
    return "test" if raw in ("test", "allowlist", "beta") else "off"


def is_titan_missions_enabled_for(player_id: Optional[int]) -> bool:
    mode = titan_missions_mode()
    if mode == "on":
        return True
    if mode != "test" or not player_id:
        return False
    raw = str(os.environ.get("GC_TITAN_MISSIONS_USER_IDS", "") or "").replace(";", ",")
    return str(int(player_id)) in {part.strip() for part in raw.split(",")}


def schema_ready(conn) -> bool:
    return bool(table_exists(conn, "titan_runs") and table_exists(conn, "titan_progress"))


# ---------- the titan ----------


def _progress(player_id: int, boss_key: str, *, conn) -> Dict[str, Any]:
    row = conn.execute(
        "SELECT weapon, armor, engine, core, mods FROM titan_progress WHERE player_id = ? AND boss_key = ?;",
        (int(player_id), boss_key),
    ).fetchone()
    out: Dict[str, Any] = {key: int(row[key] or 0) if row else 0 for key in TRACKS}
    mods = json.loads(row["mods"] or "{}") if row else {}
    out["mods"] = {slot: key for slot, key in mods.items() if key in MODS and MODS[key]["slot"] == slot}
    return out


def _owned_mods(player_id: int, boss_key: str, *, conn) -> List[str]:
    rows = conn.execute(
        "SELECT mod_key FROM titan_mods WHERE player_id = ? AND boss_key = ?;", (int(player_id), boss_key)
    ).fetchall()
    return sorted(str(row["mod_key"]) for row in rows)


def _shards(player_id: int, *, conn) -> int:
    row = conn.execute("SELECT shards FROM titan_wallet WHERE player_id = ?;", (int(player_id),)).fetchone()
    return int(row["shards"] or 0) if row else 0


def titan_stats(boss_key: str, progress: Mapping[str, Any]) -> Dict[str, int]:
    """Flight values of a titan. They exist in titan missions only."""
    from .world_boss_companions import COMPANION_FLAVOR

    flavor = COMPANION_FLAVOR[boss_key]
    mods = set((progress.get("mods") or {}).values())
    weapon, armor, engine, core = (int(progress.get(key) or 0) for key in TRACKS)
    dmg = (8 + flavor["power"] // 24) * (100 + 14 * weapon) // 100
    hp = (130 + flavor["endurance"]) * (100 + 14 * armor) // 100
    out = {
        "hp": hp * 135 // 100 if "armor_plates" in mods else hp,
        "dmg": dmg,
        "rate": 4,
        "spd": 96 + 5 * engine + (28 if "thrusters" in mods else 0),
        "lock": 320 + 10 * engine,
        "dash": 60 - 2 * engine - (12 if "thrusters" in mods else 0),
        "ghost": 10 if "phase_fins" in mods else 0,
        "gain": (60 + flavor["cunning"] // 2) * (100 + 8 * core) // 100 * (140 if "storm_reactor" in mods else 100) // 100,
        "ab": TITANS.index(boss_key),
        "abp": 100 + 14 * core + (25 if "storm_reactor" in mods else 0),
        "shield": 40 + 6 * armor if "shield_ring" in mods else 0,
        "regen": 14,
        "heal": 3 if "repair_drones" in mods else 0,
        "pick": 640 if "salvage_magnet" in mods else 380,
        "pull": 110 if "salvage_magnet" in mods else 40,
        "gun": 0,
        "gdmg": 0,
    }
    if "twin_cannon" in mods:
        out["dmg"] = dmg * 125 // 100
    elif "beam_lance" in mods:
        out["gun"], out["gdmg"] = 2, dmg * 3
    elif "missile_rack" in mods:
        out["gun"], out["gdmg"] = 3, dmg * 2
    return out


def build_script(mission: str, tier: int, rng: random.Random) -> List[List[Any]]:
    """When which enemies arrive: [tick, kind, count]. Higher tiers send them closer together."""
    spec, out, tick = MISSIONS[mission], [], 30
    boss_at = spec["len"] * 58 // 100
    while tick < boss_at - 160:
        key, low, high = rng.choice(spec["waves"])
        out.append([tick, key, rng.randint(low, high) + (1 if tier >= 6 and key != "rock" else 0)])
        tick += rng.randint(80, 105) - 3 * tier
    out.append([boss_at, spec["boss"], 1])
    while tick < spec["len"] - 200:
        tick += rng.randint(200, 260)
        if tick > boss_at + 120:
            out.append([tick, rng.choice(("scout", "rock")), 2])
    return sorted(out, key=lambda entry: entry[0])


def build_config(boss_key: str, mission: str, tier: int, progress: Mapping[str, Any], *, seed: int) -> Dict[str, Any]:
    script = build_script(mission, tier, random.Random(seed))
    return {
        "seed": seed, "len": MISSIONS[mission]["len"], "vb": 230, **titan_stats(boss_key, progress),
        "fhp": 100 + 24 * (tier - 1), "fdm": 100 + 15 * (tier - 1),
        "kinds": {key: KINDS[key] for key in {entry[1] for entry in script}}, "script": script,
    }


# ---------- judging ----------


def grade_run(result: Mapping[str, int]) -> Dict[str, Any]:
    """0 to 100 points for how it was flown: enemies 35, boss 15, health 15, loot 15, dodging 20."""
    parts = {
        "kills": 35 * result["killed"] // max(1, result["total"]),
        "boss": 15 if result["boss"] else 0,
        "life": 15 * result["hp"] // max(1, result["max_hp"]),
        "pick": 15 * result["got"] // result["drop"] if result["drop"] else 0,
        "clean": max(0, 20 - 2 * result["hits"]) * result["killed"] // max(1, result["total"]),
    }
    points = min(100, sum(parts.values()))
    if result["dead"]:
        points = min(points, CAP_DEAD)  # a lost titan never gets better than C
    return {"points": points, "grade": next(key for key, need in GRADES if points >= need), "parts": parts}


def _day_start(now: float) -> float:
    return now - now % 86400


def _full_runs_today(player_id: int, *, conn, now: float) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM titan_runs WHERE player_id = ? AND status = 'done' AND full_loot = 1 AND updated_at >= ?;",
        (int(player_id), _day_start(now)),
    ).fetchone()
    return int(row["n"] or 0)


def _production_minutes(player_id: int, minutes: int, *, conn) -> Dict[str, int]:
    """What the active colony itself produces in this many minutes."""
    from .buildings import BuildingsPanelContext, get_planet_buildings
    from .effects import EffectResolver
    from .models import get_research_levels
    from .planet_evolution.repository import get_context_planet

    planet = get_context_planet(int(player_id), conn=conn)
    ctx = BuildingsPanelContext.for_planet(
        planet, get_planet_buildings(int(planet["id"]), conn=conn), get_research_levels(user_id=int(player_id), conn=conn), 1.0, conn=conn
    )
    ratio = float(EffectResolver.energy_ratio(*ctx.resolver.compute_energy()))
    metal, crystal = ctx.resolver.production_rates_per_sec(ratio)
    return {"planet_id": int(planet["id"]), "metal": int(metal * 60 * minutes), "crystal": int(crystal * 60 * minutes)}


# ---------- salvage: the way back after a lost fleet ----------


def _lost_fleet(player_id: int, *, conn, now: float) -> Optional[Dict[str, Any]]:
    """The newest fight of the last three days in which this player lost ships and that was not salvaged yet."""
    rows = conn.execute(
        """
        SELECT id, metadata_json, created_at FROM player_messages
        WHERE recipient_player_id = ? AND category = 'combat' AND created_at >= ? AND metadata_json IS NOT NULL
        ORDER BY created_at DESC, id DESC LIMIT 12;
        """,
        (int(player_id), int(now - SALVAGE_WINDOW_SEC)),
    ).fetchall()
    if not rows:
        return None
    done = {str(r["ref"]) for r in conn.execute("SELECT ref FROM titan_salvage WHERE player_id = ?;", (int(player_id),)).fetchall()}
    from .fleet_defs import canonical_ship_key, is_known_ship_key

    for row in rows:
        try:
            meta = json.loads(row["metadata_json"] or "{}")
        except (TypeError, ValueError):
            continue
        ref = f"f{int(meta['fleet_id'])}" if meta.get("fleet_id") else f"m{int(row['id'])}"
        attacker = int(meta.get("attacker_id") or 0) == int(player_id)
        if ref in done or not attacker and int(meta.get("defender_id") or 0) != int(player_id):
            continue
        if str(meta.get("winner") or "") == ("attacker" if attacker else "defender"):
            continue
        lost = {canonical_ship_key(k): int(v) for k, v in (meta.get("attacker_losses" if attacker else "defender_losses") or {}).items() if is_known_ship_key(canonical_ship_key(k)) and int(v or 0) > 0}
        if not lost:
            continue
        side = "defender" if attacker else "attacker"
        return {
            "ref": ref, "report_id": int(row["id"]), "ships": lost, "enemy_id": int(meta.get(side + "_id") or 0), "enemy": str(meta.get(side + "_name") or ""),
            "coords": str(meta.get("target_coords") or ""), "until": int(row["created_at"]) + SALVAGE_WINDOW_SEC,
        }
    return None


def _grant_intel(player_id: int, target_id: int, level: int, report_id: int, *, conn) -> int:
    """Weak point of the opponent, once weapon and shield types exist in this build."""
    if level <= 0 or target_id <= 0 or target_id == int(player_id):
        return 0
    try:
        from .combat_types import grant_intel
    except ImportError:
        return 0
    granted, _reason = grant_intel(int(player_id), target_id, level, conn=conn, source=report_id)
    return level if granted else 0


# ---------- actions ----------


def start_run(player_id: int, boss_key: str, mission: str, tier: int, *, conn, now: Optional[float] = None) -> Dict[str, Any]:
    from .world_boss_companions import MISSION_STATUS_AWAY, has_companion, refresh_mission_status

    ts, pid = float(now if now is not None else time.time()), int(player_id)
    if not schema_ready(conn):
        return {"ok": False, "error": "unavailable"}
    if mission not in MISSIONS or boss_key not in TITANS:
        return {"ok": False, "error": "invalid_mission"}
    own = has_companion(pid, boss_key, conn=conn)
    if not own:
        return {"ok": False, "error": "not_owned"}
    if str(refresh_mission_status(pid, boss_key, conn=conn, now=ts).get("status")) == MISSION_STATUS_AWAY:
        return {"ok": False, "error": "away"}
    ref = ""
    if mission == "salvage":
        lost = _lost_fleet(pid, conn=conn, now=ts)
        if not lost:
            return {"ok": False, "error": "nothing_lost"}
        ref, tier = lost["ref"], 1
    else:
        row = conn.execute("SELECT tier_open FROM titan_best WHERE player_id = ? AND mission = ?;", (pid, mission)).fetchone()
        if not 1 <= int(tier) <= (int(row["tier_open"]) if row else 1):
            return {"ok": False, "error": "tier_locked"}
    config = build_config(boss_key, mission, int(tier), _progress(pid, boss_key, conn=conn), seed=secrets.randbelow(2147483000) + 1)
    conn.execute("DELETE FROM titan_runs WHERE player_id = ? AND (status <> 'done' OR updated_at < ?);", (pid, ts - 14 * 86400))
    run_id = secrets.token_hex(12)
    conn.execute(
        """
        INSERT INTO titan_runs (id, player_id, boss_key, mission, tier, status, config, ref, started_at, updated_at)
        VALUES (?, ?, ?, ?, ?, 'open', ?, ?, ?, ?);
        """,
        (run_id, pid, boss_key, mission, int(tier), json.dumps(config), ref, ts, ts),
    )
    return {"ok": True, "run_id": run_id, "config": config, "boss_key": boss_key, "mission": mission, "tier": int(tier),
            "mods": _progress(pid, boss_key, conn=conn)["mods"]}


def clean_log(raw: Any) -> Optional[List[int]]:
    """Recorded inputs as a flat list of whole numbers with rising ticks, or None."""
    if not isinstance(raw, list) or len(raw) % 4 or len(raw) > LOG_LIMIT:
        return None
    if any(type(v) is not int for v in raw):
        return None
    last = 0
    for i in range(0, len(raw), 4):
        if raw[i] <= last or abs(raw[i + 1]) > FIELD_X or abs(raw[i + 2]) > FIELD_Y or not 0 <= raw[i + 3] <= 3:
            return None
        last = raw[i]
    return raw


def take_run(player_id: int, run_id: str, *, conn, now: Optional[float] = None) -> Dict[str, Any]:
    """Step 1 of finishing: reserve the run, so the calculation happens once and outside any transaction."""
    ts = float(now if now is not None else time.time())
    row = conn.execute("SELECT * FROM titan_runs WHERE id = ? AND player_id = ?;", (str(run_id), int(player_id))).fetchone()
    if not row:
        return {"ok": False, "error": "run_gone"}
    run = dict(row)
    if run["status"] == "done":
        return {"ok": True, "done": json.loads(run["result"] or "{}")}
    if ts - float(run["started_at"]) > RUN_TTL_SEC:
        return {"ok": False, "error": "run_gone"}
    if run["status"] == "judging" and ts - float(run["updated_at"]) < 30:
        return {"ok": False, "error": "busy"}
    cur = conn.execute(
        "UPDATE titan_runs SET status = 'judging', updated_at = ? WHERE id = ? AND status = ? AND updated_at = ?;",
        (ts, run["id"], run["status"], run["updated_at"]),
    )
    return {"ok": True, "run": run} if cur.rowcount == 1 else {"ok": False, "error": "busy"}


def judge(run: Mapping[str, Any], log: List[int], *, now: Optional[float] = None) -> Dict[str, Any]:
    """Step 2, without a database: fly it again and grade it."""
    ts, config = float(now if now is not None else time.time()), json.loads(run["config"])
    result = replay(config, log)
    if ts - float(run["started_at"]) < result["t"] / TICKS_PER_SEC * 0.85 - 2:
        return {"ok": False, "error": "too_fast"}
    result["max_hp"] = config["hp"]
    return {"ok": True, "result": result, **grade_run(result)}


def drop_run(run_id: str, *, conn) -> None:
    conn.execute("DELETE FROM titan_runs WHERE id = ? AND status = 'judging';", (str(run_id),))


def settle_run(player_id: int, run: Mapping[str, Any], verdict: Mapping[str, Any], *, conn, now: Optional[float] = None) -> Dict[str, Any]:
    """Step 3: pay once. The status change and everything paid are one transaction."""
    from .inventory import grant_inventory_item
    from .story.free_shop import ARK_TOKEN_KEY

    ts, pid, grade, tier, mission = float(now if now is not None else time.time()), int(player_id), str(verdict["grade"]), int(run["tier"]), str(run["mission"])
    conn.execute("INSERT INTO titan_wallet (player_id, shards) VALUES (?, 0) ON CONFLICT(player_id) DO UPDATE SET shards = titan_wallet.shards;", (pid,))  # one settlement per player at a time
    full = mission != "salvage" and _full_runs_today(pid, conn=conn, now=ts) < FULL_RUNS_PER_DAY
    cur = conn.execute(
        "UPDATE titan_runs SET status = 'done', config = '', updated_at = ?, grade = ?, points = ?, score = ?, full_loot = ? WHERE id = ? AND player_id = ? AND status = 'judging';",
        (ts, grade, int(verdict["points"]), int(verdict["result"]["score"]), int(full), run["id"], pid),
    )
    if cur.rowcount != 1:
        return {"ok": False, "error": "run_gone"}
    pay, loot = LOOT[grade], {}  # type: ignore[var-annotated]
    shards = pay["shards"] * (100 + TIER_SHARDS_PCT * (tier - 1)) // 100
    if mission == "salvage":
        lost = _lost_fleet(pid, conn=conn, now=float(run["started_at"]))
        if lost and lost["ref"] == run["ref"] and pay["ships"]:
            first = conn.execute("INSERT INTO titan_salvage (player_id, ref, created_at) VALUES (?, ?, ?) ON CONFLICT DO NOTHING;", (pid, run["ref"], int(ts))).rowcount == 1
            ships = {key: n * pay["ships"] // 100 for key, n in lost["ships"].items() if n * pay["ships"] // 100 > 0} if first else {}
            if ships:
                from .fleet import add_planet_ships
                from .planet_evolution.repository import get_context_planet

                add_planet_ships(int(get_context_planet(pid, conn=conn)["id"]), pid, ships, conn=conn)
                loot["ships"] = ships
            if first:
                intel = _grant_intel(pid, lost["enemy_id"], pay["intel"], lost["report_id"], conn=conn)
                if intel:
                    loot["intel"] = {"level": intel, "enemy": lost["enemy"]}
        shards //= 2
    elif full:
        if pay["tokens"] and grant_inventory_item(pid, ARK_TOKEN_KEY, pay["tokens"], conn=conn, metadata={"source": "titan_mission", "mission": mission, "grade": grade}):
            loot["tokens"] = pay["tokens"]
        if pay["minutes"]:
            from .queue_refund import apply_planet_refund

            res = _production_minutes(pid, pay["minutes"], conn=conn)
            apply_planet_refund(conn, res["planet_id"], metal=res["metal"], crystal=res["crystal"])
            loot["metal"], loot["crystal"] = res["metal"], res["crystal"]
    else:
        shards = shards * LATE_SHARDS_PCT // 100
    if shards:
        conn.execute("UPDATE titan_wallet SET shards = shards + ? WHERE player_id = ?;", (shards, pid))
        loot["shards"] = shards
    opened = 0
    if mission != "salvage":
        row = conn.execute("SELECT tier_open, points, score FROM titan_best WHERE player_id = ? AND mission = ?;", (pid, mission)).fetchone()
        have = int(row["tier_open"]) if row else 1
        opened = min(MAX_TIER, tier + 1) if grade in ("S", "A") and tier == have and have < MAX_TIER else 0
        conn.execute(
            """
            INSERT INTO titan_best (player_id, mission, tier_open, points, score) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(player_id, mission) DO UPDATE SET tier_open = excluded.tier_open, points = excluded.points, score = excluded.score;
            """,
            (pid, mission, opened or have, max(int(row["points"]) if row else 0, int(verdict["points"])), max(int(row["score"]) if row else 0, int(verdict["result"]["score"]))),
        )
    result = verdict["result"]
    body = {
        "ok": True, "grade": grade, "points": int(verdict["points"]), "parts": verdict["parts"], "loot": loot, "full": full or mission == "salvage",
        "tier_opened": opened, "dead": bool(result["dead"]), "boss": bool(result["boss"]), "score": result["score"], "best": result["best"], "mission": mission,
    }
    conn.execute("UPDATE titan_runs SET result = ? WHERE id = ?;", (json.dumps(body), run["id"]))
    logger.info("titan_run player=%s mission=%s tier=%s grade=%s points=%s", pid, mission, tier, grade, verdict["points"])
    return body


def _spend(player_id: int, cost: int, *, conn) -> bool:
    return conn.execute(
        "UPDATE titan_wallet SET shards = shards - ? WHERE player_id = ? AND shards >= ?;", (cost, int(player_id), cost)
    ).rowcount == 1


def change_titan(player_id: int, boss_key: str, action: str, key: str, *, conn, now: Optional[float] = None) -> Dict[str, Any]:
    """Workshop: ``upgrade`` a track, ``buy`` a mod (mounted right away), ``mount`` or ``unmount`` one."""
    from .world_boss_companions import has_companion

    pid, ts = int(player_id), int(now if now is not None else time.time())
    if boss_key not in TITANS or not has_companion(pid, boss_key, conn=conn):
        return {"ok": False, "error": "not_owned"}
    conn.execute(
        "INSERT INTO titan_progress (player_id, boss_key, updated_at) VALUES (?, ?, ?) ON CONFLICT(player_id, boss_key) DO UPDATE SET updated_at = excluded.updated_at;",
        (pid, boss_key, ts),
    )  # locks this titan until the end of the transaction
    have = _progress(pid, boss_key, conn=conn)
    if action == "upgrade":
        if key not in TRACKS:
            return {"ok": False, "error": "invalid"}
        if have[key] >= MAX_LEVEL:
            return {"ok": False, "error": "max_level"}
        if not _spend(pid, UPGRADE_COST[have[key]], conn=conn):
            return {"ok": False, "error": "shards"}
        conn.execute(f"UPDATE titan_progress SET {key} = {key} + 1 WHERE player_id = ? AND boss_key = ?;", (pid, boss_key))
        return {"ok": True}
    if key not in MODS or action not in ("buy", "mount", "unmount"):
        return {"ok": False, "error": "invalid"}
    owned, mods = key in _owned_mods(pid, boss_key, conn=conn), dict(have["mods"])
    if action == "buy":
        if owned:
            return {"ok": False, "error": "owned"}
        if not _spend(pid, int(MODS[key]["cost"]), conn=conn):
            return {"ok": False, "error": "shards"}
        conn.execute("INSERT INTO titan_mods (player_id, boss_key, mod_key, created_at) VALUES (?, ?, ?, ?);", (pid, boss_key, key, ts))
    elif not owned:
        return {"ok": False, "error": "not_bought"}
    if action == "unmount":
        mods.pop(MODS[key]["slot"], None)
    else:
        mods[MODS[key]["slot"]] = key
    conn.execute("UPDATE titan_progress SET mods = ? WHERE player_id = ? AND boss_key = ?;", (json.dumps(mods), pid, boss_key))
    return {"ok": True}


def build_state(player_id: int, *, conn, now: Optional[float] = None) -> Dict[str, Any]:
    """Everything the titan hangar shows."""
    from .world_boss_companions import list_owned_companions, refresh_mission_status

    pid, ts = int(player_id), float(now if now is not None else time.time())
    if not is_titan_missions_enabled_for(pid) or not schema_ready(conn):
        return {"on": False}
    best = {str(r["mission"]): dict(r) for r in conn.execute("SELECT mission, tier_open, points, score FROM titan_best WHERE player_id = ?;", (pid,)).fetchall()}
    lost, titans = _lost_fleet(pid, conn=conn, now=ts), []
    for row in list_owned_companions(pid, conn=conn):
        key = row["boss_key"]
        if key not in TITANS:
            continue
        have = _progress(pid, key, conn=conn)
        trip = refresh_mission_status(pid, key, conn=conn, now=ts)
        titans.append({
            "boss_key": key, "levels": {t: have[t] for t in TRACKS}, "mods": have["mods"], "owned_mods": _owned_mods(pid, key, conn=conn),
            "next": {t: UPGRADE_COST[have[t]] if have[t] < MAX_LEVEL else 0 for t in TRACKS}, "stats": titan_stats(key, have),
            "away_until": trip.get("ends_at") if trip.get("status") == "away" else 0,
        })
    return {
        "on": True, "shards": _shards(pid, conn=conn), "titans": titans,
        "missions": [{"key": key, "tier_open": int((best.get(key) or {}).get("tier_open") or 1), "points": int((best.get(key) or {}).get("points") or 0), "score": int((best.get(key) or {}).get("score") or 0), "sec": spec["len"] // TICKS_PER_SEC} for key, spec in MISSIONS.items() if key != "salvage"],
        "salvage": {k: v for k, v in lost.items() if k not in ("enemy_id", "report_id")} if lost else None,
        "mods": [{"key": key, **spec} for key, spec in MODS.items()],
        "loot": LOOT, "tier_pct": TIER_SHARDS_PCT, "full_left": max(0, FULL_RUNS_PER_DAY - _full_runs_today(pid, conn=conn, now=ts)), "full_max": FULL_RUNS_PER_DAY, "max_level": MAX_LEVEL,
    }
