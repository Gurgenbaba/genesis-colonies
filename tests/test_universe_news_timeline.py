"""GC-650 / GC-651 — Genesis Timeline & What's New."""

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
from game.models import create_user, init_db
from game.universe_news import (
    AUDIENCE_DEV,
    AUDIENCE_PLAYER,
    _changelog_release_dates,
    _format_published,
    _is_player_visible_entry,
    _latest_changelog_version,
    _sanitize_player_text,
    build_player_timeline,
    build_timeline,
    create_news,
    ensure_changelog_seeded,
    import_changelog_markdown,
    import_git_history,
    list_news,
    news_page_payload,
    reclassify_news_audience,
    repository_history_audit,
    sidebar_release_nav,
    sync_release_dates,
    update_news,
    whats_new_payload,
)

ROOT = Path(__file__).resolve().parent.parent
MIGRATE_SCRIPT = ROOT / "migrate.py"
CHANGELOG = ROOT / "CHANGELOG.md"


@pytest.fixture()
def timeline_db(tmp_path, monkeypatch):
    db_file = tmp_path / "timeline.db"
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
    uname = f"tl_{uuid.uuid4().hex[:8]}"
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


def test_timeline_groups_by_version(timeline_db):
    create_news(
        title="v0.8 — Alpha Polish",
        body="Major",
        version_tag="v0.8",
        category="ALPHA",
        badge="ALPHA",
        is_major_release=True,
    )
    create_news(title="Global Fleet HUD", body="Global Fleet HUD", version_tag="v0.8", category="FEATURE")
    create_news(title="Vote Center", body="Vote Center", version_tag="v0.6", category="FEATURE")

    timeline = build_timeline(list_news(limit=50))
    assert timeline
    versions = [v["version_tag"] for year in timeline for v in year["versions"]]
    assert versions.index("v0.8") < versions.index("v0.6")


def test_news_page_renders_timeline_layout(timeline_db, monkeypatch):
    create_news(title="Sidebar Fix", body="GC-641", version_tag="v0.8", category="BUGFIX", badge="NEW")
    _, uname = _create_player()
    client = _app_client(monkeypatch)
    client.post("/login", data={"username": uname, "password": "test-pass-123"})

    html = client.get("/news").get_data(as_text=True)
    assert 'class="gc-news-timeline"' in html
    assert 'class="gc-news-patchnotes"' in html
    assert 'id="version-v0-8"' in html
    assert "Sidebar Fix" in html or "Sidebar" in html


def test_import_changelog_idempotent(timeline_db):
    assert CHANGELOG.exists()
    first = import_changelog_markdown()
    assert first["inserted"] > 0
    second = import_changelog_markdown()
    assert second["inserted"] == 0
    assert second["skipped_versions"]


def test_imported_changelog_is_readable_in_every_language(timeline_db):
    """The changelog is German developer text; other languages get the written pack or only the version."""
    from game.universe_news_packs import get_pack_locale

    import_changelog_markdown(path=CHANGELOG)
    intros = []
    for locale in ("de", "en", "ru"):
        pages = news_page_payload(locale=locale)["timeline"]
        versions = {v["version_tag"]: v for year in pages for v in year["versions"]}
        pack = get_pack_locale("v0.9.2", locale)
        shown = {s["key"]: [e["display_title"] for e in s["entries"]] for s in versions["v0.9.2"]["sections"]}
        assert len(shown["added"]) == len(pack["added"]) and versions["v0.9.2"]["intro"] == pack["intro"]
        assert _sanitize_player_text(pack["added"][0]) in shown["added"]
        assert bool(versions["v0.5"]["sections"]) is (locale == "de")
        intros.append(versions["v0.5"]["intro"])
    assert len(set(intros)) == 3 and all(intros)


def test_whats_new_payload_latest_version(timeline_db):
    create_news(title="v0.8 — Alpha Polish", body="Major", version_tag="v0.8", is_major_release=True, badge="ALPHA")
    create_news(title="Fleet HUD", body="Fleet HUD", version_tag="v0.8", category="FEATURE")
    create_news(title="Old", body="Old", version_tag="v0.5", category="FEATURE")

    payload = whats_new_payload()
    assert payload["show"] is True
    assert payload["version_tag"] == "v0.8"
    assert any(item["title"] == "Fleet HUD" for item in payload["highlights"])


def test_whats_new_api(timeline_db, monkeypatch):
    create_news(
        title="v0.8 — Alpha Polish",
        body="Major lead",
        version_tag="v0.8",
        is_major_release=True,
        badge="ALPHA",
    )
    create_news(title="Feature X", body="Feature X", version_tag="v0.8", category="FEATURE")
    _, uname = _create_player()
    client = _app_client(monkeypatch)
    client.post("/login", data={"username": uname, "password": "test-pass-123"})

    data = client.get("/api/news/whats-new").get_json()
    assert data["ok"] is True
    assert data.get("show") is True


def test_draft_excluded_from_public_timeline(timeline_db):
    create_news(title="Draft note", body="secret", is_draft=True, version_tag="v0.8")
    create_news(title="Public", body="Public", version_tag="v0.8", category="FEATURE")
    payload = news_page_payload()
    titles = [e["title"] for e in payload["entries"]]
    assert "Draft note" not in titles
    assert "Public" in titles


def test_update_existing_news(timeline_db):
    entry = create_news(title="Original", body="Body v1", version_tag="v0.8", category="FEATURE")
    updated = update_news(
        entry["id"],
        title="Updated title",
        body="Body v2",
        category="BUGFIX",
        publish=False,
    )
    assert updated
    assert updated["title"] == "Updated title"
    assert updated["body"] == "Body v2"
    assert updated["category"] == "BUGFIX"


def test_import_git_history_idempotent(timeline_db):
    commits = [
        {"hash": "abc123", "date": "2026-06-18", "subject": "GC-650 Timeline System"},
        {"hash": "def456", "date": "2026-06-17", "subject": "GC-641 Sidebar Fix"},
    ]
    first = import_git_history(commits=commits, after_version="v0.8", created_by=1)
    assert first["inserted"] == 2
    assert first["version_tag"] == "development"

    second = import_git_history(commits=commits, after_version="v0.8", created_by=1)
    assert second["inserted"] == 0
    assert second["skipped"] == 2

    dev_entries = [e for e in list_news(limit=50) if e.get("version_tag") == "development"]
    assert len(dev_entries) == 2
    assert dev_entries[0]["source_ref"].startswith("git:")


def test_development_stream_timeline_label(timeline_db):
    create_news(
        title="GC-650 Timeline",
        body="Timeline work",
        version_tag="development",
        category="FEATURE",
        badge="DEV",
        published_at=1750204800,
    )
    create_news(title="v0.8 — Alpha", body="Major", version_tag="v0.8", is_major_release=True)

    timeline = build_timeline(list_news(limit=50))
    dev_block = next(
        (v for year in timeline for v in year["versions"] if v["version_tag"] == "development"),
        None,
    )
    assert dev_block is not None
    assert dev_block["version_label"] == "Ongoing Development"


def _expected_latest_release() -> tuple[str, str, str]:
    """(label, anchor href, dd.mm.yyyy) of the highest release heading in CHANGELOG.md."""
    import re
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "CHANGELOG.md").read_text(encoding="utf-8")
    best = None
    for m in re.finditer(r"^## (v(\d+(?:\.\d+)*)) .*?\((?:[^)]*?)(\d{4})-(\d{2})-(\d{2})\)", text, re.M):
        key = tuple(int(x) for x in m.group(2).split("."))
        if best is None or key > best[0]:
            best = (key, m.group(1), f"{m.group(5)}.{m.group(4)}.{m.group(3)}")
    assert best is not None, "no release heading found in CHANGELOG.md"
    label = best[1]
    return label, "/news#version-" + label.replace(".", "-"), best[2]


def test_sidebar_release_nav_falls_back_to_changelog_not_build_version(timeline_db):
    from game.config import get_app_version

    label, href, _date = _expected_latest_release()
    nav = sidebar_release_nav()
    assert nav["label"] == label
    assert nav["href"] == href
    build = str(get_app_version() or "").strip()
    assert build.startswith("0.")
    assert nav["label"] != f"v{build}"


def test_ensure_changelog_seeded_idempotent(timeline_db):
    first = ensure_changelog_seeded()
    assert first["ok"] is True
    assert first["seeded"] is True
    assert int((first.get("import") or {}).get("inserted") or 0) >= 1

    nav = sidebar_release_nav()
    assert nav["label"] == _expected_latest_release()[0]

    second = ensure_changelog_seeded()
    assert second["ok"] is True
    assert second["seeded"] is False
    assert second["reason"] == "already_has_major_releases"


def test_sidebar_release_nav_major_and_dev(timeline_db):
    create_news(title="v0.9 — LiveOps", body="Major", version_tag="v0.9", is_major_release=True)
    create_news(title="GC-650", body="Timeline", version_tag="development", category="FEATURE")

    nav = sidebar_release_nav()
    assert nav["label"] == "v0.9"
    assert nav["href"] == "/news#version-v0-9"
    assert nav["has_dev_stream"] is False


def test_player_timeline_excludes_dev_and_git(timeline_db):
    create_news(title="v0.8 — Alpha Polish", body="Intro", version_tag="v0.8", is_major_release=True)
    create_news(
        title="Global Fleet HUD",
        body="Global Fleet HUD",
        version_tag="v0.8",
        category="FEATURE",
        source_ref="changelog:v0.8:fleet",
    )
    create_news(
        title="tests/test_combat.py (36+ tests)",
        body="tests/test_combat.py",
        version_tag="development",
        category="DEVBLOG",
        source_ref="git:abc123",
    )
    create_news(
        title="GC-981: Add daily expedition efficiency",
        body="Expedition work",
        version_tag="development",
        category="FEATURE",
        source_ref="git:def456",
    )
    reclassify_news_audience()

    payload = news_page_payload()
    titles = [
        e.get("display_title") or e.get("title")
        for year in payload["timeline"]
        for version in year["versions"]
        for section in version.get("sections") or []
        for e in section.get("entries") or []
    ]
    assert any("Fleet" in t for t in titles)
    assert not any("tests/" in t for t in titles)
    assert not any("GC-981" in t for t in titles)
    assert not any(v.get("version_tag") == "development" for year in payload["timeline"] for v in year["versions"])
    assert not any(v.get("is_development_stream") for year in payload["timeline"] for v in year["versions"])


def test_player_timeline_newest_major_first(timeline_db):
    create_news(
        title="v0.8 — Alpha Polish",
        body="Older",
        version_tag="v0.8",
        is_major_release=True,
        published_at=1749513600,
    )
    create_news(
        title="v0.9 — LiveOps",
        body="Newest",
        version_tag="v0.9",
        is_major_release=True,
        published_at=1753920000,
    )
    create_news(
        title="GC-981 ticket noise",
        body="Should stay on devlog",
        version_tag="development",
        category="FEATURE",
        source_ref="git:noise1",
    )

    timeline = build_player_timeline(list_news(limit=50))
    versions = [v["version_tag"] for year in timeline for v in year["versions"]]
    assert versions[0] == "v0.9"
    assert "v0.8" in versions
    assert "development" not in versions


def test_sanitize_player_text_strips_tickets():
    raw = "**Wirtschaft/Trader Hub** — Sidebar-Section (GC-641/641B)"
    clean = _sanitize_player_text(raw)
    assert "GC-641" not in clean
    assert "Trader Hub" in clean


def test_dev_content_hidden_from_players(timeline_db):
    entry = {
        "title": "docs/ROADMAP.md update",
        "body": "docs/ROADMAP.md",
        "audience": AUDIENCE_PLAYER,
        "is_draft": False,
        "version_tag": "v0.8",
        "category": "FEATURE",
    }
    assert _is_player_visible_entry(entry) is False


def test_event_excluded_from_player_timeline_but_banner_ok(timeline_db):
    create_news(
        title="v0.9 — Focus",
        body="Major intro",
        version_tag="v0.9",
        category="FEATURE",
        is_major_release=True,
    )
    event = create_news(
        title="World Boss spawned",
        body="A titan appears.",
        category="EVENT",
        badge="EVENT",
        source_ref="world_boss:spawn:99",
        set_banner=True,
    )
    pirate = create_news(
        title="Pirate hideout",
        body="A base appeared.",
        category="EVENT",
        source_ref="pirate_base:spawn:7",
    )

    assert _is_player_visible_entry(event) is False
    assert _is_player_visible_entry(pirate) is False

    from game.universe_news import get_banner_entry

    banner = get_banner_entry()
    assert banner is not None
    assert int(banner["id"]) == int(event["id"])
    assert banner["category"] == "EVENT"

    payload = news_page_payload()
    titles = [e["title"] for e in payload["entries"]]
    assert "World Boss spawned" not in titles
    assert "Pirate hideout" not in titles
    assert "v0.9 — Focus" in titles

    timeline_blob = str(payload.get("timeline") or "")
    assert "World Boss spawned" not in timeline_blob
    assert "Pirate hideout" not in timeline_blob

    release = payload.get("current_release") or {}
    assert release.get("anchor_id") == "version-v0-9"
    assert "version-v0-9" in str(release.get("href") or "")

    nav = sidebar_release_nav()
    assert nav.get("anchor_id") == "version-v0-9"


def test_changelog_release_dates_monotonic(timeline_db):
    from pathlib import Path

    text = (Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
    dates = _changelog_release_dates(text)

    assert dates["v0.1"] < dates["v0.8"] < dates["v0.9"]
    assert _format_published(dates["v0.1"]) == "25.05.2026"
    assert _format_published(dates["v0.9"]) == "31.07.2026"


def test_sync_release_dates_updates_rows(timeline_db):
    create_news(
        title="v0.9 — LiveOps",
        body="Intro",
        version_tag="v0.9",
        is_major_release=True,
        published_at=1,
    )
    result = sync_release_dates()
    assert result["updated"] >= 1
    entry = next(e for e in list_news(limit=20) if e.get("version_tag") == "v0.9")
    assert entry["published_label"] == "31.07.2026"


def test_latest_changelog_version_picks_highest_not_last_in_file(timeline_db):
    assert _latest_changelog_version() == _expected_latest_release()[0]


def test_repository_history_audit(timeline_db):
    audit = repository_history_audit()
    assert audit["ok"] is True
    assert audit["git_available"] is True
    assert audit["changelog_exists"] is True
    assert audit["commit_count"] > 0
    assert audit["first_commit_date"] == "2026-05-25"
    label, _href, date = _expected_latest_release()
    assert audit["current_release"] == label
    assert audit["current_release_date"] == date
    assert audit["development_commits_since_release"] < audit["commit_count"]
    nav = sidebar_release_nav()
    assert nav["label"].startswith("v")
    assert nav["url"] == "/news"


def test_import_full_history_commits_and_releases_lock(timeline_db):
    from game.admin_audit import write_admin_audit
    from game.universe_news import import_full_history

    result = import_full_history(created_by=1)
    assert result["ok"] is True
    write_admin_audit(1, "test_after_import", payload={"inserted": result.get("inserted")})
    assert list_news(limit=500)


def test_import_git_history_requires_git(timeline_db, monkeypatch):
    monkeypatch.setattr("game.universe_news._git_available", lambda *_a, **_k: False)
    result = import_git_history(after_version="v0.8", created_by=1)
    assert result["ok"] is False
    assert result["error"] == "git_unavailable"


def test_import_changelog_missing_file(timeline_db, tmp_path):
    missing = tmp_path / "missing.md"
    result = import_changelog_markdown(path=missing, created_by=1)
    assert result["ok"] is False
    assert result["error"] == "changelog_not_found"


def test_repo_root_honors_gc_repo_root_env(timeline_db, monkeypatch, tmp_path):
    from game.universe_news import _repo_root

    monkeypatch.setenv("GC_REPO_ROOT", str(tmp_path))
    assert _repo_root() == tmp_path.resolve()


def test_sidebar_template_has_release_fallback():
    # GC-806 moved the release/version link out of the sidebar into the
    # bottom utility dock footer (templates/partials/bottom_utility_bar.html)
    # shared by all shells — same fallback contract, different owner file.
    html = (Path(__file__).resolve().parents[1] / "templates/partials/bottom_utility_bar.html").read_text(
        encoding="utf-8"
    )
    assert "SIDEBAR_RELEASE is defined" in html
    assert "_release.href" in html
    assert "SIDEBAR_RELEASE.href" not in html


def test_a_thousand_boss_messages_do_not_push_the_releases_off_the_page(timeline_db):
    import time

    now = int(time.time())
    conn = dbmod.db()
    conn.execute("DELETE FROM universe_news;")
    conn.commit()
    conn.close()
    create_news(title="v0.9.3 — Release", body="Neu", version_tag="v0.9.3", is_major_release=True, published_at=now - 9_000_000)
    conn = dbmod.db()
    conn.executemany(
        "INSERT INTO universe_news (title, body, published_at, created_at, category, source_ref, audience) "
        "VALUES ('Boss', 'Boss', ?, ?, ?, ?, 'player');",
        [(now - i, now - i, "EVENT" if i % 2 else "", f"world_boss:spawn:{i}") for i in range(1000)],
    )
    conn.commit()
    conn.close()
    assert [v["version_tag"] for year in news_page_payload(locale="de")["timeline"] for v in year["versions"]] == ["v0.9.3"]
    assert whats_new_payload() == {"ok": True, "show": False}  # over three months old: on the page, not as a pop-up
    assert all(str(e["source_ref"]).startswith("world_boss:") for e in list_news(limit=50))  # other lists keep them
