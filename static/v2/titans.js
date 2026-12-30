'use strict';
// Titanen aus Blender (tools/v2_meshes/titans.py): vier eigene Koerper, Fluegel hat nur der Leviathan
// ---------- Lebende Koerper: ein Skelett, Federn statt starrer Sinuskurven, eigene Oberflaeche ----------
const STILL = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion:reduce)').matches;
// Haut und Panzer: laengs gewachsene Rillen, Risse und Narben statt Blechtafeln
const beastTex = bump => tex(canvas(512, 512, (g, w) => {
  const r = rng(77); g.fillStyle = bump ? '#808080' : '#c9c9c9'; g.fillRect(0, 0, w, w);
  for (let i = 0; i < 260; i++) { const x = r() * w, y = r() * w, s = 8 + r() * 46, q = g.createRadialGradient(x, y, 0, x, y, s), d = r() < .5; q.addColorStop(0, d ? 'rgba(60,64,70,.28)' : 'rgba(255,255,255,.24)'); q.addColorStop(1, 'rgba(128,128,128,0)'); g.fillStyle = q; g.fillRect(x - s, y - s, s * 2, s * 2); }
  const line = (n, l, wob, c, lw) => { for (let i = 0; i < n; i++) { let x = r() * w, y = r() * w, a = r() * TAU; if (l > 5) a = (r() < .5 ? 0 : Math.PI) + (r() - .5) * .5; g.strokeStyle = c(r()); g.lineWidth = lw * (.5 + r()); g.beginPath(); g.moveTo(x, y); for (let j = 0; j < l; j++) { a += (r() - .5) * wob; x += Math.cos(a) * 9; y += Math.sin(a) * 9; g.lineTo(x, y); } g.stroke(); } };
  line(260, 6, .7, q => `rgba(20,22,26,${.08 + q * .16})`, 1.6); line(170, 5, .8, q => `rgba(255,255,255,${.06 + q * .16})`, 1.1); line(170, 5, 1.9, q => `rgba(0,0,0,${.3 + q * .4})`, 1.4);
}), !bump, true);
let beastMaps = null;
const SKIN = { hide: ['#1a2328', .5, .15, .55], plate: ['#3a444c', .48, .4, .8], plate2: ['#525e68', .44, .4, .8], horn: ['#b9c0b8', .34, .05, .5], blk: ['#2a2f36', .5, .6, .3], met: ['#8d979f', .34, .9, .3] }; // Farbe, Rauheit, Metall, Saumlicht
const COAT = { ancient_leviathan: { hide: ['#17202b', .46, .2, .6], plate: ['#2f3d4c', .44, .45, .9], plate2: ['#4d6178', .4, .45, .9], horn: ['#aeb9bd', .34, .05, .5], cape: ['#1b5fae', .62, 0, 1.5] },
  void_titan: { hide: ['#141a2c', .5, .2, .7], plate: ['#2a3850', .4, .5, 1.25], plate2: ['#596f92', .36, .5, 1.25], blk: ['#1d2333', .5, .6, .4], met: ['#c3d2e6', .26, .9, .5], cape: ['#2b2f86', .85, 0, 1.1] },
  rogue_ai_nexus: { gun: ['#566470', .42, .65, .7], plate: ['#7d8d9b', .36, .6, .8], plate2: ['#3c4a58', .4, .6, .7], blk: ['#1c2128', .5, .6, .4], met: ['#b4c0ca', .26, .9, .5] } }; // eigene Farben je Titan
const LOOSE = { gun: 1, plate: 1, plate2: 1, horn: 1, blk: 1, met: 1 };
function beastMat(name, U2, key) {
  beastMaps ??= [beastTex(false), beastTex(true)]; for (const m of beastMaps) m.repeat.set(3, 3);
  const m = MAT[name].clone(), S = COAT[key]?.[name] || SKIN[name]; m.userData.of = name; if (S) { m.color.set(S[0]); const live = key !== 'rogue_ai_nexus'; /* Blech behaelt seine Tafeln, nur Gewachsenes bekommt Risse und Narben */ if (live) m.map = beastMaps[0]; if (Q.l) { m.roughness = S[1]; m.metalness = S[2]; if (live) { m.bumpMap = beastMaps[1]; m.bumpScale = name === 'hide' ? .12 : .08; } } else m.color.multiplyScalar(1.25); }
  m.onBeforeCompile = s => {
    Object.assign(s.uniforms, U2, { uNoise: U.noise, uRim: { value: S ? S[3] : 0 }, uLoose: { value: LOOSE[name] ? 1 : 0 }, uLamp: { value: S ? 0 : 1 }, uGlow: { value: name === 'hide' ? .9 : name === 'blk' || name === 'met' ? .15 : .55 } });
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 aO;varying vec4 vO;varying vec3 vB;uniform float uDead,uLoose;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvO=aO;vB=position;{float q=max(0.,uDead*1.5-.25-aO.z*.45);vec3 d=normalize(vec3(position.x+sin(aO.z*71.)*1.6,position.y+cos(aO.z*113.)*1.6,sin(aO.z*197.)*1.4)+1e-3);transformed+=d*uLoose*q*q*5.5;}'); // Tod: Platten platzen einzeln ab
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec4 vO;varying vec3 vB;uniform sampler2D uNoise;uniform float uGlow,uDead,uBeat,uRage,uFire,uRim,uLoose,uLamp;uniform vec3 uTone,uFlow,uEdge;')
      .replace('#include <color_fragment>', '#include <color_fragment>\nfloat bn=texture2D(uNoise,vB.yz*.09+vB.x*.07).r,bf=texture2D(uNoise,vB.xz*.31+vB.y*.23).g;float gone=smoothstep(.28,1.,uDead)*.95;float eat=bf*.6+bn*.4;if(uDead>0.&&eat<gone)discard;diffuseColor.rgb*=(1.-vO.x*.62)*(.72+.5*bn);diffuseColor.rgb+=vO.y*(1.-vO.x)*smoothstep(.25,.6,bf)*uEdge*(1.-uLamp);')
      .replace('#include <aomap_fragment>', 'float ao=1.-vO.x*.9;reflectedLight.indirectDiffuse*=ao;reflectedLight.indirectSpecular*=ao*ao;')
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
float run=pow(.5+.5*sin(dot(vB,uFlow)-uBeat+bn*2.),4.),lit=.34+run*.85+uFire*1.6*smoothstep(4.,-6.,vB.z)+uRage*.5;vec3 tint=uTone*.95;
totalEmissiveRadiance=mix(totalEmissiveRadiance,mix(totalEmissiveRadiance,tint*max(totalEmissiveRadiance.g,totalEmissiveRadiance.b),uRage*.8)*lit,uLamp);
totalEmissiveRadiance+=(1.-uLamp)*vO.w*vO.w*vO.w*mix(vec3(.02,.42,.42),tint*.4,uRage*.8)*lit*uGlow;
{float f=pow(1.-abs(dot(normalize(normal),normalize(vViewPosition))),3.);totalEmissiveRadiance+=uRim*f*(1.-vO.x)*mix(vec3(.16,.3,.42),vec3(.6,.16,.06),uRage*.6);}
totalEmissiveRadiance+=(1.-uLamp)*diffuseColor.rgb*vec3(.8,.95,1.1)*.2*max(0.,dot(normalize(normal),normalize(vViewPosition)))*(1.-vO.x);
if(uDead>0.)totalEmissiveRadiance+=smoothstep(.09,0.,eat-gone)*vec3(.3,2.4,2.4);`);
  };
  m.customProgramCacheKey = () => 'beast'; return m;
}
const minds = []; // lebende Skelette. Wer einen Koerper wegwirft, ruft freeTitans; was liegen blieb, raeumt der naechste Titan auf
function freeTitans(root) { // gibt Knochen-Textur und eigene Materialien aller Titanen unter root frei
  for (let i = minds.length; i--;) { const m = minds[i]; let e = m.o; while (e && e !== root) e = e.parent; if (e) { m.bones?.dispose(); m.mats.forEach(q => q.dispose()); minds.splice(i, 1); } }
}
const SEAT = { rogue_ai_nexus: () => 'core', void_titan: q => q.y < -.8 ? 'hips' : Math.abs(q.x) > 3 ? q.x > 0 ? 'padR' : 'padL' : 'chest' }; // wer aufrecht steht, traegt die Teile an Becken, Schulter und Brust
function living(o, g, size, key) {
  if (!o.userData.bones) throw new Error('no skeleton'); // Modell aus einer anderen Fassung: titan() zeigt dann den Ersatzkoerper
  const now = performance.now(), U2 = { uDead: { value: 0 }, uBeat: { value: 0 }, uRage: { value: 0 }, uFire: { value: 0 }, uTone: { value: C3('#ff3c16') }, uFlow: { value: key === 'void_titan' ? new T.Vector3(0, -.45, .1) : key === 'rogue_ai_nexus' ? new T.Vector3(.12, -.6, .12) : new T.Vector3(0, 0, .55) }, uEdge: { value: key === 'void_titan' ? new T.Vector3(.3, .5, .78) : new T.Vector3(.2, .23, .24) } }, M = [];
  for (const q of [...minds]) { let e = q.o; while (e.parent) e = e.parent; if (!e.isScene && now - q.at > 5000) freeTitans(q.o); }
  const self = { o, at: now, bones: o.userData.bones, mats: M }; minds.push(self);
  o.children.forEach(e => { if (e.isSkinnedMesh) M.push(e.material = beastMat(e.name, U2, key)); });
  const seed = Math.random() * 100, was = new T.Vector3(), turn = new T.Quaternion(), dq = new T.Quaternion(), dp = new T.Vector3(), amp = STILL ? .3 : 1; let fresh = true, seated = null, pads = [], old = 0;
  const m = {
    o, U2, seed, amp, dt: 0, still: STILL, wave: 0, breath: seed, effort: 0, swim: 0, wx: 0, wy: 0, wz: 0, go: 0, hit: 0, pulses: [], V: {}, act: null, next: 4 + Math.random() * 4, S: {},
    wander: (f, n = 0) => (Math.sin(m.t * f * .37 + seed + n * 5.1) + Math.sin(m.t * f * .231 + seed * 1.7 + n * 3.3) * .8 + Math.sin(m.t * f * .613 + seed * .6 + n * 1.9) * .5) / 2.3, // laeuft nie sichtbar im Kreis
    // gedaempfte Feder: x folgt dem Ziel mit Masse, holt aus und schwingt nach
    to(key, goal, k, z) { const s = m.S[key] ??= [goal, 0]; if (m.jump) { s[0] = goal; s[1] = 0; return goal; } const n = Math.ceil(m.dt / .017) || 1, h = m.dt / n, c = 2 * z * Math.sqrt(k); for (let i = 0; i < n; i++) { s[1] += ((goal - s[0]) * k - s[1] * c) * h; s[0] += s[1] * h; } return s[0]; },
    // Stellmotor: kurzer Anlauf gegen die Richtung, harte Fahrt, Einrasten mit feinem Nachzittern. Ein neues Ziel wartet, bis der Zug zu Ende ist
    servo(key, goal, dur, shake = .03) { const s = m.V[key] ??= { a: goal, b: goal, u: 9, d: dur }; if (m.jump) { s.a = s.b = goal; s.u = 9; return goal; } s.u += m.dt / s.d; if (s.u >= 1 && Math.abs(goal - s.b) > 1e-3) { s.a = s.b; s.b = goal; s.u = 0; s.d = dur; } const w = s.b - s.a; if (s.u >= 1) { const q = (s.u - 1) * s.d; return q > .6 ? s.b : s.b + w * shake * Math.exp(-q * 9) * Math.sin(q * 52); } const q = (s.u - .14) / .86; return s.a + w * (q < 0 ? -.035 * Math.sin(s.u / .14 * Math.PI) : q * q * (2.1 - 1.1 * q)); },
    kick(key, v) { if (m.S[key]) m.S[key][1] += v; },
    ease: (v, goal, rate) => m.jump ? goal : v + (goal - v) * (1 - Math.exp(-rate * m.dt)),
    step(t, clock, dt, a, mood, w) {
      m.t = t; m.dt = dt; m.jump = fresh || dt <= 0; self.at = performance.now();
      // eigene Bewegung im Raum: daraus folgt alles, was nachschleppt
      dq.copy(turn).invert().multiply(g.quaternion); if (dq.w < 0) { dq.x *= -1; dq.y *= -1; dq.z *= -1; } dp.copy(g.position).sub(was); const f = dt > 0 && !fresh ? 2 / dt : 0, lim = v => clamp(v * f, -14, 14); if (dp.lengthSq() > size * size * 4) dp.set(0, 0, 0);
      m.wx = m.ease(m.wx, lim(dq.x), 12); m.wy = m.ease(m.wy, lim(dq.y), 12); m.wz = m.ease(m.wz, lim(dq.z), 12); m.go = m.ease(m.go, dt > 0 && !fresh ? dp.length() / dt / size : 0, 3); turn.copy(g.quaternion); was.copy(g.position);
      m.swim = m.ease(m.swim, Math.max(a.swim || 0, m.go > .35 ? 1 : 0), 1.1); m.effort = m.ease(m.effort, Math.min(1.6, m.swim * .3 + Math.abs(a.vx) * .3 + Math.abs(a.vy) * .2 + a.dash * .8 + w * .45 + Math.min(.4, m.go * .3)), 2.4);
      m.rage = w; m.dead = mood.dead; m.struck = mood.hit > m.hit + .25; m.hit = mood.hit; if (m.struck) m.pulses.push({ at: t, s: Math.random() < .5 ? -1 : 1, k: 1 }); m.pulses = m.pulses.filter(q => t - q.at < 2 && t >= q.at);
      m.breath += dt * (1 + m.effort * 1.6); U2.uDead.value = mood.dead; U2.uBeat.value += dt * (1.6 + m.effort * 2.4 + w * 2); U2.uRage.value = w; U2.uFire.value = Math.max(a.fire, a.pow * .8, m.maw || 0);
      for (const e of M) { const q = MAT[e.userData.of]; if (q.envMapIntensity !== undefined) e.envMapIntensity = q.envMapIntensity; } fresh = false;
    },
    pulse: (u, speed = 1.6, wide = .16) => m.pulses.reduce((s, q) => s + q.s * q.k * Math.exp(-(((m.t - q.at) * speed - u) ** 2) / wide ** 2) * Math.exp(-(m.t - q.at) * 1.2), 0), // laeuft vom Kopf bis in die Schwanzspitze
    // Angebaute Teile haengen am naechsten Glied statt starr in der Luft
    seat(fit) {
      if (fit === seated) return; m.laden = !!fit; pads.forEach(e => e.removeFromParent()); pads = []; seated = fit; if (!fit) return; const P = o.userData.parts, by = {};
      for (const c of [...fit.children]) { const z = c.position.z, up = SEAT[key]; let n = up ? up(c.position) : z < -4.4 && P.head ? 'head' : 'chest'; if (!up && z > 1.3 && Math.hypot(c.position.x, c.position.y) < 4) for (let i = 1; P['s' + i]; i++) if (restZ(P['s' + i], o) <= z) n = 's' + i; const pad = by[n] ??= (() => { const e = new T.Group(); e.position.copy(restAt(P[n], o)).multiplyScalar(-1); P[n].add(e); pads.push(e); return e; })(); pad.add(c); }
    },
    paint: c => U2.uTone.value.copy(C3(c)),
  };
  const rest = new Map(self.bones.bones.map((b, i) => [b, new T.Vector3().setFromMatrixPosition(dqm.copy(self.bones.boneInverses[i]).invert())])), restAt = b => rest.get(b), restZ = b => rest.get(b).z; m.rest = rest;
  return m;
}
const dqm = new T.Matrix4();
// Fangarme: haengen, schleppen nach und tasten; jedes Glied folgt dem vorigen mit Verzug
function arms(m, p, names, k, drag, side) {
  names.forEach((n, i) => { const f = 1 + (i % 5) * .13; let x = -(m.swim * (.25 + m.effort * .5)) + m.wx * .1 - drag * .1, z = -side * .5 - m.wy * .06; for (let j = 0; j < 3; j++) { const e = p[n + 'abc'[j]]; if (!e) break; const w = m.amp * (.1 + j * .07); e.rotation.x = m.to(n + j + 'x', x * (.5 + j * .28) + Math.sin(m.t * f * .9 + i * 2.1 - j * 1.1) * w + Math.sin(m.t * f * .37 + i) * w * .6, k - j * 9, .32); e.rotation.z = m.to(n + j + 'z', z * (.5 + j * .28) + Math.sin(m.t * f * .71 + i * 1.3 - j * 1.2) * w, k - j * 9, .32); } });
}
// Gelenke des Nexus: Achsen und Ruhelagen einmal aus dem Skelett gelesen
const de0 = new T.Euler(0, 0, 0, 'YXZ'), aim = (v, q) => { de0.set(Math.atan2(v.y, Math.hypot(v.x, v.z)), Math.atan2(-v.x, -v.z), 0); return q.setFromEuler(de0); }, dq1 = new T.Quaternion(), dq0 = new T.Quaternion(), dv0 = new T.Vector3(), dv1 = new T.Vector3(), Z0 = new T.Vector3(0, 0, -1), Z1 = new T.Vector3(0, 0, 1);
function nexusGear(p, m) {
  const at = (n, base) => m.rest.get(p[n]).clone().sub(base ? m.rest.get(p[base]) : new T.Vector3()), Y = new T.Vector3(0, 1, 0), list = (n, f) => Array.from({ length: n }, (_, i) => f(i)), side = v => new T.Vector3().crossVectors(Y, v).normalize();
  return {
    leaf: ['T', 'B'].flatMap(k => list(6, i => { const n = 'leaf' + k + i, q = at(n), e = new T.Vector3(q.x, 0, q.z).normalize(); return { n, i, up: k === 'T', b: p[n], p: q, d: e, axis: side(e) }; })),
    eyes: list(5, i => { const q = at('eye' + i), e = q.clone().normalize(), u = side(e); return { i, k: ['ex' + i, 'ey' + i, 'ez' + i], b: p['eye' + i], p: q, d: e, u, v: new T.Vector3().crossVectors(e, u), x: 0, y: 0, at: i * .4, shut: 0, lids: list(6, k => p['lid' + i + k]).filter(Boolean).map((b, k) => { const h = at('lid' + i + k, 'eye' + i), r = h.addScaledVector(e, -h.dot(e)).normalize(); return { b, k: 'l' + i + k, axis: new T.Vector3().crossVectors(e, r) }; }) }; }),
    claws: list(10, i => p['armA' + i] && { i, a: p['armA' + i], b: p['armB' + i], k: ['ca' + i, 'cb' + i], axis: side(at('armA' + i).normalize()), x: 0, y: 0, at: i * .3 }).filter(Boolean),
    link: list(12, i => { const q = at('link' + i, 'ring'), e = new T.Vector3(q.x, 0, q.z).normalize(); return { i, b: p['link' + i], p: q, d: e, k: ['o' + i, 'f' + i] }; }),
    drone: list(3, k => { const i = k + 1, q = at('drone' + i), hr = q.length(), hd = q.clone().normalize(); return { i, k: ['dw', 'dd', 'dx', 'dy', 'dv', 'dr'].map(s => s + i), b: p['drone' + i], hd, hr, dir0: hd.clone(), dir1: hd.clone(), r0: hr, r1: hr, u: 1, len: 1, wait: 1 + k * 1.7, left: 0, home: true, head: new T.Quaternion(), rate: 0, fins: list(3, j => { const f = at('drone' + i + 'fin' + j, 'drone' + i); f.z = 0; f.normalize(); return { k: 'df' + i + j, b: p['drone' + i + 'fin' + j], axis: new T.Vector3().crossVectors(f, Z1) }; }) }; }),
  };
}
// Gelenke der Schwingen: wie weit jeder Finger zum Falten drehen muss und wer ihn dabei schon mitnimmt
function wingGear(p, m) {
  const at = n => m.rest.get(p[n]), net = { wing: .5, elbow: -.25, wrist: .9, tip: 1.1 };
  return { wing: [['R', 1], ['L', -1]].map(([K, s]) => {
    const arm = ['wing', 'elbow', 'wrist', 'tip'], key = (n, i) => n + K + i;
    return { s, k: ['F', 'T', 'P', 'E', 'H', 'I', 'J'].map(q => q + K), arm: arm.map(n => p[n + K]),
      ray: Array.from({ length: 6 }, (_, i) => { const a = p[key('ray', i) + 'a'], b = p[key('ray', i) + 'b'], e = at(key('ray', i) + 'b').clone().sub(at(key('ray', i) + 'a')), al = Math.atan2(e.x * s, e.z); return { i, a, b, k: ['a', 'b', 'c', 'd'].map(q => key('r' + q, i)), fold: al * .72 - .02, net: net[arm.find(n => p[n + K] === a.parent)], side: Math.sin(al), wide: (i - 2.5) * .035, y: 0 }; }),
      skin: Array.from({ length: 6 }, (_, i) => { const b = p[key('skin', i)]; return { i, b, p: b.position.clone(), k: key('q', i) }; }) };
  }) };
}
const TITAN = {
  ancient_leviathan(p, t, a, m) { // Drachenwal: der Schlag traegt ihn. Kraftvoll und gespannt nach unten, gefaltet und schneller nach oben, dazwischen gleitet er
    const sw = m.swim, e = m.effort, d = m.dead, A = m.amp, dt = m.dt, W = m.wander, N = 9, G = m.gear ??= wingGear(p, m), throe = d > 0 ? smooth(0, .12, d) * (1 - smooth(.3, .55, d)) : 0, limp = smooth(.25, .75, d), live = 1 - limp;
    m.wave += dt * (.8 + e * 1.3);
    if (!m.act && !m.still && !d) { m.next -= dt; if (m.next < 0) { const L = sw > .5 ? ['look', 'look', 'shake'] : ['look', 'roar', 'strike', 'look', 'shake', 'strike']; m.act = { k: m.rage > .5 && sw < .5 ? 'strike' : L[Math.random() * L.length | 0], t: 0, s: Math.random() < .5 ? -1 : 1 }; } }
    const c = m.act; if (c && (c.t += dt) > { look: 3.8, roar: 3.6, strike: 2.4, shake: 1.7 }[c.k]) { m.act = null; m.next = (m.rage > .5 ? 1.5 : 3.5) + Math.random() * 6; }
    const on = k => c?.k === k ? c.t : -1, hump = (x, a, b, c, d) => x < 0 ? 0 : smooth(a, b, x) * (1 - smooth(c, d, x)), look = hump(on('look'), 0, .9, 2.6, 3.8) * (c?.s || 0), roar = Math.max(hump(on('roar'), 0, .8, 2.4, 3.6), a.pow), coil = hump(on('strike'), 0, .75, .85, 1.02), bite = hump(on('strike'), .86, 1.04, 1.25, 2.2), shake = hump(on('shake'), 0, .3, .9, 1.7); m.maw = roar * .9;
    // Takt: Abschlag 56 % der Zeit, Aufschlag kuerzer; nach ein paar Schlaegen folgt ein Gleiten, sein Ende beginnt mit dem Ausholen
    const need = Math.max(0, a.vy) * .6 + a.dash * .2 + m.rage * .4 + (c?.k === 'strike' ? .5 : 0); m.ph ??= Math.random() * .5; m.left ??= 2;
    if (m.rest0 > 0) { m.rest0 -= dt * (1 + need * 4 + (on('strike') > .4 ? 9 : 0)); if (m.rest0 <= 0) { m.ph = .84; m.left = 1 + (Math.random() * (sw > .5 ? 3 : 4) | 0); } }
    else { m.ph += dt / (2.7 - sw * .75 - Math.min(.7, need * .7)) * (1 + W(.8, 3) * .08) * (m.still ? .6 : 1); if (m.ph >= 1) { m.ph -= 1; if (--m.left < 0) m.rest0 = (sw > .5 ? .8 : .9) + Math.random() * (sw > .5 ? 1.5 : 1.9); } }
    const f = m.ph, dn = f < .56 ? f / .56 : 1, upq = f < .56 ? 0 : (f - .56) / .44, glide = m.to('gl', m.rest0 > 0 || d ? 1 : 0, 22, 1), B = (1 - glide) * live, amp = (.86 + need * .25 - sw * .12) * (m.still ? .4 : 1), pull = f < .56 ? Math.sin(Math.PI * Math.pow(dn, .8)) * B : 0, curl = smooth(.5, .7, f) * (1 - smooth(.84, 1, f)) * B * (m.still ? .4 : 1), arc = f < .56 ? 1 - smooth(0, 1, Math.pow(dn, .85)) : smooth(0, 1, upq);
    const theta = mix(-.46 * amp + arc * 1.5 * amp, .14 + W(.7) * .05 * A, glide);
    // Auftrieb: der Rumpf steigt unter dem Abschlag und sinkt, sobald die Schwingen ausholen; Hals und Schweif gleichen es aus
    const lift = m.to('lift', pull * 1.7 - (1 - glide) * .62 - glide * .12, 13, .55) * (1 - sw * .5) * A * live, rise = m.S.lift[1] * A * live, sway = m.to('sw', W(.5) * .8 * (1 - sw), 3, 1) * A;
    const lag = m.lag ??= { x: new Float32Array(N + 1), y: new Float32Array(N + 1) }; for (const [L, v] of [[lag.x, a.vx + look * .25], [lag.y, a.vy * .8 + rise * .28]]) { L[0] = m.ease(L[0], v, 9); for (let i = 1; i <= N; i++) L[i] = m.ease(L[i], L[i - 1], 15); }
    const shove = m.pulse(0, 1.6, .24), nod = m.to('cx', pull * .09 - curl * .05 + coil * .16 - bite * .14 + roar * .1 + m.hit * .1 - throe * .12, 40, .6);
    p.chest.rotation.set(nod, m.to('cy', shove * .3 + Math.sin(m.wave * .43) * .04 * A - m.wy * .015, 36, .6), m.to('cz', sway * .07 + shove * .16 + Math.sin(m.wave * .37) * .03 * A, 26, .55)); p.rib.scale.setScalar(1 + Math.sin(m.breath * .9) * .02 * live + pull * .018 + roar * .03);
    p.neck.rotation.set(m.to('nx', -nod * .75 - rise * .055 + coil * .42 - bite * .3 + roar * .22 + a.vy * .12 - a.fire * .07 + W(.8, 2) * .04 * A - limp * .3 + throe * .3 - sw * .1, 58, .55), m.to('ny', look * .36 - a.vx * .2 + shove * .5 + W(.6) * .08 * A * live, 44, .55), m.to('nz', look * -.12 + shove * .3 - a.vx * .06, 44, .55));
    p.neck.position.z = -1.9 + m.to('npz', coil * .5 - bite * .7, 120, .5);
    p.head.rotation.set(m.to('hx', -nod * .3 - rise * .05 - coil * .2 + bite * .16 + roar * .2 + a.vy * .1 + a.fire * .12 + W(1.1, 4) * .035 * A - limp * .2 + throe * .2 + m.hit * .28 - sw * .12, 84, .46), m.to('hy', look * .34 - a.vx * .16 + W(.9, 1) * .06 * A * live, 62, .5), m.to('hz', look * .1 + W(.6, 3) * .04 * A + roar * Math.sin(t * 21) * .02, 60, .5));
    p.jaw.rotation.x = Math.min(.12, m.to('j', bite > .2 ? .2 : -.06 - Math.max(0, Math.sin(m.breath * .9)) * .035 * A - roar * .62 - coil * .5 - a.fire * .24 - m.hit * .15 - throe * .5 - limp * .15 - m.rage * .08, bite > .1 ? 600 : 100, bite > .1 ? .8 : .55)) + roar * Math.sin(t * 29) * .012;
    // Schwingen
    for (const w of G.wing) {
      const s = w.s, inner = Math.max(0, s * a.vx), outer = Math.max(0, -s * a.vx), F = m.to(w.k[0], Math.min(1.3, curl * .62 + glide * (.1 + limp * .5) + inner * .24 + a.dash * 1.2 + Math.max(0, -a.vy) * .3 + m.hit * .4 + coil * .3) * (1 - a.pow * .9) - roar * .06, 90, .7);
      const T = m.to(w.k[1], mix(theta, .62 + Math.sin(t * 23) * .03, Math.max(roar * .8, a.pow)) * (1 - a.dash * .75) * live + outer * .16 - inner * .2 + coil * .4 - bite * .34 + shake * Math.sin(t * 24) * .06 + s * shove * .3 + throe * Math.sin(t * 19 + s) * .3 + limp * (.85 + s * .12) - a.dash * .1, 100, .72), o = clamp(m.S[w.k[1]][1], -5, 5) * A, up = m.hit * .1;
      const [w1, w2, w3, w4] = w.arm; w1.rotation.set(m.to(w.k[2], -pull * .24 + curl * .26 - a.vy * .16 * (1 - B) + bite * -.2 + a.dash * .1, 70, .6), -s * F * .5, s * (T * .82 + up)); w2.rotation.set(0, s * F * .75, s * m.to(w.k[3], T * .2 - o * .045 - F * .16, 95, .5)); w3.rotation.set(m.to(w.k[4], o * .02, 70, .5), -s * F * 1.15, s * m.to(w.k[5], T * .08 - o * .07 + F * .1, 78, .45)); w4.rotation.set(0, -s * F * .2, s * m.to(w.k[6], -o * .085 + glide * .1, 60, .4));
      // Finger spreizen sich im Abschlag, schliessen sich beim Falten und biegen sich an den Spitzen durch
      for (const q of w.ray) { const i = q.i, y = -s * (F * (q.fold - q.net) - pull * q.wide - a.pow * q.wide), fl = Math.sin(m.wave * (3.1 + i * .17) + i * 1.9 + s) * (.012 + sw * .02 + a.dash * .03) * A; q.a.rotation.set(m.to(q.k[0], o * .035 * (1 - q.side) + fl, 84 - i * 5, .42), y, s * m.to(q.k[1], -o * .03 * q.side, 84 - i * 5, .42)); q.b.rotation.set(m.to(q.k[2], o * .075 * (1 - q.side) + fl * 2.2 + F * .06, 48 - i * 3, .34), 0, s * m.to(q.k[3], -o * .075 * q.side, 48 - i * 3, .34)); q.y = y; }
      // Haut zwischen den Fingern: vom Druck gewoelbt, beim Falten schlaff
      for (const q of w.skin) { q.b.rotation.y = q.i ? (w.ray[q.i - 1].y + w.ray[q.i].y) * .5 : w.ray[0].y * .5; q.b.position.y = q.p.y + m.to(q.k, clamp(-o * .2, -.35, .75) + glide * .2 * live - F * .3 + Math.sin(m.wave * 4.3 + q.i * 1.7 + s) * (.03 + sw * .05) * A, 130, .3); }
    }
    // Schweif: folgt dem Rumpf mit Verzug, die Fluke steuert
    for (let i = 0; i < N; i++) {
      const u = (i + 1) / N, b = p['s' + (i + 1)], k = 50 - u * 26, z = .7 - u * .35, w = (.02 + .07 * u) * (.7 + e * .4 + sw * .3) * A * live;
      b.rotation.x = m.to('x' + i, (1 - sw) * (i < 4 ? -.035 : .03) - nod * .1 + lag.y[i + 1] * (.03 + .07 * u) + Math.sin(m.wave * .9 - u * 4) * w * .8 - m.wx * .012 * (1 + u) - limp * .08 - throe * .06 + a.dash * .015, k, z);
      b.rotation.y = m.to('y' + i, -lag.x[i + 1] * (.03 + .07 * u) + Math.sin(m.wave * .57 - u * 3.4 + m.seed) * w * 1.1 - m.wy * .014 * (1 + u) + m.pulse(u) * .28 + limp * .1 * Math.sin(i * .6 + m.seed), k, z); b.rotation.z = m.to('z' + i, -m.wz * .016 * (.5 + u) - lag.x[i + 1] * .02, k, z);
    }
    for (const [K, s] of [['R', 1], ['L', -1]]) {
      const v = lag.y[N] - lag.y[N - 3]; p['fluke' + K + '1'].rotation.z = s * m.to('u' + K, -v * 1.6 + Math.sin(m.wave * .9 - 4.6) * .14 * A - limp * .3 + .06, 46, .45); p['fluke' + K + '2'].rotation.z = s * m.to('v' + K, -v * 2.2 + Math.sin(m.wave * .9 - 5.4) * .18 * A - limp * .3, 30, .35); p['fluke' + K + '1'].rotation.y = -s * m.to('w' + K, a.dash * .5 + s * a.vx * .2, 40, .6);
      const g = m.wave * .55 + (s > 0 ? 0 : .7), tuck = sw * .3 + a.dash * .6;
      for (let j = 1; j < 4; j++) p['fin' + K + j].rotation.set(j > 1 ? 0 : m.to('fx' + K, Math.cos(g) * .14 * A * live - a.vy * .3 + s * a.vx * .2, 34, .55), -s * m.to('fy' + K + j, tuck * (j === 1 ? .8 : .14), 50, .6), s * m.to('fz' + K + j, Math.sin(g - j * .7) * (.07 + j * .04) * A * live - rise * .02 * j - tuck * .12 + m.hit * .2 - limp * .2, 44 - j * 8, .5));
      for (let j = 1; j < 3; j++) p['back' + K + j].rotation.set(0, -s * m.to('by' + K + j, tuck * .4, 40, .6), s * m.to('bz' + K + j, Math.sin(g - 1.7 - j * .7) * (.08 + j * .04) * A * live - rise * .025 * j - limp * .3, 34 - j * 5, .45));
    }
    const j = (m.hit ** 2 * .2 + m.rage * .02 + throe * .3 + roar * .04) * A; m.o.position.set(sway * .3 + Math.sin(t * 61) * j, lift * .85 + Math.sin(t * 47) * j - limp * 2.4, m.to('oz', m.hit * 1.4 + coil * .8 - bite * 1.5 - pull * sw * .35, 50, .55)); m.o.rotation.set(m.to('ox', -m.hit * .1 + sw * (.2 - a.dash * .1), 50, .7), 0, m.to('or', limp * .7 + shove * .3, 30, .7));
  },
  planet_eater(p, t, a, m) { // Raubfisch: eine Welle laeuft vom Schaedel in den Schweif, der Kopf bleibt ruhig, alles Schwere zieht nach
    const N = 14, sw = m.swim, e = m.effort, d = m.dead, A = m.amp, dt = m.dt, lag = m.lag ??= { x: new Float32Array(N + 1), y: new Float32Array(N + 1) };
    m.wave += dt * (.85 + e * 2.3) * (1 + m.wander(.9) * .16);
    for (const [k, v] of [['x', a.vx], ['y', a.vy]]) { const L = lag[k]; L[0] = m.ease(L[0], v, 9); for (let i = 1; i <= N; i++) L[i] = m.ease(L[i], L[i - 1], 26); } // die Kurve wandert durch den Leib
    // Eigenleben: ab und zu schaut er sich um, reisst das Maul auf, schnappt zu oder schlaegt mit dem Schweif
    if (!m.still && !d) { m.next -= dt; if (m.next < 0 && !m.act) { const L = sw > .5 ? ['look', 'flick', 'look'] : ['look', 'snap', 'roar', 'flick', 'look', 'snap']; m.act = { k: m.rage > .5 && sw < .5 ? 'snap' : L[Math.random() * L.length | 0], t: 0, s: Math.random() < .5 ? -1 : 1 }; } if (m.act && (m.act.t += dt) > { look: 3.4, snap: 1.9, roar: 3.2, flick: 1.6 }[m.act.k]) { m.act = null; m.next = (m.rage > .5 ? 1.5 : 3.5) + Math.random() * 6; } }
    const c = m.act, on = k => c?.k === k ? c.t : -1, hump = (x, a, b, c, d) => x < 0 ? 0 : smooth(a, b, x) * (1 - smooth(c, d, x)), look = hump(on('look'), 0, .8, 2.3, 3.4) * (c?.s || 0), roar = Math.max(hump(on('roar'), 0, .7, 2.2, 3.2), a.pow), coil = hump(on('snap'), 0, .55, .72, .84), bite = hump(on('snap'), .7, .84, 1, 1.7), flick = hump(on('flick'), 0, .5, .6, .85), whip = hump(on('flick'), .6, .8, .95, 1.6);
    m.maw = Math.max(roar * .8, coil * .7); if (on('snap') > .84 && !c.done) { c.done = 1; m.pulses.push({ at: t, s: c.s, k: .55 }); }
    const throe = d > 0 ? smooth(0, .12, d) * (1 - smooth(.35, .6, d)) : 0, limp = smooth(.3, .8, d), live = 1 - limp;
    // Wirbelsaeule
    const curl = 1 - sw;
    for (let i = 0; i < N; i++) {
      const u = (i + 1) / N, b = p['s' + (i + 1)], k = 58 - u * 30, z = .72 - u * .4, w = (.022 + .115 * Math.pow(u, 1.25)) * (.62 + e * .5 + sw * .75) * A * live;
      const pull = m.pulse(u), roll = i > 3 && i < 11 ? 1 : 0;
      let yaw = Math.sin(m.wave - u * 5) * w + Math.sin(m.wave * .53 - u * 3.1 + m.seed) * w * .35 - lag.x[i + 1] * (.02 + .055 * u) - m.wy * .011 * (1 + u) + pull * .3 + (flick * .16 - whip * .24) * (c?.s || 0) * u + look * .03 * (1 - u) + limp * .13 * Math.sin(i * .5 + m.seed) + throe * Math.sin(t * 23 + i * 1.7) * .07;
      let pit = curl * (roll ? -.43 + m.wander(1.1, i * .12) * .03 * A : i >= 11 ? .3 : -.04) + sw * (i < 6 ? .012 : i < 11 ? -.03 : -.09) + Math.sin(m.wave * .61 - u * 3.7 + 1) * w * .42 + lag.y[i + 1] * (.02 + .045 * u) - m.wx * .012 * (1 + u) + a.pow * -.035 - throe * .13 + limp * .07 + (coil * .04 - bite * .05) * (1 - u) - roar * .02 * (1 - u) + flick * curl * .05 * u;
      b.rotation.y = m.to('y' + i, yaw, k, z); b.rotation.x = m.to('x' + i, pit, k * .85, z + .1); b.rotation.z = m.to('z' + i, -m.wz * .016 * (.6 + u) - lag.x[i + 1] * .02 + Math.sin(m.wave - u * 4.2 + .9) * w * .3, k * .8, z);
    }
    // Brust, Hals und Schaedel: der Kopf gleicht die Welle aus und schaut voraus, vor dem Biss zieht er sich zurueck
    const sway = Math.sin(m.wave + .5) * .05 * A * (1 + e * .5) * live, shove = m.pulse(0, 1.6, .22);
    p.chest.rotation.set(m.to('cx', Math.sin(m.wave * .61 + .7) * .03 * A + coil * .1 - bite * .08 - roar * .1 + throe * .1, 40, .6), m.to('cy', sway + shove * .3, 40, .6), m.to('cz', Math.sin(m.wave * .5) * .05 * A * live + shove * .12, 26, .5));
    p.neck.rotation.set(m.to('nx', coil * .34 - bite * .2 + roar * .16 + a.vy * .1 - a.fire * .05 + m.wander(.8, 2) * .04 * A + throe * .3 - limp * .22, 70, .5), m.to('ny', -sway * 1.3 - a.vx * .16 + look * .34 + shove * .5 + m.wander(.7) * .07 * A * live, 46, .55), m.to('nz', look * -.12 + shove * .3, 46, .55));
    p.head.rotation.set(m.to('hx', -coil * .12 + bite * .12 + roar * .2 + a.vy * .12 + a.fire * .1 + m.wander(1.1, 4) * .035 * A + throe * .24 - limp * .2 + m.hit * .3, 90, .45), m.to('hy', -sway * .7 - a.vx * .14 + look * .3 + m.wander(.9, 1) * .05 * A * live, 62, .5), m.to('hz', -a.vx * .08 + look * .1 + m.wander(.6, 3) * .04 * A + roar * Math.sin(t * 19) * .02, 60, .5));
    const shut = .24 + Math.sin(m.breath * .9) * .025 * A - m.rage * .16 - curl * .13; p.jaw.rotation.x = Math.min(.5, m.to('j', bite > .2 ? .55 : shut - roar * .42 - coil * .4 - a.fire * .2 - m.hit * .12 - throe * .45 - limp * .1, bite > .1 ? 700 : 110, bite > .1 ? .8 : .55)) + roar * Math.sin(t * 27) * .012;
    p.rib.scale.setScalar(1 + (Math.sin(m.breath) + .35 * Math.sin(m.breath * 2 + .6)) * .022 * live + roar * .03); p.neck.position.z = -1.9 + m.to('nz2', coil * .45 - bite * .55, 120, .5);
    // Flossen rudern mit Verzug von der Schulter zur Spitze, beim Ausweichen liegen sie an
    for (const [K, s] of [['R', 1], ['L', -1]]) {
      const f = m.wave * .5 + (s > 0 ? 0 : .5), beat = q => Math.sin(q + .45 * Math.sin(q)), fold = a.dash * (1 - sw * .15);
      for (let j = 1; j < 4; j++) { const g = p['fin' + K + j], w = (.1 + j * .055) * (1 + e * .5) * A * live; g.rotation.z = m.to('f' + K + j, s * (beat(f - j * .75) * w + (j === 1 ? .1 * sw - limp * .5 : 0) + a.vy * -.12 + m.hit * .2 + throe * .25) - a.vx * .1 - m.wz * .02 * j, 44 - j * 9, .5); g.rotation.y = m.to('g' + K + j, -s * (fold * (j === 1 ? .75 : .16) + Math.max(0, Math.cos(f - j * .6)) * .06 * A), 60 - j * 10, .6); if (j === 1) g.rotation.x = m.to('h' + K, Math.cos(f) * .2 * A * live - a.vy * .3 + s * a.vx * .22, 34, .55); }
      for (let j = 1; j < 3; j++) { const g = p['back' + K + j]; g.rotation.z = m.to('b' + K + j, s * (beat(f - 1.9 - j * .7) * (.1 + j * .05) * A * live - limp * .4 - a.vy * .1) - m.wz * .02 * j, 34 - j * 6, .45); g.rotation.y = m.to('d' + K + j, -s * fold * .45, 44, .6); }
    }
    arms(m, p, m.T1 ??= Array.from({ length: 16 }, (_, i) => 't' + 'RL'[i >> 3] + i % 8).filter(n => p[n + 'a']), 40, a.vy, a.vx); arms(m, p, m.T2 ??= Array.from({ length: 10 }, (_, i) => 'u' + 'RL'[i / 5 | 0] + i % 5).filter(n => p[n + 'a']), 34, a.vy, a.vx);
    const j = (m.hit ** 2 * .22 + m.rage * .02 + throe * .3 + roar * .05) * A; m.o.position.set(Math.sin(t * 61) * j, Math.sin(m.wave * .5) * .28 * A + Math.sin(t * 47) * j - limp * 2.4, m.to('oz', m.hit * 1.5 + coil * .9 - bite * 1.7, 60, .5)); m.o.rotation.set(m.to('ox', -m.hit * .12 + sw * (.36 - a.dash * .2), 60, .7), 0, m.to('or', limp * .8 + shove * .35, 30, .7));
  },
  rogue_ai_nexus(p, t, a, m) { // Maschine: alles faehrt in Zuegen, mit Anlauf, Einrasten und kurzem Nachzittern; nichts wabert
    const sw = m.swim, d = m.dead, A = m.amp, dt = m.dt, off = smooth(.1, .5, d), G = m.gear ??= nexusGear(p, m), roll = () => Math.random(); m.wave += dt;
    if (!m.act && !m.still && !d) { m.next -= dt; if (m.next < 0) { const L = sw > .5 ? ['scan', 'index'] : ['scan', 'index', 'purge', 'gyro', 'scan']; m.act = { k: L[roll() * L.length | 0], t: 0, s: roll() < .5 ? -1 : 1 }; } }
    const c = m.act; if (c && (c.t += dt) > ({ scan: 5.2, index: 3.6, purge: 3.4, gyro: 4.4, burst: 2.6 }[c.k])) { m.act = null; m.next = (m.rage > .5 ? .8 : 2) + roll() * 4; }
    const on = k => c?.k === k ? c.t : -1, scan = on('scan'), index = on('index'), purge = on('purge'), gyro = on('gyro'), burst = on('burst'), wide = Math.max(a.pow, burst > 0 && burst < 1.9 ? 1 : 0), guard = a.dash > .2 || m.hit > .5, rattle = (m.hit ** 2 * .05 + m.rage * .004) * A;
    if (m.struck) for (const q of G.eyes) q.at = Math.min(q.at, t + roll() * .3);
    // Kern: Lage geregelt ohne Ueberschwingen; nur beim Kreiseltest und nach Treffern verlaesst er die Achse
    const g = gyro > 0 ? gyro < 1.2 ? 1 : gyro < 2.4 ? -.6 : 0 : 0;
    p.core.rotation.set(m.to('kx', -a.vy * .16 + m.hit * .12, 60, 1) + m.servo('gx', g * .34, .7) + off * .4, m.to('ky', -a.vx * .2, 60, 1) + m.servo('gy', g * .5 * (c?.s || 1), .8), m.to('kz', -a.vx * .12, 50, 1) + m.servo('gz', gyro > 1.2 && gyro < 3.2 ? .26 : 0, .6) + off * .3);
    p.core.position.set(Math.sin(t * 71) * rattle * 2, Math.sin(t * 57) * rattle * 2, m.to('kw', a.fire * .22, 300, .7));
    // Huelle: zwoelf Blaetter mit eigenem Takt; bei Gefahr schlagen sie zu
    for (const q of G.leaf) {
      const i = q.i, v = i * .13 + (q.up ? 0 : .4); let o = 0; if (scan > v && scan < v + 2.3) o = .2; if (purge > .15 + (i % 3) * .1 && purge < 1.5 + i * .14) o = .42; if (wide > .5) o = .5; else if (m.rage > .5) o = (Math.floor(t * 1.4) + i) % 3 ? .06 : .2; if (guard) o = 0; o *= m.laden ? .5 : 1; if (m.still) o *= .5;
      const w = m.servo(q.n, o, guard ? .14 : wide > .5 ? .3 + i * .03 : .55, .05) + off * .55 + Math.sin(t * (63 + i * 5) + i) * rattle; q.b.quaternion.setFromAxisAngle(q.axis, w * (q.up ? 1 : -1)); q.b.position.copy(q.p).addScaledVector(q.d, w * .8);
    }
    // Augen: springen von Ziel zu Ziel, beim Schuss rucken sie zurueck; Lamellen blinzeln und schuetzen
    for (const q of G.eyes) {
      if (t > q.at && !d) { q.at = t + (sw > .5 ? .7 : 1.1) + roll() * 2.4; const k = m.still ? .08 : .3; q.x = (roll() - .5) * 2 * k; q.y = (roll() - .5) * 2 * k; if (roll() < .3) q.shut = t + .24; }
      const lock = a.fire > .1 && q.i < 3 ? 0 : 1; q.b.quaternion.setFromAxisAngle(q.u, m.servo(q.k[0], q.x * lock, .2, .06)).multiply(dq0.setFromAxisAngle(q.v, m.servo(q.k[1], q.y * lock, .2, .06))); q.b.position.copy(q.p).addScaledVector(q.d, m.servo(q.k[2], wide > .5 ? .5 : scan > .4 + q.i * .2 && scan < 3.6 ? .32 : 0, .4) - (q.i < 3 ? a.fire * .4 : 0));
      const shut = guard || t < q.shut || q.shut === undefined; q.lids.forEach((l, k) => { const w = m.servo(l.k, shut ? -1.42 : wide > .5 ? 1.05 : a.fire > .1 ? -.2 : .62, shut ? .12 : .26 + k * .025, .05) + off * .6; l.b.quaternion.setFromAxisAngle(l.axis, w); });
    }
    for (const [n, s] of [['capT', 1], ['capB', -1]]) { p[n].position.y = 4.14 * s + s * m.servo(n, wide > .5 ? .9 : purge > .3 && purge < 2.4 || scan > .2 && scan < 4 ? .5 : 0, .45); p[n].rotation.y = m.servo(n + 'r', m.act ? s * Math.floor(c.t * 1.1) * TAU / 12 : m.V[n + 'r']?.b || 0, .4, .06); }
    // Greifer: greifen, halten, setzen ab
    for (const q of G.claws) { if (t > q.at && !d) { q.at = t + 1 + roll() * 3.5; const k = m.still ? .25 : 1; q.x = (roll() - .5) * .9 * k; q.y = (roll() - .5) * 1.5 * k; } q.a.quaternion.setFromAxisAngle(q.axis, m.servo(q.k[0], sw > .5 ? q.x - .35 : q.x, .5) + off * .5); q.b.quaternion.setFromAxisAngle(q.axis, m.servo(q.k[1], q.y, .42) - off * .8); }
    // Ring: laeuft gleichmaessig, haelt als Kreisel dagegen; beim Schalten heben die Glieder nacheinander ab, drehen sich halb und rasten ein
    if (index >= 0 && !c.go) { c.go = 1; m.turns = (m.turns || 0) + c.s; } const spun = m.drift = (m.drift || 0) + dt * (.12 + m.rage * .35 + sw * .1) * (m.still ? .35 : 1) * (1 - off);
    p.ring.rotation.set(m.to('rx', a.vy * .16 + Math.sin(t * .23) * .05 * A, 26, 1) + m.servo('rgx', gyro > .5 && gyro < 3 ? .3 : 0, .8) + off * .5, spun + a.spin + m.servo('rgy', (m.turns || 0) * TAU / 12, .9, .02), m.to('rz', a.vx * .22 + Math.cos(t * .19) * .05 * A, 26, 1) - off * .35);
    p.ring.position.set(Math.sin(t * 67) * rattle, -1.1 + Math.sin(t * 59) * rattle, 0);
    for (const q of G.link) {
      const i = q.i, up = index > .1 + i * .09 && index < 1.5 + i * .09, o = m.servo(q.k[0], wide > .5 ? i % 2 ? 1.1 : .5 : up ? .85 : 0, wide > .5 ? .28 : .34, .05), f = index > .45 + i * .09 && c?.f !== undefined ? 1 : 0; if (index >= 0) { c.f ??= 1; if (f && !(q.done === c)) { q.done = c; q.flips = (q.flips || 0) + 1; } }
      q.b.quaternion.setFromAxisAngle(q.d, m.servo(q.k[1], (q.flips || 0) * Math.PI, .5, .02) + off * d * (i % 2 ? 2 : -1.6)); q.b.position.copy(q.p).addScaledVector(q.d, o + d * d * (4 + i % 4 * 1.5) + m.hit * (i % 3) * .06); q.b.position.y += (wide > .5 || o > 1 ? (i % 2 ? .5 : -.4) * Math.min(1, o) : 0) + d * d * Math.sin(i * 2.3) * 5;
    }
    // Drohnen: jede hat ihren Auftrag, faehrt ihn in Etappen ab und kehrt an ihren Platz zurueck; im Gefecht sofort
    const call = sw > .5 || a.dash > .1 || m.rage > .5 || m.still || d > 0;
    for (const q of G.drone) {
      q.u += dt / q.len; if (q.u >= 1) { q.dir0.copy(q.dir1); q.r0 = q.r1; if (q.wait > 0 && !(call && !q.home)) { q.wait -= dt; q.u = 1; } else if (call ? !q.home : true) { q.left = q.left > 0 && !call ? q.left - 1 : 0; if (q.left > 0) { q.dir1.set(roll() - .5, (roll() - .5) * .9, roll() - .5).normalize().multiplyScalar(.75).add(q.hd).normalize(); q.dir1.y = Math.sign(q.hd.y) * Math.max(.42, Math.abs(q.dir1.y)); q.dir1.normalize(); /* nie durch die Ringebene */ q.r1 = 7.6 + roll() * 2; q.home = false; q.wait = .3 + roll() * 1.4; } else if (!q.home) { q.dir1.copy(q.hd); q.r1 = q.hr; q.home = true; q.wait = 1.5 + roll() * 4; q.left = 0; } else q.left = 2 + (roll() * 3 | 0); q.len = Math.max(call ? .35 : .8, q.dir0.angleTo(q.dir1) * (call ? .5 : 1.25)); if (q.left || !q.home || q.r0 !== q.r1) q.u = 0; } }
      const u = clamp(q.u), e = u * u * u * (u * (u * 6 - 15) + 10), v = 30 * u * u * (1 - u) * (1 - u) / 1.9 * (q.dir0.distanceTo(q.dir1) > .05 ? 1 : 0), r = mix(q.r0, q.r1, e) * (1 + m.to(q.k[0], wide > .5 ? .3 : 0, 30, 1) - m.to(q.k[1], a.dash > .2 ? .22 : 0, 60, 1)) + d * d * 7;
      dv0.copy(q.dir0).lerp(q.dir1, e).normalize(); q.b.position.copy(dv0).multiplyScalar(r); q.b.position.x += m.to(q.k[2], -a.vx * 1.1, 24 + q.i * 7, .8); q.b.position.y += m.to(q.k[3], -a.vy * .9, 24 + q.i * 7, .8); q.b.position.z += sw * 1.2;
      // Blick: unterwegs in Fahrtrichtung, am Platz auf das Ziel; gedreht wird mit begrenzter Drehzahl
      if (v > .25 && !call) dv1.copy(q.dir1).sub(q.dir0).normalize(); else dv1.copy(dv0).multiplyScalar(.28).add(Z0); aim(dv1, dq1); q.rate = m.ease(q.rate, m.jump ? 1e3 : Math.min(5, q.head.angleTo(dq1) * 9), 14); q.head.rotateTowards(dq1, q.rate * Math.max(dt, .001)); q.b.quaternion.copy(q.head).multiply(dq0.setFromAxisAngle(Z0, a.spin * .6 + q.i + m.servo(q.k[5], q.home ? 0 : q.left * TAU / 3, .6, .03) + d * 5));
      q.fins.forEach((f, k) => f.b.quaternion.setFromAxisAngle(f.axis, m.servo(f.k, v > .3 || a.dash > .1 ? -.5 : wide > .5 ? .7 : .22, .24 + k * .04, .06)));
    }
    m.o.position.set(0, m.to('oy', Math.sin(t * .4) * .14 * A, 20, 1) - off * 1.5, m.to('oz', m.hit * 1.2, 80, .8)); m.o.rotation.set(0, 0, 0);
  },
  void_titan(p, t, a, m) { // Riese aus Stahl: jede Bewegung beginnt im Becken und laeuft ueber Rumpf und Schulter in Arm und Klinge
    const sw = m.swim, e = m.effort, d = m.dead, A = m.amp, dt = m.dt, W = m.wander; m.wave += dt * (.7 + e * 1.5);
    const lx = m.to('lx', a.vx, 16, .8), ly = m.to('ly', a.vy, 16, .8), throe = d > 0 ? smooth(0, .1, d) * (1 - smooth(.3, .55, d)) : 0, limp = smooth(.25, .7, d), live = 1 - limp;
    // Hieb: im Kampf kurz ausgeholt, in Ruhe schwer und langsam; jeder zweite kommt von unten zurueck
    if (a.cut > (m.cut || 0) + .3) { m.side = -(m.side || -1); m.act = { k: 'blow', t: 0, s: m.side, q: 1 }; } m.cut = a.cut;
    if (!m.act && !m.still && !d) { m.next -= dt; if (m.next < 0) { const L = sw > .5 ? ['look', 'look', 'roll'] : ['look', 'blow', 'roll', 'look', 'blow', 'flex']; m.act = { k: L[Math.random() * L.length | 0], t: 0, s: Math.random() < .5 ? -1 : 1 }; if (m.act.k === 'blow') m.act.s = 1; } }
    const c = m.act; if (c && (c.t += dt) > (c.k === 'blow' ? c.q ? 1.2 : 3.4 : { look: 3.8, roll: 2.6, flex: 3.6 }[c.k])) { m.act = null; m.next = (m.rage > .5 ? 1 : 3) + Math.random() * 6; }
    const on = k => c?.k === k ? c.t : -1, hump = (x, a, b, c, d) => x < 0 ? 0 : smooth(a, b, x) * (1 - smooth(c, d, x)), T4 = c?.q ? [0, .09, .11, .24, .5, 1.2] : [0, .95, 1.15, 1.45, 1.95, 3.4], lag = c?.q ? .5 : 1;
    // Glied mit Verzug v: w = ausgeholt, k = durchgezogen
    const blow = v => { const x = on('blow'); if (x < 0) return [0, 0]; const q = x - v * lag, env = smooth(T4[0], T4[1], q) * (1 - smooth(T4[4], T4[5], q)), k = smooth(T4[2], T4[3], q); return c.s > 0 ? [env * (1 - k), env * k] : [env * k, env * (1 - k)]; };
    const [w0, k0] = blow(0), [w1, k1] = blow(.05), [w2, k2] = blow(.1), [w3, k3] = blow(.15), [w4, k4] = blow(.2), [w5, k5] = blow(.27), mid = 4 * w3 * k3, hard = c?.k === 'blow' ? c.q ? 5 : 2 : 1, tw = c?.q ? 1 : .65;
    const look = hump(on('look'), 0, .9, 2.6, 3.8) * (c?.s || 0), roll = hump(on('roll'), 0, .7, 1.2, 2.4), flex = Math.max(hump(on('flex'), 0, 1, 2.2, 3.5), a.pow), shove = m.pulse(0, 1.6, .24), shove2 = m.pulse(.25, 1.6, .24), still = (1 - sw) * live;
    // Atem und Standbein: das Becken wandert ueber ein Bein, die Schultern halten dagegen
    const br = Math.sin(m.breath * .95), in1 = (br + .3 * Math.sin(m.breath * 1.9 + .5)) * live, sway = m.to('sway', W(.62) * 1.25, 3, .9) * A * still;
    const hy = m.to('hy', w0 * .2 - k0 * tw * .28 + look * .1 - lx * .12 - m.wy * .03 + shove2 * .3 + W(.5, 3) * .05 * A, 60 * hard, .7), by = m.to('by', w1 * .22 - k1 * tw * .28 + look * .1 + shove * .3, 64 * hard, .62), cy = m.to('cy', w2 * .34 - k2 * tw * .38 + look * .16 - lx * .1 + shove * .4 - sway * .12, 66 * hard, .55);
    p.hips.position.set(sway * .42 + k0 * .3, -1.5 - Math.abs(sway) * .12 - k0 * .35 - m.hit * .3, .1 + w0 * .4 - k0 * .5);
    p.hips.rotation.set(m.to('hx', sw * -.06 - ly * .1 - k0 * .12 + m.hit * .16 + throe * .2, 46 * hard, .7), hy, m.to('hz', sway * .1 - lx * .1 - m.wz * .02, 40, .65));
    p.belly.rotation.set(m.to('bx', w1 * .1 - k1 * .16 - flex * -.06 + m.hit * .1 - limp * .15 + in1 * .012 * A, 56 * hard, .6), by, m.to('bz', -sway * .09 + lx * .06 + shove * .1, 40, .55));
    p.chest.rotation.set(m.to('cx', w2 * .16 - k2 * .26 + flex * .16 + a.fire * .09 + ly * .08 + in1 * .022 * A + m.hit * .14 - throe * .3 - limp * .3 - m.wx * .02, 60 * hard, .5), cy, m.to('cz', -sway * .13 + lx * .1 + w2 * .1 - k2 * .12 + shove * .16 + roll * (c?.s || 0) * .08, 44, .5)); p.chest.scale.setScalar(1 + in1 * .012 + flex * .02);
    // Der Kopf bleibt am Ziel, waehrend der Rumpf arbeitet, und gibt erst spaet nach
    p.neck.rotation.set(m.to('nx', -w2 * .1 + k2 * .18 + sw * .2 + ly * .12 + a.fire * -.05 - flex * .1 - limp * .4 + throe * .3 + m.hit * .24, 70, .5), m.to('ny', -(hy + by + cy) * .5 * live + look * .36 + W(.8) * .07 * A * live, 52, .55), m.to('nz', -lx * .1 + look * -.05 + shove * .3, 50, .5));
    p.head.rotation.set(m.to('ex', sw * .16 + ly * .1 + W(1, 2) * .045 * A * live - in1 * .02 * A + flex * .16 - limp * .3 + m.hit * .2, 80, .45), m.to('ey', -(hy + by + cy) * .42 * live + look * .42 - lx * .12 + W(.9, 1) * .06 * A * live, 66, .5), m.to('ez', look * .06 + W(.7, 4) * .04 * A - lx * .06 + shove * .25, 60, .45));
    for (const [K, s] of [['R', 1], ['L', -1]]) {
      const L = s < 0, w = L ? 1 : 0, off = L ? 0 : 1.9, wv = m.wave * .8 + off, ch = m.S.cy[1], idle = Math.sin(m.wave * .9 + off) * .05 * A * live;
      // Schulterguertel hebt sich mit dem Atem und geht dem Arm voraus
      const pd = p['pad' + K]; pd.rotation.set(m.to('px' + K, w * (w2 * -.2 + k2 * .3) + a.fire * .1 + roll * .28, 70 * hard, .55), m.to('py' + K, w * (w2 * .15 - k2 * .3) - s * flex * .14, 70 * hard, .6), m.to('pz' + K, s * (in1 * .035 * A + flex * .16 + w * w2 * .34 + roll * .12 - m.hit * .1 - limp * .2), 60 * hard, .5)); pd.position.y = 2.6 + in1 * .05 * A;
      // Arme: am Leib in Ruhe, im Flug nach hinten gelegt; der Gegenarm balanciert den Hieb
      const x = w * (-w3 * .55 + k3 * .75 + mid * .7) + (1 - w) * (w2 * .5 - k2 * .75) + idle + sw * (-.28 - e * .14) - a.dash * .3 + flex * -.3 + ly * .22 - m.wx * .05 + throe * (.6 + .3 * Math.sin(t * 17 + off)) - m.hit * .25 + (L ? .06 : .12) * still, o = w * (w3 * 1.35 - k3 * .72) + (1 - w) * (k2 * .5 + w2 * .1) - .36 + sw * .12 - a.dash * .24 + flex * .62 + in1 * .03 * A + s * (lx * .2 - m.wz * .06) + m.hit * .2 + limp * .25, y = w * (w3 * -.2 + k3 * -.5) - ch * .03 + s * flex * .2;
      p['arm' + K + '1'].rotation.set(m.to('a' + K, x, 74 * hard, .5), m.to('b' + K, y, 60 * hard, .5), s * m.to('c' + K, o, 70 * hard, .55));
      const el = (L ? .34 : .42) + W(.7, off) * .07 * A * live + sw * .28 + a.dash * .7 + w * (w3 * .5 - k3 * .24) + (1 - w) * (w2 * .5 + k2 * .5) + flex * .5 + roll * .2 + Math.sin(wv - .8) * .04 * A - limp * .3;
      p['arm' + K + '2'].rotation.set(m.to('d' + K, el, 80 * hard, .45), m.to('e' + K, -s * .1 - ch * .02, 60, .5), s * m.to('f' + K, w * (w4 * .95 - k4 * .1) + flex * .35, 70 * hard, .5));
      p['hand' + K].rotation.set(m.to('g' + K, L ? -.42 + sw * -.2 + w5 * 1.15 - k5 * .1 + flex * .5 : -.12 + W(.9, 7) * .12 * A - k2 * .3, 70 * hard, .42), m.to('h' + K, L ? w5 * -.2 + sw * .1 : 0, 60 * hard, .45), m.to('i' + K, s * (W(.8, off + 2) * .06 * A) - ch * .02, 60, .45));
      p['fist' + K].rotation.z = L ? 0 : -m.to('grip', .12 + .1 * W(1.1, 8) * A + flex * .75 + roll * .4 + m.rage * .3 - sw * .1 + throe * .5, 60, .6);
      // Beine: Standbein gestreckt, Spielbein gebeugt; im Flug ziehen sie nach
      const load = clamp(.5 + s * sway * .6), bend = still * (.12 + (1 - load) * .32) + sw * (.42 + (L ? .16 : 0)) + a.dash * (L ? .8 : .45) + k0 * (L ? .45 : .15) + m.hit * .4 + flex * .1 + throe * .5 + limp * .4 + Math.max(0, ly) * .1;
      p['leg' + K + '1'].rotation.set(m.to('j' + K, bend * .52 - sw * (.24 + (L ? -.1 : .06)) + (L ? .06 : -.05) * still + k0 * (L ? .25 : -.35) - w0 * (L ? .2 : -.1) - ly * .26 + Math.sin(m.wave + off) * (.03 + sw * .05) * A * live - m.wx * .05, 34, .5), m.to('k' + K, -hy * .5 - s * .08, 40, .6), m.to('l' + K, s * (.02 + a.dash * -.04 + flex * .08 + k0 * .1) - sway * .13 + lx * .2 - m.wz * .05, 32, .5));
      p['leg' + K + '2'].rotation.x = -m.to('m' + K, bend + Math.sin(m.wave + off - .9) * (.03 + sw * .07) * A * live, 38, .42); p['leg' + K + '2'].rotation.z = m.to('n' + K, lx * .1 - m.wz * .03, 30, .45);
      p['foot' + K].rotation.set(m.to('o' + K, -.12 - sw * .5 + bend * .3 + Math.sin(m.wave + off - 1.6) * .05 * A, 44, .45), 0, -s * .04);
      const G = p['gun' + K]; G.rotation.set(m.to('q' + K, W(.6, off + 3) * .12 * A + a.fire * .16 + ly * .1 - limp * .5, 90, .4), m.to('r' + K, W(.55, off + 5) * .14 * A - look * -.2 - cy * .4, 50, .55), 0); G.position.z = .8 + m.to('u' + K, a.fire * .75, 260, .5);
    }
    // Die Klinge ist schwer: sie bleibt beim Ausholen zurueck und zieht den Arm am Ende noch weiter
    p.sword.rotation.set(m.to('sx', -.34 - sw * .5 + w5 * .5 - k5 * .1 - m.S.aL[1] * .05 + limp * -.4, 46 * hard, .4), m.to('sy', (.2 + sw * .15) + w5 * .3 - k5 * .55 - m.S.cy[1] * .06 - lx * .1, 46 * hard, .4), 0);
    // Stoff: jedes Glied haengt am vorigen, der Fahrtwind hebt ihn, jede Drehung laeuft durch bis zum Saum
    const wind = sw * (.5 + e * .32) + a.dash * .5, turn = m.S.cy[1] * .05 + m.S.hy[1] * .05 + m.wy * .09, lift = ly * .3 + m.wx * .05;
    for (const [n, N, s, f] of [['capeR', 5, 1, 0], ['capeL', 5, -1, 2.3], ['coatR', 3, 1, 4.1], ['coatL', 3, -1, 5.2], ['flap', 2, 0, 3]]) for (let j = 1; j <= N; j++) {
      const u = j / N, b = p[n + j], back = n === 'flap' ? .35 : 1, fl = Math.sin(m.wave * (2.1 + sw * 1.7) - j * 1.05 + f) * (.035 + wind * .07) * (.4 + u) * A + Math.sin(m.wave * 1.13 - j * .7 + f * 2) * .05 * u * A;
      b.rotation.x = m.to(n + j + 'x', Math.min(j === 1 ? .02 : .12, -wind * back * (.34 - u * .1) + lift * .4 * u + fl - m.S.hx[1] * .02 + m.hit * -.1 - flex * .12 * back - limp * .1), 46 - j * 5, .34); b.rotation.z = m.to(n + j + 'z', -lx * .16 * (.5 + u) + turn * (.5 + u) + s * (wind * .05 + flex * .1) + Math.sin(m.wave * 1.6 - j * .9 + f) * .04 * A, 40 - j * 4, .34); b.rotation.y = m.to(n + j + 'y', Math.sin(m.wave * 1.4 - j * .8 + f) * .1 * A * (.3 + wind) + turn * .4, 40, .4);
    }
    // Truemmer: jede Schale hat ihre Bahn, bleibt beim Ausweichen zurueck und wird vom Hieb verweht
    const L = m.bits ??= Array.from({ length: 14 }, (_, i) => p['bit' + i]).filter(Boolean).map((b, i) => { const q = m.rest.get(b); return { b, r: Math.hypot(q.x, q.z), a: Math.atan2(q.z, q.x), y: q.y, f: .5 + (i * 7 % 5) * .13, i }; });
    m.drift = (m.drift || 0) + dt * (.1 + m.rage * .3 + a.pow * 1.4) * (m.still ? .3 : 1); const push = m.to('push', a.pow * .4 + m.hit * .25 - a.dash * .2 + (k3 + mid) * .12 + d * .8, 30, .45), gx = m.to('gx', -a.vx * 1.5, 14, .5), gy = m.to('gy', -a.vy * 1.2, 14, .5);
    for (const q of L) { const n = q.a + m.drift * (.6 + q.f), r = q.r * (1 + push * (.7 + q.f * .5)) + Math.sin(t * q.f + q.i) * .25 * A; q.b.position.set(Math.cos(n) * r + gx * q.f * 1.4, q.y * (1 + push * .4) + Math.sin(t * q.f * .9 + q.i * 2) * .4 * A + gy * q.f * 1.4, Math.sin(n) * r + sw * q.f * 1.6); q.b.rotation.set(m.drift * 1.7 * q.f + Math.sin(t * .4 * q.f + q.i) * .4 * A, -(n - q.a) + Math.sin(t * .3 + q.i) * .3 * A, m.drift * q.f + Math.cos(t * .37 * q.f + q.i) * .4 * A); }
    const j = (m.hit ** 2 * .16 + m.rage * .015 + throe * .2 + a.pow * .03) * A; m.o.position.set(Math.sin(t * 61) * j, Math.sin(m.wave * .55) * .24 * A + Math.sin(t * 47) * j - limp * 2, m.to('oz', m.hit * 1.2 + a.fire * .25 + w0 * .5 - k0 * .9, 60, .5)); m.o.rotation.set(m.to('ox', -m.hit * -.08 + limp * .5, 30, .7), 0, m.to('or', limp * -.55 + shove * .2, 24, .7));
  },
};
// Blitze: Anker als [Teil, x, y, z] -> [Teil, x, y, z]; zucken alle paar Bilder neu
const ARCS = {
  ancient_leviathan: ['R', 'L'].flatMap((k, i) => [['wrist' + k, 0, .3, 0, 'ray' + k + '3b', 0, .1, 2.2], ['ray' + k + '1b', 0, .1, 0, 'ray' + k + '3b', 0, .1, 1], ['ray' + k + '4b', 0, .1, .5, 'ray' + k + '2b', 0, .1, 2.4], ['chest', i ? -1.8 : 1.8, .9, 1, 'ray' + k + '1a', 0, .2, 1]]),
  planet_eater: [['head', -1.2, .3, -3, 'jaw', -.9, -1.3, -2.6], ['head', 1.2, .3, -3.2, 'jaw', .9, -1.3, -2.8]],
  rogue_ai_nexus: [['eye0', 0, 0, 0, 'drone1', 0, 0, 0], ['eye1', 0, 0, 0, 'drone2', 0, 0, 0], ['eye2', 0, 0, 0, 'drone3', 0, 0, 0], ['eye0', 0, 0, 0, 'drone1', 0, 0, 0], ['eye1', 0, 0, 0, 'drone2', 0, 0, 0]],
  void_titan: [['gunR', 0, .6, 1, 'chest', 1.6, 3.6, 1], ['gunL', 0, .6, 1, 'chest', -1.6, 3.6, 1], ['sword', .7, .95, -2.4, 'sword', .5, .7, -8.6], ['sword', -.7, -.95, -2.8, 'sword', -.45, -.6, -9.2]],
};
function arcs(o, p, key) {
  const L = ARCS[key], N = 15, P = new Float32Array(L.length * N * 6), J = new Float32Array(L.length * N * 3), g = new T.BufferGeometry(), at = new T.BufferAttribute(P, 3), a = new T.Vector3(), b = new T.Vector3(), q = new T.Vector3(), r = new T.Vector3(); g.setAttribute('position', at);
  const m = new T.LineSegments(g, new T.LineBasicMaterial({ color: C3(key === 'ancient_leviathan' || key === 'void_titan' ? '#58b8ff' : '#5cf6ff').multiplyScalar(5), transparent: true, blending: T.AdditiveBlending, depthWrite: false })); m.frustumCulled = false; o.add(m); let n = 0;
  const put = (v, k, x, y, z) => { v.set(x, y, z); for (let e = p[k]; e && e !== o; e = e.parent) { e.updateMatrix(); v.applyMatrix4(e.matrix); } return v; };
  const cool = m.material.color.clone(), hot = C3('#ff5a2a').multiplyScalar(7);
  const run = (t, w = 0, hit = 0) => { m.material.color.copy(cool).lerp(hot, w).multiplyScalar(1 + hit * 2); const f = t * (14 + w * 10) | 0; if (f !== n) { n = f; for (let i = 0; i < J.length; i++) J[i] = (Math.random() - .5) * 2; } /* neu gezackt nur alle paar Bilder, aber immer am Koerper */ let i = 0; for (const [k, x, y, z, l, u, v, w] of L) { const on = Math.sin(f * 12.9 + i) > -.2; put(a, k, x, y, z); put(b, l, u, v, w); const d = a.distanceTo(b) * .05; q.copy(a); for (let j = 1; j <= N; j++) { r.copy(a).lerp(b, on ? j / N : 0); if (on && j < N) r.x += J[i / 2] * d, r.y += J[i / 2 + 1] * d, r.z += J[i / 2 + 2] * d; P.set([q.x, q.y, q.z, r.x, r.y, r.z], i); i += 6; q.copy(r); } } at.needsUpdate = true; }; run.hot = hot; run.lines = m; return run;
}
const TITAN_R = { ancient_leviathan: 13, planet_eater: 12, rogue_ai_nexus: 11, void_titan: 11 };
const TITAN_YAW = { ancient_leviathan: .85, planet_eater: 1.05, rogue_ai_nexus: .35, void_titan: .3 };
// Diese Gelenke braucht der Code. Fehlt eines, ist die Datei aus einer anderen Version und gilt als nicht geladen
const JOINTS = { ancient_leviathan: 'chest neck head jaw s9 wingR wingL tipL rayL5b skinL5 finL3 backL2 flukeL2', planet_eater: 'chest rib neck head jaw s14 tL7c finL3 backL2 uL4b', rogue_ai_nexus: 'core leafT0 leafB5 eye4 lid45 capT capB armB7 ring link11 drone3fin2', void_titan: 'hips belly chest neck head padL gunL armL2 handL fistL sword legL2 footL capeL5 coatL3 flap2 bit13' };
const titanFits = key => head => { const have = new Set((head[key]?.b || []).map(b => b[0])); return JOINTS[key].split(' ').every(n => have.has(n)); };
const titanWait = {}, titanFail = {};
function needTitan(key) { // erst laden, wenn er gebraucht wird, und nur einmal. Hakt das Netz, darf ein Aufruf ab 5 Sekunden spaeter es noch einmal versuchen
  if (titanWait[key]) return titanWait[key]; const url = (window.GC_V2_TITANS || {})[key]; if (!url || Date.now() - titanFail[key] < 5000) return Promise.resolve(false);
  return titanWait[key] = Promise.resolve(Mesh.load(url, titanFits(key))).catch(() => false).then(ok => { if (!ok && window.DecompressionStream) { titanFail[key] = Date.now(); delete titanWait[key]; } return ok; }); // ohne Entpacker im Browser hilft kein neuer Versuch
}
function titan(key, r = 10) { // r = halbe Groesse in der Szene
  if (!TITAN[key]) key = 'ancient_leviathan'; const g = new T.Group(), u = g.userData; u.key = key; const mood = u.mood = { hit: 0, rage: 0, dead: 0 }, pose = u.pose = { vx: 0, vy: 0, dash: 0, fire: 0, cut: 0, pow: 0, spin: 0 }; // pose = was der Koerper im Flug tut; alles 0 ist die ruhige Haltung
  // Ersatz, wenn das Modell fehlt oder etwas daran scheitert: ein kaputter Titan nimmt nie Flug, Halle oder Systemansicht mit
  const spare = () => { freeTitans(g); if (u.fit) { u.fit.scale.setScalar(r / TITAN_R[key]); u.fit.removeFromParent(); } [...g.children].forEach(e => { g.remove(e); if (e.isSprite) e.material.dispose(); }); const o = eater(); o.scale.setScalar(r / 9); g.add(o); if (u.fit) g.add(u.fit); u.parts = u.body = u.mind = u.tame = undefined; u.tick = o.userData.tick; };
  if (Q.skin !== false && Mesh.has(key)) try { // ohne Texturen im Eckpunkt-Shader gibt es keine Knochen: Ersatzkoerper
    const o = Mesh.make(key, Q.l ? 1 : 0), p = o.userData.parts, k = r / TITAN_R[key]; g.add(o); const rig = u.mind = living(o, g, r, key);
    o.scale.setScalar(k); u.parts = p; u.body = o; const zap = arcs(o, p, key), glow = halo('#ff3a1a', 30, 0); glow.position.z = -2; g.add(glow); u.tame = c => { glow.material.color.copy(C3(c)); rig.paint(c); zap.hot.copy(C3(c)).multiplyScalar(9); }; /* der eigene Titan leuchtet in seiner Farbe, Rot gehoert den Gegnern */ let last = 0, clock = 0, w = 0;
    // Stimmung: Treffer wirft den Koerper zurueck, Wut beschleunigt ihn und faerbt die Blitze, der Tod reisst ihn in seine Teile
    u.tick = t => { try {
      const dt = clamp(t - last, 0, .1); last = t; w += (mood.rage - w) * Math.min(1, dt * 2); clock = Math.abs(t - clock) > 1e3 || !w && !mood.dead ? t : clock + dt * (1 + w * 1.1); const h = mood.hit, d = mood.dead;
      rig.step(t, clock, dt, pose, mood, w); TITAN[key](p, t, pose, rig); o.scale.setScalar(k * (1 - Math.pow(d, 9))); o.position.multiplyScalar(k); glow.scale.setScalar(r * (3.2 + d * 2)); glow.material.opacity = Math.max(d * .6 * (1 - Math.pow(d, 6)), w * (.2 + rig.wander(5) * .06)); rig.seat(u.fit); zap.lines.visible = d < .45;
      zap(t, Math.max(w, d), h);
    } catch (e) { console.warn('V2 titan', key, e); spare(); u.tick(t); } };
    u.tick(0);
  } catch (e) { console.warn('V2 titan', key, e); spare(); } else spare();
  const a = new T.Vector3(), b = new T.Vector3(), c = new T.Vector3();
  u.fly = (t, path, body = t) => { // fliegt eine Bahn und legt sich in die Kurve
    pose.swim = .75; path(t, a); path(t + .05, b); path(t + .3, c); g.position.copy(a); g.up.set(0, 1, 0); g.lookAt(b); g.rotateY(Math.PI); b.sub(a); c.sub(a);
    g.rotateZ(clamp(Math.atan2(b.x * c.z - b.z * c.x, b.x * c.x + b.z * c.z) * .9, -.5, .5)); u.tick(body);
  };
  const flies = key === 'ancient_leviathan' || key === 'planet_eater'; // Maschine und Riese ziehen aufrecht, dem Betrachter zugewandt
  u.roam = (t, path, eye) => { if (flies) return u.fly(t, path); path(t, a); g.position.copy(a); u.face(eye, t); u.tick(t); };
  u.face = (eye, t) => { g.getWorldPosition(a); g.rotation.set(0, Math.atan2(eye.x - a.x, eye.z - a.z) + Math.PI + TITAN_YAW[key] + Math.sin(t * .23) * .22, 0); };
  u.tick(0); return g;
}
