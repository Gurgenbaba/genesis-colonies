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
""" + PAGING.replace("let form = '';", "let shape = '';").replace("form === stamp()", "shape === stamp()").replace("form = stamp()", "shape = stamp()") + """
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


# ---------- attack alarm ----------
ALARM = """
class El{constructor(){this.dataset={};this.hidden=true;this.innerHTML='';this.offsetWidth=1;const s=new Set();this.style={setProperty:(k,v)=>{this[k]=v}};this.classList={toggle:(k,o)=>o?s.add(k):s.delete(k),add:k=>{s.add(k);if(k==='new')flashes++},remove:k=>s.delete(k),contains:k=>s.has(k)}}getBoundingClientRect(){return{left:300}}}
let slides=0,flashes=0,sounds=0,quiet='',seen='',near='',foes=[],title='GC',innerWidth=390,innerHeight=664;const els={'#alarm':new El(),'#res':new El(),'#pop':new El()},$=k=>els[k]||null;
const Taps={slide(){slides++}},document={body:new El(),title:'GC'},addEventListener=()=>{},Halls={},Decks={on:false,refits:0,refit(){this.refits++}},get=()=>'',put=()=>{},sound=()=>sounds++,tick=()=>{},mark=k=>k,detail=()=>'',read=a=>a;class MutationObserver{observe(){}}
const C={t:k=>k,esc:String,world:id=>({name:'P'+id,coordinates_formatted:'1:2:3'}),planet:()=>1,now:()=>0,building:k=>k,toast(){},strike(){}},foe=(id,at,kind='attack',planet=1)=>({id,at,kind,planet,mission:kind});
""" + cut("hud.js", "  function dock(", "  function tick()")
E_ = "const e=els['#alarm'],bar=()=>[e.innerHTML.includes('class=\"main\"'),/data-eta=\"(\\d+)/.exec(e.innerHTML)?.[1]];"


def test_a_new_attack_shows_up_again_after_the_last_one_was_made_small():
    out = run_js(ALARM + E_ + """
    const o=[];alarm([foe(5,900)]);o.push(bar(),flashes);quiet='5';alarm([foe(5,900)]);o.push(bar(),flashes);alarm([foe(5,900),foe(6,1500)]);o.push(bar(),flashes,sounds,e.innerHTML.includes('+1'));alarm([foe(5,900),foe(6,1500)]);o.push(flashes,sounds);
    quiet='5,6';alarm([foe(5,900),foe(6,1500)]);o.push(bar());alarm([]);o.push(e.hidden,document.body['--al']);console.log(JSON.stringify(o))""")
    assert out == [[True, "900"], 1, [False, "900"], 1, [True, "1500"], 2, 2, True, 2, 2, [False, "900"], True, "0px"]


def test_the_alarm_keeps_all_its_buttons():
    out = run_js(ALARM + E_ + """
    const has=()=>['data-w="2"','data-page="defense"','data-v="system"','data-alarm="quiet"','data-alarm="more"'].map(k=>e.innerHTML.includes(k)),o=[];alarm([foe(5,900)]);o.push(has());alarm([foe(5,900,'attack',2)]);o.push(has());more=true;alarm([foe(5,900),foe(6,950),foe(7,960,'spy')]);o.push((e.innerHTML.match(/<li/g)||[]).length);console.log(JSON.stringify(o))""")
    assert out == [[False, True, True, True, True], [True, False, False, True, True], 3]


def test_title_and_last_minute_siren_follow_every_attack_even_when_minimised():
    out = run_js((ALARM + cut("hud.js", "  function tick()", "  // Sirene aus zwei")).replace("near=''", "near=[]").replace(",tick=()=>{}", "").replace("now:()=>0", "now:()=>clockNow,refresh(){}") + """
    var clockNow=0,asked=0;const purse=()=>{},clock=s=>'T'+s;document.querySelectorAll=()=>[];const A=foe(5,900),B=foe(6,930),o=[];
    alarm([A]);quiet='5';alarm([A,B]);sounds=0;o.push(document.title);clockNow=850;tick();o.push(sounds);clockNow=880;tick();tick();o.push(sounds);
    quiet='';near=[];sounds=0;clockNow=850;tick();clockNow=860;tick();o.push(sounds);clockNow=880;tick();clockNow=890;tick();o.push(sounds,document.title);console.log(JSON.stringify(o))""")
    assert out == ["T930 v2_alarm_attack", 1, 2, 1, 2, "T40 v2_alarm_attack"]


def test_only_a_jolt_by_the_alarm_itself_starts_the_tap_guard():
    out = run_js(ALARM + """const o=[];alarm([foe(5,900)]);o.push(slides);Decks.on=true;berth();o.push(slides);quiet='5';alarm([foe(5,900)]);o.push(slides);alarm([foe(5,900),foe(6,950)]);o.push(slides);alarm([]);o.push(slides);console.log(JSON.stringify(o))""")
    assert out == [1, 1, 1, 2, 3]


def test_taps_right_after_the_jolt_are_dropped_but_the_bottom_bar_works():
    out = run_js("const document={elementFromPoint:()=>null};" + cut("hud.js", "const Taps = (() => {", "for (const [k, f]") + """
    let now=1000;globalThis.performance={now:()=>now};const btn=nav=>{const b={isConnected:true,dataset:{},tagName:'BUTTON',id:'',contains:()=>false,getBoundingClientRect:()=>({left:0,top:0,width:10,height:10}),querySelector:()=>null};b.closest=s=>s==='#nav'?nav?b:null:s.startsWith('.side')?null:b;return b};
    const tap=(b,at,detail=1)=>{let stopped=false;const e={target:b,isTrusted:true,isPrimary:true,detail,clientX:0,clientY:0,type:'click',preventDefault(){},stopImmediatePropagation(){stopped=true}};Taps.press({...e,timeStamp:at});Taps.guard({...e,timeStamp:at+60});return !stopped};
    const o=[tap(btn(),900)];Taps.slide();o.push(tap(btn(),1100),tap(btn(),1290),tap(btn(true),1100),tap(btn(),1100,0),tap(btn(),1310));console.log(JSON.stringify(o))""")
    assert out == [True, False, False, True, True, True]


def test_a_key_of_the_alarm_leaves_the_room_and_folds_the_details():
    keys = cut("hud.js", "    if (b.closest('#alarm') && (d.v", "    if (d.goal)")
    out = run_js(ALARM + E_ + """
    const did=[],Pages={on:true,menu:v=>did.push('menu '+v),close:()=>did.push('page')};els['#room']=new El();els['#room'].classList.add('on');els['#room [data-close]']={click:()=>did.push('room')};
    const press=d=>{more=true;const was=e.innerHTML,b={closest:()=>e.innerHTML===was};/* neu gezeichnet: der Knopf haengt nicht mehr in der Seite */""" + keys + """};more=true;alarm([foe(5,900)]);press({page:'defense'});const o=[more,foes.length,did.slice()];did.length=0;more=true;alarm([foe(5,900)]);press({v:'system'});o.push(did);console.log(JSON.stringify(o))""")
    assert out == [False, 1, ["menu false", "page", "room"], ["menu false", "page", "room"]]


def test_the_alarm_pushes_the_page_down_or_stays_in_the_free_strip():
    out = run_js(ALARM + """const o={};for(const [n,W,H,x] of [['tall',390,664,8],['small',360,700,8],['flat',844,390,363],['narrow',667,375,8],['pc',1280,800,799]])for(const v of ['view','window','room','hall','cover'])for(const s of [false,true]){const d=dock(W,H,v,s,x);o[n+' '+v+(s?' chip':'')]=[d.lid,d.side,d.line]}console.log(JSON.stringify(o))""")
    for n in ("tall", "small"):  # portrait has no free strip: every open bar makes room for itself
        assert out[f"{n} view"] == [96, False, False]
        assert all(out[f"{n} {v}"] == [52, False, True] for v in ("window", "room", "hall", "cover"))
    assert all(out[f"narrow {v}"] == [52, False, True] and out[f"narrow {v} chip"][0] == 44 for v in ("view", "window", "room", "hall", "cover"))
    assert all(out[f"flat {v}"] == [0, True, True] for v in ("view", "window", "room", "hall")) and out["flat cover"] == [52, False, False]
    assert all(out[f"pc {v}"] == [52, False, False] for v in ("view", "window", "cover")) and all(out[f"pc {v}"] == [0, True, False] for v in ("room", "hall"))
    assert all(out[f"{n} {v} chip"][0] == 44 for n in ("tall", "small") for v in ("window", "room", "cover"))
    assert not [k for k, v in out.items() if v[0] == 0 and not v[1]]
    css = _read("world.css")
    rule = re.search(r"((?:\.lid #[\w>.# ]+,?)+)\{margin-top:var\(--al\)\}", css).group(1)
    assert {"#top", "#deck", "#room", "#pop", "#menu", "#page", "#jobs", "#goal", "#worlds", "#boss"} <= set(re.findall(r"#\w+", rule))


def test_an_alarm_over_a_phone_hall_rebuilds_the_shelf_once():
    out = run_js(ALARM + "Decks.on=true;const o=[];alarm([foe(5,900)]);o.push(Halls.lid,Decks.refits);berth();berth();o.push(Decks.refits);alarm([]);o.push(Halls.lid,Decks.refits);console.log(JSON.stringify(o))")
    assert out == [52, 1, 1, 0, 2]


# ---------- trees on the phone: whole rows between header and footer ----------
def test_no_half_row_of_a_tree_hides_behind_the_footer():
    out = run_js(cut("halls.js", "function treePlan(", "  // Wie viele F") + """
    const o=[];for(const [W,H,up,low,tall,step] of [[390,664,196,64,true,[7.4,7.8]],[360,700,196,64,true,[7.4,7.8]],[844,390,148,56,false,[12,7.8]]]){const q=treePlan(W,H,up,low,tall,tall?3:9,step);o.push([q.rows,q.first-q.pitch*.42>=up,q.first+(q.rows-1)*q.pitch+q.pitch*.5<=H-low,q.pitch>=80,!tall||W/2+q.pitch*step[0]/step[1]+50<=W])}console.log(JSON.stringify(o))""")
    assert [q[0] for q in out] == [3, 3, 2]
    assert all(all(q[1:]) for q in out)


# ---------- item models after a network hiccup ----------
def test_a_failed_model_pack_is_tried_again_but_not_hammered_or_loaded_twice():
    code = cut("gear.js", "  const wait = {}", "  // '#' Schiff") + cut("gear.js", "  const own = k =>", "  const MOVE")
    out = run_js("""
    let now=1e6,loads=[],mode='false';Date.now=()=>now;const window={GC_V2_PACKS:{gear:'g.bin',loot:'l.bin'},DecompressionStream:1},have=new Set(),LOOT=/^xp$/,needTitan=()=>true;
    const Mesh={has:k=>have.has(k),load:async u=>{loads.push(u);await null;if(mode==='throw')throw Error('net');if(mode==='hang')return new Promise(()=>{});if(mode==='ok'){have.add('laser');return true}return false}};
    """ + code + """
    const real=globalThis.setTimeout,naps=[];globalThis.setTimeout=(f,ms)=>{naps.push(ms);return real(f,ms/100)};
    (async()=>{const o=[];await Promise.all([need(['laser']),need(['laser']),need(['laser'])]);o.push(loads.length);now+=500;naps.length=0;const early=Promise.all([need(['laser']),need(['laser'])]);o.push(loads.length,naps.includes(1500));await early;o.push(loads.length);
    now+=2100;mode='throw';await Promise.all([need(['laser']),need(['laser'])]);o.push(loads.length);now+=5100;mode='ok';await Promise.all([need(['laser']),need(['laser'])]);o.push(loads.length,ready('laser'));now+=9e6;await need(['laser','other']);o.push(loads.length);
    await need(['xp']);o.push(loads.at(-1));
    // haengt ein Abruf fuer immer, wird er vergessen und der naechste laedt neu
    delete wait.gear;delete failed.gear;have.clear();mode='hang';await need(['laser']);const n=loads.length;now+=2100;mode='ok';await need(['laser']);o.push(loads.length-n,ready('laser'));console.log(JSON.stringify(o))})()""")
    assert out == [1, 1, True, 2, 3, 4, True, 4, "l.bin", 1, True]


# ---------- marking messages ----------
def test_marked_messages_go_to_the_existing_route_and_deleting_asks_first():
    code = cut("decks.js", "const marked = f =>", "\n") + "\n" + cut("decks.js", "const marking = old =>", "\n")
    out = run_js("const t=k=>k,act=(name,post,body,x={})=>({name,post,body,...x});" + code + """
    const f={k12:true,k13:false,k9:true,who:true},L=marking(false);console.log(JSON.stringify([L.map(a=>[a.post,a.body(f),!!a.sure]),marking(true).map(a=>a.body(f).action)]))""")
    assert out == [[["/api/messages/bulk", {"action": k, "ids": [12, 9]}, k == "delete"] for k in ("read", "archive", "delete")], ["read", "delete"]]


def test_marking_has_its_texts_in_every_language():
    from game.v2_pages import V2_PAGE_TEXTS

    for path in LOCALES:
        texts = json.loads(path.read_text(encoding="utf-8"))
        for k in ("messages.select_mode", "messages.select_all", "messages.selected_count", "messages.bulk_read", "messages.archive", "v2_delete"):
            assert str(texts.get(k) or "").strip(), (path.name, k)
            assert k.startswith("v2_") or k.startswith(V2_PAGE_TEXTS["messages"]), k
        assert "%(count)s" in texts["messages.selected_count"], path.name


def test_alarm_is_only_a_small_badge_during_a_titan_flight():
    """The alarm bar once lay on the pause button of the flight."""
    css = (ROOT / "static/v2/world.css").read_text(encoding="utf-8")
    badge = css.split("body.ride #alarm:not([hidden]){", 1)[1].split("}", 1)[0]
    assert "pointer-events:none" in badge and "right:auto" in badge and "width:auto" in badge
    hidden = css.split("body.ride #alarm::after,", 1)[1].split("}", 1)[0]
    assert "#alarm .keys" in hidden and "#alarm ul" in hidden and "display:none!important" in hidden
    assert ".lid #duel" in css


# ---------- a new player on a phone ----------
def css_text():
    return (ROOT / "static/v2/world.css").read_text(encoding="utf-8")


def test_golden_buttons_in_a_hall_keep_their_colour_on_phones():
    """The dark background of the footer once made black text on black: Send, Simulate, Open shop."""
    css = css_text()
    assert "#deck .foot>*:not(.go){background-color:#060d18}" in css and "#deck .foot>*{background-color" not in css


def test_a_room_with_many_orders_stays_on_the_screen():
    css = css_text()
    assert "#room .side{max-height:calc(100dvh - 72px - var(--al,0px))}" in css
    assert "#room .side .back{position:sticky;top:0" in css and "#room .side .go[data-do]{position:sticky;bottom:" in css
    assert "#deck .prize>.go{position:sticky;bottom:" in css and "#load.off{pointer-events:none}" in css


def test_first_ship_goal_opens_the_easiest_ship():
    from game.fleet_defs import SHIPS

    def effort(ship):
        need = ship.get("requirements") or {}
        return sum((need.get("research") or {}).values()) + sum((need.get("buildings") or {}).values())

    code = cut("hud.js", "const EASY = ", "\n") + "\n" + cut("hud.js", "async function start(I) {", "\n  }\n") + "\n  }"
    easy = re.search(r"EASY = '(\w+)'", code)[1]
    assert effort(SHIPS[easy]) == min(effort(s) for s in SHIPS.values())
    assert 'style="filter:grayscale' in (ROOT / "static/v2/live.js").read_text(encoding="utf-8")  # how the strip marks a locked ship
    out = run_js("""
    const o=[];let L=[],on=true,sky=null;const strip={scrollIntoView(){o.push('sicht')}};
    const mk=(item,locked,now)=>({dataset:{item},classList:{contains:()=>!!now},querySelector:q=>q==='img[style]'&&locked?{}:null,click(){o.push('schiff '+item)}});
    const $=q=>q==='#room.on'?(on?{}:null):q==='#nav [data-v=system]'?{click(){o.push('system')}}:strip,document={querySelectorAll:()=>L};
    const C={goal:I=>o.push('ziel '+I.route),toast:x=>o.push('sagt '+x),t:k=>k};
    """ + code + """
    const real=setTimeout;globalThis.setTimeout=f=>real(f,0);
    (async()=>{L=[mk('',false,true),mk('mule_courier',true),mk('spark_drone',true)];await start({route:'/shipyard'});
    L=[mk('',false,true),mk('mule_courier',false),mk('spark_drone',true)];await start({route:'/shipyard?x=1'});
    L=[mk('',false,false),mk('mule_courier',false,true),mk('spark_drone',true)];await start({route:'/shipyard'});
    on=false;await start({route:'/shipyard'});await start({route:'/research'});await start({route:'/fleet',hint_key:'tipp'});console.log(JSON.stringify(o))})()""")
    assert out == ["ziel /shipyard", "schiff spark_drone", "sicht", "ziel /shipyard?x=1", "schiff mule_courier", "sicht", "ziel /shipyard", "ziel /shipyard", "ziel /research", "system", "sagt tipp"]


def test_back_key_closes_what_is_open_before_it_leaves_the_game():
    code = cut("hud.js", "const LAYERS = ", "document.addEventListener('click', () => setTimeout(trail, 0));")
    out = run_js("""
    let open=[],view='colony',pop,o=[];const stack=[null];let pos=0;
    const history={get state(){return stack[pos]},pushState(s){stack.length=++pos;stack.push(s)},go(n){pos+=n;queueMicrotask(()=>pop({state:stack[pos]}))}};
    const nav={click(){view='colony'}},$=q=>q==='#nav [data-v=colony]'?nav:null,addEventListener=(k,f)=>{if(k==='popstate')pop=f};
    class KeyboardEvent{constructor(k,x){this.key=x.key}}
    const document={querySelector:q=>open.includes(q)?{}:null,addEventListener(){},body:{get dataset(){return {v:open.includes('#deck:not([hidden])')?'hall':view}},dispatchEvent(e){if(e.key==='Escape')o.push('zu '+open.pop())}}};let C={};
    """ + code + """
    const back=async()=>{if(!pos){o.push('verlassen');return}pos--;pop({state:stack[pos]});await null},say=()=>o.push(pos);
    (async()=>{open=['#room.on','#sheet:not([hidden])'];trail();say();await back();await back();say();await back();
    view='system';trail();open=['#deck:not([hidden])'];trail();say();await back();o.push(view);await back();o.push(view);say();
    open=['#room.on'];trail();say();open=[];trail();await null;await null;trail();say();
    open=['body.ride'];const keep=document.body.dispatchEvent;document.body.dispatchEvent=()=>o.push('pause');trail();await back();trail();say();console.log(JSON.stringify(o))})()""")
    assert out == [2, "zu #sheet:not([hidden])", "zu #room.on", 0, "verlassen", 2, "zu #deck:not([hidden])", "system", "colony", 0, 1, 0, "pause", 1]


def test_back_key_leaves_the_game_after_a_reload_deep_inside():
    """Reloaded with two old entries below: each back press goes one step down and none of them is put back."""
    code = cut("hud.js", "const LAYERS = ", "document.addEventListener('click', () => setTimeout(trail, 0));")
    out = run_js("""
    let open=[],pop,o=[];const stack=[null,{gc:1},{gc:2}];let pos=2;
    const history={get state(){return stack[pos]},pushState(s){stack.length=++pos;stack.push(s)},go(n){pos+=n;queueMicrotask(()=>pop({state:stack[pos]}))}};
    const $=()=>null,addEventListener=(k,f)=>{if(k==='popstate')pop=f};class KeyboardEvent{constructor(k,x){this.key=x.key}}
    const document={querySelector:q=>open.includes(q)?{}:null,addEventListener(){},body:{dataset:{v:'colony'},dispatchEvent(){o.push('zu '+open.pop())}}};let C={};
    """ + code + """
    const back=async()=>{if(!pos){o.push('verlassen');return}pos--;pop({state:stack[pos]});await null;trail();trail()},say=()=>o.push(pos);
    (async()=>{trail();say();open=['#room.on'];trail();say();await back();say();await back();say();await back();say();await back();console.log(JSON.stringify(o))})()""")
    assert out == [2, 3, "zu #room.on", 2, 1, 0, "verlassen"]


def test_hall_opens_by_itself_when_the_network_is_back():
    code = cut("decks.js", "function again(key, arg, my) {", "\n}\n") + "\n}"
    out = run_js("""
    let run=5,then=null,busy=false,time=1e6;const o=[];Date.now=()=>time;const nav={onLine:false};Object.defineProperty(globalThis,'navigator',{value:nav,configurable:true});
    const document={body:{matches:()=>busy}},open=k=>o.push(k),addEventListener=(k,f)=>{then=f};
    """ + code + """
    again('auction',0,5);then();again('shop',0,5);run=6;then();again('pass',0,6);busy=true;then();busy=false;again('fame',0,6);time+=31000;then();then=null;nav.onLine=true;again('chat',0,6);o.push(then);console.log(JSON.stringify(o))""")
    assert out == ["auction", None]


def test_container_contents_are_shown_with_pictures():
    from game.v2_pages import _picture_drops

    data = {"loot_drops": [{"drops": [{"reward_key": "booster_build_5m", "icon": "x"}, {"reward_key": "container_rare"}, {"reward_key": "unknown"}, {}]}, {}]}
    _picture_drops(data)
    drops = data["loot_drops"][0]["drops"]
    assert [bool(d.get("image")) for d in drops] == [True, True, False, False]
    _picture_drops({})


def test_the_order_list_folds_on_phones_when_the_view_changes():
    """Open, it covered the planets of the next view; a level at the end of a long name must stay readable."""
    hud = cut("hud.js", "const slim = ", "\n") + "\n" + cut("hud.js", "function toggle(v)", "\n") + "\n" + cut("hud.js", "function fold()", "\n")
    script = "const C={hall:()=>false},KEY='k',saved=[],put=(k,v)=>saved.push(v);let inHall=false,wide=true;" + hud + """
const out={};globalThis.innerWidth=360;globalThis.innerHeight=640;toggle(true);fold();out.phone=wide;out.saved=saved.length;
innerWidth=844;innerHeight=390;toggle(true);fold();out.low=wide;
innerWidth=1280;innerHeight=800;toggle(true);fold();out.desk=wide;out.kept=saved;console.log(JSON.stringify(out))"""
    got = run_js(script)
    assert got == {"phone": False, "saved": 0, "low": False, "desk": True, "kept": ["1"]}
    assert "if (v !== G.view) Hud.fold();" in cut("live.js", "async function go(v)", "\n")
    css = css_text()
    assert re.search(r"#jobs\.open \[data-job\] span\{[^}]*white-space:normal", css)
    assert re.search(r"#deck \.bar h2\{flex:1 0[^}]*white-space:normal", css), "a long title takes two lines, it is not cut"
    assert "#deck .foot .go{flex:0 1 auto;max-width:100%;white-space:normal}" in css
    assert re.search(r"\.tag\.big:not\(\.node,\.cell\) span\{[^}]*white-space:normal", css), "a long name on the map wraps"
    assert "#deck .foot:has(.go~.go~.go) .go{flex:1 1 40%;" in css, "four buttons share two rows, the boards stay free"


def test_halls_leave_the_tabs_free_on_phones():
    """Sideways the star map uses the width and the building stage puts its tabs on the left; upright the map fits the free space."""
    halls, world, decks = (_read(f"{name}.js") for name in ("halls", "world", "decks"))
    assert "SX = flat() ? clamp(" in halls and "(it.x - cx) * SX" in halls
    assert "H.lid = up" in halls and "Halls.now?.lid" in world
    assert "' post'" in decks and "#deck .tabs.post{flex-direction:column" in _read("world.css")


def test_descriptions_explain_in_words_not_formulas():
    import json

    for name in ("de", "en", "es", "fr", "pl", "pt", "ru", "tr"):
        texts = json.loads((V2.parents[1] / "locales" / f"{name}.json").read_text(encoding="utf-8"))
        assert not [key for key, text in texts.items() if key.startswith("desc_") and ("^" in text or "∝" in text)], name


def test_small_windows_keep_labels_below_the_tabs():
    halls = _read("halls.js")
    assert "innerHeight <= 820" in halls and "H.lid = small ? space(" in halls
    assert "fit ? fit[0] + 30" in halls  # the building stage uses the measured free space


def test_a_crowded_label_takes_the_nearest_free_place_between_tabs_and_foot():
    out = run_js(cut("world.js", "  function berth(", "  let busy = 0; function dodge(") + """
    const W=360,clamp=(v,a,b)=>Math.min(b,Math.max(a,v)),l={w:196,h:24},o=[];let taken=[];
    o.push(berth(l,200,560,240,560,104));
    taken=[[131,537,58,26],[250,537,170,24]];const p=berth(l,250,540,240,560,104);
    o.push([p[1]>=240&&p[1]<=560,p[0]+98<=354,taken.every(q=>Math.abs(q[0]-p[0])>=(q[2]+196)/2-3||Math.abs(q[1]-p[1])>=(q[3]+24)/2-3)]);
    taken=[[180,400,360,400]];o.push(berth(l,250,540,240,560,104));console.log(JSON.stringify(o))""")
    assert out == [[200, 560], [True, True, True], None]
    halls = _read("halls.js")
    assert "H.floor = space(H.spec.key)[1]" in halls and "H.floor = low" in halls and "Halls.now?.floor" in _read("world.js")
    assert "Halls.form === 'w' ? 10 : 5" in _read("decks.js")  # the build order lies wide on a wide screen


def test_planet_event_choices_are_words_with_their_consequences():
    import json
    import re

    from game.planet_evolution.events import _OUTCOME_DEFAULTS
    from game.planet_evolution.impact import event_outcome_impact_rows

    seed = (V2.parents[1] / "migrations" / "017_planet_evolution_definitions_seed.sql").read_text(encoding="utf-8")
    choices = re.findall(r'\{"key":"([a-z_]+)","outcome":"([a-z_]+)"\}', seed)
    assert len(choices) > 15
    keys = {"pe_event_choice_" + key for key, _ in choices}
    for _, outcome in choices:
        for row in event_outcome_impact_rows(_OUTCOME_DEFAULTS.get(outcome), {}):
            keys |= {row["label_key"], row.get("target_label_key") or row["label_key"]}
    for name in ("de", "en", "es", "fr", "pl", "pt", "ru", "tr"):
        texts = json.loads((V2.parents[1] / "locales" / f"{name}.json").read_text(encoding="utf-8"))
        assert not keys - set(texts), name
    decks = _read("decks.js")
    assert "act(t('pe_event_choice_' + q.key, ''), P + 'events/resolve'" in decks
    assert "timer: ev.resolve_by" in decks


def test_order_button_says_when_every_slot_is_taken():
    live = _read("live.js")
    assert "slots()[unit ? key : it ? 'tech' : 'build']" in live
    assert "r.at_queue_max || jam ? 'v2_queue_full'" in live and "jam ? 'v2_queue_full' : RES" in live


def test_a_wrong_promo_code_is_called_invalid():
    live = _read("live.js")
    assert "['not_found', 'unavailable', 'max_redemptions', 'self_not_allowed'].map(k => ['promo_' + k, 'shop_promo_invalid'])" in live


def test_tree_labels_end_at_the_head_and_the_foot_on_phones():
    decks = _read("decks.js")
    assert "trim(v.tree && !v.skel)" in decks and "flight(null); trim();" in decks  # set by a tree, gone with the hall
    assert "style.clipPath = on && Halls.form !== 'w'" in decks


def test_the_archive_tab_asks_the_server_for_archived_messages():
    # only category=archive returns them; include_archived alone still lists the inbox
    decks = _read("decks.js")
    assert "D?.tab && D.tab !== 'all' && D.tab !== 'write' ? '&category=' + D.tab : ''" in decks
    assert "include_archived" not in decks
