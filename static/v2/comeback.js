// GC-COMEBACK-001: Geschenkehalle und kleiner Einstieg. Was ein Geschenk enthaelt und wer es bekommt, entscheidet der Server.
const Comeback = (() => {
  const calm = matchMedia('(prefers-reduced-motion:reduce)').matches, GOT = 'claimed', FREE = s => s === 'open' || s === 'late';
  const paint = { day: std('#16305e', .36, .5), big: std('#701226', .34, .45), off: std('#2c333b', .7, .3) };
  let bits = null, beam = null, inner = null, chip = null, timer = 0;

  // ---------- Geschenkkiste ----------
  // Einmal gebaut, danach nur noch kopiert: alle Kisten teilen sich ihre Formen
  function parts() {
    if (bits) return bits; const box = new Kit(), lid = new Kit(), bow = new Kit();
    box.add('tan', G.bev(3, 2.1, 3, .22, .1), 0, 0, 0).add('cy', G.box(2.86, .07, 2.86), 0, 2.08, 0);
    for (const r of [0, X90]) { box.add('gold', G.box(.52, 2.08, 3.1), 0, 0, 0, 0, r); lid.add('gold', G.box(.56, .1, 3.36), 0, .56, 0, 0, r).add('gold', G.box(.56, .56, 3.42), 0, 0, 0, 0, r); }
    box.ring(4, 1.94, (x, z, a) => box.add('gun', G.bev(.34, 2.2, .34, .08, .04), x, 0, z, 0, a), TAU / 8);
    lid.add('tan', G.bev(3.3, .6, 3.3, .26, .1), 0, 0, 0); lid.add('cy', G.box(3.34, .06, 3.34), 0, .05, 0);
    for (const s of [-1, 1]) bow.add('gold', new T.TorusGeometry(.46, .13, 8, 22), s * .5, .42, 0, .25, s * .35, s * .5, [1.15, .8, 1.5]).add('gold', G.box(.3, .07, 1.05), s * .4, .02, .42, .18, s * .5);
    bow.add('gold', G.sph(.25, TAU, 14), 0, .3, 0);
    bits = [box, lid, bow].map(k => { const o = k.build(false); o.children.forEach(e => { e.geometry.userData.keep = 1; }); return o; });
    const c = new T.CylinderGeometry(1.7, 1.05, 5.4, 24, 1, true).translate(0, 2.7, 0); c.userData.keep = 1; const m = new T.ShaderMaterial({ transparent: true, depthWrite: false, side: T.DoubleSide, blending: T.AdditiveBlending, uniforms: { t: U.time }, vertexShader: 'varying float h,a;void main(){h=position.y/5.4;a=atan(position.x,position.z);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}', fragmentShader: 'varying float h,a;uniform float t;void main(){float s=.6+.4*sin(a*9.+t*.8)*sin(a*5.-t*.5);gl_FragColor=vec4(vec3(1.,.74,.32)*s,pow(max(0.,1.-h),1.7)*.3);}' });
    beam = [c, m]; inner = G.box(2.8, .06, 2.8).translate(0, -.14, 0); inner.userData.keep = 1; return bits;
  }
  function crate(q, size) {
    return c => {
      const g = new T.Group(), [box, lid, bow] = parts().map(o => o.clone()), top = new T.Group(), got = q.status === GOT, free = FREE(q.status), skin = q.status === 'gone' ? paint.off : q.big ? paint.big : paint.day, all = new T.Group();
      for (const o of [box, lid]) o.traverse(e => { if (e.material === MAT.tan) e.material = skin; else if (e.material === MAT.cy) e.material = free ? MAT.amb : got ? MAT.blk : MAT.cy; });
      bow.position.y = .62; top.add(lid); if (!got) top.add(bow); all.add(box, top);
      // abgeholt: der Deckel steht an der Rueckkante aufgeklappt und bleibt so ueber der eigenen Kiste
      if (got) { const a = -.85; top.position.set(0, 2.16 - 1.65 * Math.sin(a), -1.5 + 1.65 * Math.cos(a)); top.rotation.x = a; lid.traverse(e => { if (e.material === MAT.blk) e.visible = false; }); top.add(new T.Mesh(inner, MAT.blk)); } else top.position.y = 2.16;
      if (free && Q.l) all.add(Object.assign(new T.Mesh(...beam), { renderOrder: 3 }));
      all.scale.setScalar(size); all.position.y = 1.35; const p = Mesh.make('plinth', 2, false); p.traverse(e => { if (e.material === MAT.cy) e.material = MAT[c] || MAT.cy; }); g.add(all, p);
      return [g, (got ? 6.6 : 5.2) * Math.max(.9, size), (t, i) => { if (calm) return; all.rotation.y = Math.sin(t * .35 + i * 1.3) * .22; if (free) { const u = .5 + .5 * Math.sin(t * 1.6 + i); top.position.y = 2.42 + u * .3; top.rotation.z = Math.sin(t * 1.1 + i) * .07; } }];
    };
  }
  // Funken beim Abholen: ein Zeichenaufruf, verschwindet von selbst
  function burst(id) {
    const H = Halls.now, at = H?.at[id]?.g.position; if (!at || calm) return; const n = Q.by(36, 80, 130), im = new T.InstancedMesh(new T.OctahedronGeometry(.13), new T.MeshBasicMaterial({ color: C3('#ffc850').multiplyScalar(2.4) }), n), o = new T.Object3D(), t0 = U.time.value;
    const V = Array.from({ length: n }, () => { const a = Math.random() * TAU, r = 1.2 + Math.random() * 3.4; return [Math.cos(a) * r, 6 + Math.random() * 6, Math.sin(a) * r, Math.random() * 6]; }); im.userData.own = 1; im.frustumCulled = false; im.position.copy(at); im.position.y += 2.4; H.s.add(im);
    H.f.push(t => { const s = t - t0; if (!im.visible) return; if (s > 2.2) { im.visible = false; return; } V.forEach(([x, y, z, r], i) => { o.position.set(x * s, y * s - 5.5 * s * s, z * s); o.rotation.set(r + s * 5, r, s * 3); o.scale.setScalar(Math.max(.001, 1 - s / 2.2)); o.updateMatrix(); im.setMatrixAt(i, o.matrix); }); im.instanceMatrix.needsUpdate = true; });
  }

  // ---------- Halle ----------
  function view(d, { t, act, loot, C, open, prize }) {
    note(d); if (!d.on) return { items: [], note: t('comeback_over') };
    const day = s => String(s).replace('{date}', d.farewell.label), rule = d.eligible ? '' : t('comeback_rule').replace('{n}', d.need_level);
    const item = (q, name, more = {}) => ({
      id: q.id, name, build: crate(q, q.today ? 1.06 : q.big ? .96 : .8), tint: FREE(q.status) ? 'amb' : q.status === GOT ? 'blk' : q.big ? 'mag' : 'cy', dim: q.status === GOT || q.status === 'gone', ready: FREE(q.status),
      sub: q.status === 'wait' ? t('comeback_st_wait').replace('{date}', q.label) : FREE(q.status) ? '' : t('comeback_st_' + q.status), loot: loot(q.loot), note: q.status === 'locked' ? rule : '', timer: q.status === 'wait' ? q.opens_at : 0,
      acts: q.status === GOT || q.status === 'gone' ? [] : [act(t(q.status === 'late' ? 'comeback_catch' : 'comeback_claim'), '/api/comeback/claim', { gift: q.id }, { off: !FREE(q.status), window: true, done() {}, after: r => { prize(r); burst(q.id); } })], ...more,
    });
    const days = d.days.map(q => item(q, t('comeback_day_n').replace('{n}', q.day), q.today ? { big: true, value: t('comeback_today') } : { value: q.label }));
    // vorn in der Mitte steht heute, links davon die letzten Tage, rechts die naechsten
    const bye = item(d.farewell, t('comeback_farewell'), { value: d.farewell.label, text: day(t('comeback_farewell_text')) }), at = Math.max(0, d.days.findIndex(q => q.today)), next = days.slice(at + 1), past = days.slice(0, at), back = [...(d.welcome ? [item(d.welcome, t('comeback_welcome'), { big: true, text: t('comeback_welcome_text') })] : [])];
    const side = past.slice(-(3 - back.length)); while (side.length + back.length < 3 && next.length > 3) side.unshift(next.pop());
    const items = [...back, ...side, days[at], ...next.slice(0, 3), ...past.slice(0, Math.max(0, past.length - side.length)), ...next.slice(3), bye];
    if (Halls.grid) items.splice(0, items.length, ...back, ...days, bye); // im Regal zaehlen die Tage der Reihe nach, aufgeschlagen ist heute
    return { items, start: Halls.grid ? back.length + at : 0, head: [[t('comeback_waiting'), d.count], [t('comeback_ends'), C.dur(d.end - C.now())], [t('comeback_catch_left'), `${d.catch_left} / ${d.catch_max}`]], extra: d.discount ? [{ name: t('comeback_discount').replace('{n}', d.discount), run: () => open('shop') }] : [] };
  }

  // Preise der Shophalle: Streichpreis nur, wenn der Server einen echten Vergleichspreis nennt
  const price = (p, t) => p.sale_label ? { value: p.sale_label, facts: [[t('comeback_sale'), p.sale_label], ...(p.reference_label ? [[t('comeback_sale_was'), p.reference_label]] : [])] } : {};

  const sale = (s, t) => s.sale ? [[t('comeback_sale'), `−${s.sale.percent} % · ${s.sale.until}`]] : [];

  // ---------- Einstieg ----------
  function note(d) { // zeigt nur etwas, solange ein Geschenk wartet
    if (!chip) return; const n = d?.on === false ? 0 : Number(d?.count) || 0; chip.hidden = !n; chip.querySelector('b').textContent = n; clearTimeout(timer);
    if (d?.next_at && d.next_at < d.end) timer = setTimeout(look, (Math.max(5, d.next_at - d.now) + 5 + Math.random() * 180) * 1000); // nach Mitternacht verteilt nachsehen
  }
  async function look() { if (document.visibilityState !== 'visible') { document.addEventListener('visibilitychange', look, { once: true }); return; } try { const r = await fetch('/api/comeback/state', { headers: { Accept: 'application/json' }, credentials: 'same-origin' }); if (r.ok) note((await r.json()).comeback); } catch { /* beim naechsten Laden */ } }
  addEventListener('DOMContentLoaded', () => {
    const b = JSON.parse(document.getElementById('gc-v2').textContent).comeback; if (!b) return; chip = document.createElement('button'); chip.id = 'gift'; chip.className = 'hud'; chip.hidden = true;
    chip.innerHTML = '<svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 13h20v11H4zM2 8h24v5H2zM14 8v16M14 8C9 8 7 3 10 3s4 5 4 5 1-5 4-5 1 5-4 5"/></svg><span></span><b></b>'; chip.querySelector('span').textContent = b.label; chip.setAttribute('aria-label', b.label);
    chip.addEventListener('click', () => Decks.open('comeback')); document.body.append(chip); note({ on: true, ...b });
  });
  return { view, price, sale };
})();
