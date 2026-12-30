"""GC-V2-WORLD-001: the colony stays light, starts early and is readable on phones."""

import gzip
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "static" / "v2"


def _js(name):
    return (V2 / f"{name}.js").read_text(encoding="utf-8")


def test_fixed_building_parts_are_drawn_as_shared_meshes():
    world = _js("world")
    apply = world[world.index("const apply = () =>"):][:1200]
    assert apply.index("bustle();") < apply.index("if (fresh) fuse(true);")
    assert "if (old) { cut(key);" in world, "a changed building must leave the shared meshes at once"
    assert "scope(Q.l && r.shadowMap.needsUpdate);" in world, "a shadow picture needs the buildings outside the view too"
    # The base height of each building travels with its points, otherwise the dust line would sit at the wrong height.
    assert "aO.z*32." in _js("core") and "color.a*32." in _js("grow") and "const BIAS = 32" in world and "e[13] / BIAS" in world


def test_distant_trees_use_the_coarse_model():
    world = _js("world")
    assert "mergeTree(kind, fine = true)" in world and "mergeTree(ti + 1, false)" in world


def test_the_models_are_requested_before_styles_and_scripts():
    html = (ROOT / "templates" / "v2_world.html").read_text(encoding="utf-8")
    assert html.index("GC_V2_EARLY") < html.index('rel="stylesheet"') < html.index("<script src=")
    line = next(row for row in html.splitlines() if "GC_V2_EARLY" in row)
    meshes = re.search(r"GC_V2_MESHES = \{\{(.*?)\}\|tojson", html).group(1)
    for name in ("city", "ships"):  # same address in both places, or the browser loads the file twice
        assert f'asset("v2/meshes/{name}.bin")' in line and f'asset("v2/meshes/{name}.bin")' in meshes
    assert "GC_V2_EARLY" in _js("mesh")


def test_portrait_has_its_own_camera_and_signs_keep_apart():
    world = _js("world")
    assert "? TALL : WIDE" in world and "typeof Halls !== 'undefined'" in world and "WIDE = CAM.colony.home" in world
    assert "colony: { home: [0, 11, -6, 96, 0, 1.33]" in world, "landscape and desktop keep their view"
    assert "!Halls.now?.grid" in world
    assert "#labels.close .tag[data-b] span{" in (V2 / "world.css").read_text(encoding="utf-8")


def test_the_page_knows_the_names_of_expedition_events():
    from game.v2_world import _TEXT_PREFIXES

    assert "expedition_event_" in _TEXT_PREFIXES


# ---------- The real functions of world.js and mesh.js run in node with small data ----------
def _between(source, start, end):
    assert source.count(start) == 1, start
    tail = source.split(start, 1)[1]
    assert end in tail, end
    return start + tail.split(end, 1)[0]


def _run(code):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    head = f"const T=require({json.dumps(str(ROOT / 'static/vendor/three-0.147.0.min.js'))});" + re.search(r"^const mix = .*$", _js("core"), re.M).group(0)
    out = subprocess.run([node, "-"], input=head + "\n" + code, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _town():
    """Three buildings with two materials; seen() lists every triangle on screen with place and normal, should() what the buildings look like."""
    world = _js("world")
    step = _between(world, "if (c.loose && !trans", "\n")
    return """
const PLACE={a:[-60,0],b:[0,-10],c:[60,5]},col={s:new T.Scene(),b:{},one:new Map(),jobs:[],loose:false},cam=new T.PerspectiveCamera(40,1,.5,2600),Q={l:1},r={shadowMap:{needsUpdate:false}},trans=null;
const M=[new T.MeshStandardMaterial(),new T.MeshStandardMaterial()];
function part(w,h,m){const g=new T.BoxGeometry(w,h,3),n=g.attributes.normal;g.setAttribute('normal',new T.BufferAttribute(Int8Array.from({length:n.count*4},(_,i)=>i%4<3?n.array[(i>>2)*3+i%4]*127:0),4,true));
 g.setAttribute('aO',new T.BufferAttribute(new Uint8Array(n.count*4).fill(200),4,true));const o=new T.Mesh(g,M[m]);o.castShadow=true;o.position.set(1,h/2,2);o.rotation.y=.4;return o}
function house(k,size){if(col.b[k])col.s.remove(col.b[k].g);const g=new T.Group();g.position.set(PLACE[k][0],k==='c'?4:0,PLACE[k][1]);g.rotation.y=.7;g.add(part(size,5,0),part(size+1,2,1),part(2,size,0));col.s.add(g);col.b[k]={g,a:[],hit:null,pop:0,ball:new T.Sphere(g.position.clone(),9)}}
""" + _between(world, "  const BIAS = 32;", "  const cage = key =>") + """
const frame=()=>{const c=col;""" + step + """};
const v=new T.Vector3(),tri=(m,ids)=>{const P=m.geometry.attributes.position,N=m.geometry.attributes.normal,w=N.itemSize,L=ids.map(i=>{v.fromBufferAttribute(P,i).applyMatrix4(m.matrixWorld);const p=v.toArray().map(e=>e.toFixed(1));v.set(N.array[i*w],N.array[i*w+1],N.array[i*w+2]).transformDirection(m.matrixWorld);return p.concat(v.toArray().map(e=>Math.round(e*10)/10+0)).join()});return L.join('|')};
const tris=(m,a,z)=>{const I=m.geometry.index.array,L=[];for(let i=a;i<z;i+=3)L.push(tri(m,[I[i],I[i+1],I[i+2]]));return L};
function seen(){col.s.updateMatrixWorld(true);const L=[];col.s.traverse(m=>{if(!m.isMesh||!m.visible)return;const g=m.geometry,D=g.drawRange,end=Math.min(g.index.count,D.start+D.count);if(Array.isArray(m.material))for(const e of g.groups)L.push(...tris(m,Math.max(e.start,D.start),Math.min(e.start+e.count,end)));else L.push(...tris(m,D.start,end))});return L.sort()}
function should(only){col.s.updateMatrixWorld(true);const L=[];for(const k in col.b)if(!only||only.includes(k))for(const m of col.b[k].g.children)L.push(...tris(m,0,m.geometry.index.count));return L.sort()}
const same=(a,b)=>a.length===b.length&&a.every((e,i)=>e===b[i]),calls=()=>{let n=0;col.s.traverse(m=>{if(m.isMesh&&m.visible)n+=Array.isArray(m.material)?m.geometry.groups.length:1});return n},wide=()=>{cam.position.set(0,40,190);cam.lookAt(0,0,0)};
for(const k in PLACE)house(k,4);
"""


def test_shared_meshes_show_exactly_the_buildings():
    got = _run(_town() + """
fuse(true);const n=calls(),ok=same(seen(),should()),low=[...col.one.values()].map(f=>{const A=f.o.geometry.attributes.aO.array,p=f.part[2],i=f.o.geometry.index.array[p.from];return [A[2],A[i*4+2],A[i*4]]});
console.log(JSON.stringify({n,ok,total:should().length,low}))""")
    assert got["total"] == 108 and got["n"] == 2 and got["ok"], got
    assert got["low"] == [[20, 52, 200], [8, 40, 200]], "the height of each part (of 32) travels in its points, the rest stays"


def test_an_upgrade_swaps_the_building_at_once_and_joins_it_again():
    got = _run(_town() + """
fuse(true);wide();const before=should(['b']);cut('b');house('b',6);col.b.b.pop=.6;const now=same(seen(),should()),all=should(),old=seen().filter(e=>before.includes(e)&&!all.includes(e)).length;
for(let i=0;i<4;i++)frame();const moving=[same(seen(),should()),col.loose];col.b.b.pop=0;const steps=[];for(let i=0;i<6;i++){frame();steps.push(same(seen(),should()))}
console.log(JSON.stringify({now,old,moving,steps,calls:calls(),loose:col.loose,meshes:col.one.size,gone:[...col.one.values()].flatMap(f=>f.part).filter(p=>p.gone).length}))""")
    assert got["now"] and got["old"] == 0, "the old building must be gone in the same picture"
    assert got["moving"] == [True, True], "while it moves it stays on its own"
    assert all(got["steps"]), "no picture in between may miss or double a part"
    assert (got["calls"], got["loose"], got["meshes"], got["gone"]) == (2, False, 2, 0), got


def test_only_the_visible_part_is_drawn_but_shadows_know_all():
    got = _run(_town() + """
fuse(true);cam.position.set(-60,5,40);cam.lookAt(-60,0,0);scope(false);const near=same(seen(),should(['a']));scope(true);const all=same(seen(),should());
cam.lookAt(-60,0,900);scope(false);console.log(JSON.stringify({near,all,away:seen().length}))""")
    assert got == {"near": True, "all": True, "away": 0}


def _signs(size, dist=None):
    """All building signs of a colony with the real camera, places and sign code."""
    world = _js("world")
    w, h = size
    cam = _between(world, "const narrow = clamp(", "\n") + _between(world, "cam.lookAt(x, y, z);", " cam.clearViewOffset();")
    return f"let W={w},H={h};" + _between(_js("models"), "const PLACE = {", "\n};") + "\n};\n" + """
const cam=new T.PerspectiveCamera(W/H<.8?52:40,W/H,.5,2600),V=new T.Vector3(),ray3=new T.Vector3(),labels=new Map(),sy={},orb={},air=new Map(),Halls={now:null},Dig={},col={b:{},levAway:true},view='colony',fight=false;let focus=null,CLOCK=1000;
Object.defineProperty(globalThis,'performance',{value:{now:()=>CLOCK}});
const home=""" + re.search(r"colony: \{ home: (\[.*?\])", world).group(1) + """,CAM={colony:{home,cur:home.slice(),to:home.slice()}};
const list=(...a)=>{const s=new Set(a);return {contains:k=>s.has(k),add:k=>s.add(k),toggle:(k,v)=>v?s.add(k):s.delete(k)}};
const rect=(left,top,width,height)=>({left,top,width,height,right:left+width,bottom:top+height}),HUD={worlds:rect(8,100,46,208),top:rect(0,0,W,62),jobs:rect(W-138,112,130,44),nav:rect(62,H-98,266,66)},pad={classList:list()};
globalThis.document={getElementById:k=>k==='labels'?pad:HUD[k]?{getBoundingClientRect:()=>HUD[k],offsetWidth:HUD[k].width}:null};
const named=()=>pad.classList.contains('close');
for(const k in PLACE){const top=18,p=PLACE[k];col.b[k]={g:{position:new T.Vector3(p[0],0,p[1])},top};const c=list('tag');labels.set('b'+k,{t:'b',k,view:'colony',el:{style:{},dataset:{},querySelector:()=>({offsetWidth:38}),classList:c,className:'tag',get offsetWidth(){return 'bare' in this.dataset?38:c.contains('aim')?190:named()?170:38},offsetHeight:30}})}
""" + _between(world, "  const WIDE = CAM.colony.home", "\n  function stand()") + "\n" + _between(world, "  function stand()", "\n") + "\n" + _between(world, "  let tick = 0, ease = 1", "  const full = () =>") + """
function look(){const c=CAM.colony;""" + cam + """cam.updateMatrixWorld()}
stand();CAM.colony.cur=CAM.colony.home.slice();if(DIST)CAM.colony.cur[3]=DIST;
const run=ms=>{look();CLOCK+=ms;paintLabels()},spot=l=>{const m=l.el.style.transform.match(/translate\\(([-\\d.]+)px,([-\\d.]+)px\\)$/);return [+m[1],+m[2]]},house=l=>{const p=col.b[l.k].g.position,q=new T.Vector3(p.x,p.y+19.6,p.z).project(cam);return [(q.x*.5+.5)*W,(.5-q.y*.5)*H]};
const shown=()=>[...labels.values()].filter(l=>l.el.style.visibility==='visible').map(l=>({k:l.k,at:spot(l),w:l.w,h:l.h,home:house(l)}));
const box=(q)=>[q.left+q.width/2,q.top+q.height/2,q.width,q.height],cross=(a,b,g=0)=>Math.abs(a[0]-b[0])<(a[2]+b[2])/2+g&&Math.abs(a[1]-b[1])<(a[3]+b[3])/2+g;
function check(){const L=shown(),R=L.map(e=>[...e.at,e.w,e.h]);let near=0,under=0,out=0;R.forEach((q,i)=>{for(let j=0;j<i;j++)near+=cross(q,R[j],5.8);for(const k in HUD)under+=cross(q,box(HUD[k]));out+=q[0]-q[2]/2<0||q[0]+q[2]/2>W});return {n:L.length,near,under,out,up:Math.max(...L.map(e=>Math.abs(e.at[1]-e.home[1]))),side:Math.max(...L.map(e=>Math.abs(e.at[0]-e.home[0])-e.w/2))}}
""".replace("DIST", str(dist or 0))


@pytest.mark.parametrize("size", [(360, 700), (390, 664), (430, 932)])
def test_portrait_camera_shows_the_colony_large_and_apart(size):
    got = _run(_signs(size) + """
const see=()=>{run(16);const L=[...labels.values()].map(house).filter(e=>e[0]>0&&e[0]<W&&e[1]>62&&e[1]<H-98),y=L.map(e=>e[1]);return [L.length,(Math.max(...y)-Math.min(...y))/H,Math.min(...y)/H]};
const own=see();CAM.colony.cur=WIDE.slice();console.log(JSON.stringify([own,see()]))""")
    (n, high, top), (flat_n, flat_high, _) = got
    assert n >= 9 and n >= flat_n, "at least as many buildings in the picture as with the view for wide screens"
    assert high > flat_high * 1.2, "seen flat, all buildings stand in one narrow stripe"
    assert top < 0.42, "the colony must not sit in the lower half only"


@pytest.mark.parametrize("dist", [None, 62])
@pytest.mark.parametrize("size", [(360, 700), (390, 664), (430, 932)])
def test_portrait_signs_keep_apart_and_near_their_building(size, dist):
    got = _run(_signs(size, dist) + "for(let i=0;i<90;i++)run(16);console.log(JSON.stringify({...check(),close:named()}))")
    assert got["n"] >= (4 if dist else 9), "hiding everything is no answer"
    assert got["near"] == got["under"] == got["out"] == 0, got
    assert got["up"] <= 56.1 and got["side"] <= 56.1, got
    assert got["close"] is bool(dist), "names stand there when the camera is near"


@pytest.mark.parametrize("ms", [8, 16, 33])
def test_portrait_signs_glide_and_arrive(ms):
    got = _run(_signs((390, 664)) + """
const MS=%d;for(let i=0;i<60;i++)run(MS);let jump=0,was=new Map();for(let t=0;t<6000;t+=MS){CAM.colony.cur[0]=30*Math.sin(t/800);run(MS);const now=new Map(shown().map(e=>[e.k,[e.at[0]-e.home[0],e.at[1]-e.home[1]]]));for(const [k,p] of now)if(was.has(k)){const q=was.get(k);jump=Math.max(jump,Math.hypot(p[0]-q[0],p[1]-q[1]))}was=now}
for(let t=0;t<1500;t+=MS)run(MS);const a=shown();run(MS);const rest=Math.max(...shown().map((e,i)=>Math.hypot(e.at[0]-a[i].at[0],e.at[1]-a[i].at[1])));
let late=0;for(const l of labels.values())if(l.spot)late=Math.max(late,Math.hypot(l.dx-l.spot[0],l.dy-l.spot[1]));console.log(JSON.stringify({jump,rest,late}))""" % ms)
    assert got["jump"] < 48 * (1 - 2.718 ** (-ms / 120)) * 1.6 + 3, got
    assert got["rest"] < 0.2 and got["late"] < 0.1, "no sign may trail behind for good"


# One sign over a building at 200/300, with whatever else is in the way: [x, y, width, height]
ONE = """
run(16);const l=labels.get('bmetal_mine');let now=5000;const el=l.el;function put(wall,panel,trip=false,ms=16){now+=ms;taken.length=0;row.length=0;hud.length=0;rail=null;taken.push(...wall);hud.push(...panel);row.push({l,x:200,y:300,z:0,aim:false});stack(now,.13,trip);return el.style.visibility==='visible'}
const fresh=()=>{el.style.visibility='hidden';l.spot=null;l.gone=undefined},ALL=[[200,300,4000,4000]];
"""


def test_a_sign_keeps_its_place_until_another_is_clearly_better():
    got = _run(_signs((390, 664)) + ONE + """
const wall=[[200,300,38,10]];fresh();put(wall,[]);const best=l.spot,also=SPOTS.filter(e=>e!==best&&e[2]<best[2]+10&&Math.abs(e[1])>=26),far=SPOTS.filter(e=>e[2]>best[2]+10&&Math.abs(e[1])>=26);
const stay=also.map(e=>{l.spot=e;put(wall,[]);return l.spot===e}),go=far.map(e=>{l.spot=e;put(wall,[]);return l.spot===best});
fresh();put([],[]);l.spot=SPOTS.find(e=>e[0]===0&&e[1]===-48);const tight=[[200,1272,4000,2000]],held=[];for(let i=0;i<60;i++)held.push(put(tight,[]));console.log(JSON.stringify({stay,go,held:held.every(Boolean)}))""")
    assert got["stay"] and all(got["stay"]), "small gains are not worth a move"
    assert got["go"] and all(got["go"]), "a clearly better place is taken"
    assert got["held"], "who stands there already may stand a little closer, or it blinks at the border"


def test_signs_do_not_blink():
    got = _run(_signs((390, 664)) + ONE + """
const until=(want,wall,panel,trip)=>{let t=0;while(t<3000){const v=put(wall,panel,trip,10);t+=10;if(v===want)return t}return -1};
fresh();put(ALL,[]);const shows=until(true,[],[]),holds=until(false,ALL,[]);put(ALL,[]);const back=until(true,[],[],true);const under=until(false,[],ALL);
fresh();put([],[]);for(let i=0;i<80;i++)put([],[],false,10);const old=until(false,ALL,[]);console.log(JSON.stringify({shows,holds,back,under,old}))""")
    assert 250 <= got["shows"] <= 270, "a free place must last a moment before the sign comes"
    assert 480 <= got["holds"] <= 510, "a sign that just came stays readable"
    assert got["old"] == 10, "a sign that stood long enough makes room at once"
    assert got["back"] == 10, "no waiting after a camera ride"
    assert got["under"] == 10, "never hold a sign under a panel"


def test_all_signs_are_back_at_once_after_closing_a_building():
    got = _run(_signs((390, 664)) + """
for(let i=0;i<60;i++)run(16);const all=shown().length;focus='academy';for(let i=0;i<60;i++)run(16);const none=shown().length;focus=null;CAM.colony.cur[0]+=40;CAM.colony.cur[3]=60;run(16);const ride=trip;
CAM.colony.cur=CAM.colony.home.slice();CAM.colony.cur[0]+=.2;run(16);const back=shown().length;for(let i=0;i<60;i++){CAM.colony.cur=CAM.colony.home.slice();run(16)}console.log(JSON.stringify({all,none,back,ride,rest:trip}))""")
    assert got["none"] == 0 and got["back"] >= got["all"] >= 9, got
    assert got["ride"] is True, "on the way back no sign has to wait"
    assert got["rest"] is False, "the ride ends when the camera stands"


@pytest.mark.parametrize("size", [(360, 700), (390, 664)])
def test_near_signs_without_room_for_the_name_show_the_level(size):
    got = _run(_signs(size, 62) + """
for(let i=0;i<60;i++)run(16);const L=[...labels.values()].filter(l=>l.el.style.visibility==='visible'),bare=L.filter(l=>'bare' in l.el.dataset);
const widths=L.map(l=>[l.w,'bare' in l.el.dataset?38:170]);CAM.colony.cur=CAM.colony.home.slice();run(16);const away=shown().map(e=>e.w);
console.log(JSON.stringify({n:L.length,bare:bare.length,widths,away,left:[...labels.values()].filter(l=>'bare' in l.el.dataset).length}))""")
    assert 0 < got["bare"] < got["n"], "names where they fit, else the level"
    assert all(a == b for a, b in got["widths"]), "the place is worked out for the width on screen"
    assert set(got["away"]) == {38}, "measured anew without the names"
    assert got["left"] == 0, "away from the houses there is nothing to shorten"
    assert '#labels.close .tag[data-b][data-bare] span{max-width:0;padding:0}' in (V2 / "world.css").read_text(encoding="utf-8")


def test_desktop_signs_sit_exactly_on_their_buildings():
    got = _run(_signs((1280, 800)) + """
run(16);const a=CAM.colony.cur.join(),L=shown(),off=Math.max(...L.map(e=>Math.hypot(e.at[0]-e.home[0],e.at[1]-e.home[1])));CAM.colony.cur[3]=60;run(16);console.log(JSON.stringify({a,n:L.length,off,close:named()}))""")
    assert got["a"] == "0,11,-6,96,0,1.33" and got["n"] > 12 and got["off"] < 0.2 and got["close"] is False


@pytest.mark.parametrize("size", [(844, 390), (667, 375)])
def test_landscape_phones_keep_their_view_but_signs_keep_apart(size):
    got = _run(_signs(size) + "for(let i=0;i<90;i++)run(16);const c=check(),a=shown();for(let i=0;i<30;i++)run(16);const b=shown();console.log(JSON.stringify({...c,cam:CAM.colony.cur.join(),still:Math.max(...b.map((e,i)=>Math.hypot(e.at[0]-a[i].at[0],e.at[1]-a[i].at[1])))}))")
    assert got["cam"] == "0,11,-6,96,0,1.33"
    assert got["n"] >= 13 and got["near"] == got["under"] == got["out"] == 0, got
    assert got["up"] <= 56.1 and got["side"] <= 56.1 and got["still"] < 0.2, got


FINGER = """
const on={},hear=(k,f)=>{(on[k]??=[]).push(f)},own={},later=[],opened=[],picked=[];globalThis.addEventListener=hear;globalThis.setTimeout=f=>later.push(f);globalThis.location??={search:''};
const el={addEventListener:(k,f)=>{(own[k]??=[]).push(f)},setPointerCapture(id){held.set(id,el)},getBoundingClientRect:()=>({left:0,top:0,x:0,y:0,width:400,height:600})},held=new Map();
const sign=name=>({name,isConnected:true,contains(e){return e===this},closest(){return this},click(){opened.push(name)}}),A=sign('a'),B=sign('b');
let view='VIEW',focus=null,fight=false,W=400,H=600,hov=null;const Halls={TY:0,now:{spec:{scene:'star'},at:{}},pct:()=>[0,0]},cb={pick:()=>picked.push(1),move(){}},SC={colony:{traverseVisible(){}},hall:{traverseVisible(){}}},ray={setFromCamera(){},intersectObjects:()=>[]},cam={},hover=()=>{};
const cam0=()=>({home:[0,0,0,100,0,1],to:[0,0,0,100,0,1],cur:[0,0,0,100,0,1],pan:[50,50],az:1,pol:[0,2],min:10,max:300}),CAM={colony:cam0(),hall:cam0()},V=new T.Vector3();
INPUT
input(el);let now=1000;
const fire=(k,id,target,x,y,more={})=>{now+=16;const t=held.get(id)||target;let stop=false;const e={pointerId:id,isPrimary:id===1,pointerType:TYPE,buttons:k==='pointerup'?0:1,button:0,clientX:x,clientY:y,timeStamp:now,target:t,isTrusted:true,detail:1,preventDefault(){},stopImmediatePropagation(){stop=true},...more};
const mine=t===el?own[k]||[]:[];for(const f of k==='pointerdown'?[...(on[k]||[]),...mine]:[...mine,...(on[k]||[])]){if(stop)break;f(e)}if(k==='pointerup')held.delete(id);return !stop};
const click=t=>{if(fire('click',1,t,0,0)&&t!==el)opened.push(t.name)},rest=()=>{for(const f of later.splice(0))f()},eye=()=>CAM[view].to.map(v=>+v.toFixed(3)).join();
"""


def _finger(view="colony", kind="touch"):
    world = _js("world")
    code = "const lim = " + _between(world, "  const lim = ", "\n  function hover(p)")[len("  const lim = "):]
    return FINGER.replace("VIEW", view).replace("INPUT", code).replace("TYPE", json.dumps(kind))


@pytest.mark.parametrize("kind", ["touch", "mouse"])
@pytest.mark.parametrize("view", ["colony", "hall"])
def test_a_swipe_from_a_sign_moves_the_view_like_one_from_free_ground(view, kind):
    got = _run(_finger(view, kind) + """
const start=CAM[view].to.slice(),swipe=(t,clicked)=>{CAM[view].to=start.slice();fire('pointerdown',1,t,200,300);for(let i=1;i<=20;i++)fire('pointermove',1,t,200-i*6,300-i*2);const at=eye();for(let i=19;i>=0;i--)fire('pointermove',1,t,200-i*6,300-i*2);fire('pointerup',1,t,200,300);click(clicked);rest();return at};
const free=swipe(el,el),from=swipe(A,A),still=start.map(v=>+v.toFixed(3)).join();console.log(JSON.stringify({free:free.split(',').map(Number),sign:from.split(',').map(Number),still,opened,picked}))""")
    assert got["opened"] == got["picked"] == [], "a swipe opens nothing, even if it ends where it began"
    span = max(abs(a - b) for a, b in zip(got["free"], map(float, got["still"].split(","))))
    assert span > 0.1 and max(abs(a - b) for a, b in zip(got["free"], got["sign"])) < span * 0.12, got


@pytest.mark.parametrize(("first", "second"), [("A", "B"), ("A", "el"), ("el", "A")])
def test_two_fingers_zoom_even_when_they_rest_on_signs(first, second):
    got = _run(_finger() + """
fire('pointerdown',1,%s,150,300);fire('pointerdown',2,%s,250,300);for(let i=1;i<=10;i++){fire('pointermove',1,%s,150-i*4,300);fire('pointermove',2,%s,250+i*4,300)}fire('pointerup',2,%s,290,300);fire('pointerup',1,%s,110,300);click(A);rest();console.log(JSON.stringify([CAM.colony.to[3],opened,picked]))""" % (first, second, first, second, second, first))
    assert got[0] < 80 and got[1] == got[2] == [], got


@pytest.mark.parametrize(
    ("moved", "held", "click", "want"),
    [(0, 90, "el", ["a"]), (0, 90, None, ["a"]), (0, 90, "A", ["a"]), (0, 90, "B", ["a"]), (8, 90, "A", ["a"]), (30, 90, None, []), (30, 90, "A", []), (0, 900, None, [])],
)
def test_the_sign_under_the_finger_counts_while_the_camera_glides(moved, held, click, want):
    got = _run(_finger() + """
fire('pointerdown',1,A,50,50);if(%d)fire('pointermove',1,A,50+%d,50);now+=%d;fire('pointerup',1,A,50+%d,50);const c=%s;if(c)click(c);rest();fire('pointerdown',1,B,60,60);fire('pointerup',1,B,60,60);click(B);rest();console.log(JSON.stringify([opened,picked]))""" % (moved, moved, held, moved, click or "null"))
    assert got == [want + ["b"], []], "and the next tap works again"


@pytest.mark.parametrize("size", [(360, 700), (390, 664), (844, 390), (1280, 800)])
def test_the_goal_sign_is_always_whole(size):
    got = _run(_signs(size) + """
const out=[];for(const k of ['solar_plant','radar_array','command_center']){const l=labels.get('b'+k);l.el.classList.add('aim');l.el.className='tag aim';for(let i=0;i<60;i++)run(16);const e=shown().find(e=>e.k===k);out.push(e?[e.at[0]-e.w/2,W-e.at[0]-e.w/2,e.at[1]-15,H-e.at[1]-15]:null);l.el.classList.toggle('aim',false);l.el.className='tag'}console.log(JSON.stringify(out))""")
    for edges in got:
        assert edges and min(edges) >= 11.9, "the frame around the sign needs 9 px"


def _loads(early, answers):
    code = _between(_js("mesh"), "  async function load(url, fits) {", "\n  function build(L)")
    return _run("""
const zlib=require('zlib'),pack=()=>new Response(zlib.gzipSync(Buffer.from([2,0,0,0,123,125]))),A={ok:pack,busy:()=>new Response('x',{status:503}),lost:()=>null,none:()=>new Response('x',{status:404})};
globalThis.window={DecompressionStream,GC_V2_EARLY:{}};const lib={};let n=0,slept=[];const later=globalThis.setTimeout;globalThis.setTimeout=(f,ms)=>{slept.push(ms);return later(f,0)};console.warn=()=>{};
const E=%s,L=%s;if(E)window.GC_V2_EARLY.u=Promise.resolve(A[E]());globalThis.fetch=async()=>{n++;const k=L.shift();if(k==='lost')throw Error('net');return A[k]()};
%s
(async()=>{const ok=await load('u');console.log(JSON.stringify([ok,n,slept.length]))})()""" % (json.dumps(early), json.dumps(answers), code))


@pytest.mark.parametrize(
    ("early", "answers", "want"),
    [
        ("ok", [], [True, 0, 0]),
        ("lost", ["ok"], [True, 1, 0]),
        ("busy", ["ok"], [True, 1, 1]),
        ("busy", ["busy", "ok"], [False, 1, 1]),
        ("lost", ["busy", "ok"], [False, 1, 0]),
        (None, ["ok"], [True, 1, 0]),
        (None, ["busy", "ok"], [True, 2, 1]),
        (None, ["busy", "busy", "ok"], [False, 2, 1]),
        (None, ["none", "ok"], [False, 1, 0]),
    ],
)
def test_models_are_asked_for_a_second_time_but_never_more(early, answers, want):
    assert _loads(early, answers) == want


def test_every_start_pack_is_loaded_even_when_the_page_loops_over_them():
    """live.js calls map(Mesh.load): the second argument is then a number, not a check. City, ships and deck must all arrive."""
    assert ".map(Mesh.load)" in _js("live")
    got = _living("""const L=['city','deck','ships'].map(k=>'static/v2/meshes/'+k+'.bin');console.log(JSON.stringify([await Promise.all(L.map(Mesh.load)),['falcon_interceptor','ironclad_frigate','metal_mine'].map(Mesh.has)]))""")
    assert got == [[True, True, True], [True, True, True]]


# ---------- Titan flight: only the picture and the input live in ride.js, the server decides ----------
def _config(boss="ancient_leviathan", mission="convoy", seed=77):
    from game import titan_missions as tm

    return tm.build_config(boss, mission, 1, {**{k: 0 for k in tm.TRACKS}, "mods": {}}, seed=seed)


FLIGHT = """
const TitanSim=require(process.cwd()+'/static/v2/titansim.js'),CONFIG=%s,keys=new Set(),STEP=.05,told=[];let saves=[];const save=()=>saves.push([R.sim.t,R.sim.hits]),hint=k=>told.push(k),event=()=>{},finish=()=>{};
let R={sim:new TitanSim.Sim(CONFIG),log:[],want:{x:0,y:0},btn:{dash:0,power:0},px:null,py:null,pb:null,by:'touch'};
%s
function pilot(){const s=R.sim,f=s.foes.find(f=>f.hp>0&&!s.c.kinds[f.k].rock);R.want.x=f?clamp(f.x/10+Math.sin(s.t/9)*22.37,-240,240):0;R.want.y=f?clamp(f.y/10+Math.cos(s.t/7)*17.21,-130,130):0;if(s.t%%70===3)R.btn.dash=6;if(s.en>=1000)R.btn.power=6}
"""


OWNER = "globalThis.document={getElementById:()=>({textContent:JSON.stringify({player_id:NR})})};"


def _flight(config):
    return FLIGHT % (json.dumps(config), _between(_js("ride"), "  function step() {", "\n  function tick("))


@pytest.mark.parametrize(("boss", "mission"), [("ancient_leviathan", "convoy"), ("planet_eater", "nest"), ("rogue_ai_nexus", "nest"), ("void_titan", "rift")])
def test_the_server_gets_exactly_the_flight_the_player_saw(boss, mission):
    from game import titan_missions as tm
    from game.titan_sim import replay

    config = _config(boss, mission)
    got = _run(_flight(config) + "while(!R.sim.over){pilot();step()}console.log(JSON.stringify({log:R.log,own:R.sim.result(),again:TitanSim.replay(CONFIG,R.log)}))")
    assert got["own"] == got["again"] == replay(config, tm.clean_log(got["log"]))
    verdict = tm.judge({"config": json.dumps(config), "started_at": 0}, tm.clean_log(got["log"]), now=got["own"]["t"] / 20 + 3)
    assert verdict["ok"] and verdict["grade"] in "SAB", verdict["grade"]


@pytest.mark.parametrize("cut", [1, 333, 901])
def test_a_flight_goes_on_after_a_reload_as_if_nothing_happened(cut):
    ride = _js("ride")
    again = "let x = 0, y = 0, k = 0, i = 0;" + _between(ride, "let x = 0, y = 0, k = 0, i = 0;", " r.ox = m.x;")[len("let x = 0, y = 0, k = 0, i = 0;"):]
    got = _run(_flight(_config()) + """
while(R.sim.t<CUT){pilot();step()}const s=JSON.parse(JSON.stringify({log:R.log,t:R.sim.t}));while(!R.sim.over){pilot();step()}const whole=R.sim.result();
R={sim:new TitanSim.Sim(CONFIG),log:[],want:{x:0,y:0},btn:{dash:0,power:0},px:null,py:null,pb:null,by:'touch'};{const r=R,m=r.sim,L=s.log;AGAIN}
const at=R.sim.t;while(!R.sim.over){pilot();step()}console.log(JSON.stringify({at,same:JSON.stringify(R.sim.result())===JSON.stringify(whole),honest:JSON.stringify(TitanSim.replay(CONFIG,R.log))===JSON.stringify(whole)}))""".replace("CUT", str(cut)).replace("AGAIN", again))
    assert got["at"] == cut and got["honest"]
    # A pressed button is the only thing the pause forgets, so the same pilot flies the same run
    assert got["same"]


@pytest.mark.parametrize(
    ("answers", "ok", "calls", "kept"),
    [
        (["ok"], True, 1, False),
        (["login"], False, 1, True),
        (["lost", "ok"], True, 2, False),
        (["hang", "busy", "ok"], True, 3, False),
        (["lost", "hang", "lost"], False, 3, True),
        (["gone"], False, 1, True),
        (["late"], False, 1, False),
    ],
)
def test_a_result_is_kept_until_the_server_has_it(answers, ok, calls, kept):
    ride = _js("ride")
    got = _run("""
const real=globalThis.setTimeout;globalThis.setTimeout=(f,ms,...a)=>real(f,ms>5000?30:0,...a);const mem={};globalThis.window={localStorage:{getItem:k=>mem[k]??null,setItem:(k,v)=>{mem[k]=v},removeItem:k=>{delete mem[k]}}};
const A=%s;let n=0;const C={api:()=>{const k=A[n++];return k==='hang'?new Promise(()=>{}):Promise.resolve({ok:{ok:true},lost:{ok:false,reason:'v2_offline'},busy:{ok:false,error:'titan_busy'},gone:{ok:false,error:'titan_run_gone'},login:{ok:false},late:{ok:false,error:'titan_too_fast'}}[k])}};
%s
%s
keep('localStorage',BOX,{id:'a',log:[1,0,0,0]});(async()=>{const a=await post('a',[1,0,0,0]);console.log(JSON.stringify([a.ok,n,!!had('localStorage',BOX)]))})()""" % (json.dumps(answers), OWNER.replace("NR", "2") + _between(ride, "  const owner = ", "\n"), _between(ride, "  const again3 = ", "\n  async function send()")))
    assert got == [ok, calls, kept]


def test_only_beasts_roll_and_a_calm_titan_stands_still():
    ride, titans = _js("ride"), _js("titans")
    assert "r.key === 'rogue_ai_nexus' ? whirl : 0" in ride and "r.lean ? po.dash * .5 * r.turn : whirl" in ride
    assert "pose = u.pose = { vx: 0, vy: 0, dash: 0, fire: 0, cut: 0, pow: 0, spin: 0 }" in titans
    assert "if (arena) { late = s; return; }" in _js("world"), "a redraw of the page must not take the view away from a flight"


def test_the_flight_help_exists_in_every_language():
    seen = {}
    for path in sorted((ROOT / "locales").glob("??.json")):
        text = json.loads(path.read_text(encoding="utf-8"))
        for key in ("dash_touch", "power_touch", "dash_mouse", "power_mouse"):
            seen.setdefault(key, []).append(text[f"titan_tip_{key}"])
    assert all(len(v) == len(set(v)) == 8 for v in seen.values()), seen


@pytest.mark.parametrize("kind", ["sessionStorage", "localStorage"])
def test_a_saved_flight_belongs_to_one_player(kind):
    """Someone else on the same browser neither sees, sends nor deletes it; the old key without an owner is ignored."""
    ride = _js("ride")
    got = _run("""
const mem={sessionStorage:{},localStorage:{}},store=m=>({getItem:k=>m[k]??null,setItem:(k,v)=>{m[k]=v},removeItem:k=>{delete m[k]}});globalThis.window={sessionStorage:store(mem.sessionStorage),localStorage:store(mem.localStorage)};
const KIND=%s,FLIGHT={a:{run_id:'x'},id:'x',log:[1,0,0,0],t:9,at:Date.now()};mem[KIND].gc_v2_ride=JSON.stringify(FLIGHT);
const page=nr=>{globalThis.document={getElementById:()=>({textContent:JSON.stringify({player_id:nr})})};const calls=[],R=null,last=null,$=()=>({classList:{contains:()=>true}}),t=k=>k,Decks={open:async()=>calls.push('hangar')},C={api:async(u,b)=>{calls.push(b.run_id);return {ok:true,points:1,grade:'A'}},toast(){},took(){},busy(){}},supply=async()=>{calls.push('flight');throw 0};
%s
%s
%s
return {calls,revive,put:()=>keep(KIND,BOX,FLIGHT),kept:()=>!!had(KIND,BOX)}};
(async()=>{const two=page(2);await two.revive();const old=two.calls.length;two.put();const three=page(3);await three.revive();const none=page(0);none.put();await none.revive();const safe=two.kept(),again=page(2);await again.revive().catch(()=>0);
console.log(JSON.stringify({old,three:three.calls,none:none.calls,safe,again:again.calls,left:again.kept(),legacy:!!mem[KIND].gc_v2_ride}))})()""" % (json.dumps(kind), _between(ride, "  const owner = ", "\n"), _between(ride, "  const again3 = ", "\n  async function send()"), _between(ride, "  const BORN = ", "\n  const supply = ").replace("last = 'load';", "").replace("last = null;", "")))
    assert got["old"] == 0 and got["three"] == [] and got["none"] == [] and got["safe"] and got["legacy"], got
    assert got["again"] == (["hangar", "flight"] if kind == "sessionStorage" else ["x", "hangar"])
    assert got["left"] is (kind == "sessionStorage")


def test_the_flight_is_saved_while_flying_and_never_from_before_a_hit():
    got = _run(_flight(_config()) + "let hits=0,late=0;while(!R.sim.over){R.want.x=Math.sin(R.sim.t/50)*200;step();if(R.sim.over)break;if(R.sim.hits>hits){hits=R.sim.hits;const s=saves[saves.length-1];late+=!s||s[0]!==R.sim.t}}console.log(JSON.stringify({hits,late,n:saves.length,gap:Math.max(...saves.map((s,i)=>s[0]-(i?saves[i-1][0]:0)))}))")
    assert got["hits"] > 2 and got["late"] == 0, got
    assert got["gap"] <= 80 and got["n"] < 60, got


@pytest.mark.parametrize(
    ("first", "second", "gap", "want"),
    [((2, 100, 100), (3, 108, 95), 150, 1), ((12, 100, 100), (12, 104, 100), 150, 0), ((0, 100, 100), (12, 104, 100), 150, 0), ((0, 100, 100), (0, 190, 100), 150, 0), ((0, 100, 100), (0, 100, 100), 500, 0)],
)
def test_only_two_calm_taps_at_one_place_release_the_power(first, second, gap, want):
    got = _run("let NOW=1000;Object.defineProperty(globalThis,'performance',{value:{now:()=>NOW}});const TitanSim={EN:1000},R={tapped:null,sim:{en:1000}},n={dash:0,power:0},press=k=>n[k]++;%s\nconst f=([way,x,y])=>tap({way,x,y});f(%s);NOW+=%d;f(%s);console.log(JSON.stringify(n))" % (_between(_js("ride"), "  function tap(f) {", "\n"), json.dumps(first), gap, json.dumps(second)))
    assert got == {"dash": 2, "power": want}


def test_a_flight_the_server_does_not_know_waits_for_its_player():
    """Another player signed in meanwhile: the server says "gone". One question per page, and the right player still gets the result."""
    ride = _js("ride")
    got = _run("""
const mem={},FLIGHT={id:'x',log:[1,0,0,0],at:Date.now()};globalThis.window={localStorage:{getItem:k=>mem[k]??null,setItem:(k,v)=>{mem[k]=v},removeItem:k=>{delete mem[k]}},sessionStorage:{getItem:()=>null,setItem(){},removeItem(){}}};let who=3;%s
const page=()=>{const calls=[],R=null,last=null,$=()=>({classList:{contains:()=>true}}),t=k=>k,Decks={open:async()=>calls.push('hangar')},C={api:async()=>{calls.push('ask');return who===2?{ok:true,points:1,grade:'A'}:{ok:false,error:'titan_run_gone'}},toast(){calls.push('toast')},took(){},busy(){}},supply=async()=>{};
%s
%s
%s
return {calls,revive,settle,keep,post,BOX}};
(async()=>{const a=page();a.keep('localStorage',a.BOX,FLIGHT);await a.post('x',[]);await a.settle();await a.settle();const b=page();await b.revive();await b.settle();const kept=!!mem[b.BOX];who=2;const c=page();await c.revive();console.log(JSON.stringify([a.calls,b.calls,kept,c.calls,!!mem[c.BOX]]))})()""" % (OWNER.replace("NR", "2"), _between(ride, "  const owner = ", "\n"), _between(ride, "  const again3 = ", "\n  async function send()"), _between(ride, "  const BORN = ", "\n  const supply = ").replace("last = 'load';", "").replace("last = null;", "")))
    assert got == [["ask"], ["ask"], True, ["ask", "hangar", "toast"], False]


def test_a_titan_that_failed_to_load_is_fetched_again():
    code = "const titanWait = " + _between(_js("titans"), "const titanWait = ", "\nfunction titan(key")[len("const titanWait = "):]
    got = _run("""
let now=1e6,mode='throw',calls=0;Date.now=()=>now;globalThis.window={GC_V2_TITANS:{a:'/a.bin'},DecompressionStream:1};const titanFits=()=>0,Mesh={load:async()=>{calls++;if(mode==='throw')throw 1;return mode==='ok'}};
%s
(async()=>{const out=[];const ask=async()=>out.push([await needTitan('a'),calls]);out.push([await Promise.all([needTitan('a'),needTitan('a')]),calls]);now+=4000;await ask();now+=1500;mode='no';await ask();now+=5000;mode='ok';await ask();now+=9000;await ask();out.push([await needTitan('b'),calls]);console.log(JSON.stringify(out))})()""" % code)
    assert got == [[[False, False], 1], [False, 1], [False, 2], [True, 3], [True, 3], [False, 3]]


# ---------- Living titans: one skin over a skeleton, springs instead of stiff parts ----------
LIVING = """
const fs=require('fs');globalThis.window=globalThis;globalThis.fetch=async f=>({ok:true,status:200,body:new Blob([fs.readFileSync(f)]).stream()});const pic={getContext:()=>new Proxy({},{get:(_,k)=>k==='createRadialGradient'?()=>({addColorStop(){}}):()=>{},set:()=>true})};
const TAU=Math.PI*2,X90=TAU/4,C3=c=>new T.Color(c),rng=()=>()=>.4,canvas=(w,h,f)=>{f(pic.getContext(),w);return pic},tex=()=>new T.Texture(),U={noise:{value:null}},Q={l:LEVEL},halo=()=>new T.Sprite(),MAT={};
for(const k of ['hide','plate','plate2','horn','blk','met','vein','core','shard','shard2','gun','red','cape'])MAT[k]=new T.MeshStandardMaterial();const eater=()=>{const g=new T.Group();g.name='spare';g.userData.tick=()=>{};return g};globalThis.matchMedia=()=>({matches:STILL});globalThis.GC_V2_TITANS={'@KEY@':'static/v2/meshes/titan_@KEY@_2.bin'};
@MESH@
@TITANS@
"""


def _living(code, level=1, still=False, key="planet_eater", pre=""):
    head = LIVING.replace("LEVEL", str(level)).replace("STILL", json.dumps(still)).replace("@MESH@", _js("mesh")).replace("@TITANS@", _js("titans").replace("'use strict';", "", 1))
    return _run((head + "(async()=>{PRE if(!await needTitan('@KEY@'))throw 1;const o=titan('@KEY@',12),u=o.userData,P=u.parts,B=Object.values(P);" + code + "})()").replace("PRE", pre).replace("@KEY@", key))


# Je Titan vier Winkel, die in Ruhe leben muessen
BEASTS = {"ancient_leviathan": "P.wristR.rotation.z,P.s5.rotation.y,P.neck.rotation.y,P.finR1.rotation.z", "planet_eater": "P.s5.rotation.y,P.s10.rotation.y,P.neck.rotation.y,P.finR1.rotation.z", "void_titan": "P.chest.rotation.x,P.armR1.rotation.x,P.neck.rotation.y,P.legL1.rotation.x", "rogue_ai_nexus": "P.leafT0.quaternion.x,P.eye0.quaternion.x,P.armA0.quaternion.x,P.drone1.position.y*.1"}


@pytest.mark.parametrize("key", BEASTS)
def test_a_living_titan_is_one_skin_and_the_low_setting_gets_a_lighter_one(key):
    code = """let tris=0,draws=0,bad=0;u.body.traverse(e=>{if(!e.isSkinnedMesh)return;draws++;const a=e.geometry.attributes,n=B.length;tris+=e.geometry.index.count/3;for(let i=0;i<a.position.count;i++)if(a.skinIndex.getX(i)>=n||a.skinIndex.getY(i)>=n||a.skinWeight.array[i*4]+a.skinWeight.array[i*4+1]!==255)bad++});console.log(JSON.stringify({tris,draws,bad,bones:B.length}))"""
    full, light = _living(code, key=key), _living(code, level=0, key=key)
    assert full["bad"] == light["bad"] == 0 and full["draws"] <= 12 and light["draws"] <= 12
    assert light["tris"] <= full["tris"] < 60_000


@pytest.mark.parametrize("key", BEASTS)
def test_a_living_titan_never_jumps_and_never_repeats(key):
    got = _living("""
let t=0,top=0,bad=0,who='';const last=new Map(),tick=()=>{t+=1/60;u.tick(t);o.updateMatrixWorld(true);for(const b of B){const q=last.get(b);if(q&&u.mood.dead<.6&&q.angleTo(b.quaternion)>top){top=q.angleTo(b.quaternion);who=Object.keys(P).find(k=>P[k]===b)+' '+t.toFixed(2)}last.set(b,b.quaternion.clone());if(!(b.quaternion.lengthSq()<2))bad++}},none=0;
for(let i=0;i<300;i++)tick();const L=[];for(let i=0;i<1800;i++){tick();if(i%6===0)L.push([@WATCH@])}
let near=9;for(let s=30;s<L.length-60;s++){let d=0;for(let i=0;i<60;i++)for(let k=0;k<4;k++)d+=Math.abs(L[i][k]-L[i+s][k]);near=Math.min(near,d/240)}const size=L.reduce((s,q)=>s+q.reduce((a,b)=>a+Math.abs(b),0),0)/L.length/4;
for(let i=0;i<900;i++){if(i%90===0)u.pose.vx=[1,-1,0][i/90%3];if(i%110===0)u.mood.hit=1;u.mood.hit=Math.max(0,u.mood.hit-.05);u.pose.fire=i%25?Math.max(0,u.pose.fire-.117):1;u.pose.dash=i%200<30?1:0;u.pose.swim=i>400?1:0;u.mood.rage=i>300&&i<600?1:0;u.pose.pow=i>500&&i<560?1:0;tick()}
for(let i=0;i<=120;i++){u.mood.dead=i/120;tick()}const gone=u.body.scale.x;u.mood.dead=0;const peak=top,most=who;tick();console.log(JSON.stringify({top:peak,who:most,bad,near,size,gone,back:u.body.scale.x}))""".replace("@WATCH@", BEASTS[key]), key=key)
    assert got["bad"] == 0 and got["top"] < (0.6 if key == "rogue_ai_nexus" else 0.25), f"no joint may leap within one frame, whatever happens: {got['who']}"
    assert got["near"] > got["size"] * 0.05, "half a minute of rest must not contain the same six seconds twice"
    assert got["gone"] < 0.01 and got["back"] > 0.9, "a titan that died comes back whole"


def test_the_turn_travels_from_the_head_to_the_tail_and_calm_means_calm():
    code = """let t=0;const tick=n=>{for(let i=0;i<n;i++){t+=1/60;u.tick(t)}};u.pose.swim=1;tick(600);const swing=[];for(let i=0;i<600;i++){tick(1);swing.push(P.s10.rotation.y)}const amp=Math.max(...swing)-Math.min(...swing);
const m=u.mind,at=k=>m.lag.x[k];u.pose.vx=1;tick(8);console.log(JSON.stringify({amp,first:at(1),mid:at(7),end:at(14)}))"""
    lively, calm = _living(code), _living(code, still=True)
    assert lively["first"] > lively["mid"] > lively["end"]
    assert calm["amp"] < lively["amp"] * 0.6


def test_the_blow_starts_in_the_hips_and_ends_in_the_blade():
    got = _living("""let t=0;const tick=()=>{t+=1/240;u.tick(t)};u.pose.swim=1;for(let i=0;i<1200;i++)tick();u.mind.next=99;u.mind.side=-1;const L=['hips','belly','chest','armL1'],top=L.map(()=>0),at=L.map(()=>0),was=L.map(k=>P[k].quaternion.clone());u.pose.cut=1;let swing=0;const q0=P.armL1.quaternion.clone();
for(let i=0;i<72;i++){u.pose.cut=Math.max(0,u.pose.cut-.01);tick();L.forEach((k,j)=>{const v=was[j].angleTo(P[k].quaternion);if(i>20&&v>top[j]){top[j]=v;at[j]=i}was[j].copy(P[k].quaternion)});swing=Math.max(swing,q0.angleTo(P.armL1.quaternion))}console.log(JSON.stringify({at,swing}))""", key="void_titan")
    assert got["at"] == sorted(got["at"]) and got["at"][0] < got["at"][-1], "the force runs from the hips through the trunk into the arm"
    assert got["swing"] > 0.9


def test_the_machine_moves_in_strokes_and_its_drones_come_home():
    got = _living("""let t=0;const tick=n=>{for(let i=0;i<n;i++){t+=1/60;u.tick(t)}},m=u.mind;tick(60);m.next=99;m.act=null;const at=()=>P.leafT0.quaternion.x,L=[];let goal=0;m.servo('probe',0,.5);for(let i=0;i<90;i++){tick(1);L.push(m.servo('probe',1,.5))}
let far=0,home=0;const D=[1,2,3].map(i=>P['drone'+i]),H=D.map(b=>m.rest.get(b));let away=0;for(let i=0;i<3600;i++){tick(1);D.forEach((b,k)=>{const q=b.position.distanceTo(H[k]);far=Math.max(far,b.position.length());if(q>1.5)away|=1<<k;else if(away>>k&1)home|=1<<k})}
console.log(JSON.stringify({low:Math.min(...L),end:L.at(-1),ring:Math.max(...L),far,away,home}))""", key="rogue_ai_nexus")
    assert -0.06 < got["low"] < -0.01, "a short run-up against the direction"
    assert 1 < got["ring"] < 1.05 and got["end"] == 1, "locks in, trembles briefly and then stands still"
    assert got["away"] == got["home"] == 7 and got["far"] < 11


def test_the_wing_beat_carries_the_leviathan():
    got = _living("""let t=0;const m=u.mind,dt=1/120,L=[];for(let i=0;i<9600;i++){t+=dt;m.next=99;u.tick(t);if(i>600)L.push([m.ph,m.rest0>0,P.wingR.rotation.z,m.S.FR[0],m.S.lift[1],P.neck.rotation.x,m.S.lift[0]])}
let down=0,up=0,rise=0,sink=0,fold=[0,0],n=[0,0],glide=0;for(let i=1;i<L.length;i++){const a=L[i-1],b=L[i],v=(b[2]-a[2])/dt;if(b[1]){glide++;continue}const k=b[0]<.56?0:1;fold[k]+=b[3];n[k]++;if(k===0)down=Math.min(down,v);else up=Math.max(up,v);if(b[0]>.1&&b[0]<.4)rise=Math.max(rise,b[4]);if(b[0]>.65&&b[0]<.95)sink=Math.min(sink,b[4])}
console.log(JSON.stringify({down,up,rise,sink,fold:[fold[0]/n[0],fold[1]/n[1]],times:n,glide:glide/L.length}))""", key="ancient_leviathan")
    assert got["down"] < -1 and got["rise"] > 0.5 and got["sink"] < -0.3, "the body rises under the downstroke and sinks while the wings lift"
    assert got["fold"][1] > got["fold"][0] * 1.5 and got["times"][1] < got["times"][0], "the upstroke is folded and shorter"
    assert 0.1 < got["glide"] < 0.6, "it glides between the strokes"


@pytest.mark.parametrize("key", BEASTS)
def test_a_model_of_another_version_counts_as_not_loaded(key):
    """A page that was open during an update pairs its code with the wrong file: old files keep their old names, and new code never touches them."""
    meshes = ROOT / "static" / "v2" / "meshes"
    old = gzip.decompress((meshes / f"titan_{key}.bin").read_bytes())
    head = json.loads(old[4 : 4 + int.from_bytes(old[:4], "little")])
    assert "b" not in head[key] or not head[key]["b"], "the file without a number stays what open pages expect: no skeleton"
    assert '"_2.bin"' in (ROOT / "templates" / "v2_world.html").read_text(encoding="utf-8").split("GC_V2_TITANS")[1]
    got = _living("", key=key, pre="""GC_V2_TITANS['@KEY@']='static/v2/meshes/titan_@KEY@.bin';console.warn=()=>{};const ok=await needTitan('@KEY@'),z=titan('@KEY@',9);z.userData.tick(1);z.userData.mood.rage=1;z.userData.tick(2);freeTitans(z);console.log(JSON.stringify([ok,Mesh.has('@KEY@'),z.children.length,z.children[0].name,!!z.userData.body]));return;""")
    assert got == [False, False, 1, "spare", False]


def test_a_loaded_model_without_a_skeleton_still_leaves_a_spare_body():
    """Loaded past the format check (as the start page once did): the scene around the titan must go on."""
    got = _living("", pre="""console.warn=()=>{};const ok=await Mesh.load('static/v2/meshes/titan_ancient_leviathan.bin'),z=titan('ancient_leviathan',9);z.userData.tick(1);freeTitans(z);console.log(JSON.stringify([ok,Mesh.has('ancient_leviathan'),z.children[0].name,minds.length]));return;""", key="ancient_leviathan")
    assert got == [True, True, "spare", 0]


def test_the_start_page_flies_the_same_leviathan_as_the_game():
    gate = (ROOT / "templates" / "partials" / "v2_gate_scripts.html").read_text(encoding="utf-8")
    assert 'mesh("titan_ancient_leviathan_2")' in gate and 'mesh("titan_ancient_leviathan")' not in gate
    assert "Mesh.load(cfg.meshes.titan, titanFits('ancient_leviathan'))" in _js("gate-start")


def test_numbers_in_shader_text_are_written_as_floats():
    assert "*${(+m.userData.vein).toFixed(2)};" in _js("space"), "GLSL has no vec3 * int"


def test_a_failing_titan_takes_nothing_down_with_it():
    got = _living("""console.warn=()=>{};const fit=u.fit=new T.Group();u.body.add(fit);u.tick(1);TITAN.planet_eater=()=>{throw new Error('broken')};u.tick(2);u.tick(3);u.pose.fire=1;u.mood.hit=1;const z=titan('planet_eater',9);z.userData.tick(1);console.log(JSON.stringify([o.children.map(e=>e.name),fit.parent===o,z.children[0].name,minds.length]))""")
    assert got[0][0] == "spare" and got[1] and got[2] == "spare" and got[3] == 0


def test_a_flight_hands_its_titans_back():
    got = _living("""const s=new T.Scene(),arena=new T.Group(),z=titan('planet_eater',9),far=titan('planet_eater',9);s.add(arena);arena.add(o,z);s.add(far);let gone=0;for(const m of minds)m.bones.dispose=()=>gone++;const n=minds.length;freeTitans(arena);console.log(JSON.stringify([n,minds.length,gone,minds[0].o.parent===far]))""")
    assert got == [3, 1, 2, True]
    ride, world = _js("ride"), _js("world")
    assert "R = null; freeTitans(r.g);" in ride and "R.g.remove(g); freeTitans(g);" in ride and "freeTitans(col.lev)" in world and "freeTitans(old); Halls.gone(old)" in world


# ---------- Round 4: long play and weak phones ----------
LOSS = """
const clock={t:0},perf={now:()=>clock.t},mem={},L=[];let shown='visible',reloads=0,given=0,drops=0,halts=0,hash=null,timers=[],locked='',gc=0,coord='',tabOn='',told=[];const win={name:''},pop=[],deny=k=>{if(locked.includes(k))throw new Error('storage')};
const page=(view,deck)=>{const on={},cvs={},cls=new Set(['off']);const document={get visibilityState(){return shown},addEventListener:(k,f)=>(on[k]??=[]).push(f),removeEventListener:(k,f)=>{on[k]=on[k].filter(e=>e!==f)},getElementById:k=>k==='coord'?{get value(){return coord},set value(v){coord=v},dispatchEvent:e=>L.push(e.type+' '+coord)}:{classList:{remove:k=>cls.delete(k)}},querySelector:q=>q.startsWith('#deck')?tabOn?{dataset:{deckTab:tabOn}}:null:{click:()=>L.push(q)}},
 window=win,performance=perf,Event=class{constructor(t){this.type=t}},sessionStorage={getItem:k=>{deny('r');return mem[k]??null},setItem:(k,v)=>{deny('w');mem[k]=String(v)},removeItem:k=>{deny('r');delete mem[k]}},addEventListener=(k,f)=>pop.push(f),removeEventListener=(k,f)=>{const i=pop.indexOf(f);if(i>=0)pop.splice(i,1)},Q={drop:()=>drops++},Ride={halt:()=>halts++},Decks={key:deck},cb={lost:()=>given++},history={get state(){return gc?{gc}:null},replaceState:(s,_,u)=>{hash=[s,u]},go:n=>{gc+=n;L.push('go '+n);pop.slice().forEach(f=>f({stopImmediatePropagation:()=>L.push('quiet')}))}},location={pathname:'/v2',hash:'',reload:()=>reloads++},setTimeout=(f,ms)=>ms<9e4?timers.push(f):late=f,dispatchEvent=e=>told.push(e.type);let late,paused=false;
%s
guard({addEventListener:(k,f)=>{cvs[k]=f}});return {lose:()=>{cvs.webglcontextlost({preventDefault(){}});const n=timers.length;timers.splice(0).forEach(f=>f());return n},see:v=>{shown=v;(on.visibilitychange||[]).slice().forEach(f=>f());timers.splice(0).forEach(f=>f())},back,cls,paused:()=>paused,healthy:()=>late()}};
"""


def _loss(code):
    return _run(LOSS % _between(_js("world"), "  function guard(cv) {", "\n  function place(dt)") + code)


def test_losing_the_graphics_often_never_ends_the_game_for_good():
    """Phones take the graphics away on every app switch. The old counter gave up at the third time of a whole evening."""
    got = _loss("""for(let i=0;i<9;i++){const p=page('colony');clock.t+=200000;p.lose()}const long=[reloads,given,drops];
for(let i=0;i<9;i++){const p=page('colony');clock.t+=3000;p.see('hidden');p.lose();p.see('visible')}const away=[reloads,given,drops];
for(let i=0;i<9;i++){const p=page('colony');clock.t+=20000;p.see('visible');clock.t+=1000;p.lose()}const back=[reloads,given,drops];
const L3=[];for(let i=0;i<3;i++){const p=page('colony');clock.t+=8000;p.lose();L3.push([reloads-27,given])}console.log(JSON.stringify([long,away,back,L3]))""")
    assert got[0] == [9, 0, 9], "far apart: always a fresh start, one quality step each"
    assert got[1] == [18, 0, 9] and got[2] == [27, 0, 9], "an app switch says nothing about the device"
    assert got[3] == [[1, 0], [2, 0], [2, 1]], "three in a row right after the start: the device cannot do it"


def test_a_lost_picture_waits_behind_the_curtain_and_comes_back_in_place():
    got = _loss("""const a=page('hall','hangar');clock.t=2e5;const n=a.lose();a.lose();const hall=[n,reloads,a.cls.size,a.paused(),halts,hash,mem.gc_v2_back??null];
const b=page('system');shown='hidden';clock.t=4e5;b.lose();const hid=reloads;b.see('visible');b.see('visible');const c=page('colony');c.back();c.back();console.log(JSON.stringify([hall,hid,reloads,L,mem.gc_v2_back??null]))""")
    assert got[0] == [1, 1, 0, True, 1, [None, "/v2#hangar"], None]
    assert got[1:3] == [1, 2], "nothing is loaded while nobody looks, and only once after that"
    assert got[3] == ['#nav [data-v="system"]'] and got[4] is None


@pytest.mark.parametrize("locked", ["rw", "w"])
def test_a_browser_without_storage_does_not_reload_for_ever(locked):
    """Blocked (reading and writing throw) or full (only writing throws): 28 loads in 45 s before."""
    got = _loss("locked=%s;mem.gc_v2_lost='0';const R=[];for(let i=0;i<3;i++){const p=page('colony');clock.t+=8000;p.lose();R.push([reloads,given])}const n=win.name;{const p=page('system');coord='3:57';clock.t+=200000;p.lose()}const q=page('colony');q.back();q.back();const full=win.name;locked='';{const p=page('colony');clock.t+=200000;p.lose()}console.log(JSON.stringify([R,n,reloads,L,full,win.name]))" % json.dumps(locked))
    assert got[0] == [[1, 0], [2, 0], [2, 1]] and "gc_v2_lost" in got[1]
    assert got[2] == 4 and got[3] == ["change 3:57"], "the way back works without storage too, once"
    assert "gc_v2_back" not in got[4] and got[5] == "", "with storage back the window name is given back"


def test_a_healthy_game_forgets_early_losses():
    got = _loss("""const R=[];for(const how of ['','rw']){locked=how;for(let i=0;i<2;i++){const p=page('colony');clock.t+=8000;p.lose();p.healthy()}const kept=how?win.name:mem.gc_v2_lost;
{const p=page('colony');clock.t+=95000;p.healthy()}const p=page('colony');clock.t+=8000;p.lose();R.push([kept,reloads,given]);if(!how)delete mem.gc_v2_lost}
locked='';for(const n of ['gc_v2:5','gc_v2:"x"','gc_v2:null','gc_v2:{broken','mine']){win.name=n;page('colony').back();R.push(win.name)}console.log(JSON.stringify([R,told.length]))""")
    assert got[0][0] == ["2", 3, 0] and got[0][1][1:] == [6, 0] and '"gc_v2_lost":2' in got[0][1][0], "a lost page does not reset the count itself"
    assert got[0][2:] == ["", "", "", "", "mine"], "odd content never stops the start"
    assert got[1] == 6, "the back key is told that the page goes away"


def test_the_way_back_knows_the_system_the_tab_and_leaves_no_dead_steps():
    got = _loss("""coord='3:57';gc=2;{const p=page('system');clock.t=2e5;p.lose()}const after=[gc,reloads,hash];coord='3:50';const c=page('colony');c.back();
gc=1;tabOn='void_titan';{const p=page('hall','hangar');clock.t=4e5;p.lose()}const tab=hash;tabOn='a/b c';{const p=page('hall','shop');clock.t=6e5;p.lose()}console.log(JSON.stringify([after,L,tab,hash,gc,pop.length]))""")
    assert got[0] == [0, 1, None] and got[1] == ["go -2", "quiet", "change 3:57", "go -1", "quiet"]
    assert got[2] == [None, "/v2#hangar/void_titan"] and got[3] == [None, "/v2#shop"] and got[4:] == [0, 0]


def test_no_place_paints_in_half_precision_without_asking():
    world, space = _js("world"), _js("space")
    assert "Q.half = post.kind.type;" in world and "HalfFloatType" not in world and "type: Q.half ?? T.HalfFloatType" in space
    got = _run("const Q={half:T.UnsignedByteType},r={getRenderTarget:()=>null,setRenderTarget(){},clear(){},render(){},compile(){}};%s\nconst g=glow();g._setSize(64);const t=g._allocateTargets();console.log(JSON.stringify([t.texture.type===Q.half,g._pingPongRenderTarget.texture.type===Q.half]))" % _between(world, "const glow = () => blur ??=", " // einer fuer").replace("const glow", "let blur=null;const glow"))
    assert got == [True, True]


def test_a_model_that_is_still_loading_is_no_picture_address():
    code = _between(_js("decks"), "items: L.length ?", " /* ein Modell")
    got = _run("const L=[1],Gear={of:u=>/^model:/.test(u)?u.slice(6):null,ready:k=>k==='there'},v={items:[{id:1,img:'model:far'},{id:2,img:'model:there'},{id:3,img:'/static/img/a.webp'},{id:4}]};console.log(JSON.stringify(({%s}).items.map(i=>i.img??null)))" % code)
    assert got == ["", "model:there", "/static/img/a.webp", None]


def test_a_flight_counts_from_its_countdown_on():
    ride = _js("ride")
    got = _run("const kept=[],BOX='b',keep=(k,b,v)=>kept.push(v&&v.t);let R={a:1,log:[],born:1,sim:{t:0,over:false}};%s\nsave();R.sim.t=40;save();R.sim.over=true;save();console.log(JSON.stringify(kept))" % _between(ride, "  function save() {", "\n"))
    assert got == [0, 40]
    assert "World.arena({ build, tick, view }); frame(); save();" in ride and "halt() { if (R) pause(true); }" in ride


def test_fleet_signs_at_one_planet_stand_above_each_other():
    got = _run("""const taken=[];%s
const L=Array.from({length:5},()=>({el:{offsetWidth:90,offsetHeight:24}}));let Y;for(let f=0;f<60;f++){taken.length=0;Y=L.map((l,i)=>queue(l,200+i,300,f%%30===0,.2))}taken.length=0;const alone=L.map((l,i)=>queue(l,200+i*200,300,false,1));console.log(JSON.stringify([Y,alone]))""" % _between(_js("world"), "  function queue(l, x, y, all, soft) {", "\n  // Gebaeudeschilder"))
    ys = sorted(got[0])
    assert all(b - a >= 24 for a, b in zip(ys, ys[1:])) and max(ys) == 300 and got[1] == [300] * 5
    assert "l.t === 'air' && !town) y = queue(" in _js("world")


@pytest.mark.parametrize("key", ["void_titan", "rogue_ai_nexus"])
def test_shots_start_at_the_gun_even_when_the_body_swings(key):
    """The guns hang on shoulder and core bones; a fixed point on the body stayed behind."""
    fit = _js("fit")
    got = _living("""const g=u.fit=new T.Group();u.body.add(g);const gun=new T.Group();gun.position.set(@AT@);gun.rotation.y=Math.PI;gun.scale.setScalar(.5);g.add(gun);g.userData.guns=[gun];%s
u.tick(1);let far=0,was=0;const O=new T.Vector3(@AT@).add(new T.Vector3(0,.8,-1.5));for(let i=0;i<90;i++){u.pose.vx=Math.sin(i/6)*20;u.pose.dash=i%%30<8?1:0;u.pose.cut=i%%40<10?1:0;o.rotation.z=Math.sin(i/9);u.tick(1+i/60);o.updateMatrixWorld(true);const p=muzzle(o,i,new T.Vector3()),q=gun.localToWorld(new T.Vector3(0,1.6,3));far=Math.max(far,p.distanceTo(q));was=Math.max(was,g.localToWorld(O.clone()).distanceTo(q))}console.log(JSON.stringify([far<1e-6,was>.3,gun.parent!==g]))""".replace("@AT@", "4.5,6.1,.3" if key == "void_titan" else "0,4.4,.4") % _between(fit, "  const muzzle = ", "\n"), key=key)
    assert got == [True, True, True]
    assert "(g.userData.guns ??= []).push(o);" in fit


def test_a_device_without_wide_colours_still_gets_a_picture():
    """No half float to paint into (very old phones): 8 bit instead of a black screen. No textures in the vertex shader: a titan without bones."""
    body = _between(_js("core"), "  packs() {", "\n  size(w, h, samples)")
    got = _run("""T.WebGLRenderTarget=class{constructor(w,h,o){this.o=o}dispose(){}};const Q={by:(a,b)=>b},kinds={slim:T.HalfFloatType+'R11F_G11F_B10F',wide:T.HalfFloatType+'',byte:T.UnsignedByteType+''};
const dev=(two,can)=>{let now=null;const gl={FRAMEBUFFER:1,FRAMEBUFFER_COMPLETE:2,getError:()=>0,getExtension:()=>true,checkFramebufferStatus:()=>can.some(k=>kinds[k]===now)?2:0};const o={r:{capabilities:{isWebGL2:two},getContext:()=>gl,setRenderTarget:t=>{now=t&&t.o.type+(t.o.internalFormat||'')},clear(){}},%s};const k=o.packs();return Object.keys(kinds).find(q=>kinds[q]===k.type+(k.internalFormat||''))};
console.log(JSON.stringify([dev(true,['slim','wide','byte']),dev(true,['wide','byte']),dev(false,['slim','wide','byte']),dev(false,['byte']),dev(true,[])]))""" % body.rstrip().rstrip(","))
    assert got == ["slim", "wide", "wide", "byte", "byte"]
    assert "Q.skin = r.capabilities.floatVertexTextures;" in _js("world") and "if (Q.skin !== false && Mesh.has(key)) try {" in _js("titans")


def test_a_raised_arm_does_not_pull_the_flank_along():
    """The side of the chest hung on the arm bone in one step: a spike with a glowing wedge stood out of the armpit with every blow."""
    got = _living("""const A=B.indexOf(P.armR1),C=B.indexOf(P.armL1),H=[];u.body.traverse(e=>{if(!e.isSkinnedMesh)return;const a=e.geometry.attributes,x=e.geometry.index,arm=i=>[0,1].reduce((s,k)=>s+([A,C].includes(a.skinIndex.array[i*4+k])?a.skinWeight.array[i*4+k]/255:0),0);
let n=0,top=0;for(let i=0;i<x.count;i+=3){const q=[0,1,2].map(k=>arm(x.getX(i+k))),d=Math.max(...q)-Math.min(...q);if(d>.6)n++;top=Math.max(top,d)}H.push([n,top])});console.log(JSON.stringify([H.length,H[3],H[9]]))""", key="void_titan")  # pieces are sorted by material: 3 = hide, 9 = vein
    assert got[0] == 10 and got[1][0] < 40, "skin triangles torn between chest and arm (80 before)"
    assert got[2][1] < 0.3, "a glowing line must not stretch at all (1.0 before)"


def test_an_opened_titan_fills_the_free_space_on_a_phone():
    """On the shelf it is a few pixels tall; the opened window showed it just as small between the bars."""
    got = _run("""const V=new T.Vector3(),cam={aspect:2.16,fov:40},H=844;let bar=150;globalThis.document={querySelector:()=>({getBoundingClientRect:()=>({bottom:bar})})};%s
const item=(x,y,z,pop,mood)=>{const g=new T.Group(),o=new T.Group();o.userData.mood=mood;o.position.y=.6;o.add(new T.Mesh(new T.BoxGeometry(x,y,z)));g.add(o);g.position.set(-16,8,-9);g.scale.setScalar(pop);return {g}},see=(...a)=>{const to=[-16,8,-9,16];near(item(...a),to);return to.map(v=>+v.toFixed(2))};
const wide=see(3,1,2,1,{}),popping=see(3,1,2,.3,{}),tall=(()=>{const e=item(3,1,2,1,{});e.g.children[0].userData.key='void_titan';const to=[-16,8,-9,16];near(e,to);return to})(),other=see(3,1,2,1),huge=see(40,40,40,1,{});const drop=q=>(q[1]-8)/q[3],pc=drop(tall),quer=(H=>{const e=item(1,6,1,1,{});e.g.children[0].userData.key='void_titan';const to=[-16,8,-9,16];new Function('e','to','H','cam','T','V','NEAR',near.toString().replace(/^function near\(e, to\)/,'')+'')(e,to,H,cam,T,V,NEAR);return to})(390);cam.aspect=.59;const high=see(3,1,2,1,{}),slim=see(1,6,1,1,{}),slimPop=see(1,6,1,.3,{});bar=250;const less=see(1,6,1,1,{});console.log(JSON.stringify({pc,quer,wide,popping,tall,other,huge,high,slim,slimPop,less}))""" % _between(_js("world"), "  function near(e, to) {", "\n  const lim = "))
    assert 3 < got["wide"][3] < 6 and got["wide"][1] > 8.6 and got["wide"] == got["popping"], "same picture while the shelf still pops up"
    assert got["tall"][3] > got["wide"][3] and got["wide"][3] < got["high"][3] < 8
    assert got["slim"] == got["slimPop"], "upright: same picture while the shelf still pops up"
    px = 2 * math.tan(math.radians(20)) * 1.35 / 844  # world per pixel at distance 1
    for key, bar in (("slim", 150), ("less", 250)):
        x, y, z, dist = got[key]
        middle = 844 * 0.28 + (y - 8.6) / dist / px  # where its middle lands on the screen
        half = 3 / dist / px
        assert bar < middle - half and middle + half < 844 * 0.44, (key, "between the bar and the window")
    x, y, z, dist = got["quer"]
    px = 2 * math.tan(math.radians(20)) / 390
    middle, half = 195 + (y - 8.6) / dist / px, 3 / dist / px
    assert 150 < middle - half and middle + half < 390, "in a low window between the tabs and the edge, head and feet"
    assert got["other"] == got["huge"] == [-16, 8, -9, 16]
    assert "if (Halls.now.grid) near(e, c.to);" in _js("world")
