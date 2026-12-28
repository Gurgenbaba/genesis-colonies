// GC-V2-WORLD-001: Datenblatt im Raum. Stufen als Saeulen, Werte als Balken, Gegner als Bilder. Alle Zahlen kommen vom Server.
const Sheet = (() => {
  let C, S = null, el, n = 0; const cache = new Map();
  const URL = { build: k => `/api/buildings/${k}/technical-data`, tech: k => `/api/research/${k}/technical-data`, orbital_shipyard: k => `/api/ships/${k}?format=json`, defense_factory: k => `/api/defense-units/${k}?format=json`, barracks: k => `/api/troop-units/${k}?format=json` };
  const num = v => { v = Number(v) || 0; return Math.abs(v) < 100 && v % 1 ? v.toLocaleString(document.documentElement.lang || 'de', { maximumFractionDigits: 2 }) : C.fmt(v); };
  const sign = v => (v > 0 ? '+' : '') + num(v), esc = s => C.esc(s), t = (k, d) => esc(C.t(k, d));
  const head = (title, text) => `<button class="x" data-sheet-x aria-label="×">×</button><h2>${esc(title)}</h2>${text ? `<p class="lead">${esc(text)}</p>` : ''}`;
  const boni = L => { const B = (L || []).map(b => [C.name(b.label_key), b.display]).filter(b => b[0] && b[1]); return B.length ? `<h3>${t('technical_active_bonuses')}</h3><div class="chips">${B.map(b => `<span>${esc(b[0])} <b>${esc(b[1])}</b></span>`).join('')}</div>` : ''; };

  // Gebaeude und Forschung: jede Stufe ist eine Saeule, ein Klick zeigt ihre Werte
  const val = l => Number(l.display?.value_at_level ?? l.effect_value) || 0;
  function levels(d) {
    const L = d.levels || [], top = Math.max(1, ...L.map(l => Math.abs(val(l)))), at = L.find(l => l.level === S.lvl) || L.find(l => l.row_role === 'next') || L[0]; if (!at) return ''; S.lvl = at.level;
    const cur = L.find(l => l.is_current), unit = l => l.display?.unit ?? l.effect_unit ?? '', diff = cur && cur !== at ? val(at) - val(cur) : 0, what = C.name(at.effect_metric_key) || C.name('v2_fx_' + ({ yard_capacity: 'capacity', yard_production: 'capacity', production: 'production', storage: 'storage', energy: 'energy' }[at.effect_kind] || 'bonus'));
    const cost = { metal: at.cost_metal, crystal: at.cost_crystal, fuel_cells: at.cost_fuel_cells }, two = at.secondary_effect, M = (d.milestones || []).filter(m => m.level > d.current_level).slice(0, 4);
    return `<div class="tower">${L.map(l => `<button data-sheet-lvl="${l.level}" class="${l === at ? 'on' : ''} ${l.is_current ? 'now' : ''}" aria-label="${t('techcard_next_level')} ${l.level}"><small>${num(val(l))}</small><i style="height:${Math.round(14 + 86 * Math.abs(val(l)) / top)}px"></i><b>${l.level}</b></button>`).join('')}</div>
      <div class="big"><span>${esc(what || '')}</span><b>${num(val(at))}${esc(unit(at))}</b>${diff ? `<em>${sign(diff)}${esc(unit(at))}</em>` : ''}</div>
      ${two ? `<div class="big small"><span>${esc(C.name(two.effect_metric_key) || '')}</span><b>${num(two.effect_value)}%</b></div>` : ''}
      ${at.is_current ? '' : `${C.cost(cost)}<div class="facts"><span>◷ ${C.dur(at.time_seconds || 0)}</span>${at.energy_use ? `<span>${t('technical_energy_consumption')} <b>${num(at.energy_use)}</b></span>` : ''}${at.upgrade_roi_hours ? `<span>${t('v2_sheet_roi')} <b>${C.dur(at.upgrade_roi_hours * 3600)}</b></span>` : ''}</div>`}
      ${M.length ? `<h3>${t('technical_milestones_title')}</h3><div class="miles">${M.map(m => `<div><b>${m.level}</b><span>${esc(C.name(m.label_key) || '')}<em>${esc(m.display || '')}</em></span></div>`).join('')}</div>` : ''}${boni(d.summary?.active_bonuses)}`;
  }

  // Schiffe, Tuerme, Truppen: Grundwert und Bonus in einem Balken
  function unit(c) {
    const T = c.technical || {}, stat = (k, label) => { const s = c[k + '_stat'] || T.combat?.[k + '_stat'] || T.mobility?.[k], v = s ? s.effective : c[k]; return v == null ? null : { k, label, v: Number(v) || 0, b: s ? Number(s.base) || 0 : Number(v) || 0, s }; };
    const bar = s => { const top = Math.max(s.v, s.b, 1), low = Math.min(s.b, s.v); return `<div class="stat"><span>${t(s.label)}</span><div><i style="width:${100 * low / top}%"></i>${s.v > s.b ? `<u style="left:${100 * low / top}%"></u>` : ''}</div><b>${num(s.v)}</b><em>${s.s?.bonus_pct ? esc(s.s.bonus_display) : ''}</em></div>`; };
    const fight = [stat('attack', 'ship_detail_stat_attack'), 'defense' in c ? stat('defense', 'troop_detail_stat_defense') : stat('shield', 'ship_detail_stat_shield'), stat('hull', 'ship_detail_stat_hull')], move = [stat('speed', 'ship_detail_stat_speed'), stat('cargo', 'ship_detail_stat_cargo'), stat('fuel', 'ship_detail_stat_fuel'), 'cargo_slots' in c ? stat('cargo_slots', 'troop_detail_stat_cargo') : null];
    const foes = (title, L, cls) => L?.length ? `<h3 class="${cls}">${t(title)}</h3><div class="foes ${cls}">${[...L].sort((a, b) => b.rapid_fire - a.rapid_fire).map(f => { const key = f.target_key || f.source_key, type = f.target_type || f.source_type; return `<button data-sheet-go="${esc(type)}:${esc(key)}" title="${esc(C.name(f.name_key) || '')}"><img src="${esc(C.img(type, key, f.icon))}" alt=""><b>×${num(f.rapid_fire)}</b><span>${esc(C.name(f.name_key) || '')}</span></button>`; }).join('')}</div>` : '';
    return `<div class="stats">${[...fight, ...move].filter(Boolean).filter(s => s.v || s.b).map(bar).join('')}</div>
      <div class="facts"><span>◷ ${C.dur(c.production?.cycle_seconds || c.build_seconds || c.train_seconds || 0)}</span>${c.production?.batch_capacity ? `<span>${t('technical_units_per_cycle')} <b>${num(c.production.batch_capacity)}</b></span>` : ''}</div>
      ${foes('unit_technical_rapid_fire_against', T.rapid_fire_against, 'good')}${foes('v2_sheet_weak', T.vulnerable_to, 'bad')}${boni(T.active_bonuses)}`;
  }

  function draw() {
    if (!S) return; const d = S.data, y = el.scrollTop; el.innerHTML = !d ? head(S.title) + (S.bad ? `<p class="lead">${t('v2_failed')}</p>` : '<div class="skel" aria-busy="true"><i></i><i></i><i></i></div>') : head(S.title, d.text ?? C.t(d.description_key, '')) + (d.levels ? levels(d) : unit(d)); el.scrollTop = y;
  }
  // Der letzte Stand steht sofort da und wird nach einer Minute im Hintergrund erneuert; nach einem Ausbau gilt er nicht mehr
  async function open(kind, key, title) {
    const id = `${kind}:${key}:${C.stamp()}`, me = ++n, hit = cache.get(id); S = { kind, key, title, lvl: null, data: hit?.d || null }; el.hidden = false; el.scrollTop = 0; document.body.classList.add('sheeted'); draw(); if (hit && Date.now() - hit.t < 60000) return;
    const r = await C.api(URL[kind](encodeURIComponent(key))); if (me !== n || !S) return; if (r.ok) { if (cache.size > 60) cache.clear(); cache.set(id, { t: Date.now(), d: r.data }); if (JSON.stringify(S.data) === JSON.stringify(r.data)) return; S.data = r.data; } else { if (S.data) return; S.bad = true; } draw();
  }
  function step(l) { S.lvl = l; draw(); el.querySelector('.tower .on')?.focus({ preventScroll: true }); }
  // Pfeiltasten gehen durch die Stufen
  const walk = d => { const L = S?.data?.levels, i = L?.findIndex(l => l.level === S.lvl) + d; if (L?.[i]) step(L[i].level); return !!L; };
  function close() { n++; S = null; el.hidden = true; document.body.classList.remove('sheeted'); }
  function init(c) {
    C = c; el = document.getElementById('sheet');
    el.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; e.stopPropagation(); const d = b.dataset; if ('sheetX' in d) close(); else if (d.sheetLvl) step(Number(d.sheetLvl)); else if (d.sheetGo) { const [type, key] = d.sheetGo.split(':'); C.go(type, key); } });
  }
  return { init, open, close, walk, get on() { return !!S; }, get at() { return S && `${S.kind}:${S.key}`; } };
})();
