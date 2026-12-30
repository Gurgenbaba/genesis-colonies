"""V2, fleet and combat: target window, sending, recall and report cards. The real functions of live.js run in node."""
import json
import re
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
    out = subprocess.run([node, "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def between(start: str, end: str) -> str:
    assert LIVE.count(start) == 1, start
    tail = LIVE.split(start, 1)[1]
    assert end in tail, end
    return start + tail.split(end, 1)[0]


SHIPS = between("const CARRY = ", "function mission(mis)")
LOADING = between("function load(k)", "// Schnellknoepfe")
SEND = between("async function send()", "// eigene Flotte unterwegs.")
TURN = between("function turn(b)", "function openFly(id)")
REPORTS = between("const called = new Set()", "async function planets()")
CARD = between("const sum = o =>", "let card = null;")

# A tiny page: only the fields the functions touch.
PAGE = """
const BOOT={player_id:7},RES=[['metal'],['crystal'],['fuel_cells']],store={},calls=[],told=[];
globalThis.localStorage={getItem:k=>store[k]??null,setItem:(k,v)=>{store[k]=v}};
const G={ships:{},gs:{},view:'system'},stock={metal:0,crystal:0,fuel_cells:0};let pop=null;
const have=k=>stock[k],t=k=>k==='v2_recall_sure'?'back{time}':k,esc=String,fmt=String,tight=String,num=v=>parseInt(v)||0,rid=()=>'r',why=r=>r.reason;
const some=o=>Object.fromEntries(Object.entries(o).filter(e=>e[1]>0)),bare=c=>String(c||'').replace(/[\\[\\]]/g,'');
const cls=()=>({add(){},remove(){},contains:()=>false});
const field=data=>({dataset:data,value:'',classList:cls()}),
 F={res:RES.map(([k])=>field({res:k})),ship:['atlas_hauler','mule_courier','deep_vault_ark'].map(k=>field({shipN:k}))};
const sendButton={disabled:false,classList:cls()},pre={classList:cls()};
const $$=s=>s.includes('data-res')?F.res:F.ship;
const $=s=>s.includes('data-send')?sendButton:s.includes('.pre')?pre:F.res.find(e=>s.includes('='+e.dataset.res));
const readPop=()=>{F.res.forEach(e=>{pop.res[e.dataset.res]=num(e.value)});F.ship.forEach(e=>{pop.n[e.dataset.shipN]=num(e.value)})};
const order=()=>({mission_type:pop.mis,target_galaxy:1,target_system:2,target_position:3,ships:some(pop.n),resources:some(pop.res)});
const drawPop=()=>calls.push('draw'),preview=()=>calls.push('preview'),toast=(m,bad)=>told.push([m,!!bad]);
const say=o=>console.log(JSON.stringify(o));
"""


def page(*parts: str) -> str:
    return PAGE + "\n".join(parts[:-1]) + "\n(async()=>{" + parts[-1] + "})().catch(e=>{console.error(e);process.exit(1)});"


# ---------- choosing ships ----------
def preselect(ships: dict, last: dict, calls: str):
    return run_js(page(SHIPS, f"G.ships={json.dumps(ships)};store.gc_v2_last_7={json.dumps(json.dumps(last))};say([{calls}])"))


def test_target_window_preselects_only_what_the_mission_needs():
    ships = {"veil_probe": 20, "harvest_reclaimer": 30, "seed_ark": 2, "atlas_hauler": 4, "falcon_interceptor": 9}
    spy, few, many, rock, ark = preselect(
        ships,
        {"spy": {"veil_probe": 5}},
        "first('spy',{}),first('recycle',{debris:{recycler_slots_needed:17}}),"
        "first('recycle',{debris:{recycler_slots_needed:99}}),"
        "first('recycle',{has_asteroid:true,asteroid:{recycler_slots_needed:3}}),first('colonize',{})",
    )
    assert spy == {"veil_probe": 5}
    assert few == {"harvest_reclaimer": 17}
    assert many == {"harvest_reclaimer": 30}, "never more than are there"
    assert rock == {"harvest_reclaimer": 3}
    assert ark == {"seed_ark": 1}


@pytest.mark.parametrize("mission", ["attack", "transport", "deploy", "collect", "hold", "expedition"])
def test_one_tap_never_sends_a_fleet_the_player_did_not_choose(mission):
    ships = {"atlas_hauler": 4, "mule_courier": 12, "falcon_interceptor": 9}
    assert preselect(ships, {}, f"first('{mission}',{{}})") == [{}]


def test_switching_the_mission_takes_nothing_along():
    code = between("function mission(mis)", "let opening = 0;")
    got = run_js(page(
        SHIPS, code,
        "G.ships={atlas_hauler:4};pop={mis:'transport',p:{slot:{}},n:{},res:{},by:{},wish:['metal']};"
        "F.ship[0].value='3';F.res[0].value='500';mission('deploy');const a=[pop.mis,{...pop.n},{...pop.res},pop.wish];"
        "F.ship.forEach(e=>e.value='');F.res.forEach(e=>e.value='');mission('transport');say([...a,some(pop.n),some(pop.res)])",
    ))
    assert got == ["deploy", {}, {}, [], {"atlas_hauler": 3}, {"metal": 500}]


def test_choose_like_last_time_never_exceeds_the_stock():
    got = run_js(page(
        SHIPS,
        "G.ships={falcon_interceptor:9,ironclad_frigate:2,mule_courier:5};"
        "store.gc_v2_last_7=JSON.stringify({attack:{falcon_interceptor:40,ironclad_frigate:1,eclipse_runner:6}});"
        "pop={mis:'attack',n:{},res:{},wish:[]};choose('last');const a=some(pop.n);choose('fight');const b=some(pop.n);"
        "choose('none');const c=some(pop.n);choose('rest');say([a,b,c,pop.all])",
    ))
    assert got == [{"falcon_interceptor": 9, "ironclad_frigate": 1}, {"falcon_interceptor": 9, "ironclad_frigate": 2}, {}, True]


def test_other_ships_stay_reachable():
    assert 'data-pick="rest"' in LIVE and "pop.all || !B || B.includes(k) || pop.n[k] > 0" in LIVE


# ---------- cargo ----------
WEIGHTS = "api=async(u,b)=>{asked.push(Object.keys(b.ships)[0]);return{data:{preview:{cargo_total:{atlas_hauler:5000,mule_courier:300}[Object.keys(b.ships)[0]]}}}};"


def test_transport_takes_as_many_freighters_as_the_cargo_needs():
    got = run_js(page(
        "const asked=[];let api;", SHIPS,
        WEIGHTS + "G.ships={atlas_hauler:4,mule_courier:12};pop={L:[1],mis:'transport',n:{},res:{},wish:[]};const out=[];"
        "for(const m of [0,500,3601,10100]){F.res[0].value=String(m);await suit();out.push(some(pop.n))}"
        "pop.own=true;F.res[0].value='9999';await suit();out.push(some(pop.n));say([out,asked])",
    ))
    assert got[0] == [{}, {"mule_courier": 2}, {"atlas_hauler": 1}, {"atlas_hauler": 2, "mule_courier": 1}, {"atlas_hauler": 2, "mule_courier": 1}]
    assert got[1] == ["atlas_hauler", "mule_courier"], "each ship type is weighed once"


def test_max_keeps_the_fuel_for_the_flight_and_shares_the_hold():
    got = run_js(page(
        LOADING, SHIPS,
        "Object.assign(stock,{metal:400,crystal:300,fuel_cells:200});"
        "pop={mis:'deploy',own:true,n:{},res:{},wish:['metal','crystal','fuel_cells'],v:{cargo_total:5000,fuel_cost:30}};stow();const a={...pop.res};"
        "pop.v.cargo_total=600;pop.wish=['metal','crystal','fuel_cells'];stow();say([a,{...pop.res},pop.wish])",
    ))
    assert got[0] == {"metal": 400, "crystal": 300, "fuel_cells": 170}
    assert got[1] == {"metal": 400, "crystal": 200, "fuel_cells": 0}
    assert got[2] == []


def test_three_quick_presses_on_max_lose_none():
    got = run_js(page(
        LOADING, SHIPS,
        "Object.assign(stock,{metal:400,crystal:300,fuel_cells:200});pop={mis:'deploy',own:true,late:true,n:{},res:{},wish:[],v:null};"
        "want('metal');want('crystal');want('fuel_cells');want('metal');say(pop.wish)",
    ))
    assert got == ["metal", "crystal", "fuel_cells"]


# ---------- sending and recall ----------
def sending(answer: str, between_calls: str):
    return run_js(page(
        "const other={L:[1],mis:'attack',n:{},res:{}},LAST='last',past=()=>({});let sent=0;const api=async(u,b)=>{sent++;await null;" + between_calls + f"return {answer}}};"
        "const SEND='/api/fleet/send',unsure=new Map(),keyOf=(u,o)=>u+JSON.stringify(o),fresh=u=>!!u,keepOpen=()=>{};let flew=new Map(),asks=0,moving=null,trip=0;const now=()=>1000,take=()=>{},loadSys=async()=>false,sysList=()=>[],missions=()=>[],draw=()=>{};globalThis.setTimeout=f=>(queueMicrotask(f),0);"
        "const closePop=()=>{pop=null;calls.push('close')},fleetState=async()=>calls.push('ships'),refresh=async()=>calls.push('refresh');",
        SEND,
        "pop={L:[1],mis:'spy',n:{},res:{}};F.ship[0].value='2';"
        "const a=send(),b=send();await a;await b;say([told,calls,store,sent,pop&&pop.mis])",
    ))


def test_send_finishes_when_the_window_is_closed_meanwhile():
    told, calls, store, sent, _ = sending("{ok:true}", "pop=null;")
    assert told == [["v2_sent", False]]
    assert calls == ["ships", "refresh"]
    assert json.loads(store["last"]) == {"spy": {"atlas_hauler": 2}}
    assert sent == 1


def test_send_leaves_another_open_window_alone():
    _, calls, store, _, mission = sending("{ok:true}", "pop=other;")
    assert "close" not in calls and mission == "attack"
    assert json.loads(store["last"]) == {"spy": {"atlas_hauler": 2}}


def test_send_closes_its_own_window_and_goes_out_once():
    told, calls, _, sent, _ = sending("{ok:true}", "")
    assert (told, calls, sent) == ([["v2_sent", False]], ["close", "ships", "refresh"], 1)


def test_refused_order_is_reported_even_without_a_window():
    told, calls, store, _, _ = sending("{ok:false,reason:'nope'}", "pop=null;")
    assert (told, calls, store) == ([["nope", True]], [], {})


@pytest.mark.parametrize("movement, back", [
    ({"status": "outbound", "departure_at": 900, "flight_seconds": 600}, 1100),
    ({"status": "outbound", "departure_at": 100, "flight_seconds": 600}, 1600),
    ({"status": "holding", "departure_at": 100, "flight_seconds": 600}, 1600),
])
def test_recall_names_the_time_the_server_will_use(movement, back):
    got = run_js(page(
        f"const now=()=>1000,clock=String,jobs=()=>[{{id:'f',m:{json.dumps(movement)}}}];", TURN, "pop={fly:'f'};"
        "const b={dataset:{turn:'5'},classList:{add(){}}};let text='';Object.defineProperty(b,'textContent',{set(v){text=v}});"
        "turn(b);say([text,b.dataset.recall,'turn' in b.dataset,typeof pop.turned])",
    ))
    assert got == [f"back{back}", "5", False, "number"]


def test_double_tap_does_not_recall():
    rule = between("else if (d.recall) {", " } else if (d.to)").removeprefix("else if (d.recall) {")
    got = run_js(page(
        f"const d={{recall:'5'}},recall=()=>calls.push('recall'),press=()=>{{{rule}}};",
        "pop={turned:Date.now()};press();const a=calls.length;pop={turned:Date.now()-900};press();say([a,calls.length])",
    ))
    assert got == [0, 1]


# ---------- report cards ----------
def fleet(i: int, mission: str, status: str = "outbound"):
    return {"movement_id": i, "mission": mission, "status": status, "departure_at": 100, "target_coords": "[3:50:2]"}


def post(i: int, fleet_id, read=False, created=200, **meta):
    return {"id": i, "created_at": created, "is_read": read, "subject": f"S{i}", "metadata": {"fleet_id": fleet_id, **meta}}


def reports(steps: str, inbox: dict):
    """steps may use land([ids..]) = these fleets are now on their way back, and round() = one look for reports."""
    return run_js(page(
        f"const inbox={json.dumps(inbox)},asked=[];let broken=0;const late=()=>null,planets=async()=>null,draw=()=>null;"
        "const api=async u=>{asked.push(u);if(broken>0){broken--;return{ok:false}}const list=u.match(/category=(\\w+)/);"
        "if(list)return{ok:true,data:{messages:(inbox[list[1]]||[]).map(({metadata,...q})=>q)}};"
        "return{ok:true,data:{message:Object.values(inbox).flat().find(q=>q.id===Number(u.match(/messages\\/(\\d+)/)[1]))}}};",
        REPORTS,
        "let air=[];const start=(...L)=>{air=L;landings(air)},land=ids=>{air=air.map(m=>ids.includes(m.movement_id)?{...m,status:'returning'}:m);landings(air)};"
        "const cards=()=>news.map(q=>[q.m.movement_id,q.id]);" + steps,
    ))


def test_card_only_for_fleets_that_reached_their_target():
    air = [fleet(1, "attack"), fleet(2, "spy"), fleet(3, "transport"), fleet(4, "expedition", "holding"), fleet(5, "recycle"),
           fleet(6, "attack", "returning"), fleet(8, "hold", "holding")]
    got = reports(f"start(...{json.dumps(air)});called.add(3);land([1,3,4,5,8]);say([landed.map(e=>e.m.movement_id),asked])", {})
    assert got == [[1, 4, 5], []]


def test_nothing_is_asked_without_a_landing():
    got = reports(f"start(...{json.dumps([fleet(1, 'attack')])});land([]);await letters();say([asked,news])", {})
    assert got == [[], []]


def test_card_belongs_to_the_fleet_and_never_marks_as_read():
    inbox = {"combat": [post(12, 99), post(11, None), post(10, 1)]}
    cards, asked = reports(f"start(...{json.dumps([fleet(1, 'attack')])});land([1]);await letters();say([cards(),asked])", inbox)
    assert cards == [[1, 10]], "a report of another fleet or without a fleet gets no card"
    assert all(u.endswith("?peek=1") for u in asked if "/messages/" in u)
    assert LIVE.count("api(`/api/messages/${") == 2 and LIVE.count("?peek=1`") == 2


def test_reports_already_read_or_older_than_the_flight_get_no_card():
    inbox = {"combat": [post(12, 1, read=True), post(11, 1, created=50)]}
    got = reports(f"start(...{json.dumps([fleet(1, 'attack')])});land([1]);await letters();say([cards(),asked.length])", inbox)
    assert got == [[], 1]


def test_second_wave_keeps_its_report_although_it_was_fetched_early():
    inbox = {"combat": [post(12, 2), post(11, 1)]}
    air = json.dumps([fleet(1, "attack"), fleet(2, "attack")])
    first, second, asked = reports(
        f"start(...{air});land([1]);await letters();const a=cards();news.length=0;land([2]);await letters();say([a,cards(),asked.length])", inbox)
    assert (first, second) == ([[1, 11]], [[2, 12]])
    assert asked == 3, "one list, two reports, nothing twice"


def test_three_waves_in_the_same_second_give_three_cards():
    inbox = {"combat": [post(13, 3), post(12, 2), post(11, 1)]}
    air = json.dumps([fleet(i, "attack") for i in (1, 2, 3)])
    assert reports(f"start(...{air});land([1,2,3]);await letters();say([cards(),asked.length])", inbox) == [[[1, 11], [2, 12], [3, 13]], 4]


def test_many_landings_ask_little_and_count_the_rest():
    inbox = {"combat": [post(20 + i, i) for i in range(8, 0, -1)]}
    air = json.dumps([fleet(i, "attack") for i in range(1, 9)])
    count, more, asked, waiting = reports(
        f"start(...{air});land([1,2,3,4,5,6,7,8]);await letters();say([news.length,news.map(q=>q.more||0),asked.length,landed.length])", inbox)
    assert (count, more, asked, waiting) == (3, [0, 0, 5], 4, 0)


def test_failed_request_is_repeated_once_and_then_given_up():
    inbox = {"combat": [post(11, 1)]}
    air = json.dumps([fleet(1, "attack")])
    assert reports(f"start(...{air});land([1]);broken=1;await letters();const a=landed.length;await letters();say([a,cards()])", inbox) == [1, [[1, 11]]]
    assert reports(f"start(...{air});land([1]);broken=9;await letters();await letters();await letters();say([landed.length,asked.length])", inbox) == [0, 2]


def test_colony_report_lies_among_the_battle_reports():
    inbox = {"combat": [post(11, 1)], "system": [post(12, 2)]}
    air = json.dumps([fleet(1, "colonize"), fleet(2, "collect")])
    got = reports(f"start(...{air});land([1,2]);await letters();const a=cards();news.length=0;await letters();say([a,cards(),asked[0]])", inbox)
    assert got[:2] == [[[1, 11]], [[2, 12]]] and "category=combat" in got[2]


def test_summary_and_homecoming_messages_are_no_result():
    inbox = {"expedition": [post(12, 1, mass_expedition_summary=True), post(11, 1)], "system": [post(14, 2, report_phase="logistics_collect_return"), post(13, 2)]}
    air = json.dumps([fleet(1, "expedition"), fleet(2, "collect")])
    got = reports(f"start(...{air});land([1,2]);await letters();const a=cards();news.length=0;await letters();say([a,cards()])", inbox)
    assert got == [[[1, 11]], [[2, 13]]]


def card(mission: str, meta: dict, **more):
    entry = {"m": fleet(1, mission), "d": meta, **more}
    return run_js(page(
        "const costHtml=o=>'<cost>'+[o.metal,o.crystal,o.fuel_cells].map(v=>v||0).join('/')+'</cost>',"
        "signs=L=>L.map(q=>`{${q[0]}=${q[1]}}`).join('');", CARD, f"say(letter({json.dumps(entry)}))"))


BATTLE = {"attacking_ships": {"a": 90}, "attacker_losses": {"a": 3}, "defending_ships": {"b": 20}, "defending_defense": {"c": 22},
          "defender_losses": {"b": 20, "c": 21}, "loot": {"metal": 4350}}


@pytest.mark.parametrize("winner, title, colour", [
    ("attacker", "v2_victory", "ok"), ("defender", "v2_defeat", "bad"), ("draw", "v2_war_draw", "bad")])
def test_battle_card_tells_who_won_and_what_was_lost(winner, title, colour):
    html = card("attack", {**BATTLE, "winner": winner})
    assert f'<h2 class="{colour}">{title}</h2>' in html
    assert "{v2_own_losses=3 / 90}" in html and "{v2_enemy_losses=41 / 42}" in html
    assert "<cost>4350/0/0</cost>" in html and 'data-news="recycle"' not in html
    assert 'data-news="recycle"' in card("attack", {**BATTLE, "winner": winner, "debris": {"metal": 5}})


def test_colony_card_uses_the_title_of_the_report():
    assert '<h2 class="ok">Founded</h2>' in card("colonize", {}, subject="Founded")
    assert '<h2 class="bad">Failed</h2>' in card("colonize", {"reason": "slot_taken"}, subject="Failed")


def test_unknown_spy_values_are_shown_as_unknown():
    html = card("spy", {"resources": {"metal": 5}, "intel_tiers": {"fleet": False, "defense": True}, "defense": {"total_units": 7}})
    assert "{v2_ships=?}" in html and "{v2_defenses=7}" in html and 'data-news="attack"' in html


# ---------- targets ----------
def test_quick_targets_leave_out_the_planet_itself():
    html = run_js(page(
        "const coords=p=>p.coordinates_formatted.match(/\\d+/g).map(Number),home=()=>G.planets[0];",
        between("const near = () =>", "function drawPop(placeIt)"),
        "G.gs.active_planet_id=1;G.planets=[{planet_id:1,name:'A',coordinates_formatted:'[3:50:14]'},{planet_id:2,name:'B',coordinates_formatted:'[4:7:3]'}];say(near())"))
    assert 'data-far="4:7:3"' in html and 'data-far="3:50:16"' in html and 'data-far="3:50:14"' not in html


def test_coordinates_field_refuses_places_that_do_not_exist():
    got = run_js(page(
        "const coords=()=>[3,50,14],home=()=>0,draw=()=>{},aimAtTarget=(...a)=>calls.push(a),goSys=(...a)=>calls.push(a);",
        between("const inside = (g, s, p = 1)", "async function aimAtTarget("),
        "G.at=[3,50];G.max={galaxy_max:9,system_max:499};for(const v of ['99:999:3','3:50:77','3:500','0:0:0','','51','3.49','3:50:9','3:50:16'])jump(v);say([calls,told.length])"))
    assert got == [[[3, 51], [3, 49], [3, 50, 9], [3, 50, 16]], 4]
    assert "$('#coord').inputMode = 'decimal'" in LIVE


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


# ---------- the player's own choice of ships ----------
MISSION = between("function mission(mis)", "let opening = 0;")
TYPED = between("document.addEventListener('input'", "\n$('#coord')").strip()
TAPPED = between("else if (d.all) {", " } else if (d.fill)").removeprefix("else if (d.all) {")


def test_own_choice_in_one_mission_does_not_block_the_next():
    got = run_js(page(
        "const asked=[];let api;", SHIPS, MISSION,
        WEIGHTS + "G.ships={atlas_hauler:4,mule_courier:12};pop={L:[1],mis:'deploy',p:{slot:{}},n:{},res:{},by:{},wish:[],own:true};"
        "mission('transport');F.ship.forEach(e=>e.value='');F.res[0].value='500';await suit();const a=[pop.own,some(pop.n)];"
        "mission('deploy');const b=pop.own;pop.own=true;mission('transport');say([...a,b,pop.own])",
    ))
    assert got == [False, {"mule_courier": 2}, True, False]


@pytest.mark.parametrize("way", ["typed", "tapped"])
def test_cargo_never_overwrites_ships_the_player_chose(way):
    act = {
        "typed": "F.ship[1].value='7';await type(F.ship[1])",
        "tapped": "F.ship[1].dataset.of='12';press({all:'mule_courier'})",
    }[way]
    got = run_js(page(
        "const asked=[];let api,type;const document={addEventListener:(n,f)=>{type=async e=>{f({target:{...e,dataset:e.dataset,matches:()=>false,closest:()=>({})}});for(let i=0;i<20;i++)await null}}};",
        SHIPS, TYPED.replace("\r", ""),
        f"const press=d=>{{const $=()=>F.ship[1];{TAPPED}}};"
        + WEIGHTS + "G.ships={atlas_hauler:4,mule_courier:12};pop={L:[1],mis:'transport',n:{},res:{},wish:[],own:false};"
        + act + ";F.res[0].value='9000';await type(F.res[0]);readPop();say(some(pop.n))",
    ))
    assert got == {"mule_courier": 7 if way == "typed" else 12}


# ---------- battle film ----------
WAR = (ROOT / "static/v2/war.js").read_text(encoding="utf-8").replace("\r\n", "\n")


def war(start: str, end: str) -> str:
    assert WAR.count(start) == 1, start
    return start + WAR.split(start, 1)[1].split(end, 1)[0]


FILM = (
    "const T={Vector3:class{constructor(x,y,z){Object.assign(this,{x,y,z})}}},mix=(a,b,t)=>a+(b-a)*t,smooth=(a,b,v)=>{const t=Math.min(1,Math.max(0,(v-a)/(b-a)));return t*t*(3-2*t)},hash=()=>.5;"
    + war("const SMALL = ", "\n") + "\n" + war("function share(", "  function build(m, S)").replace("const sizes = {}", "const SIZE={falcon_interceptor:7,ironclad_frigate:13,planet_breaker:19},sizes = SIZE")
    + war("const verdict = ", "\n") + "\nconst say=o=>console.log(JSON.stringify(o));"
)


def real_battle(attack: dict, ships: dict, defense: dict, seed: int) -> dict:
    """A report as the server writes it: the real fight, the real rounds."""
    from random import Random

    from game.combat import attacker_stacks_from_fleet, combat_rounds_for_metadata, defender_stacks_from_planet, simulate_battle

    got = simulate_battle(attacker_stacks_from_fleet(attack), defender_stacks_from_planet(ships, defense), rng=Random(seed))
    return {"attacking_ships": attack, "defending_ships": ships, "defending_defense": defense, "winner": got.winner,
            "attacker_losses": dict(got.attacker_losses), "defender_losses": dict(got.defender_losses), "rounds": combat_rounds_for_metadata(got)}


@pytest.mark.parametrize("attack, ships, defense", [
    ({"falcon_interceptor": 900, "ironclad_frigate": 120}, {"falcon_interceptor": 195}, {"slug_launcher": 60}),
    ({"falcon_interceptor": 60}, {"falcon_interceptor": 55}, {}),
    ({"falcon_interceptor": 1}, {}, {"slug_launcher": 300}),
    ({"falcon_interceptor": 5}, {}, {}),
])
def test_film_shows_the_strength_of_every_real_round(attack, ships, defense):
    meta = real_battle(attack, ships, defense, 4)
    foe, own = run_js(FILM + f"const n=score({json.dumps(meta)}),all=q=>[q.left,q.left.map((v,i)=>strength(q.left,i)),strength(q.left,99),q.lost];say([all(n.foe),all(n.own)])")
    for (left, shown, end, lost), stock, key in ((foe, attack, "attacker_losses"), (own, {**ships, **defense}, "defender_losses")):
        want = [sum(stock.values())]
        for row in meta["rounds"]:
            want.append(want[-1] - sum(row[key].values()))
        assert left == shown == want and end == want[-1] and lost == sum(meta[key].values())


def test_film_strength_only_falls_and_stays_between_two_rounds():
    seen = run_js(FILM + "const L=[100,70,70,10];say([...Array(301)].map((_,i)=>strength(L,i/100)))")
    assert seen[0] == 100 and seen[100] == seen[200] == 70 and seen[300] == 10
    assert all(a >= b for a, b in zip(seen, seen[1:]))


@pytest.mark.parametrize("me, winner, loot, want", [
    ("own", "defender", 0, ["win", "v2_war_win"]), ("own", "attacker", 1, ["lost", "v2_war_lost"]),
    ("own", "attacker", 0, ["lost", "v2_war_broken"]), ("foe", "attacker", 1, ["win", "v2_victory"]),
    ("foe", "defender", 0, ["lost", "v2_defeat"]), ("foe", "draw", 0, ["draw", "v2_war_draw"]), ("own", "undecided", 0, ["draw", "v2_war_draw"])])
def test_film_ends_from_the_view_of_the_player(me, winner, loot, want):
    """"Plundered" is only said when the report names loot."""
    assert run_js(FILM + f"say(verdict('{me}','{winner}',{loot}))") == want


def test_ships_of_the_film_have_their_own_places():
    code = "say([[42,0,0],[30,10,2],[3,1,0],[9,15,15],[0,4,0]].map(n=>{const K=Object.keys(SIZE),L=n.flatMap((c,i)=>Array.from({length:c},()=>({k:K[i]})));wedge(L);return L.map(u=>[u.at.x,u.at.y,u.at.z,u.big])}))"
    for fleet_ in run_js(FILM + code):
        for i, (x, y, z, big) in enumerate(fleet_):
            assert y - 5.5 - big / 2 > 49  # even falling, above the ring of the defenders
            for a, b, c, other in fleet_[i + 1:]:
                assert ((x - a) ** 2 + (y - b) ** 2 + (z - c) ** 2) ** .5 > (big + other) / 2


def test_every_unit_that_falls_in_the_film_fell_in_the_report():
    meta = real_battle({"falcon_interceptor": 900, "ironclad_frigate": 120}, {"falcon_interceptor": 195}, {"slug_launcher": 60}, 4)
    units = run_js(FILM + f"const m={json.dumps(meta)},L=share(m.attacking_ships,20,()=>1);doom(L,m.rounds,m.attacker_losses,'attacker_losses');say(L.map(u=>[u.k,u.fall??-1]))")
    for key, stock in meta["attacking_ships"].items():
        mine = [fall for k, fall in units if k == key]
        lost = meta["attacker_losses"].get(key, 0)
        fallen = sum(f >= 0 for f in mine)
        assert mine and (fallen == len(mine)) == (lost >= stock) and abs(fallen / len(mine) - lost / stock) <= 1 / len(mine)


def test_film_starts_alone_only_for_players_who_like_motion_and_opens_for_every_report():
    raid = between("async function raid(q) {", "// Eigene Kolonie")
    code = page("const now=()=>9;let room=null,boss=null;const spot=()=>'',Decks={},Pages={},War={play:async d=>calls.push(d)};const document={visibilityState:'visible'};let report=async()=>({id:1}),defended=()=>({planet_id:1}),api=async()=>({data:{messages:[{id:1,created_at:9}]}}),still=STILL;G.view='colony';G.gs.active_planet_id=1;globalThis.setTimeout=f=>f();",
                raid.replace("$('#menu').hidden", "true"), "await raid({at:9});say(calls)")
    assert run_js(code.replace("STILL", "true")) == [] and run_js(code.replace("STILL", "false")) == [{"id": 1}]
    filmed = between("const filmed = d =>", "let reel = 0;")
    got = run_js("const CRAFT={falcon_interceptor:1};" + filmed + "const a={attacking_ships:{falcon_interceptor:2},winner:'draw'};console.log(JSON.stringify([a,{...a,combat_kind:'expedition_pirate'},{...a,combat_kind:'world_boss'},{...a,attacking_ships:{}},{resources:{}},null].map(filmed)))")
    assert got == [True, True, False, False, False, False]


# The whole film without the 3D world: real start, buttons, numbers and result card; ships and shots are left out.
def stage_code() -> str:
    code = WAR.replace("const calm = matchMedia('(prefers-reduced-motion:reduce)').matches", "const calm = false")
    head = war("  function build(m, S) {", "    B.K = pools(g);")
    body = code.split("  function build(m, S) {", 1)
    code = body[0] + head + "Object.assign(B,{T1:1,T2:2,T3:3,take:1,ships:[],crowd:[]}); S.s.add(g); }\n" + body[1].split("\n  }\n", 1)[1]
    for name in ("space(s, m)", "march()", "jets(into, off)", "effects(dt)", "wipe(b)"):
        assert code.count("  function " + name + " {") == 1, name
        code = code.replace("  function " + name + " {", "  function " + name.split("(")[0] + "_real" + name[name.index("("):] + " {")
    return code.replace("  let B = null, C = null", "  const space=s=>({...World.stage(),s,far:true}),march=()=>{},jets=march,effects=march,wipe=()=>{F.wiped++;};\n  let B = null, C = null", 1)


STAGE = r"""
const F={films:0,wiped:0,busy:[],toast:[],opened:[],asked:[]},real=setTimeout,sleep=n=>new Promise(f=>real(f,n));const gate=n=>F.hold===n?new Promise(f=>{F.go=f;F.hold=null;F.held()}):sleep(0),held=n=>{F.hold=n;return new Promise(f=>{F.held=f})};let TIMES=1,T0=100;const now=()=>T0;globalThis.setTimeout=(f,n,...a)=>real(f,n/TIMES,...a);
globalThis.addEventListener=(k,f)=>{(F.on??={})[k]=f};
class V3{constructor(){}makeScale(){return this}add(){}remove(){}}const T=new Proxy({},{get:()=>V3}),Q={l:1,by:(a,b)=>b};
const names=()=>{const s=new Set();return {add:(...k)=>k.forEach(q=>s.add(q)),remove:(...k)=>k.forEach(q=>s.delete(q)),contains:k=>s.has(k),toggle:(k,v)=>v?s.add(k):s.delete(k),get list(){return [...s]}}};
const node=()=>{const kids={},e={classList:names(),style:{},dataset:{},textContent:'',innerHTML:'',disabled:false,listeners:{},querySelector:k=>kids[k]??=node(),querySelectorAll:()=>[],addEventListener:(k,f)=>{e.listeners[k]=f},remove(){if(document.film===e)document.film=null},get isConnected(){return document.film===e},set className(v){for(const k of e.classList.list)e.classList.remove(k);e.classList.add(...v.split(' '))},get className(){return e.classList.list.join(' ')}};return e};
const document={visibilityState:'visible',film:null,body:{classList:names(),append(e){document.film=e;F.films++}},createElement:node};const menu={hidden:true},hint=node();
document.querySelector=s=>s==='#film'?document.film:s.startsWith('#film ')?document.film?.querySelector(s.slice(6)):s==='#menu'?menu:hint;
const $=document.querySelector,CRAFT={falcon_interceptor:1},clamp=v=>v,mix=(a,b,t)=>a+(b-a)*t,smooth=()=>1,TAU=6.28,MAT={},glowTex=0;
let view='colony',far=false;const World={moving:false,info:()=>({view:far?'ride':view}),stage:()=>({s:new V3(),quiet(){}}),film(){},arena(o){far=!!o;if(o)o.build(new V3())}};
let gear='ok',have=false;const Gear={ready:()=>have,need:async()=>{if(gear==='hang')return new Promise(()=>{});await gate('gear');if(gear==='throw')throw new Error('x');have=gear==='ok'}};
const G={gs:{active_planet_id:1},view:'colony',planets:[{planet_id:1,coordinates_formatted:'[1:1:1]'},{planet_id:2,coordinates_formatted:'[1:1:2]'}]},BOOT={player_id:2,alarm:0},bare=c=>String(c||'').replace(/[\[\]]/g,'');
let room=null,pop=null,boss=null;const Pages={on:false},Sheet={on:false},Duel={on:false},Ride={on:false},Decks={on:false,key:null,open(k,o){F.opened.push([k,o?.tab]);Decks.on=true;Decks.key=k},close(){Decks.on=false;Decks.key=null}};
const draw=()=>{view=G.view},toast=m=>F.toast.push(m),t=k=>k+(k==='v2_war_winner'||k==='v2_war_loot'?' {name}':k==='v2_war_of'?' {n}/{all}':''),esc=String,fmt=String;
let letter=null;const api=async u=>{F.asked.push(u.includes('peek')?'letter':'list');await gate(u.includes('peek')?'letter':'list');return {data:u.includes('peek')?{message:{metadata:F.box?F.box.find(m=>u.includes('/'+m.id+'?')).d:letter}}:{messages:F.box?.map(m=>({id:m.id,created_at:m.at}))??[{id:5,created_at:F.at??100}]}}};
const toPlanet=async id=>{Decks.close();G.gs.active_planet_id=id;await gate('hop')};
const REPORT={attacker_id:9,defender_id:2,attacker_name:'Rot',defender_name:'Blau',target_coords:'[1:1:1]',attacking_ships:{falcon_interceptor:50},defending_ships:{falcon_interceptor:4},defending_defense:{slug_launcher:30},attacker_losses:{falcon_interceptor:7},defender_losses:{slug_launcher:30,falcon_interceptor:4},winner:'attacker',rounds:[{attacker_losses:{falcon_interceptor:5},defender_losses:{slug_launcher:20}},{attacker_losses:{falcon_interceptor:1},defender_losses:{}}],loot:{metal:111},debris:{crystal:222}};
const press=(k,b=node())=>{document.film.listeners.click({target:{closest:s=>s==='button'?b:{dataset:{war:k}}}});return b};
const shown=()=>({film:!!document.film,on:War.on,body:document.body.classList.list.join(' '),toast:F.toast.length,hint:hint.classList.list.join(' '),opened:F.opened.length,at:G.gs.active_planet_id,view:G.view});
const finish=()=>{War._b().t=9;for(let i=0;i<4;i++)War.tick(0,.01)};
"""


def film(body: str):
    live = between("const defended = m =>", "// Nachfragen beim Server").replace("matchMedia('(prefers-reduced-motion:reduce)').matches", "false")
    return run_js(STAGE + stage_code() + "\n" + live + "\n(async()=>{" + body + "})().then(v=>{console.log(JSON.stringify(v));process.exit(0)},e=>{console.error(e);process.exit(1)});")


MOVES = {"hall": "Decks.on=true;Decks.key='fleet'", "colony": "G.gs.active_planet_id=2", "window": "pop={id:'metal_mine'}", "menu": "menu.hidden=false",
         "view": "G.view='orbit'", "room": "room={key:'research_lab'}", "page": "Pages.on=true", "boss": "boss={}"}
QUIET = {"film": False, "on": False, "body": "", "toast": 0, "hint": "", "opened": 0}


@pytest.mark.parametrize("move", MOVES)
@pytest.mark.parametrize("start", ["War.play(REPORT)", "War.play(REPORT,true,()=>F.opened.push(1))", "raid({at:100})"])
def test_film_never_starts_when_the_player_moved_on_while_it_loads(start, move):
    got = film(f"letter=REPORT;TIMES=100;const here=held('gear'),run={start};await here;{MOVES[move]};F.go();const r=await run;await sleep(20);return [shown(),F.films,r??null,have]")
    assert {k: got[0][k] for k in QUIET} == QUIET and got[1:] == [0, None, True]


@pytest.mark.parametrize("wait", ["list", "letter"])
@pytest.mark.parametrize("move", MOVES)
def test_raid_film_never_starts_when_the_player_moved_on_while_the_report_loads(wait, move):
    got = film(f"letter=REPORT;TIMES=100;const here=held('{wait}'),run=raid({{at:100}});await here;{MOVES[move]};F.go();await run;await sleep(20);return [shown(),F.films,F.asked]")
    assert {k: got[0][k] for k in QUIET} == QUIET and got[1:] == [0, ["list", "letter"][:1 + (wait == "letter")]]


@pytest.mark.parametrize("own", [1, 0])
@pytest.mark.parametrize("move", ["Decks.close()", "Decks.key='fleet'", "menu.hidden=false", "Decks.close();G.gs.active_planet_id=2"])
def test_film_from_a_report_is_dropped_when_the_player_moved_on(own, move):
    got = film(f"const here=held('gear');Decks.on=true;Decks.key='messages';const m={{...REPORT,defender_id:{2 if own else 8},attacker_id:{9 if own else 2}}},run=watch(m);await here;{move};const before=JSON.stringify([shown(),Decks.on,Decks.key,menu.hidden]);F.go();await run;await sleep(20);return [before===JSON.stringify([shown(),Decks.on,Decks.key,menu.hidden]),F.films]")
    assert got == [True, 0]


def test_film_from_a_report_of_another_colony_goes_there_and_plays():
    got = film("Decks.on=true;Decks.key='messages';await watch({...REPORT,target_coords:'[1:1:2]'});return [shown(),F.films]")
    assert got[1] == 1 and got[0]["film"] and got[0]["at"] == 2 and got[0]["toast"] == 0
    left = film("Decks.on=true;Decks.key='messages';const here=held('hop'),run=watch({...REPORT,target_coords:'[1:1:2]'});await here;pop={id:'p3'};F.go();await run;return F.films")
    assert left == 0


@pytest.mark.parametrize("gear, times", [("throw", 1), ("empty", 1), ("hang", 1000)])
def test_film_that_cannot_load_ends_cleanly(gear, times):
    got = film(f"gear='{gear}';TIMES={times};const a=await War.play(REPORT),b=shown();Decks.on=true;Decks.key='messages';await watch(REPORT);return [a,b,shown(),Decks.on,F.films,F.toast]")
    assert got[0] is False and {k: got[1][k] for k in QUIET} == QUIET
    assert got[2]["hint"] == got[2]["body"] == "" and got[3:] == [True, 0, ["v2_failed"]]


def test_old_browser_without_unpacker_sees_the_film_without_gun_models():
    assert film("gear='empty';delete globalThis.DecompressionStream;return [await War.play(REPORT),F.films]") == [True, 1]


def test_film_shows_the_loading_hint_only_while_it_loads():
    got = film("TIMES=100;const here=held('gear'),run=War.play(REPORT);await here;await sleep(15);const a=[hint.classList.contains('reel'),document.body.classList.contains('wait')];F.go();await run;return [a,hint.classList.contains('reel'),document.body.classList.contains('wait'),War.on]")
    assert got == [[True, True], False, False, True]


def test_raid_film_only_for_the_right_colony_and_a_new_report_and_never_over_a_hall():
    run = "letter={m};TIMES=100;{pre};await raid({{at:100}});await sleep(20);return F.films"
    assert film(run.format(m="REPORT", pre="0")) == 1
    assert film(run.format(m="{...REPORT,target_coords:'[1:1:2]'}", pre="0")) == 0
    assert film(run.format(m="{...REPORT,defender_id:8}", pre="0")) == 0
    assert film(run.format(m="REPORT", pre="F.at=70")) == 0
    for move in MOVES.values():
        if "active_planet_id" not in move:
            assert film(run.format(m="REPORT", pre=move)) == 0, move


def test_film_marks_you_in_your_colour_and_names_losses_loot_and_winner_like_the_report():
    code = "await War.play({...REPORT,%s});finish();return [document.film.innerHTML,document.film.querySelector('.fin').innerHTML]"
    for me, extra in (("own", "attacker_id:9"), ("foe", "attacker_id:2,defender_id:9")):
        top, end = film(code % extra)
        for html, tag in ((top, 'class="team {} {}"'), (end, 'class="{1}"')):
            for q in ("foe", "own"):
                part = html.split(tag.format(q, "mine" if q == me else "them"), 1)[1].split("</div>", 1)[0]
                assert ("v2_you" in part) == (q == me) and ("Rot" if q == "foe" else "Blau") in part
        foe, own = re.findall(r"v2_war_of (\S+?)<", end)
        assert (foe, own) == ("7/50", "34/34")
        assert "v2_war_winner Rot" in end
        loot, left = re.findall(r'<p class="loot">(.*?)</p>', end)
        assert "v2_war_loot Rot" in loot and "111" in loot and "222" not in loot
        assert "v2_debris" in left and "222" in left and "111" not in left
    assert "v2_war_winner Blau" in film(code % "winner:'defender'")[1]


def test_film_leaves_the_black_screen_and_goes_back_to_the_reports():
    got = film("""Decks.on=true;Decks.key='messages';await watch({...REPORT,defender_id:8,attacker_id:2});const a=[document.film.classList.contains('wait'),War.far];for(let i=0;i<4;i++)War.tick(0,.01);
        const b=document.film.classList.contains('wait');press('off');return [a,b,shown(),F.opened,F.wiped]""")
    assert got[0] == [True, True] and got[1] is False and got[3] == [["messages", "combat"]] and got[4] == 1
    assert got[2]["film"] is False and got[2]["body"] == ""


def test_film_again_counts_once_and_can_be_closed_at_once():
    got = film("""let n=0;await War.play(REPORT,true,()=>n++);finish();const b=press('again');press('again');press('again');await sleep(5);const a=[b.disabled,F.films,War.on,n];
        finish();press('again');press('off');await sleep(5);return [a,shown(),F.films,n]""")
    assert got[0] == [True, 2, True, 0]
    assert got[1]["film"] is False and got[1]["on"] is False and got[1]["body"] == "" and got[2:] == [2, 1]


def test_film_report_without_rounds_ends_with_its_losses():
    lost = run_js(FILM + "const m={attacking_ships:{a:50},defending_defense:{b:30},attacker_losses:{a:7},defender_losses:{b:30}},n=score(m),z=score({attacking_ships:{a:5}});m.rounds=[{attacker_losses:{a:2}},{attacker_losses:{a:1}}];say([n.foe.left,n.own.left,strength(n.own.left,99),z.foe.left,score(m).foe.left])")
    assert lost == [[50, 43], [30, 0], 0, [5], [50, 48, 43]]  # the last value is always the end of the report


def test_the_map_buttons_close_an_open_room_and_the_menu():
    code = "let room={key:'x'},boss=null,trip=0;const Pages={menu:v=>calls.push('menu'+v)},Decks={on:false},Hud={fold(){}},closePop=()=>{},closeRoom=()=>{room=null;calls.push('room')},draw=()=>calls.push(G.view);"
    assert run_js(page(code, between("async function go(v) {", "\n"), "await go('colony');say(calls)")) == ["menufalse", "room", "colony"]


def test_film_frees_what_it_made_and_never_the_shared_ship_models():
    wipe = war("  function wipe(b) {", "  function back()")
    made = war("return { P, bolt:", "\n").split("return", 1)[1]
    assert all(f"'{k}'" in wipe for k in ("bolt", "beam", "bit", "ring", "lamp")) and all(k + ": {" in made for k in ("bolt", "beam", "bit", "ring", "lamp"))
    crowd = wipe.split("b.crowd", 1)[1].split("b.S.gone", 1)[0]
    assert "c.m.dispose()" in crowd and "geometry" not in crowd and "material" not in crowd
    assert "new T.Mesh(" not in war("  function ring(p", "  const bolt = ") and "halo(" not in WAR


def test_film_texts_are_complete():
    for lang in LANGS:
        data = json.loads((ROOT / f"locales/{lang}.json").read_text(encoding="utf-8"))
        for key, marks in {"v2_you": (), "v2_attacker": (), "v2_war_round": ("{n}", "{all}"), "v2_war_head": ("{a}", "{b}"), "v2_war_of": ("{n}", "{all}"),
                           "v2_war_winner": ("{name}",), "v2_war_broken": (), "v2_war_loot": ("{name}",)}.items():
            assert data[key].strip() and all(data[key].count(m) == 1 for m in marks), (lang, key)


def test_small_pictures_are_painted_beside_the_scene():
    """A picture that is not ready leaves its place empty, is asked for once and then drawn again."""
    small = between("const BLANK = ", "function jobs()")
    got = run_js("const ready={},log=[];const World={pic:(a,k)=>ready[a+k],thumb:(a,k)=>{log.push('now'+k);ready[a+k]??='late'},thumbSoon:async(a,k)=>{log.push('soon'+k);await null;if(k!=='bad')ready[a+k]='pic'}};let n=0;const draw=()=>n++;"
                 + small + "(async()=>{const a=[small('p','ice'),small('p','ice'),small('p','bad')].map(v=>v===BLANK);await new Promise(f=>setTimeout(f,5));console.log(JSON.stringify([a,log.filter(q=>q.startsWith('soon')),small('p','ice'),small('p','bad'),n]))})()")
    assert got == [[True, True, True], ["soonice", "soonbad"], "pic", "late", 2]
    assert "World.thumb(" not in between("function jobs()", "const shipKeys")


# ---------- round 4: several hits, lost answers, many fleets ----------
BOX = """const A={...REPORT,fleet_id:71,attacker_name:'Erster',attacking_ships:{falcon_interceptor:50}},Z={...REPORT,fleet_id:72,attacker_name:'Zweiter',attacking_ships:{falcon_interceptor:9}};
F.box=[{id:6,at:104,d:Z},{id:5,at:100,d:A}];TIMES=200;const who=()=>document.film?.innerHTML.includes('Zweiter')?'Zweiter':document.film?.innerHTML.includes('Erster')?'Erster':null;
const wait=async f=>{for(let i=0;i<300&&!f();i++)await sleep(5)},end=()=>{War._b().t=9;for(let i=0;i<4;i++)War.tick(0,.01)};"""


def test_two_hits_in_a_row_each_get_their_own_film_one_after_the_other():
    for order_ in ("raid({id:71,at:100});raid({id:72,at:104})", "raid({id:72,at:104});raid({id:71,at:100})", "raid({id:71,at:100});await wait(who);raid({id:72,at:104})"):
        got = film(BOX + order_ + ";await wait(who);const a=who();end();const more=document.film.querySelector('.fin').innerHTML.includes('v2_war_more');press('off');await wait(()=>who()&&who()!==a);const b=who();end();const last=document.film.querySelector('.fin').innerHTML.includes('v2_war_more');press('off');await sleep(60);return [a,b,more,last,F.films,who()]")
        assert got == ["Erster", "Zweiter", True, False, 2, None], order_


def test_the_same_hit_is_never_shown_twice():
    assert film(BOX + "raid({id:71,at:100});raid({id:71,at:100});await wait(who);end();press('off');await sleep(40);raid({id:71,at:100});await sleep(80);return F.films") == 1


def test_a_hit_without_its_report_shows_no_film_of_another_hit():
    assert film(BOX + "F.box=[F.box[0]];await raid({id:71,at:100});await sleep(60);return F.films") == 0


def test_hits_wait_while_nobody_is_looking_and_play_on_return():
    got = film(BOX + "document.visibilityState='hidden';raid({id:71,at:100});raid({id:72,at:104});await sleep(60);const a=[F.films,raids.length];document.visibilityState='visible';backHere();await wait(who);const b=who();end();press('off');await wait(()=>who()&&who()!==b);return [a,b,who()]")
    assert got == [[0, 2], "Erster", "Zweiter"]
    assert film(BOX + "document.visibilityState='hidden';raid({id:71,at:100});await sleep(40);T0=400;document.visibilityState='visible';backHere();await sleep(80);return [F.films,raids.length]") == [0, 0]


def test_the_cross_ends_the_whole_series():
    got = film(BOX + "raid({id:71,at:100});raid({id:72,at:104});await wait(who);document.film.listeners.click({target:{closest:s=>s==='button'?node():s.includes('.fin')?null:{dataset:{war:'off'}}}});await sleep(100);return [F.films,raids.length]")
    assert got == [1, 0]


def test_closing_the_film_ends_the_wave_even_for_hits_reported_later():
    off = "document.film.listeners.click({target:{closest:s=>s==='button'?node():s.includes('.fin')?null:{dataset:{war:'off'}}}});"
    assert film(BOX + "raid({id:71,at:100});await wait(who);" + off + "await sleep(50);T0=106;raid({id:72,at:104});await sleep(150);return [F.films,raids.length]") == [1, 0]
    # The next wave, or another colony, has its film again.
    assert film(BOX + "raid({id:71,at:100});await wait(who);" + off + "await sleep(50);T0=230;F.box[0].at=228;raid({id:72,at:228});await wait(who);return [F.films,who()]") == [2, "Zweiter"]


def test_moving_on_between_two_films_ends_the_series():
    assert film(BOX + "raid({id:71,at:100});raid({id:72,at:104});await wait(who);end();press('off');G.view='orbit';await sleep(100);return [F.films,raids.length]") == [1, 0]


def test_every_hit_of_one_answer_counts_and_old_ones_stay_reports():
    code = between("function landedHits()", "\n")
    got = run_js("const QUIET=120,now=()=>1000,G={gs:{active_planet_id:1,fleet_alerts:{incoming_attacks:[{movement_id:4}]}}};"
                 "const Hud={foes:()=>[{id:1,kind:'attack',at:990},{id:2,kind:'attack',at:990},{id:3,kind:'spy',at:990},{id:4,kind:'attack',at:1000},{id:5,kind:'attack',at:700},{id:6,kind:'attack',at:1200}]};"
                 + code + ";console.log(JSON.stringify(landedHits().map(q=>q.id)))")
    assert got == [1, 2]


FLEW = "{movement_id:9,mission:'%s',target_coords:'[1:2:3]',departure_at:%d,ships_breakdown:[{ship_key:'atlas_hauler',count:2}]}"


def lost(state: str):
    return sending("u.includes('game-state')?(asks++," + state + "):{ok:false,reason:'v2_offline',lost:true}", "")


def test_lost_answer_never_sends_twice_and_tells_what_happened():
    there = "{ok:true,active_fleets:{items:[" + FLEW % ("spy", 1000) + "]}}"
    told, calls, store, sent, _ = lost(there)
    assert told == [["v2_send_check", False], ["v2_sent", False]] and "close" in calls and "last" in store
    told, calls, store, sent, mission = lost("{ok:true,active_fleets:{items:[]}}")
    assert told == [["v2_send_check", False], ["v2_send_lost", True]] and "close" not in calls and store == {} and mission == "spy"


@pytest.mark.parametrize("other", [FLEW % ("attack", 1000), FLEW % ("spy", 900), (FLEW % ("spy", 1000)).replace("count:2", "count:3"), (FLEW % ("spy", 1000)).replace("2:3]", "2:4]")])
def test_another_fleet_is_not_taken_for_the_lost_one(other):
    assert lost("{ok:true,active_fleets:{items:[" + other + "]}}")[0][-1] == ["v2_send_lost", True]


def test_no_network_is_no_answer():
    told = lost("asks<4?{ok:false,reason:'v2_offline'}:{ok:true,active_fleets:{items:[" + FLEW % ("spy", 1000) + "]}}")[0]
    assert told[-1] == ["v2_sent", False]


def test_many_fleets_fly_as_convoys_and_none_is_lost():
    code = between("function convoys(L) {", "function draw() {").split("function draw")[0]
    got = run_js("let flown;" + code + ";const f=(id,to,end,o)=>({id,from:'p1',to,act:'attack',end,start:0,ships:{a:id},...o});const few=Array.from({length:8},(_,i)=>f(i,'p2',9-i));"
                 "const many=[...Array.from({length:30},(_,i)=>f(i+1,'p2',99-i)),f(50,'p3',5),f(52,'p2',8,{hold:true})];"
                 "console.log(JSON.stringify([convoys(few).length,convoys(many).map(q=>[q.id,q.n??1,q.ships.a,q.end])]))")
    assert got[0] == 8
    assert sorted(map(str, got[1])) == sorted(map(str, [["zug30", 30, 465, 70], [50, 1, 50, 5], [52, 1, 52, 8]]))
    assert "id.startsWith('zug') ? Decks.open('fleet', { tab: 'fly' })" in LIVE


# The real api() with a fake network: which number goes out, and what the player is told
NUMBERS = between("const WAIT = 30000;", "const SAY = ")
NET = """const BOOT={player_id:7,csrf:''},G={gs:{active_planet_id:2}},store=globalThis.box??={},HOP='/hop',location={},called=new Set(),toast=()=>{},t=k=>k;let moving=null,era=0,offline=false;
globalThis.localStorage={getItem:k=>store[k]??null,setItem:(k,v)=>{store[k]=v}};
const out=[],plan=[];globalThis.fetch=async(u,o)=>{out.push(o.body?JSON.parse(o.body).request_id:null);const p=plan.shift();if(p==='gone')throw new TypeError('x');if(p==='hang')return new Promise((_,x)=>o.signal.addEventListener('abort',()=>x(new Error('a'))));const [status,body]=p;return {status,url:'',json:async()=>{if(body==null)throw new Error('html');return body}}};
const real=setTimeout;globalThis.setTimeout=(f,ms)=>real(f,ms/1000);const ask=(b,u='/api/x')=>api(u,{...b,request_id:rid()});"""


def numbers(body: str):
    return run_js(NET + NUMBERS + ";(async()=>{" + body + "})().then(v=>{console.log(JSON.stringify(v));process.exit(0)},e=>{console.error(e);process.exit(1)})")


@pytest.mark.parametrize("fail, unclear", [("'gone'", True), ("'hang'", True), ("[502,null]", True), ("[500,{ok:false,reason:'server_error'}]", True), ("[503,{ok:false,reason:'db_busy',retry:true}]", False), ("[400,{ok:false,reason:'x'}]", False), ("[400,null]", False)])
def test_an_unanswered_order_keeps_its_number_until_it_is_answered(fail, unclear):
    first, again, same, after, other = numbers(
        f"plan.push({fail},[200,{{ok:true}}],[200,{{ok:true}}],[200,{{ok:true}}]);const r=await ask({{a:1,b:{{c:1,d:2}}}});await ask({{a:2}});"
        "const q=await ask({b:{d:2,c:1},a:1});await ask({a:1,b:{c:1,d:2}});return [[!!r.lost,!!r.unsure],q.ok,out[0]===out[2],out[2]===out[3],out[0]===out[1]]")
    assert first == [unclear, unclear] and again is True
    assert same is unclear, "the same order goes out with the same number"
    assert after is False, "once answered, a new wanted order gets a new number"
    assert other is False


def test_a_refusal_after_an_unclear_order_does_not_free_the_number():
    assert numbers("plan.push('gone',[400,{ok:false,reason:'x'}],[200,{ok:true}]);await ask({a:1});await ask({a:1});await ask({a:1});return out[0]===out[1]&&out[1]===out[2]") is True


def test_numbers_that_are_no_order_numbers_stay_untouched():
    assert numbers("plan.push('gone',[200,{ok:true}],'gone');const r=await api('/api/x',{request_id:5});await api('/api/x',{request_id:6});const q=await api('/api/x');return [out,!!r.unsure,!!q.unsure]") == [[5, 6, None], True, False]


def test_orders_the_server_knows_by_number_always_carry_one():
    got = numbers("plan.push([200,{ok:true}],'gone',[200,{ok:true}],[200,{ok:true}],[200,{ok:true}]);const u='/api/timekeeper/apply',b={domain:'build',mode:'max'};"
                  "await api(u,b);const r=await api(u,b);await api(u,b);await api(u,b);await api('/api/timekeeper/other',b);return [!!r.unsure,out.map(q=>out.indexOf(q)),out.at(-1),b.request_id||0]")
    assert got == [True, [0, 1, 1, 3, 4], None, 0], "each wanted boost has its own number, only the unanswered one is repeated"
    assert "/\\/(buildings\\/upgrade|research\\/start|tombola\\/buy|timekeeper\\/apply|shipyard\\/build|defense\\/build|api\\/exchange|trader\\/scrapyard|alliance\\/donate|troops\\/train|inventory\\/(craft|exchange|use-item|open-container)|collector-exchange\\/redeem|case-battles\\/create)$/" in LIVE


def test_after_the_memory_of_the_server_an_unclear_order_asks_first_instead_of_buying_twice():
    clock = "let T=1e6;Date.now=()=>T;let fresh_=0;globalThis.refresh=()=>{fresh_++};"
    got = numbers(clock + "plan.push('gone',[200,{ok:true}]);await ask({a:1});T+=101000;const r=await ask({a:1}),n=out.length;await new Promise(f=>setTimeout(f,5000));await ask({a:1});"
                  "return [r.ok,r.unsure,r.reason,n,fresh_,out.length,out[0]===out[1]]")
    assert got == [False, True, "v2_unsure", 1, 1, 2, False]
    assert numbers(clock + "plan.push('gone',[200,{ok:true}]);await ask({a:1});T+=99000;await ask({a:1});return out[0]===out[1]") is True
    # The memory counts from the first attempt, not from the moment it was given up.
    assert numbers(clock + "globalThis.fetch=async(u,o)=>{out.push(1);T+=30000;throw 0};await ask({a:1});T+=71000;await ask({a:1});return out.length") == 1
    assert numbers(clock + "plan.push('gone',[200,{ok:true}]);await ask({a:1});T+=700000;const r=await ask({a:1});return [r.ok,out[0]===out[1]]") == [True, False]


def test_an_unclear_purchase_never_invites_to_buy_again():
    assert "if (r.unsure) return t('v2_unsure')" in LIVE
    for lang in LANGS:
        assert json.loads((ROOT / f"locales/{lang}.json").read_text(encoding="utf-8"))["v2_unsure"], lang


# Sending with the real numbers, the real check and a fake server
def launch(body: str):
    page_ = PAGE.replace("const BOOT={player_id:7},", "const ").replace("store={},", "").replace("globalThis.localStorage={getItem:k=>store[k]??null,setItem:(k,v)=>{store[k]=v}};", "").replace("const G={ships:{},gs:{},view:'system'},", "G.view='system';const ")
    page_ = page_.replace(",t=k=>", ",t0=k=>").replace(",rid=()=>'r',why=r=>r.reason", ",why=r=>r.reason").replace(",toast=(m,bad)=>", ",toast0=(m,bad)=>")
    net = NET.replace("toast=()=>{}", "toast=(m,b)=>m==='v2_offline'||told.push(m)")
    code = page_ + "const LAST='last',past=()=>({}),loadSys=async()=>false,sysList=()=>[],missions=()=>[],draw=()=>{},now=()=>1000,closePop=()=>{pop=null},fleetState=async()=>{},refresh=async()=>{};let trip=0,flew=new Map();const take=r=>{const L=r.active_fleets?.items;if(L){flew=new Map(L.map(m=>[m.movement_id,m]));late(L)}},open=()=>{pop={L:[1],mis:'spy',n:{},res:{}};F.ship[0].value='2'};"
    return run_js(net + NUMBERS + SEND.replace("async function send()", "async function send()") + code + ";(async()=>{" + body + "})().then(v=>{console.log(JSON.stringify(v));process.exit(0)},e=>{console.error(e);process.exit(1)})")


STATE = "[200,{ok:true,active_fleets:{items:[%s]}}]"


def test_unclear_launch_is_called_unclear_and_goes_out_again_with_the_same_number():
    none = STATE % ""
    got = launch(f"open();plan.push('gone',{none},{none},[200,{{ok:true,replayed:true,data:{{fleet:{{id:9}}}}}}],[200,{{ok:true,data:{{fleet:{{id:10}}}}}}]);await send();const a=[...told];await send();const b=told.at(-1);open();await send();const n=out.filter(Boolean);return [a,b,told.at(-1),n[0]===n[1],n[1]===n[2],Object.values(store).some(v=>v.includes('spy')&&v.includes(n[0]))]")
    assert got == [["v2_send_check", "v2_send_lost"], "v2_sent_before", "v2_sent", True, False, False]


def test_fleet_that_turns_up_late_is_reported_and_frees_the_number():
    none = STATE % ""
    fleet_ = FLEW % ("spy", 1000)
    got = launch(f"open();plan.push('gone',{none},{none},[200,{{ok:true,data:{{fleet:{{id:10}}}}}}]);await send();take({{active_fleets:{{items:[{fleet_}]}}}});const a=[told.at(-1),!!pop,unsure.size];open();await send();const n=out.filter(Boolean);return [a,n[0]===n[1]]")
    assert got == [["v2_sent", False, 0], False]
    assert "late(L); if (!had) return;" in LIVE, "every state of the server is looked through, the first one after a reload too"


def test_another_load_for_the_same_target_asks_once_while_a_launch_is_open():
    """The first launch may still arrive: sending a changed one without a word could send both."""
    none = STATE % ""
    ok = "[200,{ok:true,data:{fleet:{id:10}}}]"
    got = launch(f"open();plan.push('gone',{none},{none},{ok});await send();const a=told.length,c=out.length;F.ship[0].value='3';await send();const b=[told.slice(a),out.length-c];await send();return [b,told.at(-1),out.filter(Boolean).length]")
    assert got == [[["v2_unsure"], 0], "v2_sent", 2]


def test_the_number_survives_a_reload():
    none = STATE % ""
    got = launch(f"open();plan.push('gone',{none},{none});await send();const [k,u]=JSON.parse(store['gc_v2_open_7'])[0];return [k===keyOf('/api/fleet/send',order()),u.id===out[0],JSON.parse(localStorage.getItem('gc_v2_open_7')).length]")
    assert got == [True, True, 1]
    load = "globalThis.box={gc_v2_open_7:JSON.stringify([['k',{id:'old',at:Date.now(),o:{}}],['x',{id:'stale',at:Date.now()-3600000,o:{}}]])};"
    assert run_js(load + NET + NUMBERS + ";console.log(JSON.stringify([...unsure.keys()]))") == ["k"]


def test_the_fleet_launched_before_is_not_taken_for_the_next_one():
    fleet_ = FLEW % ("spy", 1000)
    one = STATE % fleet_
    got = launch(f"open();plan.push([200,{{ok:true,data:{{fleet:{{id:9}}}}}}],'gone',{one},{one});await send();open();await send();return told")
    assert got == ["v2_sent", "v2_send_check", "v2_send_lost"]


def test_a_vanished_target_closes_the_window_instead_of_changing_the_order():
    code = between("let sysT; function resys()", "// eigene Flotte unterwegs.")
    run = ("let pop={L:['recycle'],mis:'recycle',id:'p12'},moving=null,trip=0,left=%s;const out=[],G={at:[1,1],view:'system'},loadSys=async()=>true,sysList=()=>[{id:'p12'}],missions=()=>left,"
           "closePop=()=>{out.push('close');pop=null},readPop=()=>{},drawPop=()=>out.push('redraw'),draw=()=>{};" + code + ";resys();setTimeout(()=>console.log(JSON.stringify([out,pop&&pop.mis])),200)")
    assert run_js(run % "['colonize']") == [["close"], None]
    assert run_js(run % "['recycle','attack']") == [["redraw"], "recycle"]


def test_phone_on_its_side_sees_the_whole_system_and_keeps_a_moved_view():
    code = between("function seat() {", "function draw() {")
    got = run_js("const H=[0,0,13,188,.15,.7],c={home:H.slice(),to:H.slice()},World={cams:{system:c}},out=[];let innerWidth,innerHeight;const size=(w,h)=>{innerWidth=w;innerHeight=h;seat();out.push([c.home[3],c.to[3]])};"
                 + code + ";size(390,664);size(844,390);size(1280,800);c.to[3]=300;size(844,390);console.log(JSON.stringify(out))")
    assert got == [[188, 188], [228, 228], [188, 188], [228, 300]]
    assert "home: [0, 0, 13, 188, .15, .7]" in (ROOT / "static/v2/world.js").read_text(encoding="utf-8"), "seat() must know the usual view"


def test_enemy_fleets_always_have_their_own_label_inside_the_picture():
    code = between("function seatOf(", "function tags() {")
    got = run_js("let out=[];const W=390,H=664,wall=[[0,0,390,160],[0,195,54,300],[60,205,143,250],[245,205,390,340],[63,566,328,632],[38,404,133,436],[180,276,244,306]];" + code
                 + ";for(const [x,y] of [[-300,-90],[86,390],[86,390],[86,390],[500,300],[86,390]]){const [a,b]=seatOf(x,y,170,30,wall,W,H);out.push([a-85>=0&&a+85<=W&&b-15>=0&&b+15<=H,!wall.some(r=>a-85<r[2]&&a+85>r[0]&&b-15<r[3]&&b+15>r[1])]);wall.push([a-85,b-15,a+85,b+15])}console.log(JSON.stringify(out))")
    assert got == [[True, True]] * 6
    assert ".filter(f => f.from !== f.to)).concat(foeFlights(here))" in LIVE, "only own fleets fly as convoys"
    assert "foeTags(flown.filter(f => f.foe))" in LIVE and "flown.filter(f => !f.foe).sort(" in LIVE


def test_the_page_without_3d_offers_a_reload_and_the_classic_view():
    line = next(q for q in LIVE.splitlines() if "stop = m =>" in q)
    assert "t('v2_reload')" in line and 'class="go" href=""' in line and "/overview?classic=1" in line
    for lang in LANGS:
        d = json.loads((ROOT / f"locales/{lang}.json").read_text(encoding="utf-8"))
        assert d["v2_reload"] == d["pe_reload"], lang
    assert "WebGL2RenderingContext" not in (ROOT / "static/v2/space.js").read_text(encoding="utf-8"), "missing on phones without WebGL2"


def test_a_new_colony_shows_up_right_after_the_landing():
    assert "if (m.mission === 'colonize') planets().then(draw);" in LIVE


def test_new_texts_exist_in_every_language():
    for lang in LANGS:
        words = json.loads((ROOT / f"locales/{lang}.json").read_text(encoding="utf-8"))
        assert "{n}" in words["v2_war_more"] and words["v2_send_check"] and words["v2_send_lost"], lang


# ---------- rooms: the way to what is missing, and when the resources are enough ----------
ROOMS = """const words=k=>k,t=(k,d)=>BOOT.text[k]??d??k,esc=String,dur=s=>Math.round(s)+'s',now=()=>1000,bName=k=>k,RES=[['metal'],['crystal'],['fuel_cells']];
const BOOT={text:{building_academy:'Akademie',v2_enough_in:'in {time}'}},G={view:'orbit',rows:{academy:{}},gs:{production_per_hour:{metal_mine:3600,crystal_mine:0},storage:{metal:1000,crystal:1000,fuel_cells:1000}}};
const stock={metal:100,crystal:50,fuel_cells:0},have=k=>stock[k],went=[],Sheet={close(){}},Duel={close(){}},go=async v=>{went.push(v)},openRoom=(...a)=>went.push(a);World={moving:false},aim=()=>{};let room={key:'academy'};"""


def rooms(body: str):
    code = between("const needs = L =>", "function drawRoom() {")
    return run_js(ROOMS + code + ";(async()=>{" + body + "})().then(v=>console.log(JSON.stringify(v)))")


def test_what_is_missing_leads_to_its_building_or_the_laboratory():
    html, went = rooms("const h=needs([{name:'Akademie',key:'academy',n:3},{name:'Laser',key:'laser',n:2},{name:'x'}]);await toNeed('academy');await toNeed('laser');await toNeed('orbital_shipyard');return [h,went]")
    assert 'data-need="academy">Akademie 3<' in html and 'data-need="laser">Laser 2<' in html and "<span>x " in html
    assert went[:4] == ["colony", ["academy"], "colony", ["research_lab", "laser"]] and "colony" not in went[4:]
    assert LIVE.count("${needs(need)}") == 1 and "else if (d.need) toNeed(d.need)" in LIVE


def test_when_the_resources_are_enough_comes_from_loaded_values_only():
    got = rooms("return [waiting({metal:700}),waiting({metal:200},4),waiting({metal:700,crystal:60}),waiting({metal:5000}),waiting({metal:50}),(room.key='metal_storage',waiting({metal:5000}))]")
    assert "in 600s" in got[0] and "in 700s" in got[1]
    assert got[2] == "", "no output, no promise"
    assert 'data-need="metal_storage"' in got[3], "the store is too small: more waiting would not help"
    assert got[4] == got[5] == ""
    assert "api(" not in between("function soon(cost", "function drawRoom() {")
    for lang in LANGS:
        assert "{time}" in json.loads((ROOT / f"locales/{lang}.json").read_text(encoding="utf-8"))["v2_enough_in"], lang
