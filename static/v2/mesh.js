// Fertige Meshes aus tools/v2_meshes laden (gzip, Differenzen, 16-Bit-Punkte). Fehlt ein Paket, bleiben die Baukasten-Modelle.
const Mesh = (() => {
  const lib = {}, geo = {}, K = { sol: .5, win: 1 / 9, shard: .22, shard2: .3 };
  async function load(url, fits) { // fits(Kopf) = false: anderes Format als der Code erwartet, gilt als nicht geladen. Der Start ruft map(Mesh.load) auf, dann steht hier nur eine Nummer
    try {
      const early = window.GC_V2_EARLY?.[url]; if (early) delete window.GC_V2_EARLY[url]; /* Stadt und Schiffe sind schon seit dem Kopf der Seite unterwegs */ let r = await early, more = !(early && !r); r ||= await fetch(url); if (r.status >= 500 && more) { await new Promise(f => setTimeout(f, 700)); r = await fetch(url); } /* hoechstens ein zweiter Versuch */ if (!r.ok || !window.DecompressionStream) return false;
      const b = await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer(), n = new DataView(b).getUint32(0, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n))), u = new Uint8Array(b); let o = 4 + n;
      const run = (c, sg) => { const a = sg ? new Int16Array(c) : new Uint16Array(c); let v = 0; for (let i = 0; i < c; i++) { v = v + u[o + i] + (u[o + c + i] << 8) & 65535; a[i] = v; } o += c * 2; return a; };
      if (typeof fits === 'function' && !fits(head)) { console.warn('V2 mesh pack', url, 'format'); return false; }
      for (const k in head) { const m = head[k]; lib[k] = { piv: m.p, rig: m.b, L: m.c.map(([part, st, mat, nv, ni]) => { const c = { part, st, mat, nv, ni, p: [run(nv, 1), run(nv, 1), run(nv, 1)], ix: run(ni), s: m.s }; c.ox = new Int8Array(b, o, nv); c.oz = new Int8Array(b, o + nv, nv); c.oc = new Uint8Array(b, o + nv * 2, nv); c.fl = new Uint8Array(b, o + nv * 3, nv); o += nv * 4; if (m.b) { c.w = new Uint8Array(b, o, nv * 5); o += nv * 5; } /* Knochen 1, Knochen 2, Anteil, Stueck, Schein */ return c; }) }; }
      return true;
    } catch (e) { console.warn('V2 mesh pack', url, e); return false; }
  }
  function build(L) { // Stuecke mit gleichem Material zu einer Geometrie
    const nv = L.reduce((s, c) => s + c.nv, 0), ni = L.reduce((s, c) => s + c.ni, 0), P = new Float32Array(nv * 3), N = new Int8Array(nv * 4), O = new Uint8Array(nv * 4), T2 = new Float32Array(nv * 2), I = nv > 65535 ? new Uint32Array(ni) : new Uint16Array(ni), B = L[0].w && [new Uint8Array(nv * 4), new Uint8Array(nv * 4)]; let v = 0, q = 0;
    for (const c of L) {
      const k = K[c.mat] || 1 / 15; for (let i = 0; i < c.ni; i++) I[q + i] = c.ix[i] + v; q += c.ni;
      for (let i = 0; i < c.nv; i++, v++) {
        const x = c.p[0][i] * c.s, y = c.p[1][i] * c.s, z = c.p[2][i] * c.s, ax = c.fl[i] & 3; P[v * 3] = x; P[v * 3 + 1] = y; P[v * 3 + 2] = z; T2[v * 2] = (ax === 0 ? z : x) * k; T2[v * 2 + 1] = (ax === 1 ? z : y) * k;
        let a = c.ox[i] / 127, b = c.oz[i] / 127, h = 1 - Math.abs(a) - Math.abs(b); if (h < 0) { const e = a; a = (1 - Math.abs(b)) * (a >= 0 ? 1 : -1); b = (1 - Math.abs(e)) * (b >= 0 ? 1 : -1); } const l = 127 / Math.hypot(a, b, h); N[v * 4] = a * l; N[v * 4 + 1] = h * l; N[v * 4 + 2] = b * l; O[v * 4] = c.oc[i]; O[v * 4 + 1] = c.fl[i] & 4 ? 255 : 0; if (B) { const w = c.w, n = c.nv; B[0][v * 4] = w[i]; B[0][v * 4 + 1] = w[n + i]; B[1][v * 4] = w[n * 2 + i]; B[1][v * 4 + 1] = 255 - w[n * 2 + i]; O[v * 4 + 2] = w[n * 3 + i]; O[v * 4 + 3] = w[n * 4 + i]; }
      }
    }
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(P, 3)); g.setAttribute('normal', new T.BufferAttribute(N, 4, true)); g.setAttribute('uv', new T.BufferAttribute(T2, 2)); g.setAttribute('aO', new T.BufferAttribute(O, 4, true)); g.setIndex(new T.BufferAttribute(I, 1)); if (B) { g.setAttribute('skinIndex', new T.BufferAttribute(B[0], 4)); g.setAttribute('skinWeight', new T.BufferAttribute(B[1], 4, true)); g.boundingSphere = new T.Sphere(new T.Vector3(0, 0, 3), 22); } return g;
  }
  // Modell bis Ausbaustufe n; bewegte Teile haengen als Gruppen in userData.parts
  function make(key, n = 2, shadow = true) {
    const m = lib[key], o = new T.Group(), parts = o.userData.parts = {}, by = {}; for (const c of m.L) if (c.st <= n) (by[c.part + '|' + c.mat] ??= []).push(c);
    if (m.rig) { // ein Netz je Material, von Knochen gebogen; die Knochen heissen wie die Teile und stehen in userData.parts
      const B = m.rig.map(([name, up, x, y, z]) => { const e = parts[name] = new T.Bone(), q = m.rig[up]; e.name = name; e.position.set(x - (q?.[2] || 0), y - (q?.[3] || 0), z - (q?.[4] || 0)); return e; }); m.rig.forEach(([, up], i) => (B[up] || o).add(B[i])); o.updateMatrixWorld(true); const S = o.userData.bones = new T.Skeleton(B);
      for (const id in by) { const mat = id.slice(1), g = geo[key + n + id] ??= build(by[id]); g.userData.keep = 1; const e = new T.SkinnedMesh(g, MAT[mat] || MAT.gun); e.name = mat; e.castShadow = shadow; e.receiveShadow = true; o.add(e); e.bind(S, e.matrixWorld); }
      return o;
    }
    for (const id in by) { const [part, mat] = id.split('|'), k = key + n + id; let to = o; if (part) { to = parts[part]; if (!to) { to = parts[part] = new T.Group(); to.position.fromArray(m.piv[part]); to.name = part; o.add(to); } } const g = geo[k] ??= build(by[id]); g.userData.keep = 1; const e = new T.Mesh(g, MAT[mat] || MAT.gun); e.castShadow = shadow && mat !== 'glass'; e.receiveShadow = true; to.add(e); }
    return o;
  }
  return { load, make, has: k => !!lib[k], tris: k => lib[k]?.L.reduce((s, c) => s + c.ni / 3, 0) };
})();
