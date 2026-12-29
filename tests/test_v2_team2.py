"""V2 halls on phones, the first minutes of a new player, and functions the classic pages already had."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "static" / "v2"
LOCALES = sorted((ROOT / "locales").glob("*.json"))


def _read(name):
    return (V2 / name).read_text(encoding="utf-8")


def run_js(code):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    out = subprocess.run([node, "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def cut(name, start, end):
    """A piece of the real file, from start up to (not including) end."""
    src = _read(name)
    assert src.count(start) == 1, start
    tail = src.split(start, 1)[1]
    assert end in tail, end
    return start + tail.split(end, 1)[0]


# ---------- a tap on the 3D scene never reaches the window it opens ----------
TAPS = """
const on={},window={addEventListener:(k,f,c)=>{if(!c)throw Error('must listen in the capture phase');(on[k]??=[]).push(f)}};
let shown=[],heading='Mine 5';const rect=(x,y,w=80,h=40)=>({left:x-w/2,top:y-h/2,right:x+w/2,bottom:y+h/2,width:w,height:h});
const document={elementFromPoint:(x,y)=>shown.find(e=>{const b=e.getBoundingClientRect();return x>=b.left&&x<=b.right&&y>=b.top&&y<=b.bottom})||world};
const el=(tag,o={},x=100,y=100,w,h)=>{const box=o.box,e={tagName:tag.toUpperCase(),id:'',dataset:{},textContent:'',isConnected:true,...o};e.getBoundingClientRect=()=>rect(x,y,w,h);const title=o.title||heading;e.closest=s=>s.startsWith('.side')?{querySelector:()=>({textContent:title})}:/^(BUTTON|INPUT|LABEL)$/.test(e.tagName)?e:null;e.contains=q=>q===e;return e};
let now=1000;const fire=(type,target,o={})=>{now+=o.wait??20;let stopped=false,prevented=false;const e={type,target,isTrusted:true,detail:1,clientX:100,clientY:100,timeStamp:now,preventDefault(){prevented=true},stopImmediatePropagation(){stopped=true},...o};for(const f of on[type]||[]){f(e);if(stopped)break}return !stopped&&!prevented};
const tap=(a,b,o={},during)=>{fire('pointerdown',a,o.at);during?.();fire('pointerup',a);return {focus:fire('mousedown',b),click:fire('click',b,o)}};
const world=el('canvas',{id:'world'}),buy=el('button',{dataset:{deckAct:'item:0'},textContent:'Kaufen'}),other=el('button',{textContent:'Abbauen'}),field=el('input'),label=el('label',{control:field}),div=el('div');
// a button that is drawn again while the finger is down
const again=(from,to,x=100,y=100)=>{const a=el('button',from),b=el('button',to,x,y);shown=[a];return tap(a,b,{},()=>{a.isConnected=false;shown=[b]}).click};
const say=o=>console.log(JSON.stringify(o));
"""


def taps(code):
    return run_js(TAPS + cut("hud.js", "const Taps = (() => {", "// GC-V2-WORLD-001: Bauschleife") + code)


def test_a_tap_on_the_scene_never_presses_or_focuses_what_opens_under_the_finger():
    out = taps("say([tap(world,buy),tap(world,field),tap(world,div),tap(other,buy)])")
    assert out == [{"focus": False, "click": False}] * 4


def test_ordinary_taps_keyboard_and_program_clicks_still_work():
    out = taps("""say({same:tap(buy,buy).click,label:tap(label,field).click,scene:tap(world,world).click,
     keyboard:tap(world,buy,{detail:0}).click,program:tap(world,buy,{isTrusted:false}).click,later:(fire('pointerdown',world),fire('pointerup',world),fire('click',buy,{wait:5000})),reader:fire('click',buy)})""")
    assert out == {k: True for k in ("same", "label", "scene", "keyboard", "program", "later", "reader")}


def test_a_near_miss_reaches_the_button_that_was_in_sight():
    """Safari on the iPhone moves a tap that lands beside a button onto it."""
    out = taps("""const near=el('button',{},100,135),next=el('button',{},185,100),far=el('button',{},100,170);
    const o={};shown=[near];o.panel=tap(div,near);o.scene=tap(world,near);shown=[buy,next];o.neighbour=tap(buy,next,{at:{clientX:135}});
    shown=[far];o.far=tap(world,far);shown=[];o.hidden=tap(world,near,{},()=>{shown=[near]});say(o)""")
    yes, no = {"focus": True, "click": True}, {"focus": False, "click": False}
    assert out == {"panel": yes, "scene": yes, "neighbour": yes, "far": no, "hidden": no}


def test_a_button_drawn_again_during_the_tap_still_works():
    out = taps("""say([again({dataset:{max:'235'},textContent:'Max.'},{dataset:{max:'238'},textContent:'Max.'}),
    again({dataset:{job:'4'},textContent:'Mine 1m 0s'},{dataset:{job:'4'},textContent:'Mine 59s'}),again({textContent:'Alles 999 Tsd.'},{textContent:'Alles 1 Mio.'},108,100),
    again({dataset:{do:''},title:'Mine 5'},{dataset:{do:''},title:'Mine 6'})])""")
    assert out == [True] * 4


def test_another_button_at_the_same_place_is_not_pressed():
    out = taps("""const act=(is,o)=>({dataset:{deckAct:'item:0',is},...o});
    say([again(act('Montieren'),act('Kaufen')),again({dataset:{do:'mount'}},{dataset:{do:'buy'}}),again({dataset:{cancel:'4'}},{dataset:{cancel:'5'}}),again({dataset:{do:''},title:'Falke'},{dataset:{do:''},title:'Geier'}),
    again({dataset:{max:'5'}},{dataset:{fill:'5'}}),again(act('Kaufen'),act('Kaufen'),100,160),(()=>{const a=el('button',act('Kaufen')),b=el('button',act('Kaufen'));shown=[a];return tap(a,b).click})()])""")
    assert out == [False] * 7


def test_hall_buttons_say_what_they_do():
    code = "const esc=String;" + cut("hud.js", "const Taps = (() => {", "for (const [k, f]") + cut("decks.js", "const deed = ", "const stairs")
    out = run_js("const document={};" + code + """const is=a=>button(a,0,'item').match(/data-is="([^]*?)" /)[1],W='/api/titan/workshop';
    console.log(JSON.stringify([is({name:'X',post:W,body:{do:'buy'}})!==is({name:'X',post:W,body:{do:'mount'}}),is({name:'Kaufen',post:W,body:f=>f})!==is({name:'Verkaufen',post:W,body:f=>f}),is({name:'Alles 999 Tsd.',post:W,body:f=>f})===is({name:'Alles 1 Mio.',post:W,body:f=>f})]))""")
    assert out == [True] * 3


# ---------- turning the phone ----------
SCREEN = """
let innerWidth=390,innerHeight=664;const document={activeElement:{tagName:'BODY'},querySelectorAll:()=>[]};const size=(w,h)=>{innerWidth=w;innerHeight=h};
"""
FORM = (cut("halls.js", "const typing = () =>", "\n"), cut("halls.js", "const tall = () =>", "\n"), cut("halls.js", "const form = () =>", "\n"), cut("halls.js", "const flat = () =>", " /*"))
SHELF_GET = cut("halls.js", "get shelf() {", " /* je Breite")
PAGING = cut("decks.js", "const SIZE = {", "// Was der Raum von")
TURN = SCREEN + "\n".join(FORM) + """
const Halls={get grid(){return form()!=='w'},get form(){return form()},""" + SHELF_GET + """,get wall(){return 8}};
const log=[];let sum='x',D=null;const World={focused:null,cams:{hall:{home:[1,2,3],to:[9,9,9]}},blur(){log.push('blur');this.focused=null}};
function shapeOf(){}const window={},addEventListener=()=>{},$=()=>({style:{setProperty(){}}}),reveal=()=>{};
""" + PAGING.replace("let form = '';", "let shape = '';").replace("form === Halls.form", "shape === Halls.form").replace("form = Halls.form", "shape = Halls.form") + """
const draw=()=>{const per=D.per=SIZE[D.view.scene];D.ids=paged(D.view,Halls.grid);D.pages=Math.max(1,Math.ceil(D.ids.length/per));log.push('draw')};
const hall=(n,page=0,item=null)=>{D={view:{scene:'bay',items:Array.from({length:n},(_,i)=>({id:'i'+i}))},page,item};relay();D.page=page;D.mark=undefined;draw();log.length=0};
const say=o=>console.log(JSON.stringify(o));
"""


def test_turning_with_an_open_sheet_frees_the_camera_before_the_hall_is_rebuilt():
    out = run_js(TURN + "hall(27,1,'i9');size(844,390);relay();say([log,World.cams.hall.to,D.page,D.item])")
    assert out == [["blur", "draw"], [1, 2, 3], 1, "i9"]


def test_turning_there_and_back_stays_on_the_page_of_the_first_thing():
    out = run_js(TURN + """size(360,600);hall(27,3);const first=D.ids[D.page*D.per],seen=[];for(const [w,h] of [[844,390],[360,600],[844,390],[360,600]]){size(w,h);relay();seen.push([D.page,D.ids.slice(D.page*D.per,(D.page+1)*D.per).includes(first)])}say(seen)""")
    assert out == [[2, True], [3, True], [2, True], [3, True]]


def test_the_browser_turning_the_phone_reaches_the_hall():
    """Runs the real listeners: without them nothing calls the function above."""
    wired = "\n".join(re.findall(r"^addEventListener\(.*$", _read("decks.js"), re.M))
    out = run_js(TURN.replace("const window={},addEventListener=()=>{}", "const on={},window={},addEventListener=(k,f)=>{on[k]=f}") + wired + "hall(27,1,'i9');size(844,390);on.resize?.();say([log,D.item])")
    assert out == [["blur", "draw"], "i9"]


def test_the_keyboard_keeps_the_shelf_and_leaving_the_field_turns_it():
    settled = cut("decks.js", "const settled = () =>", "\n")
    out = run_js(TURN + settled + """
    hall(9);const o=[Halls.form];document.activeElement={tagName:'INPUT'};size(390,340);relay();o.push(Halls.form,log.length);size(844,390);relay();o.push(Halls.form,log.length);
    settled();o.push(log.length);document.activeElement={tagName:'BODY'};settled();o.push(Halls.form,log.length);say(o)""")
    assert out == ["t", "t", 0, "t", 0, 0, "f", 2]
    assert run_js(TURN + "size(1000,700);const o=[Halls.form];document.activeElement={tagName:'INPUT'};size(1000,400);o.push(Halls.form);say(o)") == ["w", "w"]
    assert re.search(r"addEventListener\('focusout', \(\) => setTimeout\(settled,", _read("decks.js"))


def test_field_above_the_keyboard():
    out = run_js(cut("decks.js", "const board = ", "\n") + "const v=(height,scale=1,offsetTop=0)=>({height,scale,offsetTop});console.log(JSON.stringify([board(664,v(340),true),board(664,v(340),false),board(664,v(620),true),board(664,v(340,2),true),board(664,null,true)]))")
    assert out == [324, 0, 0, 0, 0]


# ---------- page length: the real shelf builder against the real page length ----------
def test_every_thing_of_a_hall_stands_on_exactly_one_page():
    builder = cut("halls.js", "function shelfPlan(", "  const form = () =>")
    out = run_js(TURN + """
    const T={Group:class{constructor(){this.position=this.scale={set(){},setScalar(){}}}add(){}},Vector3:class{constructor(x=0,y=0,z=0){this.x=x;this.y=y;this.z=z}},Box3:class{constructor(){this.min={y:0}}setFromObject(){return this}setFromCenterAndSize(){return this}getSize(v){v.x=v.y=v.z=3;return v}getCenter(v){return v}}};
    class Kit{add(){return this}build(){return new T.Group()}}const G={bev(){},box(){}},RARE={},tint=o=>o,clamp=(v,a=0,b=1)=>Math.min(b,Math.max(a,v)),thing=()=>[new T.Group(),3,null],space=()=>innerHeight<520?[140,50]:[206,74];let H=null;
    """ + builder + """
    const bad=[];for(const [w,h] of [[390,664],[360,700],[360,600],[844,390],[667,375]])for(const scene of ['bay','podium','council'])for(const n of [1,2,3,4,7,8,9,17,40]){
     size(w,h);form();const v={scene,items:Array.from({length:n},(_,i)=>({id:'i'+i,name:'Name',kind:i<3?'seat':'x'}))},per=SIZE[scene],ids=paged(v,Halls.grid),pages=Math.ceil(ids.length/per),seen=[];
     for(let page=0;page<pages;page++){H={spec:{scene,key:'k'},page,at:{}};shelves(v.items,(it,g,x,y)=>{H.at[it.id]={x,y,top:1};seen.push(it.id);if(pageOf(ids,it.id,per)!==page)bad.push([w,h,scene,n,it.id,'page'])},'cy');
      const P=Object.values(H.at);if(new Set(P.map(p=>p.x.toFixed(2)+'/'+p.y.toFixed(2))).size!==P.length)bad.push([w,h,scene,n,'same place'])}
     if(seen.join()!==v.items.map(i=>i.id).join())bad.push([w,h,scene,n,seen.length])}
    say(bad)""")
    assert out == []


def test_shelf_columns_stay_inside_the_screen():
    plan = cut("halls.js", "function shelfPlan(", "  function shelves(")
    out = run_js(plan + """
    const o=[];for(const [f,W,h] of [['t',390,664],['t',360,700],['f',844,390],['f',667,375]])for(let n=1;n<=(h<620&&f==='t'?6:8);n++){const S=shelfPlan(f,W,h,n,f==='f'?140:206,f==='f'?50:74);for(let i=0;i<n;i++){const [r,x]=S.at(i),lim=(W-(f==='f'?W/4:n<=3?0:W/2))/2;if(Math.abs(x)>lim+.01||r>=S.rows)o.push([f,W,n,i])}if(S.rows*S.pitch>h-(f==='f'?190:280)||S.room<20)o.push([f,W,n,'high'])}
    console.log(JSON.stringify([o,shelfPlan('f',844,390,8,140,50).q,shelfPlan('t',390,664,8,206,74).q]))""")
    assert out == [[], 4, 2]


# ---------- vacation ----------
OPTIONS = """
const C={gs:()=>({account_safety:{vacation_active:gsOn}})},t=k=>k,arr=v=>v||[];let gsOn=false,D={};const reload=()=>calls.push('reload'),draw=()=>calls.push('draw'),calls=[];
const act=(name,post,body={},o={})=>({name,post,body,...o}),txt=(k,label)=>({k,label}),[num,pick,area]=[txt,txt,txt],n=String,open=()=>{},profile=()=>{},day=String,location={},navigator={},localStorage={getItem(){}},BOOT={},Notification=undefined;
"""


def vacation(safety, more=""):
    src = _read("decks.js")
    start = src.index("const o = d.options, dc = d.discord")
    head = src[start:src.index("return { focus: D.arg?.focus", start)]
    k = src.index("box('vac',", start)
    depth, end = 0, k
    for end in range(k + 3, len(src)):
        depth += {"(": 1, ")": -1}.get(src[end], 0)
        if depth == 0:
            break
    return run_js(OPTIONS + "const d={options:{account_safety:" + json.dumps(safety) + "}};" + more + head + "const it=" + src[k:end + 1] + ";" + cut("decks.js", "const due = ", " //") + ";console.log(JSON.stringify({it,wakes:[due(it,99),due(it,100),due(it,102)]}))")


def test_vacation_lock_blocks_the_button_and_opens_by_itself():
    held = vacation({"vacation_active": True, "vacation_can_disable": False, "vacation_locked_until": 100})
    assert held["it"]["timer"] == 100 and held["it"]["acts"][0]["off"] is True
    assert held["wakes"] == [False, False, True]
    free = vacation({"vacation_active": True, "vacation_can_disable": True, "vacation_locked_until": 100})
    assert not free["it"]["acts"][0].get("off") and free["wakes"] == [False] * 3
    tick = cut("decks.js", "setInterval(() => { if (!D ||", "const l = D.def.live")
    assert "due(w, C.now())" in tick and "reload(true)" in tick


def test_vacation_warns_before_it_starts_and_lists_where_to_go():
    out = json.dumps(vacation({"blocker_details": {"build_queue": 2, "fleet_movements": 0}})["it"])
    assert "options_vacation_lead" in out and "options_vacation_modal_lead" not in out
    assert '"way": "build_queue"' in out and "fleet_movements" not in out
    ways = cut("decks.js", "const WAY = {", "};") + "}"
    keys = run_js(ways + ";console.log(JSON.stringify(Object.keys(WAY)))")
    assert sorted(keys) == sorted(["fleet_movements", "auction_bids", "build_queue", "research_queue", "shipyard_queue", "defense_queue", "planet_evolution_queue"])


def test_repair_button_goes_away_once_it_worked():
    names = lambda more: [a["name"] for a in vacation({}, more)["it"]["acts"]]
    assert "options_vacation_repair" in names("gsOn=true;")
    assert "options_vacation_repair" not in names("gsOn=true;D.mended=true;")
    assert "options_vacation_repair" not in names("")


# ---------- goal card ----------
def test_goal_card_shows_the_step_and_a_way_there():
    out = run_js("""
    const e={hidden:true,innerHTML:'',dataset:{},classList:{toggle(k,v){e.small=v}}},told=[],$=()=>e,C={t:k=>k,esc:String,toast:m=>told.push(m)};let small=false,step=null;
    """ + cut("hud.js", "  function goal(I) {", "  // ---------- Alarm") + """
    const q=(step_index,o={})=>({active:true,title_key:'title'+step_index,hint_key:'hint',progress:5,target:3,step_index,step_count:38,...o}),o={};
    goal(q(0));o.hidden=e.hidden;o.html=e.innerHTML;o.go=e.go.step_index;goal(q(1));o.told=told.slice();small=true;goal(q(1));o.small=[e.small,e.innerHTML];goal(null);o.gone=e.hidden;console.log(JSON.stringify(o))""")
    assert out["hidden"] is False and out["go"] == 0 and out["gone"] is True
    assert all(x in out["html"] for x in ("title0", "hint", "1 / 38", "3 / 3", 'data-goal="go"', 'data-goal="hide"'))
    assert out["told"] == ["v2_finished: title0"]
    assert out["small"][0] is True and 'data-goal="show"' in out["small"][1] and "2 / 38" in out["small"][1]


def test_gift_button_never_sits_on_the_goal_card_in_portrait():
    css = _read("comeback.css")
    rule = re.search(r"@media\(max-width:820px\) and \(orientation:portrait\)\{#gift\{([^}]*)\}", css)
    assert rule and "bottom:auto" in rule[1] and "top:112px" in rule[1]


def test_every_radar_role_has_a_word():
    from game.fleet_defs import SHIP_ROLES

    keys = {"v2_role_" + r for r in SHIP_ROLES}
    for path in LOCALES:
        texts = json.loads(path.read_text(encoding="utf-8"))
        assert all(texts.get(k) for k in keys), path.name
        assert path.stem == "en" or texts["v2_role_utility"] != "utility"


def test_mail_question_waits_for_the_first_goals():
    src = _read("mailask.js")
    assert "calm = () => !fresh() &&" in src
    assert "step_index) < 6" in src


def test_goal_card_leaves_the_system_selector_free():
    css = _read("world.css")
    assert re.search(r"\[data-v=system\] #goal\{bottom:152px\}", css)


def test_functions_of_the_classic_pages_are_in_the_halls():
    decks = _read("decks.js")
    assert "'/api/alliance/profile/' + q.id" in decks  # who is in the other alliance
    assert "O + 'account-safety/repair'" in decks
    assert "a.blocker_details" in decks and "a.vacation_can_disable === false" in decks
    assert "open('story', { tab: 'shop' })" in decks  # Free Shop


def test_every_language_has_the_words_the_new_panels_use():
    keys = ["shop_tab_free", "options_safety_blockers_title", "options_vacation_lead", "options_vacation_status_active",
            "options_vacation_disable_modal_lead", "options_vacation_repair", "alliance_tab_members"]
    keys += ["options_blocker_" + k for k in ("fleet_movements", "auction_bids", "build_queue", "research_queue", "shipyard_queue", "defense_queue", "planet_evolution_queue")]
    keys += ["alliance_role_" + k for k in ("leader", "officer", "member")]
    assert len(LOCALES) == 8
    for path in LOCALES:
        texts = json.loads(path.read_text(encoding="utf-8"))
        assert not [k for k in keys if not str(texts.get(k) or "").strip()], path.name


def test_german_alliance_texts_use_real_umlauts():
    texts = json.loads((ROOT / "locales" / "de.json").read_text(encoding="utf-8"))
    bad = re.compile(r"gruend|Buendnis|oeffn|Oeffent|waehl|Waehl|ungueltig|Ungueltig|zurueck|Zurueck|verfueg|moecht|uebertrag|aufloes|laeuft")
    assert not {k: v for k, v in texts.items() if k.startswith("alliance_") and bad.search(str(v))}


def test_german_story_texts_use_real_umlauts():
    texts = json.loads((ROOT / "locales" / "de.json").read_text(encoding="utf-8"))
    bad = re.compile(r"[Zz]aehl|Zaehn|zaehm|[Rr]ueck|gehoert|toetet|Naechst|Fuenf|Identitaet|Staerk|Waerme|bestaetig|Truemmer|Muell|Moeglich|Glueck")
    assert not {k: v for k, v in texts.items() if re.match("story_|side_", k) and bad.search(str(v))}
