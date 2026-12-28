"""GC-642 — Universe news / changelog."""

from __future__ import annotations

import importlib
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

import game.db as dbmod
import game.models as models
from game.models import create_user, init_db, save_game_settings
from game.universe_news import (
    create_news,
    delete_news,
    ensure_legacy_motd_migrated,
    ensure_v09_release_seeded,
    ensure_v091_release_seeded,
    ensure_v092_release_seeded,
    ensure_v093_release_seeded,
    get_banner_entry,
    get_news_entry,
    list_news,
    news_page_payload,
    publish_release_pack,
    set_banner,
    update_news,
    whats_new_payload,
)

ROOT = Path(__file__).resolve().parent.parent
MIGRATE_SCRIPT = ROOT / "migrate.py"


@pytest.fixture()
def news_db(tmp_path, monkeypatch):
    db_file = tmp_path / "universe_news.db"
    monkeypatch.setenv("GC_DB_PATH", str(db_file))
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("GC_SKIP_NEWS_SEED", "1")
    monkeypatch.setattr(dbmod, "DB_PATH", db_file)
    monkeypatch.setattr(models, "DB_PATH", db_file)

    env = os.environ.copy()
    env["GC_DB_PATH"] = str(db_file)
    env["GC_SKIP_NEWS_SEED"] = "1"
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
    uname = f"news_{uuid.uuid4().hex[:8]}"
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


def test_legacy_motd_migrates_into_news_table(news_db):
    save_game_settings({"motd_text": "Update 18.06.2026\nFix economy sidebar.", "motd_enabled": 1})
    ensure_legacy_motd_migrated()
    entries = list_news()
    assert any("economy sidebar" in (e.get("body") or "") for e in entries)
    banner = get_banner_entry()
    assert banner is not None
    assert "economy sidebar" in (banner.get("body") or "")


def test_create_and_list_news_entries(news_db):
    first = create_news(title="Patch A", body="First entry", set_banner=True, created_by=1)
    second = create_news(title="Patch B", body="Second entry", set_banner=True, created_by=1)
    entries = list_news()
    ids = {int(e["id"]) for e in entries}
    assert int(first["id"]) in ids and int(second["id"]) in ids
    assert int(entries[0]["id"]) == int(second["id"])
    banner = get_banner_entry()
    assert banner and int(banner["id"]) == int(second["id"])


def test_set_banner_and_delete_news(news_db):
    a = create_news(title="A", body="Body A", set_banner=True)
    b = create_news(title="B", body="Body B", set_banner=False)
    assert get_banner_entry()["id"] == a["id"]
    set_banner(b["id"])
    assert get_banner_entry()["id"] == b["id"]
    assert delete_news(b["id"]) is True
    assert get_news_entry(b["id"]) is None
    assert get_news_entry(a["id"]) is not None


def test_delete_news_via_admin_api(news_db, monkeypatch):
    ok, _, admin = create_user("news_del_admin", "adminpass123", is_admin=1)
    assert ok and admin
    entry = create_news(title="Delete me", body="Body", set_banner=False)

    client = _app_client(monkeypatch)
    client.post("/login", data={"username": "news_del_admin", "password": "adminpass123"})
    res = client.post(f"/api/admin/universe-news/{entry['id']}/delete", json={})
    data = res.get_json()
    assert res.status_code == 200
    assert data["ok"] is True
    assert data.get("deleted") is True
    assert get_news_entry(entry["id"]) is None


def test_update_news_via_admin_api(news_db, monkeypatch):
    ok, _, admin = create_user("news_admin", "adminpass123", is_admin=1)
    assert ok and admin
    entry = create_news(title="Before", body="Old body", version_tag="v0.8")

    client = _app_client(monkeypatch)
    client.post("/login", data={"username": "news_admin", "password": "adminpass123"})
    res = client.patch(
        f"/api/admin/universe-news/{entry['id']}",
        json={"title": "After", "body": "New body", "version_tag": "development", "category": "FEATURE"},
    )
    data = res.get_json()
    assert res.status_code == 200
    assert data["ok"] is True
    assert data["entry"]["title"] == "After"
    assert data["entry"]["body"] == "New body"
    assert data["entry"]["version_tag"] == "development"


def test_news_page_renders_archive(news_db, monkeypatch):
    create_news(title="Patch 1", body="Line one\nLine two", set_banner=True)
    create_news(title="Patch 0", body="Older patch", set_banner=False)

    _, uname = _create_player()
    client = _app_client(monkeypatch)
    client.post("/login", data={"username": uname, "password": "test-pass-123"})

    html = client.get("/news").get_data(as_text=True)
    assert 'id="news-page"' in html
    assert "Patch 1" in html
    assert "Patch 0" in html
    assert 'class="gc-news-patchnotes"' in html


def test_overview_shows_banner_with_archive_link(news_db, monkeypatch):
    create_news(title="Live Patch", body="Visible banner text", set_banner=True)
    save_game_settings({"motd_enabled": 1})

    _, uname = _create_player()
    client = _app_client(monkeypatch)
    client.post("/login", data={"username": uname, "password": "test-pass-123"})

    html = client.get("/overview").get_data(as_text=True)
    assert 'data-motd-banner' in html
    assert "Live Patch" in html
    assert 'href="/news"' in html


def test_news_page_payload_has_no_repository_audit(news_db, monkeypatch):
    calls = {"n": 0}

    def _boom(*_a, **_k):
        calls["n"] += 1
        raise AssertionError("repository_history_audit must not run on player news path")

    monkeypatch.setattr("game.universe_news.repository_history_audit", _boom)
    payload = news_page_payload()
    assert payload["ok"] is True
    assert "repository" not in payload
    assert calls["n"] == 0


def test_publish_release_pack_and_reject_duplicate(news_db):
    first = publish_release_pack(
        version_tag="v9.9",
        version_label="Test Pack",
        intro="Lead text for commanders.",
        release_date="2026-07-31",
        added=["New thing A", "New thing B"],
        changed=["Better thing"],
        fixed=["Fixed thing"],
        set_banner=False,
    )
    assert first["ok"] is True
    assert first["inserted"] >= 4
    second = publish_release_pack(
        version_tag="v9.9",
        version_label="Test Pack",
        intro="Lead",
        added=["Nope"],
    )
    assert second["ok"] is False
    assert second["error"] == "version_exists"


def test_v09_seed_idempotent_and_whats_new_major(news_db):
    # Bootstrap may already have seeded v0.9 — ensure idempotent.
    again = ensure_v09_release_seeded()
    assert again["ok"] is True
    assert again.get("seeded") is False or again.get("reason") == "v0.9_exists" or again.get("seeded") is True

    wn = whats_new_payload()
    assert wn["ok"] is True
    if wn.get("show"):
        assert wn.get("is_major_release") is True
        assert str(wn.get("version_tag") or "").lower() not in ("development", "dev", "ongoing")


def test_v091_seed_idempotent(news_db):
    first = ensure_v091_release_seeded()
    assert first["ok"] is True
    again = ensure_v091_release_seeded()
    assert again["ok"] is True
    assert again.get("seeded") is False
    assert again.get("reason") == "v0.9.1_exists"
    rows = list_news(audience="player", include_drafts=False)
    tags = {str(r.get("version_tag") or "") for r in rows}
    assert "v0.9.1" in tags


def test_v092_seed_idempotent_and_timeline_top(news_db):
    first = ensure_v092_release_seeded()
    assert first["ok"] is True
    again = ensure_v092_release_seeded()
    assert again["ok"] is True
    assert again.get("seeded") is False
    assert again.get("reason") == "v0.9.2_exists"
    rows = list_news(audience="player", include_drafts=False)
    tags = {str(r.get("version_tag") or "") for r in rows}
    assert "v0.9.2" in tags

    from game.universe_news import news_page_payload
    from game.universe_news_packs import get_pack_locale

    de_pack = get_pack_locale("v0.9.2", "de")
    assert de_pack
    payload = news_page_payload(locale="de")
    versions = []
    for year in payload.get("timeline") or []:
        versions.extend(year.get("versions") or [])
    assert versions
    # Newest major first — v0.9.3 seeds after v0.9.2 on fresh DBs via ensure_player_news_seeded.
    tags_order = [str(v.get("version_tag") or "") for v in versions]
    assert "v0.9.2" in tags_order
    v092 = next(v for v in versions if str(v.get("version_tag") or "") == "v0.9.2")
    assert v092.get("intro") == de_pack["intro"]
    bullets = [
        e.get("display_title") or e.get("title")
        for sec in v092.get("sections") or []
        for e in sec.get("entries") or []
    ]
    assert any("Kolonie-Stage" in str(b) for b in bullets)


def test_v093_seed_idempotent_and_timeline_top(news_db):
    first = ensure_v093_release_seeded()
    assert first["ok"] is True
    again = ensure_v093_release_seeded()
    assert again["ok"] is True
    assert again.get("seeded") is False
    assert again.get("reason") == "v0.9.3_exists"
    rows = list_news(audience="player", include_drafts=False)
    tags = {str(r.get("version_tag") or "") for r in rows}
    assert "v0.9.3" in tags

    from game.universe_news import news_page_payload
    from game.universe_news_packs import get_pack_locale

    de_pack = get_pack_locale("v0.9.3", "de")
    assert de_pack
    assert "Command Initiation" in de_pack["version_label"]
    payload = news_page_payload(locale="de")
    versions = []
    for year in payload.get("timeline") or []:
        versions.extend(year.get("versions") or [])
    assert versions
    assert str(versions[0].get("version_tag") or "") == "v0.9.3"
    assert versions[0].get("intro") == de_pack["intro"]
    bullets = [
        e.get("display_title") or e.get("title")
        for sec in versions[0].get("sections") or []
        for e in sec.get("entries") or []
    ]
    assert any("Command Initiation" in str(b) for b in bullets)
    assert any("Secret Vault" in str(b) for b in bullets)


def test_release_pack_localized_for_game_locale(news_db, monkeypatch):
    from game.i18n import set_request_locale
    from game.universe_news import news_page_payload
    from game.universe_news_packs import get_pack_locale

    ensure_v091_release_seeded()
    de_pack = get_pack_locale("v0.9.1", "de")
    en_pack = get_pack_locale("v0.9.1", "en")
    es_pack = get_pack_locale("v0.9.1", "es")
    assert de_pack and en_pack and es_pack
    assert de_pack["intro"] != en_pack["intro"]

    set_request_locale("de")
    de_payload = news_page_payload(locale="de")
    set_request_locale("en")
    en_payload = news_page_payload(locale="en")
    set_request_locale("es")
    es_payload = news_page_payload(locale="es")

    def _v091(payload):
        for year in payload.get("timeline") or []:
            for ver in year.get("versions") or []:
                if str(ver.get("version_tag") or "") == "v0.9.1":
                    return ver
        return None

    de_v = _v091(de_payload)
    en_v = _v091(en_payload)
    es_v = _v091(es_payload)
    assert de_v and en_v and es_v
    assert de_v["intro"] == de_pack["intro"]
    assert en_v["intro"] == en_pack["intro"]
    assert es_v["intro"] == es_pack["intro"]
    assert en_v["intro"] != de_v["intro"]
    assert es_v["intro"] != de_v["intro"]

    de_bullets = [
        e.get("display_title") or e.get("title")
        for sec in de_v.get("sections") or []
        for e in sec.get("entries") or []
    ]
    en_bullets = [
        e.get("display_title") or e.get("title")
        for sec in en_v.get("sections") or []
        for e in sec.get("entries") or []
    ]
    assert de_bullets
    assert en_bullets
    assert de_bullets != en_bullets

    set_request_locale("en")
    monkeypatch.setattr("game.universe_news.WHATS_NEW_MAX_AGE_S", 10**9)  # the pack carries its old release date
    wn = whats_new_payload()
    assert wn.get("show") is True
    titles = [h.get("title") for h in wn.get("highlights") or []]
    assert titles
    assert any(t in en_bullets for t in titles)


def test_release_pack_unknown_locale_falls_back(news_db):
    from game.universe_news_packs import get_pack_locale, localize_release_news_entry

    ensure_v091_release_seeded()
    en = get_pack_locale("v0.9.1", "en")
    fallback = get_pack_locale("v0.9.1", "xx")
    assert fallback == en or fallback == get_pack_locale("v0.9.1", "de")

    entry = {
        "source_ref": "release:v0.9.1",
        "version_tag": "v0.9.1",
        "is_major_release": True,
        "title": "v0.9.1 — DE",
        "body": "DE intro",
    }
    out = localize_release_news_entry(entry, locale="en")
    assert out["body"] == en["intro"]
    assert en["version_label"] in out["title"]


def test_publish_release_indexed_source_ref(news_db):
    result = publish_release_pack(
        version_tag="v9.8",
        version_label="Index Test",
        intro="Lead",
        added=["Alpha bullet", "Beta bullet"],
        changed=["Gamma"],
        fixed=[],
    )
    assert result["ok"] is True
    refs = {str(e.get("source_ref") or "") for e in result.get("entries") or []}
    assert "release:v9.8" in refs
    assert "release:v9.8:added:0" in refs
    assert "release:v9.8:added:1" in refs
    assert "release:v9.8:changed:0" in refs


def test_boss_news_read_all_events_at_once_and_keep_their_language(news_db):
    """The news page asked for every boss on its own: 1.5 seconds with a few hundred entries."""
    import game.world_boss as wb

    conn = dbmod.db()
    keys = [row["boss_key"] for row in conn.execute("SELECT boss_key FROM world_boss_definitions ORDER BY boss_key;").fetchall()]
    assert len(keys) > 1
    for i, key in enumerate(keys, start=1):
        conn.execute(
            """INSERT INTO world_boss_events (id, boss_key, status, galaxy, system, position, max_hp, current_hp, starts_at, ends_at, created_at, updated_at)
               VALUES (?, ?, 'expired', 1, ?, 5, 100, 100, 1, 2, 1, 1);""",
            (900 + i, key, i),
        )
        create_news(title="old", body="old", category="EVENT", badge="EVENT", source_ref=f"world_boss:spawn:{900 + i}", conn=conn)
    create_news(title="gone", body="gone", category="EVENT", badge="EVENT", source_ref="world_boss:spawn:777", conn=conn)
    conn.commit()

    alone = {e["id"]: (e["title"], e["body"]) for e in (get_news_entry(row["id"], locale="de", conn=conn) for row in conn.execute("SELECT id FROM universe_news;").fetchall())}
    asked = []
    conn.set_trace_callback(lambda sql: asked.append(sql) if "FROM world_boss_events" in sql else None)
    entries = list_news(limit=800, locale="de", conn=conn)
    conn.set_trace_callback(None)
    conn.close()
    assert len(asked) == 1
    assert {e["id"]: (e["title"], e["body"]) for e in entries} == alone
    titles = {e["title"] for e in entries}
    assert "gone" in titles and "old" not in titles
    assert wb.world_boss_news_ref("world_boss:defeat:12") == ("defeat", 12)
    assert wb.world_boss_news_ref("world_boss:tame:x")[1] == wb.world_boss_news_ref("release:1")[1] == 0
