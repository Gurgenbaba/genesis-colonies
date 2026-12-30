// Werkzeug: Texturen, Materialien, Baukasten, Nachbearbeitung. Alles in der Welt nutzt dieselben Materialien,
// dasselbe Licht und denselben Staub, damit nichts aufgeklebt wirkt.
const T = THREE; T.ColorManagement.legacyMode = false;
const rng = s => () => { s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const mix = (a, b, t) => a + (b - a) * t, clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), smooth = (a, b, v) => { const t = clamp((v - a) / (b - a)); return t * t * (3 - 2 * t); };
const TAU = Math.PI * 2, C3 = h => new T.Color(h);

// ---------- Bildqualitaet: 0 sparsam, 1 mittel, 2 voll ----------
// Automatisch nach Grafikkarte, von Hand im Menue. Bricht die Bildrate ein, merkt sich der Browser eine Stufe tiefer fuer eine Woche.
const Q = (() => {
  const get = k => { try { return localStorage.getItem(k); } catch { return null; } }, set = (k, v) => { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { } }; set('gc_v2_tiny', null);
  const LOW = /swiftshader|llvmpipe|software|basic render|HD Graphics|GMA|UHD Graphics 6[01]\d|Mali-(4|T)|Mali-G[35]\d\b|Adreno[^\d]*[3-5]\d\d\b|PowerVR|Radeon(\(TM\))? (HD|R[2-5]\b)|GeForce (GT |[89]\d\d\dM?\b|\d10M?\b)|Quadro (K|FX)/i, MID = /Intel|Mali|Adreno|Vega|Radeon(\(TM\))? (Graphics|R7|\d{3}M)|GeForce (MX|GTX [4-9][0-6]\d|\d{3}M)|Apple GPU/i;
  let gpu = ''; try { const g = document.createElement('canvas').getContext('webgl', { powerPreference: 'high-performance' }), x = g.getExtension('WEBGL_debug_renderer_info'); gpu = String(g.getParameter(x ? x.UNMASKED_RENDERER_WEBGL : g.RENDERER)); g.getExtension('WEBGL_lose_context')?.loseContext(); } catch { }
  const small = Math.min(innerWidth, innerHeight) < 620 || (navigator.hardwareConcurrency || 8) < 5 || (navigator.deviceMemory || 8) < 4, pick = ['low', 'mid', 'high'].indexOf(get('gc_v2_quality')); let l = pick;
  if (pick < 0) { l = LOW.test(gpu) ? 0 : MID.test(gpu) || small ? 1 : 2; const [d, t] = (get('gc_v2_drop') || '').split('@').map(Number); if (t && Date.now() - t < 6048e5) l = Math.min(l, d); }
  document.documentElement.classList.add('q' + l);
  return { l, gpu, auto: pick < 0, by: (a, b, c) => [a, b, c][Q.l], drop() { if (!Q.auto || !Q.l) return false; Q.l--; set('gc_v2_drop', Q.l + '@' + Date.now()); return true; }, choose(v) { set('gc_v2_quality', v === 'auto' ? null : v); set('gc_v2_drop', null); location.reload(); } };
})();

// ---------- Rauschen ----------
const hash = (x, y) => { let h = Math.imul(x, 374761393) + Math.imul(y, 668265263) | 0; h = Math.imul(h ^ h >>> 13, 1274126177); return ((h ^ h >>> 16) >>> 0) / 4294967296; };
const noise = (x, y) => { const i = Math.floor(x), j = Math.floor(y), u = x - i, v = y - j, a = u * u * (3 - 2 * u), b = v * v * (3 - 2 * v); return mix(mix(hash(i, j), hash(i + 1, j), a), mix(hash(i, j + 1), hash(i + 1, j + 1), a), b); };
const fbm = (x, y, o = 5) => { let s = 0, a = .5; for (let i = 0; i < o; i++) { s += a * noise(x, y); x = x * 2.03 + 17; y = y * 2.03 + 9; a *= .5; } return s; };
const ridge = (x, y, o = 5) => { let s = 0, a = .5, w = 1; for (let i = 0; i < o; i++) { let n = 1 - Math.abs(noise(x, y) * 2 - 1); n *= n * w; w = clamp(n * 1.8); s += a * n; x = x * 2.1 + 31; y = y * 2.1 + 7; a *= .5; } return s; };

// ---------- Texturen ----------
const canvas = (w, h, f) => { const c = document.createElement('canvas'); c.width = w; c.height = h; f(c.getContext('2d'), w, h); return c; };
const tex = (c, rep = true, srgb = false) => { const t = new T.CanvasTexture(c); if (rep) t.wrapS = t.wrapT = T.RepeatWrapping; t.anisotropy = Q.by(1, 4, 8); if (srgb) t.encoding = T.sRGBEncoding; return t; };
const NOISE = (() => { // kachelbar
  const n = 256, d = new Uint8Array(n * n * 4), per = (x, y, p, s) => { const i = Math.floor(x), j = Math.floor(y), u = x - i, v = y - j, a = u * u * (3 - 2 * u), b = v * v * (3 - 2 * v), h = (q, w) => hash((q % p + p) % p + s, (w % p + p) % p + s * 3); return mix(mix(h(i, j), h(i + 1, j), a), mix(h(i, j + 1), h(i + 1, j + 1), a), b); };
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) for (let c = 0; c < 4; c++) { let s = 0, a = .5; for (let o = 0; o < 5; o++) { const p = (c < 2 ? 4 : 12) << o; s += a * per(x / n * p, y / n * p, p, 11 + c * 7 + o); a *= .5; } d[(y * n + x) * 4 + c] = clamp((s - .2) * 1.55) * 255; }
  const t = new T.DataTexture(d, n, n, T.RGBAFormat); t.wrapS = t.wrapT = T.RepeatWrapping; t.magFilter = T.LinearFilter; t.minFilter = T.LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = Q.by(1, 4, 8); t.needsUpdate = true; return t;
})();
const panel = (bump) => canvas(512, 512, (g, w) => {
  const r = rng(7); g.fillStyle = bump ? '#999' : '#e4e4e4'; g.fillRect(0, 0, w, w);
  const cut = (x, y, a, b, d) => {
    if (d && (a > 60 || b > 60) && r() < .93) { if (a > b) { const c = Math.round(a * (.3 + r() * .4) / 8) * 8; cut(x, y, c, b, d - 1); cut(x + c, y, a - c, b, d - 1); } else { const c = Math.round(b * (.3 + r() * .4) / 8) * 8; cut(x, y, a, c, d - 1); cut(x, y + c, a, b - c, d - 1); } return; }
    const v = bump ? 130 + r() * 90 : 222 + r() * 33; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(x + 1, y + 1, a - 2, b - 2);
    g.strokeStyle = bump ? '#333' : '#a2a2a2'; g.lineWidth = 1.5; g.strokeRect(x, y, a, b);
    if (r() < .3 && a > 24 && b > 24) { g.fillStyle = bump ? '#444' : '#8a8a8a'; const n = 3 + r() * 4 | 0; for (let i = 0; i < n; i++) g.fillRect(x + 7, y + 7 + i * 5, a - 14, 2); }
    if (r() < .5) { g.fillStyle = bump ? '#eee' : '#a0a0a0'; for (const [q, e] of [[5, 5], [a - 7, 5], [5, b - 7], [a - 7, b - 7]]) g.fillRect(x + q, y + e, 2, 2); }
  };
  cut(0, 0, w, w, 6);
  if (!bump) for (let i = 0; i < 130; i++) { const x = r() * w, y = r() * w, l = 20 + r() * 90, q = g.createLinearGradient(0, y, 0, y + l); q.addColorStop(0, 'rgba(60,40,30,.22)'); q.addColorStop(1, 'rgba(60,40,30,0)'); g.fillStyle = q; g.fillRect(x, y, 1 + r() * 4, l); }
});
const winCanvas = glow => canvas(256, 256, (g, w) => {
  const r = rng(21); g.fillStyle = glow ? '#000' : '#2b3036'; g.fillRect(0, 0, w, w);
  for (let y = 0; y < 8; y++) for (let x = 0; x < 16; x++) { const on = r(); g.fillStyle = glow ? on < .55 ? on < .1 ? '#bfe9ff' : `rgb(255,${190 + r() * 40 | 0},${110 + r() * 60 | 0})` : '#0a0806' : '#10161c'; if (r() < .9) g.fillRect(x * 16 + 3, y * 32 + 8, 10, 15); }
});
const glowTex = tex(canvas(128, 128, g => { const q = g.createRadialGradient(64, 64, 0, 64, 64, 64); q.addColorStop(0, 'rgba(255,255,255,1)'); q.addColorStop(.25, 'rgba(255,255,255,.45)'); q.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = q; g.fillRect(0, 0, 128, 128); }), false);

// ---------- Gemeinsame Materialien ----------
const U = { dust: { value: C3('#b9774a') }, top: { value: .5 }, noise: { value: NOISE }, time: { value: 0 } };
const pMap = tex(panel(false), true, true), pBump = tex(panel(true));
function dusty(m) {
  m.onBeforeCompile = s => {
    Object.assign(s.uniforms, { uDust: U.dust, uTop: U.top, uNoise: U.noise });
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 aO;varying vec2 vO;varying float vLy;varying vec3 vWn;varying vec3 vWp;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvO=aO.xy;vLy=position.y-aO.z*32.; /* aO.z: Sockelhoehe, wenn mehrere Gebaeude in einem Netz stecken */vWn=mat3(modelMatrix)*normal;vWp=(modelMatrix*vec4(position,1.)).xyz;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec2 vO;varying float vLy;varying vec3 vWn;varying vec3 vWp;uniform vec3 uDust;uniform float uTop;uniform sampler2D uNoise;')
      .replace('#include <color_fragment>', '#include <color_fragment>\nfloat dn=texture2D(uNoise,vWp.xz*.045+vWp.y*.06).r;float dg=smoothstep(3.6,-.4,vLy+dn*3.-1.5);float up=smoothstep(.5,.95,normalize(vWn).y)*uTop;diffuseColor.rgb*=1.-vO.x*.55;diffuseColor.rgb+=vO.y*(1.-vO.x)*smoothstep(.3,.6,texture2D(uNoise,vWp.xz*.11+vWp.y*.13).g)*vec3(.17,.165,.16);diffuseColor.rgb=mix(diffuseColor.rgb,uDust,clamp(dg*.6+up*(.05+.6*dn),0.,.8)*uTop*(1.-vO.x*.6));')
      .replace('#include <aomap_fragment>', 'float ao=1.-vO.x*.9;reflectedLight.indirectDiffuse*=ao;reflectedLight.indirectSpecular*=ao*ao;');
  }; return m;
}
const AMB = Q.l ? 1 : 2.8; // sparsame Oberflaechen spiegeln keine Umgebung, dafuer mehr Himmelslicht
const std = (color, rough, metal, o = {}) => dusty(!Q.l ? new T.MeshLambertMaterial({ color: C3(color).multiplyScalar(1 + metal * .5), map: pMap, emissive: o.emissive || '#000', emissiveIntensity: o.emissiveIntensity ?? 1 }) : new T.MeshStandardMaterial({ color, roughness: rough, metalness: metal, map: pMap, ...(Q.l ? { bumpMap: pBump, bumpScale: .05 } : {}), ...o }));
const glow = (c, i) => new T.MeshStandardMaterial({ color: '#111', emissive: c, emissiveIntensity: i, roughness: .4 });
// Kristall: dunkles Blau mit hellen Bruchkanten und Blitzadern
const shardTex = hot => tex(canvas(256, 256, g => { const q = rng(hot ? 5 : 9); g.fillStyle = hot ? '#1766c8' : '#06265e'; g.fillRect(0, 0, 256, 256); for (let i = 0; i < 90; i++) { const x = q() * 256, y = q() * 256, a = q() * TAU, l = 14 + q() * 46; g.fillStyle = `rgba(${hot ? '120,205,255' : '30,130,255'},${.06 + q() * .22})`; g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l); g.lineTo(x + Math.cos(a + .5) * l * .7, y + Math.sin(a + .5) * l * .7); g.fill(); } for (let i = 0; i < 16; i++) { let x = q() * 256, y = q() * 256, a = q() * TAU; g.strokeStyle = `rgba(190,238,255,${.25 + q() * .6})`; g.lineWidth = .6 + q() * 1.6; g.beginPath(); g.moveTo(x, y); for (let j = 0; j < 7; j++) { a += (q() - .5) * 1.5; x += Math.cos(a) * 15; y += Math.sin(a) * 15; g.lineTo(x, y); } g.stroke(); } }), true, true);
const MAT = {
  gun: std('#626a73', .44, .62), blk: std('#262a30', .5, .6), gold: std('#a8803a', .34, .85), rust: std('#8a5334', .7, .35), tan: std('#8f8064', .72, .25), ylw: std('#94700f', .42, .45),
  hull: std('#aeb0b2', .55, .35), dark: std('#4a5058', .55, .55), acc: std('#c8641e', .6, .2), met: std('#9aa3aa', .32, .9), conc: std('#8c867e', .95, 0),
  win: dusty(new T.MeshStandardMaterial({ map: tex(winCanvas(false), true, true), emissiveMap: tex(winCanvas(true), true, true), emissive: '#ffffff', emissiveIntensity: 1, roughness: .25, metalness: .4 })),
  glass: new T.MeshStandardMaterial({ color: '#7fc4d6', roughness: .06, metalness: .2, transparent: true, opacity: .3, side: T.DoubleSide, depthWrite: false }),
  sol: new T.MeshStandardMaterial({ color: '#16264d', roughness: .16, metalness: .75, map: tex(canvas(128, 128, g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 128, 128); g.strokeStyle = '#7a8499'; g.lineWidth = 3; for (let i = 0; i <= 128; i += 32) { g.beginPath(); g.moveTo(i, 0); g.lineTo(i, 128); g.moveTo(0, i); g.lineTo(128, i); g.stroke(); } })) }),
  cy: glow('#2fc8ff', 1.75), hot: glow('#ff6a14', 2.4), grn: glow('#3cf090', 1.5), red: glow('#ff2030', 1.9), vio: glow('#9a4dff', 2.2), mag: glow('#ff3fd0', 2.2), amb: glow('#ffb52e', 2), lava: glow('#ff4a08', 3.2), ingot: std('#b4552a', .3, .9), cryst: new T.MeshStandardMaterial({ color: '#7fd8ff', emissive: '#1590e0', emissiveIntensity: .9, roughness: .12, metalness: .1 }), wht: glow('#fff0d2', 3), soil: std('#3b2a1c', 1, 0), leaf: new T.MeshStandardMaterial({ color: '#3f9a4c', roughness: .8 }),
  // Titanen: Haut, Panzer, Zaehne, Adern, Kern, Kristall
  hide: std('#12181d', .62, .3), plate: std('#262d34', .42, .55), plate2: std('#3a434c', .46, .5), horn: std('#7b8790', .38, .15), cape: std('#1c2454', .8, 0), vein: glow('#16dcd2', 2.3), core: glow('#8af4ff', 4.2),
  shard: new T.MeshStandardMaterial({ color: '#123a70', emissive: '#ffffff', emissiveMap: shardTex(0), emissiveIntensity: 1.5, roughness: .14, metalness: .2 }), shard2: new T.MeshStandardMaterial({ color: '#4a90c8', emissive: '#ffffff', emissiveMap: shardTex(1), emissiveIntensity: 1.7, roughness: .1, metalness: 0 }),
};
const ENVM = ['gun', 'blk', 'gold', 'rust', 'tan', 'ylw', 'hull', 'dark', 'acc', 'met', 'conc', 'win', 'glass', 'sol', 'hide', 'plate', 'plate2', 'horn', 'cape', 'shard', 'shard2'];

// ---------- Baukasten: viele Teile, wenige Zeichenaufrufe ----------
const G = {
  box: (w, h, d) => new T.BoxGeometry(w, h, d).translate(0, h / 2, 0),
  tap: (w, h, d, t = .8, u = t) => { const g = G.box(w, h, d), p = g.attributes.position; for (let i = 0; i < p.count; i++) if (p.getY(i) > h / 2) { p.setX(i, p.getX(i) * t); p.setZ(i, p.getZ(i) * u); } g.computeVertexNormals(); return g; },
  cyl: (a, b, h, s = 24, open = false) => new T.CylinderGeometry(a, b, h, s, 1, open).translate(0, h / 2, 0),
  bev: (w, h, d, c = .6, b = .16) => { const x = w / 2 - b, y = d / 2 - b, s = new T.Shape([[-x + c, -y], [x - c, -y], [x, -y + c], [x, y - c], [x - c, y], [-x + c, y], [-x, y - c], [-x, -y + c]].map(p => new T.Vector2(...p))); return new T.ExtrudeGeometry(s, { depth: h - 2 * b, bevelSize: b, bevelThickness: b, bevelSegments: 1 }).rotateX(-Math.PI / 2).translate(0, b, 0); },
  sph: (r, a = TAU, s = 24) => new T.SphereGeometry(r, s, s / 2, 0, a), dome: (r, s = 32) => new T.SphereGeometry(r, s, 12, 0, TAU, 0, Math.PI / 2),
  tor: (r, t, a = TAU, s = 40) => new T.TorusGeometry(r, t, 10, s, a), cone: (r, h, s = 12) => new T.ConeGeometry(r, h, s).translate(0, h / 2, 0),
  tube: (pts, r, n = 40, s = 8) => new T.TubeGeometry(new T.CatmullRomCurve3(pts.map(p => p.isVector3 ? p : new T.Vector3(...p))), n, r, s),
};
function boxUV(g, k = 1 / 7) {
  const p = g.attributes.position, uv = new Float32Array(p.count * 2), a = new T.Vector3(), b = new T.Vector3(), c = new T.Vector3();
  for (let i = 0; i < p.count; i += 3) {
    a.fromBufferAttribute(p, i); b.fromBufferAttribute(p, i + 1).sub(a); c.fromBufferAttribute(p, i + 2).sub(a); b.cross(c); const x = Math.abs(b.x), y = Math.abs(b.y), z = Math.abs(b.z);
    for (let j = i; j < i + 3; j++) { const X = p.getX(j), Y = p.getY(j), Z = p.getZ(j); uv[j * 2] = (x > y && x > z ? Z : X) * k; uv[j * 2 + 1] = (y > x && y > z ? Z : Y) * k; }
  }
  g.setAttribute('uv', new T.BufferAttribute(uv, 2)); return g;
}
class Kit {
  constructor() { this.p = {}; }
  add(mat, geo, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, s = 1) {
    const g = geo.index ? geo.toNonIndexed() : geo.clone(); g.applyMatrix4(new T.Matrix4().compose(new T.Vector3(x, y, z), new T.Quaternion().setFromEuler(new T.Euler(rx, ry, rz)), Array.isArray(s) ? new T.Vector3(...s) : new T.Vector3(s, s, s)));
    (this.p[mat] ??= []).push(g); return this;
  }
  ring(n, r, f, off = 0) { for (let i = 0; i < n; i++) { const a = i / n * TAU + off; f(Math.cos(a) * r, Math.sin(a) * r, a, i); } return this; }
  build(shadow = true) {
    const o = new T.Group();
    for (const m in this.p) {
      const L = this.p[m], n = L.reduce((s, g) => s + g.attributes.position.count, 0), P = new Float32Array(n * 3), N = new Float32Array(n * 3); let i = 0;
      for (const g of L) { P.set(g.attributes.position.array, i); N.set(g.attributes.normal.array, i); i += g.attributes.position.array.length; g.dispose(); }
      const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(P, 3)); g.setAttribute('normal', new T.BufferAttribute(N, 3)); boxUV(g, m === 'sol' ? .5 : m === 'win' ? 1 / 9 : 1 / 15);
      const e = new T.Mesh(g, MAT[m]); e.castShadow = shadow && m !== 'glass'; e.receiveShadow = true; o.add(e);
    } return o;
  }
}
const halo = (c, s, o = 1) => { const e = new T.Sprite(new T.SpriteMaterial({ map: glowTex, color: c, blending: T.AdditiveBlending, depthWrite: false, transparent: true, opacity: o })); e.scale.setScalar(s); return e; };
const drop = o => o.traverse(e => { if (!e.geometry?.userData.keep) e.geometry?.dispose(); });

// ---------- Himmel ----------
const noise3 = oct => `float h3(vec3 p){p=fract(p*.3183099+vec3(.1,.23,.41));p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float n3(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z);}
float f3(vec3 p){float s=0.,a=.5;for(int i=0;i<${oct};i++){s+=a*n3(p);p=p*2.03+7.1;a*=.5;}return s;}`, NOISE3 = noise3(Q.by(3, 4, 5));
const skyMat = space => new T.ShaderMaterial({
  side: T.BackSide, depthWrite: false, fog: false, uniforms: { hor: { value: C3('#ffb070') }, zen: { value: C3('#27406e') }, sun: { value: new T.Vector3(0, .3, -1) }, sunC: { value: C3('#ffd9a0') }, night: { value: 0 }, moon: { value: C3('#c98a5a') }, t: U.time, space: { value: space ? 1 : 0 } },
  vertexShader: 'varying vec3 d;void main(){d=position;gl_Position=projectionMatrix*vec4(mat3(modelViewMatrix)*position,1.);gl_Position.z=gl_Position.w*.99999;}',
  fragmentShader: `varying vec3 d;uniform vec3 hor,zen,sun,sunC,moon;uniform float night,t,space;${space ? noise3(5) : NOISE3}
  void main(){vec3 v=normalize(d);if(space>.5){float mw=pow(f3(v*3.+3.),3.);gl_FragColor=vec4(mix(vec3(.10,.05,.22),vec3(.02,.16,.24),f3(v*2.1))*mw*1.21,1.);return;}float y=max(v.y,0.);vec3 dayc=mix(hor,zen,pow(smoothstep(0.,.55,y),.6));float s=max(dot(v,normalize(sun)),0.);
  dayc+=sunC*(pow(s,900.)*22.+pow(s,24.)*.4+pow(s,5.)*.16);
  float cl=v.y>0.?smoothstep(.46,.8,f3(vec3(v.xz/(v.y+.16)*1.1+t*.004,t*.006)))*smoothstep(.0,.12,v.y):0.;dayc=mix(dayc,hor*1.15+sunC*.12,cl*.6);
  vec3 c=dayc*mix(1.,.045,night);
  if(night>.01&&v.y>-.05){vec3 q=v*170.;vec3 cell=floor(q);float h=h3(cell);float st=h>.985?pow(max(0.,1.-length(fract(q)-.5)*2.4),3.)*(h-.985)*900.:0.;
  float mw=pow(f3(v*3.+3.),3.);vec3 neb=mix(vec3(.10,.05,.22),vec3(.02,.16,.24),f3(v*2.1))*mw*2.2;
  c+=(vec3(st)*mix(vec3(1.,.8,.6),vec3(.7,.85,1.),fract(h*91.))+neb*.55)*night*.9;}
  vec3 mp=normalize(vec3(-.46,.2,-.8));float mr=.21;float b=dot(v,mp);if(b>.55){float dd=1.-b*b;float r2=mr*mr;
   if(b>0.&&dd<r2){vec3 n=normalize(v*(b-sqrt(r2-dd))-mp);float li=max(dot(n,normalize(sun+vec3(.7,.6,.5))),0.);float ba=f3(vec3(n.y*9.+f3(n*4.)*1.4,n.x*.8,1.));vec3 mc=mix(moon,moon*vec3(1.35,1.2,1.05),ba)*(.55+.8*ba);float e=smoothstep(r2,r2*.93,dd);c=mix(c,mix(c,mc*li*1.1,mix(.62,.96,night)),e);}
   vec3 rn=normalize(vec3(.28,.93,.22));float den=dot(v,rn);float k=dot(mp,rn)/den;vec3 hp=v*k-mp;float rr=length(hp)/mr;if(k>0.&&rr>1.35&&rr<2.3&&!(dd<r2&&b>0.&&k>b)){float a=(.35+.65*n3(vec3(rr*26.,1.,1.)))*smoothstep(1.35,1.45,rr)*smoothstep(2.3,2.1,rr);c=mix(c,moon*1.25*mix(1.,.6,night),a*.5);}}
  gl_FragColor=vec4(c,1.);}`
});

// ---------- Planeten ----------
const planetMat = (a, b, c, o = {}) => new T.ShaderMaterial({
  uniforms: { a: { value: C3(a) }, b: { value: C3(b) }, c: { value: C3(c) }, atm: { value: C3(o.atm || '#8fd8ff') }, sun: { value: new T.Vector3(1, .4, .6) }, t: U.time, sc: { value: o.scale || 2.2 }, sea: { value: o.sea ?? .47 }, city: { value: o.city || 0 }, seed: { value: o.seed || 1 }, cl: { value: o.clouds ?? .5 }, gn: { value: o.gain || 1 }, dt: { value: o.detail || 0 } },
  vertexShader: 'varying vec3 p,n,w;void main(){p=normalize(position);n=normalize(mat3(modelMatrix)*normal);vec4 q=modelMatrix*vec4(position,1.);w=q.xyz;gl_Position=projectionMatrix*viewMatrix*q;}',
  fragmentShader: `varying vec3 p,n,w;uniform vec3 a,b,c,atm,sun;uniform float t,sc,sea,city,seed,cl,gn,dt;${NOISE3}
  void main(){vec3 q=p*sc+seed*13.7;float wv=f3(q*1.7+5.);float h=f3(q+wv*.7);vec3 L=normalize(sun),V=normalize(cameraPosition-w),N=normalize(n);float g=dot(n,L);
  if(h>=sea&&g>-.45){float e=.012;N=normalize(n-(vec3(f3(q+vec3(e,0,0)+wv*.7),f3(q+vec3(0,e,0)+wv*.7),f3(q+vec3(0,0,e)+wv*.7))-h)/e*.10);}float d=max(dot(N,L),0.); // Relief nur auf Land im Licht
  float land=smoothstep(sea-.01,sea+.02,h);vec3 col=a*(.55+h);if(land>0.)col=mix(col,mix(b,c,smoothstep(sea,sea+.22,h+f3(q*9.)*.12-.06)),land);col=mix(col,vec3(.93,.96,1.),smoothstep(.78,.9,abs(p.y)+h*.22-.1)*.8);
  if(dt>0.){float k=f3(q*7.+wv*2.),k2=f3(q*26.);col*=mix(1.,.3+.9*k+.6*k2,dt);col=mix(vec3(dot(col,vec3(.3,.6,.1))),col,1.5)*1.1;}float cd=smoothstep(.5+.07*dt,.72,f3(p*sc*1.4+vec3(t*.008,seed,wv*.6)))*cl;vec3 o=mix(col,vec3(1.),cd)*(d*1.35*gn+.015);o+=(1.-land)*(1.-cd)*pow(max(dot(reflect(-L,N),V),0.),40.)*vec3(1.,.9,.7)*.9;
  if(city*land>0.&&g<.12){float ci=step(.62,n3(q*34.))*step(.5,n3(q*7.))*land*city*smoothstep(.12,-.2,g);o+=vec3(1.,.66,.28)*ci*2.4;}
  float rim=pow(1.-max(dot(n,V),0.),2.6);o+=atm*rim*smoothstep(-.25,.5,g)*mix(1.5,.42,dt);gl_FragColor=vec4(o,1.);}`
});
const airMat = c => new T.ShaderMaterial({ side: T.BackSide, transparent: true, depthWrite: false, blending: T.AdditiveBlending, uniforms: { c: { value: C3(c) }, sun: { value: new T.Vector3(1, .4, .6) }, k: { value: 1 } },
  vertexShader: 'varying vec3 n,w;void main(){n=normalize(mat3(modelMatrix)*normal);vec4 q=modelMatrix*vec4(position,1.);w=q.xyz;gl_Position=projectionMatrix*viewMatrix*q;}',
  fragmentShader: 'varying vec3 n,w;uniform vec3 c,sun;uniform float k;void main(){vec3 V=normalize(cameraPosition-w);float r=pow(max(-dot(n,V),0.)*2.6,2.2);gl_FragColor=vec4(c*min(r,1.6)*smoothstep(-.35,.5,dot(n,normalize(sun)))*k,1.);}' });

// ---------- Nachbearbeitung: Leuchten, Filmkurve, Farbklang ----------
const vs = 'varying vec2 u;void main(){u=uv;gl_Position=vec4(position.xy,0.,1.);}';
class Post {
  constructor(r) {
    this.r = r; this.s = new T.Scene(); this.c = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1); this.q = new T.Mesh(new T.PlaneGeometry(2, 2)); this.q.frustumCulled = false; this.s.add(this.q);
    const m = (f, u, o) => new T.ShaderMaterial({ vertexShader: vs, fragmentShader: 'varying vec2 u;' + f, uniforms: u, depthTest: false, depthWrite: false, toneMapped: false, ...o });
    this.down = m('uniform sampler2D t;uniform vec2 px;uniform float first;void main(){vec3 c=vec3(0.);for(int i=0;i<4;i++){vec2 o=vec2(i<2?-1.:1.,i==0||i==2?-1.:1.);vec3 s=min(texture2D(t,u+o*px).rgb,vec3(24.));if(first>.5){float l=max(s.r,max(s.g,s.b));s*=smoothstep(.85,2.2,l);}c+=s;}gl_FragColor=vec4(c*.25,1.);}', { t: { value: null }, px: { value: new T.Vector2() }, first: { value: 0 } });
    this.up = m('uniform sampler2D t;uniform vec2 px;void main(){vec3 c=texture2D(t,u).rgb*4.;for(int i=0;i<4;i++){vec2 o=vec2(i<2?-1.:1.,i==0||i==2?-1.:1.);c+=texture2D(t,u+o*px).rgb*1.+texture2D(t,u+(i<2?vec2(o.y,0.):vec2(0.,o.y))*px).rgb*2.;}gl_FragColor=vec4(c/16.,1.);}', { t: { value: null }, px: { value: new T.Vector2() } }, { blending: T.AdditiveBlending, transparent: true });
    this.fin = m(`uniform sampler2D t,b;uniform float ex,fade,time,asp;uniform vec3 fc,sh,hi;vec3 aces(vec3 x){return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);}
      void main(){vec2 d=u-.5;vec3 c=texture2D(t,u).rgb+texture2D(b,u).rgb*${Q.by('.24', '.17', '.15')};c*=ex*(1.-dot(d,d)*.85);c=aces(c);float l=dot(c,vec3(.3,.59,.11));c=mix(c,c*mix(sh,hi,smoothstep(.0,.75,l)),.55);c=mix(vec3(l),c,1.12);c=mix(c,fc,fade);
      c=pow(max(c,0.),vec3(1./2.2));c+=${Q.l ? '(fract(sin(dot(u*vec2(1231.,917.)+time,vec2(12.9898,78.233)))*43758.5453)-.5)*.018' : '0.'};gl_FragColor=vec4(c,1.);}`, { t: { value: null }, b: { value: null }, ex: { value: 1 }, fade: { value: 0 }, time: { value: 0 }, asp: { value: 1 }, fc: { value: C3('#ffffff') }, sh: { value: new T.Color(.86, .97, 1.12) }, hi: { value: new T.Color(1.06, 1, .93) } });
    this.L = [];
  }
  // Farbformat mit 4 statt 8 Byte je Punkt, Deckkraft braucht hier niemand. Kann ein Geraet es nicht fehlerfrei, bleibt das alte.
  // Alte Handys malen auch in das nicht: dort 8 Bit, helle Stellen werden matter, aber das Bild bleibt nicht schwarz.
  packs() {
    const r = this.r, gl = r.getContext(), wide = { type: T.HalfFloatType, format: T.RGBAFormat }, slim = { type: T.HalfFloatType, format: 'RGB', internalFormat: 'R11F_G11F_B10F' }, fits = (o, samples = 0) => { let ok = false; while (gl.getError()) { /* alte Meldungen leeren */ }
      const t = new T.WebGLRenderTarget(4, 4, { ...o, samples }); try { r.setRenderTarget(t); r.clear(); ok = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE && !gl.getError(); } catch { } r.setRenderTarget(null); t.dispose(); return ok; };
    if (r.capabilities.isWebGL2 && gl.getExtension('EXT_color_buffer_float') && fits(slim, Q.by(0, 2, 4))) return slim; return fits(wide) ? wide : { type: T.UnsignedByteType, format: T.RGBAFormat };
  }
  size(w, h, samples) { [this.main, ...this.L].forEach(e => e?.dispose()); const o = this.kind ??= this.packs(); this.main = new T.WebGLRenderTarget(w, h, { ...o, samples }); this.L = Q.by([2, 4, 5], [1, 2, 3, 4, 5], [1, 2, 3, 4, 5, 6]).map(i => new T.WebGLRenderTarget(Math.max(2, w >> i), Math.max(2, h >> i), { ...o, depthBuffer: false })); }
  go(m, to) { this.q.material = m; this.r.setRenderTarget(to); this.r.render(this.s, this.c); }
  render(scene, cam) {
    const r = this.r; r.autoClear = true; r.setRenderTarget(this.main); const sun = r.shadowMap.needsUpdate; r.render(scene, cam); this.n = { calls: r.info.render.calls, tris: r.info.render.triangles, sun }; r.autoClear = false; r.shadowMap.needsUpdate = false;
    let src = this.main; this.L.forEach((l, i) => { const u = this.down.uniforms; u.t.value = src.texture; u.px.value.set(.5 / l.width, .5 / l.height); u.first.value = i ? 0 : 1; this.go(this.down, l); src = l; });
    for (let i = this.L.length - 1; i > 0; i--) { const u = this.up.uniforms; u.t.value = this.L[i].texture; u.px.value.set(1 / this.L[i].width, 1 / this.L[i].height); this.go(this.up, this.L[i - 1]); }
    this.fin.uniforms.t.value = this.main.texture; this.fin.uniforms.b.value = this.L[0].texture; this.go(this.fin, null); r.autoClear = true;
  }
}
