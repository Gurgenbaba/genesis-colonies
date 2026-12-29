'use strict';
// Titanen aus Blender (tools/v2_meshes/titans.py): vier eigene Koerper, Fluegel hat nur der Leviathan
const TITAN = {
  ancient_leviathan(p, t, a) { // Schwingen schlagen langsam, der Koerper folgt; beim Ausweichen legt er sie an
    const w = Math.sin(t * 1.15), l = Math.sin(t * 1.15 - .7);
    for (const [k, s] of [['R', 1], ['L', -1]]) {
      p['wing' + k].rotation.set(l * .1, -s * (.05 + l * .1 + a.dash * .8), s * (w * .3 * (1 + a.vy * .7) * (1 - a.dash * .8) - .04 + a.pow * .22)); p['fin' + k].rotation.set(Math.sin(t * .9 + s) * .16, 0, s * Math.sin(t * .9) * .2); p['back' + k].rotation.set(Math.sin(t * .9 - 1) * .14, 0, s * Math.sin(t * .9 - 1) * .2);
    }
    p.tail1.rotation.set(Math.sin(t * 1.15 - 1.2) * .1 - a.vy * .2, Math.sin(t * .55) * .14 + a.vx * .28, 0); p.tail2.rotation.set(Math.sin(t * 1.15 - 2) * .16 - a.vy * .3, Math.sin(t * .55 - .8) * .22 + a.vx * .4, 0);
    p.jaw.rotation.x = -.05 - Math.pow(Math.max(0, Math.sin(t * .37)), 6) * .3; return -w * .45;
  },
  planet_eater(p, t, a) { // Schweif windet sich und schwingt in der Kurve nach, Kiefer oeffnet sich weit
    for (let i = 1; i < 5; i++) p['tail' + i].rotation.set(Math.sin(t * .8 - i * .8) * .07 * Math.sqrt(i), Math.sin(t * .6 - i * .9) * (.13 + a.dash * .2) + a.vx * .09 * i, Math.sin(t * .5 - i) * .06);
    for (const [k, s] of [['R', 1], ['L', -1]]) { p['fin' + k].rotation.set(Math.sin(t * .8 + s * .4) * .2, -s * a.dash * .6, s * (Math.sin(t * .8) * .16 + a.vy * .25)); p['back' + k].rotation.set(Math.sin(t * .8 - 1.2) * .2, 0, s * Math.sin(t * .8 - 1) * .16); }
    p.jaw.rotation.x = .1 - Math.pow(Math.sin(t * .42) * .5 + .5, 3) * .34 - a.pow * .3 - a.fire * .08; return Math.sin(t * .8) * .3;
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
  planet_eater: [['', -1.2, 1.4, -7.4, 'jaw', -.9, -1.3, -2.6], ['', 1.2, 1.4, -7.6, 'jaw', .9, -1.3, -2.8]],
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
    const o = Mesh.make(key, 0), p = o.userData.parts, k = r / TITAN_R[key];
    for (let i = 4; i > 1; i--) { const a = p['tail' + (i - 1)], b = p['tail' + i]; if (a && b) { b.position.sub(a.position); a.add(b); } } // Glieder haengen aneinander
    o.scale.setScalar(k); g.add(o); u.parts = p; u.body = o; const zap = arcs(o, p, key), glow = halo('#ff3a1a', 30, 0); glow.position.z = -2; g.add(glow); u.tame = c => { glow.material.color.copy(C3(c)); zap.hot.copy(C3(c)).multiplyScalar(9); }; /* der eigene Titan leuchtet in seiner Farbe, Rot gehoert den Gegnern */ let last = 0, clock = 0, w = 0, base = null;
    // Stimmung: Treffer wirft den Koerper zurueck, Wut beschleunigt ihn und faerbt die Blitze, der Tod reisst ihn in seine Teile
    u.tick = t => {
      const dt = clamp(t - last, 0, .1); last = t; w += (mood.rage - w) * Math.min(1, dt * 2); clock = Math.abs(t - clock) > 1e3 || !w && !mood.dead ? t : clock + dt * (1 + w * 1.1); const h = mood.hit, d = mood.dead;
      if (!d) {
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
    path(t, a); path(t + .05, b); path(t + .3, c); g.position.copy(a); g.up.set(0, 1, 0); g.lookAt(b); g.rotateY(Math.PI); b.sub(a); c.sub(a);
    g.rotateZ(clamp(Math.atan2(b.x * c.z - b.z * c.x, b.x * c.x + b.z * c.z) * .9, -.5, .5)); u.tick(body);
  };
  const flies = key === 'ancient_leviathan' || key === 'planet_eater'; // Maschine und Riese ziehen aufrecht, dem Betrachter zugewandt
  u.roam = (t, path, eye) => { if (flies) return u.fly(t, path); path(t, a); g.position.copy(a); u.face(eye, t); u.tick(t); };
  u.face = (eye, t) => { g.getWorldPosition(a); g.rotation.set(0, Math.atan2(eye.x - a.x, eye.z - a.z) + Math.PI + TITAN_YAW[key] + Math.sin(t * .23) * .22, 0); };
  u.tick(0); return g;
}
