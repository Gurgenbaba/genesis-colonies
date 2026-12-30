// GC-V2-WORLD-001: Gebaeude wachsen mit ihrer Stufe. Je Schwelle mehr Tuerme, Tanks, Ringe und Licht, nur aus der gemeldeten Stufe abgeleitet.
// Je Gebaeude hoechstens drei Zeichenaufrufe: feste Teile, drehende Teile (dreht die Grafikkarte), Energie. Farbe und Leuchten stecken in den Punkten.
const Grow = (() => {
  const STEP = [2, 3, 5, 7, 10, 13, 16, 20, 25, 30, 40, 50, 75, 100], TOP = STEP.length;
  const stage = l => { let s = 0; while (s < TOP && l >= STEP[s]) s++; return s; }, next = l => STEP[stage(l)] || 0;

  // ---------- Material: wie MAT, nur mit Farbe je Punkt ----------
  const wrap = (m, turn) => {
    const f = m.onBeforeCompile; m.vertexColors = true; m.customProgramCacheKey = () => 'grow' + turn;
    m.onBeforeCompile = s => {
      f(s); s.uniforms.uT = U.time; const spin = v => `{float q=aM.z*uT,c=cos(q),n=sin(q);${v}}`;
      s.vertexShader = s.vertexShader.replace('vLy=position.y', 'vLy=position.y-color.a*32.').replace('#include <common>', `#include <common>\nattribute vec4 aE;varying vec3 vE;uniform float uT;${turn ? 'attribute vec4 aM;' : ''}`)
        .replace('#include <begin_vertex>', `#include <begin_vertex>\nvE=aE.rgb*4.*(aE.w>0.?.55+.45*sin(uT*2.4+aE.w*25.):1.);${turn ? spin('vec2 d=transformed.xz-aM.xy;transformed.xz=aM.xy+vec2(d.x*c+d.y*n,d.y*c-d.x*n);transformed.y+=sin(uT*1.1+aM.z*9.)*aM.w;') : ''}`);
      if (turn) s.vertexShader = s.vertexShader.replace('#include <beginnormal_vertex>', `#include <beginnormal_vertex>\n${spin('objectNormal.xz=vec2(objectNormal.x*c+objectNormal.z*n,objectNormal.z*c-objectNormal.x*n);')}`);
      s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vE;').replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance+=vE;');
    }; return m;
  };
  MAT.grow = wrap(std('#ffffff', .46, .5), 0); MAT.growM = wrap(std('#ffffff', .4, .6), 1); ENVM.push('grow', 'growM');
  // Energie: w = 0 Saeule (nach oben verblassend), 1 Kuppel (leuchtender Rand, laufende Wellen)
  const AIR = new T.ShaderMaterial({ transparent: true, depthWrite: false, side: T.DoubleSide, blending: T.AdditiveBlending, uniforms: { t: U.time },
    vertexShader: 'attribute vec4 aE;varying vec2 u;varying vec3 n,v;varying vec4 e;void main(){u=uv;e=aE;vec4 q=modelViewMatrix*vec4(position,1.);n=normalMatrix*normal;v=-q.xyz;gl_Position=projectionMatrix*q;}',
    fragmentShader: 'varying vec2 u;varying vec3 n,v;varying vec4 e;uniform float t;void main(){float f=abs(dot(normalize(n),normalize(v))),b=pow(1.-u.y,2.)*f*f*(.7+.3*sin(u.y*70.-t*8.)),d=pow(1.-f,2.6)*.55+.03+.1*pow(max(0.,sin(u.y*22.-t*1.6)),18.);gl_FragColor=vec4(e.rgb*4.*mix(b*.25,d*.4,e.w),1.);}' });

  // ---------- Farben ----------
  const SOLID = { hull: '#868d95', wht: '#b4b8bb', gun: '#626a73', dark: '#4a5058', blk: '#262a30', met: '#9aa3aa', conc: '#8c867e', gold: '#c0923f', acc: '#c8641e', ylw: '#b98a10', sol: '#1d3266', leaf: '#3f9a4c' }, pal = {};
  const GLOW = { cy: ['#2fc8ff', 1.75], hot: ['#ff6a14', 2.2], grn: ['#3cf090', 1.4], red: ['#ff2030', 1.9], vio: ['#9a4dff', 2.2], mag: ['#ff3fd0', 2], amb: ['#ffb52e', 1.8], lava: ['#ff4a08', 2.8], crys: ['#1590e0', .9] };
  for (const k in SOLID) pal[k] = [C3(SOLID[k]).toArray(), [0, 0, 0]];
  for (const k in GLOW) pal[k] = [C3(k === 'crys' ? '#7fd8ff' : '#111').toArray(), C3(GLOW[k][0]).multiplyScalar(GLOW[k][1] / 4).toArray()];

  // ---------- Verschmelzen ----------
  const E3 = new T.Euler(), Q4 = new T.Quaternion(), M4 = new T.Matrix4(), SC = new T.Vector3(), PO = new T.Vector3();
  function weld(L, mat, kind) { // kind: 0 fest, 1 drehend, 2 Energie
    const n = L.reduce((s, e) => s + e.g.attributes.position.count, 0), P = new Float32Array(n * 3), N = new Int8Array(n * 4), C = kind < 2 && new Uint16Array(n * 4), E = new Uint8Array(n * 4), M = kind === 1 && new Float32Array(n * 4), V = kind === 2 && new Float32Array(n * 2); let i = 0, far = 0, lo = 1e9, hi = -1e9;
    for (const { g, c, w, m } of L) {
      const p = g.attributes.position, q = g.attributes.normal, [a, e] = pal[c]; P.set(p.array, i * 3); if (V) V.set(g.attributes.uv.array, i * 2);
      for (let j = 0; j < p.count; j++, i++) {
        N[i * 4] = q.getX(j) * 127; N[i * 4 + 1] = q.getY(j) * 127; N[i * 4 + 2] = q.getZ(j) * 127; for (let k = 0; k < 3; k++) { if (C) C[i * 4 + k] = a[k] * 65535; E[i * 4 + k] = Math.min(1, e[k]) * 255; } E[i * 4 + 3] = w * 255; if (M) M.set(m, i * 4);
        const y = p.getY(j); lo = Math.min(lo, y); hi = Math.max(hi, y); far = Math.max(far, m ? Math.hypot(m[0], m[1]) + Math.hypot(p.getX(j) - m[0], p.getZ(j) - m[1]) : Math.hypot(p.getX(j), p.getZ(j)));
      } g.dispose();
    }
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(P, 3)); g.setAttribute('normal', new T.BufferAttribute(N, 4, true)); g.setAttribute('aE', new T.BufferAttribute(E, 4, true)); if (V) g.setAttribute('uv', new T.BufferAttribute(V, 2)); else { boxUV(g, 1 / 15); g.setAttribute('color', new T.BufferAttribute(C, 4, true)); } if (M) g.setAttribute('aM', new T.BufferAttribute(M, 4));
    // Huelle samt Drehkreis. Energie zaehlt nicht zur Hoehe, sonst rutschen Schild und Klickflaeche nach oben
    if (kind === 2) g.boundingBox = new T.Box3(new T.Vector3(-1, 0, -1), new T.Vector3(1, 1, 1)); else if (kind) g.boundingBox = new T.Box3(new T.Vector3(-far, lo, -far), new T.Vector3(far, hi, far));
    if (kind) g.boundingSphere = new T.Sphere(new T.Vector3(0, (lo + hi) / 2, 0), Math.hypot(far, (hi - lo) / 2 + 1));
    const o = new T.Mesh(g, mat); o.castShadow = kind === 0 && Q.l > 0; o.receiveShadow = kind < 2; return o;
  }

  // ---------- Bauteile ----------
  const flat = g => { g = g.toNonIndexed(); g.computeVertexNormals(); return g; }, TR = Q.by(18, 26, 34), P8 = TAU / 16;
  const oct = (a, b, h, n = 8) => flat(G.cyl(a, b, h, n)), shell = (a, b, h, n = 8) => flat(G.cyl(a, b, h, n, true)), tor = (r, t, s = TR, q = 4) => new T.TorusGeometry(r, t, q, s).rotateX(X90);
  class Bau {
    constructor(acc, s, level = 100) { this.level = level; this.S = []; this.M = []; this.A = []; this.foot = []; this.vent = []; this.tip = []; /* Schlote und Spitzen fuer life.js */ this.acc = acc; this.s = s; this.cap = s > 12 ? 'gold' : s > 8 ? 'met' : 'blk'; }
    // Hoehe eines Teils: jede Stufe ist ein anderer Teil des Gebaeudes dran und legt sichtbar zu (gleiche Angaben, gleiche Hoehe)
    H(a, b, from = 0) { const l = this.level - (this.level + (a * 7 + b * 13 | 0)) % 4, g = l => Math.min(1, Math.max(0, l - 1) / 60) ** .8, o = from ? g(STEP[from - 1]) : 0; return mix(a, b, clamp((g(l) - o) / (1 - o))); }
    // Teil setzen. c: Farbe, 'g' = Hausfarbe, '~' dahinter = blinkt. m: [Drehpunkt x, z, Tempo, Hub]
    add(c, geo, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, s = 1, m = null) {
      const w = c.endsWith('~') ? .1 + hash(x * 9 | 0, z * 9 | 0) * .9 : 0; c = c.replace('~', ''); if (c === 'g') c = this.acc;
      const g = geo.index ? geo.toNonIndexed() : geo; if (Array.isArray(s)) SC.set(...s); else SC.setScalar(s); g.applyMatrix4(M4.compose(PO.set(x, y, z), Q4.setFromEuler(E3.set(rx, ry, rz)), SC)); if (g !== geo) geo.dispose(); (m ? this.M : this.S).push({ g, c, w, m }); return this;
    }
    air(c, geo, x, y, z, kind) { const g = geo.toNonIndexed().translate(x, y, z); geo.dispose(); this.A.push({ g, c: c === 'g' ? this.acc : c, w: kind }); return this; }
    beam(x, y, z, r, h) { return this.air('g', new T.CylinderGeometry(r * .75, r, h, 12, 1, true).translate(0, h / 2, 0), x, y, z, 0).air('g', new T.CylinderGeometry(r * .3, r * .4, h, 8, 1, true).translate(0, h / 2, 0), x, y, z, 0); }
    dome(x, y, z, r, hy = 1, full = 0) { return this.air('g', new T.SphereGeometry(r, TR, full ? 14 : 9, 0, TAU, 0, full ? Math.PI : X90).scale(1, hy, 1), x, y, z, 1); }
    mast(x, y, z, h) { return this.add('met', G.cyl(.05, .11, h, 5), x, y, z).add('red~', new T.OctahedronGeometry(.2), x, y + h, z); }
    // Achteckiger Turm mit Sockel, Rippen, Fensterschlitzen, Kranz und Mast, wie die Ecktuerme der Gebaeude
    tower(x, z, r, h, y = 0, o = {}) {
      const c = o.c || 'gun', u = h * .64, a = r * .92; if (!y) this.foot.push([x, z, r * 1.4]);
      this.add(y ? 'blk' : 'conc', oct(r * 1.2, r * 1.38, .8 + (y ? 0 : 1.2)), x, y - (y ? 0 : 1.2), z, 0, P8).add(c, shell(r * .97, r, u), x, y + .5, z, 0, P8).add('blk', oct(r * .9, r * 1.1, .4), x, y + u + .3, z, 0, P8).add(c, shell(r * .78, r * .84, h - u), x, y + u + .5, z, 0, P8);
      for (let i = 0; i < 4; i++) { const w = i * X90, X = Math.sin(w), Z = Math.cos(w), v = w + X90 / 2; this.add('g', G.box(r * .3, u * .62, .1), x + X * a, y + .5 + u * .22, z + Z * a, 0, w).add('hull', G.tap(r * .34, u * .92, r * .4, 1, .55), x + Math.sin(v) * a, y + .5, z + Math.cos(v) * a, 0, v); }
      if (h > 7) this.add('g', shell(r * .87, r * .87, .22), x, y + u + (h - u) * .55, z, 0, P8); if (h > 11) this.add('hull', shell(r * 1.06, r * 1.06, .5), x, y + u * .5 + .4, z, 0, P8);
      this.add(this.cap, oct(r * 1.14, r * .84, .55), x, y + h + .5, z, 0, P8).add('g', shell(r * .86, r * .86, .16), x, y + h + 1.05, z, 0, P8).add('hull', oct(r * .3, r * .82, .55), x, y + h + 1.2, z, 0, P8); this.vent.push([x, y + h + 1.6, z]); return o.mast === 0 ? this : this.mast(x, y + h + 1.7, z, 1 + h * .1);
    }
    tank(x, z, r, h, y = 0, c = 'hull') {
      this.vent.push([x, y + h + .7 + r * .45, z]); if (!y) { this.foot.push([x, z, r * 1.25]); this.add('conc', oct(r * 1.15, r * 1.3, 1.6), x, -1.2, z, 0, P8); } const n = 12;
      this.add(c, G.cyl(r, r, h, n, true), x, y + .3, z).add(c, new T.SphereGeometry(r, n, 3, 0, TAU, 0, X90).scale(1, .5, 1), x, y + h + .3, z).add('g', G.cyl(r * 1.02, r * 1.02, .26, n, true), x, y + h * .74, z); for (let q = .5; q < h; q += 3) this.add('blk', G.cyl(r * 1.05, r * 1.05, .34, n, true), x, y + q, z);
      return this.add(this.cap, G.cyl(r * .3, r * .4, .6, 8), x, y + h + .2 + r * .45, z).add('met', G.box(.16, h + .4, .3), x, y + .2, z + r * 1.02);
    }
    // Schlanker Dorn mit Leuchtkante
    spire(x, y, z, w, h, turn = 0) { if (!y) this.foot.push([x, z, w * .9]); return this.add('blk', G.bev(w * 1.5, .9, w * 1.5, w * .3, .1), x, y - .3, z, 0, turn).add('gun', G.tap(w, h, w, .32), x, y + .4, z, 0, turn).add('hull', G.tap(w * 1.14, h * .4, w * 1.14, .82), x, y + .4, z, 0, turn).add('g', G.tap(w * .3, h * .5, w * 1.02, .55, .52), x, y + .6 + h * .4, z, 0, turn).add(this.cap, G.cone(w * .24, w * 1.1, 4), x, y + .4 + h, z, 0, turn + X90 / 2); }
    // Kralle: steht auf dem Ring um (0,0) und neigt sich nach innen; lean = Weg der Spitze zur Mitte
    claw(w, r, h, lean, b = 1.5) {
      this.tip.push([Math.cos(w) * (r - lean), h + .4, Math.sin(w) * (r - lean)]); const c = Math.cos(w), s = Math.sin(w), u = h * .5, a = Math.atan2(lean * .75, h - u), a0 = Math.atan2(lean * .25, u), at = (q, y, col, g, t) => this.add(col, g.rotateZ(t), c * q, y, s * q, 0, -w); this.foot.push([c * r, s * r, b * .9]);
      at(r, -.4, 'conc', G.bev(b * 1.5, 1.2, b * 1.5, .35, .1), 0); at(r, .5, 'gun', G.tap(b, u, b * .9, .78), a0); at(r + .12, .5, 'hull', G.tap(b * .8, u * .8, b * 1.02, .8), a0); at(r - lean * .25, u + .3, 'blk', G.bev(b * .98, .6, b * .9, .2, .08), a0); at(r - lean * .25, u + .6, 'gun', G.tap(b * .74, Math.hypot(h - u, lean * .75), b * .68, .3), a); at(r - lean * .25 - .1, u + .8, 'g', G.tap(b * .7, Math.hypot(h - u, lean * .75) * .7, b * .24, .42), a); return at(r - lean, h + .4, 'g~', new T.OctahedronGeometry(b * .3), 0);
    }
    lattice(x, z, w, h, c = 'acc') { // Gittermast
      this.foot.push([x, z, w * .9]); const n = Math.max(2, Math.round(h / 2.6)), d = h / n, at = y => w / 2 * (1 - y / h * .5); this.add('conc', G.bev(w * 1.7, 2.4, w * 1.7, .4, .1), x, -2, z);
      for (const [i, j] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) this.add(c, G.box(.24, Math.hypot(h, w * .25), .24).rotateX(-j * w * .25 / h).rotateZ(i * w * .25 / h), x + i * w / 2, 0, z + j * w / 2);
      for (let i = 0; i < n; i++) { const y = i * d, a = at(y), b = at(y + d), t = Math.atan2(a + b, d), l = Math.hypot(a + b, d); for (let q = 0; q < 4; q++) this.add('met', G.box(.12, l, .12).rotateZ(i % 2 ? t : -t).translate(i % 2 ? a : -a, 0, (a + b) / 2), x, y, z, 0, q * X90); if (i % 2) this.add('blk', G.box(b * 2 + .3, .2, b * 2 + .3), x, y + d, z); }
      return this.add(this.cap, G.bev(w * .9, .7, w * .9, .3, .1), x, h, z).add('g', G.box(w * .94, .2, w * .94), x, h + .25, z).mast(x, h + .7, z, 1.6);
    }
    shard(x, y, z, r, h, rx = 0, rz = 0, m = null) { return this.add('crys', oct(r * .8, r * .55, h * .72, 6), x, y, z, rx, 0, rz, 1, m).add('crys', flat(G.cone(r * .8, h * .28, 6)).translate(0, h * .72, 0), x, y, z, rx, 0, rz, 1, m); }
    grove(x, z, h, n) { this.foot.push([x, z, 1.5]); this.add('conc', oct(1.35, 1.6, 1.7, 6), x, -1.3, z).add('g', oct(1.2, 1.2, .1, 6), x, .4, z); for (let i = 0; i < n; i++) { const w = i * 2.4, q = i ? .75 : 0; this.shard(x + Math.cos(w) * q, .1, z + Math.sin(w) * q, i ? .42 : .68, i ? h * (.35 + .4 * hash(i, 4)) : h, Math.sin(w) * q * .3, -Math.cos(w) * q * .3); } return this; }
    // Schwebender Ring mit Klammern. v = Tempo, tilt = Neigung, f = eigene Klammer(x, z, w, m)
    ring(x, y, z, r, v, o = {}) {
      const m = [x, z, v, o.bob ?? .25], t = o.t || .2, n = o.n ?? 6, k = o.tilt || 0, put = (c, g) => this.add(c, k ? g.rotateX(k) : g, x, y, z, 0, 0, 0, 1, m); put(this.s > 12 ? 'gold' : 'wht', tor(r, t, TR, 5)); put('g', tor(r - t * .95, t * .42, TR, 3));
      for (let i = 0; i < n; i++) { const w = i / n * TAU; if (o.f) o.f(x + Math.cos(w) * r, y, z + Math.sin(w) * r, w, m, i); else { put('blk', G.tap(t * 4, t * 3.4, t * 6, .7).translate(r, -t * 1.7, 0).rotateY(-w)); put('g~', G.box(t * 1.4, t * 1.2, t * 3).translate(r, t * 1.5, 0).rotateY(-w)); } } return this;
    }
    gem(x, y, z, r, v, c = 'g') { const m = [x, z, v, .4]; return this.add(c, new T.OctahedronGeometry(r).scale(.62, 1.25, .62), x, y, z, 0, 0, 0, 1, m); }
    rocket(x, z, r, h) { // Schiff auf der Startrampe
      this.foot.push([x, z, r * 1.7]); this.add('conc', oct(r * 1.8, r * 2, 1, 8), x, -.6, z, 0, P8).add('g', G.cyl(r * 1.1, r * 1.1, .1, 12), x, .36, z).add('blk', G.cyl(r * .62, r * .95, .9, 12), x, .5, z).add('wht', G.cyl(r, r, h * .66, 14, true), x, 1.3, z).add('wht', new T.LatheGeometry([[1, 0], [.95, .3], [.76, .62], [.42, .9], [.001, 1.05]].map(p => new T.Vector2(p[0] * r, p[1] * h * .3)), 14), x, 1.3 + h * .66, z).add('g', G.cyl(r * 1.02, r * 1.02, .3, 14, true), x, 1.3 + h * .52, z).add('blk', G.cyl(r * 1.03, r * 1.03, h * .1, 14, true), x, 1.3 + h * .22, z);
      for (let i = 0; i < 4; i++) { const w = i * X90 + X90 / 2; this.add(this.cap === 'blk' ? 'dark' : this.cap, G.tap(r * 1.1, h * .3, .24, .3, 1).translate(r * .55, 0, 0), x + Math.cos(w) * r * .7, .9, z + Math.sin(w) * r * .7, 0, -w); } return this;
    }
    build() { const g = new T.Group(); if (this.S.length) g.add(weld(this.S, MAT.grow, 0)); if (this.M.length) g.add(weld(this.M, MAT.growM, 1)); if (this.A.length) g.add(weld(this.A, AIR, 2)); return g; }
  }

  // ---------- Sockel: Randstein, Leuchtband, Lichtstelen. Strassen und Leitungen bleiben frei ----------
  const EDGE = { command_center: 12.2, planet_core_nexus: 10.8, geothermal_nexus: 11.5, radar_array: 7, metal_storage: [9.95, 8.95], crystal_storage: [8.1, 7.65], nanofactory: 9.5, terraformer: 11.3, solar_plant: 12.95, fuel_cell_plant: [9.45, 7.95], research_lab: 10.8, shield_generator: 8.95, academy: [8.95, 6.95], barracks: [11, 8.95], defense_factory: [11, 8.95], fuel_storage: [9.95, 8.95], orbital_shipyard: [13.5, 13] };
  const SHUT = { radar_array: [[6.6, -3.8, 2], [-6.6, -3.8, 2], [6, 6, 1.9], [-6, 6, 1.9]], geothermal_nexus: [[.8, -10.5, 2], [-9.6, -4, 2], [9.8, -2, 2], [-6.4, 7.8, 2], [5.6, 9, 2]], defense_factory: [[-2.2, 9, 2.6], [2.2, 9, 2.6]], orbital_shipyard: [[-3, 13, 3], [3, 13, 3], [-3, -13, 3], [3, -13, 3]], academy: [[0, 7, 2.4]],
    metal_storage: [[-11.5, -3, 6], [9.9, -8, 2.8]], crystal_storage: [[-9.5, -5.5, 4]], solar_plant: [[9, -7, 6]], fuel_cell_plant: [[-9, 9, 3.4], [-5, 9, 3.4], [-1, 9, 3.6]], fuel_storage: [[-11.5, 1, 6]] }; // ab hier: Halden, Regale und Laster aus dig.js
  function ways(key) { // Richtungen von Strasse und Leitungen im Gebaeude: [x, z, halbe Breite]
    const [x, z, , , ry] = PLACE[key], c = Math.cos(ry), s = Math.sin(ry), L = [], to = (k, w) => { const a = PLACE[k][0] - x, b = PLACE[k][1] - z, l = Math.hypot(a, b); L.push([(a * c - b * s) / l, (a * s + b * c) / l, w]); };
    if (key !== 'command_center') to('command_center', 2.7); for (const [a, b] of FLOWS) if (a === key) to(b, 1.2); else if (b === key) to(a, 1.2); return L;
  }
  function plinth(k, key, R) {
    const e = EDGE[key], s = k.s, up = key === 'radar_array' ? .4 : 0; if (!e) return; // Radar: am Hang, darum auf der eigenen Platte
    const P = [], W = ways(key), SH = SHUT[key] || [], put = (x, z, w, l) => { const r = Math.hypot(x, z); if (r > R * 1.16 || W.some(([a, b, h]) => a * x + b * z > 0 && Math.abs(a * z - b * x) < h + l / 2) || SH.some(q => Math.hypot(q[0] - x, q[1] - z) < q[2]) || k.foot.some(q => Math.hypot(q[0] - x, q[1] - z) < q[2] + l * .55)) return; P.push([x, z, w, l]); };
    if (Array.isArray(e)) { const [a, b] = e; for (const [u, v, w] of [[a, b, 0], [b, a, X90], [a, b, Math.PI], [b, a, -X90]]) { const n = Math.round(u * 2 / 2.4), l = u * 2 / n; for (let i = 0; i < n; i++) { const q = -u + l * (i + .5); put(q * Math.cos(w) + v * Math.sin(w), v * Math.cos(w) - q * Math.sin(w), w, l); } } }
    else { const n = Math.round(TAU * e / 2.4); for (let i = 0; i < n; i++) { const w = (i + .5) / n * TAU; put(Math.sin(w) * e, Math.cos(w) * e, w, TAU * e / n); } }
    P.forEach(([x, z, w, l], i) => {
      if (s > 3) k.add('blk', G.box(l * .94, up ? .5 : 2.8, .62), x, up ? .3 : -2.4, z, 0, w).add('hull', G.tap(l * .9, .22, .5, .96, .6), x, up + .4, z, 0, w); if (s > 6) k.add('g', G.box(l * .8, .09, .14), x, up + .6, z, 0, w); // Randstein, Leuchtband
      if (s > 9 && i % 4 === 1) { const h = 1.8 + s * .12; k.add('gun', G.tap(.7, h, .5, .55), x, up + .3, z, 0, w).add('g', G.tap(.2, h * .7, .56, .6), x, up + .6, z, 0, w).add(k.cap, G.bev(.62, .22, .56, .12, .05), x, up + h + .3, z, 0, w); }
      else if (i % (s > 2 ? 2 : 4) === 0) { const y = up + (s > 3 ? .5 : -.4), h = s > 3 ? .5 : 1.2; k.add('blk', oct(.13, .2, h, 6), x, y, z).add('g~', oct(.17, .17, .2, 6), x, y + h, z); }
    });
  }

  // ---------- Zuwachs je Gebaeude. Koordinaten im Gebaeude, abgestimmt auf die Grundrisse der Mesh-Pakete; auf Daechern erst ab Schwelle 5 (Stufe 10) ----------
  const both = f => { f(1); f(-1); };
  const LOOK3 = {
    command_center: ['cy', (k, s) => {
      both(q => k.tower(q * 10.4, -.7, 1.1, k.H(4, 18.5))); if (s > 2) both(q => k.tower(q * 2.5, -10.3, 1, k.H(7, 20, 3))); if (s > 4) both(q => both(p => k.spire(q * 3.1, 17.4, p * 3.1, .95, k.H(2.4, 7, 5), 0)));
      if (s > 5) both(q => k.add('gun', G.bev(4.4, 1, 1.7, .3, .12), q * 7.3, 6.4, -.7).add('g', G.box(3.6, .3, 1.78), q * 7.3, 6.8, -.7)); if (s > 7) k.ring(0, 24.6, 0, 7, -.22, { t: .26 }); if (s > 10) k.ring(0, 27, 0, 4.6, .4, { n: 4 }); if (s > 11) k.beam(0, 19, 0, 1.5, 46); if (s > 13) k.ring(0, 17.6, 0, 8.2, .15, { t: .3, n: 8 });
    }],
    metal_mine: ['hot', (k, s) => {
      const h = k.H(7, 21), h2 = k.H(5, 17, 8); k.lattice(-1.1, -12.6, 1.9, h).tank(11.5, .8, 1, k.H(2.6, 8), 0, 'acc'); if (s > 1) k.tank(11.4, -2, 1, k.H(3, 10.5), 0, 'hull'); if (s > 3) k.tank(13.4, -.6, .9, k.H(3, 12.5), 0, 'acc'); // Westrand und zwei Plaetze am Nordrand gehoeren dig.js
      if (s > 4) k.add('acc', G.box(.5, .6, 7), -1.1, h * .8, -11).add('blk', G.bev(1.1, 1, 1.4, .2, .1), -1.1, h * .8 - .9, -8).add('g', G.box(1.14, .2, 1.44), -1.1, h * .8 - .7, -8);
      if (s > 7) k.ring(0, 19, 0, 6.6, .2, { t: .32, bob: .4, n: 8 }); if (s > 8) k.lattice(5, -11.5, 1.7, h2); if (s > 9) k.add('acc', G.box(5.4, .35, .9), 1.95, h2 * .8, -12.05, 0, -.18).add('g', G.box(5.4, .12, .94), 1.95, h2 * .8 + .1, -12.05, 0, -.18); if (s > 11) k.gem(0, 19, 0, 1.6, .8); if (s > 13) k.ring(0, 21.4, 0, 4, -.35, { t: .24, n: 4 });
    }],
    crystal_mine: ['cy', (k, s) => {
      k.grove(11.2, 4.4, k.H(3, 10), 3 + (s >> 2)); if (s > 1) k.grove(-11.4, -4.2, k.H(2.6, 9), 3 + (s >> 2)); k.tower(.1, -11.7, .95, k.H(5, 16)); if (s > 2) k.tower(3.1, -11.5, .85, k.H(4, 12.5, 3)); if (s > 3) k.grove(11.4, -4.2, k.H(3, 7.5), 3); // Suedwestrand: Drohnenplatz aus dig.js
      if (s > 4) k.ring(0, 14.2, 0, 3.3, .5, { n: 5, f: (x, y, z, w, m) => k.shard(x, y - .8, z, .34, 1.9, 0, 0, m) }); if (s > 7) k.gem(0, 19.5, 0, k.H(1.7, 3, 8), .35, 'crys'); if (s > 8) k.ring(0, 19.5, 0, 6, -.25, { n: 6, f: (x, y, z, w, m) => k.shard(x, y - 1.2, z, .5, 2.9, 0, 0, m) }); if (s > 11) k.beam(0, 15.4, 0, 1.3, 40); if (s > 13) k.ring(0, 23, 0, 3.6, .45, { n: 4 });
    }],
    planet_core_nexus: ['mag', (k, s) => {
      [225, 345, 165, 285, 45].slice(0, 2 + Math.min(3, s)).forEach(w => k.claw(w * TAU / 360, 9.1, k.H(4.5, 13), 2.6, 1.5)); if (s > 5) k.ring(0, 15.6, 0, 4.4, .5); if (s > 7) k.ring(0, 16.4, 0, 7.4, -.3, { t: .3, tilt: .2, n: 8 }); if (s > 8) k.ring(0, 18.2, 0, 3.2, -.8, { n: 4 });
      if (s > 9) k.add('g', new T.IcosahedronGeometry(1.5, 1), 0, 16.6, 0, 0, 0, 0, 1, [0, 0, .6, .3]); if (s > 11) k.beam(0, 12, 0, 1.7, 50); if (s > 13) k.ring(0, 21, 0, 5.4, .3, { tilt: -.25, n: 6 });
    }],
    geothermal_nexus: ['lava', (k, s) => {
      [[6.4, -7.9], [-5.7, -8.5], [9.5, 4], [-.4, 10.2]].slice(0, s > 3 ? 4 : s > 1 ? 3 : 2).forEach(([x, z], i) => k.tower(x, z, 1.15, k.H(4, i < 2 ? 17 : 13), 0, { c: 'dark' })); if (s > 4) k.ring(0, 8.3, 0, 4.5, .3, { t: .26 }); if (s > 7) k.ring(0, 12, 0, 5.2, -.25, { t: .3, n: 8 }); if (s > 11) k.beam(0, 9.6, 0, 2, 30); if (s > 13) k.ring(0, 15.4, 0, 6.6, -.2, { t: .3, tilt: .12, n: 8 });
    }],
    radar_array: ['grn', (k, s) => {
      const h = k.H(9, 22), dish = (x, z, y, r, w) => { k.foot.push([x, z, .8]); k.add('conc', oct(.8, 1, 1.7), x, -1.2, z).add('gun', oct(.28, .42, y), x, .3, z).add('blk', G.bev(.9, .8, .9, .2, .08), x, y, z).add('hull', new T.LatheGeometry([[.001, 0], [.5, .08], [.85, .27], [1, .42], [.98, .46], [.84, .33], [.5, .15], [.001, .07]].map(p => new T.Vector2(p[0] * r, p[1] * r)), 14).rotateX(1), x, y + .7, z, 0, w).add('g~', new T.OctahedronGeometry(.18).translate(0, r * .7, 0).rotateX(1), x, y + .7, z, 0, w); };
      k.lattice(0, -8.1, 1.7, h, 'hull'); dish(8, .2, k.H(3, 8), k.H(1, 1.6), 1); if (s > 1) dish(-8, -.4, k.H(3, 7), k.H(1, 1.5), -1); if (s > 3) dish(2.8, 6.8, k.H(2, 5), 1.2, .5); if (s > 4) both(q => k.add('blk', G.bev(1.5, k.H(2.5, 5, 5), .5, .2, .08), q * 1.2, h * .56, -8.1, 0, q * -.3).add('g', G.box(1.1, k.H(2, 4.4, 5), .1), q * 1.2 , h * .56 + .3, -7.82, 0, q * -.3));
      if (s > 7) k.ring(0, 18, 0, 6.2, .35, { t: .22, n: 8 }); if (s > 11) k.dome(0, .4, 0, 8.7, 1.8); if (s > 13) k.ring(0, 20.4, 0, 4, -.5, { n: 4 }).gem(0, 20.4, 0, 1.4, .6);
    }],
    metal_storage: ['hot', (k, s) => {
      const h = k.H(6, 9.5); k.tower(-9.4, -9.5, .95, k.H(4, 14.5)).tower(5.2, -9.9, .95, k.H(4, 12.5)); if (s > 1) { both(q => { k.foot.push([q * 8.9, 8.1, .9]); k.add('blk', G.bev(1.5, .8, 1.7, .3, .1), q * 8.9, 0, 8.1).add('acc', G.tap(.9, h, 1.1, .7), q * 8.9, .5, 8.1).add('g', G.tap(.96, h * .5, .24, .7), q * 8.9, 1.4, 8.1); }); k.add('acc', G.bev(19, .9, 1.1, .3, .12), 0, h + .3, 8.1).add('blk', G.box(17, .2, 1.2), 0, h + .2, 8.1).add('blk', G.bev(1.8, .9, 1.7, .3, .1), 2.6, h - .5, 8.1).add('met', G.box(.1, 1.6, .1), 2.6, h - 2, 8.1).add('acc', G.bev(1.6, .5, .9, .2, .08), 2.6, h - 2.4, 8.1); }
      const t = k.H(3.4, 8, 5), d = 6.2 + t + .9; if (s > 4) [-4.6, 4.6, 0].slice(0, s > 5 ? 3 : 2).forEach(x => k.tank(x, -4.2, 1.6, t, 6.2, 'hull'));
      if (s > 7) k.add('gun', G.bev(12.8, .8, 4, .8, .14), 0, d, -4.2).add('g', G.box(12, .16, 4.06), 0, d + .3, -4.2).tower(0, -4.2, 1.15, k.H(2.6, 6, 8), d + .7); if (s > 9) both(q => k.tank(q * 4.4, -4.2, 1.1, k.H(1.8, 3.4, 10), d + .6, 'acc')); if (s > 11) k.ring(0, d + 4.6, -4.2, 3, .35, { n: 4 }); if (s > 13) k.ring(0, d + 6.4, -4.2, 5, -.2, { t: .28, n: 8, f: (x, y, z, w, m, i) => k.add(i % 2 ? 'g' : 'acc', G.bev(.9, .6, 1.5, .2, .08), x, y - .3, z, 0, -w, 0, 1, m) });
    }],
    crystal_storage: ['cy', (k, s) => {
      k.add('blk', oct(1.7, 2, 1.1), 0, 0, .4, 0, P8).add('g', oct(1.5, 1.5, .12), 0, 1.1, .4, 0, P8).shard(0, .9, .4, 1.25, k.H(4.5, 17)); if (s > 1) k.tower(7.4, -7, .8, k.H(4, 14)); if (s > 2) k.grove(-6.6, 6.3, k.H(2.6, 7), 3 + (s >> 3)); if (s > 5) for (let i = 0; i < 3; i++) k.shard(Math.cos(i * 2.1 + .5) * 1.1, .9, .4 + Math.sin(i * 2.1 + .5) * 1.1, .5, k.H(4, 9), Math.sin(i * 2.1 + .5) * .1, -Math.cos(i * 2.1 + .5) * .1);
      if (s > 4) k.ring(0, 11.8, .4, 2.9, .5, { n: 4 }); if (s > 7) k.ring(0, 13.8, .4, 5, -.25, { n: 8, f: (x, y, z, w, m) => k.shard(x, y - 1, z, .42, 2.4, 0, 0, m) }); if (s > 10) k.ring(0, 17, .4, 3.6, .3, { n: 6, f: (x, y, z, w, m) => k.shard(x, y - .9, z, .34, 2, 0, 0, m) }); if (s > 13) k.beam(0, 14, .4, 1.4, 40);
    }],
    nanofactory: ['mag', (k, s) => {
      const bit = (n, y, r, v) => { for (let i = 0; i < n; i++) { const w = i / n * TAU, a = .5 + .5 * hash(i, 3); k.add(i % 3 ? 'met' : 'g', G.bev(a, a, a, .1, .06), Math.cos(w) * r, y + (hash(i, 8) - .5) * 1.4, Math.sin(w) * r, 0, w, 0, 1, [0, 0, v, .35]); } };
      [0, 65, 245, 188, 115, 295].slice(0, 2 + Math.min(4, s)).forEach(w => k.claw(w * TAU / 360, 8, k.H(4.5, 14.5), 2.4, 1.3)); if (s > 4) bit(6 + s, 12.2, 3.4, .5); if (s > 7) k.ring(0, 14.6, 0, 4.4, -.4); if (s > 8) bit(14, 16.4, 2.6, -.7); if (s > 11) k.dome(0, 13.4, 0, 5.6, 1, 1); if (s > 13) { bit(10, 18.6, 1.6, .9); k.ring(0, 13.4, 0, 6.6, .25, { t: .26, n: 6 }); }
    }],
    terraformer: ['grn', (k, s) => {
      const b = k.H(1.1, 1.6), h = k.H(4, 13, 5); [90, 270, 330, 30, 210].slice(0, 1 + s).forEach((w, j) => { const x = Math.cos(w * TAU / 360) * 9.2, z = Math.sin(w * TAU / 360) * 9.2; k.foot.push([x, z, b]); k.add('blk', oct(b * 1.1, b * 1.2, .7), x, .5, z, 0, P8).add('g', G.cyl(b * 1.03, b * 1.03, .14, 12), x, 1.2, z).dome(x, 1.3, z, b, 1.1); for (let i = 0; i < 5; i++) k.add('leaf', G.cone(.34 * b, (.6 + hash(i, j) * .7) * b, 5), x + Math.cos(i * 1.3) * b * .5 * (i > 0), 1.3, z + Math.sin(i * 1.3) * b * .5 * (i > 0)); });
      if (s > 4) k.tower(0, 0, 1, h, 6.7); if (s > 5) for (let i = 0; i < (s > 9 ? 3 : 2); i++) k.add('hull', oct(2.6 - i * .5, 1.2, .5), 0, 6.7 + h * (.38 + i * .22), 0, 0, P8).add('g', tor(2.55 - i * .5, .1, 16), 0, 7.25 + h * (.38 + i * .22), 0); if (s > 7) k.ring(0, 12.4, 0, 5.6, .3, { t: .24 }); if (s > 10) k.ring(0, 15.4, 0, 7.4, -.18, { t: .28, n: 8 }); if (s > 11) k.dome(0, .8, 0, 10.6, 1.25).beam(0, 7.4 + h, 0, 1.2, 36);
    }],
    solar_plant: ['amb', (k, s) => {
      const leaf = (x, z, h, r) => { k.foot.push([x, z, 1]); k.add('conc', oct(.95, 1.15, .9), x, -.4, z).add('gun', oct(.26, .5, h), x, .4, z).add('blk', G.bev(.9, .9, .9, .2, .08), x, h, z); const T1 = .6, p = (c, g) => k.add(c, g.rotateX(T1), x, h + .8, z); p(k.cap, G.cyl(r * .34, r * .2, .3, 10)); p('g', G.cyl(r * .24, r * .24, .16, 10).translate(0, .25, 0)); for (let i = 0; i < 8; i++) { const at = g => g.rotateZ(.28).translate(r * .34, .1, 0).rotateY(i * TAU / 8); p('sol', at(G.tap(r * .72, .1, r * .42, 1, 1).translate(r * .36, 0, 0))); p('met', at(G.box(r * .74, .06, .1).translate(r * .36, .1, 0))); } };
      [[6.6, 7.2], [-9, -9.6], [-3.4, 10.6], [-2, -10.6], [-12.3, 0]].slice(0, 1 + Math.min(4, s)).forEach(([x, z], i) => leaf(x, z, k.H(3.6, i < 2 ? 12 : 9), k.H(1.7, 3))); if (s > 4) k.ring(10.5, 15.2, 0, 2.6, .5, { n: 4 });
      if (s > 7) for (let i = 0; i < (s > 9 ? 7 : 4); i++) { const w = i * TAU / 6, r = i ? 3.7 : 0, m = [-3, 0, .1, .5], x = -3 + Math.cos(w) * r, z = Math.sin(w) * r; k.add('hull', oct(2.05, 2.05, .3, 6), x, 17, z, 0, 0, 0, 1, m).add('sol', oct(1.8, 1.8, .12, 6), x, 17.28, z, 0, 0, 0, 1, m).add('g', oct(1.5, 1.2, .16, 6), x, 16.86, z, 0, 0, 0, 1, m); } if (s > 11) k.beam(10.5, 13.6, 0, 1.4, 44); if (s > 13) k.ring(-3, 17.1, 0, 6.6, -.15, { t: .3, n: 8 });
    }],
    fuel_cell_plant: ['amb', (k, s) => {
      k.tank(-5.6, -9.4, 1.1, k.H(5, 17), 0, 'ylw'); if (s > 1) k.tank(-1.4, -9.5, 1.1, k.H(5, 14.5), 0, 'ylw'); if (s > 3) k.tank(2.8, -9.5, 1.1, k.H(5, 18.5), 0, 'ylw'); if (s > 2) k.tank(7.4, 8.8, 1, k.H(2, 6)); if (s > 4) k.tank(10.9, 5.6, 1, k.H(2, 8)); if (s > 5) k.tank(10.9, 2.9, 1, k.H(2, 6.5));
      const x = -3.8, z = -2; if (s > 4) k.add('blk', oct(2.7, 3, 3, 12), x, 5.6, z).add('hull', tor(2.5, .8, 20, 6), x, 9.3, z).add('g', tor(2.5, .84, 20).scale(1, .22, 1), x, 9.3, z).add('gun', oct(1, 1.5, 2.6, 12), x, 8.4, z); if (s > 5) for (let i = 0; i < 6; i++) k.add('blk', G.bev(2, 2, .5, .2, .08), x + Math.cos(i * TAU / 6) * 2.5, 8.3, z + Math.sin(i * TAU / 6) * 2.5, 0, -i * TAU / 6);
      for (const [n, y, r] of [[7, 12.2, 2], [9, 14.6, 1.6]]) if (s > n) k.add('gun', oct(.9, 1.2, 2.4, 12), x, y - 1.4, z).add('hull', tor(r, .62, 18, 6), x, y, z).add('g', tor(r, .66, 18).scale(1, .22, 1), x, y, z); if (s > 8) k.ring(x, 9.3, z, 4, .7, { n: 4 }); if (s > 11) k.beam(x, 14.8, z, 1, 30); if (s > 13) k.ring(x, 17, z, 3, .8, { n: 4 });
    }],
    research_lab: ['cy', (k, s) => {
      const coil = (x, z, h) => { k.foot.push([x, z, 1]); k.tip.push([x, h + 1.5, z]); k.add('blk', oct(.95, 1.15, .9), x, .3, z, 0, P8).add('gun', oct(.3, .5, h), x, 1, z); for (let i = 0; i < 3 + (s >> 2); i++) k.add(i % 2 ? 'met' : 'blk', oct(.85 - i * .07, .85 - i * .07, .2), x, 1.6 + i * h / (4 + (s >> 2)), z, 0, P8); k.add('g~', new T.IcosahedronGeometry(.62, 1), x, h + 1.5, z); };
      both(q => k.tower(q * 3.5, -9, .9, k.H(4.5, 18))); if (s > 1) coil(-5.2, 7.7, k.H(2.4, 7)); if (s > 2) coil(6.3, 7.3, k.H(2.4, 8)); if (s > 4) both(q => both(p => k.spire(q * 2.9, 10.6, p * 2.9, .75, k.H(2, 6.4, 5))));
      if (s > 7) k.ring(0, 14.4, 0, 6, .3, { t: .22 }); if (s > 8) k.ring(0, 14.4, 0, 6.9, -.35, { t: .16, tilt: .5, n: 3 }); if (s > 10) k.ring(0, 14.4, 0, 7.8, .28, { t: .16, tilt: -.42, n: 3 }); if (s > 11) k.dome(0, 13.4, 0, 3, 1, 1); if (s > 13) k.beam(0, 16, 0, 1.1, 40);
    }],
    shield_generator: ['cy', (k, s) => {
      const h = k.H(3.4, 13); [48, 228, 349, 105, 289, 167].slice(0, 2 + Math.min(4, s)).forEach(w => { const x = Math.cos(w * TAU / 360) * 7.3, z = Math.sin(w * TAU / 360) * 7.3; k.spire(x, .01, z, 1.15, h, -w * TAU / 360); k.tip.push([x, h + 1.6, z]); k.foot.push([x, z, 1.2]); if (s > 5) k.gem(x, h + 2.6, z, .55, 1); });
      if (s > 4) k.ring(0, 11.6, 0, 4.4, .5); if (s > 9) k.dome(0, .6, 0, 8.7, 1.75); if (s > 10) k.ring(0, 17.4, 0, 4.4, .3, { t: .28, n: 8 }); if (s > 11) k.beam(0, 10, 0, 1.6, 40); if (s > 13) k.gem(0, 18.6, 0, 1.6, .5);
    }],
    academy: ['mag', (k, s) => {
      const z = -2.2; k.tower(2.8, -8, .95, k.H(4.5, 17)); if (s > 1) k.tower(-1.4, -8, .85, k.H(4, 13.5)); if (s > 3) k.tower(6.9, -7.8, .85, k.H(4, 11)); if (s > 2) both(q => { k.spire(q * 3.9, .01, 7.9, .9, k.H(2, 5.4)); k.foot.push([q * 3.9, 7.9, .9]); if (s > 5) k.gem(q * 3.9, k.H(2, 5.4) + 2.4, 7.9, .55, .9); });
      if (s > 4) k.ring(0, 16.8, z, 2.8, .5, { n: 6, f: (x, y, q, w, m) => k.add('g', G.bev(.16, 1.3, .8, .04, .03), x, y - .6, q, 0, -w, 0, 1, m) }); if (s > 7) k.ring(0, 18.2, z, 4.4, -.25, { n: 10, f: (x, y, q, w, m, i) => k.add(i % 2 ? 'hull' : 'g', G.bev(.2, 1.7, 1, .05, .04), x, y - .8, q, 0, -w, 0, 1, m) }); if (s > 9) k.gem(0, 19.6, z, 1.5, .4); if (s > 11) k.dome(0, 13.4, z, 3.1, 1, 1); if (s > 13) k.ring(0, 21.6, z, 2.8, .4, { n: 6, f: (x, y, q, w, m) => k.add('g', G.bev(.16, 1.3, .8, .04, .03), x, y - .6, q, 0, -w, 0, 1, m) });
    }],
    barracks: ['amb', (k, s) => {
      const h = k.H(3.6, 9.5), H = k.H(3.4, 9.5, 5); both(q => k.tower(q * 10.3, 8.3, .72, h)); if (s > 1) both(q => k.tower(q * 4.3, -9.8, 1, k.H(5, 14.5)));
      if (s > 4) { k.tower(0, -5, 1.4, H, 7.4); both(q => k.add('blk', G.box(.14, 1, 1.5), q * 1.9, 8.2 + H * .6, -5).add('g', G.tap(.1, H * .5, 1.1, 1, 1), q * 1.95, 8.2 + H * .12, -5)); } if (s > 6) both(q => k.add('blk', oct(1.1, 1.3, .9), q * 6.2, 5, -3.2, 0, P8).add('gun', G.bev(1.4, .9, 1.7, .3, .1), q * 6.2, 5.9, -3.2).add('met', G.cyl(.13, .17, 2.4, 8), q * 6.2 - .3, 6.4, -2.6, X90 - .2).add('met', G.cyl(.13, .17, 2.4, 8), q * 6.2 + .3, 6.4, -2.6, X90 - .2).add('g', G.box(1, .14, 1.74), q * 6.2, 6.5, -3.2));
      if (s > 7) both(q => k.tower(q * 3.3, -5, .85, H * .62, 7.4)); if (s > 9) both(q => k.add('gun', G.bev(2, .8, 1.2, .2, .1), q * 2, 7.6 + H * .4, -5)); if (s > 11) { both(q => k.beam(q * 10.3, h + 1.4, 8.3, .7, 26)); k.gem(0, H + 13.6, -5, 1.2, .6); } if (s > 13) k.ring(0, H + 13.6, -5, 2.6, .4, { n: 6 });
    }],
    defense_factory: ['red', (k, s) => {
      const L = k.H(4, 6.6, 5), m = [0, -3.6, .16, 0]; both(q => k.rocket(q * 4.4, -10, .85, k.H(4.5, 12))); if (s > 1) both(q => { k.tower(q * 10.2, 7.6, .75, k.H(2.4, 8), 0, { mast: 0 }); const y = k.H(2.4, 8) + 1.6; k.add('blk', G.bev(1.5, .9, 1.7, .3, .1), q * 10.2, y, 7.6).add('met', G.cyl(.12, .16, 2.2, 8), q * 10.2 - .32, y + .5, 8.2, X90 - .3).add('met', G.cyl(.12, .16, 2.2, 8), q * 10.2 + .32, y + .5, 8.2, X90 - .3); });
      if (s > 4) { k.add('blk', oct(2.1, 2.6, 2.8), 0, 8.2, -3.6, 0, P8).add('g', oct(2, 2, .16), 0, 11, -3.6, 0, P8).add('gun', G.bev(3.2, 1.9, 4, .7, .16), 0, 11.2, -3.6, 0, 0, 0, 1, m).add('hull', G.tap(2.6, .9, 3, .7), 0, 13, -3.8, 0, 0, 0, 1, m); both(q => k.add('blk', oct(.42, .5, L, 8), q * .85, 12.3, -2, X90 - .12, 0, 0, 1, m).add('met', oct(.52, .52, .8, 8), q * .85, 12.3 + L * .11, -2 + L * .92, X90 - .12, 0, 0, 1, m).add('g', oct(.54, .54, .16, 8), q * .85, 12.3 + L * .05, -2 + L * .45, X90 - .12, 0, 0, 1, m)); }
      if (s > 5) both(q => k.add('blk', G.bev(2.2, 1.5, 2.2, .4, .1), q * 5, 7.6, -3.6).add('g~', G.box(1.5, .1, 1.5), q * 5, 9.1, -3.6)); if (s > 7) both(q => { k.add('gun', G.bev(1.6, 2.4, 2.6, .3, .1), q * 5, 9.2, -3.6); for (let i = 0; i < 4; i++) k.add('g', G.box(.44, .44, .1), q * 5 + (i % 2 ? .36 : -.36), 9.8 + (i >> 1) * .8, -2.34); }); if (s > 9) k.add('hull', oct(.9, 1.2, 1.4), 0, 13.6, -4, 0, 0, 0, 1, m).add('red~', new T.OctahedronGeometry(.5), 0, 15.5, -4, 0, 0, 0, 1, m); if (s > 11) k.ring(0, 17.4, -3.6, 5, -.3, { t: .28, n: 4 }); if (s > 13) k.ring(0, 17.4, -3.6, 3.2, .5, { n: 4 }).gem(0, 17.4, -3.6, 1.2, .6);
    }],
    fuel_storage: ['amb', (k, s) => {
      k.tank(.8, -9.9, 1.1, k.H(5, 15.5), 0, 'ylw'); if (s > 1) k.tank(4, -9.9, 1.1, k.H(5, 13), 0, 'ylw'); if (s > 2) k.tank(-9.2, 8.5, .8, k.H(2, 8), 0, 'ylw'); const r = k.H(1.3, 2, 5), y = 7 + r;
      if (s > 4) [-4.5, 4.5, 0].slice(0, s > 5 ? 3 : 2).forEach(x => { k.add('blk', oct(r * .8, r * 1.05, 2.4), x, 6, -3.6, 0, P8).add('ylw', new T.SphereGeometry(r, 14, 10), x, y + .4, -3.6).add('g', tor(r * 1.01, .09, 16), x, y + .4, -3.6).add('blk', tor(r * .8, .1, 14), x, y + .4 + r * .62, -3.6).add(k.cap, G.cyl(.3, .4, .7, 8), x, y + r + .2, -3.6); }); if (s > 6) k.add('met', G.tube([[-4.5, y + r + .7, -3.6], [-2.2, y + r + 1.6, -3.6], [0, y + r + .7, -3.6], [2.2, y + r + 1.6, -3.6], [4.5, y + r + .7, -3.6]], .2, 14, 6));
      const ball = (x, y) => k.add('blk', oct(r * .7, r * .9, r * .9), x, y - r * 1.5, -3.6, 0, P8).add('ylw', new T.SphereGeometry(r * .9, 14, 10), x, y, -3.6).add('g', tor(r * .91, .09, 16), x, y, -3.6); // Kugeln zur Pyramide
      if (s > 7) both(q => ball(q * 2.3, y + r * 1.9)); if (s > 9) ball(0, y + r * 3.7); if (s > 10) k.mast(0, y + r * 4.5, -3.6, 3); if (s > 11) k.ring(0, y + r * 1.9, -3.6, 5.6, .25, { t: .28, n: 8 }); if (s > 13) k.ring(0, y + r * 3.7, -3.6, 3.4, -.4, { n: 4 });
    }],
    orbital_shipyard: ['cy', (k, s) => {
      const h = k.H(5, 16.5), h2 = k.H(4.5, 13); k.rocket(15.2, 4.2, 1.35, h); if (s > 2) k.lattice(15.3, 7.9, 1.6, h + 1); if (s > 3) k.rocket(-15.2, 9.2, 1.2, h2); if (s > 5) k.lattice(-15.2, 12.5, 1.5, h2 + 1); if (s > 2) k.add('acc', G.bev(.6, .5, 2.6, .12, .06), 15.25, h * .7, 6.2); if (s > 5) k.add('acc', G.bev(.6, .5, 2.2, .12, .06), -15.2, h2 * .7, 11);
      if (s > 1) for (let i = 0; i < 6; i++) both(q => k.add('g~', oct(.2, .3, .3, 6), q * 5.4, .6, -11 + i * 4.4)); if (s > 4) both(q => k.tower(q * 7.4, 3.6, .85, k.H(2.4, 6, 5), 14.2).tower(q * 7.4, -6, .85, k.H(2, 5, 5), 14.2)); if (s > 6) both(q => k.add('acc', G.bev(.5, .6, 7.4, .15, .08), q * 7.4, 14.2 + k.H(2.4, 6, 5) * .5, -1.2));
      if (s > 7) both(q => k.ring(q * 10.5, 16.6, -10.5, 2.5, q * .5, { n: 4 })); if (s > 11) both(q => k.beam(q * 10.5, 17.6, -10.5, .8, 46)); if (s > 13) both(q => k.ring(q * 10.5, 12.6, -10.5, 2.5, q * -.4, { n: 4 }));
    }],
  };

  // ---------- Module: jede Stufe setzt eines auf Dach oder Plattform. Sind alle Plaetze belegt, wird aufgestockt, danach vergoldet ----------
  // Freie, ebene Flaechen je Gebaeude, gemessen an den fertigen Meshes: x,y,z,Radius. Gruben, Fahrwege, Leitungen und Anbauten sind ausgespart
  const ROOF = {
    command_center: '-2,15.5,-1.25,.75 -2.5,15.51,1.25,.75 2.5,15.51,1.25,.75 2.25,15.5,-1.5,.5 1.25,15.6,-1.25,.5 .75,15.7,1.25,.5 3,1.6,5.5,1.25 -2.5,1.6,5.5,1.25 -1.25,1.6,-5.75,1.25 1.75,1.6,-6,1.25 .5,1.6,5.75,1 -9,.7,3.5,1 -4,.7,8.75,1 3.75,.7,8.75,1 -4.5,1.6,4.75,.75 0,1.6,-3.5,.75 -4.5,.7,-9,.75 4.25,.7,-9,.75 8.75,.7,4.5,.75 -1.5,2.12,-8,.5 -.25,2.11,-8,.5 .75,2.11,8,.5 -6.75,2.1,4.75,.5 6.75,2.1,4.75,.5 -1.5,2.08,8,.5 4.75,2.08,6.75,.5 -4.75,2.07,6.75,.5 -8.25,2.06,.75,.5 4.75,1.6,4.75,.5 1,1.6,3.75,.5',
    metal_mine: '-9.25,14.8,-7.25,.5 -8,14.86,-7.25,.5 -7.75,2.4,6.25,.75 9.5,4.2,-7.25,.5',
    crystal_mine: '-8.25,8.56,-.25,.5 8.25,8.56,-.25,.5 4.75,2.89,8.5,.5 6.75,.7,6,.5 -6.25,.7,6.5,.5',
    planet_core_nexus: '0,6.8,0,.75 -1,1.4,-7.5,.5 -7.5,1.4,-1,.5 -9.5,.85,.25,.5 .25,.85,-9.5,.5',
    geothermal_nexus: '0,9.4,0,1 1.25,.8,-7.75,.5 7.75,.8,1.25,.5',
    radar_array: '3,.6,-5,1.5 -2.75,.6,-5,1.5 5.75,.6,.25,1.25 -5.75,.6,-.5,1.25 -.75,6.52,5.75,.5 .75,6.52,5.75,.5 .25,.6,-5.25,1 2.25,3.02,-2.5,.5 -.25,2.99,-3.25,.5 6.25,.6,2.5,.75 4.75,.6,-1.75,.75 -4,.6,-3.25,.5 4,.6,-3,.5 -4.5,.6,-2.25,.5 -6.75,.6,1,.5',
    metal_storage: '4.25,6.46,-.75,1 -3,.39,3,1.5 .5,6.35,-.25,.75 -2.5,6.56,-.5,.5 -5,6.45,-1,.5 -3.5,6.45,-.25,.5 5.75,6.43,-1.5,.5 2.75,6.43,-.25,.5 -1.5,6.35,-.25,.5 5.75,6.35,0,.5 -8.25,.39,6,.75 8.25,.38,-1.25,.75 8,.37,-3.25,.75 -5,.37,1.75,.75 7.75,.39,-5,.5 -1.5,.39,1.5,.5 -.75,.39,4,.5 -6.75,.39,1.5,.5 -6.75,.39,3.25,.5 -5,.37,3.5,.5',
    crystal_storage: '6.25,.44,-5,1 -6,.43,3.75,1 -3,.44,2,.75 -2.75,.44,-.5,.75 -4,1.4,3.5,.5 -4,1.4,5.25,.5 5.25,.44,-6.25,.5 6.75,.44,-1.75,.5 6.75,.44,-3,.5 2.5,.43,-5.5,.5 -2.5,.43,-5.5,.5 -6.75,.43,-1.75,.5',
    nanofactory: '-.25,9.63,0,.75 6.5,.6,-2.5,1.5 -7,.6,-3.5,1 0,.6,6.75,1 -5.5,4.12,5.25,.5 5.25,4.12,5.5,.5 -4.25,3.9,-.75,.5 -4.25,3.9,.5,.5 -3.25,3.85,-2.5,.5 2.75,3.85,3,.5 -5.5,.6,-2.5,.75 5.75,.6,1.25,.75 7.5,.6,2,.75',
    terraformer: '3,.6,-8.75,1 -6.5,.6,-7,1 8,.6,-1.75,1 5.25,.6,6,1 -6.25,.6,6.25,1 -2.5,.6,7.75,1 -3,.6,-9.25,.75 -2.5,.6,-7.75,.75 6.5,.6,-7,.75 -5,.6,-6,.75 5,.6,-6,.75 -9.5,.6,-2.5,.75 7.75,.6,1.5,.75 9.25,.6,2,.75 6.75,.6,7,.75 2,.6,7.5,.75 2.75,.6,9,.75 -1.25,1.82,-4.75,.5 1.25,1.82,-4.75,.5 3.5,1.82,-.75,.5 3.5,1.82,.75,.5 4.75,1.82,1.25,.5 -1.25,1.82,4.75,.5 1.25,1.82,4.75,.5 1.75,.6,-7.5,.5 2.75,.6,-7,.5 9.5,.6,-2.5,.5 -8,.6,-2.25,.5 -3.75,.6,9,.5 -2.5,.6,9.5,.5',
    solar_plant: '-3.5,2.48,.25,1.5 1.5,2.48,-5.5,1.5 -3.5,2.48,-5.5,1.5 -10,2.48,-5.25,1 -8.5,2.48,-.75,1 -7.75,2.48,-5.75,.75 -8,2.48,1,.75 -5.5,2.48,-6.75,.5 -.5,2.48,-6.75,.5 -5.5,2.48,-5,.5 -.5,2.48,-5,.5 -8.5,2.48,-4.5,.5 -5.5,2.48,-1.25,.5 -.5,2.48,-1.25,.5 -5.5,2.48,.75,.5',
    fuel_cell_plant: '-6.75,.44,2,1 7.5,.43,-6,1 -2.5,.43,2.25,1 -.25,4.59,-4.5,.5 0,4.49,-3.5,.5 -1.25,4.49,-5,.5 -6.5,4.47,-5,.5 -4.75,.44,2,.75 1.25,.44,-6,.75 7.75,.44,4,.75 8,.44,6.5,.5 7.5,.44,5.5,.5 7.5,.43,2.5,.5 -1.25,.43,-6.25,.5 0,.43,-6.5,.5 -7,.43,-6.5,.5 -5.75,.43,-6.5,.5 -2.75,.43,-6.5,.5 -4,.43,-6.5,.5 4.5,.42,-6.25,.5',
    research_lab: '-.5,11,-3,.75 1.25,11.01,-2.75,.75 -1.75,11.08,-1.75,.75 2,11.1,-1.25,.75 -3,11,-.5,.75 3,11.01,0,.75 -2.5,11.05,1,.75 2,11.1,1.25,.75 -1.25,11.07,2.25,.75 .5,11.07,2.5,.75 -1.25,.6,-7.5,1.5 1.75,.6,-6.75,1.5 -4.5,.6,-6.5,1.5 -5.5,.6,5,1.5 3.75,.6,5,1.5 -2.5,.6,7.75,1.5 5.25,5.78,-2.5,.75 -5.25,5.78,-2.5,.75 4.5,.6,-7,1 -2.75,.6,4.75,1 3.75,.6,7.75,1 -8.25,3.58,3.25,.5 8,3.58,3.25,.5 -2.5,.6,-5.25,.75 -.75,.6,-5.25,.75 3.5,.6,-5.25,.75 8.25,.6,-2.75,.75 8.25,.6,-1,.75 6,.6,4.25,.75 6.25,1.4,-6,.5',
    shield_generator: '-3.5,.7,6,1 3.75,.7,-5.5,1 3,.7,6.5,.75 6,.7,3.75,.75 -6.25,.7,3.5,.75 7,.7,.5,.75 5.75,.7,-2.75,.75 -2.75,.7,-5.75,.75 .5,.7,-6.5,.75 0,.7,7.5,.5 -.25,.7,6.5,.5',
    academy: '5.25,.53,-5,1.5 2,.53,-5.25,1.25 7,.53,5,1.25 3,.54,1.5,1 4.5,.54,-.25,1 -4.5,.54,5.5,1 4.5,.54,5.5,1 -7.5,.5,4.25,1 0,.54,1.5,.75 0,.53,-5.75,.75 -7.75,.53,.25,.75 7.5,.53,-5.75,.75 7.5,.53,-4,.75 7.75,.52,1,.75 -8,.55,1.75,.5 1.5,.54,2,.5 -3,.54,6,.5 2.75,.54,5.75,.5 -6.25,.53,0,.5 8,.53,3,.5 6.25,.52,0,.5 -6,.5,6,.5 -7.25,.5,6,.5',
    barracks: '-.25,.42,6.5,1.5 .75,.42,1.75,1.25 8.75,.42,-.75,1.25 7.75,4.5,-4.5,.75 -7.5,4.4,-5.75,.75 5.25,4.4,-5,.75 8.75,.44,6.75,1 -8.75,.43,1.5,1 -8.75,.42,6.75,1 8.75,.42,3.25,1 -.5,.42,3.75,1 -5.25,4.62,-6,.5 8,4.52,-3,.5 -5,4.51,-4.75,.5 7.25,4.5,-6,.5 -8,4.49,-4.25,.5 -8,4.49,-3,.5 -2.5,.43,7,.75 -2.25,.43,5.25,.75 -8.75,.43,3.5,.75 -2.25,.44,-7.5,.5 -1,.44,-7.5,.5 .25,.44,-7.5,.5 -5.75,.44,-7.5,.5 -4.5,.44,-7.5,.5 7.25,.44,7.25,.5 3.75,.44,-7.5,.5 2.5,.44,-7.5,.5 1.25,.44,0,.5 9.5,.44,-4.25,.5',
    defense_factory: '2.5,8.3,-1.5,.75 3.5,8.27,-5.5,.75 -3.75,8.25,-5.5,.75 3.5,.43,1.5,1.5 3,8.27,-4.25,.5 -3,8.26,-1.25,.5 -4.25,8.26,-1.25,.5 -3,8.26,-3.75,.5 3,8.2,-3,.5 4.25,8.2,-1.25,.5 -8.25,3.9,-3.75,.75 8,3.9,-3.75,.75 9,.43,2.5,1 0,.42,4.5,1 -7.75,3.9,-2.5,.5 8.5,3.9,-2.5,.5 5.25,.44,6.5,.75 6.75,.44,.5,.75 8.5,.43,6.75,.75 -5.25,.43,7.25,.75 4.25,.43,3.75,.75 1.25,.42,2.25,.75 -8.75,.42,6.5,.75 7,2.49,4.5,.5 2.75,.43,3.5,.5 7.5,.43,2,.5 9.5,.43,4,.5 9.5,.43,5.25,.5 0,.43,6.75,.5 -1.25,.43,-7.5,.5',
    fuel_storage: '4,5.92,-6.5,.5 0,5.85,-6.5,.5 -5,5.84,-6.5,.5 8,.39,7.25,.75 8,.39,4.75,.75 -8.25,.38,-7.25,.75 -8.25,.37,7,.75 -4,1.64,1,.5 8.5,.39,-1,.5',
    orbital_shipyard: '10.75,3.81,-1,1.25 -10.75,3.81,-1,1.25 -6.25,14.58,-7.25,.5 -4.75,14.61,-7.25,.5 6,14.58,-7.25,.5 4.25,14.58,-6.25,.5 -5.75,14.58,-5.75,.5 .5,14.56,-5.75,.5 2.25,14.57,-5.75,.5 11.75,.73,6.25,1.25 8.75,.73,6.75,1.25 8.25,.7,11,1.25 12,.74,11.5,1 -8.75,.74,11.5,1 -8.5,.73,-11.5,1 -12,.73,-7.25,1 12,.73,-6.75,1 -12,.73,11.25,1 8.25,.73,-11.5,1 12,.72,2,1 -12,.72,2.25,1' };
  const KIND = [
    (k, x, y, z, u, w) => { const c = Math.cos(w), s = Math.sin(w); k.add('gun', G.bev(1.5 * u, .75 * u, 1.15 * u, .14 * u, .05), x, y, z, 0, w).add('g', G.box(1.1 * u, .22 * u, 1.18 * u), x, y + .32 * u, z, 0, w).add('blk', G.bev(.5 * u, .3 * u, .5 * u, .08 * u, .04), x + c * .35 * u, y + .75 * u, z - s * .35 * u, 0, w).mast(x - c * .4 * u, y + .75 * u, z + s * .4 * u, 1.1 * u); },
    (k, x, y, z, u, w) => { k.add('blk', oct(.85 * u, .95 * u, .3 * u), x, y, z, 0, P8).add('hull', G.cyl(.6 * u, .66 * u, .8 * u, 10), x, y + .3 * u, z).add('g', G.cyl(.68 * u, .68 * u, .12 * u, 10, true), x, y + .7 * u, z).add('blk', G.cyl(.42 * u, .56 * u, .22 * u, 10), x, y + 1.1 * u, z); },
    (k, x, y, z, u, w) => { k.add('gun', oct(.2 * u, .5 * u, .7 * u), x, y, z, 0, P8).add('hull', new T.LatheGeometry([[.001, 0], [.5, .08], [.85, .27], [1, .42], [.98, .46], [.84, .33], [.5, .15], [.001, .07]].map(p => new T.Vector2(p[0] * u * .85, p[1] * u * .85)), 12).rotateX(.8), x, y + .75 * u, z, 0, w).add('g~', new T.OctahedronGeometry(.13 * u).translate(0, .62 * u, 0).rotateX(.8), x, y + .75 * u, z, 0, w); },
    (k, x, y, z, u, w) => { const c = Math.cos(w), s = Math.sin(w); for (const q of [-.4, .4]) k.add('blk', G.box(.18 * u, .35 * u, .8 * u), x + c * q * u, y, z - s * q * u, 0, w); k.add('hull', G.cyl(.42 * u, .42 * u, 1.5 * u, 10).translate(0, -.75 * u, 0).rotateZ(X90), x, y + .62 * u, z, 0, w).add('g', G.cyl(.44 * u, .44 * u, .16 * u, 10, true).translate(0, -.08 * u, 0).rotateZ(X90), x, y + .62 * u, z, 0, w); },
    (k, x, y, z, u, w) => { const c = Math.cos(w), s = Math.sin(w); k.add('blk', G.bev(1.5 * u, .2 * u, 1.1 * u, .1 * u, .04), x, y, z, 0, w); for (const q of [-.48, 0, .48]) k.add('gun', G.bev(.36 * u, .75 * u, .85 * u, .06 * u, .04), x + c * q * u, y + .2 * u, z - s * q * u, 0, w).add('g', G.box(.24 * u, .08 * u, .7 * u), x + c * q * u, y + .95 * u, z - s * q * u, 0, w); }];
  function modules(k, key, level, fresh) { // gibt das neueste Modul einzeln zurueck, wenn es einschweben soll
    const P = ROOF[key].split(' ').map(e => e.split(',').map(Number)), n = P.length, last = level - 2; let top = null;
    for (let i = 0; i < Math.min(n, level - 1); i++) { const [x, y0, z, r] = P[i], u = r * 1.05, runs = Math.floor((last - i) / n), up = Math.min(2, runs), w = (hash(i, n) * 4 | 0) * X90, b = fresh && i === last % n ? top = new Bau(k.acc, k.s, level) : k; // runs: wie oft dieser Platz schon wieder dran war
      for (let j = 0; j < up; j++) b.add(runs - 2 > j ? 'gold' : j ? 'hull' : 'gun', G.bev(1.6 * u, .8 * u, 1.3 * u, .14 * u, .05), x, y0 + j * .92 * u, z, 0, w).add('g', G.box(1.64 * u, .16 * u, 1.05 * u), x, y0 + (j * .92 + .38) * u, z, 0, w).add('blk', G.box(1.5 * u, .12 * u, 1.2 * u), x, y0 + (j * .92 + .8) * u, z, 0, w); KIND[(i + key.length) % 5](b, x, y0 + up * .92 * u, z, u, w); }
    return top;
  }

  // Zuwachs bauen. Ohne Mesh-Paket stehen die einfachen Ersatzgebaeude mit anderem Grundriss da, die wachsen nur ueber BUILD
  function dress(key, level, R, fresh) {
    const d = LOOK3[key], s = stage(level); if (!d || !Mesh.has(key)) return null; const k = new Bau(d[0], s, level); if (s) d[1](k, s); const top = modules(k, key, level, fresh); plinth(k, key, R); const g = k.build(), a = []; g.userData = { vent: k.vent, tip: k.tip };
    if (top) { const e = top.build(); let t = -.5; e.position.y = 14; e.visible = false; g.add(e); a.push([e, (now, dt) => { if (t >= 1.5) return; t += Math.min(dt, .05); const u = Math.max(0, Math.min(1, t / 1.3)); e.visible = t > 0; e.position.y = 14 * (1 - u) ** 3 + (u === 1 ? 0 : .2); }]); } return { g, a };
  }
  return { stage, next, dress };
})();
