"""GC-DISCORD-ASK-001: reminder to link Discord until linked or declined."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from game import db as dbmod
from game import models

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def template_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("gc_ask") / "template.db"
    env = {**os.environ, "GC_DB_PATH": str(path), "GC_SKIP_MIGRATION_CHECK": "1"}
    result = subprocess.run([sys.executable, str(ROOT / "migrate.py")], cwd=str(ROOT), capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr or result.stdout
    return path


@pytest.fixture()
def client(template_db, tmp_path, monkeypatch):
    db_file = tmp_path / "ask.db"
    shutil.copy(template_db, db_file)
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("GC_DB_PATH", str(db_file))
    monkeypatch.setattr(dbmod, "DB_PATH", db_file)
    monkeypatch.setattr(models, "DB_PATH", db_file)
    monkeypatch.setenv("DISCORD_CLIENT_ID", "test-client")
    monkeypatch.setenv("DISCORD_CLIENT_SECRET", "test-only")
    monkeypatch.setenv("DISCORD_REDIRECT_URI", "http://localhost/auth/discord/callback")
    monkeypatch.setenv("GC_V2_WORLD", "on")
    monkeypatch.delenv("GC_DISCORD_ASK", raising=False)
    models.init_db()
    ok, err, info = models.create_user("ask_user", "secret123")
    assert ok, err
    from app import app as flask_app

    c = flask_app.test_client()
    c.uid = int(info["id"])
    _set(c, registered_at=1_700_000_000)  # a player from long ago; the new ones have their own test below
    _sign_in(c)
    return c


def _set(c, **values):
    conn = dbmod.db()
    for column, value in values.items():
        conn.execute(f"UPDATE users SET {column} = ? WHERE id = ?;", (value, c.uid))
    conn.commit()
    conn.close()


def _sign_in(c):
    with c.session_transaction() as sess:
        sess.clear()
        sess["user_id"] = c.uid
        sess["username"] = "ask_user"


def _asked(c, path="/v2"):
    page = c.get(path)
    assert page.status_code == 200
    return b'id="gc-dask"' in page.data


def test_asks_in_both_looks_until_declined_and_never_again(client):
    assert _asked(client) and _asked(client)
    assert _asked(client, "/overview?classic=1")
    assert client.post("/api/account/discord-ask-off", json={}).get_json() == {"ok": True}
    assert not _asked(client)
    _sign_in(client)
    assert not _asked(client)


def test_linked_players_are_not_asked(client):
    conn = dbmod.db()
    conn.execute("UPDATE users SET discord_id = '42' WHERE id = ?;", (client.uid,))
    conn.commit()
    conn.close()
    assert not _asked(client)


def test_not_shown_when_linking_is_impossible_or_switched_off(client, monkeypatch):
    monkeypatch.setenv("GC_DISCORD_ASK", "off")
    assert not _asked(client)
    _sign_in(client)
    monkeypatch.delenv("GC_DISCORD_ASK")
    monkeypatch.setenv("DISCORD_CLIENT_SECRET", "")
    assert not _asked(client)


def test_missing_column_never_breaks_the_game(client):
    conn = dbmod.db()
    conn.execute("ALTER TABLE users DROP COLUMN discord_ask_off;")
    conn.commit()
    conn.close()
    assert not _asked(client)


def test_declining_needs_a_login(client):
    with client.session_transaction() as sess:
        sess.clear()
    assert client.post("/api/account/discord-ask-off", json={}).status_code in (401, 403)


def test_linking_from_the_reminder_returns_to_the_game(client, monkeypatch):
    import app as app_module

    monkeypatch.setattr(app_module.discord_auth_logic, "complete_discord_link", lambda code, uid: (True, "", {}))
    for query, home in (("?back=game", True), ("", False)):
        client.get("/auth/discord/link" + query)
        with client.session_transaction() as sess:
            state = sess["discord_oauth_state"]
        answer = client.get(f"/auth/discord/callback?state={state}&code=x")
        assert answer.status_code == 302
        assert ("/options" not in answer.headers["Location"]) is home


def test_new_players_are_asked_only_after_the_first_goals(client):
    _set(client, registered_at=int(time.time()))
    assert not _asked(client) and not _asked(client, "/overview?classic=1")
    conn = dbmod.db()
    assert conn.execute("SELECT status, step_index FROM player_initiation WHERE player_id = ?;", (client.uid,)).fetchone()[0] == "active"
    conn.execute("UPDATE player_initiation SET step_index = 6 WHERE player_id = ?;", (client.uid,))
    conn.commit()
    conn.close()
    assert _asked(client)  # same sign-in: waiting must not count as an answer


def test_old_accounts_cost_no_extra_query(client):
    from game.discord_auth import discord_ask_needed

    def queries():
        conn, seen = dbmod.db(), []
        try:
            conn.set_trace_callback(seen.append)
            answer = discord_ask_needed(client.uid, conn=conn)
        finally:
            conn.close()
        return answer, len([q for q in seen if q.lstrip().upper().startswith("SELECT")])

    assert _asked(client)  # starts the first goals
    assert queries() == (True, 1)
    _set(client, registered_at=int(time.time()))
    assert queries() == (None, 2)
    _set(client, discord_id="42")
    assert queries() == (False, 1)


def test_a_new_player_who_stops_early_is_asked_after_two_weeks(client):
    _set(client, registered_at=int(time.time()) - 13 * 86400)
    assert not _asked(client)
    _set(client, registered_at=int(time.time()) - 15 * 86400)
    assert _asked(client)
