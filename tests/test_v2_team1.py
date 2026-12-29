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


def landings(first_poll: list, second_poll: list, recalled=()):
    code = between("const called = new Set()", "// Fremde Post")
    return run_js(
        f"{code};for(const q of {json.dumps(list(recalled))})called.add(q);landings({json.dumps(first_poll)});"
        f"landings({json.dumps(second_poll)});"
        "console.log(JSON.stringify([Object.fromEntries(Object.entries(landed).map(([k,v])=>[k,v.map(m=>m.movement_id)])),oldShips]))"
    )


def fleet(i: int, mission: str, status: str = "outbound"):
    return {"movement_id": i, "mission": mission, "status": status}


def test_report_card_only_for_fleets_that_reached_their_target():
    out = [fleet(1, "attack"), fleet(2, "spy"), fleet(3, "transport"), fleet(4, "expedition", "holding"), fleet(5, "recycle"),
           fleet(6, "attack", "returning"), fleet(7, "deploy"), fleet(8, "hold", "holding")]
    after = [fleet(1, "attack", "returning"), fleet(2, "spy"), fleet(3, "transport", "returning"),
             fleet(4, "expedition", "returning"), fleet(5, "recycle", "returning"), fleet(8, "hold", "returning")]
    landed, stale = landings(out, after, recalled=[3])
    assert landed == {"combat": [1], "expedition": [4], "system": [5, 7]}
    assert stale is True, "a fleet came home, the ship stock must be read again"


def test_report_card_asks_nothing_without_a_landing():
    out = [fleet(1, "attack"), fleet(2, "expedition", "holding")]
    assert landings(out, out) == [{}, False]


def test_report_is_opened_only_when_the_card_can_be_seen():
    body = between("let card = null; function showNews()", "async function openNews(k)")
    assert "if (calm && !asking && !news[0]?.d" in body and "letters().then(showNews)" in body
    assert LIVE.count("letters()") == 2, "reading a report marks it as read, so only showNews may start it"


def test_recall_needs_a_second_press():
    assert "data-turn=\"${m.movement_id}\"" in LIVE and "data-recall=\"${m.movement_id}\"" not in LIVE


def test_quick_targets_and_coordinates_field():
    code = between("const near = () =>", "function drawPop(placeIt)")
    html = run_js(
        "const bare=c=>String(c).replace(/[\\[\\]]/g,''),coords=p=>p.coordinates_formatted.match(/\\d+/g).map(Number),esc=String,t=String,"
        "G={gs:{active_planet_id:1},planets:[{planet_id:1,name:'A',coordinates_formatted:'[3:50:14]'},{planet_id:2,name:'B',coordinates_formatted:'[4:7:3]'}]},"
        f"home=()=>G.planets[0];{code};console.log(JSON.stringify(near()))"
    )
    assert 'data-far="4:7:3"' in html and 'data-far="3:50:16"' in html
    assert 'data-far="3:50:14"' not in html, "the planet itself is no target"
    assert "$('#coord').inputMode = 'decimal'" in LIVE


def test_report_card_leaves_other_mail_unread():
    code = between("const fits = ", "async function letters()")
    calls = [("combat", "Kampfbericht — Karthon"), ("combat", "Verteidigung — Heimat"), ("combat", "Kampfbericht"),
             ("espionage", "Spionagebericht — [3:50:2]"), ("espionage", "Spionage [3:50:14]"), ("system", "Allianz-Spende")]
    got = run_js(
        "const bare=c=>c.replace(/[\\[\\]]/g,''),G={planets:[{name:'Heimat'}]},M=[{target_coords:'[3:50:2]',target_name:'Karthon'}];"
        f"{code};console.log(JSON.stringify({json.dumps(calls)}.map(([k,n])=>fits(k,n,M))))"
    )
    assert got == [True, False, True, True, False, False]
