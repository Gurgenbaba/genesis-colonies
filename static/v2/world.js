// Die Welt: Kolonie, Orbit und System in einem Renderer, eine Kamera fliegt durch alle drei Ebenen.
const LOOK = { // Boden hell/dunkel, Fels, Horizont, Zenit, Sonne, Mond, Deckschicht, Wetter
  dry: { a: '#b08158', b: '#74503a', rock: '#6a4a3c', hor: '#f0b48c', zen: '#3d5a8c', sun: '#ffe4c4', moon: '#d8a078', dust: '#a87c58', top: .35, wx: 'dust', pl: ['#7a3a1c', '#b8683a', '#e0a468', { atm: '#ffb27a', sea: .3, clouds: .35 }] },
  ice: { ex: .74, a: '#c3d4e0', b: '#7d9db5', rock: '#5c7488', hor: '#b9dcf2', zen: '#2b4f86', sun: '#fff0dc', moon: '#8fb4d8', dust: '#c4d6e2', top: .85, wx: 'snow', pl: ['#2d5f86', '#a9c8dc', '#f2f8fc', { atm: '#a8dcff', sea: .4, clouds: .55 }] },
  jungle: { a: '#4f7040', b: '#2c4630', rock: '#4c4a40', hor: '#a8dcc0', zen: '#1d5563', sun: '#ffeec0', moon: '#7fc4a0', dust: '#465a36', top: .55, wx: 'spore', pl: ['#0f5a5c', '#2f7a44', '#7a9a50', { atm: '#8fffd0', sea: .46, clouds: .6 }] },
  sea: { a: '#cdb98a', b: '#7d8a5c', rock: '#66707a', hor: '#bfe6ff', zen: '#1f5fa8', sun: '#fff2d6', moon: '#a8c8e8', dust: '#bba97c', top: .3, wx: 'spore', water: '#0f6f92', pl: ['#0c4f86', '#3f8a5a', '#c8b484', { atm: '#7fd0ff', sea: .56, clouds: .6 }] },
};
const FOE = { red: ['#3a120c', '#8a2c18', '#d86a3a', { atm: '#ff6a4a', sea: .42, clouds: .3, city: .6 }], hill: ['#22364a', '#4a6a80', '#a8c0cc', { atm: '#ff8fa0', sea: .44, clouds: .4, city: .6 }] };

const softN = g => { g.computeVertexNormals(); const p = g.attributes.position, n = g.attributes.normal, m = new Map(), key = i => Math.round(p.getX(i) * 500) + ',' + Math.round(p.getY(i) * 500) + ',' + Math.round(p.getZ(i) * 500); for (let i = 0; i < p.count; i++) { const k = key(i), v = m.get(k) || [0, 0, 0]; v[0] += n.getX(i); v[1] += n.getY(i); v[2] += n.getZ(i); m.set(k, v); } for (let i = 0; i < p.count; i++) { const v = m.get(key(i)), l = Math.hypot(...v) || 1; n.setXYZ(i, v[0] / l, v[1] / l, v[2] / l); } };

const World = (() => {
  let r, post, W = 1, H = 1, dpr = 1, cb = {}, view = 'colony', land = null, fadeV = 1, fadeTo = 0, day = .1, slow = 0, frameN = 0, sel = null, hov = null, focus = null;
  const cam = new T.PerspectiveCamera(40, 1, .5, 2600), ray = new T.Raycaster(), V = new T.Vector3(), calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
  const SC = {}, CAM = {
    colony: { home: [0, 11, -6, 96, 0, 1.33], min: 34, max: 250, pol: [.9, 1.42], az: .75, pan: [58, 38] },
    orbit: { home: [0, 0, 0, 74, 0, 1.3], min: 44, max: 185, pol: [1, 1.45], az: .6, pan: [22, 8] },
    system: { home: [0, 0, 13, 188, .15, .7], min: 96, max: 400, pol: [.45, 1.3], az: 9, pan: [40, 40] },
    hall: { home: [0, 4, -5, 31, 0, 1.3], min: 9, max: 82, pol: [.95, 1.5], az: .62, pan: [6, 6] },
    ride: { home: [0, 0, 0, 20, 0, 1.3], min: 9, max: 82, pol: [.95, 1.5], az: .6, pan: [0, 0] },
    gate: { home: [0, 0, 0, 60, 0, 1.3], min: 9, max: 82, pol: [.95, 1.5], az: .6, pan: [0, 0] },
  };
  for (const k in CAM) { const h = CAM[k].home; CAM[k].cur = h.slice(); CAM[k].to = h.slice(); }
  const labels = new Map();
  // Hochformat: steiler und etwas weiter weg, sonst stehen alle Gebaeude in einem schmalen Streifen hintereinander und der halbe Schirm ist Himmel
  const WIDE = CAM.colony.home, TALL = [0, 3, -5, 114, 0, 1.17];
  function stand() { const c = CAM.colony, h = cam.aspect < .8 && typeof Halls !== 'undefined' /* die Startseite fuehrt ihre Kamera selbst */ ? TALL : WIDE; if (c.home === h) return; const still = c.to.every((v, i) => v === c.home[i]); c.home = h; if (still) { c.to = h.slice(); if (view !== 'colony') c.cur = h.slice(); } }

  // ---------- Kolonie ----------
  const col = { b: {}, lv: {}, busy: {} };
  const raw = (x, z) => { // Huegel und Berge, auf jedem Planeten gleich
    let h = (fbm(x * .035 + 5, z * .035 + 5, 4) - .47) * 4.4;
    const dx = Math.abs(x) / 1.42, dz = z < 0 ? -z * 1.12 : z * .62, d = Math.sqrt(dx * dx + dz * dz), rim = smooth(48, 104, d + (fbm(x * .02 + 40, z * .02, 3) - .5) * 26);
    h += rim * (13 + ridge(x * .0125 + 3, z * .0125 + 8, 6) * 66) * (z > 10 ? 1 - smooth(10, 70, z) * .86 : 1);
    return z > 52 ? h - smooth(52, 120, z) * 15 : h;
  };
  const hgt = (x, z, h = raw(x, z)) => {
    if (land?.water) { if (z > 58) h -= smooth(61, 69, z + (fbm(x * .05 + 21, z * .05, 2) - .5) * 3) * 9; /* das Ufer liegt vor der vordersten Strasse (z 59) */ if (z < -60) { const w = Math.abs(x - 12) + z * .3 + 18; if (w < 90) h = mix(h, -9, smooth(-60, -82, z) * (w < 14 ? 1 : 1 - smooth(34, 70, w + (fbm(x * .03 + 9, z * .03, 2) - .5) * 40))); } }
    for (const k in PLACE) { const [px, pz, pr, ph] = PLACE[k], q = Math.hypot(x - px, z - pz); if (q < pr * 1.9) h = mix(ph, h, smooth(pr * 1.02, pr * 1.9, q)); const e = PIT[k]; if (e && q < e[0] && Mesh.has(k)) h -= e[1] * smooth(e[0], e[0] - 1.6, q); }
    return h;
  };
  // Strassen: Einbahn-Rundkurse durch den Platz, der auf allen Ausbaustufen frei bleibt (gemessen an den fertigen Meshes, siehe scripts/v2_collisions.py).
  // Alle Wagen eines Kurses fahren gleich schnell im gleichen Abstand, kein Kurs beruehrt einen anderen: Zusammenstoesse sind damit ausgeschlossen.
  const roads = [
    { need: ['command_center'], p: '-0,13.3 -3.2,12.8 -6.2,11.8 -9,10.1 -11.4,8 -13.3,5.5 -14.5,2.5 -14.8,-.7 -14.6,-3.9 -13.7,-7 -12.4,-9.9 -9.7,-11.4 -7.9,-14.1 -5.3,-15.9 -2.2,-16.6 1,-16.6 4.2,-16 7.1,-14.8 9.7,-12.8 11.8,-10.5 13.4,-7.7 13.8,-4.5 13.3,-1.4 13.3,1.8 12.5,4.8 10.8,7.6 8.8,10 6.2,12 3.2,13.1' },
    { need: ['geothermal_nexus'], p: '27,-54.6 28.6,-54 29.1,-52 29,-47 28.8,-42 28.2,-40.2 26.6,-39.8 25.2,-41 24.9,-43 25,-48 25.1,-52.5 25.7,-54' },
    { need: ['fuel_cell_plant', 'fuel_storage'], p: '-38,48.3 -41.2,48.5 -44.5,48.5 -47.7,48.5 -50.9,48.2 -54.1,47.4 -56.9,45.9 -59.4,43.9 -61.7,41.6 -63.9,39.2 -65.6,36.5 -66.6,33.4 -66.9,30.2 -67,27 -66.7,23.7 -65.9,20.6 -64.2,17.9 -61.8,15.7 -58.9,14.4 -56.2,12.6 -54.1,10.2 -53.7,7 -54.2,3.9 -52.3,1.4 -49.9,-.8 -46.7,-.8 -43.5,-1 -40.3,-1.7 -37.1,-1.3 -34,-.6 -31.2,1 -29.1,3.4 -27.6,6.3 -26.9,9.5 -26.4,12.7 -25.8,15.8 -25.2,19 -24.6,22.2 -24,25.4 -23.3,28.6 -22.6,31.7 -21.8,35 -21.7,37.4 -22.6,39 -24.2,40.2 -25.6,41.6 -27.3,43.4 -29.1,44.9 -31.8,46.7 -34.8,47.8' },
    { need: ['metal_storage'], p: '-21,-3.5 -19.3,-3 -18.1,-1.8 -17.6,-.1 -17.6,6.1 -18.1,7.8 -19.3,9 -21,9.5 -21.6,9.5 -23.3,9 -24.5,7.8 -25,6.1 -25,-.1 -24.5,-1.8 -23.3,-3 -21.6,-3.5' },
    { need: ['barracks'], p: '52,50.5 54,51 55.5,52.5 56,54.5 56,55 55.5,57 54,58.5 52,59 45.8,59 39.6,59 33.4,59 27.2,59 21,59 14.8,59 8.6,59 2.4,59 -3.8,59 -10,59 -12,58.5 -13.5,57 -14,55 -14,54.5 -13.5,52.5 -12,51 -10,50.5 -3.8,50.5 2.4,50.5 8.6,50.5 14.8,50.5 21,50.5 27.2,50.5 33.4,50.5 39.6,50.5 45.8,50.5' },
    { need: ['defense_factory'], p: '71.9,-10.5 73.7,-10 75,-8.7 75.5,-6.9 75.5,-6.8 75,-5 73.7,-3.7 71.9,-3.2 65.1,-3.2 63.3,-3.7 62,-5 61.5,-6.8 61.5,-6.9 62,-8.7 63.3,-10 65.1,-10.5' }
  ].map(o => { const P = o.p.split(' ').map(e => { const [x, z] = e.split(',').map(Number); return new T.Vector3(x, 0, z); }), c = new T.CatmullRomCurve3(P, true, 'centripetal'); c.arcLengthDivisions = 600; const N = Math.round(c.getLength() / .8); return { need: o.need, len: c.getLength(), N, at: c.getSpacedPoints(N).slice(0, N) }; });
  const M = 2048, S2 = v => (v + 100) / 200 * M;
  function groundMaps() {
    const draw = (g, light) => {
      g.fillStyle = light ? '#000' : '#fff'; g.fillRect(0, 0, M, M);
      const blob = (x, z, q, c0) => { const e = g.createRadialGradient(S2(x), S2(z), 0, S2(x), S2(z), q / 200 * M); e.addColorStop(0, c0); e.addColorStop(1, c0.replace(/[\d.]+\)$/, '0)')); g.fillStyle = e; g.fillRect(S2(x - q), S2(z - q), q / 100 * M, q / 100 * M); };
      const path = (w, s, dash = []) => { g.strokeStyle = s; g.lineWidth = w / 200 * M; g.lineCap = 'butt'; g.setLineDash(dash.map(v => v / 200 * M)); for (const o of roads) { g.beginPath(); for (const e of o.at) g.lineTo(S2(e.x), S2(e.z)); g.closePath(); g.stroke(); } g.setLineDash([]); };
      if (light) {
        g.globalCompositeOperation = 'lighter';
        for (const k in PLACE) { const [x, z, q] = PLACE[k]; blob(x, z, q * 1.7, `rgba(${LIT[k] || '255,165,80'},.42)`); }
        for (const p of lamps()) blob(p.x, p.z, 4.4, 'rgba(255,190,110,.75)');
      } else {
        for (const k in PLACE) { const [x, z, q] = PLACE[k]; blob(x, z, q * 1.75, 'rgba(70,55,45,.72)'); }
        path(7.5, 'rgba(70,56,48,.28)'); path(5.4, 'rgba(60,50,45,.45)'); path(4, 'rgba(66,64,66,.96)'); path(3.5, 'rgba(92,90,92,.7)'); path(.16, 'rgba(255,196,110,.9)', [1.5, 1.7]);
        const q = rng(4); for (let i = 0; i < 900; i++) { const o = roads[q() * roads.length | 0], p = o.at[q() * o.N | 0]; g.fillStyle = `rgba(30,26,24,${.05 + q() * .14})`; g.fillRect(S2(p.x + q() * 4 - 2), S2(p.z + q() * 4 - 2), 2 + q() * 16, 2 + q() * 10); }
      }
    };
    return [canvas(M, M, g => draw(g, false)), canvas(M / 2, M / 2, g => { if (typeof Life === 'undefined') { g.scale(.5, .5); draw(g, true); } else g.fillRect(0, 0, M, M); })].map(c => { const t = tex(c, false, true); return t; });
  }
 let lampL; const lamps = () => lampL ??= roads.flatMap(o => { const L = [], k = Math.max(6, Math.round(9 / o.len * o.N)); for (let i = 0; i < o.N - 4; i += k) { const p = o.at[i], q = o.at[(i + 1) % o.N], l = p.distanceTo(q), s = L.length % 2 ? 2.4 : -2.4, x = p.x - (q.z - p.z) / l * s, z = p.z + (q.x - p.x) / l * s; if (lane(x, z) > 2.1 && !Object.values(PLACE).some(e => Math.hypot(e[0] - x, e[1] - z) < e[2] + .8)) L.push(new T.Vector3(x, 0, z)); } return L; });

  // Hoehen, Neigung und Flecken des Bodens haengen nicht vom Planeten ab, nur vom Wasser: einmal rechnen, bei jedem Wechsel nur neu faerben
  // Der teure Teil (Huegel und Berge) laeuft schon, waehrend beim Start noch die Modelle ankommen
  const relief = {}, airs = {}, spare = [], GRID = () => { const n = Q.by(130, 200, 320); return [n, n * .86 | 0]; }; let hills = null;
  const survey = () => { if (hills) return hills; const [n, m] = GRID(), a = new Float32Array((n + 1) * (m + 1)); for (let j = 0, i = 0; j <= m; j++) for (let k = 0; k <= n; k++) a[i++] = raw(k / n * 440 - 220, j / m * 380 - 240); return hills = a; };
  const treeMat = () => new T.MeshStandardMaterial({ vertexColors: true, roughness: .9 }), iceMat = () => new T.MeshStandardMaterial({ color: '#9fd8f5', roughness: .1, metalness: .1, transparent: true, opacity: .82 });
  function waterMat(land) { const m = new T.MeshStandardMaterial({ color: land.water, roughness: .12, metalness: .55, transparent: true, opacity: .93, bumpMap: U.noise.value, bumpScale: .25 }); m.onBeforeCompile = e => { e.uniforms.t = U.time; e.uniforms.uN = U.noise; e.vertexShader = e.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vWp;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvWp=(modelMatrix*vec4(position,1.)).xyz;'); e.fragmentShader = e.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vWp;uniform float t;uniform sampler2D uN;').replace('#include <normal_fragment_maps>', 'vec2 q=vWp.xz*.03;vec2 wn=texture2D(uN,q+t*.008).rg+texture2D(uN,q*2.3-t*.012).ba-1.;normal=normalize(normal+(viewMatrix*vec4(wn.x,0.,wn.y,0.)).xyz*.34);'); }; return m; }
  // Shader anderer Planetenarten im Leerlauf vorbereiten, damit der erste Besuch nicht stockt; der Treiber uebersetzt nebenher
  function warm(keys) {
    if (!deep && !cold) { const q = new T.Scene(), m = skyMat(true); spare.push(m); q.add(new T.Mesh(new T.PlaneGeometry(.01, .01), m)); r.compile(q, cam); } // Weltraumhimmel: sonst steht das Bild beim ersten Raum
    if (!SC.colony) return; const g = new T.Group(), tri = new T.PlaneGeometry(.01, .01), one = (m, inst) => { spare.push(m); const e = inst ? new T.InstancedMesh(tri, m, 1) : new T.Mesh(tri, m); e.receiveShadow = true; g.add(e); }; tri.setAttribute('color', new T.BufferAttribute(new Float32Array(12), 3));
    if (keys.some(k => k === 'jungle' || k === 'sea')) one(treeMat(), true); if (keys.includes('ice')) one(iceMat(), true); const w = keys.find(k => LOOK[k]?.water); if (w) one(waterMat(LOOK[w])); if (!g.children.length) return; col.s.add(g); r.compile(col.s, cam); col.s.remove(g);
  }
  function buildColony(key) {
    if (SC.colony) { SC.colony.traverse(o => { if (o.geometry && !o.userData.keep && !o.geometry.userData.keep) o.geometry.dispose(); if (o.isInstancedMesh) o.dispose(); }); col.sun.shadow.map?.dispose(); col.smT.dispose(); }
    land = LOOK[key]; const s = SC.colony = new T.Scene(); col.b = {}; col.one = new Map(); col.jobs = []; col.loose = false; col.key = key; col.lv = {}; col.busy = {}; col.drop = null;
    U.dust.value.set(land.dust); U.top.value = land.top;
    const sky = new T.Mesh(new T.SphereGeometry(1000, 48, 32), typeof Life === 'undefined' ? skyMat(false) : Life.sky()); sky.renderOrder = 9; /* zuletzt: nur wo nichts davor steht */ sky.userData.sky = 1; const u = sky.material.uniforms; u.hor.value.set(land.hor); u.zen.value.set(land.zen); u.sunC.value.set(land.sun); u.moon.value.set(land.moon); sky.frustumCulled = false; s.add(sky);
    s.environment = airs[key] ??= (() => { const pm = glow(), es = new T.Scene(), eb = sky.clone(); eb.material = sky.material.clone(); eb.material.uniforms.sun.value = new T.Vector3(-.6, .5, .5); es.add(eb); const e = pm.fromScene(es, .03, .1, 2000).texture; eb.material.dispose(); return e; })();
    s.fog = new T.Fog(land.hor, 120, 420);
    const sun = new T.DirectionalLight(land.sun, 3.2); sun.castShadow = true; sun.shadow.mapSize.setScalar(Q.by(1536, 1536, 2048)); Object.assign(sun.shadow.camera, { left: -108, right: 108, top: 78, bottom: -78, near: 20, far: 420 }); sun.shadow.bias = -.0006; sun.shadow.normalBias = .12; s.add(sun, sun.target);
    const hemi = new T.HemisphereLight(land.zen, land.b, .55 * AMB); s.add(hemi);
    // Boden
    const n = Q.by(130, 200, 320), g = new T.PlaneGeometry(440, 380, n, n * .86 | 0).rotateX(-X90).translate(0, 0, -50), A = C3(land.a), B = C3(land.b), R = C3(land.rock), q = new T.Color(), soil = (g, sink, base) => { const p = g.attributes.position, c = new Float32Array(p.count * 3), uv = g.attributes.uv;
    const id = [p.count, !!land.water, ...Object.keys(PIT).map(k => +Mesh.has(k))].join(), old = relief[id]; if (old) { p.array.set(old.p); g.attributes.normal.array.set(old.n); } else { for (let i = 0; i < p.count; i++) p.setY(i, hgt(p.getX(i), p.getZ(i), base?.[i]) - sink); g.computeVertexNormals(); }
    const nn = g.attributes.normal, spot = old ? old.f : new Float32Array(p.count); if (!old) { for (let i = 0; i < p.count; i++) spot[i] = fbm(p.getX(i) * .06, p.getZ(i) * .06, 4); relief[id] = { p: p.array.slice(), n: nn.array.slice(), f: spot }; }
    for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), st = 1 - nn.getY(i), f = spot[i]; q.copy(B).lerp(A, clamp(f * 1.9 - .4)); q.lerp(R, smooth(.12, .42, st + f * .12)); if (land.top > .8) q.lerp(A, smooth(.35, .15, st) * .8); if (key === 'jungle') q.lerp(R, smooth(14, 34, y) * .8); if (land.water && y < 0) q.lerp(C3('#d8c896'), smooth(0, -2, y)); c.set([q.r, q.g, q.b], i * 3); uv.setXY(i, (x + 100) / 200, 1 - (z + 100) / 200); }
    g.setAttribute('color', new T.BufferAttribute(c, 3)); return g; }; soil(g, 0, survey().length === g.attributes.position.count ? survey() : null); const [gm, gl] = groundMaps();
    const gmat = new T.MeshStandardMaterial({ vertexColors: true, map: gm, emissiveMap: gl, emissive: '#ffffff', emissiveIntensity: 0, roughness: land.top > .8 ? .75 : .96, metalness: 0 });
    gmat.onBeforeCompile = e => {
      e.uniforms.uN = U.noise; e.vertexShader = e.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vWp;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvWp=position;');
      e.fragmentShader = e.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vWp;uniform sampler2D uN;float gh(vec2 p){return texture2D(uN,p*.021).r*1.6+texture2D(uN,p*.09).g*.7+texture2D(uN,p*.31).b*.28;}')
        .replace('#include <color_fragment>', '#include <color_fragment>\nvec2 gp=vWp.xz+vWp.y*vec2(.7,.4);float g0=gh(gp);float str=texture2D(uN,vec2(vWp.y*.085+(g0-1.2)*.17,(vWp.x+vWp.z)*.006)).g;diffuseColor.rgb*=.52+g0*.34;diffuseColor.rgb*=mix(1.,.76+.48*str,smoothstep(6.,16.,vWp.y));')
        .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\nfloat ge=.22;vec3 gb=vec3(gh(gp+vec2(ge,0.))-g0,0.,gh(gp+vec2(0.,ge))-g0);normal=normalize(normal-(viewMatrix*vec4(gb,0.)).xyz*1.7*smoothstep(260.,40.,length(vViewPosition)));');
    };
    { // Boden in Kacheln: gleiche Punkte, aber nur sichtbare Kacheln werden gezeichnet, und nur bergige werfen Schatten
      const P = g.attributes.position, nz = n * .86 | 0, KX = Q.by(5, 5, 10), KZ = Q.by(4, 5, 8) /* ohne Bodenschatten genuegen grosse Kacheln */, I = g.index.array; for (let a = 0; a < KX; a++) for (let b = 0; b < KZ; b++) { const x0 = a * n / KX | 0, x1 = (a + 1) * n / KX | 0, z0 = b * nz / KZ | 0, z1 = (b + 1) * nz / KZ | 0, ix = new (P.count > 65535 ? Uint32Array : Uint16Array)((x1 - x0) * (z1 - z0) * 6), box = new T.Box3(); let o = 0;
        for (let j = z0; j < z1; j++) { const k = (j * n + x0) * 6, l = (x1 - x0) * 6; ix.set(I.subarray ? I.subarray(k, k + l) : I.slice(k, k + l), o); o += l; } for (let j = z0; j <= z1; j++) for (let i = x0; i <= x1; i++) box.expandByPoint(V.fromBufferAttribute(P, j * (n + 1) + i));
        const e = new T.BufferGeometry(); for (const q in g.attributes) e.setAttribute(q, g.attributes[q]); e.setIndex(new T.BufferAttribute(ix, 1)); e.boundingSphere = box.getBoundingSphere(new T.Sphere()); const m = new T.Mesh(e, gmat); m.receiveShadow = true; m.castShadow = Q.l > 1 && box.max.y - box.min.y > 5; s.add(m); } }
    { // weites Umland fuer den Blick von oben, grob und ohne den Teil unter der Kolonie
      const far = new T.PlaneGeometry(1800, 1800, 90, 90).rotateX(-X90).translate(0, 0, -50), P = far.attributes.position, I = far.index.array, keep = [], inner = i => Math.abs(P.getX(i)) < 201 && Math.abs(P.getZ(i) + 50) < 171; for (let i = 0; i < I.length; i += 3) if (!(inner(I[i]) && inner(I[i + 1]) && inner(I[i + 2]))) keep.push(I[i], I[i + 1], I[i + 2]); far.setIndex(keep); s.add(new T.Mesh(soil(far, 1.2), gmat)); }
    // Felsen, Pflanzen
    const nz = n * .86 | 0, lie = (x, z) => { const u = (x + 220) / 440 * n, v = (z + 240) / 380 * nz, i = Math.floor(u), j = Math.floor(v), a = u - i, b = v - j, q = (e, f) => hgt(e / n * 440 - 220, f / nz * 380 - 240); return a + b < 1 ? q(i, j) + (q(i + 1, j) - q(i, j)) * a + (q(i, j + 1) - q(i, j)) * b : q(i + 1, j + 1) + (q(i, j + 1) - q(i + 1, j + 1)) * (1 - a) + (q(i + 1, j) - q(i + 1, j + 1)) * (1 - b); }; // Hoehe des gezeichneten Bodens, damit auch auf grobem Netz nichts schwebt
    const rk = rng(12), scatter = (geo, mat, cnt, f, no) => { const m = new T.InstancedMesh(geo, mat, cnt), d = new T.Object3D(); let i = 0, guard = 0; while (i < cnt && guard++ < cnt * 40) { const x = rk() * 250 - 125, z = rk() * 170 - 95; let ok = !no || !no(x, z); if (ok) for (const k in PLACE) if (Math.hypot(x - PLACE[k][0], z - PLACE[k][1]) < PLACE[k][2] * 1.12) { ok = false; break; } if (ok) if (ok && lane(x, z) < 4.6) ok = false; if (!ok) continue; const y = lie(x, z); if (land.water && y < -4) continue; d.position.set(x, y, z); f(d); d.updateMatrix(); m.setMatrixAt(i++, d.matrix); } m.count = i; m.receiveShadow = true; m.castShadow = Q.l > 0; s.add(m); return m; };
    const stone = det => { const rg = new T.IcosahedronGeometry(1, det), rp = rg.attributes.position; for (let i = 0; i < rp.count; i++) { const e = .55 + fbm(rp.getX(i) * 1.7 + rp.getZ(i) + 9, rp.getY(i) * 1.7 - rp.getZ(i) * .8 + 9, 4) * .95; if (0) .72 + hash(rp.getX(i) * 99 | 0, rp.getY(i) * 99 + rp.getZ(i) * 57 | 0) * .5; rp.setXYZ(i, rp.getX(i) * e, rp.getY(i) * e * .7, rp.getZ(i) * e); } softN(rg); return rg; }, rg = stone(4);
    const rmat = dusty(new T.MeshStandardMaterial({ color: land.rock, roughness: .95 })); col.dim = [rmat]; const rocks = scatter(rg, rmat, Q.by(110, 260, 620), d => { const e = .25 + Math.pow(rk(), 7) * 2.6; d.scale.set(e, e * (.7 + rk() * .7), e); d.rotation.set(rk(), rk() * 6, rk()); });
    { // Kiesel brauchen kein Felsmodell: gleiche Form mit weniger Dreiecken, gleiche Plaetze
      const small = stone(1), M = new T.Matrix4(), A = [], B = []; for (let i = 0; i < rocks.count; i++) { rocks.getMatrixAt(i, M); (V.setFromMatrixColumn(M, 0).length() < .7 ? B : A).push(M.clone()); } A.forEach((m, i) => rocks.setMatrixAt(i, m)); rocks.count = A.length;
      const m = new T.InstancedMesh(small, rmat, B.length); B.forEach((e, i) => m.setMatrixAt(i, e)); m.receiveShadow = true; m.castShadow = rocks.castShadow; s.add(m); }
    // Nur Baeume vorn, wo die Kamera nah herankommt, behalten das feine Modell
    const thin = (m, geo, mat) => { const A = [], B = [], cc = new T.Color(), edge = Q.by(200, 34, -30); for (let i = 0; i < m.count; i++) { const e = new T.Matrix4(); m.getMatrixAt(i, e); m.getColorAt(i, cc); (e.elements[14] > edge ? A : B).push([e, cc.clone()]); } const far = new T.InstancedMesh(geo, mat, Math.max(1, B.length)), fill = (o, L) => { L.forEach(([e, c], i) => { o.setMatrixAt(i, e); o.setColorAt(i, c); }); o.count = L.length; o.visible = L.length > 0; }; fill(m, A); fill(far, B); far.receiveShadow = true; far.castShadow = m.castShadow; s.add(far); };
    if (key === 'jungle' || key === 'sea') { const tm = treeMat(); col.dim.push(tm); const jg = key === 'jungle'; [mergeTree(1), mergeTree(2), mergeTree(3)].forEach((t1, ti) => { const m = scatter(t1, tm, Q.by(90, 200, 520) * (jg ? 1 : .35) | 0, d => { const e = (.35 + rk() * rk() * 1.25) * (ti === 2 ? .8 : 1); d.scale.set(e * (.8 + rk() * .5), e * (.8 + rk() * .6), e); d.rotation.set(rk() * .12, rk() * 6, rk() * .12); d.position.y -= .15; }, (x, z) => fbm(x * .045 + 20, z * .045 + 7, 3) < (jg ? .5 : .58) - smooth(60, 100, Math.hypot(x, z * 1.3)) * .2); const cc = new T.Color(); for (let i = 0; i < m.count; i++) m.setColorAt(i, cc.setRGB(.65 + rk() * .6, .7 + rk() * .45, .55 + rk() * .5)); thin(m, mergeTree(ti + 1, false), tm); }); }
    if (key === 'ice') scatter(new T.CylinderGeometry(0, .8, 4, 5).translate(0, 1.6, 0), iceMat(), 190, d => { const e = .3 + Math.pow(rk(), 3) * 1.7; d.scale.setScalar(e); d.rotation.set(rk() * .6 - .3, rk() * 6, rk() * .6 - .3); });
    if (land.water) { const w = new T.Mesh(new T.PlaneGeometry(1800, 1800, 1, 1).rotateX(-X90), waterMat(land)); U.noise.value.repeat.set(1, 1); w.position.set(0, -4.2, 60); s.add(w); }
    // Laternen
    const lg = new Kit(); lg.add('dark', G.cyl(.07, .11, 2.6, 6)).add('wht', G.sph(.2, TAU, 8), 0, 2.7, 0); const lp = lg.build(); col.lamps = new T.Group(); s.add(col.lamps); lp.children.forEach(m => { const im = new T.InstancedMesh(m.geometry, m.material, lamps().length), d = new T.Object3D(); lamps().forEach((e, i) => { d.position.set(e.x, hgt(e.x, e.z), e.z); d.updateMatrix(); im.setMatrixAt(i, d.matrix); }); col.lamps.add(im); });
    col.flows = []; col.cars = []; col.drones = []; col.up = null;
    // Dampf
    const smC = canvas(64, 64, g1 => { const e = g1.createRadialGradient(32, 32, 0, 32, 32, 32); e.addColorStop(0, 'rgba(255,255,255,.6)'); e.addColorStop(1, 'rgba(255,255,255,0)'); g1.fillStyle = e; g1.fillRect(0, 0, 64, 64); }); col.smT = tex(smC, false); col.smoke = [];
    // Wetter
    const cnt = calm || typeof Life !== 'undefined' ? 0 : Q.by(120, 260, 700), pp = new Float32Array(cnt * 3); for (let i = 0; i < cnt * 3; i += 3) { pp[i] = Math.random() * 160 - 80; pp[i + 1] = Math.random() * 46; pp[i + 2] = Math.random() * 130 - 60; } const pg = new T.BufferGeometry(); pg.setAttribute('position', new T.BufferAttribute(pp, 3)); col.wx = new T.Points(pg, new T.PointsMaterial({ map: glowTex, size: land.wx === 'snow' ? .55 : .42, color: land.wx === 'snow' ? '#ffffff' : land.wx === 'dust' ? '#ffc890' : '#b8ffd8', transparent: true, opacity: land.wx === 'dust' ? .4 : .75, depthWrite: false, blending: land.wx === 'spore' ? T.AdditiveBlending : T.NormalBlending })); col.wx.frustumCulled = false; s.add(col.wx);
    // Schild ueber der Stadt
    const sh = new T.Mesh(new T.SphereGeometry(1, 48, 24, 0, TAU, 0, X90), new T.ShaderMaterial({ transparent: true, depthWrite: false, side: T.DoubleSide, blending: T.AdditiveBlending, uniforms: { t: U.time, k: { value: .5 } }, vertexShader: 'varying vec3 n,v,p;void main(){p=position;vec4 q=modelViewMatrix*vec4(position,1.);n=normalize(normalMatrix*normal);v=normalize(-q.xyz);gl_Position=projectionMatrix*q;}', fragmentShader: 'varying vec3 n,v,p;uniform float t,k;void main(){float f=pow(1.-abs(dot(normalize(n),normalize(v))),3.5);vec2 h=vec2(atan(p.z,p.x)*14.,p.y*17.);vec2 g=abs(fract(h+vec2(floor(h.y)*.5,0.))-.5);float l=smoothstep(.43,.5,max(g.x,g.y));float w=pow(max(0.,sin(p.y*5.-t*.9)),24.);gl_FragColor=vec4(vec3(.16,.62,.9)*(f*.1+l*(f*.09+w*.035))*k,1.);}' })); sh.scale.set(92, 44, 66); sh.position.set(0, -3, -4); s.add(sh); col.shield = sh;
    // Leviathan, Gebaeude-Markierung, Landeschiff
    col.lev = null; col.levHit = new T.Mesh(new T.SphereGeometry(9, 8, 6), new T.MeshBasicMaterial({ visible: false })); col.levHit.userData.pick = { t: 'titan' }; s.add(col.levHit);
    col.ring = new T.Mesh(new T.RingGeometry(.93, 1, 64).rotateX(-X90), new T.MeshBasicMaterial({ color: C3('#46e5ff').multiplyScalar(2.4), transparent: true, opacity: .9, depthWrite: false })); col.ring.visible = false; s.add(col.ring);
    col.ship = craft('mule_courier'); col.ship.scale.setScalar(1.5); s.add(col.ship); col.jet = halo('#7fe8ff', 7, .9); s.add(col.jet);
    Object.assign(col, { s, sun, hemi, sky, gmat, u }); if (typeof Dig !== 'undefined') Dig.build({ s, hgt, roads, land, key }); if (typeof Life !== 'undefined') Life.build({ s, hgt, roads, land, key, lane, lamps, col });
  }
  const DOCK = 4.4, built = k => (col.lv[k] || 0) > 0;
  const along = (o, u, lift, out) => { u = (u % 1 + 1) % 1 * o.N; const i = Math.floor(u), f = u - i, a = o.at[i % o.N], b = o.at[(i + 1) % o.N]; o.y ??= o.at.map(e => hgt(e.x, e.z)); return out.set(mix(a.x, b.x, f), mix(o.y[i % o.N], o.y[(i + 1) % o.N], f) + lift, mix(a.z, b.z, f)); };
  // Leitungen weichen den Strassen seitlich aus; wo sie doch kreuzen, heben sie sich darueber
  const lane = (x, z) => { let m = 1e9; for (const o of roads) for (let i = 0; i < o.N; i += 2) { const e = o.at[i], d = (e.x - x) ** 2 + (e.z - z) ** 2; if (d < m) m = d; } return Math.sqrt(m); };
  const pipeWay = {}; function pipe(a, b) {
    if (pipeWay[a + b]) return pipeWay[a + b]; const A1 = PLACE[a], B1 = PLACE[b], an = Math.atan2(B1[1] - A1[1], B1[0] - A1[0]), at = (t, bend) => { const o = Math.sin(t * Math.PI) * bend; return [mix(A1[0] + Math.cos(an) * A1[2] * .8, B1[0] - Math.cos(an) * B1[2] * .72, t) - Math.sin(an) * o, mix(A1[1] + Math.sin(an) * A1[2] * .8, B1[1] - Math.sin(an) * B1[2] * .72, t) + Math.cos(an) * o]; };
    let best = 0, bs = 1e9; for (let bend = -9; bend <= 9; bend += 1.5) { let sc = Math.abs(bend) * .12; for (let i = 1; i < 20; i++) { const [x, z] = at(i / 20, bend); sc += Math.max(0, 3.6 - lane(x, z)); for (const k in PLACE) if (k !== a && k !== b && Math.hypot(PLACE[k][0] - x, PLACE[k][1] - z) < PLACE[k][2] * 1.05) sc += 3; } if (sc < bs) { bs = sc; best = bend; } }
    return pipeWay[a + b] = Array.from({ length: 25 }, (_, i) => { const t = i / 24, [x, z] = at(t, best), d = lane(x, z); return { x, z, d, up: 3 * (1 - smooth(2.6, 5.4, d)), low: A1[3] * (1 - t) * .6 }; });
  }
  function bustle() { // nach jeder Aenderung am Ausbau: Rohre und Verkehr passend zu dem, was steht
    const live = typeof Life !== 'undefined' && Life, now = live ? live.band() : Object.keys(PLACE).filter(built).join(); if (col.up === now) { if (live && col.mod) live.touch(); col.mod = false; return; } col.up = now; col.mod = false; if (live) live.start(); const s = col.s; for (const o of col.moves || []) { s.remove(o); if (!o.userData.keep) drop(o); } col.moves = []; const put = (o, keep) => { o.userData.keep = keep; s.add(o); col.moves.push(o); return o; };
    const k = new Kit(); let any = false; col.flows = []; for (const [a, b, c1] of FLOWS) { if (!built(a) || !built(b)) continue; any = true; const W1 = pipe(a, b), an = Math.atan2(PLACE[b][1] - PLACE[a][1], PLACE[b][0] - PLACE[a][0]), pts = W1.map(e => new T.Vector3(e.x, Math.max(hgt(e.x, e.z), e.low) + 1.5 + e.up, e.z)); W1.forEach((e, i) => { if (i % 4 !== 2 || e.d < 2.4) return; const y = hgt(e.x, e.z); k.add('dark', G.box(.3, pts[i].y - y + .1, .9), e.x, y - .1, e.z, 0, -an); });
      const cv = new T.CatmullRomCurve3(pts); k.add('met', new T.TubeGeometry(cv, 48, .34, 8)).add('dark', new T.TubeGeometry(cv, 48, .16, 6), 0, .1, 0); for (let i = 1; i < 12; i++) { const q = cv.getPoint(i / 12), d = cv.getTangent(i / 12); k.add('acc', new T.TorusGeometry(.4, .1, 4, 10), q.x, q.y, q.z, 0, Math.atan2(d.x, d.z)); }
      if (live) { live.flow(cv, c1, a); continue; } const L = cv.getLength(), cnt = Math.max(3, L / 5 | 0), im = put(new T.InstancedMesh(new T.SphereGeometry(.34, 10, 8), new T.MeshBasicMaterial({ color: C3(c1).multiplyScalar(4) }), cnt)); im.frustumCulled = false; const way = cv.getPoints(120).flatMap(p => [p.x, p.y + .3, p.z]); col.flows.push({ way, im, cnt, L }); } if (any) put(k.build());
    col.truck ??= part(k => k.add('dark', G.box(1, .4, 2.2), 0, .15, 0).add('hull', G.bev(1, .7, .8, .2), 0, .5, -.8).add('acc', G.box(.96, .8, 1.3), 0, .5, .4).add('wht', G.box(.7, .12, .06), 0, .7, -1.23).add('red', G.box(.8, .1, .06), 0, .6, 1.1)); col.truck.scale.setScalar(.88); col.drone ??= part(k => k.add('hull', G.sph(.34, TAU, 10)).add('dark', G.box(1.5, .08, .16)).add('dark', G.box(.16, .08, 1.5)).add('cy', G.sph(.13, TAU, 6), 0, -.28, 0));
    const open = roads.filter(o => o.need.every(built)), cap = Q.by(6, 14, 26), high = Q.by(3, 6, 12); col.cars = []; col.drones = [];
    const fleet = (L, max, gap, make) => { const want = open.map(o => Math.max(1, Math.floor(o.len / gap * (live ? live.share(o.need) : 1)))), all = want.reduce((a, b) => a + b, 0), k = Math.min(1, max / all); open.forEach((o, i) => { const n = Math.max(1, Math.floor(want[i] * k)), v = make === col.truck ? 3.4 + hash(i, 7) * 1.4 : 4.6 + hash(i, 9) * 1.6; for (let j = 0; j < n; j++) L.push({ o: live ? live.mover(o.need[0], j, make === col.drone) : put(make.clone(), 1), l: o, t: j / n + hash(i, 2), v }); }); }; fleet(col.cars, cap, 12, col.truck); fleet(col.drones, high, 30, col.drone);
    col.ship.visible = col.jet.visible = built('orbital_shipyard'); col.shield.visible = built('shield_generator'); if (live) live.sync();
  }
  function mergeTree(kind, fine = true) { // Laubkrone, Schirmbaum, Farn; grob = gleiche Form mit einem Viertel der Dreiecke fuer alles in der Ferne
    const q = rng(kind * 31), blob = (r, x, y, z, sy) => { const g = new T.IcosahedronGeometry(r, fine ? 2 : 1), p = g.attributes.position; for (let i = 0; i < p.count; i++) { const e = .74 + fbm(p.getX(i) * 2.2 + 9 + x, p.getY(i) * 2.2 + p.getZ(i) * 1.7 + 9, 3) * .55; p.setXYZ(i, p.getX(i) * e, p.getY(i) * e * sy, p.getZ(i) * e); } softN(g); return g.translate(x, y, z); }, L = [];
    if (kind === 1) { L.push([new T.CylinderGeometry(.13, .32, 3.4, 6).translate(0, 1.7, 0), '#43311f', '#5a452c']); for (let i = 0; i < 5; i++) { const w = i * 1.26, r = i ? 1.05 : 0; L.push([blob(1.25 - i * .06, Math.cos(w) * r, 3.5 + q() * .8 + (i ? 0 : .8), Math.sin(w) * r, .78), '#14301c', '#4c7d38']); } }
    else if (kind === 2) { L.push([new T.CylinderGeometry(.12, .3, 5.6, 6).translate(0, 2.8, 0), '#4a3a2a', '#6a553a']); for (let i = 0; i < 4; i++) { const w = i * 1.6, r = i ? 1.2 : 0; L.push([blob(1.5, Math.cos(w) * r, 5.7 + (i ? 0 : .4) - i * .22, Math.sin(w) * r, .32), '#1a3a22', '#6a9444']); } }
    else for (let i = 0; i < 9; i++) { const g = new T.PlaneGeometry(.5, 2.6, fine ? 2 : 1, fine ? 5 : 2).translate(0, 1.3, 0), p = g.attributes.position; for (let v = 0; v < p.count; v++) { const y = p.getY(v), t = y / 2.6; p.setXYZ(v, p.getX(v) * (1.1 - t), y * (1 - t * .45), t * t * 1.9 + Math.abs(p.getX(v)) * .3); } g.rotateY(i * .7); const b = g.clone(); const ix = b.index.array; for (let v = 0; v < ix.length; v += 3) [ix[v], ix[v + 1]] = [ix[v + 1], ix[v]]; [g, b].forEach(e => { e.computeVertexNormals(); L.push([e, '#173a1e', '#6fa048']); }); }
    const o = new T.BufferGeometry(), A = { position: [], normal: [], color: [] }, c = new T.Color(); for (const [g0, lo, hi] of L) { const g = g0.index ? g0.toNonIndexed() : g0; g.computeBoundingBox(); const { min, max } = g.boundingBox, p = g.attributes.position; for (let i = 0; i < p.count; i++) { const t = clamp((p.getY(i) - min.y) / (max.y - min.y)); c.copy(C3(lo)).lerp(C3(hi), t * t); A.color.push(c.r, c.g, c.b); } A.position.push(...p.array); A.normal.push(...g.attributes.normal.array); }
    for (const k in A) o.setAttribute(k, new T.BufferAttribute(new Float32Array(A[k]), 3)); return o;
  }

  function setBuilding(key, lvl) {
    const n = lvl >= 10 ? 2 : lvl >= 5 ? 1 : lvl > 0 ? 0 : -1, old = col.b[key], st = lvl > 0 && typeof Grow !== 'undefined' ? Grow.stage(lvl) : 0; const was = col.lv[key]; col.lv[key] = lvl; if (old && was === lvl) return;
    if (old) { cut(key); col.s.remove(old.g); drop(old.g); col.smoke = col.smoke.filter(e => e.k !== key || (col.s.remove(e.o), false)); }
    const [x, z, R, h, ry] = PLACE[key], a = [], g = house(key, Math.max(n, 0), a); if (n < 0) { a.length = 0; a.steam = []; g.traverse(e => { if (e.isMesh) { e.material = HOLO; e.castShadow = e.receiveShadow = false; } }); } g.position.set(x, h - .1, z); g.rotation.y = ry; col.s.add(g); const extra = lvl > 0 && typeof Grow !== 'undefined' ? Grow.dress(key, lvl, R, !!old && was > 0 && lvl > was && !calm) : null; if (extra) { g.add(extra.g); a.push(...extra.a); }
    const box = new T.Box3().setFromObject(g), top = Math.min(box.max.y, h + (key === 'planet_core_nexus' ? 14 : 40)) - h, tall = Math.min(top, 16), ball = box.getBoundingSphere(new T.Sphere()), hit = new T.Mesh(new T.CylinderGeometry(R * .8, R * .95, tall, 10).translate(0, tall / 2, 0), new T.MeshBasicMaterial({ visible: false })); hit.userData.pick = { t: 'b', k: key }; g.add(hit); ball.radius = Math.max(ball.radius, R) + 6; /* Lichtsaeulen ragen ueber die Huelle */
    if (typeof Life === 'undefined') for (const [sx, sy, sz] of a.steam) for (let i = 0; i < 6; i++) { const o = new T.Sprite(new T.SpriteMaterial({ map: col.smT, transparent: true, depthWrite: false, opacity: 0 })); const p = new T.Vector3(sx, sy, sz).applyAxisAngle(new T.Vector3(0, 1, 0), ry).add(g.position); col.s.add(o); col.smoke.push({ o, p, i, k: key }); }
    col.b[key] = { g, a, n, st, top, R, pop: old ? 1 : 0, hit, ball }; col.mod = col.loose = true;
  }
  // ---------- Feste Teile aller Gebaeude: je Stoff ein Netz ----------
  // Einzeln waeren es weit ueber hundert Zeichenaufrufe je Bild und ebenso viele je Schattenbild. Die Einzelteile bleiben unsichtbar stehen, Umriss und
  // Hoehe lesen sie weiter. Aendert sich ein Gebaeude, faellt es sofort aus den Netzen heraus und kommt nach seiner Bewegung Stoff fuer Stoff wieder hinein.
  const BIAS = 32; // Hoehe des Sockels reist als Anteil davon in den Punkten mit, siehe core.js und grow.js
  const eyes = new T.Frustum(), sight = new T.Matrix4(), seal = m => { const A = m.geometry.attributes; return [m.material.uuid, m.castShadow, !!m.geometry.index, ...Object.keys(A).sort().map(k => k + A[k].itemSize + A[k].array.constructor.name)].join(); };
  function solid(b) { // was sich an diesem Gebaeude nie bewegt
    if (b.fix) return b.fix; const L = b.fix = [], go = new Set(b.a.map(e => e[0])), walk = o => { if (go.has(o) || o === b.hit || !o.visible) return; const A = o.isMesh && !o.isInstancedMesh && o.material.visible !== false && o.geometry.attributes; if (A && (A.aO?.itemSize === 4 || A.color?.itemSize === 4 || o.material.isShaderMaterial)) L.push(o); o.children.forEach(walk); }; walk(b.g); return L;
  }
  function melt(id, E, mark) {
    const A0 = E[0][2].geometry.attributes, first = E[0][2], n = E.reduce((s, e) => s + e[2].geometry.attributes.position.count, 0), ni = first.geometry.index ? E.reduce((s, e) => s + e[2].geometry.index.count, 0) : 0, out = {}, I = ni ? new (n > 65535 ? Uint32Array : Uint16Array)(ni) : null, part = []; let v = 0, q = 0;
    for (const k in A0) out[k] = new A0[k].array.constructor(n * A0[k].itemSize);
    for (const [k, b, m] of E) {
      m.updateWorldMatrix(true, false); const e = m.matrixWorld.elements, A = m.geometry.attributes, c = A.position.count, ix = m.geometry.index?.array, base = clamp(e[13] / BIAS), last = part[part.length - 1], cnt = ix ? ix.length : c;
      if (last?.k === k) last.n += cnt; else part.push({ k, b, from: ix ? q : v, n: cnt });
      for (const a in out) { const S = A[a].array, w = A[a].itemSize, D = out[a], o = v * w; D.set(S, o);
        if (a === 'position') for (let i = 0; i < c; i++) { const j = i * w, x = S[j], y = S[j + 1], z = S[j + 2]; D[o + j] = e[0] * x + e[4] * y + e[8] * z + e[12]; D[o + j + 1] = e[1] * x + e[5] * y + e[9] * z + e[13]; D[o + j + 2] = e[2] * x + e[6] * y + e[10] * z + e[14]; }
        else if (a === 'normal') { const r = S instanceof Float32Array ? f => f : Math.round; for (let i = 0; i < c; i++) { const j = i * w, x = S[j], y = S[j + 1], z = S[j + 2]; D[o + j] = r(e[0] * x + e[4] * y + e[8] * z); D[o + j + 1] = r(e[1] * x + e[5] * y + e[9] * z); D[o + j + 2] = r(e[2] * x + e[6] * y + e[10] * z); } }
        else if (a === 'aM') for (let i = 0; i < c; i++) { const j = i * w, x = S[j], z = S[j + 1]; D[o + j] = e[0] * x + e[8] * z + e[12]; D[o + j + 1] = e[2] * x + e[10] * z + e[14]; }
        else if (a === 'aO') { const f = Math.round(base * 255); for (let i = 0; i < c; i++) D[o + i * w + 2] = f; } else if (a === 'color' && w === 4) { const f = Math.round(base * 65535); for (let i = 0; i < c; i++) D[o + i * w + 3] = f; }
      }
      if (ix) for (let i = 0; i < ix.length; i++) I[q + i] = ix[i] + v; v += c; q += cnt;
    }
    const g = new T.BufferGeometry(), once = a => a.onUpload(function () { this.array = null; }); /* liegt dann auf der Grafikkarte, im Speicher braucht es niemand mehr */ for (const k in out) g.setAttribute(k, once(new T.BufferAttribute(out[k], A0[k].itemSize, A0[k].normalized))); if (I) g.setIndex(once(new T.BufferAttribute(I, 1))); g.boundingSphere = new T.Sphere(new T.Vector3(), 400);
    split(id); const o = new T.Mesh(g, first.material); o.castShadow = first.castShadow; o.receiveShadow = first.receiveShadow; o.frustumCulled = false; o.userData.fused = 1; col.s.add(o); for (const e of E) e[2].visible = false; col.one.set(id, { o, part, mark });
  }
  const split = id => { const f = col.one.get(id); if (!f) return; col.s.remove(f.o); f.o.geometry.dispose(); col.one.delete(id); };
  function cut(key) { // ein Gebaeude aus allen Netzen nehmen, ohne sie neu zu rechnen
    col.jobs.length = 0; col.loose = true; for (const f of col.one.values()) { const p = f.part.find(e => e.k === key && !e.gone); if (!p) continue; p.gone = true; f.mark = ''; const g = f.o.geometry; g.clearGroups(); for (const e of f.part) if (!e.gone) g.addGroup(e.from, e.n, 0); if (!Array.isArray(f.o.material)) f.o.material = [f.o.material]; }
  }
  function fuse(now) {
    const want = new Map(); for (const k of Object.keys(col.b).sort((a, b) => PLACE[a][0] - PLACE[b][0])) for (const m of solid(col.b[k])) { const id = seal(m); want.has(id) ? want.get(id).push([k, col.b[k], m]) : want.set(id, [[k, col.b[k], m]]); }
    col.jobs = []; col.loose = false; for (const id of col.one.keys()) if (!want.has(id)) split(id); for (const [id, E] of want) { const mark = E.map(e => e[2].uuid).join(); if (col.one.get(id)?.mark === mark) continue; const job = () => melt(id, E, mark); if (now) job(); else col.jobs.push(job); }
  }
  // Je Bild nur der Abschnitt von links nach rechts, der im Blick liegt; fuer ein Schattenbild alles
  function scope(all) {
    cam.updateMatrixWorld(); eyes.setFromProjectionMatrix(sight.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse)); for (const k in col.b) col.b[k].seen = eyes.intersectsSphere(col.b[k].ball);
    for (const f of col.one.values()) { let a = -1, z = 0; for (const p of f.part) if (!p.gone && (p.b.seen || all && f.o.castShadow)) { if (a < 0) a = p.from; z = p.from + p.n; } f.o.visible = a >= 0; if (a >= 0) f.o.geometry.setDrawRange(a, z - a); }
  }
  const cage = key => { // Baustelle: Geruest, Laser, Drohnen
    if (typeof Life !== 'undefined') return Life.cage(key, col.b[key], col.s); const b = col.b[key], R = b.R * .74, h = Math.min(b.top, 17) + 2, k = new Kit(); for (let i = 0; i < 8; i++) { const w = i / 8 * TAU, x = Math.cos(w) * R, z = Math.sin(w) * R; k.add('acc', G.box(.22, h, .22), x, 0, z); for (let y = 2.4; y < h; y += 3) { const w2 = (i + 1) / 8 * TAU; k.add('met', G.cyl(.08, .08, 2 * R * Math.sin(Math.PI / 8), 5), x, y, z, 0, 0, 0, 1); const L = k.p.met.pop(); L.translate(-x, -y, -z).rotateX(X90).rotateY(Math.atan2(Math.cos(w2) - Math.cos(w), Math.sin(w2) - Math.sin(w))).translate(x, y, z); k.p.met.push(L); } }
    const g = k.build(), sc = new T.Mesh(new T.RingGeometry(.1, R, 32, 6).rotateX(-X90), new T.MeshBasicMaterial({ color: C3('#ffb020').multiplyScalar(1.6), wireframe: true, transparent: true, opacity: .55 })); sc.visible = !PIT[key]; /* in Gruben bliebe der Abbau dahinter verborgen */ g.add(sc); const sp = [0, 1, 2].map(() => { const o = halo('#ffd27a', 2.4, 1); g.add(o); return o; }); g.position.copy(b.g.position); col.s.add(g); return { g, sc, sp, h, R };
  };

  const HOLO = new T.ShaderMaterial({ transparent: true, depthWrite: false, blending: T.AdditiveBlending, uniforms: { t: U.time }, vertexShader: 'varying vec3 n,v,p;void main(){vec4 q=modelViewMatrix*vec4(position,1.);p=position;n=normalize(normalMatrix*normal);v=normalize(-q.xyz);gl_Position=projectionMatrix*q;}', fragmentShader: 'varying vec3 n,v,p;uniform float t;void main(){float f=pow(1.-abs(dot(normalize(n),normalize(v))),2.);float l=.5+.5*sin(p.y*16.);gl_FragColor=vec4(vec3(.1,.55,.8)*(.035+f*.4+l*.035),1.);}' });

  // ---------- Orbit ----------
  const orb = { ships: {} };
  const SLOT = { falcon_interceptor: [-23, 4, 9, 1, 5], ironclad_frigate: [23, 3, 8, 1, 3], eclipse_runner: [-36, 9, -8, 1.15, 3], planet_breaker: [37, 9, -12, 1.25, 1], mule_courier: [-12, -4, 19, .9, 4], atlas_hauler: [13, -5, 18, .85, 2], deep_vault_ark: [0, 15, -30, .95, 1], harvest_reclaimer: [32, -5, 16, 1, 2], veil_probe: [-31, -4, 17, .9, 3], spark_drone: [-15, 13, -8, .85, 5], solar_skiff: [15, 14, -12, 1.05, 2], seed_ark: [-44, 16, -28, 1.2, 1] };
  let blur = null; const glow = () => blur ??= (() => { const g = new T.PMREMGenerator(r); if (Q.half === T.UnsignedByteType) { const make = g._allocateTargets; g._allocateTargets = function () { const t = make.call(this); t.texture.type = this._pingPongRenderTarget.texture.type = Q.half; return t; }; } return g; })(); // einer fuer alles Umgebungslicht: seine Programme werden nur einmal uebersetzt
  let deep = null; // Nebel als Wuerfelbild und Sterne als Punkte: einmal gerechnet, fuer alle Weltraumszenen
  function heaven() {
    const rt = new T.WebGLCubeRenderTarget(Q.by(128, 256, 512), { type: Q.half }), es = new T.Scene(), b = new T.Mesh(new T.SphereGeometry(10, 32, 16), skyMat(true)); b.frustumCulled = false; es.add(b); const eyes = new T.CubeCamera(.1, 100, rt); eyes.updateMatrixWorld();
    const todo = eyes.children.map((eye, i) => () => { r.setRenderTarget(rt, i); r.render(es, eye); r.setRenderTarget(null); if (i === 5) { b.geometry.dispose(); b.material.dispose(); } }); // eine Seite je Schritt, sonst steht das Bild
    const q = rng(77), n = Q.by(700, 1400, 2200), p = new Float32Array(n * 3), c = new Float32Array(n * 3); for (let i = 0; i < n; i++) { const y = q() * 2 - 1, a = q() * TAU, e = Math.sqrt(1 - y * y), m = .35 + Math.pow(q(), 9) * 9, w = q(); p.set([Math.cos(a) * e * 900, y * 900, Math.sin(a) * e * 900], i * 3); c.set([mix(1, .7, w) * m, mix(.8, .85, w) * m, mix(.6, 1, w) * m], i * 3); }
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(p, 3)); g.setAttribute('color', new T.BufferAttribute(c, 3)); g.userData.keep = 1; return { todo, tex: rt.texture, g, m: new T.PointsMaterial({ map: glowTex, size: 7, sizeAttenuation: true, vertexColors: true, transparent: true, depthWrite: false, blending: T.AdditiveBlending }) };
  }
  function spaceScene() { const s = new T.Scene(); deep ??= heaven(); while (deep.todo.length) deep.todo.shift()(); s.background = deep.tex; const sky = new T.Points(deep.g, deep.m); sky.frustumCulled = false; sky.renderOrder = -9; s.add(sky); s.environment = SC.envSpace ??= (() => { const pm = glow(), es = new T.Scene(), b = new T.Mesh(new T.SphereGeometry(100, 32, 16), new T.ShaderMaterial({ side: T.BackSide, vertexShader: 'varying vec3 d;void main(){d=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}', fragmentShader: 'varying vec3 d;void main(){vec3 v=normalize(d);vec3 c=mix(vec3(.05,.08,.16),vec3(.16,.13,.2),v.y*.5+.5)+vec3(1.,.8,.55)*pow(max(dot(v,normalize(vec3(-.7,.5,.4))),0.),12.)*9.+vec3(.1,.45,.7)*pow(max(-v.y,0.),2.)*1.5;gl_FragColor=vec4(c,1.);}' })); es.add(b); return pm.fromScene(es, .02).texture; })(); s.userData.sky = sky; return s; }
  const clear = s => s && (freeTitans(s), s).traverse(o => { if (o.isInstancedMesh) o.dispose(); if (o.geometry && !o.geometry.userData.keep) o.geometry.dispose(); });
  function buildOrbit(key) { clear(SC.orbit); const s = SC.orbit = spaceScene(); orb.s = s; Space.orbit(orb, s, key, SLOT); }
  const FORM = [[0, 0, 0], [-2.6, -.6, 2.6], [2.6, -.5, 2.8], [-5, -1.1, 5.2], [5, -1, 5.4]];
  const setShips = (n, s) => Space.parked(n, s);

  // ---------- System ----------
  const sy = { b: {}, fl: new Map() };
  const POS = { aurora: [47, -.9], glacies: [66, 2.6], viridia: [35, 1.75], pelagia: [73, -.42], karthon: [58, -1.75], nyx: [79, 2.05], belt: [62, -2.5], rift: [84, .55], eater: [57, 1.12] };
  function buildSystem(list) {
    clear(SC.system); const s = SC.system = spaceScene(); sy.s = s; Space.system(sy, s, list, POS);
    sy.ring = new T.Mesh(new T.RingGeometry(.94, 1, 64), new T.MeshBasicMaterial({ color: C3('#46e5ff').multiplyScalar(2.4), transparent: true, side: T.DoubleSide, depthWrite: false })); sy.ring.visible = false; s.add(sy.ring); sy.beams = new T.Group(); s.add(sy.beams); sy.wing = new T.Group(); s.add(sy.wing);
  }
  // Geschwader aus echten Modellen; fremde tragen rote Triebwerke
  const GLOW = { attack: '#ff2a3c', spy: '#ffb020', fleet: '#c9d6ff' };
  function wing(ships, foe, sc, gap = .8) {
    const g = new T.Group(); ships.filter(k => CRAFT[k]).slice(0, 5).forEach((k, i) => { const e = craft(k), [jz, jc] = jetOf(k), c = GLOW[foe] || jc, h = halo(c, 3.4, 1); e.scale.setScalar(sc); e.position.set(FORM[i][0] * gap, FORM[i][1], FORM[i][2] * gap); h.position.z = jz + .3; e.add(h); if (Q.l) { const m = new T.Mesh(TRAIL, new T.MeshBasicMaterial({ color: C3(c).multiplyScalar(1.5), transparent: true, opacity: .3, blending: T.AdditiveBlending, depthWrite: false })); m.position.z = jz + .3; e.add(m); } g.add(e); });
    if (foe) { const h = halo(GLOW[foe], 11, .35); g.add(h); } return g;
  }
  const TRAIL = new T.ConeGeometry(.42, 9, 8, 1, true).rotateX(X90).translate(0, 0, 4.5); TRAIL.userData.keep = 1;
  // Flotten am Himmel der Kolonie und im Orbit: ferne ziehen als kleine Punkte, kurz vor der Landung sind sie da
  const air = new Map(), LANE = { colony: { near: [27, 38, 20], far: [50, 84, -84], sc: 1.5, gap: [27, 20] }, orbit: { near: [17, 23, 8], far: [44, 38, -58], sc: 1.1, gap: [27, 17] } }; // Flugbahnen liegen parallel nebeneinander und kreuzen sich nie
  function convoys(list) {
    const s = SC[view], P = LANE[view]; for (const [id, a] of air) if (!P || a.s !== s || !list.some(j => j.id === id)) { a.s.remove(a.g); air.delete(id); } if (!P) return;
    for (const j of list) { const old = air.get(j.id); if (old) { old.j = j; continue; } if (air.size >= Q.by(5, 9, 14)) break; let n = 0; const used = new Set([...air.values()].map(a => a.n)); while (used.has(n)) n++; const g = view === 'orbit' ? Space.crew(j) : wing(j.ships, j.foe, P.sc, 1.3), hit = new T.Mesh(new T.SphereGeometry(6, 8, 6), new T.MeshBasicMaterial({ visible: false })); hit.userData.pick = { t: 'air', k: j.id }; g.add(hit); s.add(g);
      const d = n % 2 ? -1 : 1, r = n >> 1, ox = (r % 2) * P.gap[0] * d, oy = (r >> 1) * P.gap[1], way = q => new T.Vector3(q[0] * d + ox, q[1] + oy, q[2]); air.set(j.id, { g, j, n, s, near: way(P.near), far: way(P.far) }); }
  }
  function tickAir(t) {
    for (const a of air.values()) { const s = (a.j.at - Date.now()) / 1000, into = a.j.way === 'in', k = into ? 1 / (1 + Math.max(0, s) / 35) : 1 / (1 + Math.max(0, -s) / 14), u = smooth(0, 1, k), p = a.g.position; p.lerpVectors(a.far, a.near, u); p.x += Math.sin(t * .11 + a.n * 2) * 1.5 * (1 - u); p.y += Math.sin(t * .8 + a.n) * .5; V.copy(into ? a.near : a.far); if (V.distanceToSquared(p) < 4) V.z += into ? 30 : -30; a.g.lookAt(V); a.g.rotateY(Math.PI); a.g.scale.setScalar(mix(1.25, 1, u)); }
  }
  const GATE = new T.Vector3(-104, 16, -78);
  const flights = jobs => Space.flights(sy, jobs, GATE);

  // ---------- Kamera ----------
  let arena = null, late = null, from = 'hall', fight = false, paused = false, film = null, lum = 0, hush = false; // film = Regie der Kampfszene, hush = Himmel frei fuer sie
  // Bildrate: 60 beim Spielen, 30 im Stillstand, 15 hinter einem anderen Fenster. Sonst rechnet ein 144-Hz-Schirm jedes Bild voll.
  let drawn = 0, touched = 0, shade = 0, res = 1; const SLACK = 4;
  const travels = () => { const c = CAM[view]; return view !== 'gate' && c.cur.some((v, i) => Math.abs(v - c.to[i]) > (i < 4 ? .05 : .002)); };
  const rate = ms => !document.hasFocus() ? Q.by(5, 10, 15) : trans || fight || film || ms - touched < 3000 || travels() || view === 'gate' && Gate.warp > .01 ? Q.by(30, 60, 60) : ms - touched > 60000 ? Q.by(10, 15, 20) : Q.by(20, 30, 30);
  // Grafik weg: Handys tun das beim App-Wechsel, andere bei Ueberlast. Neu laden stellt alles sicher wieder her, danach steht der Spieler, wo er war.
  // Nur Verluste kurz nach dem Start, ohne App-Wechsel, sprechen gegen das Geraet: sie senken die Qualitaet, und erst der dritte in Folge gibt auf.
  function guard(cv) {
    let gone = false, seen = -1e9; const start = performance.now(), lit = () => document.visibilityState === 'visible'; document.addEventListener('visibilitychange', () => { seen = performance.now(); });
    setTimeout(() => { if (!gone) memo.set('gc_v2_lost', null); }, 90000); // lief so lange gut: fruehere Verluste zaehlen nicht mehr
    cv.addEventListener('webglcontextlost', e => {
      e.preventDefault(); if (gone) return; gone = paused = true; dispatchEvent(new Event('gc-lost')); document.getElementById('load')?.classList.remove('off'); if (typeof Ride !== 'undefined') Ride.halt(); const ms = performance.now(), away = !lit() || ms - seen < 5000; let n = 0;
      if (!away) { Q.drop(); if (ms - start < 90000) n = (Number(memo.get('gc_v2_lost')) || 0) + 1; } memo.set('gc_v2_lost', n); if (n > 2) return cb.lost?.();
      const deck = view === 'hall' && typeof Decks !== 'undefined' && Decks.key, tab = deck && document.querySelector('#deck [data-deck-tab].on')?.dataset.deckTab, at = document.getElementById('coord')?.value.match(/^\s*\d+:\d+/)?.[0].trim(), hash = deck ? '#' + deck + (/^[\w-]+$/.test(tab || '') ? '/' + tab : '') : '';
      memo.set('gc_v2_back', deck ? null : view === 'orbit' ? view : view === 'system' ? 'system ' + (at || '') : null);
      const go = () => home(() => { if (hash) history.replaceState(history.state, '', location.pathname + hash); setTimeout(() => location.reload(), 300); }); if (lit()) return go(); const wake = () => { if (!lit()) return; document.removeEventListener('visibilitychange', wake); go(); }; document.addEventListener('visibilitychange', wake); // im Hintergrund wird nicht geladen
    });
  }
  // Merkzettel ueber das Neuladen hinweg. Ist der Speicher gesperrt oder voll, traegt ihn der Name des Fensters, sonst zaehlte niemand mit und die Seite luede endlos
  const memo = (() => {
    const TAG = 'gc_v2:', read = () => { try { const o = window.name.startsWith(TAG) && JSON.parse(window.name.slice(TAG.length)); return o && typeof o === 'object' ? o : {}; } catch { return {}; } }, write = o => { if (Object.keys(o).length) window.name = TAG + JSON.stringify(o); else if (window.name.startsWith(TAG)) window.name = ''; };
    return {
      get(k) { const o = read(); if (k in o) return o[k]; try { return sessionStorage.getItem(k); } catch { return null; } },
      set(k, v) { const o = read(); delete o[k]; try { if (v === null) sessionStorage.removeItem(k); else sessionStorage.setItem(k, v); } catch { if (v !== null) o[k] = v; } write(o); }
    };
  })();
  // Vor dem Neuladen zurueck auf den Grundeintrag des Verlaufs: die Fenster von vorher gibt es danach nicht mehr, ihre Schritte der Zurueck-Taste waeren tot
  function home(then) {
    const n = history.state?.gc | 0; if (!n) return then(); let done = false; const end = e => { e?.stopImmediatePropagation?.(); if (done) return; done = true; removeEventListener('popstate', end, true); then(); };
    addEventListener('popstate', end, true); setTimeout(end, 700); history.go(-n);
  }
  function back() {
    const [v, at] = String(memo.get('gc_v2_back') || '').split(' '); memo.set('gc_v2_back', null); if (!v || location.hash) return; const c = document.getElementById('coord');
    if (at && c) { c.value = at; c.dispatchEvent(new Event('change')); } else document.querySelector(`#nav [data-v="${v}"]`)?.click();
  }
  function place(dt) {
    if (view === 'gate') return Gate.view(cam, dt, calm); if (view === 'ride') return arena?.view(cam, dt);
    if (film && view === 'colony') { const v = SC.colony.fog; v.near = 170; v.far = 560; lum = film(cam) || 0; return; } lum = 0;
    const c = CAM[view], f = calm ? 1 : 1 - Math.pow(.0016, dt); for (let i = 0; i < 6; i++) c.cur[i] += (c.to[i] - c.cur[i]) * f;
    const narrow = clamp(1.45 / cam.aspect, 1, 1.75), [x, y, z, d, a] = c.cur, wide = view === 'colony' ? smooth(125, 250, d) : 0, p = c.cur[5] - wide * .4, D = d * (focus || fight ? Math.min(narrow, 1.35) : mix(1, narrow, view === 'colony' ? .55 : .95)); cam.position.set(x + Math.sin(a) * Math.sin(p) * D, y + Math.cos(p) * D, z + Math.cos(a) * Math.sin(p) * D);
    if (view === 'colony') { const k = Math.max(1, D / 165), f = SC.colony.fog; f.near = 120 * k; f.far = 420 * k; }
    if (view === 'colony') cam.position.y = Math.max(cam.position.y, hgt(cam.position.x, cam.position.z) + 4);
    cam.lookAt(x, y, z); cam.clearViewOffset(); if (focus && !fight) { if (cam.aspect > 1) cam.setViewOffset(W, H, W * .17, 0, W, H); else cam.setViewOffset(W, H, 0, H * .22, W, H); }
  }
  // Im Regal am Handy steht ein Titan klein da: aufgeschlagen fuellt er den Platz, den Leiste und Tafel frei lassen
  function near(e, to) {
    let o = null; e.g.traverse(q => { if (q.userData.mood) o = q; }); if (!o) return; const flat = H < 520; e.g.updateWorldMatrix(true, true); const k = e.g.scale.x || 1, b = new T.Box3().setFromObject(o.userData.body || o), m = b.getSize(new T.Vector3()), R = m.length() / 2 / k * (o.userData.key !== 'void_titan' ? 1 : 1.28), /* er steht aufrecht und braucht mehr Hoehe */ y = (o.getWorldPosition(V).y - e.g.position.y) / k, d = R * NEAR[0];
    const up = cam.aspect <= 1; if (R > 0 && (up || flat)) { // er liegt zwischen Leiste (quer: Reitern) und Tafel (hochkant hoechstens 56 % hoch) oder Rand: gemessen, nicht geraten. px = Welt je Bildpunkt bei Abstand 1
      const a = (!up && document.querySelector('#deck .tabs') || document.querySelector('#deck .bar'))?.getBoundingClientRect().bottom || H * .16, s = up ? H * .44 : H - 6, px = 2 * Math.tan(cam.fov * Math.PI / 360) * clamp(1.45 / cam.aspect, 1, 1.35) / H, D = Math.max(m.length() / 2 / k * NEAR[+up], m.y / k / (Math.max(s - a, 70) * .84 * px));
      to[1] = e.g.position.y + (b.getCenter(V).y - e.g.position.y) / k + D * px * ((a + s) / 2 - H * (up ? .28 : .5)); to[3] = D; return;
    }
    if (!(R > 0) || d >= to[3]) return; to[1] = e.g.position.y + y + d * .13; to[3] = d;
  }
  const NEAR = [2.1, 2.7];
  const lim = () => { const c = CAM[view], h = c.home; c.to[0] = clamp(c.to[0], h[0] - c.pan[0], h[0] + c.pan[0]); c.to[2] = clamp(c.to[2], h[2] - c.pan[1], h[2] + c.pan[1]); c.to[4] = clamp(c.to[4], h[4] - c.az, h[4] + c.az); c.to[5] = clamp(c.to[5], c.pol[0], c.pol[1]); };
  function input(el) {
    const pt = new Map(), desk = new T.Plane(new T.Vector3(0, 1, 0), typeof Halls === 'undefined' ? 0 : -Halls.TY) /* Start und Anmeldung laden keine Hallen */; let moved = 0, gap = 0, grab = null, tag = null, swiped = false, ended = 0; // tag = Schild unter dem aufgesetzten Finger, swiped = diese Geste hat geschoben oder gezoomt und oeffnet nichts
    const pick = (e, soft) => { const b = el.getBoundingClientRect(); ray.setFromCamera(new T.Vector2((e.clientX - b.x) / b.width * 2 - 1, 1 - (e.clientY - b.y) / b.height * 2), cam); const L = []; SC[view].traverseVisible(o => { if (o.userData.pick) L.push(o); }); return ray.intersectObjects(L, false)[0]?.object.userData.pick || null; };
    const catchIt = e => { try { el.setPointerCapture(e.pointerId); } catch { } };
    const down = (e, q) => { pt.set(e.pointerId, [e.clientX, e.clientY, q]); gap = moved = 0; if (pt.size > 1) { tag = null; swiped = true; moved = 7; } grab = !q && view === 'hall' && Halls.now?.drag && !focus && pt.size === 1 ? pick(e)?.k : null; if (!q) catchIt(e); };
    const move = e => {
      const o = pt.get(e.pointerId); if (!o) { if (!focus && !fight && e.pointerType === 'mouse') hover(pick(e)); return; } if (e.pointerType === 'mouse' && !e.buttons) { pt.delete(e.pointerId); tag = null; return; }
      if (o[2] && pt.size === 1) { if (Math.hypot(e.clientX - o[0], e.clientY - o[1]) <= 12) return; pt.set(e.pointerId, [e.clientX, e.clientY]); tag = null; swiped = true; moved = 7; catchIt(e); return; } // ab hier schiebt der Finger, auch wenn er auf einem Schild begann
      const dx = e.clientX - o[0], dy = e.clientY - o[1]; pt.set(e.pointerId, [e.clientX, e.clientY]); moved += Math.abs(dx) + Math.abs(dy); if (focus && view === 'hall') Halls.turn(focus, dx); if (focus || fight) return;
      if (grab && Halls.now.at[grab]) { if (moved < 7) return; pick(e); if (ray.ray.intersectPlane(desk, V)) { const g = Halls.now.at[grab].g, [x, z] = Halls.spot(...Halls.pct(V.x, V.z)); g.position.set(x, Halls.TY + .5, z); } return; }
      const c = CAM[view]; if (pt.size === 2) { const [a, b] = [...pt.values()], g = Math.hypot(a[0] - b[0], a[1] - b[1]); if (gap) zoom((gap - g) * .35); gap = g; return; }
      if (moved > 6) { swiped = true; if (view === 'hall' && Halls.now.spec.scene === 'star') { const k = c.cur[3] / H * .75; c.to[0] = clamp(c.to[0] - dx * k, -c.pan[0], c.pan[0]); c.to[1] = clamp(c.to[1] + dy * k, -c.pan[1], c.pan[1]); } else if (view === 'colony' && !(e.buttons & 2)) { const k = c.cur[3] / H * 1.15, s = Math.sin(c.cur[4]), q = Math.cos(c.cur[4]); c.to[0] -= (dx * q + dy * s * 1.6) * k; c.to[2] -= (-dx * s + dy * q * 1.6) * k; } else { c.to[4] -= dx * .004; c.to[5] -= dy * .003; } lim(); cb.move?.(); }
    };
    const up = e => { const o = pt.get(e.pointerId); if (!o) return; pt.delete(e.pointerId); gap = 0; ended = e.timeStamp; if (o[2]) return; /* Tipp auf ein Schild: siehe unten */ const held = grab; grab = null; if (held && moved >= 7) { const g = Halls.now?.at[held]?.g; if (g) { g.position.y = Halls.TY; cb.drop?.(held, ...Halls.pct(g.position.x, g.position.z)); } return; } if (e.type === 'pointerup' && moved < 7 && !focus && !fight) cb.pick?.(pick(e), e); }; el.addEventListener('pointerdown', e => down(e)); el.addEventListener('pointermove', move); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up); el.addEventListener('contextmenu', e => e.preventDefault());
    const over = f => e => { if (e.target !== el && pt.has(e.pointerId)) f(e); }; addEventListener('pointermove', over(move)); addEventListener('pointerup', over(up)); addEventListener('pointercancel', over(up)); addEventListener('contextmenu', e => { if (e.target.closest?.('#labels .tag')) e.preventDefault(); });
    const zoom = d => { const c = CAM[view]; c.to[3] = clamp(c.to[3] + d, c.min, c.max); if (view !== 'hall') cb.move?.(); }; // stays in the scene: only the buttons change the view
    // Gleitet die Kamera, rutscht das Schild unter dem Finger weg und der Browser meldet den Klick woanders oder gar nicht: es zaehlt das Schild, auf dem der Finger aufsetzte
    addEventListener('pointerdown', e => { const q = e.target.closest?.('#labels .tag'); if (e.isPrimary !== false) { pt.clear(); swiped = false; tag = q ? { q, x: e.clientX, y: e.clientY, at: e.timeStamp } : null; } if (q) down(e, true); }, true); addEventListener('pointercancel', () => { tag = null; }, true);
    addEventListener('pointerup', e => { const g = tag; if (!g || e.isPrimary === false) return; if (e.button > 0 || Math.hypot(e.clientX - g.x, e.clientY - g.y) > 12 || e.timeStamp - g.at > 700) { tag = null; return; } setTimeout(() => { if (tag !== g) return; tag = null; if (g.q.isConnected) g.q.click(); }, 90); }, true);
    addEventListener('click', e => { if (!e.isTrusted || !e.detail) return; if (swiped && e.timeStamp - ended < 500) { e.preventDefault(); e.stopImmediatePropagation(); return; } if (!tag) return; const g = tag; tag = null; if (g.q.contains(e.target)) return; e.preventDefault(); e.stopImmediatePropagation(); if (g.q.isConnected) g.q.click(); }, true);
    addEventListener('wheel', e => { if (focus || fight || e.target !== el && !e.target.closest?.('#labels')) return; e.preventDefault(); if (e.ctrlKey) return; zoom(clamp(e.deltaY, -120, 120) * CAM[view].home[3] * .0011); }, { passive: false });
  }
  function hover(p) { const k = p && p.t + (p.k || ''); if (k === hov) return; hov = k; r.domElement.style.cursor = p ? 'pointer' : 'grab'; cb.hover?.(p); }

  // ---------- Takt ----------
  let last = 0, T0 = 0, trans = null, held = false;
  // Schattenausschnitt folgt dem Blick: kleine Karte, trotzdem scharf. test prueft nur, ob der jetzige Ausschnitt noch reicht.
  const seen = [new T.Vector3(), new T.Vector3(), new T.Vector3()], ray3 = new T.Vector3(), basis = new T.Matrix4();
  function fit(sun, test) {
    const [ax, ay, az] = seen, sc = sun.shadow.camera; cam.updateMatrixWorld(); basis.lookAt(sun.position, sun.target.position, sc.up).extractBasis(ax, ay, az); let l = 1e9, q = -1e9, b = 1e9, u = -1e9;
    for (let i = 0; i < 9; i++) { ray3.set(i % 3 - 1, (i / 3 | 0) - 1, .5).unproject(cam).sub(cam.position).normalize();
      for (const y of [-4, 26]) { const k = ray3.y < -.001 || cam.position.y < y ? (y - cam.position.y) / ray3.y : 300, d = k > 0 ? Math.min(k, 300) : 300, x = clamp(cam.position.x + ray3.x * d, -125, 125), z = clamp(cam.position.z + ray3.z * d, -100, 80); V.set(x, y, z).sub(sun.position); const e = V.dot(ax), f = V.dot(ay); l = Math.min(l, e); q = Math.max(q, e); b = Math.min(b, f); u = Math.max(u, f); } }
    l = Math.max(l, -108); q = Math.min(q, 108); b = Math.max(b, -78); u = Math.min(u, 78); if (test) return l >= sc.left && q <= sc.right && b >= sc.bottom && u <= sc.top;
    const g = v => Math.ceil((v + 10) / 8) * 8; sc.right = Math.min(108, g(q)); sc.left = -Math.min(108, g(-l)); sc.top = Math.min(78, g(u)); sc.bottom = -Math.min(78, g(-b)); sc.updateProjectionMatrix(); return true;
  }
  function tickColony(t, dt) {
    tickAir(t); U.top.value = land.top; const c = col; day = calm ? .18 : typeof Life !== 'undefined' ? Life.clock(t) : (.12 + t / 240) % 1; const e = Math.sin(day * TAU), night = smooth(.12, -.22, e), az = day * TAU; // Tag, Abend, Nacht
    const dir = new T.Vector3(Math.cos(az) * .9, Math.max(e, 0) * .8 + .16, -.34 + Math.sin(az * 2) * .12).normalize(), ns = V.set(-.5, .62, .3).normalize(); c.u.sun.value.set(Math.cos(az) * .9, e * .8 + .02, -.34); c.u.night.value = night;
    const L = night > .5 ? ns : dir, warm = 1 - smooth(.05, .6, e); c.sun.position.copy(L).multiplyScalar(190).add(c.sun.target.position.set(0, 0, -10)); c.sun.color.set(night > .5 ? '#8fb4ff' : land.sun).lerp(C3('#ff8a45'), night > .5 ? 0 : warm * .55); c.sun.intensity = night > .5 ? mix(0, 1.05, smooth(.5, 1, night)) : mix(3.1, 0, smooth(0, .5, night)); c.hemi.intensity = mix(.62, .3, night) * AMB;
    ENVM.forEach(k => { MAT[k].envMapIntensity = mix(.95, .16, night); }); c.gmat.envMapIntensity = mix(.65, .12, night); c.dim.forEach(m => { m.envMapIntensity = c.gmat.envMapIntensity; }); c.gmat.emissiveIntensity = mix(.0, .85, night) + warm * .12; MAT.win.emissiveIntensity = mix(.35, 2.6, Math.max(night, warm * .5)); MAT.wht.emissiveIntensity = mix(1.2, 6, night);
    c.s.fog.color.set(land.hor).multiplyScalar(mix(.92, .05, night)); post.fin.uniforms.ex.value = mix(.86 * (land.ex || 1), 1.28, night);
    for (const k in c.b) { const b = c.b[k]; b.a.forEach(([o, f]) => f(t, dt, o)); if (b.pop > 0) { b.pop = Math.max(0, b.pop - dt * .9); const q = 1 - b.pop; b.g.scale.y = q < 1 ? 1 - Math.pow(1 - q, 3) * Math.cos(q * 9) : 1; } }
    c.flows.forEach(f => { const A = f.im.instanceMatrix.array, w = f.way; for (let i = 0; i < f.cnt; i++) { const u = (i / f.cnt + t * 3.4 / f.L) % 1, q = u * 120, j = Math.min(119, q | 0), e = q - j, n = i * 16, k = j * 3; A[n] = A[n + 5] = A[n + 10] = .75 + .25 * Math.sin(u * Math.PI); A[n + 12] = mix(w[k], w[k + 3], e); A[n + 13] = mix(w[k + 1], w[k + 4], e); A[n + 14] = mix(w[k + 2], w[k + 5], e); } f.im.instanceMatrix.needsUpdate = true; });
    for (const q of c.cars) { q.t = (q.t + q.v * dt / q.l.len) % 1; const h = .8 / q.l.len; along(q.l, q.t - h, 0, q.o.position); along(q.l, q.t + h, 0, V); const y = (q.o.position.y + V.y) / 2, x = (q.o.position.x + V.x) / 2, z = (q.o.position.z + V.z) / 2; q.o.lookAt(V); q.o.rotateY(Math.PI); q.o.position.set(x, y + .06, z); }
    c.drones.forEach((q, i) => { q.t = (q.t + q.v * dt / q.l.len) % 1; along(q.l, q.t, 6.6, q.o.position); q.o.position.y += Math.sin(t * 2 + i) * .25; q.o.rotation.y = t * 2 + i; });
    c.smoke.forEach(({ o, p, i }) => { const u = (t * .17 + i / 6) % 1; o.position.set(p.x + u * u * 6, p.y + u * 11, p.z - u * 1.5); o.scale.setScalar(1.8 + u * 7); o.material.opacity = .5 * Math.sin(Math.PI * Math.min(1, u * 1.1)) * (1 - u); o.material.color.setScalar(mix(.95, .16, night)); });
    const w = c.wx.geometry.attributes.position; for (let i = 0; i < w.count; i++) { let x = w.getX(i), y = w.getY(i), z = w.getZ(i); if (land.wx === 'dust') { x += dt * (7 + i % 5 * 2); y += Math.sin(t + i) * dt; } else if (land.wx === 'snow') { y -= dt * (3 + i % 4); x += Math.sin(t * .8 + i) * dt * 1.6; } else { y += dt * .5; x += Math.sin(t * .5 + i) * dt; } if (x > 80) x -= 160; if (y < 0) y += 46; if (y > 46) y -= 46; w.setXYZ(i, x, y, z); } w.needsUpdate = true;
    c.shield.material.uniforms.k.value = mix(.5, 1, night); if (typeof Dig !== 'undefined') Dig.tick(t, dt, night); if (typeof Life !== 'undefined') Life.tick(t, dt, night, e, cam, hush); if (typeof Show !== 'undefined') Show.tick(c.s, dt); if (typeof War !== 'undefined') War.tick(t, dt); if (lum) post.fin.uniforms.ex.value *= 1 + lum;
    for (const a of air.values()) a.g.visible = !hush; for (const q of c.drones) q.o.visible = !hush; if (c.lev) c.lev.visible = !hush; c.ship.visible = c.jet.visible = !hush && built('orbital_shipyard'); if (!hush) c.shield.visible = built('shield_generator');
    c.levHit.visible = !!c.lev; if (c.lev) { const path = (v, o) => o.set(Math.sin(v * .1) * 50, 48 + Math.sin(v * .29) * 2, -52 + Math.cos(v * .1) * 7) /* ueber den hoechsten Daechern, unter den Flugbahnen */; c.lev.userData.roam(t, path, cam.position); c.levHit.position.copy(c.lev.position); }
    // Landeanflug
    if (c.ship.visible) { // anfliegen, vor der Werft wenden, rueckwaerts eindocken, vorwaerts wieder hinaus: nie ueber der Stadt
      const u = (t / 36) % 1, [px, pz, , ph] = PLACE.orbital_shipyard, a = clamp(u / .24), b = smooth(.24, .33, u), d = smooth(.33, .5, u), l = clamp((u - .72) / .28), dz = u < .33 ? mix(150, 36, 1 - (1 - a) ** 2) : u < .72 ? 36 * (1 - d) : l * l * 170, low = u < .5 ? 1 - smooth(.47, .5, u) : smooth(.68, .72, u), up = Math.max(0, dz - 13) * .72;
      c.ship.position.set(px, ph + DOCK + low * 1.6 + up, pz + dz); c.ship.rotation.set(u > .72 ? .14 * Math.min(1, up / 9) : a < 1 ? -.1 * (1 - a) : 0, Math.PI * b, 0); c.jet.position.copy(c.ship.position).add(V.set(0, -1.2, 0)); c.jet.material.opacity = low * .9; }
    const f = focus || (hov?.[0] === 'b' ? hov.slice(1) : null) || sel; c.ring.visible = !!f && !!c.b[f]; if (c.ring.visible) { const [x, z, R, h] = PLACE[f]; c.ring.position.set(x, h + .35, z); c.ring.scale.setScalar(R * (1.02 + Math.sin(t * 4) * .015)); }
    for (const k in c.busy) { const g = c.busy[k]; if (g.tick) { g.tick(t, dt); continue; } g.sc.position.y = (Math.sin(t * 1.3) * .5 + .5) * g.h; g.sp.forEach((o, i) => { const a = t * .7 + i * 2.1; o.position.set(Math.cos(a) * g.R * .8, (Math.sin(t * .6 + i * 2) * .5 + .5) * g.h, Math.sin(a) * g.R * .8); o.material.opacity = Math.random() < .55 ? 1 : .15; }); }
    if (t - shade > (!document.hasFocus() || performance.now() - touched > 60000 ? 2 : Q.by(2, .25, .12)) || t < shade || Q.l && !fit(c.sun, true)) { shade = t; if (Q.l) fit(c.sun); r.shadowMap.needsUpdate = true; }
    if (c.loose && !trans && !Object.values(c.b).some(b => b.pop > 0)) fuse(false); else c.jobs.shift()?.(); scope(Q.l && r.shadowMap.needsUpdate);
  }
  function tickOrbit(t, dt) { tickAir(t); U.top.value = 0; Space.tickOrbit(t, dt, air, hov, SLOT); post.fin.uniforms.ex.value = 1; ENVM.forEach(k => { MAT[k].envMapIntensity = 1; }); MAT.win.emissiveIntensity = 1.6; }
  function tickSystem(t, dt) {
    U.top.value = 0;
    for (const id in sy.b) { const e = sy.b[id]; if (e.eat) { const mood = e.eat.userData.mood; mood.hit = Math.min(1, e.hit || 0); if (!e.dead) mood.dead = 0; e.eat.userData.face(cam.position, t); e.eat.userData.tick(t); const s = (e.big || 1) * (e.hit > 0 ? 1 + Math.sin(e.hit * 60) * .05 * e.hit : 1); e.hit = Math.max(0, (e.hit || 0) - dt * 2); 
      if (e.dead) { if (!e.junk) { e.dT = e.init ? 9 : 0; const k = new Kit(), q = rng(5); for (let i = 0; i < 34; i++) { const w = q() * TAU, d = 2 + q() * 8; k.add(i % 5 ? 'dark' : 'hot', G.bev(.4 + q() * 1.8, .3 + q(), .5 + q() * 1.6, .15), Math.cos(w) * d, (q() - .5) * 7, Math.sin(w) * d, q() * 3, q() * 3, 0); } e.junk = k.build(false); e.g.add(e.junk); e.boom = [halo('#ffd9a0', 1, 1), halo('#ff6a2a', 1, 1)]; e.g.add(...e.boom); }
        e.dT += dt; const u = Math.min(1, e.dT / 2.4), v = clamp((e.dT - 2.1) / 2.2); e.eat.userData.mood.dead = Math.max(.001, u); e.eat.visible = u < 1; e.junk.visible = u >= .8; e.junk.scale.setScalar(.15 + .85 * (1 - Math.pow(1 - v, 3))); e.junk.rotation.set(t * .05, t * .09, 0); e.boom.forEach((h, i) => { h.scale.setScalar(4 + (i ? 70 : 46) * Math.pow(u, 5) * (1 - v)); h.material.opacity = u * (1 - v); }); } else e.eat.scale.setScalar(s); e.init = false; } }
    Space.tickSystem(t, dt, cam, fight);
    const k = focus || (hov?.[0] === 'p' ? hov.slice(1) : null) || sel, e = k && sy.b[k]; sy.ring.visible = !!e && !fight; if (sy.ring.visible) { sy.ring.position.copy(e.g.position); sy.ring.quaternion.copy(cam.quaternion); sy.ring.scale.setScalar(e.R * 1.5); }
    sy.beams.children.slice().forEach(b => { b.userData.l -= dt * 2.2; b.material.opacity = Math.max(0, b.userData.l); if (b.userData.l <= 0) { sy.beams.remove(b); b.geometry?.type !== 'x' && b.geometry.dispose(); } }); sy.wing.visible = fight; if (fight) sy.wing.children.forEach((o, i) => { o.position.y = o.userData.y + Math.sin(t * 1.4 + i) * .16; });
    post.fin.uniforms.ex.value = 1; ENVM.forEach(k => { MAT[k].envMapIntensity = .8; }); MAT.win.emissiveIntensity = 1.6;
  }
  function tickHall(t, dt) { U.top.value = 0; Halls.tick(t, dt); const e = Halls.now.at[focus || (hov?.[0] === 'h' ? hov.slice(1) : '')]; if (e && !focus) e.g.scale.multiplyScalar(1.05); post.fin.uniforms.ex.value = 1.05; ENVM.forEach(k => { MAT[k].envMapIntensity = .75; }); MAT.win.emissiveIntensity = 1.4; }
  function tickGate(t, dt) { Gate.tick(t, dt); U.top.value = 0; post.fin.uniforms.ex.value = 1.05 + Gate.warp * .5; ENVM.forEach(k => { MAT[k].envMapIntensity = .8; }); MAT.win.emissiveIntensity = 1.8; }
  const TICK = { gate: tickGate, hall: tickHall, colony: tickColony, orbit: tickOrbit, system: tickSystem, ride: (t, dt) => arena?.tick(t, dt) };
  // ---------- Erster Besuch ----------
  // Der Treiber uebersetzt Grafikprogramme nebenher, solange niemand nach dem Ergebnis fragt; three fragt sofort und haelt damit die Seite
  // sekundenlang an. Deshalb: Quelltexte an Doppelgaengern mitschreiben, alle zugleich uebersetzen lassen, warten, danach erst zeichnen.
  let hold = false, cold = false; const COLD = 'gc_v2_shader';
  function brew(s, c) {
    const gl = r.getContext(), ext = gl.getExtension('KHR_parallel_shader_compile'); if (!ext) return Promise.resolve();
    const src = new WeakMap(), out = new Map(), twin = new Map(), old = [], own = [], swap = (n, f) => { own.push(n); gl[n] = f; };
    try {
      swap('shaderSource', (h, t) => src.set(h, t)); swap('compileShader', () => {}); swap('linkProgram', p => { const q = gl.getAttachedShaders(p).map(h => src.get(h)); out.set(q.join(), q); }); swap('getProgramParameter', (p, k) => k === gl.LINK_STATUS); swap('getShaderParameter', () => true); swap('getProgramInfoLog', () => ''); swap('getShaderInfoLog', () => '');
      s.traverse(e => { if (!e.material) return; const M = [].concat(e.material).map(m => { if (!twin.has(m)) { const q = m.clone(); q.onBeforeCompile = m.onBeforeCompile; q.customProgramCacheKey = m.customProgramCacheKey; twin.set(m, q); } return twin.get(m); }); old.push([e, e.material]); e.material = Array.isArray(e.material) ? M : M[0]; }); r.compile(s, c);
    } finally { for (const [e, m] of old) e.material = m; twin.forEach(q => q.dispose()); for (const n of own) delete gl[n]; }
    const run = [...out.values()].map(L => { const p = gl.createProgram(), H = L.map((t, i) => { const h = gl.createShader(i ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER); gl.shaderSource(h, t); gl.compileShader(h); gl.attachShader(p, h); return h; }); gl.linkProgram(p); return [p, H]; });
    return new Promise(done => { const end = performance.now() + 15000; (function look() { if (performance.now() < end && run.some(([p]) => !gl.getProgramParameter(p, ext.COMPLETION_STATUS_KHR))) return setTimeout(look, 40); done(() => { for (const [p, H] of run) { gl.deleteProgram(p); H.forEach(h => gl.deleteShader(h)); } }); })(); });
  }
  const lone = (...M) => { const s = new T.Scene(), g = new T.PlaneGeometry(.01, .01); M.forEach(m => s.add(new T.Mesh(g, m))); return s; };
  function frame(ms) {
    requestAnimationFrame(frame); const gap = (ms - last) / 1000; last = ms; if (paused || hold) { drawn = ms; return; }
    if (ms - drawn < 1000 / rate(ms) - SLACK) return; const raw = (ms - drawn) / 1000; drawn = ms; const dt = Math.min(.1, raw), rt = Math.min(.3, raw); if (!SC[view]) return; T0 += dt; U.time.value = T0; frameN++;
    if (trans) { fadeV = Math.min(1, fadeV + rt * (calm ? 99 : 9)); if (fadeV >= 1 && !held) { const f = trans; trans = null; f(); } } else fadeV = Math.max(0, fadeV - rt * (calm ? 99 : 3.4));
    if (gap < .2 && document.visibilityState === 'visible' && document.hasFocus()) { slow = gap > .04 ? slow + 1 : Math.max(0, slow - .5); if (slow > 70 && Q.auto) { slow = 0; if (res > Q.by(.5, .7, .85)) { dpr = res * .82; resize(); } else if (Q.drop()) { dpr = full(); resize(); } } }
    place(rt); TICK[view](T0, dt); post.fin.uniforms.fade.value = smooth(0, 1, fadeV); post.fin.uniforms.time.value = T0 % 10;
    post.render(SC[view], cam); paintLabels();
  }
  // Schilder in den Hallen weichen einander aus und bleiben im Bild
  let tick = 0, ease = 1, eased = 0, nth = 0; const taken = [];
  // Oben und unten alles voll: der naechste freie Platz zwischen Reitern und Fusszeile, auch ein Stueck daneben
  function berth(l, x, y, a, b, left) {
    for (const gap of [2, -3]) { // erst mit Abstand, dann Kante an Kante
      let best = null, cost = 1e9; for (let to = b; to >= a; to -= 6) for (let s = -132; s <= 132; s += 22) { const u = clamp(x + s, left, W - l.w / 2 - 6), c = Math.hypot((u - x) * 1.3, to - y); if (c < cost && !taken.some(q => Math.abs(q[0] - u) < (q[2] + l.w) / 2 + gap && Math.abs(q[1] - to) < (q[3] + l.h) / 2 + gap)) { best = [u, to]; cost = c; } }
      if (best) return best;
    }
    return null;
  }
  let busy = 0; function dodge(l, x, y) {
    if (l.w) x = l.w > W - 12 ? W / 2 : clamp(x, l.w / 2 + 6, W - l.w / 2 - 6); else return [x, y]; const lid = Halls.now?.lid || 0, low = (H <= 520 && W > H || lid) && !Halls.now?.tree, post = low && Halls.now?.spec.scene === 'table'; if (post) x = Math.max(x, l.w / 2 + 136);
    let to = y, dx = 0, aside = null; const free = x, side = () => { x = W <= 820 && busy && !Halls.now?.grid && to > 190 && to < 262 ? Math.min(free, W - 142 - l.w / 2) : free; }; /* auf dem Handy sitzt rechts oben die Auftragsliste */ side(); let way = Halls.now?.spec.scene === 'table' ? 1 : -1; const seek = () => { to = y; side(); for (let i = 0; i < 14; i++) { const hit = taken.find(q => Math.abs(q[0] - x) < (q[2] + l.w) / 2 + 3 && Math.abs(q[1] - to) < (q[3] + l.h) / 2 + 2); if (!hit) break; to = hit[1] + way * ((hit[3] + l.h) / 2 + 2.5); side(); } }; seek();
    if (low) { const a = (lid ? lid + 2 : Halls.now?.spec.tabs && !post ? 156 : 110) + l.h / 2, b = H - (Halls.now?.floor ? Halls.now.floor + 3 : 64) - l.h / 2, out = () => Math.max(0, a - to, to - b), was = out(); if (was) { way = -way; seek(); if (out() >= was) { way = -way; seek(); } if (out() && y > a - 60 && y < b + 60) { aside = berth(l, x, y, a, b, post ? l.w / 2 + 136 : l.w / 2 + 6); if (!aside) return null; dx = aside[0] - x; to = aside[1]; } } } // Handy: nicht unter Reiter oder Fusszeile ausweichen, wenn die andere Richtung frei ist
   
    taken.push([x + dx, to, l.w, l.h]); l.up = l.up === undefined ? to - y : l.up + (to - y - l.up) * ease; l.off = l.off === undefined ? dx : l.off + (dx - l.off) * ease; return [x + l.off, y + l.up];
  }
  // Flottenschilder in System und Umlaufbahn: starten mehrere am selben Planeten, stehen sie uebereinander statt aufeinander
  function queue(l, x, y, all, soft) {
    if (all || !l.w) { l.w = l.el.offsetWidth; l.h = l.el.offsetHeight; } let to = y; for (let i = 0; i < 14; i++) { const q = taken.find(q => Math.abs(q[0] - x) < (q[2] + l.w) / 2 + 3 && Math.abs(q[1] - to) < (q[3] + l.h) / 2 + 1); if (!q) break; to = q[1] - (q[3] + l.h) / 2 - 2; }
    taken.push([x, to, l.w, l.h]); l.up = l.up === undefined ? to - y : l.up + (to - y - l.up) * soft; return y + l.up;
  }
  // Gebaeudeschilder am Handy, hoch und quer: das vordere bleibt ueber seinem Haus, die dahinter nehmen den naechsten freien Platz daneben. Der Platz haengt am Haus,
  // nicht am Schirm, und wird weich gewechselt. Ist im Umkreis nichts frei, bleibt das Schild weg; das Haus selbst laesst sich weiter antippen.
  const GAP = 6, FAR = 56, SPOTS = [0, -12, -24, -36, -48, 12, 24].flatMap(y => [0, 14, -14, 28, -28, 42, -42].map(x => [x, y, Math.hypot(x * 1.2, y > 0 ? y * 1.6 : y)])).filter(e => e[2] < 53).sort((a, b) => a[2] - b[2]);
  const row = [], hud = []; let rail = null, close = false, tall = false, trip = false;
  const hits = (q, x, y, l, gap = GAP) => Math.abs(q[0] - x) < (q[2] + l.w) / 2 + gap && Math.abs(q[1] - y) < (q[3] + l.h) / 2 + gap;
  function panels() { // Planetenleiste links und die Anzeigen, unter denen kein Schild liegen soll
    const q = document.getElementById('worlds')?.getBoundingClientRect(); rail = q?.width && q.left < 40 && q.height > q.width ? [q.right + 4, q.top - 14, q.bottom + 14] : null;
    hud.length = 0; for (const id of [rail ? '' : 'worlds', 'top', 'jobs', 'nav', 'goal', 'gift']) { const e = document.getElementById(id)?.getBoundingClientRect(); if (e?.width) hud.push([e.left + e.width / 2, e.top + e.height / 2, e.width, e.height]); }
  }
  function stack(at, soft, trip) {
    row.sort((a, b) => b.aim - a.aim || a.z - b.z); for (const { l, x: x0, y, aim } of row) {
      const on = l.el.style.visibility === 'visible', was = 'bare' in l.el.dataset; if (!on) l.spot = null; const keep = l.spot;
      const settled = keep && !trip, plan = w => { // Platz fuer ein Schild dieser Breite; wer schon steht, darf etwas enger stehen bleiben, sonst blinkt er an der Grenze
        const half = w / 2, m = half + (aim ? 12 : 4), edge = q => 2 * m > W ? W / 2 : clamp(q, m, W - m), o = { w, h: l.h }; let x = edge(x0), by = 0;
        if (rail) { by = smooth(rail[1] - 40, rail[1], y) * (1 - smooth(rail[2], rail[2] + 40, y)); const to = rail[0] + half + (aim ? 8 : 0); if (x < to) x = mix(x, to, by); else if (x - to > 42) by = 0; }
        const clear = ([dx, dy]) => !hud.some(q => hits(q, x + dx, y + dy, o)), free = ([dx, dy], gap = GAP, far = FAR) => (by === 0 || dx >= 0) && edge(x + dx) === x + dx && Math.hypot(Math.max(0, Math.abs(x + dx - x0) - half), dy) <= far && !taken.some(q => hits(q, x + dx, y + dy, o, gap)) && clear([dx, dy]);
        const mine = settled && was === (w !== l.full) ? keep : null, slack = mine ? 14 : 0; let to = x0 >= -slack && x0 <= W + slack || aim ? SPOTS.find(e => free(e)) : null; if (mine && mine !== to && (to ? mine[2] < to[2] + 10 && free(mine) : x0 >= -slack && x0 <= W + slack && free(mine, 4, FAR + 14))) to = mine; // nicht bei jeder Kleinigkeit zurueckspringen
        return { x, to, w, clear };
      };
      const full = plan(l.full); let p = full; if (!full.to) l.tight = at; if (close && !aim && l.full > l.mini + 20 && (!full.to || on && was && !trip && at - l.tight < 400)) p = plan(l.mini); // kein Platz fuer den Namen: nur die Stufe
      if (!p.to && settled && at - l.since < 500 && x0 >= -14 && x0 <= W + 14) { const q = plan(l.w); if (q.clear(keep)) { p = q; p.to = keep; } } // eben erst erschienen: kurz stehen lassen, nur nicht unter einer Anzeige
      if (!p.to && aim) p.to = SPOTS[0]; const { x, to, w } = p; if (!to) l.gone = at; if (!to || !on && !trip && at - l.gone < 250) { l.el.style.visibility = 'hidden'; l.spot = null; continue; }
      const bare = w !== l.full; if (bare !== was) { if (bare) l.el.dataset.bare = ''; else delete l.el.dataset.bare; }
      if (!on) { l.since = at; l.dx = to[0]; l.dy = to[1]; } else { if (bare !== was) l.dx += l.x + (l.w - w) / 2 - x; /* die Stufe bleibt stehen, der Name kommt oder geht */ l.dx += (to[0] - l.dx) * soft; l.dy += (to[1] - l.dy) * soft; } l.spot = to; l.w = w; l.x = x;
      taken.push([x + to[0], y + to[1], w, l.h]); l.el.style.visibility = 'visible'; l.el.style.transform = `translate(-50%,-50%) translate(${(x + l.dx).toFixed(1)}px,${(y + l.dy).toFixed(1)}px)`;
    } row.length = 0;
  }
  function paintLabels() {
    taken.length = 0; const at = performance.now(), gone = Math.min(500, at - eased), town = view === 'colony', fresh = !town && view !== 'hall' && nth++ % 30 === 0, was = tall; tall = town && (cam.aspect < .8 || H <= 520); /* Handy hoch wie quer */ eased = at; if (was && !tall) for (const l of labels.values()) l.spot = null;
    const near = tall && CAM.colony.cur[3] < (close ? 78 : 74); if (tall !== was || near !== close) { const e = document.getElementById('labels')?.classList; e?.toggle('tall', tall); e?.toggle('close', close = near); for (const l of labels.values()) if (l.t === 'b' && l.el.dataset) delete l.el.dataset.bare; if (town) tick = 0; } // nah dran stehen die Namen dabei
    if (view === 'hall' || town) { const all = tick++ % 30 === 0; ease = 1 - Math.exp(-gone / 70); if (all && !town) busy = document.getElementById('jobs')?.offsetWidth; if (all && tall) panels(); for (const l of labels.values()) if (town ? (tall || l.t === 'b' && l.el.classList.contains('aim')) && (all || !l.w || l.cls !== l.el.className) : all || !l.w) { l.cls = l.el.className; l.w = l.el.offsetWidth; l.h = l.el.offsetHeight; if (tall && l.t === 'b') { l.mini = l.el.querySelector('b')?.offsetWidth || l.w; if (!('bare' in l.el.dataset)) l.name = l.w - l.mini; l.full = l.mini + l.name; } } } // neue Schilder sofort messen, auf langsamen Rechnern gleich schnell ausweichen
    for (const [k, l] of labels) { let v = null; if (l.view === view && !fight && !(l.t === 'p' && !sy.b?.[l.k])) { if (l.t === 'b' && view === 'colony') { const b = col.b[l.k]; if (b) v = V.set(b.g.position.x, b.g.position.y + Math.min(b.top, 24) + 1.6, b.g.position.z); } else if (l.t === 'b') { v = V.copy(orb.st.position); v.y += 17; } else if (l.t === 'titan') { if (!col.levAway) { v = V.copy(col.levHit.position); v.y += 6; } } else if (l.t === 'dig') { const p = Dig.at(l.k); if (p) v = V.copy(p); } else if (l.t === 'air') { const e = view === 'system' ? sy.fl.get(l.k) : air.get(l.k); if (e) { v = V.copy(e.g.position); v.y += view === 'system' ? 3.4 : 4.6; } } else if (l.t === 'ship') { v = V.copy(orb.ships[l.k].g.position); v.y -= 4.2 * SLOT[l.k][3]; } else if (l.t === 'h') { const e = Halls.now?.at[l.k]; if (e) { v = V.copy(e.g.position); if (Halls.now.spec.scene === 'table') v.z += 3.2; else v.y += Halls.now.tree ? -2.75 : Halls.now.spec.scene === 'star' ? -2.6 : e.top + .5; } } else if (l.t === 'p') { const e = sy.b[l.k]; v = V.copy(e.g.position).addScaledVector(ray3.set(0, 1, 0).applyQuaternion(cam.quaternion), -e.R * 1.12 - 2.6); } }
      if (v) { v.project(cam); const must = l.t === 'b' && v.z <= 1 && l.el.classList.contains('aim'); /* das naechste Ziel zeigt sein Schild am Rand, auch wenn das Haus daneben liegt */ if (must) v.y = clamp(v.y, -.5, .6); else if (v.z > 1 || Math.abs(v.x) > 1.1 || Math.abs(v.y) > 1.1) v = null; } if (!v || focus) { l.el.style.visibility = 'hidden'; continue; } let x = (v.x * .5 + .5) * W, y = (.5 - v.y * .5) * H; if (l.t === 'h') { if (Halls.now.tree && y < (W <= 820 ? 232 : 60)) { l.el.style.visibility = 'hidden'; continue; } const spot = dodge(l, x, y); if (!spot) { l.el.style.visibility = 'hidden'; continue; } /* nirgends Platz: der Gegenstand selbst laesst sich weiter antippen */ [x, y] = spot; } else if (l.t === 'b' && town) { const aim = l.el.classList.contains('aim'); if (tall) { l.el.style.zIndex = 1000 - v.z * 900 | 0; row.push({ l, x, y, z: v.z, aim }); continue; } if (aim && W > l.w + 24) x = clamp(x, l.w / 2 + 12, W - l.w / 2 - 12); } else if (l.t === 'air' && !town) y = queue(l, x, y, fresh, 1 - Math.exp(-gone / 90)); else if (l.t === 'p') { l.w ||= l.el.offsetWidth; const m = l.w / 2 + 4; if (W > 2 * m) x = clamp(x, m, W - m); } l.el.style.visibility = 'visible'; l.el.style.transform = `translate(-50%,-50%) translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`; l.el.style.zIndex = 1000 - v.z * 900 | 0; }
    if (focus || !town) trip = true; else if (trip) trip = CAM.colony.to.some((v, i) => Math.abs(v - CAM.colony.cur[i]) > .05); // nach einer Kamerafahrt stehen die Schilder ohne Wartezeit da
    if (row.length) stack(at, 1 - Math.exp(-gone / 120), trip);
  }
  const full = () => Math.min(devicePixelRatio || 1, Q.by(1.3, 1.4, 1.6));
  function resize() { const e = r.domElement; W = e.clientWidth || innerWidth; H = e.clientHeight || innerHeight; res = Math.min(dpr, Math.max(.5, Math.sqrt(Q.by(.8e6, 2.1e6, 3.7e6) / (W * H)))); r.setPixelRatio(1); r.setSize(Math.round(W * res), Math.round(H * res), false); post.size(Math.round(W * res), Math.round(H * res), Q.by(0, 2, 4)); cam.aspect = W / H; cam.fov = cam.aspect < .8 ? 52 : 40; cam.updateProjectionMatrix(); stand(); }

  // Titan am Himmel, solange einer das eigene System belagert
  function sky(key) { const was = col.lev?.userData.key; if (was === key || !key && !was) return; if (col.lev) { col.s.remove(col.lev); freeTitans(col.lev); col.lev = null; } if (key && Mesh.has(key)) { col.lev = titan(key, 17); col.s.add(col.lev); } }
  // ---------- Kleine Bilder aus denselben Modellen ----------
  const thumbs = {}, thumbId = (kind, key, w = 288, h, yaw, tilt = .12, zoom = 1) => [kind, key, w, yaw, tilt, zoom].join();
  const GAMMA = Uint8Array.from({ length: 256 }, (_, i) => Math.pow(i / 255, 1 / 2.1) * 255);
  const paintThumb = (d, w, h) => canvas(w, h, g => { const im = g.createImageData(w, h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = ((h - 1 - y) * w + x) * 4, j = (y * w + x) * 4; for (let q = 0; q < 3; q++) im.data[j + q] = GAMMA[d[i + q]]; im.data[j + 3] = 255; } g.putImageData(im, 0, 0); });
  const picScene = () => { const s = new T.Scene(); s.environment = SC.envSpace; const l = new T.DirectionalLight('#fff0dc', 3); l.position.set(-3, 4, 4); s.add(l, new T.HemisphereLight('#88a8d8', '#40302a', .9 * AMB)); return s; };
  function setPic(kind, key, w = 288, h = 200, yaw, tilt = .12, zoom = 1) {
    const s = picScene(), c = new T.PerspectiveCamera(28, w / h, .1, 400); let o;
    if (kind === 'ship') { o = craft(key); o.rotation.set(.38, .75 + Math.PI * .0, 0); } else if (kind === 'b') { const a = []; o = house(key, 2, a); a.forEach(([e, f]) => { f(1, .01, e); if (e.isSprite || e.material?.isShaderMaterial) o.remove(e); }); o.rotation.set(.42, -.5, 0); s.background = C3('#101a2c'); } else if (kind === 'gear') { o = Gear.make(key); o.userData.tick(0); o.rotation.set(.24, -.42, 0); } else if (kind === 'titan') { o = titan(key); o.userData.tick(1); o.rotation.set(tilt, Math.PI + (yaw ?? TITAN_YAW[key]), 0); } else { const p = LOOK[key]?.pl || FOE[key]; o = new T.Mesh(new T.SphereGeometry(4, 48, 32), planetMat(p[0], p[1], p[2], p[3])); }
    s.add(o); s.updateMatrixWorld(true); const b = new T.Box3().setFromObject(o), sp = b.getBoundingSphere(new T.Sphere()); c.position.copy(sp.center).add(V.set(0, 0, sp.radius * (kind === 'b' ? 2.55 : kind === 'titan' ? 2.2 * zoom : 2.7))); c.lookAt(sp.center); s.background ??= C3('#0c1a2c'); return { s, c, w, h };
  }
  function shoot({ s, c, w, h }, read) {
    const rt = new T.WebGLRenderTarget(w, h, { samples: 4, encoding: T.LinearEncoding }), en = ENVM.map(k => MAT[k].envMapIntensity), wi = MAT.win.emissiveIntensity, ut = U.top.value; ENVM.forEach(k => { MAT[k].envMapIntensity = 1; }); MAT.win.emissiveIntensity = 1.2; U.top.value = 0; r.setRenderTarget(rt); r.autoClear = true; r.render(s, c); const out = read(rt, w, h); r.setRenderTarget(null); ENVM.forEach((k, i) => { MAT[k].envMapIntensity = en[i]; }); MAT.win.emissiveIntensity = wi; U.top.value = ut; return out;
  }
  // Sofort: haelt an, bis die Grafikkarte fertig ist
  function thumb(...a) {
    const id = thumbId(...a); if (thumbs[id]) return thumbs[id];
    return thumbs[id] = shoot(setPic(...a), (rt, w, h) => { const d = new Uint8Array(w * h * 4); r.readRenderTargetPixels(rt, 0, 0, w, h, d); rt.dispose(); return paintThumb(d, w, h); }).toDataURL('image/webp', .85);
  }
  // Vorab fuer viele Bilder: gelesen wird erst, wenn die Grafikkarte meldet, dass das Bild fertig ist
  async function thumbSoon(...a) {
    const id = thumbId(...a), gl = r.getContext(); if (thumbs[id]) return; if (!gl.fenceSync) return void thumb(...a);
    const pic = setPic(...a), ext = gl.getExtension('KHR_parallel_shader_compile'), wait = async done => { for (let i = 0; i < 200 && !gl.isContextLost() && !done(); i++) await new Promise(f => setTimeout(f, 8)); };
    if (ext) { const had = new Set(r.info.programs); r.compile(pic.s, pic.c); const fresh = r.info.programs.filter(p => !had.has(p)); await wait(() => fresh.every(p => gl.getProgramParameter(p.program, ext.COMPLETION_STATUS_KHR))); if (thumbs[id]) return; }
    const p = shoot(pic, (rt, w, h) => {
      const buf = gl.createBuffer(); r.state.bindFramebuffer(gl.FRAMEBUFFER, r.properties.get(rt).__webglFramebuffer); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buf); gl.bufferData(gl.PIXEL_PACK_BUFFER, w * h * 4, gl.STREAM_READ);
      gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, 0); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); const sync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); gl.flush(); return { rt, w, h, buf, sync };
    });
    await wait(() => gl.clientWaitSync(p.sync, 0, 0) !== gl.TIMEOUT_EXPIRED);
    const d = new Uint8Array(p.w * p.h * 4); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, p.buf); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, d); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); gl.deleteBuffer(p.buf); gl.deleteSync(p.sync); p.rt.dispose();
    const file = await new Promise(f => paintThumb(d, p.w, p.h).toBlob(f, 'image/webp', .85)); if (file) thumbs[id] ??= URL.createObjectURL(file);
  }

  const push = (dir, f) => { held = false; const c = CAM[view]; if (!trans) c.to[3] = dir > 0 ? c.to[3] * .45 : c.to[3] * 1.7; post.fin.uniforms.fc.value.set(view === 'colony' || dir > 0 ? '#0a1626' : '#0a1626'); trans = f; };
  return {
    init(cv, c) { cb = c; r = new T.WebGLRenderer({ canvas: cv, antialias: false, powerPreference: 'high-performance' }); Q.skin = r.capabilities.floatVertexTextures; r.outputEncoding = T.LinearEncoding; r.toneMapping = T.NoToneMapping; r.shadowMap.enabled = true; r.shadowMap.type = Q.by(T.BasicShadowMap, T.PCFShadowMap, T.PCFSoftShadowMap); r.shadowMap.autoUpdate = false; r.info.autoReset = true; r.debug.checkShaderErrors = /[?&]shader/.test(location.search); /* Fehlerabfrage haelt sonst bei jedem Shader den Browser an */ dpr = full(); guard(cv); post = new Post(r); resize(); Q.half = post.kind.type; addEventListener('resize', resize); for (const e of ['pointermove', 'pointerdown', 'wheel', 'keydown', 'touchmove', 'scroll', 'focus']) addEventListener(e, () => { touched = performance.now(); }, { passive: true, capture: true }); if (typeof Space !== 'undefined') Space.warm(r, () => view === 'colony' && !hold && !trans && !fight && !film && !paused && performance.now() - touched > 1200, spaceScene, [() => { deep ??= heaven(); }, ...Array(6).fill(() => { deep.todo.shift()?.(); }), ...Object.keys(CRAFT).map(k => () => { thumbSoon('ship', k); }) /* samt den Shadern fuer alle kleinen Bilder */]); input(cv); requestAnimationFrame(frame); },
    // Zustand der Oberflaeche in die Welt uebertragen
    sync(s) { if (s.view === 'hall') return; if (arena) { late = s; return; } // ein Flug wird nie unterbrochen, der Stand kommt danach
      const apply = () => { if (s.view === 'colony' || !SC.colony) { const same = col.key === s.land && col.home === s.home, rise = [], fresh = col.key !== s.land; if (fresh) buildColony(s.land); col.home = s.home; for (const k in s.lv) { if (same && s.lv[k] > col.lv[k]) rise.push(k); setBuilding(k, s.lv[k]); } bustle(); if (fresh) fuse(true); if (typeof Show !== 'undefined') for (const k of rise) { col.b[k].pop ||= .6; Show.up(col.s, PLACE[k], col.b[k].top); } for (const k in col.busy) if (!s.busy.includes(k)) { col.s.remove(col.busy[k].g); drop(col.busy[k].g); delete col.busy[k]; } for (const k of s.busy) col.busy[k] ??= cage(k); sky(s.titan); if (typeof Dig !== 'undefined') Dig.sync(s.dig); if (fresh && !cold) r.compile(col.s, cam); } if (s.view === 'orbit') { if (orb.key !== s.land) buildOrbit(s.land); setShips(s.n, s); } if (s.view === 'system') { if (!SC.system || sy.key !== s.sysKey) { buildSystem(s.system); sy.key = s.sysKey; } sy.at = s.at; flights(s.flights); sel = s.sel || null; if (sy.b.eater) { if (sy.b.eater.dead === undefined) sy.b.eater.init = true; sy.b.eater.dead = s.eaterDead; } } convoys(s.air || []); };
      const move = s.view !== view || col.key && s.view === 'colony' && (col.key !== s.land || col.home !== undefined && col.home !== s.home) || SC.orbit && s.view === 'orbit' && orb.key !== s.land || view === 'system' && s.view === 'system' && sy.at && sy.at !== s.at;
      if (!move || !col.key) { view = s.view; apply(); return; } const O = ['system', 'orbit', 'colony'], dir = Math.sign(O.indexOf(s.view) - O.indexOf(view)); push(dir, () => { focus = null; hov = null; sel = null; CAM[view].to = CAM[view].home.slice(); CAM[view].cur = CAM[view].home.slice(); view = s.view; apply(); const c = CAM[view]; c.to = c.home.slice(); c.cur = c.home.slice(); c.cur[3] *= dir > 0 ? 1.75 : dir < 0 ? .5 : 1.5; if (dir > 0 && view === 'colony') { c.cur[5] = .55; } });
    },
    get key() { return col.key; }, focus(k) { if (view === 'hall') { const e = Halls.now?.at[k]; if (!e) return; const c = CAM.hall, p = e.g.position, st = Halls.now.spec.scene === 'star'; if (!focus) c.back = c.to.slice(); focus = k; c.to = [p.x, p.y + (st || Halls.now.spec.scene === 'bridge' ? 0 : e.top * .5), p.z, Halls.now.tree ? 11 : 9 + e.top * 1.1, clamp(e.ry * (Halls.now.spec.scene === 'council' ? 0 : 1), -1, 1), st ? X90 : Halls.now.spec.scene === 'table' ? 1.1 : 1.36]; if (Halls.now.grid) near(e, c.to); } else if (view === 'colony' && PLACE[k]) { const [x, z, R, h] = PLACE[k], b = col.b[k], c = CAM.colony, t = Math.min(b.top, 26); if (!focus) c.back = c.to.slice(); focus = k; const D = Math.max(R * 2.5, t * 2.1), pol = cam.aspect < 1 ? 1.02 : 1.15; let best = 0, bs = 1e9; for (let a = -1.1; a <= 1.1; a += .1) { let sc = Math.abs(a - clamp(-x * .006, -.4, .4)) * 3; for (const o in col.b) if (o !== k) { const [ox, oz, oR, oh] = PLACE[o], ot = oh + Math.min(col.b[o].top, 30); for (let u = .3; u <= 1.25; u += .12) { const px = x + Math.sin(a) * Math.sin(pol) * D * u, pz = z + Math.cos(a) * Math.sin(pol) * D * u, py = h + t * .3 + Math.cos(pol) * D * u; const q = Math.hypot(px - ox, pz - oz); if (q < oR * .95 && py < ot + 1) sc += 4 * (1.2 - q / oR); } } if (sc < bs) { bs = sc; best = a; } } c.to = [x, h + t * .42, z, D, best, pol]; } else if (view === 'orbit') { const c = CAM.orbit; if (!focus) c.back = c.to.slice(); focus = k; const p = orb.ships[k]?.g.position || orb.st.position; c.to = [p.x, p.y, p.z, orb.ships[k] ? 22 * SLOT[k][3] : 40, .5, 1.25]; } },
    // Wechsel sofort beginnen, aber erst aufblenden, wenn die Daten da sind
    leave(v) { push(v === 'system' ? -1 : 1, () => {}); held = true; }, land() { held = false; }, stay() { held = false; trans = null; const c = CAM[view]; c.to = c.home.slice(); }, warm, film(f) { film = f; }, stage: () => ({ s: col.s, cam, hgt, col, lv: k => col.lv[k] || 0, quiet(v) { hush = v; col.lamps.visible = !v; } }),
    // Buehne fuer den Titanenflug: eigene Szene, eigene Kamera; danach steht wieder der Raum davor
    arena(a) { if (a) { trans = null; const s = spaceScene(); a.build(s); from = view === 'ride' ? from : view; SC.ride = s; focus = null; hov = null; arena = a; fight = true; view = 'ride'; fadeV = 1; r.domElement.style.cursor = 'none'; } else if (arena) { arena = null; fight = false; view = from; SC.ride = null; fadeV = 1; r.domElement.style.cursor = 'grab'; const s = late; late = null; if (s && from !== 'hall') World.sync(s); } },
    strike() { if (view === 'colony' && col.s && typeof Show !== 'undefined') Show.strike(col.s); },
    pause(v) { paused = v; },
    // Vor dem ersten Bild: die teuren Programme gleich zu Beginn, waehrend die Daten noch unterwegs sind
    prime() { survey(); try { cold = localStorage.getItem(COLD) !== navigator.userAgent; } catch { cold = false; } if (!cold) return Promise.resolve(); hold = true; brew(lone(skyMat(true)), cam); const p = LOOK.dry.pl; return Promise.all([brew(lone(planetMat(p[0], p[1], p[2], p[3]), typeof Life === 'undefined' ? skyMat(false) : Life.sky()), cam), brew(lone(post.down, post.up, post.fin), post.c)]); },
    async ready() { if (SC.colony && typeof Life !== 'undefined') Life.settle(); if (cold) { const drop = await brew(col.s, cam); r.compile(col.s, cam); cold = hold = false; drop?.(); try { localStorage.setItem(COLD, navigator.userAgent); } catch { /* ohne Speicher eben jedes Mal */ } }
      const n = frameN, end = performance.now() + 4000; while (frameN <= n && performance.now() < end && document.visibilityState === 'visible') await new Promise(f => setTimeout(f, 16)); back(); }, // das erste Bild ist das teuerste: noch hinter dem Vorhang
    // Szene vor dem Spiel; prep baut die Kolonie im Voraus, damit der Sturzflug nicht stockt
    gate(universes) { SC.gate = spaceScene(new T.Vector3(-.75, .42, -.55)); Gate.build(SC.gate, universes); view = 'gate'; },
    prep(s) { buildColony(s.land); for (const k in s.lv) setBuilding(k, s.lv[k]); bustle(); fuse(true); sky(s.titan); r.compile(col.s, cam); },
    show(v) { if (trans || view === v || !SC[v]) return; const dive = v === 'colony'; push(dive ? 1 : -1, () => { view = v; if (dive) { const c = CAM.colony; c.cur = c.to.slice(); c.cur[3] *= 1.7; c.cur[5] = .5; } }); },
    // Raum betreten oder neu bestuecken; derselbe Raum behaelt seinen Blick
    hall(spec, done) {
      const soft = view === 'hall' && !trans && Halls.now.spec.key === spec.key; // laeuft noch ein Wechsel, loest der neue ihn ab, sonst gewinnt der aeltere
      const make = () => { const old = SC.hall, same = old && soft, was = Halls.now?.pop; const s = spaceScene(); Halls.build(spec, s); SC.hall = s; if (old) { freeTitans(old); Halls.gone(old); } if (same) Halls.now.pop = Math.max(was, 9); const c = CAM.hall, h = Halls.home(cam.aspect), st = spec.scene === 'star', still = c.home?.every((q, i) => Math.abs(q - c.to[i]) < .01); c.home = h; c.max = Halls.now.tree ? Halls.now.far : h[3] * 1.8; c.pol = spec.scene === 'table' ? [.35, 1.3] : [.95, 1.5]; c.pan = st ? [Halls.now.size[0] / 2 + 4, Halls.now.size[1] / 2 + 4] : [6, 4]; c.az = st ? .25 : .62; if (!same) { focus = null; c.back = null; c.to = h.slice(); if (Halls.now.start) { c.to[0] = Halls.now.start[0]; c.to[1] = Halls.now.start[1]; } c.cur = c.to.slice(); c.cur[3] *= 1.5; } else if (!focus) { if (still) c.to = h.slice(); /* niemand hat die Kamera bewegt: neuer Inhalt, neuer Ausschnitt */ else c.to[3] = Math.min(c.to[3], c.max); } done?.(); };
      if (soft) return make(); if (view === 'hall') { push(1, make); return; } push(1, () => { view = 'hall'; sel = hov = null; make(); });
    }, blur() { if (!focus) return; focus = null; const c = CAM[view]; if (c.back) c.to = c.back; c.back = null; },
    fight(on, ships) { fight = on; clearTimeout(this.wait); if (on && (trans || view !== 'system' || !sy.b?.eater)) { this.wait = setTimeout(() => World.fight(on, ships), 120); return; } const c = CAM.system, e = sy.b?.eater; if (on) { const p = e.g.position; c.back ??= c.to.slice(); c.to = [p.x, -3, p.z, 43, e.a * -1 + X90 + .0, 1.42]; const a = c.to[4]; sy.wing.clear(); const fw = new T.Vector3(Math.sin(a), 0, Math.cos(a)), sd = new T.Vector3(fw.z, 0, -fw.x); ships.forEach((k, i) => { const o = craft(k), x = (i - (ships.length - 1) / 2) * 4.6; o.scale.setScalar(k === 'planet_breaker' ? .3 : k === 'ironclad_frigate' ? .4 : .5); o.position.copy(p).addScaledVector(fw, 17).addScaledVector(sd, x); o.position.y = -3.9; o.userData.y = -3.9; o.lookAt(p.x, 0, p.z); o.rotateY(Math.PI); const [jz, jc] = jetOf(k), h = halo(jc, 2, .7); h.position.z = jz + .3; o.add(h); sy.wing.add(o); }); } else if (c.back) { c.to = c.back; c.back = null; } },
    rage(v) { const e = sy.b?.eater; if (e?.eat) e.eat.userData.mood.rage = clamp(v); }, slay() { const e = sy.b?.eater; if (e?.eat) { e.dead = true; e.init = false; } return !!e?.eat; },
    shoot() { const e = sy.b?.eater; if (!e) return; e.hit = 1; sy.wing.children.forEach((o, i) => { const q = e.g.position.clone().add(new T.Vector3((Math.random() - .5) * 6, (Math.random() - .5) * 6, (Math.random() - .5) * 6)), g = new T.TubeGeometry(new T.LineCurve3(o.position.clone(), q), 1, .1, 6), b = new T.Mesh(g, new T.MeshBasicMaterial({ color: C3(i % 2 ? '#5fe4ff' : '#ffb45a').multiplyScalar(6), transparent: true, blending: T.AdditiveBlending })); b.userData.l = 1; sy.beams.add(b); const h = halo(i % 2 ? '#7fe8ff' : '#ffb45a', 9, 1); h.position.copy(q); h.userData.l = 1; sy.beams.add(h); }); },
    label(id, o) { o.n = labels.size; labels.set(id, o); }, unlabel(f) { for (const [k, l] of labels) if (f(l)) { l.el.remove(); labels.delete(k); } },
    screen(id) { const p = sy.b[id].g.position.clone().project(cam); return { x: (p.x * .5 + .5) * W, y: (.5 - p.y * .5) * H, r: sy.b[id].R * 1.6 * H / (2 * Math.tan(cam.fov * Math.PI / 360) * cam.position.distanceTo(sy.b[id].g.position)) }; },
    thumb, thumbSoon, pic: (...a) => thumbs[thumbId(...a)], hover, setDay(v) { T0 = v * 240; }, get moving() { return !!trans; }, info: () => ({ ...post.n, dpr: res, level: Q.l, view, W, H }), get cams() { return CAM; },
  };
})();
