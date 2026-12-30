"""GC-V2-WORLD-001: the data of every classic page for the 3D halls (``/api/v2/page/<key>``). Read-only.

Two sources and no rule of its own: the existing GET endpoints of the game, or the same loader the
classic page uses. Every ``*_key`` field gets a ``*_text`` neighbour in the player's language.
"""

from __future__ import annotations

from typing import Any, Callable, Dict

# hall -> GET endpoints it shows (path -> name in the answer). Query arguments are passed through.
V2_APIS: Dict[str, Dict[str, str]] = {
    "admin": {"/api/admin/players": "players", "/api/admin/support/tickets": "tickets", "/api/admin/world-boss": "boss", "/api/admin/health": "health"},
    "alliance": {"/api/alliance/state": "alliance"},
    "politics": {"/api/galactic-politics/state": "politics"},
    "auction": {"/api/auction-house/state": "auction"},
    "inventory": {"/api/inventory/state": "inventory", "/api/vault/state": "vault"},
    "shop": {"/api/shop/catalog": "shop", "/api/shop/cart": "cart"},
    "lottery": {"/api/space-lottery/state": "lottery"},
    "vote": {"/api/vote/center-state": "vote"},
    "referrals": {"/api/referrals/state": "referrals"},
    "directives": {"/api/imperial-directives/state": "directives"},
    "initiation": {"/api/initiation/state": "initiation"},
    "story": {"/api/story/state": "story"},
    "ranking": {"/api/ranking": "ranking"},
    "records": {"/api/records": "records"},
    "fame": {"/api/hall-of-fame": "fame"},
    "chronicles": {"/api/chronicles": "chronicles"},
    "news": {"/api/news": "news"},
    "messages": {"/api/messages": "messages"},
    "support": {"/api/support/tickets": "support"},
    "simulator": {"/api/combat-simulator/defaults": "defaults", "/api/combat-simulator/spy-reports": "spy"},
    "chat": {"/api/chat/bootstrap": "chat"},
    "fleet": {"/api/fleet/state": "fleet"},
    "logistics": {"/api/planets": "planets", "/api/logistics/relay/state": "relay"},
    "world_boss": {"/api/world-boss": "boss"},
    "search": {},
    "creator": {"/api/creator/overview": "creator"},
}


# Text prefixes a hall needs on top of the ones the page already has.
V2_ADMIN_TITLES = tuple(f"admin_{name}_title" for name in ("votes", "diplomacy", "pirates", "inactive_autoplay", "events", "planets", "lootboxes", "promos", "queues", "fleets", "balance", "chat", "migrations", "audit", "runtime", "perf", "server"))
V2_PAGE_TEXTS: Dict[str, tuple] = {
    "alliance": ("alliance_",),
    "politics": ("gd_", "gdp_"),
    "auction": ("auction_",),
    "inventory": ("inv_", "inventory_", "cb_", "timekeeper_", "vault_"),
    "shop": ("shop_", "bp_season_name", "bp_season_ends", "inv_amount_label", "comeback_sale", "playercard_name_style", "legal_ack_", "legal_tab_", "legal_shop_"),
    "lottery": ("sl_",),
    "vote": ("vote_",),
    "referrals": ("referral_",),
    "directives": ("imperial_directives_",),
    "initiation": ("initiation_",),
    "story": ("story_",),
    "ranking": ("ranking_",),
    "records": ("records_", "ranking_rank"),
    "fame": ("hof_",),
    "chronicles": ("chronicles_", "hof_stat_loot_short"),
    "news": ("news_",),
    "messages": ("messages_", "messages.error_", "messages.select", "messages.bulk_read", "messages.archive", "msg_", "gd_results_"),
    "support": ("support_",),
    "tickets": ("support_",),
    "simulator": ("combat_sim", "combat_field"),
    "creator": ("creator_",),
    "empire": ("empire_",),
    "trader": ("trader_", "exchange_", "scrapyard_", "collector_", "fuel_"),
    "login_rewards": ("login_reward",),
    "comeback": ("comeback_",),
    "pass": ("bp_", "playercard_aura_", "playercard_badge_bp_", "playercard_theme_", "playercard_flair_", "login_rewards_tk"),
    "skilltree": ("commander_", "skilltree_", "nodebuster_", "mine_"),
    "evolution": ("pe_", "trait_", "spec_"),
    "techtree": ("techtree_", "pe_", "effect_"),
    "banned": ("banned_",),
    "options": ("options_", "mail_updates_", "overview_planet_", "planet_", "discord_unlink"),
    "admin": ("admin_group_", "admin_btn_", "admin_label_", "admin_resources_", "admin_support_", "admin_messages_", "admin_hub_", "options_mail_updates_unavailable", "admin_wb_", "admin_online_", "admin_player", "admin_health_", "admin_search_",
              "admin_events_", "admin_votes_", "admin_fleet", "admin_perf_", "server_event_preset_", "fleet_mission_") + V2_ADMIN_TITLES,
    "cockpit": ("overview_", "wb_", "titan_mission_", "nav_live_events", "network_universe", "options_p"),
    "stage": ("buildings_stage_", "buildings_nav_tab_"),
    "codex": ("codex_band", "codex_topic_", "codex_title", "codex_faq_title", "codex_locked"),
    "chat": ("chat_", "admin_chat_"),
    "search": ("search_",),
    "profile": ("playercard_",),
    "logistics": ("logistics_",),
    "world_boss": ("wb_", "overview_companion", "titan_mission_", "inv_container_"),
    "fleet": ("fleet_",),
    "hangar": ("titan_", "wb_boss_", "fleet_ship_"),
}


def _techtree(uid: int, conn: Any) -> Dict[str, Any]:
    from .techtree import get_techtree_page_context

    return {"techtree": {"sections": get_techtree_page_context(user_id=uid).get("sections") or []}}


def _empire(uid: int, conn: Any) -> Dict[str, Any]:
    from .empire_page import build_empire_context

    return {"empire": build_empire_context(uid, conn=conn, sync_resources=False)}


def _trader(uid: int, conn: Any) -> Dict[str, Any]:
    from .collector_exchange import build_collector_exchange_payload, collector_schema_ready
    from .exchange import exchange_schema_ready, get_exchange_status
    from .planet_evolution.repository import get_context_planet
    from .scrapyard import scrapyard_status

    planet = get_context_planet(uid, conn=conn)
    have = {key: int(planet[key] or 0) for key in ("metal", "crystal", "fuel_cells")}
    return {
        "exchange": get_exchange_status(player_id=uid, planet_id=int(planet["id"]), conn=conn, **have) if exchange_schema_ready(conn) else {},
        "scrapyard": scrapyard_status(uid, int(planet["id"]), conn=conn),
        "collector": build_collector_exchange_payload(uid, conn=conn) if collector_schema_ready(conn) else {"ready": False},
    }


def _login_rewards(uid: int, conn: Any) -> Dict[str, Any]:
    from .login_rewards import serialize_for_client

    return {"login": serialize_for_client(uid, conn=conn, include_calendar=True)}


def _comeback(uid: int, conn: Any) -> Dict[str, Any]:
    from .comeback_event import build_state

    return build_state(uid, conn=conn)


def _pass(uid: int, conn: Any) -> Dict[str, Any]:
    from .battle_pass import serialize_for_client

    return {"pass": serialize_for_client(uid, conn=conn, include_tracks=True)}


def _skilltree(uid: int, conn: Any) -> Dict[str, Any]:
    from .commander_classes import get_skilltree_page_context

    return get_skilltree_page_context(uid, conn=conn)


def _evolution(uid: int, conn: Any) -> Dict[str, Any]:
    from .planet_evolution.repository import get_active_planet_id
    from .planet_evolution.service import get_planet_state_payload

    from .planet_evolution.ascension import check_ascension_requirements

    planet_id = get_active_planet_id(uid, conn=conn)
    state = get_planet_state_payload(planet_id, player_id=uid, conn=conn, ssr_boot=True)
    cards = ((state.get("dashboard") or {}).get("ascension_ux") or {}).get("ascensions") or []
    for card in cards:  # the room says what is still missing instead of only "locked"
        if not card.get("completed"):
            card["missing"] = check_ascension_requirements(planet_id, card["ascension_key"], conn)[1]
    return {"evolution": state}


def _profile(uid: int) -> Dict[str, Any]:
    from flask import request

    from . import playercard as cards

    card, _err = cards.build_public_card(request.args.get("player", uid, type=int), viewer_id=uid)
    out: Dict[str, Any] = {"card": card or {}}
    if card and card.get("is_self"):  # only what this player has unlocked may be offered for editing
        out["unlocked"] = {
            "theme": cards.list_unlocked_themes(uid),
            "aura_key": cards.list_unlocked_auras(uid),
            "title_flair": cards.list_unlocked_title_flairs(uid),
            "name_style": cards.list_unlocked_name_styles(uid),
        }
    return out


def _cockpit(uid: int, conn: Any) -> Dict[str, Any]:
    from flask import current_app, url_for

    from .overview_page import build_overview_live_events, build_planet_meta
    from .planet_evolution.repository import get_context_planet
    from .titan_missions import is_titan_missions_enabled_for
    from .world_boss_companions import build_overview_companions

    env = current_app.jinja_env.globals
    here, authority = env.get("GC_NETWORK_UNIVERSE_KEY"), env.get("GC_NETWORK_AUTHORITY_KEY")
    universes = []
    for row in env.get("GC_NETWORK_UNIVERSES") or []:  # same ways in as the classic universe switcher
        if not env.get("GC_NETWORK_ENABLED") or not row.get("open"):
            continue
        if row.get("current"):
            url = ""
        elif row.get("authority"):
            url = f"{row['url']}/overview"
        elif here == authority:
            url = url_for("network_universe_enter", target_key=row["key"])
        else:
            url = f"{env.get('GC_NETWORK_AUTHORITY_URL')}/network/universe/{row['key']}/enter"
        universes.append({"key": row["key"], "label": row["label"], "url": url})
    row = conn.execute("SELECT name FROM players WHERE id = ?;", (int(uid),)).fetchone()
    return {
        "commander": str(row["name"] if row else ""),
        "planet": build_planet_meta(dict(get_context_planet(uid, conn=conn)), conn=conn),
        "companions": build_overview_companions(uid, conn=conn),
        "titans_on": is_titan_missions_enabled_for(uid),
        "live": build_overview_live_events(user_id=uid, conn=conn),
        "universes": universes if len(universes) > 1 else [],
    }


def _stage(uid: int, conn: Any) -> Dict[str, Any]:
    from .buildings import resolve_stage_layout
    from .planet_evolution.repository import get_active_planet_id

    planet_id = int(get_active_planet_id(uid, conn=conn) or 0)
    return {"planet_id": planet_id, "layout": resolve_stage_layout(planet_id, conn=conn)}


def _banned() -> Dict[str, Any]:
    from .admin import get_public_ban_list

    return {"banned": get_public_ban_list()}


def _options(uid: int) -> Dict[str, Any]:
    from .discord_auth import discord_link_snapshot
    from .options import get_options_snapshot

    return {"options": get_options_snapshot(uid), "discord": discord_link_snapshot(uid)}


def _codex(uid: int, conn: Any) -> Dict[str, Any]:
    from .codex import codex_for_game_state

    keep = ("codex_id", "title", "summary", "sections", "locked", "teaser", "unlock_label", "preview")
    articles = codex_for_game_state(uid, conn=conn).get("articles") or {}
    return {"articles": [{k: a.get(k) for k in keep} for a in articles.values()]}  # no text keys: locked ones stay secret


def _papers(sections: Any) -> list:
    return [{"title_key": s["title_key"], "body_key": s["body_key"]} for s in sections]


def _rules(uid: int, conn: Any) -> Dict[str, Any]:
    from .game_rules_panel import RULES_PANEL_FAQ, RULES_PANEL_SECTIONS

    faq = [{"title_key": f["q_key"], "body_key": f["a_key"]} for f in RULES_PANEL_FAQ]
    return {"docs": [{"tab_key": "rules_short", "sections": _papers(RULES_PANEL_SECTIONS)}, {"tab_key": "rules_panel_faq_title", "sections": faq}]}


def _legal(uid: int, conn: Any) -> Dict[str, Any]:
    from .legal_panel import LEGAL_DOCS

    return {"docs": [{"tab_key": doc["tab_key"], "sections": _papers(doc["sections"])} for doc in LEGAL_DOCS]}


def _hangar(uid: int, conn: Any) -> Dict[str, Any]:
    from .titan_missions import build_state

    return build_state(uid, conn=conn)


V2_LOADERS: Dict[str, Callable[[int, Any], Dict[str, Any]]] = {
    "hangar": _hangar,
    "cockpit": _cockpit,
    "stage": _stage,
    "empire": _empire,
    "trader": _trader,
    "login_rewards": _login_rewards,
    "comeback": _comeback,
    "pass": _pass,
    "skilltree": _skilltree,
    "codex": _codex,
    "rules": _rules,
    "legal": _legal,
    "imprint": _legal,
    "evolution": _evolution,
    "techtree": _techtree,
}


def with_texts(value: Any, text: Dict[str, str]) -> Any:
    if isinstance(value, dict):
        out = {str(k): with_texts(v, text) for k, v in value.items()}
        for key, item in value.items():
            if isinstance(item, str) and str(key).endswith("_key") and item in text:
                out[str(key)[:-4] + "_text"] = text[item]
        return out
    if isinstance(value, (list, tuple, set)):
        return [with_texts(item, text) for item in value]
    return value


def v2_page_texts(key: str) -> Dict[str, str]:
    from .i18n import current_locale, get_locale_dict

    prefixes = V2_PAGE_TEXTS.get(key)
    return {k: v for k, v in get_locale_dict(current_locale()).items() if k.startswith(prefixes)} if prefixes else {}


def note_v2_visit(key: str, user_id: int) -> bool:
    """Opening a place in the 3D world counts for the starter goals exactly like opening its classic page."""
    import logging

    from flask import url_for

    from .db import begin_write_transaction, commit, db, rollback
    from .initiation.pages import resolve_page_key
    from .initiation.progress import load_row, record_page_visit
    from .v2_world import V2_PAGES

    entry = next((page for page in V2_PAGES if page[1] == key), None)
    page = resolve_page_key(path=url_for(entry[2], **entry[5]).split("?")[0]) if entry else None
    if not page:
        return False
    conn = db()
    try:
        row = load_row(int(user_id), conn=conn)
        if row and str(row.get("status") or "") != "active":
            return False  # all starter goals are done: nothing to write
        begin_write_transaction(conn)
        result = record_page_visit(int(user_id), page, conn=conn)
        commit(conn)
        return bool(result.get("completed"))
    except Exception:
        rollback(conn)
        logging.getLogger(__name__).exception("v2 visit not recorded user_id=%s page=%s", user_id, page)
        return False
    finally:
        conn.close()


def _picture_drops(inventory: Dict[str, Any]) -> None:
    """What a container can hold is shown with the same pictures as the items themselves, not with emojis."""
    from .inventory_catalog import ITEM_CATALOG

    for box in inventory.get("loot_drops") or []:
        for drop in box.get("drops") or []:
            image = (ITEM_CATALOG.get(str(drop.get("reward_key") or "")) or {}).get("image")
            if image:
                drop["image"] = image


def load_v2_page(key: str, user_id: int) -> Dict[str, Any] | None:
    import time

    from flask import current_app, session

    from .db import begin_write_transaction, db, rollback
    from .i18n import current_locale, get_locale_dict

    out: Dict[str, Any] = {}
    key = "support" if key == "tickets" else key
    if key in V2_APIS:
        adapter = current_app.url_map.bind("")
        for path, name in V2_APIS[key].items():
            endpoint, args = adapter.match(path, method="GET")
            response = current_app.make_response(current_app.view_functions[endpoint](**args))
            if key == "admin" and response.status_code == 403:
                return None
            out[name] = response.get_json(silent=True) or {}
        if key == "shop":  # the code from a promo link, also while the cart is still empty
            sticky = session.get("shop_promo_code") or {}
            alive = isinstance(sticky, dict) and float(sticky.get("expires_at") or 0) >= time.time()
            out["promo"] = str(sticky.get("code") or "") if alive else ""
        if key == "news":  # the entries are all in the timeline again
            out["news"].pop("entries", None)
        if key == "inventory":  # every single roll of finished battles: hundreds of KB that no hall shows
            arena = out["inventory"].get("case_battles") or {}
            for battle in [arena.get("active"), *(arena.get("lobby") or []), *(arena.get("mine") or [])]:
                if isinstance(battle, dict):
                    battle.pop("rolls", None)
            _picture_drops(out["inventory"].get("inventory") or {})
    elif key == "banned":
        out = _banned()  # opens its own connection
    elif key == "profile":
        out = _profile(int(user_id))
    elif key == "options":
        out = _options(int(user_id))  # repairs account flags on its own connection, as the classic page does
    elif key in V2_LOADERS:
        conn = db()
        try:
            begin_write_transaction(conn)  # some classic loaders create missing rows; a read must not keep them
            out = V2_LOADERS[key](int(user_id), conn)
        finally:
            rollback(conn)
            conn.close()
    else:
        return None
    return with_texts(out, get_locale_dict(current_locale()))
