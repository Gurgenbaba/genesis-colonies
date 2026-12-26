// GC-V2-WORLD-001: die 3D-Welt auf den echten Spieldaten. Regeln, Kosten und Kaempfe bleiben beim Server.
(() => {
const BOOT = JSON.parse(document.getElementById('gc-v2').textContent);
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const t = (k, d) => BOOT.text[k] ?? d ?? k, lang = document.documentElement.lang || 'de';
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const fmt = n => { n = Number(n) || 0; return Math.abs(n) >= 1e6 ? new Intl.NumberFormat(lang, { notation: 'compact', maximumFractionDigits: 2 }).format(n) : Math.floor(n).toLocaleString(lang); };
const dur = s => { s = Math.max(0, Math.ceil(s)); const d = s / 86400 | 0, h = s % 86400 / 3600 | 0, m = s % 3600 / 60 | 0; return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : m ? `${m}m ${s % 60}s` : `${s}s`; };
const VIEWS = ['system', 'orbit', 'colony'], RES = [['metal', 'Ferronit'], ['crystal', 'Crytite'], ['fuel_cells', 'Brennzellen']];
const YARD = { orbital_shipyard: { get: '/api/shipyard', post: '/api/shipyard/build', id: 'ship_key', verb: 'v2_construct' }, defense_factory: { get: '/api/defense', post: '/api/defense/build', id: 'defense_key', verb: 'v2_construct' }, barracks: { get: '/api/troops/state', post: '/api/troops/train', id: 'troop_key', verb: 'v2_train' }, research_lab: { get: '/api/v2/research', post: '/api/research/start', id: 'tech_key', verb: 'v2_research' } };
const LAND = { hot: 'dry', warm: 'dry', desert: 'dry', temperate: 'jungle', habitable: 'jungle', mild: 'sea', cold: 'ice', frozen: 'ice', ice: 'ice' };
const landOf = p => LAND[p.theme_group] || ((p.position || 8) <= 4 ? 'dry' : p.position <= 8 ? 'jungle' : p.position <= 11 ? 'sea' : 'ice');
const webp = u => u ? (u.startsWith('/') ? u : '/static/' + u).replace(/\.png(\?|$)/, '.webp$1') : '';
const bName = k => t('building_' + k), sName = k => t('fleet_ship_' + k);

const G = { view: 'colony', gs: null, rows: {}, planets: [], yard: {}, ships: {}, sys: null, at: null, skew: 0, busy: false };
let room = null, pop = null, since = 0, stock = { t: 0 }, offline = false;
const now = () => Date.now() / 1000 + G.skew;

// ---------- Server ----------
async function api(url, body) {
  const o = { headers: { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' }, credentials: 'same-origin' };
  if (body) { o.method = 'POST'; o.headers['Content-Type'] = 'application/json'; o.headers['X-CSRF-Token'] = BOOT.csrf; o.body = JSON.stringify(body); }
  let r; try { r = await fetch(url, o); } catch { net(true); return { ok: false, reason: 'v2_offline' }; }
  net(false); if (r.status === 401 || r.redirected && /login/.test(r.url)) { location.href = '/login'; return { ok: false }; }
  try { return await r.json(); } catch { return { ok: false, reason: 'v2_failed' }; }
}
const net = v => { if (v && !offline) toast(t('v2_offline'), true); offline = v; };
const rid = () => (crypto.randomUUID?.() || String(Math.random()).slice(2)) + '';
const why = r => { const k = r.reason || r.message_key || r.message || r.error || ''; return k === 'resources' ? t('v2_no_resources') : k === 'queue_full' || k === 'queue_max' ? t('v2_queue_full') : BOOT.text[k] || BOOT.text['fleet_err_' + k] || t('v2_failed'); };
function take(gs) { // Antwort des Servers uebernehmen
  if (!gs || gs.unchanged) return; G.gs = { ...G.gs, ...gs }; if (gs.server_now) G.skew = Number(gs.server_time || gs.server_now) - Date.now() / 1000;
  if (gs.state_version) since = Math.floor(gs.state_version); if (gs.buildings_panel) for (const k in gs.buildings_panel) for (const r of gs.buildings_panel[k] || []) G.rows[r.key] = r;
  if (gs.buildings_panel_delta?.rows) for (const r of [].concat(gs.buildings_panel_delta.rows)) if (r?.key) G.rows[r.key] = r;
  if (gs.resources) { stock = { t: now() }; for (const [k] of RES) stock[k] = Number(gs.resources[k]) || 0; }
}
async function full() { const r = await api('/api/game-state?include_panel=1&panel_page=buildings'); if (r.ok) take(r); return r.ok; }
async function fleetState() { const r = await api('/api/fleet/state'); if (r.ok) G.ships = r.data.ships || {}; }
async function planets() { const r = await api('/api/planets'); if (r.ok) G.planets = r.planets; }
async function loadSys(g, s) { const r = await api(`/api/galaxy/system?galaxy=${g}&system=${s}`); if (r.ok) { G.sys = r.data; G.at = [r.data.galaxy, r.data.system]; } return r.ok; }
const home = () => (G.planets.find(p => p.planet_id === G.gs.active_planet_id) || G.planets[0] || {});
const coords = p => (String(p?.coordinates_formatted || '').match(/\d+/g) || [1, 1, 1]).map(Number);
const level = k => Number(G.rows[k]?.level) || 0;
const have = k => { const add = G.gs.production_per_hour || {}, per = { metal: add.metal_mine, crystal: add.crystal_mine, fuel_cells: add.fuel_cell_plant }[k] || 0, cap = Number(G.gs.storage?.[k]) || Infinity; return stock[k] >= cap ? stock[k] : Math.min(cap, stock[k] + per * (now() - stock.t) / 3600); };

// ---------- Auftraege ----------
function jobs() {
  const L = []; const put = (kind, j, name, img, open) => L.push({ kind, id: kind + (j.job_id ?? j.movement_id), key: j.owner_key, name, img, end: Number(j.finish_at || 0), total: Number(j.duration_seconds) || 1, active: j.is_active !== false, open, lvl: j.target_level, amount: j.amount });
  for (const j of G.gs.build_queue?.mini_queue_jobs || []) put('build', j, bName(j.owner_key), World.thumb('b', j.owner_key), () => openRoom(j.owner_key));
  for (const j of G.gs.research?.mini_queue_jobs || []) put('tech', j, t(j.owner_key, j.label), webp(j.image_url), () => openRoom('research_lab', j.owner_key));
  for (const k of ['orbital_shipyard', 'defense_factory', 'barracks']) for (const j of G.yard[k]?.jobs || []) put(k, j, G.yard[k].items.find(i => i.key === j.owner_key)?.name || j.label, webp(j.image_url), () => openRoom(k, j.owner_key));
  for (const m of G.gs.active_fleets?.items || []) { const back = m.status === 'returning', end = Number(m.countdown_at || (back ? m.return_at || m.home_at : m.arrival_at)) || now(); L.push({ kind: 'fly', id: 'fly' + m.movement_id + m.status, name: `${t('fleet_mission_' + m.mission)} ${esc(back ? m.origin_name : m.target_name)}`, img: World.thumb('ship', shipKeys(m)[0] || 'mule_courier'), end, total: Number(m.total_seconds) || 1, active: true, m, back, open: () => { const c = coords({ coordinates_formatted: back ? m.origin_coords : m.target_coords }); goSys(c[0], c[1]); } }); }
  return L;
}
const shipKeys = m => (Array.isArray(m.ships_breakdown) ? m.ships_breakdown.map(s => s.ship_key || s.key) : Object.keys(m.ships_breakdown || {})).filter(k => CRAFT[k]);

// ---------- Anzeige ----------
let tagKey = '';
function tags() {
  const box = $('#labels'), key = G.view + G.gs.active_planet_id + G.at; if (key !== tagKey) { World.unlabel(() => true); box.innerHTML = ''; tagKey = key; }
  const put = (id, a, k, cls, html, name) => { let e = document.getElementById('t-' + id); if (!e) { e = document.createElement('button'); e.id = 't-' + id; e.dataset[a] = k; box.append(e); World.label(id, { el: e, view: G.view, t: a, k }); } if (e.className !== cls) e.className = cls; if (e.dataset.h !== html) { e.innerHTML = html; e.dataset.h = html; } e.setAttribute('aria-label', name); };
  if (G.view === 'colony') { const J = jobs().filter(j => j.kind === 'build'); for (const k in PLACE) { const r = G.rows[k], j = J.find(j => j.key === k); if (r) put(k, 'b', k, `tag ${j ? 'busy' : buildable(r) ? 'up' : ''} ${level(k) ? '' : 'plan'}`, `<span>${esc(bName(k))}</span><b data-lv="${k}">${j ? '' : level(k)}</b>`, `${bName(k)}, ${t('v2_fx_level')} ${level(k)}`); } }
  else if (G.view === 'orbit') { put('yard', 'b', 'orbital_shipyard', 'tag big', `<span>${esc(bName('orbital_shipyard'))}</span><b>${level('orbital_shipyard')}</b>`, bName('orbital_shipyard')); for (const k in CRAFT) put(k, 'ship', k, `tag ${G.ships[k] ? '' : 'none'}`, `<span>${esc(sName(k))}</span><b>${fmt(G.ships[k])}</b>`, `${sName(k)}, ${fmt(G.ships[k])}`); }
  else for (const p of sysList()) if (!p.empty) put(p.id, 'p', p.id, `tag big ${p.type}`, `<span>${esc(p.name)}</span>`, p.name); else put(p.id, 'p', p.id, 'tag none', `<b>${p.slot.position}</b>`, `${t('v2_free')} ${p.slot.position}`);
}
const enough = r => (r.resource_items || []).every(i => have(i.key) >= i.need), maxed = r => r.max_level && !r.uncapped && level(r.key) >= r.max_level;
const buildable = r => r.requirements_met && !r.at_queue_max && !maxed(r) && enough(r);
function sysList() {
  if (!G.sys) return []; const L = G.sys.slots.map(s => ({ id: 'p' + s.position, slot: s, empty: !s.occupied, name: s.occupied ? s.planet_name : t('v2_free'), land: s.occupied ? landOf(s) : null, type: s.is_own_planet ? 'own' : s.has_pirate_base ? 'foe' : s.occupied ? 'free' : 'none', s: 60 + (s.position * 37 % 5) * 9, rocks: s.has_asteroid || s.has_debris, pos: [18 + s.position * 3.9, s.position * 2.399] }));
  if (G.sys.slots.some(s => s.has_world_boss)) L.push({ id: 'eater', type: 'boss', name: 'Titan', pos: [50, 1.12] }); return L;
}
function draw() {
  const p = home(), [g, s] = G.at || coords(p); $('#place').textContent = G.view === 'system' ? `${t('v2_system')} ${g}:${s}` : `${p.name || ''} ${p.coordinates_formatted || ''}`; $('#hop').hidden = G.view !== 'system'; if (document.activeElement !== $('#coord')) $('#coord').value = `${g}:${s}`;
  const W = G.planets.map(q => `<button data-w="${q.planet_id}" class="${q.planet_id === p.planet_id ? 'on' : ''}" title="${esc(q.name)}" aria-label="${esc(q.name)}"><img src="${World.thumb('p', landOf(q))}" alt=""></button>`).join(''); if ($('#worlds').dataset.h !== W) { $('#worlds').innerHTML = W; $('#worlds').dataset.h = W; }
  VIEWS.forEach(v => $(`#nav [data-v=${v}]`).classList.toggle('on', v === G.view)); document.body.dataset.v = G.view;
  const J = jobs(), here = G.at ? `${G.at[0]}:${G.at[1]}:` : '-', at = c => { c = String(c).replace(/[^\d:]/g, ''); return c.startsWith(here) ? 'p' + c.slice(here.length) : 'gate'; };
  World.sync({ view: G.view, land: landOf(p), lv: Object.fromEntries(Object.keys(PLACE).map(k => [k, level(k)])), busy: J.filter(j => j.kind === 'build' && j.active).map(j => j.key), titanAway: true, n: G.ships, fleet: [], system: sysList(), sysKey: here + (G.sys?.slots || []).map(s => (s.planet_id || 0) + (s.has_asteroid ? 'a' : '') + (s.has_debris ? 'd' : '')).join(), sel: pop?.id, eaterDead: false,
    flights: J.filter(j => j.kind === 'fly').map(j => ({ id: j.id, from: at(j.back ? j.m.target_coords : j.m.origin_coords), to: at(j.back ? j.m.origin_coords : j.m.target_coords), act: j.m.mission, ships: Object.fromEntries(shipKeys(j.m).map(k => [k, 1])), start: (j.end - j.total - G.skew) * 1000, end: (j.end - G.skew) * 1000 })).filter(f => f.from !== f.to) });
  tags(); drawJobs(J); tick();
}
function drawJobs(J) { const h = J.map((j, i) => `<button data-job="${j.id}"><img src="${j.img}" alt=""><span>${esc(j.name)}${j.lvl ? ` ${j.lvl}` : j.amount > 1 ? ` ×${fmt(j.amount)}` : ''}<b></b></span><i></i></button>`).join(''), e = $('#jobs'); e.list = J; if (e.dataset.h !== h) { e.innerHTML = h; e.dataset.h = h; } }
$('#res').innerHTML = RES.map(([k, i]) => `<div data-r="${k}" title="${esc(t(k, i))}"><img src="/static/img/res/${i}.webp" alt="${esc(t(k, i))}"><span></span><i></i></div>`).join('') + `<div data-r="energy" title="${esc(t('v2_fx_energy'))}"><img src="/static/img/res/Energie.webp" alt="${esc(t('v2_fx_energy'))}"><span></span><i></i></div>`;
let dueAt = 0;
function tick() {
  if (!G.gs) return; const T = now(); for (const [k] of RES) { const e = $(`#res [data-r=${k}]`), v = have(k), cap = Number(G.gs.storage?.[k]) || 0; $('span', e).textContent = fmt(v); $('i', e).style.width = cap ? Math.min(100, v / cap * 100) + '%' : 0; }
  { const e = $('#res [data-r=energy]'), x = G.gs.energy || {}, f = (x.total || 0) - (x.used || 0); $('span', e).textContent = fmt(f); e.classList.toggle('low', f < 0); $('i', e).style.width = x.total ? Math.min(100, Math.max(0, f / x.total * 100)) + '%' : 0; }
  let due = false; for (const j of $('#jobs').list || []) { const s = j.end - T, p = Math.min(100, Math.max(0, 100 - s / j.total * 100)), e = $(`[data-job="${j.id}"]`); if (e) { $('b', e).textContent = dur(s); $('i', e).style.width = p + '%'; } if (j.kind === 'build' && G.view === 'colony') { const l = $(`[data-lv="${j.key}"]`); if (l) l.textContent = dur(s); } const q = $(`[data-prog="${j.id}"]`); if (q) { $('b', q).textContent = dur(s); $('i', q).style.width = p + '%'; } if (s <= 0 && j.active) due = true; }
  if (due && T > dueAt) { dueAt = T + 4; refresh(true); }
}
async function refresh(all) {
  if (G.busy) return; G.busy = true;
  try { if (all) { await full(); if (G.view === 'orbit' || G.yard.orbital_shipyard?.jobs.length) await fleetState(); if (room) await loadYard(room.key, true); else for (const k in G.yard) if (G.yard[k]?.jobs?.length) await loadYard(k, true); } else { const r = await api('/api/game-state?since=' + since); if (r.ok) take(r); } } finally { G.busy = false; }
  if (!G.gs) return; draw(); if (room && !$('.amt input:focus')) drawRoom();
}
async function go(v) { closePop(); if (v === 'system' && !G.sys) { const c = coords(home()); if (!await loadSys(c[0], c[1])) return; } if (v === 'orbit') await fleetState(); G.view = v; draw(); }
async function goSys(g, s) { closePop(); if (room) closeRoom(); if (await loadSys(g, s)) { G.view = 'system'; draw(); } else toast(t('v2_failed'), true); }
async function toPlanet(id) { closePop(); const r = await api('/api/planets/active', { planet_id: Number(id) }); if (!r.ok) return toast(why(r), true); G.yard = {}; G.rows = {}; G.ships = {}; if (r.planets) G.planets = r.planets; take(r.state); G.sys = null; G.at = null; await full(); if (G.view === 'system') G.view = 'colony'; if (G.view === 'orbit') await fleetState(); draw(); }

// ---------- Gebaeude ----------
async function loadYard(k, force) {
  const y = YARD[k]; if (!y || G.yard[k] && !force) return; const r = await api(y.get); if (!r.ok) return; const d = r.data || r;
  const need = i => (i.requirements_items || i.requirements?.items || []).filter(q => !q.met).map(q => ({ name: BOOT.text['building_' + q.key] || G.yard.research_lab?.items.find(x => x.key === q.key)?.name || t(q.key, q.key), n: q.need ?? q.required }));
  if (k === 'research_lab') G.yard[k] = { jobs: d.jobs, items: d.techs.map(i => ({ key: i.key, name: i.label, img: webp('/static/img/research/' + i.icon), lvl: i.level, cost: Object.fromEntries((i.resource_items || []).map(q => [q.key, q.need])), secs: i.time_seconds, open: i.requirements_met, need: need(i), from: i.effect_current, to: i.effect_next, unit: i.effect_unit || (/percent/.test(i.effect_kind) ? '%' : '') })) };
  else { const L = k === 'orbital_shipyard' ? [...d.buildable_ships, ...d.locked_ships] : k === 'defense_factory' ? [...d.buildable_defense, ...d.locked_defense] : d.troops.units, id = YARD[k].id;
    G.yard[k] = { jobs: (d.shipyard_queue || d.defense_queue || d.troops).mini_queue_jobs || [], items: L.map(i => { const key = i[id] || i.key; return { key, name: k === 'orbital_shipyard' ? sName(key) : t((k === 'barracks' ? 'troop_' : 'defense_') + key, key), img: k === 'orbital_shipyard' && CRAFT[key] ? World.thumb('ship', key) : webp(i.icon), own: i.owned_count ?? i.stock ?? i.amount ?? 0, cost: { metal: i.cost_metal, crystal: i.cost_crystal, fuel_cells: i.cost_fuel_cells || i.train_cost?.fuel_cells || 0 }, secs: i.build_seconds || i.train_seconds, max: i.max_build ?? i.max_train ?? 0, open: i.unlocked !== false, need: [...(i.required_barracks_level > level('barracks') ? [{ name: bName('barracks'), n: i.required_barracks_level }] : []), ...(i.required_shipyard_level > level('orbital_shipyard') ? [{ name: bName('orbital_shipyard'), n: i.required_shipyard_level }] : []), ...need(i)] }; }) }; if (k === 'orbital_shipyard') G.ships = d.current_ships || G.ships; }
}
async function openRoom(key, item = null) {
  closePop(); if (!G.rows[key]) return; if (G.view === 'system') { G.view = 'colony'; draw(); } room = { key, item, amt: 1 }; aim(); drawRoom(); $('#room').classList.add('on'); document.body.classList.add('in'); setTimeout(() => $('.back')?.focus({ preventScroll: true }), 60);
  if (YARD[key]) { if (key !== 'research_lab') await loadYard('research_lab'); await loadYard(key); if (room?.key === key) { drawRoom(); $('.strip .on')?.scrollIntoView({ inline: 'center', block: 'nearest' }); } }
}
const aim = () => World.focus(G.view === 'orbit' && CRAFT[room.item] ? room.item : room.key);
function closeRoom() { World.blur(); room = null; $('#room').className = ''; document.body.classList.remove('in'); draw(); }
const FX = { production: 'production', storage: 'storage', energy: 'energy', yard_capacity: 'capacity' };
const costHtml = (c, n = 1) => `<div class="cost">${RES.filter(([k]) => c[k] > 0).map(([k, i]) => `<div class="${have(k) < c[k] * n ? 'no' : ''}" title="${esc(t(k, i))}"><img src="/static/img/res/${i}.webp" alt="${esc(t(k, i))}">${fmt(c[k] * n)}</div>`).join('')}</div>`;
function drawRoom() {
  const { key } = room, r = G.rows[key], Y = G.yard[key], it = room.item && Y?.items.find(i => i.key === room.item), unit = it && key !== 'research_lab', J = jobs(), keep = $('.strip')?.scrollLeft || 0, side = $('.side')?.scrollTop || 0;
  let top, cost, need, secs, act, job, lock = '';
  if (!it) {
    const l = level(key), full = maxed(r), kind = FX[r.effect_kind] || (/percent|scan/.test(r.effect_kind) ? 'bonus' : 'level'), a = Number(r.effect_current) || 0, z = Number(r.effect_next) || 0, u = esc(r.effect_unit || ''); cost = Object.fromEntries((r.resource_items || []).map(i => [i.key, i.need])); secs = r.time_seconds; job = J.find(j => j.kind === 'build' && j.key === key); need = (r.requirements_items || []).filter(i => !i.met).map(i => ({ name: BOOT.text['building_' + i.key] || G.yard.research_lab?.items.find(x => x.key === i.key)?.name || t(i.key, i.key), n: i.need ?? i.required }));
    top = `<div class="lvl">${l}${full ? '' : `<span>›</span><b>${r.target_level || l + 1}</b>`}</div><div class="fx">${t('v2_fx_' + kind)}<div><u style="width:100%"></u><s style="width:${z ? Math.min(100, 100 * a / z) : 0}%"></s></div><p>${fmt(a)}${u} <b>${z > a ? `+${fmt(z - a)}${u}` : ''}</b></p></div>`;
    lock = full ? 'v2_maxed' : !r.requirements_met ? 'v2_locked' : r.at_queue_max ? 'v2_queue_full' : !enough(r) ? 'v2_no_resources' : ''; act = 'v2_upgrade';
  } else {
    cost = it.cost; secs = it.secs; need = it.need; job = J.find(j => j.key === it.key && (unit ? j.kind === key : j.kind === 'tech')); act = YARD[key].verb; const n = unit ? room.amt : 1; lock = !it.open ? 'v2_locked' : RES.some(([k]) => have(k) < (cost[k] || 0) * n) ? 'v2_no_resources' : '';
    top = unit ? `<div class="lvl">${fmt(it.own)}<small>${t('v2_owned')}</small></div>` : `<div class="lvl">${it.lvl}<span>›</span><b>${it.lvl + 1}</b></div><div class="fx"><p>${fmt(it.from)}${esc(it.unit)} <b>${fmt(it.to)}${esc(it.unit)}</b></p></div>`;
  }
  $('#room').innerHTML = `<div class="side"><button class="back" data-close aria-label="×">×</button>${it ? `<img class="art" src="${it.img}" alt="">` : ''}<h2>${esc(it ? it.name : bName(key))}</h2>${top}
    ${job ? `<div class="prog" data-prog="${job.id}"><i></i><span>${t('v2_running')}</span><b></b></div>` : ''}${need.length ? `<div class="need"><b>${t('v2_needs')}</b>${need.map(n => `<span>${esc(n.name)} ${n.n ?? ''}</span>`).join('')}</div>` : ''}
    ${lock === 'v2_maxed' ? '' : costHtml(cost, unit ? room.amt : 1)}${unit && it.open ? `<div class="amt"><input inputmode="numeric" value="${room.amt}" aria-label="${t(act)}"><button data-max="${it.max}">${t('v2_max')}</button></div>` : ''}
    <button class="go" data-do ${lock || room.wait ? 'disabled' : ''}>${t(lock || act)}${lock || !secs ? '' : ` · ${dur(secs * (unit ? 1 : 1))}`}</button></div>
    ${Y?.items.length ? `<div class="strip"><button data-item="" class="${it ? '' : 'on'}"><img src="${World.thumb('b', key)}" alt=""><span>${esc(bName(key))}</span></button>${Y.items.map(i => `<button data-item="${i.key}" class="${i === it ? 'on' : ''}" title="${esc(i.name)}"><img src="${i.img}" alt="" ${i.open ? '' : 'style="filter:grayscale(1) brightness(.55)"'}><span>${esc(i.name)}</span></button>`).join('')}</div>` : ''}`;
  if ($('.strip')) $('.strip').scrollLeft = keep; $('.side').scrollTop = side; tick();
}
async function act() {
  const { key, item, amt } = room, y = YARD[key], me = room; if (me.wait) return; me.wait = true; drawRoom();
  const r = await api(item ? y.post : '/api/buildings/upgrade', item ? { [y.id]: item, amount: amt, request_id: rid() } : { building_type: key, request_id: rid() }); me.wait = false;
  toast(r.ok ? t('v2_started') : why(r), !r.ok); if (r.state) take(r.state); G.busy = false; await refresh(true);
}

// ---------- Planet im System: Flotte schicken ----------
async function openPop(id) {
  const p = sysList().find(q => q.id === id); if (!p) return; if (!Object.keys(G.ships).length) await fleetState(); const s = p.slot, boss = id === 'eater', own = Object.entries(G.ships).filter(([k, n]) => n > 0); pop = { id, p }; const e = $('#pop');
  e.innerHTML = `<button class="x" data-xpop aria-label="×">×</button><h2>${esc(p.name)}</h2><p>${esc(boss ? '' : s.commander_name || s.coordinates_formatted || '')}</p>` + (boss ? `<div class="acts"><a class="go" href="/world-boss">${t('v2_boss')}</a></div>`
    : s.is_own_planet ? `<div class="acts"><button class="go" data-visit="${s.planet_id}">${t('v2_visit')}</button></div>`
    : p.empty ? `<div class="acts"><a class="go" href="/fleet?mission=colonize&target_galaxy=${G.at[0]}&target_system=${G.at[1]}&target_position=${s.position}">${t('v2_colonize')}</a></div>`
    : own.length ? `<div class="fleet">${own.map(([k, n]) => `<label title="${esc(sName(k))}"><img src="${CRAFT[k] ? World.thumb('ship', k) : webp(`img/ships/${k}.png`)}" alt="${esc(sName(k))}">${fmt(n)}<input inputmode="numeric" data-ship-n="${k}" data-of="${n}" placeholder="0" aria-label="${esc(sName(k))}"></label>`).join('')}</div><p class="pre"></p><div class="acts"><button class="go" data-send="attack" disabled>${t('v2_attack')}</button><button class="go alt" data-send="spy">${t('v2_spy')}</button></div>` : `<p class="pre">${t('v2_no_ships')}</p>`);
  e.hidden = false; draw(); const q = World.screen(id), w = e.offsetWidth, h = e.offsetHeight, right = q.x + q.r + 16 + w < innerWidth; if (innerWidth > 820) { e.style.left = Math.max(10, right ? q.x + q.r + 16 : q.x - q.r - 16 - w) + 'px'; e.style.top = Math.min(Math.max(70, q.y - h / 2), innerHeight - h - 100) + 'px'; } else e.style.cssText = `left:10px;right:10px;top:auto;bottom:100px;width:auto`;
}
function closePop() { if (!pop) return; pop = null; $('#pop').hidden = true; if (G.view === 'system') draw(); }
const picked = () => Object.fromEntries($$('#pop [data-ship-n]').map(e => [e.dataset.shipN, Math.min(Number(e.dataset.of), parseInt(e.value.replace(/\D/g, '')) || 0)]).filter(e => e[1] > 0));
const target = () => ({ origin_planet_id: G.gs.active_planet_id, target_galaxy: G.at[0], target_system: G.at[1], target_position: pop.p.slot.position, target_planet_id: pop.p.slot.planet_id });
let preT; function preview() {
  clearTimeout(preT); const ships = picked(), b = $('[data-send=attack]'); b.disabled = true; $('.pre').textContent = ''; if (!Object.keys(ships).length) return;
  preT = setTimeout(async () => { const me = pop, r = await api('/api/fleet/preview', { mission_type: 'attack', ships, ...target() }); if (pop !== me || !me) return; const v = r.data?.preview || r.preview, e = $('.pre'); if (!v) { e.className = 'pre bad'; e.textContent = why(r); return; } e.className = 'pre' + (v.can_send ? '' : ' bad'); const fuel = v.fuel_cost ?? v.fuel_required ?? v.fuel; e.textContent = v.can_send ? `${t('v2_flight')} ${dur(v.duration_seconds)}${fuel != null ? ` · ${fmt(fuel)} ${t('fuel_cells', 'Fuel')}` : ''}` : why({ reason: v.block_reason }); b.disabled = !v.can_send; }, 300);
}
async function send(kind) {
  const ships = picked(), body = kind === 'spy' ? { mission_type: 'spy', galaxy_quick_spy: true, ...target() } : { mission_type: 'attack', ships, ...target() }; $$('#pop [data-send]').forEach(b => { b.disabled = true; });
  const r = await api('/api/fleet/send', { ...body, request_id: rid() }); if (!r.ok) { toast(why(r), true); $$('#pop [data-send]').forEach(b => { b.disabled = b.dataset.send === 'attack'; }); return; } toast(t('v2_sent')); closePop(); G.ships = {}; await fleetState(); G.busy = false; await refresh(true);
}

// ---------- Eingaben ----------
let toastT; function toast(m, bad) { const e = $('#toast'); e.innerHTML = `<h2>${esc(m)}</h2>`; e.className = 'on' + (bad ? ' bad' : ''); clearTimeout(toastT); toastT = setTimeout(() => { e.className = ''; }, 3200); }
document.addEventListener('click', ev => {
  const e = ev.target.closest('button'); if (!e) return; const d = e.dataset;
  if (d.v) go(d.v); else if (d.w) toPlanet(d.w); else if (d.hop) { const [g, s] = G.at; goSys(g, Math.max(1, s + Number(d.hop))); } else if ('close' in d) closeRoom(); else if ('xpop' in d) closePop(); else if (d.job) $('#jobs').list.find(j => j.id === d.job)?.open();
  else if (d.visit) toPlanet(d.visit); else if (d.send) send(d.send); else if ('do' in d) act(); else if ('item' in d) { room.item = d.item || null; room.amt = 1; if (G.view === 'orbit') aim(); drawRoom(); } else if (d.max) { room.amt = Math.max(1, Number(d.max)); drawRoom(); }
  else if (d.b) openRoom(d.b); else if (d.ship) openRoom('orbital_shipyard', d.ship); else if (d.p) openPop(d.p);
});
document.addEventListener('input', e => { if (e.target.matches('.amt input')) { room.amt = Math.max(1, parseInt(e.target.value.replace(/\D/g, '')) || 1); const v = e.target.value; drawRoom(); const i = $('.amt input'); i.value = v; i.focus(); i.setSelectionRange(v.length, v.length); } else if (e.target.matches('[data-ship-n]')) preview(); });
document.addEventListener('dblclick', e => { const i = e.target.closest('.fleet label')?.querySelector('input'); if (i) { i.value = i.dataset.of; preview(); } });
$('#coord').addEventListener('change', e => { const m = e.target.value.match(/\d+/g); if (m?.length > 1) goSys(+m[0], +m[1]); e.target.blur(); });
addEventListener('keydown', e => { if (e.key === 'Escape') room ? closeRoom() : closePop(); });

// ---------- Start ----------
async function start() {
  const gl = document.createElement('canvas'), stop = m => { $('#load').innerHTML = `<b>Genesis Colonies</b><span>${esc(m)}</span><a href="/overview">${esc(t('v2_classic'))}</a>`; };
  if (!window.THREE || !(gl.getContext('webgl2') || gl.getContext('webgl'))) return stop(t('v2_no_3d')); const ok = await Promise.all([full(), planets()]); if (!ok[0] || !G.planets.length) return stop(t('v2_failed'));
  World.init($('#world'), { pick(p) { if (!p) return closePop(); if (p.t === 'p') openPop(p.k); else if (p.t === 'b') openRoom(p.k); else if (p.t === 'ship') openRoom('orbital_shipyard', p.k); }, hover(p) { $$('#labels .hov').forEach(e => e.classList.remove('hov')); if (p) $(`#labels [data-${p.t}="${p.k}"]`)?.classList.add('hov'); }, edge(d) { const v = VIEWS[VIEWS.indexOf(G.view) + d]; if (v) go(v); }, move: () => { if (pop) closePop(); } });
  draw(); $('#load').classList.add('off'); $('#labels').addEventListener('pointerover', e => { const b = e.target.closest('button'), d = b?.dataset; World.hover(b ? { t: d.b ? 'b' : d.p ? 'p' : 'ship', k: d.b || d.p || d.ship } : null); });
  setInterval(tick, 500); setInterval(() => { if (document.visibilityState === 'visible') refresh(false); }, 10000); document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') refresh(true); });
}
start();
})();
