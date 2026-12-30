"""GC-SEASON-001: seasons follow each other, nothing earned or paid is lost, texts are never raw keys."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from game import battle_pass as bp
from game.db import db
from tests.test_liveops_retention import _player, liveops_db  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]
LOCALES = ("de", "en", "es", "fr", "pl", "pt", "ru", "tr")
START = 1_800_000_000.0
# UNI1 gave its first season 60 more days, once (bp._recover_expired_default_season_once): it really ends here.
END = START + (bp.DEFAULT_SEASON_DAYS + bp.DEFAULT_S1_RECOVERY_GRACE_DAYS) * 86400


def _season(now=START):
    conn = db()
    try:
        season = bp.get_active_season(conn, now=now)
        if now == START:
            season = bp.get_active_season(conn, now=START + bp.DEFAULT_SEASON_DAYS * 86400 + 1)
            assert season["ends_at"] == END
        conn.commit()
        return season
    finally:
        conn.close()


def _run(fn, *args, **kwargs):
    conn = db()
    try:
        out = fn(*args, conn=conn, **kwargs)
        conn.commit()
        return out
    finally:
        conn.close()


def _mail(uid):
    conn = db()
    try:
        rows = conn.execute(
            "SELECT id, subject, body, metadata_json FROM player_messages WHERE recipient_player_id = ? AND metadata_json LIKE '%bp_season%' ORDER BY id;",
            (uid,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def test_the_next_season_starts_once_and_everyone_is_told(liveops_db):  # noqa: F811
    uid = _player()
    assert _season()["number"] == 1
    assert bp.run_season_tick(now=END - 10 * 86400) == {"ok": True}
    assert bp.run_season_tick(now=END - 86400)["noticed"]
    assert bp.run_season_tick(now=END - 3600) == {"ok": True}
    assert bp.run_season_tick(now=END + 5)["started"] == 2
    assert bp.run_season_tick(now=END + 65) == {"ok": True}
    season = _season(END + 70)
    assert (season["number"], season["ended"], season["ends_at"]) == (2, False, END + 5 + 60 * 86400)
    assert [json.loads(m["metadata_json"])["event"] for m in _mail(uid)] == ["soon", "start"]
    assert bp.run_season_tick(now=season["ends_at"] + 1)["started"] == 3


def test_an_ended_season_offers_nothing_that_cannot_be_claimed(liveops_db):  # noqa: F811
    uid = _player()
    _season()
    _run(bp.apply_op_progress, uid, "building_complete", amount=99, now=END - 60)
    conn = db()
    conn.execute("UPDATE battle_pass_ops_progress SET progress = target WHERE player_id = ?;", (uid,))
    conn.commit()
    conn.close()

    def ops(now):
        state = _run(bp.serialize_for_client, uid, now=now)
        return [op["claimable"] for op in state["ops"]["daily"] + state["ops"]["weekly"]], state["season"]["ended"]

    before = _run(bp.claimable_count_for_nav, uid, now=END - 60)
    if before:  # same day before and after the end
        assert any(ops(END - 60)[0])
    assert ops(END + 60) == ([False] * 4, True)
    assert _run(bp.claimable_count_for_nav, uid, now=END + 60) == 0
    assert _run(bp.claim_op, uid, "op_build_1", now=END + 60)[1] == "season_inactive"


def test_earned_rewards_and_late_premium_survive_the_change(liveops_db):  # noqa: F811
    early, late, free = _player(), _player(), _player()
    _season()
    for uid in (early, late, free):
        _run(bp.credit_xp, uid, 300, now=START + 60)
    _run(bp.unlock_premium, early, now=START + 60)
    assert _run(bp.claim_battle_pass_reward, early, 1, "free", now=START + 90)[0]
    _run(bp.unlock_premium, late, now=END + 60)
    assert bp.run_season_tick(now=END + 120)["started"] == 2

    now = END + 200
    state = {uid: _run(bp.serialize_for_client, uid, now=now, include_tracks=True) for uid in (early, late, free)}
    assert [state[u]["premium_unlocked"] for u in (early, late, free)] == [False, True, False]
    assert all(s["level"] == 0 for s in state.values())
    assert [state[u]["previous"]["count"] for u in (early, late, free)] == [5, 6, 3]

    ok, reason, result = _run(bp.claim_leftovers, early, now=now)
    assert ok and result["count"] == 5 and result["reward"]["items"]
    assert _run(bp.claim_leftovers, early, now=now)[1] == "nothing_to_claim"
    assert _run(bp.serialize_for_client, early, now=now, include_tracks=True)["previous"] is None


def test_messages_are_shown_in_the_readers_language(liveops_db, monkeypatch):  # noqa: F811
    from game import system_messages
    from game.galactic_directives.results import results_view

    uid = _player()
    _season()
    bp.run_season_tick(now=END + 5)
    stored = _mail(uid)[0]
    seen = set()
    for locale in LOCALES:
        monkeypatch.setattr(system_messages, "current_locale", lambda locale=locale: locale)
        monkeypatch.setattr("game.i18n.current_locale", lambda locale=locale: locale)
        monkeypatch.setattr("game.galactic_directives.results.current_locale", lambda locale=locale: locale)
        message = system_messages.localize_message(
            {"subject": stored["subject"], "body": stored["body"], "metadata": json.loads(stored["metadata_json"])}
        )
        assert message["subject"] == system_messages.localize_subject(stored["subject"])
        assert "2" in message["subject"] and "{" not in message["subject"] + message["body"]
        seen.add(message["subject"])
        gd = system_messages.localize_subject("Galaktische Direktiven — Ergebnis 2026-10")
        assert "2026" in gd and "10" in gd and "%(" not in gd
        view = results_view({"galaxies": [{"galaxy": 1, "primary": "industrial", "primary_votes": 2, "secondary": None, "total_votes": 3}]})
        assert view[0]["winners"][0]["votes"] == 2 and "_" not in view[0]["winners"][0]["label"]
    assert len(seen) >= 7
    written = {"subject": "Season 2 hat begonnen", "body": "<p>x</p>", "metadata": {"kind": "bp_season"}, "sender_player_id": 5}
    assert system_messages.localize_message(dict(written)) == written


# ---------- V2 never shows a key instead of a text ----------
V2 = ROOT / "static" / "v2"
KEY = r"(?<![\w$])(?:C\.)?t\('([a-z0-9_]+)'(?!\s*\+)"


def _boot(locale="de"):
    from game.research import RESEARCH_TECHS
    from game.v2_world import _TEXT_KEYS, _TEXT_PREFIXES

    texts = json.loads((ROOT / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
    exact = set(_TEXT_KEYS) | set(RESEARCH_TECHS)
    return texts, {k for k in texts if k in exact or (k.startswith(_TEXT_PREFIXES) and not k.endswith("_desc"))}


@pytest.mark.parametrize("name", ["live", "hud", "sheet", "duel", "war", "gear", "dig", "pages"])
def test_the_world_receives_every_text_it_names(name):
    _, boot = _boot()
    source = (V2 / f"{name}.js").read_text(encoding="utf-8")
    assert {k for k in re.findall(KEY, source) if k not in boot} == set()


def test_every_hall_receives_every_text_it_names():
    from game.v2_pages import V2_PAGE_TEXTS

    texts, boot = _boot()
    source = (V2 / "decks.js").read_text(encoding="utf-8")
    marks = [(m.start(), m.group(1) or m.group(2)) for m in re.finditer(r"\n  (\w+): \{ scene|\nDEF\.(\w+) = ", source)]
    missing = {}
    for (start, hall), (end, _) in zip(marks, marks[1:] + [(len(source), None)]):
        body = source[start:end].split("\n// ")[0].split("\nconst ")[0]
        own = tuple(V2_PAGE_TEXTS.get(hall, ()))
        lost = {k for k in re.findall(KEY, body) if k not in texts or (k not in boot and not k.startswith(own or ("\0",)))}
        if lost:
            missing[hall] = sorted(lost)
    assert missing == {}


def test_a_missing_text_is_never_shown_as_a_key():
    source = (V2 / "live.js").read_text(encoding="utf-8")
    assert "words(d ?? k)" in source and "RAW.test(s)" in source


def test_directive_results_bring_their_words():
    from game.v2_pages import V2_PAGE_TEXTS

    assert "gd_results_" in V2_PAGE_TEXTS["messages"]
    texts, _ = _boot()
    assert {f"gd_results_{k}" for k in ("primary", "secondary", "tie", "votes")} <= set(texts)


def test_a_reward_window_opens_only_once():
    """The hall refreshes after a claim; a window that is already open must not fly in a second time."""
    source = (V2 / "decks.js").read_text(encoding="utf-8")
    assert not re.search(r"done: r => (?:\{[^}]*)?prize\(", source)
    assert "classList.add('still')" in source
    assert "#deck .prize.still" in (V2 / "world.css").read_text(encoding="utf-8")


def test_the_flight_window_can_take_ground_troops():
    source = (V2 / "live.js").read_text(encoding="utf-8")
    assert "troops: some(pop.crew)" in source and "v.troop_berths" in source
    app_source = (V2.parents[1] / "app.py").read_text(encoding="utf-8")
    assert 'preview["troop_berths"] = fleet_troop_berth_capacity(ships)' in app_source


@pytest.mark.parametrize(
    "universe, value, starts",
    [("", "", True), ("dev", "", True), ("uni1", "", False), ("uni1", "on", True), ("uni1", "off", False), ("dev", "off", False), ("uni1", "onn", False)],
)
def test_only_dev_starts_the_next_season_without_being_told(liveops_db, monkeypatch, universe, value, starts):  # noqa: F811
    monkeypatch.setenv("GC_UNIVERSE_KEY", universe)
    monkeypatch.setenv("GC_SEASON_AUTO_START", value)
    uid = _player()
    _season()
    out = bp.run_season_tick(now=END + 5)
    assert (out.get("started") == 2) is starts
    season = _season(END + 70)
    assert (season["number"], season["ended"], season["auto_next"]) == ((2, False, True) if starts else (1, True, False))
    assert len(_mail(uid)) == (1 if starts else 0)  # nobody is told about a season that does not come


@pytest.mark.parametrize("locale", LOCALES)
def test_without_auto_start_no_next_season_is_promised(locale):
    text = json.loads((ROOT / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
    assert "{next}" not in text["bp_season_open_end"] and "{date}" in text["bp_season_open_end"]
    assert "{n}" in text["bp_season_pause"]
    for name in ("templates/premium.html", "static/v2/decks.js"):
        source = (ROOT / name).read_text(encoding="utf-8")
        assert "auto_next" in source and "bp_season_pause" in source and "bp_season_open_end" in source, name
