"""V2, fleet and combat: what the target window preselects and which texts it needs."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIVE = (ROOT / "static/v2/live.js").read_text(encoding="utf-8")
LANGS = ("de", "en", "es", "fr", "pl", "pt", "ru", "tr")


def run_js(code: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def between(start: str, end: str) -> str:
    assert LIVE.count(start) == 1 and LIVE.count(end) >= 1, (start, end)
    return start + LIVE.split(start, 1)[1].split(end, 1)[0]


def preselect(ships: dict, last: dict, calls: str):
    code = between("const CARRY = ", "function choose(k)")
    return run_js(
        f"const BOOT={{player_id:7}},G={{ships:{json.dumps(ships)}}};"
        f"globalThis.localStorage={{getItem:()=>{json.dumps(json.dumps(last))}}};{code};"
        f"console.log(JSON.stringify([{calls}]))"
    )


def test_target_window_preselects_what_the_mission_needs():
    ships = {"veil_probe": 20, "harvest_reclaimer": 30, "seed_ark": 2, "atlas_hauler": 4, "falcon_interceptor": 9}
    spy, few, many, rock, ark, cargo, attack = preselect(
        ships,
        {"spy": {"veil_probe": 5}},
        "first('spy',{}),first('recycle',{debris:{recycler_slots_needed:17}}),"
        "first('recycle',{debris:{recycler_slots_needed:99}}),"
        "first('recycle',{has_asteroid:true,asteroid:{recycler_slots_needed:3}}),"
        "first('colonize',{}),first('transport',{}),first('attack',{})",
    )
    assert spy == {"veil_probe": 5}
    assert few == {"harvest_reclaimer": 17}
    assert many == {"harvest_reclaimer": 30}, "never more than are there"
    assert rock == {"harvest_reclaimer": 3}
    assert ark == {"seed_ark": 1}
    assert cargo == {"atlas_hauler": 4}
    assert attack == {}, "an attack is never filled in without being asked"


def test_target_window_without_ships_or_history():
    assert preselect({}, {}, "first('spy',{}),first('recycle',{}),first('colonize',{}),first('transport',{})") == [{}, {}, {}, {}]


def test_target_window_hides_no_ship():
    assert "data-pick=\"rest\"" in LIVE and "if (k === 'rest') pop.all = true" in LIVE


def test_texts_exist_in_all_languages():
    keys = (
        "v2_inactive v2_too_strong v2_too_weak v2_victory v2_defeat v2_own_losses v2_enemy_losses v2_all_warships "
        "v2_like_last v2_deselect v2_other_ships v2_report v2_reports_more v2_attacks_24h v2_fleet_to v2_recall_sure "
        "v2_send_recyclers v2_back_at v2_ships v2_defenses"
    ).split()
    for lang in LANGS:
        texts = json.loads((ROOT / f"locales/{lang}.json").read_text(encoding="utf-8"))
        assert all(texts.get(k) for k in keys), lang
        assert "{time}" in texts["v2_recall_sure"], lang
        assert "{n}" in texts["v2_other_ships"] and "{n}" in texts["v2_reports_more"], lang
