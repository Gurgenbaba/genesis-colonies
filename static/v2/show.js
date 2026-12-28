// GC-V2-WORLD-001: kurze Auftritte in der Kolonie. Ausbau fertig: Schockwelle, Lichtsaeule, Funken. Einschlag: Strahlen auf den Schild.
// Reine Anzeige; ausgeloest wird sie nur von Stufen und Ankunftszeiten des Servers. Danach ist alles wieder weg.
const Show = (() => {
  const L = [], calm = matchMedia('(prefers-reduced-motion:reduce)').matches, X = Math.PI / 2;
  const glow = (c, k, o = 1) => new T.MeshBasicMaterial({ color: C3(c).multiplyScalar(k), transparent: true, opacity: o, depthWrite: false, blending: T.AdditiveBlending, side: T.DoubleSide });
  function add(s, wait, life, objs, tick) { if (L.length > 24) return; for (const o of objs) { o.visible = false; s.add(o); } L.push({ s, t: -wait, life, objs, tick }); }
  function gone(e) { for (const o of e.objs) { e.s.remove(o); if (!o.isSprite) o.geometry.dispose(); o.material.dispose(); } }
  const wave = (R, c) => new T.Mesh(new T.RingGeometry(.955, 1, 72).rotateX(-X), glow(c, 1.7));
  // Lichtsaeule aus feinen Strahlen: verblasst nach oben und an den Raendern
  function pillar(R, h, c) { const g = new T.CylinderGeometry(R, R, h, 36, 1, true).translate(0, h / 2, 0), m = new T.ShaderMaterial({ transparent: true, depthWrite: false, side: T.DoubleSide, blending: T.AdditiveBlending, uniforms: { c: { value: C3(c) }, o: { value: 0 }, t: U.time }, vertexShader: 'varying vec2 u;varying vec3 n,v;void main(){u=uv;vec4 q=modelViewMatrix*vec4(position,1.);n=normalMatrix*normal;v=-q.xyz;gl_Position=projectionMatrix*q;}', fragmentShader: 'varying vec2 u;varying vec3 n,v;uniform vec3 c;uniform float o,t;void main(){float f=abs(dot(normalize(n),normalize(v))),s=.55+.45*sin(u.x*188.)*sin(u.x*75.+t*2.);gl_FragColor=vec4(c*f*f*s*pow(max(0.,1.-u.y),2.2)*o,1.);}' }); Object.defineProperty(m, 'opacity', { get: () => m.uniforms.o.value, set: v => { if (m.uniforms) m.uniforms.o.value = v; } }); return new T.Mesh(g, m); }
  function sparks(n, R, c, size) { const p = new Float32Array(n * 3), v = []; for (let i = 0; i < n; i++) { const w = Math.random() * 6.283, q = R * (.5 + Math.random() * .5); p.set([Math.cos(w) * q, 0, Math.sin(w) * q], i * 3); v.push([Math.cos(w) * (2 + Math.random() * 5), 9 + Math.random() * 15, Math.sin(w) * (2 + Math.random() * 5)]); } const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(p, 3)); const o = new T.Points(g, new T.PointsMaterial({ map: glowTex, size, color: C3(c).multiplyScalar(2.5), transparent: true, depthWrite: false, blending: T.AdditiveBlending })); o.frustumCulled = false; o.userData.v = v; return o; }
  function fly(o, dt, fade) { const p = o.geometry.attributes.position, v = o.userData.v; for (let i = 0; i < v.length; i++) { v[i][1] -= 17 * dt; p.setXYZ(i, p.getX(i) + v[i][0] * dt, p.getY(i) + v[i][1] * dt, p.getZ(i) + v[i][2] * dt); } p.needsUpdate = true; o.material.opacity = fade; }

  function up(s, [x, z, R, h], top) {
    if (calm) return; if (typeof Life !== 'undefined') Life.wave(x, z); const a = wave(R, '#ffcf6a'), b = wave(R, '#46e5ff'), c = pillar(R * .8, Math.min(top, 30) + 26, '#ffcf6a'), d = sparks(Q.by(24, 50, 90), R * .8, '#ffd27a', 1.5); for (const o of [a, b, c, d]) o.position.set(x, h + .5, z);
    add(s, 0, 3.2, [a, b, c, d], (t, dt) => { const u = Math.min(1, t / 1.5), w = Math.min(1, Math.max(0, t - .3) / 1.7), e = 1 - (1 - u) ** 3, f = 1 - (1 - w) ** 3; a.scale.setScalar(R * (.4 + 2.2 * e)); a.material.opacity = 1 - u; b.scale.setScalar(R * (.4 + 3 * f)); b.material.opacity = .8 * (1 - w); const k = Math.sin(Math.min(1, t / 2.6) * Math.PI); c.material.opacity = .75 * k; c.scale.set(.4 + .6 * k, 1, .4 + .6 * k); fly(d, dt, Math.max(0, 1 - t / 3)); });
    // Abnahme: ein Lichtring faehrt am fertigen Bau hoch, oben platzen drei Funkengarben auf
    const H = Math.min(top, 30) + 2, m = pillar(R * .98, 3.4, '#46e5ff'), k = wave(R, '#c8f6ff'); add(s, .15, 2.1, [m, k], t => { const u = smooth(0, 1, Math.min(1, t / 1.9)), y = h + .4 + u * H, o = Math.min(1, t * 5) * (1 - smooth(.82, 1, u)); m.position.set(x, y, z); m.rotation.x = Math.PI; k.position.set(x, y, z); k.scale.setScalar(R); m.material.opacity = .9 * o; k.material.opacity = o; });
    ['#ffd27a', '#7fe8ff', '#ffffff'].forEach((q, i) => { const e = sparks(Q.by(16, 34, 60), 1, q, 1.1), f = halo(q, 1, 1), w = i * 2.1 + .6, X1 = x + Math.cos(w) * R * .45, Z1 = z + Math.sin(w) * R * .45, y = h + H + 2 + i * 1.6; for (const v of e.userData.v) { const a1 = Math.random() * 6.283, b1 = Math.random() * 2 - 1, r1 = (7 + Math.random() * 5) * 1; const s1 = Math.sqrt(1 - b1 * b1); v[0] = Math.cos(a1) * s1 * r1; v[1] = b1 * r1 + 4; v[2] = Math.sin(a1) * s1 * r1; } e.position.set(X1, y, Z1); f.position.set(X1, y, Z1); add(s, 1.75 + i * .32, 1.9, [e, f], (t, dt) => { fly(e, dt, Math.max(0, 1 - t / 1.8)); f.scale.setScalar(16 * Math.max(.01, 1 - t * 2.4)); f.material.opacity = Math.max(0, 1 - t * 2.4); }); });
  }

  // Treffer auf dem Schild (Halbachsen wie die Schildkuppel). Wie der Kampf ausging, sagt der Bericht.
  function strike(s) {
    if (calm) return; for (let i = 0, n = Q.by(5, 7, 10); i < n; i++) {
      const w = 3.3 + Math.random() * 2.8, r = .74 + Math.random() * .2, p = new T.Vector3(Math.cos(w) * r * 92, 44 * Math.sqrt(1 - r * r) - 3, Math.sin(w) * r * 66 - 4), dir = new T.Vector3(.35 + (Math.random() - .5) * .2, 1, -.55).normalize(), red = i % 3 ? '#ff5a3a' : '#ffb45a';
      const beam = new T.Mesh(new T.CylinderGeometry(.55, .55, 150, 8, 1, true).translate(0, 75, 0), glow(red, 5)), ring = new T.Mesh(new T.RingGeometry(.72, 1, 48), glow('#6fdcff', 3)), hit = halo(red, 1, 1), nor = new T.Vector3(p.x / 92 ** 2, (p.y + 3) / 44 ** 2, (p.z + 4) / 66 ** 2).normalize();
      beam.material.blending = ring.material.blending = T.NormalBlending; /* auch vor hellem Schnee sichtbar */ beam.position.copy(p); beam.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), dir); ring.position.copy(p); ring.quaternion.setFromUnitVectors(new T.Vector3(0, 0, 1), nor); hit.position.copy(p);
      add(s, i * .34 + Math.random() * .2, 1.3, [beam, ring, hit], t => { const u = Math.min(1, t / 1.25); beam.material.opacity = Math.max(0, 1 - (t / .6) ** 2); ring.scale.setScalar(1.5 + 15 * (1 - (1 - u) ** 2)); ring.material.opacity = (1 - u) * .9; hit.scale.setScalar(26 * (1 - u) + 4); hit.material.opacity = 1 - u; });
    }
  }

  function tick(s, dt) { for (let i = L.length - 1; i >= 0; i--) { const e = L[i]; if (e.s !== s) { gone(e); L.splice(i, 1); continue; } e.t += dt; if (e.t < 0) continue; if (e.t >= e.life) { gone(e); L.splice(i, 1); continue; } for (const o of e.objs) o.visible = true; e.tick(e.t, dt); } }
  return { up, strike, tick, get n() { return L.length; } };
})();
