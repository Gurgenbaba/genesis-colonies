"""GC-V2-WORLD-001: the playable 3D world (``/v2``) - feature flag and page data.

The page is a second view on the SAME game: it reads and writes only through the existing JSON APIs,
so costs, requirements, queues and fights stay server rules. Flag off (default) -> the routes answer 404.
"""

from __future__ import annotations

import os
from typing import Any, Dict

THREE_JS_URL = "https://cdn.jsdelivr.net/npm/three@0.147.0/build/three.min.js"

_TEXT_PREFIXES = (
    "building_", "fleet_ship_", "fleet_mission_", "fleet_err", "fleet_recall", "mission_blocked_",
    "defense_", "troop_", "fleet_role_", "wb_attack", "wb_boss_", "wb_catch", "wb_claim", "asteroid_type_", "v2_", "reserve_", "stellar_forge_",
    "timekeeper_", "initiation_step_", "technical_", "techcard_", "research_effect_", "ship_detail_stat_", "troop_detail_stat_", "unit_technical_", "desc_",
    "combat_type", "combat_honor_", "fleet_evade_",
)
_TEXT_KEYS = ("initiation_go_btn", "metal", "crystal", "fuel_cells", "galaxy_pirate_base_field", "fleet_expedition_hours_label", "research_network_ascend", "wb_status_defeated", "fleet_preset_save", "fleet_preset_saved",
    "fleet_troops_title", "fleet_troops_berths", "fleet_troops_hint", "fleet_troops_train_cta", "fleet_arrival_at", "fleet_return_at", "fleet_expedition_daily_efficiency_label", "fleet_presets_title")

# Every classic page and where it lives in the 3D world. The page itself stays the classic one (same
# functions, same rules); static/v2/pages.js shows it as a window. Columns: group, key, endpoint, label
# text key, building it belongs to, url arguments, options ("window" = shell window, "shell" = with the
# classic header, "top" = leaves the 3D page, "blank" = new tab).
V2_GROUPS = ("command", "infrastructure", "military", "economy", "community", "utility")
V2_PAGES = (
    ("command", "overview", "overview", "nav_overview", "command_center", {}, {}),
    ("command", "empire", "empire_view", "nav_empire", "command_center", {}, {}),
    ("command", "galaxy", "galaxy_view", "nav_galaxy", "radar_array", {"view": "system"}, {}),
    ("command", "evolution", "planet_evolution_view", "nav_planet_evolution", "planet_core_nexus", {}, {}),
    ("command", "story", "story_view", "nav_story", "command_center", {}, {}),
    ("command", "initiation", "initiation_view", "nav_initiation", "command_center", {}, {}),
    ("command", "directives", "imperial_directives_view", "nav_imperial_directives", "command_center", {}, {}),
    ("command", "cockpit", "overview", "overview_command_title", "command_center", {}, {"shell": True}),
    ("infrastructure", "bld_resources", "buildings_view", "buildings_nav_tab_resources", "metal_mine", {"tab": "resources"}, {}),
    ("infrastructure", "bld_research", "buildings_view", "buildings_nav_tab_research", "research_lab", {"tab": "research"}, {}),
    ("infrastructure", "bld_military", "buildings_view", "buildings_nav_tab_military", "barracks", {"tab": "military"}, {}),
    ("infrastructure", "bld_infra", "buildings_view", "buildings_nav_tab_infrastructure", "nanofactory", {"tab": "infrastructure"}, {}),
    ("infrastructure", "stage", "buildings_view", "buildings_stage_label", "nanofactory", {"tab": "resources"}, {}),
    ("infrastructure", "research", "research_view", "nav_research", "research_lab", {}, {}),
    ("infrastructure", "techtree", "techtree_view", "nav_techtree", "research_lab", {}, {}),
    ("infrastructure", "skilltree", "skilltree_view", "nav_skilltree", "academy", {}, {}),
    ("military", "shipyard", "shipyard_view", "nav_shipyard", "orbital_shipyard", {}, {}),
    ("military", "fleet", "fleet_view", "nav_fleet", "orbital_shipyard", {}, {}),
    ("military", "logistics", "logistics_view", "nav_logistics", "orbital_shipyard", {}, {}),
    ("military", "defense", "defense_view", "nav_defense", "defense_factory", {}, {}),
    ("military", "simulator", "combat_simulator_view", "combat_simulator_title", "barracks", {}, {}),
    ("military", "world_boss", "world_boss_view", "nav_world_boss", "radar_array", {}, {}),
    ("economy", "trader", "trader_hub_view", "nav_trader_hub", "metal_storage", {}, {}),
    ("economy", "auction", "auction_house_view", "nav_auction_house", "crystal_storage", {}, {}),
    ("economy", "inventory", "inventory_view", "nav_inventory", "metal_storage", {}, {}),
    ("economy", "shop", "shop_view", "nav_shop", "nanofactory", {}, {}),
    ("economy", "pass", "premium_view", "nav_premium", "nanofactory", {}, {}),
    ("economy", "lottery", "space_lottery_view", "nav_space_lottery", "nanofactory", {}, {}),
    ("economy", "login_rewards", "login_rewards_view", "nav_login_rewards", "command_center", {}, {}),
    ("economy", "comeback", "comeback_view", "comeback_title", "command_center", {}, {}),
    ("economy", "vote", "vote_center_view", "nav_vote_center", "command_center", {}, {}),
    ("community", "messages", "messages_view", "nav_messages", "radar_array", {}, {}),
    ("community", "chat", "chat_popout_view", "chat_short", "radar_array", {}, {}),
    ("community", "alliance", "alliance_view", "nav_alliance", "academy", {}, {}),
    ("community", "politics", "galactic_politics_view", "nav_galactic_politics", "academy", {}, {}),
    ("community", "search", "search_view", "nav_search", "radar_array", {}, {}),
    ("community", "ranking", "ranking_view", "nav_ranking", "academy", {}, {}),
    ("community", "fame", "hall_of_fame_view", "nav_hall_of_fame", "academy", {}, {}),
    ("community", "records", "records_view", "nav_records", "academy", {}, {}),
    ("community", "chronicles", "chronicles_view", "nav_chronicles", "academy", {}, {}),
    ("community", "banned", "banned_players_view", "nav_banned_short", "barracks", {}, {}),
    ("community", "referrals", "referrals_view", "nav_referrals", "academy", {}, {}),
    ("community", "creator", "creator_dashboard_view", "creator_title", "academy", {}, {}),
    ("utility", "options", "options_view", "nav_options", "command_center", {}, {}),
    ("utility", "support", "options_view", "support_short", "command_center", {}, {"window": "support"}),
    ("utility", "tickets", "options_view", "nav_tickets", "command_center", {}, {"window": "my-tickets"}),
    ("utility", "codex", "options_view", "codex_short", "command_center", {}, {"window": "codex"}),
    ("utility", "rules", "options_view", "rules_short", "command_center", {}, {"window": "rules"}),
    ("utility", "imprint", "options_view", "imprint_short", "command_center", {}, {"window": "imprint"}),
    ("utility", "legal", "legal_view", "cookie_notice_privacy", "command_center", {}, {}),
    ("utility", "news", "news_view", "sidebar_version_title", "command_center", {}, {}),
    ("utility", "admin", "admin_panel", "nav_admin", "command_center", {}, {"admin": True}),
    ("utility", "logout", "logout", "nav_logout", "command_center", {}, {"top": True}),
)


def v2_world_mode() -> str:
    """``GC_V2_WORLD``: ``off`` (default) | ``test`` (only ``GC_V2_WORLD_USER_IDS``) | ``on``. Read per call."""
    raw = str(os.environ.get("GC_V2_WORLD", "off") or "off").strip().lower()
    if raw in ("1", "true", "yes", "on", "all"):
        return "on"
    if raw in ("test", "allowlist", "beta"):
        return "test"
    return "off"


def is_v2_world_enabled_for(player_id: int | None) -> bool:
    mode = v2_world_mode()
    if mode == "on":
        return True
    if mode != "test" or not player_id:
        return False
    raw = str(os.environ.get("GC_V2_WORLD_USER_IDS", "") or "").replace(";", ",")
    return str(int(player_id)) in {part.strip() for part in raw.split(",")}


def home_endpoint(player_id: int | None) -> str:
    """Where a signed-in player lands: the 3D world when it is on for them, else the classic overview."""
    return "v2_world_view" if player_id and is_v2_world_enabled_for(player_id) else "overview"


def _is_admin() -> bool:
    from .auth import get_current_user

    return bool((get_current_user() or {}).get("is_admin"))


def wants_classic_overview(player_id: int) -> bool:
    """False sends the request on to the 3D world. ``?classic=1`` is remembered until /v2 is opened again."""
    from flask import request, session

    if not is_v2_world_enabled_for(player_id):
        return True
    if request.args.get("classic"):
        session["v2_classic"] = True
    in_page = request.headers.get("X-PJAX") or request.headers.get("Sec-Fetch-Dest", "document") != "document"
    return bool(in_page or session.get("v2_classic"))


def world_target(endpoint: str) -> str | None:
    """Where an old page address leads with the 3D world on: ``""`` = the colony, ``"key"`` = a hall."""
    from flask import request, session

    player_id = session.get("user_id")
    if request.method != "GET" or not player_id or endpoint in ("logout", "legal_view", "chat_popout_view"):
        return None
    args = request.args.to_dict()
    key = next((row[1] for row in V2_PAGES if row[2] == endpoint and row[5].get("tab", "") == args.get("tab", "") and not row[6].get("window")), None)
    if key is None:  # e.g. /buildings without a tab
        key = next((row[1] for row in V2_PAGES if row[2] == endpoint and not args), None)
    # Links with their own target (a message, a system, a promo code) keep their page.
    if wants_classic_overview(int(player_id)) or key is None or set(args) - {"tab"}:
        return None
    if key == "admin" and not _is_admin():
        return None
    if key == "comeback":
        from .comeback_event import is_running_for

        return key if is_running_for(int(player_id)) else None
    return "" if key == "overview" else key


def build_v2_texts() -> Dict[str, str]:
    """Only the strings the page needs, in the player's language."""
    from .i18n import current_locale, get_locale_dict
    from .research import RESEARCH_TECHS

    exact = set(_TEXT_KEYS) | set(RESEARCH_TECHS)
    return {
        key: text
        for key, text in get_locale_dict(current_locale()).items()
        if key in exact or (key.startswith(_TEXT_PREFIXES) and not key.endswith("_desc"))
    }


def _page_name(text: Dict[str, str], label: str, key: str) -> str:
    name = text.get(label) or key
    return f"{text.get('nav_buildings', '')}: {name}" if key.startswith("bld_") else name


def build_v2_pages() -> Dict[str, Any]:
    """The classic pages as windows of the 3D world, labelled in the player's language."""
    from flask import url_for

    from .auth import get_current_user
    from .comeback_event import is_running_for
    from .i18n import current_locale, get_locale_dict
    from .titan_missions import is_titan_missions_enabled_for

    text = get_locale_dict(current_locale())
    admin = _is_admin()
    titans = is_titan_missions_enabled_for((get_current_user() or {}).get("id"))
    comeback = is_running_for((get_current_user() or {}).get("id"))
    return {
        "groups": [{"key": key, "name": text.get("nav_section_" + key) or key} for key in V2_GROUPS],
        "list": [
            {"group": group, "key": key, "name": _page_name(text, label, key), "home": home, "url": url_for(endpoint, **args), **options}
            for group, key, endpoint, label, home, args, options in V2_PAGES
            if (admin or not options.get("admin")) and (comeback or key != "comeback")
        ] + ([{"group": "military", "key": "hangar", "name": text.get("v2_titan_hangar") or "hangar", "home": "radar_array", "url": url_for("world_boss_view")}] if titans else []),
    }


def build_v2_duel(player_id: int) -> Dict[str, bool]:
    """Which parts of the fairness package this player sees."""
    from . import config

    return {
        "types": config.combat_types_enabled(),
        "honor": config.is_combat_honor_enabled_for(int(player_id)),
        "evade": config.is_fleet_evade_enabled_for(int(player_id)),
    }


def build_v2_levels(player_id: int, *, conn=None) -> Dict[int, Dict[str, int]]:
    """Building levels of all own planets, so a planet switch can show the right colony at once."""
    from .db import db

    own = conn is None
    conn = db() if own else conn
    try:
        rows = conn.execute(
            "SELECT b.* FROM planet_buildings b JOIN planets p ON p.id = b.planet_id WHERE p.player_id = ?;",
            (int(player_id),),
        ).fetchall()
    finally:
        if own:
            conn.close()
    out: Dict[int, Dict[str, int]] = {}
    for row in rows:
        data = dict(row)
        out[int(data.pop("planet_id"))] = {k: int(v or 0) for k, v in data.items() if isinstance(v, (int, type(None)))}
    return out


def build_v2_research(player_id: int) -> Dict[str, Any]:
    """Research cards for the lab. Read-only: due jobs are finished by the worker and the game-state poll."""
    from .research import get_research_status

    status = get_research_status(int(player_id), skip_finish=True)
    return {
        "techs": status.get("techs") or [],
        "jobs": status.get("mini_queue_jobs") or [],
        "summary": status.get("summary") or {},
    }
