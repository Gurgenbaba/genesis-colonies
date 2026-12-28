// GC-V2-WORLD-001: Kampf um die Kolonie als Film. Grundlage ist immer der fertige Kampfbericht des Servers: jede Runde, jeder Verlust, der Ausgang.
// Hier wird nichts entschieden, nur gezeigt. Alles Bewegte hat feste, parallele Bahnen: Angreifer schweben auf eigenen Plaetzen, Abfangjaeger
// teilen sich einen Ring darunter, Geschuetze stehen auf freien Flaechen. Schuesse, Funken und Truemmer kommen aus festen Vorraeten.
const War = (() => {
  const calm = matchMedia('(prefers-reduced-motion:reduce)').matches, rnd = Math.random, spread = v => (rnd() - .5) * v, V = new T.Vector3(), W = new T.Vector3(), O = new T.Object3D(), CC = new T.Color(), Z = new T.Vector3(0, 0, 1);
  // Freie Flaechen fuer Geschuetze, gemessen wie die Strassen: x, z, Groesse
  const SITES = [[19.5, 43.5, 1.6], [28, 45, 1.6], [11, 45, 1.3], [36.5, 43, 1.4], [54, 45.3, 1.4], [-33, 58, 1.5], [64.5, 33, 1.6], [0, -25.5, 1.2], [33, -10, 1.2], [-47, 58, 1.5], [-11.5, 14.5, 1.1], [59, -.5, 1.2], [45, 45.2, 1.3], [71, 38, 1.5]];
  // Waffe je Anlage: Art, Pause zwischen Salven, Farbe
  const GUN = { slug_launcher: ['bolt', .5, '#ffb45a', 3], sentinel_turret: ['bolt', .42, '#6fdcff', 2], plasma_arc: ['orb', 1.1, '#c86bff', 1], ion_bastion: ['beam', 1.7, '#5ff0ff', 1], flak_array: ['rocket', 1.5, '#ffd27a', 4], pulse_barrier: ['', 9, '#50ffa0', 0], orbital_shield: ['', 9, '#50e0ff', 0] };
  const LINE = [0, 61, -30], IN = new T.Vector3(0, 46, -150), RING = { y: 49, x: 0, z: -14, a: 47, b: 31 }, DOME = [92, 44, 66, 0, -3, -4];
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
  const glowMat = () => new T.MeshBasicMaterial({ transparent: true, blending: T.AdditiveBlending, depthWrite: false, toneMapped: false });
  function pools(g) {
    const inst = (geo, mat, n, tint) => { const m = new T.InstancedMesh(geo, mat, n); m.frustumCulled = false; m.count = 0; if (tint) m.instanceColor = new T.InstancedBufferAttribute(new Float32Array(n * 3), 3); g.add(m); return m; };
    const n = Q.by(420, 1100, 2200), pg = new T.BufferGeometry(), at = (k, s) => { const a = new T.BufferAttribute(new Float32Array(n * s), s); a.setUsage(T.DynamicDrawUsage); pg.setAttribute(k, a); return a.array; }, P = { n, i: 0, p: at('position', 3), c: at('aC', 4), s: at('aS', 1), v: new Float32Array(n * 3), l: new Float32Array(n), f: new Float32Array(n), z: new Float32Array(n), k: new Uint8Array(n), b: new Float32Array(n * 3) };
    // vormultipliert: Feuer leuchtet auf (a = 0), Rauch deckt ab (a = 1), beides in einem Aufruf
    const pm = new T.ShaderMaterial({ transparent: true, depthWrite: false, blending: T.CustomBlending, blendSrc: T.OneFactor, blendDst: T.OneMinusSrcAlphaFactor, uniforms: { h: { value: 500 } }, vertexShader: 'attribute vec4 aC;attribute float aS;varying vec4 c;uniform float h;void main(){c=aC;vec4 q=modelViewMatrix*vec4(position,1.);gl_Position=projectionMatrix*q;gl_PointSize=min(190.,aS*h/max(1.,-q.z));}', fragmentShader: 'varying vec4 c;void main(){float d=length(gl_PointCoord-.5)*2.;if(d>1.)discard;float a=(1.-d)*(1.-d)*(1.+d);gl_FragColor=vec4(c.rgb*a,c.a*a);}' });
    P.m = new T.Points(pg, pm); P.m.frustumCulled = false; P.m.renderOrder = 5; g.add(P.m);
    return { P, bolt: { m: inst(new T.BoxGeometry(1, 1, 1), glowMat(), 260, 1), L: [] }, beam: { m: inst(new T.CylinderGeometry(1, 1, 1, 7, 1, true).translate(0, .5, 0).rotateX(Math.PI / 2), glowMat(), 40, 1), L: [] }, bit: { m: inst(new T.TetrahedronGeometry(.5), MAT.gun, Q.by(40, 90, 160)), L: [] }, ring: { L: [] } };
  }
  function puff(x, y, z, vx, vy, vz, life, size, r, g, b, smoke = 0) { const P = B.K.P, i = P.i = (P.i + 1) % P.n; P.p.set([x, y, z], i * 3); P.v.set([vx, vy, vz], i * 3); P.b.set([r, g, b], i * 3); P.l[i] = P.f[i] = life; P.z[i] = size; P.k[i] = smoke; }
  const fire = (p, n, sp, size, hot = 3) => { for (let i = 0; i < n; i++) { const q = sp * (.3 + rnd()); V.set(spread(2), spread(2), spread(2)).normalize(); const w = rnd(); puff(p.x + V.x * .6, p.y + V.y * .6, p.z + V.z * .6, V.x * q, V.y * q + 1, V.z * q, .35 + rnd() * .7, size * (.5 + rnd()), hot, hot * (.25 + w * .5), hot * w * .16); } };
  const smoke = (p, n, sp, size, life = 2.2) => { for (let i = 0; i < n; i++) { const d = .06 + rnd() * .12; puff(p.x + spread(size * .5), p.y + spread(size * .4), p.z + spread(size * .5), spread(sp), rnd() * sp * .6 + .6, spread(sp), life * (.6 + rnd() * .7), size * (.7 + rnd() * .8), d, d, d * 1.15, 1); } };
  function ring(p, size, col, life = .7, flat) { if (B.K.ring.L.length > 14) return; const m = new T.Mesh(RG, glowMat()); m.material.color.copy(C3(col)).multiplyScalar(3); m.material.side = T.DoubleSide; m.position.copy(p); if (flat) m.quaternion.setFromUnitVectors(Z, flat); B.g.add(m); B.K.ring.L.push({ m, t: 0, life, size, flat }); }
  const RG = new T.RingGeometry(.93, 1, 56); RG.userData.keep = 1;
  function blast(p, s, big) {
    fire(p, Q.by(9, 18, 30) * (big ? 1.6 : 1) | 0, 5 * s, 2.6 * s, 4); smoke(p, Q.by(3, 6, 11), 2.4 * s, 4.4 * s); ring(p, 7 * s, '#ffb46a', .5 + s * .12); const h = halo('#ffd9a0', 15 * s, 1); h.position.copy(p); B.g.add(h); B.flash.push({ h, t: 0, s: 15 * s }); B.shake = Math.min(1.6, B.shake + .3 * s); B.lum = Math.min(.5, B.lum + .1 * s);
    for (let i = 0, n = Q.by(3, 6, 10) * s | 0; i < n && B.K.bit.L.length < B.K.bit.m.instanceMatrix.count; i++) B.K.bit.L.push({ p: p.clone(), v: new T.Vector3(spread(16) * s, rnd() * 9 * s, spread(16) * s), r: rnd() * 6, w: spread(14), s: (.4 + rnd() * .9) * s, l: 1.1 + rnd() * .9 }); boom(Math.min(1, s * .55));
  }
  const bolt = (a, b, v, col, w, len, done, extra) => { if (B.K.bolt.L.length < 250) B.K.bolt.L.push({ a: a.clone(), b: b.clone(), d: Math.max(.05, a.distanceTo(b) / v), t: 0, c: C3(col).clone().multiplyScalar(4), w, len, done, ...extra }); };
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
  function build(m) {
    const S = World.stage(), g = new T.Group(), sumOf = L => Object.values(L || {}).reduce((a, b) => a + b, 0), rounds = (m.rounds || []).filter(r => r).slice(0, 8), rs = rounds.length ? rounds : [{ attacker_losses: {}, defender_losses: m.defender_losses || {} }];
    B = { m, S, g, t: 0, cut: -1, shake: 0, lum: 0, flash: [], late: [], rs, len: Math.max(10 / rs.length, rs.length > 5 ? 2.7 : 3.4), foe: [], gun: [], ace: [], win: m.winner === 'defender', lost: m.winner === 'attacker', dome: null, slow: 0, stand: 0 };
    B.K = pools(g); B.T1 = 4.6; B.T2 = B.T1 + rs.length * B.len; B.T3 = B.T2 + 5.2; B.take = (B.T2 - B.T1) / Math.round((B.T2 - B.T1) / 3.3); // Dauer einer Einstellung, auch bei nur einer Runde
    // Angreifer: ein Raster hoch ueber der Stadt, grosse Schiffe in der Mitte
    const L = share(m.attacking_ships, Q.by(9, 16, 24), k => CRAFT[k]), box = new T.Box3(); for (const u of L) { u.o = craft(u.k); const z = box.setFromObject(u.o).getSize(V), big = Math.max(z.x, z.z, z.y); u.sc = Math.min(1.9, 13.5 / big); u.big = big * u.sc; u.o.scale.setScalar(u.sc); const [jz, jc] = jetOf(u.k), h = halo(m.attacker_id === C.me ? jc : '#ff3a4a', 2.6, .9); h.position.set(0, 0, jz + .3); u.o.add(h); u.gun = rnd() * 1.2; g.add(u.o); }
    L.sort((a, b) => b.big - a.big); const cols = 6, spot = []; for (let r = 0; r < 4; r++) for (let c = 0; c < cols; c++) spot.push([(c - 2.5) * 16.5 + (r % 2 ? 2 : -2), (r - 1.2) * 17]); spot.sort((a, b) => Math.hypot(a[0], a[1] * 1.3) - Math.hypot(b[0], b[1] * 1.3)); L.forEach((u, i) => { u.at = new T.Vector3(LINE[0] + spot[i][0], LINE[1] + hash(i, 3) * 2, LINE[2] + spot[i][1]); u.id = i; }); B.foe = L;
    // Geschuetze fahren aus dem Boden
    const defs = share(m.defending_defense, Math.min(SITES.length, Q.by(6, 10, 14)), k => GUN[k] && Gear.ready(k)); defs.forEach((u, i) => { const [x, z, sc] = SITES[i], y = S.hgt(x, z); u.o = Gear.make(u.k); u.o.scale.setScalar(sc); u.sc = sc; u.y = y; u.o.position.set(x, y - 7, z); u.aim = u.o.userData.parts.aim; u.gun = .3 + rnd(); u.at = new T.Vector3(x, y + 3.2 * sc, z); g.add(u.o); }); B.gun = defs;
    // Eigene Flotte faengt ab: ein gemeinsamer Ring, gleiche Geschwindigkeit
    B.ace = share(m.defending_ships, Q.by(4, 6, 9), k => CRAFT[k]); B.ace.forEach((u, i) => { u.o = craft(u.k); const z = box.setFromObject(u.o).getSize(V); u.sc = Math.min(1.3, 9 / Math.max(z.x, z.z)); u.o.scale.setScalar(u.sc); u.w = i / B.ace.length * TAU; const [jz, jc] = jetOf(u.k), h = halo(jc, 2.4, .9); h.position.set(0, 0, jz + .3); u.o.add(h); u.gun = rnd(); g.add(u.o); });
    doom(B.foe, rs, m.attacker_losses || {}, 'attacker_losses'); doom([...defs], rs, m.defender_losses || {}, 'defender_losses'); doom(B.ace, rs, m.defender_losses || {}, 'defender_losses');
    for (const u of [...B.foe, ...defs, ...B.ace]) if (u.fall !== undefined) u.die = B.T1 + (u.fall + (rs.length < 3 ? .14 : .3) + rnd() * (rs.length < 3 ? .8 : .62)) * B.len;
    if (S.col.shield && ((m.defending_defense?.pulse_barrier || 0) + (m.defending_defense?.orbital_shield || 0) > 0 || S.lv('shield_generator') > 0)) B.dome = S.col.shield;
    B.homes = Object.keys(PLACE).filter(k => S.lv(k) > 0); B.n = { foe: sumOf(m.attacking_ships), foeL: sumOf(m.attacker_losses), own: sumOf(m.defending_ships) + sumOf(m.defending_defense), ownL: sumOf(m.defender_losses) }; S.s.add(g); S.quiet(true);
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
    const [kind, pause, col, n] = GUN[u.k], q = target(B.foe); u.gun = pause * (.8 + rnd() * .5); if (!q || !kind) return; u.on = q; u.kick = 1; const a = muzzle(u); spark(a, col, 3); boom(.2, kind !== 'rocket');
    if (kind === 'bolt') for (let i = 0; i < n; i++) B.late.push([B.t + i * .07, () => { if (!u.dead) { const p = muzzle(u); bolt(p, jitter(q), 150, col, .28, 5, e => spark(e, col)); } }]);
    else if (kind === 'orb') bolt(a, jitter(q, .3), 70, col, 1.3, 2.2, e => { spark(e, col, 10); ring(e, 5, col, .4); }, { trail: col });
    else if (kind === 'beam') beam(() => muzzle(u), () => q.o.position, col, .42, .75, () => spark(q.o.position, col, 12));
    else for (let i = 0; i < n; i++) B.late.push([B.t + i * .13, () => { if (u.dead) return; const p = muzzle(u), e = jitter(q, .6); bolt(p, e, 58 + rnd() * 14, '#ffc070', .42, 1.8, h => { fire(h, 5, 6, 1.8); smoke(h, 2, 2, 2.4, 1); boom(.12); }, { bend: new T.Vector3(spread(34), 14 + rnd() * 10, spread(26)), smoke: 1 }); }]);
  }
  function fireFoe(u) {
    u.gun = .7 + rnd() * .9; const own = alive(B.gun), ace = alive(B.ace), r = rnd(); let q = null, to; if (ace.length && r < .28) { q = target(B.ace); to = q.o.position.clone(); } else if (own.length && r < .72) { q = target(B.gun); to = q.at.clone(); } else { const [x, z, R, h] = PLACE[pickOne(B.homes.length ? B.homes : ['command_center'])]; to = new T.Vector3(x + spread(R), h + 4 + rnd() * 8, z + spread(R)); }
    const a = nose(u), stop = ace.includes(q) ? null : shield(a, to), end = stop || to, heavy = u.big > 9; const hit = e => { if (stop) { ring(e, 6 + rnd() * 4, '#6fdcff', .55, domeNormal(e)); spark(e, '#7fe0ff', 5); B.glow = 1; } else { fire(e, 6, 6, 2.2); smoke(e, 2, 2, 3, 1.6); B.shake = Math.min(1.2, B.shake + .08); } };
    if (heavy && rnd() < .5) beam(() => nose(u), () => end, '#ff4a3a', .5, .55, () => hit(end)); else for (let i = 0; i < (heavy ? 3 : 2); i++) B.late.push([B.t + i * .08, () => { if (!u.dead) bolt(nose(u), end, 130, '#ff5a3c', .3, 4.6, hit); }]); boom(.15, true);
  }
  function fireAce(u) { u.gun = .55 + rnd() * .7; const q = target(B.foe); if (q) for (let i = 0; i < 2; i++) B.late.push([B.t + i * .08, () => { if (!u.dead) bolt(nose(u), jitter(q), 140, '#7fe8ff', .24, 3.6, e => spark(e, '#7fe8ff', 4)); }]); }

  // ---------- Ablauf ----------
  function kill(u, own) { u.dead = B.t; if (own && u.aim) { blast(u.at, 1.5, 1); u.aim.visible = false; } else { fire(u.o.position, 10, 5, 2, 4); B.last = B.t; } if (![...B.foe, ...B.gun, ...B.ace].some(q => q.die && !q.dead) && B.t < B.T2 + .5) B.slow = 1.1; }
  function tick(t, dt0) {
    if (!B || B.lent) return; if (World.info().view !== 'colony') return stop(); const dt = dt0 * (B.slow > 0 ? .32 : 1); B.slow = Math.max(0, B.slow - dt0); B.t += dt; const T2 = B.t, act = T2 > B.T1 - .8 && T2 < B.T2;
    for (let i = B.late.length - 1; i >= 0; i--) if (B.late[i][0] <= T2) { const [, f] = B.late[i]; B.late.splice(i, 1); f(); }
    // Angreifer: Anflug und Abzug auf parallelen Bahnen
    const into = 1 - smooth(0, 1, clamp((T2 - .2) / (B.T1 - .9))), away = Math.max(0, T2 - B.T2 - (B.lost ? 2.4 : .7)), off = away ** 2 * 9, sway = Math.sin(T2 * .7) * 2.2;
    for (const u of B.foe) { const p = u.o.position; if (u.gone) continue; p.copy(u.at).addScaledVector(IN, into); p.x += sway * (1 - into); p.y += Math.sin(T2 * 1.3 + u.id) * .4 + off * .25; p.z -= off; if (u.dead) { const a = T2 - u.dead; p.y -= a * a * 6; u.o.rotation.z = a * (u.id % 2 ? 1.3 : -1.3); u.o.rotation.x = .1 - a * .5; if (rnd() < dt * 50) { fire(p, 2, 3, 2); smoke(p, 1, 1, 3); } if (a > .95) { u.gone = true; u.o.visible = false; blast(p.clone(), Math.min(2.9, 1 + u.big * .14), 1); } continue; }
      u.o.rotation.set(.1 + into * .12, Math.PI * (1 - smooth(0, .8, away)), Math.sin(T2 * .7 + 1) * .05); u.o.visible = off < 260; if (u.die && T2 >= u.die) { const s = pickOne(alive(B.gun).filter(q => GUN[q.k][0])); if (s) beam(() => muzzle(s), () => u.o.position, GUN[s.k][2], .5, .3); kill(u); } else if (act && (u.gun -= dt) < 0) fireFoe(u); }
    // Geschuetze
    for (const u of B.gun) { const up = smooth(0, 1, clamp((T2 - .5) / 1.8)); if (!u.dead) { u.o.position.y = u.y - 7 * (1 - up) + (up < 1 ? spread(.06) : 0); if (up < 1 && rnd() < dt * 14) smoke(V.set(u.at.x, u.y + .4, u.at.z).clone(), 1, 2, 2.4, 1.2); }
      if (u.aim && !u.dead) { const q = u.on && !u.on.dead ? u.on : u.on = target(B.foe); if (q) { u.o.worldToLocal(W.copy(q.o.position)).sub(u.aim.position); const y = Math.atan2(W.x, W.z), x = -Math.atan2(W.y, Math.hypot(W.x, W.z)), k = Math.min(1, dt * 6); let d = y - u.aim.rotation.y; d = Math.atan2(Math.sin(d), Math.cos(d)); u.aim.rotation.order = 'YXZ'; u.aim.rotation.y += d * k; u.aim.rotation.x += (x * .85 - u.aim.rotation.x) * k; } }
      if (u.die && !u.dead && T2 >= u.die) kill(u, true); if (u.dead && rnd() < dt * 7) smoke(u.at, 1, 1.2, 4, 3); if (act && !u.dead && T2 > 2.6 && (u.gun -= dt) < 0) fireGun(u); }
    // Abfangjaeger
    const home = clamp((T2 - B.T2 - 2) / 2.5); for (const u of B.ace) { if (u.gone) continue; const w = u.w + T2 * .55, rise = smooth(0, 1, clamp((T2 - 1) / 2.4)), p = u.o.position; p.set(RING.x + Math.cos(w) * RING.a, RING.y, RING.z + Math.sin(w) * RING.b); u.o.visible = rise > 0; if (u.dead) { const a = T2 - u.dead; p.y -= a * a * 3; if (rnd() < dt * 40) smoke(p, 1, 1, 2.4); if (a > .7) { u.gone = true; u.o.visible = false; blast(p.clone(), 1); continue; } } else p.y += (1 - rise) * 60; W.set(RING.x + Math.cos(w + .06) * RING.a, p.y, RING.z + Math.sin(w + .06) * RING.b); u.o.lookAt(W); u.o.rotateY(Math.PI); u.o.rotateZ(.5); if (u.die && !u.dead && T2 >= u.die) kill(u); else if (act && !u.dead && rise >= 1 && (u.gun -= dt) < 0) fireAce(u); }
    // Ausgang: Schild bricht, Treffer in der Stadt, oder die Reste fliehen
    if (T2 > B.T2 && !B.end) { B.end = true; card(); if (B.lost) { if (B.dome?.visible) { B.down = true; for (let i = 0; i < 7; i++) { const w = i / 7 * TAU, p = new T.Vector3(Math.cos(w) * 60, 26, Math.sin(w) * 42 - 4); ring(p, 26, '#6fdcff', 1.1, domeNormal(p)); } boom(1); } const L = B.homes.slice().sort(() => rnd() - .5).slice(0, 8); L.forEach((k, i) => B.late.push([T2 + .4 + i * .3, () => { const [x, z, R, h] = PLACE[k], p = new T.Vector3(x + spread(R * .8), h + 6 + rnd() * 6, z + spread(R * .8)), u = pickOne(alive(B.foe)); if (u) beam(() => nose(u), () => p, '#ff4a3a', .8, .4, () => blast(p, 1.7, 1)); else blast(p, 1.7, 1); (B.burn ??= []).push(p); }])); } }
    for (const p of B.burn || []) { if (rnd() < dt * 11) smoke(p, 1, 2, 7, 3.4); if (rnd() < dt * 26) puff(p.x + spread(3), p.y - 1, p.z + spread(3), spread(1.5), 3 + rnd() * 5, spread(1.5), .5 + rnd() * .6, 4 + rnd() * 3, 3.4, 1.1 + rnd() * .6, .15); }
    if (B.dome) { B.glow = Math.max(0, (B.glow || 0) - dt * 1.6); B.dome.visible = !B.down; B.dome.material.uniforms.k.value *= 1 + (B.glow || 0) * 1.6 + .6; }
    effects(dt); B.shake = Math.max(0, B.shake - dt * 1.9); B.lum = Math.max(0, B.lum - dt * 1.1); hud(); if (T2 > B.T3 && !B.stand) { B.stand = 1; document.body.classList.add('film-end'); }
  }
  function effects(dt) {
    const { P, bolt: b, beam: r, bit, ring: rg } = B.K; P.m.material.uniforms.h.value = World.info().H * World.info().dpr * 1.1;
    for (let i = 0; i < P.n; i++) { if (P.l[i] <= 0) { P.s[i] = 0; continue; } const l = P.l[i] -= dt, u = Math.max(0, l / P.f[i]), j = i * 3, k = P.k[i]; P.p[j] += P.v[j] * dt; P.p[j + 1] += P.v[j + 1] * dt; P.p[j + 2] += P.v[j + 2] * dt; const drag = 1 - dt * (k ? .9 : 1.8); P.v[j] *= drag; P.v[j + 1] *= drag; P.v[j + 2] *= drag; P.s[i] = l > 0 ? P.z[i] * (k ? 1.7 - u * .9 : .4 + u * .6) : 0; const a = k ? Math.min(1, u * 1.7) * .62 : u, e = k ? a : u; P.c[i * 4] = P.b[j] * e; P.c[i * 4 + 1] = P.b[j + 1] * e * (k ? 1 : u); P.c[i * 4 + 2] = P.b[j + 2] * e; P.c[i * 4 + 3] = k ? a : 0; } for (const k of ['position', 'aC', 'aS']) P.m.geometry.attributes[k].needsUpdate = true;
    let n = 0; const put = (m, i, c, f) => { O.updateMatrix(); m.setMatrixAt(i, O.matrix); if (c) m.instanceColor.setXYZ(i, c.r * f, c.g * f, c.b * f); };
    for (let i = b.L.length - 1; i >= 0; i--) { const e = b.L[i]; e.t += dt; const u = e.t / e.d; if (u >= 1) { b.L.splice(i, 1); e.done?.(e.b); continue; } const at = (u, o) => { o.lerpVectors(e.a, e.b, u); if (e.bend) o.addScaledVector(e.bend, 4 * u * (1 - u) * .5); return o; }; at(u, O.position); at(Math.min(1, u + .02), W); O.lookAt(W); O.scale.set(e.w, e.w, e.len); put(b.m, n++, e.c, 1); if (e.smoke && rnd() < dt * 60) { puff(O.position.x, O.position.y, O.position.z, spread(1), spread(1), spread(1), .9, 1.3, .16, .15, .15, 1); puff(O.position.x, O.position.y, O.position.z, 0, 0, 0, .16, 1.7, 4, 2, .5); } if (e.trail && rnd() < dt * 60) puff(O.position.x, O.position.y, O.position.z, spread(2), spread(2), spread(2), .35, 1.9, e.c.r * .6, e.c.g * .6, e.c.b * .6); }
    b.m.count = n; b.m.instanceMatrix.needsUpdate = b.m.instanceColor.needsUpdate = true; n = 0;
    for (let i = r.L.length - 1; i >= 0; i--) { const e = r.L[i]; e.t += dt; if (e.t >= e.life) { r.L.splice(i, 1); e.done?.(); continue; } const f = Math.sin(e.t / e.life * Math.PI), p = e.from(), q = e.to(); O.position.copy(p); O.lookAt(q); const d = p.distanceTo(q); for (const [w, k] of [[1, .55], [.35, 1.6]]) { O.scale.set(e.w * w * (.6 + f * .6), e.w * w * (.6 + f * .6), d); if (n < 40) put(r.m, n++, k > 1 ? CC.copy(e.c).lerp(CC.clone().set(4, 4, 4), .6) : e.c, k * f); } if (rnd() < dt * 40) spark(q, '#ffd9a0', 2); }
    r.m.count = n; r.m.instanceMatrix.needsUpdate = r.m.instanceColor.needsUpdate = true; n = 0;
    for (let i = bit.L.length - 1; i >= 0; i--) { const e = bit.L[i]; if ((e.l -= dt) <= 0) { bit.L.splice(i, 1); continue; } e.v.y -= 15 * dt; e.p.addScaledVector(e.v, dt); O.position.copy(e.p); e.r += e.w * dt; O.rotation.set(e.r, e.r * .7, 0); O.scale.setScalar(e.s * Math.min(1, e.l * 2)); if (rnd() < dt * 6) puff(e.p.x, e.p.y, e.p.z, 0, 0, 0, .4, 1, 2.4, .9, .2); put(bit.m, n++); } O.rotation.set(0, 0, 0); bit.m.count = n; bit.m.instanceMatrix.needsUpdate = true;
    const cam = B.S.cam; for (let i = rg.L.length - 1; i >= 0; i--) { const e = rg.L[i], u = (e.t += dt) / e.life; if (u >= 1) { B.g.remove(e.m); e.m.material.dispose(); rg.L.splice(i, 1); continue; } if (!e.flat) e.m.quaternion.copy(cam.quaternion); e.m.scale.setScalar(e.size * (.15 + .85 * (1 - (1 - u) ** 3))); e.m.material.opacity = (1 - u) ** 1.5; }
    for (let i = B.flash.length - 1; i >= 0; i--) { const e = B.flash[i], u = (e.t += dt) / .45; if (u >= 1) { B.g.remove(e.h); e.h.material.dispose(); B.flash.splice(i, 1); continue; } e.h.material.opacity = 1 - u; e.h.scale.setScalar(e.s * (.6 + u * .8)); }
  }

  // ---------- Regie: jede Einstellung ist eine langsame Fahrt; Orte liegen ausserhalb der Bebauung ----------
  const SHOT = {
    rise: (u, o, l) => { o.set(mix(-34, -16, u), mix(9, 13, u), mix(74, 69, u)); l.set(mix(-4, 2, u), mix(24, 47, u), -34); },
    gun: (u, o, l) => { const L = B.gun.filter(q => q.aim && !q.dead && q.at.z > 30), q = L[B.cut % Math.max(1, L.length)]; if (!q) return SHOT.side(u, o, l); const e = q.at.x > 0 ? -1 : 1, x = q.at.x - e * mix(8.5, 5, u) * q.sc, z = q.at.z + mix(13, 11, u) * q.sc; o.set(x, B.S.hgt(x, z) + 3, z); l.set(mix(q.at.x, 0, .3), q.at.y + 16, q.at.z - 46); },
    side: (u, o, l) => { const w = mix(.95, .62, u); o.set(Math.sin(w) * 104, mix(50, 57, u), Math.cos(w) * 92 - 10); l.set(0, 42, -20); },
    left: (u, o, l) => { const w = mix(-.9, -.55, u); o.set(Math.sin(w) * 108, mix(62, 54, u), Math.cos(w) * 96 - 8); l.set(0, 40, -20); },
    over: (u, o, l) => { o.set(mix(20, -14, u), 92, mix(-64, -58, u)); l.set(mix(4, -2, u), 10, 6); },
    ruin: (u, o, l) => { const w = mix(.5, .28, u); o.set(Math.sin(w) * 86, mix(40, 33, u), Math.cos(w) * 80); l.set(0, mix(16, 12, u), -4); },
    wide: (u, o, l) => { o.set(mix(12, -8, u), mix(44, 50, u), mix(108, 118, u)); l.set(0, mix(38, 34, u), -20); } };
  const ORDER = ['gun', 'side', 'over', 'gun', 'left', 'wide', 'gun', 'side'], P0 = new T.Vector3(), L0 = new T.Vector3();
  function film(cam) {
    if (!B) return; const t = B.t, r = Math.floor((t - B.T1) / B.take); let k, u; if (t < B.T1) { k = 'rise'; u = t / B.T1; B.cut = 0; } else if (t < B.T2) { k = ORDER[r % 8]; u = (t - B.T1) / B.take - r; B.cut = r; } else { k = B.lost ? 'ruin' : 'wide'; u = Math.min(1, (t - B.T2) / 7); }
    SHOT[k](u, P0, L0); P0.y = Math.max(P0.y, B.S.hgt(P0.x, P0.z) + 2.6); const s = calm ? 0 : B.shake * B.shake * .32; cam.position.set(P0.x + spread(s), P0.y + spread(s), P0.z + spread(s)); cam.lookAt(L0.x + spread(s), L0.y + spread(s), L0.z); cam.clearViewOffset(); return B.lum;
  }

  // ---------- Einblendung ----------
  const $ = q => document.querySelector(q);
  function hud() { const e = $('#film'); if (!e) return; const n = B.n, u = clamp((B.t - B.T1) / (B.T2 - B.T1)), part = (L, all, lost) => { const c = L.length ? L.filter(q => q.dead).length / Math.max(1, L.filter(q => q.fall !== undefined).length) : u; return all ? 1 - lost / all * (B.t >= B.T2 ? 1 : Math.min(1, c)) : 0; }; const a = part(B.foe, n.foe, n.foeL), d = part([...B.gun, ...B.ace], n.own, n.ownL); if (B.a !== a) { B.a = a; e.querySelector('.foe i').style.width = a * 100 + '%'; e.querySelector('.foe b').textContent = C.fmt(Math.round(n.foe * a)); } if (B.d !== d) { B.d = d; e.querySelector('.own i').style.width = d * 100 + '%'; e.querySelector('.own b').textContent = C.fmt(Math.round(n.own * d)); } }
  function card() {
    const m = B.m, e = $('#film .fin'), k = B.win ? 'win' : B.lost ? 'lost' : 'draw', loot = Object.entries(m.loot || {}).filter(q => q[1] > 0), img = { metal: 'Ferronit', crystal: 'Crytite', fuel_cells: 'Brennzellen' }; e.className = 'fin ' + k;
    e.innerHTML = `<h2>${C.esc(C.t('v2_war_' + k))}</h2><p>${C.esc(C.t('v2_war_losses'))}: <b>${C.fmt(B.n.foeL)}</b> / <b>${C.fmt(B.n.ownL)}</b></p>${loot.length ? `<p class="loot">${C.esc(C.t('v2_loot'))}: ${loot.map(([q, v]) => `<span>${img[q] ? `<img src="/static/img/res/${img[q]}.webp" alt="">` : ''}${C.fmt(v)}</span>`).join('')}</p>` : ''}<div class="keys"><button data-war="again">${C.esc(C.t('v2_war_again'))}</button><button class="go" data-war="off">${C.esc(C.t('v2_ok'))}</button></div>`;
  }
  async function play(m) {
    if (B || calm || !m?.attacking_ships || World.info().view !== 'colony') return false; await Gear.need(Object.keys(m.defending_defense || {}).filter(k => GUN[k])); if (B || World.info().view !== 'colony') return false; build(m); document.body.classList.remove('film-end'); document.body.classList.add('film');
    $('#film')?.remove(); const e = document.createElement('div'); e.id = 'film'; e.innerHTML = `<i class="lid"></i><i class="lid"></i><div class="team foe"><span>${C.esc(m.attacker_name || '')}</span><b></b><em><i></i></em></div><div class="team own"><span>${C.esc(m.defender_name || '')}</span><b></b><em><i></i></em></div><button class="skip" data-war="skip">${C.esc(C.t('v2_war_skip'))}</button><div class="fin"></div>`; document.body.append(e);
    e.addEventListener('click', q => { const k = q.target.closest('[data-war]')?.dataset.war; if (k === 'off') stop(); else if (k === 'again') { stop(true); play(m); } else if (k === 'skip') { if (!B.end) { for (const u of [...B.foe, ...B.gun, ...B.ace]) if (u.die && !u.dead) u.die = Math.min(u.die, B.T2 - .1); B.t = Math.max(B.t, B.T2 - .05); B.slow = 0; } } });
    World.film(film); return true;
  }
  // Leihgabe fuer den Titanenflug: dieselben Schuesse, Funken und Truemmer in einer anderen Szene
  function lend(g, cam) { if (B) return null; B = { lent: true, K: pools(g), g, S: { cam }, flash: [], late: [], shake: 0, lum: 0 }; return { bolt, beam, fire, smoke, spark, ring, blast, effects, boom }; }
  function wipe(b) { for (const k of ['bolt', 'beam', 'bit']) { b.K[k].m.dispose(); b.K[k].m.geometry.dispose(); if (k !== 'bit') b.K[k].m.material.dispose(); } b.K.P.m.geometry.dispose(); b.K.P.m.material.dispose(); for (const e of b.K.ring.L) e.m.material.dispose(); b.g.traverse(o => { if (o.isSprite) o.material.dispose(); }); }
  function back() { if (!B?.lent) return; const b = B; B = null; wipe(b); }
  function stop(keep) {
    if (!B || B.lent) return; const b = B; B = null; World.film(null); b.S.quiet(false); b.S.s.remove(b.g); wipe(b); if (!keep) { $('#film')?.remove(); document.body.classList.remove('film', 'film-end'); }
  }
  return { init, play, stop, tick, lend, back, get on() { return !!B && !B.lent; }, _b: () => B };
})();
