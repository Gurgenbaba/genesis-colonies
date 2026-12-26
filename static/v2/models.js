// Gebaeude, Schiffe, Wesen. Jedes Gebaeude waechst sichtbar: n = 0, 1, 2 (ab Stufe 5 und 10).
// k = Baukasten (feste Teile), a = bewegte Teile [Objekt, Funktion(Zeit, Delta)]
const X90 = Math.PI / 2;
const part = f => { const k = new Kit(); f(k); return k.build(); };
const move = (a, o, x, y, z, f) => { o.position.set(x, y, z); a.push([o, f]); return o; };
const mast = (k, x, z, h, c = 'red') => k.add('dark', G.cyl(.08, .16, h, 6), x, 0, z).add(c, G.sph(.22, TAU, 8), x, h, z);
const tank = (k, x, z, r, h, band = 'acc') => k.add('hull', G.cyl(r, r, h, 28), x, .4, z).add('hull', G.dome(r, 28), x, h + .4, z, 0, 0, 0, [1, .45, 1]).add('dark', G.cyl(r + .12, r + .12, .5, 28), x, .4, z).add(band, G.cyl(r + .06, r + .06, .7, 28), x, h * .72, z).add('met', G.cyl(.25, .25, .9, 8), x, h + r * .42, z).ring(3, r + .22, (u, v) => k.add('met', G.cyl(.09, .09, h + .5, 6), x + u, .2, z + v));
const pipe = (k, pts, r = .22, m = 'met') => k.add(m, G.tube(pts, r, 24, 8));
const block = (k, x, z, w, d, h, o = {}) => { k.add('dark', G.bev(w + .5, .7, d + .5, .8), x, 0, z).add('hull', G.bev(w, h, d, o.c ?? .7), x, .5, z); if (o.win !== 0) k.add('win', G.box(w * .74, h * .42, d + .06), x, h * .38, z).add('win', G.box(w + .06, h * .42, d * .66), x, h * .38, z); k.add('dark', G.bev(w * .7, .5, d * .7, .4), x, h + .4, z); if (o.acc) k.add('acc', G.box(w + .08, .35, d * .5), x, h * .88, z); return k; };

const BUILD = {
  command_center(k, n, a) {
    k.add('conc', G.cyl(10.4, 11.2, 1.2, 8), 0, 0, 0, 0, X90 / 4).add('dark', G.cyl(8.6, 9.6, 1.6, 8), 0, 1, 0, 0, X90 / 4);
    k.add('hull', G.cyl(6.6, 8.3, 4, 8), 0, 2.4, 0, 0, X90 / 4).add('win', G.cyl(6.95, 7.35, .9, 8), 0, 4, 0, 0, X90 / 4).add('acc', G.cyl(6.7, 6.8, .4, 8), 0, 6, 0, 0, X90 / 4);
    k.ring(4, 8.2, (x, z, w) => k.add('hull', G.tap(3.2, 6.4, 3.8, .55, .7), x, 1, z, 0, -w).add('win', G.box(.4, 2.6, 2), x * 1.16, 2.4, z * 1.16, 0, -w).add('cy', G.box(.12, 3.4, .16), x * 1.2, 1.6, z * 1.2, 0, -w, .12), X90 / 2);
    const H = 9 + n * 4.5;
    k.add('hull', G.tap(6.6, H, 6.6, .56), 0, 6, 0, 0, X90 / 2).add('dark', G.tap(5, H + .6, 5, .62), 0, 6, 0);
    for (let i = 0; i < 3 + n * 2; i++) { const y = 7.4 + i * 2, s = 4.68 * (1 - (y - 6) / H * .44); k.add('win', G.box(s * 1.42, .85, s * 1.42), 0, y, 0, 0, X90 / 2); }
    k.add('dark', G.cyl(4.3, 2.6, 1.5, 24), 0, 6 + H - .4, 0).add('win', G.cyl(4.36, 4.36, 1.2, 24), 0, 7.1 + H, 0).add('hull', G.cyl(3.2, 4.5, .9, 24), 0, 8.3 + H, 0).add('cy', G.tor(4.4, .07), 0, 7.1 + H, 0, X90);
    k.add('met', G.cyl(.12, .3, 7, 8), 0, 9.2 + H, 0).add('red', G.sph(.26, TAU, 8), 0, 16.2 + H, 0).add('met', G.cyl(.06, .1, 4, 6), 1.6, 9 + H, .5).add('met', G.cyl(.06, .1, 3, 6), -1.4, 9 + H, -.8);
    move(a, part(q => q.add('cy', G.tor(5.8, .09, TAU * .72)).add('met', G.tor(5.8, .22, TAU * .2), 0, 0, 0, 0, 0, TAU * .75)), 0, 10.4 + H, 0, (t, d, o) => { o.rotation.set(X90, 0, t * .5); });
  },
  metal_mine(k, n, a) {
    k.add('dark', G.bev(11, 1.2, 8, 1), 0, 0, 1);
    for (const x of [-3.6, 3.6]) for (const z of [-2.4, 2.4]) k.add('acc', G.box(.7, 15, .7), x * .82, .8, z, z * .035, 0, x * .035);
    for (let y = 3; y < 15; y += 3) k.add('met', G.box(6.4 - y * .15, .3, .3), 0, y, -2.2).add('met', G.box(6.4 - y * .15, .3, .3), 0, y, 2.2).add('met', G.box(.3, .3, 4.6), -2.7, y, 0).add('met', G.box(.3, .3, 4.6), 2.7, y, 0);
    k.add('hull', G.bev(6.6, 2, 5.6, .6), 0, 14.6, 0).add('win', G.box(6.7, .7, 3), 0, 15.3, 0).add('hot', G.box(1.4, .2, 5.7), 0, 14.8, 0);
    move(a, part(q => { q.add('met', G.cyl(.9, .9, 11, 12), 0, 0, 0); for (let i = 0; i < 9; i++) q.add('dark', G.tor(1.35, .24, TAU * .8, 16), 0, 1 + i * 1.05, 0, X90 + .2, 0, i * .8); q.add('met', G.cone(1.6, 2.4, 8), 0, 1, 0, Math.PI); }), 0, 1.6, 0, (t, d, o) => { o.rotation.y = t * 3; o.position.y = 1.4 + Math.sin(t * .7) * 1.3; });
    block(k, 7.6, 3, 4.6, 5.4, 4, { acc: 1 }); k.add('met', G.cyl(.5, .6, 7, 12), 8.6, 4, 1.4).add('dark', G.cyl(.62, .62, .6, 12), 8.6, 10.6, 1.4);
    k.add('dark', G.box(1.8, .5, 15), -6.4, 5.4, 5, .42, .5).add('acc', G.box(.24, .8, 15), -7.2, 5.5, 5, .42, .5); for (const i of [0, 1, 2]) k.add('met', G.cyl(.16, .16, 7.6 - i * 2.4, 6), -4.4 - i * 2, 0, 1.4 + i * 3.4);
    if (n > 0) { k.add('hull', G.cyl(2.4, 1.2, 3.4, 16), -5.4, 3.4, -3.4).add('hull', G.cyl(2.4, 2.4, 3, 16), -5.4, 6.6, -3.4).ring(4, 1.9, (x, z) => k.add('met', G.cyl(.14, .14, 6, 6), x - 5.4, 0, z - 3.4)); }
    if (n > 1) { block(k, 7.2, -4.4, 4.4, 4.4, 6); }
  },
  crystal_mine(k, n, a) {
    k.add('dark', G.cyl(6.4, 7, 1, 6), 0, 0, 0); k.ring(3, 5.6, (x, z, w) => k.add('hull', G.tap(2, 11, 2.6, .5), x, .6, z, 0, -w).add('met', G.box(6, .5, .6), x * .55, 9.6, z * .55, 0, -w, .28).add('vio', G.box(.14, 5, .3), x * 1.17, 2, z * 1.17, 0, -w));
    const r = rng(5); for (let i = 0; i < 9 + n * 5; i++) { const w = r() * TAU, d = r() * 3.2, h = 3 + r() * 6 * (1 - d / 5); k.add('vio', G.cyl(0, .5 + r() * .35, h, 6), Math.cos(w) * d, .8, Math.sin(w) * d, (r() - .5) * .6, r(), (r() - .5) * .6).add('glass', G.cyl(.1, .95, h + .8, 6), Math.cos(w) * d, .7, Math.sin(w) * d, 0, r(), 0); }
    k.add('met', G.tor(3, .35), 0, 11.4, 0, X90).add('dark', G.cyl(1.4, 2.3, 1.2, 12), 0, 11, 0);
    move(a, part(q => q.add('vio', G.cyl(.12, .12, 9, 8), 0, -9, 0).add('vio', G.cone(.8, 1.4, 8), 0, -1, 0, Math.PI)), 0, 11, 0, (t, d, o) => { o.rotation.z = Math.sin(t * .9) * .22; o.rotation.x = Math.cos(t * .7) * .22; });
    block(k, 8.6, 2, 4, 5, 3.6 + n, { acc: 1 }); if (n > 0) tank(k, -8, 3, 1.7, 4, 'vio'); if (n > 1) tank(k, -8.4, -1.6, 1.7, 5.4, 'vio');
  },
  planet_core_nexus(k, n, a) {
    k.add('dark', G.tor(6, 1.1, TAU, 48), 0, .8, 0, X90).add('conc', G.cyl(7.6, 8.2, .7, 32), 0, -.2, 0).add('hot', G.cyl(4.6, 4.6, .2, 32), 0, .5, 0);
    k.ring(6, 6.4, (x, z, w) => k.add('hull', G.tap(1.8, 7, 2.6, .45, .8), x, .6, z, 0, -w).add('hot', G.box(.16, 4, .5), x * .82, 1.6, z * .82, 0, -w).add('met', G.cyl(.3, .3, 3.4, 8), x * .92, 6.4, z * .92, 0, -w, .75));
    for (let i = 0; i < 2 + n; i++) move(a, part(q => q.add('met', G.tor(3.9 - i * .5, .3, TAU, 40), 0, 0, 0, X90).ring(8, 3.9 - i * .5, (x, z, w) => q.add('hot', G.box(.4, .3, .7), x, -.1, z, 0, -w))), 0, 4 + i * 2.6, 0, (t, d, o) => { o.rotation.y = t * (i % 2 ? -1.1 : .8); o.position.y = 4 + i * 2.6 + Math.sin(t * 1.1 + i) * .35; });
    const core = move(a, part(q => q.add('hot', G.sph(1.25), 0, 0, 0)), 0, 6.6, 0, (t, d, o) => o.scale.setScalar(1 + Math.sin(t * 3) * .1)); core.add(halo('#ff7a2a', 13, .7));
    const beam = new T.Mesh(new T.CylinderGeometry(.6, 1.6, 60, 16, 1, true).translate(0, 30, 0), new T.ShaderMaterial({ transparent: true, depthWrite: false, side: T.DoubleSide, blending: T.AdditiveBlending, uniforms: { t: U.time }, vertexShader: 'varying vec2 u;void main(){u=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}', fragmentShader: 'varying vec2 u;uniform float t;void main(){float a=pow(1.-u.y,2.2)*(.6+.4*sin(u.y*60.-t*9.));gl_FragColor=vec4(vec3(1.6,.55,.14)*a*.55,1.);}' })); move(a, beam, 0, 6, 0, () => { });
  },
  geothermal_nexus(k, n, a) {
    block(k, -4.6, 2.6, 6.4, 6.6, 4.2, { acc: 1 }); for (let i = 0; i < 2 + n; i++) { const x = 2.4 + i % 2 * 5, z = -3 + (i >> 1) * 6.2; k.add('conc', new T.LatheGeometry([[2.7, 0], [2.2, 2.4], [1.75, 5], [1.65, 6.4], [1.95, 8.2], [1.75, 8.2], [1.45, 6.4], [1.5, 3]].map(p => new T.Vector2(...p)), 28), x, 0, z).add('hot', G.cyl(1.4, 1.4, .1, 20), x, 6.6, z).add('acc', G.cyl(1.72, 1.72, .4, 28), x, 6, z); a.steam.push([x, 8.4, z]); }
    pipe(k, [[-1.4, 1.6, 2], [0, 1.6, .5], [1, 1.4, -1.6]], .45); pipe(k, [[-1.4, 2.6, 4], [1, 2.6, 3], [4, 1.6, 1], [6, 1.4, -1]], .4, 'acc'); k.add('hot', G.box(9, .12, .5), 2, .1, 6.4, 0, .1).add('hot', G.box(5, .12, .35), 6, .1, 5.6, 0, -.5);
  },
  radar_array(k, n, a) {
    k.add('dark', G.cyl(4.6, 5.4, 1.2, 8)).add('hull', G.cyl(2, 3.4, 5, 8), 0, 1, 0).add('win', G.cyl(2.5, 2.75, .8, 8), 0, 3.4, 0).add('dark', G.cyl(2.4, 2.1, .8, 16), 0, 5.8, 0);
    const R = 5.4 + n * .8; move(a, part(q => { q.add('dark', G.box(3.4, 2.4, 2), 0, 0, 0).add('hull', new T.SphereGeometry(R * 1.35, 36, 10, 0, TAU, 0, .82), 0, 2 + R * 1.35 * .1, R * 1.35 * .86, -X90 + .5 - Math.PI * 0, 0, 0, [1, 1, 1]); q.add('met', G.cyl(.12, .12, 5.6, 6), 0, 3.2, 1, X90 - .5).add('cy', G.sph(.42, TAU, 12), 0, 5.9, 5.9); }), 0, 6.6, 0, (t, d, o) => { o.rotation.y = t * .35; });
    MAT.hull.side = T.DoubleSide; for (let i = 0; i <= n; i++) { mast(k, -5 + i * 1.7, 4.4 - i * .4, 6 + i * 2); } block(k, 6.4, 2.4, 3.4, 4, 2.8);
  },
  terraformer(k, n, a) {
    k.add('dark', G.cyl(7.2, 7.8, 1, 12)).add('soil', G.cyl(6.4, 6.4, .3, 32), 0, .9, 0).add('glass', G.dome(6.6, 40), 0, 1, 0);
    for (let i = 0; i < 6; i++) k.add('met', G.tor(6.65, .09, Math.PI, 40), 0, 1, 0, 0, i / 6 * Math.PI); k.add('met', G.tor(6.6, .24), 0, 1.1, 0, X90).add('met', G.tor(4.9, .1), 0, 5.4, 0, X90);
    const r = rng(3); for (let i = 0; i < 26 + n * 12; i++) { const w = r() * TAU, d = Math.sqrt(r()) * 5.4, h = (1 + r() * 2.6) * (1.1 - d / 9); k.add('leaf', G.cone(.55 + r() * .5, h, 7), Math.cos(w) * d, 1.2, Math.sin(w) * d).add('leaf', G.cone(.4, h * .7, 7), Math.cos(w) * d, 1.2 + h * .5, Math.sin(w) * d); }
    k.add('hull', G.tap(2, 9.4, 2, .5), 0, 1, 0).add('grn', G.cyl(.8, .8, .5, 12), 0, 10.3, 0); k.ring(3, 9, (x, z, w) => { k.add('hull', G.cyl(1, 1.5, 4.4 + n, 10), x, 0, z).add('grn', G.tor(1.05, .1, TAU, 16), x, 4.2 + n, z, X90); pipe(k, [[x, .8, z], [x * .86, .8, z * .86], [x * .78, 1, z * .78]], .3); }, .6);
    move(a, halo('#4dffa0', 9, .5), 0, 10.6, 0, () => { });
  },
  solar_plant(k, n, a) {
    const pan = part(q => q.add('sol', G.box(4.2, .14, 2.7)).add('met', G.box(4.4, .1, .14), 0, -.05, 1.36).add('met', G.box(4.4, .1, .14), 0, -.05, -1.36)); let i = 0;
    for (let z = -2; z < 3; z++) for (let x = -1; x < 2; x++) { if (x === 1 && z > 0 || ++i > 9 + n * 2) continue; const px = x * 5.2, pz = z * 4.1; k.add('met', G.cyl(.13, .2, 2, 8), px, 0, pz); const o = pan.clone(); move(a, o, px, 2.1, pz, (t, d, e) => { e.rotation.set(-.5 + Math.sin(t * .12) * .1, 0, Math.sin(t * .1) * .35); }); }
    block(k, 6.6, 6, 4, 4, 3, { acc: 1 }); k.add('hull', G.cyl(.7, 1.1, 10 + n * 2, 12), 8.4, 0, -1).add('wht', G.cyl(1, 1, 1.6, 12), 8.4, 10 + n * 2, -1).add('dark', G.cyl(1.2, .8, .5, 12), 8.4, 11.6 + n * 2, -1); move(a, halo('#fff0c8', 9, .6), 8.4, 10.9 + n * 2, -1, () => { });
  },
  metal_storage(k, n) { for (let i = 0; i < 2 + n; i++) tank(k, [-3.2, 3.2, -3.2, 3.2][i], [-2.8, -2.8, 3.4, 3.4][i], 2.7, 5 + n * .7); block(k, 7.8, 1, 2.6, 5, 2.6); pipe(k, [[-3, 6.8, -2.8], [0, 7.6, -2.8], [3, 6.8, -2.8]], .22); for (const z of [3.4, 5.2]) k.add('acc', G.box(2.6, 1.3, 1.4), 7.8, 0, z + 1.6).add('dark', G.box(2.6, 1.3, 1.4), 7.8, 1.3, z + 1.7); },
  crystal_storage(k, n) { for (let i = 0; i < 3 + n; i++) { const w = i / (3 + n) * TAU, x = Math.cos(w) * 3.6, z = Math.sin(w) * 3.6, h = 7 + n; k.add('dark', G.cyl(1.7, 1.9, .9, 16), x, .2, z).add('glass', G.cyl(1.4, 1.4, h, 16), x, 1, z).add('vio', G.cyl(.85, .85, h * (.45 + .4 * hash(i, 3)), 10), x, 1.1, z).add('dark', G.cyl(1.1, 1.7, 1, 16), x, h + .9, z).ring(4, 1.46, (u, v) => k.add('met', G.cyl(.09, .09, h, 6), x + u, 1, z + v)); } k.add('hull', G.cyl(1.6, 2.2, 9 + n, 8), 0, .2, 0).add('win', G.cyl(1.92, 2, 1, 8), 0, 4, 0).add('dark', G.cyl(.6, 1.7, 1.2, 8), 0, 9 + n, 0); },
  fuel_cell_plant(k, n, a) {
    block(k, -3.2, 0, 7, 9, 5.4, { acc: 1 }); k.add('hull', G.cyl(4.2, 4.2, 7, 28, false), -3.2, 5.2, 3.5, 0, 0, 0, [.82, .5, .4]);
    for (let i = 0; i < 3 + n; i++) { const z = -4.4 + i * 2.4; k.add('hull', G.cyl(1, 1, 5.6, 18), 1.6, 1.8, z, 0, 0, -X90).add('hot', G.cyl(1.04, 1.04, .4, 18), 3, 1.8, z, 0, 0, -X90).add('hot', G.cyl(1.04, 1.04, .4, 18), 5.4, 1.8, z, 0, 0, -X90).add('dark', G.box(4.6, .8, 1.4), 4.3, 0, z).add('met', G.sph(1, TAU, 16), 7.2, 1.8, z); }
    for (const z of [-3, 0, 3].slice(0, 1 + n)) { k.add('met', G.cyl(.55, .75, 7.4, 14), -5, 5.4, z).add('hot', G.cyl(.58, .58, .3, 14), -5, 11.6, z); a.steam.push([-5, 13, z]); } pipe(k, [[-1, 6.4, -4], [2, 6.4, -4.4], [4.5, 4.5, -4.4], [4.5, 2.6, -4.4]], .3);
  },
  fuel_storage(k, n) { for (let i = 0; i < 2 + n; i++) { const x = -4.4 + i * 4.6, z = i % 2 ? -1.8 : 1.6; k.add('hull', G.sph(2.5, TAU, 32), x, 4, z).add('hot', G.tor(2.52, .1, TAU, 40), x, 4, z, X90).add('acc', G.tor(2.45, .16, TAU, 40), x, 4.7, z, X90).ring(6, 2.2, (u, v) => k.add('met', G.cyl(.14, .16, 4, 6), x + u, .1, z + v)); k.add('met', G.cyl(.2, .2, 1.4, 6), x, 6.3, z); } pipe(k, [[-5, .9, 5], [0, .9, 5], [6, .9, 4.6], [8, .9, 1]], .36, 'acc'); block(k, -7.6, -2, 2.6, 3.4, 2.6); },
  nanofactory(k, n, a) {
    k.add('dark', G.bev(11, 1, 11, 2)).add('hull', G.bev(8.4, 4.4, 8.4, 1.6), 0, .8, 0).add('win', G.box(8.5, 1.4, 5), 0, 2.4, 0).add('win', G.box(5, 1.4, 8.5), 0, 2.4, 0).add('grn', G.tor(3.3, .1), 0, 5.25, 0, X90);
    k.ring(4, 4.4, (x, z, w) => k.add('hull', G.tap(1.4, 8 + n * 1.4, 1.4, .5), x, .8, z, 0, -w).add('grn', G.sph(.35, TAU, 10), x * .96, 9 + n * 1.4, z * .96), X90 / 2);
    move(a, part(q => { const r = rng(9); for (let i = 0; i < 20 + n * 14; i++) q.add(i % 3 ? 'met' : 'grn', G.box(.75, .75, .75), (r() * 5 - 2.5 | 0) * .85, (r() * 5 | 0) * .85 - 1.6, (r() * 5 - 2.5 | 0) * .85); }), 0, 8.4 + n, 0, (t, d, o) => { o.rotation.y = t * .5; o.rotation.x = Math.sin(t * .4) * .4; o.position.y = 8.6 + n + Math.sin(t) * .3; }).add(halo('#4dffa0', 11, .4));
  },
  research_lab(k, n, a) {
    k.add('dark', G.cyl(7.4, 8, .9, 24)).add('hull', G.cyl(6, 6.8, 3.4, 24), 0, .8, 0).add('win', G.cyl(6.42, 6.56, 1.1, 24), 0, 2, 0).add('hull', G.dome(4.4, 36), 0, 4, 0).add('cy', G.tor(4.5, .1), 0, 4.2, 0, X90).add('glass', G.dome(4.7, 36), 0, 4, 0);
    for (let i = 0; i < 2 + n; i++) { const w = .7 + i * 1.55, x = Math.cos(w) * 8.2, z = Math.sin(w) * 8.2; k.add('hull', G.cyl(2, 2.2, 2.6, 18), x, .2, z).add('glass', G.dome(2, 24), x, 2.8, z).add('cy', G.sph(.8, TAU, 14), x, 3.4, z).add('hull', G.cyl(.9, .9, 3, 12), x * .62, 1.6, z * .62, X90, 0, 0, [1, 1, 1]); }
    move(a, part(q => q.add('met', G.tor(3.1, .16)).add('cy', G.tor(2.5, .08), 0, 0, 0, X90).add('cy', G.sph(.9))), 0, 11.6, 0, (t, d, o) => { o.rotation.set(t * .6, t * .8, 0); o.position.y = 11.6 + Math.sin(t * 1.2) * .3; }).add(halo('#3fdcff', 10, .55)); k.ring(3, 2.4, (x, z) => k.add('met', G.cyl(.1, .16, 4, 6), x, 7, z, z * .08, 0, -x * .08));
  },
  academy(k, n, a) {
    k.add('conc', G.bev(15, .8, 10, 2)); for (const s of [-1, 1]) block(k, s * 4.9, .6, 4, 7, 4.4 + n); k.add('hull', G.cyl(3.4, 3.8, 6 + n * 1.5, 12)).add('win', G.cyl(3.6, 3.7, 1, 12), 0, 2.6, 0).add('win', G.cyl(3.54, 3.58, 1, 12), 0, 4.6, 0).add('acc', G.cone(3.8, 4.4, 12), 0, 6 + n * 1.5, 0).add('met', G.cyl(.08, .12, 3, 6), 0, 10 + n * 1.5, 0);
    for (let i = -2; i <= 2; i++) k.add('conc', G.cyl(.3, .36, 3.6, 12), i * 1.5, .6, 4.6); k.add('hull', G.box(8, .6, 1.4), 0, 4.2, 4.6).add('cy', G.box(6, .16, .1), 0, 4.4, 5.35);
    move(a, part(q => q.add('cy', new T.IcosahedronGeometry(1)).add('cy', G.tor(1.8, .05), 0, 0, 0, X90)), 0, 15.4 + n * 1.5, 0, (t, d, o) => { o.rotation.y = t; });
  },
  barracks(k, n, a) {
    for (let i = 0; i < 2 + n; i++) { const x = -5 + i * 4.6; k.add('dark', G.bev(4.2, .5, 9, .4), x, 0, -1).add('hull', G.cyl(1.9, 1.9, 8.4, 20), x, .6, -5.2, X90).add('acc', G.cyl(1.95, 1.95, .5, 20), x, .6, -2, X90).add('acc', G.cyl(1.95, 1.95, .5, 20), x, .6, 1.4, X90).add('win', G.box(2.4, 1, .1), x, .8, 3.25).add('dark', G.box(1.3, 1.7, .3), x, .2, 3.2); }
    k.add('conc', G.box(17, .14, 5), 1, .1, 6.4); for (let i = 0; i < 12 + n * 6; i++) k.add('dark', G.cyl(.16, .2, .9, 6), -5 + i % 9 * 1.5, .2, 5.6 + (i / 9 | 0) * 1.3).add('acc', G.sph(.16, TAU, 8), -5 + i % 9 * 1.5, 1.2, 5.6 + (i / 9 | 0) * 1.3); mast(k, 9.4, 4, 9); k.add('hull', G.tap(2.6, 6, 2.6, .7), 9.4, 0, -2).add('win', G.box(2.5, 1.1, 2.5), 9.4, 4.8, -2).add('dark', G.bev(3.2, .5, 3.2, .4), 9.4, 6, -2);
  },
  defense_factory(k, n, a) {
    block(k, -2, -1.4, 10, 7, 5.6, { acc: 1 }); for (let i = 0; i < 4; i++) k.add('hull', G.tap(2.3, 1.8, 6.8, .3, 1), -5.6 + i * 2.4, 5.9, -1.4).add('win', G.box(.2, 1.1, 6), -4.75 + i * 2.4, 6.1, -1.4, 0, 0, .55); k.add('dark', G.box(4, 3.6, .3), -2, .4, 2.2).add('hot', G.box(3.4, 2.8, .12), -2, .6, 2.38);
    for (let i = 0; i < 2 + n; i++) move(a, part(q => { q.add('dark', G.cyl(1.5, 1.8, 1, 12)).add('hull', G.tap(2, 1.5, 2.4, .7), 0, 1, 0).add('met', G.cyl(.2, .26, 4.4, 10), -.45, 1.9, 0, X90 - .22).add('met', G.cyl(.2, .26, 4.4, 10), .45, 1.9, 0, X90 - .22).add('red', G.box(.6, .16, .1), 0, 2.1, 1.1); }), -6 + i * 4, 0, 7.2, (t, d, o) => { o.rotation.y = .3 + Math.sin(t * .4 + i * 2) * .9; });
    k.add('acc', G.box(.6, 8, .6), 7, 0, 1).add('acc', G.box(.6, 8, .6), 7, 0, -6).add('acc', G.box(.8, .7, 9), 7, 8, -2.5); move(a, part(q => q.add('dark', G.box(1.4, 1, 1.6)).add('met', G.cyl(.06, .06, 4, 6), 0, -4, 0).add('dark', G.box(1.6, 1.1, 1.6), 0, -5, 0)), 7, 7.2, -2.5, (t, d, o) => { o.position.z = -2.5 + Math.sin(t * .5) * 3; });
  },
  shield_generator(k, n, a) {
    k.add('dark', G.cyl(6.4, 7, 1, 6)).add('hull', G.cyl(3.4, 4.8, 3, 6), 0, .9, 0).add('cy', G.tor(3.7, .12, TAU, 6), 0, 3.9, 0, X90); k.ring(3, 4.6, (x, z, w) => k.add('hull', G.tap(1.4, 11 + n, 2.6, .4, .5), x, .8, z, 0, -w).add('cy', G.box(.12, 7, .3), x * .85, 2, z * .85, 0, -w));
    move(a, part(q => q.add('cy', G.sph(1.7))), 0, 8.4, 0, (t, d, o) => o.scale.setScalar(1 + Math.sin(t * 2.4) * .07)).add(halo('#3fdcff', 16, .7));
    for (let i = 0; i < 2 + n; i++) move(a, part(q => q.add('met', G.tor(2.7 + i * .55, .13)).add('cy', G.box(.5, .4, .3), 2.7 + i * .55, 0, 0)), 0, 8.4, 0, (t, d, o) => o.rotation.set(t * (.7 + i * .2), t * (.5 - i * .3), i));
  },
  orbital_shipyard(k, n, a) {
    k.add('conc', G.cyl(11.6, 12.2, 1, 40)).add('dark', G.tor(9.4, .18, TAU, 64), 0, 1.02, 0, X90, 0, 0, [1, 1, .4]).add('hot', G.tor(6, .1, TAU, 48), 0, 1.05, 0, X90, 0, 0, [1, 1, .5]).ring(16, 10.8, (x, z, w, i) => k.add(i % 2 ? 'cy' : 'hot', G.cyl(.2, .26, .3, 8), x, 1, z));
    k.add('acc', G.box(1.2, .06, 6), -1.6, 1, 0).add('acc', G.box(1.2, .06, 6), 1.6, 1, 0).add('acc', G.box(2.6, .06, 1.2), 0, 1, 0);
    k.add('dark', G.bev(4, 2, 5, .6), -12, 0, -3).add('hull', G.tap(3, 15 + n * 2, 3, .75), -12, 1.6, -3); for (let y = 3; y < 15; y += 2.6) k.add('acc', G.box(3.1 - y * .05, .3, 3.1 - y * .05), -12, y, -3); k.add('met', G.box(9, .8, .9), -8.6, 13, -3).add('met', G.box(6, .6, .7), -9.4, 7, -3).add('win', G.box(2.9, 1.4, 2.9), -12, 14, -3).add('dark', G.bev(3.4, .6, 3.4, .5), -12, 16.4 + n * 2, -3); mast(k, -12, -3, 20 + n * 2);
    block(k, 12, -4, 5, 7, 4.6, { acc: 1 }); if (n > 0) tank(k, 11, 4.6, 1.6, 3.6); if (n > 1) tank(k, 14.6, 3.4, 1.6, 4.4);
  },
};
// Takt der bewegten Teile aus den Mesh-Paketen: Name (ohne Zahl) -> Bewegung(o, t, i)
const spin = v => (o, t) => { o.rotation.y = t * v; };
const ANIM = {
  command_center: { ring: spin(.4) }, metal_mine: { arm: (o, t, i) => { o.rotation.y = Math.sin(t * .35 + i * 1.9) * .55; } },
  crystal_mine: { drill: (o, t) => { o.rotation.y = t * 3; o.position.y = o.userData.y - .5 + Math.sin(t * .7) * .9; } },
  planet_core_nexus: { ring: (o, t, i) => { o.rotation.y = t * (i % 2 ? -.8 : .6); o.position.y = o.userData.y + Math.sin(t * 1.1 + i) * .3; } },
  radar_array: { dish: spin(.25) }, nanofactory: { cube: (o, t) => { o.rotation.set(Math.sin(t * .4) * .4, t * .5, 0); o.position.y = o.userData.y + Math.sin(t) * .3; } },
  solar_plant: { pan: (o, t) => { o.rotation.set(.55 + Math.sin(t * .12) * .1, 0, Math.sin(t * .1) * .3); } }, research_lab: { atom: (o, t) => { o.rotation.set(t * .6, t * .8, 0); o.position.y = o.userData.y + Math.sin(t * 1.2) * .25; } },
  shield_generator: { ring: (o, t, i) => { o.rotation.set(Math.sin(t * .4 + i) * .5, t * (.7 - i * .4), Math.cos(t * .3 + i * 2) * .5); } }, academy: { orb: (o, t) => { o.rotation.y = t * .5; o.position.y = o.userData.y + Math.sin(t * .8) * .25; } },
  defense_factory: { gun: (o, t, i) => { o.rotation.y = Math.sin(t * .4 + i * 2) * .9; } }, orbital_shipyard: { hook: (o, t, i) => { o.position.x = Math.sin(t * .22 + i * 2) * 5; } },
};
const STEAM = { geothermal_nexus: [[0, 10.4, 0]], fuel_cell_plant: [[5.6, 11.4, -4.8]], metal_mine: [[9.8, 8.6, -7]] };
const PIT = { metal_mine: [9.7, 7.4], crystal_mine: [8.7, 6.4], geothermal_nexus: [7.5, 4.2], planet_core_nexus: [6.8, 3.4] }; // Grubenradius und Tiefe im Gelaende
const LIT = { command_center: '70,190,255', crystal_mine: '60,180,255', planet_core_nexus: '255,60,200', geothermal_nexus: '255,90,20', radar_array: '50,240,140', crystal_storage: '60,180,255', nanofactory: '150,80,255', terraformer: '60,230,130', research_lab: '70,180,255', shield_generator: '70,190,255', academy: '160,90,255', defense_factory: '255,50,50', orbital_shipyard: '80,190,255' };
// Gebaeude bis Ausbaustufe n: fertige Meshes, sonst Baukasten
function house(key, n, a) {
  a.steam = []; if (!Mesh.has(key)) { const k = new Kit(); BUILD[key](k, n, a); const g = k.build(); a.forEach(([o]) => g.add(o)); return g; }
  const g = Mesh.make(key, n), P = g.userData.parts; a.steam = STEAM[key] || []; for (const p in P) { const f = ANIM[key]?.[p.replace(/\d+$/, '')], i = Number(p.match(/\d+$/)?.[0] || 0); P[p].userData.y = P[p].position.y; if (f) a.push([P[p], t => f(P[p], t, i)]); } return g;
}
// Platz und Hoehe: x, z, Radius, Hoehe, Blickrichtung
const PLACE = {
  command_center: [0, -2, 13, 2.2, 0], metal_mine: [-46, -36, 11, 4, .3], crystal_mine: [-19, -42, 11, 4.4, .1], planet_core_nexus: [12, -44, 10.5, 3.6, 0], geothermal_nexus: [42, -40, 12, 3.8, -.3], radar_array: [68, -26, 9, 10, -.5],
  metal_storage: [-39, -13, 10.5, 1.2, .2], crystal_storage: [-19, -19, 8, 1.6, 0], nanofactory: [21, -22, 9, 1.6, .4], terraformer: [47, -15, 11.5, 1.6, 0], solar_plant: [-66, 1, 13, 1.4, .25], fuel_cell_plant: [-42, 11, 11, .6, .1],
  research_lab: [25, 3, 11, 1.2, 0], shield_generator: [49, 9, 9, 1.2, 0], academy: [22, 24, 10, .6, -.15], barracks: [44, 30, 12, .4, -.25], defense_factory: [70, 14, 12, .8, -.4], fuel_storage: [-34, 32, 10.5, .2, .2], orbital_shipyard: [-7, 31, 16.5, .3, .1],
};
// Rohstoff- und Energiefluesse: von, nach, Farbe
const FLOWS = [['metal_mine', 'metal_storage', '#ffb067'], ['metal_storage', 'command_center', '#ffb067'], ['crystal_mine', 'crystal_storage', '#c58bff'], ['crystal_storage', 'command_center', '#c58bff'], ['fuel_cell_plant', 'fuel_storage', '#ff7a2a'], ['fuel_storage', 'orbital_shipyard', '#ff7a2a'], ['solar_plant', 'fuel_cell_plant', '#7fe8ff'], ['geothermal_nexus', 'planet_core_nexus', '#ff9a4a'], ['planet_core_nexus', 'nanofactory', '#7fe8ff'], ['nanofactory', 'command_center', '#7fe8ff'], ['shield_generator', 'research_lab', '#7fe8ff'], ['research_lab', 'command_center', '#7fe8ff']];

// ---------- Schiffe (Bug zeigt nach -z) ----------
const engine = (k, x, y, z, r) => k.add('dark', G.cyl(r, r * 1.25, r * 1.8, 16), x, y, z, X90).add('cy', G.cyl(r * .8, r * .8, .1, 16), x, y, z + r * 1.8, X90);
const wing = (k, x, z, sp, ch, sw, m = 'hull', y = 0, up = 0) => { for (const s of [-1, 1]) { const sh = new T.Shape([[0, -ch / 2], [sp, -ch * .15 + sw], [sp, ch * .2 + sw], [0, ch / 2]].map(p => new T.Vector2(...p))); const g = new T.ExtrudeGeometry(sh, { depth: .16, bevelSize: .05, bevelThickness: .05, bevelSegments: 1 }).rotateX(X90); if (s < 0) { g.scale(-1, 1, 1); const p = g.attributes.position, n = g.attributes.normal; for (let i = 0; i < p.count; i += 3) for (const b of [p, n]) { const q = [b.getX(i), b.getY(i), b.getZ(i)]; b.setXYZ(i, b.getX(i + 1), b.getY(i + 1), b.getZ(i + 1)); b.setXYZ(i + 1, ...q); } } k.add(m, g, x * s, y, z, 0, 0, up * s); } };
const CRAFT = {
  falcon_interceptor(k) { k.add('hull', G.cone(.7, 5.4, 10), 0, 0, 0, -X90, 0, 0, [1, 1, .7]).add('hull', G.bev(1.5, .9, 3.4, .3), 0, -.45, 1.4).add('glass', G.sph(.48), 0, .42, -.6, 0, 0, 0, [.8, .7, 1.8]).add('cy', G.sph(.3), 0, .35, -.6, 0, 0, 0, [.7, .5, 1.6]); wing(k, .6, 1.6, 3.2, 2.6, 1.3, 'hull', 0, -.12); wing(k, 2.2, 1.9, .5, 1.4, .5, 'acc', .04, -.12); for (const s of [-1, 1]) { engine(k, s * .55, 0, 3, .4); k.add('met', G.cyl(.07, .07, 2.4, 6), s * 3.4, -.3, 1.4, -X90).add('acc', G.tap(.12, 1.2, 1.2, 1, .5), s * .7, .3, 2.6, 0, 0, -s * .3); } },
  ironclad_frigate(k) { k.add('hull', G.bev(2.6, 1.8, 9, .7), 0, -.9, 0).add('dark', G.bev(3.2, .9, 6, .7), 0, -.5, 1).add('hull', G.tap(2.4, 1.6, 3, .6, .5), 0, -.8, -5.4, 0, 0, 0).add('hull', G.tap(1.5, 1.4, 2.4, .7), 0, .9, 1.4).add('win', G.box(1.4, .4, 2), 0, 1.4, 1.4).add('acc', G.box(2.7, .3, 1.4), 0, .3, -2.4).add('cy', G.box(.1, .1, 5), 1.62, -.1, 1).add('cy', G.box(.1, .1, 5), -1.62, -.1, 1); for (const s of [-1, 1]) { k.add('dark', G.bev(.9, 1, 5, .3), s * 2.2, -.7, 1.6); engine(k, s * 2.2, -.2, 4, .42); engine(k, s * .7, 0, 4.4, .5); } for (const z of [-3.4, -1, 3.2]) k.add('dark', G.cyl(.4, .5, .4, 10), 0, .9, z).add('met', G.cyl(.08, .08, 1.5, 6), .16, 1.1, z, -X90).add('met', G.cyl(.08, .08, 1.5, 6), -.16, 1.1, z, -X90); },
  eclipse_runner(k) { wing(k, 0, .6, 4.4, 6, 2.2, 'dark'); wing(k, .2, .8, 2.6, 4, 1.4, 'dark', .3); k.add('dark', G.cone(.9, 4.4, 4), 0, .1, -1, -X90, 0, 0, [1, 1, .4]).add('vio', G.box(.12, .1, 4), 0, .5, 0).add('vio', G.box(3, .06, .1), 1.7, .16, 1.9, 0, -.45).add('vio', G.box(3, .06, .1), -1.7, .16, 1.9, 0, .45); for (const s of [-1, 1]) engine(k, s * .7, .1, 2.6, .35); },
  planet_breaker(k) { k.add('dark', G.cyl(1.7, 1.7, 15, 16), 0, 0, 8, -X90).add('hull', G.bev(5, 3, 9, 1.1), 0, -1.5, 3.4).add('hull', G.tap(3, 2.6, 4, .6), 0, 1.4, 4).add('win', G.box(2.8, .6, 3), 0, 2.4, 4).add('win', G.box(5.1, .5, 5), 0, 0, 3.4); for (let i = 0; i < 4; i++) k.add('met', G.tor(2.3 - i * .06, .3), 0, 0, -6.6 + i * 2).add('hot', G.tor(1.95, .08), 0, 0, -6.6 + i * 2); k.add('hot', G.cyl(1.3, 1.3, .1, 20), 0, 0, -7.1, X90).ring(4, 2.6, (x, y) => k.add('hull', G.box(.6, 1, 9), x, y - .5, -2.6), X90 / 2); for (const s of [-1, 1]) { k.add('hull', G.bev(1.8, 2, 7, .6), s * 3.7, -1, 4.2).add('acc', G.box(1.9, .4, 2), s * 3.7, .2, 3); engine(k, s * 3.7, 0, 7.6, .8); engine(k, s * 1.2, 0, 8, .9); } },
  mule_courier(k) { k.add('hull', G.bev(1.6, 1.3, 3.6, .4), 0, -.6, 0).add('hull', G.tap(1.4, 1, 1.4, .7), 0, -.5, -2.3).add('win', G.box(1.2, .4, 1), 0, 0, -2.4).add('acc', G.box(.9, .9, 2.2), 1.2, -.5, .3).add('acc', G.box(.9, .9, 2.2), -1.2, -.5, .3); for (const s of [-1, 1]) engine(k, s * .45, 0, 1.8, .36); },
  atlas_hauler(k) { k.add('dark', G.box(.8, .8, 10), 0, -.4, 0).add('hull', G.bev(2.2, 1.8, 2.2, .5), 0, -.9, -5.6).add('win', G.box(1.9, .5, 2.3), 0, .1, -5.6).add('hull', G.bev(2.8, 2.2, 2, .6), 0, -1.1, 5); for (let i = 0; i < 4; i++) for (const s of [-1, 1]) k.add(i % 2 ? 'acc' : 'hull', G.box(1.5, 1.6, 1.9), s * 1.25, -.8, -3.4 + i * 2.1); for (const s of [-1, 1]) engine(k, s * .75, 0, 5.9, .55); },
  deep_vault_ark(k) { k.add('dark', G.box(1, 1, 13), 0, -.5, 0).add('hull', G.bev(2.4, 2, 2.6, .6), 0, -1, -7).add('win', G.box(2.1, .5, 2.7), 0, .2, -7); for (let i = 0; i < 3; i++) for (const s of [-1, 1]) k.add('hull', G.sph(1.6, TAU, 24), s * 1.9, 0, -4 + i * 3.6).add('acc', G.tor(1.62, .1), s * 1.9, 0, -4 + i * 3.6, X90).add('cy', G.tor(1.58, .05), s * 1.9, 0, -4 + i * 3.6); k.add('hull', G.bev(4, 2.4, 2.4, .7), 0, -1.2, 6.6); for (const s of [-1, 0, 1]) engine(k, s * 1.2, 0, 7.8, .6); },
  harvest_reclaimer(k) { k.add('hull', G.bev(3, 1.6, 4, .6), 0, -.8, .6).add('dark', G.bev(2.2, 1, 3, .4), 0, .6, 1).add('acc', G.box(3.1, .3, 1), 0, .1, .4).add('win', G.box(1.4, .4, .3), 0, .3, -1.5); for (const s of [-1, 1]) { k.add('met', G.tor(1.6, .2, 2, 14), s * 1.1, 0, -2.4, X90, 0, s > 0 ? -1.2 : 2.3).add('acc', G.cone(.24, .9, 6), s * .5, 0, -4, -X90); engine(k, s * .9, 0, 2.7, .5); } },
  veil_probe(k) { k.add('dark', G.sph(.9, TAU, 20)).add('cy', G.sph(.4, TAU, 14), 0, 0, -.66).add('met', G.tor(1.3, .07)).add('hull', new T.SphereGeometry(1, 20, 6, 0, TAU, 0, .9), 0, 1.7, 0, Math.PI).ring(4, 1, (x, y) => k.add('met', G.cyl(.03, .05, 2, 5), x, y, 1, X90 * .7)); },
  spark_drone(k) { k.add('hull', G.sph(.6, TAU, 16), 0, 0, 0, 0, 0, 0, [1, .7, 1.5]).add('cy', G.box(.6, .1, .1), 0, .1, -.86); for (let i = 0; i < 3; i++) { const w = i / 3 * TAU + X90; k.add('dark', G.box(.24, 1.5, .6), Math.cos(w) * .3, Math.sin(w) * .3, .3, 0, 0, w - X90).add('acc', G.cyl(.16, .16, 1.4, 8), Math.cos(w) * 1.7, Math.sin(w) * 1.7, -.4, X90); } engine(k, 0, 0, .6, .3); },
  solar_skiff(k) { k.add('hull', G.cone(.55, 4.6, 12), 0, 0, 0, -X90).add('hull', G.cyl(.55, .5, 2.6, 12), 0, 0, 0, X90).add('acc', G.tor(.56, .08), 0, 0, .4); wing(k, .6, .6, 3.4, 1.8, .2, 'sol'); wing(k, .5, 2, 2, 1.1, .2, 'sol', .1); engine(k, 0, 0, 2.6, .4); },
  seed_ark(k) { k.add('dark', G.cyl(1.2, 1.2, 9, 20), 0, 0, -4, X90).add('glass', G.cyl(1.9, 1.9, 5, 24), 0, 0, -3, X90).add('leaf', G.cyl(1.5, 1.5, 4.6, 12), 0, 0, -2.8, X90).add('grn', G.tor(1.95, .08), 0, 0, -3).add('grn', G.tor(1.95, .08), 0, 0, 2).add('hull', G.dome(1.9), 0, 0, -3.1, -X90).add('hull', G.bev(3.4, 2.6, 2.4, .7), 0, -1.3, 3.8).add('met', G.tor(3.3, .22), 0, 0, -.5).add('hull', G.box(6.4, .2, .4), 0, -.1, -.5).add('hull', G.box(.4, 6.4, .2), 0, -3.2, -.5); for (const s of [-1, 1]) engine(k, s * .9, 0, 5, .6); },
};
const craftCache = {};
const craft = key => (craftCache[key] ??= Mesh.has(key) ? Mesh.make(key) : (() => { const k = new Kit(); CRAFT[key](k); return k.build(); })()).clone();

const tail = {}; // Heck und Farbe des Antriebs
const jetOf = key => tail[key] ??= [new T.Box3().setFromObject(craft(key)).max.z, { ironclad_frigate: '#ff8a3a', mule_courier: '#ff8a3a', spark_drone: '#a86aff' }[key] || '#58d8ff'];
// ---------- Leviathan: Kette aus Panzerringen, schwimmt durch den Himmel ----------
function leviathan() {
  const g = new T.Group(), N = 30, seg = []; const skin = new T.MeshStandardMaterial({ color: '#2c4654', roughness: .5, metalness: .3, map: pMap, bumpMap: pBump, bumpScale: .08 });
  for (let i = 0; i < N; i++) {
    const u = i / (N - 1), r = 2.9 * Math.pow(Math.sin(Math.PI * Math.min(1, .16 + u * .84)), .8) * (1 - u * .35) + .25, o = new T.Group(), b = new T.Mesh(new T.SphereGeometry(r, 20, 12), skin); b.scale.set(1.15, .85, .72); b.castShadow = true; o.add(b);
    const f = new T.Mesh(G.tap(.22, r * 1.1, r * .9, 1, .3), skin); f.position.y = r * .6; f.rotation.x = .5; o.add(f);
    if (i % 2 === 0) for (const s of [-1, 1]) { const e = new T.Mesh(new T.SphereGeometry(.17 + r * .03, 8, 6), MAT.cy); e.position.set(s * r * 1.04, r * .1, 0); o.add(e); }
    if (i === 5 || i === 11 || i === 16) for (const s of [-1, 1]) { const w = new T.Group(), m = new T.Mesh(new T.ConeGeometry(1, 8 - i * .2, 4).scale(1.5, 1, .12).rotateZ(-s * X90).translate(s * 4.4, 0, 0), skin); m.castShadow = true; w.add(m); w.position.x = s * r * .8; o.add(w); (g.userData.fins ??= []).push([w, s, i]); }
    if (i === 0) for (const s of [-1, 1]) { const e = new T.Mesh(new T.SphereGeometry(.4, 12, 8), MAT.cy); e.position.set(s * r * .8, .5, -r * .5); o.add(e); }
    if (i === N - 1) { const m = new T.Mesh(new T.ConeGeometry(1.2, 5, 4).scale(2.6, 1, .14).rotateX(-X90).translate(0, 0, 1.6), skin); o.add(m); }
    g.add(o); seg.push(o);
  }
  g.userData.swim = (t, path) => { const p = new T.Vector3(), q = new T.Vector3(); seg.forEach((o, i) => { const v = t - i * .115; path(v, p); path(v + .06, q); o.position.copy(p); o.lookAt(o.parent.localToWorld(q)); o.rotateY(Math.PI); }); g.userData.fins.forEach(([w, s, i]) => { w.rotation.z = s * Math.sin(t * 1.3 - i * .2) * .45; }); };
  return g;
}
// ---------- Planetenfresser: lebender Ring aus Zaehnen um einen gluehenden Schlund ----------
function eater() {
  const g = new T.Group(), k = new Kit(); k.add('dark', G.tor(5, 1.7, TAU, 48)).add('hull', G.tor(5.4, 1.15, TAU, 9)).ring(22, 6.2, (x, y, w, i) => k.add('dark', G.cone(.8, 3.6 + i % 3, 6), x, y, 0, 0, 0, w - X90)).ring(14, 3.6, (x, y, w) => k.add('hull', G.cone(.42, 2.4, 6), x, y, 0, 0, 0, w + X90)).ring(22, 5.2, (x, y) => k.add('red', G.sph(.22, TAU, 8), x, y, 1.6)); const body = k.build(false); g.add(body);
  const maw = new T.Mesh(new T.CircleGeometry(4.6, 48), new T.ShaderMaterial({ transparent: true, side: T.DoubleSide, depthWrite: false, blending: T.AdditiveBlending, uniforms: { t: U.time }, vertexShader: 'varying vec2 u;void main(){u=uv*2.-1.;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}', fragmentShader: `varying vec2 u;uniform float t;${NOISE3}void main(){float r=length(u),a=atan(u.y,u.x);float n=f3(vec3(cos(a+r*5.-t)*2.,sin(a+r*5.-t)*2.,r*4.+t*.6));vec3 c=mix(vec3(4.,1.1,.25),vec3(1.6,.06,.12),r)*pow(n*1.5,3.)*(1.-r)*2.4+vec3(6.,2.4,.8)*pow(max(0.,1.-r*3.),2.);gl_FragColor=vec4(c,1.);}` })); g.add(maw);
  const arms = []; for (let i = 0; i < 7; i++) { const a = new T.Group(); a.rotation.z = i / 7 * TAU; let p = a, L = []; for (let j = 0; j < 9; j++) { const s = new T.Group(), m = new T.Mesh(G.cyl(.62 * (1 - j / 9), .72 * (1 - j / 10), 1.9, 8), MAT.dark); s.add(m); if (j % 2) { const e = new T.Mesh(G.sph(.16, TAU, 8), MAT.red); e.position.set(0, .9, .6 * (1 - j / 9)); s.add(e); } s.position.y = j ? 1.75 : 6; p.add(s); p = s; L.push(s); } g.add(a); arms.push(L); }
  g.userData.tick = t => { body.rotation.z = t * .12; arms.forEach((L, i) => L.forEach((s, j) => { s.rotation.z = Math.sin(t * .9 + i * 1.7 - j * .5) * .2 + .06; s.rotation.x = -.16 + Math.sin(t * .7 + i - j * .4) * .13; })); }; return g;
}
