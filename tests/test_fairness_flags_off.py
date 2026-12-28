"""GC-FAIRNESS: with all three flags off every fight and every answer is the one from before.

``scenario`` only uses functions and routes that existed before the package. ``python -m
tests.test_fairness_flags_off out.json`` writes its result, so two versions of the game can be compared.
"""
from __future__ import annotations

import json
import random
import re
import sys
import time

import pytest

FLAGS = ("GC_COMBAT_TYPES", "GC_COMBAT_HONOR", "GC_FLEET_EVADE")
NEW_WORDS = re.compile(r"combat_types|combat_weapon|combat_shield|honou?r|evade|intel_revealed|duel", re.I)
STRONG = {"falcon_interceptor": 60, "ironclad_frigate": 10}
WEAK = {"falcon_interceptor": 20, "ironclad_frigate": 3}
WALLS = {"slug_launcher": 5}


def _player(conn, name):
    from game.models import create_user, ensure_player_and_homeworld, get_planets_by_player

    conn.commit()
    ok, err, user = create_user(name, "test-pass-123")
    assert ok, err
    uid = int(user["id"])
    ensure_player_and_homeworld(uid, player_name=name, conn=conn)
    planet = int(get_planets_by_player(uid, conn=conn)[0]["id"])
    conn.execute(
        "UPDATE planets SET metal = 50000, crystal = 50000, fuel_cells = 5000000 WHERE id = ?;", (planet,)
    )
    conn.commit()
    return uid, planet


def scenario():
    """A strong attack on a weaker player and a weak one on a stronger player, seen through the routes."""
    import app as app_module
    from game.db import db
    from game.fleet import add_planet_ships, process_fleet_tick
    from game.messages import get_message, list_messages
    from game.models import set_planet_defense

    random.seed(7)
    conn = db()
    me, other = _player(conn, "Pilotone"), _player(conn, "Pilottwo")
    out = {}
    try:
        for i, uid_score in enumerate(((me, 10_000), (other, 3_000))):
            conn.execute("DELETE FROM player_scores WHERE player_id = ?;", (uid_score[0][0],))
            conn.execute(
                "INSERT INTO player_scores (player_id, score_total) VALUES (?, ?);", (uid_score[0][0], uid_score[1])
            )
            # fixed places: flight time and fuel must not depend on the random home
            conn.execute("UPDATE planets SET galaxy = 1, system = ?, position = 7 WHERE id = ?;", (40 + i, uid_score[0][1]))
        conn.commit()
        for step, (a, d, ships, home) in enumerate(((me, other, STRONG, WEAK), (other, me, WEAK, STRONG))):
            add_planet_ships(a[1], a[0], ships, conn=conn)
            add_planet_ships(d[1], d[0], home, conn=conn)
            set_planet_defense(d[1], WALLS, conn=conn)
            conn.commit()
            client = app_module.app.test_client()
            with client.session_transaction() as sess:
                sess["user_id"], sess["active_planet_id"] = a[0], a[1]
            order = {
                "mission_type": "attack", "ships": ships, "speed_percent": 100, "origin_planet_id": a[1],
                "target_galaxy": 1, "target_system": 41 - step, "target_position": 7,
                "combat_weapon": "beam", "combat_shield": "mirror",
            }
            fight = {"attacker_ships": ships, "defender_ships": home, "defender_defense": WALLS, "seed": 5}
            extra = {"attacker_types": {"weapon": "beam"}, "honor": {"before": -40, "target": "weaker"}}
            out[f"simulator{step}"] = client.post("/api/combat-simulator/run", json=fight).get_json()
            out[f"simulator_extra{step}"] = client.post("/api/combat-simulator/run", json={**fight, **extra}).get_json()
            out[f"preview{step}"] = client.post("/api/fleet/preview", json=order).get_json()
            sent = out[f"send{step}"] = client.post("/api/fleet/send", json=order).get_json()
            assert sent["ok"], sent
            out[f"state{step}"] = client.get("/api/fleet/state").get_json()
            conn.execute(
                "UPDATE fleet_movements SET arrival_at = ? WHERE player_id = ? AND mission_type = 'attack';",
                (time.time() - 1, a[0]),
            )
            conn.commit()
            process_fleet_tick(player_id=a[0], conn=conn)
            conn.commit()
            for who, (uid, _planet) in (("attacker", a), ("defender", d)):
                newest = max(m["id"] for m in list_messages(uid, category="combat")["data"]["messages"])
                out[f"report{step}_{who}"] = get_message(uid, newest, mark_read=False)["data"]["message"]
            for uid, _planet in (me, other):
                conn.execute("DELETE FROM planet_ships WHERE planet_id IN (?, ?);", (me[1], other[1]))
                conn.execute("DELETE FROM fleet_movements WHERE player_id = ?;", (uid,))
            conn.commit()
    finally:
        conn.close()
    return json.loads(json.dumps(out))


def _world(path, setenv):
    import game.db as gdb
    from game.models import init_db

    setenv("GC_DB_PATH", str(path))
    setenv("GC_SKIP_MIGRATION_CHECK", "1")
    setenv("GC_V2_WORLD", "on")
    gdb._DB_PATH = None
    init_db()
    import migrate

    migrate.main()


@pytest.fixture
def world(tmp_path, monkeypatch):
    import game.db as gdb

    for flag in FLAGS:
        monkeypatch.delenv(flag, raising=False)
        monkeypatch.delenv(flag + "_USER_IDS", raising=False)
    _world(tmp_path / "off.db", monkeypatch.setenv)
    yield
    gdb._DB_PATH = None


def test_all_three_flags_are_off_by_default(world):
    from game import config

    assert not config.combat_types_enabled()
    assert config.combat_honor_mode() == "off" and not config.is_combat_honor_enabled_for(1)
    assert config.fleet_evade_mode() == "off" and not config.is_fleet_evade_enabled_for(1)


def test_no_new_rule_runs_and_no_answer_changes(world, monkeypatch):
    from game import combat, combat_honor, combat_types, fleet_evade

    def never(*_a, **_k):
        raise AssertionError("fairness rule used while its flag is off")

    for module, names in (
        (combat_types, ("store_fleet_choice", "battle_types_for_movement", "after_battle", "report_block", "spy_block")),
        (combat_honor, ("attack_preview", "note_attack_sent", "open_fight", "close_fight", "credited_attacker_losses")),
        (fleet_evade, ("on_attack_arrival", "report_block", "failed_line")),
        (combat, ("resolve_battle_types", "strength_ratio", "_scaled_shooters")),
    ):
        for name in names:
            monkeypatch.setattr(module, name, never)
    out = scenario()
    assert out["report0_attacker"]["metadata"]["winner"] == "attacker"
    assert out["simulator0"] == out["simulator_extra0"] and out["simulator1"] == out["simulator_extra1"]
    found = NEW_WORDS.findall(json.dumps(out))
    assert not found, sorted(set(found))


def test_new_routes_do_not_exist_for_players(world):
    import app as app_module
    from game.db import db

    conn = db()
    uid, planet = _player(conn, "Pilotone")
    conn.close()
    client = app_module.app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = uid
    for url in (f"/api/combat-types?planet_id={planet}", f"/api/combat-types/target?planet_id={planet}",
                "/api/combat-honor", f"/api/fleet-evade?planet_id={planet}"):
        assert client.get(url).status_code == 404, url
    for url in ("/api/combat-types/planet", "/api/fleet-evade/planet"):
        body = {"planet_id": planet, "weapon": "beam", "shield": "mirror", "mode": "evade_always"}
        assert client.post(url, json=body).status_code == 404, url


if __name__ == "__main__":
    import os
    import tempfile

    for name in FLAGS:
        os.environ.pop(name, None)
    _world(os.path.join(tempfile.mkdtemp(), "off.db"), os.environ.__setitem__)
    with open(sys.argv[1], "w", encoding="utf-8") as fh:
        json.dump(scenario(), fh, indent=1, sort_keys=True, ensure_ascii=False)
