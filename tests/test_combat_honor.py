"""GC-COMBAT-HONOR-001: honour points and the titan (docs/GC_COMBAT_TYPES.md)."""
from __future__ import annotations

import json
import random
import time

import pytest

from game import combat_honor as ch
from game.combat import attacker_stacks_from_fleet, defender_stacks_from_planet, simulate_battle
from game.combat_simulator import run_combat_simulation
from game.fleet import add_planet_ships, build_fleet_send_preview, get_planet_ships, process_fleet_tick
from game.models import get_planets_by_player
from tests.test_combat_types import _arrive, _new_player, _reports, _send
from tests.test_combat_types import world as types_world  # noqa: F401  (fixture)

STRONG = {"falcon_interceptor": 60, "ironclad_frigate": 10}
WEAK = {"falcon_interceptor": 20, "ironclad_frigate": 3}


@pytest.fixture
def world(types_world, monkeypatch):  # noqa: F811
    monkeypatch.setenv("GC_COMBAT_TYPES", "off")
    monkeypatch.setenv("GC_COMBAT_HONOR", "on")
    conn, me, other = types_world
    _score(conn, me, 10_000)
    _score(conn, other, 3_000)
    return conn, me, other


def _score(conn, player, total):
    conn.execute(
        """
        INSERT INTO player_scores (player_id, score_total) VALUES (?, ?)
        ON CONFLICT(player_id) DO UPDATE SET score_total = excluded.score_total;
        """,
        (player[0], total),
    )
    conn.execute("UPDATE players SET last_seen = ? WHERE id = ?;", (int(time.time()), player[0]))
    conn.commit()


def _honor(conn, player, value):
    conn.execute(
        """
        INSERT INTO player_combat_honor VALUES (?, ?, 1)
        ON CONFLICT(player_id) DO UPDATE SET honor = excluded.honor;
        """,
        (player[0], value),
    )
    conn.commit()


def _attack(conn, me, other, ships=STRONG, defend=WEAK, *, me_score=10_000, other_score=3_000):
    """Full flight; the scores are set right before departure because fights refresh them."""
    if defend:
        add_planet_ships(other[1], other[0], defend, conn=conn)
    _score(conn, me, me_score)
    _score(conn, other, other_score)
    ok, reason, result = _send(conn, me, other, dict(ships))
    assert ok, reason
    _arrive(conn, me, result["fleet"]["id"])
    conn.execute("DELETE FROM fleet_movements WHERE id = ?;", (result["fleet"]["id"],))  # frees the slot
    conn.commit()
    return result["fleet"]["id"], _reports(me[0])[0][1], _reports(other[0])[0][1]


def _fight(aid, seed=1, attacker=STRONG, defender=WEAK):
    rng = random.Random(seed)
    result = simulate_battle(
        attacker_stacks_from_fleet(attacker), defender_stacks_from_planet(defender, {}), rng=rng, titan_aid=aid
    )
    return result, rng


# ------------------------------------------------------------------ rules


def test_classification_uses_named_borders():
    assert ch.classify(100, ch.WEAKER_BELOW_PCT - 1, defender_active=True) == "weaker"
    assert ch.classify(100, ch.WEAKER_BELOW_PCT, defender_active=True) == "other"
    assert ch.classify(100, ch.EQUAL_FROM_PCT - 1, defender_active=True) == "other"
    assert ch.classify(100, ch.EQUAL_FROM_PCT, defender_active=True) == "equal_or_stronger"
    assert ch.classify(100, 500, defender_active=True) == "equal_or_stronger"
    assert ch.classify(100, 10, defender_active=False) == ch.classify(100, 500, defender_active=False) == "other"


def test_titan_needs_low_honour_and_a_weaker_target():
    low = ch.TITAN_THRESHOLD - 1
    assert ch.plan_titan(low, "weaker").ready
    assert not ch.plan_titan(ch.TITAN_THRESHOLD, "weaker").ready
    assert not ch.plan_titan(low, "equal_or_stronger").ready
    assert not ch.plan_titan(low, "other").ready
    assert not ch.plan_titan(low, "weaker", fleet_big_enough=False).ready
    assert ch.plan_titan(low, "weaker", key=6) == ch.plan_titan(low, "weaker", key=6)


@pytest.mark.parametrize("seed", range(4))
def test_without_a_titan_the_fight_is_bit_identical(seed):
    (plain, rng_a), (unready, rng_b) = _fight(None, seed), _fight(ch.TitanAid(), seed)
    assert (plain.winner, plain.rounds, plain.attacker_losses, plain.defender_losses) == (
        unready.winner,
        unready.rounds,
        unready.attacker_losses,
        unready.defender_losses,
    )
    assert rng_a.getstate() == rng_b.getstate()
    assert plain.titan_joined is unready.titan_joined is False


def test_titan_only_ever_helps_the_defender():
    from game.combat_types import units_value

    aid = ch.plan_titan(-50, "weaker")
    for seed in range(12):
        plain, helped = _fight(None, seed)[0], _fight(aid, seed)[0]
        assert helped.titan_joined
        assert units_value(helped.attacker_losses) > units_value(plain.attacker_losses)
        assert units_value(helped.defender_losses) <= units_value(plain.defender_losses)
    assert not _fight(aid, defender={})[0].titan_joined
    assert not _fight(aid, defender={"falcon_interceptor": 1})[0].titan_joined  # too small to help


def test_titan_kills_are_not_credited():
    titan = {"titan": {"tank_pct": 40, "boost_pct": 50, "boss_key": "x"}}
    assert ch.credited_attacker_losses({"a": 15, "b": 1}, titan) == {"a": 10}
    assert ch.credited_attacker_losses({"a": 15}, {"titan": None}) == {"a": 15}


# ------------------------------------------------------------------ real fights


def test_bad_attacks_cost_honour_and_the_next_one_meets_the_titan(world):
    conn, me, other = world
    seen = []
    for _ in range(4):
        fleet_id, mine, theirs = _attack(conn, me, other)
        seen.append(mine["honor"])
    assert [h["after"] for h in seen] == [-10, -20, -30, 0]
    assert [h["titan"] is not None for h in seen] == [False, False, False, True]
    last = seen[-1]
    assert last["before"] == -30 and last["change"] == 30
    assert last["titan"]["tank_pct"] == ch.TITAN_TANK_PCT and last["titan"]["boost_pct"] == ch.TITAN_BOOST_PCT
    assert last["titan"]["boss_key"] == ch.TITAN_BOSS_KEYS[fleet_id % 4]
    assert theirs["honor"] == {"titan": last["titan"]}  # the attacker's points stay private
    assert ch.get_honor(me[0], conn=conn) == 0 and ch.get_honor(other[0], conn=conn) == 0
    rows = conn.execute("SELECT titan FROM combat_honor_fights ORDER BY movement_id;").fetchall()
    assert [r["titan"] for r in rows] == [0, 0, 0, 1]
    hof = conn.execute("SELECT report_metadata_json AS m FROM combat_hall_of_fame;").fetchall()
    assert all('"honor"' not in str(r["m"]) for r in hof)


def test_real_fight_equals_simulator_rule(world):
    """Same units, seed and honour: the engine gives the same fight the arrival gave."""
    from game.combat import battle_rng_for_movement

    conn, me, other = world
    _honor(conn, me, -40)
    fleet_id, mine, _ = _attack(conn, me, other)
    again = simulate_battle(
        attacker_stacks_from_fleet(mine["attacking_ships"]),
        defender_stacks_from_planet(mine["defending_ships"], mine["defending_defense"]),
        rng=battle_rng_for_movement(fleet_id),
        attacker_player_id=me[0],
        defender_player_id=other[0],
        attacker_planet_id=me[1],
        defender_planet_id=other[1],
        conn=conn,
        titan_aid=ch.plan_titan(-40, "weaker"),
    )
    assert again.titan_joined and mine["honor"]["titan"]
    assert again.attacker_losses == mine["attacker_losses"]
    assert again.defender_losses == mine["defender_losses"]


def test_simulator_fields(monkeypatch):
    base = {"attacker_ships": STRONG, "defender_ships": WEAK, "seed": 3}
    monkeypatch.delenv("GC_COMBAT_HONOR", raising=False)
    plain = run_combat_simulation(base, 1)
    extra = {"honor": {"before": -40, "target": "weaker"}}
    assert run_combat_simulation({**base, **extra}, 1) == plain
    monkeypatch.setenv("GC_COMBAT_HONOR", "on")
    assert run_combat_simulation(base, 1) == plain
    battle = run_combat_simulation({**base, **extra}, 1)["result"]["sample_battle"]
    assert battle["honor"]["after"] == 0 and battle["honor"]["titan"]
    direct = _fight(ch.plan_titan(-40, "weaker"), seed=3)[0]
    assert battle["attacker_losses"] == direct.attacker_losses
    harmless = run_combat_simulation({**base, "honor": {"before": 0, "target": "weaker"}}, 1)
    battle = harmless["result"]["sample_battle"]
    assert battle["honor"]["after"] == -10 and battle["honor"]["titan"] is None
    assert battle["attacker_losses"] == plain["result"]["sample_battle"]["attacker_losses"]
    for bad in ({"before": 0, "target": "x"}, {"before": "a", "target": "weaker"}, [1]):
        assert run_combat_simulation({**base, "honor": bad}, 1)["error"] == "invalid_honor"


def test_inactive_players_never_count(world):
    conn, me, other = world
    _honor(conn, me, -90)
    add_planet_ships(other[1], other[0], WEAK, conn=conn)
    _score(conn, me, 20_000)
    _score(conn, other, 5_000)
    conn.execute("UPDATE players SET last_seen = 1000 WHERE id = ?;", (other[0],))
    conn.commit()
    _, _, result = _send(conn, me, other, dict(STRONG))
    _arrive(conn, me, result["fleet"]["id"])
    assert "honor" not in _reports(me[0])[0][1]
    assert ch.get_honor(me[0], conn=conn) == -90


def test_equal_target_earns_once_per_day_and_only_in_a_real_fight(world):
    conn, me, other = world
    _, mine, theirs = _attack(conn, me, other, other_score=9_000)
    assert mine["honor"]["change"] == ch.HONOR_GAIN and "honor" not in theirs
    _, mine, _ = _attack(conn, me, other, other_score=9_000)
    assert mine["honor"]["change"] == 0  # same opponent, same day
    third = _new_player(conn, "Third")
    _, mine, _ = _attack(conn, me, third, {"falcon_interceptor": 1}, {"falcon_interceptor": 90}, other_score=9_000)
    assert mine["honor"]["change"] == 0  # one ship is no fight
    fourth = _new_player(conn, "Fourth")
    _, mine, _ = _attack(conn, me, fourth, defend=None, other_score=9_000)
    assert mine["honor"]["change"] == 0  # empty planet


def test_a_throwaway_ship_does_not_reset_honour(world):
    conn, me, other = world
    for _ in range(3):
        _attack(conn, me, other)
    _, mine, _ = _attack(conn, me, other, {"falcon_interceptor": 2})
    assert mine["honor"]["titan"] is None and mine["honor"]["after"] == -40


def test_two_fleets_at_once_meet_one_titan(world):
    conn, me, other = world
    _honor(conn, me, -30)
    add_planet_ships(other[1], other[0], WEAK, conn=conn)
    ids = [_send(conn, me, other, dict(STRONG))[2]["fleet"]["id"] for _ in range(2)]
    conn.execute("UPDATE fleet_movements SET arrival_at = ?;", (time.time() - 1,))
    conn.commit()
    process_fleet_tick(player_id=me[0], conn=conn)
    process_fleet_tick(player_id=me[0], conn=conn)
    conn.commit()
    rows = conn.execute(
        "SELECT movement_id, titan, honor_after FROM combat_honor_fights ORDER BY movement_id;"
    ).fetchall()
    assert [tuple(r) for r in rows] == [(ids[0], 1, 0), (ids[1], 0, -10)]
    assert ch.get_honor(me[0], conn=conn) == -10


def test_a_fight_is_booked_exactly_once(world):
    conn, me, other = world
    fleet_id, _, _ = _attack(conn, me, other)
    assert ch.open_fight(fleet_id, attacker_id=me[0], defender_id=other[0], conn=conn) is None
    fight = ch.OpenFight(fleet_id, me[0], other[0], "weaker", -10, True, ch.TitanAid())
    assert ch.close_fight(fight, _fight(None)[0], conn=conn) is None
    assert ch.get_honor(me[0], conn=conn) == -10


def test_defender_gets_no_credit_loot_or_loss_from_the_titan(world):
    from game.scoring import compute_destroyed_raw_from_losses

    conn, me, other = world
    _honor(conn, me, -50)
    before = conn.execute("SELECT metal, crystal FROM planets WHERE id = ?;", (other[1],)).fetchone()
    _, mine, _ = _attack(conn, me, other)
    credited = ch.credited_attacker_losses(mine["attacker_losses"], mine["honor"])
    assert sum(credited.values()) < sum(mine["attacker_losses"].values())
    row = conn.execute("SELECT * FROM player_scores WHERE player_id = ?;", (other[0],)).fetchone()
    raw_columns = [k for k in row.keys() if "destroyed_raw" in k]
    if raw_columns:
        assert int(row[raw_columns[0]]) == compute_destroyed_raw_from_losses(credited)
    after = conn.execute("SELECT metal, crystal FROM planets WHERE id = ?;", (other[1],)).fetchone()
    # The attacker may have plundered; the defender never ends up with more than before (+ income).
    assert int(after["metal"]) <= int(before["metal"]) + 1000
    left = get_planet_ships(other[1], conn=conn)
    for key, amount in mine["defending_ships"].items():
        assert left.get(key, 0) == amount - mine["defender_losses"].get(key, 0)


def test_preview_warns_and_counts_flying_fleets(world):
    conn, me, other = world

    def preview():
        origin = next(p for p in get_planets_by_player(me[0], conn=conn) if int(p["id"]) == me[1])
        c = conn.execute("SELECT galaxy, system, position FROM planets WHERE id = ?;", (other[1],)).fetchone()
        return build_fleet_send_preview(
            player_id=me[0],
            origin_planet=dict(origin),
            target_galaxy=c["galaxy"],
            target_system=c["system"],
            target_position=c["position"],
            mission_type="attack",
            ships=dict(STRONG),
            resources={},
            speed_percent=100,
            conn=conn,
        )

    first = preview()["honor"]
    assert (first["honor"], first["change"], first["warning"]) == (0, -10, "loss")
    _honor(conn, me, -20)
    assert preview()["honor"]["warning"] == "loss"
    ok, reason, _ = _send(conn, me, other, dict(STRONG))
    assert ok, reason
    late = preview()["honor"]
    assert late["honor"] == -20 and late["expected_before"] == -30
    assert late["titan_expected"] and late["warning_key"] == "combat_honor_warning_titan" and late["change"] == 30


def test_flag_off_and_allow_list(world, monkeypatch):
    conn, me, other = world
    _honor(conn, me, -90)
    monkeypatch.setenv("GC_COMBAT_HONOR", "off")
    queries = []
    conn.set_trace_callback(queries.append)
    _, mine, _ = _attack(conn, me, other)
    conn.set_trace_callback(None)
    assert "honor" not in mine and not [q for q in queries if "honor" in q]
    monkeypatch.setenv("GC_COMBAT_HONOR", "test")
    monkeypatch.setenv("GC_COMBAT_HONOR_USER_IDS", f"{other[0]}; 77")
    assert not ch.enabled_for(me[0]) and ch.enabled_for(other[0]) and not ch.enabled_for(None)
    _, mine, _ = _attack(conn, me, other)
    assert "honor" not in mine
    monkeypatch.setenv("GC_COMBAT_HONOR_USER_IDS", str(me[0]))
    _, mine, _ = _attack(conn, me, other)
    assert mine["honor"]["titan"]


def test_fleet_sent_before_the_flag_is_neutral(world, monkeypatch):
    conn, me, other = world
    _honor(conn, me, -90)
    add_planet_ships(other[1], other[0], WEAK, conn=conn)
    monkeypatch.setenv("GC_COMBAT_HONOR", "off")
    _, _, result = _send(conn, me, other, dict(STRONG))
    monkeypatch.setenv("GC_COMBAT_HONOR", "on")
    _arrive(conn, me, result["fleet"]["id"])
    assert "honor" not in _reports(me[0])[0][1] and ch.get_honor(me[0], conn=conn) == -90


def test_own_status_route_and_wipe(world, monkeypatch):
    conn, me, _other = world
    _honor(conn, me, -30)
    import app as app_module

    client = app_module.app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = me[0]
    data = client.get("/api/combat-honor").get_json()["data"]
    assert data["honor"] == -30 and data["titan_ready"] is True
    assert data["rules"]["titan_threshold"] == ch.TITAN_THRESHOLD
    ch.forget_player(conn, me[0])
    assert ch.get_honor(me[0], conn=conn) == 0
    monkeypatch.setenv("GC_COMBAT_HONOR", "off")
    assert client.get("/api/combat-honor").status_code == 404


def test_warning_texts_exist_everywhere():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "locales"
    for lang in ("de", "en", "es", "fr", "pl", "pt", "ru", "tr"):
        texts = json.loads((root / f"{lang}.json").read_text(encoding="utf-8"))
        for name in ("loss", "gain", "titan"):
            assert texts[f"combat_honor_warning_{name}"]
