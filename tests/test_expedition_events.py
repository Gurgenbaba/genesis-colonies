"""Expedition loot scaling — canonical expo formula, cargo cap, lootboxes."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from game.expedition_events import (
    EXPEDITION_LOOT_EXPONENT,
    EXPEDITION_RANDOM_FACTOR_RANGE,
    _VOIDRUNNER_DISCOVERY_BONUS,
    apply_expedition_ship_losses,
    build_expedition_fleet_rating,
    build_expedition_report,
    calculate_base_expedition_loot,
    calculate_expo_value,
    calculate_expedition_combat_value,
    calculate_expedition_escort_value,
    calculate_expedition_hull_value,
    calculate_expedition_loot_cap,
    calculate_expedition_recycler_cargo,
    calculate_fleet_value,
    expedition_event_weight_audit,
    expedition_ship_fleet_value,
    grant_expedition_lootboxes,
    is_allowed_expedition_lootbox,
    publish_expedition_pirate_combat_report,
    resolve_expedition_outcome,
    resolve_expedition_pirate_debris,
    resolve_minefield_hazard,
    resolve_pirate_encounter,
    roll_lost_container_lootboxes,
    roll_pirate_salvage_rewards,
    soft_cap_pirate_budget,
    split_expedition_pirate_fleets,
    virtual_pirate_fleet,
)
from game.fleet_calc import calculate_total_cargo
from game.fleet_defs import ship_score_value

_ODYSSEY_KEY = "solar_skiff"
_ODYSSEY_FLEET_VALUE = expedition_ship_fleet_value(_ODYSSEY_KEY)
_ODYSSEY_EXPO_UNIT = math.pow(_ODYSSEY_FLEET_VALUE, EXPEDITION_LOOT_EXPONENT)
_SMALL_FLEET = {_ODYSSEY_KEY: 1}
_MEDIUM_FLEET = {_ODYSSEY_KEY: 100}
_LARGE_EXPO_FLEET = {_ODYSSEY_KEY: 1000}
_ESCORT_FLEET = {_ODYSSEY_KEY: 10, "falcon_interceptor": 500, "atlas_hauler": 200}

# Score-per-hull is resource_score(build_cost) (game.fleet_defs.ship_score_value) —
# a wealth-score formula that moves whenever hull build costs are rebalanced.
# Read the canonical value instead of hardcoding it, so these tests assert the
# *relationship* (fleet value = sum(qty * ship_score_value)) rather than a
# balance-era snapshot (GC-STABILIZE-002).
_ODYSSEY_SCORE = ship_score_value(_ODYSSEY_KEY)
_FALCON_SCORE = ship_score_value("falcon_interceptor")
_HAULER_SCORE = ship_score_value("atlas_hauler")


def _find_movement_for_event(
    event_key: str,
    *,
    ships: dict,
    cargo_total: int = 5_000_000_000,
    empire_daily_total: int = 0,
    expedition_ship_count: int | None = None,
    flight_seconds: int = 120,
) -> int:
    expo_count = (
        int(expedition_ship_count)
        if expedition_ship_count is not None
        else max(1, sum(int(v or 0) for v in ships.values()))
    )
    for movement_id in range(1, 12000):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=cargo_total,
            expedition_ship_count=expo_count,
            flight_seconds=flight_seconds,
            ships=ships,
            empire_daily_total=empire_daily_total,
        )
        if outcome["event_key"] == event_key:
            return movement_id
    raise AssertionError(f"no movement_id produced event {event_key!r}")


def test_calculate_fleet_value_uses_ship_scores():
    assert calculate_fleet_value(_ESCORT_FLEET) == 10 * _ODYSSEY_SCORE + 500 * _FALCON_SCORE + 200 * _HAULER_SCORE
    assert calculate_fleet_value(_SMALL_FLEET) == _ODYSSEY_SCORE


def test_expo_value_uses_only_expedition_hulls():
    assert calculate_expo_value(_SMALL_FLEET) == int(_ODYSSEY_EXPO_UNIT)
    assert calculate_expo_value({_ODYSSEY_KEY: 10}) == int(10 * _ODYSSEY_EXPO_UNIT)
    assert calculate_expo_value({_ODYSSEY_KEY: 100}) == int(100 * _ODYSSEY_EXPO_UNIT)
    assert calculate_expo_value(_ESCORT_FLEET) == int(10 * _ODYSSEY_EXPO_UNIT)
    assert calculate_expo_value({"falcon_interceptor": 1000, "atlas_hauler": 500}) == 0


def test_voidrunner_hybrid_counts_for_loot_and_combat():
    """GC-SHIP-1: Voidrunner (expedition+combat) contributes to both expo loot and pirate combat."""
    from game.expedition_events import _loss_role_priority

    voidrunner = {"eclipse_runner": 5}
    # Expedition role → counts toward loot and cargo cap.
    assert calculate_expo_value(voidrunner) > 0
    assert calculate_expedition_loot_cap(voidrunner) > 0
    # Combat role → counts toward pirate survival value.
    assert calculate_expedition_combat_value(voidrunner) > 0
    # Hybrid is lost like combat (index 0) — protects pure expedition hulls (Odyssey).
    assert _loss_role_priority("eclipse_runner") == _loss_role_priority("falcon_interceptor")
    assert _loss_role_priority("eclipse_runner") < _loss_role_priority("solar_skiff")


def test_voidrunner_lost_before_odyssey():
    """Hybrid escort absorbs losses before the pure expedition hull it escorts."""
    remaining, losses = apply_expedition_ship_losses(
        {"eclipse_runner": 5, "solar_skiff": 5}, 40, min_remaining=1
    )
    assert int(losses.get("eclipse_runner") or 0) > 0
    assert int(losses.get("solar_skiff") or 0) == 0
    assert remaining.get("solar_skiff") == 5


def test_canonical_base_loot_reference_values():
    """Community reference table without random/event factors (exponent per hull, linear in count)."""
    assert _ODYSSEY_FLEET_VALUE == 8750
    assert calculate_base_expedition_loot(calculate_expo_value({_ODYSSEY_KEY: 1})) == pytest.approx(
        _ODYSSEY_EXPO_UNIT, rel=0.01
    )
    assert calculate_base_expedition_loot(calculate_expo_value({_ODYSSEY_KEY: 10})) == pytest.approx(
        10 * _ODYSSEY_EXPO_UNIT, rel=0.01
    )
    assert calculate_base_expedition_loot(calculate_expo_value({_ODYSSEY_KEY: 100})) == pytest.approx(
        100 * _ODYSSEY_EXPO_UNIT, rel=0.01
    )
    assert calculate_base_expedition_loot(calculate_expo_value({_ODYSSEY_KEY: 1000})) == pytest.approx(
        1000 * _ODYSSEY_EXPO_UNIT, rel=0.01
    )
    assert calculate_base_expedition_loot(calculate_expo_value({_ODYSSEY_KEY: 10000})) == pytest.approx(
        10000 * _ODYSSEY_EXPO_UNIT, rel=0.01
    )


def test_odyssey_loot_linear_in_hull_count_sublinear_per_hull():
    one = calculate_base_expedition_loot(calculate_expo_value({_ODYSSEY_KEY: 1}))
    ten = calculate_base_expedition_loot(calculate_expo_value({_ODYSSEY_KEY: 10}))
    hundred = calculate_base_expedition_loot(calculate_expo_value({_ODYSSEY_KEY: 100}))
    assert ten == pytest.approx(one * 10, rel=0.001)
    assert hundred == pytest.approx(one * 100, rel=0.001)
    assert one < _ODYSSEY_FLEET_VALUE


def test_combat_and_cargo_ships_do_not_increase_expo_value():
    base = calculate_expo_value({_ODYSSEY_KEY: 50})
    with_escorts = calculate_expo_value(
        {_ODYSSEY_KEY: 50, "falcon_interceptor": 200, "atlas_hauler": 100, "ironclad_frigate": 50}
    )
    assert with_escorts == base


def test_combat_value_is_escort_only_not_expo_hulls():
    solo = calculate_expedition_combat_value({_ODYSSEY_KEY: 1})
    with_escort = calculate_expedition_combat_value({_ODYSSEY_KEY: 1, "falcon_interceptor": 10})
    with_hauler = calculate_expedition_combat_value({_ODYSSEY_KEY: 1, "atlas_hauler": 5})
    assert solo == 0
    assert with_escort == 10 * _FALCON_SCORE
    assert with_hauler == 0


def test_hull_and_escort_values_split_roles():
    fleet = {_ODYSSEY_KEY: 100, "falcon_interceptor": 1}
    assert calculate_expedition_hull_value(fleet) == 100 * _ODYSSEY_SCORE
    assert calculate_expedition_escort_value(fleet) == _FALCON_SCORE
    rating = build_expedition_fleet_rating(fleet)
    expected_ratio = round(_FALCON_SCORE / max(1, 100 * _ODYSSEY_SCORE), 4)
    assert rating["escort_ratio"] == pytest.approx(expected_ratio, abs=0.0001)
    assert rating["escort_effectiveness"] < 0.05


def test_pirate_battle_uses_real_simulate_battle_payload():
    import random

    ships = {_ODYSSEY_KEY: 40, "falcon_interceptor": 80}
    combat = resolve_pirate_encounter(random.Random(42), ships, movement_id=99)
    assert combat.get("real_battle") is True
    assert isinstance(combat.get("pirate_ships"), dict) and combat["pirate_ships"]
    assert isinstance(combat.get("rounds"), list)
    assert "win_chance" not in combat
    assert "loss_pct" not in combat
    assert int(combat.get("fleet_points") or 0) == int(combat.get("fighting_score") or 0)
    assert int(combat.get("fighting_score") or 0) == calculate_fleet_value(
        split_expedition_pirate_fleets(ships)[0]
    )


def test_more_combat_ships_improve_pirate_battle_survival():
    """GC-EXPO-BATTLE: more fighters → better win rate / fewer relative losses across seeds."""
    import random

    weak_ships = {_ODYSSEY_KEY: 30, "falcon_interceptor": 5}
    strong_ships = {_ODYSSEY_KEY: 30, "falcon_interceptor": 200}
    weak_wins = strong_wins = 0
    weak_loss_ratio = []
    strong_loss_ratio = []
    for seed in range(40):
        weak = resolve_pirate_encounter(random.Random(seed), weak_ships, movement_id=seed)
        strong = resolve_pirate_encounter(random.Random(seed), strong_ships, movement_id=seed)
        if weak.get("won"):
            weak_wins += 1
        if strong.get("won"):
            strong_wins += 1
        weak_total = sum(weak_ships.values())
        strong_total = sum(strong_ships.values())
        weak_loss_ratio.append(int(weak.get("losses_total") or 0) / max(1, weak_total))
        strong_loss_ratio.append(int(strong.get("losses_total") or 0) / max(1, strong_total))
    assert strong_wins >= weak_wins
    assert sum(strong_loss_ratio) / len(strong_loss_ratio) <= sum(weak_loss_ratio) / len(
        weak_loss_ratio
    )


def test_odyssey_only_fleet_fights_pirates():
    """Expo hulls now fight in real battles (not escort-only)."""
    import random

    ships = {_ODYSSEY_KEY: 80}
    combat = resolve_pirate_encounter(random.Random(42), ships, movement_id=7)
    assert combat.get("real_battle") is True
    assert int(combat.get("fighting_score") or 0) > 0
    assert combat.get("pirate_ships")
    # Either side may take losses; battle must produce a winner label.
    assert combat.get("winner") in {"attacker", "defender", "draw"}


def test_pirate_budget_soft_cap_is_sublinear():
    from game.expedition_events import _PIRATE_BUDGET_SOFT_CAP

    soft = int(_PIRATE_BUDGET_SOFT_CAP)
    assert soft_cap_pirate_budget(soft) == soft
    mega = soft_cap_pirate_budget(soft * 20)
    assert mega > soft
    assert mega < soft * 20


def test_voidrunner_discovery_bonus_once_per_fleet():
    assert build_expedition_fleet_rating({"eclipse_runner": 1})["voidrunner_bonus_active"] is True
    assert build_expedition_fleet_rating({"eclipse_runner": 5})["voidrunner_bonus_pct"] == 25
    assert build_expedition_fleet_rating({"solar_skiff": 10})["voidrunner_bonus_active"] is False


def test_voidrunner_boosts_positive_loot_event_weight():
    import random
    from game.expedition_events import _pick_event_key

    loot_keys = {"mineral_deposit", "fuel_cache", "debris_salvage", "ancient_stash"}
    base_loot = 0
    boosted_loot = 0
    for seed in range(500):
        if _pick_event_key(random.Random(seed), 5, voidrunner_bonus=0.0) in loot_keys:
            base_loot += 1
        if _pick_event_key(random.Random(seed), 5, voidrunner_bonus=_VOIDRUNNER_DISCOVERY_BONUS) in loot_keys:
            boosted_loot += 1
    assert boosted_loot > base_loot


def test_preview_and_outcome_share_expedition_rating():
    ships = {"solar_skiff": 10, "falcon_interceptor": 5, "eclipse_runner": 2}
    rating = build_expedition_fleet_rating(ships)
    outcome = resolve_expedition_outcome(
        4242,
        cargo_total=calculate_expedition_loot_cap(ships),
        expedition_ship_count=12,
        flight_seconds=120,
        ships=ships,
    )
    assert outcome["expedition_rating"]["escort_ratio"] == rating["escort_ratio"]
    assert outcome["expedition_rating"]["voidrunner_bonus_active"] is True
    _, meta = build_expedition_report("1:2:16", ships, outcome, locale="en")
    assert meta["expedition_rating"]["escort_ratio"] == rating["escort_ratio"]
    assert meta["voidrunner_bonus_active"] is True
    assert "daily_efficiency_pct" in meta
    assert int(meta["daily_efficiency_pct"]) == int(outcome["daily_efficiency_pct"])
    assert "raw_loot_total" in meta


def test_report_metadata_includes_daily_efficiency_and_pirate_recycler_flag():
    """GC-EXPO-UX-2: inbox can show DR / cargo transparency from report metadata."""
    ships = {"solar_skiff": 20, "falcon_interceptor": 40, "harvest_reclaimer": 1}
    outcome = resolve_expedition_outcome(
        9001,
        cargo_total=calculate_expedition_loot_cap(ships),
        expedition_ship_count=20,
        flight_seconds=120,
        ships=ships,
        daily_efficiency_mult=0.85,
    )
    _, meta = build_expedition_report("1:2:16", ships, outcome, locale="en")
    assert meta["daily_efficiency_pct"] == 85
    assert meta["daily_efficiency_mult"] == pytest.approx(0.85)
    if meta.get("pirate_combat"):
        assert meta["pirate_combat"].get("recycler_protected") is True


def test_cargo_cap_includes_haulers_not_combat_escorts():
    solo = calculate_expedition_loot_cap({_ODYSSEY_KEY: 1})
    with_escort = calculate_expedition_loot_cap({_ODYSSEY_KEY: 1, "falcon_interceptor": 10})
    with_hauler = calculate_expedition_loot_cap({_ODYSSEY_KEY: 1, "atlas_hauler": 2})
    assert solo == 2000
    assert with_escort == solo
    assert with_hauler == 2000 + calculate_total_cargo({"atlas_hauler": 2})


def test_combat_value_includes_escorts_not_haulers():
    """Legacy alias — combat value is escort-only."""
    test_combat_value_is_escort_only_not_expo_hulls()


def test_haulers_increase_cargo_cap_not_loot():
    movement_id = _find_movement_for_event("mineral_deposit", ships=_SMALL_FLEET, cargo_total=500_000)
    solo = resolve_expedition_outcome(
        movement_id,
        cargo_total=calculate_expedition_loot_cap(_SMALL_FLEET),
        expedition_ship_count=1,
        flight_seconds=120,
        ships=_SMALL_FLEET,
    )
    hauler_fleet = {_ODYSSEY_KEY: 1, "atlas_hauler": 3}
    with_haulers = resolve_expedition_outcome(
        movement_id,
        cargo_total=calculate_expedition_loot_cap(hauler_fleet),
        expedition_ship_count=1,
        flight_seconds=120,
        ships=hauler_fleet,
    )
    assert int(with_haulers["reward_total"]) == int(solo["reward_total"])
    assert calculate_expedition_loot_cap(hauler_fleet) > calculate_expedition_loot_cap(_SMALL_FLEET)


def test_large_fleet_produces_more_than_small_fleet():
    movement_id = _find_movement_for_event(
        "mineral_deposit",
        ships=_MEDIUM_FLEET,
        cargo_total=500_000,
    )
    large = resolve_expedition_outcome(
        movement_id,
        cargo_total=500_000,
        expedition_ship_count=100,
        flight_seconds=120,
        ships=_MEDIUM_FLEET,
    )
    small = resolve_expedition_outcome(
        movement_id,
        cargo_total=500_000,
        expedition_ship_count=1,
        flight_seconds=120,
        ships=_SMALL_FLEET,
    )
    assert int(large["reward_total"]) > int(small["reward_total"])


def test_escort_ships_do_not_increase_loot():
    movement_id = _find_movement_for_event("mineral_deposit", ships=_SMALL_FLEET, cargo_total=500_000)
    solo = resolve_expedition_outcome(
        movement_id,
        cargo_total=500_000,
        expedition_ship_count=1,
        flight_seconds=120,
        ships=_SMALL_FLEET,
    )
    escorted = resolve_expedition_outcome(
        movement_id,
        cargo_total=500_000,
        expedition_ship_count=1,
        flight_seconds=120,
        ships={_ODYSSEY_KEY: 1, "falcon_interceptor": 500, "atlas_hauler": 200},
    )
    assert int(escorted["reward_total"]) == int(solo["reward_total"])


def test_small_fleet_still_produces_modest_loot():
    movement_id = _find_movement_for_event("mineral_deposit", ships=_SMALL_FLEET, cargo_total=500_000)
    outcome = resolve_expedition_outcome(
        movement_id,
        cargo_total=500_000,
        expedition_ship_count=1,
        flight_seconds=120,
        ships=_SMALL_FLEET,
    )
    total = int(outcome["reward_total"])
    assert total > 0
    assert total <= 500_000


def test_loot_capped_by_cargo_capacity():
    movement_id = _find_movement_for_event("ancient_stash", ships=_LARGE_EXPO_FLEET)
    cargo_cap = 12_345
    outcome = resolve_expedition_outcome(
        movement_id,
        cargo_total=cargo_cap,
        expedition_ship_count=1000,
        flight_seconds=120,
        ships=_LARGE_EXPO_FLEET,
    )
    assert int(outcome["reward_total"]) <= cargo_cap


def test_outcome_deterministic_for_same_movement_and_fleet():
    kwargs = dict(
        cargo_total=250_000,
        expedition_ship_count=2,
        flight_seconds=90,
        ships={"solar_skiff": 2, "falcon_interceptor": 10},
        empire_daily_total=1_000_000,
    )
    first = resolve_expedition_outcome(9001, **kwargs)
    second = resolve_expedition_outcome(9001, **kwargs)
    assert first == second


def test_event_multiplier_changes_loot_magnitude():
    movement_id = _find_movement_for_event("mineral_deposit", ships=_MEDIUM_FLEET, cargo_total=500_000)
    mineral = resolve_expedition_outcome(
        movement_id,
        cargo_total=500_000,
        expedition_ship_count=100,
        flight_seconds=120,
        ships=_MEDIUM_FLEET,
    )
    ancient_id = _find_movement_for_event("ancient_stash", ships=_MEDIUM_FLEET, cargo_total=500_000)
    ancient = resolve_expedition_outcome(
        ancient_id,
        cargo_total=500_000,
        expedition_ship_count=100,
        flight_seconds=120,
        ships=_MEDIUM_FLEET,
    )
    assert int(ancient["reward_total"]) > int(mineral["reward_total"])


def test_fleet_scaling_formula_reference():
    expo_value = calculate_expo_value({_ODYSSEY_KEY: 100})
    base_loot = calculate_base_expedition_loot(expo_value)
    assert base_loot == pytest.approx(100 * _ODYSSEY_EXPO_UNIT, rel=0.01)
    assert EXPEDITION_RANDOM_FACTOR_RANGE == (0.66, 1.5)


def test_event_boxes_never_allowed_for_expedition_drops():
    assert is_allowed_expedition_lootbox("event_container") is False
    assert is_allowed_expedition_lootbox("event_special") is False
    assert is_allowed_expedition_lootbox("generic_supply_container") is True
    assert is_allowed_expedition_lootbox("premium_cache") is True
    assert is_allowed_expedition_lootbox("void_artifact") is True
    assert is_allowed_expedition_lootbox("mythic_container") is True


def test_jackpot_lootbox_deterministic_for_movement():
    for movement_id in range(1, 50000):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=1_000_000,
            expedition_ship_count=1,
            flight_seconds=120,
            ships=_MEDIUM_FLEET,
        )
        if outcome["event_key"] != "ancient_stash":
            continue
        repeat = resolve_expedition_outcome(
            movement_id,
            cargo_total=1_000_000,
            expedition_ship_count=1,
            flight_seconds=120,
            ships=_MEDIUM_FLEET,
        )
        assert outcome.get("lootboxes") == repeat.get("lootboxes")
        jackpots = [b for b in (outcome.get("lootboxes") or []) if b.get("jackpot")]
        if jackpots:
            assert jackpots[0]["key"] in {"void_artifact", "ancient_relic", "mythic_container"}
        return
    pytest.skip("no ancient_stash in search window")


def test_lootbox_drop_deterministic_for_movement():
    movement_id = _find_movement_for_event("ancient_stash", ships=_MEDIUM_FLEET)
    first = resolve_expedition_outcome(
        movement_id,
        cargo_total=1_000_000,
        expedition_ship_count=100,
        flight_seconds=120,
        ships=_MEDIUM_FLEET,
    )
    second = resolve_expedition_outcome(
        movement_id,
        cargo_total=1_000_000,
        expedition_ship_count=100,
        flight_seconds=120,
        ships=_MEDIUM_FLEET,
    )
    assert first.get("lootboxes") == second.get("lootboxes")


def test_build_expedition_report_includes_lootbox_metadata():
    outcome = {
        "event_key": "ancient_stash",
        "severity": "major",
        "rewards": {"metal": 100, "crystal": 0, "fuel_cells": 0},
        "lootboxes": [{"key": "premium_cache", "amount": 1}],
        "delay_extra": 0,
        "expedition_ship_count": 1,
        "cargo_total": 1000,
    }
    _, meta = build_expedition_report("1:2:16", {"solar_skiff": 1}, outcome, locale="en")
    assert meta.get("lootboxes")
    assert meta["lootboxes"][0]["key"] == "premium_cache"
    assert meta["lootboxes"][0].get("name")


def test_grant_expedition_lootboxes_persists_inventory(tmp_path, monkeypatch):
    import game.db as gdb
    from game.db import db
    from game.models import init_db, table_exists

    db_path = tmp_path / "expedition_lootbox.db"
    monkeypatch.setenv("GC_DB_PATH", str(db_path))
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-not-default-value-32chars")
    gdb._DB_PATH = None
    init_db()
    import migrate

    migrate.main()

    conn = db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM users ORDER BY id LIMIT 1;")
        row = cur.fetchone()
        assert row
        player_id = int(row["id"])
        if not table_exists(conn, "lootbox_inventory"):
            pytest.skip("lootbox_inventory not migrated")
        grant_expedition_lootboxes(
            player_id,
            [{"key": "generic_supply_container", "amount": 1}],
            movement_id=424242,
            conn=conn,
        )
        conn.commit()
        amount_row = conn.execute(
            "SELECT amount FROM player_inventory_items WHERE user_id = ? AND item_key = ?;",
            (player_id, "container_basic"),
        ).fetchone()
        assert amount_row and int(amount_row["amount"]) >= 1
        stored = conn.execute(
            "SELECT COUNT(*) AS c FROM lootbox_inventory WHERE player_id = ? AND source = 'expedition';",
            (player_id,),
        ).fetchone()
        assert int(stored["c"]) >= 1
    finally:
        conn.close()
        gdb._DB_PATH = None


def test_expo_only_fleet_still_takes_losses():
    remaining, losses = apply_expedition_ship_losses({"solar_skiff": 500}, 20)
    assert int(losses.get("solar_skiff") or 0) == 100
    assert remaining.get("solar_skiff") == 400


def test_pirate_debris_created_from_ship_losses():
    import random

    ships = {"solar_skiff": 100, "falcon_interceptor": 80}
    combat = resolve_pirate_encounter(
        random.Random(101),
        ships,
    )
    assert int(combat.get("losses_total") or 0) > 0
    debris = resolve_expedition_pirate_debris(
        remaining_ships=dict(combat["remaining_ships"]),
        ship_losses=dict(combat["losses"]),
        pirate_combat=combat,
    )
    assert debris is not None
    field = debris["debris"]
    assert int(field.get("metal") or 0) + int(field.get("crystal") or 0) > 0
    assert field.get("expedition_field") is True


def test_pirate_debris_collected_when_recycler_aboard():
    fleet = {"solar_skiff": 50, "falcon_interceptor": 200, "harvest_reclaimer": 2}
    remaining, losses = apply_expedition_ship_losses(fleet, 30)
    assert sum(losses.values()) > 0
    assert calculate_expedition_recycler_cargo(remaining) == 40_000
    debris = resolve_expedition_pirate_debris(
        remaining_ships=remaining,
        ship_losses=losses,
        pirate_combat={
            "won": True,
            "pirate_points": 80_000,
            "recycler_protected": True,
            "defender_losses": {"falcon_interceptor": 40},
        },
    )
    assert debris is not None
    collected = debris["collected"]
    assert int(collected.get("metal") or 0) + int(collected.get("crystal") or 0) > 0
    assert int(debris["debris"].get("harvested_metal") or 0) == int(collected.get("metal") or 0)
    assert debris["debris"].get("recycler_protected") is True


def test_pirate_debris_without_recycler_not_collected():
    fleet = {"solar_skiff": 80, "falcon_interceptor": 120}
    remaining, losses = apply_expedition_ship_losses(fleet, 25)
    debris = resolve_expedition_pirate_debris(
        remaining_ships=remaining,
        ship_losses=losses,
        pirate_combat={
            "won": False,
            "pirate_points": 60_000,
            "defender_losses": {"spark_drone": 25},
        },
    )
    assert debris is not None
    assert int(debris["collected"].get("metal") or 0) == 0
    assert int(debris["collected"].get("crystal") or 0) == 0
    assert int(debris["debris"].get("metal") or 0) > 0


def test_pirate_protects_recyclers_from_combat_losses():
    """GC-EXPO-P2: recyclers never die in pirate skirmish — TF always harvestable."""
    import random

    ships = {"solar_skiff": 100, "harvest_reclaimer": 2}
    for seed in range(80):
        combat = resolve_pirate_encounter(random.Random(seed), ships)
        assert combat.get("recycler_protected") is True
        assert int(combat["remaining_ships"].get("harvest_reclaimer") or 0) == 2
        assert "harvest_reclaimer" not in (combat.get("losses") or {})
    remaining, losses = apply_expedition_ship_losses(
        ships,
        40,
        protect_roles=("recycle",),
    )
    assert remaining.get("harvest_reclaimer") == 2
    assert "harvest_reclaimer" not in losses
    assert int(losses.get("solar_skiff") or 0) > 0


def test_pirate_encounter_with_recycler_always_harvests_when_debris_exists():
    """GC-EXPO-P2: if recyclers were sent, surviving cargo salvages TF (remainder may persist)."""
    import random

    ships = {"solar_skiff": 80, "harvest_reclaimer": 1}
    harvested_any = False
    for seed in range(120):
        combat = resolve_pirate_encounter(random.Random(seed), ships)
        debris = resolve_expedition_pirate_debris(
            remaining_ships=dict(combat["remaining_ships"]),
            ship_losses=dict(combat["losses"]),
            pirate_combat=combat,
        )
        if debris is None:
            continue
        assert int(debris["recycler_cap"]) == 20_000
        field = debris["debris"]
        total_debris = int(field.get("total_metal") or 0) + int(field.get("total_crystal") or 0)
        collected_total = int(debris["collected"].get("metal") or 0) + int(
            debris["collected"].get("crystal") or 0
        )
        if total_debris > 0:
            assert collected_total > 0
            harvested_any = True
    assert harvested_any


def test_minefield_still_can_lose_recyclers():
    """Minefield keeps default loss priority — recyclers not pirate-protected."""
    import random
    from game.expedition_events import resolve_minefield_hazard

    ships = {"solar_skiff": 100, "harvest_reclaimer": 2}
    lost_recycler = False
    for seed in range(200):
        hazard = resolve_minefield_hazard(random.Random(seed), ships)
        if int(hazard["losses"].get("harvest_reclaimer") or 0) > 0:
            lost_recycler = True
            break
    assert lost_recycler


def test_pirate_outcome_credits_debris_to_rewards_with_recycler():
    ships = {"solar_skiff": 30, "falcon_interceptor": 150, "harvest_reclaimer": 1}
    for movement_id in range(1, 6000):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=30,
            flight_seconds=120,
            ships=ships,
        )
        if outcome.get("event_key") != "pirate_encounter":
            continue
        if int(outcome.get("losses_total") or 0) <= 0:
            continue
        debris = outcome.get("debris") or {}
        harvested = int(debris.get("harvested_metal") or 0) + int(debris.get("harvested_crystal") or 0)
        if harvested <= 0:
            continue
        rewards = outcome.get("rewards") or {}
        assert int(rewards.get("metal") or 0) + int(rewards.get("crystal") or 0) >= harvested
        _, meta = build_expedition_report("1:2:16", ships, outcome, locale="en")
        assert meta.get("debris")
        return
    pytest.skip("no pirate encounter with losses and recycler salvage in search window")


def test_pirate_encounter_event_weight_is_rare():
    hits = 0
    for movement_id in range(1, 5000):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 2, "falcon_interceptor": 20},
        )
        if outcome["event_key"] == "pirate_encounter":
            hits += 1
    rate = hits / 4999
    assert 0.02 <= rate <= 0.08


def test_pirate_encounter_recyclers_always_survive_even_if_fighters_wipe():
    import random

    ships = {"solar_skiff": 5, "falcon_interceptor": 10, "harvest_reclaimer": 3}
    for seed in range(80):
        combat = resolve_pirate_encounter(random.Random(seed), ships, movement_id=seed)
        remaining = combat["remaining_ships"]
        assert int(remaining.get("harvest_reclaimer") or 0) == 3
        assert "harvest_reclaimer" not in (combat.get("losses") or {})


def test_apply_expedition_ship_losses_keeps_minimum_hull():
    remaining, losses = apply_expedition_ship_losses({"solar_skiff": 1}, 45)
    assert remaining == {"solar_skiff": 1}
    assert losses == {}

    remaining, losses = apply_expedition_ship_losses({"solar_skiff": 10, "falcon_interceptor": 100}, 40)
    assert sum(remaining.values()) >= 1
    assert sum(losses.values()) > 0
    assert sum(remaining.values()) + sum(losses.values()) == 110
    assert remaining.get("solar_skiff") == 10
    assert int(losses.get("falcon_interceptor") or 0) == 44


def test_combat_escorts_absorb_losses_before_expo_hulls():
    ships = {"solar_skiff": 500, "falcon_interceptor": 500}
    remaining, losses = apply_expedition_ship_losses(ships, 30)
    assert remaining.get("solar_skiff") == 500
    assert int(losses.get("falcon_interceptor") or 0) == 300
    assert "solar_skiff" not in losses


def test_expo_only_fleet_still_takes_losses():
    remaining, losses = apply_expedition_ship_losses({"solar_skiff": 500}, 20)
    assert int(losses.get("solar_skiff") or 0) == 100
    assert remaining.get("solar_skiff") == 400


def test_pirate_outcome_deterministic_for_movement():
    kwargs = dict(
        cargo_total=250_000,
        expedition_ship_count=2,
        flight_seconds=90,
        ships={"solar_skiff": 3, "falcon_interceptor": 30},
        empire_daily_total=1_000_000,
    )
    movement_id = _find_movement_for_event("pirate_encounter", ships=kwargs["ships"])
    first = resolve_expedition_outcome(movement_id, **kwargs)
    second = resolve_expedition_outcome(movement_id, **kwargs)
    assert first == second
    assert first["event_key"] == "pirate_encounter"
    assert first.get("pirate_combat")
    assert sum(first["remaining_ships"].values()) >= 1


def test_pirate_defeat_grants_no_loot():
    movement_id = _find_movement_for_event(
        "pirate_encounter",
        ships={"solar_skiff": 1},
        cargo_total=50_000,
    )
    for _ in range(20):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=50_000,
            expedition_ship_count=1,
            flight_seconds=120,
            ships={"solar_skiff": 1},
        )
        if not outcome.get("pirate_won"):
            assert int(outcome["reward_total"]) == 0
            assert not outcome.get("lootboxes")
            return
    pytest.skip("only pirate wins in retry window")


def test_build_expedition_report_includes_pirate_metadata():
    outcome = resolve_expedition_outcome(
        _find_movement_for_event("pirate_encounter", ships={"solar_skiff": 5, "falcon_interceptor": 40}),
        cargo_total=500_000,
        expedition_ship_count=1,
        flight_seconds=120,
        ships={"solar_skiff": 5, "falcon_interceptor": 40},
    )
    _, meta = build_expedition_report("1:2:16", {"solar_skiff": 5, "falcon_interceptor": 40}, outcome, locale="en")
    assert meta.get("pirate_combat")
    assert meta.get("losses_total", 0) >= 0
    if meta.get("losses_total"):
        assert meta.get("remaining_ships")


def test_virtual_pirate_fleet_deterministic_and_positive():
    a = virtual_pirate_fleet(50_000, seed=99)
    b = virtual_pirate_fleet(50_000, seed=99)
    c = virtual_pirate_fleet(50_000, seed=100)
    assert a == b
    assert a != c
    assert sum(a.values()) >= 1


def test_virtual_pirate_fleet_scales_past_former_per_type_cap():
    """Display fleet must scale with pirate_points — no 50k/type mini-fleet illusion."""
    mega = virtual_pirate_fleet(50_000_000, seed=42)
    assert sum(mega.values()) > 50_000
    assert any(int(qty) > 50_000 for qty in mega.values())


def test_void_pirate_combat_research_mostly_weaker_than_player(monkeypatch):
    import random

    import game.models as models
    from game.expedition_events import roll_void_pirate_combat_research

    player_levels = {"weapon_tech": 10, "armor_tech": 8, "shield_tech": 6}
    monkeypatch.setattr(
        models,
        "get_research_levels",
        lambda _pid, conn=None: dict(player_levels),
    )
    weaker = 0
    hotter = 0
    for seed in range(200):
        _mods, snap = roll_void_pirate_combat_research(
            random.Random(seed), player_id=1, conn=object()
        )
        for key, p_lvl in player_levels.items():
            lvl = int(snap[key]["level"])
            assert 0 <= lvl <= p_lvl + 1
            if lvl < p_lvl:
                weaker += 1
            elif lvl > p_lvl:
                hotter += 1
    assert weaker > hotter


def test_publish_expedition_pirate_combat_report_real_battle_meta(monkeypatch):
    ships = {"solar_skiff": 5, "falcon_interceptor": 40, "harvest_reclaimer": 1}
    combat = resolve_pirate_encounter(
        __import__("random").Random(7), ships, movement_id=9001
    )
    captured: dict = {}

    def _fake_publish(**kwargs):
        captured.update(kwargs)
        cr = kwargs.get("combat_result")
        return {
            "ok": True,
            "metadata": {
                "combat_kind": kwargs.get("combat_kind"),
                "attacking_ships": dict(kwargs.get("attacking_ships") or {}),
                "defending_ships": dict(kwargs.get("defending_ships") or {}),
                "attacker_losses": dict(getattr(cr, "attacker_losses", {}) or {}),
                "defender_losses": dict(getattr(cr, "defender_losses", {}) or {}),
                "rounds": [
                    {
                        "number": int(getattr(r, "number", 0) or 0),
                        "attacker_losses": dict(getattr(r, "attacker_losses", {}) or {}),
                        "defender_losses": dict(getattr(r, "defender_losses", {}) or {}),
                    }
                    for r in (getattr(cr, "rounds", ()) or ())
                ],
                "result": "attacker" if combat.get("won") else "defender",
                **dict(kwargs.get("extra_metadata") or {}),
            },
        }

    monkeypatch.setattr(
        "game.combat.publish_attack_combat_report",
        _fake_publish,
    )
    out = publish_expedition_pirate_combat_report(
        player_id=42,
        player_name="Commander",
        coords="1:2:16",
        attacking_ships=ships,
        pirate_combat=combat,
        movement_id=9001,
        locale="en",
        conn=None,
    )
    assert out is not None
    meta = out.get("metadata") or {}
    assert captured.get("combat_kind") == "expedition_pirate"
    assert meta.get("combat_kind") == "expedition_pirate"
    assert meta.get("theater_synthetic") is False
    assert meta.get("real_battle") is True
    assert meta.get("attacking_ships")
    assert "harvest_reclaimer" not in (meta.get("attacking_ships") or {})
    assert meta.get("defending_ships") == combat.get("pirate_ships")
    assert isinstance(meta.get("rounds"), list)
    assert dict(meta.get("attacker_losses") or {}) == dict(combat.get("losses") or {})
    assert dict(meta.get("defender_losses") or {}) == dict(combat.get("defender_losses") or {})
    assert meta.get("combat_research_applicable") is True
    assert meta.get("defender_combat_research_na") is False
    assert meta.get("defender_combat_research") or combat.get("pirate_combat_research")
    assert meta.get("recycler_protected") is True
    assert int(meta.get("fighting_score") or 0) == int(combat.get("fighting_score") or 0)


def test_fleet_publishes_expo_pirate_combat_report_callsite():
    fleet_src = (Path(__file__).resolve().parents[1] / "game" / "fleet.py").read_text(encoding="utf-8")
    assert "publish_expedition_pirate_combat_report" in fleet_src


def test_pirate_salvage_only_on_win():
    import random

    for seed in range(300):
        rng = random.Random(seed)
        combat = resolve_pirate_encounter(rng, {"solar_skiff": 10})
        if not combat.get("won"):
            continue
        salvage_rng = random.Random(seed + 999)
        salvaged, tier = roll_pirate_salvage_rewards(
            salvage_rng,
            pirate_points=int(combat["pirate_points"]),
            fleet_points=int(combat["fleet_points"]),
        )
        for key in salvaged:
            assert key in {"spark_drone", "mule_courier", "veil_probe", "solar_skiff", "falcon_interceptor"}
        return
    pytest.skip("no pirate wins in window")


def test_pirate_defeat_never_grants_salvage():
    movement_id = _find_movement_for_event(
        "pirate_encounter",
        ships={"solar_skiff": 1},
        cargo_total=50_000,
    )
    outcome = resolve_expedition_outcome(
        movement_id,
        cargo_total=50_000,
        expedition_ship_count=1,
        flight_seconds=120,
        ships={"solar_skiff": 1},
    )
    if outcome.get("pirate_won"):
        pytest.skip("movement rolled pirate win")
    assert not outcome.get("salvaged_ships")
    assert int(outcome.get("salvaged_total") or 0) == 0


def test_pirate_salvage_merged_into_return_fleet():
    import random

    ships = {"solar_skiff": 20, "falcon_interceptor": 40}
    fleet_value = calculate_fleet_value(ships)
    for movement_id in range(1, 12000):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships=ships,
        )
        if outcome.get("event_key") != "pirate_encounter" or not outcome.get("pirate_won"):
            continue
        salvaged = dict(outcome.get("salvaged_ships") or {})
        if not salvaged:
            continue
        remaining = dict(outcome["remaining_ships"])
        for key, qty in salvaged.items():
            assert int(remaining.get(key) or 0) >= int(qty)
        repeat = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships=ships,
        )
        assert repeat == outcome
        return
    pytest.skip("no pirate win with salvage in search window")


def test_salvage_tier_distribution_approximate():
    """GC-EXPO-P3: 55% none / 35% small / 10% rare."""
    import random

    tiers: dict[str, int] = {"none": 0, "small": 0, "rare": 0}
    for seed in range(5000):
        _, tier = roll_pirate_salvage_rewards(
            random.Random(seed),
            pirate_points=50_000,
            fleet_points=60_000,
        )
        tiers[tier] = tiers.get(tier, 0) + 1
    total = sum(tiers.values())
    assert tiers["none"] / total == pytest.approx(0.55, abs=0.05)
    assert tiers["small"] / total == pytest.approx(0.35, abs=0.05)
    assert tiers["rare"] / total == pytest.approx(0.10, abs=0.04)


def test_pirate_debris_uses_real_defender_losses():
    """GC-EXPO-BATTLE: debris comes from real battle defender_losses."""
    import random

    ships = {"solar_skiff": 60, "falcon_interceptor": 120}
    combat = None
    for seed in range(80):
        rolled = resolve_pirate_encounter(random.Random(seed), ships, movement_id=seed)
        if int(rolled.get("losses_total") or 0) > 0 or rolled.get("defender_losses"):
            combat = rolled
            break
    assert combat is not None
    debris = resolve_expedition_pirate_debris(
        remaining_ships=dict(combat["remaining_ships"]),
        ship_losses=dict(combat["losses"]),
        pirate_combat=combat,
    )
    if debris is None:
        pytest.skip("no debris from sampled battle")
    field = debris["debris"]
    assert int(field.get("total_metal") or field.get("metal") or 0) + int(
        field.get("total_crystal") or field.get("crystal") or 0
    ) > 0


def test_pirate_debris_persists_remainder_to_galaxy(fleet_db):
    """Onboard reclaimers harvest first; remainder lands on classic slot 1–15 (never 16)."""
    from game.combat import get_debris_at_field
    from game.db import db
    from game.fleet_defs import EXPEDITION_POSITION
    from game.galaxy import POSITION_MAX, POSITION_MIN, get_debris_for_system

    fleet = {"solar_skiff": 50, "falcon_interceptor": 200, "harvest_reclaimer": 1}
    remaining, losses = apply_expedition_ship_losses(fleet, 40)
    assert sum(losses.values()) > 0
    conn = db()
    try:
        debris = resolve_expedition_pirate_debris(
            remaining_ships=remaining,
            ship_losses=losses,
            pirate_combat={
                "won": True,
                "pirate_points": 80_000,
                "recycler_protected": True,
                "defender_losses": {"falcon_interceptor": 80},
            },
            galaxy=1,
            system=2,
            position=EXPEDITION_POSITION,
            conn=conn,
        )
        assert debris is not None
        field = debris["debris"]
        harvested = int(field.get("harvested_metal") or 0) + int(field.get("harvested_crystal") or 0)
        assert harvested > 0
        rem = int(field.get("metal") or 0) + int(field.get("crystal") or 0)
        total = int(field.get("total_metal") or 0) + int(field.get("total_crystal") or 0)
        assert rem == total - harvested
        if rem > 0:
            assert field.get("galaxy_persisted") is True
            pos = int(field.get("position") or 0)
            assert POSITION_MIN <= pos <= POSITION_MAX
            assert pos != EXPEDITION_POSITION
            stored = get_debris_at_field(1, 2, pos, conn=conn)
            assert int(stored.get("metal") or 0) + int(stored.get("crystal") or 0) == rem
            assert field.get("coords")
            by_pos = get_debris_for_system(1, 2, conn)
            assert pos in by_pos
            assert EXPEDITION_POSITION not in by_pos
        else:
            assert field.get("galaxy_persisted") is False
    finally:
        conn.close()


def test_pirate_debris_without_recycler_persists_full_field(fleet_db):
    """No reclaimers aboard → entire combat debris persists on a classic slot."""
    from game.combat import get_debris_at_field
    from game.db import db
    from game.fleet_defs import EXPEDITION_POSITION
    from game.galaxy import POSITION_MAX, POSITION_MIN

    fleet = {"solar_skiff": 80, "falcon_interceptor": 120}
    remaining, losses = apply_expedition_ship_losses(fleet, 25)
    conn = db()
    try:
        debris = resolve_expedition_pirate_debris(
            remaining_ships=remaining,
            ship_losses=losses,
            pirate_combat={
                "won": False,
                "pirate_points": 60_000,
                "defender_losses": {"spark_drone": 25},
            },
            galaxy=3,
            system=4,
            position=EXPEDITION_POSITION,
            conn=conn,
        )
        assert debris is not None
        field = debris["debris"]
        assert int(field.get("harvested_metal") or 0) == 0
        rem = int(field.get("metal") or 0) + int(field.get("crystal") or 0)
        assert rem > 0
        assert field.get("galaxy_persisted") is True
        pos = int(field.get("position") or 0)
        assert POSITION_MIN <= pos <= POSITION_MAX
        assert pos != EXPEDITION_POSITION
        stored = get_debris_at_field(3, 4, pos, conn=conn)
        assert int(stored.get("metal") or 0) + int(stored.get("crystal") or 0) == rem
    finally:
        conn.close()


def test_pirate_debris_full_recycler_cap_skips_persist(fleet_db):
    """When reclaimers carry the entire field, nothing is written to debris_fields."""
    from game.combat import get_debris_at_field
    from game.db import db
    from game.fleet_defs import EXPEDITION_POSITION

    # Huge recycler cargo vs tiny losses → full onboard harvest.
    remaining = {"solar_skiff": 10, "harvest_reclaimer": 50}
    losses = {"solar_skiff": 2}
    conn = db()
    try:
        debris = resolve_expedition_pirate_debris(
            remaining_ships=remaining,
            ship_losses=losses,
            pirate_combat={
                "won": True,
                "pirate_points": 1_000,
                "recycler_protected": True,
                "defender_losses": {"spark_drone": 1},
            },
            galaxy=5,
            system=6,
            position=EXPEDITION_POSITION,
            conn=conn,
        )
        assert debris is not None
        field = debris["debris"]
        rem = int(field.get("metal") or 0) + int(field.get("crystal") or 0)
        harvested = int(field.get("harvested_metal") or 0) + int(field.get("harvested_crystal") or 0)
        assert harvested > 0
        assert rem == 0
        assert field.get("galaxy_persisted") is False
        for pos in range(1, 16):
            stored = get_debris_at_field(5, 6, pos, conn=conn)
            assert int(stored.get("metal") or 0) + int(stored.get("crystal") or 0) == 0
    finally:
        conn.close()


def test_old_pirate_combat_report_enriched_with_expo_salvage(fleet_db):
    """Read-time: old Void-Pirate combat reports inherit recycler salvage from expo report."""
    import json
    import time
    import uuid

    from game.db import db
    from game.messages import get_message
    from game.models import create_user

    ok, err, user = create_user(f"expo_salvage_{uuid.uuid4().hex[:8]}", "test-pass-123")
    assert ok and user, err
    pid = int(user["id"])
    fleet_id = 909090
    now = int(time.time())
    expo_meta = {
        "fleet_id": fleet_id,
        "event_key": "pirate_encounter",
        "report_version": 2,
        "debris": {
            "metal": 5000,
            "crystal": 2000,
            "harvested_metal": 1_176_460_000,
            "harvested_crystal": 0,
            "expedition_field": True,
            "galaxy_persisted": True,
            "coords": "[1:77:16]",
            "position": 16,
        },
    }
    combat_meta = {
        "fleet_id": fleet_id,
        "combat_kind": "expedition_pirate",
        "report_version": 2,
        "target_coords": "[1:77:16]",
        "debris": {
            "metal": 77_000_000_000,
            "crystal": 37_000_000_000,
            "recycler_slots_needed": 5000000,
        },
    }
    conn = db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO player_messages (
                recipient_player_id, sender_player_id, sender_name,
                category, subject, body, is_read, is_archived,
                metadata_json, created_at
            ) VALUES (?, NULL, 'System', 'expedition', 'Expo', 'body', 1, 0, ?, ?);
            """,
            (pid, json.dumps(expo_meta), now),
        )
        cur.execute(
            """
            INSERT INTO player_messages (
                recipient_player_id, sender_player_id, sender_name,
                category, subject, body, is_read, is_archived,
                metadata_json, created_at
            ) VALUES (?, NULL, 'System', 'combat', 'Combat', 'body', 0, 0, ?, ?);
            """,
            (pid, json.dumps(combat_meta), now),
        )
        combat_id = int(cur.lastrowid)
        conn.commit()
    finally:
        conn.close()

    got = get_message(pid, combat_id, mark_read=False)
    assert got["ok"]
    debris = (got["data"]["message"].get("metadata") or {}).get("debris") or {}
    assert debris.get("expedition_field") is True
    assert int(debris.get("harvested_metal") or 0) == 1_176_460_000
    assert int(debris.get("metal") or 0) == 5000
    assert debris.get("galaxy_persisted") is True


def test_ion_storm_delay_within_flight_fraction():
    ships = {"solar_skiff": 2}
    flight_seconds = 200
    movement_id = _find_movement_for_event(
        "ion_storm",
        ships=ships,
        expedition_ship_count=2,
        flight_seconds=flight_seconds,
        cargo_total=250_000,
    )
    outcome = resolve_expedition_outcome(
        movement_id,
        cargo_total=250_000,
        expedition_ship_count=2,
        flight_seconds=flight_seconds,
        ships=ships,
    )
    assert outcome["event_key"] == "ion_storm"
    delay = int(outcome["delay_extra"])
    assert delay >= int(flight_seconds * 0.20)
    assert delay <= int(flight_seconds * 0.60) + 1
    assert int(outcome["reward_total"]) == 0
    assert not outcome.get("remaining_ships")


def test_ion_storm_deterministic():
    kwargs = dict(
        cargo_total=250_000,
        expedition_ship_count=2,
        flight_seconds=180,
        ships={"solar_skiff": 2},
    )
    movement_id = _find_movement_for_event("ion_storm", ships=kwargs["ships"])
    assert resolve_expedition_outcome(movement_id, **kwargs) == resolve_expedition_outcome(
        movement_id, **kwargs
    )


def test_ancient_minefield_never_wipes_fleet():
    import random

    ships = {"solar_skiff": 8, "falcon_interceptor": 60}
    for seed in range(200):
        hazard = resolve_minefield_hazard(random.Random(seed), ships)
        assert sum(hazard["remaining_ships"].values()) >= 1
        assert int(hazard["loss_pct"]) >= 2
        assert int(hazard["loss_pct"]) <= 8


def test_ancient_minefield_outcome_no_loot_and_updates_fleet():
    movement_id = _find_movement_for_event(
        "ancient_minefield",
        ships={"solar_skiff": 15, "falcon_interceptor": 80},
    )
    ships = {"solar_skiff": 15, "falcon_interceptor": 80}
    outcome = resolve_expedition_outcome(
        movement_id,
        cargo_total=500_000,
        expedition_ship_count=2,
        flight_seconds=120,
        ships=ships,
    )
    assert outcome["event_key"] == "ancient_minefield"
    assert int(outcome["reward_total"]) == 0
    assert outcome.get("hazard")
    assert outcome.get("remaining_ships") is not None
    assert sum(outcome["remaining_ships"].values()) >= 1
    sent = sum(ships.values())
    remaining = sum(outcome["remaining_ships"].values())
    assert remaining <= sent
    if int(outcome.get("losses_total") or 0) > 0:
        assert remaining < sent


def test_expedition_weight_audit_gc620j0():
    audit = expedition_event_weight_audit()
    shares = audit["share_by_category"]

    assert audit["total_weight"] == 120
    assert audit["weights_by_key"]["mineral_deposit"] == 28
    assert audit["weights_by_key"]["pirate_encounter"] == 5
    assert audit["weights_by_key"]["ancient_minefield"] == 4
    assert audit["weights_by_key"]["lost_container"] == 5
    assert audit["weights_by_key"]["lost_colony"] == 1
    assert audit["weights_by_key"]["rogue_ai"] == 1
    assert audit["weight_by_category"]["loot"] == 72
    assert audit["weight_by_category"]["legendary"] == 5
    assert audit["weight_by_category"]["treasure"] == 10
    assert shares["legendary"] == pytest.approx(5 / 120, abs=0.001)
    assert 0.035 <= shares["legendary"] <= 0.05
    assert shares["loot"] == pytest.approx(72 / 120, abs=0.001)
    assert 0.58 <= shares["loot"] <= 0.62
    assert 0.08 <= shares["neutral"] <= 0.12
    assert 0.08 <= shares["delay"] <= 0.12
    assert 0.03 <= shares["combat"] <= 0.06
    assert 0.02 <= shares["hazard"] <= 0.05
    assert 0.06 <= shares["treasure"] <= 0.10


def test_expedition_empirical_category_distribution_gc620j0():
    category_hits: dict[str, int] = {}
    key_to_category = {
        "void_scan": "neutral",
        "sensor_glitch": "neutral",
        "mineral_deposit": "loot",
        "fuel_cache": "loot",
        "debris_salvage": "loot",
        "distress_beacon": "loot",
        "ancient_stash": "loot",
        "nav_interference": "delay",
        "ion_storm": "delay",
        "pirate_encounter": "combat",
        "ancient_minefield": "hazard",
        "lost_container": "treasure",
        "abandoned_convoy": "treasure",
        "ancient_derelict": "treasure",
        "spatial_rift": "legendary",
        "time_anomaly": "legendary",
        "ancient_beacon": "legendary",
        "lost_colony": "legendary",
        "rogue_ai": "legendary",
    }
    rolls = 14999
    for movement_id in range(1, rolls + 1):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 2, "falcon_interceptor": 20},
        )
        category = key_to_category[str(outcome["event_key"])]
        category_hits[category] = category_hits.get(category, 0) + 1

    empirical = {cat: hits / rolls for cat, hits in category_hits.items()}
    assert 0.50 <= empirical.get("loot", 0) <= 0.70
    assert 0.05 <= empirical.get("neutral", 0) <= 0.14
    assert 0.05 <= empirical.get("delay", 0) <= 0.15
    assert 0.02 <= empirical.get("combat", 0) <= 0.08
    assert 0.01 <= empirical.get("hazard", 0) <= 0.08
    assert 0.04 <= empirical.get("treasure", 0) <= 0.12
    assert 0.02 <= empirical.get("legendary", 0) <= 0.08


def test_expedition_lootbox_rate_stays_rare():
    """Any-lootbox rate should stay well below ~10% per expedition (GC expo balance)."""
    rolls = 10_000
    with_box = 0
    for movement_id in range(1, rolls + 1):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=5,
            flight_seconds=120,
            ships={"solar_skiff": 5},
        )
        if outcome.get("lootboxes"):
            with_box += 1
    rate = with_box / rolls
    assert 0.03 <= rate <= 0.12, f"lootbox rate {rate:.1%} outside 3–12% band"


def test_expedition_event_bonus_improves_loot_event_rate():
    from game.expedition_events import resolve_expedition_outcome

    empty_hits = 0
    loot_hits = 0
    rolls = 6000
    for movement_id in range(1, rolls + 1):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 2},
            directive_flags={"expedition_event_bonus": 0.05},
        )
        if int(outcome.get("reward_total") or 0) > 0:
            loot_hits += 1
        elif outcome["event_key"] in {"void_scan", "sensor_glitch", "nav_interference", "ion_storm"}:
            empty_hits += 1
    base_empty = 0
    base_loot = 0
    for movement_id in range(1, rolls + 1):
        outcome = resolve_expedition_outcome(
            movement_id + 900_000,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 2},
        )
        if int(outcome.get("reward_total") or 0) > 0:
            base_loot += 1
        elif outcome["event_key"] in {"void_scan", "sensor_glitch", "nav_interference", "ion_storm"}:
            base_empty += 1
    assert loot_hits > base_loot
    assert empty_hits <= base_empty


def test_hazard_events_are_rare_in_weight_table():
    hits = {"ion_storm": 0, "ancient_minefield": 0}
    for movement_id in range(1, 8000):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 2, "falcon_interceptor": 20},
        )
        key = outcome["event_key"]
        if key in hits:
            hits[key] += 1
    total = 7999
    for key, count in hits.items():
        rate = count / total
        assert 0.01 <= rate <= 0.08, f"{key} rate {rate:.3f} out of band"


def test_lost_container_grants_lootbox_and_resources():
    movement_id = _find_movement_for_event("lost_container", ships={"solar_skiff": 2})
    outcome = resolve_expedition_outcome(
        movement_id,
        cargo_total=250_000,
        expedition_ship_count=2,
        flight_seconds=120,
        ships={"solar_skiff": 2},
        empire_daily_total=500_000,
    )
    assert outcome["event_key"] == "lost_container"
    assert outcome.get("lootboxes")
    repeat = resolve_expedition_outcome(
        movement_id,
        cargo_total=250_000,
        expedition_ship_count=2,
        flight_seconds=120,
        ships={"solar_skiff": 2},
        empire_daily_total=500_000,
    )
    assert outcome == repeat


def test_lost_container_lootbox_from_allowed_pool():
    import random

    for seed in range(100):
        boxes = roll_lost_container_lootboxes(random.Random(seed))
        if not boxes:
            continue
        assert boxes[0]["key"] in {
            "generic_supply_container",
            "resource_cache",
            "research_capsule",
            "military_cache",
            "alien_cache",
        }
        return
    pytest.skip("no lootbox rolled")


def test_abandoned_convoy_can_grant_salvage_ships():
    for movement_id in range(1, 15000):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 10, "falcon_interceptor": 40},
            empire_daily_total=1_000_000,
        )
        if outcome["event_key"] != "abandoned_convoy":
            continue
        if outcome.get("salvaged_ships"):
            assert outcome.get("remaining_ships")
            sent = 50
            assert sum(outcome["remaining_ships"].values()) > sent
            for key in outcome["salvaged_ships"]:
                assert key in {
                    "spark_drone",
                    "mule_courier",
                    "veil_probe",
                    "solar_skiff",
                    "falcon_interceptor",
                }
            return
    pytest.skip("no convoy with ship salvage in search window")


def test_ancient_derelict_always_falcon_and_lootbox():
    movement_id = _find_movement_for_event(
        "ancient_derelict",
        ships={"solar_skiff": 5},
        cargo_total=500_000,
    )
    ships = {"solar_skiff": 5}
    outcome = resolve_expedition_outcome(
        movement_id,
        cargo_total=500_000,
        expedition_ship_count=1,
        flight_seconds=120,
        ships=ships,
        empire_daily_total=1_000_000,
    )
    assert outcome["event_key"] == "ancient_derelict"
    assert outcome.get("story_tier") == "legendary"
    assert outcome["salvaged_ships"].get("falcon_interceptor") == 1
    assert outcome.get("lootboxes")
    assert int(outcome["remaining_ships"].get("falcon_interceptor") or 0) >= 1
    assert sum(outcome["remaining_ships"].values()) == 6


def test_ancient_derelict_is_very_rare():
    hits = 0
    for movement_id in range(1, 12000):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 2},
        )
        if outcome["event_key"] == "ancient_derelict":
            hits += 1
    rate = hits / 11999
    assert 0.001 <= rate <= 0.02


def test_story_treasure_events_deterministic():
    for event_key in ("lost_container", "abandoned_convoy", "ancient_derelict"):
        movement_id = _find_movement_for_event(event_key, ships={"solar_skiff": 5, "falcon_interceptor": 20})
        kwargs = dict(
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 5, "falcon_interceptor": 20},
            empire_daily_total=2_000_000,
        )
        assert resolve_expedition_outcome(movement_id, **kwargs) == resolve_expedition_outcome(
            movement_id, **kwargs
        )


def test_legendary_events_deterministic():
    for event_key in ("spatial_rift", "time_anomaly", "ancient_beacon"):
        movement_id = _find_movement_for_event(
            event_key,
            ships={"solar_skiff": 5},
            cargo_total=500_000,
            empire_daily_total=2_000_000,
        )
        kwargs = dict(
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 5},
            empire_daily_total=2_000_000,
        )
        assert resolve_expedition_outcome(movement_id, **kwargs) == resolve_expedition_outcome(
            movement_id, **kwargs
        )


def test_spatial_rift_variants():
    amplified = delayed = 0
    for movement_id in range(1, 12000):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 5},
            empire_daily_total=2_000_000,
        )
        if outcome["event_key"] != "spatial_rift":
            continue
        assert outcome.get("story_tier") == "legendary"
        variant = outcome.get("legendary_variant")
        assert variant in ("amplified", "delayed")
        if variant == "amplified":
            amplified += 1
            assert int(outcome.get("reward_total") or 0) > 0
            assert int(outcome.get("delay_extra") or 0) == 0
        else:
            delayed += 1
            assert int(outcome.get("reward_total") or 0) == 0
            assert int(outcome.get("delay_extra") or 0) >= 30
    assert amplified >= 1
    assert delayed >= 1


def test_time_anomaly_compressed_shortens_return():
    """GC-620J-B: compressed variant applies negative delay_extra (early return)."""
    for movement_id in range(1, 20000):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 5},
            empire_daily_total=2_000_000,
        )
        if outcome["event_key"] != "time_anomaly":
            continue
        assert outcome.get("legendary_variant") in ("dilated", "compressed")
        if outcome.get("legendary_variant") == "compressed":
            assert int(outcome.get("delay_extra") or 0) < 0
            assert int(outcome.get("delay_extra") or 0) >= -int(120 * 0.35)
            return
    pytest.skip("no compressed time anomaly in search window")


def test_return_timing_negative_delay_shortens_duration():
    from game.fleet import _return_timing_from_now

    movement = {"flight_seconds": 100, "return_flight_seconds": 100}
    early = _return_timing_from_now(movement, now=1_000_000, delay_seconds=-30)
    late = _return_timing_from_now(movement, now=1_000_000, delay_seconds=30)
    assert early["return_started_at"] == 1_000_000
    assert early["return_at"] == 1_000_000 + 70
    assert late["return_started_at"] == 1_000_030
    assert late["return_at"] == 1_000_030 + 100


def test_lost_colony_and_rogue_ai_legendary_resolve():
    found = {"lost_colony": False, "rogue_ai": False}
    for movement_id in range(1, 25000):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 5},
            empire_daily_total=2_000_000,
        )
        key = outcome["event_key"]
        if key in found and not found[key]:
            assert outcome.get("story_tier") == "legendary"
            assert outcome.get("legendary_variant")
            found[key] = True
        if all(found.values()):
            return
    pytest.skip(f"missing legendaries in window: {found}")


def test_familiarity_stabilized_reduces_risk_weight():
    from game.expedition_events import _pick_event_key
    import random

    risk = {"pirate_encounter", "ancient_minefield", "ion_storm", "nav_interference"}
    unknown_risk = 0
    stable_risk = 0
    for seed in range(4000):
        if _pick_event_key(random.Random(seed), 2, familiarity_status="unknown") in risk:
            unknown_risk += 1
        if _pick_event_key(random.Random(seed), 2, familiarity_status="stabilized") in risk:
            stable_risk += 1
    assert stable_risk < unknown_risk


def test_legendary_bonus_flag_increases_legendary_picks():
    from game.expedition_events import _LEGENDARY_EVENT_KEYS, _pick_event_key
    import random

    base = 0
    boosted = 0
    for seed in range(5000):
        if _pick_event_key(random.Random(seed), 2) in _LEGENDARY_EVENT_KEYS:
            base += 1
        if _pick_event_key(random.Random(seed), 2, legendary_bonus=0.5) in _LEGENDARY_EVENT_KEYS:
            boosted += 1
    assert boosted > base


def test_ancient_beacon_grants_lootbox_and_resources():
    movement_id = _find_movement_for_event(
        "ancient_beacon",
        ships={"solar_skiff": 5},
        cargo_total=500_000,
        empire_daily_total=2_000_000,
    )
    outcome = resolve_expedition_outcome(
        movement_id,
        cargo_total=500_000,
        expedition_ship_count=2,
        flight_seconds=120,
        ships={"solar_skiff": 5},
        empire_daily_total=2_000_000,
    )
    assert outcome["event_key"] == "ancient_beacon"
    assert outcome.get("story_tier") == "legendary"
    assert outcome.get("legendary_variant") == "beacon"
    assert outcome.get("lootboxes")
    box_key = outcome["lootboxes"][0]["key"]
    assert box_key in {"alien_cache", "premium_cache", "research_capsule"}


def test_legendary_events_are_very_rare():
    hits = {
        "spatial_rift": 0,
        "time_anomaly": 0,
        "ancient_beacon": 0,
        "lost_colony": 0,
        "rogue_ai": 0,
    }
    rolls = 24999
    for movement_id in range(1, rolls + 1):
        outcome = resolve_expedition_outcome(
            movement_id,
            cargo_total=500_000,
            expedition_ship_count=2,
            flight_seconds=120,
            ships={"solar_skiff": 2},
        )
        key = outcome["event_key"]
        if key in hits:
            hits[key] += 1
    total_legendary = sum(hits.values())
    rate = total_legendary / rolls
    assert 0.025 <= rate <= 0.070, f"legendary rate {rate:.3f} out of band"
    for key, count in hits.items():
        assert count >= 1, f"never rolled {key}"


def test_expedition_daily_efficiency_steps():
    from game.expedition_events import expedition_daily_efficiency_multiplier

    assert expedition_daily_efficiency_multiplier(0) == 1.0
    assert expedition_daily_efficiency_multiplier(4) == 1.0
    assert expedition_daily_efficiency_multiplier(29) == 1.0
    assert expedition_daily_efficiency_multiplier(30) == pytest.approx(0.95, abs=0.001)
    assert expedition_daily_efficiency_multiplier(59) == pytest.approx(0.95, abs=0.001)
    assert expedition_daily_efficiency_multiplier(60) == pytest.approx(0.90, abs=0.001)
    assert expedition_daily_efficiency_multiplier(330) == pytest.approx(0.45, abs=0.001)
    assert expedition_daily_efficiency_multiplier(400) == pytest.approx(0.45, abs=0.001)


@pytest.fixture()
def fleet_db(tmp_path, monkeypatch):
    """Plain migrated temp DB for the daily-efficiency tests below — they
    only need `expedition_daily_value` storage via `game.db.db()`, not a
    player/homeworld."""
    import game.db as gdb

    db_path = tmp_path / "expedition_daily.db"
    monkeypatch.setenv("GC_DB_PATH", str(db_path))
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-not-default-value-32chars")
    gdb._DB_PATH = None
    from game.models import init_db

    init_db()
    import migrate

    migrate.main()
    yield db_path
    gdb._DB_PATH = None


def test_expedition_daily_efficiency_ignores_expo_value(fleet_db):
    from game.db import db
    from game.expedition_events import (
        expedition_daily_status,
        get_expedition_daily_count,
        record_expedition_daily_value,
    )

    conn = db()
    uid = 42
    ts = 1_700_000_000.0
    for mid in range(6001, 6005):
        record_expedition_daily_value(uid, mid, 50_000, conn=conn, ts=ts)
    conn.commit()
    assert get_expedition_daily_count(uid, conn=conn, ts=ts) == 4
    status = expedition_daily_status(uid, conn=conn, ts=ts)
    assert status["daily_efficiency_pct"] == 100
    conn.close()


def test_expedition_daily_efficiency_reduces_loot(fleet_db):
    from game.db import db
    from game.expedition_events import (
        get_expedition_daily_count,
        record_expedition_daily_value,
        resolve_expedition_outcome,
    )

    conn = db()
    uid = 42
    ts = 1_700_000_000.0
    for mid in range(9001, 9031):
        record_expedition_daily_value(uid, mid, 1200, conn=conn, ts=ts)
    conn.commit()
    assert get_expedition_daily_count(uid, conn=conn, ts=ts) == 30

    high = resolve_expedition_outcome(
        1001,
        cargo_total=5_000_000_000,
        expedition_ship_count=1,
        flight_seconds=120,
        ships=_SMALL_FLEET,
        daily_efficiency_mult=1.0,
    )
    low = resolve_expedition_outcome(
        1001,
        cargo_total=5_000_000_000,
        expedition_ship_count=1,
        flight_seconds=120,
        ships=_SMALL_FLEET,
        daily_efficiency_mult=0.95,
    )
    if int(high.get("reward_total") or 0) > 0:
        assert int(low.get("reward_total") or 0) < int(high.get("reward_total") or 0)
    conn.close()


def test_expedition_daily_efficiency_per_player(fleet_db):
    from game.db import db
    from game.expedition_events import expedition_daily_status, record_expedition_daily_value

    conn = db()
    ts = 1_700_000_000.0
    for mid in range(7001, 7031):
        record_expedition_daily_value(1, mid, 500, conn=conn, ts=ts)
    conn.commit()
    assert expedition_daily_status(1, conn=conn, ts=ts)["daily_efficiency_pct"] == 95
    assert expedition_daily_status(2, conn=conn, ts=ts)["daily_efficiency_pct"] == 100
    conn.close()


def test_record_expedition_daily_value_idempotent(fleet_db):
    from game.db import db
    from game.expedition_events import get_expedition_daily_expo_value, record_expedition_daily_value

    conn = db()
    uid = 99
    ts = 1_700_000_000.0
    assert record_expedition_daily_value(uid, 5001, 1200, conn=conn, ts=ts)
    assert not record_expedition_daily_value(uid, 5001, 1200, conn=conn, ts=ts)
    assert get_expedition_daily_expo_value(uid, conn=conn, ts=ts) == 1200
    conn.commit()
    conn.close()


def test_expedition_daily_status_includes_reset_at(fleet_db):
    from game.db import db
    from game.expedition_events import expedition_daily_status

    conn = db()
    ts = 1_700_000_000.0
    status = expedition_daily_status(42, conn=conn, ts=ts)
    assert status["daily_efficiency_pct"] == 100
    assert status["reset_at"] == int((int(ts // 86400) + 1) * 86400)
    conn.close()
