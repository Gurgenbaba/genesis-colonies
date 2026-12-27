// GC-V2-WORLD-001: die Szene vor dem Spiel. Eine Kamerafahrt durch Flotte, Titanenjagd und Universen; Startseite und Anmeldung teilen sie.
const Gate = (() => {
  const Q = new T.Vector3(), V1 = new T.Vector3(), V2 = new T.Vector3(), low = Math.min(innerWidth, innerHeight) < 620;
  // Kamera: Ort, Blickpunkt. Hochformat bekommt mehr Abstand.
  const SHOT = {
    hero: [[-15, 5, 47], [5, 3, -8]], wing: [[21, 3.5, 11], [-7, -1, -15]], chase: [[-3, 8, 27], [0, 2, -40]], titan: [[-34, 14, -34], [8, 9, -112]], dive: [[0, 30, -92], [0, -70, -260]],
    worlds: [[420, 14, 92], [420, 1, 0]], end: [[14, -3, -46], [-3, 5, 20]], dock: [[24, 6, 34], [-11, 2, -14]],
  };
  const FLEET = [['planet_breaker', 0, 0, -4, 1.9], ['ironclad_frigate', -15, -2.5, 6, 1.15], ['ironclad_frigate', 15, -2, 8, 1.15], ['eclipse_runner', -9, 5, -14, .95], ['eclipse_runner', 10, 5.5, -13, .95], ['falcon_interceptor', -23, 3, -6, .8], ['falcon_interceptor', -28, 2, 0, .8], ['falcon_interceptor', 23, 4, -5, .8], ['falcon_interceptor', 28, 3, 1, .8], ['veil_probe', 4, 9, -26, .7], ['atlas_hauler', -7, -9, 24, 1], ['solar_skiff', 9, -8, 22, 1]];
  let on = null, shot = 'hero', next = 'hero', mixT = 0, warp = 0, want = 0, mx = 0, my = 0, fire = 0;
  const cp = new T.Vector3(...SHOT.hero[0]), cl = new T.Vector3(...SHOT.hero[1]);
  addEventListener('pointermove', e => { mx = e.clientX / innerWidth * 2 - 1; my = e.clientY / innerHeight * 2 - 1; }, { passive: true });
  function world(L, R, seed, x, y, z, s, sun) { const m = planetMat(L[0], L[1], L[2], { ...L[3], city: R > 40 ? 0 : 1, seed, detail: R > 40 ? .75 : 0 }), g = new T.Group(), a = airMat(L[3].atm); m.uniforms.sun.value.copy(sun); a.uniforms.sun.value = m.uniforms.sun.value; const b = new T.Mesh(new T.SphereGeometry(R, 96, 64), m); g.add(b, new T.Mesh(new T.SphereGeometry(R * 1.1, 64, 40), a)); g.position.set(x, y, z); s.add(g); return { g, b, R }; }
  function build(s, universes) {
    const sun = new T.Vector3(-.75, .42, -.55), o = on = { s, ships: [], shots: [], booms: [], worlds: [] };
    const key = new T.DirectionalLight('#ffe6c4', 3.6); key.position.copy(sun).multiplyScalar(100); const rim = new T.DirectionalLight('#4aa8ff', 1.5); rim.position.set(60, 10, 40); s.add(key, rim, new T.HemisphereLight('#86a8e0', '#2a1c28', .75 * AMB));
    const glare = halo('#ffd9a0', 190, .55); glare.position.copy(sun).multiplyScalar(560); const core = halo('#fff4dc', 60, 1); core.position.copy(glare.position); s.add(glare, core);
    o.home = world(LOOK.sea.pl, 118, 3, 30, -128, -230, s, sun);
    // Flotte
    for (const [k, x, y, z, c] of FLEET) { if (!CRAFT[k] || low && Math.abs(x) > 26) continue; const e = craft(k), g = new T.Group(), [jz, jc] = jetOf(k); e.scale.setScalar(c); g.add(e); const j = halo(jc, 4.2 * c, .8); j.position.z = jz * c + .5; g.add(j); const tr = new T.Mesh(new T.ConeGeometry(.55 * c, 13 * c, 12, 1, true).rotateX(X90).translate(0, 0, jz * c + 6.5 * c), new T.MeshBasicMaterial({ color: C3(jc).multiplyScalar(2.2), transparent: true, opacity: .32, blending: T.AdditiveBlending, depthWrite: false })); g.add(tr); g.position.set(x, y, z); s.add(g); o.ships.push({ g, x, y, z, tr, j, c }); }
    // Titan
    if (Mesh.has('ancient_leviathan')) beast();
    // Felsen, mit wenigen Zeichenaufrufen
    const rocks = (seed, N, big) => {
      const rg = new T.IcosahedronGeometry(1, big ? 5 : 2), p = rg.attributes.position; for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), e = .5 + fbm(x * 1.5 + z + seed, y * 1.5 + z * .6 + 7, 3) * .8 + ridge(x * 2.6 + seed, y * 2.6 + z * 2.1, 4) * .28; p.setXYZ(i, x * e, y * e * .8, z * e); } softN(rg);
      const q = rng(seed), im = new T.InstancedMesh(rg, new T.MeshStandardMaterial({ color: '#4a3d36', roughness: 1, bumpMap: NOISE, bumpScale: .12 }), N), t = new T.Object3D(); for (let i = 0; i < N; i++) { const a = q() * TAU, d = 66 + q() * q() * 130; t.position.set(Math.cos(a) * d, -20 + (q() - .5) * 30, Math.sin(a) * d); t.scale.setScalar(big ? 1.6 + Math.pow(q(), 3) * 7 : .2 + Math.pow(q(), 4) * 1.5); t.rotation.set(q() * 6, q() * 6, 0); t.updateMatrix(); im.setMatrixAt(i, t.matrix); } s.add(im); return im;
    };
    o.rocks = low ? [rocks(12, 200, 0), rocks(31, 14, 1)] : [rocks(12, 480, 0), rocks(31, 14, 1), rocks(77, 14, 1)];
    // Sternenstreifen beim Sprung
    const M = low ? 500 : 1100, P = new Float32Array(M * 6), r = rng(4); for (let i = 0; i < M; i++) { const a = r() * TAU, d = 9 + r() * 80, z = r() * 400 - 200; P.set([Math.cos(a) * d, Math.sin(a) * d, z, Math.cos(a) * d, Math.sin(a) * d, z], i * 6); } const lg = new T.BufferGeometry(); lg.setAttribute('position', new T.BufferAttribute(P, 3)); o.streak = new T.LineSegments(lg, new T.LineBasicMaterial({ color: C3('#9fe4ff').multiplyScalar(2.4), transparent: true, opacity: 0, blending: T.AdditiveBlending, depthWrite: false })); o.streak.frustumCulled = false; s.add(o.streak);
    // Universen als Welten
    const looks = [LOOK.jungle.pl, LOOK.dry.pl, LOOK.ice.pl], n = universes.length, light = new T.Vector3(-.6, .4, .7); universes.forEach((u, i) => { const w = world(looks[i % 3], low ? 13 : 15, 5 + i * 3, 420 + (i - (n - 1) / 2) * 46, 5, 0, s, light), k = new Kit(); k.ring(5, 22, (x, z, a) => k.add('dark', G.bev(1.6, .5, 3, .3), x, 0, z, 0, -a).add('cy', G.box(.6, .15, .6), x, .6, z)); w.ring = k.build(false); w.ring.rotation.x = .3; w.g.add(w.ring); w.key = u.key; w.open = u.open; o.worlds.push(w); });
    U.top.value = 0;
  }
  function beast() { if (!on || on.lev) return; on.lev = titan('ancient_leviathan', low ? 17 : 21); on.s.add(on.lev); } // kommt nach, sobald sein Modell geladen ist
  const boom = (at, c, size) => { const h = halo(c, 1, 1); h.position.copy(at); on.s.add(h); on.booms.push({ h, l: 1, size }); };
  function shoot() { const L = on.ships.filter(e => e.g.position.z < 12), e = L[Math.random() * L.length | 0], a = on.lev; if (!e || !a) return; V1.set((Math.random() - .5) * 7, Math.random() * 4 - 1, Math.random() * 18 - 11); a.localToWorld(V1); const g = new T.TubeGeometry(new T.LineCurve3(e.g.position.clone(), V1.clone()), 1, .13, 5), b = new T.Mesh(g, new T.MeshBasicMaterial({ color: C3(Math.random() < .5 ? '#5fe4ff' : '#ff9a4a').multiplyScalar(6), transparent: true, blending: T.AdditiveBlending, depthWrite: false })); on.s.add(b); on.shots.push({ b, l: 1 }); boom(V1, '#ffb45a', 16); }
  function tick(t, dt) {
    const o = on, hunt = next === 'titan'; o.home.b.rotation.y = t * .008; o.rocks.forEach((e, i) => { e.rotation.y = t * (.008 + i * .003); });
    o.ships.forEach((e, i) => { const w = Math.sin(t * .6 + i * 1.9); e.g.position.set(e.x + Math.sin(t * .33 + i) * 1.1, e.y + w * .7, e.z + Math.sin(t * .27 + i * 2) * 1.6); e.g.rotation.set(w * .02, Math.sin(t * .3 + i) * .03, Math.sin(t * .5 + i * 1.3) * .07); e.tr.material.opacity = .24 + Math.random() * .14 + warp * .4; e.tr.scale.z = 1 + warp * 5; });
    const c = low ? 30 : 42; if (o.lev) { o.lev.userData.fly(t, (v, p) => p.set(Math.sin(v * .2) * c, 9 + Math.sin(v * .42) * 6, -66 + Math.cos(v * .2) * 24)); V1.copy(o.lev.position); } const a = SHOT.titan[1], f = Math.min(1, dt * 1.6); a[0] += (V1.x - a[0]) * f; a[1] += (V1.y - 9 - a[1]) * f; a[2] += (V1.z - a[2]) * f;
    if (hunt && (fire -= dt) < 0) { fire = .12 + Math.random() * .35; shoot(); }
    o.shots = o.shots.filter(e => { e.l -= dt * 3.4; e.b.material.opacity = Math.max(0, e.l); if (e.l > 0) return true; o.s.remove(e.b); e.b.geometry.dispose(); e.b.material.dispose(); return false; });
    o.booms = o.booms.filter(e => { e.l -= dt * 2.2; e.h.scale.setScalar(e.size * (1.15 - e.l)); e.h.material.opacity = Math.max(0, e.l); if (e.l > 0) return true; o.s.remove(e.h); e.h.material.dispose(); return false; });
    o.worlds.forEach((w, i) => { w.b.rotation.y = t * .06 + i; w.ring.rotation.y = t * .2; const g = w.hot ? 1.1 : 1; w.g.scale.setScalar(mix(w.g.scale.x, g, .12)); });
    warp += (want - warp) * Math.min(1, dt * 3.2); const st = o.streak; st.visible = warp > .01; if (st.visible) { st.material.opacity = Math.min(1, warp * 1.1); const a = st.geometry.attributes.position, sp = dt * (60 + warp * 460), len = .4 + warp * 26; for (let i = 0; i < a.count; i += 2) { let z = a.getZ(i) + sp; if (z > 200) z -= 400; a.setZ(i, z); a.setZ(i + 1, z - len); } a.needsUpdate = true; }
  }
  function view(cam, dt, calm) {
    const A = SHOT[shot], B = SHOT[next], u = smooth(0, 1, mixT), tall = clamp(1.25 / cam.aspect, 1, 2.1); V1.set(...A[0]).lerp(Q.set(...B[0]), u); V2.set(...A[1]).lerp(Q.set(...B[1]), u); V1.sub(V2).multiplyScalar(mix(1, tall, next === 'worlds' && shot === 'worlds' ? 1 : .55)).add(V2);
    if (cam.aspect < .8 && next === 'worlds') { V1.y -= 26 * u; V2.y -= 26 * u; }
    if (!calm) V1.add(Q.set(mx * 2.4, -my * 1.4, 0)); if (V1.distanceTo(cp) > 170) { cp.copy(V1); cl.copy(V2); } const f = calm ? 1 : 1 - Math.pow(.012, dt); cp.lerp(V1, f); cl.lerp(V2, f); cam.position.copy(cp); cam.lookAt(cl); cam.clearViewOffset(); on.streak.position.copy(cp); on.streak.quaternion.copy(cam.quaternion);
    if (warp > .02 && !calm) { cam.position.x += (Math.random() - .5) * warp * .35; cam.position.y += (Math.random() - .5) * warp * .35; }
  }
  return { build, beast, tick, view, has: k => !!SHOT[k], go(a, b, u) { shot = a; next = b; mixT = u; }, jump(v) { want = v; }, warm(v) { warp = v; }, hot(k) { on?.worlds.forEach(w => { w.hot = w.key === k; }); }, get on() { return on; }, get warp() { return warp; } };
})();
