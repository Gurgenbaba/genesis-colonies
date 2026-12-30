"""
Alliance Hub — identity, members, donations, projects, diplomacy (EPIC-09).

Owner module for all alliance gameplay state. Chat integration uses get_player_alliance().
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Tuple

from . import image_assets

from .alliance_catalog import (
    ALLIANCE_BUILDINGS,
    ALLIANCE_TECHNOLOGIES,
    BASE_MEMBER_LIMIT,
    DIPLOMACY_RELATIONS,
    DIPLOMACY_REQUEST_TYPES,
    DONATION_XP_DAILY_CAP,
    DONATION_XP_DIVISOR,
    DONATION_XP_MAX_PER_DONATION,
    OFFICER_ROLES,
    PROJECT_XP_DIVISOR,
    alliance_level_from_xp,
    alliance_xp_for_level,
    available_projects,
    building_level,
    compute_bonus_chips,
    enrich_available_projects,
    locked_next_projects,
    member_limit_from_buildings,
    pool_cap_from_projects,
    project_cost_and_duration,
    tech_level,
    trade_coord_bonus_pct,
)
from .db import (
    begin_write_transaction,
    column_exists,
    commit,
    db,
    lock_planet_for_update,
    rollback,
    table_exists,
    tables_exist,
)
from .planet_evolution.repository import get_context_planet

VALID_DONATION_RESOURCES = frozenset({"metal", "crystal", "fuel_cells"})
RECRUITMENT_MODES = frozenset({"open", "application_only", "closed"})
DEFAULT_RECRUITMENT_MODE = "open"
_LOGO_API_RE = re.compile(r"^/api/alliance-logo/(\d+)$")
_LOGO_UPLOAD_COOLDOWN_SEC = 2
_LAST_LOGO_UPLOAD_TS: Dict[int, int] = {}


def _now() -> int:
    return int(time.time())


def _day_start(ts: Optional[int] = None) -> int:
    t = int(ts or _now())
    return t - (t % 86400)


def alliance_hub_schema_ready(conn) -> bool:
    """Core hub tables from 088 — required for economy, projects, and guest browse."""
    required = (
        "alliances",
        "alliance_members",
        "alliance_donations",
        "alliance_buildings",
        "alliance_technologies",
        "alliance_projects",
        "alliance_applications",
        "alliance_diplomacy",
        "alliance_diplomacy_requests",
    )
    return tables_exist(conn, required)


def _normalize_role(role: str) -> str:
    r = str(role or "member").strip().lower()
    if r == "owner":
        return "leader"
    return r if r in ("leader", "officer", "member") else "member"


def is_officer_role(role: str) -> bool:
    return _normalize_role(role) in OFFICER_ROLES


def can_manage_applications(role: str) -> bool:
    """Officer roles may review applications (GC-AL-009 adds recruiter)."""
    return is_officer_role(role)


def count_alliance_nav_attention(player_id: int, *, conn=None) -> int:
    """Return the minimal Alliance attention count used by the nav badge."""
    own = conn is None
    if own:
        conn = db()
    try:
        if not alliance_hub_schema_ready(conn):
            return 0

        pid = int(player_id)
        cur = conn.cursor()
        cur.execute(
            """
            SELECT alliance_id, role
            FROM alliance_members
            WHERE player_id = ?
            LIMIT 1;
            """,
            (pid,),
        )
        membership = cur.fetchone()

        if membership is None:
            cur.execute(
                """
                SELECT 1 AS pending
                FROM alliance_applications
                WHERE player_id = ? AND status = 'pending'
                LIMIT 1;
                """,
                (pid,),
            )
            return 1 if cur.fetchone() is not None else 0

        if not can_manage_applications(membership["role"]):
            return 0

        cur.execute(
            """
            SELECT COUNT(*) AS c
            FROM alliance_applications
            WHERE alliance_id = ? AND status = 'pending';
            """,
            (int(membership["alliance_id"]),),
        )
        row = cur.fetchone()
        return int(row["c"] or 0) if row is not None else 0
    finally:
        if own:
            conn.close()


def is_leader_role(role: str) -> bool:
    return _normalize_role(role) == "leader"


def can_kick_member(actor_role: str, target_role: str) -> bool:
    actor = _normalize_role(actor_role)
    target = _normalize_role(target_role)
    if target == "leader":
        return False
    if actor == "leader":
        return True
    if actor == "officer":
        return target == "member"
    return False


def _normalize_recruitment_mode(mode: Optional[str]) -> str:
    m = str(mode or DEFAULT_RECRUITMENT_MODE).strip().lower()
    return m if m in RECRUITMENT_MODES else DEFAULT_RECRUITMENT_MODE


def allows_direct_join(mode: Optional[str]) -> bool:
    return _normalize_recruitment_mode(mode) == "open"


def allows_applications(mode: Optional[str]) -> bool:
    return _normalize_recruitment_mode(mode) in ("open", "application_only")


def _recruitment_mode_column_ready(conn) -> bool:
    return column_exists(conn, "alliances", "recruitment_mode")


def _logo_url_column_ready(conn) -> bool:
    return column_exists(conn, "alliances", "logo_url")


def _alliance_recruitment_mode(row: Mapping[str, Any]) -> str:
    if row is None:
        return DEFAULT_RECRUITMENT_MODE
    return _normalize_recruitment_mode(row.get("recruitment_mode"))


def alliance_logo_schema_ready(conn) -> bool:
    return table_exists(conn, "alliance_logos")


def alliance_logo_api_path(alliance_id: int) -> str:
    return f"/api/alliance-logo/{int(alliance_id)}"


def alliance_logo_url_for_client(url: str, version: Any = None) -> str:
    base = str(url or "").strip()
    if not base:
        return ""
    if version is None or int(version or 0) <= 0:
        return base
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}v={int(version)}"


def get_alliance_logo_row(alliance_id: int, conn) -> Optional[Dict[str, Any]]:
    if not alliance_logo_schema_ready(conn):
        return None
    cur = conn.cursor()
    cur.execute(
        """
        SELECT alliance_id, image_blob, mime_type, updated_at
        FROM alliance_logos
        WHERE alliance_id = ?
        LIMIT 1;
        """,
        (int(alliance_id),),
    )
    row = cur.fetchone()
    return dict(row) if row else None


def alliance_logo_exists(alliance_id: int, conn) -> bool:
    return get_alliance_logo_row(alliance_id, conn=conn) is not None


def save_alliance_logo_blob(
    alliance_id: int,
    blob: bytes,
    mime_type: str,
    *,
    conn,
    updated_at: Optional[int] = None,
) -> None:
    now = int(updated_at or _now())
    conn.execute(
        """
        INSERT INTO alliance_logos (alliance_id, image_blob, mime_type, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(alliance_id) DO UPDATE SET
            image_blob = excluded.image_blob,
            mime_type = excluded.mime_type,
            updated_at = excluded.updated_at;
        """,
        (int(alliance_id), blob, str(mime_type or image_assets.BLOB_MIME), now),
    )


def can_serve_alliance_logo(alliance_id: int, *, conn=None) -> bool:
    own = conn is None
    if own:
        conn = db()
    try:
        if int(alliance_id) <= 0:
            return False
        return alliance_logo_exists(int(alliance_id), conn)
    finally:
        if own:
            conn.close()


def resolve_alliance_logo_display(
    url: Any,
    *,
    alliance_id: Optional[int] = None,
    version: Any = None,
    conn=None,
) -> Tuple[str, bool]:
    s = str(url or "").strip()
    if not s:
        return "", False
    m = _LOGO_API_RE.match(s)
    if not m:
        return "", False
    aid = int(alliance_id or int(m.group(1)))
    if aid != int(m.group(1)):
        return "", False
    own = conn is None
    if own:
        conn = db()
    try:
        if not alliance_logo_exists(aid, conn):
            return "", False
        row = get_alliance_logo_row(aid, conn=conn)
        ver = int(version or (row.get("updated_at") if row else 0) or 0)
        return alliance_logo_url_for_client(s, ver), True
    finally:
        if own:
            conn.close()


def _alliance_logo_payload(alliance_id: int, logo_url: Any, conn) -> Dict[str, Any]:
    aid = int(alliance_id)
    raw_url = str(logo_url or "").strip()
    client_url, show = resolve_alliance_logo_display(raw_url, alliance_id=aid, conn=conn)
    version = 0
    if show:
        row = get_alliance_logo_row(aid, conn=conn)
        version = int(row.get("updated_at") or 0) if row else 0
    return {
        "logo_url": raw_url,
        "logo_url_client": client_url,
        "show_logo": show,
        "logo_version": version,
    }


def upload_alliance_logo(officer_id: int, file_storage: Any, conn=None) -> Dict[str, Any]:
    own = conn is None
    if own:
        conn = db()
    membership = get_player_alliance(officer_id, conn=conn)
    if not membership or not is_officer_role(membership.get("role")):
        raise ValueError("forbidden")
    aid = int(membership["alliance_id"])
    now = _now()
    last = int(_LAST_LOGO_UPLOAD_TS.get(aid, 0) or 0)
    if last and (now - last) < _LOGO_UPLOAD_COOLDOWN_SEC:
        raise ValueError("alliance_logo_rate_limited")

    blob, err = image_assets.blob_from_upload(file_storage)
    if blob is None:
        reason = {
            "image_upload_missing": "alliance_logo_missing",
            "image_upload_too_large": "alliance_logo_too_large",
            "image_upload_invalid_type": "alliance_logo_invalid_type",
        }.get(err, "alliance_logo_invalid_type")
        raise ValueError(reason)

    public_path = alliance_logo_api_path(aid)
    try:
        begin_write_transaction(conn)
        save_alliance_logo_blob(aid, blob, image_assets.BLOB_MIME, conn=conn, updated_at=now)
        conn.execute(
            "UPDATE alliances SET logo_url = ?, updated_at = ? WHERE id = ?;",
            (public_path, now, aid),
        )
        commit(conn)
        _LAST_LOGO_UPLOAD_TS[aid] = now
        return _alliance_logo_payload(aid, public_path, conn)
    except Exception:
        rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def get_player_alliance(player_id: int, conn=None) -> Optional[Dict[str, Any]]:
    """Return alliance row + member role for player, or None."""
    own = conn is None
    if own:
        conn = db()
    try:
        if not table_exists(conn, "alliance_members"):
            return None
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                a.id AS alliance_id,
                a.tag,
                a.name,
                a.description,
                a.alliance_level,
                a.alliance_xp,
                a.pool_metal,
                a.pool_crystal,
                a.pool_fuel_cells,
                a.member_limit,
                am.role,
                am.joined_at
            FROM alliance_members am
            JOIN alliances a ON a.id = am.alliance_id
            WHERE am.player_id = ?
            LIMIT 1;
            """,
            (int(player_id),),
        )
        row = cur.fetchone()
        if not row:
            return None
        d = dict(row)
        d["role"] = _normalize_role(d.get("role"))
        return d
    finally:
        if own:
            conn.close()


def _unix_date_label(ts: int) -> str:
    value = int(ts or 0)
    if value <= 0:
        return ""
    return datetime.fromtimestamp(value, tz=timezone.utc).strftime("%Y-%m-%d")


def _member_homeworld_payload(row: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """Build homeworld coord payload from joined planet columns (GC-880)."""
    galaxy = row.get("homeworld_galaxy")
    system = row.get("homeworld_system")
    position = row.get("homeworld_position")
    if galaxy is None or system is None or position is None:
        return None
    try:
        from .galaxy import format_coordinates

        g, s, p = int(galaxy), int(system), int(position)
        coords = format_coordinates(g, s, p)
    except Exception:
        return None
    return {
        "id": int(row["homeworld_id"]) if row.get("homeworld_id") is not None else None,
        "name": str(row.get("homeworld_name") or ""),
        "galaxy": g,
        "system": s,
        "position": p,
        "coords": coords,
    }


def get_alliance_members(alliance_id: int, conn=None) -> List[Dict[str, Any]]:
    own = conn is None
    if own:
        conn = db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT am.player_id, am.role, am.joined_at, p.name AS player_name,
                   COALESCE(SUM(d.amount), 0) AS donation_points,
                   COALESCE(SUM(d.xp_granted), 0) AS xp_contribution,
                   COALESCE(ps.score_total, '0') AS total_score,
                   hw.id AS homeworld_id,
                   hw.name AS homeworld_name,
                   hw.galaxy AS homeworld_galaxy,
                   hw.system AS homeworld_system,
                   hw.position AS homeworld_position
            FROM alliance_members am
            JOIN players p ON p.id = am.player_id
            LEFT JOIN alliance_donations d
              ON d.alliance_id = am.alliance_id AND d.player_id = am.player_id
            LEFT JOIN player_scores ps ON ps.player_id = am.player_id
            LEFT JOIN planets hw
              ON hw.player_id = am.player_id AND COALESCE(hw.is_homeworld, 0) = 1
            WHERE am.alliance_id = ?
            GROUP BY am.player_id, am.role, am.joined_at, p.name, ps.score_total,
                     hw.id, hw.name, hw.galaxy, hw.system, hw.position
            ORDER BY
                CASE am.role
                    WHEN 'leader' THEN 0
                    WHEN 'owner' THEN 0
                    WHEN 'officer' THEN 1
                    ELSE 2
                END,
                am.joined_at ASC;
            """,
            (int(alliance_id),),
        )
        raw_rows = [dict(r) for r in cur.fetchall()]
        from .presence_store import get_effective_last_seen_by_ids

        effective_seen = get_effective_last_seen_by_ids(
            conn, [int(r.get("player_id") or 0) for r in raw_rows]
        )
        rows = []
        for d in raw_rows:
            d["last_seen"] = effective_seen.get(int(d.get("player_id") or 0), 0)
            d["role"] = _normalize_role(d.get("role"))
            d["donation_points"] = int(d.get("donation_points") or 0)
            d["xp_contribution"] = int(d.get("xp_contribution") or 0)
            d["total_score"] = int(d.get("total_score") or 0)
            d["joined_label"] = _unix_date_label(int(d.get("joined_at") or 0))
            d["last_seen_label"] = _unix_date_label(int(d.get("last_seen") or 0))
            homeworld = _member_homeworld_payload(d)
            d["homeworld"] = homeworld
            d["homeworld_coords"] = str(homeworld["coords"]) if homeworld else ""
            for key in (
                "homeworld_id",
                "homeworld_name",
                "homeworld_galaxy",
                "homeworld_system",
                "homeworld_position",
            ):
                d.pop(key, None)
            rows.append(d)
        return rows
    finally:
        if own:
            conn.close()


def get_alliance_members_public(alliance_id: int, conn) -> List[Dict[str, Any]]:
    """Public member roster with donation contribution totals for guest profile."""
    members = get_alliance_members(alliance_id, conn=conn)
    role_rank = {"leader": 0, "officer": 1, "member": 2}
    members.sort(
        key=lambda m: (
            -int(m.get("donation_points") or 0),
            role_rank.get(str(m.get("role") or "member"), 2),
            int(m.get("joined_at") or 0),
        )
    )
    return members


def get_alliance_public_profile(alliance_id: int, conn=None) -> Dict[str, Any]:
    """Public alliance card for guest browse / detail (no officer-only data)."""
    own = conn is None
    if own:
        conn = db()
    try:
        if not alliance_hub_schema_ready(conn):
            raise ValueError("alliance_unavailable")
        row = _load_alliance_row(int(alliance_id), conn)
        if not row:
            raise ValueError("alliance_not_found")
        aid = int(row["id"])
        xp = int(row.get("alliance_xp") or 0)
        level = alliance_level_from_xp(xp)
        next_xp = alliance_xp_for_level(level + 1)
        mode = _alliance_recruitment_mode(row)
        techs = _load_techs(aid, conn)
        members = get_alliance_members_public(aid, conn)
        logo_fields = _alliance_logo_payload(aid, row.get("logo_url"), conn)
        return {
            "id": aid,
            "tag": str(row.get("tag") or ""),
            "name": str(row.get("name") or ""),
            "description": str(row.get("description") or ""),
            "alliance_level": level,
            "alliance_xp": xp,
            "alliance_xp_next": next_xp,
            "member_count": len(members),
            "member_limit": int(row.get("member_limit") or BASE_MEMBER_LIMIT),
            "recruitment_mode": mode,
            "allows_direct_join": allows_direct_join(mode),
            "allows_applications": allows_applications(mode),
            "members": members,
            "bonus_chips": compute_bonus_chips(techs),
            **logo_fields,
        }
    finally:
        if own:
            conn.close()


def _load_alliance_row(alliance_id: int, conn) -> Optional[Dict[str, Any]]:
    cur = conn.cursor()
    cur.execute("SELECT * FROM alliances WHERE id = ? LIMIT 1;", (int(alliance_id),))
    row = cur.fetchone()
    return dict(row) if row else None


def _load_buildings(alliance_id: int, conn) -> Dict[str, int]:
    cur = conn.cursor()
    cur.execute(
        "SELECT building_key, level FROM alliance_buildings WHERE alliance_id = ?;",
        (int(alliance_id),),
    )
    return {str(r["building_key"]): int(r["level"]) for r in cur.fetchall()}


def _load_techs(alliance_id: int, conn) -> Dict[str, int]:
    cur = conn.cursor()
    cur.execute(
        "SELECT tech_key, level FROM alliance_technologies WHERE alliance_id = ?;",
        (int(alliance_id),),
    )
    return {str(r["tech_key"]): int(r["level"]) for r in cur.fetchall()}


def _sync_member_limit(conn, alliance_id: int, buildings: Mapping[str, int]) -> int:
    limit = member_limit_from_buildings(buildings)
    conn.execute(
        "UPDATE alliances SET member_limit = ?, updated_at = ? WHERE id = ?;",
        (int(limit), _now(), int(alliance_id)),
    )
    return limit


def _effective_member_limit(alliance_id: int, conn) -> int:
    """Canonical member limit is derived from HQ level; persisted value is a cache."""
    buildings = _load_buildings(int(alliance_id), conn)
    return member_limit_from_buildings(buildings)


def _pool_cap_bonus_pct(techs: Mapping[str, int], buildings: Mapping[str, int]) -> float:
    tc_pct = trade_coord_bonus_pct(tech_level(techs, "trade_coordination"))
    depot_cfg = ALLIANCE_BUILDINGS.get("logistics_depot") or {}
    depot_pct = int(depot_cfg.get("pool_cap_bonus_pct_per_level") or 0) * building_level(
        buildings, "logistics_depot"
    )
    return tc_pct + float(depot_pct)


def _pool_snapshot(alliance_row: Mapping[str, Any], conn) -> Dict[str, Any]:
    aid = int(alliance_row["id"])
    buildings = _load_buildings(aid, conn)
    techs = _load_techs(aid, conn)
    level = alliance_level_from_xp(int(alliance_row.get("alliance_xp") or 0))
    avail = available_projects(
        alliance_level=level,
        buildings=buildings,
        techs=techs,
        trade_coord_level=tech_level(techs, "trade_coordination"),
    )
    cap_bonus = _pool_cap_bonus_pct(techs, buildings)
    cap = pool_cap_from_projects(avail, cap_bonus_pct=cap_bonus)
    pool = {
        "metal": int(alliance_row.get("pool_metal") or 0),
        "crystal": int(alliance_row.get("pool_crystal") or 0),
        "fuel_cells": int(alliance_row.get("pool_fuel_cells") or 0),
    }
    return {
        "pool": pool,
        "cap": cap,
        "cap_bonus_pct": round(cap_bonus, 1),
    }


def donation_limits_for_pool(
    pool: Mapping[str, int],
    cap: Mapping[str, int],
    available_projects: Optional[List[Dict[str, Any]]] = None,
    *,
    active_project: Optional[Mapping[str, Any]] = None,
) -> Dict[str, int]:
    """Max donate per resource: pool headroom only (project need is UI hint, not a hard cap)."""
    _ = (available_projects, active_project)
    limits: Dict[str, int] = {}
    for res in VALID_DONATION_RESOURCES:
        pool_val = int(pool.get(res) or 0)
        cap_val = int(cap.get(res) or 0)
        limits[res] = max(0, cap_val - pool_val)
    return limits


def project_need_remaining(
    pool: Mapping[str, int],
    available_projects: List[Dict[str, Any]],
    *,
    active_project: Optional[Mapping[str, Any]] = None,
) -> Dict[str, int]:
    """Resources still needed for the next available project (0 while a project is active)."""
    remaining: Dict[str, int] = {res: 0 for res in VALID_DONATION_RESOURCES}
    if active_project or not available_projects:
        return remaining
    target = available_projects[0]
    cost = target.get("cost") or {}
    for res in VALID_DONATION_RESOURCES:
        need = int(cost.get(res) or 0)
        pool_val = int(pool.get(res) or 0)
        remaining[res] = max(0, need - pool_val)
    return remaining


def _list_alliance_browse(conn, *, limit: int = 50) -> List[Dict[str, Any]]:
    """Top alliances by XP for directory / discover tab."""
    has_recruitment_col = _recruitment_mode_column_ready(conn)
    recruit_sel = (
        "recruitment_mode" if has_recruitment_col else f"'{DEFAULT_RECRUITMENT_MODE}' AS recruitment_mode"
    )
    logo_sel = "logo_url" if _logo_url_column_ready(conn) else "'' AS logo_url"
    cur = conn.cursor()
    cur.execute(
        f"""
        SELECT id, tag, name, description, member_limit, alliance_level, alliance_xp,
               {recruit_sel}, {logo_sel},
               (SELECT COUNT(*) FROM alliance_members am WHERE am.alliance_id = alliances.id) AS member_count
        FROM alliances
        ORDER BY alliance_xp DESC, name ASC
        LIMIT ?;
        """,
        (max(1, int(limit)),),
    )
    browse: List[Dict[str, Any]] = []
    for row in cur.fetchall():
        d = dict(row)
        mode = _alliance_recruitment_mode(d)
        d["recruitment_mode"] = mode
        d["allows_direct_join"] = allows_direct_join(mode)
        d["allows_applications"] = allows_applications(mode)
        d["alliance_level"] = alliance_level_from_xp(int(d.get("alliance_xp") or 0))
        d.update(_alliance_logo_payload(int(d["id"]), d.get("logo_url"), conn))
        browse.append(d)
    return browse


def get_alliance_visitor_page(player_id: int, alliance_id: int, conn=None) -> Dict[str, Any]:
    """Public visitor payload for GET /alliance/<id> (no officer-only data)."""
    own = conn is None
    if own:
        conn = db()
    try:
        if not alliance_hub_schema_ready(conn):
            raise ValueError("alliance_unavailable")
        profile = get_alliance_public_profile(int(alliance_id), conn=conn)
        membership = get_player_alliance(int(player_id), conn=conn)
        pending = _player_pending_application(int(player_id), conn)
        viewer_aid = int(membership["alliance_id"]) if membership else None
        is_member = viewer_aid is not None and viewer_aid == int(profile["id"])
        in_any = membership is not None
        mode = str(profile.get("recruitment_mode") or DEFAULT_RECRUITMENT_MODE)
        pending_for_this = bool(
            pending and int(pending.get("alliance_id") or 0) == int(profile["id"])
        )
        can_join = (
            not in_any
            and not pending
            and bool(profile.get("allows_direct_join"))
        )
        can_apply = (
            not in_any
            and not pending
            and bool(profile.get("allows_applications"))
        )
        return {
            "ready": True,
            "mode": "visitor",
            "profile": profile,
            "is_member": is_member,
            "in_alliance": in_any,
            "viewer_alliance_id": viewer_aid,
            "can_join": can_join,
            "can_apply": can_apply,
            "has_pending_application": pending is not None,
            "pending_application": pending,
            "pending_for_this": pending_for_this,
        }
    finally:
        if own:
            conn.close()


def _active_project(alliance_id: int, conn) -> Optional[Dict[str, Any]]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT * FROM alliance_projects
        WHERE alliance_id = ? AND status = 'active'
        ORDER BY id ASC LIMIT 1;
        """,
        (int(alliance_id),),
    )
    row = cur.fetchone()
    return dict(row) if row else None


def _project_progress_pct(proj: Mapping[str, Any], now: Optional[int] = None) -> float:
    started = int(proj.get("started_at") or 0)
    finish = int(proj.get("finish_at") or 0)
    ts = int(now or _now())
    if finish <= started:
        return 100.0 if finish <= ts else 0.0
    if ts >= finish:
        return 100.0
    if ts <= started:
        return 0.0
    return round(min(100.0, max(0.0, ((ts - started) / (finish - started)) * 100.0)), 1)


def _serialize_active_project(proj: Optional[Mapping[str, Any]], *, now: Optional[int] = None) -> Optional[Dict[str, Any]]:
    if not proj:
        return None
    ts = int(now or _now())
    started = int(proj.get("started_at") or 0)
    finish = int(proj.get("finish_at") or 0)
    duration = max(0, finish - started)
    out = dict(proj)
    out["duration_seconds"] = duration
    out["progress_pct"] = _project_progress_pct(out, ts)
    return out


def _notify_alliance_members(
    alliance_id: int,
    subject_key: str,
    subject_default: str,
    body_key: str,
    body_default: str,
    *,
    conn,
    metadata: Optional[Mapping[str, Any]] = None,
    **fmt: object,
) -> None:
    try:
        from .i18n import get_player_locale, tr
        from .messages import create_message

        for member in get_alliance_members(int(alliance_id), conn=conn):
            pid = int(member["player_id"])
            loc = get_player_locale(pid, conn=conn)
            subject = tr(subject_key, subject_default, locale=loc, **fmt)
            body = tr(body_key, body_default, locale=loc, **fmt)
            create_message(
                pid,
                subject,
                body,
                category="system",
                metadata={"alliance_id": int(alliance_id), **dict(metadata or {})},
                conn=conn,
            )
    except Exception:
        pass


def _notify_officers_donation(
    alliance_id: int,
    donor_id: int,
    donor_name: str,
    resource: str,
    amount: int,
    *,
    conn,
) -> None:
    try:
        from .i18n import get_player_locale, tr
        from .messages import create_message

        tag_row = conn.execute(
            "SELECT tag FROM alliances WHERE id = ? LIMIT 1;",
            (int(alliance_id),),
        ).fetchone()
        tag = str(tag_row["tag"] if tag_row else "")
        for member in get_alliance_members(int(alliance_id), conn=conn):
            if not is_officer_role(member.get("role")):
                continue
            officer_id = int(member["player_id"])
            loc = get_player_locale(officer_id, conn=conn)
            subject = tr(
                "alliance_msg_donation_subject",
                "[%(tag)s] Alliance donation",
                locale=loc,
                tag=tag,
            )
            res_key = str(resource or "").strip().lower()
            resource_label = tr(
                f"resource_{res_key}",
                res_key.replace("_", " ").title(),
                locale=loc,
            )
            body = tr(
                "alliance_msg_donation_body",
                "%(name)s donated %(amount)s %(resource)s.",
                locale=loc,
                name=str(donor_name or ""),
                amount=int(amount),
                resource=resource_label,
            )
            create_message(
                officer_id,
                subject,
                body,
                category="system",
                sender_player_id=int(donor_id),
                sender_name=str(donor_name or ""),
                metadata={
                    "alliance_id": int(alliance_id),
                    "kind": "alliance_donation",
                    "resource": str(resource or ""),
                    "amount": int(amount),
                },
                conn=conn,
            )
    except Exception:
        pass


def _recent_donations(alliance_id: int, conn, *, limit: int = 8) -> List[Dict[str, Any]]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT d.id, d.player_id, d.resource, d.amount, d.xp_granted, d.created_at, p.name AS player_name
        FROM alliance_donations d
        JOIN players p ON p.id = d.player_id
        WHERE d.alliance_id = ?
        ORDER BY d.created_at DESC
        LIMIT ?;
        """,
        (int(alliance_id), int(limit)),
    )
    rows = [dict(r) for r in cur.fetchall()]
    try:
        from .playercard import map_equipped_name_styles

        styles = map_equipped_name_styles(
            [int(r["player_id"]) for r in rows if r.get("player_id")],
            conn=conn,
        )
    except Exception:
        styles = {}
    for r in rows:
        pid = int(r.get("player_id") or 0)
        r["name_style"] = styles.get(pid, "none") if pid > 0 else "none"
    return rows


def _player_donation_totals(player_id: int, alliance_id: int, conn) -> Dict[str, int]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT resource, COALESCE(SUM(amount), 0) AS total
        FROM alliance_donations
        WHERE alliance_id = ? AND player_id = ?
        GROUP BY resource;
        """,
        (int(alliance_id), int(player_id)),
    )
    out = {"metal": 0, "crystal": 0, "fuel_cells": 0}
    for r in cur.fetchall():
        key = str(r["resource"])
        if key in out:
            out[key] = int(r["total"])
    return out


def _diplomacy_rows(alliance_id: int, conn) -> List[Dict[str, Any]]:
    if not table_exists(conn, "alliance_diplomacy"):
        return []
    cur = conn.cursor()
    cur.execute(
        """
        SELECT d.relation, d.updated_at,
               CASE WHEN d.alliance_id_low = ? THEN d.alliance_id_high ELSE d.alliance_id_low END AS other_id,
               a.tag AS other_tag, a.name AS other_name
        FROM alliance_diplomacy d
        JOIN alliances a ON a.id = CASE WHEN d.alliance_id_low = ? THEN d.alliance_id_high ELSE d.alliance_id_low END
        WHERE d.alliance_id_low = ? OR d.alliance_id_high = ?;
        """,
        (int(alliance_id), int(alliance_id), int(alliance_id), int(alliance_id)),
    )
    relation_rows = [dict(r) for r in cur.fetchall()]
    pending_peace_pairs = set()
    if table_exists(conn, "alliance_diplomacy_requests"):
        cur.execute(
            """
            SELECT from_alliance_id, to_alliance_id
            FROM alliance_diplomacy_requests
            WHERE request_type = 'peace' AND status = 'pending'
              AND (from_alliance_id = ? OR to_alliance_id = ?);
            """,
            (int(alliance_id), int(alliance_id)),
        )
        pending_peace_pairs = {
            _diplomacy_pair(int(r["from_alliance_id"]), int(r["to_alliance_id"]))
            for r in cur.fetchall()
        }

    rows: List[Dict[str, Any]] = []
    for item in relation_rows:
        item["peace_request_pending"] = False
        if str(item.get("relation") or "") == "war":
            item["peace_request_pending"] = (
                _diplomacy_pair(int(alliance_id), int(item["other_id"])) in pending_peace_pairs
            )
            try:
                from .alliance_war import get_active_war_stats_for_alliance_pair

                item["war_stats"] = get_active_war_stats_for_alliance_pair(
                    int(alliance_id), int(item["other_id"]), conn=conn
                )
            except Exception:
                item["war_stats"] = None
        rows.append(item)
    return rows


def _diplomacy_requests(alliance_id: int, conn) -> Dict[str, List[Dict[str, Any]]]:
    if not table_exists(conn, "alliance_diplomacy_requests"):
        return {"incoming": [], "outgoing": []}
    cur = conn.cursor()
    cur.execute(
        """
        SELECT r.*, a.tag AS other_tag, a.name AS other_name
        FROM alliance_diplomacy_requests r
        JOIN alliances a ON a.id = r.from_alliance_id
        WHERE r.to_alliance_id = ? AND r.status = 'pending'
        ORDER BY r.created_at DESC;
        """,
        (int(alliance_id),),
    )
    incoming = [dict(r) for r in cur.fetchall()]
    cur.execute(
        """
        SELECT r.*, a.tag AS other_tag, a.name AS other_name
        FROM alliance_diplomacy_requests r
        JOIN alliances a ON a.id = r.to_alliance_id
        WHERE r.from_alliance_id = ? AND r.status = 'pending'
        ORDER BY r.created_at DESC;
        """,
        (int(alliance_id),),
    )
    outgoing = [dict(r) for r in cur.fetchall()]
    return {"incoming": incoming, "outgoing": outgoing}


def _player_pending_application(player_id: int, conn) -> Optional[Dict[str, Any]]:
    has_col = _recruitment_mode_column_ready(conn)
    mode_col = "a.recruitment_mode" if has_col else f"'{DEFAULT_RECRUITMENT_MODE}' AS recruitment_mode"
    cur = conn.cursor()
    cur.execute(
        f"""
        SELECT ap.id, ap.alliance_id, ap.message, ap.status, ap.created_at,
               a.tag, a.name, {mode_col}
        FROM alliance_applications ap
        JOIN alliances a ON a.id = ap.alliance_id
        WHERE ap.player_id = ? AND ap.status = 'pending'
        ORDER BY ap.created_at DESC
        LIMIT 1;
        """,
        (int(player_id),),
    )
    row = cur.fetchone()
    if not row:
        return None
    d = dict(row)
    d["recruitment_mode"] = _alliance_recruitment_mode(d)
    return d


def _notify_officers_new_application(
    alliance_id: int,
    applicant_id: int,
    applicant_name: str,
    message: str,
    *,
    conn,
) -> None:
    """Optional inbox ping for leaders/officers (GC-AL-008)."""
    try:
        from .i18n import get_player_locale, tr
        from .messages import create_message

        tag_row = conn.execute(
            "SELECT tag FROM alliances WHERE id = ? LIMIT 1;",
            (int(alliance_id),),
        ).fetchone()
        tag = str(tag_row["tag"] if tag_row else "")
        for member in get_alliance_members(int(alliance_id), conn=conn):
            if not can_manage_applications(member.get("role")):
                continue
            officer_id = int(member["player_id"])
            loc = get_player_locale(officer_id, conn=conn)
            subject = tr(
                "alliance_msg_application_subject",
                "[%(tag)s] Alliance application",
                locale=loc,
                tag=tag,
            )
            body = tr(
                "alliance_msg_application_body",
                "%(name)s wants to join.\n\n%(message)s",
                locale=loc,
                name=str(applicant_name or ""),
                message=str(message or ""),
            )
            create_message(
                officer_id,
                subject,
                body,
                category="system",
                sender_player_id=int(applicant_id),
                sender_name=str(applicant_name or ""),
                metadata={"alliance_id": int(alliance_id), "kind": "alliance_application"},
                conn=conn,
            )
    except Exception:
        pass


def _notify_application_response(
    applicant_id: int,
    *,
    alliance_tag: str,
    alliance_name: str,
    accepted: bool,
    conn,
) -> None:
    try:
        from .i18n import get_player_locale, tr
        from .messages import create_message

        loc = get_player_locale(int(applicant_id), conn=conn)
        tag = str(alliance_tag or "")
        name = str(alliance_name or "")
        if accepted:
            subject = tr(
                "alliance_msg_application_accepted_subject",
                "[%(tag)s] Application accepted",
                locale=loc,
                tag=tag,
            )
            body = tr(
                "alliance_msg_application_accepted_body",
                "Your application to %(name)s was accepted.",
                locale=loc,
                name=name,
            )
        else:
            subject = tr(
                "alliance_msg_application_declined_subject",
                "[%(tag)s] Application declined",
                locale=loc,
                tag=tag,
            )
            body = tr(
                "alliance_msg_application_declined_body",
                "Your application to %(name)s was declined.",
                locale=loc,
                name=name,
            )
        create_message(
            int(applicant_id),
            subject,
            body,
            category="system",
            metadata={"kind": "alliance_application_response", "accepted": bool(accepted)},
            conn=conn,
        )
    except Exception:
        pass


def _pending_applications(alliance_id: int, conn) -> List[Dict[str, Any]]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT ap.id, ap.player_id, ap.message, ap.created_at, p.name AS player_name
        FROM alliance_applications ap
        JOIN players p ON p.id = ap.player_id
        WHERE ap.alliance_id = ? AND ap.status = 'pending'
        ORDER BY ap.created_at ASC;
        """,
        (int(alliance_id),),
    )
    return [dict(r) for r in cur.fetchall()]


def get_alliance_state(player_id: int, conn=None) -> Dict[str, Any]:
    """Full alliance hub payload for UI / API."""
    own = conn is None
    if own:
        conn = db()
    try:
        ready = alliance_hub_schema_ready(conn)
        base: Dict[str, Any] = {"ready": ready, "in_alliance": False}
        if not ready:
            return base

        membership = get_player_alliance(player_id, conn=conn)
        if not membership:
            pending = _player_pending_application(player_id, conn)
            base.update(
                {
                    "browse": _list_alliance_browse(conn),
                    "pending_application": pending,
                    "has_pending_application": pending is not None,
                }
            )
            return base

        aid = int(membership["alliance_id"])
        alliance_row = _load_alliance_row(aid, conn) or {}
        buildings = _load_buildings(aid, conn)
        techs = _load_techs(aid, conn)
        xp = int(alliance_row.get("alliance_xp") or 0)
        level = alliance_level_from_xp(xp)
        next_xp = alliance_xp_for_level(level + 1)
        members = get_alliance_members(aid, conn=conn)
        pool_data = _pool_snapshot(alliance_row, conn)
        role = _normalize_role(membership.get("role"))
        trade_lvl = tech_level(techs, "trade_coordination")
        projects_avail = available_projects(
            alliance_level=level,
            buildings=buildings,
            techs=techs,
            trade_coord_level=trade_lvl,
        )
        now = _now()
        active = _serialize_active_project(_active_project(aid, conn), now=now)
        if active and int(active.get("finish_at") or 0) <= now:
            finish_due_alliance_projects(conn=conn, alliance_id=aid)
            alliance_row = _load_alliance_row(aid, conn) or alliance_row
            buildings = _load_buildings(aid, conn)
            techs = _load_techs(aid, conn)
            xp = int(alliance_row.get("alliance_xp") or 0)
            level = alliance_level_from_xp(xp)
            next_xp = alliance_xp_for_level(level + 1)
            trade_lvl = tech_level(techs, "trade_coordination")
            now = _now()
            active = _serialize_active_project(_active_project(aid, conn), now=now)
            pool_data = _pool_snapshot(alliance_row, conn)
            projects_avail = available_projects(
                alliance_level=level,
                buildings=buildings,
                techs=techs,
                trade_coord_level=trade_lvl,
            )

        diplomacy_unlocked = building_level(buildings, "diplomacy_center") >= 1
        logo_fields = _alliance_logo_payload(aid, alliance_row.get("logo_url"), conn)
        recent_donations = _recent_donations(aid, conn)
        last_donation_xp = int(recent_donations[0].get("xp_granted") or 0) if recent_donations else 0
        projects_avail = enrich_available_projects(projects_avail, buildings=buildings)
        locked_projects = locked_next_projects(
            alliance_level=level,
            buildings=buildings,
            techs=techs,
            trade_coord_level=trade_lvl,
        )
        need_remaining = project_need_remaining(
            pool_data["pool"],
            projects_avail,
            active_project=active,
        )
        next_project_key = None
        next_project_label_key = None
        if not active and projects_avail:
            next_project_key = str(projects_avail[0].get("key") or "")
            next_project_label_key = str(projects_avail[0].get("label_key") or "")
        donate_planet = None
        try:
            planet = get_context_planet(player_id=int(player_id), conn=conn)
            donate_planet = {
                "id": int(planet["id"]),
                "name": str(planet.get("name") or ""),
                "galaxy": planet.get("galaxy"),
                "system": planet.get("system"),
                "position": planet.get("position"),
            }
        except Exception:
            donate_planet = None
        diplomacy_unlock_project = None
        if not diplomacy_unlocked:
            for src in (projects_avail, locked_projects):
                for proj in src:
                    if proj.get("kind") == "building" and proj.get("key") == "diplomacy_center":
                        diplomacy_unlock_project = proj
                        break
                if diplomacy_unlock_project:
                    break
        base.update(
            {
                "in_alliance": True,
                "alliance_id": aid,
                "tag": str(alliance_row.get("tag") or ""),
                "name": str(alliance_row.get("name") or ""),
                "description": str(alliance_row.get("description") or ""),
                "alliance_level": level,
                "alliance_xp": xp,
                "alliance_xp_next": next_xp,
                "member_count": len(members),
                "member_limit": _effective_member_limit(aid, conn),
                "recruitment_mode": _alliance_recruitment_mode(alliance_row),
                **logo_fields,
                "members": members,
                "role": role,
                "is_leader": is_leader_role(role),
                "viewer_player_id": int(player_id),
                "can_manage": is_officer_role(role),
                "can_broadcast": is_officer_role(role),
                "chat_alliance_room_key": f"alliance:{aid}",
                "pool": pool_data["pool"],
                "pool_cap": pool_data["cap"],
                "pool_cap_bonus_pct": pool_data["cap_bonus_pct"],
                "donation_limits": donation_limits_for_pool(
                    pool_data["pool"],
                    pool_data["cap"],
                    projects_avail,
                    active_project=active,
                ),
                "project_need_remaining": need_remaining,
                "next_project_key": next_project_key,
                "next_project_label_key": next_project_label_key,
                "donate_planet": donate_planet,
                "my_donations": _player_donation_totals(player_id, aid, conn),
                "recent_donations": recent_donations,
                "last_donation_xp": last_donation_xp,
                "buildings": buildings,
                "technologies": techs,
                "bonus_chips": compute_bonus_chips(techs),
                "available_projects": projects_avail,
                "locked_projects": locked_projects,
                "active_project": active,
                "browse": _list_alliance_browse(conn),
                "applications": _pending_applications(aid, conn) if can_manage_applications(role) else [],
                "diplomacy_unlocked": diplomacy_unlocked,
                "diplomacy_unlock_project": diplomacy_unlock_project,
                "diplomacy": _diplomacy_rows(aid, conn) if diplomacy_unlocked else [],
                "diplomacy_requests": _diplomacy_requests(aid, conn) if diplomacy_unlocked else {},
                "catalog": {
                    "buildings": ALLIANCE_BUILDINGS,
                    "technologies": ALLIANCE_TECHNOLOGIES,
                },
            }
        )
        return base
    finally:
        if own:
            conn.close()


def send_alliance_broadcast(
    player_id: int,
    subject: str,
    body: str,
    *,
    conn=None,
) -> int:
    """Officer broadcast to all alliance members (sender does not receive a copy)."""
    subj = str(subject or "").strip()
    msg = str(body or "").strip()
    if len(subj) < 3 or len(msg) < 3:
        raise ValueError("invalid_broadcast")
    own = conn is None
    if own:
        conn = db()
    try:
        membership = get_player_alliance(player_id, conn=conn)
        if not membership or not is_officer_role(membership.get("role")):
            raise ValueError("forbidden")
        aid = int(membership["alliance_id"])
        tag = str(membership.get("tag") or "")
        cur = conn.cursor()
        cur.execute("SELECT name FROM players WHERE id = ? LIMIT 1;", (int(player_id),))
        prow = cur.fetchone()
        sender_name = str(prow["name"] if prow else f"Player {player_id}")
        from .i18n import get_player_locale, tr
        from .messages import create_message

        sent = 0
        for member in get_alliance_members(aid, conn=conn):
            pid = int(member["player_id"])
            if pid == int(player_id):
                continue
            loc = get_player_locale(pid, conn=conn)
            mail_subject = tr(
                "alliance_broadcast_subject",
                "[%(tag)s] %(subject)s",
                locale=loc,
                tag=tag,
                subject=subj,
            )
            result = create_message(
                pid,
                mail_subject,
                msg,
                category="player",
                sender_player_id=int(player_id),
                sender_name=sender_name,
                metadata={
                    "alliance_id": aid,
                    "kind": "alliance_broadcast",
                    "alliance_tag": tag,
                },
                conn=conn,
            )
            if result.get("ok"):
                sent += 1
        if sent <= 0:
            raise ValueError("no_recipients")
        return sent
    finally:
        if own:
            conn.close()


def create_alliance(
    tag: str,
    name: str,
    founder_id: int,
    *,
    description: str = "",
    conn=None,
) -> Dict[str, Any]:
    own = conn is None
    if own:
        conn = db()
    tag = str(tag or "").strip().upper()[:8]
    name = str(name or "").strip()[:64]
    desc = str(description or "").strip()[:512]
    if not tag or not name:
        raise ValueError("invalid_alliance")
    if get_player_alliance(founder_id, conn=conn):
        raise ValueError("already_in_alliance")
    if _player_pending_application(founder_id, conn=conn):
        raise ValueError("pending_application_exists")

    now = _now()
    try:
        begin_write_transaction(conn)
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO alliances (
                tag, name, description, alliance_level, alliance_xp,
                pool_metal, pool_crystal, pool_fuel_cells, member_limit,
                created_at, updated_at
            )
            VALUES (?, ?, ?, 1, 0, 0, 0, 0, ?, ?, ?);
            """,
            (tag, name, desc, BASE_MEMBER_LIMIT, now, now),
        )
        aid = int(cur.lastrowid)
        cur.execute(
            """
            INSERT INTO alliance_members (alliance_id, player_id, role, joined_at)
            VALUES (?, ?, 'leader', ?);
            """,
            (aid, int(founder_id), now),
        )
        cur.execute(
            """
            INSERT INTO alliance_buildings (alliance_id, building_key, level)
            VALUES (?, 'alliance_headquarters', 0);
            """,
            (aid,),
        )
        if table_exists(conn, "chat_rooms"):
            from .chat import ensure_alliance_room

            ensure_alliance_room(aid, tag, conn)
        commit(conn)
        return {"id": aid, "tag": tag, "name": name}
    except Exception:
        rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def are_players_allied(player_id: int, other_player_id: int, *, conn=None) -> bool:
    a = int(player_id)
    b = int(other_player_id)
    if a <= 0 or b <= 0 or a == b:
        return False
    own = conn is None
    if own:
        conn = db()
    try:
        if not table_exists(conn, "alliance_members"):
            return False
        cur = conn.cursor()
        cur.execute(
            """
            SELECT am1.alliance_id
            FROM alliance_members am1
            INNER JOIN alliance_members am2
                ON am2.alliance_id = am1.alliance_id AND am2.player_id = ?
            WHERE am1.player_id = ?
            LIMIT 1;
            """,
            (b, a),
        )
        return cur.fetchone() is not None
    finally:
        if own and conn is not None:
            conn.close()


def get_players_diplomacy_relation(player_a: int, player_b: int, *, conn=None) -> str:
    """
    GC-AL-DIP-01: cross-alliance diplomacy between two players.

    Returns one of ``neutral`` / ``nap`` / ``alliance`` / ``war``.
    Same membership resolves as ``alliance``. Missing alliance → ``neutral``.
    """
    a = int(player_a)
    b = int(player_b)
    if a <= 0 or b <= 0 or a == b:
        return "neutral"
    own = conn is None
    if own:
        conn = db()
    try:
        ma = get_player_alliance(a, conn=conn)
        mb = get_player_alliance(b, conn=conn)
        if not ma or not mb:
            return "neutral"
        aid_a = int(ma["alliance_id"])
        aid_b = int(mb["alliance_id"])
        if aid_a == aid_b:
            return "alliance"
        return get_alliance_relation(aid_a, aid_b, conn=conn)
    finally:
        if own and conn is not None:
            conn.close()


def add_alliance_member(alliance_id: int, player_id: int, role: str = "member", conn=None) -> None:
    own = conn is None
    if own:
        conn = db()
    now = _now()
    try:
        if own:
            begin_write_transaction(conn)
        conn.execute(
            """
            INSERT INTO alliance_members (alliance_id, player_id, role, joined_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(alliance_id, player_id) DO NOTHING;
            """,
            (int(alliance_id), int(player_id), _normalize_role(role), now),
        )
        if own:
            commit(conn)
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def _member_count(alliance_id: int, conn) -> int:
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(*) AS c FROM alliance_members WHERE alliance_id = ?;",
        (int(alliance_id),),
    )
    return int(cur.fetchone()["c"])


def leave_alliance(player_id: int, conn=None) -> None:
    own = conn is None
    if own:
        conn = db()
    try:
        membership = get_player_alliance(player_id, conn=conn)
        if not membership:
            raise ValueError("not_in_alliance")
        aid = int(membership["alliance_id"])
        role = _normalize_role(membership.get("role"))
        if own:
            begin_write_transaction(conn)
        if role == "leader":
            members = get_alliance_members(aid, conn=conn)
            others = [m for m in members if int(m["player_id"]) != int(player_id)]
            if others:
                raise ValueError("leader_must_transfer")
            conn.execute("DELETE FROM alliances WHERE id = ?;", (aid,))
        else:
            conn.execute(
                "DELETE FROM alliance_members WHERE alliance_id = ? AND player_id = ?;",
                (aid, int(player_id)),
            )
        if own:
            commit(conn)
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def apply_to_alliance(player_id: int, alliance_id: int, message: str = "", conn=None) -> None:
    own = conn is None
    if own:
        conn = db()
    if get_player_alliance(player_id, conn=conn):
        raise ValueError("already_in_alliance")
    if _player_pending_application(player_id, conn):
        raise ValueError("pending_application_exists")
    msg = str(message or "").strip()[:256]
    if not msg:
        raise ValueError("application_message_required")
    now = _now()
    try:
        begin_write_transaction(conn)
        row = _load_alliance_row(int(alliance_id), conn)
        if not row:
            raise ValueError("alliance_not_found")
        mode = _alliance_recruitment_mode(row)
        if not allows_applications(mode):
            raise ValueError("recruitment_closed")
        if _member_count(int(alliance_id), conn) >= _effective_member_limit(int(alliance_id), conn):
            raise ValueError("alliance_full")
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id FROM alliance_applications
            WHERE alliance_id = ? AND player_id = ? AND status = 'pending'
            LIMIT 1;
            """,
            (int(alliance_id), int(player_id)),
        )
        if cur.fetchone():
            raise ValueError("application_already_pending")
        cur.execute(
            """
            INSERT INTO alliance_applications (alliance_id, player_id, message, status, created_at)
            VALUES (?, ?, ?, 'pending', ?);
            """,
            (int(alliance_id), int(player_id), msg, now),
        )
        cur.execute("SELECT name FROM players WHERE id = ? LIMIT 1;", (int(player_id),))
        prow = cur.fetchone()
        applicant_name = str(prow["name"] if prow else f"Player {player_id}")
        _notify_officers_new_application(
            int(alliance_id),
            int(player_id),
            applicant_name,
            msg,
            conn=conn,
        )
        commit(conn)
    except Exception:
        rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def withdraw_application(player_id: int, conn=None) -> None:
    own = conn is None
    if own:
        conn = db()
    try:
        pending = _player_pending_application(player_id, conn=conn)
        if not pending:
            raise ValueError("application_not_found")
        now = _now()
        begin_write_transaction(conn)
        conn.execute(
            """
            UPDATE alliance_applications
            SET status = 'withdrawn', responded_at = ?
            WHERE id = ? AND player_id = ? AND status = 'pending';
            """,
            (now, int(pending["id"]), int(player_id)),
        )
        commit(conn)
    except Exception:
        rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def join_alliance_by_tag(player_id: int, tag: str, conn=None) -> None:
    """Direct join when alliance recruitment_mode is open and slots available."""
    own = conn is None
    if own:
        conn = db()
    tag_u = str(tag or "").strip().upper()
    if not tag_u:
        raise ValueError("invalid_tag")
    if get_player_alliance(player_id, conn=conn):
        raise ValueError("already_in_alliance")
    if _player_pending_application(player_id, conn=conn):
        raise ValueError("pending_application_exists")
    now = _now()
    try:
        begin_write_transaction(conn)
        cur = conn.cursor()
        cur.execute("SELECT * FROM alliances WHERE tag = ? LIMIT 1;", (tag_u,))
        row = cur.fetchone()
        if not row:
            raise ValueError("alliance_not_found")
        mode = _alliance_recruitment_mode(dict(row))
        if not allows_direct_join(mode):
            if mode == "application_only":
                raise ValueError("recruitment_application_only")
            raise ValueError("recruitment_closed")
        aid = int(row["id"])
        if _member_count(aid, conn) >= _effective_member_limit(aid, conn):
            raise ValueError("alliance_full")
        cur.execute(
            """
            INSERT INTO alliance_members (alliance_id, player_id, role, joined_at)
            VALUES (?, ?, 'member', ?)
            ON CONFLICT(alliance_id, player_id) DO NOTHING;
            """,
            (aid, int(player_id), now),
        )
        commit(conn)
    except Exception:
        rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def respond_application(
    officer_id: int,
    application_id: int,
    *,
    accept: bool,
    conn=None,
) -> None:
    own = conn is None
    if own:
        conn = db()
    try:
        membership = get_player_alliance(officer_id, conn=conn)
        if not membership or not can_manage_applications(membership.get("role")):
            raise ValueError("forbidden")
        aid = int(membership["alliance_id"])
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM alliance_applications WHERE id = ? AND alliance_id = ? LIMIT 1;",
            (int(application_id), aid),
        )
        app = cur.fetchone()
        if not app or str(app["status"]) != "pending":
            raise ValueError("application_not_found")
        now = _now()
        applicant_id = int(app["player_id"])
        alliance_row = _load_alliance_row(aid, conn) or {}
        alliance_tag = str(alliance_row.get("tag") or "")
        alliance_name = str(alliance_row.get("name") or "")
        begin_write_transaction(conn)
        if accept:
            row = alliance_row
            if _member_count(aid, conn) >= _effective_member_limit(aid, conn):
                raise ValueError("alliance_full")
            if get_player_alliance(applicant_id, conn=conn):
                raise ValueError("player_already_allied")
            conn.execute(
                """
                INSERT INTO alliance_members (alliance_id, player_id, role, joined_at)
                VALUES (?, ?, 'member', ?)
                ON CONFLICT(alliance_id, player_id) DO NOTHING;
                """,
                (aid, applicant_id, now),
            )
            conn.execute(
                """
                UPDATE alliance_applications SET status = 'accepted', responded_at = ?
                WHERE id = ?;
                """,
                (now, int(application_id)),
            )
            conn.execute(
                """
                UPDATE alliance_applications SET status = 'withdrawn', responded_at = ?
                WHERE player_id = ? AND status = 'pending' AND id != ?;
                """,
                (now, applicant_id, int(application_id)),
            )
        else:
            conn.execute(
                """
                UPDATE alliance_applications SET status = 'declined', responded_at = ?
                WHERE id = ?;
                """,
                (now, int(application_id)),
            )
        commit(conn)
        _notify_application_response(
            applicant_id,
            alliance_tag=alliance_tag,
            alliance_name=alliance_name,
            accepted=accept,
            conn=conn,
        )
    except Exception:
        rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def _normalize_alliance_tag(tag: Optional[str]) -> str:
    return str(tag or "").strip().upper()[:8]


def _normalize_alliance_name(name: Optional[str]) -> str:
    return str(name or "").strip()[:64]


def _assert_unique_alliance_identity(
    conn,
    *,
    alliance_id: int,
    tag: Optional[str] = None,
    name: Optional[str] = None,
) -> None:
    cur = conn.cursor()
    if tag is not None:
        cur.execute(
            "SELECT id FROM alliances WHERE tag = ? AND id != ? LIMIT 1;",
            (tag, int(alliance_id)),
        )
        if cur.fetchone():
            raise ValueError("duplicate_tag")
    if name is not None:
        cur.execute(
            "SELECT id FROM alliances WHERE name = ? AND id != ? LIMIT 1;",
            (name, int(alliance_id)),
        )
        if cur.fetchone():
            raise ValueError("duplicate_name")


def _require_membership_in_alliance(
    actor_id: int,
    alliance_id: int,
    conn,
    *,
    leader_only: bool = False,
    officer_ok: bool = True,
) -> Dict[str, Any]:
    membership = get_player_alliance(actor_id, conn=conn)
    if not membership or int(membership["alliance_id"]) != int(alliance_id):
        raise ValueError("forbidden")
    role = _normalize_role(membership.get("role"))
    if leader_only:
        if not is_leader_role(role):
            raise ValueError("forbidden")
    elif officer_ok and not is_officer_role(role):
        raise ValueError("forbidden")
    membership = dict(membership)
    membership["role"] = role
    return membership


def update_alliance_profile(
    alliance_id: int,
    actor_id: int,
    *,
    name: Optional[str] = None,
    tag: Optional[str] = None,
    description: Optional[str] = None,
    conn=None,
) -> None:
    """Officer/leader may update alliance identity fields (partial update)."""
    own = conn is None
    if own:
        conn = db()
    aid = int(alliance_id)
    try:
        _require_membership_in_alliance(actor_id, aid, conn, officer_ok=True)
        updates: Dict[str, Any] = {}
        if name is not None:
            norm_name = _normalize_alliance_name(name)
            if not norm_name:
                raise ValueError("invalid_alliance")
            updates["name"] = norm_name
        if tag is not None:
            norm_tag = _normalize_alliance_tag(tag)
            if not norm_tag:
                raise ValueError("invalid_tag")
            updates["tag"] = norm_tag
        if description is not None:
            updates["description"] = str(description or "").strip()[:512]
        if not updates:
            raise ValueError("invalid_alliance")
        if own:
            begin_write_transaction(conn)
        _assert_unique_alliance_identity(
            conn,
            alliance_id=aid,
            tag=updates.get("tag"),
            name=updates.get("name"),
        )
        now = _now()
        if "name" in updates:
            conn.execute("UPDATE alliances SET name = ?, updated_at = ? WHERE id = ?;", (updates["name"], now, aid))
        if "tag" in updates:
            conn.execute("UPDATE alliances SET tag = ?, updated_at = ? WHERE id = ?;", (updates["tag"], now, aid))
        if "description" in updates:
            conn.execute(
                "UPDATE alliances SET description = ?, updated_at = ? WHERE id = ?;",
                (updates["description"], now, aid),
            )
        if own:
            commit(conn)
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def update_alliance_description(player_id: int, description: str, conn=None) -> None:
    own = conn is None
    if own:
        conn = db()
    try:
        membership = get_player_alliance(player_id, conn=conn)
        if not membership:
            raise ValueError("not_in_alliance")
        update_alliance_profile(
            int(membership["alliance_id"]),
            int(player_id),
            description=description,
            conn=conn,
        )
    finally:
        if own:
            conn.close()


def _member_role_in_alliance(alliance_id: int, target_player_id: int, conn) -> str:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT role FROM alliance_members
        WHERE alliance_id = ? AND player_id = ?
        LIMIT 1;
        """,
        (int(alliance_id), int(target_player_id)),
    )
    row = cur.fetchone()
    if not row:
        raise ValueError("member_not_found")
    return _normalize_role(row["role"])


def set_member_role(
    alliance_id: int,
    actor_id: int,
    target_player_id: int,
    role: str,
    conn=None,
) -> None:
    """Leader-only role changes between officer and member."""
    own = conn is None
    if own:
        conn = db()
    aid = int(alliance_id)
    target = int(target_player_id)
    new_role = _normalize_role(role)
    if new_role not in ("officer", "member"):
        raise ValueError("invalid_role")
    try:
        _require_membership_in_alliance(actor_id, aid, conn, leader_only=True)
        if target == int(actor_id):
            raise ValueError("invalid_target")
        target_role = _member_role_in_alliance(aid, target, conn)
        if target_role == "leader":
            raise ValueError("invalid_target")
        if target_role == new_role:
            return
        if own:
            begin_write_transaction(conn)
        conn.execute(
            "UPDATE alliance_members SET role = ? WHERE alliance_id = ? AND player_id = ?;",
            (new_role, aid, target),
        )
        conn.execute("UPDATE alliances SET updated_at = ? WHERE id = ?;", (_now(), aid))
        if own:
            commit(conn)
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def promote_member(leader_id: int, target_player_id: int, conn=None) -> None:
    membership = get_player_alliance(leader_id, conn=conn)
    if not membership:
        raise ValueError("not_in_alliance")
    set_member_role(
        int(membership["alliance_id"]),
        int(leader_id),
        int(target_player_id),
        "officer",
        conn=conn,
    )


def demote_member(leader_id: int, target_player_id: int, conn=None) -> None:
    membership = get_player_alliance(leader_id, conn=conn)
    if not membership:
        raise ValueError("not_in_alliance")
    set_member_role(
        int(membership["alliance_id"]),
        int(leader_id),
        int(target_player_id),
        "member",
        conn=conn,
    )


def transfer_leadership(
    alliance_id: int,
    actor_id: int,
    target_player_id: int,
    conn=None,
) -> None:
    own = conn is None
    if own:
        conn = db()
    aid = int(alliance_id)
    target = int(target_player_id)
    try:
        _require_membership_in_alliance(actor_id, aid, conn, leader_only=True)
        if target == int(actor_id):
            raise ValueError("invalid_target")
        _member_role_in_alliance(aid, target, conn)
        now = _now()
        if own:
            begin_write_transaction(conn)
        conn.execute(
            "UPDATE alliance_members SET role = 'officer' WHERE alliance_id = ? AND player_id = ?;",
            (aid, int(actor_id)),
        )
        conn.execute(
            "UPDATE alliance_members SET role = 'leader' WHERE alliance_id = ? AND player_id = ?;",
            (aid, target),
        )
        conn.execute("UPDATE alliances SET updated_at = ? WHERE id = ?;", (now, aid))
        if own:
            commit(conn)
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def kick_member(alliance_id: int, actor_id: int, target_player_id: int, conn=None) -> None:
    own = conn is None
    if own:
        conn = db()
    aid = int(alliance_id)
    target = int(target_player_id)
    try:
        membership = _require_membership_in_alliance(actor_id, aid, conn, officer_ok=True)
        if target == int(actor_id):
            raise ValueError("invalid_target")
        target_role = _member_role_in_alliance(aid, target, conn)
        if not can_kick_member(membership.get("role"), target_role):
            raise ValueError("forbidden")
        if own:
            begin_write_transaction(conn)
        conn.execute(
            "DELETE FROM alliance_members WHERE alliance_id = ? AND player_id = ?;",
            (aid, target),
        )
        conn.execute("UPDATE alliances SET updated_at = ? WHERE id = ?;", (_now(), aid))
        if own:
            commit(conn)
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def disband_alliance(alliance_id: int, actor_id: int, conn=None) -> None:
    own = conn is None
    if own:
        conn = db()
    aid = int(alliance_id)
    try:
        _require_membership_in_alliance(actor_id, aid, conn, leader_only=True)
        if own:
            begin_write_transaction(conn)
        if table_exists(conn, "gd_alliance_blocs"):
            conn.execute("DELETE FROM gd_alliance_blocs WHERE alliance_id = ?;", (aid,))
        conn.execute("DELETE FROM alliances WHERE id = ?;", (aid,))
        if own:
            commit(conn)
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def update_recruitment_mode(
    alliance_id: int,
    actor_id: int,
    mode: str,
    conn=None,
) -> None:
    own = conn is None
    if own:
        conn = db()
    new_mode = _normalize_recruitment_mode(mode)
    if new_mode not in RECRUITMENT_MODES:
        raise ValueError("invalid_recruitment_mode")
    aid = int(alliance_id)
    try:
        _require_membership_in_alliance(actor_id, aid, conn, officer_ok=True)
        if not _recruitment_mode_column_ready(conn):
            raise ValueError("alliance_unavailable")
        if own:
            begin_write_transaction(conn)
        conn.execute(
            "UPDATE alliances SET recruitment_mode = ?, updated_at = ? WHERE id = ?;",
            (new_mode, _now(), aid),
        )
        if own:
            commit(conn)
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def _try_spend_planet(conn, planet_id: int, metal: int, crystal: int, fuel_cells: int) -> bool:
    from .models import resource_db_param

    m = int(metal)
    c = int(crystal)
    f = int(fuel_cells)
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE planets
        SET metal = metal - ?,
            crystal = crystal - ?,
            fuel_cells = fuel_cells - ?
        WHERE id = ?
          AND metal >= ?
          AND crystal >= ?
          AND fuel_cells >= ?;
        """,
        (
            resource_db_param(m),
            resource_db_param(c),
            resource_db_param(f),
            int(planet_id),
            resource_db_param(m),
            resource_db_param(c),
            resource_db_param(f),
        ),
    )
    return cur.rowcount == 1


def _donation_xp_today(player_id: int, conn) -> int:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT COALESCE(SUM(xp_granted), 0) AS xp
        FROM alliance_donations
        WHERE player_id = ? AND created_at >= ?;
        """,
        (int(player_id), _day_start()),
    )
    return int(cur.fetchone()["xp"])


def donate_to_alliance(player_id: int, resource: str, amount: int, conn=None, once=None) -> None:
    res = str(resource or "").strip().lower()
    amt = int(amount or 0)
    if res not in VALID_DONATION_RESOURCES or amt <= 0:
        raise ValueError("invalid_donation")
    own = conn is None
    if own:
        conn = db()
    try:
        if once is not None and once.number:
            # The pool, the daily XP and the membership may differ after the first donation: look before them.
            begin_write_transaction(conn)
            lock_planet_for_update(conn, int(get_context_planet(player_id=int(player_id), conn=conn)["id"]))
            if once.sent_before(conn) is not None:
                raise ValueError("already_done")
        membership = get_player_alliance(player_id, conn=conn)
        if not membership:
            raise ValueError("not_in_alliance")
        aid = int(membership["alliance_id"])
        planet = get_context_planet(player_id=int(player_id), conn=conn)
        pid = int(planet["id"])
        alliance_row = _load_alliance_row(aid, conn) or {}
        pool_data = _pool_snapshot(alliance_row, conn)
        cap = pool_data["cap"]
        pool = pool_data["pool"]
        current = int(pool.get(res) or 0)
        cap_val = int(cap.get(res) or 0)
        if current >= cap_val or current + amt > cap_val:
            raise ValueError("pool_cap_exceeded")

        buildings = _load_buildings(aid, conn)
        techs = _load_techs(aid, conn)
        level = alliance_level_from_xp(int(alliance_row.get("alliance_xp") or 0))
        projects_avail = available_projects(
            alliance_level=level,
            buildings=buildings,
            techs=techs,
            trade_coord_level=tech_level(techs, "trade_coordination"),
        )
        active = _active_project(aid, conn)
        max_donate = int(
            donation_limits_for_pool(
                pool,
                cap,
                projects_avail,
                active_project=active,
            ).get(res)
            or 0
        )
        if amt > max_donate:
            raise ValueError("pool_cap_exceeded")

        xp_today = _donation_xp_today(player_id, conn)
        xp_room = max(0, DONATION_XP_DAILY_CAP - xp_today)
        xp_grant = min(
            xp_room,
            min(DONATION_XP_MAX_PER_DONATION, max(1, amt // DONATION_XP_DIVISOR)),
        )

        begin_write_transaction(conn)
        metal = amt if res == "metal" else 0
        crystal = amt if res == "crystal" else 0
        fuel = amt if res == "fuel_cells" else 0
        if not _try_spend_planet(conn, pid, metal, crystal, fuel):
            raise ValueError("insufficient_resources")

        col = {"metal": "pool_metal", "crystal": "pool_crystal", "fuel_cells": "pool_fuel_cells"}[res]
        from .models import resource_db_param

        conn.execute(
            f"UPDATE alliances SET {col} = {col} + ?, updated_at = ? WHERE id = ?;",
            (resource_db_param(amt), _now(), aid),
        )
        conn.execute(
            """
            INSERT INTO alliance_donations (alliance_id, player_id, resource, amount, xp_granted, created_at)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (
                aid,
                int(player_id),
                res,
                resource_db_param(amt),
                int(xp_grant),
                _now(),
            ),
        )
        if xp_grant > 0:
            _grant_alliance_xp(conn, aid, int(xp_grant))
        cur = conn.cursor()
        cur.execute("SELECT name FROM players WHERE id = ? LIMIT 1;", (int(player_id),))
        prow = cur.fetchone()
        donor_name = str(prow["name"] if prow else f"Player {player_id}")
        _notify_officers_donation(aid, int(player_id), donor_name, res, amt, conn=conn)
        if once is not None and not once.keep(conn, {"resource": res, "amount": amt}):
            raise ValueError("already_done")
        commit(conn)
    except Exception:
        rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def _grant_alliance_xp(conn, alliance_id: int, xp: int) -> None:
    # Added by the database, then read back under the row lock: two members donate at the same moment.
    conn.execute(
        "UPDATE alliances SET alliance_xp = COALESCE(alliance_xp, 0) + ? WHERE id = ?;",
        (max(0, int(xp)), int(alliance_id)),
    )
    row = conn.execute("SELECT alliance_xp FROM alliances WHERE id = ? LIMIT 1;", (int(alliance_id),)).fetchone()
    if not row:
        return
    new_xp = int(row["alliance_xp"] or 0)
    new_level = alliance_level_from_xp(new_xp)
    conn.execute(
        """
        UPDATE alliances SET alliance_level = ?, updated_at = ?
        WHERE id = ?;
        """,
        (new_level, _now(), int(alliance_id)),
    )


def grant_alliance_xp(alliance_id: int, xp: int, *, conn) -> int:
    """Public XP grant path (donations, projects, world boss). Returns granted amount."""
    amount = max(0, int(xp))
    aid = int(alliance_id)
    if amount <= 0 or aid <= 0:
        return 0
    _grant_alliance_xp(conn, aid, amount)
    return amount


def _deduct_pool(conn, alliance_id: int, cost: Mapping[str, int]) -> None:
    from .models import resource_db_param

    metal = int(cost.get("metal") or 0)
    crystal = int(cost.get("crystal") or 0)
    fuel = int(cost.get("fuel_cells") or 0)
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE alliances
        SET pool_metal = pool_metal - ?,
            pool_crystal = pool_crystal - ?,
            pool_fuel_cells = pool_fuel_cells - ?,
            updated_at = ?
        WHERE id = ?
          AND pool_metal >= ?
          AND pool_crystal >= ?
          AND pool_fuel_cells >= ?;
        """,
        (
            resource_db_param(metal),
            resource_db_param(crystal),
            resource_db_param(fuel),
            _now(),
            int(alliance_id),
            resource_db_param(metal),
            resource_db_param(crystal),
            resource_db_param(fuel),
        ),
    )
    if cur.rowcount != 1:
        raise ValueError("insufficient_pool")


def start_alliance_project(player_id: int, project_kind: str, target_key: str, conn=None) -> None:
    from .models import resource_db_param

    kind = str(project_kind or "").strip().lower()
    key = str(target_key or "").strip()
    if kind not in ("building", "tech"):
        raise ValueError("invalid_project")
    own = conn is None
    if own:
        conn = db()
    try:
        membership = get_player_alliance(player_id, conn=conn)
        if not membership or not is_officer_role(membership.get("role")):
            raise ValueError("forbidden")
        aid = int(membership["alliance_id"])
        if _active_project(aid, conn):
            raise ValueError("project_active")

        alliance_row = _load_alliance_row(aid, conn) or {}
        buildings = _load_buildings(aid, conn)
        techs = _load_techs(aid, conn)
        level = alliance_level_from_xp(int(alliance_row.get("alliance_xp") or 0))
        trade_lvl = tech_level(techs, "trade_coordination")

        if kind == "building":
            cur_lvl = building_level(buildings, key)
            cfg = ALLIANCE_BUILDINGS.get(key)
        else:
            cur_lvl = tech_level(techs, key)
            cfg = ALLIANCE_TECHNOLOGIES.get(key)
        if not cfg:
            raise ValueError("invalid_project")
        target_level = cur_lvl + 1
        if target_level > int(cfg.get("max_level") or 1):
            raise ValueError("max_level")

        from .alliance_catalog import _requirements_met

        if not _requirements_met(
            cfg.get("requires"),
            alliance_level=level,
            buildings=buildings,
            techs=techs,
        ):
            raise ValueError("requirements_not_met")

        cost, duration = project_cost_and_duration(kind, key, target_level, trade_coord_level=trade_lvl)
        now = _now()
        if own:
            begin_write_transaction(conn)
        _deduct_pool(conn, aid, cost)
        conn.execute(
            """
            INSERT INTO alliance_projects (
                alliance_id, project_kind, target_key, target_level, status,
                started_at, finish_at, cost_metal, cost_crystal, cost_fuel_cells, created_by
            )
            VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?);
            """,
            (
                aid,
                kind,
                key,
                target_level,
                now,
                now + int(duration),
                resource_db_param(cost["metal"]),
                resource_db_param(cost["crystal"]),
                resource_db_param(cost["fuel_cells"]),
                int(player_id),
            ),
        )
        tag_row = _load_alliance_row(aid, conn) or {}
        _notify_alliance_members(
            aid,
            "alliance_msg_project_started_subject",
            "[%(tag)s] Alliance project started",
            "alliance_msg_project_started_body",
            "Project %(target)s → L%(level)s started.",
            conn=conn,
            metadata={"kind": "alliance_project_started", "project_kind": kind, "target_key": key},
            tag=str(tag_row.get("tag") or ""),
            target=str(key),
            level=int(target_level),
        )
        if own:
            commit(conn)
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def finish_due_alliance_projects(conn=None, *, alliance_id: Optional[int] = None) -> int:
    """Complete alliance projects whose timer elapsed. Separate from planet queue_engine."""
    own = conn is None
    if own:
        conn = db()
    if not alliance_hub_schema_ready(conn):
        return 0
    now = _now()
    finished = 0
    try:
        if own:
            begin_write_transaction(conn)
        cur = conn.cursor()
        if alliance_id is not None:
            cur.execute(
                """
                SELECT * FROM alliance_projects
                WHERE alliance_id = ? AND status = 'active' AND finish_at <= ?
                ORDER BY id ASC;
                """,
                (int(alliance_id), now),
            )
        else:
            cur.execute(
                """
                SELECT * FROM alliance_projects
                WHERE status = 'active' AND finish_at <= ?
                ORDER BY id ASC;
                """,
                (now,),
            )
        rows = [dict(r) for r in cur.fetchall()]
        for proj in rows:
            aid = int(proj["alliance_id"])
            kind = str(proj["project_kind"])
            key = str(proj["target_key"])
            lvl = int(proj["target_level"])
            if kind == "building":
                conn.execute(
                    """
                    INSERT INTO alliance_buildings (alliance_id, building_key, level)
                    VALUES (?, ?, ?)
                    ON CONFLICT(alliance_id, building_key) DO UPDATE SET level = excluded.level;
                    """,
                    (aid, key, lvl),
                )
                if key == "alliance_headquarters":
                    buildings = _load_buildings(aid, conn)
                    _sync_member_limit(conn, aid, buildings)
            else:
                conn.execute(
                    """
                    INSERT INTO alliance_technologies (alliance_id, tech_key, level)
                    VALUES (?, ?, ?)
                    ON CONFLICT(alliance_id, tech_key) DO UPDATE SET level = excluded.level;
                    """,
                    (aid, key, lvl),
                )
            conn.execute(
                "UPDATE alliance_projects SET status = 'completed' WHERE id = ?;",
                (int(proj["id"]),),
            )
            cost_sum = (
                int(proj.get("cost_metal") or 0)
                + int(proj.get("cost_crystal") or 0)
                + int(proj.get("cost_fuel_cells") or 0)
            )
            xp = max(10, cost_sum // PROJECT_XP_DIVISOR)
            _grant_alliance_xp(conn, aid, xp)
            tag_row = _load_alliance_row(aid, conn) or {}
            _notify_alliance_members(
                aid,
                "alliance_msg_project_finished_subject",
                "[%(tag)s] Alliance project completed",
                "alliance_msg_project_finished_body",
                "Project %(target)s → L%(level)s completed.",
                conn=conn,
                metadata={
                    "kind": "alliance_project_finished",
                    "project_kind": kind,
                    "target_key": key,
                },
                tag=str(tag_row.get("tag") or ""),
                target=str(key),
                level=int(lvl),
            )
            finished += 1
        if own:
            commit(conn)
        return finished
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own and conn is not None:
            conn.close()


def _diplomacy_pair(a: int, b: int) -> Tuple[int, int]:
    x, y = int(a), int(b)
    if x > y:
        x, y = y, x
    return x, y


def _invalidate_pending_diplomacy_requests_between(
    alliance_id_a: int,
    alliance_id_b: int,
    *,
    conn,
    now: Optional[int] = None,
    except_request_id: Optional[int] = None,
) -> int:
    """Close stale bilateral offers whenever a newer relation transition wins."""
    a, b = int(alliance_id_a), int(alliance_id_b)
    ts = int(now or _now())
    params: List[Any] = [ts, a, b, b, a]
    extra = ""
    if except_request_id is not None:
        extra = " AND id != ?"
        params.append(int(except_request_id))
    cur = conn.cursor()
    cur.execute(
        f"""
        UPDATE alliance_diplomacy_requests
        SET status = 'declined', responded_at = COALESCE(responded_at, ?)
        WHERE status = 'pending'
          AND ((from_alliance_id = ? AND to_alliance_id = ?)
            OR (from_alliance_id = ? AND to_alliance_id = ?))
          {extra};
        """,
        tuple(params),
    )
    return int(cur.rowcount or 0)


def get_alliance_relation(alliance_id_a: int, alliance_id_b: int, conn=None) -> str:
    if int(alliance_id_a) == int(alliance_id_b):
        return "alliance"
    own = conn is None
    if own:
        conn = db()
    try:
        if not table_exists(conn, "alliance_diplomacy"):
            return "neutral"
        lo, hi = _diplomacy_pair(alliance_id_a, alliance_id_b)
        cur = conn.cursor()
        cur.execute(
            """
            SELECT relation FROM alliance_diplomacy
            WHERE alliance_id_low = ? AND alliance_id_high = ?
            LIMIT 1;
            """,
            (lo, hi),
        )
        row = cur.fetchone()
        return str(row["relation"]) if row else "neutral"
    finally:
        if own:
            conn.close()


def send_diplomacy_request(
    player_id: int,
    target_tag: str,
    request_type: str,
    conn=None,
) -> None:
    rtype = str(request_type or "").strip().lower()
    if rtype not in DIPLOMACY_REQUEST_TYPES:
        raise ValueError("invalid_request")
    tag = str(target_tag or "").strip().upper()
    own = conn is None
    if own:
        conn = db()
    try:
        membership = get_player_alliance(player_id, conn=conn)
        if not membership or not is_officer_role(membership.get("role")):
            raise ValueError("forbidden")
        from_aid = int(membership["alliance_id"])
        buildings = _load_buildings(from_aid, conn)
        if building_level(buildings, "diplomacy_center") < 1:
            raise ValueError("diplomacy_locked")
        cur = conn.cursor()
        cur.execute("SELECT id FROM alliances WHERE tag = ? LIMIT 1;", (tag,))
        target = cur.fetchone()
        if not target:
            raise ValueError("alliance_not_found")
        to_aid = int(target["id"])
        if to_aid == from_aid:
            raise ValueError("invalid_target")
        current_relation = get_alliance_relation(from_aid, to_aid, conn=conn)
        if rtype == "peace" and current_relation != "war":
            raise ValueError("peace_requires_war")
        if current_relation == "war" and rtype in ("nap", "alliance"):
            raise ValueError("war_active")
        if current_relation == "war" and rtype == "war":
            raise ValueError("already_at_war")
        now = _now()
        if own:
            begin_write_transaction(conn)
        if rtype == "war":
            lo, hi = _diplomacy_pair(from_aid, to_aid)
            previous = conn.execute(
                """
                SELECT updated_at FROM alliance_diplomacy
                WHERE alliance_id_low = ? AND alliance_id_high = ?
                LIMIT 1;
                """,
                (lo, hi),
            ).fetchone()
            previous_transition = int(previous["updated_at"] or 0) if previous else 0
            war_started_at = max(int(now), previous_transition + 1)
            _invalidate_pending_diplomacy_requests_between(
                from_aid, to_aid, conn=conn, now=war_started_at
            )
            conn.execute(
                """
                INSERT INTO alliance_diplomacy (alliance_id_low, alliance_id_high, relation, updated_at)
                VALUES (?, ?, 'war', ?)
                ON CONFLICT(alliance_id_low, alliance_id_high) DO UPDATE SET
                    relation = 'war', updated_at = excluded.updated_at;
                """,
                (lo, hi, war_started_at),
            )
        else:
            if rtype == "peace":
                cur.execute(
                    """
                    SELECT id FROM alliance_diplomacy_requests
                    WHERE request_type = 'peace' AND status = 'pending'
                      AND ((from_alliance_id = ? AND to_alliance_id = ?)
                        OR (from_alliance_id = ? AND to_alliance_id = ?))
                    LIMIT 1;
                    """,
                    (from_aid, to_aid, to_aid, from_aid),
                )
            else:
                cur.execute(
                    """
                    SELECT id FROM alliance_diplomacy_requests
                    WHERE from_alliance_id = ? AND to_alliance_id = ? AND request_type = ?
                      AND status = 'pending'
                    LIMIT 1;
                    """,
                    (from_aid, to_aid, rtype),
                )
            if cur.fetchone():
                raise ValueError("duplicate_diplomacy_request")
            conn.execute(
                """
                INSERT INTO alliance_diplomacy_requests (
                    from_alliance_id, to_alliance_id, request_type, status, created_at
                )
                VALUES (?, ?, ?, 'pending', ?);
                """,
                (from_aid, to_aid, rtype, now),
            )
        if own:
            commit(conn)
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def respond_diplomacy_request(
    player_id: int,
    request_id: int,
    *,
    accept: bool,
    conn=None,
) -> None:
    own = conn is None
    if own:
        conn = db()
    try:
        membership = get_player_alliance(player_id, conn=conn)
        if not membership or not is_officer_role(membership.get("role")):
            raise ValueError("forbidden")
        to_aid = int(membership["alliance_id"])
        cur = conn.cursor()
        cur.execute(
            """
            SELECT * FROM alliance_diplomacy_requests
            WHERE id = ? AND to_alliance_id = ? AND status = 'pending'
            LIMIT 1;
            """,
            (int(request_id), to_aid),
        )
        req = cur.fetchone()
        if not req:
            raise ValueError("request_not_found")
        now = _now()
        if own:
            begin_write_transaction(conn)
        if accept:
            request_type = str(req["request_type"] or "").strip().lower()
            from_aid = int(req["from_alliance_id"])
            lo, hi = _diplomacy_pair(from_aid, to_aid)
            if request_type == "peace":
                if get_alliance_relation(from_aid, to_aid, conn=conn) != "war":
                    raise ValueError("peace_requires_war")
                conn.execute(
                    """
                    INSERT INTO alliance_diplomacy (alliance_id_low, alliance_id_high, relation, updated_at)
                    VALUES (?, ?, 'neutral', ?)
                    ON CONFLICT(alliance_id_low, alliance_id_high) DO UPDATE SET
                        relation = 'neutral', updated_at = excluded.updated_at;
                    """,
                    (lo, hi, now),
                )
                _invalidate_pending_diplomacy_requests_between(
                    from_aid,
                    to_aid,
                    conn=conn,
                    now=now,
                    except_request_id=int(request_id),
                )
            else:
                if get_alliance_relation(from_aid, to_aid, conn=conn) == "war":
                    raise ValueError("war_active")
                relation = "alliance" if request_type == "alliance" else "nap"
                if relation not in DIPLOMACY_RELATIONS:
                    relation = "nap"
                conn.execute(
                    """
                    INSERT INTO alliance_diplomacy (alliance_id_low, alliance_id_high, relation, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(alliance_id_low, alliance_id_high) DO UPDATE SET
                        relation = excluded.relation, updated_at = excluded.updated_at;
                    """,
                    (lo, hi, relation, now),
                )
            conn.execute(
                """
                UPDATE alliance_diplomacy_requests
                SET status = 'accepted', responded_at = ?, responded_by = ?
                WHERE id = ?;
                """,
                (now, int(player_id), int(request_id)),
            )
        else:
            conn.execute(
                """
                UPDATE alliance_diplomacy_requests
                SET status = 'declined', responded_at = ?, responded_by = ?
                WHERE id = ?;
                """,
                (now, int(player_id), int(request_id)),
            )
        if own:
            commit(conn)
    except Exception:
        if own:
            rollback(conn)
        raise
    finally:
        if own:
            conn.close()


def get_alliance_effect_modifiers(player_id: int, conn=None) -> Dict[str, float]:
    """EffectResolver extension — only for alliance members."""
    own = conn is None
    if own:
        conn = db()
    mods: Dict[str, float] = {
        "research_time_speed": 1.0,
        "metal_prod_factor": 1.0,
        "crystal_prod_factor": 1.0,
        "fuel_prod_factor": 1.0,
        "armor_bonus": 0.0,
        "shield_bonus": 0.0,
        "expedition_loot_mult": 1.0,
        "expedition_event_bonus": 0.0,
    }
    try:
        if not alliance_hub_schema_ready(conn):
            return mods
        membership = get_player_alliance(player_id, conn=conn)
        if not membership:
            return mods
        aid = int(membership["alliance_id"])
        techs = _load_techs(aid, conn)
        buildings = _load_buildings(aid, conn)

        office_lvl = building_level(buildings, "expedition_office")
        if office_lvl > 0:
            office_cfg = ALLIANCE_BUILDINGS["expedition_office"]
            per = float(office_cfg.get("expedition_success_bonus_pct_per_level") or 0)
            max_pct = float(office_cfg.get("expedition_success_bonus_max_pct") or 0)
            if per > 0:
                pct = min(max_pct, per * office_lvl) if max_pct > 0 else per * office_lvl
                mods["expedition_event_bonus"] += pct / 100.0

        rn = tech_level(techs, "research_network")
        if rn > 0:
            cfg = ALLIANCE_TECHNOLOGIES["research_network"]
            pct = min(float(cfg["bonus_max_pct"]), float(cfg["bonus_pct_per_level"]) * rn)
            mods["research_time_speed"] *= 1.0 + pct / 100.0

        il = tech_level(techs, "industrial_logistics")
        if il > 0:
            cfg = ALLIANCE_TECHNOLOGIES["industrial_logistics"]
            pct = min(float(cfg["bonus_max_pct"]), float(cfg["bonus_pct_per_level"]) * il)
            factor = 1.0 + pct / 100.0
            mods["metal_prod_factor"] *= factor
            mods["crystal_prod_factor"] *= factor
            mods["fuel_prod_factor"] *= factor

        dp = tech_level(techs, "defensive_protocols")
        if dp > 0:
            cfg = ALLIANCE_TECHNOLOGIES["defensive_protocols"]
            pct = min(float(cfg["bonus_max_pct"]), float(cfg["bonus_pct_per_level"]) * dp)
            mods["armor_bonus"] += pct / 100.0
            mods["shield_bonus"] += pct / 100.0

        ec = tech_level(techs, "expedition_coordination")
        if ec > 0:
            cfg = ALLIANCE_TECHNOLOGIES["expedition_coordination"]
            pct = min(float(cfg["bonus_max_pct"]), float(cfg["bonus_pct_per_level"]) * ec)
            mods["expedition_loot_mult"] *= 1.0 + pct / 100.0
            success_per = float(cfg.get("success_bonus_pct_per_level") or cfg["bonus_pct_per_level"])
            success_max = float(cfg.get("success_bonus_max_pct") or cfg["bonus_max_pct"])
            success_pct = min(success_max, success_per * ec)
            mods["expedition_event_bonus"] += success_pct / 100.0

        return mods
    finally:
        if own:
            conn.close()


def get_alliance_expedition_loot_multiplier(player_id: int, conn=None) -> float:
    return float(get_alliance_effect_modifiers(player_id, conn=conn).get("expedition_loot_mult") or 1.0)


def get_alliance_expedition_event_bonus(player_id: int, conn=None) -> float:
    return float(get_alliance_effect_modifiers(player_id, conn=conn).get("expedition_event_bonus") or 0.0)


def get_player_alliance_diplomacy_label(player_id: int, conn=None) -> str:
    """Short label for player card."""
    own = conn is None
    if own:
        conn = db()
    try:
        membership = get_player_alliance(player_id, conn=conn)
        if not membership:
            return ""
        tag = str(membership.get("tag") or "")
        name = str(membership.get("name") or "")
        if tag:
            return f"[{tag}] {name}".strip()
        return name
    finally:
        if own:
            conn.close()
