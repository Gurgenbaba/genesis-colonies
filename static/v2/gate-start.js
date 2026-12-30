// GC-V2-WORLD-001: startet die Szene hinter Startseite und Anmeldung und fuehrt die Kamera beim Scrollen.
(async () => {
  const { cfg, $, $$ } = GateUI, cv = $('#world'), body = document.body, STOPS = $$('#flow>section'), calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
  const rail = $('#rail'); if (rail) rail.innerHTML = STOPS.map(s => `<a href="#${s.id}" aria-label="${s.dataset.name.replace(/"/g, '&quot;')}"></a>`).join('');
  // Stand der Reise aus der Scrollposition: zwischen welchen Halten, wie weit
  function where() {
    const m = scrollY + innerHeight / 2, mid = STOPS.map(s => { const h = Math.min(s.offsetHeight, innerHeight) / 2; return [s.offsetTop + h, s.offsetTop + s.offsetHeight - h]; });
    let i = 0; while (i < STOPS.length - 1 && m > mid[i][1] + (mid[i + 1][0] - mid[i][1]) * .5) i++;
    let a = i, b = i, u = 0; if (m > mid[i][1] && i < STOPS.length - 1) { b = i + 1; u = (m - mid[i][1]) / (mid[b][0] - mid[i][1]); } else if (m < mid[i][0] && i) { a = i - 1; b = i; u = (m - mid[a][1]) / (mid[i][0] - mid[a][1]); }
    const s = mid[i]; return { i, a, b, u: Math.min(1, Math.max(0, (u - .12) / .76)), in: Math.min(1, Math.max(0, (m - s[0]) / Math.max(1, s[1] - s[0]))) };
  }
  if (rail) { const on = () => { const w = where(); [...rail.children].forEach((e, i) => e.classList.toggle('on', i === w.i)); const s = STOPS[w.i]; body.dataset.side = s.dataset.shot === 'colony' && w.in > .5 ? 'right' : s.dataset.side || 'left'; }; addEventListener('scroll', on, { passive: true }); addEventListener('resize', on); on(); }
  if (typeof THREE === 'undefined') return;
  try {
    await Mesh.load(cfg.meshes.ships); World.init(cv, {}); World.gate(cfg.worlds); Gate.warm(1); Mesh.load(cfg.meshes.titan, titanFits('ancient_leviathan')).then(ok => ok && Gate.beast());
  } catch (e) { console.warn('V2 gate', e); return; }
  body.classList.add('live'); let pull = 0; GateUI.onWarp(v => { pull = v; });
  if (!STOPS.length) { Gate.go('dock', 'dock', 1); const f = () => { Gate.jump(pull); requestAnimationFrame(f); }; return f(); }
  let city = false; const idle = window.requestIdleCallback || (f => setTimeout(f, 700));
  // Die Kolonie kommt erst, wenn die Seite steht
  setTimeout(async () => { const ok = await Mesh.load(cfg.meshes.city); idle(() => { try { World.prep({ land: 'dry', lv: Object.fromEntries(Object.keys(PLACE).map((k, i) => [k, 9 + i % 4 * 6])), titan: 'ancient_leviathan' }); city = ok || true; } catch (e) { console.warn('V2 city', e); } }); }, 900);
  $$('.uni').forEach(e => { const h = v => () => Gate.hot(v ? e.dataset.world : null); e.addEventListener('pointerenter', h(1)); e.addEventListener('pointerleave', h(0)); e.addEventListener('focusin', h(1)); e.addEventListener('focusout', h(0)); });
  const name = i => STOPS[i].dataset.shot;
  (function run() {
    requestAnimationFrame(run); const w = where(), a = name(w.a), b = name(w.b), far = Math.sin(Math.PI * w.u); let view = 'gate', jump = 0;
    if (a !== 'colony' && b !== 'colony') { Gate.go(a, b, w.u); if (a !== b && (a === 'worlds' || b === 'worlds')) jump = far * .9; }
    else if (a === b) { view = 'colony'; Gate.go('dive', 'dive', 1); }
    else if (b === 'colony') { Gate.go(a, 'dive', Math.min(1, w.u * 2)); jump = w.u < .5 ? w.u * 1.6 : 0; if (w.u > .5) view = 'colony'; }
    else { if (w.u < .5) view = 'colony'; Gate.go(b, b, 1); jump = w.u > .5 ? (1 - w.u) * 1.8 : 0; }
    if (view === 'colony' && !city) { view = 'gate'; Gate.go('dive', 'dive', 1); }
    if (view === 'colony') { const c = World.cams.colony.to, q = a === b ? w.in : b === 'colony' ? 0 : 1; c[0] = -14 + q * 30; c[2] = -8 + q * 6; c[3] = 92 - q * 26; c[4] = -.55 + q * 1.05; c[5] = 1.24 + q * .08; }
    Gate.jump(calm ? 0 : Math.max(pull, jump)); World.show(view);
  })();
})();
