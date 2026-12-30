"""
EPIC-22 / GC-990–992 — Season Battle Pass (Free + Premium tracks).

XP via soft-capped activity drip + Season Ops claims.
Premium unlock via premium_entitlements / player flag.
Grants use grant_inventory_item only (meta rewards).
"""

from __future__ import annotations

import datetime
import json
import os
import time
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .db import table_exists
from .inventory import grant_inventory_item, inventory_schema_ready
from .inventory_catalog import item_catalog_entry, is_known_item_key
from .premium_entitlements import (
    KIND_BATTLE_PASS_PREMIUM,
    grant_entitlement,
    has_entitlement,
    schema_ready as entitlements_ready,
)

DEFAULT_SEASON_SLUG = "genesis_s1"
DEFAULT_XP_PER_LEVEL = 100
DEFAULT_MAX_LEVEL = 50
DEFAULT_SEASON_DAYS = 60
# P0 recovery: bounded one-time S1 grace, no new season / premium reset.
DEFAULT_S1_RECOVERY_GRACE_DAYS = 60
TRACK_FREE = "free"
TRACK_PREMIUM = "premium"
# Bump when reward tables change — ensure_default_season reseeds levels if stale.
REWARD_CATALOG_VERSION = 5
_CATALOG_MARKER_ITEM = "container_void_artifact"
# L50 premium must credit at least this much direct Timekeeper (catalog v3+).
_CATALOG_MIN_L50_TK_SEC = 48 * 3600
_CATALOG_V4_BADGE_MARKER = "bp_s1_legend"
_CATALOG_V5_FLAIR_MARKER = "imperial"

# Soft-capped passive BP XP from activity_xp (planet XP stays uncapped).
PASSIVE_DRIP_DAILY_CAP = 40
SEASON_NOTICE_SEC = 3 * 86400
PASSIVE_DRIP_OP_KEY = "_passive_drip"

OP_BUILD = "op_build_1"
OP_RESEARCH = "op_research_1"
OP_FLEET = "op_fleet_1"
OP_WEEK_ACTIVE = "op_week_active"

# Pace (GC-BPUI): 50 levels × 100 XP = 5000.
# Full daily Ops + drip + weekly ≈ finish in ~28–30 calendar days.
# Season length stays 60d so missed days still complete in-season.
# Targets: stronger than trivial 1×, below Story Ops Q1 (build 5–8 / fleet ~5).
OPS_CATALOG: Dict[str, Dict[str, Any]] = {
    OP_BUILD: {
        "cadence": "daily",
        "target": 3,
        "xp_reward": 40,
        "icon": "⚒",
        "image": "img/pass/build_boost.webp",
        "title_key": "bp_op_build_title",
        "hint_key": "bp_op_build_hint",
        "sources": frozenset({"building_finish"}),
    },
    OP_RESEARCH: {
        "cadence": "daily",
        "target": 2,
        "xp_reward": 45,
        "icon": "◈",
        "image": "img/pass/research_booster.webp",
        "title_key": "bp_op_research_title",
        "hint_key": "bp_op_research_hint",
        "sources": frozenset({"account_research_finish"}),
    },
    OP_FLEET: {
        "cadence": "daily",
        "target": 3,
        "xp_reward": 50,
        "icon": "🚀",
        "image": "img/pass/expedition_ticket.webp",
        "title_key": "bp_op_fleet_title",
        "hint_key": "bp_op_fleet_hint",
        "sources": frozenset({"expedition", "spy", "recycle"}),
    },
    OP_WEEK_ACTIVE: {
        "cadence": "weekly",
        "target": 18,
        "xp_reward": 160,
        "icon": "★",
        "image": "img/pass/xp.webp",
        "title_key": "bp_op_week_title",
        "hint_key": "bp_op_week_hint",
        "sources": frozenset({"building_finish", "account_research_finish", "expedition"}),
    },
}

DAILY_OP_KEYS: List[str] = [OP_BUILD, OP_RESEARCH, OP_FLEET]
WEEKLY_OP_KEYS: List[str] = [OP_WEEK_ACTIVE]


def schema_ready(conn) -> bool:
    return bool(
        table_exists(conn, "battle_pass_seasons")
        and table_exists(conn, "battle_pass_levels")
        and table_exists(conn, "player_battle_pass")
        and table_exists(conn, "battle_pass_claims")
        and table_exists(conn, "battle_pass_ops_progress")
    )


def ops_schema_ready(conn) -> bool:
    return bool(table_exists(conn, "battle_pass_ops_progress"))


def _utc_dt(ts: float) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(float(ts), tz=datetime.timezone.utc)


def daily_period_key(ts: Optional[float] = None) -> str:
    dt = _utc_dt(ts if ts is not None else time.time())
    return f"daily:{dt.strftime('%Y-%m-%d')}"


def weekly_period_key(ts: Optional[float] = None) -> str:
    dt = _utc_dt(ts if ts is not None else time.time())
    iso = dt.isocalendar()
    return f"weekly:{iso.year}-W{iso.week:02d}"


def _json_dumps(payload: Mapping[str, Any]) -> str:
    return json.dumps(dict(payload), ensure_ascii=False, separators=(",", ":"))


def _json_loads(raw: Any) -> dict:
    if not raw:
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    try:
        parsed = json.loads(str(raw))
        return dict(parsed) if isinstance(parsed, dict) else {}
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}


def _item(item_key: str, amount: int = 1) -> Dict[str, Any]:
    return {"item_key": str(item_key), "amount": int(amount)}


def _bundle(
    *items: Dict[str, Any],
    timekeeper_sec: int = 0,
    themes: Optional[List[str]] = None,
    badges: Optional[List[str]] = None,
    auras: Optional[List[str]] = None,
    title_flairs: Optional[List[str]] = None,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "items": list(items),
        "timekeeper_sec": max(0, int(timekeeper_sec or 0)),
    }
    if themes:
        out["themes"] = [str(t).strip().lower() for t in themes if str(t).strip()]
    if badges:
        out["badges"] = [str(b).strip().lower() for b in badges if str(b).strip()]
    if auras:
        out["auras"] = [str(a).strip().lower() for a in auras if str(a).strip()]
    if title_flairs:
        out["title_flairs"] = [
            str(f).strip().lower() for f in title_flairs if str(f).strip()
        ]
    return out


def _with_cosmetics(
    bundle: Dict[str, Any],
    *,
    themes: Optional[List[str]] = None,
    badges: Optional[List[str]] = None,
    auras: Optional[List[str]] = None,
    title_flairs: Optional[List[str]] = None,
) -> Dict[str, Any]:
    out = dict(bundle)
    if themes:
        merged = list(out.get("themes") or [])
        for t in themes:
            key = str(t).strip().lower()
            if key and key not in merged:
                merged.append(key)
        out["themes"] = merged
    if badges:
        merged_b = list(out.get("badges") or [])
        for b in badges:
            key = str(b).strip().lower()
            if key and key not in merged_b:
                merged_b.append(key)
        out["badges"] = merged_b
    if auras:
        merged_a = list(out.get("auras") or [])
        for a in auras:
            key = str(a).strip().lower()
            if key and key not in merged_a:
                merged_a.append(key)
        out["auras"] = merged_a
    if title_flairs:
        merged_f = list(out.get("title_flairs") or [])
        for f in title_flairs:
            key = str(f).strip().lower()
            if key and key not in merged_f:
                merged_f.append(key)
        out["title_flairs"] = merged_f
    return out


def _default_level_rewards(level: int) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Free stays solid; Premium is the FOMO jackpot (meta + season cosmetics)."""
    lv = int(level)

    # --- Free: steady drip, real milestones, never matches Premium density ---
    if lv == DEFAULT_MAX_LEVEL:
        free = _bundle(
            _item("container_epic", 2),
            _item("booster_build_6h"),
            _item("booster_research_6h"),
            timekeeper_sec=1800,
        )
    elif lv % 10 == 0:
        free = _bundle(
            _item("container_epic" if lv >= 30 else "container_rare", 1 + (1 if lv >= 40 else 0)),
            _item("booster_build_1h"),
            timekeeper_sec=600 if lv >= 30 else 300,
        )
    elif lv % 5 == 0:
        free = _bundle(_item("container_rare"), _item("booster_build_15m"), _item("booster_research_15m"))
    elif lv % 3 == 0:
        free = _bundle(_item("booster_research_15m"), _item("booster_production_25"))
    else:
        free = _bundle(_item("booster_build_15m" if lv >= 20 else "booster_build_5m"))

    # --- Premium: every level pays hard; TK sized for multi-hour builds ---
    if lv == DEFAULT_MAX_LEVEL:
        premium = _bundle(
            _item("container_void_artifact", 2),
            _item("container_mythic", 3),
            _item("container_ancient_relic", 2),
            _item("booster_build_24h", 4),
            _item("booster_research_24h", 4),
            _item("booster_production_100", 3),
            timekeeper_sec=48 * 3600,
        )
    elif lv == 40:
        premium = _bundle(
            _item("container_ancient_relic", 2),
            _item("container_mythic", 2),
            _item("container_relic", 2),
            _item("booster_build_24h", 3),
            _item("booster_research_24h", 3),
            _item("booster_production_100", 2),
            timekeeper_sec=24 * 3600,
        )
    elif lv == 25:
        premium = _bundle(
            _item("container_mythic", 2),
            _item("container_relic", 2),
            _item("booster_build_24h", 2),
            _item("booster_research_24h"),
            _item("booster_research_6h", 2),
            _item("booster_production_100"),
            timekeeper_sec=12 * 3600,
        )
    elif lv % 10 == 0:
        premium = _bundle(
            _item("container_relic" if lv >= 30 else "container_epic", 3),
            _item("container_event_special", 2),
            _item("booster_build_24h" if lv >= 30 else "booster_build_6h", 2 if lv >= 30 else 3),
            _item("booster_research_24h" if lv >= 30 else "booster_research_6h", 2 if lv >= 30 else 3),
            _item("booster_production_100" if lv >= 30 else "booster_production_50", 2),
            timekeeper_sec=(12 * 3600) if lv >= 30 else (6 * 3600),
        )
    elif lv % 5 == 0:
        premium = _bundle(
            _item("container_epic", 2),
            _item("container_rare", 3),
            _item("booster_build_6h", 3),
            _item("booster_research_6h", 3),
            _item("booster_production_50", 2),
            timekeeper_sec=6 * 3600,
        )
    elif lv % 3 == 0:
        premium = _bundle(
            _item("container_rare", 2),
            _item("booster_build_6h"),
            _item("booster_research_6h"),
            _item("booster_build_1h", 2),
            _item("booster_research_1h", 2),
            _item("booster_production_50"),
            timekeeper_sec=3 * 3600,
        )
    else:
        premium = _bundle(
            _item("container_rare" if lv >= 10 else "container_basic", 2),
            _item("booster_build_6h" if lv >= 20 else "booster_build_1h", 2),
            _item("booster_research_1h", 2),
            _item("booster_production_25"),
            timekeeper_sec=(2 * 3600) if lv >= 20 else 3600,
        )

    # Season cosmetics (own layer — never gates base themes cyan/violet/…)
    if lv == 10:
        free = _with_cosmetics(free, themes=["ash"], auras=["rim_ash"])
    elif lv == 20:
        free = _with_cosmetics(free, badges=["bp_s1_attendee"], title_flairs=["etched"])
    elif lv == 40:
        free = _with_cosmetics(free, themes=["steel"], auras=["rim_steel"])

    if lv == 15:
        premium = _with_cosmetics(premium, themes=["gold"], auras=["aura_gold"])
    elif lv == 20:
        premium = _with_cosmetics(premium, themes=["plasma"], auras=["aura_plasma"])
    elif lv == 25:
        premium = _with_cosmetics(
            premium, badges=["bp_s1_operative"], title_flairs=["signal"]
        )
    elif lv == 40:
        premium = _with_cosmetics(
            premium, themes=["void"], badges=["bp_s1_elite"], auras=["aura_void"]
        )
    elif lv == DEFAULT_MAX_LEVEL:
        premium = _with_cosmetics(
            premium, badges=["bp_s1_legend"], title_flairs=["imperial"]
        )

    return free, premium


def _season_levels_stale(conn, season_id: int) -> bool:
    """True if level rows missing or catalog older than REWARD_CATALOG_VERSION marker."""
    count = conn.execute(
        "SELECT COUNT(*) AS c FROM battle_pass_levels WHERE season_id = ?;",
        (int(season_id),),
    ).fetchone()
    if int(count["c"] or 0) < DEFAULT_MAX_LEVEL:
        return True
    row = conn.execute(
        """
        SELECT premium_reward_json FROM battle_pass_levels
        WHERE season_id = ? AND level = ? LIMIT 1;
        """,
        (int(season_id), DEFAULT_MAX_LEVEL),
    ).fetchone()
    if not row:
        return True
    payload = _json_loads(row["premium_reward_json"])
    keys = {str(i.get("item_key") or "") for i in (payload.get("items") or []) if isinstance(i, dict)}
    tk = int(payload.get("timekeeper_sec") or 0)
    void_amt = 0
    for item in payload.get("items") or []:
        if isinstance(item, dict) and str(item.get("item_key") or "") == _CATALOG_MARKER_ITEM:
            void_amt = int(item.get("amount") or 0)
            break
    return (
        _CATALOG_MARKER_ITEM not in keys
        or void_amt < 2
        or tk < _CATALOG_MIN_L50_TK_SEC
        or _CATALOG_V4_BADGE_MARKER not in {
            str(b).strip().lower() for b in (payload.get("badges") or []) if b
        }
        or _CATALOG_V5_FLAIR_MARKER not in {
            str(f).strip().lower() for f in (payload.get("title_flairs") or []) if f
        }
    )


def _seed_season_levels(conn, season_id: int) -> None:
    """Idempotently publish the reward catalog.

    Never DELETE+INSERT here: game-state may call this concurrently on a cold
    launch. Ordered UPSERTs make both SQLite and PostgreSQL safe when several
    authenticated requests observe a stale/missing catalog at the same time.
    """
    sid = int(season_id)
    for level in range(1, DEFAULT_MAX_LEVEL + 1):
        free, premium = _default_level_rewards(level)
        conn.execute(
            """
            INSERT INTO battle_pass_levels (
                season_id, level, free_reward_json, premium_reward_json
            ) VALUES (?, ?, ?, ?)
            ON CONFLICT (season_id, level) DO UPDATE SET
                free_reward_json = excluded.free_reward_json,
                premium_reward_json = excluded.premium_reward_json;
            """,
            (sid, level, _json_dumps(free), _json_dumps(premium)),
        )


def _recover_expired_default_season_once(conn, season_id: int, now: float) -> None:
    """One-time bounded grace for the original 60-day S1 pass.

    S1 was left active after its expiry, so Ops became impossible to earn.
    Extend only an *expired, original-length* default S1 for another 60 days.
    Do not change its id, XP, premium entitlements, rewards or claims. Never
    extend already-graced seasons again or touch operator-created seasons.
    """
    row = conn.execute(
        "SELECT slug, starts_at, ends_at FROM battle_pass_seasons "
        "WHERE id = ? AND active = 1 LIMIT 1;",
        (int(season_id),),
    ).fetchone()
    if not row or str(row["slug"]) != DEFAULT_SEASON_SLUG:
        return
    start = float(row["starts_at"] or 0)
    end = float(row["ends_at"] or 0)
    normal_seconds = DEFAULT_SEASON_DAYS * 86400
    extended_end = start + (DEFAULT_SEASON_DAYS + DEFAULT_S1_RECOVERY_GRACE_DAYS) * 86400
    # Original season only; a 120-day already-extended season is left alone.
    if not (start > 0 and start < end < now < extended_end):
        return
    if end - start > normal_seconds + 1:
        return
    conn.execute(
        "UPDATE battle_pass_seasons SET ends_at = ? "
        "WHERE id = ? AND active = 1 AND ends_at = ?;",
        (extended_end, int(season_id), end),
    )


def ensure_default_season(conn, *, now: Optional[float] = None) -> Optional[int]:
    """Ensure an active season + level catalog exists. Returns season id."""
    if not schema_ready(conn):
        return None
    ts = float(now if now is not None else time.time())
    row = conn.execute(
        """
        SELECT id FROM battle_pass_seasons
        WHERE active = 1
        ORDER BY id DESC
        LIMIT 1;
        """
    ).fetchone()
    if row:
        sid = int(row["id"])
        _recover_expired_default_season_once(conn, sid, ts)
        if _season_levels_stale(conn, sid):
            _seed_season_levels(conn, sid)
        return sid

    existing = conn.execute(
        "SELECT id FROM battle_pass_seasons WHERE slug = ? LIMIT 1;",
        (DEFAULT_SEASON_SLUG,),
    ).fetchone()
    if existing:
        sid = int(existing["id"])
        conn.execute("UPDATE battle_pass_seasons SET active = 0;")
        conn.execute(
            "UPDATE battle_pass_seasons SET active = 1, starts_at = ?, ends_at = ? WHERE id = ?;",
            (ts, ts + DEFAULT_SEASON_DAYS * 86400, sid),
        )
    else:
        # Cold-launch requests can arrive together. The unique slug is the
        # serialization point: losing requests do nothing instead of aborting
        # their PostgreSQL transaction with UniqueViolation.
        conn.execute(
            """
            INSERT INTO battle_pass_seasons (
                slug, title_key, starts_at, ends_at, xp_per_level, max_level, active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT (slug) DO NOTHING;
            """,
            (
                DEFAULT_SEASON_SLUG,
                "bp_season_default_title",
                ts,
                ts + DEFAULT_SEASON_DAYS * 86400,
                DEFAULT_XP_PER_LEVEL,
                DEFAULT_MAX_LEVEL,
                ts,
            ),
        )
        existing = conn.execute(
            "SELECT id FROM battle_pass_seasons WHERE slug = ? LIMIT 1;",
            (DEFAULT_SEASON_SLUG,),
        ).fetchone()
        if not existing:
            return None
        sid = int(existing["id"])

    if _season_levels_stale(conn, sid):
        _seed_season_levels(conn, sid)
    return sid


def season_number(slug: Any) -> int:
    """genesis_s2 -> 2"""
    tail = str(slug or "").rpartition("_s")[2]
    return int(tail) if tail.isdigit() else 1


def _season_date(ts: Any) -> str:
    return _utc_dt(float(ts or 0)).strftime("%d.%m.%Y")


def season_message(kind: str, number: int, ends_at: float, *, locale: Optional[str] = None) -> Tuple[str, str]:
    """Subject and text of the message about a season start ("start") or its near end ("soon")."""
    from .i18n import tr

    values = {
        "n": int(number),
        "next": int(number) + 1,
        "date": _season_date(ends_at),
    }
    if kind == "start":
        subject = tr("bp_season_started", locale=locale, **values)
        keys = ("bp_season_started_levels", "bp_season_started_keep", "bp_season_started_premium", "bp_season_rule")
    else:
        subject = tr("bp_season_soon_title", locale=locale, **values)
        keys = ("bp_season_rule", "bp_season_started_keep")
    return subject, "\n\n".join(tr(key, locale=locale, **values) for key in keys)


def _tell_everyone(conn, kind: str, number: int, ends_at: float) -> int:
    from .i18n import DEFAULT_LOCALE
    from .messages import SYSTEM_BROADCAST_SENDER, create_message

    # Stored in the default language; game/system_messages.py shows it in the reader's language.
    subject, body = season_message(kind, number, ends_at, locale=DEFAULT_LOCALE)
    meta = {"kind": "bp_season", "event": kind, "number": int(number), "ends_at": float(ends_at)}
    sent = 0
    for row in conn.execute("SELECT id FROM players ORDER BY id ASC;").fetchall():
        result = create_message(
            int(row["id"]), subject, body, category="system", sender_name=SYSTEM_BROADCAST_SENDER, metadata=meta, conn=conn
        )
        sent += 1 if result.get("ok") else 0
    return sent


def _start_next_season(conn, old: Mapping[str, Any], *, now: float) -> int:
    """Close the ended season and open the next one. Runs inside the caller's write transaction."""
    closed = conn.execute(
        "UPDATE battle_pass_seasons SET active = 0 WHERE id = ? AND active = 1;", (int(old["id"]),)
    )
    if int(closed.rowcount or 0) != 1:
        return 0
    number = season_number(old["slug"]) + 1
    slug, ends_at = f"genesis_s{number}", now + DEFAULT_SEASON_DAYS * 86400
    conn.execute(
        """
        INSERT INTO battle_pass_seasons (
            slug, title_key, starts_at, ends_at, xp_per_level, max_level, active, created_at
        ) VALUES (?, 'bp_season_default_title', ?, ?, ?, ?, 1, ?);
        """,
        (slug, now, ends_at, DEFAULT_XP_PER_LEVEL, DEFAULT_MAX_LEVEL, now),
    )
    sid = int(conn.execute("SELECT id FROM battle_pass_seasons WHERE slug = ?;", (slug,)).fetchone()["id"])
    _seed_season_levels(conn, sid)
    # Premium bought after the old season had already ended was worth nothing: it counts for the new one.
    conn.execute(
        """
        INSERT INTO player_battle_pass (
            player_id, season_id, xp, level, premium_unlocked, premium_unlocked_at, updated_at
        )
        SELECT player_id, ?, 0, 0, 1, ?, ? FROM player_battle_pass
        WHERE season_id = ? AND premium_unlocked = 1 AND premium_unlocked_at > ?;
        """,
        (sid, now, now, int(old["id"]), float(old["ends_at"])),
    )
    _tell_everyone(conn, "start", number, ends_at)
    return number


def season_auto_start() -> bool:
    """``GC_SEASON_AUTO_START``: ``on`` | ``off``. Read per call.

    Without a value only the DEV universe starts the next season by itself. Any other universe waits
    for the owner's explicit ``on``: a started season can not be taken back.
    """
    from .config import dev_first

    return dev_first("GC_SEASON_AUTO_START")


def run_season_tick(*, now: Optional[float] = None) -> Dict[str, Any]:
    """Maintenance: warn before a season ends and start the next one right after it."""
    from .db import begin_write_transaction, commit, db, rollback

    if not season_auto_start():
        return {"ok": True, "skipped": "auto_start_off"}

    ts = float(now if now is not None else time.time())
    query = """
        SELECT id, slug, ends_at, end_notice_sent FROM battle_pass_seasons
        WHERE active = 1 ORDER BY id DESC LIMIT 1;
    """
    conn = db()
    try:
        if not schema_ready(conn):
            return {"ok": True, "skipped": "schema"}
        row = conn.execute(query).fetchone()
        if not row or not row["ends_at"] or ts < float(row["ends_at"]) - SEASON_NOTICE_SEC:
            return {"ok": True}
        ended = ts > float(row["ends_at"])
        if not ended and int(row["end_notice_sent"] or 0):
            return {"ok": True}
        rollback(conn)
        begin_write_transaction(conn)
        if ended:
            started = _start_next_season(conn, dict(row), now=ts)
            commit(conn)
            return {"ok": True, "started": started}
        marked = conn.execute(
            "UPDATE battle_pass_seasons SET end_notice_sent = 1 WHERE id = ? AND end_notice_sent = 0;", (int(row["id"]),)
        )
        if int(marked.rowcount or 0) == 1:
            _tell_everyone(conn, "soon", season_number(row["slug"]), float(row["ends_at"]))
        commit(conn)
        return {"ok": True, "noticed": True}
    except Exception:
        rollback(conn)
        raise
    finally:
        conn.close()


def _leftovers(player_id: int, *, conn) -> Tuple[Optional[Dict[str, Any]], List[Tuple[int, str, Dict[str, Any]]]]:
    """Reached but unclaimed rewards of the season before the active one."""
    row = conn.execute(
        """
        SELECT s.id, s.slug, p.level, p.premium_unlocked
        FROM battle_pass_seasons s
        JOIN player_battle_pass p ON p.season_id = s.id AND p.player_id = ?
        WHERE s.id = (SELECT MAX(id) FROM battle_pass_seasons WHERE active = 0);
        """,
        (int(player_id),),
    ).fetchone()
    if not row or int(row["level"] or 0) <= 0:
        return None, []
    sid = int(row["id"])
    claimed = {
        (int(r["level"]), str(r["track"]))
        for r in conn.execute(
            "SELECT level, track FROM battle_pass_claims WHERE player_id = ? AND season_id = ?;", (int(player_id), sid)
        ).fetchall()
    }
    out = []
    for r in conn.execute(
        """
        SELECT level, free_reward_json, premium_reward_json FROM battle_pass_levels
        WHERE season_id = ? AND level <= ? ORDER BY level ASC;
        """,
        (sid, int(row["level"])),
    ).fetchall():
        for track, column in ((TRACK_FREE, "free_reward_json"), (TRACK_PREMIUM, "premium_reward_json")):
            if track == TRACK_PREMIUM and not row["premium_unlocked"]:
                continue
            if (int(r["level"]), track) not in claimed:
                out.append((int(r["level"]), track, _json_loads(r[column])))
    return {"id": sid, "number": season_number(row["slug"])}, out


def claim_leftovers(player_id: int, *, conn, now: Optional[float] = None) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Hand out everything the player had earned in the last season but not collected."""
    if not schema_ready(conn):
        return False, "battle_pass_unavailable", None
    ts, pid = float(now if now is not None else time.time()), int(player_id)
    season, rewards = _leftovers(pid, conn=conn)
    if not season or not rewards:
        return False, "nothing_to_claim", None
    items: Dict[str, int] = {}
    total: Dict[str, Any] = {"timekeeper_sec": 0, "themes": [], "badges": [], "auras": [], "title_flairs": []}
    for level, track, reward in rewards:
        # The unique key stops a second request before anything is handed out twice.
        conn.execute(
            """
            INSERT INTO battle_pass_claims (player_id, season_id, level, track, reward_json, claimed_at)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (pid, season["id"], level, track, _json_dumps(reward), ts),
        )
        for item in reward.get("items") or []:
            key = str(item.get("item_key") or "")
            items[key] = items.get(key, 0) + int(item.get("amount") or 0)
        total["timekeeper_sec"] += int(reward.get("timekeeper_sec") or 0)
        for kind in ("themes", "badges", "auras", "title_flairs"):
            total[kind] += [key for key in reward.get(kind) or [] if key not in total[kind]]
    total["items"] = [{"item_key": key, "amount": amount} for key, amount in items.items()]
    ok, granted = _grant_bundle(pid, total, conn=conn, source=f"battle_pass:{season['id']}:rest")
    if not ok:
        return False, "grant_failed", None
    return True, "ok", {"count": len(rewards), "reward": _reward_preview(total), "granted": granted}


def get_active_season(conn, *, now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    if not schema_ready(conn):
        return None
    ts = float(now if now is not None else time.time())
    sid = ensure_default_season(conn, now=ts)
    if not sid:
        return None
    row = conn.execute(
        """
        SELECT id, slug, title_key, starts_at, ends_at, xp_per_level, max_level, active
        FROM battle_pass_seasons WHERE id = ? LIMIT 1;
        """,
        (sid,),
    ).fetchone()
    if not row:
        return None
    remaining = max(0, int(float(row["ends_at"] or 0) - ts))
    from .time_format import format_duration_human

    return {
        "id": int(row["id"]),
        "slug": str(row["slug"]),
        "title_key": str(row["title_key"] or "bp_season_default_title"),
        "starts_at": float(row["starts_at"] or 0),
        "ends_at": float(row["ends_at"] or 0),
        "xp_per_level": int(row["xp_per_level"] or DEFAULT_XP_PER_LEVEL),
        "max_level": int(row["max_level"] or DEFAULT_MAX_LEVEL),
        "active": bool(row["active"]),
        "number": season_number(row["slug"]),
        "ended": bool(row["ends_at"]) and ts > float(row["ends_at"]),
        "ends_date": _season_date(row["ends_at"]),
        "auto_next": season_auto_start(),
        "seconds_remaining": remaining,
        "remaining_label": format_duration_human(remaining, max_parts=3),
    }


def _ensure_player_row(player_id: int, season_id: int, *, conn, now: float) -> Dict[str, Any]:
    row = conn.execute(
        """
        SELECT player_id, season_id, xp, level, premium_unlocked, premium_unlocked_at, updated_at
        FROM player_battle_pass
        WHERE player_id = ? AND season_id = ?
        LIMIT 1;
        """,
        (int(player_id), int(season_id)),
    ).fetchone()
    if row:
        return {
            "player_id": int(row["player_id"]),
            "season_id": int(row["season_id"]),
            "xp": int(row["xp"] or 0),
            "level": int(row["level"] or 0),
            "premium_unlocked": bool(row["premium_unlocked"]),
            "premium_unlocked_at": float(row["premium_unlocked_at"]) if row["premium_unlocked_at"] else None,
            "updated_at": float(row["updated_at"] or 0),
        }
    premium = False
    if entitlements_ready(conn):
        premium = has_entitlement(
            int(player_id),
            KIND_BATTLE_PASS_PREMIUM,
            conn=conn,
            season_id=int(season_id),
        ) or has_entitlement(
            int(player_id),
            KIND_BATTLE_PASS_PREMIUM,
            conn=conn,
            season_id=None,
        )
    # Two first actions at the same moment: a duplicate key would abort the whole action on PostgreSQL.
    conn.execute(
        """
        INSERT INTO player_battle_pass (
            player_id, season_id, xp, level, premium_unlocked, premium_unlocked_at, updated_at
        ) VALUES (?, ?, 0, 0, ?, ?, ?)
        ON CONFLICT (player_id, season_id) DO NOTHING;
        """,
        (
            int(player_id),
            int(season_id),
            1 if premium else 0,
            float(now) if premium else None,
            float(now),
        ),
    )
    # A parallel request for the same player may have won the INSERT. Read the
    # canonical row instead of returning assumptions from this request.
    row = conn.execute(
        """
        SELECT player_id, season_id, xp, level, premium_unlocked, premium_unlocked_at, updated_at
        FROM player_battle_pass
        WHERE player_id = ? AND season_id = ?
        LIMIT 1;
        """,
        (int(player_id), int(season_id)),
    ).fetchone()
    if not row:
        raise RuntimeError("battle_pass_player_row_missing_after_upsert")
    return {
        "player_id": int(row["player_id"]),
        "season_id": int(row["season_id"]),
        "xp": int(row["xp"] or 0),
        "level": int(row["level"] or 0),
        "premium_unlocked": bool(row["premium_unlocked"]),
        "premium_unlocked_at": float(row["premium_unlocked_at"]) if row["premium_unlocked_at"] else None,
        "updated_at": float(row["updated_at"] or 0),
    }


def _level_from_xp(xp: int, xp_per_level: int, max_level: int) -> int:
    if xp_per_level <= 0:
        return 0
    return min(int(max_level), int(xp) // int(xp_per_level))


def _ops_period_key(cadence: str, ts: float) -> str:
    if str(cadence) == "weekly":
        return weekly_period_key(ts)
    return daily_period_key(ts)


def ensure_ops_for_period(
    player_id: int,
    season_id: int,
    *,
    conn,
    now: Optional[float] = None,
) -> None:
    """Ensure daily + weekly op rows exist for the current periods."""
    if not ops_schema_ready(conn):
        return
    ts = float(now if now is not None else time.time())
    pid = int(player_id)
    sid = int(season_id)
    for op_key, meta in OPS_CATALOG.items():
        period = _ops_period_key(str(meta["cadence"]), ts)
        target = int(meta["target"])
        xp_reward = int(meta["xp_reward"])
        conn.execute(
            """
            INSERT OR IGNORE INTO battle_pass_ops_progress (
                player_id, season_id, period_key, op_key,
                progress, target, xp_reward, claimed_at, updated_at
            ) VALUES (?, ?, ?, ?, 0, ?, ?, NULL, ?);
            """,
            (pid, sid, period, op_key, target, xp_reward, ts),
        )
        # Unclaimed rows pick up catalog XP/target changes (pace retunes without a new period).
        conn.execute(
            """
            UPDATE battle_pass_ops_progress
            SET target = ?, xp_reward = ?, updated_at = ?
            WHERE player_id = ? AND season_id = ? AND period_key = ? AND op_key = ?
              AND claimed_at IS NULL;
            """,
            (target, xp_reward, ts, pid, sid, period, op_key),
        )


def _get_op_row(
    player_id: int,
    season_id: int,
    period_key: str,
    op_key: str,
    *,
    conn,
) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        """
        SELECT player_id, season_id, period_key, op_key, progress, target,
               xp_reward, claimed_at, updated_at
        FROM battle_pass_ops_progress
        WHERE player_id = ? AND season_id = ? AND period_key = ? AND op_key = ?
        LIMIT 1;
        """,
        (int(player_id), int(season_id), str(period_key), str(op_key)),
    ).fetchone()
    return dict(row) if row else None


def _drip_granted_today(player_id: int, season_id: int, period_key: str, *, conn) -> int:
    row = _get_op_row(player_id, season_id, period_key, PASSIVE_DRIP_OP_KEY, conn=conn)
    return int(row["progress"]) if row else 0


def credit_activity_drip_xp(
    player_id: int,
    amount: int,
    *,
    conn,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Credit BP XP from activity with a daily soft-cap (planet XP unaffected)."""
    if not schema_ready(conn):
        return {"granted": False, "reason": "unavailable", "amount": 0}
    want = max(0, int(amount or 0))
    if want <= 0:
        return {"granted": False, "reason": "zero", "amount": 0}

    ts = float(now if now is not None else time.time())
    season = get_active_season(conn, now=ts)
    if not season:
        return {"granted": False, "reason": "no_season", "amount": 0}
    if ts < float(season["starts_at"]) or (season["ends_at"] and ts > float(season["ends_at"])):
        return {"granted": False, "reason": "season_inactive", "amount": 0}

    sid = int(season["id"])
    pid = int(player_id)
    period = daily_period_key(ts)
    _ensure_player_row(pid, sid, conn=conn, now=ts)

    already = _drip_granted_today(pid, sid, period, conn=conn)
    remaining = max(0, PASSIVE_DRIP_DAILY_CAP - already)
    grant = min(want, remaining)
    if grant <= 0:
        return {
            "granted": False,
            "reason": "daily_drip_cap",
            "amount": 0,
            "daily_cap": PASSIVE_DRIP_DAILY_CAP,
            "daily_granted": already,
        }

    result = credit_xp(pid, grant, conn=conn, now=ts)
    if not result.get("granted"):
        return {**result, "amount": 0}

    conn.execute(
        """
        INSERT INTO battle_pass_ops_progress (
            player_id, season_id, period_key, op_key,
            progress, target, xp_reward, claimed_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 0, NULL, ?)
        ON CONFLICT(player_id, season_id, period_key, op_key) DO UPDATE SET
            progress = battle_pass_ops_progress.progress + excluded.progress,
            updated_at = excluded.updated_at;
        """,
        (pid, sid, period, PASSIVE_DRIP_OP_KEY, grant, PASSIVE_DRIP_DAILY_CAP, ts),
    )
    return {
        "granted": True,
        "reason": "ok",
        "amount": grant,
        "daily_cap": PASSIVE_DRIP_DAILY_CAP,
        "daily_granted": already + grant,
        "xp": result.get("xp"),
        "level": result.get("level"),
    }


def apply_op_progress(
    player_id: int,
    source_key: str,
    *,
    conn,
    amount: int = 1,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Increment Season Ops counters that match the activity source.

    Returns ``completed`` op_keys that newly reached their target (claimable XP).
    """
    if not schema_ready(conn):
        return {"updated": False, "reason": "unavailable", "ops": [], "completed": []}
    src = str(source_key or "").strip()
    delta = max(0, int(amount or 0))
    if not src or delta <= 0:
        return {"updated": False, "reason": "noop", "ops": [], "completed": []}

    ts = float(now if now is not None else time.time())
    season = get_active_season(conn, now=ts)
    if not season:
        return {"updated": False, "reason": "no_season", "ops": [], "completed": []}
    if season["ended"]:
        return {"updated": False, "reason": "season_inactive", "ops": [], "completed": []}
    sid = int(season["id"])
    pid = int(player_id)
    _ensure_player_row(pid, sid, conn=conn, now=ts)
    ensure_ops_for_period(pid, sid, conn=conn, now=ts)

    touched: List[str] = []
    completed: List[str] = []
    for op_key, meta in OPS_CATALOG.items():
        sources = meta.get("sources") or frozenset()
        if src not in sources:
            continue
        period = _ops_period_key(str(meta["cadence"]), ts)
        row = _get_op_row(pid, sid, period, op_key, conn=conn)
        if not row:
            continue
        if row.get("claimed_at"):
            continue
        target = int(row["target"] or meta["target"])
        prev = int(row["progress"] or 0)
        new_prog = min(target, prev + delta)
        if new_prog == prev:
            continue
        conn.execute(
            """
            UPDATE battle_pass_ops_progress
            SET progress = ?, updated_at = ?
            WHERE player_id = ? AND season_id = ? AND period_key = ? AND op_key = ?;
            """,
            (new_prog, ts, pid, sid, period, op_key),
        )
        touched.append(op_key)
        if prev < target <= new_prog:
            completed.append(op_key)

    return {
        "updated": bool(touched),
        "ops": touched,
        "completed": completed,
        "reason": "ok" if touched else "none",
    }


def claim_op(
    player_id: int,
    op_key: str,
    *,
    conn,
    period_key: Optional[str] = None,
    now: Optional[float] = None,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Claim XP for a completed Season Op.

    Always claims the current server period for the op cadence.
    Client ``period_key`` is ignored (stale DOM after UTC midnight).
    """
    if not schema_ready(conn):
        return False, "battle_pass_unavailable", None
    key = str(op_key or "").strip()
    meta = OPS_CATALOG.get(key)
    if not meta or key.startswith("_"):
        return False, "unknown_op", None

    ts = float(now if now is not None else time.time())
    season = get_active_season(conn, now=ts)
    if not season:
        return False, "no_season", None
    if season["ended"]:
        return False, "season_inactive", None
    sid = int(season["id"])
    pid = int(player_id)
    _ensure_player_row(pid, sid, conn=conn, now=ts)
    ensure_ops_for_period(pid, sid, conn=conn, now=ts)

    # Server owns the period; ignore client period_key (UTC rollover safety).
    _ = period_key
    period = _ops_period_key(str(meta["cadence"]), ts)
    row = _get_op_row(pid, sid, period, key, conn=conn)
    if not row:
        return False, "op_missing", None
    if row.get("claimed_at"):
        return False, "already_claimed", None
    if int(row["progress"] or 0) < int(row["target"] or meta["target"]):
        return False, "incomplete", None

    xp_reward = int(row["xp_reward"] or meta["xp_reward"])
    credited = credit_xp(pid, xp_reward, conn=conn, now=ts)
    if not credited.get("granted"):
        return False, str(credited.get("reason") or "credit_failed"), None

    conn.execute(
        """
        UPDATE battle_pass_ops_progress
        SET claimed_at = ?, updated_at = ?
        WHERE player_id = ? AND season_id = ? AND period_key = ? AND op_key = ?;
        """,
        (ts, ts, pid, sid, period, key),
    )
    state = serialize_for_client(pid, conn=conn, now=ts, include_tracks=True)
    return True, "ok", {
        "op_key": key,
        "period_key": period,
        "xp_reward": xp_reward,
        "xp": credited.get("xp"),
        "level": credited.get("level"),
        "battle_pass": state,
    }


def _serialize_op_row(row: Mapping[str, Any], meta: Mapping[str, Any], *, ended: bool = False) -> Dict[str, Any]:
    progress = int(row.get("progress") or 0)
    target = int(row.get("target") or meta.get("target") or 1)
    claimed = row.get("claimed_at") is not None
    complete = progress >= target
    return {
        "op_key": str(row.get("op_key")),
        "period_key": str(row.get("period_key")),
        "cadence": str(meta.get("cadence") or "daily"),
        "title_key": str(meta.get("title_key") or ""),
        "hint_key": str(meta.get("hint_key") or ""),
        "icon": str(meta.get("icon") or "◆"),
        "image": str(meta.get("image") or ""),
        "progress": progress,
        "target": target,
        "xp_reward": int(row.get("xp_reward") or meta.get("xp_reward") or 0),
        "complete": complete,
        "claimed": claimed,
        "claimable": bool(complete and not claimed and not ended),
    }


def _op_row_for_serialize(
    player_id: int,
    season_id: int,
    period_key: str,
    op_key: str,
    *,
    rows: Mapping[Tuple[str, str], Mapping[str, Any]],
) -> Dict[str, Any]:
    """Read-only current-period row; missing Ops are virtual until a real mutation."""
    meta = OPS_CATALOG[str(op_key)]
    row = rows.get((str(period_key), str(op_key)))
    if row is None:
        return {
            "player_id": int(player_id),
            "season_id": int(season_id),
            "period_key": str(period_key),
            "op_key": str(op_key),
            "progress": 0,
            "target": int(meta["target"]),
            "xp_reward": int(meta["xp_reward"]),
            "claimed_at": None,
            "updated_at": 0.0,
        }
    # Unclaimed rows reflect live catalog retunes in the client without
    # rewriting the same target/xp values on every poll.
    if row.get("claimed_at") is None:
        row = dict(row)
        row["target"] = int(meta["target"])
        row["xp_reward"] = int(meta["xp_reward"])
    return dict(row)


def serialize_ops(
    player_id: int,
    season_id: int,
    *,
    conn,
    now: Optional[float] = None,
    ended: bool = False,
) -> Dict[str, Any]:
    if not ops_schema_ready(conn):
        return {"daily": [], "weekly": [], "drip_cap": PASSIVE_DRIP_DAILY_CAP, "drip_today": 0}
    ts = float(now if now is not None else time.time())
    pid = int(player_id)
    sid = int(season_id)
    daily_key = daily_period_key(ts)
    weekly_key = weekly_period_key(ts)
    rows = {
        (str(row["period_key"]), str(row["op_key"])): dict(row)
        for row in conn.execute(
            """
            SELECT player_id, season_id, period_key, op_key, progress, target,
                   xp_reward, claimed_at, updated_at
            FROM battle_pass_ops_progress
            WHERE player_id = ? AND season_id = ? AND period_key IN (?, ?);
            """,
            (pid, sid, str(daily_key), str(weekly_key)),
        ).fetchall()
    }
    drip = rows.get((str(daily_key), PASSIVE_DRIP_OP_KEY))
    drip_today = int(drip["progress"]) if drip else 0

    daily: List[Dict[str, Any]] = []
    for op_key in DAILY_OP_KEYS:
        meta = OPS_CATALOG[op_key]
        row = _op_row_for_serialize(pid, sid, daily_key, op_key, rows=rows)
        daily.append(_serialize_op_row(row, meta, ended=ended))

    weekly: List[Dict[str, Any]] = []
    for op_key in WEEKLY_OP_KEYS:
        meta = OPS_CATALOG[op_key]
        row = _op_row_for_serialize(pid, sid, weekly_key, op_key, rows=rows)
        weekly.append(_serialize_op_row(row, meta, ended=ended))

    return {
        "daily": daily,
        "weekly": weekly,
        "drip_cap": PASSIVE_DRIP_DAILY_CAP,
        "drip_today": drip_today,
        "daily_period_key": daily_key,
        "weekly_period_key": weekly_key,
    }

def claimable_count_for_nav(
    player_id: int,
    *,
    conn,
    now: Optional[float] = None,
) -> int:
    """Read-only Battle Pass attention count for nav/fingerprint hot paths.

    The full serializer also builds season presentation plus 3 daily + 1 weekly
    Op objects. Nav only hashes the aggregate claimable count, so read the same
    facts in three compact queries and never ensure/seed rows from a poll.
    """
    if not schema_ready(conn):
        return 0

    ts = float(now if now is not None else time.time())
    pid = int(player_id)
    progress = conn.execute(
        """
        SELECT
            s.id AS season_id,
            s.ends_at AS ends_at,
            COALESCE(p.level, 0) AS level,
            COALESCE(p.premium_unlocked, 0) AS premium_unlocked
        FROM battle_pass_seasons s
        LEFT JOIN player_battle_pass p
          ON p.player_id = ?
         AND p.season_id = s.id
        WHERE s.active = 1
        ORDER BY s.id DESC
        LIMIT 1;
        """,
        (pid,),
    ).fetchone()
    if not progress:
        return 0

    sid = int(progress["season_id"])
    level = max(0, int(progress["level"] or 0))
    premium = bool(progress["premium_unlocked"])
    claimable = 0

    if level > 0:
        claimed = conn.execute(
            """
            SELECT
                SUM(CASE WHEN track = ? THEN 1 ELSE 0 END) AS free_claimed,
                SUM(CASE WHEN track = ? THEN 1 ELSE 0 END) AS premium_claimed
            FROM battle_pass_claims
            WHERE player_id = ?
              AND season_id = ?
              AND level BETWEEN 1 AND ?;
            """,
            (TRACK_FREE, TRACK_PREMIUM, pid, sid, level),
        ).fetchone()
        free_claimed = int((claimed["free_claimed"] if claimed else 0) or 0)
        premium_claimed = int((claimed["premium_claimed"] if claimed else 0) or 0)
        claimable += max(0, level - free_claimed)
        if premium:
            claimable += max(0, level - premium_claimed)

    ended = bool(progress["ends_at"]) and ts > float(progress["ends_at"])
    if not ended and ops_schema_ready(conn):
        daily_key = daily_period_key(ts)
        weekly_key = weekly_period_key(ts)
        daily_placeholders = ",".join("?" for _ in DAILY_OP_KEYS)
        weekly_placeholders = ",".join("?" for _ in WEEKLY_OP_KEYS)
        rows = conn.execute(
            f"""
            SELECT period_key, op_key, progress, claimed_at
            FROM battle_pass_ops_progress
            WHERE player_id = ?
              AND season_id = ?
              AND (
                    (period_key = ? AND op_key IN ({daily_placeholders}))
                 OR (period_key = ? AND op_key IN ({weekly_placeholders}))
              );
            """,
            (
                pid,
                sid,
                daily_key,
                *DAILY_OP_KEYS,
                weekly_key,
                *WEEKLY_OP_KEYS,
            ),
        ).fetchall()
        for row in rows:
            if row["claimed_at"] is not None:
                continue
            meta = OPS_CATALOG.get(str(row["op_key"] or ""))
            if not meta:
                continue
            if int(row["progress"] or 0) >= int(meta["target"]):
                claimable += 1

    return max(0, int(claimable))


def credit_xp(
    player_id: int,
    amount: int,
    *,
    conn,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Credit battle-pass XP for the active season. Idempotent caller responsibility."""
    if not schema_ready(conn):
        return {"granted": False, "reason": "unavailable"}
    amt = max(0, int(amount or 0))
    if amt <= 0:
        return {"granted": False, "reason": "zero"}
    ts = float(now if now is not None else time.time())
    season = get_active_season(conn, now=ts)
    if not season:
        return {"granted": False, "reason": "no_season"}
    if ts < float(season["starts_at"]) or (season["ends_at"] and ts > float(season["ends_at"])):
        return {"granted": False, "reason": "season_inactive"}

    _ensure_player_row(int(player_id), int(season["id"]), conn=conn, now=ts)
    # Added by the database, then read back under the row lock: a parallel reward must not overwrite this one.
    where = (int(player_id), int(season["id"]))
    conn.execute("UPDATE player_battle_pass SET xp = xp + ? WHERE player_id = ? AND season_id = ?;", (amt, *where))
    new_xp = int(conn.execute("SELECT xp FROM player_battle_pass WHERE player_id = ? AND season_id = ?;", where).fetchone()["xp"])
    new_level = _level_from_xp(new_xp, int(season["xp_per_level"]), int(season["max_level"]))
    conn.execute(
        """
        UPDATE player_battle_pass
        SET level = ?, updated_at = ?
        WHERE player_id = ? AND season_id = ?;
        """,
        (new_level, ts, *where),
    )
    return {
        "granted": True,
        "amount": amt,
        "xp": new_xp,
        "level": new_level,
        "season_id": int(season["id"]),
    }


def unlock_premium(
    player_id: int,
    *,
    conn,
    season_id: Optional[int] = None,
    source: str = "admin",
    now: Optional[float] = None,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    if not schema_ready(conn):
        return False, "battle_pass_unavailable", None
    ts = float(now if now is not None else time.time())
    season = get_active_season(conn, now=ts) if season_id is None else None
    sid = int(season_id) if season_id is not None else (int(season["id"]) if season else 0)
    if sid <= 0:
        return False, "no_season", None

    ok, reason, ent = grant_entitlement(
        int(player_id),
        KIND_BATTLE_PASS_PREMIUM,
        conn=conn,
        season_id=sid,
        source=source,
        now=ts,
    )
    if not ok:
        return False, reason, None

    progress = _ensure_player_row(int(player_id), sid, conn=conn, now=ts)
    conn.execute(
        """
        UPDATE player_battle_pass
        SET premium_unlocked = 1, premium_unlocked_at = ?, updated_at = ?
        WHERE player_id = ? AND season_id = ?;
        """,
        (ts, ts, int(player_id), sid),
    )
    return True, "ok", {
        "player_id": int(player_id),
        "season_id": sid,
        "premium_unlocked": True,
        "entitlement": ent,
        "level": int(progress["level"]),
    }


def _load_level_reward(season_id: int, level: int, track: str, *, conn) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        """
        SELECT free_reward_json, premium_reward_json
        FROM battle_pass_levels
        WHERE season_id = ? AND level = ?
        LIMIT 1;
        """,
        (int(season_id), int(level)),
    ).fetchone()
    if not row:
        return None
    raw = row["premium_reward_json"] if track == TRACK_PREMIUM else row["free_reward_json"]
    return _json_loads(raw)


def _reward_preview(payload: Mapping[str, Any]) -> Dict[str, Any]:
    items_out: List[Dict[str, Any]] = []
    for raw in payload.get("items") or []:
        if not isinstance(raw, dict):
            continue
        key = str(raw.get("item_key") or "").strip()
        amount = max(0, int(raw.get("amount") or 0))
        if not key or amount <= 0:
            continue
        spec = item_catalog_entry(key) or {}
        items_out.append(
            {
                "item_key": key,
                "amount": amount,
                "name_key": spec.get("name_key") or key,
                "icon": spec.get("icon") or "",
                "rarity": spec.get("rarity") or "common",
                "image": spec.get("image") or "",
            }
        )
    return {
        "items": items_out,
        "timekeeper_sec": max(0, int(payload.get("timekeeper_sec") or 0)),
        "themes": [
            str(t).strip().lower()
            for t in (payload.get("themes") or [])
            if str(t).strip()
        ],
        "badges": [
            str(b).strip().lower()
            for b in (payload.get("badges") or [])
            if str(b).strip()
        ],
        "auras": [
            str(a).strip().lower()
            for a in (payload.get("auras") or [])
            if str(a).strip()
        ],
        "title_flairs": [
            str(f).strip().lower()
            for f in (payload.get("title_flairs") or [])
            if str(f).strip()
        ],
    }


def _grant_bundle(
    player_id: int,
    reward: Mapping[str, Any],
    *,
    conn,
    source: str,
) -> Tuple[bool, List[str]]:
    if not inventory_schema_ready(conn):
        return False, []
    granted: List[str] = []
    for raw in reward.get("items") or []:
        if not isinstance(raw, dict):
            continue
        key = str(raw.get("item_key") or "").strip()
        amount = max(0, int(raw.get("amount") or 0))
        if not key or amount <= 0:
            continue
        if not is_known_item_key(key):
            return False, granted
        ok = grant_inventory_item(
            int(player_id),
            key,
            amount,
            conn=conn,
            metadata={"source": source, "kind": "battle_pass"},
        )
        if not ok:
            return False, granted
        granted.append(key)
    tk_sec = max(0, int(reward.get("timekeeper_sec") or 0))
    if tk_sec > 0:
        from .timekeeper import credit, schema_ready as tk_ready

        if tk_ready(conn):
            credit(int(player_id), tk_sec, source, conn=conn)
            granted.append(f"timekeeper:{tk_sec}")

    from .playercard import unlock_aura, unlock_badge, unlock_theme, unlock_title_flair

    for theme_key in reward.get("themes") or []:
        tok, _treason = unlock_theme(
            int(player_id), str(theme_key), conn=conn, source=source
        )
        if not tok:
            return False, granted
        granted.append(f"theme:{theme_key}")
    for badge_key in reward.get("badges") or []:
        bok, _breason = unlock_badge(int(player_id), str(badge_key), conn=conn)
        if not bok:
            return False, granted
        granted.append(f"badge:{badge_key}")
    for aura_key in reward.get("auras") or []:
        aok, _areason = unlock_aura(
            int(player_id), str(aura_key), conn=conn, source=source
        )
        if not aok:
            return False, granted
        granted.append(f"aura:{aura_key}")
    for flair_key in reward.get("title_flairs") or []:
        fok, _freason = unlock_title_flair(
            int(player_id), str(flair_key), conn=conn, source=source
        )
        if not fok:
            return False, granted
        granted.append(f"title_flair:{flair_key}")
    return True, granted


def _already_claimed(player_id: int, season_id: int, level: int, track: str, *, conn) -> bool:
    row = conn.execute(
        """
        SELECT 1 FROM battle_pass_claims
        WHERE player_id = ? AND season_id = ? AND level = ? AND track = ?
        LIMIT 1;
        """,
        (int(player_id), int(season_id), int(level), str(track)),
    ).fetchone()
    return bool(row)


def claim_battle_pass_reward(
    player_id: int,
    level: int,
    track: str,
    *,
    conn,
    now: Optional[float] = None,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    if not schema_ready(conn):
        return False, "battle_pass_unavailable", None
    pid = int(player_id)
    lv = int(level)
    tr = str(track or "").strip().lower()
    if pid <= 0 or lv <= 0 or tr not in (TRACK_FREE, TRACK_PREMIUM):
        return False, "invalid_claim", None

    ts = float(now if now is not None else time.time())
    season = get_active_season(conn, now=ts)
    if not season:
        return False, "no_season", None
    sid = int(season["id"])
    if lv > int(season["max_level"]):
        return False, "invalid_level", None

    progress = _ensure_player_row(pid, sid, conn=conn, now=ts)
    if lv > int(progress["level"]):
        return False, "level_not_reached", None
    if tr == TRACK_PREMIUM and not progress["premium_unlocked"]:
        return False, "premium_required", None
    if _already_claimed(pid, sid, lv, tr, conn=conn):
        return False, "already_claimed", None

    reward = _load_level_reward(sid, lv, tr, conn=conn)
    if not reward:
        return False, "reward_missing", None

    source = f"battle_pass:{sid}:L{lv}:{tr}"
    ok, granted = _grant_bundle(pid, reward, conn=conn, source=source)
    if not ok:
        return False, "grant_failed", None

    conn.execute(
        """
        INSERT INTO battle_pass_claims (
            player_id, season_id, level, track, reward_json, claimed_at
        ) VALUES (?, ?, ?, ?, ?, ?);
        """,
        (pid, sid, lv, tr, _json_dumps({**reward, "granted": granted}), ts),
    )
    state = serialize_for_client(pid, conn=conn, now=ts, include_tracks=True)
    return True, "ok", {
        "level": lv,
        "track": tr,
        "reward": _reward_preview(reward),
        "granted": granted,
        "battle_pass": state,
    }


def serialize_for_client(
    player_id: int,
    *,
    conn,
    now: Optional[float] = None,
    include_tracks: bool = False,
) -> Dict[str, Any]:
    if not schema_ready(conn):
        return {"ready": False}

    ts = float(now if now is not None else time.time())
    season = get_active_season(conn, now=ts)
    if not season:
        return {"ready": False, "reason": "no_season"}

    progress = _ensure_player_row(int(player_id), int(season["id"]), conn=conn, now=ts)
    xp_per = int(season["xp_per_level"])
    xp_into = int(progress["xp"]) % xp_per if xp_per > 0 else 0
    if int(progress["level"]) >= int(season["max_level"]):
        xp_into = xp_per

    claimed = {
        (int(r["level"]), str(r["track"]))
        for r in conn.execute(
            """
            SELECT level, track FROM battle_pass_claims
            WHERE player_id = ? AND season_id = ?;
            """,
            (int(player_id), int(season["id"])),
        ).fetchall()
    }

    claimable = 0
    for level in range(1, int(progress["level"]) + 1):
        if (level, TRACK_FREE) not in claimed:
            claimable += 1
        if progress["premium_unlocked"] and (level, TRACK_PREMIUM) not in claimed:
            claimable += 1

    ops = serialize_ops(int(player_id), int(season["id"]), conn=conn, now=ts, ended=season["ended"])
    ops_claimable = 0
    for op in list(ops.get("daily") or []) + list(ops.get("weekly") or []):
        if op.get("claimable"):
            ops_claimable += 1
            claimable += 1

    out: Dict[str, Any] = {
        "ready": True,
        "season": season,
        "xp": int(progress["xp"]),
        "level": int(progress["level"]),
        "xp_into_level": xp_into,
        "xp_per_level": xp_per,
        "premium_unlocked": bool(progress["premium_unlocked"]),
        "claimable_count": claimable,
        "ops_claimable_count": ops_claimable,
        "ops": ops,
    }

    if include_tracks:
        levels_out: List[Dict[str, Any]] = []
        rows = conn.execute(
            """
            SELECT level, free_reward_json, premium_reward_json
            FROM battle_pass_levels
            WHERE season_id = ?
            ORDER BY level ASC;
            """,
            (int(season["id"]),),
        ).fetchall()
        for row in rows:
            lv = int(row["level"])
            free_r = _json_loads(row["free_reward_json"])
            prem_r = _json_loads(row["premium_reward_json"])
            reached = lv <= int(progress["level"])
            free_claimed = (lv, TRACK_FREE) in claimed
            prem_claimed = (lv, TRACK_PREMIUM) in claimed
            levels_out.append(
                {
                    "level": lv,
                    "reached": reached,
                    "free": {
                        **_reward_preview(free_r),
                        "claimed": free_claimed,
                        "claimable": reached and not free_claimed,
                    },
                    "premium": {
                        **_reward_preview(prem_r),
                        "claimed": prem_claimed,
                        "claimable": bool(
                            progress["premium_unlocked"] and reached and not prem_claimed
                        ),
                        "locked": not progress["premium_unlocked"],
                    },
                }
            )
        out["levels"] = levels_out
        previous, rest = _leftovers(int(player_id), conn=conn)
        out["previous"] = {"number": previous["number"], "count": len(rest)} if previous and rest else None
    return out
