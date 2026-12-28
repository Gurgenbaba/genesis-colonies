"""GC-COMBAT-TYPES-001: selectable weapon and shield types (docs/GC_COMBAT_TYPES.md)."""
from __future__ import annotations

import json
import random
import time
import uuid
from pathlib import Path

import pytest

import game.db as gdb
from game import combat_types as ct
from game.combat import attacker_stacks_from_fleet, defender_stacks_from_planet, simulate_battle
from game.combat_simulator import run_combat_simulation, run_monte_carlo_simulation
from game.db import db
from game.fleet import (
    _row_to_movement,
    add_planet_ships,
    build_radar_contacts,
    list_active_movements,
    process_fleet_tick,
    send_fleet,
)
from game.messages import get_message, list_messages
from game.models import create_user, init_db, ensure_player_and_homeworld, get_planets_by_player

ATTACK = {"falcon_interceptor": 60, "ironclad_frigate": 10, "spark_drone": 20}
RIGHT = ct.BattleTypes("missile", "interceptor", "beam", "mirror")


# ------------------------------------------------------------------ pure rules


def _fight(attacker, defender, seed=1, **kw):
    return simulate_battle(
        attacker_stacks_from_fleet(attacker),
        defender_stacks_from_planet(defender, {}),
        rng=random.Random(seed),
        **kw,
    )


def _core(result):
    return result.winner, result.rounds, result.attacker_losses, result.defender_losses


def test_counter_circle_is_complete():
    for weapon in ct.WEAPON_TYPES:
        assert sorted(ct.matchup(weapon, s) for s in ct.SHIELD_TYPES) == ["neutral", "strong", "weak"]
    for shield in ct.SHIELD_TYPES:
        assert sorted(ct.matchup(w, shield) for w in ct.WEAPON_TYPES) == ["neutral", "strong", "weak"]
    catalog = ct.types_catalog()
    for weapon in catalog["weapons"]:
        assert ct.matchup(weapon["key"], weapon["strong_against"]) == "strong"
        assert ct.matchup(weapon["key"], weapon["weak_against"]) == "weak"
    for shield in catalog["shields"]:
        assert ct.matchup(shield["strong_against"], shield["key"]) == "weak"
        assert ct.matchup(shield["weak_against"], shield["key"]) == "strong"


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("scale", [1, 200])
def test_nothing_chosen_is_today_bit_for_bit(seed, scale):
    """scale 200 also covers the aggregate path; the generators must end in the same state."""
    own = {k: v * scale for k, v in ATTACK.items()}
    rngs = [random.Random(seed) for _ in range(3)]
    results = [
        simulate_battle(
            attacker_stacks_from_fleet(own), defender_stacks_from_planet(own, {"slug_launcher": 9}), rng=r, **kw
        )
        for r, kw in zip(rngs, ({}, {"combat_types": None}, {"combat_types": ct.BattleTypes()}))
    ]
    assert _core(results[0]) == _core(results[1]) == _core(results[2])
    assert rngs[0].getstate() == rngs[1].getstate() == rngs[2].getstate()
    assert results[2].combat_types is None


def test_neutral_matchup_is_today_too():
    neutral = ct.BattleTypes("pulse", "damper", "missile", "mirror")
    assert _core(_fight(ATTACK, ATTACK, combat_types=neutral)) == _core(_fight(ATTACK, ATTACK))


def test_right_choice_wins_and_wrong_choice_loses_the_equal_fight():
    wrong = ct.BattleTypes("beam", "mirror", "missile", "mirror")
    right = ct.BattleTypes("missile", "interceptor", "missile", "mirror")
    for seed in range(8):
        assert _fight(ATTACK, ATTACK, seed, combat_types=right).winner == "attacker"
        assert _fight(ATTACK, ATTACK, seed, combat_types=wrong).winner == "defender"


def test_weaker_side_can_win_but_a_tiny_one_cannot():
    big = {k: v * 10 for k, v in ATTACK.items()}
    right = ct.BattleTypes("missile", "interceptor", "missile", "mirror", attacker_intel_level=3)
    weaker = {k: int(v * 8.5) for k, v in ATTACK.items()}
    assert _fight(weaker, big).winner == "defender"
    assert _fight(weaker, big, combat_types=right).winner == "attacker"
    for share in (1, 3, 6):
        tiny = {k: v * share for k, v in ATTACK.items()}
        assert _fight(tiny, big, combat_types=right).winner == "defender"


def test_effect_is_bounded_and_larger_for_the_weaker_side():
    top = ct.GAIN_CURVE[0][1]
    limit = top + ct.INTEL_GAIN_PER_LEVEL * ct.INTEL_MAX_LEVEL
    previous = 99.0
    for step in range(1, 400):
        s = step / 100
        gain = ct.choice_gain(s)
        assert 1.0 < gain <= top and gain <= previous
        assert 1.0 <= ct.choice_gain(s, open_enemy=True) <= gain
        assert gain <= ct.choice_gain(s, intel_level=99) <= limit
        previous = gain
    # Two half fleets with both choices right never beat the undivided fleet (square law).
    assert top**2 < 2.0


@pytest.mark.parametrize("intel", [0, 3])
@pytest.mark.parametrize("dw,ds", [("missile", "mirror"), (None, None)])
def test_more_ships_never_weaken_a_side(intel, dw, ds):
    last = 0.0
    for step in range(5, 300):
        s = step / 100
        for_side = ct.BattleTypes("missile", "interceptor", dw, ds, intel)
        info = ct.resolve_battle_types(for_side, strength_ratio=s)
        power = s * s * info["attacker_hit_factor"] / info["defender_hit_factor"]
        assert power > last
        last = power


def test_stronger_side_gains_nothing_from_an_enemy_without_types():
    info = ct.resolve_battle_types(ct.BattleTypes("beam", "mirror"), strength_ratio=1.5)
    assert info["attacker_hit_factor"] == info["defender_hit_factor"] == 1.0


def test_no_always_best_pick():
    for weapon in ct.WEAPON_TYPES:
        assert sum(ct.matchup(weapon, s) == "strong" for s in ct.SHIELD_TYPES) == 1
    totals = {
        (w, s): round(
            sum(
                ct.resolve_battle_types(ct.BattleTypes(w, s, dw, ds), strength_ratio=1.0)["attacker_hit_factor"]
                for dw in ct.WEAPON_TYPES
                for ds in ct.SHIELD_TYPES
            ),
            6,
        )
        for w in ct.WEAPON_TYPES
        for s in ct.SHIELD_TYPES
    }
    assert len(set(totals.values())) == 1


def test_intel_only_counts_for_the_right_choice_of_the_weaker_side():
    right = ("missile", "interceptor", "missile", "mirror")
    wrong = ("beam", "mirror", "missile", "mirror")
    even = ("pulse", "damper", "missile", "mirror")

    def factors(names, strength, level):
        r = ct.resolve_battle_types(ct.BattleTypes(*names, level), strength_ratio=strength)
        return r["attacker_hit_factor"], r["defender_hit_factor"]

    for level in (1, 2, 3):
        assert factors(right, 0.5, level)[0] > factors(right, 0.5, level - 1)[0]
        assert factors(right, 0.5, level)[1] < factors(right, 0.5, level - 1)[1]
        for names in (wrong, even):
            assert factors(names, 0.5, level) == factors(names, 0.5, 0)
        for strength in (0.85, 1.0, 1.4):
            assert factors(right, strength, level) == factors(right, strength, 0)


def test_empty_and_unarmed_sides_do_not_break():
    assert _fight(ATTACK, {}, combat_types=RIGHT).winner == "attacker"
    assert _fight({}, ATTACK, combat_types=RIGHT).winner == "defender"
    assert _fight(ATTACK, {"mule_courier": 3}, combat_types=RIGHT).winner == "attacker"
    assert ct.strength_ratio((0, 10), (0, 10)) == 1.0


def test_scout_attack_learns_nothing_from_its_report():
    info = ct.resolve_battle_types(RIGHT, strength_ratio=0.1)
    hidden = ct.report_block(info, winner="defender", perspective="attacker")
    assert hidden["defender_hidden"] is True
    assert hidden["defender"] == {"weapon": None, "shield": None}
    assert hidden["attacker_hit_factor"] is None and hidden["attacker_matchup"] is None
    assert hidden["attacker"]["weapon"] == "missile"
    assert ct.report_block(info, winner="defender", perspective="defender")["defender"]["shield"] == "mirror"
    assert ct.report_block(info, winner="attacker", perspective="attacker")["defender_hidden"] is False


# ------------------------------------------------------------------ simulator


def _sim_payload(**extra):
    return {"attacker_ships": ATTACK, "defender_ships": ATTACK, "seed": 5, **extra}


def test_simulator_accepts_types(monkeypatch):
    types = {
        "attacker_types": {"weapon": "missile", "shield": "interceptor"},
        "defender_types": {"weapon": "missile", "shield": "mirror"},
    }
    monkeypatch.delenv("GC_COMBAT_TYPES", raising=False)
    plain = run_combat_simulation(_sim_payload(), 1)
    assert run_combat_simulation(_sim_payload(**types), 1) == plain  # flag off: ignored
    monkeypatch.setenv("GC_COMBAT_TYPES", "on")
    assert run_combat_simulation(_sim_payload(), 1) == plain  # nothing chosen: same result
    battle = run_combat_simulation(_sim_payload(**types), 1)["result"]["sample_battle"]
    assert battle["winner"] == "attacker"
    assert battle["combat_types"]["attacker_matchup"] == "strong"
    many = run_monte_carlo_simulation(_sim_payload(**types), 1, iterations=5)["result"]
    assert many["summary"]["winner_probabilities"]["attacker"] == 1.0
    bad = run_combat_simulation(_sim_payload(attacker_types={"weapon": "banana"}), 1)
    assert bad["error"] == "invalid_combat_type"
    assert bad["field_errors"]["combat_types"] == ["attacker_types.weapon"]
    assert run_combat_simulation(_sim_payload(defender_types=[1]), 1)["ok"] is False


# ------------------------------------------------------------------ with database


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("GC_DB_PATH", str(tmp_path / "types.db"))
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("GC_COMBAT_TYPES", "on")
    gdb._DB_PATH = None
    init_db()
    import migrate

    migrate.main()
    conn = db()
    players = [_new_player(conn, f"Pilot{i}") for i in range(2)]
    yield conn, players[0], players[1]
    conn.close()
    gdb._DB_PATH = None


def _new_player(conn, name):
    conn.commit()
    # letters only: the name policy forbids some digit pairs
    tail = uuid.uuid4().hex[:10].translate(str.maketrans("0123456789", "bcdfghjmpq"))
    ok, err, user = create_user(f"typ{tail}", "test-pass-123")
    assert ok, err
    uid = int(user["id"])
    ensure_player_and_homeworld(uid, player_name=name, conn=conn)
    planet = int(get_planets_by_player(uid, conn=conn)[0]["id"])
    conn.execute(
        "UPDATE planets SET metal = 50000, crystal = 50000, fuel_cells = 5000000 WHERE id = ?;", (planet,)
    )
    conn.commit()
    return uid, planet


def _send(conn, attacker, defender, ships, **kw):
    add_planet_ships(attacker[1], attacker[0], ships, conn=conn)
    row = conn.execute("SELECT galaxy, system, position FROM planets WHERE id = ?;", (defender[1],)).fetchone()
    conn.commit()
    ok, reason, result = send_fleet(
        player_id=attacker[0],
        origin_planet_id=attacker[1],
        target_galaxy=row["galaxy"],
        target_system=row["system"],
        target_position=row["position"],
        mission_type=kw.pop("mission", "attack"),
        ships=ships,
        conn=conn,
        **kw,
    )
    conn.commit()
    return ok, reason, result


def _arrive(conn, attacker, fleet_id):
    conn.execute("UPDATE fleet_movements SET arrival_at = ? WHERE id = ?;", (time.time() - 1, fleet_id))
    conn.commit()
    process_fleet_tick(player_id=attacker[0], conn=conn)
    conn.commit()


def _reports(uid, category="combat"):
    """[(message id, metadata)], newest first."""
    out = []
    for item in list_messages(uid, category=category)["data"]["messages"]:
        message = get_message(uid, item["id"], mark_read=False)["data"]["message"]
        out.append((int(item["id"]), message.get("metadata") or {}))
    return sorted(out, reverse=True)


def _set(conn, player, weapon, shield, **kw):
    out = ct.set_planet_types(player[0], player[1], weapon, shield, conn=conn, **kw)
    conn.commit()
    return out


def test_planet_setting_validation_and_cooldown(world):
    conn, me, other = world
    assert _set(conn, me, "beam", "banana")[1] == "invalid_combat_type"
    assert _set(conn, me, 7, "mirror")[1] == "invalid_combat_type"
    assert ct.set_planet_types(me[0], other[1], "beam", "mirror", conn=conn)[1] == "planet_not_found"
    ok, _, planet = _set(conn, me, "beam", "mirror", now=1000)
    assert ok and planet["weapon"] == "beam" and planet["can_change"] is False
    assert _set(conn, me, "beam", "mirror", now=1001)[0]  # same values: no error, no new cooldown
    ok, reason, planet = _set(conn, me, "pulse", "mirror", now=1002)
    assert (ok, reason) == (False, "combat_types_cooldown")
    assert planet["changeable_at"] == 1000 + ct.PLANET_CHANGE_COOLDOWN_SECONDS
    row = dict(conn.execute("SELECT * FROM planet_combat_types;").fetchone())
    assert row["weapon_ruled_out"] != "beam" and row["shield_ruled_out"] != "mirror"
    assert _set(conn, me, "pulse", "mirror", now=1000 + ct.PLANET_CHANGE_COOLDOWN_SECONDS)[0]
    after = dict(conn.execute("SELECT * FROM planet_combat_types;").fetchone())
    assert after["shield_ruled_out"] == row["shield_ruled_out"]  # unchanged type keeps its hint


def test_flag_off_is_inert(world, monkeypatch):
    conn, me, other = world
    _set(conn, other, "missile", "mirror")
    monkeypatch.setenv("GC_COMBAT_TYPES", "off")
    seen = []
    conn.set_trace_callback(seen.append)
    assert ct.set_planet_types(me[0], me[1], "beam", "mirror", conn=conn)[1] == "combat_types_disabled"
    assert ct.grant_intel(me[0], other[0], 1, conn=conn, source=1) == (False, "disabled")
    assert ct.get_intel(me[0], other[0], conn=conn) is None
    assert seen == []
    ok, reason, result = _send(conn, me, other, {"falcon_interceptor": 5}, combat_weapon="nonsense")
    assert ok, reason
    assert "combat_types" not in result["fleet"]
    _arrive(conn, me, result["fleet"]["id"])
    conn.set_trace_callback(None)
    assert not [q for q in seen if "combat_types" in q or "combat_intel" in q or "combat_weapon" in q]
    assert "combat_types" not in _reports(me[0])[0][1]


def test_send_stores_both_choices_and_hides_the_target(world):
    conn, me, other = world
    _set(conn, other, "missile", "mirror")
    ok, reason, _ = _send(conn, me, other, {"falcon_interceptor": 5}, combat_weapon="laser")
    assert (ok, reason) == (False, "invalid_combat_type")
    ok, reason, result = _send(
        conn, me, other, {"falcon_interceptor": 5}, combat_weapon="missile", combat_shield="interceptor"
    )
    assert ok, reason
    fleet_id = result["fleet"]["id"]
    row = conn.execute("SELECT * FROM fleet_movements WHERE id = ?;", (fleet_id,)).fetchone()
    assert row["combat_target_weapon"] == "missile" and row["combat_target_shield"] == "mirror"
    own = {"weapon": "missile", "shield": "interceptor"}
    assert result["fleet"]["combat_types"] == own == _row_to_movement(row)["combat_types"]
    payloads = json.dumps([result, list_active_movements(me[0], conn=conn)], default=str)
    assert "mirror" not in payloads and "combat_target" not in payloads
    # The defender must not learn the attacker's choice before the fight.
    from game.fleet import build_fleet_incoming_attack_alerts

    alerts = json.dumps(
        [build_fleet_incoming_attack_alerts(other[0], conn=conn), build_radar_contacts(other[0], conn=conn)],
        default=str,
    )
    assert "interceptor\"" not in alerts and "combat_types" not in alerts


def test_change_after_departure_does_not_count(world):
    conn, me, other = world
    add_planet_ships(other[1], other[0], {"falcon_interceptor": 20}, conn=conn)
    _set(conn, other, "missile", "mirror", now=1)
    _, _, result = _send(conn, me, other, {"falcon_interceptor": 20}, combat_weapon="missile")
    assert _set(conn, other, "missile", "damper")[0]
    _arrive(conn, me, result["fleet"]["id"])
    for uid in (me[0], other[0]):
        block = _reports(uid)[0][1]["combat_types"]
        assert block["defender"]["shield"] == "mirror" and block["attacker_matchup"] == "strong"
        assert block["attacker_hit_factor"] > 1 and block["defender_hidden"] is False
    # Attacker has seen the setting, so the defender may change it again at once.
    assert ct.get_planet_types(other[1], other[0], conn=conn)["can_change"] is True


def test_fleet_already_in_flight_is_neutral(world, monkeypatch):
    conn, me, other = world
    add_planet_ships(other[1], other[0], {"falcon_interceptor": 20}, conn=conn)
    _set(conn, other, "missile", "mirror")
    monkeypatch.setenv("GC_COMBAT_TYPES", "off")
    _, _, result = _send(conn, me, other, {"falcon_interceptor": 20}, combat_weapon="missile")
    monkeypatch.setenv("GC_COMBAT_TYPES", "on")
    fleet_id = result["fleet"]["id"]
    assert ct.battle_types_for_movement(fleet_id, attacker_id=me[0], defender_id=other[0], conn=conn) is None
    _arrive(conn, me, fleet_id)
    assert "combat_types" not in _reports(me[0])[0][1]


def test_small_scout_attack_gets_a_hidden_report(world):
    conn, me, other = world
    add_planet_ships(other[1], other[0], {"falcon_interceptor": 50}, conn=conn)
    _set(conn, other, "missile", "mirror")
    _, _, result = _send(conn, me, other, {"falcon_interceptor": 1}, combat_weapon="missile")
    _arrive(conn, me, result["fleet"]["id"])
    mine, theirs = _reports(me[0])[0][1], _reports(other[0])[0][1]
    assert mine["combat_types"]["defender_hidden"] is True and "mirror" not in json.dumps(mine)
    assert theirs["combat_types"]["defender"]["shield"] == "mirror"
    assert ct.get_planet_types(other[1], other[0], conn=conn)["can_change"] is False
    for row in conn.execute("SELECT report_metadata_json FROM combat_hall_of_fame;").fetchall():
        assert "combat_types" not in str(row["report_metadata_json"])


def test_spy_report_rules_out_one_type(world):
    from game.fleet import _build_spy_report_body, _target_planet_snapshot

    conn, me, other = world
    snapshot = _target_planet_snapshot(other[1], conn=conn)
    _, meta = _build_spy_report_body(snapshot, 50, viewer_id=me[0], conn=conn, locale="de")
    assert meta["combat_types"]["weapon"] == {"set": False, "type": None, "ruled_out": None}
    _set(conn, other, "missile", "mirror")
    body, meta = _build_spy_report_body(snapshot, 50, viewer_id=me[0], conn=conn, locale="de")
    block = meta["combat_types"]
    assert block["exact"] is False and block["shield"]["type"] is None
    assert block["shield"]["ruled_out"] in ("interceptor", "damper")
    assert "Spiegelschild" not in body and "Schildtyp: nicht" in body
    again = _build_spy_report_body(snapshot, 50, viewer_id=me[0], conn=conn, locale="de")[1]
    assert again["combat_types"] == block
    assert "combat_types" not in _build_spy_report_body(snapshot, 1, viewer_id=me[0], conn=conn, locale="de")[1]


def _lost_fight(conn, loser, winner, ships=None):
    """A real, clearly lost attack; returns the loser's report id."""
    row = conn.execute(
        "SELECT amount FROM planet_ships WHERE planet_id = ? AND ship_key = 'falcon_interceptor';", (winner[1],)
    ).fetchone()
    if not row or int(row["amount"]) < 60:
        add_planet_ships(winner[1], winner[0], {"falcon_interceptor": 100}, conn=conn)
    _, reason, result = _send(conn, loser, winner, ships or {"falcon_interceptor": 20})
    assert result, reason
    _arrive(conn, loser, result["fleet"]["id"])
    return _reports(loser[0])[0][0]


def test_intel_is_granted_seen_and_used_up_once(world):
    conn, me, other = world
    _set(conn, other, "missile", "mirror")
    report = _lost_fight(conn, me, other)
    assert ct.target_view(me[0], other[1], conn=conn)["types"] is None
    assert ct.grant_intel(me[0], other[0], 4, conn=conn, source=report) == (False, "invalid")
    assert ct.grant_intel(me[0], me[0], 1, conn=conn, source=report) == (False, "invalid")
    assert ct.grant_intel(me[0], other[0], 2, conn=conn, source=report) == (True, "")
    conn.commit()
    intel = ct.get_intel(me[0], other[0], conn=conn)
    assert intel["level"] == 2 and intel["source_report"] == report
    assert ct.get_intel(other[0], me[0], conn=conn) is None
    assert ct.get_intel(me[0], other[0], conn=conn, now=intel["expires_at"]) is None
    assert ct.target_view(me[0], other[1], conn=conn)["types"] == {"weapon": "missile", "shield": "mirror"}

    fleets = [
        _send(conn, me, other, {"falcon_interceptor": 20}, combat_weapon="missile")[2]["fleet"]["id"]
        for _ in range(2)
    ]
    levels = []
    for fleet_id in fleets:  # both left while the intel was active, only the first one uses it
        types = ct.battle_types_for_movement(fleet_id, attacker_id=me[0], defender_id=other[0], conn=conn)
        levels.append(types.attacker_intel_level)
        _arrive(conn, me, fleet_id)
    assert levels == [2, 0]
    assert ct.get_intel(me[0], other[0], conn=conn) is None


def test_titan_salvage_mission_grants_the_intel(world):
    """The salvage mission hands over the real report of the lost fight (GC-TITAN-001)."""
    from game import titan_missions as tm

    conn, me, other = world
    _set(conn, other, "missile", "mirror")
    report = _lost_fight(conn, me, other)
    lost = tm._lost_fleet(me[0], conn=conn, now=time.time())
    assert (lost["enemy_id"], lost["report_id"]) == (other[0], report)
    assert tm._grant_intel(me[0], lost["enemy_id"], 2, lost["report_id"], conn=conn) == 2
    assert ct.target_view(me[0], other[1], conn=conn)["types"] == {"weapon": "missile", "shield": "mirror"}
    assert tm._grant_intel(me[0], lost["enemy_id"], 2, lost["report_id"], conn=conn) == 0  # once a week


def test_intel_guards_against_two_accounts_feeding_each_other(world):
    conn, me, other = world
    report = _lost_fight(conn, me, other)
    assert ct.grant_intel(me[0], other[0], 1, conn=conn, source=999999)[1] == "source_not_found"
    assert ct.grant_intel(other[0], me[0], 1, conn=conn, source=_reports(other[0])[0][0])[1] == "source_not_lost"
    late = time.time() + ct.INTEL_WINDOW_SECONDS + 60
    assert ct.grant_intel(me[0], other[0], 1, conn=conn, source=report, now=late)[1] == "source_too_old"
    third = _new_player(conn, "Third")
    assert ct.grant_intel(me[0], third[0], 1, conn=conn, source=report)[1] == "source_other_opponent"
    tiny = _lost_fight(conn, me, other, {"falcon_interceptor": 1})
    assert ct.grant_intel(me[0], other[0], 1, conn=conn, source=tiny)[1] == "source_not_a_real_fight"
    assert ct.grant_intel(me[0], other[0], 1, conn=conn, source=report)[0]
    assert ct.grant_intel(me[0], other[0], 3, conn=conn, source=report)[1] == "pair_cooldown"
    back = _lost_fight(conn, other, me)
    if _reports(other[0])[0][1].get("winner") == "defender":
        assert ct.grant_intel(other[0], me[0], 1, conn=conn, source=back)[1] == "mutual_blocked"
    now = int(time.time())
    for fake in (900001, 900002):
        conn.execute(
            "INSERT INTO player_combat_intel VALUES (?, ?, 1, 1, ?, ?);", (third[0], fake, now, now + 100)
        )
    conn.execute("INSERT INTO player_combat_intel VALUES (?, 900003, 1, 1, ?, ?);", (third[0], now, 0))
    lost = _lost_fight(conn, third, other)
    assert ct.grant_intel(third[0], other[0], 1, conn=conn, source=lost)[1] == "weekly_limit"


def test_intel_stays_secret_until_the_holder_beats_the_target(world):
    conn, me, other = world
    _set(conn, other, "missile", "mirror")
    report = _lost_fight(conn, me, other)
    before = _reports(other[0]), list_messages(other[0], category="all")["data"]
    assert ct.grant_intel(me[0], other[0], 3, conn=conn, source=report)[0]
    conn.commit()
    assert (_reports(other[0]), list_messages(other[0], category="all")["data"]) == before

    # The holder attacks and loses again: nothing may tell the target, not even the numbers.
    _, _, result = _send(
        conn, me, other, {"falcon_interceptor": 55}, combat_weapon="missile", combat_shield="interceptor"
    )
    _arrive(conn, me, result["fleet"]["id"])
    mine, theirs = _reports(me[0])[0][1], _reports(other[0])[0][1]
    assert mine["winner"] == "defender" and "intel_revealed" not in mine and "intel_revealed" not in theirs
    assert mine["combat_types"]["attacker_intel_level"] == 3
    assert theirs["combat_types"]["attacker_intel_level"] == 0
    top = ct.GAIN_CURVE[0][1]
    assert mine["combat_types"]["attacker_hit_factor"] > top >= theirs["combat_types"]["attacker_hit_factor"]

    # With fresh intel the holder wins: now the loser, and only the loser, is told.
    now = int(time.time())
    conn.execute("UPDATE player_combat_intel SET created_at = ?, expires_at = ?;", (now - 9, now + 999))
    _, _, result = _send(conn, me, other, {"falcon_interceptor": 900}, combat_weapon="missile")
    _arrive(conn, me, result["fleet"]["id"])
    mine, theirs = _reports(me[0])[0][1], _reports(other[0])[0][1]
    assert mine["winner"] == "attacker"
    assert theirs["intel_revealed"] == {"level": 3} and "intel_revealed" not in mine
    assert not conn.execute(
        "SELECT 1 FROM combat_hall_of_fame WHERE report_metadata_json LIKE '%intel_revealed%';"
    ).fetchone()


def test_target_learns_of_intel_when_losing_as_the_attacker(world):
    conn, me, other = world
    report = _lost_fight(conn, me, other)
    assert ct.grant_intel(me[0], other[0], 1, conn=conn, source=report)[0]
    add_planet_ships(me[1], me[0], {"ironclad_frigate": 50}, conn=conn)
    _, _, result = _send(conn, other, me, {"falcon_interceptor": 5})
    _arrive(conn, other, result["fleet"]["id"])
    assert _reports(other[0])[0][1]["intel_revealed"] == {"level": 1}
    assert "intel_revealed" not in _reports(me[0])[0][1]


def test_account_wipe_and_colony_cleanup_drop_rows(world):
    from game.pirates.destroy import cleanup_planet_delete_references

    conn, me, other = world
    _set(conn, me, "beam", "mirror")
    _set(conn, other, "beam", "mirror")
    conn.execute("INSERT INTO player_combat_intel VALUES (?, ?, 1, 1, 1, 1);", (other[0], me[0]))
    ct.forget_player(conn, me[0])
    assert conn.execute("SELECT COUNT(*) AS c FROM player_combat_intel;").fetchone()["c"] == 0
    cleanup_planet_delete_references(conn, [other[1]])
    assert conn.execute("SELECT COUNT(*) AS c FROM planet_combat_types;").fetchone()["c"] == 0


def test_routes(world, monkeypatch):
    conn, me, other = world
    import app as app_module

    client = app_module.app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = me[0]
    url = f"/api/combat-types?planet_id={me[1]}"
    body = client.get(url).get_json()
    assert body["ok"] and len(body["data"]["weapons"]) == len(body["data"]["shields"]) == 3
    assert client.get(f"/api/combat-types?planet_id={other[1]}").status_code == 404

    def post(**data):
        return client.post("/api/combat-types/planet", json=data)

    assert post(planet_id=me[1], weapon="beam").status_code == 400
    assert post(planet_id=me[1], weapon="beam", shield="x").get_json()["error"] == "invalid_combat_type"
    assert post(planet_id=other[1], weapon="beam", shield="mirror").status_code == 404
    saved = post(planet_id=me[1], weapon="beam", shield="mirror").get_json()
    assert saved["ok"] and saved["data"]["planet"]["shield"] == "mirror"
    late = post(planet_id=me[1], weapon="pulse", shield="mirror")
    assert late.status_code == 409 and late.get_json()["data"]["planet"]["changeable_at"]
    target = client.get(f"/api/combat-types/target?planet_id={other[1]}").get_json()
    assert target["data"] == {"planet_id": other[1], "intel": None, "types": None}
    monkeypatch.setenv("GC_COMBAT_TYPES", "off")
    assert client.get(url).status_code == 404
    assert post(planet_id=me[1], weapon="beam", shield="mirror").status_code == 404


def test_migration_translates_to_postgres():
    from game.sql_pg_rewrite import rewrite_migration_script

    sql = (Path(__file__).resolve().parents[1] / "migrations" / "193_combat_types.sql").read_text(encoding="utf-8")
    out, _ = rewrite_migration_script(sql)
    assert out.count("ADD COLUMN IF NOT EXISTS") == 4
    assert "PRIMARY KEY (player_id, target_player_id)" in out
