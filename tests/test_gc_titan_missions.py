"""GC-TITAN-001: steerable titan missions. The server flies every mission again and pays only what it saw."""

from __future__ import annotations

import json
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from game import db as gdb
from game import models
from game import titan_missions as tm
from game.db import begin_write_transaction, commit, db, rollback
from game.titan_sim import TitanSim, replay

ROOT = Path(__file__).resolve().parents[1]
FRESH = {"weapon": 0, "armor": 0, "engine": 0, "core": 0, "mods": {}}


@pytest.fixture(scope="module")
def template_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("titan") / "t.db"
    env = {**os.environ, "GC_DB_PATH": str(path), "GC_SKIP_MIGRATION_CHECK": "1"}
    result = subprocess.run([sys.executable, str(ROOT / "migrate.py")], cwd=str(ROOT), capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr or result.stdout
    return path


@pytest.fixture
def me(template_db, tmp_path, monkeypatch):
    path = tmp_path / "t.db"
    shutil.copyfile(template_db, path)
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("GC_DB_PATH", str(path))
    monkeypatch.setenv("GC_TITAN_MISSIONS", "on")
    monkeypatch.setattr(gdb, "DB_PATH", path)
    monkeypatch.setattr(models, "DB_PATH", path)
    models.init_db()
    ok, _, user = models.create_user("titanflieger", "test-pass-123")
    assert ok
    uid = int(user["id"])
    models.ensure_player_and_homeworld(uid)
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO player_boss_companions (player_id, boss_key, tamed_at) VALUES (?, 'planet_eater', 1)", (uid,))
    return uid


def tx(work):
    conn = db()
    try:
        begin_write_transaction(conn)
        result = work(conn)
        (commit if not isinstance(result, dict) or result.get("ok") else rollback)(conn)
        return result
    finally:
        conn.close()


def sql(query, *args):
    conn = db()
    try:
        return [dict(row) for row in conn.execute(query, args).fetchall()]
    finally:
        conn.close()


def pilot(config, *, idle=False, seed=1):
    """A simple pilot: follow the nearest enemy, use the power when it is ready."""
    sim, log, last, rng = TitanSim(config), [], None, random.Random(seed)
    while not sim.over:
        x = y = b = 0
        if not idle:
            foes = [f for f in sim.foes if f["hp"] > 0]
            if foes:
                aim = min(foes, key=lambda f: abs(f["x"] - sim.x) + abs(f["y"] - sim.y) + f["z"] // 8)
                x, y = aim["x"] // 10 + rng.randint(-8, 8), aim["y"] // 10 + rng.randint(-8, 8)
            b = 2 if sim.en >= 1000 else int(sim.t % 60 == 0)
        now = (max(-240, min(240, x)), max(-130, min(130, y)), b)
        if now != last:
            log += [sim.t + 1, *now]
            last = now
        sim.step(*now)
    return log


def fly(uid, mission="convoy", boss="planet_eater", tier=1, *, idle=False, grade=None):
    began = time.time() - 600
    run = tx(lambda c: tm.start_run(uid, boss, mission, tier, conn=c, now=began))
    assert run["ok"], run
    log = tm.clean_log(json.loads(json.dumps(pilot(run["config"], idle=idle))))
    taken = tx(lambda c: tm.take_run(uid, run["run_id"], conn=c))
    verdict = tm.judge(taken["run"], log)
    assert verdict["ok"]
    if grade:
        verdict = {**verdict, "grade": grade}
    return run, tx(lambda c: tm.settle_run(uid, taken["run"], verdict, conn=c))


# ---------- the calculation ----------


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_browser_and_server_calculate_the_same_flight(tmp_path):
    cases = []
    sets = ({}, {"gun": "beam_lance", "hull": "repair_drones", "drive": "phase_fins", "core": "salvage_magnet"},
            {"gun": "missile_rack", "hull": "shield_ring", "drive": "thrusters", "core": "storm_reactor"}, {"gun": "twin_cannon", "hull": "armor_plates"})
    for i in range(16):
        have = {**{key: i % 11 for key in tm.TRACKS}, "mods": sets[i // 4]}
        config = tm.build_config(tm.TITANS[i % 4], list(tm.MISSIONS)[(i + i // 4) % 4], 1 + i % 10, have, seed=77 + i * 7654321)
        log = pilot(config, seed=i)
        cases.append({"c": config, "log": log, "r": replay(config, log)})
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    code = "const T=require('./static/v2/titansim.js');console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(process.argv[1])).map(e=>T.replay(e.c,e.log))))"
    out = subprocess.run(["node", "-e", code, str(path)], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [case["r"] for case in cases]


def test_flying_well_pays_and_doing_nothing_does_not():
    active, idle = [], []
    for i in range(8):
        config = tm.build_config(tm.TITANS[i % 4], list(tm.MISSIONS)[i % 4], 1, FRESH, seed=500 + i)
        for bucket, lazy in ((active, False), (idle, True)):
            result = replay(config, pilot(config, idle=lazy, seed=i))
            bucket.append(tm.grade_run({**result, "max_hp": config["hp"]}))
    assert all(run["grade"] == "D" for run in idle)
    assert sum(run["points"] for run in active) / 8 >= 55


def test_a_lost_titan_never_gets_better_than_c():
    best = {"killed": 10, "total": 10, "boss": 1, "hp": 100, "max_hp": 100, "got": 5, "drop": 5, "hits": 0}
    assert tm.grade_run({**best, "dead": 0})["grade"] == "S"
    assert tm.grade_run({**best, "dead": 1})["grade"] == "C"


@pytest.mark.parametrize("log", [None, "x", [1, 2, 3], [1, 0, 0, 4], [1, 9999, 0, 0], [2, 0, 0, 0, 2, 0, 0, 0], [1, 0.5, 0, 0], [1, True, 0, 0], [1, 0, 0, 0] * 9000])
def test_broken_logs_are_refused(log):
    assert tm.clean_log(log) is None


# ---------- one run, one reward ----------


def test_a_finished_flight_pays_exactly_once(me):
    run, body = fly(me)
    assert body["ok"] and body["loot"]["shards"] >= tm.LOOT["D"]["shards"]
    assert sql("SELECT shards FROM titan_wallet WHERE player_id = ?", me)[0]["shards"] == body["loot"]["shards"]
    again = tx(lambda c: tm.take_run(me, run["run_id"], conn=c))
    assert again["done"]["loot"] == body["loot"]
    assert tx(lambda c: tm.settle_run(me, {"id": run["run_id"], "tier": 1, "mission": "convoy"}, {"grade": "S", "points": 99, "parts": {}, "result": {"score": 1}}, conn=c))["error"] == "run_gone"
    assert sql("SELECT shards FROM titan_wallet WHERE player_id = ?", me)[0]["shards"] == body["loot"]["shards"]


def test_a_flight_cannot_be_finished_faster_than_it_lasts(me):
    run = tx(lambda c: tm.start_run(me, "planet_eater", "convoy", 1, conn=c))
    taken = tx(lambda c: tm.take_run(me, run["run_id"], conn=c))
    assert tm.judge(taken["run"], pilot(run["config"]))["error"] == "too_fast"
    assert tx(lambda c: tm.take_run(me, run["run_id"], conn=c))["error"] == "busy"
    assert tx(lambda c: tm.take_run(me + 1, run["run_id"], conn=c))["error"] == "run_gone"


def test_full_loot_is_limited_per_day(me):
    paid = [fly(me, grade="A")[1] for _ in range(tm.FULL_RUNS_PER_DAY + 1)]
    assert [bool(body["full"]) for body in paid] == [True] * tm.FULL_RUNS_PER_DAY + [False]
    assert all(body["loot"]["tokens"] == 1 and body["loot"]["metal"] > 0 for body in paid[:-1])
    assert paid[-1]["loot"] == {"shards": tm.LOOT["A"]["shards"] * tm.LATE_SHARDS_PCT // 100}


def test_tiers_open_one_after_another(me):
    assert tx(lambda c: tm.start_run(me, "planet_eater", "convoy", 2, conn=c))["error"] == "tier_locked"
    assert fly(me, grade="A")[1]["tier_opened"] == 2
    assert fly(me, tier=2, grade="B")[1]["tier_opened"] == 0
    assert tx(lambda c: tm.start_run(me, "planet_eater", "convoy", 3, conn=c))["error"] == "tier_locked"
    assert tx(lambda c: tm.start_run(me, "planet_eater", "nest", 2, conn=c))["error"] == "tier_locked"


def test_only_an_own_titan_flies(me):
    assert tx(lambda c: tm.start_run(me, "void_titan", "convoy", 1, conn=c))["error"] == "not_owned"
    assert tx(lambda c: tm.start_run(me, "planet_eater", "nope", 1, conn=c))["error"] == "invalid_mission"


# ---------- workshop ----------


def test_upgrades_and_mods_cost_shards_and_change_the_flight(me):
    do = lambda action, key: tx(lambda c: tm.change_titan(me, "planet_eater", action, key, conn=c))
    assert do("upgrade", "weapon")["error"] == "shards"
    tx(lambda c: c.execute("INSERT INTO titan_wallet (player_id, shards) VALUES (?, 440)", (me,)))
    state = lambda: (lambda c: (tm.build_state(me, conn=c), c.close())[0])(db())
    before = state()["titans"][0]["stats"]
    assert do("upgrade", "weapon")["ok"] and do("buy", "twin_cannon")["ok"]
    now = state()
    assert now["shards"] == 440 - tm.UPGRADE_COST[0] - tm.MODS["twin_cannon"]["cost"]
    assert now["titans"][0]["stats"]["dmg"] > before["dmg"] and now["titans"][0]["mods"] == {"gun": "twin_cannon"}
    assert do("buy", "twin_cannon")["error"] == "owned" and do("mount", "beam_lance")["error"] == "not_bought"
    assert do("buy", "beam_lance")["ok"] and state()["titans"][0]["mods"] == {"gun": "beam_lance"}
    assert do("unmount", "beam_lance")["ok"] and state()["titans"][0]["mods"] == {}
    assert do("upgrade", "weapon")["error"] == "shards" and do("upgrade", "mods")["error"] == "invalid"


# ---------- salvage ----------


def lose(uid, ships=None, **extra):
    meta = {"attacker_id": uid, "defender_id": uid + 50, "defender_name": "Gegner", "winner": "defender", "fleet_id": 77, "target_coords": "[1:2:3]",
            "attacker_losses": ships or {"falcon_interceptor": 200}, **extra}
    tx(lambda c: c.execute("INSERT INTO player_messages (recipient_player_id, sender_name, category, subject, body, is_read, is_archived, metadata_json, created_at) VALUES (?, 'x', 'combat', 'x', 'x', 0, 0, ?, ?)", (uid, json.dumps(meta), int(time.time()) - 900)))


def test_salvage_returns_part_of_a_lost_fleet_once(me):
    assert tx(lambda c: tm.start_run(me, "planet_eater", "salvage", 1, conn=c))["error"] == "nothing_lost"
    lose(me)
    body = fly(me, "salvage", grade="B")[1]
    assert body["loot"]["ships"] == {"falcon_interceptor": 200 * tm.LOOT["B"]["ships"] // 100}
    assert sql("SELECT SUM(amount) AS n FROM planet_ships WHERE ship_key = 'falcon_interceptor'")[0]["n"] == 200 * tm.LOOT["B"]["ships"] // 100
    assert tx(lambda c: tm.start_run(me, "planet_eater", "salvage", 1, conn=c))["error"] == "nothing_lost"


def test_salvage_reads_the_weak_point_once_combat_types_exist(me, monkeypatch):
    calls = []
    fake = type(sys)("game.combat_types")
    fake.grant_intel = lambda player, target, level, *, conn, source: (calls.append((player, target, level, source)), (True, ""))[1]
    monkeypatch.setitem(sys.modules, "game.combat_types", fake)
    lose(me)
    report = sql("SELECT MAX(id) AS id FROM player_messages WHERE category = 'combat'")[0]["id"]
    assert fly(me, "salvage", grade="A")[1]["loot"]["intel"] == {"level": 2, "enemy": "Gegner"}
    assert calls == [(me, me + 50, 2, report)]


def test_salvage_needs_an_own_titan(me):
    lose(me)
    tx(lambda c: c.execute("DELETE FROM player_boss_companions WHERE player_id = ?", (me,)))
    assert all(tx(lambda c, b=boss: tm.start_run(me, b, "salvage", 1, conn=c))["error"] == "not_owned" for boss in tm.TITANS)


def test_a_won_fight_is_no_salvage(me):
    lose(me, winner="attacker")
    assert tx(lambda c: tm.start_run(me, "planet_eater", "salvage", 1, conn=c))["error"] == "nothing_lost"


# ---------- web ----------


@pytest.fixture
def web(me):
    import app as game_app

    game_app.app.config["TESTING"] = True
    client = game_app.app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = me
    return client


def test_everything_is_hidden_while_the_flag_is_off(web, monkeypatch):
    monkeypatch.delenv("GC_TITAN_MISSIONS", raising=False)
    for action in ("start", "finish", "workshop"):
        assert web.post(f"/api/titan/{action}", json={}).status_code == 404
    monkeypatch.setenv("GC_V2_WORLD", "on")
    assert '"hangar"' not in web.get("/v2").get_data(as_text=True)


def test_the_whole_way_over_the_web(web, me, monkeypatch):
    bad = web.post("/api/titan/start", json={"boss_key": "planet_eater", "mission": "convoy", "tier": "1"})
    assert bad.status_code == 400 and bad.get_json()["error"] == "titan_invalid_mission"
    run = web.post("/api/titan/start", json={"boss_key": "planet_eater", "mission": "convoy", "tier": 1}).get_json()
    log = pilot(run["config"])
    early = web.post("/api/titan/finish", json={"run_id": run["run_id"], "log": log})
    assert early.status_code == 400 and early.get_json()["error"] == "titan_too_fast"
    assert not sql("SELECT id FROM titan_runs WHERE player_id = ?", me)
    run = web.post("/api/titan/start", json={"boss_key": "planet_eater", "mission": "convoy", "tier": 1}).get_json()
    tx(lambda c: c.execute("UPDATE titan_runs SET started_at = started_at - 300"))
    first = web.post("/api/titan/finish", json={"run_id": run["run_id"], "log": pilot(run["config"]), "grade": "S", "points": 100}).get_json()
    assert first["ok"] and first["points"] < 100
    assert web.post("/api/titan/finish", json={"run_id": run["run_id"], "log": []}).get_json()["loot"] == first["loot"]
    monkeypatch.setenv("GC_V2_WORLD", "on")
    assert '"hangar"' in web.get("/v2").get_data(as_text=True)
    page = web.get("/api/v2/page/hangar")
    assert page.status_code == 200 and "planet_eater" in page.get_data(as_text=True)
