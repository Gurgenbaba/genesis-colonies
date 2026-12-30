// GC-COMBAT-TYPES-001: Waffe, Schild und Flucht. Einstellung je Planet, Wahl beim Angriff, Zeilen im Kampfbericht. Regeln und Zahlen kommen vom Server.
const Duel = (() => {
  let C, el, cat = null, S = null, run = 0; const seen = new Map();
  const esc = s => C.esc(s), say = (k, o = {}) => C.t(k).replace(/%\((\w+)\)s/g, (_, q) => o[q] ?? '').replace(/%%/g, '%'), on = k => !!C.flags?.[k];
  const ICON = { // eckig gezeichnet, gleiche Strichstaerke
    missile: 'M4 20l4-1 9-9 1-5-5 1-9 9zM10 8L6 9l-2 4M16 14l-1 4-4 2', pulse: 'M2 12h4l3-8 5 16 3-8h5', beam: 'M2 8h20M2 16h20M6 12h12M2 5v6M22 13v6',
    mirror: 'M12 2l8 4v6l-8 10L4 12V6zM8 14l8-7', interceptor: 'M12 2l8 4v6l-8 10L4 12V6zM12 7v8M8 11h8', damper: 'M12 2l8 4v6l-8 10L4 12V6zM7 9h10M8 13h8' };
  const icon = k => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[k] || 'M5 12h14'}"/></svg>`, name = (side, k) => say(`combat_type_${side}_${k}`);
  // drei Karten je Seite; jede sagt selbst, wogegen sie hilft
  function cards(side, at, mark) {
    const other = side === 'weapon' ? 'shield' : 'weapon';
    return `<div class="cards" role="group" aria-label="${esc(say(`combat_types_${side}_label`))}"><h3>${esc(say(`combat_types_${side}_label`))}</h3>${(cat?.[side + 's'] || []).map(q => `<button data-duel-${side}="${q.key}" aria-pressed="${q.key === at}" class="${q.key === at ? 'on' : ''} ${mark === q.key ? 'best' : ''}">${icon(q.key)}<b>${esc(name(side, q.key))}</b><small>${esc(say('combat_types_strong_against', { type: name(other, q.strong_against) }))}</small></button>`).join('')}</div>`;
  }
  async function book(planet) { const r = await C.api('/api/combat-types?planet_id=' + planet); if (r.ok) cat = r.data; return r.ok ? r.data : null; }

  // ---------- Angriff ----------
  const last = () => { try { return JSON.parse(localStorage.getItem('gc_v2_duel')) || {}; } catch { return {}; } };
  const before = () => ({ weapon: last().weapon || null, shield: last().shield || null });
  async function aim(p) { // p: das offene Flottenfenster; liefert true, wenn neu gezeichnet werden soll
    if (!on('types')) return false; p.duel ??= before(); let fresh = false; if (!cat) fresh = !!await book(C.planet());
    const id = p.p.slot.planet_id; if (id && !p.duel.asked) { p.duel.asked = true; const r = await C.api('/api/combat-types/target?planet_id=' + id); if (r.ok && r.data.types) { p.duel.foe = r.data.types; p.duel.intel = r.data.intel; fresh = true; } } return fresh;
  }
  const against = (side, foe) => (cat?.[side + 's'] || []).find(q => q.strong_against === foe)?.key;
  function attack(p) { // Auswahl im Flottenfenster
    if (!on('types') || !cat) return ''; const d = p.duel ??= before(); const f = d.foe, w = f && against('weapon', f.shield), s = f && against('shield', f.weapon);
    return `<div class="duel">${f ? `<div class="spot"><b>${esc(say('combat_types_intel_title'))} ${d.intel.level}</b><span>${esc(say('combat_types_weapon_label'))}: ${esc(f.weapon ? name('weapon', f.weapon) : say('combat_types_spy_unset'))}</span><span>${esc(say('combat_types_shield_label'))}: ${esc(f.shield ? name('shield', f.shield) : say('combat_types_spy_unset'))}</span></div>` : ''}${cards('weapon', d.weapon, w)}${cards('shield', d.shield, s)}</div>`;
  }
  const order = p => p.duel ? { combat_weapon: p.duel.weapon, combat_shield: p.duel.shield } : {};
  function honor(v) { const h = v?.honor; if (!h) return ''; const n = Math.abs(Number(h.change) || 0); return `<div class="honor ${h.warning || ''}"><b>${esc(say('combat_honor_own', { points: h.honor }))}</b>${h.warning_key ? `<span>${esc(say(h.warning_key, { points: n }))}</span>` : ''}</div>`; }

  // ---------- Planet ----------
  const row = m => `<button data-duel-evade="${m.key}" aria-pressed="${m.key === S.mode}" class="${m.key === S.mode ? 'on' : ''}"><b>${esc(say(m.name_key))}</b><small>${esc(say(m.hint_key))}</small></button>`;
  function draw() {
    if (!S) return; const L = S.left ? Math.max(0, S.left - C.now()) : 0, k = S.evade?.emergency_start?.[S.mode];
    el.innerHTML = `<button class="x" data-duel-x aria-label="×">×</button><h2>${esc(say('v2_duel_title'))}</h2>${!S.ready ? `<p class="lead">${esc(say(S.bad ? 'v2_failed' : 'v2_loading'))}</p>` : `${S.types ? `<p class="lead">${esc(say('combat_types_planet_hint'))}</p>${L ? `<p class="lock">${esc(say('combat_types_change_in', { time: C.dur(L) }))}</p>` : ''}<div class="${L ? 'shut' : ''}">${cards('weapon', S.weapon)}${cards('shield', S.shield)}</div>` : ''}
      ${S.evade ? `<div class="flee"><h3>${esc(say('v2_duel_flee'))}</h3>${S.modes.map(row).join('')}${k?.problem ? `<p class="lock">${esc(say('fleet_evade_problem_' + k.problem))}</p>` : k?.fuel_cost != null ? `<p>${esc(say('fleet_evade_cost_now', { need: C.fmt(k.fuel_cost), have: C.fmt(S.evade.fuel_have) }))}</p>` : ''}</div>` : ''}<button class="go" data-duel-save ${S.busy || !dirty() ? 'disabled' : ''}>${esc(say('v2_duel_save'))}</button>`}`;
  }
  const typed = () => S.types && (S.weapon !== S.types.weapon || S.shield !== S.types.shield), dirty = () => typed() || S.evade && S.mode !== S.evade.mode;
  async function open() {
    const me = ++run, id = C.planet(); S = { id }; el.hidden = false; el.scrollTop = 0; document.body.classList.add('sheeted'); draw();
    const [a, b] = await Promise.all([on('types') && book(id), on('evade') && C.api('/api/fleet-evade?planet_id=' + id)]); if (me !== run || !S) return;
    if (a) { S.types = a.planet; S.weapon = a.planet.weapon; S.shield = a.planet.shield; S.left = a.planet.can_change ? 0 : a.planet.changeable_at; } if (b?.ok) { S.evade = b.data.planet; S.modes = b.data.modes; S.mode = S.evade.mode; } S.ready = !!(S.types || S.evade); S.bad = !S.ready; draw();
  }
  async function save() {
    if (!S || S.busy) return; S.busy = true; draw(); const me = run, jobs = []; if (typed()) jobs.push(C.api('/api/combat-types/planet', { planet_id: S.id, weapon: S.weapon, shield: S.shield })); if (S.evade && S.mode !== S.evade.mode) jobs.push(C.api('/api/fleet-evade/planet', { planet_id: S.id, mode: S.mode }));
    const bad = (await Promise.all(jobs)).find(r => !r.ok); C.toast(bad ? C.why(bad) : say('v2_duel_saved'), !!bad); if (me === run && S) await open();
  }
  function close() { if (!S) return false; S = null; run++; el.hidden = true; el.innerHTML = ''; document.body.classList.remove('sheeted'); return true; }
  const HOUSE = ['command_center', 'defense_factory', 'shield_generator', 'orbital_shipyard', 'barracks'], button = key => (on('types') || on('evade')) && HOUSE.includes(key) ? `<button class="go alt" data-duel-open>${esc(say('v2_duel_title'))}</button>` : '';

  // ---------- Kampfbericht ----------
  function report(m) {
    const T = m.combat_types, h = m.honor, L = []; const pct = f => (f >= 1 ? '+' : '') + Math.round((f - 1) * 100);
    if (T) { const side = q => [T[q]?.weapon && name('weapon', T[q].weapon), T[q]?.shield && name('shield', T[q].shield)].filter(Boolean).join(', ') || say('combat_types_spy_unset'); L.push(`${m.attacker_name}: ${side('attacker')}`, T.defender_hidden ? say('combat_types_report_hidden') : `${m.defender_name}: ${side('defender')}`); for (const q of ['attacker', 'defender']) if (T[q + '_hit_factor'] && T[q + '_hit_factor'] !== 1) L.push(`${m[q + '_name']}: ${say('combat_types_report_hits', { percent: pct(T[q + '_hit_factor']) })}`); }
    if (m.intel_revealed) L.push(say('combat_types_report_intel', { level: m.intel_revealed.level }));
    if (h?.titan) L.push(h.before == null ? say('combat_honor_report_titan_defender', { tank: h.titan.tank_pct, boost: h.titan.boost_pct }) : say('combat_honor_report_titan_attacker')); else if (h?.change) L.push(say('combat_honor_change', h));
    const e = m.evade && { ...m.evade, ships: Object.values(m.evade.ships || {}).reduce((q, v) => q + Number(v), 0) }, x = m.evade_failed; if (e) L.push(e.target_coords ? say('fleet_evade_report_defender', { count: C.fmt(e.ships), coords: e.target_coords, fuel: C.fmt(e.fuel) }) : say('fleet_evade_report_attacker', { count: C.fmt(e.ships) }));
    if (x) L.push(x.fuel_needed == null ? say('fleet_evade_report_no_planet') : say('fleet_evade_report_no_fuel', { need: C.fmt(x.fuel_needed), have: C.fmt(x.fuel_have) })); return L.join('\n');
  }
  function init(c) {
    C = c; el = document.getElementById('duel'); if (!el) return;
    el.addEventListener('click', e => { const b = e.target.closest('button'), d = b?.dataset; if (!d || !S) return; if ('duelX' in d) return close(); if ('duelSave' in d) return save(); if (d.duelEvade) S.mode = d.duelEvade; else if (S.left && S.left > C.now()) return; else if (d.duelWeapon) S.weapon = S.weapon === d.duelWeapon ? null : d.duelWeapon; else if (d.duelShield) S.shield = S.shield === d.duelShield ? null : d.duelShield; const y = el.scrollTop; draw(); el.scrollTop = y; });
  }
  // Klick auf eine Karte im Flottenfenster
  function pick(p, d) { if (!p?.duel || !(d.duelWeapon || d.duelShield)) return false; const s = d.duelWeapon ? 'weapon' : 'shield', k = d.duelWeapon || d.duelShield; p.duel[s] = p.duel[s] === k ? null : k; try { localStorage.setItem('gc_v2_duel', JSON.stringify({ weapon: p.duel.weapon, shield: p.duel.shield })); } catch { /* nur Komfort */ } return true; }
  // Auswahlfelder fuer den Kampfsimulator
  const FIX = { weapon: ['missile', 'pulse', 'beam'], shield: ['mirror', 'interceptor', 'damper'] };
  function choose(pick, at) { return on('types') ? Object.keys(FIX).map(s => pick('q_' + s, say(`combat_types_${s}_label`), [['', say('combat_types_none')], ...FIX[s].map(k => [k, name(s, k)])], at?.[s] || '')) : []; }
  const sim = v => on('types') ? { attacker_types: v.a_q, defender_types: v.d_q } : {};
  return { choose, sim, init, open, close, button, aim, attack, order, honor, pick, report, get on() { return !!S; } };
})();
