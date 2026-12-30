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
const LOOSE = { plate: 1, plate2: 1, horn: 1, blk: 1, met: 1 };
function beastMat(name, U2) {
  beastMaps ??= [beastTex(false), beastTex(true)]; for (const m of beastMaps) m.repeat.set(3, 3);
  const m = MAT[name].clone(), S = SKIN[name]; m.userData.of = name; if (S) { m.color.set(S[0]); m.map = beastMaps[0]; if (Q.l) { m.roughness = S[1]; m.metalness = S[2]; m.bumpMap = beastMaps[1]; m.bumpScale = name === 'hide' ? .12 : .08; } else m.color.multiplyScalar(1.25); }
  m.onBeforeCompile = s => {
    Object.assign(s.uniforms, U2, { uNoise: U.noise, uRim: { value: S ? S[3] : 0 }, uLoose: { value: LOOSE[name] ? 1 : 0 }, uLamp: { value: S ? 0 : 1 }, uGlow: { value: name === 'hide' ? .9 : name === 'blk' || name === 'met' ? .15 : .55 } });
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 aO;varying vec4 vO;varying vec3 vB;uniform float uDead,uLoose;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvO=aO;vB=position;{float q=max(0.,uDead*1.5-.25-aO.z*.45);vec3 d=normalize(vec3(position.x+sin(aO.z*71.)*1.6,position.y+cos(aO.z*113.)*1.6,sin(aO.z*197.)*1.4)+1e-3);transformed+=d*uLoose*q*q*5.5;}'); // Tod: Platten platzen einzeln ab
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec4 vO;varying vec3 vB;uniform sampler2D uNoise;uniform float uGlow,uDead,uBeat,uRage,uFire,uRim,uLoose,uLamp;uniform vec3 uTone;')
      .replace('#include <color_fragment>', '#include <color_fragment>\nfloat bn=texture2D(uNoise,vB.yz*.09+vB.x*.07).r,bf=texture2D(uNoise,vB.xz*.31+vB.y*.23).g;float gone=smoothstep(.28,1.,uDead)*.95;float eat=bf*.6+bn*.4;if(uDead>0.&&eat<gone)discard;diffuseColor.rgb*=(1.-vO.x*.62)*(.72+.5*bn);diffuseColor.rgb+=vO.y*(1.-vO.x)*smoothstep(.25,.6,bf)*vec3(.2,.23,.24)*(1.-uLamp);')
      .replace('#include <aomap_fragment>', 'float ao=1.-vO.x*.9;reflectedLight.indirectDiffuse*=ao;reflectedLight.indirectSpecular*=ao*ao;')
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
float run=pow(.5+.5*sin(vB.z*.55-uBeat+bn*2.),4.),lit=.34+run*.85+uFire*1.6*smoothstep(4.,-6.,vB.z)+uRage*.5;vec3 tint=uTone*.95;
totalEmissiveRadiance=mix(totalEmissiveRadiance,mix(totalEmissiveRadiance,tint*max(totalEmissiveRadiance.g,totalEmissiveRadiance.b),uRage*.8)*lit,uLamp);
totalEmissiveRadiance+=(1.-uLamp)*vO.w*vO.w*vO.w*mix(vec3(.02,.42,.42),tint*.4,uRage*.8)*lit*uGlow;
{float f=pow(1.-abs(dot(normalize(normal),normalize(vViewPosition))),3.);totalEmissiveRadiance+=uRim*f*(1.-vO.x)*mix(vec3(.16,.3,.42),vec3(.6,.16,.06),uRage*.6);}
totalEmissiveRadiance+=(1.-uLamp)*diffuseColor.rgb*vec3(.8,.95,1.1)*.2*max(0.,dot(normalize(normal),normalize(vViewPosition)))*(1.-vO.x);
if(uDead>0.)totalEmissiveRadiance+=smoothstep(.09,0.,eat-gone)*vec3(.3,2.4,2.4);`);
  };
  m.customProgramCacheKey = () => 'beast'; return m;
}
const minds = []; // Skelette, deren Koerper laengst weg ist, geben ihre Textur frei
function living(o, g, size) {
  const now = performance.now(), U2 = { uDead: { value: 0 }, uBeat: { value: 0 }, uRage: { value: 0 }, uFire: { value: 0 }, uTone: { value: C3('#ff3c16') } }, M = [];
  for (let i = minds.length; i--;) { let e = minds[i].o; while (e.parent) e = e.parent; if (!e.isScene && now - minds[i].at > 5000) { minds[i].bones.dispose(); minds.splice(i, 1); } }
  const self = { o, at: now, bones: o.userData.bones }; minds.push(self);
  o.children.forEach(e => { if (e.isSkinnedMesh) M.push(e.material = beastMat(e.name, U2)); });
  const seed = Math.random() * 100, was = new T.Vector3(), turn = new T.Quaternion(), dq = new T.Quaternion(), dp = new T.Vector3(), amp = STILL ? .3 : 1; let fresh = true, seated = null, pads = [], old = 0;
  const m = {
    o, U2, seed, amp, dt: 0, still: STILL, wave: 0, breath: seed, effort: 0, swim: 0, wx: 0, wy: 0, wz: 0, go: 0, hit: 0, pulses: [], act: null, next: 4 + Math.random() * 4, S: {},
    wander: (f, n = 0) => (Math.sin(m.t * f * .37 + seed + n * 5.1) + Math.sin(m.t * f * .231 + seed * 1.7 + n * 3.3) * .8 + Math.sin(m.t * f * .613 + seed * .6 + n * 1.9) * .5) / 2.3, // laeuft nie sichtbar im Kreis
    // gedaempfte Feder: x folgt dem Ziel mit Masse, holt aus und schwingt nach
    to(key, goal, k, z) { const s = m.S[key] ??= [goal, 0]; if (m.jump) { s[0] = goal; s[1] = 0; return goal; } const n = Math.ceil(m.dt / .017) || 1, h = m.dt / n, c = 2 * z * Math.sqrt(k); for (let i = 0; i < n; i++) { s[1] += ((goal - s[0]) * k - s[1] * c) * h; s[0] += s[1] * h; } return s[0]; },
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
      if (fit === seated) return; pads.forEach(e => e.removeFromParent()); pads = []; seated = fit; if (!fit) return; const P = o.userData.parts, by = {};
      for (const c of [...fit.children]) { const z = c.position.z; let n = z < -4.4 && P.head ? 'head' : 'chest'; if (z > 1.3 && Math.hypot(c.position.x, c.position.y) < 4) for (let i = 1; P['s' + i]; i++) if (restZ(P['s' + i], o) <= z) n = 's' + i; const pad = by[n] ??= (() => { const e = new T.Group(); e.position.copy(restAt(P[n], o)).multiplyScalar(-1); P[n].add(e); pads.push(e); return e; })(); pad.add(c); }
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
const TITAN = {
  ancient_leviathan(p, t, a) { // Schwingen schlagen langsam, der Koerper folgt; beim Ausweichen legt er sie an
    const w = Math.sin(t * 1.15), l = Math.sin(t * 1.15 - .7);
    for (const [k, s] of [['R', 1], ['L', -1]]) {
      p['wing' + k].rotation.set(l * .1, -s * (.05 + l * .1 + a.dash * .8), s * (w * .3 * (1 + a.vy * .7) * (1 - a.dash * .8) - .04 + a.pow * .22)); p['fin' + k].rotation.set(Math.sin(t * .9 + s) * .16, 0, s * Math.sin(t * .9) * .2); p['back' + k].rotation.set(Math.sin(t * .9 - 1) * .14, 0, s * Math.sin(t * .9 - 1) * .2);
    }
    p.tail1.rotation.set(Math.sin(t * 1.15 - 1.2) * .1 - a.vy * .2, Math.sin(t * .55) * .14 + a.vx * .28, 0); p.tail2.rotation.set(Math.sin(t * 1.15 - 2) * .16 - a.vy * .3, Math.sin(t * .55 - .8) * .22 + a.vx * .4, 0);
    p.jaw.rotation.x = -.05 - Math.pow(Math.max(0, Math.sin(t * .37)), 6) * .3; return -w * .45;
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
  rogue_ai_nexus(p, t, a) { // Ring dreht, Drohnen schweben und schwaermen bei der Kraft aus
    p.ring.rotation.y = t * .12 + a.spin; for (let i = 1; i < 4; i++) { const d = p['drone' + i]; const h = d.userData.home ??= d.position.clone(), f = 1 + a.pow * .45 - a.dash * .3; d.position.set(h.x * f - a.vx * .8, h.y * f + Math.sin(t * .8 + i * 2) * .35 - a.vy * .8, h.z); d.rotation.z = Math.sin(t * .5 + i) * .25 + a.spin * i * .3; }
    return Math.sin(t * .4) * .2;
  },
  void_titan(p, t, a) { // atmet, hebt das Schwert, Kanonen suchen Ziele, Truemmer kreisen; a.cut fuehrt den Hieb
    const b = Math.sin(t * .9), c = Math.sin(a.cut * Math.PI); p.head.rotation.set(b * .04, Math.sin(t * .35) * .22, 0);
    p.armL.rotation.set(-.1 - Math.pow(Math.max(0, Math.sin(t * .4)), 4) * .55 - c * 1.7 + a.dash * .5, c * .5, -.05 + b * .03 - c * .4); p.armR.rotation.set(Math.sin(t * .5) * .1 + a.dash * .7, 0, .05 - b * .03 + a.pow * .3); p.legL.rotation.set(-.06 + b * .03 + a.dash * .45 - a.vy * .2, 0, -.03 + a.vx * .16); p.legR.rotation.set(.1 - b * .03 + a.dash * .3 - a.vy * .28, 0, .03 + a.vx * .2);
    p.gunL.rotation.set(Math.sin(t * .3) * .12 + a.fire * .14, Math.sin(t * .27) * .1, 0); p.gunR.rotation.set(Math.sin(t * .33 + 2) * .12 + a.fire * .14, Math.sin(t * .3 + 1) * .1, 0); p.orbit1.rotation.y = t * .1; p.orbit2.rotation.y = -t * .07; return b * .18;
  },
};
// Blitze: Anker als [Teil, x, y, z] -> [Teil, x, y, z]; zucken alle paar Bilder neu
const ARCS = {
  ancient_leviathan: ['R', 'L'].flatMap((k, i) => { const s = i ? -1 : 1, w = 'wing' + k; return [[w, 2, 1.2, .8, w, 9, 5.6, 5], [w, 5, 3, 1, w, 7, 3.4, 7], [w, 7, 4.6, 1.5, w, 10.5, 6.5, 6], ['', 1.8, 1.4, 1, w, 4, 2, 3]].map(q => q.map(v => v).map((v, j) => j === 1 || j === 5 ? v * s : v)); }),
  planet_eater: [['head', -1.2, .3, -3, 'jaw', -.9, -1.3, -2.6], ['head', 1.2, .3, -3.2, 'jaw', .9, -1.3, -2.8]],
  rogue_ai_nexus: [['', -3.2, 1, -4, 'drone1', 0, 0, 0], ['', 3.4, 2, -3.2, 'drone2', 0, 0, 0], ['', 1, -3.2, -3.6, 'drone3', 0, 0, 0], ['', -3.2, 1, -4, 'drone1', 0, 0, 0], ['', 3.4, 2, -3.2, 'drone2', 0, 0, 0]],
  void_titan: [['gunR', 0, .6, 1, '', 2.6, 4.8, .5], ['gunL', 0, .6, 1, '', -2.6, 4.8, .5], ['armL', -2.6, -7.2, -3.5, 'armL', -4.8, -9.2, -9], ['armL', -3, -7.4, -5, 'armL', -5.5, -9.6, -10.5]],
};
function arcs(o, p, key) {
  const L = ARCS[key], N = 15, P = new Float32Array(L.length * N * 6), g = new T.BufferGeometry(), at = new T.BufferAttribute(P, 3), a = new T.Vector3(), b = new T.Vector3(), q = new T.Vector3(), r = new T.Vector3(); g.setAttribute('position', at);
  const m = new T.LineSegments(g, new T.LineBasicMaterial({ color: C3(key === 'ancient_leviathan' || key === 'void_titan' ? '#58b8ff' : '#5cf6ff').multiplyScalar(5), transparent: true, blending: T.AdditiveBlending, depthWrite: false })); m.frustumCulled = false; o.add(m); let n = 0;
  const put = (v, k, x, y, z) => { v.set(x, y, z); for (let e = p[k]; e && e !== o; e = e.parent) { e.updateMatrix(); v.applyMatrix4(e.matrix); } return v; };
  const cool = m.material.color.clone(), hot = C3('#ff5a2a').multiplyScalar(7);
  const run = (t, w = 0, hit = 0) => { m.material.color.copy(cool).lerp(hot, w).multiplyScalar(1 + hit * 2); const f = t * (14 + w * 10) | 0; if (f === n) return; n = f; let i = 0; for (const [k, x, y, z, l, u, v, w] of L) { const on = Math.sin(f * 12.9 + i) > -.2; put(a, k, x, y, z); put(b, l, u, v, w); const d = a.distanceTo(b) * .05; q.copy(a); for (let j = 1; j <= N; j++) { r.copy(a).lerp(b, on ? j / N : 0); if (on && j < N) r.x += (Math.random() - .5) * d * 2, r.y += (Math.random() - .5) * d * 2, r.z += (Math.random() - .5) * d * 2; P.set([q.x, q.y, q.z, r.x, r.y, r.z], i); i += 6; q.copy(r); } } at.needsUpdate = true; }; run.hot = hot; return run;
}
const TITAN_R = { ancient_leviathan: 13, planet_eater: 12, rogue_ai_nexus: 11, void_titan: 11 };
const TITAN_YAW = { ancient_leviathan: .85, planet_eater: 1.05, rogue_ai_nexus: .35, void_titan: .3 };
const titanWait = {}, titanFail = {};
function needTitan(key) { // erst laden, wenn er gebraucht wird, und nur einmal. Hakt das Netz, darf ein Aufruf ab 5 Sekunden spaeter es noch einmal versuchen
  if (titanWait[key]) return titanWait[key]; const url = (window.GC_V2_TITANS || {})[key]; if (!url || Date.now() - titanFail[key] < 5000) return Promise.resolve(false);
  return titanWait[key] = Promise.resolve(Mesh.load(url)).catch(() => false).then(ok => { if (!ok && window.DecompressionStream) { titanFail[key] = Date.now(); delete titanWait[key]; } return ok; }); // ohne Entpacker im Browser hilft kein neuer Versuch
}
function titan(key, r = 10) { // r = halbe Groesse in der Szene
  if (!TITAN[key]) key = 'ancient_leviathan'; const g = new T.Group(), u = g.userData; u.key = key; const mood = u.mood = { hit: 0, rage: 0, dead: 0 }, pose = u.pose = { vx: 0, vy: 0, dash: 0, fire: 0, cut: 0, pow: 0, spin: 0 }; // pose = was der Koerper im Flug tut; alles 0 ist die ruhige Haltung
  if (Mesh.has(key)) {
    const o = Mesh.make(key, Q.l ? 1 : 0), p = o.userData.parts, k = r / TITAN_R[key], rig = u.mind = o.userData.bones && living(o, g, r);
    for (let i = 4; i > 1; i--) { const a = p['tail' + (i - 1)], b = p['tail' + i]; if (a && b) { b.position.sub(a.position); a.add(b); } } // Glieder haengen aneinander
    o.scale.setScalar(k); g.add(o); u.parts = p; u.body = o; const zap = arcs(o, p, key), glow = halo('#ff3a1a', 30, 0); glow.position.z = -2; g.add(glow); u.tame = c => { glow.material.color.copy(C3(c)); rig?.paint(c); zap.hot.copy(C3(c)).multiplyScalar(9); }; /* der eigene Titan leuchtet in seiner Farbe, Rot gehoert den Gegnern */ let last = 0, clock = 0, w = 0, base = null;
    // Stimmung: Treffer wirft den Koerper zurueck, Wut beschleunigt ihn und faerbt die Blitze, der Tod reisst ihn in seine Teile
    u.tick = t => {
      const dt = clamp(t - last, 0, .1); last = t; w += (mood.rage - w) * Math.min(1, dt * 2); clock = Math.abs(t - clock) > 1e3 || !w && !mood.dead ? t : clock + dt * (1 + w * 1.1); const h = mood.hit, d = mood.dead;
      if (rig) { rig.step(t, clock, dt, pose, mood, w); TITAN[key](p, t, pose, rig); o.scale.setScalar(k * (1 - Math.pow(d, 9))); o.position.multiplyScalar(k); glow.scale.setScalar(r * (3.2 + d * 2)); glow.material.opacity = Math.max(d * .6 * (1 - Math.pow(d, 6)), w * (.2 + rig.wander(5) * .06)); rig.seat(u.fit); }
      else if (!d) {
        if (base) { for (const [e, q, r] of base) { e.position.copy(q); e.rotation.copy(r); } base = null; o.scale.setScalar(k); }
        const y = TITAN[key](p, clock, pose), j = h * h * .5 + w * .06; if (p.jaw) p.jaw.rotation.x -= w * .16 + h * .22; if (p.head) p.head.rotation.x += h * .3;
        o.position.set(Math.sin(t * 61) * j * k, (y + Math.sin(t * 47) * j) * k, h * 1.6 * k); o.rotation.set(-h * .16, Math.sin(t * 38) * h * .05, Math.sin(t * 29) * h * .07); glow.scale.setScalar(r * 3.2); glow.material.opacity = w * (.26 + Math.sin(t * 5) * .1);
      } else {
        base ??= o.children.map(e => [e, e.position.clone(), e.rotation.clone()]); base.forEach(([e, q, r0], i) => { if (e.isLineSegments) return; const a = i * 2.4, f = d * d * 9; e.position.set(q.x * (1 + d * .6) + Math.cos(a) * f, q.y * (1 + d * .4) + Math.sin(a * 1.7) * f, q.z + Math.sin(a) * f); e.rotation.set(r0.x + d * d * Math.sin(a) * 1.8, r0.y + d * d * Math.cos(a) * 1.8, r0.z + d * d * Math.sin(a * 2)); });
        o.position.set(Math.sin(t * 61) * .4 * k, -d * d * 2 * k, 0); o.rotation.z = d * d * .7; o.scale.setScalar(k * (1 - Math.pow(d, 7))); glow.scale.setScalar(r * (3 + d * 2)); glow.material.opacity = d * .7;
      }
      zap(t, Math.max(w, d), h);
    };
  } else { const o = eater(); o.scale.setScalar(r / 9); g.add(o); u.tick = o.userData.tick; }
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
