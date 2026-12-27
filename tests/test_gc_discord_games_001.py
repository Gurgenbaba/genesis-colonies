"""GC-DISCORD-GAMES-001 — signed requests, one payout per day, quiz, hunt, weekly task, giveaways."""

from __future__ import annotations

import json
import time
import uuid
from datetime import date, datetime

import pytest
from nacl.signing import SigningKey

from game import discord_games as games
from game import discord_interactions as di
from game.db import begin_write_transaction, commit, db
from game.discord_games_quiz import catalog, question_for
from game.models import create_user, ensure_player_and_homeworld, init_db
from game.timekeeper import get_balance

GUILD, CHANNEL = "900000000000000001", "900000000000000002"
# A Wednesday noon in Berlin, so a whole week of days lies around it.
NOW = datetime(2027, 1, 13, 12, 0, tzinfo=games.DAY_TZ).timestamp()
KEY = SigningKey.generate()


def snowflake(age_days: float = 400) -> str:
    made = int((NOW - age_days * 86400) * 1000) - games.DISCORD_EPOCH_MS
    return str((made << 22) + uuid.uuid4().int % 4_000_000)


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("GC_DB_PATH", str(tmp_path / "discord.db"))
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("SECRET_KEY", "discord-games-test-secret-key-32-bytes")
    monkeypatch.setenv("GC_DISCORD_GAMES", "on")
    monkeypatch.setenv("DISCORD_PUBLIC_KEY", KEY.verify_key.encode().hex())
    monkeypatch.setenv("DISCORD_GAMES_GUILD_ID", GUILD)
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://localhost:5190")
    import game.db as gdb
    gdb._DB_PATH = None
    init_db()
    import migrate
    migrate.main()
    yield
    gdb._DB_PATH = None


def player(discord_id: str | None = None) -> tuple[int, str]:
    ok, error, row = create_user(f"dg_{uuid.uuid4().hex[:10]}", "pass-discord-123")
    assert ok, error
    uid, did = int(row["id"]), discord_id or snowflake()
    ensure_player_and_homeworld(uid, player_name="Pilot")
    sql("UPDATE users SET discord_id = ? WHERE id = ?;", (did, uid))
    return uid, did


def sql(query: str, args=()):
    conn = db()
    try:
        rows = conn.execute(query, args)
        rows = rows.fetchall() if query.lstrip().upper().startswith("SELECT") else None
        conn.commit()
        return rows
    finally:
        conn.close()


def balance(uid: int) -> int:
    conn = db()
    try:
        return get_balance(uid, conn=conn)
    finally:
        conn.close()


def call(did: str, *, command: str = "", button: str = "", now: float = NOW, locale: str = "de", admin=False, **extra):
    data = {"name": command, "options": extra.pop("options", [])} if command else {"custom_id": button}
    return di.handle_interaction({
        "id": extra.pop("id", uuid.uuid4().hex), "type": di.COMMAND if command else di.COMPONENT,
        "guild_id": GUILD, "channel_id": CHANNEL, "locale": locale, "data": data,
        "member": {"user": {"id": did}, "permissions": "8" if admin else "2048"}, **extra,
    }, now=now)


def text(reply) -> str:
    data = reply["data"]
    return data.get("content") or data["embeds"][0]["description"]


def buttons(reply):
    return [b for row in reply["data"]["components"] for b in row["components"]]


# ---- requests ---------------------------------------------------------------

def _post(client, payload, *, key=KEY, ts=None):
    body, stamp = json.dumps(payload).encode(), str(int(time.time()) if ts is None else ts)
    return client.post("/api/discord/interactions", data=body, headers={
        "Content-Type": "application/json", "X-Signature-Timestamp": stamp,
        "X-Signature-Ed25519": key.sign(stamp.encode() + body).signature.hex(),
    })


def test_only_signed_fresh_requests_are_answered(world, monkeypatch):
    from app import app

    client = app.test_client()
    assert _post(client, {"type": 1}).get_json() == {"type": 1}
    assert _post(client, {"type": 1}, key=SigningKey.generate()).status_code == 401
    assert _post(client, {"type": 1}, ts=time.time() // 1 - 3600).status_code == 401
    assert client.post("/api/discord/interactions", data=b"{}").status_code == 401
    monkeypatch.setenv("GC_DISCORD_GAMES", "")
    assert _post(client, {"type": 1}).status_code == 404


def test_other_servers_cannot_pay_out(world):
    uid, did = player()
    for kwargs in ({"command": "daily"}, {"command": "giveaway", "admin": True}):
        reply = call(did, guild_id="900000000000000099", **kwargs)
        assert text(reply) == di.TEXT["de"]["wrong_server"]
    assert balance(uid) == 0 and not sql("SELECT id FROM discord_giveaways;")


def test_both_languages_have_the_same_texts():
    assert di.TEXT["de"].keys() == di.TEXT["en"].keys()


def test_channel_decides_the_language(world, monkeypatch):
    _, did = player()
    assert "Tagesbonus" in str(call(did, command="progress", locale="de"))
    monkeypatch.setenv("DISCORD_GAMES_CHANNEL_EN", CHANNEL)
    assert "Daily bonus" in str(call(did, command="progress", locale="de"))


# ---- who may play -----------------------------------------------------------

def test_unlinked_banned_and_brand_new_accounts_are_refused(world):
    reply = call(snowflake(), command="daily")
    assert text(reply) == di.TEXT["de"]["not_linked"]
    assert buttons(reply)[0]["url"].endswith("/auth/discord/link")

    uid, did = player()
    sql("UPDATE players SET banned_until = ? WHERE id = ?;", (int(NOW) + 60, uid))
    assert text(call(did, command="daily")) == di.TEXT["de"]["banned"]

    young, young_did = player(snowflake(age_days=3))
    assert "14 Tage" in text(call(young_did, command="daily"))
    assert balance(uid) == balance(young) == 0


# ---- daily and weekly -------------------------------------------------------

def test_daily_pays_once_per_day(world):
    uid, did = player()
    call(did, command="daily")
    assert text(call(did, button="go:daily")).startswith(di.TEXT["de"]["daily_taken"])
    assert balance(uid) == games.DAILY_SEC
    call(did, command="daily", now=NOW + 86400)
    assert balance(uid) == 2 * games.DAILY_SEC


def test_relinking_the_discord_account_does_not_pay_twice(world):
    first, did = player()
    call(did, command="daily")
    sql("UPDATE users SET discord_id = NULL WHERE id = ?;", (first,))
    second, _ = player(did)
    call(did, command="daily")
    assert balance(first) == games.DAILY_SEC and balance(second) == 0


def test_weekly_task_pays_once_after_five_days(world):
    uid, did = player()
    monday = NOW - 2 * 86400
    for day in range(4):
        call(did, command="daily", now=monday + day * 86400)
    assert balance(uid) == 4 * games.DAILY_SEC
    assert "+1 Std." in text(call(did, command="daily", now=monday + 4 * 86400))
    for day in (5, 6):
        call(did, command="daily", now=monday + day * 86400)
    assert balance(uid) == 7 * games.DAILY_SEC + games.WEEK_SEC


# ---- holidays ---------------------------------------------------------------

def at(year, month, day, hour=12):
    return datetime(year, month, day, hour, 0, tzinfo=games.DAY_TZ).timestamp()


def test_holiday_calendar():
    for year, month, day in ((2024, 3, 31), (2025, 4, 20), (2026, 4, 5), (2027, 3, 28), (2038, 4, 25)):
        assert games.easter_sunday(year) == date(year, month, day)
        assert games.holiday(at(year, month, day))["key"] == "easter"
        assert games.holiday(at(year, month, day) + 86400)["key"] == "easter"
        assert games.holiday(at(year, month, day) + 2 * 86400) is None
    assert games.holiday(at(2026, 12, 31, 0))["key"] == games.holiday(at(2026, 12, 31, 23))["key"] == "new_years_eve"
    assert games.holiday(at(2027, 1, 1, 0))["key"] == "new_year" and games.holiday(at(2027, 1, 2, 0)) is None
    for key in {k for k, _ in games.HOLIDAYS.values()} | {"easter"}:
        assert di.TEXT["de"][key] and di.TEXT["en"][key]


def test_new_years_eve_doubles_and_gives_one_gift(world):
    uid, did = player()
    eve = at(2026, 12, 31)
    assert "Dein Geschenk: +2 Std." in text(call(did, command="daily", now=eve))
    call(did, command="daily", now=eve + 3600)
    assert balance(uid) == 2 * games.DAILY_SEC + 2 * 3600

    day = games.day_id(eve)
    call(did, button=f"quiz:{day}:{question_for(did, day)['answer']}", now=eve)
    board = call(did, command="hunt", now=eve)
    assert board["data"]["embeds"][0]["title"] == "Feuerwerk-Jagd"
    rocks = sql("SELECT asteroids FROM discord_hunts WHERE player_id = ?;", (uid,))[0]["asteroids"].split(",")
    for cell in rocks:
        board = call(did, button=f"hunt:{day}:{cell}", now=eve)
    assert "+30 Min." in text(board) and di.FIREWORK in str(board)
    assert balance(uid) == 2 * (games.DAILY_SEC + games.QUIZ_SEC + games.HUNT_REWARD_SEC[3]) + 2 * 3600

    before = balance(uid)
    call(did, command="daily", now=at(2027, 1, 1, 0))
    assert balance(uid) == before + 2 * games.DAILY_SEC + 3 * 3600


# ---- quiz -------------------------------------------------------------------

def test_every_question_works_in_both_languages():
    ids = [q["id"] for q in catalog()]
    assert len(ids) == len(set(ids)) >= 40
    for q in catalog():
        for lang in ("de", "en"):
            assert q["text"][lang].strip() and len(q["right"][lang]) <= 80
            assert q["right"][lang] not in [w[lang] for w in q["wrong"]]
        assert len(q["wrong"]) >= 3


def test_quiz_one_try_and_no_hint_in_the_buttons(world):
    uid, did = player()
    day = games.day_id(NOW)
    shown = call(did, command="quiz")
    assert len({b["style"] for b in buttons(shown)}) == 1
    right = question_for(did, day)["answer"]
    wrong = (right + 1) % 4
    assert "Leider falsch" in text(call(did, button=f"quiz:{day}:{wrong}"))
    assert di.TEXT["de"]["quiz_taken"] in text(call(did, button=f"quiz:{day}:{right}"))
    assert balance(uid) == 0

    tomorrow = NOW + 86400
    day = games.day_id(tomorrow)
    assert text(call(did, button=f"quiz:{day}:0", now=NOW)) == di.TEXT["de"]["old_day"]
    call(did, button=f"quiz:{day}:{question_for(did, day)['answer']}", now=tomorrow)
    assert balance(uid) == games.QUIZ_SEC


# ---- hunt -------------------------------------------------------------------

def _hunt(uid, did, hit: int):
    """Hit `hit` asteroids, spend the other shots on empty fields."""
    day = games.day_id(NOW)
    reply = call(did, command="hunt")
    rocks = [int(c) for c in sql("SELECT asteroids FROM discord_hunts WHERE player_id = ?;", (uid,))[0]["asteroids"].split(",")]
    empty = [c for c in range(16) if c not in rocks]
    assert {b["label"] for b in buttons(reply)} == {"·"}
    for cell in (rocks[:hit] + empty)[: 3 if hit == 3 else games.HUNT_SHOTS]:
        reply = call(did, button=f"hunt:{day}:{cell}")
    return reply


@pytest.mark.parametrize("hit", [0, 1, 2, 3])
def test_hunt_pays_by_hits_and_only_once(world, hit):
    uid, did = player()
    reply = _hunt(uid, did, hit)
    assert all(b["disabled"] for b in buttons(reply))
    assert balance(uid) == games.HUNT_REWARD_SEC[hit]
    for cell in range(16):
        call(did, button=f"hunt:{games.day_id(NOW)}:{cell}")
    assert balance(uid) == games.HUNT_REWARD_SEC[hit]
    assert "vorbei" in text(call(did, command="hunt"))


def test_hunt_numbers_count_the_neighbours_and_hide_the_rest(world):
    uid, did = player()
    call(did, command="hunt")
    sql("UPDATE discord_hunts SET asteroids = '0,2,15' WHERE player_id = ?;", (uid,))
    reply = call(did, button=f"hunt:{games.day_id(NOW)}:5")
    assert [b.get("label") for b in buttons(reply)].count("2") == 1
    assert di.ASTEROID not in str(reply)
    reply = call(did, button=f"hunt:{games.day_id(NOW)}:15")
    assert buttons(reply)[15]["emoji"]["name"] == di.ASTEROID


# ---- giveaways --------------------------------------------------------------

def _giveaway(did, minutes=60, winners=2, hours=1, admin=True, **extra):
    options = [{"name": n, "value": v} for n, v in (("minutes", minutes), ("winners", winners), ("hours", hours))]
    return call(did, command="giveaway", admin=admin, options=options, **extra)


@pytest.fixture
def sent(monkeypatch):
    calls = []
    monkeypatch.setattr("game.discord_support._discord_bot_post_json", lambda p, d: calls.append(("POST", p, d)) or "{}")
    monkeypatch.setattr("game.discord_support._discord_bot_patch_json", lambda p, d: calls.append(("PATCH", p, d)) or "{}")
    return calls


def test_only_administrators_start_giveaways_within_limits(world):
    _, did = player()
    assert text(_giveaway(did, admin=False)) == di.TEXT["de"]["admin_only"]
    assert text(call(did, command="panel")) == di.TEXT["de"]["admin_only"]
    for bad in ({"minutes": 0}, {"minutes": 72 * 60 + 1}, {"winners": 21}, {"hours": 0}):
        assert "geht nicht" in text(_giveaway(did, **bad))
    assert not sql("SELECT id FROM discord_giveaways;")


def test_giveaway_draws_pays_and_announces_once(world, sent):
    host = player()[1]
    _giveaway(host, id="777")
    _giveaway(host, id="777")  # Discord repeats a request: still one giveaway
    people = [player() for _ in range(5)]
    for _, did in people:
        call(did, button="gw:777", message={"id": "555"})
        assert "schon dabei" in text(call(did, button="gw:777", message={"id": "555"}))
    banned = people[0][0]
    sql("UPDATE players SET banned_until = ? WHERE id = ?;", (int(NOW) + 10**6, banned))

    assert di.run_giveaway_tick(NOW + 60)["drawn"] == 0
    assert di.run_giveaway_tick(NOW + 3601) == {"ok": True, "drawn": 1, "announced": 1}
    assert di.run_giveaway_tick(NOW + 3700)["announced"] == 0
    won = [uid for uid, _ in people if balance(uid) == 3600]
    assert len(won) == 2 and banned not in won and sum(balance(uid) for uid, _ in people) == 7200

    post, patch = sent
    assert post[2]["allowed_mentions"]["parse"] == [] and len(post[2]["allowed_mentions"]["users"]) == 2
    assert patch[1].endswith("/messages/555") and buttons({"data": patch[2]})[0]["disabled"]
    assert text(call(people[1][1], button="gw:777")) == di.TEXT["de"]["giveaway_over"]


def test_failed_announcement_is_retried_without_paying_again(world, sent, monkeypatch):
    _giveaway(player()[1], id="778", winners=1)
    uid, did = player()
    call(did, button="gw:778", message={"id": "1"})

    def broken(*_):
        raise OSError("offline")

    with monkeypatch.context() as patch:
        patch.setattr("game.discord_support._discord_bot_post_json", broken)
        assert di.run_giveaway_tick(NOW + 3601) == {"ok": True, "drawn": 1, "announced": 0}
    assert di.run_giveaway_tick(NOW + 3661) == {"ok": True, "drawn": 0, "announced": 1}
    assert balance(uid) == 3600


# ---- account deletion -------------------------------------------------------

def test_deleting_the_account_forgets_the_discord_id(world):
    from game.options import hard_delete_player_account

    uid, did = player()
    call(did, command="daily")
    call(did, command="hunt")
    conn = db()
    begin_write_transaction(conn)
    hard_delete_player_account(uid, conn=conn)
    commit(conn)
    conn.close()
    for table in ("discord_game_claims", "discord_hunts", "discord_giveaway_entries"):
        assert not sql(f"SELECT * FROM {table} WHERE discord_id = ?;", (did,))


def test_commands_fit_discords_limits():
    for command in di.command_definitions():
        for part in (command, *command.get("options", [])):
            assert part["name"] == part["name"].lower() and len(part["name"]) <= 32
            assert len(part["description"]) <= 100 and len(part["description_localizations"]["de"]) <= 100
    admin = {c["name"] for c in di.command_definitions() if c.get("default_member_permissions") == "8"}
    assert admin == {"panel", "giveaway"}
