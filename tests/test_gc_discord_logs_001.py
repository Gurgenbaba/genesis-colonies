"""GC-DISCORD-LOGS-001 — accounts, server members and git lines in Discord. HTTP is always faked."""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import urllib.error
import uuid
from pathlib import Path

import pytest

from game import discord_logs as logs
from game.discord_text import plain
from game.models import create_user, init_db
from scripts import discord_git_log as git

NOW = 1_798_000_000
SECRET = "https://discord.com/api/webhooks/1/very-secret"


class FakeHttp:
    """Stands in for urlopen: answers from routes and keeps every request."""

    def __init__(self):
        self.calls, self.routes, self.error = [], {}, None

    def __call__(self, request, timeout=None):
        body = json.loads(request.data) if request.data else None
        self.calls.append((request.get_method(), request.full_url, body))
        if self.error:
            raise self.error
        answer = next((value for part, value in self.routes.items() if part in request.full_url), {})
        if callable(answer):
            answer = answer(request.full_url)
        return io.BytesIO(json.dumps(answer).encode())

    @property
    def posts(self):
        return [body for method, _, body in self.calls if method == "POST"]


def http_error(code, headers=None):
    return urllib.error.HTTPError(SECRET, code, "no", headers or {}, None)


@pytest.fixture
def http(monkeypatch):
    fake = FakeHttp()
    monkeypatch.setattr("urllib.request.urlopen", fake)
    return fake


@pytest.fixture
def world(tmp_path, monkeypatch, http):
    monkeypatch.setenv("GC_DB_PATH", str(tmp_path / "logs.db"))
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("SECRET_KEY", "discord-logs-test-secret-key-32-bytes")
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "fake")
    monkeypatch.setenv("DISCORD_LOG_ACCOUNTS_CHANNEL_ID", "77")
    for name in ("GC_DISCORD_LOGS", "DISCORD_LOG_MEMBERS_CHANNEL_ID", "DISCORD_LOG_SKIP_NAMES",
                 "GC_UNIVERSE_KEY", "GC_NETWORK_AUTHORITY_KEY"):
        monkeypatch.delenv(name, raising=False)
    import game.db as gdb
    gdb._DB_PATH = None
    init_db()
    import migrate
    migrate.main()
    yield http
    gdb._DB_PATH = None


def sql(query, args=()):
    conn = logs.db()
    try:
        conn.execute(query, args)
        conn.commit()
    finally:
        conn.close()


def account(name="", mail="", discord=False, **columns):
    login = f"pilot_{uuid.uuid4().hex[:8]}"
    ok, error, row = create_user(login, "pass-logs-123", email=mail or None)
    assert ok, error
    if discord:
        columns["discord_id"] = f"1234567890{uuid.uuid4().int % 10**8:08d}"
    for column, value in columns.items():
        sql(f"UPDATE users SET {column} = ? WHERE id = ?;", (value, row["id"]))
    if name:
        sql("UPDATE players SET name = ? WHERE id = ?;", (name, row["id"]))
    return row["id"]


# ---- accounts ---------------------------------------------------------------

def test_new_accounts_share_one_message_without_private_data(world):
    account("Old", "old@mail.de")
    logs.run_log_tick(NOW)
    assert "Bisher 1 Konten" in world.posts[0]["content"]

    account("Nova", "nova@mail.de", registered_at=NOW + 5, registration_ip="203.0.113.9")
    account("Orion", "orion@mail.de", discord=True, registered_at=NOW + 6)
    account("Linked", "linked@mail.de", discord=True, registered_at=NOW + 7, registration_ip="203.0.113.10")
    logs.run_log_tick(NOW + 60)
    assert len(world.posts) == 1  # seen, reported one tick later
    logs.run_log_tick(NOW + 120)
    logs.run_log_tick(NOW + 180)

    assert len(world.posts) == 2
    message = world.posts[1]
    assert message["content"].split("\n") == [
        f"🆕 **Nova** · Beta · E-Mail · <t:{NOW + 5}:f> · Nr. 2",
        f"🆕 **Orion** · Beta · Discord · <t:{NOW + 6}:f> · Nr. 3",
        f"🆕 **Linked** · Beta · E-Mail · <t:{NOW + 7}:f> · Nr. 4",
    ]
    assert message["allowed_mentions"] == {"parse": []}
    for private in ("@", "203.0.113.9", "1234567890"):
        assert private not in message["content"]


def test_bots_admins_and_test_accounts_are_left_out(world, monkeypatch):
    monkeypatch.setenv("DISCORD_LOG_SKIP_NAMES", "qa_, Probe")
    logs.run_log_tick(NOW)
    account("Script")
    account("Example", "a@example.com")
    account("Boss", "boss@mail.de", is_admin=1)
    for login in ("gc_pirate_crimson", "SentinelQA123456", "qa_one", "probe7"):
        account(login, f"{login}@mail.de", username=login)
    account("Real", "real@mail.de")
    logs.run_log_tick(NOW + 60)
    logs.run_log_tick(NOW + 120)
    assert len(world.posts) == 2 and world.posts[1]["content"].count("🆕") == 1
    assert "**Real**" in world.posts[1]["content"] and "Nr. 1" in world.posts[1]["content"]


def test_many_accounts_are_split_and_nobody_is_lost(world):
    logs.run_log_tick(NOW)
    conn = logs.db()
    for i in range(130):
        conn.execute("INSERT INTO users (username, password_hash, email) VALUES (?, 'x', ?);", (f"m{i}", f"m{i}@mail.de"))
    conn.commit()
    conn.close()
    for tick in range(1, 6):
        before = len(world.posts)
        logs.run_log_tick(NOW + 60 * tick)
        assert len(world.posts) - before <= logs.MESSAGES_PER_TICK
    assert all(len(post["content"]) <= 2000 for post in world.posts)
    numbers = [int(n) for post in world.posts for n in re.findall(r"Nr\. (\d+)", post["content"])]
    assert numbers == list(range(1, 131))


def test_failed_message_is_retried_with_the_same_nonce(world):
    logs.run_log_tick(NOW)
    account("Nova", "nova@mail.de")
    logs.run_log_tick(NOW + 60)
    world.error = http_error(429, {"Retry-After": "300.5"})
    assert logs.run_log_tick(NOW + 120)["accounts"] == {"ok": False, "error": "HTTP 429", "retry_in_sec": 301}
    calls = len(world.calls)
    assert logs.run_log_tick(NOW + 180)["accounts"] == {"ok": True, "waiting": True}
    assert len(world.calls) == calls
    world.error = None
    logs.run_log_tick(NOW + 430)
    first, second = world.posts[-2:]
    assert first == second and first["enforce_nonce"] and len(first["nonce"]) <= 25


def test_waiting_time_grows_but_has_a_limit(world):
    world.error = OSError("offline")
    at, waits = NOW, []
    for _ in range(9):
        waits.append(logs.run_log_tick(at)["accounts"]["retry_in_sec"])
        at += waits[-1]
    assert waits[:4] == [60, 120, 240, 480] and waits[-1] == logs.RETRY_MAX_SEC


@pytest.mark.parametrize("name,value", [
    ("GC_DISCORD_LOGS", "off"), ("DISCORD_LOG_ACCOUNTS_CHANNEL_ID", ""), ("DISCORD_BOT_TOKEN", ""),
])
def test_nothing_is_sent_when_off_or_not_set_up(world, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    assert logs.run_log_tick(NOW) == {"ok": True, "skipped": True}
    assert not world.calls


def test_other_universe_names_the_shared_account(world, monkeypatch):
    monkeypatch.setenv("GC_UNIVERSE_KEY", "uni1")
    logs.run_log_tick(NOW)
    uid = account("Guest")
    sql("INSERT INTO network_account_links (local_user_id, network_account_id, authority_key, created_at, last_login_at)"
        " VALUES (?, 'n1', 'dev', 1, 1);", (uid,))
    logs.run_log_tick(NOW + 60)
    logs.run_log_tick(NOW + 120)
    assert "**Guest** · UNI 1 · Beta-Konto" in world.posts[-1]["content"]


def test_maintenance_worker_runs_the_log(monkeypatch):
    from game import internal_cron as cron

    monkeypatch.setattr(cron, "execute_ranking_recompute", lambda **_: {"ok": True})
    monkeypatch.setattr(cron, "_maybe_run_fleet_tick", lambda **_: {})
    monkeypatch.setattr(cron, "maybe_sqlite_volume_backup", lambda **_: {})
    monkeypatch.setattr(cron, "record_maintenance_bag_heartbeat", lambda *_, **__: None)
    monkeypatch.setattr("game.discord_interactions.run_giveaway_tick", lambda: {})
    monkeypatch.setattr("game.options.maybe_run_due_account_deletions", lambda **_: {})
    monkeypatch.setattr("game.privacy_retention.maybe_run_privacy_retention_purge", lambda **_: {})

    def broken():
        raise RuntimeError("boom")

    monkeypatch.setattr(logs, "run_log_tick", broken)
    payload = cron.run_maintenance_bag()
    assert payload["ok"] and payload["discord_logs"] == {"ok": False, "error": "RuntimeError"}


# ---- members ----------------------------------------------------------------

def member(uid, name, minute, bot=False):
    return {"joined_at": f"2026-12-28T10:{minute:02d}:00.123456+00:00",
            "user": {"id": str(uid), "username": name.lower(), "global_name": name, "bot": bot}}


@pytest.fixture
def server(world, monkeypatch):
    monkeypatch.setenv("DISCORD_LOG_ACCOUNTS_CHANNEL_ID", "")
    monkeypatch.setenv("DISCORD_LOG_MEMBERS_CHANNEL_ID", "88")
    monkeypatch.setenv("DISCORD_GAMES_GUILD_ID", "99")
    people = [member(1, "Anna", 1), member(2, "Ben", 2), member(3, "Helper", 3, bot=True)]
    world.routes["/members"] = lambda _: people
    return world, people


def test_joins_and_leaves_are_reported_once(server):
    http, people = server
    logs.run_log_tick(NOW)
    assert "Gerade 2 Mitglieder" in http.posts[0]["content"]
    people[:] = people[1:] + [member(5, "*Cleo* <@1>", 9), member(6, "NewBot", 10, bot=True)]
    logs.run_log_tick(NOW + 60)
    assert len(http.posts) == 1  # only every five minutes
    logs.run_log_tick(NOW + 300)
    logs.run_log_tick(NOW + 600)
    assert len(http.posts) == 2
    joined, left, total = http.posts[1]["content"].split("\n")
    assert joined.startswith(r"➡️ **\*Cleo\* \<\@1\>** ist dem Server beigetreten · <t:")
    assert left == "⬅️ 1 Mitglied hat den Server verlassen" and total == "Jetzt 2 Mitglieder"
    assert http.posts[1]["allowed_mentions"] == {"parse": []}


def test_long_member_lists_are_read_page_by_page(server, monkeypatch):
    http, people = server
    monkeypatch.setattr(logs, "MEMBERS_PAGE", 2)
    everyone = [member(i, f"P{i}", i) for i in range(1, 6)]
    http.routes["/members"] = lambda url: [
        m for m in everyone if int(m["user"]["id"]) > int(url.split("after=")[1])][:2]
    logs.run_log_tick(NOW)
    assert "Gerade 5 Mitglieder" in http.posts[0]["content"]


def test_missing_intent_changes_nothing_and_waits(server):
    http, _ = server
    http.error = http_error(403)
    assert logs.run_log_tick(NOW)["members"] == {"ok": False, "error": "HTTP 403", "retry_in_sec": 60}
    assert not http.posts


# ---- git --------------------------------------------------------------------

REPO = "https://github.com/o/r"
SHA = "a" * 40


@pytest.fixture
def action(tmp_path, monkeypatch, http):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token")
    monkeypatch.setenv("DISCORD_GIT_WEBHOOK_URL", SECRET)

    def run(kind, **event):
        path = tmp_path / "event.json"
        path.write_text(json.dumps({"repository": {"html_url": REPO}, **event}), encoding="utf-8")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))
        monkeypatch.setenv("GITHUB_EVENT_NAME", kind)
        assert git.main() == 0
        return [post["content"] for post in http.posts]

    return run


def pull(title="New map (GC-V2-MAP-001)"):
    return {"number": 7, "title": title, "user": {"login": "Dev-One"}, "merged_at": "x", "merge_commit_sha": SHA}


def push(message="Merge pull request #7 from o/x\n\nprivate words", **extra):
    return {"after": SHA, "sender": {"login": "Dev-One"}, "head_commit": {"message": message},
            "commits": [{"message": "private words"}] * 3, **extra}


def test_merge_is_one_line_with_title_author_and_link(action, http):
    http.routes["/pulls/7"] = pull()
    assert action("push", **push()) == [f"🔀 **New map** · [#7](<{REPO}/pull/7>) · von Dev\\-One"]
    assert http.posts[0]["allowed_mentions"] == {"parse": []}


def test_direct_push_never_shows_the_commit_message(action, http):
    http.routes["/pulls/12"] = {**pull("private words"), "merge_commit_sha": "b" * 40}
    http.routes["/pulls"] = []
    lines = action("push", **push("private words (#12)"))
    assert len(lines) == 1 and "3 Änderungen direkt auf main" in lines[0] and "private" not in lines[0]


def test_titles_lose_private_parts():
    title = git.clean_title("Fix for me@mail.de via https://x.y/z?k=1 from 203.0.113.9 ghp_abc123 " + "k3y" * 10)
    assert title.count("…") == 5
    assert not any(part in title for part in ("mail", "x.y", "203", "ghp", "k3y"))


def deploy(state, status_id=2, environment="Genesis-Colonies / production"):
    return {"deployment_status": {"id": status_id, "state": state},
            "deployment": {"id": 5, "sha": SHA, "environment": environment}}


def test_deploy_is_reported_once_per_result(action, http):
    http.routes["/statuses"] = [{"id": 1, "state": "in_progress"}, {"id": 2, "state": "success"},
                                {"id": 3, "state": "success"}]
    http.routes["/pulls"] = [pull()]
    lines = action("deployment_status", **deploy("success"))
    assert lines == [f"🚀 **Beta** ist aktualisiert · **New map** · [#7](<{REPO}/pull/7>)"]
    assert action("deployment_status", **deploy("success", 3)) == lines
    assert action("deployment_status", **deploy("inactive", 4)) == lines
    assert action("deployment_status", **deploy("success", 2, "github-pages")) == lines
    assert "fehlgeschlagen" in action("deployment_status", **deploy("failure", 5))[-1]


def test_dead_webhook_warns_without_showing_the_address(action, http, monkeypatch, capsys):
    http.routes["/pulls/7"] = pull()
    real = git._http
    monkeypatch.setattr(git, "_http", lambda url, **kw: real(url, **kw) if "github" in url else
                        (_ for _ in ()).throw(http_error(404)))
    action("push", **push())
    out = capsys.readouterr().out
    assert "::warning" in out and "HTTP 404" in out and "secret" not in out


def test_without_the_secret_nothing_happens(action, http, monkeypatch):
    monkeypatch.setenv("DISCORD_GIT_WEBHOOK_URL", "")
    assert action("push", **push()) == [] and not http.calls


def test_git_script_needs_only_the_standard_library():
    code = ("import sys; sys.path.insert(0, '.'); import scripts.discord_git_log; "
            "assert not {'flask', 'game.config', 'game.db'} & set(sys.modules)")
    subprocess.run([sys.executable, "-c", code], check=True, cwd=Path(__file__).resolve().parents[1])


# ---- text -------------------------------------------------------------------

def test_foreign_text_stays_plain():
    assert plain("**a**_b_`c`") == r"\*\*a\*\*\_b\_\`c\`"
    assert plain("<@1> @everyone\nhttps://x.y") == r"\<\@1\> \@everyone https\:\/\/x\.y"
    assert plain("a\u202eb\u200b\n\n") == "ab" and plain("") == "?"
    assert plain("x" * 60) == "x" * 39 + "…"
