// GC-V2-WORLD-001: Kampf um die Kolonie als Film. Grundlage ist immer der fertige Kampfbericht des Servers: jede Runde, jeder Verlust, der Ausgang.
// Hier wird nichts entschieden, nur gezeigt. Alles Bewegte hat feste, parallele Bahnen: Angreifer schweben auf eigenen Plaetzen, Verteidiger
// teilen sich zwei Ringe darunter, Geschuetze stehen auf freien Flaechen. Schiffe, Schuesse, Funken und Truemmer kommen aus festen Vorraeten.
// Zwei Buehnen: die eigene Kolonie, wenn sie angegriffen wurde, sonst der Raum ueber einem fremden Planeten.
const War = (() => {
  const calm = matchMedia('(prefers-reduced-motion:reduce)').matches, rnd = Math.random, spread = v => (rnd() - .5) * v, quiet = calm || !Q.l, V = new T.Vector3(), W = new T.Vector3(), O = new T.Object3D(), M4 = new T.Matrix4(), NONE = new T.Matrix4().makeScale(0, 0, 0), CC = new T.Color(), Z = new T.Vector3(0, 0, 1), MINE = '#46e5ff', THEM = '#ff4a5c';
  // Freie Flaechen fuer Geschuetze, gemessen wie die Strassen: x, z, Groesse
  const SITES = [[19.5, 43.5, 1.6], [28, 45, 1.6], [11, 45, 1.3], [36.5, 43, 1.4], [54, 45.3, 1.4], [-33, 58, 1.5], [64.5, 33, 1.6], [0, -25.5, 1.2], [33, -10, 1.2], [-47, 58, 1.5], [-11.5, 14.5, 1.1], [59, -.5, 1.2], [45, 45.2, 1.3], [71, 38, 1.5]];
  // Waffe je Anlage: Art, Pause zwischen Salven, Farbe
  const GUN = { slug_launcher: ['bolt', .5, '#ffb45a', 3], sentinel_turret: ['bolt', .42, '#6fdcff', 2], plasma_arc: ['orb', 1.1, '#c86bff', 1], ion_bastion: ['beam', 1.7, '#5ff0ff', 1], flak_array: ['rocket', 1.5, '#ffd27a', 4], pulse_barrier: ['', 9, '#50ffa0', 0], orbital_shield: ['', 9, '#50e0ff', 0] };
  // Angreifer: kleine Schiffe als Keil vorn, grosse darueber und dahinter. Verteidiger: Ringe unter ihnen, ueber den hoechsten Daechern.
  const SMALL = { y: 62, z: 8, dx: 12, dz: 12.5, cols: 9 }, BIG = { y: 88, z: -34, dx: 20, dz: 21, cols: 5 }, IN = new T.Vector3(0, 46, -150), RINGS = [[47, 29], [63, 43]], RING = { y: 49, z: -14 }, DOME = [92, 44, 66, 0, -3, -4];
  let B = null, C = null, ac = null, ears = 0;
  const init = c => { C = c; }, alive = L => L.filter(u => !u.dead), pickOne = L => L[rnd() * L.length | 0];

  // ---------- Ton: gefiltertes Rauschen, keine Dateien ----------
  let hiss = null; function boom(power, high) {
    const vol = Math.min(1, Math.max(0, Number(C.volume) || 0)); if (!vol || performance.now() < ears) return; ears = performance.now() + (high ? 170 : 240); // leises Grollen im Hintergrund, kein Feuerwerk
     try { ac ??= new (window.AudioContext || window.webkitAudioContext)(); if (ac.state !== 'running') { ac.resume().catch(() => { }); return; }
      if (!hiss) { hiss = ac.createBuffer(1, ac.sampleRate, ac.sampleRate); const d = hiss.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; }
      const s = ac.createBufferSource(), f = ac.createBiquadFilter(), g = ac.createGain(), t = ac.currentTime, l = high ? .2 : .8 + power * .9; s.buffer = hiss; f.type = high ? 'bandpass' : 'lowpass'; f.frequency.setValueAtTime(high ? 1100 : 320, t); f.frequency.exponentialRampToValueAtTime(high ? 300 : 38, t + l); g.gain.setValueAtTime(.0001, t); g.gain.linearRampToValueAtTime(vol * (high ? .006 : .025 + power * .05), t + (high ? .015 : .05)); g.gain.exponentialRampToValueAtTime(.0008, t + l); s.connect(f).connect(g).connect(ac.destination); s.start(t, rnd() * .3, l); } catch { }
  }

  // ---------- Vorraete ----------
  const glowMat = o => new T.MeshBasicMaterial({ transparent: true, blending: T.AdditiveBlending, depthWrite: false, toneMapped: false, fog: false, ...o });
  function pools(g) {
    const inst = (geo, mat, n, tint) => { const m = new T.InstancedMesh(geo, mat, n); m.frustumCulled = false; m.count = 0; if (tint) m.instanceColor = new T.InstancedBufferAttribute(new Float32Array(n * 3), 3); g.add(m); return m; };
    const n = Q.by(420, 1300, 2600), pg = new T.BufferGeometry(), at = (k, s) => { const a = new T.BufferAttribute(new Float32Array(n * s), s); a.setUsage(T.DynamicDrawUsage); pg.setAttribute(k, a); return a.array; }, P = { n, i: 0, p: at('position', 3), c: at('aC', 4), s: at('aS', 1), v: new Float32Array(n * 3), l: new Float32Array(n), f: new Float32Array(n), z: new Float32Array(n), k: new Uint8Array(n), b: new Float32Array(n * 3) };
    // vormultipliert: Feuer leuchtet auf (a = 0), Rauch deckt ab (a = 1), beides in einem Aufruf
    const pm = new T.ShaderMaterial({ transparent: true, depthWrite: false, blending: T.CustomBlending, blendSrc: T.OneFactor, blendDst: T.OneMinusSrcAlphaFactor, uniforms: { h: { value: 500 } }, vertexShader: 'attribute vec4 aC;attribute float aS;varying vec4 c;uniform float h;void main(){c=aC;vec4 q=modelViewMatrix*vec4(position,1.);gl_Position=projectionMatrix*q;gl_PointSize=min(190.,aS*h/max(1.,-q.z));}', fragmentShader: 'varying vec4 c;void main(){float d=length(gl_PointCoord-.5)*2.;if(d>1.)discard;float a=(1.-d)*(1.-d)*(1.+d);gl_FragColor=vec4(c.rgb*a,c.a*a);}' });
    P.m = new T.Points(pg, pm); P.m.frustumCulled = false; P.m.renderOrder = 5; g.add(P.m);
    return { P, bolt: { m: inst(new T.BoxGeometry(1, 1, 1), glowMat(), 260, 1), L: [] }, beam: { m: inst(new T.CylinderGeometry(1, 1, 1, 7, 1, true).translate(0, .5, 0).rotateX(Math.PI / 2), glowMat(), 40, 1), L: [] }, bit: { m: inst(new T.TetrahedronGeometry(.5), MAT.gun, Q.by(40, 90, 160)), L: [] }, ring: { m: inst(new T.RingGeometry(.93, 1, 56), glowMat({ side: T.DoubleSide }), 24, 1), L: [] }, lamp: { m: inst(new T.PlaneGeometry(1, 1), glowMat({ map: glowTex }), 110, 1), L: [] } };
  }
  function puff(x, y, z, vx, vy, vz, life, size, r, g, b, smoke = 0) { const P = B.K.P, i = P.i = (P.i + 1) % P.n; P.p.set([x, y, z], i * 3); P.v.set([vx, vy, vz], i * 3); P.b.set([r, g, b], i * 3); P.l[i] = P.f[i] = life; P.z[i] = size; P.k[i] = smoke; }
  const fire = (p, n, sp, size, hot = 3) => { for (let i = 0; i < n; i++) { const q = sp * (.3 + rnd()); V.set(spread(2), spread(2), spread(2)).normalize(); const w = rnd(); puff(p.x + V.x * .6, p.y + V.y * .6, p.z + V.z * .6, V.x * q, V.y * q + 1, V.z * q, .35 + rnd() * .7, size * (.5 + rnd()), hot, hot * (.25 + w * .5), hot * w * .16); } };
  const smoke = (p, n, sp, size, life = 2.2) => { for (let i = 0; i < n; i++) { const d = .06 + rnd() * .12; puff(p.x + spread(size * .5), p.y + spread(size * .4), p.z + spread(size * .5), spread(sp), rnd() * sp * .6 + .6, spread(sp), life * (.6 + rnd() * .7), size * (.7 + rnd() * .8), d, d, d * 1.15, 1); } };
  function ring(p, size, col, life = .7, flat) { const L = B.K.ring.L; if (L.length < 24) L.push({ p: p.clone(), q: flat ? new T.Quaternion().setFromUnitVectors(Z, flat) : null, c: C3(col).multiplyScalar(3), t: 0, life, size }); }
  const flash = (p, s, col = '#ffd9a0', life = .45) => { const L = B.K.lamp.L; if (L.length < 30) L.push({ p: p.clone(), c: C3(col).multiplyScalar(quiet ? .45 : 1), t: 0, s, life }); };
  function blast(p, s, big) {
    fire(p, Q.by(9, 18, 30) * (big ? 1.6 : 1) | 0, 5 * s, 2.6 * s, 4); smoke(p, Q.by(3, 6, 11), 2.4 * s, 4.4 * s); ring(p, 7 * s, '#ffb46a', .5 + s * .12); flash(p, 15 * s); B.shake = Math.min(1.6, B.shake + .3 * s); B.lum = Math.min(.5, B.lum + .1 * s);
    for (let i = 0, n = Q.by(3, 6, 10) * s | 0; !calm && i < n && B.K.bit.L.length < B.K.bit.m.instanceMatrix.count; i++) B.K.bit.L.push({ p: p.clone(), v: new T.Vector3(spread(16) * s, rnd() * 9 * s, spread(16) * s), r: rnd() * 6, w: spread(14), s: (.4 + rnd() * .9) * s, l: 1.1 + rnd() * .9 }); boom(Math.min(1, s * .55));
  }
  const bolt = (a, b, v, col, w, len, done, extra) => { if (B.K.bolt.L.length < 250) B.K.bolt.L.push({ a: a.clone(), b: b.clone(), d: Math.max(.05, a.distanceTo(b) / v), t: 0, c: C3(col).multiplyScalar(2.6), w, len, done, ...extra }); };
  const beam = (from, to, col, w, life, done) => { if (B.K.beam.L.length < 38) B.K.beam.L.push({ from, to, c: C3(col).clone().multiplyScalar(3), w, t: 0, life, done }); };

  // ---------- Aufstellung ----------
  // Aus echten Stueckzahlen wird eine zeigbare Zahl: jede Art mindestens einmal, der Rest im Verhaeltnis
  function share(stock, max, ok) {
    const E = Object.entries(stock || {}).filter(([k, n]) => n > 0 && ok(k)).sort((a, b) => b[1] - a[1]).slice(0, max), all = E.reduce((s, e) => s + e[1], 0), out = []; if (!all) return out; const free = Math.max(0, Math.min(max, all) - E.length);
    for (const [k, n] of E) { const c = Math.min(n, 1 + Math.floor(free * n / all)); for (let i = 0; i < c; i++) out.push({ k, i, c, n }); } return out.slice(0, max);
  }
  // Wer faellt in welcher Runde: Verluste aufsummiert, die letzte Runde trifft genau den Endstand
  function doom(units, rounds, total, side) {
    const sum = {}; rounds.forEach((r, ri) => { for (const [k, v] of Object.entries(r[side] || {})) sum[k] = Math.min(total[k] ?? 1e15, (sum[k] || 0) + v); const last = ri === rounds.length - 1; for (const k of new Set(units.map(u => u.k))) { const L = units.filter(u => u.k === k), n = L[0].n, lost = last ? total[k] || 0 : sum[k] || 0, want = lost >= n ? L.length : Math.min(L.length - 1, Math.round(lost / n * L.length)); let have = L.filter(u => u.fall !== undefined).length; for (const u of L) if (have < want && u.fall === undefined) { u.fall = ri; have++; } } });
  }
  // Staerke beider Seiten nach jeder Runde, nur aus den Zahlen des Berichts: [0] ist der Anfang, der letzte Wert genau der Endstand
  function score(m) {
    const num = v => Math.max(0, Number(v) || 0), side = (stock, lost, key) => {
      const all = Object.values(stock).reduce((a, v) => a + num(v), 0), of = L => Object.entries(L || {}).reduce((a, [k, v]) => a + Math.min(num(v), num(stock[k])), 0), end = of(lost), out = [all], sum = {};
      (m.rounds || []).filter(r => r).forEach((r, i, R) => { for (const [k, v] of Object.entries(r[key] || {})) sum[k] = (sum[k] || 0) + num(v); out.push(all - (i === R.length - 1 ? end : Math.min(end, of(sum)))); }); if (out.length === 1 && end) out.push(all - end); /* Verluste ohne Runden: der Endstand gilt trotzdem */ return { all, lost: end, left: out };
    };
    return { foe: side(m.attacking_ships || {}, m.attacker_losses, 'attacker_losses'), own: side({ ...m.defending_ships, ...m.defending_defense }, m.defender_losses, 'defender_losses') };
  }
  // Was die Leiste gerade zeigt: innerhalb einer Runde von ihrem Anfang zu ihrem Ende
  function strength(left, at) { const n = left.length - 1, r = Math.min(n, Math.max(0, Math.floor(at))); return r >= n ? left[n] : Math.round(mix(left[r], left[r + 1], smooth(.2, .92, at - r))); }
  const sizes = {}, sizeOf = k => sizes[k] ??= (() => { const z = new T.Box3().setFromObject(craft(k)).getSize(new T.Vector3()); return Math.max(z.x, z.y, z.z); })();
  // Gleiche Schiffe teilen sich ihre Zeichenaufrufe: je Bauteil ein Aufruf fuer alle
  function crowd(g, units) {
    const by = {}, out = []; for (const u of units) (by[u.k] ??= []).push(u);
    for (const k in by) { const o = craft(k); o.updateMatrixWorld(true); o.traverse(e => { if (!e.isMesh) return; const m = new T.InstancedMesh(e.geometry, e.material, by[k].length); m.frustumCulled = false; m.castShadow = e.castShadow && Q.l > 1; m.receiveShadow = e.receiveShadow; m.instanceMatrix.setUsage(T.DynamicDrawUsage); g.add(m); out.push({ m, rel: e.matrixWorld.clone(), L: by[k] }); }); }
    return out;
  }
  function march() { for (const u of B.ships) u.o.updateMatrix(); for (const c of B.crowd) { c.L.forEach((u, i) => c.m.setMatrixAt(i, u.o.visible ? M4.multiplyMatrices(u.o.matrix, c.rel) : NONE)); c.m.instanceMatrix.needsUpdate = true; } }
  // Feste Plaetze der Angreifer. Gleiche Spalte, gleicher Abstand: niemand kreuzt den Weg eines anderen
  function wedge(L) {
    const few = L.length < 5; for (const u of L) { const s = sizeOf(u.k); u.sc = few ? Math.min(1.9, 13 / s) : Math.min(1.25, 16 / s); u.big = s * u.sc; }
    const lay = (U, F, slope) => U.forEach((u, i) => { const row = Math.floor(i / F.cols), n = Math.min(F.cols, U.length - row * F.cols), c = n % 2 ? [0, -1, 1, -2, 2, -3, 3, -4, 4][i % F.cols] : ((i % F.cols) + .5 - n / 2); u.at = new T.Vector3(c * F.dx, F.y + hash(i, 3) * 1.5 + Math.abs(c) * 1.1 + row * 1.5, F.z - row * F.dz - Math.abs(c) * slope); });
    L.sort((a, b) => b.big - a.big); const heavy = L.filter(u => u.big > 10.6).slice(0, 15), light = L.filter(u => !heavy.includes(u)); if (!few) for (const u of light) if (u.big > 10.6) { u.big = 10.6; u.sc = 10.6 / sizeOf(u.k); } /* mehr grosse Schiffe als Plaetze: die uebrigen fliegen kleiner vorn mit */ lay(heavy, few ? { ...BIG, y: 62, z: -14 } : BIG, 2); lay(light, few ? { ...SMALL, y: heavy.length ? 78 : 62, z: heavy.length ? -44 : -8, dx: 17 } : SMALL, 3.5); L.forEach((u, i) => { u.id = i; });
  }
  function build(m, S) {
    const g = new T.Group(), rounds = (m.rounds || []).filter(r => r), rs = rounds.length ? rounds : [{ attacker_losses: m.attacker_losses || {}, defender_losses: m.defender_losses || {} }], n = score(m), hue = m.attacker_id === C.me ? [MINE, THEM] : [THEM, MINE];
    B = { m, S, g, n, hue, me: m.attacker_id === C.me ? 'foe' : m.defender_id === C.me ? 'own' : '', fought: rounds.length, t: 0, cut: -1, shake: 0, lum: 0, late: [], rs, len: Math.max((rounds.length ? 10 : 4) / rs.length, rs.length > 5 ? 2.7 : 3.4), foe: [], gun: [], ace: [], win: m.winner === 'defender', lost: m.winner === 'attacker', dome: null, slow: 0, stand: 0, seen: 0 };
    B.K = pools(g); B.T1 = 4.6; B.T2 = B.T1 + rs.length * B.len; B.T3 = B.T2 + 7; B.take = (B.T2 - B.T1) / Math.max(1, Math.round((B.T2 - B.T1) / 3.3)); // Dauer einer Einstellung, auch bei nur einer Runde
    B.foe = share(m.attacking_ships, Q.by(12, 18, 42), k => CRAFT[k]); wedge(B.foe);
    // Geschuetze fahren aus dem Boden
    const defs = share(m.defending_defense, Math.min(SITES.length, Q.by(6, 10, 14)), k => GUN[k] && Gear.ready(k)); defs.forEach((u, i) => { const [x, z, sc] = SITES[i], y = S.hgt(x, z); u.o = Gear.make(u.k); u.o.scale.setScalar(sc); u.sc = sc; u.y = y; u.o.position.set(x, y - S.dig, z); u.aim = u.o.userData.parts.aim; u.gun = .3 + rnd(); u.at = new T.Vector3(x, y + 3.2 * sc, z); u.col = '#' + C3(GUN[u.k][2]).lerp(C3(hue[1]), .55).getHexString(); g.add(u.o); }); B.gun = defs;
    // Verteidigende Flotte: zwei Ringe, auf jedem gleiche Geschwindigkeit
    const A = B.ace = share(m.defending_ships, Q.by(6, 8, 20), k => CRAFT[k]), first = A.length > 9 ? Math.floor(A.length * .4) : A.length; A.forEach((u, i) => { const s = sizeOf(u.k), k = i < first ? 0 : 1; u.sc = Math.min(1.25, 10 / s); u.big = s * u.sc; u.r = RINGS[k]; u.w = (k ? (i - first) / (A.length - first) : i / first) * TAU; });
    for (const u of [...B.foe, ...A]) { u.o = new T.Object3D(); u.o.scale.setScalar(u.sc); [u.jz] = jetOf(u.k); u.gun = rnd() * 1.2; } B.ships = [...B.foe, ...A]; B.crowd = crowd(g, B.ships); const inst = (geo, c, n) => { const o = new T.InstancedMesh(geo, glowMat({ opacity: .34 }), Math.max(1, n)); o.frustumCulled = false; o.instanceColor = new T.InstancedBufferAttribute(new Float32Array(Math.max(1, n) * 3), 3); g.add(o); return o; }; B.tail = inst(new T.ConeGeometry(1, 1, 8, 1, true).rotateX(Math.PI / 2).translate(0, 0, .5), 0, B.ships.length);
    doom(B.foe, rs, m.attacker_losses || {}, 'attacker_losses'); doom([...defs], rs, m.defender_losses || {}, 'defender_losses'); doom(A, rs, m.defender_losses || {}, 'defender_losses');
    for (const u of [...B.foe, ...defs, ...A]) if (u.fall !== undefined) u.die = B.T1 + (u.fall + (rs.length < 3 ? .14 : .3) + rnd() * (rs.length < 3 ? .8 : .62)) * B.len;
    if (S.col?.shield && ((m.defending_defense?.pulse_barrier || 0) + (m.defending_defense?.orbital_shield || 0) > 0 || S.lv('shield_generator') > 0)) B.dome = S.col.shield;
    B.homes = Object.keys(PLACE).filter(k => S.lv(k) > 0); B.tall = B.homes.map(k => [PLACE[k][0], PLACE[k][1], PLACE[k][2], PLACE[k][3] + (S.col.b[k]?.top || 10)]); S.s.add(g); S.quiet(true);
  }
  const BALL = { r: 900, y: -935, z: -480 }, deep = (x, z) => BALL.y + Math.sqrt(BALL.r ** 2 - x * x - (z - BALL.z) ** 2);
  // Buehne im Raum: der Planet unten, die Geschuetze auf Plattformen
  function space(s, m) {
    const c = String(m.target_coords || '').replace(/[^\d:]/g, '').split(':').map(Number), pos = c[2] || 8, sun = new T.DirectionalLight('#fff0dc', 3); sun.position.set(-40, 60, 50); s.add(sun, new T.HemisphereLight('#8fb0e8', '#241c30', .8 * AMB));
    const land = pos <= 4 ? 'dry' : pos <= 8 ? 'jungle' : pos <= 11 ? 'sea' : 'ice', p = new T.Mesh(new T.SphereGeometry(BALL.r, 96, 64), planetMat(...LOOK[land].pl.slice(0, 3), { ...LOOK[land].pl[3], scale: 7, gain: .8 })); p.position.set(0, BALL.y, BALL.z); p.rotation.set(1.25, .4, 0); /* Pol zur Seite, sonst liegt nur Eis im Bild */ p.material.uniforms.sun.value.set(-.6, .42, .5); p.material.uniforms.atm.value.multiplyScalar(.4); s.add(p);
    const used = Math.min(SITES.length, Q.by(6, 10, 14)), k = new Kit(); k.add('dark', G.cyl(4.4, 3.2, 1, 6), 0, -1, 0).add('met', G.cyl(4.6, 4.6, .24, 6), 0, -.2, 0).add('cy', G.cyl(1.3, .6, .5, 6), 0, -1.5, 0); const o = k.build(false), any = Object.keys(m.defending_defense || {}).some(q => GUN[q]), count = any ? Math.min(used, share(m.defending_defense, used, q => GUN[q] && Gear.ready(q)).length) : 0, M = [];
    if (count) o.traverse(e => { if (!e.isMesh) return; const q = new T.InstancedMesh(e.geometry, e.material, count); q.frustumCulled = false; for (let i = 0; i < count; i++) { const [x, z, sc] = SITES[i]; M4.makeScale(sc, sc, sc).setPosition(x, 0, z); q.setMatrixAt(i, M4); } s.add(q); M.push(q); });
    return { s, cam: World.stage().cam, hgt: () => 0, dig: 0, far: true, col: null, lv: () => 0, quiet() { }, gone() { p.geometry.dispose(); p.material.dispose(); o.traverse(e => e.geometry?.dispose()); M.forEach(q => q.dispose()); } };
  }
  // ---------- Schuesse ----------
  // Trifft ein Schuss von oben die Kuppel, endet er dort
  function shield(a, b) { if (!B.dome || !B.dome.visible || B.down) return null; const [rx, ry, rz, cx, cy, cz] = DOME, ax = (a.x - cx) / rx, ay = (a.y - cy) / ry, az = (a.z - cz) / rz, dx = (b.x - a.x) / rx, dy = (b.y - a.y) / ry, dz = (b.z - a.z) / rz, q = dx * dx + dy * dy + dz * dz, p = ax * dx + ay * dy + az * dz, r = ax * ax + ay * ay + az * az - 1, d = p * p - q * r; if (d < 0) return null; const u = (-p - Math.sqrt(d)) / q; return u > 0 && u < 1 ? new T.Vector3().lerpVectors(a, b, u) : null; }
  const domeNormal = p => new T.Vector3((p.x - DOME[3]) / DOME[0] ** 2, (p.y - DOME[4]) / DOME[1] ** 2, (p.z - DOME[5]) / DOME[2] ** 2).normalize();
  const nose = u => new T.Vector3(0, 0, -3 * u.sc).applyQuaternion(u.o.quaternion).add(u.o.position);
  const muzzle = u => { const p = new T.Vector3(0, .5, 2.6); if (u.aim) return u.aim.localToWorld(p); return u.at.clone(); };
  const jitter = (u, k = .5) => u.o.position.clone().add(new T.Vector3(spread(u.big || 6), spread(2), spread(u.big || 6)).multiplyScalar(k));
  const spark = (p, col = '#ffb46a', n = 5) => { const c = C3(col); for (let i = 0; i < n; i++) puff(p.x, p.y, p.z, spread(9), spread(9), spread(9), .2 + rnd() * .35, .9 + rnd(), c.r * 4, c.g * 4, c.b * 4); };
  function target(L) { const T1 = L.filter(u => !u.dead && u.die && u.die - B.t < 1.4); return pickOne(T1.length ? T1 : alive(L)); }
  function fireGun(u) {
    const [kind, pause, , n] = GUN[u.k], col = u.col, q = target(B.foe); u.gun = pause * (.8 + rnd() * .5); if (!q || !kind) return; u.on = q; u.kick = 1; const a = muzzle(u); spark(a, col, 3); flash(a, 5, col, .14); boom(.2, kind !== 'rocket');
    if (kind === 'bolt') for (let i = 0; i < n; i++) B.late.push([B.t + i * .07, () => { if (!u.dead) { const p = muzzle(u); bolt(p, jitter(q), 150, col, .28, 5, e => spark(e, col, 4)); } }]);
    else if (kind === 'orb') bolt(a, jitter(q, .3), 70, col, .5, 1, e => { spark(e, col, 10); ring(e, 5, col, .4); }, { trail: col });
    else if (kind === 'beam') beam(() => muzzle(u), () => q.o.position, col, .42, .75, () => { spark(q.o.position, col, 12); ring(q.o.position, q.big * .8, col, .35); });
    else for (let i = 0; i < n; i++) B.late.push([B.t + i * .13, () => { if (u.dead) return; const p = muzzle(u), e = jitter(q, .6); bolt(p, e, 58 + rnd() * 14, '#ffc070', .42, 1.8, h => { fire(h, 5, 6, 1.8); smoke(h, 2, 2, 2.4, 1); boom(.12); }, { bend: new T.Vector3(spread(34), 14 + rnd() * 10, spread(26)), smoke: 1 }); }]);
  }
  // Kein Ziel mehr uebrig: Fehlschuesse in den Boden rund um die Stadt, nie auf ein Gebaeude. Der Bericht kennt keine Schaeden an Gebaeuden.
  const ground = () => { if (B.S.far) { const x = spread(160), z = -190 - rnd() * 120; return new T.Vector3(x, deep(x, z), z); } const [x, z] = pickOne(SITES), a = x + spread(6), b = z + spread(6); return new T.Vector3(a, B.S.hgt(a, b), b); };
  function fireFoe(u) {
    u.gun = .7 + rnd() * .9; const own = alive(B.gun), ace = alive(B.ace), r = rnd(); let q = null, to; const col = B.hue[0]; if (ace.length && r < .28) { q = target(B.ace); to = q.o.position.clone(); } else if (own.length && r < .72) { q = target(B.gun); to = q.at.clone(); } else { to = ground(); }
    const a = nose(u), stop = ace.includes(q) ? null : shield(a, to), end = stop || to, heavy = u.big > 10.6; const hit = e => { if (stop) { ring(e, 6 + rnd() * 4, '#6fdcff', .55, domeNormal(e)); spark(e, '#7fe0ff', 5); B.glow = 1; } else if (ace.includes(q)) { spark(e, col, 6); flash(e, 6, col, .16); } else { fire(e, 6, 6, 2.2); smoke(e, 2, 2, 3, 1.6); B.shake = Math.min(1.2, B.shake + .08); } };
    if (heavy && rnd() < .5) beam(() => nose(u), () => end, col, .5, .55, () => hit(end)); else for (let i = 0; i < (heavy ? 3 : 2); i++) B.late.push([B.t + i * .08, () => { if (!u.dead) bolt(nose(u), end, 130, col, .3, 4.6, hit); }]); boom(.15, true);
  }
  function fireAce(u) { u.gun = .55 + rnd() * .7; const q = target(B.foe); if (q) for (let i = 0; i < 2; i++) B.late.push([B.t + i * .08, () => { if (!u.dead) bolt(nose(u), jitter(q), 140, B.hue[1], .26, 4, e => spark(e, B.hue[1], 4)); }]); }

  // ---------- Ablauf ----------
  function kill(u, own) { u.dead = B.t; if (own && u.aim) { blast(u.at, 1.5, 1); u.aim.visible = false; } else { fire(u.o.position, 10, 5, 2, 4); B.last = B.t; } if (![...B.foe, ...B.gun, ...B.ace].some(q => q.die && !q.dead) && B.t < B.T2 + .5 && !calm) B.slow = 1.1; }
  function tick(t, dt0) {
    if (!B || B.lent) return; const m0 = B.m; if (World.info().view !== (B.S.far ? 'ride' : 'colony')) return stop(); if (++B.seen === 3) $('#film')?.classList.remove('wait'); const dt = dt0 * (B.slow > 0 ? .32 : 1); B.slow = Math.max(0, B.slow - dt0); B.t += dt; const T2 = B.t, act = T2 > B.T1 - .8 && T2 < B.T2;
    for (let i = B.late.length - 1; i >= 0; i--) if (B.late[i][0] <= T2) { const [, f] = B.late[i]; B.late.splice(i, 1); f(); }
    // Angreifer: Anflug und Abzug auf parallelen Bahnen
    const into = 1 - smooth(0, 1, clamp((T2 - .2) / (B.T1 - .9))), away = Math.max(0, T2 - B.T2 - (B.lost ? 5 : 1.2)), off = away ** 2 * 9, sway = calm ? 0 : Math.sin(T2 * .7) * 2.2;
    for (const u of B.foe) { const p = u.o.position; if (u.gone) continue; p.copy(u.at).addScaledVector(IN, into); p.x += sway * (1 - into); p.y += (calm ? 0 : Math.sin(T2 * 1.3 + u.id) * .4) + off * .25; p.z -= off; if (u.dead) { const a = T2 - u.dead; p.y -= a * a * 6; u.o.rotation.z = a * (u.id % 2 ? 1.3 : -1.3); u.o.rotation.x = .1 - a * .5; if (rnd() < dt * 50) { fire(p, 2, 3, 2); smoke(p, 1, 1, 3); } if (a > .95) { u.gone = true; u.o.visible = false; blast(p.clone(), Math.min(2.9, .6 + u.big * .13), u.big > 10.6 || B.foe.length < 5); } continue; }
      u.o.rotation.set(.1 + into * .12, Math.PI * (1 - smooth(0, .8, away)), Math.sin(T2 * .7 + 1) * .05); u.o.visible = off < 260; if (u.die && T2 >= u.die) { const s = pickOne(alive(B.gun).filter(q => GUN[q.k][0])); if (s) beam(() => muzzle(s), () => u.o.position, s.col, .5, .3); kill(u); } else if (act && (u.gun -= dt) < 0) fireFoe(u); }
    // Geschuetze
    for (const u of B.gun) { const up = smooth(0, 1, clamp((T2 - .5) / 1.8)); if (!u.dead) { u.o.position.y = u.y - B.S.dig * (1 - up) + (up < 1 ? spread(.06) : 0); if (up < 1 && B.S.dig && rnd() < dt * 14) smoke(V.set(u.at.x, u.y + .4, u.at.z).clone(), 1, 2, 2.4, 1.2); }
      if (u.aim && !u.dead) { const q = u.on && !u.on.dead ? u.on : u.on = target(B.foe); if (q) { u.o.worldToLocal(W.copy(q.o.position)).sub(u.aim.position); const y = Math.atan2(W.x, W.z), x = -Math.atan2(W.y, Math.hypot(W.x, W.z)), k = Math.min(1, dt * 6); let d = y - u.aim.rotation.y; d = Math.atan2(Math.sin(d), Math.cos(d)); u.aim.rotation.order = 'YXZ'; u.aim.rotation.y += d * k; u.aim.rotation.x += (x * .85 - u.aim.rotation.x) * k; } }
      if (u.die && !u.dead && T2 >= u.die) kill(u, true); if (u.dead && rnd() < dt * 7) smoke(u.at, 1, 1.2, 4, 3); if (act && !u.dead && T2 > 2.6 && (u.gun -= dt) < 0) fireGun(u); }
    // Verteidigende Schiffe kommen waagrecht von vorn, unter den Angreifern hindurch auf ihren Ring
    for (const u of B.ace) { if (u.gone) continue; const [ra, rb] = u.r, w = u.w + T2 * (u.r === RINGS[0] ? .5 : .36), rise = smooth(0, 1, clamp((T2 - .6) / 3.2)), p = u.o.position; p.set(Math.cos(w) * ra, RING.y, RING.z + Math.sin(w) * rb + (1 - rise) * 170); u.o.visible = T2 > .6; if (u.dead) { const a = T2 - u.dead; p.y -= a * a * 3; if (rnd() < dt * 40) { smoke(p, 1, 1, 2.4); fire(p, 1, 3, 1.6); } if (a > .7) { u.gone = true; u.o.visible = false; blast(p.clone(), .5 + u.big * .08); continue; } } W.set(p.x - Math.sin(w) * ra * rise * .06, p.y, p.z + Math.cos(w) * rb * rise * .06 - (1 - rise)); u.o.lookAt(W); u.o.rotateY(Math.PI); u.o.rotateZ(.5 * rise); if (u.die && !u.dead && T2 >= u.die) kill(u); else if (act && !u.dead && rise >= 1 && (u.gun -= dt) < 0) fireAce(u); }
    // Ausgang: der Schild bricht und die gemeldete Beute wandert in die Schiffe, oder die Reste fliehen
    if (T2 > B.T2 && !B.end) { B.end = true; if (B.lost && B.dome?.visible) { B.down = true; for (let i = 0; i < 7; i++) { const w = i / 7 * TAU, p = new T.Vector3(Math.cos(w) * 60, 26, Math.sin(w) * 42 - 4); ring(p, 26, '#6fdcff', 1.1, domeNormal(p)); } boom(1); } } if (T2 > B.T2 + 1 && !B.told) { B.told = true; $('#film')?.classList.add('told'); card(); }
    if (B.lost && T2 > B.T2 + .5 && T2 < B.T2 + 4 && (B.haul = (B.haul || 0) - dt) < 0) { B.haul = .09; const L = Object.keys(m0.loot || {}).filter(k => HAUL[k] && m0.loot[k] > 0), up = alive(B.foe); if (L.length && up.length) { const [k, c] = HAUL[pickOne(L)], u = pickOne(up), q = B.S.far ? ground() : new T.Vector3(PLACE[k][0] + spread(5), PLACE[k][3] + (B.S.col.b[k]?.top || 8), PLACE[k][1] + spread(5)); bolt(q, u.o.position, 52, c, .8, .8, null, { trail: c, bend: new T.Vector3(spread(14), 0, 0) }); } }
    if (B.dome) { B.glow = Math.max(0, (B.glow || 0) - dt * 1.6); B.dome.visible = !B.down; B.dome.material.uniforms.k.value *= 1 + (B.glow || 0) * 1.6 + .6; }
    march(); jets(into, off); effects(dt); B.shake = Math.max(0, B.shake - dt * 1.9); B.lum = Math.max(0, B.lum - dt * 1.1); hud(); if (T2 > B.T3 && !B.stand) { B.stand = 1; document.body.classList.add('film-end'); }
  }
  const HAUL = { metal: ['metal_storage', '#ffb067'], crystal: ['crystal_storage', '#c58bff'], fuel_cells: ['fuel_storage', '#7dffb0'] };
  // Triebwerke in der Farbe der Seite: am Schweif erkennt man, wer zu wem gehoert
  function jets(into, off) {
    B.jets = []; B.ships.forEach((u, i) => { if (!u.o.visible) { B.tail.setMatrixAt(i, NONE); return; } const mine = i < B.foe.length, c = B.hue[mine ? 0 : 1], l = (mine ? 3.5 + into * 16 + Math.min(20, off * .5) : 7) * u.sc; O.position.set(0, 0, u.jz + .2).multiplyScalar(u.sc).applyQuaternion(u.o.quaternion).add(u.o.position); O.quaternion.copy(u.o.quaternion); O.scale.set(.55 * u.sc, .55 * u.sc, l); O.updateMatrix(); B.tail.setMatrixAt(i, O.matrix); CC.set(c); B.tail.instanceColor.setXYZ(i, CC.r * 2.4, CC.g * 2.4, CC.b * 2.4); B.jets.push([O.position.clone(), 3.4 * u.sc, c]); }); O.rotation.set(0, 0, 0); B.tail.instanceMatrix.needsUpdate = B.tail.instanceColor.needsUpdate = true;
  }
  function effects(dt) {
    const { P, bolt: b, beam: r, bit, ring: rg, lamp } = B.K; P.m.material.uniforms.h.value = World.info().H * World.info().dpr * 1.1;
    for (let i = 0; i < P.n; i++) { if (P.l[i] <= 0) { P.s[i] = 0; continue; } const l = P.l[i] -= dt, u = Math.max(0, l / P.f[i]), j = i * 3, k = P.k[i]; P.p[j] += P.v[j] * dt; P.p[j + 1] += P.v[j + 1] * dt; P.p[j + 2] += P.v[j + 2] * dt; const drag = 1 - dt * (k ? .9 : 1.8); P.v[j] *= drag; P.v[j + 1] *= drag; P.v[j + 2] *= drag; P.s[i] = l > 0 ? P.z[i] * (k ? 1.7 - u * .9 : .4 + u * .6) : 0; const a = k ? Math.min(1, u * 1.7) * .62 : u, e = k ? a : u; P.c[i * 4] = P.b[j] * e; P.c[i * 4 + 1] = P.b[j + 1] * e * (k ? 1 : u); P.c[i * 4 + 2] = P.b[j + 2] * e; P.c[i * 4 + 3] = k ? a : 0; } for (const k of ['position', 'aC', 'aS']) P.m.geometry.attributes[k].needsUpdate = true;
    const glare = []; let n = 0; const put = (m, i, c, f) => { O.updateMatrix(); m.setMatrixAt(i, O.matrix); if (c) m.instanceColor.setXYZ(i, c.r * f, c.g * f, c.b * f); };
    for (let i = b.L.length - 1; i >= 0; i--) { const e = b.L[i]; e.t += dt; const u = e.t / e.d; if (u >= 1) { b.L.splice(i, 1); e.done?.(e.b); continue; } const at = (u, o) => { o.lerpVectors(e.a, e.b, u); if (e.bend) o.addScaledVector(e.bend, 4 * u * (1 - u) * .5); return o; }; at(u, O.position); at(Math.min(1, u + .02), W); O.lookAt(W); O.scale.set(e.w, e.w, e.len); put(b.m, n++, e.c, 1); if (e.trail) glare.push([O.position.clone(), 4.6, e.trail]); if (e.smoke && rnd() < dt * 60) { puff(O.position.x, O.position.y, O.position.z, spread(1), spread(1), spread(1), .9, 1.3, .16, .15, .15, 1); puff(O.position.x, O.position.y, O.position.z, 0, 0, 0, .16, 1.7, 4, 2, .5); } if (e.trail && rnd() < dt * 60) puff(O.position.x, O.position.y, O.position.z, spread(2), spread(2), spread(2), .35, 1.9, e.c.r * .6, e.c.g * .6, e.c.b * .6); }
    b.m.count = n; b.m.instanceMatrix.needsUpdate = b.m.instanceColor.needsUpdate = true; n = 0;
    for (let i = r.L.length - 1; i >= 0; i--) { const e = r.L[i]; e.t += dt; if (e.t >= e.life) { r.L.splice(i, 1); e.done?.(); continue; } const f = Math.sin(e.t / e.life * Math.PI), p = e.from(), q = e.to(); O.position.copy(p); O.lookAt(q); const d = p.distanceTo(q); for (const [w, k] of [[1, .55], [.35, 1.6]]) { O.scale.set(e.w * w * (.6 + f * .6), e.w * w * (.6 + f * .6), d); if (n < 40) put(r.m, n++, k > 1 ? CC.copy(e.c).lerp(CC.clone().set(4, 4, 4), .6) : e.c, k * f); } if (rnd() < dt * 40) spark(q, '#ffd9a0', 2); }
    r.m.count = n; r.m.instanceMatrix.needsUpdate = r.m.instanceColor.needsUpdate = true; n = 0;
    for (let i = bit.L.length - 1; i >= 0; i--) { const e = bit.L[i]; if ((e.l -= dt) <= 0) { bit.L.splice(i, 1); continue; } e.v.y -= 15 * dt; e.p.addScaledVector(e.v, dt); O.position.copy(e.p); e.r += e.w * dt; O.rotation.set(e.r, e.r * .7, 0); O.scale.setScalar(e.s * Math.min(1, e.l * 2)); if (rnd() < dt * 6) puff(e.p.x, e.p.y, e.p.z, 0, 0, 0, .4, 1, 2.4, .9, .2); put(bit.m, n++); } O.rotation.set(0, 0, 0); bit.m.count = n; bit.m.instanceMatrix.needsUpdate = true;
    const cam = B.S.cam; n = 0; for (let i = rg.L.length - 1; i >= 0; i--) { const e = rg.L[i], u = (e.t += dt) / e.life; if (u >= 1) { rg.L.splice(i, 1); continue; } O.position.copy(e.p); O.quaternion.copy(e.q || cam.quaternion); O.scale.setScalar(e.size * (.15 + .85 * (1 - (1 - u) ** 3))); put(rg.m, n++, e.c, (1 - u) ** 1.5); } rg.m.count = n; rg.m.instanceMatrix.needsUpdate = rg.m.instanceColor.needsUpdate = true; n = 0;
    O.quaternion.copy(cam.quaternion); for (let i = lamp.L.length - 1; i >= 0; i--) { const e = lamp.L[i], u = (e.t += dt) / e.life; if (u >= 1) { lamp.L.splice(i, 1); continue; } O.position.copy(e.p); O.scale.setScalar(e.s * (.6 + u * .8)); put(lamp.m, n++, e.c, 1 - u); }
    for (const [p, w, c] of glare.concat(B.jets || [])) { if (n >= 110) break; O.position.copy(p); O.scale.setScalar(w); put(lamp.m, n++, CC.set(c), 1.1); } lamp.m.count = n; lamp.m.instanceMatrix.needsUpdate = lamp.m.instanceColor.needsUpdate = true; O.rotation.set(0, 0, 0);
  }

  // ---------- Regie: jede Einstellung ist eine langsame Fahrt; Orte liegen ausserhalb der Bebauung ----------
  const SHOT = {
    rise: (u, o, l) => { if (B.S.far) { o.set(mix(-24, -8, u), mix(74, 66, u), mix(122, 112, u)); l.set(0, mix(62, 50, u), -50); return; } o.set(mix(-34, -16, u), mix(9, 13, u), mix(74, 69, u)); l.set(mix(-4, 2, u), mix(24, 47, u), -34); },
    gun: (u, o, l) => { const L = B.gun.filter(q => q.aim && !q.dead && q.at.z > 30), q = L[B.cut % Math.max(1, L.length)]; if (!q) return SHOT.own(u, o, l); if (B.S.far) { const z = q.at.z + mix(116, 106, u); o.set(q.at.x * .7 + (q.at.x > 0 ? 1 : -1) * mix(12, 4, u), 8, z); l.set(q.at.x * .4, 19, z - 60); return; } /* im Raum steht nichts im Weg: von tief hinten, unten die Geschuetze, oben die Schiffe */ const e = q.at.x > 0 ? -1 : 1, x = q.at.x - e * mix(8.5, 5, u) * q.sc, z = q.at.z + mix(14, 12, u) * q.sc; o.set(x, B.S.hgt(x, z) + 3, z); l.set(mix(q.at.x, 0, .45), q.at.y + 29, q.at.z - 46); },
    front: (u, o, l) => { o.set(mix(16, -10, u), mix(56, 60, u), mix(104, 98, u)); l.set(0, 61, -30); },
    side: (u, o, l) => { const w = mix(.95, .62, u); o.set(Math.sin(w) * 112, mix(52, 58, u), Math.cos(w) * 100 - 10); l.set(0, 55, -18); },
    left: (u, o, l) => { const w = mix(-.9, -.55, u); o.set(Math.sin(w) * 114, mix(62, 55, u), Math.cos(w) * 102 - 8); l.set(0, 55, -18); },
    foe: (u, o, l) => { o.set(mix(40, 16, u), mix(110, 106, u), mix(-122, -114, u)); l.set(0, 55, 8); },
    own: (u, o, l) => { o.set(mix(-26, 8, u), 44, mix(72, 66, u)); l.set(0, 60, -34); },
    leave: (u, o, l) => { o.set(mix(52, 30, u), mix(50, 56, u), mix(96, 108, u)); l.set(0, mix(46, 50, u), mix(-20, -46, u)); } };
  const ORDER = ['front', 'gun', 'foe', 'side', 'own', 'left', 'gun', 'foe'], P0 = new T.Vector3(), L0 = new T.Vector3();
  // Steht die Kamera in einem Gebaeude, oder steht eins vor ihr?
  const inside = (x, y, z, pad) => B.tall.some(([a, b, R, top]) => y < top + pad && Math.hypot(x - a, z - b) < R * 1.1 + pad);
  function blocked(o, l, far) { if (inside(o.x, o.y, o.z, 3)) return true; for (let i = 1; i < 12; i++) { const u = i / 12 * far; if (inside(mix(o.x, l.x, u), mix(o.y, l.y, u), mix(o.z, l.z, u), 0)) return true; } return false; }
  // Hochkant sieht man seitlich weniger: weiter weg. Was im Weg steht, wird fuer die ganze Einstellung ueberflogen, nicht mitten in der Fahrt.
  function shot(k, u) {
    const low = k === 'gun' && B.gun.some(q => q.aim && !q.dead && q.at.z > 30) || k === 'rise', back = low ? 1 : clamp(1.15 / B.S.cam.aspect, 1, 1.3), at = v => { SHOT[k](v, P0, L0); P0.sub(L0).multiplyScalar(back).add(L0); P0.y = Math.max(P0.y, B.S.hgt(P0.x, P0.z) + 2.6); };
    const id = k + B.cut; if (B.shot !== id) { B.shot = id; B.lift = 0; for (; B.lift < 40; B.lift += 3) { let bad = false; for (const v of [0, .25, .5, .75, 1]) { at(v); P0.y += B.lift; bad ||= blocked(P0, L0, low ? .12 : .7); } if (!bad) break; } }
    at(calm ? .5 : u); P0.y += B.lift;
  }
  function film(cam) {
    if (!B) return; const t = B.t, r = Math.floor((t - B.T1) / B.take); let k, u; if (t < B.T1) { k = 'rise'; u = t / B.T1; B.cut = 0; } else if (t < B.T2) { k = ORDER[r % 8]; u = (t - B.T1) / B.take - r; B.cut = r; } else { k = 'leave'; u = Math.min(1, (t - B.T2) / 9); B.cut = 99; }
    shot(k, u); const s = quiet ? 0 : B.shake * B.shake * .32; cam.position.set(P0.x + spread(s), P0.y + spread(s), P0.z + spread(s)); cam.lookAt(L0.x + spread(s), L0.y + spread(s), L0.z); cam.clearViewOffset(); return quiet ? 0 : B.lum;
  }
  // ---------- Einblendung ----------
  const $ = q => document.querySelector(q);
  const said = (k, o = {}) => C.esc(Object.entries(o).reduce((s, [q, v]) => s.replace('{' + q + '}', v), C.t(k))), nameOf = q => (q === 'foe' ? B.m.attacker_name : B.m.defender_name) || C.t(q === 'foe' ? 'v2_attacker' : 'v2_defender'), side = q => 'foe own'.includes(q) && B.hue[q === 'foe' ? 0 : 1] === MINE ? 'mine' : 'them';
  const role = q => `<small>${said(q === 'foe' ? 'v2_attacker' : 'v2_defender')}${B.me === q ? `<mark>${said('v2_you')}</mark>` : ''}</small><span>${C.esc(nameOf(q))}</span>`;
  // Runde und Staerke: immer die Zahlen aus dem Bericht
  function hud() {
    const e = $('#film'); if (!e) return; const at = B.t >= B.T2 ? 99 : Math.max(0, (B.t - B.T1) / B.len), r = Math.min(B.fought, Math.floor(at) + 1);
    for (const q of ['foe', 'own']) { const n = B.n[q], L = q === 'foe' ? B.foe : [...B.gun, ...B.ace], k = Math.floor(at), v = B.t < B.T1 ? n.all : L.length === n.all && k + 1 < n.left.length ? clamp(n.all - L.filter(u => u.dead).length, n.left[k + 1], n.left[k]) /* jedes Schiff ist zu sehen: Zahl und Bild fallen zusammen */ : strength(n.left, at); if (B['at' + q] === v) continue; B['at' + q] = v; const d = e.querySelector('.' + q); d.querySelector('i').style.width = (n.all ? v / n.all * 100 : 0) + '%'; d.querySelector('b').textContent = C.fmt(v); }
    const now = B.t < B.T1 ? 0 : r; if (B.round !== now) { B.round = now; e.querySelector('.when b').textContent = B.fought && now ? said('v2_war_round', { n: now, all: B.fought }) : ''; e.querySelectorAll('.when i').forEach((q, i) => q.classList.toggle('on', i < now)); } if (B.t > B.T1 - .6 && !B.met) { B.met = true; e.classList.add('met'); } if (B.t > B.T2 - .02 && !B.over) { B.over = true; e.classList.add('over'); }
  }
  // Ausgang aus Sicht des Spielers
  const verdict = (me, winner, loot) => winner === 'draw' || !['attacker', 'defender'].includes(winner) ? ['draw', 'v2_war_draw'] : me === 'foe' ? winner === 'attacker' ? ['win', 'v2_victory'] : ['lost', 'v2_defeat'] : winner === 'defender' ? ['win', 'v2_war_win'] : ['lost', loot ? 'v2_war_lost' : 'v2_war_broken'];
  function card() {
    const m = B.m, e = $('#film .fin'); if (!e) return; const img = { metal: 'Ferronit', crystal: 'Crytite', fuel_cells: 'Brennzellen' }, goods = o => Object.keys(img).map(q => [q, Number(o?.[q]) || 0]).filter(q => q[1] > 0).map(([q, v]) => `<span><img src="/static/img/res/${img[q]}.webp" alt="${said(q)}">${C.fmt(v)}</span>`).join(''), loot = goods(m.loot), left = goods(m.debris), [k, title] = verdict(B.me, m.winner, !!loot); e.className = 'fin ' + k;
    const half = q => `<div class="${side(q)}">${role(q)}<p>${said('v2_losses')}: <b>${said('v2_war_of', { n: C.fmt(B.n[q].lost), all: C.fmt(B.n[q].all) })}</b></p></div>`;
    e.innerHTML = `<h2>${said(title)}</h2>${k === 'draw' ? '' : `<p>${said('v2_war_winner', { name: nameOf(B.lost ? 'foe' : 'own') })}</p>`}<div class="both">${half('foe')}${half('own')}</div>${loot ? `<p class="loot">${said('v2_war_loot', { name: nameOf('foe') })}: ${loot}</p>` : ''}${left ? `<p class="loot">${said('v2_debris')}: ${left}</p>` : ''}${C.more?.() ? `<p>${said('v2_war_more', { n: C.more() })}</p>` : ''}<div class="keys"><button data-war="again">${said('v2_war_again')}</button><button class="go" data-war="off">${said('v2_ok')}</button></div>`;
  }
  // far = Buehne im Raum; after laeuft, wenn der Spieler den Film schliesst
  let turn = 0, busy = 0; const LIMIT = 20000;
  // Geschuetzmodelle holen. false: Laden fehlgeschlagen oder dauert zu lange
  async function load(m) {
    const L = Object.keys(m?.defending_defense || {}).filter(k => GUN[k]), here = () => typeof DecompressionStream === 'undefined' /* alter Browser: Film ohne Geschuetzmodelle */ || L.every(k => Gear.ready(k)); let late; const slow = setTimeout(() => C.busy(true), 250); busy++;
    try { await Promise.race([Gear.need(L), new Promise(f => { late = setTimeout(f, LIMIT); })]); return here(); } catch { return false; } finally { clearTimeout(slow); clearTimeout(late); if (!--busy) C.busy(false); }
  }
  // true: laeuft. false: geht nicht. null: der Spieler ist inzwischen woanders, dann bleibt alles, wie er es hat
  async function play(m, far = false, after = null) {
    const at = C.spot(), free = () => !B && (far || World.info().view === 'colony'); if (!m?.attacking_ships || !share(m.attacking_ships, 1, k => CRAFT[k]).length || !free()) return false; const my = ++turn, ok = await load(m); if (my !== turn || B || C.spot() !== at) return null; if (!ok || !free()) return false;
    if (far) World.arena({ build: s => build(m, space(s, m)), tick, view: film }); else build(m, { ...World.stage(), dig: 7 }); B.after = after; document.body.classList.remove('film-end'); document.body.classList.add('film');
    $('#film')?.remove(); const e = document.createElement('div'), team = q => `<div class="team ${q} ${side(q)}">${role(q)}<b></b><em><i></i></em></div>`; e.after = after; e.id = 'film'; e.className = 'wait'; e.innerHTML = `<i class="lid"></i><i class="lid"></i><div class="when"><b></b><span>${B.fought > 1 ? '<i></i>'.repeat(B.fought) : ''}</span></div><button class="x" data-war="off" aria-label="${said('v2_dig_close')}">&#x2715;</button>${team('foe')}${team('own')}<h3>${said('v2_war_head', { a: nameOf('foe'), b: m.target_planet_name || nameOf('own') })}<small>${C.esc(m.target_coords || '')}</small></h3><button class="skip" data-war="skip">${said('v2_war_skip')}</button><div class="fin"></div>`; document.body.append(e);
    e.addEventListener('click', q => { const k = q.target.closest('[data-war]')?.dataset.war; if (k === 'off') quit(!!q.target.closest('.fin')); else if (k === 'again') { if (!B) return; /* zweiter Tipp */ q.target.closest('button').disabled = true; stop(true); e.classList.add('wait'); play(m, far, after).then(ok => { if (!ok && e.isConnected) { close(); if (ok === false) after?.(); } }); } else if (k === 'skip') skip(); });
    if (!far) World.film(film); hud(); return true;
  }
  // Ans Ende springen: wer laut Bericht faellt, ist gefallen, ohne dass alles auf einmal explodiert
  function skip() { if (!B || B.end) return; let n = 0; for (const u of [...B.foe, ...B.gun, ...B.ace]) if (u.die && !u.dead) { if (n++ < 6) u.die = B.T2 - .02; else { u.dead = B.T2 - 9; if (u.jz !== undefined) { u.gone = true; u.o.visible = false; } else if (u.aim) u.aim.visible = false; } } B.late.length = 0; B.K.bolt.L.length = B.K.beam.L.length = 0; B.t = Math.max(B.t, B.T2 - .01); B.slow = 0; }
  addEventListener('keydown', e => { if (e.key !== 'Escape' || B?.lent || !B && !$('#film')) return; e.preventDefault(); e.stopImmediatePropagation(); quit(); }, true);
  // Leihgabe fuer den Titanenflug: dieselben Schuesse, Funken und Truemmer in einer anderen Szene
  function lend(g, cam) { if (B) return null; B = { lent: true, K: pools(g), g, S: { cam }, late: [], shake: 0, lum: 0 }; return { bolt, beam, fire, smoke, spark, ring, blast, effects, boom }; }
  function wipe(b) {
    for (const k of ['bolt', 'beam', 'bit', 'ring', 'lamp']) { b.K[k].m.dispose(); b.K[k].m.geometry.dispose(); if (k !== 'bit') b.K[k].m.material.dispose(); } b.K.P.m.geometry.dispose(); b.K.P.m.material.dispose();
    if (b.tail) { b.tail.dispose(); b.tail.geometry.dispose(); b.tail.material.dispose(); } for (const c of b.crowd || []) c.m.dispose(); /* Netze und Materialien der Schiffe gehoeren allen */ b.S.gone?.();
  }
  function back() { if (!B?.lent) return; const b = B; B = null; wipe(b); }
  const close = () => { $('#film')?.remove(); document.body.classList.remove('film', 'film-end'); };
  // Schliessen geht auch in dem Augenblick, in dem "Noch einmal" gerade neu anfaengt
  function quit(on) { turn++; if (B) return stop(false, on); const e = $('#film'); if (!e) return; close(); e.after?.(on); }
  function stop(keep, on) { // on: der Spieler hat "Weiter" gedrueckt, sonst Kreuz, Esc oder eine andere Ansicht
    if (!B || B.lent) return; const b = B; B = null; b.S.quiet(false); b.S.s.remove(b.g); if (b.S.far) World.arena(null); else World.film(null); wipe(b); if (!keep) { close(); b.after?.(on); }
  }
  return { init, load, play, stop, tick, lend, back, get on() { return !!B && !B.lent; }, get far() { return !!B?.S.far; }, _b: () => B, _film: film };
})();
