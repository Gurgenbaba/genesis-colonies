"""GC-V2-WORLD-001 - the 3D world page: flag isolation, page data, client/server key contract."""

from __future__ import annotations

import json
import math
import re
import time
import shutil
import subprocess
import sys
import os
from pathlib import Path

import pytest

import game.db as dbmod
import game.models as models

ROOT = Path(__file__).resolve().parent.parent
V2 = ROOT / "static" / "v2"


@pytest.fixture(scope="module")
def template_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("gc_v2_template") / "template.db"
    env = {**os.environ, "GC_DB_PATH": str(path), "GC_SKIP_MIGRATION_CHECK": "1"}
    result = subprocess.run([sys.executable, str(ROOT / "migrate.py")], cwd=str(ROOT), capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr or result.stdout
    return path


@pytest.fixture()
def client(template_db, tmp_path, monkeypatch):
    db_file = tmp_path / "v2.db"
    shutil.copy(template_db, db_file)
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("GC_DB_PATH", str(db_file))
    monkeypatch.setattr(dbmod, "DB_PATH", db_file)
    monkeypatch.setattr(models, "DB_PATH", db_file)
    monkeypatch.delenv("GC_V2_WORLD", raising=False)
    monkeypatch.delenv("GC_V2_WORLD_USER_IDS", raising=False)
    models.init_db()
    ok, err, info = models.create_user("v2_user", "secret123")
    assert ok, err
    from app import app as flask_app

    c = flask_app.test_client()
    with c.session_transaction() as sess:
        sess["user_id"] = int(info["id"])
        sess["username"] = "v2_user"
    c.uid = int(info["id"])
    return c


def test_flag_is_off_by_default(client):
    assert client.get("/v2").status_code == 404
    assert client.get("/api/v2/research").status_code == 404


def test_test_mode_is_an_allow_list(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "test")
    assert client.get("/v2").status_code == 404
    monkeypatch.setenv("GC_V2_WORLD_USER_IDS", f"999999; {client.uid}")
    assert client.get("/v2").status_code == 200


def test_page_carries_texts_and_token(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    html = client.get("/v2").get_data(as_text=True)
    boot = json.loads(re.search(r'<script id="gc-v2" type="application/json">(.*?)</script>', html, re.S).group(1))
    assert boot["csrf"]
    from game.research import RESEARCH_TECHS

    for key in ("building_metal_mine", "fleet_ship_falcon_interceptor", "defense_flak_array", "troop_militia", "v2_upgrade", *RESEARCH_TECHS):
        assert boot["text"].get(key), key


def test_page_starts_the_opening_tasks_without_the_classic_shell(client, monkeypatch):
    """The shell built rank, HUD, codex and news for a page that shows none of it, but it also started the tasks."""
    import game.universe_news as news
    from game.db import db

    monkeypatch.setenv("GC_V2_WORLD", "on")

    seen = []
    monkeypatch.setattr(news, "sidebar_release_nav", lambda *a, **k: seen.append("news") or {})
    monkeypatch.setattr(news, "get_banner_entry", lambda *a, **k: seen.append("banner"))
    conn = db()
    conn.execute("DELETE FROM player_initiation;")
    conn.commit()
    conn.close()
    assert client.get("/v2").status_code == 200
    assert seen == []
    conn = db()
    try:
        assert conn.execute("SELECT COUNT(*) AS n FROM player_initiation;").fetchone()["n"] == 1
    finally:
        conn.close()


def test_inventory_hall_leaves_out_the_rolls_of_old_battles(client, monkeypatch):
    import game.case_battles as cb

    monkeypatch.setenv("GC_V2_WORLD", "on")
    battle = {"id": 5, "status": "finished", "mode": "standard", "players": [], "rolls": [{"x": "y" * 1000}] * 50}
    monkeypatch.setattr(cb, "case_battles_schema_ready", lambda conn: True)
    monkeypatch.setattr(cb, "list_my_battles", lambda *a, **k: [dict(battle)])
    answer = client.get("/api/v2/page/inventory")
    mine = answer.get_json()["data"]["inventory"]["case_battles"]["mine"]
    assert [b["id"] for b in mine] == [5] and "rolls" not in mine[0]
    halls = "".join(p.read_text(encoding="utf-8") for p in V2.glob("*.js"))
    assert ".rolls" not in halls  # a hall that shows them has to load them


def test_page_has_exactly_one_state_poller(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    html = client.get("/v2").get_data(as_text=True)
    assert "main.js" not in html and html.count("v2/live.js") == 1
    others = [p for p in (ROOT / "templates").rglob("*.html") if p.name != "v2_world.html"]
    assert not [p.name for p in others if "v2/live.js" in p.read_text(encoding="utf-8")]


def test_research_endpoint_is_read_only(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    body = client.get("/api/v2/research").get_json()
    from game.research import RESEARCH_TECHS

    assert body["ok"] and {t["key"] for t in body["techs"]} == set(RESEARCH_TECHS)
    assert body["jobs"] == []


def test_every_building_and_ship_has_a_model():
    from game.buildings import BASE_COST
    from game.fleet_defs import SHIPS

    src = (V2 / "models.js").read_text(encoding="utf-8")
    for key in BASE_COST:
        assert re.search(rf"\b{key}\b", src), f"no 3D model for building {key}"
    missing = {key for key in SHIPS if not re.search(rf"\b{key}\b", src)}
    assert not missing, missing


def _pack(name):
    import gzip

    return gzip.decompress((V2 / "meshes" / f"{name}.bin").read_bytes())


def test_mesh_packs_hold_every_ship_and_building():
    from game.buildings import BASE_COST
    from game.fleet_defs import SHIPS

    ships, city = _pack("ships"), _pack("city")
    assert not {k for k in SHIPS if f'"{k}"'.encode() not in ships}
    assert not {k for k in BASE_COST if f'"{k}"'.encode() not in city}


def test_mesh_packs_stay_light():
    packs = {p.stem: p.stat().st_size for p in (V2 / "meshes").glob("*.bin")}
    titans = {k: v for k, v in packs.items() if k.startswith("titan_")}
    assert sum(packs[k] for k in ("ships", "city", "deck")) < 2_500_000
    # Everything the halls show comes later, only when a room asks for it.
    assert set(packs) - set(titans) == {"ships", "city", "deck", "gear", "loot"} and packs["gear"] + packs["loot"] < 2_000_000
    page = (ROOT / "templates" / "v2_world.html").read_text(encoding="utf-8")
    assert "gear.bin" not in page.split("GC_V2_PACKS")[0] and "loot.bin" not in page.split("GC_V2_PACKS")[0]
    # Titans are fetched one at a time, only when one is on screen.
    assert titans and max(titans.values()) < 600_000
    assert "titan_" not in (ROOT / "templates" / "v2_world.html").read_text(encoding="utf-8").split("GC_V2_TITANS")[0]


def test_every_flat_picture_has_a_model():
    """Halls and rooms show models, not pictures: a new picture in one of these folders needs one too."""
    src = (V2 / "gear.js").read_text(encoding="utf-8")
    table = src[src.index("const MAP"):src.index("const LOOT")]
    names = b"".join(_pack(k) for k in ("gear", "loot"))
    folders = {"research": 12, "defense": 7, "troops": 3, "evo": 7, "collectibles": 13, "badges": 11, "lootboxes": 10, "classes": 5}
    for folder, least in folders.items():
        stems = {re.sub(r"-(sm|md|lg)$", "", p.stem) for p in (ROOT / "static" / "img" / folder).glob("*.webp")}
        stems = {k for k in stems if not k.startswith("_")}
        assert len(stems) >= least, folder
        missing = {k for k in stems if not re.search(rf"[ {{']{re.escape(k)}'?:", table) and f'"{k}"'.encode() not in names}
        assert not missing, (folder, missing)
    ships, city = _pack("ships"), _pack("city")
    for value in set(re.findall(r": '([#@!]?\w+)'", table)):
        pack = {"#": ships, "@": city}.get(value[0], names)
        if value[0] != "!":
            assert f'"{value.lstrip("#@")}"'.encode() in pack, value


def test_trees_draw_real_requirements(client, monkeypatch):
    src = (V2 / "decks.js").read_text(encoding="utf-8")
    assert "locked_choices" in src and "planet_research_any" in src
    from game.planet_evolution import planet_research

    assert '"requirements": cfg.get("requirements") or {}' in Path(planet_research.__file__).read_text(encoding="utf-8")


def test_high_quality_stays_light_on_graphics_memory():
    core, world = ((V2 / f"{name}.js").read_text(encoding="utf-8") for name in ("core", "world"))
    assert "mapSize.setScalar(Q.by(1536, 1536, 2048))" in world and "!fit(c.sun, true)" in world
    assert "R11F_G11F_B10F" in core and "wide = { type: T.HalfFloatType, format: T.RGBAFormat }" in core, "the old colour format stays as fallback"
    assert "if(h>=sea&&g>-.45)" in core


def test_a_newer_room_replaces_a_change_still_running():
    world = (V2 / "world.js").read_text(encoding="utf-8")
    hall = world[world.index("hall(spec, done) {"):world.index("}, blur()")]
    assert "const soft = view === 'hall' && !trans &&" in hall and "if (soft) return make();" in hall


def test_tech_tree_never_shows_a_level_above_its_maximum():
    from game.techtree import _build_building_items, _build_research_items

    levels = {"research_lab": 100, "metal_mine": 700, "command_center": 12, "orbital_shipyard": 50}
    research = {row["key"]: row for row in _build_research_items(levels, {"buildtime_tech": 115, "interstellar_expansion": 3})}
    assert research["buildtime_tech"]["level"] == 115 and research["buildtime_tech"]["level_cap"] is None
    assert research["interstellar_expansion"]["level_cap"] == 6
    beyond = {row["key"]: row for row in _build_research_items(levels, {"interstellar_expansion": 50})}
    assert beyond["interstellar_expansion"]["level_cap"] is None
    houses = {row["key"]: row for row in _build_building_items(levels, {})}
    assert houses["metal_mine"]["level_cap"] is None
    assert houses["command_center"]["level_cap"] >= 12
    assert all(row["level_cap"] is None or row["level"] <= row["level_cap"] for row in [*research.values(), *houses.values()])


def test_weak_machines_get_a_lighter_world():
    core, world = ((V2 / f"{k}.js").read_text(encoding="utf-8") for k in ("core", "world"))
    page = (V2 / "pages.js").read_text(encoding="utf-8")
    assert "swiftshader" in core and "gc_v2_quality" in core and "gc_v2_drop" in core
    assert "Q.by(0, 2, 4)" in world and "Q.by(1536, 1536, 2048)" in world
    assert "lowQ" not in world and "gc_v2_tiny', null" in core
    assert all(f"'{k}'" in page for k in ("auto", "high", "mid", "low"))


def test_every_titan_has_its_own_body_and_only_the_leviathan_has_wings():
    keys = {p.stem for p in (ROOT / "static" / "img" / "bosses").glob("*.webp") if not p.stem.startswith("_")}
    assert keys == {"ancient_leviathan", "planet_eater", "rogue_ai_nexus", "void_titan"}
    src, page = (V2 / "titans.js").read_text(encoding="utf-8"), (ROOT / "templates" / "v2_world.html").read_text(encoding="utf-8")
    for key in keys:
        pack = _pack(f"titan_{key}_2")
        assert f'"{key}"'.encode() in pack and f"{key}(p, t, a" in src and key in page
        assert (b'"wingL"' in pack) == (key == "ancient_leviathan")


def test_every_classic_page_is_reachable_from_the_world():
    """The classic menus are the yardstick: whatever they link must have a window in the 3D world."""
    from game.v2_world import V2_PAGES

    files = ["sidebar", "sidebar_right", "sidebar_system_mobile", "sidebar_utility_mobile", "bottom_utility_bar", "header_icon_rail"]
    src = "".join((ROOT / "templates" / "partials" / f"{name}.html").read_text(encoding="utf-8") for name in files)
    linked = set(re.findall(r"url_for\(\s*'([a-z_]+)'", src)) - {"static", "admin_panel"}
    windows = set(re.findall(r'data-special-open-window="([a-z-]+)"', src)) - {"chat"}
    assert len(linked) > 20 and not linked - {page[2] for page in V2_PAGES}
    assert not windows - {page[6].get("window") for page in V2_PAGES}


def test_every_window_answers_and_is_named(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    from game.buildings import BASE_COST

    html = client.get("/v2").get_data(as_text=True)
    pages = json.loads(re.search(r'<script id="gc-v2" type="application/json">(.*?)</script>', html, re.S).group(1))["pages"]
    assert len({p["key"] for p in pages["list"]}) == len(pages["list"])
    for page in pages["list"]:
        assert page["name"] and page["name"] != page["key"] and page["home"] in BASE_COST, page
        if not page.get("top"):
            response = client.get(page["url"], follow_redirects=True)
            assert response.status_code == 200 and response.headers.get("X-Frame-Options", "SAMEORIGIN") == "SAMEORIGIN", page["url"]


def _hall_keys() -> set:
    from game.v2_pages import V2_APIS, V2_LOADERS

    return {*V2_APIS, *V2_LOADERS}


def test_hall_data_needs_login_and_flag(client, monkeypatch):
    assert client.get("/api/v2/page/ranking").status_code == 404
    monkeypatch.setenv("GC_V2_WORLD", "on")
    assert client.get("/api/v2/page/ranking").status_code == 200
    assert client.get("/api/v2/page/nope").status_code == 404
    with client.session_transaction() as sess:
        sess.clear()
    assert client.get("/api/v2/page/ranking").status_code in (302, 401)


def test_every_hall_gets_its_data(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    for key in sorted(_hall_keys() | {"options", "banned", "profile", "tickets", "imprint"}):
        response = client.get(f"/api/v2/page/{key}")
        assert response.status_code == (404 if key == "admin" else 200) and (key == "admin" or response.get_json()["ok"]), key


def test_every_page_is_a_hall_or_a_room():
    """No page may silently fall back to the classic tables."""
    from game.v2_world import V2_PAGES

    decks = (V2 / "decks.js").read_text(encoding="utf-8")
    native = re.search(r"const NATIVE = \{(.*?)\};", (V2 / "live.js").read_text(encoding="utf-8"), re.S).group(1)
    halls = set(re.findall(r"\b([a-z_]+): \{ scene:", decks)) | set(re.findall(r"DEF\.([a-z_]+) = ", decks))
    keys = {page[1] for page in V2_PAGES if not page[6].get("top")}
    assert keys - halls - set(re.findall(r"(\w+): \(\) =>", native)) == set()


def test_locked_codex_articles_stay_secret(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    articles = client.get("/api/v2/page/codex").get_json()["data"]["articles"]
    locked = [a for a in articles if a.get("locked")]
    assert len(articles) > 10 and not [a for a in locked if a.get("sections") or a.get("summary")]


def test_only_the_own_profile_offers_unlocks(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    ok, err, info = models.create_user("v2_other", "secret123")
    assert ok, err
    assert "cyan" in client.get("/api/v2/page/profile").get_json()["data"]["unlocked"]["theme"]
    assert "unlocked" not in client.get(f"/api/v2/page/profile?player={info['id']}").get_json()["data"]


def test_every_text_the_client_uses_exists_in_all_locales():
    used = set()
    for name in ("live.js", "decks.js", "pages.js", "voice.js"):
        used |= set(re.findall(r"'(v2_[a-z0-9_]+[a-z0-9])'", (V2 / name).read_text(encoding="utf-8")))
    used |= set(re.findall(r"T\('(v2_[a-z0-9_]+)'\)", (ROOT / "templates" / "v2_world.html").read_text(encoding="utf-8")))
    assert len(used) > 20
    for path in sorted((ROOT / "locales").glob("*.json")):
        texts = json.loads(path.read_text(encoding="utf-8"))
        assert not {key for key in used if not texts.get(key)}, path.name


# ---------- Before the login: start page, forms and account pages in the 3D scene ----------
GATE_PAGES = ("/login", "/register", "/forgot-password", "/reset-password/nope", "/verify-email/nope", "/legal/terms")


def _guest(client):
    with client.session_transaction() as sess:
        sess.clear()
    return client


def test_signed_out_pages_stay_classic_while_the_world_is_not_on(client, monkeypatch):
    c = _guest(client)
    for mode in ("off", "test"):
        monkeypatch.setenv("GC_V2_WORLD", mode)
        for url in ("/", *GATE_PAGES):
            html = c.get(url).get_data(as_text=True)
            assert "v2/gate" not in html, (mode, url)


def test_start_page_flies_and_keeps_every_way_in(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    c = _guest(client)
    html = c.get("/").get_data(as_text=True)
    assert "v2/gate-start.js" in html and "landing_" not in html
    for doc in ("imprint", "privacy", "terms", "withdrawal"):
        assert f"/legal/{doc}" in html
    keys = re.findall(r"data-world=\"(\w+)\"", html)

    assert len(keys) >= 1 and html.count("data-warp") >= 3
    shots = set(re.findall(r'data-shot="(\w+)"', html)) - {"colony"}
    gate = (V2 / "gate.js").read_text(encoding="utf-8")
    assert shots and all(re.search(rf"\b{shot}: \[\[", gate) for shot in shots)


def test_forms_keep_their_fields_in_the_scene(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    c = _guest(client)
    fields = {
        "/login": ("username", "password", "csrf_token"),
        "/register": ("username", "email", "password", "password2", "referral_code", "age_ok", "legal_ack", "mail_updates", "csrf_token"),
        "/forgot-password": ("email", "csrf_token"),
    }
    for url in GATE_PAGES:
        res = c.get(url)
        html = res.get_data(as_text=True)
        assert res.status_code == 200 and "v2/gate-ui.js" in html, url
        for name in fields.get(url, ()):
            assert f'name="{name}"' in html, (url, name)


def test_login_lands_in_the_world_only_when_it_is_on(client, monkeypatch):
    for mode, target in (("on", "/v2"), ("off", "/overview")):
        monkeypatch.setenv("GC_V2_WORLD", mode)
        c = _guest(client)
        token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', c.get("/login").get_data(as_text=True))
        res = c.post("/login", data={"username": "v2_user", "password": "secret123", "csrf_token": token[1] if token else ""})
        assert res.status_code == 302 and res.headers["Location"].endswith(target), mode
        assert c.get("/").headers["Location"].endswith(target)


def test_checkout_asks_for_both_confirmations():
    text = (V2 / "decks.js").read_text(encoding="utf-8")
    pay = text[text.index("async function pay("):text.index("function till(")]
    assert pay.index("!f.agb || !f.digital") < pay.index("/api/shop/checkout")
    assert "/legal/withdrawal" in text and "/legal/terms" in text


# ---------- The last classic-only functions ----------
def _hall(client, key):
    return client.get(f"/api/v2/page/{key}").get_json()["data"]


def test_stage_layout_round_trip(client, monkeypatch):
    """What is dragged on the 3D stage is the same stored layout the classic page shows."""
    from game.buildings import BASE_COST

    monkeypatch.setenv("GC_V2_WORLD", "on")
    before = _hall(client, "stage")["layout"]
    assert set(before) <= set(BASE_COST) and len(before) > 15
    body = {"positions": [{"building_key": "metal_mine", "left_pct": 61, "top_pct": 22}]}
    assert client.post("/api/buildings/stage-layout", json=body).get_json()["ok"]
    moved = _hall(client, "stage")["layout"]
    assert (moved["metal_mine"]["left_pct"], moved["metal_mine"]["top_pct"]) == (61.0, 22.0)
    assert moved["solar_plant"] == before["solar_plant"]
    assert client.post("/api/buildings/stage-layout", json={"reset": True}).get_json()["ok"]
    assert _hall(client, "stage")["layout"] == before


def test_cockpit_and_options_carry_the_header_functions(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    cockpit = _hall(client, "cockpit")
    assert cockpit["commander"] and cockpit["planet"]["relocation"]["can_start"] in (True, False)
    assert len(cockpit["companions"]["slots"]) == 4 and isinstance(cockpit["live"], list)
    discord = _hall(client, "options")["discord"]
    assert discord["discord_linked"] is False and "discord_unlink_requires_password" in discord


def test_promo_link_lands_in_the_shop_hall_only_when_the_world_is_on(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "off")
    assert client.get("/shop?promo=NOVA").status_code == 200
    monkeypatch.setenv("GC_V2_WORLD", "on")
    response = client.get("/shop?promo=NOVA")
    assert response.status_code == 302 and response.headers["Location"].endswith("/v2#shop")
    with client.session_transaction() as sess:
        assert sess["shop_promo_code"]["code"] == "NOVA"
    assert client.get("/api/v2/page/shop").get_json()["data"]["promo"] == "NOVA"
    assert client.get("/shop?cancelled=1").headers["Location"].endswith("/v2#shop/cart")
    assert client.get("/shop").headers["Location"].endswith("/v2#shop")  # the classic page stays reachable
    assert client.get("/shop?promo=NOVA", headers={"Sec-Fetch-Dest": "iframe"}).status_code == 200


def test_templates_saved_in_the_world_can_be_bulk_launched():
    """A bulk launch needs mission and target; both ways of saving must send them."""
    for name in ("decks.js", "live.js"):
        js = (V2 / name).read_text(encoding="utf-8")
        call = js[js.index("'/api/fleet/presets',"):][:900]
        assert all(key in call for key in ("mission_type", "target_galaxy", "target_system", "target_position", "speed_percent", "resources")), name


def test_world_input_starts_without_the_halls_script(client, monkeypatch):
    """Landing and login load world.js without halls.js, so start-up must not touch Halls unguarded."""
    monkeypatch.setenv("GC_V2_WORLD", "on")
    with client.session_transaction() as sess:
        sess.clear()
    html = client.get("/login").get_data(as_text=True)
    assert "v2/world.js" in html and "v2/halls.js" not in html
    world = (V2 / "world.js").read_text(encoding="utf-8")
    start = world[world.index("function input(el)"):world.index("const pick = ")]
    assert "typeof Halls === 'undefined'" in start and start.count("Halls.") == 1


@pytest.mark.parametrize("lang", ["en", "de", "tr"])
def test_every_v2_text_follows_the_players_language(client, monkeypatch, lang):
    """The page and the hall data used to fall back to German names for everybody."""
    from game import i18n

    monkeypatch.setenv("GC_V2_WORLD", "on")
    i18n.set_player_locale(client.uid, lang)
    want = i18n.get_locale_dict(lang)
    html = client.get("/v2").get_data(as_text=True)
    boot = json.loads(re.search(r'<script id="gc-v2" type="application/json">(.*?)</script>', html, re.S).group(1))
    assert want["v2_classic"] in html
    wrong = [key for key, text in boot["text"].items() if text != want[key]]
    assert not wrong, wrong[:5]
    hall = client.get("/api/v2/page/stage").get_json()
    assert hall["text"] and all(text == want[key] for key, text in hall["text"].items())


def test_planet_strip_never_reaches_under_the_main_buttons():
    css = (V2 / "world.css").read_text(encoding="utf-8")
    strip = re.search(r"^#worlds\{([^}]*)\}", css, re.M).group(1)
    assert "wrap-reverse" in strip and "50vw - var(--nav" in strip and "overflow-y:auto" in strip
    assert "'--nav'" in (V2 / "live.js").read_text(encoding="utf-8")


def test_the_old_overview_leads_into_the_world_unless_classic_was_chosen(client, monkeypatch):
    assert client.get("/overview").status_code == 200
    assert 'href="/v2"' not in client.get("/overview").get_data(as_text=True)
    monkeypatch.setenv("GC_V2_WORLD", "on")
    assert client.get("/overview").headers["Location"].endswith("/v2")
    assert client.get("/overview", headers={"X-PJAX": "1"}).status_code == 200
    classic = client.get("/overview?classic=1")
    assert classic.status_code == 200 and 'href="/v2"' in classic.get_data(as_text=True)
    assert client.get("/overview").status_code == 200
    world = client.get("/v2").get_data(as_text=True)
    assert 'href="/overview?classic=1"' in world
    assert client.get("/overview").status_code == 302
    # the fallback without 3D must not bounce back into the world
    assert "/overview?classic=1" in (V2 / "live.js").read_text(encoding="utf-8")


def test_old_page_addresses_open_their_hall(client, monkeypatch):
    assert client.get("/ranking").status_code == 200
    monkeypatch.setenv("GC_V2_WORLD", "on")
    for old, new in {"/ranking": "#ranking", "/buildings": "#bld_resources", "/buildings?tab=military": "#bld_military", "/fleet": "#fleet", "/options": "#options"}.items():
        assert client.get(old).headers["Location"].endswith("/v2" + new), old
    # windows inside the world, page fragments and links with their own target stay as they are
    assert client.get("/ranking", headers={"Sec-Fetch-Dest": "iframe"}).status_code == 200
    assert client.get("/ranking", headers={"X-PJAX": "1"}).status_code == 200
    assert client.get("/galaxy?galaxy=1&system=2").status_code == 200
    assert client.get("/legal").status_code == 200
    client.get("/overview?classic=1")
    assert client.get("/ranking").status_code == 200


def test_every_hall_an_old_address_leads_to_exists():
    from game.v2_world import V2_PAGES

    decks = (V2 / "decks.js").read_text(encoding="utf-8")
    native = re.search(r"const NATIVE = \{(.*?)\};", (V2 / "live.js").read_text(encoding="utf-8"), re.S).group(1)
    for row in V2_PAGES:
        if row[2] in ("logout", "legal_view", "chat_popout_view"):
            continue
        key = row[1]
        assert re.search(rf"\b{key}\s*[:=]", decks) or re.search(rf"\bDEF\.{key}\b", decks) or f"{key}:" in native, key


def test_admin_hall_is_for_admins_only(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    boot = lambda: json.loads(re.search(r'<script id="gc-v2" type="application/json">(.*?)</script>', client.get("/v2").get_data(as_text=True), re.S).group(1))
    assert "admin" not in {page["key"] for page in boot()["pages"]["list"]}
    assert "v2/desk.js" not in client.get("/v2").get_data(as_text=True)
    assert client.get("/api/v2/page/admin").status_code == 404
    assert "/v2" not in client.get("/admin").headers.get("Location", "")

    conn = dbmod.db()
    conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (client.uid,))
    conn.commit()
    conn.close()
    assert "admin" in {page["key"] for page in boot()["pages"]["list"]}
    data = client.get("/api/v2/page/admin?q=v2").get_json()["data"]
    assert data["players"]["players"][0]["username"] == "v2_user"
    assert len(data["boss"]["definitions"]) == 4 and data["tickets"]["ok"] and data["health"]["ok"]
    assert client.get("/admin").headers["Location"].endswith("/v2#admin")
    assert "v2/desk.js" in client.get("/v2").get_data(as_text=True)
    # the desks open the classic sections as windows inside the world
    assert client.get("/admin?tab=balance", headers={"Sec-Fetch-Dest": "iframe"}).status_code == 200


def test_every_admin_section_has_a_desk():
    tabs = set(re.findall(r'data-admin-tab="([a-z_]+)"', (ROOT / "templates" / "admin_panel.html").read_text(encoding="utf-8")))
    desk = re.search(r"const DESK = (.*?)\]\];", (V2 / "decks.js").read_text(encoding="utf-8"), re.S).group(1)
    assert len(tabs) > 20 and not {tab for tab in tabs if not re.search(rf"\b{tab}: ", desk)}


def test_admin_rooms_read_known_addresses_and_leave_the_dangerous_ones_alone(client):
    import app as app_module

    source = (V2 / "desk.js").read_text(encoding="utf-8")
    readable = {rule.rule for rule in app_module.app.url_map.iter_rules() if "GET" in rule.methods}
    rooms = re.findall(r"^  (\w+): \{ urls: \{ ([^}]+) \}", source, re.M)
    assert [name for name, _urls in rooms] == ["events", "votes", "queues", "fleets", "audit", "performance"]
    conn = dbmod.db()
    conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (client.uid,))
    conn.commit()
    conn.close()
    for _name, urls in rooms:
        for url in re.findall(r"'([^']+)'", urls):
            assert f"/api/admin/{url}" in readable
            assert client.get(f"/api/admin/{url}").get_json()["ok"], url
    writes = re.findall(r"\$\{A\}([^`]+)`|A \+ '([^']+)'", source)
    writes = {a or b for a, b in writes}
    assert writes and {address.split("/")[0] for address in writes} == {"events", "queue", "fleet-mission-locks"}
    assert not [address for address in writes if "delete" in address]
    # lists hang on the wall of screens: there every entry shows its name, also with more than ten of them
    assert "{ ...base, scene: 'bridge', ...v," in (V2 / "decks.js").read_text(encoding="utf-8")
    # everything that changes something asks twice
    acts = re.findall(r"act\(t\((?:[^()]|\([^()]*\))*\)[^\n]*?(?=act\(|\] )", source)
    assert acts and all("sure: true" in act for act in acts)


def test_story_voice_package_is_installed_with_the_app():
    """It went missing once, which silently switched the narrator off in production."""
    assert re.search(r"^edge-tts>=", (ROOT / "requirements.txt").read_text(encoding="utf-8"), re.M)


def _run(sql, args):
    conn = dbmod.db()
    conn.execute(sql, args)
    conn.commit()
    conn.close()


def test_ban_applies_to_the_very_next_request(client, monkeypatch):
    from game import admin_api, auth

    monkeypatch.setenv("GC_V2_WORLD", "on")
    assert client.get("/v2").status_code == 200 and client.get("/api/game-state").status_code == 200  # fills the caches
    with client.application.test_request_context():
        assert admin_api.ban_player_api(client.uid, client.uid, {"confirm": True, "hours": 1, "reason": "test"})["ok"]
    response = client.get("/api/game-state")
    assert response.status_code == 403 and response.get_json()["error"] == "banned"
    with client.session_transaction() as session:
        session["user_id"] = client.uid
    assert client.get("/v2").headers["Location"].endswith("/login")

    with client.application.test_request_context():
        assert admin_api.unban_player_api(client.uid, client.uid)["ok"]
    with client.session_transaction() as session:
        session["user_id"] = client.uid
    assert client.get("/v2").status_code == 200
    assert auth._cached_not_banned(client.uid)


def test_ban_reaches_the_other_workers(client, monkeypatch):
    """The ban was written by another process: only the signal file tells this one about it."""
    import os

    from game import auth

    monkeypatch.setenv("GC_V2_WORLD", "on")
    auth.signal_ban_change()
    assert client.get("/v2").status_code == 200
    _run("UPDATE players SET banned_until = ? WHERE id = ?", (int(time.time()) + 3600, client.uid))
    assert client.get("/v2").status_code == 200  # still remembered: nobody signalled yet
    stamp = os.stat(auth._BAN_SIGNAL_PATH).st_mtime_ns + 5_000_000_000
    os.utime(auth._BAN_SIGNAL_PATH, ns=(stamp, stamp))
    assert client.get("/v2").headers["Location"].endswith("/login")
    auth.signal_ban_change()  # the next test may use the same player id


def test_claimed_titan_loot_has_names_and_pictures(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    import game.world_boss as wb

    monkeypatch.setattr(wb, "claim_world_boss_rewards", lambda *a, **k: {"ok": True, "rewards": [{"item_key": "container_mythic", "amount": 1, "name_key": "inv_container_mythic"}]})
    page = client.get("/v2").get_data(as_text=True)
    csrf = json.loads(re.search(r'<script id="gc-v2" type="application/json">(.*?)</script>', page, re.S).group(1))["csrf"]
    claim = client.post("/api/world-boss/claim", json={"event_id": 1}, headers={"X-CSRF-Token": csrf}).get_json()["claim"]
    assert (ROOT / "static" / claim["rewards"][0]["image"]).is_file()
    assert client.get("/api/v2/page/world_boss").get_json()["text"]["inv_container_mythic"]


def test_admin_errors_have_their_own_words():
    for name in ("validation", "recipient_not_found", "recipient_ambiguous", "concurrent_cap", "boss_key_already_active", "coords_occupied", "already_claimed"):
        for path in (ROOT / "locales").glob("*.json"):
            assert json.loads(path.read_text(encoding="utf-8")).get(f"v2_{name}"), (path.name, name)


def test_zooming_never_leaves_the_scene():
    """Wheel and pinch only move the camera; the view changes through the buttons alone."""
    world = (V2 / "world.js").read_text(encoding="utf-8")
    zoom = re.search(r"const zoom = d => \{(.*?)\};", world).group(1)
    assert "clamp(" in zoom and "cb.edge" not in world
    assert "edge(d)" not in (V2 / "live.js").read_text(encoding="utf-8")


def test_world_limits_frame_rate_and_resolution():
    """A 144 Hz screen must not make the graphics card draw 144 full frames of an idle scene."""
    world = (V2 / "world.js").read_text(encoding="utf-8")
    frame = world[world.index("function frame(ms)"):world.index("function dodge(")]
    assert frame.index("1000 / rate(ms) - SLACK) return;") < frame.index("post.render(")
    assert "!document.hasFocus() ? Q.by(5, 10, 15)" in world and "Q.by(30, 60, 60) : ms - touched > 60000 ? Q.by(10, 15, 20) : Q.by(20, 30, 30);" in world
    # Slowness is judged by the browser's own beat, otherwise the 30 fps idle rate would look like a weak device.
    assert "slow = gap > .04" in frame and "slow = raw" not in frame
    assert "Math.sqrt(Q.by(.8e6, 2.1e6, 3.7e6) / (W * H))" in world
    assert "frameN %" not in world  # shadows follow time, not the screen's refresh rate


def test_order_bar_and_alarm_are_on_the_page_in_every_view(client, monkeypatch):
    """The build queue and the attack alarm must never depend on which room is open."""
    monkeypatch.setenv("GC_V2_WORLD", "on")
    html = client.get("/v2").get_data(as_text=True)
    assert 'id="jobs"' in html and 'id="alarm"' in html and "v2/hud.js" in html
    order = [html.index(f"v2/{n}.js") for n in ("models", "grow", "dig", "world", "hud", "live")]
    assert order == sorted(order), "the world uses Grow and Dig, live.js uses all of them"
    boot = json.loads(re.search(r'<script id="gc-v2"[^>]*>(.*?)</script>', html, re.S).group(1))
    assert boot["player_id"] and 0 <= float(boot["alarm"]) <= 1
    css = (V2 / "world.css").read_text(encoding="utf-8")
    assert re.search(r"\.deck #jobs\{opacity:1;visibility:visible", css)


def test_alarm_and_order_texts_exist_in_every_language():
    source = "".join((V2 / f).read_text(encoding="utf-8") for f in ("hud.js", "dig.js", "live.js"))
    keys = {k for k in re.findall(r"""t\(\s*'(v2_[a-z0-9_]+)'""", source) if not k.endswith("_")}
    keys |= {f"v2_alarm_{k}" for k in ("attack", "spy", "fleet")} | {f"v2_role_{k}" for k in ("combat", "spy", "cargo", "siege")}
    assert len(keys) > 20
    for lang in ("de", "en", "es", "fr", "pl", "pt", "ru", "tr"):
        texts = json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
        assert not [k for k in keys if not texts.get(k)], lang


def test_running_minefield_reads_the_fields_the_server_sends():
    from game.space_lottery import _public_round

    row = {"id": 1, "game": "mines", "status": "active", "bet_sec": 60, "payload_json": json.dumps({"revealed": [3, 4], "mine_count": 3, "grid": 25})}
    sent = _public_round(row)["mines"]
    source = (V2 / "decks.js").read_text(encoding="utf-8")
    used = set(re.findall(r"\bB\.([a-z_]+)", source[source.index("R?.game === 'mines'"):][:1600]))
    assert {"revealed", "multiplier", "payout_label", "hits", "grid"} <= used <= set(sent)


def test_locked_ascension_says_what_is_missing(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    data = client.get("/api/v2/page/evolution").get_json()["data"]["evolution"]
    cards = data["dashboard"]["ascension_ux"]["ascensions"]
    assert cards and all(c["missing"] for c in cards if not c["completed"])


def test_rooms_no_longer_lead_back_to_the_old_pages():
    source = (V2 / "decks.js").read_text(encoding="utf-8")
    assert set(re.findall(r"C\.classic\('([a-z_]+)'", source)) <= {"admin"}


def test_every_building_grows_and_the_mines_show_server_numbers():
    place = re.search(r"const PLACE = \{(.*?)\n\};", (V2 / "models.js").read_text(encoding="utf-8"), re.S).group(1)
    grow = (V2 / "grow.js").read_text(encoding="utf-8")
    keys = re.findall(r"([a-z_]+): \[", place)
    assert len(keys) == 19 and not [k for k in keys if k not in grow]
    live = (V2 / "live.js").read_text(encoding="utf-8")
    assert "production_per_hour" in live[live.index("const digData"):][:200]
    for key in re.findall(r"one\('([a-z_]+)', '([a-z_]+)'", live):
        assert set(key) <= set(keys), "mine and storage must be real buildings"
    assert "fetch(" not in (V2 / "dig.js").read_text(encoding="utf-8"), "clicking the mine is show only"


def test_data_sheets_come_as_numbers_and_the_classic_card_stays(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    for url in ("/api/ships/falcon_interceptor", "/api/defense-units/slug_launcher", "/api/troop-units/militia"):
        r = client.get(url + "?format=json").get_json()
        assert r["ok"] and r["data"]["attack"] > 0 and r["data"]["text"] and not r["data"]["text"].endswith("_desc")
        assert client.get(url).mimetype == "text/html"
    assert client.get("/api/ships/nope?format=json").status_code == 404
    sheet = (V2 / "sheet.js").read_text(encoding="utf-8")
    assert "technical-data" in sheet and "<table" not in sheet
    assert 'id="sheet"' in client.get("/v2").get_data(as_text=True)


def test_chat_room_shows_its_members():
    decks = (V2 / "decks.js").read_text(encoding="utf-8")
    assert "/api/chat/rooms/members" in decks and "/api/chat/players" in decks


# ---------- movement, battle film, boosts, first goals ----------
def _loops():
    """The one-way roads of the colony as dense points, with the buildings each one belongs to."""
    world = (V2 / "world.js").read_text(encoding="utf-8")
    out = []
    for need, path in re.findall(r"need: \[([^\]]*)\], p: '([^']*)'", world):
        p = [tuple(map(float, e.split(","))) for e in path.split()]
        dense = []
        for a, b in zip(p, p[1:] + p[:1]):
            n = max(1, int(math.dist(a, b) / 0.5))
            dense += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n)]
        out.append((re.findall(r"'([a-z_]+)'", need), dense))
    return out


def _place():
    models_js = (V2 / "models.js").read_text(encoding="utf-8")
    body = re.search(r"const PLACE = \{(.*?)\n\};", models_js, re.S).group(1)
    return {k: [float(x) for x in v.split(",")] for k, v in re.findall(r"(\w+): \[([-\d., ]+)\]", body)}


def test_roads_never_meet_and_stay_off_the_buildings():
    """Cars drive closed one-way loops; scripts/v2_collisions.py measures the same against the real meshes."""
    loops, place = _loops(), _place()
    assert len(loops) == 6 and all(need and set(need) <= set(place) for need, _ in loops)
    for i, (_, a) in enumerate(loops):
        for _, b in loops[i + 1:]:
            assert min(math.dist(p, q) for p in a[::2] for q in b[::2]) > 2.4
        for x, z, r, *_ in place.values():
            assert min(math.dist(p, (x, z)) for p in a) > r * 0.9


def test_the_shore_of_a_sea_world_lies_in_front_of_every_road():
    """The road by the barracks used to run into the water on worlds with a sea."""
    js = (ROOT / "static/v2/world.js").read_text(encoding="utf-8")
    start, _end, wobble = map(float, re.search(r"h -= smooth\((\d+), (\d+), z \+ \(fbm\([^)]*\) - \.5\) \* (\d+)\) \* 9;", js).groups())
    front = max(float(p.split(",")[1]) for road in re.findall(r"\], p: '([^']+)'", js) for p in road.split())
    assert front == 59 and start - wobble / 2 >= front


def test_guns_of_the_battle_film_stand_beside_the_roads():
    war = (V2 / "war.js").read_text(encoding="utf-8")
    sites = [[float(v) for v in m.split(",")] for m in re.findall(r"\[([-\d., ]+)\]", re.search(r"const SITES = \[(.*?)\];", war).group(1))]
    assert len(sites) == 14
    for i, (x, z, size) in enumerate(sites):
        assert min(math.dist(p, (x, z)) for _, loop in _loops() for p in loop) > 2.6 * size + 1
        assert all(math.dist((x, z), q[:2]) > 2.6 * (size + q[2]) for q in sites[i + 1:])


def test_battle_film_only_shows_what_the_server_decided():
    """No result is computed in the browser, every defense of the game has a weapon, and players who want less motion are never surprised by it."""
    from game.defense_defs import DEFENSES

    war, live = (V2 / "war.js").read_text(encoding="utf-8"), (V2 / "live.js").read_text(encoding="utf-8")
    guns = re.search(r"const GUN = \{(.*?)\};", war).group(1)
    assert set(re.findall(r"(\w+): \[", guns)) == set(DEFENSES)
    assert "fetch(" not in war and "C.api" not in war
    assert "m.winner === 'defender'" in war and "attacker_losses" in war and "defender_losses" in war
    assert "if (still) return;" in live[live.index("async function raid("):][:60] and "calm ? .5 : u" in war
    assert "War.play(d)" in live and "defender_id" in live[live.index("const defended"):][:220]


def test_battle_film_texts_exist_in_every_language():
    for file in sorted((ROOT / "locales").glob("*.json")):
        data = json.loads(file.read_text(encoding="utf-8"))
        for key in ("watch", "skip", "again", "win", "lost", "draw"):
            assert data.get("v2_war_" + key), (file.name, key)


def test_an_empty_planet_is_quiet():
    """Cars, drones and ships appear with the buildings they belong to."""
    world = (V2 / "world.js").read_text(encoding="utf-8")
    bustle = world[world.index("function bustle("):][:2600]
    assert "need" in bustle and "built(" in bustle
    assert "built('orbital_shipyard')" in world and "built('shield_generator')" in world


def test_every_building_has_room_for_its_levels():
    """Each level adds a module on the roof itself, never on loose ground."""
    grow = (V2 / "grow.js").read_text(encoding="utf-8")
    roof = grow[grow.index("ROOF = {"):]
    roof = roof[: roof.index("};")]
    assert set(_place()) == set(re.findall(r"^\s*(\w+):|[,{]\s*(\w+): ", roof, re.M) and [a or b for a, b in re.findall(r"^\s*(\w+):|[,{]\s*(\w+): ", roof, re.M)])
    assert "SITE" not in grow


def test_questions_to_the_server_get_rarer_when_nothing_happens():
    live = (V2 / "live.js").read_text(encoding="utf-8")
    poll = live[live.index("function poll("):][:900]
    assert "visibilityState" in poll or "hidden" in poll
    assert "Math.random()" in poll
    assert not re.search(r"setInterval\([^)]*refresh[^)]*, 10000\)", live)


def test_visiting_a_room_counts_for_the_starter_goals(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    assert client.post("/api/v2/visit/galaxy", json={}).get_json()["ok"]
    assert client.post("/api/v2/visit/nope", json={}).status_code == 404
    from app import app as flask_app

    assert flask_app.test_client().post("/api/v2/visit/galaxy", json={}).status_code in (302, 401)


def test_order_bar_offers_boosts_and_the_goal_card_is_on_the_page(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    hud = (V2 / "hud.js").read_text(encoding="utf-8")
    assert "v2_boost" in hud and "v2_goal" in hud
    assert 'id="goal"' in client.get("/v2").get_data(as_text=True)


# ---------------------------------------------------------------- GC-V2-SPEED-001: switching planets

def _second_planet(player_id: int, **levels) -> int:
    conn = dbmod.db()
    try:
        row = dict(conn.execute("SELECT * FROM planets WHERE player_id = ? LIMIT 1;", (player_id,)).fetchone())
        row.pop("id")
        row.update(name="Zweite", is_homeworld=0, position=int(row["position"] or 1) % 15 + 1)
        cur = conn.execute(f"INSERT INTO planets ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))
        planet_id = int(cur.lastrowid)
        data = {"planet_id": planet_id, **levels}
        conn.execute("DELETE FROM planet_buildings WHERE planet_id = ?;", (planet_id,))
        conn.execute(f"INSERT INTO planet_buildings ({','.join(data)}) VALUES ({','.join('?' * len(data))})", list(data.values()))
        conn.commit()
        return planet_id
    finally:
        conn.close()


def test_planet_switch_answers_everything_in_one_trip(client, monkeypatch):
    other = _second_planet(client.uid, metal_mine=7)
    assert client.post("/api/v2/planet", json={"planet_id": other}).status_code == 404  # flag off
    monkeypatch.setenv("GC_V2_WORLD", "on")
    body = client.post("/api/v2/planet", json={"planet_id": other}).get_json()
    state = body["state"]
    assert body["ok"] and state["active_planet_id"] == other
    rows = {r["key"]: r for group in state["buildings_panel"].values() for r in group or []}
    assert rows["metal_mine"]["level"] == 7 == body["levels"][str(other)]["metal_mine"]
    assert [p["planet_id"] for p in body["planets"] if p["is_active"]] == [other] and len(body["planets"]) == 2
    assert not {"codex", "battle_pass", "commander"} & set(state)
    # same facts as the classic pair of requests
    classic = client.get("/api/game-state?include_panel=1&panel_page=buildings").get_json()
    for key in ("storage", "production_per_hour", "energy", "build_queue"):
        assert classic[key] == state[key]
    assert body["planets"] == classic["planets"]


def test_slim_state_only_leaves_out_what_the_3d_world_never_reads(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    left_out = {"codex", "battle_pass", "commander", "player_stats", "planet_teaser"}
    url = "/api/game-state?include_panel=1&panel_page=buildings"
    full = client.get(url).get_json()  # the first visit of a player also creates the season pass row
    slim = client.get(url + "&slim=1").get_json()
    assert left_out <= set(full) and set(full) - set(slim) == left_out
    assert set(slim) - set(full) == {"poll_version"}
    # the first poll after a panel answer is already the short one
    idle = client.get(f"/api/game-state?since={slim['poll_version']}&slim=1").get_json()
    assert idle["unchanged"] is True
    scripts = "".join(p.read_text(encoding="utf-8") for p in V2.glob("*.js"))
    for key in left_out:
        assert not re.search(rf"\b(?:gs|state)\??\.{key}\b", scripts)


def test_planet_switch_refuses_foreign_and_broken_ids(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    ok, err, info = models.create_user("v2_other", "secret123")
    assert ok, err
    mine = client.post("/api/v2/planet", json={"planet_id": _second_planet(client.uid)}).get_json()["state"]["active_planet_id"]
    foreign = _second_planet(int(info["id"]))
    for bad in ({"planet_id": foreign}, {"planet_id": 0}, {"planet_id": "x"}, {}, [1]):
        res = client.post("/api/v2/planet", json=bad)
        assert res.status_code == 400 and res.get_json()["ok"] is False
    assert client.get("/api/game-state").get_json()["active_planet_id"] == mine


def test_page_knows_the_levels_of_own_planets_only(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    other = _second_planet(client.uid, crystal_mine=4)
    models.create_user("v2_other", "secret123")
    html = client.get("/v2").get_data(as_text=True)
    levels = json.loads(re.search(r'<script id="gc-v2"[^>]*>(.*?)</script>', html, re.S).group(1))["levels"]
    assert levels[str(other)]["crystal_mine"] == 4 and len(levels) == 2


def test_orders_wait_for_a_running_planet_switch():
    live = (V2 / "live.js").read_text(encoding="utf-8")
    assert "if (moving && url !== HOP) await moving;" in live
    assert "run !== era && url !== HOP" in live


def test_idle_question_gets_the_short_answer(client, monkeypatch):
    """The page must send back poll_version. state_version is a clock, with it every poll built the whole state."""
    monkeypatch.setenv("GC_V2_WORLD", "on")
    live = (V2 / "live.js").read_text(encoding="utf-8")
    assert "since = Math.floor(gs.poll_version || gs.version || 0) || since" in live
    first = client.get("/api/game-state?since=0").get_json()
    second = client.get(f"/api/game-state?since={first['poll_version']}")
    assert second.get_json()["unchanged"] is True and len(second.data) < 1000


def test_fairness_choices_stay_hidden_until_switched_on(client, monkeypatch):
    monkeypatch.setenv("GC_V2_WORLD", "on")
    for flag in ("GC_COMBAT_TYPES", "GC_COMBAT_HONOR", "GC_FLEET_EVADE"):
        monkeypatch.delenv(flag, raising=False)
    from game.v2_world import build_v2_duel, build_v2_texts

    assert build_v2_duel(client.uid) == {"types": False, "honor": False, "evade": False}
    monkeypatch.setenv("GC_COMBAT_TYPES", "on")
    monkeypatch.setenv("GC_FLEET_EVADE", "test")
    monkeypatch.setenv("GC_FLEET_EVADE_USER_IDS", str(client.uid))
    assert build_v2_duel(client.uid) == {"types": True, "honor": False, "evade": True}
    texts = build_v2_texts()
    source = (ROOT / "static" / "v2" / "duel.js").read_text(encoding="utf8")
    used = set(re.findall(r"say\('([a-z_0-9]+)'", source))
    assert used and not [key for key in used if not any(k == key or (key.endswith("_") and k.startswith(key)) for k in texts)]


def test_long_room_titles_shrink_on_phones_instead_of_being_cut():
    js = (V2 / "decks.js").read_text(encoding="utf-8")
    css = (V2 / "world.css").read_text(encoding="utf-8")
    assert '<h2 style="--n:${' in js
    assert "font-size:clamp(13px,calc((100vw - 74px) / (var(--n) * .63)),18px)" in css


def test_news_headings_use_the_players_language():
    """The section label in the answer is always the German one; the key has the translation."""
    source = (Path(__file__).resolve().parents[1] / "static" / "v2" / "decks.js").read_text(encoding="utf-8")
    assert "t(s.label_key, s.label)" in source


def test_a_phone_held_sideways_keeps_the_thing_in_sight():
    css = (V2 / "world.css").read_text(encoding="utf-8")
    halls = (V2 / "halls.js").read_text(encoding="utf-8")
    sideways = css.split("@media(max-height:520px) and (orientation:landscape){", 1)[1]
    assert sideways.startswith(".side,#deck .side{left:auto;right:0;")  # a column beside it, not a sheet over it
    assert "const flat = () => innerHeight <= 520 && !tall();" in halls
    assert "flat() ? 10 : 15" in halls and "per = Halls.wall" in halls  # page size and wall agree
