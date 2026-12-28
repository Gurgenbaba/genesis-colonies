"""GC-950 — Genesis Codex knowledge pipeline."""

from __future__ import annotations

import importlib
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

import game.db as dbmod
import game.models as models
from game.codex import (
    build_codex_client_config,
    build_codex_panel_state,
    catalog_articles,
    clear_catalog_cache,
    codex_catalog_status,
    codex_route_for_endpoint,
    ensure_codex_catalog_ready,
    is_codex_unlocked,
    load_catalog,
    primary_codex_for_route,
)
from game.knowledge_parser import load_player_articles_from_docs
from game.models import create_user, init_db

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "generated" / "codex" / "catalog.json"
DISCORD_EXPORT_DIR = ROOT / "docs" / "export" / "discord"
MIGRATE_SCRIPT = ROOT / "migrate.py"


@pytest.fixture()
def gc950_db(tmp_path, monkeypatch):
    db_file = tmp_path / "gc950.db"
    monkeypatch.setenv("GC_DB_PATH", str(db_file))
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setattr(dbmod, "DB_PATH", db_file)
    monkeypatch.setattr(models, "DB_PATH", db_file)
    env = os.environ.copy()
    env["GC_DB_PATH"] = str(db_file)
    result = subprocess.run(
        [sys.executable, str(MIGRATE_SCRIPT)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    init_db()
    from game.bootstrap import bootstrap_application

    bootstrap_application(skip_migration_check=True)
    yield db_file


def _create_player() -> tuple[int, str]:
    uname = f"gc950_{uuid.uuid4().hex[:8]}"
    ok, err, user = create_user(uname, "test-pass-123")
    assert ok and user, err
    return int(user["id"]), uname


def _app_client(monkeypatch):
    import app as app_mod

    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    importlib.reload(app_mod)
    app_mod.app.config["TESTING"] = True
    app_mod.app.config["WTF_CSRF_ENABLED"] = False
    return app_mod.app.test_client()


def _extract_codex_client_json(html: str) -> dict:
    match = re.search(
        r'<script id="gc-codex-client" type="application/json">\s*(\{.*?\})\s*</script>',
        html,
        re.DOTALL,
    )
    assert match, "gc-codex-client script block missing"
    return json.loads(match.group(1))


def test_codex_import_without_pyyaml_subprocess():
    script = """
import sys
import types

yaml_stub = types.ModuleType("yaml")
yaml_stub.safe_load = lambda *_a, **_k: {}
sys.modules["yaml"] = yaml_stub

from game.codex import codex_catalog_status, load_catalog

load_catalog(force_reload=True)
status = codex_catalog_status()
assert status["catalog_ready"], status
assert status["article_count"] >= 13
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout


def test_codex_runtime_has_no_knowledge_parser_import():
    src = (ROOT / "game" / "codex.py").read_text(encoding="utf-8")
    assert "from .knowledge_parser" not in src
    assert "import knowledge_parser" not in src


def test_codex_catalog_deploy_inventory():
    result = subprocess.run(
        ["git", "ls-files", "--", "generated/codex/catalog.json"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert "generated/codex/catalog.json" in (result.stdout or "")


def test_load_catalog_from_foreign_cwd(tmp_path, monkeypatch):
    clear_catalog_cache()
    monkeypatch.chdir(tmp_path)
    catalog = load_catalog(force_reload=True)
    assert len(catalog.get("articles") or {}) >= 13
    assert codex_catalog_status()["catalog_ready"] is True


def test_load_catalog_retries_after_missing_file(tmp_path, monkeypatch):
    clear_catalog_cache()
    missing = tmp_path / "missing-catalog.json"
    monkeypatch.setattr("game.codex._CATALOG_PATH", missing)
    first = load_catalog(force_reload=True)
    assert not first.get("articles")

    clear_catalog_cache()
    monkeypatch.setattr("game.codex._CATALOG_PATH", CATALOG_PATH)
    second = load_catalog(force_reload=True)
    assert len(second.get("articles") or {}) >= 13


def test_ensure_codex_catalog_ready():
    result = ensure_codex_catalog_ready()
    assert result["ok"] is True
    assert result["article_count"] >= 13
    assert result["category_count"] >= 4


def test_player_articles_parsed_from_master_docs():
    articles = load_player_articles_from_docs()
    assert len(articles) >= 13
    ids = {str((a.get("meta") or {}).get("codex_id")) for a in articles}
    assert "game_rules" not in ids


def test_rules_panel_locale_keys_present():
    from game.game_rules_panel import all_rules_panel_locale_keys
    from game.i18n import SUPPORTED_LOCALES

    expected = set(all_rules_panel_locale_keys())
    for loc in sorted(SUPPORTED_LOCALES):
        path = ROOT / "locales" / f"{loc}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data.get("rules_panel_intro"), loc
        assert data.get("rules_panel_push_title"), loc
        assert data.get("rules_panel_community_title"), loc
        assert data.get("rules_panel_faq_0_q"), loc
        assert data.get("rules_panel_version"), loc
        missing = expected - set(data.keys())
        assert not missing, f"missing in {loc}: {sorted(missing)[:8]}"
        stale = [k for k in data if k.startswith("codex_game_rules_")]
        assert not stale, f"stale codex keys in {loc}: {stale[:3]}"


def test_generated_catalog_matches_parser_count():
    assert CATALOG_PATH.is_file(), "run scripts/generate_knowledge.py"
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    parsed = load_player_articles_from_docs()
    # A catalog article without a Master Doc source would vanish on the next generator run.
    assert set(catalog.get("articles") or {}) == {a["meta"]["codex_id"] for a in parsed}


def test_codex_route_endpoints_match_catalog():
    catalog = load_catalog()
    routes = set((catalog.get("routes") or {}).keys())
    for endpoint in (
        "overview",
        "buildings_view",
        "research_view",
        "planet_evolution_view",
        "empire_view",
        "galaxy_view",
        "fleet_view",
        "shipyard_view",
        "defense_view",
        "trader_hub_view",
    ):
        assert codex_route_for_endpoint(endpoint) == endpoint
        assert endpoint in routes


def test_primary_codex_for_key_routes():
    assert primary_codex_for_route("overview") == "genesis_ark"
    assert primary_codex_for_route("buildings_view") == "buildings"
    assert primary_codex_for_route("research_view") == "research"
    assert primary_codex_for_route("trader_hub_view") == "trader"


def test_always_unlocked_codex_entries():
    for codex_id in ("genesis_ark", "buildings", "research", "resources"):
        assert is_codex_unlocked(0, codex_id) is True


def test_build_codex_client_config_resolved_content(gc950_db):
    uid, _ = _create_player()
    conn = dbmod.db()
    try:
        client = build_codex_client_config(uid, conn=conn)
        articles = client["articles"]
        assert set(articles.keys()) == set(catalog_articles().keys())
        buildings = articles["buildings"]
        assert buildings["title"]
        assert buildings["summary"]
        assert buildings["sections"]
        assert buildings["locked"] is False
        assert any(s.get("key") == "summary" for s in buildings["sections"])

        locked_id = next(
            cid
            for cid, meta in catalog_articles().items()
            if str((meta.get("unlock") or {}).get("type") or "") != "always"
        )
        locked = articles[locked_id]
        assert locked["locked"] is True
        assert locked["teaser"] or locked["unlock_label"]
        assert not locked["sections"]
    finally:
        conn.close()


def test_codex_panel_entries_have_content_or_teaser(gc950_db):
    uid, _ = _create_player()
    conn = dbmod.db()
    try:
        panel = build_codex_panel_state(uid, conn=conn)
        client = build_codex_client_config(uid, conn=conn)
        for band in panel["bands"]:
            for entry in band["articles"]:
                cid = entry["codex_id"]
                assert entry["title_key"]
                article = client["articles"][cid]
                if entry["unlocked"]:
                    assert article["title"]
                    assert article["summary"] or article["sections"]
                else:
                    assert article["teaser"] or article["unlock_label"] or entry.get("teaser_key")
    finally:
        conn.close()


def test_locked_codex_articles_have_preview_or_teaser(gc950_db):
    uid, _ = _create_player()
    conn = dbmod.db()
    try:
        client = build_codex_client_config(uid, conn=conn)
        for cid in ("combat", "trader", "ascension", "expansion"):
            art = client["articles"][cid]
            if art["locked"]:
                assert art["preview"] or art["teaser"] or art["unlock_label"]
                assert not art["sections"]
            else:
                assert art["summary"] or art["sections"]
    finally:
        conn.close()


def test_discord_exports_match_catalog():
    articles = catalog_articles()
    assert DISCORD_EXPORT_DIR.is_dir()
    exported = {p.stem for p in DISCORD_EXPORT_DIR.glob("*.md")}
    de = json.loads((ROOT / "locales" / "de.json").read_text(encoding="utf-8"))
    # The generator writes one export per article that has a Discord summary.
    assert exported == {key for key in articles if de.get(f"codex_{key}_discord_summary")}


def test_options_renders_codex_panel_bands(gc950_db, monkeypatch):
    client = _app_client(monkeypatch)
    uid, _ = _create_player()
    with client.session_transaction() as sess:
        sess["user_id"] = uid
    html = client.get("/options").get_data(as_text=True)
    assert 'data-codex-id="' in html
    assert "gc-codex-band" in html


def test_overview_renders_codex_surfaces(gc950_db, monkeypatch):
    client = _app_client(monkeypatch)
    uid, _ = _create_player()
    with client.session_transaction() as sess:
        sess["user_id"] = uid
    html = client.get("/overview").get_data(as_text=True)
    assert "data-special-window=\"codex\"" in html
    # Page-inline Codex quick-help banners removed — players open Codex via context button.
    assert "data-codex-quick-help" not in html
    assert "gc-codex-quick-help" not in html
    assert "partials/codex_page_surfaces.html" not in (ROOT / "templates/overview.html").read_text(encoding="utf-8")
    assert "gc-codex-client" in html
    assert "data-codex-context-open" in html
    assert "data-codex-article-body" in html

    client_json = _extract_codex_client_json(html)
    articles = client_json.get("articles") or {}
    assert articles
    assert "buildings" in articles
    assert articles["buildings"]["title"]
    assert articles["buildings"]["summary"]

    panel_ids = re.findall(r'data-codex-id="([^"]+)"', html)
    assert panel_ids
    for cid in panel_ids:
        assert cid in articles


def test_game_state_includes_codex(gc950_db, monkeypatch):
    client = _app_client(monkeypatch)
    uid, _ = _create_player()
    with client.session_transaction() as sess:
        sess["user_id"] = uid
    # GC-PERF-005: the default (lightweight) /api/game-state poll diets out
    # the codex block entirely; include_panel=1 matches how the codex panel
    # actually gets hydrated (full refresh), not the periodic light poll.
    payload = client.get("/api/game-state?include_panel=1").get_json()
    assert payload.get("ok") is True
    codex = payload.get("codex") or {}
    assert codex.get("ok") is True
    assert codex.get("total_count") == len(catalog_articles())
    assert isinstance(codex.get("unlocked_ids"), list)
    assert codex.get("unlocked_count") == len(codex["unlocked_ids"])
    catalog = codex.get("catalog") or {}
    assert catalog.get("catalog_ready") is True
    assert catalog.get("article_count", 0) > 0
    assert catalog.get("category_count", 0) > 0
    panel = codex.get("panel") or {}
    assert panel.get("bands")
    articles = codex.get("articles") or {}
    assert articles
    assert articles["buildings"]["title"]
    assert articles["buildings"]["summary"]


def test_options_renders_game_rules_panel_link(gc950_db, monkeypatch):
    client = _app_client(monkeypatch)
    uid, _ = _create_player()
    with client.session_transaction() as sess:
        sess["user_id"] = uid
    html = client.get("/options").get_data(as_text=True)
    assert 'data-special-open-window="rules"' in html
    assert 'data-codex-open="game_rules"' not in html


def test_special_panel_rules_uses_i18n_sections():
    html = (ROOT / "templates/partials/special_panel.html").read_text(encoding="utf-8")
    assert "RULES_PANEL_SECTIONS" in html
    assert "RULES_PANEL_FAQ" in html
    assert "rules_panel_push_title" not in html  # uses dynamic keys
    assert "section.title_key" in html
    assert "gc-rules-panel-faq" in html
    assert 'data-special-open-window="support"' in html
    assert "Fairness steht ueber allem" not in html


def test_codex_route_visit_recorded_on_buildings(gc950_db, monkeypatch):
    client = _app_client(monkeypatch)
    uid, _ = _create_player()
    with client.session_transaction() as sess:
        sess["user_id"] = uid
    client.get("/buildings")
    conn = dbmod.db()
    try:
        row = conn.execute(
            "SELECT 1 FROM player_unlocks WHERE user_id = ? AND unlock_key = ? LIMIT 1",
            (uid, "codex_visit:buildings_view"),
        ).fetchone()
        assert row is not None
    finally:
        conn.close()


def test_repeat_codex_route_visit_reports_no_write(gc950_db):
    from game.codex import record_codex_route_visit

    uid, _ = _create_player()
    conn = dbmod.db()
    try:
        assert record_codex_route_visit(uid, "buildings_view", conn=conn) is True
        conn.commit()
        assert record_codex_route_visit(uid, "buildings_view", conn=conn) is False
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM player_unlocks WHERE user_id = ? AND unlock_key = ?",
            (uid, "codex_visit:buildings_view"),
        ).fetchone()
        assert int(row["c"] or 0) == 1
    finally:
        conn.close()


def test_repeat_pjax_route_visit_does_not_force_page_live_commit(gc950_db, monkeypatch):
    client = _app_client(monkeypatch)
    uid, _ = _create_player()
    with client.session_transaction() as sess:
        sess["user_id"] = uid

    first = client.get("/buildings", headers={"X-PJAX": "1"})
    assert first.status_code == 200

    import app as app_mod

    real_commit = app_mod.commit
    commits = []

    def tracked_commit(conn):
        commits.append(conn)
        return real_commit(conn)

    monkeypatch.setattr(app_mod, "commit", tracked_commit)
    second = client.get("/buildings", headers={"X-PJAX": "1"})
    assert second.status_code == 200
    assert commits == []


def test_sidebar_right_excludes_commander_tip():
    sidebar = (ROOT / "templates/partials/sidebar_right.html").read_text(encoding="utf-8")
    assert "codex_commander_tip" not in sidebar
    assert "data-codex-commander-tip" not in sidebar


def test_overview_page_may_render_commander_tip():
    overview = (ROOT / "templates/overview.html").read_text(encoding="utf-8")
    assert "partials/codex_commander_tip.html" in overview
    assert "gc-codex-commander-tip-mobile" in overview


def test_game_state_codex_ok_without_sidebar_commander_tip(gc950_db, monkeypatch):
    client = _app_client(monkeypatch)
    uid, _ = _create_player()
    with client.session_transaction() as sess:
        sess["user_id"] = uid
    html = client.get("/buildings").get_data(as_text=True)
    sidebar_right = html.split('id="gc-sidebar-nav-right"', 1)[1].split("</nav>", 1)[0]
    assert "data-codex-commander-tip" not in sidebar_right
    # GC-PERF-005: the default (lightweight) /api/game-state poll diets out
    # the codex block entirely; include_panel=1 matches how the codex panel
    # actually gets hydrated (full refresh), not the periodic light poll.
    payload = client.get("/api/game-state?include_panel=1").get_json()
    assert payload.get("ok") is True
    codex = payload.get("codex") or {}
    assert codex.get("articles")
    tip = codex.get("commander_tip")
    if tip:
        assert tip.get("text_key")


def test_apply_codex_hydrates_empty_panel_from_game_state():
    src = (ROOT / "static" / "main.js").read_text(encoding="utf-8")
    assert "function codexHydratePanelFromState" in src
    apply_fn = src.split("function applyCodexFromState")[1].split("function applyCommanderTipFromState")[0]
    assert "codexHydratePanelFromState(codexState)" in apply_fn


def test_apply_codex_commander_tip_noop_contract():
    src = (ROOT / "static/main.js").read_text(encoding="utf-8")
    tip_fn = src.split("function applyCommanderTipFromState")[1].split("function initCodex")[0]
    assert 'querySelectorAll("[data-codex-commander-tip]")' in tip_fn
    assert "if (!tipRoots.length) return" in tip_fn
    apply_fn = src.split("function applyCodexFromState")[1].split("function applyCommanderTipFromState")[0]
    assert "applyCommanderTipFromState(codexState.commander_tip)" in apply_fn
