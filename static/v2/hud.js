// Geisterklick: ein Tipp auf die 3D-Flaeche oeffnet schon beim Loslassen ein Fenster, und der Browser schickt den Klick
// hinterher an das, was jetzt unter dem Finger liegt. Verworfen wird nur ein Klick auf einen Knopf, der beim Aufsetzen des
// Fingers dort noch nicht zu sehen war. Tastatur, Vorleseprogramme und Klicks aus dem Programm gehen immer durch.
const Taps = (() => {
  const ACT = 'button,a[href],input,select,textarea,label,summary,[role=button],[data-go],[data-way]', LATE = 1500, NEAR = 24, SLIP = 300, AMOUNT = ['max', 'until', 'eta', 'prog', 'end']; let down = null, slid = -1e9;
  const act = e => e?.closest?.(ACT) || null, plain = x => String(x || '').replace(/\d[\d.,\s]*\p{L}*/gu, '').trim(), mid = e => { const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; };
  // Was ein Knopf tut: Ueberschrift seines Fensters und data-Felder. Mengen und die Schrift darauf duerfen sich beim Neuzeichnen aendern
  const mark = a => [a.tagName, a.id, plain(a.closest('.side,#pop,#room,#deck')?.querySelector('h2')?.textContent), ...Object.keys(a.dataset).sort().map(k => AMOUNT.includes(k) ? k : k + '=' + a.dataset[k])].join('|');
  // Knoepfe, die am Finger zu sehen sind: das iPhone schiebt einen knappen Tipp auf den naechsten davon
  function around(e, a) {
    const L = new Set(a ? [a] : []); for (let r = 8; r <= NEAR; r += 8) for (let i = 0; i < 8; i++) { const b = act(document.elementFromPoint(e.clientX + r * Math.cos(i * Math.PI / 4), e.clientY + r * Math.sin(i * Math.PI / 4))); if (b) L.add(b); }
    return [...L].map(b => ({ b, m: mark(b), p: mid(b) }));
  }
  function press(e) { if (e.isPrimary === false) return; down = { t: e.target, near: around(e, act(e.target)), at: e.timeStamp, slip: e.timeStamp - slid < SLIP }; }
  function lift(e) { if (down && e.isPrimary !== false) down.at = e.timeStamp; }
  function own(e) {
    if (!e.isTrusted || !e.detail || !down || e.timeStamp - down.at > LATE) return true;
    const a = act(e.target); if (!a) return e.target === down.t || e.target.contains(down.t) || down.t.contains(e.target) || !down.t.isConnected;
    if (down.slip && !a.closest('#nav')) return false; // der Alarm hat die Seite eben erst verschoben, der Finger zielte noch auf den alten Platz
    if (down.near.some(n => n.b === a || a.control === n.b || n.b.control === a)) return true; // auch Beschriftung und ihr Feld
    const m = mark(a), p = mid(a); return down.near.some(n => !n.b.isConnected && n.m === m && Math.hypot(n.p[0] - p[0], n.p[1] - p[1]) <= NEAR); // waehrend des Tippens neu gezeichnet
  }
  function guard(e) { const ok = own(e); if (e.type === 'click') down = null; if (!ok) { e.preventDefault(); e.stopImmediatePropagation(); } }
  return { press, lift, guard, plain, slide() { slid = performance.now(); }, drop() { down = null; } };
})();
for (const [k, f] of [['pointerdown', Taps.press], ['pointerup', Taps.lift], ['pointercancel', Taps.drop], ['mousedown', Taps.guard], ['mouseup', Taps.guard], ['click', Taps.guard]]) window.addEventListener(k, f, true);
// GC-V2-WORLD-001: Bauschleife und Angriffsalarm. Beide stehen in jeder Ansicht und zeigen nur, was der Server meldet.
const Hud = (() => {
  let C, prev = null, planet = 0, seen = '', quiet = (() => { try { return sessionStorage.getItem('gc_v2_quiet') || ''; } catch { return ''; } })(), near = [], asked = 0, ctx = null, siren = 0, title = document.title, foes = [];
  const $ = (s, r = document) => r.querySelector(s), box = () => $('#jobs'), KEY = 'gc_v2_orders', LANES = ['build', 'tech', 'orbital_shipyard', 'defense_factory', 'barracks', 'fly'], FULL = 6;
  const get = k => { try { return localStorage.getItem(k); } catch { return null; } }, put = (k, v) => { try { localStorage.setItem(k, v); } catch { } };
  const slim = () => innerWidth <= 820 || innerHeight <= 520; // am Handy verdeckt die offene Liste die Szene: sie klappt mit jedem Wechsel der Ansicht zu
  let wide = !slim() && get(KEY) !== '0', inHall = false, open = wide; // in Raeumen startet die Leiste schmal, dort stehen Dinge dahinter

  // ---------- Bauschleife ----------
  const lane = k => k === 'build' ? C.t('v2_lane_build') : k === 'tech' ? C.t('v2_lane_tech') : k === 'fly' ? C.t('v2_lane_fly') : C.building(k);
  // Zeit einsetzen: der Server beschleunigt immer den vordersten Auftrag einer Schleife, deshalb steht der Blitz nur dort
  const DOMAIN = { build: 'build', tech: 'research', orbital_shipyard: 'shipyard', defense_factory: 'defense', barracks: 'troops' }; let boosting = '', sending = false;
  const head = (L, j) => DOMAIN[j.kind] && j.active && !L.some(q => q.kind === j.kind && q.active && q.end < j.end);
  function boostKeys(j) {
    const have = Number(C.time().balance_sec) || 0, left = j.end - C.now(), key = (sec, name) => `<button data-tk="${sec}" data-lane="${j.kind}">${C.esc(name)}</button>`;
    return `<div class="tk"><small>${C.esc(C.t('timekeeper_modal_balance'))}<b>${C.esc(C.time().label || '0')}</b></small>${have ? `${left > 1800 && have > 1800 ? key(1800, C.t('timekeeper_apply_partial_30')) : ''}${left > 7200 && have > 7200 ? key(7200, C.t('timekeeper_apply_partial_120')) : ''}<button data-tk="all" data-lane="${j.kind}" class="all">${C.esc(C.t(have < left ? 'timekeeper_apply_max' : 'timekeeper_apply_finish'))}<b data-cost="${j.end}"></b></button>` : `<span>${C.esc(C.t('timekeeper_error_insufficient'))}</span>${['inventory', 'login_rewards'].map(k => `<button data-gain="${k}">${C.esc(C.name(k))}</button>`).join('')}`}</div>`;
  }
  async function boost(b) {
    if (sending) return; sending = true; const all = b.dataset.tk === 'all'; b.disabled = true;
    try {
      const r = await C.api('/api/timekeeper/apply', { domain: DOMAIN[b.dataset.lane], mode: all ? 'finish' : 'partial', seconds: all ? 0 : Number(b.dataset.tk), planet_id: C.planet() });
      C.toast(r.ok ? C.t('v2_boosted').replace('%s', C.dur(r.seconds_applied)) : C.why(r), !r.ok); if (r.ok && r.jobs_finished) boosting = ''; await C.boosted(r.timekeeper);
    } finally { sending = false; b.disabled = false; }
  }
  const row = j => `<button data-job="${j.id}" class="${j.active ? '' : 'wait'}" title="${C.esc(j.name)}"><img src="${j.img}" alt=""><span>${C.esc(j.name)}${j.lvl ? ` ${j.lvl}` : j.amount > 1 ? ` ×${C.fmt(j.amount)}` : ''}<b></b></span><i></i></button>`;
  function draw(J, slots) {
    open = C.hall() ? inHall : wide; if (!C.hall()) inHall = false; const e = box(), by = k => J.filter(j => j.kind === k).sort((a, b) => b.active - a.active || a.end - b.end); e.list = J; news(J);
    const rows = LANES.map(k => { const L = by(k), max = slots[k], n = max?.used ?? L.length, own = max?.open !== false; if (!L.length && !(open && own && (k === 'build' || k === 'tech'))) return '';
      const show = L.slice(0, open ? FULL : 1), rest = L.length - show.length; return `<section data-lane="${k}"><h3>${C.esc(lane(k))}<b>${max?.limit ? `${n} / ${max.limit}` : n}</b></h3>${show.map(j => open && head(L, j) ? `<div class="now">${row(j)}<button class="zap" data-boost="${k}" aria-expanded="${boosting === k}" title="${C.esc(C.t('v2_boost'))}" aria-label="${C.esc(C.t('v2_boost'))}">⚡</button></div>${boosting === k ? boostKeys(j) : ''}` : row(j)).join('')}${rest > 0 ? `<button class="rest" data-orders="${open && k === 'fly' ? 'fleet' : 1}">+${rest}</button>` : ''}${!L.length ? `<button class="free" data-free="${k}">${C.esc(C.t('v2_lane_free'))}</button>` : ''}</section>`; }).join('');
    const h = `<button class="head" data-orders="${open ? 0 : 1}" aria-expanded="${open}"><span>${C.esc(C.t('v2_orders'))}</span><b>${J.length}</b></button>${rows}`;
    e.classList.toggle('open', open); e.classList.toggle('none', !J.length); if (e.dataset.h !== h) { const y = e.scrollTop; e.innerHTML = h; e.dataset.h = h; e.scrollTop = y; }
  }
  function toggle(v) { if (C.hall()) inHall = v; else { wide = v; if (!slim()) put(KEY, v ? '1' : '0'); } }
  function fold() { if (slim()) wide = false; }
  // was seit dem letzten Stand fertig wurde oder ankam
  function news(J) {
    const now = C.now(), here = C.planet(); if (prev && planet === here) for (const j of prev) if (j.active && j.end <= now + 2 && !J.some(q => q.id === j.id)) { C.toast(j.kind === 'fly' ? `${C.t(j.back ? 'v2_fleet_back' : 'v2_fleet_there')}: ${j.name}` : `${C.t('v2_finished')}: ${j.name}${j.lvl ? ` ${j.lvl}` : j.amount > 1 ? ` ×${C.fmt(j.amount)}` : ''}`); if (j.kind !== 'fly') { Voice.tone('gain'); const e = box(); e.classList.remove('done'); e.offsetWidth; e.classList.add('done'); } break; }
    prev = J; planet = here;
  }

  // ---------- Naechstes Ziel ----------
  // Startaufgaben des Servers: eine kleine Karte fuehrt neue Spieler zum richtigen Ort
  let small = get('gc_v2_goal') === '0', step = null;
  // "Los": beim ersten Schiff steht gleich das leichteste da (sonst glaenzt dort "Ausbauen"), bei der Flotte sagt die Meldung, was zu tun ist
  const EASY = 'spark_drone';
  async function start(I) {
    const p = String(I.route || '').split('?')[0], sky = $('#nav [data-v=system]'); if (p === '/fleet' && sky) { sky.click(); return C.toast(C.t(I.hint_key)); }
    C.goal(I); if (p !== '/shipyard') return;
    for (let i = 0; i < 40; i++) {
      await new Promise(f => setTimeout(f, 100)); if (!$('#room.on')) { if (i > 9) return; continue; }
      const L = [...document.querySelectorAll('#room .strip [data-item]')], own = L.find(b => b.dataset.item === EASY); if (!own) continue; if (!L[0].classList.contains('on')) return;
      (L.slice(1).find(b => !b.querySelector('img[style]')) || own).click(); return $('#room .strip .on')?.scrollIntoView({ inline: 'center', block: 'nearest' });
    }
  }
  function goal(I) {
    const e = $('#goal'), on = !!I?.active && !!I.title_key; if (on && step !== null && I.step_index > step) C.toast([C.t('v2_finished'), done].join(': ')); step = on ? I.step_index : null; e.hidden = !on; if (!on) return; done = C.t(I.title_key);
    const n = Math.min(Number(I.progress) || 0, I.target), h = small ? `<button data-goal="show">${C.esc(C.t('v2_goal'))}<b>${I.step_index + 1} / ${I.step_count}</b></button>` : `<header><span>${C.esc(C.t('v2_goal'))}</span><b>${I.step_index + 1} / ${I.step_count}</b><button data-goal="hide" aria-label="${C.esc(C.t('v2_goal_hide'))}">×</button></header><h2>${C.esc(done)}</h2><p>${C.esc(C.t(I.hint_key))}</p><div>${I.target > 1 ? `<i style="--p:${n / I.target}"></i><b>${n} / ${I.target}</b>` : ''}<button data-goal="go">${C.esc(C.t('initiation_go_btn'))}</button></div>`;
    e.classList.toggle('small', small); e.go = I; if (e.dataset.h !== h) { e.innerHTML = h; e.dataset.h = h; }
  }
  let done = '';

  // ---------- Alarm ----------
  const KIND = { attack: 'attack', spy: 'spy' }, kindOf = m => KIND[m] || 'fleet', RANK = { attack: 0, spy: 1, fleet: 2 };
  // Angriffe aus der Meldung des Servers, ergaenzt um das, was das eigene Radar schon weiss
  function read(a) {
    const now = C.now(), radar = new Map((a?.radar_contacts || []).map(c => [c.movement_id, c])), L = (a?.incoming_attacks || []).map(q => ({ id: q.movement_id, kind: kindOf(q.mission_type), mission: q.mission_type, at: Number(q.arrival_at) || 0, planet: q.target_planet_id, radar: radar.get(q.movement_id) }));
    return L.filter(q => q.at > now - 30).sort((x, y) => RANK[x.kind] - RANK[y.kind] || x.at - y.at);
  }
  const clock = s => { s = Math.max(0, Math.ceil(s)); const h = s / 3600 | 0, m = s % 3600 / 60 | 0, p = v => String(v).padStart(2, '0'); return h ? `${h}:${p(m)}:${p(s % 60)}` : `${p(m)}:${p(s % 60)}`; };
  const MARK = { attack: '<path d="M12 2 23 21H1z"/><path d="M12 9v6M12 17.5v.5"/>', spy: '<path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><path d="M12 9v6M9 12h6"/>', fleet: '<path d="M12 2l5 18-5-4-5 4z"/>' };
  const mark = k => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">${MARK[k]}</svg>`;
  function detail(q) {
    const r = q.radar, o = []; if (r) { if (r.owner_name) o.push(r.owner_name); if (r.origin) o.push(`${C.t('v2_alarm_from')} ${r.origin.galaxy}:${r.origin.system}`); for (const k in r.ships_by_role || {}) o.push(`~${C.fmt(r.ships_by_role[k])} ${C.t('v2_role_' + k, C.t('fleet_role_' + k, k))}`); } return o.join(' · ');
  }
  // Wo der Alarm steht, damit er nichts verdeckt: hochkant und am PC schiebt er die Anzeigen um seine Hoehe nach unten,
  // sonst liegt er im freien Streifen links neben den Rohstoffen. lid = Hoehe, line = nur eine Zeile, Knoepfe nach einem Tipp
  function dock(W, H, view, small, free) {
    const tall = W <= 820 && W <= H, low = H <= 520 && !tall; if (!tall && free < 240) return { lid: small ? 44 : 52, side: false, line: true }; /* sehr schmal: die Rohstoffe nehmen die ganze Zeile */ if (small) return tall && view !== 'view' && view !== 'hall' ? { lid: 44, side: false, line: true } : { lid: 0, side: true, line: true };
    if (tall) return view === 'view' ? { lid: 96, side: false, line: false } : { lid: 52, side: false, line: true };
    if (low && view !== 'cover' || view === 'hall' || view === 'room') return { lid: 0, side: true, line: free < 700 }; return { lid: 52, side: false, line: W < 760 };
  }
  function berth(jolt) { // jolt: ein Alarm kommt oder geht, der Spieler hat nichts gedrueckt
    const e = $('#alarm'), on = !e.hidden, B = document.body, x = Math.round($('#res').getBoundingClientRect().left), open = s => { const q = $(s); return !!q && !q.hidden; }, view = open('#menu') || open('#page') || open('#boss') ? 'cover' : Decks.on ? 'hall' : B.classList.contains('in') ? 'room' : open('#pop') ? 'window' : 'view', d = on ? dock(innerWidth, innerHeight, view, tiny, x) : { lid: 0 };
    if (x !== edge) B.style.setProperty('--free', ((edge = x) < 240 ? innerWidth - 4 : x) + 'px'); if (on) { const c = [kind, tiny ? 'small' : '', d.side ? 'al-side' : '', d.line ? 'al-line' : '', 'al-' + view, more ? 'al-open' : '', ...['new', 'soon', 'last'].filter(k => e.classList.contains(k))].filter(Boolean).join(' '); if (e.className !== c) e.className = c; }
    if (d.lid !== lid) { lid = d.lid; if (jolt) Taps.slide(); B.style.setProperty('--al', lid + 'px'); B.classList.toggle('lid', lid > 0); Halls.lid = lid; Decks.refit(); const m = $('#toast'); if (m?.style.top) m.style.top = Math.round($('#pop').getBoundingClientRect().top + 60) + 'px'; /* das Fenster ist gerutscht, die Meldung bleibt unter seinem Titel */ }
  }
  let kind = '', until = 0, tiny = false, more = false, known = '', lid = 0, edge = -1; const moved = new MutationObserver(() => { if (foes.length) berth(); });
  moved.observe(document.body, { attributes: true, attributeFilter: ['class'] }); for (const k of ['#menu', '#page', '#boss', '#pop']) if ($(k)) moved.observe($(k), { attributes: true, attributeFilter: ['hidden'] }); addEventListener('resize', () => berth());
  function alarm(a, same) {
    const hit = !same && foes.find(q => q.kind === 'attack' && q.at <= C.now() + 2 && !(a?.incoming_attacks || []).some(r => r.movement_id === q.id)); if (hit && hit.planet === C.planet()) C.strike(hit); if (hit) C.toast([C.world(hit.planet)?.name, C.t('v2_alarm_over')].filter(Boolean).join(': '), true);
    if (!same) foes = read(a); const e = $('#alarm'), key = foes.map(q => q.id).sort().join(), fresh = foes.filter(q => !quiet.split(',').includes(String(q.id))), small = !fresh.length, top = fresh[0] || foes[0]; // ein neuer Angriff steht vorn, auch wenn der vorige klein gemacht ist
    document.body.classList.toggle('alert', foes.some(q => q.kind === 'attack'));
    if (!top) { if (!e.hidden) { e.hidden = true; e.innerHTML = e.dataset.h = ''; known = ''; } more = false; berth(!same); document.title = title; near = []; return; }
    const p = C.world(top.planet), other = foes.filter(q => q !== top), line = q => `<li class="${q.kind}">${mark(q.kind)}<span>${C.esc(C.t('fleet_mission_' + q.mission, q.mission))} · ${C.esc(C.world(q.planet)?.name || '')}${detail(q) ? `<small>${C.esc(detail(q))}</small>` : ''}</span><b data-eta="${q.at}"></b></li>`;
    const h = small ? `<button class="chip" data-alarm="open" aria-label="${C.esc(C.t('v2_alarm_' + top.kind))}">${mark(top.kind)}<b data-eta="${top.at}"></b>${foes.length > 1 ? `<span>×${foes.length}</span>` : ''}</button>`
      : `<button class="main" data-alarm="more" aria-expanded="${more}">${mark(top.kind)}<span><strong>${C.esc(C.t('v2_alarm_' + top.kind))}</strong><small>${C.esc(p?.name || '')} ${C.esc(p?.coordinates_formatted || '')}</small></span><b data-eta="${top.at}"></b><i>${other.length ? `+${other.length}` : ''}</i></button>
        <div class="keys">${top.planet !== C.planet() ? `<button data-w="${top.planet}">${C.esc(C.t('v2_alarm_go'))}</button>` : `<button data-page="defense">${C.esc(C.building('defense_factory'))}</button><button data-v="system">${C.esc(C.t('v2_alarm_save'))}</button>`}<button data-alarm="quiet">${C.esc(C.t('v2_alarm_quiet'))}</button></div>
        ${more ? `<ul>${[top, ...other].map(line).join('')}</ul>` : ''}`;
    kind = top.kind; until = top.at; tiny = small; if (e.dataset.h !== h) { e.innerHTML = h; e.dataset.h = h; } e.hidden = false; e.dataset.key = key; berth(!same && (!known || fresh.some(q => !known.split(',').includes(String(q.id)))));
    if (fresh.some(q => !known.split(',').includes(String(q.id)))) { e.classList.remove('new'); e.offsetWidth; e.classList.add('new'); } known = key;
    // Ton nur bei neuem Angriff und in der letzten Minute, so laut wie in den Einstellungen
    const hot = foes.filter(q => q.kind === 'attack'), id = hot.map(q => q.id).sort().join(); if (id !== seen) { const old = (get('gc_v2_alarm_' + C.me) || '').split(','); seen = id; put('gc_v2_alarm_' + C.me, id); if (hot.some(q => !old.includes(String(q.id)))) sound(3); } tick();
  }
  function tick() {
    purse(); berth(); if (!foes.length) return; const now = C.now(), left = until - now; document.querySelectorAll('#alarm [data-eta]').forEach(b => { b.textContent = clock(b.dataset.eta - now); });
    $('#alarm').classList.toggle('soon', left < 300); $('#alarm').classList.toggle('last', left < 60); if (kind === 'attack') document.title = [clock(left), C.t('v2_alarm_attack')].join(' '); else document.title = title;
    if (foes.some(q => q.at < now - 1) && Date.now() - asked > 4000) { asked = Date.now(); C.refresh(); }
    // jeder Angriff meldet sich in seiner letzten Minute einmal, auch wenn gerade ein anderer im Streifen steht oder alle klein gemacht sind
    const due = foes.filter(q => q.kind === 'attack' && q.at > now && q.at - now < 60 && !near.includes(q.id)); if (due.length) { near = [...near, ...due.map(q => q.id)]; sound(5); }
  }
  // Sirene aus zwei Toenen, ohne Datei. Vor dem ersten Klick laesst der Browser keinen Ton zu, dann holt der Klick sie nach.
  function sound(n) {
    const vol = Math.min(1, Math.max(0, Number(C.volume) || 0)); if (!vol) return; siren = n; try { ctx ??= new (window.AudioContext || window.webkitAudioContext)(); } catch { return; } if (ctx.state !== 'running') { ctx.resume().then(play).catch(() => { }); return; } play();
    function play() { if (!siren || ctx.state !== 'running') return; const k = siren, g = ctx.createGain(), o = ctx.createOscillator(), f = ctx.createBiquadFilter(), t0 = ctx.currentTime + .03; siren = 0; o.type = 'sawtooth'; f.type = 'lowpass'; f.frequency.value = 1500; g.gain.value = 0; for (let i = 0; i < k; i++) { const a = t0 + i * .62; o.frequency.setValueAtTime(420, a); o.frequency.linearRampToValueAtTime(760, a + .28); o.frequency.linearRampToValueAtTime(420, a + .56); g.gain.setValueAtTime(0, a); g.gain.linearRampToValueAtTime(vol * .5, a + .05); g.gain.setValueAtTime(vol * .5, a + .44); g.gain.linearRampToValueAtTime(0, a + .58); } o.connect(f).connect(g).connect(ctx.destination); o.start(t0); o.stop(t0 + k * .62 + .1); }
  }
  addEventListener('pointerdown', () => { if (siren && ctx) sound(siren); }, { passive: true });

  // ---------- Rohstoffe: ein Sprung laeuft als Zahl durch und zeigt kurz, wie viel es war ----------
  const purseAt = {}; let purseOf = 0, purseT = 0;
  function purse() {
    const here = C.planet(), at = performance.now(), dim = document.body.classList.contains('dim'), calm = dim || purseOf !== here || at - purseT > 2500 || document.hidden; purseOf = dim ? 0 : here; purseT = at;
    for (const e of document.querySelectorAll('#res [data-r]')) { const k = e.dataset.r, v = k === 'energy' ? NaN : Decks.have(k), s = purseAt[k]; if (!Number.isFinite(v)) continue; const d = s ? v - s.v : 0; if (calm || !s) { purseAt[k] = { v, step: 0 }; continue; }
      if (s.step && Math.abs(d) > Math.max(20, s.v * .002, s.step * 4)) { Decks.roll(e.querySelector('span'), s.v, v, C.fmt, 700); e.querySelector('em')?.remove(); const f = document.createElement('em'); f.className = d > 0 ? 'more' : 'less'; f.textContent = (d > 0 ? '+' : '−') + C.fmt(Math.abs(d)); f.setAttribute('aria-hidden', 'true'); e.append(f); setTimeout(() => f.remove(), 1700); s.v = v; } else { s.v = v; s.step = Math.max(1, Math.abs(d)); } }
  }

  // ---------- Bedienung: jeder Druck antwortet im selben Bild ----------
  // SEND schickt etwas ab: ein Doppelklick zaehlt nur einmal. WAIT wartet auf den Server: bis zur Antwort laeuft ein Balken im Knopf.
  const SEND = '[data-do],[data-send],[data-recall],[data-hit],[data-auto],[data-tame],[data-room-do],[data-cancel],[data-tk],[data-deck-act],[data-keep],[data-deck-talk]', WAIT = '[data-recall],[data-send],[data-hit],[data-auto],[data-tame],[data-tk],[data-to],[data-visit],[data-w],[data-hop],[data-p=eater],[data-v=system]:not(.on),[data-v=orbit]:not(.on)'; let last = { t: 0 };
  const sign = b => JSON.stringify(b.dataset), wait = new Set(), free = () => { for (const b of wait) b.classList.remove('busy'); wait.clear(); };
  addEventListener('click', ev => {
    const b = ev.target.closest?.('button'); if (!b || !C) return; const at = performance.now(); if (b.matches(SEND)) { const s = sign(b); if (at - last.t < 350 && last.s === s) { ev.stopImmediatePropagation(); ev.preventDefault(); return; } last = { t: at, s }; }
    b.classList.add('hit-now'); setTimeout(() => b.classList.remove('hit-now'), 240); Voice.tone('tap'); if (b.matches(WAIT)) { last.w = at; b.classList.add('busy'); wait.add(b); setTimeout(() => { b.classList.remove('busy'); wait.delete(b); }, 5000); }
  }, true);
  try { new PerformanceObserver(l => { if (wait.size && l.getEntries().some(e => /\/api\//.test(e.name) && e.startTime > last.w)) free(); }).observe({ type: 'resource' }); } catch { }
  addEventListener('touchstart', () => { }, { passive: true }); // Safari zeigt :active nur mit diesem Lauscher
  // Toene haengen an der Meldung: so klingt jede Aktion gleich, egal woher sie kommt
  new MutationObserver(() => { const e = $('#toast'), on = e.classList.contains('on'); if (on) Voice.tone(e.classList.contains('bad') ? 'bad' : 'ok'); }).observe($('#toast'), { attributes: true, attributeFilter: ['class'] });
  // 1-9 Planeten, Umschalt+1-3 Ansichten, M Menue; im Raum gehen die Pfeile durch die Auswahl
  addEventListener('keydown', e => {
    if (!C || e.defaultPrevented || e.ctrlKey || e.altKey || e.metaKey || Pages.on || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName) || document.body.matches('.ride,.film')) return; const menu = !$('#menu').hidden, room = $('#room').classList.contains('on'), d = { ArrowLeft: -1, ArrowRight: 1 }[e.key], n = /^(?:Digit|Numpad)([1-9])$/.exec(e.code)?.[1]; let b = null;
    if (e.code === 'KeyM' && !e.repeat && !room) b = $('#nav [data-menu]'); else if (menu) return; else if (room && d) { if (Sheet.on && Sheet.walk(d)) return e.preventDefault(); const L = [...document.querySelectorAll('#room .strip button')], i = L.findIndex(q => q.classList.contains('on')); b = L[i + d]; }
    else if (n && !e.repeat && !room && !Decks.on && $('#boss').hidden) b = e.shiftKey ? document.querySelectorAll('#nav [data-v]')[n - 1] : document.querySelectorAll('#worlds [data-w]')[n - 1]; if (!b) return; e.preventDefault(); b.click(); if (room) $('#room .strip .on')?.scrollIntoView({ inline: 'center', block: 'nearest' });
  });
  $('#worlds').addEventListener('pointerover', e => { const b = e.target.closest('button'), i = b ? [...b.parentNode.children].indexOf(b) : -1; if (i >= 0 && i < 9 && !b.title.endsWith(']')) { b.title += ` [${i + 1}]`; b.setAttribute('aria-keyshortcuts', i + 1); } });

  document.addEventListener('click', ev => {
    const b = ev.target.closest?.('#jobs button,#alarm button,.tk button,#goal button'); if (!b) return; const d = b.dataset;
    if (b.closest('#alarm') && (d.v || d.w || d.page)) { Pages.menu(false); if (Pages.on) Pages.close(); if ($('#room').classList.contains('on')) $('#room [data-close]')?.click(); } // sonst wechselt die Ansicht unsichtbar hinter Raum oder Menue
    if (more && b.closest('.keys') && !d.alarm) { more = false; alarm(null, true); } // der Knopf fuehrt weg: aufgeklappte Einzelheiten schliessen
    if (d.goal) { if (d.goal === 'go') return start($('#goal').go); small = d.goal === 'hide'; put('gc_v2_goal', small ? '0' : '1'); C.redraw(); } else if (d.tk) boost(b); else if (d.gain) C.page(d.gain); else if (d.boost) { boosting = boosting === d.boost ? '' : d.boost; C.redraw(); } else if (d.orders === 'fleet') C.page('fleet'); else if (d.orders !== undefined) { toggle(d.orders === '1'); C.redraw(); } else if (d.free) C.free(d.free); else if (d.alarm === 'more') { more = !more; C.redraw(); } else if (d.alarm) { more = false; quiet = d.alarm === 'quiet' ? $('#alarm').dataset.key : ''; try { sessionStorage.setItem('gc_v2_quiet', quiet); } catch { } C.redraw(); }
  });

  // ---------- Zurueck-Taste und Wischen am Handy: schliesst zuerst, was offen ist, statt das Spiel zu verlassen ----------
  // Je offener Ebene liegt ein Eintrag im Verlauf. Gezaehlt wird am Bild, so macht jedes Fenster mit, ohne davon zu wissen.
  const LAYERS = ['dialog[open]', '#menu:not([hidden])', 'body.paged', 'body.film', 'body.ride', '#duel:not([hidden])', '#sheet:not([hidden])', '#room.on', '#boss:not([hidden])', '#pop:not([hidden])', '#deck:not([hidden])', '#deck:not([hidden])>.side', '#deck:not([hidden])>.prize'];
  let root = history.state?.gc | 0; const windows = () => LAYERS.filter(q => document.querySelector(q)).length; let step_ = root, sky = '', leap = 0, gone = false;
  const depth = () => { const v = document.body.dataset.v; if (v !== 'hall') sky = v; return root + windows() + (sky === 'system' || sky === 'orbit' ? 1 : 0); };
  function trail() {
    if (!C || gone || Date.now() < leap) return; const n = depth(); if (step_ > n) { leap = Date.now() + 1500; return history.go(n - step_); } while (step_ < n) history.pushState({ gc: ++step_ }, '');
  }
  function shut() {
    const d = document.querySelector('dialog[open]'); if (d) { const x = d.querySelector('[data-close]'); x ? x.click() : d.close(); } else if (windows()) document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true, cancelable: true })); else $('#nav [data-v=colony]')?.click();
  }
  addEventListener('popstate', ev => {
    if (gone) return;
    step_ = ev.state?.gc | 0; root = Math.min(root, step_); /* nach Neuladen in der Tiefe: Eintraege von vorher nie neu anlegen, sonst kommt man nicht mehr hinaus */ if (leap) { leap = 0; return; } if (!C) return;
    for (let i = 0; i < 9; i++) { const n = depth(); if (n <= Math.max(step_, root)) break; shut(); if (depth() >= n) break; }
  });
  for (const k of ['pagehide', 'gc-lost']) addEventListener(k, () => { gone = true; }); /* gleich wird neu geladen: keine Schritte mehr anlegen */ addEventListener('pageshow', () => { gone = false; }); document.addEventListener('click', () => setTimeout(trail, 0));

  return { init(c) { C = c; }, draw, fold, goal, boost: (L, j) => head(L, j) ? boostKeys(j) : '', alarm, tick() { trail(); tick(); }, show() { quiet = ''; C.redraw(); }, hits: id => foes.some(q => q.kind === 'attack' && q.planet === id), foes: id => foes.filter(q => q.planet === id) };
})();
