#!/usr/bin/env python3
"""GC-COMBAT-TYPES-001: calculated balance report, using the real combat code only.

    python scripts/combat_types_report.py            # full report (Markdown on stdout)
    python scripts/combat_types_report.py --quick    # fewer fights per line

Every line runs the same battle seeds with and without the types, so differences come from the
types alone. Losses are shares of the own force by build cost. No database, no network.
"""

from __future__ import annotations

import argparse
import random
from concurrent.futures import ProcessPoolExecutor
import sys
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from game import combat_honor as ch  # noqa: E402
from game import combat_types as ct  # noqa: E402
from game import fleet_evade as fe  # noqa: E402
from game.combat import (  # noqa: E402
    CombatModifiers,
    _side_from_stacks,
    _side_strength_parts,
    attacker_stacks_from_fleet,
    defender_stacks_from_planet,
    remaining_stock,
    simulate_battle,
)
from game.defense_defs import get_defense, is_known_defense_key  # noqa: E402
from game.fleet_defs import get_ship  # noqa: E402

Units = Dict[str, int]
BASE_STEPS = (0.60, 0.70, 0.85, 1.00, 1.20, 1.50)
TINY_STEPS = (0.10, 0.20, 0.30, 0.45)

# size -> (research level, attacker mix, defender fleet, defender planet with defence)
ACCOUNTS: Dict[str, Tuple[int, Units, Units, Units]] = {
    "small": (
        3,
        {"falcon_interceptor": 120, "spark_drone": 80, "mule_courier": 20},
        {"falcon_interceptor": 120, "spark_drone": 80, "mule_courier": 20},
        {"slug_launcher": 150, "sentinel_turret": 80, "plasma_arc": 60, "falcon_interceptor": 20},
    ),
    "middle": (
        10,
        {"falcon_interceptor": 500, "ironclad_frigate": 100, "spark_drone": 150, "atlas_hauler": 25},
        {"falcon_interceptor": 500, "ironclad_frigate": 100, "spark_drone": 150, "atlas_hauler": 25},
        {
            "slug_launcher": 500,
            "plasma_arc": 300,
            "ion_bastion": 70,
            "flak_array": 20,
            "pulse_barrier": 7,
            "falcon_interceptor": 70,
        },
    ),
    "large": (
        25,
        {"falcon_interceptor": 90_000, "ironclad_frigate": 40_000, "eclipse_runner": 9_000, "atlas_hauler": 9_000},
        {"falcon_interceptor": 90_000, "ironclad_frigate": 40_000, "eclipse_runner": 9_000, "atlas_hauler": 9_000},
        {
            "plasma_arc": 60_000,
            "ion_bastion": 30_000,
            "flak_array": 9_000,
            "pulse_barrier": 2_000,
            "orbital_shield": 300,
            "ironclad_frigate": 9_000,
        },
    ),
}

W, S = ct.WEAPON_TYPES, ct.SHIELD_TYPES
DEFENDER = ("missile", "mirror")  # strong against it: missile; weak: beam; neutral: pulse


def _types(kind: str, intel: int = 0) -> Optional[ct.BattleTypes]:
    """``kind`` is seen from the ATTACKER; the defender always has ``DEFENDER`` set."""
    dw, ds = DEFENDER
    weapon = {ct.matchup(w, ds): w for w in W}
    shield = {ct.matchup(dw, s): s for s in S}
    right_w, wrong_w, even_w = weapon["strong"], weapon["weak"], weapon["neutral"]
    right_s, wrong_s, even_s = shield["weak"], shield["strong"], shield["neutral"]
    if kind == "today":
        return None
    return {
        "right": ct.BattleTypes(right_w, right_s, dw, ds, intel),
        "half": ct.BattleTypes(right_w, even_s, dw, ds, intel),
        "neutral": ct.BattleTypes(even_w, even_s, dw, ds, intel),
        "wrong": ct.BattleTypes(wrong_w, wrong_s, dw, ds, intel),
        "vs_open": ct.BattleTypes(right_w, right_s, None, None, intel),
        "att_open": ct.BattleTypes(None, None, dw, ds, intel),
    }[kind]


def split(units: Mapping[str, int]) -> Tuple[Units, Units]:
    ships = {k: v for k, v in units.items() if not is_known_defense_key(k)}
    return ships, {k: v for k, v in units.items() if k not in ships}


def value(units: Mapping[str, int]) -> int:
    total = 0
    for key, qty in units.items():
        spec = (get_defense(key) if is_known_defense_key(key) else get_ship(key)) or {}
        total += int(qty) * sum(int(v or 0) for v in (spec.get("build_cost") or {}).values())
    return total


def mods(level: int) -> CombatModifiers:
    return CombatModifiers(weapon_bonus=level * 0.05, armor_bonus=level * 0.05, shield_bonus=level * 0.05)


def parts(units: Mapping[str, int], m: CombatModifiers) -> Tuple[int, int]:
    ships, defense = split(units)
    return _side_strength_parts(_side_from_stacks(defender_stacks_from_planet(ships, defense), mods=m), m)


def strength(attacker: Mapping[str, int], defender: Mapping[str, int], m: CombatModifiers) -> float:
    return ct.strength_ratio(parts(attacker, m), parts(defender, m))


def scaled(units: Mapping[str, int], factor: float) -> Units:
    return {k: max(1, int(round(v * factor))) for k, v in units.items()}


def fight(attacker: Units, defender: Units, level: int, types, runs: int, aid=None) -> Tuple[float, float, float]:
    """(attacker win rate, attacker loss share, defender loss share)."""
    m = mods(level)
    ships, defense = split(defender)
    atk, dfn = attacker_stacks_from_fleet(attacker), defender_stacks_from_planet(ships, defense)
    wins = 0
    lost_a = lost_d = 0
    for i in range(runs):
        r = simulate_battle(
            atk,
            dfn,
            rng=random.Random(1000 + i),
            attacker_modifiers=m,
            defender_modifiers=m,
            combat_types=types,
            titan_aid=aid,
        )
        wins += r.winner == "attacker"
        lost_a += value(r.attacker_losses)
        lost_d += value(r.defender_losses)
    return wins / runs, lost_a / runs / value(attacker), lost_d / runs / value(defender)


_POOL: Optional[ProcessPoolExecutor] = None


def fights(jobs: Sequence[tuple]) -> List[Tuple[float, float, float]]:
    """``fight`` for many argument tuples, in order."""
    if _POOL is None:
        return [fight(*job) for job in jobs]
    return [f.result() for f in [_POOL.submit(fight, *job) for job in jobs]]


def cell(result: Tuple[float, float, float]) -> str:
    return f"{result[0] * 100:.0f} % / {result[1] * 100:.0f} / {result[2] * 100:.0f}"


def table(head: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for row in rows:
        print("| " + " | ".join(row) + " |")
    print()


def runs_for(size: str, quick: bool) -> int:
    base = {"small": 200, "middle": 60, "large": 40}[size]
    return max(10, base // 4) if quick else base


def calibrated(attacker: Units, defender: Units, level: int) -> Units:
    """Attacker mix scaled to exactly the defender's strength (100 %)."""
    return scaled(attacker, 1.0 / strength(attacker, defender, mods(level)))


def section_main(quick: bool) -> None:
    print("## Fights at 60 to 150 % strength\n")
    print("Each cell: attacker wins / attacker losses % / defender losses %. Defender has both types set.")
    print("100 % = same strength (square root of firepower times staying power) as the defender.\n")
    for size, (level, atk, fleet, planet) in ACCOUNTS.items():
        for name, target in (("fleet vs fleet", fleet), ("fleet vs defence", planet)):
            full = calibrated(atk, target, level)
            kinds = ("today", "right", "half", "neutral", "wrong")
            n = runs_for(size, quick)
            done = fights([(scaled(full, s), target, level, _types(k), n) for s in BASE_STEPS for k in kinds])
            rows = [
                [f"{s * 100:.0f} %"] + [cell(x) for x in done[i * len(kinds) : (i + 1) * len(kinds)]]
                for i, s in enumerate(BASE_STEPS)
            ]
            print(f"### {size} account, {name}\n")
            table(("Strength", "Today", "Both right", "One right", "Neutral", "Both wrong"), rows)


def break_even(full: Units, target: Units, level: int, types, runs: int) -> float:
    """Attacker strength at which half of the attacks are won."""
    low, high = 0.3, 2.5
    for _ in range(8):
        mid = (low + high) / 2
        if fight(scaled(full, mid), target, level, types, runs)[0] >= 0.5:
            high = mid
        else:
            low = mid
    return (low + high) / 2


def section_even(quick: bool) -> None:
    print("## Strength an attacker needs to win every second fight\n")
    kinds = (
        _types("today"), _types("right", 3), _types("right"), _types("half"), _types("neutral"),
        _types("wrong"), _types("vs_open"), _types("att_open"),
    )
    cases = [
        (size, name, level, atk, target)
        for size, (level, atk, fleet, planet) in ACCOUNTS.items()
        for name, target in (("fleet", fleet), ("defence", planet))
    ]
    runs = 8 if quick else 20
    jobs = [(calibrated(atk, target, level), target, level, k, runs) for _s, _n, level, atk, target in cases for k in kinds]
    done = [f.result() for f in [_POOL.submit(break_even, *j) for j in jobs]] if _POOL else [break_even(*j) for j in jobs]
    n = len(kinds)
    table(
        ("Case", "Today", "Both right + intel 3", "Both right", "One right", "Neutral", "Both wrong", "Defender set nothing", "Attacker set nothing"),
        [
            [f"{case[0]}, vs {case[1]}"] + [f"{x * 100:.0f} %" for x in done[i * n : (i + 1) * n]]
            for i, case in enumerate(cases)
        ],
    )


def section_defender(quick: bool) -> None:
    print("## Nobody chose, or only one side did (middle account, fleet vs fleet)\n")
    level, atk, fleet, _planet = ACCOUNTS["middle"]
    full = calibrated(atk, fleet, level)
    kinds = ("today", "vs_open", "att_open")
    n = runs_for("middle", quick)
    done = fights([(scaled(full, s), fleet, level, _types(k), n) for s in BASE_STEPS for k in kinds])
    rows = [
        [f"{s * 100:.0f} %"] + [cell(x) for x in done[i * 3 : i * 3 + 3]] for i, s in enumerate(BASE_STEPS)
    ]
    table(("Attacker strength", "Today = nobody chose", "Only attacker chose", "Only defender chose"), rows)


def section_tiny(quick: bool) -> None:
    print("## The much weaker player: 10 to 45 % strength\n")
    print("Each cell: attacker wins / attacker losses % / defender losses %. Intel = weak-point intel level 3.\n")
    for size, (level, atk, fleet, planet) in ACCOUNTS.items():
        for name, target in (("fleet vs fleet", fleet), ("fleet vs defence", planet)):
            full = calibrated(atk, target, level)
            steps = TINY_STEPS + (0.60, 0.70, 0.75)
            kinds = (_types("today"), _types("right"), _types("right", 3))
            n = runs_for(size, quick)
            done = fights([(scaled(full, s), target, level, k, n) for s in steps for k in kinds])
            rows = [
                [f"{s * 100:.0f} %"]
                + [f"{w * 100:.0f} % / {a * 100:.0f} / {d * 100:.1f}" for w, a, d in done[i * 3 : i * 3 + 3]]
                for i, s in enumerate(steps)
            ]
            print(f"### {size} account, {name}\n")
            table(("Strength", "Today", "Both right", "Both right + intel"), rows)


def waves(full: Units, target: Units, level: int, n: int, kind: str, runs: int) -> Tuple[float, float]:
    """(attacker losses, defender losses) after ``n`` equal waves, shares of the starting forces."""
    m = mods(level)
    wave = scaled(full, 1.0 / n)
    start_a, start_d = value(wave) * n, value(target)
    lost_a = lost_d = 0
    for i in range(runs):
        left = dict(target)
        for k in range(n):
            if not left:
                break
            ships, defense = split(left)
            r = simulate_battle(
                attacker_stacks_from_fleet(wave),
                defender_stacks_from_planet(ships, defense),
                rng=random.Random(5000 + i * 31 + k),
                attacker_modifiers=m,
                defender_modifiers=m,
                combat_types=_types(kind),
            )
            lost_a += value(r.attacker_losses)
            left = remaining_stock(left, r.defender_losses)
        lost_d += start_d - value(left)
    return lost_a / runs / start_a, lost_d / runs / start_d


def section_waves(quick: bool) -> None:
    print("## Splitting one fleet into waves to look weak (middle account)\n")
    print("Each cell: attacker losses % / defender losses %, all waves together.\n")
    level, atk, fleet, planet = ACCOUNTS["middle"]
    runs = 5 if quick else 20
    for name, target in (("fleet vs fleet", fleet), ("fleet vs defence", planet)):
        full = calibrated(atk, target, level)
        rows = []
        lines = [(s, k) for s in (0.85, 1.0, 1.2, 1.5, 2.0) for k in ("today", "right")]
        jobs = [(scaled(full, s), target, level, n, k, runs) for s, k in lines for n in (1, 2, 3, 5)]
        done = [f.result() for f in [_POOL.submit(waves, *job) for job in jobs]] if _POOL else [waves(*j) for j in jobs]
        for i, (step, kind) in enumerate(lines):
            rows.append(
                [f"{step * 100:.0f} %", kind]
                + [f"{a * 100:.0f} / {d * 100:.0f}" for a, d in done[i * 4 : i * 4 + 4]]
            )
        print(f"### {name}\n")
        table(("Total strength", "Types", "1 wave", "2 waves", "3 waves", "5 waves"), rows)


def section_titan(quick: bool) -> None:
    print("## Honour: the titan on the weaker defender's side\n")
    print(f"The titan takes {ch.TITAN_TANK_PCT} % of the attacker's hits and adds {ch.TITAN_BOOST_PCT} % to the defender's.")
    print("Each cell: attacker wins / attacker losses % / defender losses %.\n")
    aid = ch.plan_titan(ch.TITAN_THRESHOLD - 1, ch.TARGET_WEAKER)
    columns = ((None, None), (None, aid), (_types("wrong"), None), (_types("wrong"), aid))
    steps = TINY_STEPS + (0.60, 0.70)
    for size, (level, atk, fleet, planet) in ACCOUNTS.items():
        for name, target in (("defender with a fleet", fleet), ("defender with defence", planet)):
            attacker = scaled(calibrated(atk, target, level), 1.0)
            n = runs_for(size, quick)
            done = fights([(attacker, scaled(target, s), level, t, n, a) for s in steps for t, a in columns])
            rows = [
                [f"{s * 100:.0f} %"]
                + [f"{w * 100:.0f} % / {a * 100:.1f} / {d * 100:.0f}" for w, a, d in done[i * 4 : i * 4 + 4]]
                for i, s in enumerate(steps)
            ]
            print(f"### {size} account, {name}\n")
            table(("Defender strength", "Today", "With titan", "Defender's types right", "Types right + titan"), rows)


def section_evade(quick: bool) -> None:
    """What each setting does with the stationed fleet; the fight itself is the unchanged one."""
    from game.fleet_calc import calculate_distance, calculate_fuel_cost

    steps = (0.05, 0.09, 0.15, 0.50, 1.00, 1.40, 1.60, 2.00, 3.00)
    print("## Escaping fleet: who leaves, and what it saves\n")
    print("Planet with a fleet and defences. Strength of the attacker compared with both together.\n")
    for size, (level, atk, fleet, planet) in ACCOUNTS.items():
        walls = split(planet)[1]
        target = {**walls, **fleet}
        full = calibrated(atk, target, level)
        attackers = [scaled(full, s) for s in steps]
        n = runs_for(size, quick)
        stay = fights([(a, target, level, None, n, None) for a in attackers])
        gone = fights([(a, walls, level, None, n, None) for a in attackers])
        m = mods(level)
        rows = []
        for s, a, (_w, stay_a, stay_d), (_w2, gone_a, gone_d) in zip(steps, attackers, stay, gone):
            leaves = [
                "leaves" if fe.should_evade(mode, parts(a, m), parts(target, m)) else "fights"
                for mode in (fe.MODE_STRONGER, fe.MODE_ALWAYS)
            ]
            rows.append(
                [f"{s * 100:.0f} %", *leaves]
                + [f"{stay_a * 100:.0f} / {stay_d * 100:.1f}", f"{gone_a * 100:.0f} / {gone_d * 100:.1f}"]
            )
        print(f"### {size} account\n")
        table(
            (
                "Attacker strength",
                "evade_stronger",
                "evade_always",
                "Fleet stays: attacker / defender losses %",
                "Fleet gone: attacker / defence losses %",
            ),
            rows,
        )
    print("### Fuel of one emergency start\n")
    print("Without fuel research, full speed, to the nearest own planet.\n")
    rows = []
    for size, (_level, _atk, fleet, _planet) in ACCOUNTS.items():
        for name, there in (("same system", (1, 100, 9)), ("10 systems away", (1, 110, 5)), ("next galaxy", (2, 100, 5))):
            normal = max(1, calculate_fuel_cost(fleet, calculate_distance((1, 100, 5), there), fe.START_SPEED_PERCENT))
            costs = [normal] + [normal * fe.FUEL_FACTOR[x] for x in (fe.MODE_STRONGER, fe.MODE_ALWAYS)]
            rows.append([size, name] + [f"{c:,}".replace(",", " ") for c in costs])
    table(("Account", "Nearest own planet", "Normal flight", "evade_stronger", "evade_always"), rows)


def section_choice() -> None:
    print("## What a choice is worth\n")
    print("Hit factors by own strength (own / enemy).\n")
    rows = []
    for s in (0.10, 0.45, 0.60, 0.80, 0.90, 1.00, 1.10, 1.25, 1.50, 2.00):
        g = ct.choice_gain(s)
        rows.append(
            [
                f"{s * 100:.0f} %",
                f"x{g:.3f}",
                f"x{1 / g:.3f}",
                f"x{ct.choice_gain(s, open_enemy=True):.3f}",
                f"x{ct.choice_gain(s, intel_level=3):.3f}",
            ]
        )
    table(
        ("Own strength", "Own hits, right weapon", "Enemy hits, right shield", "Own hits, enemy has no type", "Right weapon + intel 3"),
        rows,
    )


def section_game() -> None:
    """Average advantage per matchup under the possible states of knowledge (geometric mean)."""
    import math

    print("## Should a defender choose at all?\n")
    print("Average effect on the ratio attacker hits / defender hits; above 1 is good for the attacker.\n")

    def ratio(types: ct.BattleTypes, s: float) -> float:
        r = ct.resolve_battle_types(types, strength_ratio=s)
        return math.log(r["attacker_hit_factor"] / r["defender_hit_factor"])

    rows = []
    for s in (0.6, 0.8, 1.0, 1.25, 1.6):
        open_def = ratio(ct.BattleTypes(W[0], S[0], None, None), s)
        blind = [ratio(ct.BattleTypes(w, sh, "missile", "mirror"), s) for w in W for sh in S]
        # Spying rules out one wrong answer per type; the attacker picks the answer that cannot lose.
        spied = []
        for dw in W:
            for ds in S:
                for not_w in (x for x in W if x != dw):
                    for not_s in (x for x in S if x != ds):
                        left_w, left_s = [x for x in W if x != not_w], [x for x in S if x != not_s]
                        aw = max(W, key=lambda x: sum(ratio(ct.BattleTypes(x, None, None, d), s) for d in left_s))
                        ash = max(S, key=lambda x: sum(ratio(ct.BattleTypes(None, x, d, None), s) for d in left_w))
                        spied.append(ratio(ct.BattleTypes(aw, ash, dw, ds), s))
        known = ratio(_types("right"), s)
        lazy = ratio(_types("att_open"), s)
        rows.append(
            [f"{s * 100:.0f} %"]
            + [f"{math.exp(v):.2f}" for v in (open_def, sum(spied) / len(spied), sum(blind) / len(blind), known, lazy)]
        )
    table(
        ("Attacker strength", "Defender set nothing", "Set, attacker spied", "Set, attacker guesses", "Set, attacker knows it", "Set, attacker set nothing"),
        rows,
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--only", choices=("choice", "game", "even", "main", "defender", "tiny", "waves", "titan", "evade"))
    parser.add_argument("--jobs", type=int, default=4, help="parallel processes (1 = none)")
    args = parser.parse_args(argv)
    global _POOL
    if args.jobs > 1:
        _POOL = ProcessPoolExecutor(max_workers=args.jobs)
    sections = {
        "choice": section_choice,
        "game": section_game,
        "even": lambda: section_even(args.quick),
        "main": lambda: section_main(args.quick),
        "defender": lambda: section_defender(args.quick),
        "tiny": lambda: section_tiny(args.quick),
        "waves": lambda: section_waves(args.quick),
        "titan": lambda: section_titan(args.quick),
        "evade": lambda: section_evade(args.quick),
    }
    for name, run in sections.items():
        if args.only in (None, name):
            run()
            sys.stdout.flush()
    if _POOL is not None:
        _POOL.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
