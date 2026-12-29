'use strict';
// GC-TITAN-001: der Titan im Flug. Gerechnet wird in titansim.js, hier wird gezeigt und gesteuert. Zum Server gehen nur die Eingaben, er rechnet nach.
const Ride = (() => {
  const calm = matchMedia('(prefers-reduced-motion:reduce)').matches, STEP = .05, $ = q => document.querySelector(q), V = new T.Vector3(), W = new T.Vector3(), O = new T.Object3D(), CC = new T.Color(), spread = v => (Math.random() - .5) * v;
  const SHIP = { scout: 'falcon_interceptor', raider: 'eclipse_runner', gunship: 'ironclad_frigate', freighter: 'atlas_hauler', wreck: 'mule_courier', cruiser: 'planet_breaker', mother: 'seed_ark', scavenger: 'harvest_reclaimer' };
  const SKY = { convoy: ['sea', [-230, -70, -620], 190], rift: ['dry', [300, 40, -760], 210], nest: ['jungle', [-320, 120, -800], 230], salvage: ['ice', [250, -110, -640], 200] };
  let C = null, R = null, last = null; const init = c => { C = c; revive(); }, at = (x, y, z, o = new T.Vector3()) => o.set(x / 100, y / 100, -z / 100);

  // Speicher des Geraets: angefangener Flug im Tab, fertiger Flug bis der Server ihn hat
  const BOX = 'gc_v2_ride', KNOW = 'gc_v2_ride_known', keep = (w, k, v) => { try { if (v === null) window[w].removeItem(k); else window[w].setItem(k, JSON.stringify(v)); } catch { } }, had = (w, k) => { try { return JSON.parse(window[w].getItem(k)); } catch { return null; } };

  // ---------- Szene ----------
  let stones = null; // einmal gebaut, fuer alle Fluege
  function build(s) {
    const r = R, sun = new T.DirectionalLight('#fff0dc', 3); sun.position.set(-30, 40, 34); s.add(sun, new T.HemisphereLight('#7ea0d8', '#241c30', .7 * AMB)); r.s = s;
    const [land, pos, rad] = SKY[r.mission], p = new T.Mesh(new T.SphereGeometry(rad, 64, 40), planetMat(...LOOK[land].pl)); p.position.set(...pos); p.material.uniforms.sun?.value.set(-.6, .5, .6); s.add(p); r.pl = p;
    // Sternstaub zieht vorbei: ein Aufruf, die Bewegung rechnet die Grafikkarte
    const n = Q.by(70, 130, 200), A = new Float32Array(n * 6), E = new Float32Array(n * 2), q = rng(5); for (let i = 0; i < n; i++) { const a = q() * TAU, d = 9 + q() * 60, x = Math.cos(a) * d, y = Math.sin(a) * d * .7, z = q() * 260; A.set([x, y, z, x, y, z], i * 6); E.set([0, 1], i * 2); } const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(A, 3)); g.setAttribute('e', new T.BufferAttribute(E, 1));
    r.dust = new T.LineSegments(g, new T.ShaderMaterial({ transparent: true, depthWrite: false, blending: T.AdditiveBlending, uniforms: { d: { value: 0 }, l: { value: 3 } }, vertexShader: 'attribute float e;uniform float d,l;varying float a;void main(){vec3 p=position;p.z=mod(p.z+d,260.)-225.-e*l;a=(1.-e)*smoothstep(-225.,-120.,p.z);gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);}', fragmentShader: 'varying float a;void main(){gl_FragColor=vec4(vec3(.45,.7,1.)*a*.8,a);}' })); r.dust.frustumCulled = false; s.add(r.dust);
    side(s);
    const g0 = r.g = new T.Group(); s.add(g0); r.fx = War.lend(g0, World.stage().cam);
    r.me = Fit.mount(titan(r.key, r.key === 'void_titan' ? 2.6 : 3.1), r.mods); r.me.rotation.order = 'YXZ'; r.me.userData.tame?.(TONE[r.sim.c.ab]); g0.add(r.me); if (r.key === 'void_titan' || r.key === 'rogue_ai_nexus') r.lean = r.key === 'void_titan' ? -.42 : -.16; else r.lean = 0;
    const inst = (geo, mat, n) => { const m = new T.InstancedMesh(geo, mat, n); m.frustumCulled = false; m.count = 0; g0.add(m); return m; }, lit = (c, k, o = 1) => new T.MeshBasicMaterial({ color: C3(c).multiplyScalar(k), transparent: o < 1, opacity: o, blending: o < 1 ? T.AdditiveBlending : T.NormalBlending, depthWrite: o === 1, side: T.DoubleSide });
    r.bul = inst(new T.IcosahedronGeometry(.5, 1), lit('#ff5a34', 5), 60); r.aura = inst(new T.IcosahedronGeometry(.95, 1), lit('#ff3a20', 1.4, .35), 60); r.warn = inst(new T.RingGeometry(.95, 1.03, 36), lit('#ffffff', 1, .7), 90); r.warn.setColorAt(0, HOT); r.gem = inst(new T.OctahedronGeometry(.62), lit('#ffc040', 2.6), 60);
    { const e = [], v = 1, c = .34; for (const [x, y] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) e.push(x * v, y * v, 0, x * (v - c), y * v, 0, x * v, y * v, 0, x * v, y * (v - c), 0); const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(e, 3)); r.lock = new T.LineSegments(g, new T.LineBasicMaterial({ color: C3('#6fe8ff').multiplyScalar(2.6), transparent: true })); } r.lock.material.depthTest = false; r.lock.visible = false; r.lock.renderOrder = 8; g0.add(r.lock);
    // Schussbahn: was durch diese Rahmen fliegt, trifft der Titan von selbst. Kursmarke: dorthin steuert er gerade
    const lines = (e, c, k, o) => { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(e, 3)); const m = new T.LineSegments(g, new T.LineBasicMaterial({ color: C3(c).multiplyScalar(k), transparent: true, opacity: o, depthWrite: false })); m.frustumCulled = false; g0.add(m); return m; };
    { const e = [], h = r.sim.c.lock / 100; for (const z of [-20, -52]) for (const [x, y] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) e.push(x * h, y * h, z, x * h * .62, y * h, z, x * h, y * h, z, x * h, y * h * .62, z); r.path = lines(e, '#8fdcff', 1.5, .5); r.mark = lines([-.5, 0, 0, 0, .5, 0, 0, .5, 0, .5, 0, 0, .5, 0, 0, 0, -.5, 0, 0, -.5, 0, -.5, 0, 0], '#e8fbff', 1.8, 0); }
    r.dome = new T.Mesh(new T.SphereGeometry(4, 32, 20), new T.ShaderMaterial({ transparent: true, depthWrite: false, blending: T.AdditiveBlending, uniforms: { k: { value: 0 } }, vertexShader: 'varying float f;void main(){vec4 p=modelViewMatrix*vec4(position,1.);f=pow(1.-abs(dot(normalize(normalMatrix*normal),normalize(-p.xyz))),2.4);gl_Position=projectionMatrix*p;}', fragmentShader: 'varying float f;uniform float k;void main(){gl_FragColor=vec4(vec3(.25,.75,1.)*f*k,1.);}' })); g0.add(r.dome);
    r.stone = stones ??= [0, 1, 2].map(i => { const q = new T.IcosahedronGeometry(1, 3), a = q.attributes.position; for (let j = 0; j < a.count; j++) { const x = a.getX(j), y = a.getY(j), z = a.getZ(j), e = .62 + fbm(x * 1.6 + y + 9 + i * 7, z * 1.6 + y * .7 + 9, 3) * .75; a.setXYZ(j, x * e, y * e * .85, z * e); } q.computeVertexNormals(); return new T.Mesh(q, ROCK); });
  }
  const TONE = ['#7fe8ff', '#7fffe0', '#7fb8ff', '#b890ff'], HOT = C3('#ff4a3a').multiplyScalar(.9), AIM = C3('#ffe27a').multiplyScalar(3), ROCK = new T.MeshStandardMaterial({ color: '#6d5a4a', roughness: .92, metalness: .08, flatShading: true }), FAR = new T.MeshStandardMaterial({ color: '#2b2740', roughness: .95, metalness: .1, flatShading: true });
  // Kulisse am Rand der Flugbahn: immer ausserhalb des Flugfelds, nichts davon kann man beruehren
  const DECO = {
    convoy: () => { const k0 = new Kit(); return k0.add('plate2', G.tor(38, .7, TAU, 96)).add('cy', G.tor(37.2, .14, TAU, 96)).ring(12, 38, (x, y, a) => k0.add('gun', G.bev(3, 2.4, 3.4, .5, .15), x, y - 1.2, 0).add('amb', G.box(1, .3, 3.6), x, y + 1.25, 0)).build(false); },
    rift: () => null,
    nest() { const k = new Kit(), q = rng(8); k.add('blk', new T.IcosahedronGeometry(3.4, 1), 0, 0, 0, 0, 0, 0, [1, .8, 1.5]); for (let i = 0; i < 9; i++) { const a = q() * TAU, b = (q() - .5) * 2.4; k.add(i % 3 ? 'blk' : 'lava', G.cone(i % 3 ? .9 : .35, 5 + q() * 6, 6), 0, 0, q() * 3 - 1.5, b, 0, a); } return k.build(false); },
    salvage() { const k = new Kit(), q = rng(4); k.add('plate2', G.bev(7, 2.4, 12, 1.2, .3)).add('gun', G.box(4, 2.6, 6), 1, 1.4, -2, .2, .1, .3).add('dark', G.cyl(1.6, 1.9, 5, 10), -2, .4, 6, 1.5, 0, .3); for (let i = 0; i < 7; i++) k.add(i % 2 ? 'met' : 'gun', G.box(.3, 6 + q() * 6, .3), (q() - .5) * 7, 0, (q() - .5) * 11, (q() - .5) * 2, 0, (q() - .5) * 2); return k.add('hot', G.box(1.4, .5, 2), 2.4, 2.2, 3).build(false); },
  };
  function side(s) {
    const r = R, q = rng(R.sim.c.seed), gate = r.mission === 'convoy', n = gate ? 5 : r.mission === 'salvage' ? Q.by(8, 12, 16) : Q.by(10, 18, 28), model = DECO[r.mission](), P = []; r.deco = { P, M: [], far: 300 };
    for (let i = 0; i < n; i++) { const a = i * 2.39996 + q() * .4, d = 1 + q() * 1.5; P.push(gate ? { x: 0, y: 0, z: i * 60, k: 1, r: [0, 0, i], v: [0, 0, .05] } : { x: Math.cos(a) * 38 * d, y: Math.sin(a) * 27 * d, z: (i + q() * .5) / n * 300, k: .7 + q() * 1.5, r: [q() * 6, q() * 6, q() * 6], v: [q() * .3, q() * .3, 0] }); }
    const add = (geo, mat, own) => { const m = new T.InstancedMesh(geo, mat, n); m.frustumCulled = false; m.userData.own = own; s.add(m); r.deco.M.push(m); };
    if (model) model.traverse(e => { if (e.isMesh) add(e.geometry, e.material, 1); }); else { const g = new T.IcosahedronGeometry(3.6, 2), p = g.attributes.position; for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), e = .6 + fbm(x * .5 + y * .3 + 9, z * .5 + y * .3 + 9, 3) * .8; p.setXYZ(i, x * e, y * e * .8, z * e); } g.computeVertexNormals(); add(g, FAR, 1); }
    if (r.mission === 'rift') { const h = halo('#9a4dff', 260, .5), k = halo('#ff5ad0', 90, .55); h.position.set(-120, 60, -500); k.position.set(-120, 60, -490); s.add(h, k); r.glow = [h, k]; }
  }
  function pass(dt, v) { const d = R.deco; d.P.forEach((p, i) => { p.z = (p.z + dt * v) % d.far; O.position.set(p.x, p.y, p.z - d.far + 40); for (let a = 0; a < 3; a++) p.r[a] += p.v[a] * dt; O.rotation.set(...p.r); O.scale.setScalar(p.k * clamp(p.z / 40)); O.updateMatrix(); for (const m of d.M) m.setMatrixAt(i, O.matrix); }); for (const m of d.M) m.instanceMatrix.needsUpdate = true; }
  const big = {}; function body(f) {
    const k = R.sim.c.kinds[f.k], g = new T.Group(), size = k.r / 100 * 2.5; let o;
    if (k.rock) { o = R.stone[f.id % 3].clone(); o.scale.setScalar(k.r / 100 * 1.15); g.userData.spin = [spread(2), spread(2)]; }
    else if (f.k === 'wild') { o = titan(R.foeKey, size * .72); o.rotation.y = Math.PI; o.userData.mood.rage = .5; }
    else { const s = SHIP[f.k]; o = craft(s); const m = big[s] ??= (() => { const b = new T.Box3().setFromObject(o).getSize(new T.Vector3()); return Math.max(b.x, b.y, b.z * .55); })(); o.scale.setScalar(size / m); o.rotation.y = f.k === 'wreck' ? spread(6) : Math.PI; if (f.k === 'wreck') g.userData.spin = [.3, .5]; }
    g.add(o); g.userData.o = o; if (!k.rock) { const h = halo(f.k === 'wreck' ? '#ffb52e' : f.k === 'freighter' ? '#ffd070' : '#ff3a3a', size * 1.15, .16); h.position.z = -1; g.add(h); } R.g.add(g); return g;
  }
  const gone = g => { R.g.remove(g); g.traverse(e => { if (e.isSprite || e.isLineSegments) e.material.dispose(); if (e.isLineSegments) e.geometry.dispose(); }); };

  // ---------- Ereignisse aus der Rechnung ----------
  const mine = o => R.mods.gun ? Fit.muzzle(R.me, R.shots++, o) : o.copy(R.me.position).add(W.set(spread(1.2), .4, -2.4));
  function event(e) {
    const { fx, sim } = R, [k, f] = e, p = f && typeof f === 'object' ? at(f.x, f.y, f.z) : null, tone = TONE[sim.c.ab];
    if (k === 'shot') { R.me.userData.pose.fire = 1; const a = mine(new T.Vector3()), n = R.mods.gun === 'twin_cannon' ? 2 : 1; for (let i = 0; i < n; i++) { const b = p.clone(), q = a.clone(); if (n > 1) { q.x += i ? .5 : -.5; b.x += i ? .4 : -.4; } fx.bolt(q, b, a.distanceTo(p) / (e[2] * STEP), n > 1 ? '#ffc060' : tone, .17, 3); } fx.boom(.05, true); }
    else if (k === 'hit') { if (Math.random() < .7) fx.spark(p, tone, 2); }
    else if (k === 'kill') { const s = sim.c.kinds[f.k].r / 230; fx.blast(p, Math.min(3, .7 + s * .7), sim.c.kinds[f.k].boss); const g = R.L.get(f.id); if (g) { gone(g); R.L.delete(f.id); } if (sim.c.kinds[f.k].boss) { R.slow = 1.2; for (let i = 0; i < 5; i++) setTimeout(() => R?.fx === fx && fx.blast(p.clone().add(V.set(spread(9), spread(7), spread(6))), 2, 1), 160 * i); } }
    else if (k === 'fire') fx.spark(p, '#ff5a3c', 2);
    else if (k === 'hurt') { R.me.userData.mood.hit = 1; const all = e[2] >= e[1]; R.shake = Math.min(1.3, R.shake + (all ? .4 : .8)); if (!all) R.red = 1; if (e[2]) R.guard = 1; fx.spark(R.me.position, e[2] ? '#6fdcff' : '#ff8a4a', 8); fx.boom(.4); }
    else if (k === 'ram') { fx.blast(p, 1.4); const g = R.L.get(f.id); if (g) { gone(g); R.L.delete(f.id); } }
    else if (k === 'got') { fx.spark(R.me.position, '#ffc040', 5); }
    else if (k === 'dash') { learnt('dash'); fx.ring(R.me.position.clone(), 3.4, tone, .3); R.roll = 1; R.turn = Math.sign(R.want.x * 10 - sim.x) || 1; }
    else if (k === 'power') { learnt('power'); R.kick = 1; R.me.userData.mood.rage = 1; fx.ring(R.me.position.clone(), 9, tone, .6); fx.boom(.7); }
    else if (k === 'zap') { for (let i = 0; i < 2; i++) { const to = p.clone(); fx.beam(() => R ? R.me.position : to, () => to, '#7fc8ff', .16 + i * .2, .22); } fx.spark(p, '#9fdcff', 8); }
    else if (k === 'lance') { const q = p.clone(); fx.beam(() => R ? mine(new T.Vector3()) : q, () => q, '#5ff0ff', .5, .35, () => { }); fx.boom(.2); }
    else if (k === 'rocket') { const a = mine(new T.Vector3()); fx.bolt(a, p, a.distanceTo(p) / (e[2] * STEP), '#ffc070', .32, 1.5, h => fx.fire(h, 6, 6, 2), { bend: new T.Vector3(spread(22), 4 + Math.random() * 10, 0), smoke: 1 }); }
    else if (k === 'cut') { R.me.userData.pose.cut = 1; R.cut = (R.cut || 0) + 1; const q = R.me.position.clone(), s = R.cut % 2 ? 1 : -1; q.z -= 5; fx.beam(() => W.set(q.x - 26, q.y + 13 * s, q.z).clone(), () => V.set(q.x + 26, q.y - 13 * s, q.z - 6).clone(), '#a878ff', 1.1, .4); R.shake = Math.min(1, R.shake + .4); fx.boom(.6); }
  }

  // ---------- Steuerung: Maus, Finger, Tasten ----------
  const want = () => R.want, keys = new Set(), KEY = { ArrowLeft: 'l', KeyA: 'l', ArrowRight: 'r', KeyD: 'r', ArrowUp: 'u', KeyW: 'u', ArrowDown: 'd', KeyS: 'd' };
  function down(e) {
    if (!R || e.repeat) return; if (e.code === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); return R.state === 'fly' || R.state === 'count' ? pause(true) : R.state === 'pause' ? pause(false) : 0; }
    if (R.state !== 'fly') return; if (KEY[e.code]) { keys.add(KEY[e.code]); R.by = 'key'; } else if (e.code === 'Space' || e.code === 'ShiftLeft') press('dash'); else if (e.code === 'KeyE' || e.code === 'KeyF' || e.code === 'Enter') press('power'); else return; e.preventDefault(); e.stopImmediatePropagation();
  }
  const upKey = e => { keys.delete(KEY[e.code]); };
  function press(k) { if (R?.state === 'fly') R.btn[k] = 6; }
  // Ein Daumen reicht: ziehen lenkt, kurz tippen weicht aus, zweimal tippen loest die Kraft aus, sobald sie bereit ist. Auch ein Finger, der auf einem Knopf aufsetzt, lenkt weiter
  let hold = null; const TAP = 230, SLIP = 14;
  function tap() { const n = performance.now(); press('dash'); if (n - R.tapped < 380 && R.sim.en >= TitanSim.EN) press('power'); R.tapped = n; }
  function touch(el) {
    const F = new Map(), aim = e => { const b = el.getBoundingClientRect(), x = (e.clientX - b.x) / b.width * 2 - 1, y = 1 - (e.clientY - b.y) / b.height * 2; R.want.x = clamp(x * 1.25, -1, 1) * 240; R.want.y = clamp(y * 1.3, -1, 1) * 130; R.by = 'mouse'; };
    const b0 = e => e.target.closest('.pads button')?.dataset.ride;
    el.addEventListener('pointerdown', e => { if (!R || e.target.closest('.fin,.halt')) return; if (e.pointerType === 'mouse') { if (b0(e)) return; if (e.button === 2) press('power'); else if (e.button === 0) press('dash'); return; } const pad = b0(e); if (pad) { press(pad); R.padded = performance.now(); } F.set(e.pointerId, { x: e.clientX, y: e.clientY, way: 0, at: performance.now(), pad }); hold ??= e.pointerId; });
    el.addEventListener('pointermove', e => { if (!R) return; if (e.pointerType === 'mouse') return aim(e); const f = F.get(e.pointerId); if (!f) return; const dx = e.clientX - f.x, dy = e.clientY - f.y; f.way += Math.hypot(dx, dy); f.x = e.clientX; f.y = e.clientY; if (R.state === 'pause') return; hold ??= e.pointerId; if (e.pointerId !== hold) return; const k = 760 / Math.min(innerWidth, innerHeight * 1.3); R.want.x = clamp(R.want.x + dx * k, -240, 240); R.want.y = clamp(R.want.y - dy * k, -130, 130); R.by = 'touch'; });
    const end = e => { const f = F.get(e.pointerId); F.delete(e.pointerId); if (e.pointerId === hold) hold = F.keys().next().value ?? null; if (f && R && e.type === 'pointerup' && !f.pad && f.way < SLIP && performance.now() - f.at < TAP) tap(); }; el.addEventListener('pointerup', end); el.addEventListener('pointercancel', end); hold = null; el.addEventListener('contextmenu', e => e.preventDefault());
  }

  // ---------- Takt ----------
  function step() {
    const { sim, want: w, btn } = R; if (R.by === 'key') { w.x = clamp(sim.x / 10 + ((keys.has('r') ? 1 : 0) - (keys.has('l') ? 1 : 0)) * 60, -240, 240); w.y = clamp(sim.y / 10 + ((keys.has('u') ? 1 : 0) - (keys.has('d') ? 1 : 0)) * 60, -130, 130); }
    const b = (btn.dash > 0 ? 1 : 0) | (btn.power > 0 ? 2 : 0), x = Math.round(w.x), y = Math.round(w.y), t = sim.t + 1, l = R.log; if (x !== R.px || y !== R.py || b !== R.pb) { l.push(t, x, y, b); R.px = x; R.py = y; R.pb = b; }
    if (btn.dash > 0) btn.dash = sim.dcd === 0 ? 0 : btn.dash - 1; if (btn.power > 0) btn.power = sim.en >= 1000 && !sim.abt ? 0 : btn.power - 1;
    R.ox = sim.x; R.oy = sim.y; for (const f of sim.foes) { f.ox = f.x; f.oy = f.y; f.oz = f.z; } for (const q of sim.bul) { q.o = [q[0], q[1], q[2]]; } for (const q of sim.pick) { q.o = [q[0], q[1], q[2]]; }
    sim.step(x, y, b); for (const e of sim.ev) event(e); sim.ev.length = 0; if (sim.over) return finish(); if (sim.en >= TitanSim.EN) hint('power'); else if (sim.t > 60 && (sim.t > 260 || sim.bul.some(q => q[2] < sim.c.vb * 30))) hint('dash');
  }
  function tick(t, dt0) {
    const r = R; if (!r) return; const { sim, me } = r; if (r.state === 'pause') return; const dt = dt0 * (r.slow > 0 ? .4 : 1); r.slow = Math.max(0, r.slow - dt0);
    if (r.state === 'count') { r.wait -= dt0; const n = Math.ceil(r.wait); if (n !== r.said) { r.said = n; $('#ride .count').textContent = n > 0 ? n : ''; } if (r.wait <= 0) { r.state = 'fly'; r.soft = true; $('#ride').classList.add('live'); } }
    if (r.state === 'fly') { r.acc += dt; while (r.acc >= STEP && r.state === 'fly') { r.acc -= STEP; step(); } if (!R) return; }
    const a = r.state === 'fly' ? r.acc / STEP : 1; r.t += dt; r.dust.material.uniforms.d.value += dt * (r.state === 'fly' ? sim.dash ? 210 : 95 : 26); r.dust.material.uniforms.l.value = sim.dash ? 12 : 4; r.pl.rotation.y = t * .01; pass(dt, r.state === 'fly' ? sim.dash ? 150 : 72 : 20);
    // Titan
    const x = mix(r.ox, sim.x, a) / 100, y = mix(r.oy, sim.y, a) / 100, vx = (sim.x - r.ox) / 100, vy = (sim.y - r.oy) / 100, k = 1 - Math.pow(.002, dt); r.bx += (vx - r.bx) * k; r.by2 += (vy - r.by2) * k; r.roll = Math.max(0, r.roll - dt * 2.2); const po = me.userData.pose, top = sim.c.spd / 100; po.vx = clamp(r.bx / top, -1, 1); po.vy = clamp(r.by2 / top, -1, 1); po.dash = Math.sin(Math.min(1, r.roll * 1.4) * Math.PI / 2); po.fire = Math.max(0, po.fire - dt * 7); po.cut = Math.max(0, po.cut - dt * 2.4); po.pow += ((sim.abt ? 1 : 0) - po.pow) * Math.min(1, dt * 6); po.spin += dt * (po.dash * 9 + po.pow * 5); r.kick = Math.max(0, r.kick - dt * 2.5); const m = me.userData.mood; m.hit = Math.max(0, m.hit - dt * 3); m.rage = Math.max(sim.abt ? 1 : 0, m.rage - dt); if (r.fall) m.dead = Math.min(1, m.dead + dt * .5);
    const whirl = (1 - (1 - r.roll) ** 2) * TAU * r.turn * (r.roll > 0 ? 1 : 0); me.position.set(x, y + Math.sin(t * 1.3) * .12, po.fire * .22 - po.dash * 1.2); /* Tiere rollen, die Maschine kreiselt, der Riese wirft sich zur Seite */ me.rotation.set(r.lean + r.by2 * .32 - (r.key === 'void_titan' ? po.dash * .35 : 0), -r.bx * .22 + (r.key === 'rogue_ai_nexus' ? whirl : 0), -r.bx * .5 - (r.lean ? po.dash * .5 * r.turn : whirl)); me.userData.tick(r.t); me.userData.wear?.(r.t, Math.min(1, Math.abs(vx) + (sim.dash ? 1 : 0)));
    me.visible = !(sim.inv > 0 && !sim.dash && Math.floor(t * 22) % 2 && m.hit > .1); r.guard = Math.max(0, r.guard - dt * 2.5); r.dome.position.copy(me.position); r.dome.material.uniforms.k.value = (sim.sh > 0 ? .05 + sim.sh / 100 / Math.max(1, sim.c.shield) * .09 : 0) + r.guard * 2.4; r.dome.visible = sim.c.shield > 0 && !r.fall;
    // Gegner
    const seen = new Set(); for (const f of sim.foes) { if (f.hp <= 0) continue; seen.add(f.id); let g = r.L.get(f.id); if (!g) r.L.set(f.id, g = body(f)); if (f.ox === undefined) { f.ox = f.x; f.oy = f.y; f.oz = f.z; } at(mix(f.ox, f.x, a), mix(f.oy, f.y, a), mix(f.oz, f.z, a), g.position); const o = g.userData.o, s = g.userData.spin; if (s) { o.rotation.x += s[0] * dt; o.rotation.y += s[1] * dt; } else { g.rotation.z = clamp((f.x - f.ox) * .012, -.7, .7); if (o.userData.tick) o.userData.tick(r.t); } }
    // Was vorbeifliegt, zieht noch kurz weiter und verschwindet dabei, bevor es der Kamera zu nah kommt
    for (const [id, g] of r.L) if (!seen.has(id)) { r.L.delete(id); if (g.position.z > -8) r.past.push(g); else gone(g); }
    r.past = r.past.filter(g => { g.position.z += dt * 46; const k = 1 - clamp(g.position.z / 9); if (k <= 0) { gone(g); return false; } g.scale.setScalar(k); return true; });
    let n = 0, w = 0; for (const q of sim.bul) { const o = q.o || q; at(mix(o[0], q[0], a), mix(o[1], q[1], a), mix(o[2], q[2], a), O.position); O.rotation.set(0, 0, 0); O.scale.set(1, 1, 1.9); O.updateMatrix(); r.bul.setMatrixAt(n, O.matrix); r.aura.setMatrixAt(n++, O.matrix); const left = q[2] / sim.c.vb; if (left < 13) { const hx = (q[0] + q[3] * left) / 100, hy = (q[1] + q[4] * left) / 100, on = Math.hypot(hx - x, hy - y) < 1.9; O.position.set(hx, hy, .2); O.scale.setScalar(1.7 + left * (on ? .12 : .04)); O.updateMatrix(); r.warn.setMatrixAt(w, O.matrix); r.warn.setColorAt(w++, on ? AIM : HOT); } }
    // Felsen und Schiffe, die gleich in den Titanen fliegen, warnen genauso: gelb heisst, hier trifft es dich
    for (const f of sim.foes) { const k = sim.c.kinds[f.k], left = f.z / k.vz, s = (k.r + 130) / 100; if (f.hp <= 0 || w >= 90 || left > 18 || !k.rock && f.age <= k.life || Math.abs(f.x / 100 - x) > s || Math.abs(f.y / 100 - y) > s) continue; O.rotation.set(0, 0, 0); O.position.set(f.x / 100, f.y / 100, .2); O.scale.setScalar(k.r / 100 + left * .1); O.updateMatrix(); r.warn.setMatrixAt(w, O.matrix); r.warn.setColorAt(w++, AIM); }
    r.warn.instanceColor.needsUpdate = true; r.path.position.set(x, y, 0); r.path.visible = r.state === 'fly'; { const mx = r.want.x / 10, my = r.want.y / 10; r.mark.position.set(mx, my, 0); r.mark.material.opacity = r.state === 'fly' ? clamp((Math.hypot(mx - x, my - y) - 1.5) * .3) * .8 : 0; }
    r.bul.count = r.aura.count = n; r.warn.count = w; n = 0; for (const q of sim.pick) { const o = q.o || q; if (n >= 60) break; at(mix(o[0], q[0], a), mix(o[1], q[1], a), mix(o[2], q[2], a), O.position); O.rotation.set(t * 2, t * 3, 0); O.scale.setScalar(1 + Math.sin(t * 6 + n) * .12); O.updateMatrix(); r.gem.setMatrixAt(n++, O.matrix); } r.gem.count = n; for (const e of [r.bul, r.aura, r.warn, r.gem]) e.instanceMatrix.needsUpdate = true;
    const f = sim.aim?.hp > 0 && r.state === 'fly' ? r.L.get(sim.aim.id) : null; r.lock.visible = !!f; if (f) { r.lock.position.copy(f.position); r.lock.scale.setScalar(sim.c.kinds[sim.aim.k].r / 100 * 1.3 + 1); r.lock.quaternion.copy(World.stage().cam.quaternion); }
    r.fx.effects(dt); r.shake = Math.max(0, r.shake - dt * 2.4); r.red = Math.max(0, r.red - dt * 2); hud(dt0);
  }
  function view(cam, dt) {
    const r = R; if (!r) return; const p = r.me.position, low = innerHeight <= 520 && cam.aspect > 1.4, far = 19 * clamp(1.35 / cam.aspect, 1, 1.7) * (low ? 1.12 : 1), k = 1 - Math.pow(.0009, dt), s = calm ? 0 : r.shake * r.shake * .3; /* der Titan bleibt in jeder Ecke ganz im Bild und frei von den Knoepfen */ V.set(p.x * (low ? .74 : .8), low || cam.aspect < 1 ? p.y * .86 + 2.4 : p.y * .92 + 2, far + (calm ? 0 : r.kick * 2.5)); if (r.state === 'count' && !r.soft) { const u = clamp(r.wait / 3); V.x += Math.sin(u * 1.5) * 15; V.y += u * 3; V.z -= u * 9; }
    if (!r.eye) r.eye = V.clone(); r.eye.lerp(V, k); cam.position.set(r.eye.x + spread(s), r.eye.y + spread(s), r.eye.z + spread(s)); const u = r.state === 'count' && !r.soft ? clamp(r.wait / 3) ** .28 : 0; cam.lookAt(mix(r.eye.x * 1.08, p.x, u), mix(r.eye.y * .9 - 1, p.y, u), mix(-42, 0, u)); cam.clearViewOffset();
  }

  // ---------- Anzeige ----------
  const t = (k, d) => C.t(k, d), esc = s => C.esc(s), mark = (e, k, v, f) => { if (e[k] !== v) { e[k] = v; f(v); } };
  function hud(dt) {
    const r = R, s = r.sim, c = s.c, e = $('#ride'); r.beat -= dt; if (r.beat > 0 || !e) return; r.beat = .07; const w = (q, v) => mark(r.ui, q, Math.round(v * 200) / 2, x => { e.querySelector(q).style.width = x + '%'; }), x = (q, v) => mark(r.ui, 't' + q, v, y => { e.querySelector(q).textContent = y; });
    w('.life i', s.hp / c.hp); x('.life b', `${s.hp} / ${c.hp}`); w('.life u', c.shield ? s.sh / 100 / c.shield : 0); w('.en i', s.en / 1000); const fill = (k, v) => mark(r.ui, 'f' + k, Math.round(v * 20) * 5, x => { e.querySelector(`[data-ride=${k}]`).style.setProperty('--f', x + '%'); }); fill('power', s.en / 1000); fill('dash', 1 - s.dcd / c.dash); mark(r.ui, 'low', s.hp < c.hp * .3, v => { e.classList.toggle('low', v); }); if (r.hint && (r.hintT -= .07) <= 0) { r.hint = null; e.classList.remove('hint'); } mark(r.ui, 'full', s.en >= 1000, v => { e.querySelector('[data-ride=power]').classList.toggle('on', v); }); mark(r.ui, 'dash', s.dcd === 0, v => { e.querySelector('[data-ride=dash]').classList.toggle('on', v); });
    const b = s.foes.find(f => c.kinds[f.k].boss && f.hp > 0); mark(r.ui, 'boss', !!b, v => { e.querySelector('.boss').hidden = !v; }); if (b) w('.boss i', b.hp / b.mx); w('.way i', Math.min(1, s.t / c.len)); x('.score', C.fmt(s.score)); x('.combo', s.combo > 1 ? `×${s.combo}` : ''); x('.gems', `${s.got}`); mark(r.ui, 'red', r.red > 0, v => { e.classList.toggle('red', v); }); mark(r.ui, 'blue', r.guard > 0 && !(r.red > 0), v => { e.classList.toggle('blue', v); });
  }
  // Hilfe beim ersten Mal: ein kurzer Satz genau dann, wenn man ihn braucht. Wer es einmal getan hat, sieht ihn nie wieder
  const known = had('localStorage', KNOW) || {}, finger = () => matchMedia('(pointer:coarse)').matches;
  function hint(k) { const r = R; if (known[k] || r.hint || r.told[k]) return; r.told[k] = 1; r.hint = k; r.hintT = 6; const e = $('#ride'); e.querySelector('.tip').innerHTML = `<p>${esc(t(`titan_tip_${k}_${finger() ? 'touch' : 'mouse'}`))}</p>`; e.classList.add('hint'); }
  function learnt(k) { if (R.hint === k) { R.hint = null; $('#ride').classList.remove('hint'); } if (known[k]) return; known[k] = 1; keep('localStorage', KNOW, known); }
  function frame() {
    $('#ride')?.remove(); const r = R, e = document.createElement('div'), name = t('wb_boss_' + r.key); e.id = 'ride'; e.className = finger() ? 'finger' : '';
    e.innerHTML = `<div class="me"><span>${esc(name)}</span><div class="life"><i></i><u></u><b></b></div><div class="en"><i></i></div></div><div class="mid"><div class="way"><i></i></div><div class="boss" hidden><span>${esc(r.mission === 'rift' ? t('wb_boss_' + r.foeKey) : t('titan_boss_' + r.mission))}</span><div><i></i></div></div></div><div class="sum"><b class="score">0</b><strong class="combo"></strong><p><em></em><span class="gems">0</span></p></div><button class="halt" data-ride="halt" aria-label="${esc(t('titan_pause'))}">II</button><div class="pads"><button data-ride="dash"><b>${esc(t('titan_dash'))}</b><small>${esc(t('titan_key_dash'))}</small></button><button data-ride="power"><b>${esc(t('titan_power_' + r.key))}</b><small>${esc(t('titan_key_power'))}</small></button></div><div class="tip"><h2>${esc(t('titan_mission_name_' + r.mission))}</h2><p>${esc(t('titan_mission_text_' + r.mission))}</p><p>${esc(t(e.className ? 'titan_how_touch' : 'titan_how_mouse'))}</p></div><div class="count"></div><div class="fin"></div>`;
    document.body.append(e); document.body.classList.add('ride'); touch(e); e.addEventListener('click', q => { const k = q.target.closest('[data-ride]')?.dataset.ride; if (k === 'dash' || k === 'power') { if (!(performance.now() - R?.padded < 900)) press(k); } else if (k === 'halt') pause(true); else if (k === 'on') pause(false); else if (k === 'quit') leave(); else if (k === 'again') again(); else if (k === 'send') send(); });
  }
  const card = (cls, html) => { const f = $('#ride .fin'); f.className = 'fin ' + cls; f.innerHTML = html; f.querySelector('.go')?.focus({ preventScroll: true }); }, key = (k, label, go) => `<button class="${go ? 'go' : ''}" data-ride="${k}">${esc(t(label))}</button>`;
  function pause(v) { const r = R; if (!r) return; if (v) { if (r.state !== 'fly' && r.state !== 'count') return; r.was = r.state; r.state = 'pause'; keys.clear(); hold = null; save(); card('on', `<h2>${esc(t('titan_pause'))}</h2><p>${esc(t('titan_quit_hint'))}</p><div class="keys">${key('quit', 'titan_quit')}${key('on', 'titan_go_on', 1)}</div>`); } else if (r.state === 'pause') { card('', ''); r.state = 'count'; if (r.was === 'fly') { r.wait = 1.5; r.said = 0; } } }
  function finish() { const r = R; r.state = 'end'; keep('sessionStorage', BOX, null); keep('localStorage', BOX, { id: r.id, log: r.log, at: Date.now() }); if (r.sim.dead) { r.fall = true; r.fx.blast(r.me.position.clone(), 2.6, 1); r.slow = 1; } $('#ride').classList.add('live'); setTimeout(() => { if (R === r) send(); }, r.sim.dead ? 1900 : 900); }
  // Ergebnis abgeben: haengt die Leitung, wird nach 12 s neu gesendet. Der Server rechnet jeden Lauf nur einmal ab, doppelt senden schadet nicht
  const again3 = a => !a.ok && (a.reason === 'v2_offline' || a.reason === 'v2_failed' || a.error === 'titan_busy' || a.error === 'titan_failed'), limit = (p, s) => { let h; return Promise.race([p, new Promise(f => { h = setTimeout(f, s * 1000, { ok: false, reason: 'v2_offline' }); })]).finally(() => clearTimeout(h)); };
  async function post(id, log) { let a; for (let i = 0; i < 3; i++) { if (i) await new Promise(f => setTimeout(f, 1500)); a = await limit(C.api('/api/titan/finish', { run_id: id, log }), 12); if (!again3(a)) { if (had('localStorage', BOX)?.id === id) keep('localStorage', BOX, null); break; } } return a; }
  async function send() {
    const r = R; if (!r || r.busy || r.done) return; r.busy = true; $('#ride').classList.add('end'); card('on', `<h2>${esc(t('titan_judging'))}</h2>`); const a = await post(r.id, r.log); r.busy = false; if (R !== r) return;
    if (!a.ok) return card('on bad', `<h2>${esc(C.why(a))}</h2><div class="keys">${again3(a) ? key('send', 'titan_send_again', 1) : ''}${key('quit', 'titan_leave')}</div>`);
    r.done = a; const L = a.loot || {}, row = (img, name, n) => `<div><img src="${esc(img)}" alt=""><b>${esc(n)}</b><small>${esc(name)}</small></div>`, pic = k => Gear.shot(k), tiles = [L.shards && row(pic('model:fragment_alien'), t('titan_shards'), '+' + C.fmt(L.shards)), L.tokens && row(pic('/static/img/lootboxes/Relic_Container.webp'), t('titan_tokens'), '+' + L.tokens), L.metal && row('/static/img/res/Ferronit.webp', t('metal'), '+' + C.fmt(L.metal)), L.crystal && row('/static/img/res/Crytite.webp', t('crystal'), '+' + C.fmt(L.crystal)), ...Object.entries(L.ships || {}).map(([k, n]) => row(CRAFT[k] ? World.thumb('ship', k) : '', t('fleet_ship_' + k), '+' + C.fmt(n)))].filter(Boolean), MAXP = { kills: 35, boss: 15, life: 15, pick: 15, clean: 20 };
    card('on ' + (a.dead ? 'bad' : 'good'), `<div class="grade g${a.grade}">${a.grade}</div><h2>${esc(t(a.dead ? 'titan_end_dead' : a.boss ? 'titan_end_win' : 'titan_end_time'))}</h2><p>${esc(t('titan_points'))}: <b>${a.points}</b> / 100</p><div class="parts">${Object.keys(MAXP).map(k => [k, a.parts[k] || 0]).map(([k, v]) => `<div><span>${esc(t('titan_part_' + k))}</span><em><i style="width:${v / MAXP[k] * 100}%"></i></em><b>${v}</b></div>`).join('')}</div>${tiles.length ? `<div class="gain">${tiles.join('')}</div>` : ''}${L.intel ? `<p class="new">${esc(t('titan_intel').replace('{name}', L.intel.enemy))}</p>` : ''}${a.tier_opened ? `<p class="new">${esc(t('titan_tier_open').replace('{n}', a.tier_opened))}</p>` : ''}${a.full ? '' : `<p>${esc(t('titan_late'))}</p>`}<div class="keys">${key('quit', 'titan_leave')}${a.mission === 'salvage' && L.ships ? '' : key('again', 'v2_war_again', 1)}</div>`);
  }

  // ---------- Anfang und Ende ----------
  async function start(boss_key, mission, tier) {
    if (R || last === 'load') return; last = 'load'; C.busy(true); let a; try { await settle(); a = await limit(C.api('/api/titan/start', { boss_key, mission, tier }), 20); if (!a.ok) { C.toast(C.why(a), true); return false; } const own = Object.keys(TITAN), foeKey = own[(own.indexOf(boss_key) + 1 + a.config.seed % 3) % 4]; await supply(a, foeKey); begin(a, foeKey); return true; } finally { last = null; C.busy(false); }
  }
  // ---------- Nichts geht verloren ----------
  const BORN = 40 * 60000; // danach nimmt der Server den Lauf nicht mehr an
  function save() { const r = R; if (r.sim.t) keep('sessionStorage', BOX, { a: r.a, foeKey: r.foeKey, log: r.log, t: r.sim.t, at: r.born }); }
  let settling = null; const settle = () => settling ??= (async () => { // ein fertiger Flug, dessen Ergebnis noch nicht beim Server ankam
    const b = had('localStorage', BOX); if (!b?.id) return; if (Date.now() - b.at > BORN) return keep('localStorage', BOX, null); const a = await post(b.id, b.log); if (a.ok) { C.toast([t('titan_points'), a.points, a.grade].join(' · ')); C.took({ ok: true }); }
  })().finally(() => { settling = null; });
  async function revive() { // Seite neu geladen: der Flug wartet in der Pause, genau an derselben Stelle
    const s = had('sessionStorage', BOX), b = had('localStorage', BOX); if (!s && !b) return; while (!$('#load')?.classList.contains('off')) await new Promise(f => setTimeout(f, 400));
    if (!s?.a || Date.now() - s.at > BORN) { keep('sessionStorage', BOX, null); if (b) { await Decks.open('hangar', { tab: 'fly' }); await settle(); } return; }
    if (R || last === 'load') return; last = 'load'; C.busy(true); try { await Decks.open('hangar', { tab: 'fly' }); await supply(s.a, s.foeKey); begin(s.a, s.foeKey); const r = R, m = r.sim, L = s.log; let x = 0, y = 0, k = 0, i = 0; while (m.t < s.t && !m.over) { while (i < L.length && L[i] <= m.t + 1) { x = L[i + 1]; y = L[i + 2]; k = L[i + 3]; i += 4; } m.step(x, y, k); m.ev.length = 0; } r.log = L; r.px = x; r.py = y; r.pb = k; r.want = { x, y }; r.ox = m.x; r.oy = m.y; r.born = s.at; r.soft = true; r.state = 'fly'; $('#ride').classList.add('live'); tick(0, .001); pause(true); } finally { last = null; C.busy(false); }
  }
  const supply = (a, foeKey) => Promise.all([needTitan(a.boss_key), a.mission === 'rift' && needTitan(foeKey), Fit.need(a.mods), Gear.need(['fragment_alien', 'relic_container'])]);
  function begin(a, foeKey) {
    R = { a, born: Date.now(), past: [], told: {}, hint: null, tapped: 0, kick: 0, soft: false, id: a.run_id, key: a.boss_key, mission: a.mission, tier: a.tier, mods: a.mods || {}, foeKey, sim: new TitanSim.Sim(a.config), log: [], want: { x: 0, y: 0 }, btn: { dash: 0, power: 0 }, px: null, py: null, pb: null, by: '', state: 'count', wait: 3, acc: 0, t: 0, ox: 0, oy: 0, bx: 0, by2: 0, roll: 0, turn: 1, shake: 0, red: 0, guard: 0, slow: 0, beat: 0, shots: 0, ui: {}, L: new Map() };
    if (Decks.on) Decks.close(true); keys.clear(); World.arena({ build, tick, view }); frame();
  }
  function clean() { const r = R; if (!r) return; R = null; for (const g of r.L.values()) { r.g.remove(g); } War.back(); r.g.traverse(e => { if (e.isSprite || e.isInstancedMesh || e.isLineSegments) e.material.dispose(); if (e.isLineSegments) e.geometry.dispose(); if (e.isInstancedMesh) { e.geometry.dispose(); e.dispose(); } }); for (const m of r.deco.M) { m.geometry.dispose(); m.dispose(); } r.glow?.forEach(h => h.material.dispose()); r.dust.geometry.dispose(); r.dust.material.dispose(); r.pl.geometry.dispose(); r.pl.material.dispose(); r.dome.geometry.dispose(); r.dome.material.dispose(); World.arena(null); $('#ride')?.remove(); document.body.classList.remove('ride'); }
  function leave() { const m = R?.mission, done = R?.done; keep('sessionStorage', BOX, null); clean(); if (done) C.took({ ok: true }); Decks.open('hangar', { tab: 'fly', focus: m }); }
  function again() { const { key, mission, tier } = R; clean(); start(key, mission, tier).then(ok => { if (!ok) Decks.open('hangar', { tab: 'fly' }); }); }
  addEventListener('keydown', down, true); addEventListener('keyup', upKey, true); document.addEventListener('visibilitychange', () => { if (document.hidden) pause(true); }); addEventListener('blur', () => { keys.clear(); pause(true); });
  matchMedia('(orientation:portrait)').addEventListener?.('change', () => { if (R && finger()) pause(true); }); /* beim Drehen haelt der Flug an */ addEventListener('online', () => { if (R?.state === 'end') send(); else if (!R && had('localStorage', BOX)) settle(); });
  return { init, start, get on() { return !!R; }, _r: () => R };
})();
