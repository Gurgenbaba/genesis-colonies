// GC-V2-WORLD-001: die 3D-Welt auf den echten Spieldaten. Regeln, Kosten und Kaempfe bleiben beim Server.
(() => {
const BOOT = JSON.parse(document.getElementById('gc-v2').textContent);
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
// Ein Schluessel ist kein Text: fehlt die Uebersetzung, stehen dort Woerter und die Konsole nennt die Luecke
const RAW = /^[a-z][a-z0-9]*(_[a-z0-9]+)+$/, words = s => typeof s === 'string' && RAW.test(s) ? (console.warn('[i18n]', s), (s[0].toUpperCase() + s.slice(1)).replace(/_/g, ' ')) : s;
const t = (k, d) => BOOT.text[k] ?? words(d ?? k), lang = document.documentElement.lang || 'de';
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
// Der Browser kennt Kuerzel nur bis Billionen, darueber wuerde die Zahl sonst siebenstellig
const HUGE = { de: ['Brd.', 'Trio.', 'Trd.', 'Quadr.'], en: ['Qa', 'Qi', 'Sx', 'Sp'], es: ['mil B', 'T', 'mil T', 'C'], fr: ['Bd', 'Tn', 'Td', 'Qa'], pl: ['bld', 'tryl.', 'tryld', 'kwad.'], pt: ['quatri', 'quinti', 'sexti', 'septi'], ru: ['квдрлн', 'квнтлн', 'скстлн', 'сптлн'], tr: ['Kt', 'Kn', 'Sk', 'Sp'] };
const tight = n => { const step = n >= 1e6 ? 10 ** (Math.floor(Math.log10(n)) - 2) : 1; return fmt(Math.floor(n / step) * step); }; // Handy: drei Stellen reichen
const fmt = n => { n = Number(n) || 0; const big = Math.abs(n) >= 1e15 && Math.min(3, Math.floor(Math.log10(Math.abs(n)) / 3) - 5); if (big !== false) return `${(n / 10 ** (15 + big * 3)).toLocaleString(lang, { maximumFractionDigits: 2 })} ${(HUGE[lang.slice(0, 2)] || HUGE.en)[big]}`; return Math.abs(n) >= 1e6 ? new Intl.NumberFormat(lang, { notation: 'compact', maximumFractionDigits: 2 }).format(n) : Math.floor(n).toLocaleString(lang); };
const dur = s => { s = Math.max(0, Math.ceil(s)); const d = s / 86400 | 0, h = s % 86400 / 3600 | 0, m = s % 3600 / 60 | 0; return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : m ? `${m}m ${s % 60}s` : `${s}s`; };
const VIEWS = ['system', 'orbit', 'colony'], RES = [['metal', 'Ferronit'], ['crystal', 'Crytite'], ['fuel_cells', 'Brennzellen']];
const YARD = { orbital_shipyard: { get: '/api/shipyard', post: '/api/shipyard/build', id: 'ship_key', verb: 'v2_construct' }, defense_factory: { get: '/api/defense', post: '/api/defense/build', id: 'defense_key', verb: 'v2_construct' }, barracks: { get: '/api/troops/state', post: '/api/troops/train', id: 'troop_key', verb: 'v2_train' }, research_lab: { get: '/api/v2/research', post: '/api/research/start', id: 'tech_key', verb: 'v2_research' } };
const LAND = { hot: 'dry', warm: 'dry', desert: 'dry', temperate: 'jungle', habitable: 'jungle', mild: 'sea', cold: 'ice', frozen: 'ice', ice: 'ice' };
const landOf = p => LAND[p.theme_group] || ((p.position || 8) <= 4 ? 'dry' : p.position <= 8 ? 'jungle' : p.position <= 11 ? 'sea' : 'ice');
const webp = u => u ? (u.startsWith('/') ? u : '/static/' + u).replace(/\.png(\?|$)/, '.webp$1') : '';
const bName = k => t('building_' + k), sName = k => t('fleet_ship_' + k);

const G = { view: 'colony', gs: null, rows: {}, planets: [], yard: {}, q: {}, ships: {}, sys: null, at: null, skew: 0, busy: false };
let room = null, pop = null, since = 0, stock = { t: 0 }, offline = false;
const now = () => Date.now() / 1000 + G.skew;

// ---------- Server ----------
let moving = null, era = 0; const HOP = '/api/v2/planet'; // laeuft ein Planetenwechsel, warten alle anderen Anfragen kurz: so trifft kein Auftrag den falschen Planeten, und Antworten vom alten zaehlen nicht mehr
const WAIT = 30000; // eine Anfrage, die so lange haengt (Funkloch, Handy war im Schlaf), gilt als verloren
// Kommt auf einen Auftrag keine Antwort, ist offen, ob er ankam. Seine Nummer bleibt gemerkt: derselbe Auftrag geht mit derselben Nummer noch einmal hinaus, und der Server fuehrt ihn nur einmal aus. Flotten ueberstehen auch ein Neuladen
const SEND = '/api/fleet/send', OPEN = 'gc_v2_open_' + BOOT.player_id, unsure = new Map(), issued = new Set();
const keyOf = (url, o) => url + G.gs?.active_planet_id + JSON.stringify(o, (k, v) => k === 'request_id' ? undefined : v && typeof v === 'object' && !Array.isArray(v) ? Object.fromEntries(Object.keys(v).sort().map(q => [q, v[q]])) : v);
// Nur der Flottenstart wird lange wiedererkannt, manches andere nur zwei Minuten: danach fragt die Seite erst nach, statt still ein zweites Mal zu bauen oder zu kaufen
const ONCE = /\/(buildings\/upgrade|research\/start|tombola\/buy|timekeeper\/apply|shipyard\/build|defense\/build|api\/exchange|trader\/scrapyard|alliance\/donate|troops\/train|inventory\/(craft|exchange|use-item|open-container)|collector-exchange\/redeem|case-battles\/create)$/, SURE = 100000;
const fresh = u => u && Date.now() - u.at < (u.o ? 3300000 : 600000), keepOpen = () => { try { localStorage.setItem(OPEN, JSON.stringify([...unsure].filter(q => q[1].o))); } catch { /* dann gilt sie bis zum Neuladen */ } };
try { for (const [k, u] of JSON.parse(localStorage.getItem(OPEN)) || []) if (fresh(u)) unsure.set(k, u); } catch { /* nichts gemerkt */ }
async function api(url, body, method) {
  const began = Date.now(); if (body && !body.request_id && ONCE.test(url)) body = { ...body, request_id: rid() };
  const key = issued.has(body?.request_id) ? keyOf(url, body) : '', open = unsure.get(key); if (fresh(open) && !open.o && began - open.at > SURE) { unsure.delete(key); setTimeout(() => refresh(true), 600); return { ok: false, reason: 'v2_unsure', unsure: true }; } if (fresh(open)) body = { ...body, request_id: open.id };
  const lost = reason => { if (key && !fresh(unsure.get(key))) unsure.set(key, { id: body.request_id, at: began }); return { ok: false, reason, lost: true, unsure: !!body && url !== HOP && !/preview|simulator|\/read$/.test(url) }; };
  const o = { headers: { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' }, credentials: 'same-origin' };
  if (body) { o.method = method || 'POST'; o.headers['Content-Type'] = 'application/json'; o.headers['X-CSRF-Token'] = BOOT.csrf; o.body = JSON.stringify(body); }
  if (moving && url !== HOP) await moving; const run = era; const cut = new AbortController(), late0 = setTimeout(() => cut.abort(), WAIT); o.signal = cut.signal; let r, d; try { r = await fetch(url, o); d = await r.json().catch(e => { if (cut.signal.aborted) throw e; }); } catch { net(true); return lost('v2_offline'); } finally { clearTimeout(late0); }
  net(false); const late = run !== era && url !== HOP; if (r.status === 401 || r.redirected && /login/.test(r.url)) { location.href = '/login'; return { ok: false }; }
  if (!d) return r.status >= 400 && r.status < 500 && r.status !== 408 ? { ok: false, reason: 'v2_failed' } : lost('v2_failed'); if (r.status === 403 && d.error === 'banned') location.href = '/login'; if (late) { if (d.active_planet_id) return { ok: true, unchanged: true }; delete d.state; delete d.planets; } if (d?.ok && url === '/api/fleet/recall') called.add(body.movement_id); if (d && !d.ok) { d.at = url.split(/[/?]/)[2]; if (r.status >= 500 && !d.retry && !/busy|locked|unavailable/.test(d.reason || d.error || '')) Object.assign(d, { ...lost(''), reason: d.reason }); } else if (key) unsure.delete(key); return d;
}
const net = v => { if (v && !offline) toast(t('v2_offline'), true); offline = v; };
const rid = () => { const id = (crypto.randomUUID?.() || String(Math.random()).slice(2)) + ''; issued.add(id); return id; };
const SAY = { db_busy: 'v2_busy', database_locked: 'v2_busy', queue_busy: 'v2_busy', busy: 'v2_busy', level_not_reached: 'bp_err_level', premium_required: 'bp_err_premium', incomplete: 'bp_op_err_incomplete', insufficient_timekeeper: 'timekeeper_error_insufficient', referral_code_not_found: 'referral_err_not_found', missing_referral_code: 'referral_err_not_found', referral_already_linked: 'referral_err_already_linked', referral_self_not_allowed: 'referral_err_self', no_queue: 'timekeeper_error_no_queue', no_effect: 'timekeeper_error_no_effect', timekeeper_unavailable: 'timekeeper_error_unavailable', relay_cooldown: 'logistics_relay_error_cooldown', not_enough_resources: 'logistics_relay_error_not_enough', mass_expo_no_expedition_ships: 'fleet_mass_expo_split_too_small', mass_expo_split_too_small: 'fleet_mass_expo_split_too_small', ...Object.fromEntries(['not_found', 'unavailable', 'max_redemptions', 'self_not_allowed'].map(k => ['promo_' + k, 'shop_promo_invalid'])) };
const why = r => { if (r.unsure) return t('v2_unsure'); const q = String(r.reason || r.message_key || r.message || r.error || '').replace(/^fleet_error_/, ''), k = BOOT.text[SAY[q]] && !BOOT.text['fleet_error_' + q] ? SAY[q] : q; return /^(resources|insufficient_resources|not_enough_resources)$/.test(k) ? t('v2_no_resources') : k === 'queue_full' || k === 'queue_max' ? t('v2_queue_full') : BOOT.text[`${r.at}.error_${q}`] || BOOT.text[k] || BOOT.text['fleet_err_' + k] || BOOT.text['fleet_error_' + k] || BOOT.text['wb_' + k] || ERR.map(p => BOOT.text[p + k]).find(Boolean) || (/\s/.test(r.message || '') ? r.message : r.error && (r.reason || r.message_key || r.message) ? why({ error: r.error }) : t('v2_failed')); };
const ERR = ['alliance_err_', 'inv_err_', 'inv_error_', 'exchange_err_', 'exchange_error_', 'auction_err_', 'auction_error_', 'commander_err_', 'commander_error_', 'chat_err_', 'chat_error_', 'options_error_', 'options_err_', 'timekeeper_err_', 'collector_err_', 'referral_err_', 'gd_politics_err_', 'gd_politics_error_', 'bp_err_', 'scrapyard_err_', 'fuel_exchange_err_', 'nodebuster_err_', 'sl_', 'cb_', 'shop_', 'msg_', 'v2_'];
function take(gs) { // Antwort des Servers uebernehmen
  if (!gs || gs.unchanged) return; G.gs = { ...G.gs, ...gs }; if (gs.server_now) G.skew = Number(gs.server_time || gs.server_now) - Date.now() / 1000;
  since = Math.floor(gs.poll_version || gs.version || 0) || since; /* nicht state_version: das ist eine Uhrzeit, damit gaebe es nie ein "nichts Neues" */ if (gs.buildings_panel) for (const k in gs.buildings_panel) for (const r of gs.buildings_panel[k] || []) G.rows[r.key] = r;
  if (gs.buildings_panel_delta?.rows) for (const r of [].concat(gs.buildings_panel_delta.rows)) if (r?.key) G.rows[r.key] = r;
  if (gs.resources) { stock = { t: now() }; for (const [k] of RES) stock[k] = Number(gs.resources[k]) || 0; }
  if (Array.isArray(gs.active_fleets?.items)) landings(gs.active_fleets.items);
}
async function full() { const r = await api('/api/game-state?include_panel=1&panel_page=buildings&slim=1'); if (r.ok) take(r); return r.ok; }
async function fleetState() { const run = era, r = await api('/api/fleet/state'); if (r.ok && run === era) { G.ships = r.data.ships || {}; G.sets = r.data.presets || []; } }
// Eine eigene Flotte hat ihr Ziel erreicht: ihr Bericht kommt als Karte ins Bild. Gefragt wird nur dann, und erst wenn das Bild frei ist.
// Zugeordnet wird allein nach fleet_id. peek laesst den Bericht ungelesen: gelesen ist er erst, wenn der Spieler ihn oeffnet
const called = new Set(), POST = { attack: 'combat', colonize: 'combat', spy: 'espionage', expedition: 'expedition' }, box = m => POST[m.mission] || 'system', landed = [], seen = new Map(), known = new Set(), news = []; let flew = null, oldShips = false, asking = false, again = 0;
function landings(L) {
  const had = flew; flew = new Map(L.map(m => [m.movement_id, m])); late(L); if (!had) return;
  for (const [id, m] of had) { const q = flew.get(id); if (!q) oldShips = true; if (m.status !== 'returning' && (!q || q.status === 'returning') && m.mission !== 'hold' && !called.has(id)) { landed.push({ m, tries: 0 }); if (m.mission === 'colonize') planets().then(draw); /* die neue Welt steht sofort in der Leiste */ if (G.at && bare(m.target_coords).startsWith(`${G.at[0]}:${G.at[1]}:`)) resys(); } }
}
const drop = e => landed.splice(landed.indexOf(e), 1);
function match() { for (const e of [...landed]) { const q = seen.get(e.m.movement_id); if (q) { seen.delete(e.m.movement_id); drop(e); news.push({ ...q, m: e.m }); } } }
async function letters() { // je Art eine Liste und hoechstens drei Karten, der Rest wird gezaehlt. Ein Bericht, dessen Landung wir noch nicht kennen, wartet in seen; was fehlt, wird genau einmal nachgefragt
  asking = true; try {
    match(); if (news.length || !landed.length) return; const kind = box(landed[0].m), M = landed.filter(e => box(e.m) === kind), since = Math.min(...M.map(e => Number(e.m.departure_at) || 0)); let got = 0, asked = 0;
    const r = await api(`/api/messages?category=${kind}&limit=${Math.min(20, M.length + 3)}`);
    for (const q of (r.data?.messages || []).filter(q => Number(q.created_at) >= since && !q.is_read && !known.has(q.id))) {
      if (got >= Math.min(3, M.length) || asked >= 5) break; asked++; const e = (await api(`/api/messages/${q.id}?peek=1`)).data?.message; if (!e) continue; known.add(q.id);
      const d = e.metadata || {}, id = Number(d.fleet_id); if (!id || d.mass_expedition_summary || /_return$/.test(d.report_phase)) continue; seen.set(id, { id: q.id, d, subject: e.subject }); if (M.some(x => x.m.movement_id === id)) got++;
    }
    match(); const left = M.filter(e => landed.includes(e)); if (got >= 3) { if (left.length) news.filter(q => box(q.m) === kind).at(-1).more = left.length; left.forEach(drop); } else for (const e of left) { again = Date.now() + 4000; if (++e.tries > 1) drop(e); }
  } finally { asking = false; }
}
async function planets() { const r = await api('/api/planets'); if (r.ok && r.planets) G.planets = r.planets; }
async function loadSys(g, s, still) { const r = await api(`/api/galaxy/system?galaxy=${g}&system=${s}`); if (still && !still()) return false; if (r.ok) { G.max = r.bounds || G.max; G.sys = r.data; G.at = [r.data.galaxy, r.data.system]; } return r.ok; }
const home = () => (G.planets.find(p => p.planet_id === G.gs.active_planet_id) || G.planets[0] || {});
const coords = p => (String(p?.coordinates_formatted || '').match(/\d+/g) || [1, 1, 1]).map(Number);
const level = k => Number(G.rows[k]?.level) || 0;
const have = k => { const add = G.gs.production_per_hour || {}, per = { metal: add.metal_mine, crystal: add.crystal_mine, fuel_cells: add.fuel_cell_plant }[k] || 0, cap = Number(G.gs.storage?.[k]) || Infinity; return stock[k] >= cap ? stock[k] : Math.min(cap, stock[k] + per * (now() - stock.t) / 3600); };

// ---------- Auftraege ----------
// Werft, Verteidigung und Kaserne: ihre Schleifen gehoeren in die Leiste, auch wenn das Gebaeude nie geoeffnet wurde
const WORKS = ['orbital_shipyard', 'defense_factory', 'barracks'], queueOf = d => { const q = d.shipyard_queue || d.defense_queue || d.troops || {}; return { jobs: q.mini_queue_jobs || [], limit: q.queue_limit ?? q.summary?.limit, used: q.queue_count ?? q.summary?.count }; };
async function queues(all) { const at = G.gs?.active_planet_id; await Promise.all(WORKS.filter(k => level(k) && (all || G.q[k]?.jobs.length)).map(async k => { const r = await api(YARD[k].get); if (r.ok && at === G.gs.active_planet_id) G.q[k] = queueOf(r.data || r); })); }
const slots = () => ({ build: { limit: G.gs.build_queue?.summary?.limit, used: G.gs.build_queue?.summary?.count }, tech: { limit: G.gs.research?.summary?.limit, used: G.gs.research?.summary?.count, open: level('research_lab') > 0 }, fly: { limit: G.gs.fleet_slots?.max, used: G.gs.fleet_slots?.active }, ...Object.fromEntries(WORKS.map(k => [k, { limit: G.q[k]?.limit, used: G.q[k]?.used }])) });
// Kleine Bilder fuer Leisten: malt die Grafikkarte nebenher, bis dahin bleibt die Stelle leer. Sofort gemalt haelt jedes Bild die Seite an.
const BLANK = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==', asked = new Set();
function small(kind, k) {
  const have = World.pic(kind, k), id = kind + k; if (have || asked.has(id)) return have || BLANK; asked.add(id);
  World.thumbSoon(kind, k).catch(() => { }).then(() => { World.thumb(kind, k); /* liegt nun bereit, sonst jetzt der alte Weg */ draw(); }); return BLANK;
}
function jobs() {
  const L = []; const put = (kind, j, name, img, open) => L.push({ kind, job: j.job_id, id: kind + (j.job_id ?? j.movement_id), key: j.owner_key, name, img, end: Number(j.finish_at || 0), total: Number(j.duration_seconds) || 1, active: j.is_active !== false, open, lvl: j.target_level, amount: j.amount });
  for (const j of G.gs.build_queue?.mini_queue_jobs || []) put('build', j, bName(j.owner_key), small('b', j.owner_key), () => openRoom(j.owner_key));
  for (const j of G.gs.research?.mini_queue_jobs || []) put('tech', j, t(j.owner_key, j.label), webp(j.image_url), () => openRoom('research_lab', j.owner_key));
  for (const k of WORKS) for (const j of G.q[k]?.jobs || []) put(k, j, k === 'orbital_shipyard' ? sName(j.owner_key) : t((k === 'barracks' ? 'troop_' : 'defense_') + j.owner_key, j.label), k === 'orbital_shipyard' && CRAFT[j.owner_key] ? small('ship', j.owner_key) : Gear.shot(webp(j.image_url)), () => openRoom(k, j.owner_key));
  for (const m of G.gs.active_fleets?.items || []) { const back = m.status === 'returning', end = Number(m.countdown_at || (back ? m.return_at || m.home_at : m.arrival_at)) || now(); L.push({ kind: 'fly', id: 'fly' + m.movement_id + m.status, name: `${t('fleet_mission_' + m.mission)} ${back ? m.origin_name : m.target_name}`, img: small('ship', shipKeys(m)[0] || 'mule_courier'), end, total: Number(m.total_seconds) || 1, active: true, m, back, open: () => openFly('fly' + m.movement_id + m.status) }); }
  return L;
}
const shipKeys = m => (Array.isArray(m.ships_breakdown) ? m.ships_breakdown.map(s => s.ship_key || s.key) : Object.keys(m.ships_breakdown || {})).filter(k => CRAFT[k]);

// ---------- Anzeige ----------
let tagKey = '', navW = 0;
function airTags(put) {
  if (G.view === 'system') foeTags(flown.filter(f => f.foe));
  const L = G.view === 'system' ? flown.filter(f => !f.foe).sort((a, b) => a.end - b.end).slice(0, 8).map(f => ({ id: f.id, name: t('fleet_mission_' + f.act) + (f.n ? ` ×${f.n}` : ''), end: f.end / 1000 + G.skew })) : airList(jobs()), ids = new Set(L.map(a => a.id));
  World.unlabel(l => l.t === 'air' && !ids.has(l.k)); for (const a of L) put(a.id, 'air', a.id, `tag fly ${a.foe || ''}`, `<span>${esc(a.name)}</span><b data-end="${a.end}">${dur(a.end - now())}</b>`, a.name);
}
// Angriffe und fremde Spione im System: jeder hat immer sein eigenes Schild. Es haengt an der Flotte, rutscht aber nie aus dem Bild und weicht Anzeigen, Welten und anderen Angriffen aus
let foeT = 0; const FREE = '#top,#place,#res,#alarm,#worlds,#gift,#jobs,#hop,#nav,#classic,#goal,#labels .tag.big';
function foeTags(L) {
  const box = $('#labels'), ids = new Set(L.map(f => 't-' + f.id)); for (const e of $$('#labels .far')) if (!ids.has(e.id)) e.remove();
  for (const f of L) { let e = document.getElementById('t-' + f.id); if (!e) { e = document.createElement('button'); e.id = 't-' + f.id; e.dataset.air = f.id; box.append(e); } const name = t('fleet_mission_' + f.act), html = `<span>${esc(name)}</span><b data-end="${f.end / 1000 + G.skew}">${dur(f.end / 1000 + G.skew - now())}</b>`; e.className = `tag fly far ${f.foe}`; e.foe = f; if (e.dataset.h !== html) { e.innerHTML = html; e.dataset.h = html; e.wide = 0; } e.setAttribute('aria-label', name); }
  if (L.length && !foeT) foeT = setInterval(foeSeats, 200); foeSeats();
}
function foeSeats() {
  const L = [...$$('#labels .far')].sort((a, b) => a.foe.end - b.foe.end); if (!L.length || G.view !== 'system') { clearInterval(foeT); foeT = 0; return; } if (document.hidden || World.moving) return;
  const cam = World.stage().cam, fl = Space._d.sys?.fl, wall = [...$$(FREE)].map(e => e.getBoundingClientRect()).filter(r => r.width && r.height).map(r => [r.left, r.top, r.right, r.bottom]);
  for (const e of L) { e.wide ||= e.offsetWidth; e.tall ||= e.offsetHeight; const g = fl?.get(e.foe.id)?.g; let p = g?.position.clone(); if (p) { p.y += 3.4; p.project(cam); } let x = innerWidth / 2, y = innerHeight / 2; if (p && p.z < 1) { x = (p.x * .5 + .5) * innerWidth; y = (.5 - p.y * .5) * innerHeight; } [x, y] = seatOf(x, y, e.wide, e.tall, wall); wall.push([x - e.wide / 2, y - e.tall / 2, x + e.wide / 2, y + e.tall / 2]); e.style.transform = `translate(-50%,-50%) translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`; e.style.visibility = 'visible'; e.style.zIndex = 1600; }
}
// Der naechste freie Platz zum Wunschplatz, immer ganz im Bild. Ist alles voll, bleibt es beim Rand
function seatOf(x, y, w, h, wall, W = innerWidth, H = innerHeight) {
  const X = v => Math.min(W - w / 2 - 4, Math.max(w / 2 + 4, v)), Y = v => Math.min(H - h / 2 - 4, Math.max(h / 2 + 4, v)), free = (a, b) => !wall.some(r => a - w / 2 < r[2] + 2 && a + w / 2 > r[0] - 2 && b - h / 2 < r[3] + 2 && b + h / 2 > r[1] - 2); x = X(x); y = Y(y);
  for (let d = 0; d < H; d += 8) for (const a of d ? [0, 1, -1, 2, -2] : [0]) for (const s of d ? [1, -1] : [1]) { const p = X(x + a * w / 2), q = Y(y + s * d); if (free(p, q)) return [p, q]; } return [x, y];
}
function tags() {
  const box = $('#labels'), key = G.view + G.gs.active_planet_id + G.at; if (key !== tagKey) { World.unlabel(() => true); box.innerHTML = ''; tagKey = key; }
  const put = (id, a, k, cls, html, name) => { let e = document.getElementById('t-' + id); if (!e) { e = document.createElement('button'); e.id = 't-' + id; e.dataset[a] = k; box.append(e); World.label(id, { el: e, view: G.view, t: a, k }); } if (e.className !== cls) e.className = cls; if (e.dataset.h !== html) { e.innerHTML = html; e.dataset.h = html; } e.setAttribute('aria-label', name); };
  if (G.view === 'colony') { const J = jobs().filter(j => j.kind === 'build'); for (const k in PLACE) { const r = G.rows[k], j = J.find(j => j.key === k); if (r) put(k, 'b', k, `tag ${j ? 'busy' : buildable(r) ? 'up' : ''} ${level(k) ? '' : 'plan'}`, `<span>${esc(bName(k))}</span><b data-lv="${k}">${j ? '' : level(k)}</b>`, `${bName(k)}, ${t('v2_fx_level')} ${level(k)}`); } }
  else if (G.view === 'orbit') { put('yard', 'b', 'orbital_shipyard', 'tag big', `<span>${esc(bName('orbital_shipyard'))}</span><b>${level('orbital_shipyard')}</b>`, bName('orbital_shipyard')); for (const k in CRAFT) put(k, 'ship', k, `tag ${G.ships[k] ? '' : 'none'}`, `<span>${esc(sName(k))}</span><b>${fmt(G.ships[k])}</b>`, `${sName(k)}, ${fmt(G.ships[k])}`); }
  else for (const p of sysList()) if (!p.empty || p.id === 'rift') put(p.id, 'p', p.id, `tag big ${p.type}`, `<span>${esc(p.name)}</span>`, p.name); else put(p.id, 'p', p.id, 'tag none', `<b>${p.slot.position}</b>`, `${t('v2_free')} ${p.slot.position}`);
  airTags(put);
}
const enough = r => (r.resource_items || []).every(i => have(i.key) >= i.need), maxed = r => r.max_level && !r.uncapped && level(r.key) >= r.max_level;
const buildable = r => r.requirements_met && !r.at_queue_max && !maxed(r) && enough(r);
function sysList() {
  if (!G.sys) return []; const L = G.sys.slots.map(s => ({ id: 'p' + s.position, slot: s, empty: !s.occupied && !s.has_pirate_base && !s.has_asteroid, base: s.has_pirate_base && !s.occupied, name: s.occupied ? s.planet_name : s.has_pirate_base ? t('galaxy_pirate_base_field') : s.has_asteroid ? t(s.asteroid?.name_key || 'asteroid_type_' + s.asteroid?.asteroid_key, 'Asteroid') : t('v2_free'), land: s.occupied ? landOf(s) : null, type: s.is_own_planet ? 'own' : s.has_pirate_base ? 'foe' : s.occupied ? 'free' : 'none', s: 60 + (s.position * 37 % 5) * 9, rocks: s.has_asteroid || s.has_debris, pos: [18 + s.position * 3.9, s.position * 2.399] }));
  L.push({ id: 'rift', type: 'free', name: t('fleet_mission_expedition'), slot: { position: 16, coordinates_formatted: `[${G.at[0]}:${G.at[1]}:16]` }, s: 60, pos: [88, .55] });
  const w = G.sys.slots.find(s => s.has_world_boss)?.world_boss; if (w) { L.push({ id: 'eater', type: 'boss', name: t(w.name_key, 'Titan'), boss: w.boss_key, pos: [50, 1.12] }); if (!Mesh.has(w.boss_key)) needTitan(w.boss_key).then(ok => ok && draw()); } return L;
}
// Was am aktiven Planeten startet, landet oder angreift, samt Zeitpunkt; die Welt laesst es fliegen
const FOE = { attack: { falcon_interceptor: 1, ironclad_frigate: 1, eclipse_runner: 1 }, spy: { veil_probe: 1 }, fleet: { atlas_hauler: 1, mule_courier: 1 } }, bare = c => String(c || '').replace(/[^\d:]/g, '');
function airList(J) {
  const me = bare(home().coordinates_formatted), L = []; for (const j of J) if (j.kind === 'fly') { const m = j.m, ships = shipKeys(m), from = bare(m.origin_coords), to = bare(m.target_coords), o = { id: j.id, ships: ships.length ? ships : ['mule_courier'], n: Space.count(m), name: t('fleet_mission_' + m.mission), end: j.end }; if (j.back ? from === me : to === me && from !== me) L.push({ ...o, way: 'in', at: (j.end - G.skew) * 1000 }); else if (!j.back && from === me) L.push({ ...o, way: 'out', at: (j.end - j.total - G.skew) * 1000 }); }
  for (const q of Hud.foes(G.gs.active_planet_id)) L.push({ id: 'foe' + q.id, ships: Object.keys(FOE[q.kind]), n: Space.foe(q, FOE[q.kind]), name: t('fleet_mission_' + q.mission), end: q.at, way: 'in', at: (q.at - G.skew) * 1000, foe: q.kind }); return L;
}
// Foerderung des aktiven Planeten, nur Werte des Servers
const digData = () => { const P = G.gs.production_per_hour || {}, one = (mine, store, res) => ({ mine, store, res, level: level(mine), storeLevel: level(store), perHour: Number(P[mine]) || 0, have: have(res), cap: Number(G.gs.storage?.[res]) || 0, busy: jobs().some(j => j.kind === 'build' && j.active && j.key === mine) }); return { metal: one('metal_mine', 'metal_storage', 'metal'), crystal: one('crystal_mine', 'crystal_storage', 'crystal'), fuel_cells: one('fuel_cell_plant', 'fuel_storage', 'fuel_cells') }; };
const spotted = {}; // Startzeit fremder Flotten verraet der Server nicht: sie fliegen ab dem Moment, in dem wir sie sehen
const foeFlights = here => G.planets.filter(p => bare(p.coordinates_formatted).startsWith(here)).flatMap(p => Hud.foes(p.planet_id).map(q => ({ id: 'foe' + q.id, from: 'gate', to: 'p' + bare(p.coordinates_formatted).slice(here.length), act: q.mission, foe: q.kind, ships: Space.foe(q, FOE[q.kind]), start: spotted[q.id] ??= Date.now() - Math.max(20000, ((q.at - G.skew) * 1000 - Date.now()) * .3), end: (q.at - G.skew) * 1000 })));
// Eingeschlagen ist, was eben noch anflog und dem Server nun fehlt. Alle auf einmal, auch wenn mehrere in dieselbe Abfrage fallen; was laenger her ist (Handy lag weg), bleibt ein Bericht
function landedHits() { const T = now(), air = new Set((G.gs.fleet_alerts?.incoming_attacks || []).map(q => q.movement_id)); return Hud.foes(G.gs.active_planet_id).filter(q => q.kind === 'attack' && q.at <= T + 2 && q.at > T - QUIET && !air.has(q.id)); }
// Viele eigene Flotten im System: wer mit demselben Auftrag denselben Weg fliegt, fliegt als ein Zug. Zeit und Platz sind die der naechsten Ankunft, ein Tipp zeigt die Liste
let flown = []; function convoys(L) {
  if (L.length <= 8) return L; const by = new Map(); for (const f of [...L].sort((a, b) => a.end - b.end)) { const k = [f.from, f.to, f.act, f.hold].join(); if (by.has(k)) by.get(k).push(f); else by.set(k, [f]); }
  return [...by.values()].map(q => { if (q.length < 2) return q[0]; const ships = {}; for (const f of q) for (const k in f.ships) ships[k] = (ships[k] || 0) + f.ships[k]; return { ...q[0], id: 'zug' + q[0].id, n: q.length, ships }; });
}
// Handy quer: das System etwas weiter weg und hoeher, sonst liegen die eigenen Welten unter der Leiste und ein Tipp trifft das Menue
function seat() { const c = World.cams.system, h = innerHeight <= 520 && innerWidth > innerHeight ? [0, 0, 23, 228, .15, .7] : [0, 0, 13, 188, .15, .7]; if (String(h) === String(c.home)) return; const still = !c.back && String(c.to) === String(c.home); c.home = h; if (still) c.to = h.slice(); }
function draw() {
  const hits = landedHits(); Hud.alarm(G.gs.fleet_alerts); hits.forEach(raid);
  if (G.view === 'hall' || War.far) { drawJobs(jobs()); tick(); return; } // im Kampf ueber einem fremden Planeten ruht die eigene Welt
  const p = home(), [g, s] = G.at || coords(p); $('#place').textContent = G.view === 'system' ? `${t('v2_system')} ${g}:${s}` : `${p.name || ''} ${p.coordinates_formatted || ''}`; $('#hop').hidden = G.view !== 'system'; if (document.activeElement !== $('#coord')) $('#coord').value = `${g}:${s}`;
  const W = G.planets.map(q => `<button data-w="${q.planet_id}" class="${q.planet_id === p.planet_id ? 'on' : ''}${Hud.hits(q.planet_id) ? ' hit' : ''}" title="${esc(q.name)}" aria-label="${esc(q.name)}"><img src="${small('p', landOf(q))}" alt=""></button>`).join(''); if ($('#worlds').dataset.h !== W) { $('#worlds').innerHTML = W; $('#worlds').dataset.h = W; $('#worlds .on')?.scrollIntoView({ block: 'nearest' }); } const nw = $('#nav').offsetWidth; if (nw && nw !== navW) document.documentElement.style.setProperty('--nav', (navW = nw) + 'px');
  VIEWS.forEach(v => $(`#nav [data-v=${v}]`).classList.toggle('on', v === G.view)); document.body.dataset.v = G.view;
  const J = jobs(), here = G.at ? `${G.at[0]}:${G.at[1]}:` : '-', at = c => { c = String(c).replace(/[^\d:]/g, ''); return !c.startsWith(here) ? 'gate' : c.slice(here.length) === '16' ? 'rift' : 'p' + c.slice(here.length); };
  World.sync({ view: G.view, at: here, home: G.gs.active_planet_id, land: landOf(p), dig: digData(), lv: Object.fromEntries(Object.keys(PLACE).map(k => [k, level(k)])), busy: J.filter(j => j.kind === 'build' && j.active).map(j => j.key), titan: besieged(), n: G.ships, yard: J.find(j => j.kind === 'orbital_shipyard' && j.active)?.key, system: sysList(), sysKey: here + (G.sys?.slots || []).map(s => (s.planet_id || 0) + (s.has_asteroid ? 'a' : '') + (s.has_debris ? 'd' : '') + (s.has_pirate_base ? 'b' : '') + (s.has_world_boss ? 't' + s.world_boss.boss_key + Mesh.has(s.world_boss.boss_key) : '')).join(), sel: pop?.id || null, eaterDead: false,
    air: airList(J), flights: flown = convoys(J.filter(j => j.kind === 'fly').map(j => ({ id: j.id, from: at(j.back ? j.m.target_coords : j.m.origin_coords), to: at(j.back ? j.m.origin_coords : j.m.target_coords), act: j.m.mission, ships: Space.count(j.m), hold: j.m.status === 'holding', start: (j.end - j.total - G.skew) * 1000, end: (j.end - G.skew) * 1000 })).filter(f => f.from !== f.to)).concat(foeFlights(here)) });
  tags(); drawJobs(J); tick(); Hud.goal(G.gs.initiation); $$('#labels .aim').forEach(e => e.classList.remove('aim')); if (G.gs.initiation?.active) $(`#labels [data-b="${G.gs.initiation.highlight || '-'}"]`)?.classList.add('aim'); { const u = $('#unread'), n = Number(G.gs.unread_messages_count) || 0; u.hidden = !n; u.textContent = n > 99 ? '99+' : n; } if (pop?.fly && !J.some(j => j.id === pop.fly)) closePop();
}
const drawJobs = J => Hud.draw(J, slots());
$('#res').innerHTML = RES.map(([k, i]) => `<div data-r="${k}" title="${esc(t(k, i))}"><img src="/static/img/res/${i}.webp" alt="${esc(t(k, i))}"><span></span><i></i></div>`).join('') + `<div data-r="energy" title="${esc(t('v2_fx_energy'))}"><img src="/static/img/res/Energie.webp" alt="${esc(t('v2_fx_energy'))}"><span></span><i></i></div>`;
let dueAt = 0;
function tick() {
  if (!G.gs) return; const T = now(); for (const [k] of RES) { const e = $(`#res [data-r=${k}]`), v = have(k), cap = Number(G.gs.storage?.[k]) || 0; $('span', e).textContent = G.dim ? '…' : innerWidth <= 820 ? tight(v) : fmt(v); $('i', e).style.width = cap ? Math.min(100, v / cap * 100) + '%' : 0; }
  { const e = $('#res [data-r=energy]'), x = G.gs.energy || {}, f = (x.total || 0) - (x.used || 0); $('span', e).textContent = G.dim ? '…' : fmt(f); e.classList.toggle('low', f < 0); $('i', e).style.width = x.total ? Math.min(100, Math.max(0, f / x.total * 100)) + '%' : 0; }
  let due = false; for (const j of $('#jobs').list || []) { const s = j.end - T, p = Math.min(100, Math.max(0, 100 - s / j.total * 100)), e = $(`[data-job="${j.id}"]`); if (e) { $('b', e).textContent = dur(s); $('i', e).style.width = p + '%'; } if (j.kind === 'build' && G.view === 'colony') { const l = $(`[data-lv="${j.key}"]`); if (l) l.textContent = dur(s); } const q = $(`[data-prog="${j.id}"]`); if (q) { $('b', q).textContent = dur(s); $('i', q).style.width = p + '%'; } if (s <= 0 && j.active) due = true; }
  showNews(); if (boss && !boss.wait) drawBoss(); Hud.tick(); { const has = Number(G.gs.timekeeper?.balance_sec) || 0; for (const e of $$('.tk [data-cost]')) e.textContent = dur(Math.min(has, Math.max(0, e.dataset.cost - T))); } for (const e of $$('#labels [data-end]')) e.textContent = dur(e.dataset.end - T);
  { const e = $('#room [data-eta]'); if (e) { const s = e.dataset.eta - T; e.textContent = t('v2_enough_in').replace('{time}', dur(s)); if (s <= 0 && room && !room.wait && !$('.amt input:focus')) drawRoom(); } }
  if (due && T > dueAt) { dueAt = T + 4; refresh(true); }
}
async function refresh(all) {
  if (G.busy || Pages.on) return; G.busy = true;
  try { if (all) { await full(); if (G.view === 'orbit' || G.q.orbital_shipyard?.jobs.length) await fleetState(); await queues(); if (room) await loadYard(room.key, true); } else { const r = await api('/api/game-state?slim=1&since=' + since); if (r.ok) take(r); if (boss && !boss.wait) { const e = await loadBoss(); if (boss && e) boss.e = e; else if (boss && e === null && !boss.wait) bossGone(boss); } } } finally { G.busy = false; }
  if (!G.gs) return; draw(); if (room && !$('.amt input:focus')) drawRoom();
}
// Nach einem Auftrag: was die Antwort schon enthaelt, steht sofort da; der grosse Abgleich folgt einmal, auch wenn man schnell hintereinander baut
let tidyT; async function after(r, k) { G.busy = false; if (!r.state) return refresh(true); take(r.state); const s = r.state, q = { orbital_shipyard: s.shipyard_queue, defense_factory: s.defense?.queue, barracks: s.defense?.troops }[k]; if (Array.isArray(q?.mini_queue_jobs)) { const n = queueOf({ troops: q }), old = G.q[k]; G.q[k] = { jobs: n.jobs, limit: n.limit ?? old?.limit, used: n.used ?? n.jobs.length }; } draw(); if (room) drawRoom(); clearTimeout(tidyT); tidyT = setTimeout(function tidy() { if (G.busy) tidyT = setTimeout(tidy, 250); else refresh(true); }, 900); }
// Kampf um die Kolonie: der Film laeuft erst, wenn der Bericht des Servers da ist
const defended = m => m?.attacking_ships && Number(m.defender_id) === Number(BOOT.player_id) && G.planets.find(p => bare(p.coordinates_formatted) === bare(m.target_coords));
async function report(id) { const r = await api(`/api/messages/${id}?peek=1`); return r.data?.message?.metadata; }
// Wo der Spieler gerade ist. Nach jedem Warten verglichen: wer weitergetippt hat, bekommt keinen Film mehr vorgesetzt
const spot = () => [G.gs?.active_planet_id, G.view, Decks.on && Decks.key, room && `${room.key}/${room.item}`, pop && `${pop.id}`, !!boss, Pages.on, !$('#menu').hidden, Sheet.on, Duel.on, Ride.on, document.body.classList.contains('look')].join('|');
const still = matchMedia('(prefers-reduced-motion:reduce)').matches; // wer Ruhe will, sieht den Film nur auf eigenen Wunsch
async function raid(q) { if (still) return; if (hush.at === G.gs?.active_planet_id && q.at <= hush.till) return;
  if (q.id && struck.has(q.id)) return; struck.add(q.id); q.on = G.gs?.active_planet_id; raids.push(q); raids.sort((a, b) => a.at - b.at || (a.id || 0) - (b.id || 0)); if (!rolling && !War.on) await roll();
}
// Mehrere Einschlaege: jeder bekommt seinen eigenen Bericht (fleet_id) und seinen eigenen Film, einer nach dem anderen. "Weiter" fuehrt zum naechsten, das Kreuz beendet die Reihe
const raids = [], struck = new Set(), notes = new Map(), played = new Set(), QUIET = 120; let rolling = false, hush = {}; // wer den Film schliesst, hat fuer die laufende Welle Ruhe: was in den naechsten zwei Minuten dort einschlaegt, bleibt ein Bericht
const away = () => document.visibilityState !== 'visible'; // App im Hintergrund: die Reihe wartet, bis jemand zusieht
let paused = false; function backHere() { paused = false; for (const q of raids) q.old = q.at <= now() - QUIET; if (raids.length && !rolling && !War.on) roll(); }
const calmHere = () => G.view === 'colony' && !room && !Decks.on && !Pages.on && !pop && !boss && $('#menu').hidden && document.visibilityState === 'visible';
async function roll() { rolling = true; let done = false; try {
  for (let i = 0; raids.length && !done;) { await new Promise(f => setTimeout(f, i ? 2500 : 900)); if (away()) return paused = true; while (raids[0]?.old) raids.shift(); const q = raids[0]; if (!q || !calmHere()) break; const at = spot(); let hit = null; const r = await api(`/api/messages?category=combat&limit=${Math.min(20, raids.length + 4)}`); if (away()) return paused = true; if (q.old) continue; if (spot() !== at) break;
    for (const e of r.data?.messages || []) { if (Number(e.created_at) < q.at - 20 || played.has(e.id)) continue; if (!notes.has(e.id)) { const d = await report(e.id); if (away()) return paused = true; if (spot() !== at) { done = true; break; } if (d) notes.set(e.id, d); } const d = notes.get(e.id); if (d && (!q.id || !d.fleet_id || Number(d.fleet_id) === Number(q.id))) { hit = d; played.add(e.id); break; } }
    if (done) break; if (!hit && ++i < 4) continue; i = 0; raids.splice(raids.indexOf(q), 1); if (hit && defended(hit)?.planet_id === G.gs.active_planet_id) { if (await War.play(hit, false, on => { if (on) { if (raids.length) roll(); } else { raids.length = 0; hush = { at: q.on, till: now() + QUIET }; } })) return; break; }
  } raids.length = 0; } finally { rolling = false; if (paused && !away()) backHere(); }
}
// Eigene Kolonie: der Film laeuft ueber ihr. Jeder andere Kampf laeuft im Raum, danach stehen wieder die Berichte da
const filmed = d => !!d?.attacking_ships && !!d.winner && d.combat_kind !== 'world_boss' && Object.keys(d.attacking_ships).some(k => CRAFT[k]);
let reel = 0; async function watch(d) { if (War.on) return; const my = ++reel, bad = () => toast(t('v2_failed'), true); let at = spot(); const gone = () => my !== reel || spot() !== at;
  const ok = await War.load(d); if (gone()) return; /* erst laden, solange der Bericht noch dasteht, dann umschalten */ if (!ok) return bad();
  const p = defended(d); if (Decks.on) Decks.close(true);
  if (!p) { const back = () => Decks.open('messages', { tab: 'combat' }); if (await War.play(d, true, back) === false) { bad(); back(); } return; }
  if (p.planet_id !== G.gs.active_planet_id) { const hop = toPlanet(p.planet_id), rest = s => s.slice(s.indexOf('|')); at = spot(); await hop; if (my !== reel || rest(spot()) !== rest(at)) return; if (G.gs.active_planet_id !== p.planet_id) return bad(); }
  G.view = 'colony'; draw(); at = spot(); for (let i = 0; i < 60 && (World.moving || World.info().view !== 'colony'); i++) { await new Promise(f => setTimeout(f, 100)); if (gone()) return; }
  if (await War.play(d) === false) bad();
}
War.init({ more: () => raids.length, t, esc, fmt, me: Number(BOOT.player_id), volume: BOOT.alarm, spot, busy: v => { $('#load').classList.toggle('reel', v); document.body.classList.toggle('wait', v); } });
// Nachfragen beim Server: 10 s beim Spielen, nach einer Minute ohne Eingabe 20 s, nach fuenf Minuten 30 s, im Hintergrund gar nicht. Der Zufall verteilt viele Spieler ueber die Zeit
let used = Date.now(); for (const e of ['pointerdown', 'pointermove', 'keydown', 'wheel']) addEventListener(e, () => { used = Date.now(); }, { passive: true, capture: true });
function poll() { const idle = Date.now() - used; setTimeout(async () => { try { if (document.visibilityState === 'visible') await refresh(false); } finally { poll(); } }, (boss ? 10000 : idle > 300000 ? 30000 : idle > 60000 ? 20000 : 10000) * (.9 + Math.random() * .2)); }
async function go(v) { closePop(); Pages.menu(false); if (Decks.on) Decks.close(true); if (room) closeRoom(); if (boss) closeBoss(); if (v === 'system' && !G.sys) { const c = coords(home()); if (!await travel(c[0], c[1])) return; } if (v !== G.view) Hud.fold(); const run = ++trip; G.view = v; draw(); if (v === 'orbit') fleetState().then(() => { if (run === trip && G.view === v) draw(); }); if (v === 'system' && G.gs.initiation?.active && /galaxy/.test(G.gs.initiation.route)) api('/api/v2/visit/galaxy', {}).then(() => refresh(true)); }
let trip = 0; async function travel(g, s) { // Knopf und Bild reagieren sofort, die Sternenkarte kommt waehrend der Blende; ein neuerer Klick gewinnt
  const run = ++trip, at = era; World.leave('system'); VIEWS.forEach(q => $(`#nav [data-v=${q}]`).classList.toggle('on', q === 'system')); const ok = await loadSys(g, s, () => run === trip && at === era); if (run !== trip || at !== era) return false; World.land(); if (!ok) { World.stay(); toast(t('v2_failed'), true); draw(); } return ok;
}
async function goSys(g, s) { closePop(); if (Decks.on) Decks.close(true); if (room) closeRoom(); if (boss) closeBoss(); if (await travel(g, s)) { G.view = 'system'; draw(); } }
// Planetenwechsel: das Bild wechselt sofort mit dem, was wir schon wissen, der Server bestaetigt im Hintergrund. Beim schnellen Durchklicken zaehlt nur der letzte Klick
const kept = {}, HERE = ['resources', 'production_per_hour', 'storage', 'energy', 'energy_ratio', 'build_queue', 'building_queue', 'buildings', 'buildings_panel', 'active_planet', 'overview']; let levels = BOOT.levels || {};
const keepHere = () => { const id = G.gs.active_planet_id; if (!G.dim) kept[id] = { gs: Object.fromEntries(HERE.map(k => [k, G.gs[k]])), rows: G.rows, q: G.q, ships: G.ships, yard: G.yard, stock }; };
function showPlanet(id) { World.land(); trip++;
  const k = kept[id]; G.gs = { ...G.gs, ...Object.fromEntries(HERE.map(q => [q, undefined])), ...k?.gs, active_planet_id: id }; G.dim = !k; stock = k ? k.stock : { t: now(), metal: 0, crystal: 0, fuel_cells: 0 };
  G.rows = k ? k.rows : Object.fromEntries(Object.entries(levels[id] || {}).map(([b, l]) => [b, { key: b, level: l, resource_items: [], requirements_met: false }])); G.q = k?.q || {}; G.yard = k?.yard || {}; G.ships = k?.ships || {}; G.sys = null; G.at = null; if (G.view !== 'orbit') G.view = 'colony'; document.body.classList.toggle('dim', G.dim); draw();
}
let aimAt = 0; async function toPlanet(id) {
  id = Number(id); closePop(); if (boss) closeBoss(); if (room) closeRoom(); if (Decks.on) { Decks.close(true); G.view = 'colony'; }
  if (id === G.gs.active_planet_id) { if (G.view === 'system') G.view = 'colony'; draw(); return moving; }
  if (!moving) aimAt = G.gs.active_planet_id; keepHere(); const from = aimAt; aimAt = id; era++; since = 0; showPlanet(id); if (moving) return moving;
  let end; moving = new Promise(f => { end = f; }); let r, got = from; try { do { got = aimAt; r = await api(HOP, { planet_id: got }); for (let i = 0; i < 2 && r.retry && aimAt === got; i++) { await new Promise(f => setTimeout(f, 350)); r = await api(HOP, { planet_id: got }); } } while (aimAt !== got); } finally { moving = null; end(); }
  if (r.ok) { if (r.planets) G.planets = r.planets; if (r.levels) levels = r.levels; G.dim = false; take(r.state); } else { toast(r.reason === 'v2_offline' ? why(r) : t('v2_failed'), true); await planets(); const p = G.planets.find(q => q.is_active || q.active) || G.planets.find(q => q.planet_id === from); era++; showPlanet(p?.planet_id || from); G.dim = false; await full(); }
  document.body.classList.remove('dim'); draw(); const run = era; await Promise.all([queues(true), G.view === 'orbit' && fleetState()]); if (run === era) draw();
}

// ---------- Gebaeude ----------
async function loadYard(k, force) {
  const y = YARD[k]; if (!y || G.yard[k] && !force) return; const run = era, r = await api(y.get); if (!r.ok || run !== era) return; const d = r.data || r; if (WORKS.includes(k)) G.q[k] = queueOf(d);
  const pics = (d.techs || d.troops?.units || k === 'orbital_shipyard' && [...d.buildable_ships, ...d.locked_ships] || [...(d.buildable_defense || []), ...(d.locked_defense || [])]).map(i => webp(k === 'research_lab' ? '/static/img/research/' + i.icon : i.icon));
  const need = i => (i.requirements_items || i.requirements?.items || []).filter(q => !q.met).map(q => ({ name: BOOT.text['building_' + q.key] || G.yard.research_lab?.items.find(x => x.key === q.key)?.name || t(q.key, q.key), key: q.key, n: q.need ?? q.required }));
  if (k === 'research_lab') G.yard[k] = { jobs: d.jobs, items: d.techs.map(i => ({ key: i.key, name: i.label, get img() { return Gear.shot(webp('/static/img/research/' + i.icon)); }, get pic() { return Gear.pic(webp('/static/img/research/' + i.icon)); }, get art() { return Gear.art(webp('/static/img/research/' + i.icon)); }, lvl: i.level, next: i.target_level, steps: i.max_queue_preview?.steps, cost: Object.fromEntries((i.resource_items || []).map(q => [q.key, q.need])), secs: i.time_seconds, open: i.requirements_met, need: need(i), from: i.effect_current, to: i.effect_next, unit: i.effect_unit || (/percent/.test(i.effect_kind) ? '%' : '') })) };
  else { const L = k === 'orbital_shipyard' ? [...d.buildable_ships, ...d.locked_ships] : k === 'defense_factory' ? [...d.buildable_defense, ...d.locked_defense] : d.troops.units, id = YARD[k].id;
    G.yard[k] = { jobs: (d.shipyard_queue || d.defense_queue || d.troops).mini_queue_jobs || [], items: L.map(i => { const key = i[id] || i.key; return { key, name: k === 'orbital_shipyard' ? sName(key) : t((k === 'barracks' ? 'troop_' : 'defense_') + key, key), get img() { return k === 'orbital_shipyard' && CRAFT[key] ? World.thumb('ship', key) : Gear.shot(webp(i.icon)); }, get pic() { return k === 'orbital_shipyard' && CRAFT[key] ? World.pic('ship', key) || '' : Gear.pic(webp(i.icon)); }, get art() { return k === 'orbital_shipyard' && CRAFT[key] ? null : Gear.art(webp(i.icon)); }, own: i.owned_count ?? i.stock ?? i.amount ?? 0, cost: { metal: i.cost_metal, crystal: i.cost_crystal, fuel_cells: i.cost_fuel_cells || i.train_cost?.fuel_cells || 0 }, secs: i.build_seconds || i.train_seconds, max: i.max_build ?? i.max_train ?? 0, open: i.unlocked !== false, need: [...(i.required_barracks_level > level('barracks') ? [{ name: bName('barracks'), key: 'barracks', n: i.required_barracks_level }] : []), ...(i.required_shipyard_level > level('orbital_shipyard') ? [{ name: bName('orbital_shipyard'), key: 'orbital_shipyard', n: i.required_shipyard_level }] : []), ...need(i)] }; }) }; if (k === 'orbital_shipyard') G.ships = d.current_ships || G.ships; }
  pictures(k, pics);
}
// Die Liste steht sofort da, ihre Bilder kommen einzeln nach und bleiben dann im Speicher
const painting = {};
async function pictures(k, urls) {
  if (painting[k]) return; painting[k] = true;
  try { await Gear.need(urls.map(Gear.of)); for (let i = 0; i < urls.length; i++) { const key = G.yard[k]?.items[i]?.key; if (!key) break; if (!G.yard[k].items[i].pic) { await (k === 'orbital_shipyard' && CRAFT[key] ? World.thumbSoon('ship', key) : Gear.soon(urls[i])); await new Promise(f => setTimeout(f, document.hidden ? 0 : 30)); } const e = room?.key === k && document.querySelector(`#room .strip [data-item="${key}"] img`), it = G.yard[k]?.items[i]; if (e && it && !e.src) e.src = it.img; } }
  finally { painting[k] = false; }
}
async function openRoom(key, item = null) {
  if (G.dim) await moving; // ohne Kosten und Voraussetzungen waere der Raum leer
  closePop(); if (!G.rows[key]) return; if (Decks.on) Decks.close(true); if (key === 'orbital_shipyard' && item && G.view === 'hall') await go('orbit'); if (G.view === 'system' || G.view === 'hall') { G.view = 'colony'; draw(); } room = { key, item, amt: 1 }; aim(); drawRoom(); $('#room').classList.add('on'); document.body.classList.add('in'); setTimeout(() => $('.back')?.focus({ preventScroll: true }), 60);
  if (YARD[key]) { await Promise.all([key !== 'research_lab' && loadYard('research_lab'), loadYard(key)]); if (room?.key === key) { drawRoom(); $('.strip .on')?.scrollIntoView({ inline: 'center', block: 'nearest' }); } }
}
const aim = () => World.focus(G.view === 'orbit' && CRAFT[room.item] ? room.item : room.key);
function closeRoom() { Sheet.close(); Duel.close(); World.blur(); room = null; $('#room').className = ''; document.body.classList.remove('in'); draw(); }
const FX = { production: 'production', storage: 'storage', energy: 'energy', yard_capacity: 'capacity' };
const costHtml = (c, n = 1) => `<div class="cost">${RES.filter(([k]) => c[k] > 0).map(([k, i]) => `<div class="${have(k) < c[k] * n ? 'no' : ''}" title="${esc(t(k, i))}"><img src="/static/img/res/${i}.webp" alt="${esc(t(k, i))}">${fmt(c[k] * n)}</div>`).join('')}</div>`;
// Fehlt etwas, fuehrt der Name dorthin: ein Gebaeude in sein Haus, eine Forschung ins Labor
const needs = L => L.length ? `<div class="need"><b>${t('v2_needs')}</b>${L.map(n => n.key && (G.rows[n.key] || BOOT.text['building_' + n.key] == null) ? `<button data-need="${esc(n.key)}">${esc(n.name)} ${n.n ?? ''}</button>` : `<span>${esc(n.name)} ${n.n ?? ''}</span>`).join('')}</div>` : '';
async function toNeed(k) { Sheet.close(); Duel.close(); if (G.view === 'orbit' && k !== 'orbital_shipyard') await go('colony'); if (G.rows[k]) openRoom(k); else openRoom('research_lab', k); const me = room, w = setInterval(() => { if (room !== me) clearInterval(w); else if (!World.moving) { clearInterval(w); aim(); } }, 80); /* aus dem Orbit: erst nach der Blende zum Haus fahren */ }
// Wann die Rohstoffe reichen, aus Bestand, Foerderung und Lager, die schon da sind. Passt der Preis in kein Lager, ist das Lager das Ziel
const STORE = { metal: 'metal_storage', crystal: 'crystal_storage', fuel_cells: 'fuel_storage' }, MINES = { metal: 'metal_mine', crystal: 'crystal_mine', fuel_cells: 'fuel_cell_plant' };
function soon(cost, n = 1) { let end = 0; const small = []; for (const [k] of RES) { const want = (cost[k] || 0) * n, lack = want - have(k), per = Number(G.gs.production_per_hour?.[MINES[k]]) || 0, cap = Number(G.gs.storage?.[k]) || Infinity; if (lack <= 0) continue; if (want > cap) small.push(STORE[k]); else end = per > 0 ? Math.max(end, now() + lack / per * 3600) : Infinity; } return { end, small }; }
function waiting(cost, n) { const { end, small } = soon(cost, n), L = small.filter(k => k !== room.key); if (small.length) return needs(L.map(k => ({ name: bName(k), key: k }))); return end && end < Infinity ? `<p class="eta" data-eta="${end}">${esc(t('v2_enough_in').replace('{time}', dur(end - now())))}</p>` : ''; }
// Mehrere Stufen auf einmal: der Server sagt, was 1, 2, 3 ... Stufen zusammen kosten und dauern und wie viele jetzt gehen
const stepsOf = () => { const { key, item } = room; return (item ? key === 'research_lab' ? G.yard[key]?.items.find(i => i.key === item)?.steps : null : G.rows[key]?.max_queue_preview?.steps) || []; };
function drawRoom() {
  const { key } = room, r = G.rows[key], Y = G.yard[key], it = room.item && Y?.items.find(i => i.key === room.item), unit = it && key !== 'research_lab', J = jobs(), keep = $('.strip')?.scrollLeft || 0, side = $('.side')?.scrollTop || 0, asked = $$('#room .sure').map(own);
  const many = unit ? [] : stepsOf(), n = unit ? room.amt : room.amt = Math.max(1, Math.min(room.amt, many.length)), sum = n > 1 && !unit ? many[n - 1] : null;
  const line = slots()[unit ? key : it ? 'tech' : 'build'] || {}, jam = line.limit > 0 && line.used >= line.limit; // alle Plaetze belegt: der Server wuerde ablehnen
  let top, cost, need, secs, act, lock = ''; const mine = J.filter(j => it ? j.key === it.key && (unit ? j.kind === key : j.kind === 'tech') : j.kind === 'build' && j.key === key);
  if (!it) {
    const l = level(key), full = maxed(r), kind = FX[r.effect_kind] || (/percent|scan/.test(r.effect_kind) ? 'bonus' : 'level'), a = Number(r.effect_current) || 0, z = Number(r.effect_next) || 0, u = esc(r.effect_unit || ''); cost = Object.fromEntries((r.resource_items || []).map(i => [i.key, i.need])); secs = r.time_seconds; need = (r.requirements_items || []).filter(i => !i.met).map(i => ({ name: BOOT.text['building_' + i.key] || G.yard.research_lab?.items.find(x => x.key === i.key)?.name || t(i.key, i.key), key: i.key, n: i.need ?? i.required }));
    top = `<div class="lvl">${l}${full ? '' : `<span>›</span><b>${(r.target_level || l + 1) + n - 1}</b>`}</div><div class="fx">${t('v2_fx_' + kind)}<div><u style="width:100%"></u><s style="width:${z ? Math.min(100, 100 * a / z) : 0}%"></s></div><p>${fmt(a)}${u} <b>${z > a && n < 2 ? `+${fmt(z - a)}${u}` : ''}</b></p></div>`;
    lock = full ? 'v2_maxed' : !r.requirements_met ? 'v2_locked' : r.at_queue_max || jam ? 'v2_queue_full' : !enough(r) ? 'v2_no_resources' : ''; act = 'v2_upgrade';
  } else {
    cost = it.cost; secs = it.secs; need = it.need; act = YARD[key].verb; lock = !it.open ? 'v2_locked' : jam ? 'v2_queue_full' : RES.some(([k]) => have(k) < (cost[k] || 0) * (unit ? n : 1)) ? 'v2_no_resources' : '';
    top = unit ? `<div class="lvl">${fmt(it.own)}<small>${t('v2_owned')}</small></div>` : `<div class="lvl">${it.lvl}<span>›</span><b>${(it.next || it.lvl + 1) + n - 1}</b></div><div class="fx"><p>${fmt(it.from)}${esc(it.unit)} <b>${n < 2 ? fmt(it.to) + esc(it.unit) : ''}</b></p></div>`;
  }
  if (sum) { cost = { metal: sum[0], crystal: sum[1] }; secs = sum[2]; if (!lock && RES.some(([k]) => have(k) < (cost[k] || 0))) lock = 'v2_no_resources'; }
  const wait = unit ? [] : mine.filter(j => !j.active), shown = unit ? mine : [...mine.filter(j => j.active), ...wait.slice(-1)]; /* wartende Stufen stehen in einer Zeile, abgebrochen wird von hinten */
  $('#room').innerHTML = `<div class="side"><button class="back" data-close aria-label="×">×</button>${it ? `<img class="art" src="${it.art || it.img}" alt="">` : ''}<h2>${esc(it ? it.name : bName(key))}</h2>${top}
    ${shown.map(j => `<div class="prog" data-prog="${j.id}"><i></i><span>${j.active ? t('v2_running') : t('v2_waiting')}${j.lvl ? ` ${j === wait.at(-1) && wait.length > 1 ? wait[0].lvl + '–' : ''}${j.lvl}` : j.amount ? ` ×${fmt(j.amount)}` : ''}</span><b></b></div><button class="stop" data-cancel="${j.job}" data-kind="${j.kind}">${t('v2_cancel')}${j === wait.at(-1) && wait.length > 1 ? ' ' + j.lvl : ''}</button>${Hud.boost(jobs(), j)}${j.kind === 'orbital_shipyard' && !j.active ? `<div class="walk">${['up', 'down'].map(w => `<button data-room-do="/api/shipyard/queue/move" data-body="${esc(JSON.stringify({ job_id: j.job, direction: w, planet_id: G.gs.active_planet_id }))}" aria-label="${t(w === 'up' ? 'v2_earlier' : 'v2_later')}">${w === 'up' ? '▲' : '▼'}</button>`).join('')}</div>` : ''}`).join('')}${needs(need)}
    ${lock === 'v2_maxed' ? '' : costHtml(cost, unit ? room.amt : 1)}${unit && it.open ? `<div class="amt"><input inputmode="numeric" value="${room.amt}" aria-label="${t(act)}"><button data-max="${it.max}">${t('v2_max')}</button></div>` : many.length > 1 ? `<div class="amt"><button data-more="-1" aria-label="−1" ${n < 2 ? 'disabled' : ''}>−</button><input inputmode="numeric" value="${n}" aria-label="${t('v2_levels')}"><button data-more="1" aria-label="+1" ${n >= many.length ? 'disabled' : ''}>+</button><button data-max="${many.length}">${t('v2_max')} ${many.length}</button></div>` : ''}
    ${lock === 'v2_no_resources' ? waiting(cost, unit ? room.amt : 1) : ''}<button class="go alt data" data-sheet>${t('v2_sheet_open')}</button>
    <button class="go" data-do ${lock || room.wait ? 'disabled' : ''}>${t(lock || act)}${lock || !secs ? '' : ` · ${dur(secs)}`}</button>${it ? '' : special(key, r, lock) + Duel.button(key)}${it ? '' : `<div class="links">${Pages.of(key).map(p => `<button data-page="${p.key}">${esc(p.name)}</button>`).join('')}</div>`}</div>
    ${Y?.items.length ? `<div class="strip"><button data-item="" class="${it ? '' : 'on'}"><img src="${World.thumb('b', key)}" alt=""><span>${esc(bName(key))}</span></button>${Y.items.map(i => `<button data-item="${i.key}" class="${i === it ? 'on' : ''}" title="${esc(i.name)}"><img ${i.pic ? `src="${i.pic}"` : ''} alt="" ${i.open ? '' : 'style="filter:grayscale(1) brightness(.55)"'}><span>${esc(i.name)}</span></button>`).join('')}</div>` : ''}`;
  if ($('.strip')) $('.strip').scrollLeft = keep; $('.side').scrollTop = side; $$('#room [data-cancel],#room [data-sure]').forEach(b => { if (asked.includes(own(b))) ask(b); }); tick();
}
// was manche Gebaeude ueber den Ausbau hinaus koennen: Vormerken, Labor-Aufstieg, Stellar Forge
function special(key, r, lock) {
  const go = (name, url, body = {}, o = {}) => `<button class="go alt" data-room-do="${url}" data-body="${esc(JSON.stringify(body))}" ${o.sure ? 'data-sure' : ''} ${o.off ? 'disabled' : ''}>${esc(name)}</button>`, step = (name, ok, n = '') => `<span class="${ok ? 'ok' : ''}">${esc(name)} ${esc(n)}</span>`, R = G.gs.build_queue?.reservation; let h = '';
  if (R?.enabled) { const a = R.armed; if (a?.building_type === key) h += `<div class="need"><b>${t('reserve_strip_label')} ${a.target_level}</b><span>${t('reserve_wait_' + a.waiting_for, '')}</span></div>` + go(t('reserve_cancel'), '/api/buildings/reserve/cancel', { reservation_id: a.id }); else if (lock === 'v2_no_resources' || lock === 'v2_queue_full') h += go(t('reserve_btn'), '/api/buildings/reserve', { building_type: key, planet_id: G.gs.active_planet_id, replace: !!a }, { sure: !!a }); }
  if (r.research_lab_ascension_ready) h += costHtml({ metal: r.research_lab_ascension_tribute_metal, crystal: r.research_lab_ascension_tribute_crystal }) + go(t('research_network_ascend').replace('{rank}', r.research_lab_next_roman), '/api/research/ascend-lab', {}, { sure: true });
  if (r.stellar_forge_unlocked) { const f = k => r['stellar_forge_' + k], c = f('tribute_cost') || {}; h += `<div class="need"><b>${t('stellar_forge_title')} ${f('rank_roman') || ''}</b>${f('campaign_active') ? step(t('stellar_forge_pillar_tribute'), f('tribute_paid')) + step(t('stellar_forge_pillar_manufacturing'), f('manufacturing_done'), `${fmt(f('hull_mass_progress'))} / ${fmt(f('hull_mass_target'))}`) + Object.entries(f('operational_protocols') || {}).map(([k, p]) => step(t('stellar_forge_protocol_' + k), p.done, `${fmt(p.progress)} / ${fmt(p.target)}`)).join('') + step(t('stellar_forge_pillar_cores'), f('forge_cores_done'), `${f('forge_cores_have')} / ${f('forge_cores_required')}`) : ''}</div>` + (!f('campaign_active') ? go(t('stellar_forge_start_campaign'), '/api/shipyard/forge-campaign/start') : (f('tribute_paid') ? '' : costHtml(c) + go(t('stellar_forge_pay_tribute'), '/api/shipyard/forge-tribute', {}, { sure: true })) + go(t('stellar_forge_ascend'), '/api/shipyard/forge-ascend', {}, { sure: true, off: !f('can_ascend') })); }
  return h;
}
// Die Rueckfrage bleibt stehen, auch wenn sich der Raum zwischen den beiden Klicks neu zeichnet
const own = b => [b.dataset.cancel, b.dataset.kind, b.dataset.roomDo, b.dataset.body].join('|'), ask = b => { b.classList.add('sure'); b.textContent = t(b.dataset.cancel ? 'v2_cancel_sure' : 'v2_sure'); };
async function roomDo(b) {
  if ('sure' in b.dataset && !b.classList.contains('sure')) return ask(b); b.disabled = true; const r = await api(b.dataset.roomDo, { ...JSON.parse(b.dataset.body), request_id: rid() }); toast(r.ok ? t('v2_done') : why(r), !r.ok, true); await after(r); if (room) drawRoom();
}
// Datenblatt zu dem, was im Raum gerade gewaehlt ist
function sheet() { if (!room) return; const i = room.item && G.yard[room.key]?.items.find(x => x.key === room.item); Sheet.open(!i ? 'build' : room.key === 'research_lab' ? 'tech' : room.key, i ? i.key : room.key, i ? i.name : bName(room.key)); }
async function act() {
  const { key, item, amt } = room, y = YARD[key], me = room, levels = item && key !== 'research_lab' ? {} : { levels: amt }; if (me.wait) return; me.wait = true; drawRoom();
  const r = await api(item ? y.post : '/api/buildings/upgrade', { ...(item ? { [y.id]: item, amount: amt } : { building_type: key }), ...levels, request_id: rid() }); me.wait = false; if (r.ok && levels.levels) me.amt = 1;
  toast(r.ok ? t('v2_started') : why(r), !r.ok, true); await after(r, key);
}

// ---------- Ziel im System: jede Flottenmission ----------
const MIS = { transport: 'cargo', deploy: 'cargo', collect: '', hold: '', attack: '', spy: '', recycle: '', colonize: 'name', expedition: 'hours' };
function missions(p) { // was der Server am Ziel ueberhaupt kennt; ob es gerade geht, sagt seine Vorschau
  const s = p.slot; if (!s) return []; if (s.position === 16) return ['expedition']; const L = [];
  if (s.is_own_planet) { if (s.planet_id !== G.gs.active_planet_id) L.push('transport', 'deploy', 'collect'); } else if (s.is_ally_planet) L.push('transport', 'hold', 'spy'); else if (s.has_pirate_base) L.push('attack'); else if (s.occupied) L.push('attack', 'spy'); else if (!s.has_asteroid) L.push('colonize');
  if (s.has_asteroid || s.has_debris) L.unshift('recycle'); return L;
}
// Schiffe, die ein Auftrag braucht, stehen vorn und sind schon gewaehlt, wo die Zahl klar ist. Der Rest der Flotte wartet hinter einem Knopf
const CARRY = ['atlas_hauler', 'mule_courier', 'deep_vault_ark'], FIGHT = ['ironclad_frigate', 'falcon_interceptor', 'eclipse_runner', 'planet_breaker'];
const BEST = { attack: [...FIGHT, ...CARRY], spy: ['veil_probe'], recycle: ['harvest_reclaimer'], colonize: ['seed_ark'], transport: CARRY, collect: CARRY, expedition: ['solar_skiff', 'eclipse_runner', ...CARRY, ...FIGHT, 'harvest_reclaimer'] };
const LAST = 'gc_v2_last_' + BOOT.player_id, past = () => { try { return JSON.parse(localStorage.getItem(LAST)) || {}; } catch { return {}; } }, reclaimers = s => Number((s.has_asteroid ? s.asteroid : s.debris)?.recycler_slots_needed) || 1;
function first(mis, s) { // nur, was der Auftrag sicher braucht. Transport, Stationieren und Einsammeln beginnen leer: ein Tipp darf nie die ganze Flotte verlegen. spy: so viele Sonden wie beim letzten Mal; recycle: so viele Recycler, wie das Feld braucht
  const n = k => Number(G.ships[k]) || 0, one = (k, w) => n(k) ? { [k]: Math.min(n(k), w) } : {}; if (mis === 'spy') return one('veil_probe', past().spy?.veil_probe || 1); if (mis === 'recycle') return one('harvest_reclaimer', reclaimers(s)); if (mis === 'colonize') return one('seed_ark', 1); return {};
}
// Laderaum eines Frachters mit allen Boni kennt nur der Server: je Schiffsart einmal je Besuch die gewoehnliche Vorschau, und erst wenn der Spieler Fracht eintraegt
const hold = {}; let weighing = null; const weigh = () => weighing ||= (async () => { for (const k of CARRY) if (G.ships[k] > 0 && !hold[k] && pop?.L) { const r = await api('/api/fleet/preview', { ...order(), ships: { [k]: 1 }, resources: {} }), v = r.data?.preview || r.preview; if (v) hold[k] = Number(v.cargo_total) || 0; } })().finally(() => { weighing = null; });
const paint = (what = 'ship-n') => $$(`#pop [data-${what}]`).forEach(e => { e.value = (what === 'res' ? pop.res[e.dataset.res] : pop.n[e.dataset.shipN]) || ''; });
async function suit() { // Transport: so viele Frachter, wie die eingetragene Fracht braucht, bis der Spieler die Schiffe selbst waehlt
  const me = pop, mine = () => pop === me && pop.mis === 'transport' && !pop.own; if (!mine()) return; if (CARRY.some(k => G.ships[k] > 0 && !hold[k])) { $('#pop .pre').classList.add('wait'); $('#pop [data-send]').disabled = true; await weigh(); if (!mine()) return; }
  readPop(); let need = RES.reduce((a, [k]) => a + (pop.res[k] || 0), 0); pop.n = {}; const L = CARRY.filter(k => G.ships[k] > 0 && hold[k] > 0).sort((a, b) => hold[b] - hold[a]);
  const put = (k, w) => { const n = Math.min(G.ships[k] - (pop.n[k] || 0), w); if (n > 0) { pop.n[k] = (pop.n[k] || 0) + n; need -= n * hold[k]; } }; for (const k of L) { put(k, Math.floor(need / hold[k])); const last = need > 0 && [...L].reverse().find(q => (G.ships[q] - (pop.n[q] || 0)) * hold[q] >= need); if (last) put(last, Math.ceil(need / hold[last])); if (need <= 0) break; } paint();
}
function choose(k) { readPop(); pop.own = k !== 'none' && k !== 'rest' || k === 'rest' && pop.own; pop.n = k === 'fight' ? Object.fromEntries(FIGHT.filter(q => G.ships[q]).map(q => [q, G.ships[q]])) : k === 'last' ? Object.fromEntries(Object.entries(past()[pop.mis] || {}).map(([q, v]) => [q, Math.min(v, G.ships[q] || 0)])) : k === 'rest' ? pop.n : {}; if (k === 'rest') pop.all = true; drawPop(); }
function mission(mis) { readPop(); pop.by[pop.mis] = [pop.n, pop.res, pop.own]; pop.mis = mis; pop.wish = []; [pop.n, pop.res, pop.own] = pop.by[mis] || [first(mis, pop.p.slot), {}, false]; drawPop(); }
let opening = 0; async function openPop(id, mis) {
  const p = sysList().find(q => q.id === id); if (!p) return; if (id === 'eater') return openBoss(); const run = ++opening, at = String(G.at); if (oldShips || !Object.keys(G.ships).length) { oldShips = false; await fleetState(); if (run !== opening || G.view !== 'system' || String(G.at) !== at) return; } const L = missions(p); if (L.includes(mis)) { L.splice(L.indexOf(mis), 1); L.unshift(mis); } pop = { id, p, L, mis: L[0], n: {}, res: {}, speed: 100, hours: 1, name: '', crew: {}, by: {}, wish: [], own: false }; if (L.length) pop.n = first(L[0], p.slot); if (G.preset) { fill(G.preset); G.preset = null; } drawPop(true);
}
const preset = p => ({ ships: p.ships || p.ships_json || {}, mis: p.mission_type, speed: p.speed_percent, res: p.resources || p.resources_json || {} });
function fill(q) { pop.own = true; pop.wish = []; pop.n = Object.fromEntries(Object.entries(q.ships).map(([k, v]) => [k, Math.min(v, G.ships[k] || 0)])); pop.speed = Number(q.speed) || 100; pop.res = { ...q.res }; if (pop.L.includes(q.mis)) pop.mis = q.mis; }
// Bodentruppen fliegen nur beim Angriff auf Spieler mit; Plaetze zaehlt der Server aus der Besatzung der Schiffe
async function crew() {
  const e = $('#pop .crew'), me = pop; if (!e) return; if (!pop.men) { const r = await api('/api/troops/state'); if (!r.ok || pop !== me) return; pop.men = r.data.troops.units.filter(q => q.unlocked || q.amount > 0); } const b = $('#pop .crew'); if (!b || pop.mis !== 'attack') return;
  const own = pop.men.filter(q => q.amount > 0); b.innerHTML = `<h3>${esc(t('fleet_troops_title').replace(/\s*\(.*/, ''))}<span class="berth"></span></h3>` + (own.length ? `<div class="fleet">${own.map(q => { const name = t(q.name_key); return `<label title="${esc(name)}"><button data-all-men="${q.key}" aria-label="${t('v2_max')} ${esc(name)}"><img src="${webp(q.icon)}" alt="">${fmt(q.amount)}</button><input inputmode="numeric" data-troop="${q.key}" data-of="${q.amount}" data-seat="${q.cargo_slots || 1}" value="${pop.crew[q.key] || ''}" placeholder="0" aria-label="${esc(name)}"><small>${esc(name)}</small></label>`; }).join('')}</div>` : `<button class="go alt" data-b="barracks">${esc(t('fleet_troops_train_cta').replace(/\s*→/, ''))}</button>`); seats();
}
const seated = () => $$('#pop [data-troop]').reduce((a, i) => a + Math.min(Number(i.dataset.of), num(i.value)) * Number(i.dataset.seat), 0);
function seats() { const e = $('#pop .berth'); if (!e) return; const n = seated(), top = pop.v?.troop_berths || 0; const text = [t('fleet_troops_berths'), fmt(n), '/', fmt(top)].join(' '); e.textContent = text; e.classList.toggle('bad', n > top); }
const clock = s => { const d = new Date(s * 1000), far = d.toDateString() !== new Date().toDateString(); return d.toLocaleString(lang, { ...(far ? { weekday: 'short' } : {}), hour: '2-digit', minute: '2-digit' }); };
// Schnellziele wie auf der klassischen Flottenseite: eigene Kolonien in jedem System und die Expedition
const near = () => { const L = G.planets.filter(q => q.planet_id !== G.gs.active_planet_id).map(q => [bare(q.coordinates_formatted), q.name]), c = coords(home()); return `<h3>${esc(t('v2_fleet_to'))}</h3><div class="near">${[...L, [`${c[0]}:${c[1]}:16`, t('fleet_mission_expedition')]].map(([a, n]) => `<button data-far="${a}"><b>${esc(n)}</b><small>${a}</small></button>`).join('')}</div>`; };
function drawPop(placeIt) {
  const { p, id, L, mis } = pop, s = p.slot, own = Object.entries(G.ships).filter(([k, n]) => n > 0), e = $('#pop'), kind = MIS[mis], de = s.debris || {}, ast = s.has_asteroid ? s.asteroid : null;
  const sets = (G.sets || []).filter(q => !q.mission_type || L.includes(q.mission_type)).slice(0, 6), info = [s.commander_name, s.coordinates_formatted].filter(Boolean).join(' · '), B = BEST[mis], rank = k => (B ? B.indexOf(k) + 1 : 0) || 99, goods = s.has_debris ? de : ast, y = placeIt ? 0 : e.scrollTop;
  const flags = [[s.inactive, 'v2_inactive', 'ok'], [s.vacation_active, 'v2_vacation', 'bad'], [s.attack_strength === 'too_strong', 'v2_too_strong', 'bad'], [s.attack_strength === 'too_weak', 'v2_too_weak', 'bad']].filter(q => q[0]).map(q => `<b class="${q[2]}">${esc(t(q[1]))}</b>`).join('');
  own.sort((a, b) => rank(a[0]) - rank(b[0])); const only = B?.length === 1 || mis === 'collect', lack = !own.length || only && !own.some(([k]) => B.includes(k)) ? (B || FIGHT)[0] : '', shown = own.filter(([k]) => pop.all || !B || B.includes(k) || pop.n[k] > 0), list = shown.length || only ? shown : own, rest = own.length - list.length, was = past()[mis];
  const quick = [mis === 'attack' && FIGHT.some(k => G.ships[k]) && ['fight', 'v2_all_warships'], !only && was && Object.keys(was).some(k => G.ships[k]) && ['last', 'v2_like_last'], !only && own.length && ['none', 'v2_deselect']].filter(Boolean);
  e.innerHTML = `<button class="x" data-xpop aria-label="×">×</button><h2>${esc(p.name)}</h2><p>${esc(info)}</p>${flags ? `<div class="flags">${flags}</div>` : ''}${goods && mis === 'recycle' ? `<div class="haul"><small>${esc(s.has_debris ? t('v2_debris') : t(ast.name_key || 'asteroid_type_' + ast.asteroid_key, ''))}</small>${costHtml(goods).replace(/ class="no"/g, '')}<small>${esc(t('v2_needs'))}: ${fmt(reclaimers(s))} × ${esc(sName('harvest_reclaimer'))}</small></div>` : ''}${s.is_own_planet && s.planet_id !== G.gs.active_planet_id ? `<div class="acts"><button class="go alt" data-visit="${s.planet_id}">${t('v2_visit')}</button></div>` : ''}${s.planet_id === G.gs.active_planet_id ? near() : ''}`
    + (!L.length ? `<div class="acts"><button class="go" data-v="colony">${t('v2_colony')}</button></div>` : `<div class="mis">${L.map(m => `<button data-mis="${m}" class="${m === mis ? 'on' : ''}">${esc(t('fleet_mission_' + m))}</button>`).join('')}</div>`
    + (own.length && (sets.length || quick.length) ? `<div class="mis sets" aria-label="${esc(t('fleet_presets_title'))}">${quick.map(([k, n]) => `<button data-pick="${k}">${esc(t(n))}</button>`).join('')}${sets.map(q => `<button data-set="${q.id}">${esc(q.name)}</button>`).join('')}</div>` : '')
    + (lack ? `<div class="lack"><img src="${World.thumb('ship', lack)}" alt=""><span>${own.length ? esc(t('v2_needs')) : t('v2_no_ships')}<b>${esc(sName(lack))}</b></span><button class="go alt" data-ship="${lack}">${esc(t('v2_construct'))}</button></div>` : '')
    + (own.length ? `${kind === 'cargo' ? `<div class="load">${RES.map(([k, i]) => `<label title="${esc(t(k, i))}"><img src="/static/img/res/${i}.webp" alt=""><input inputmode="numeric" data-res="${k}" value="${pop.res[k] || ''}" placeholder="0" aria-label="${esc(t(k, i))}"><button data-fill="${k}">${t('v2_max')}</button></label>`).join('')}</div>` : ''}<div class="fleet">${list.map(([k, n]) => `<label title="${esc(sName(k))}"><button data-all="${k}" aria-label="${t('v2_max')} ${esc(sName(k))}"><img src="${CRAFT[k] ? World.thumb('ship', k) : webp(`img/ships/${k}.png`)}" alt="">${fmt(n)}</button><input inputmode="numeric" data-ship-n="${k}" data-of="${n}" value="${pop.n[k] || ''}" placeholder="0" aria-label="${esc(sName(k))}"><small>${esc(sName(k))}</small></label>`).join('')}</div>${rest ? `<button class="more" data-pick="rest">${esc(t('v2_other_ships').replace('{n}', rest))}</button>` : ''}
    ${mis === 'attack' && s.occupied && !s.has_pirate_base ? '<div class="crew"></div>' : ''}
    ${kind === 'name' ? `<input class="line" data-name maxlength="32" value="${esc(pop.name)}" placeholder="${t('v2_colony_name')}" aria-label="${t('v2_colony_name')}">` : ''}
    <div class="pick">${kind === 'hours' ? `<label>${esc(t('fleet_expedition_hours_label'))}<select data-hours>${[1, 2, 3, 4].map(h => `<option value="${h}" ${h === pop.hours ? 'selected' : ''}>${h} h</option>`).join('')}</select></label>` : ''}<label>${t('v2_speed')}<select data-speed>${[100, 90, 80, 70, 60, 50, 40, 30, 20, 10].map(v => `<option value="${v}" ${v === pop.speed ? 'selected' : ''}>${v} %</option>`).join('')}</select></label></div>
    ${mis === 'attack' ? Duel.attack(pop) + '<div class="oath"></div>' : ''}<div class="off"><p class="pre"></p><div class="acts"><button class="go" data-send disabled>${esc(t('fleet_mission_' + mis))}</button><button class="go alt" data-page="fleet" data-url="/fleet?mission=${mis}&target_galaxy=${G.at[0]}&target_system=${G.at[1]}&target_position=${s.position}">${t('v2_more')}</button></div></div><div class="keep"><input class="line" data-preset-name maxlength="40" placeholder="${esc(t('v2_name'))}" aria-label="${esc(t('fleet_preset_save'))}"><button class="go alt" data-keep>${esc(t('fleet_preset_save'))}</button></div>` : ''));
  e.hidden = false; e.scrollTop = y; if (placeIt) { draw(); putPop(id); } preview(); crew(); if (mis === 'attack') { const me = pop; Duel.aim(pop).then(v => { if (v && pop === me && pop.mis === 'attack') { readPop(); drawPop(); putPop(me.id); } }); }
}
function putPop(id) { const e = $('#pop'), w = e.offsetWidth, h = Math.min(e.offsetHeight, innerHeight - 180); if (innerWidth <= 820) { e.style.cssText = `left:10px;right:10px;top:auto;bottom:100px;width:auto`; return under(); } const q = id ? World.screen(id) : { x: innerWidth - 640, y: 200, r: 0 }, right = q.x + q.r + 16 + w < innerWidth; e.style.cssText = `left:${Math.max(10, right ? q.x + q.r + 16 : q.x - q.r - 16 - w)}px;top:${Math.max(66, Math.min(q.y - h / 2, innerHeight - h - 100))}px`; under(); }
addEventListener('resize', () => { if (pop && !$('#pop').hidden) putPop(pop.id || null); });
// Am Handy steht eine Meldung unter dem Kopf des offenen Fensters: Titel und × bleiben frei
function under() { const e = $('#toast'), p = $('#pop'), on = !p.hidden && (innerWidth <= 820 || innerHeight <= 520); e.style.top = on ? Math.round(p.getBoundingClientRect().top + 60) + 'px' : ''; e.style.bottom = on ? 'auto' : ''; }
function closePop() { if (!pop) return; const s = pop.id; pop = null; $('#pop').hidden = true; under(); if (G.view === 'system' && s) draw(); }
const num = v => parseInt(String(v).replace(/\D/g, '')) || 0;
function readPop() { if (!pop?.L) return; $$('#pop [data-ship-n]').forEach(e => { pop.n[e.dataset.shipN] = Math.min(Number(e.dataset.of), num(e.value)); }); $$('#pop [data-troop]').forEach(e => { pop.crew[e.dataset.troop] = Math.min(Number(e.dataset.of), num(e.value)); }); $$('#pop [data-res]').forEach(e => { pop.res[e.dataset.res] = Math.min(Math.floor(have(e.dataset.res)), num(e.value)); }); const s = $('#pop [data-speed]'), h = $('#pop [data-hours]'), n = $('#pop [data-name]'); if (s) pop.speed = Number(s.value); if (h) pop.hours = Number(h.value); if (n) pop.name = n.value; }
const some = o => Object.fromEntries(Object.entries(o).filter(e => e[1] > 0));
const order = () => ({ mission_type: pop.mis, ships: some(pop.n), speed_percent: pop.speed, origin_planet_id: G.gs.active_planet_id, target_galaxy: G.at[0], target_system: G.at[1], target_position: pop.p.slot.position, ...(pop.p.slot.planet_id ? { target_planet_id: pop.p.slot.planet_id } : {}), ...(MIS[pop.mis] === 'cargo' ? { resources: some(pop.res) } : {}), ...(pop.mis === 'attack' ? { ...Duel.order(pop), ...(Object.keys(some(pop.crew)).length ? { troops: some(pop.crew) } : {}) } : {}), ...(pop.mis === 'expedition' ? { expedition_hours: pop.hours } : {}), ...(pop.mis === 'colonize' && pop.name.trim() ? { colony_name: pop.name.trim() } : {}) });
const signs = L => `<div class="signs">${L.filter(q => q[1] !== '' && q[1] != null).map(([k, v, bad]) => `<span class="${bad ? 'bad' : ''}"><small>${esc(k)}</small><b>${esc(v)}</b></span>`).join('')}</div>`;
function load(k) { // Rohstoff einladen, soviel Platz ist; beim Treibstoff bleibt der fuer den Flug uebrig
  const i = $(`#pop [data-res=${k}]`), free = Math.max(0, (pop.v?.cargo_total || 0) - RES.reduce((a, [q]) => a + (q === k ? 0 : pop.res[q] || 0), 0)); i.value = Math.max(0, Math.min(Math.floor(have(k)) - (k === 'fuel_cells' ? Number(pop.v?.fuel_cost) || 0 : 0), free)) || '';
}
function stow() { // alle offenen "Max." der Reihe nach, damit sie sich den Laderaum teilen
  readPop(); const W = pop.wish; pop.wish = []; for (const k of W) pop.res[k] = 0; paint('res'); for (const k of W) { load(k); readPop(); }
}
function want(k) { // "Max.": gerechnet wird erst mit Laderaum und Treibstoff aus der Antwort des Servers
  readPop(); if (!pop.wish.includes(k)) pop.wish.push(k); if (pop.mis === 'transport' && !pop.own) { pop.res[k] = Math.floor(have(k)); paint('res'); const me = pop; return suit().then(() => pop === me && preview()); } if (pop.v && !pop.late) stow(); preview();
}
// Schnellknoepfe: "Auswahl leeren" nur, wenn etwas gewaehlt ist; am Handy zeigt ein Pfeil, dass die Zeile weitergeht
function chips() { const e = $('#pop .sets'), none = $('#pop [data-pick=none]'); if (none) none.hidden = !Object.keys(some(pop.n)).length; if (e) e.classList.toggle('more-right', e.scrollWidth - e.scrollLeft - e.clientWidth > 8); }
document.addEventListener('scroll', e => { if (pop?.L && e.target.matches?.('#pop .sets')) chips(); }, { capture: true, passive: true });
let preT, preN = 0; function preview() {
  clearTimeout(preT); readPop(); chips(); const b = $('#pop [data-send]'), e = $('#pop .pre'), me = pop, run = ++preN; if (!b) return; b.disabled = true; if (!Object.keys(some(pop.n)).length) { pop.v = null; pop.wish = []; pop.late = false; e.className = 'pre'; e.textContent = t('fleet_error_no_ships'); return; } e.classList.add('wait'); pop.late = true;
  preT = setTimeout(async () => { if (pop !== me) return; const o = order(); if (o.resources) for (const k of pop.wish) delete o.resources[k]; const r = await api('/api/fleet/preview', o); if (pop !== me || run !== preN) return; const v = r.data?.preview || r.preview; pop.v = v; pop.late = false; if (v && pop.wish.length) { stow(); return preview(); } { const o = $('#pop .oath'); if (o) o.innerHTML = Duel.honor(v); } if (!v) { e.className = 'pre bad'; e.textContent = why(r); return; } seats(); const full = v.troop_berths != null && seated() > v.troop_berths; e.className = 'pre' + (v.can_send && !full ? '' : ' bad'); b.disabled = !v.can_send || full; const home = v.expedition_total_seconds ? v.departure_at + v.expedition_total_seconds : ['deploy', 'colonize', 'hold'].includes(pop.mis) ? 0 : v.arrival_at + v.duration_seconds, luck = v.expedition_daily?.daily_efficiency_pct;
    const lim = v.attack_limit; if (!full && v.can_send) e.innerHTML = signs([[t('v2_flight'), dur(v.duration_seconds)], [t('fleet_arrival_at'), clock(v.arrival_at)], [t('v2_back_at'), home ? clock(home) : ''], [t('fuel_cells', 'Fuel'), v.fuel_cost != null ? fmt(v.fuel_cost) : ''], [t('v2_cargo'), MIS[pop.mis] === 'cargo' ? `${tight(v.cargo_used)} / ${tight(v.cargo_total)}` : v.cargo_total && !/spy|colonize/.test(pop.mis) ? tight(v.cargo_total) : ''], [t('v2_attacks_24h'), lim ? `${lim.used} / ${lim.max}` : '', lim && lim.remaining < 2], [t('fleet_expedition_daily_efficiency_label'), luck != null && luck < 100 ? luck + ' %' : '', true]]);
    else { const np = v.noob_protection || {}, text = full ? t('fleet_error_not_enough_troop_berths') : why({ reason: v.block_reason || v.mission_block_reason || (v.can_afford_fuel === false ? 'not_enough_fuel' : '') }).replace(/\{(\w+)\}/g, (a, k) => np[k] != null ? fmt(np[k]) : ''); e.innerHTML = esc(text) + (v.can_afford_fuel === false && v.fuel_cost != null ? signs([[t('fuel_cells', 'Fuel'), `${fmt(have('fuel_cells'))} / ${fmt(v.fuel_cost)}`, true]]) : ''); } }, 300);
}
async function keep(b) { // Flug als Vorlage merken, samt Ziel, damit der Sammelstart ihn kennt
  readPop(); const o = order(), box = $('#pop [data-preset-name]'), name = box.value.trim(); if (!name) { toast(t('fleet_error_preset_name_required'), true); return box.focus(); } if (!Object.keys(o.ships).length) return toast(t('v2_no_ships'), true); b.disabled = true;
  const r = await api('/api/fleet/presets', { name, preset_type: { attack: 'raid', spy: 'spy', transport: 'transport', deploy: 'deploy', expedition: 'expedition' }[o.mission_type] || 'custom', mission_type: o.mission_type, ships: o.ships, resources: o.resources || {}, speed_percent: o.speed_percent, target_galaxy: o.target_galaxy, target_system: o.target_system, target_position: o.target_position }); b.disabled = false; toast(r.ok ? t('fleet_preset_saved') : why(r), !r.ok, true); if (r.ok) box.value = '';
}
async function send() { // das Fenster darf waehrenddessen zugehen: Meldung, Bestand und Abgleich haengen nicht daran
  if (!pop?.L || pop.sent) return; if (checking) return toast(t('v2_send_check'), false, true); readPop(); const me = pop, o = order(), b = $('#pop [data-send]'), key = keyOf(SEND, o), old = unsure.get(key), was = fresh(old);
  // Ein Start mit anderer Ladung zum selben Ziel ist noch offen: einmal nachfragen, sonst fliegen am Ende beide
  if (!was && !me.told && [...unsure].some(([k, u]) => u.o && fresh(u) && k.startsWith(SEND + G.gs?.active_planet_id + '{') && u.o.mission_type === o.mission_type && ['target_galaxy', 'target_system', 'target_position'].every(q => u.o[q] === o[q]))) { me.told = true; return toast(t('v2_unsure'), true, true); }
  if (!was) unsure.set(key, { id: rid(), at: Date.now(), o, had: [...flew?.keys() || [], ...mine], from: now() }); const W = unsure.get(key); keepOpen(); sending++; me.sent = b.disabled = true; b.classList.add('busy');
  let r = await api(SEND, { ...o, request_id: W.id }); if (r.ok) mine.add(Number(r.data?.fleet?.id)); if (!r.ok && r.lost) { b.textContent = t('v2_send_check'); toast(t('v2_send_check'), false, true); checking = true; const there = await arrived(W); checking = false; r = there ? { ok: true } : { ok: false, reason: 'v2_send_lost', open: true }; }
  sending--; if (r.ok || !r.open && !was) unsure.delete(key); keepOpen();
  me.sent = false; b.classList.remove('busy'); b.textContent = t('fleet_mission_' + o.mission_type); if (!r.ok) { toast(why(r), true, true); if (pop === me) preview(); if (r.at) resys(); return; }
  try { localStorage.setItem(LAST, JSON.stringify({ ...past(), [o.mission_type]: o.ships })); } catch { /* nur Komfort */ } toast(t(r.replayed ? 'v2_sent_before' : 'v2_sent'), false, true); if (pop === me) closePop(); G.ships = {}; await fleetState(); G.busy = false; await refresh(true);
}
// Die Antwort auf den Start ging verloren: wir sehen nach, ob die Flotte fliegt. Ist sie nicht zu sehen, bleibt der Start offen: die Anfrage kann noch unterwegs sein. late() meldet sie, sobald sie auftaucht
let checking = false, sending = 0; const mine = new Set(), looks = ({ o, had, from }) => {
  const to = `${o.target_galaxy}:${o.target_system}:${o.target_position}`, old = new Set(had); return m => !old.has(m.movement_id) && !mine.has(m.movement_id) && m.mission === o.mission_type && bare(m.target_coords) === to && Number(m.departure_at) >= from - 10 && (m.ships_breakdown || []).every(s => Number(s.count) === o.ships[s.ship_key || s.key]);
};
function late(L) { if (sending) return; for (const [k, W] of unsure) { const m = W.o && L.find(looks(W)); if (!m) continue; mine.add(m.movement_id); unsure.delete(k); keepOpen(); toast(t('v2_sent'), false, true); if (pop?.L && !pop.sent) { readPop(); if (keyOf(SEND, order()) === k) closePop(); } } }
async function arrived(W) {
  const same = looks(W); for (let n = 0, no = 0; no < 2; n++) { await new Promise(f => setTimeout(f, Math.min(10000, 2000 + n * 1000))); const r = await api('/api/game-state?slim=1'), L = r.active_fleets?.items; if (!r.ok || !L) continue; const m = L.find(same); take(r); if (m) { mine.add(m.movement_id); return true; } no++; }
  return false;
}
// Das gezeigte System neu holen: nach einer langen Pause, nach einer eigenen Landung dort oder wenn ein Ziel nicht mehr da ist
let sysT; function resys() { clearTimeout(sysT); sysT = setTimeout(async () => {
  if (!G.at || G.view !== 'system' || moving) return; const at = String(G.at), run = trip; if (!await loadSys(...G.at, () => run === trip && String(G.at) === at && G.view === 'system')) return;
  if (pop?.L) { const p = sysList().find(q => q.id === pop.id), L = p ? missions(p) : []; if (!p || pop.mis && !L.includes(pop.mis)) closePop(); /* nie unter dem Finger zu einem anderen Auftrag werden */ else { readPop(); pop.p = p; if ([...L].sort().join() !== [...pop.L].sort().join()) { pop.L = L; drawPop(); } } } draw();
}, 60); }
// eigene Flotte unterwegs. Umkehren dauert so lange, wie sie schon fliegt; wer am Ziel wartet, braucht den ganzen Weg
const homeward = (m, j) => ['deploy', 'colonize', 'hold'].includes(m.mission) ? '' : m.status === 'holding' ? clock(j.end + (Number(m.flight_seconds) || 0)) : m.mission === 'expedition' ? '' : clock(j.end + (Number(m.flight_seconds) || j.total));
function turn(b) { // erster Druck nennt die Rueckkehr, der zweite ruft zurueck
  const m = jobs().find(q => q.id === pop?.fly)?.m; if (!m) return; const T = now(), way = Number(m.flight_seconds) || 1; b.dataset.recall = b.dataset.turn; delete b.dataset.turn; b.classList.add('sure'); pop.turned = Date.now(); b.textContent = t('v2_recall_sure').replace('{time}', clock(T + (m.status === 'holding' ? way : Math.max(1, Math.min(way, T - m.departure_at)))));
}
function openFly(id) {
  const j = jobs().find(q => q.id === id); if (!j) return; const m = j.m, c = m.loaded_resources || {}, e = $('#pop'); pop = { fly: id };
  e.innerHTML = `<button class="x" data-xpop aria-label="×">×</button><h2>${esc(t('fleet_mission_' + m.mission))}</h2><p>${esc(m.origin_name)} ${esc(m.origin_coords)} → ${esc(m.target_name)} ${esc(m.target_coords)}</p><div class="fleet">${(m.ships_breakdown || []).map(s => { const k = s.ship_key || s.key; return `<label title="${esc(sName(k))}"><img src="${CRAFT[k] ? World.thumb('ship', k) : webp(`img/ships/${k}.png`)}" alt="${esc(sName(k))}">${fmt(s.count)}</label>`; }).join('')}</div>${RES.some(([k]) => c[k] > 0) ? costHtml(c).replace(/ class="no"/g, '') : ''}
    <div class="prog" data-prog="${j.id}"><i></i><span>${t(j.back ? 'v2_returning' : m.status === 'holding' ? 'fleet_mission_hold' : 'v2_flight')}</span><b></b></div>${signs([[t('fleet_arrival_at'), !j.back && m.status !== 'holding' ? clock(j.end) : ''], [t('v2_back_at'), j.back ? clock(j.end) : homeward(m, j)]])}<div class="acts"><button class="go alt" data-to="${esc(j.back ? m.origin_coords : m.target_coords)}">${t('v2_system')}</button>${m.can_recall ? `<button class="go" data-turn="${m.movement_id}">${t('v2_recall')}</button>` : ''}</div>`; e.hidden = false; putPop(null); tick();
}
// ---------- Bericht als Karte ----------
const sum = o => Object.values(o || {}).reduce((a, v) => a + Number(v || 0), 0), bill = o => sum({ a: o?.metal, b: o?.crystal, c: o?.fuel_cells }) > 0 ? costHtml(o).replace(/ class="no"/g, '') : '';
function letter({ m, d, more, subject }) {
  const at = bare(d.target_coords || m.target_coords), where = `${m.target_name && bare(m.target_name) !== at ? m.target_name + ' ' : ''}[${at}]`, row = (k, v, bad) => [t(k), v, bad]; let head = '', cls = '', rows = [], goods = null, label = '', next = '';
  if (m.mission === 'attack') { const w = d.winner; head = t(w === 'attacker' ? 'v2_victory' : w === 'defender' ? 'v2_defeat' : 'v2_war_draw'); cls = w === 'attacker' ? 'ok' : 'bad'; rows = [row('v2_own_losses', `${tight(sum(d.attacker_losses))} / ${tight(sum(d.attacking_ships))}`, sum(d.attacker_losses) > 0), row('v2_enemy_losses', `${tight(sum(d.defender_losses))} / ${tight(sum(d.defending_ships) + sum(d.defending_defense))}`)]; goods = d.loot; label = 'v2_loot'; if (sum({ a: d.debris?.metal, b: d.debris?.crystal }) > 0) next = ['recycle', 'v2_send_recyclers']; }
  else if (m.mission === 'spy' && d.resources) { head = t('fleet_mission_spy'); const T = d.intel_tiers || {}; rows = [row('v2_ships', T.fleet === false ? '?' : tight(sum(d.ships))), row('v2_defenses', T.defense === false ? '?' : tight(d.defense?.total_units ?? sum(d.defense?.units)))]; goods = d.resources; next = ['attack', 'v2_attack']; }
  else if (m.mission === 'expedition') { head = t('fleet_mission_expedition'); goods = d.rewards; label = 'v2_loot'; if (d.losses_total) { cls = 'bad'; rows.push(row('v2_own_losses', tight(d.losses_total), true)); } if (d.salvaged_total) rows.push(row('v2_ships', '+' + tight(d.salvaged_total))); for (const b of d.lootboxes || []) rows.push([b.label || b.name || '', '+' + (b.amount || 1)]); if (!rows.length && !bill(goods)) rows.push(row('v2_loot', '0')); }
  else if (m.mission === 'colonize') { head = subject || t('fleet_mission_colonize'); cls = d.reason || d.fail_reason || d.success === false ? 'bad' : 'ok'; }
  else { head = t('fleet_mission_' + m.mission); goods = d.collected || d.resources; }
  return `<button class="x" data-news="x" aria-label="×">×</button><h2 class="${cls}">${esc(head)}</h2><p>${esc(where)}</p>${label && bill(goods) ? `<small>${esc(t(label))}</small>` : ''}${bill(goods)}${rows.length ? signs(rows.filter(q => q[0])) : ''}${more > 0 ? `<p>${esc(t('v2_reports_more').replace('{n}', more))}</p>` : ''}<div class="acts"><button class="go" data-news="read">${esc(t('v2_report'))}</button>${next ? `<button class="go alt" data-news="${next[0]}">${esc(t(next[1]))}</button>` : ''}</div>`;
}
let card = null; function showNews() { // wartet, bis das Bild frei ist: nie ueber einem Fenster, einem Raum oder im Film
  if (!news.length && !card && !landed.length) return; if (!card) { card = document.createElement('div'); card.id = 'news'; card.setAttribute('role', 'status'); card.hidden = true; document.body.append(card); }
  const calm = G.view !== 'hall' && !room && !pop && !boss && !Pages.on && !Decks.on && $('#menu').hidden && !document.body.matches('.film,.ride,.wait'); if (calm && !asking && !news.length && landed.length && Date.now() >= again) letters().then(showNews); const q = news[0], free = calm && !!q; if (free && card.item !== q) { card.item = q; card.innerHTML = letter(q); if (!$('#toast').classList.contains('bad')) $('#toast').className = ''; } if (card.hidden === free) card.hidden = !free;
}
async function openNews(k) {
  const q = news.shift(); card.hidden = true; card.item = null; if (!q || k === 'x') return showNews(); if (k === 'read') { await Decks.open('messages', POST[q.m.mission] ? { tab: POST[q.m.mission] } : {}); return Decks.pick('m' + q.id); } const c = bare(q.d.target_coords || q.m.target_coords).split(':').map(Number); aimAtTarget(c[0], c[1], c[2], k);
}
const inside = (g, s, p = 1) => g >= 1 && g <= (G.max?.galaxy_max || Infinity) && s >= 1 && s <= (G.max?.system_max || 499) && p >= 1 && p <= 16;
function jump(text) { // "51" = System hier, "3:51" = System, "3:51:9" = Ziel
  const m = text.match(/\d+/g)?.map(Number); if (!m) return; const [g, s, p] = m.length > 1 ? m : [G.at?.[0] || coords(home())[0], m[0]]; if (!inside(g, s, p)) { toast(t('fleet_error_invalid_target'), true, true); draw(); } else if (p) aimAtTarget(g, s, p); else goSys(g, s);
}
async function aimAtTarget(g, s, pos, mis) { // Sternenkarte dorthin, dann das Flottenfenster auf dem Ziel
  await goSys(g, s); for (let i = 0; i < 40 && World.moving; i++) await new Promise(f => setTimeout(f, 80)); const id = pos === 16 ? 'rift' : 'p' + pos; if (!pop && G.view === 'system' && G.at?.[0] === g && G.at[1] === s && sysList().some(q => q.id === id)) openPop(id, mis);
}
const openAir = id => id.startsWith('foe') ? Hud.show() : id.startsWith('zug') ? Decks.open('fleet', { tab: 'fly' }) : openFly(id);
async function recall(id) { const me = pop, r = await api('/api/fleet/recall', { movement_id: Number(id), request_id: rid() }); toast(r.ok ? t('fleet_recall_success') : why(r), !r.ok, true); if (pop === me) closePop(); G.busy = false; await refresh(true); }
const STOP = { build: '/api/buildings/cancel', tech: '/api/research/cancel', orbital_shipyard: '/api/shipyard/queue/cancel', defense_factory: '/api/defense/cancel', barracks: '/api/troops/cancel' };
async function cancel(b) { // zweiter Druck bestaetigt
  if (!b.classList.contains('sure')) return ask(b); b.disabled = true; const r = await api(STOP[b.dataset.kind], { job_id: Number(b.dataset.cancel), planet_id: G.gs.active_planet_id, request_id: rid() });
  toast(r.ok ? t('v2_cancelled') : why(r), !r.ok, true); await after(r, b.dataset.kind);
}

// ---------- Titan ----------
let boss = null;
const besieged = () => { const [g, s] = coords(home()), k = (G.foes || []).find(e => e.galaxy === g && e.system === s)?.boss_key; if (k && !Mesh.has(k)) needTitan(k).then(ok => ok && draw()); return k && Mesh.has(k) ? k : null; };
// Besiegte Titanen bleiben in der Antwort, bis die Beute abgeholt ist: sie zaehlen nicht mehr als Gegner
const told = new Set(), alive = e => e.event.status === 'active' && e.event.current_hp > 0;
function foes(r) { const L = r.events || []; G.foes = L.filter(alive).map(e => e.event); G.won = L.filter(e => !alive(e) && e.player?.can_claim).map(e => e.event); return L; }
async function loadFoes() { const r = await api('/api/world-boss'); if (!r.ok) return; foes(r); const w = G.won.find(v => !told.has(v.id)); if (w && !boss) { told.add(w.id); toast(beaten(w)); } draw(); }
const beaten = v => `${t(v.name_key)}: ${t('wb_status_defeated')} · ${t('wb_claim')}`;
async function loadBoss() { const r = await api('/api/world-boss'); if (!r.ok) return undefined; return foes(r).find(e => alive(e) && G.at && e.event.galaxy === G.at[0] && e.event.system === G.at[1]) || null; }
async function bossGone(b, slain) { // Titan ist fort: Todesszene, Karte auffrischen, Beute zeigen
  b.wait = true; $('#boss').hidden = true; const w = (G.won || []).find(v => v.id === b.e.event.id); if (w) told.add(w.id); toast(w ? beaten(w) : t('v2_done'));
  if (slain && World.slay()) await new Promise(f => setTimeout(f, 4600)); if (G.at) await loadSys(...G.at); if (boss !== b) return draw(); closeBoss(); if (w) await Decks.open('world_boss', { focus: 'e' + w.id });
}
async function openBoss() { closePop(); const e = await loadBoss(); if (!e) return toast(t('v2_failed'), true); boss = { e, t: now() }; document.body.classList.add('in'); World.fight(true, (e.player.formation || []).map(f => f.ship_key).filter(k => CRAFT[k]).slice(0, 5)); drawBoss(); }
function closeBoss() { boss = null; World.fight(false); $('#boss').hidden = true; document.body.classList.remove('in'); draw(); }
function drawBoss() {
  const { event: v, player: p } = boss.e, m = p.attack_meta || {}, wait = Math.max(0, (m.cooldown_until || 0) - now()), c = p.catch || {}, hp = v.current_hp / v.max_hp * 100, off = boss.wait || !p.can_attack && !wait || wait > 0;
  const h = `<button class="back" data-boss-close aria-label="×">×</button><div class="hp"><h2>${esc(t(v.name_key))}</h2><div><i style="width:${hp}%"></i></div><p>${fmt(v.current_hp)} / ${fmt(v.max_hp)} · ${dur(v.ends_at - now())}</p></div>
  <div class="war"><div class="fleet">${(p.formation || []).map(f => `<label title="${esc(sName(f.ship_key))}"><img src="${CRAFT[f.ship_key] ? World.thumb('ship', f.ship_key) : webp(`img/ships/${f.ship_key}.png`)}" alt="${esc(sName(f.ship_key))}">${fmt(f.count)}</label>`).join('')}</div>
  <p class="pre">${wait ? `${t('wb_attack_cooldown')} ${dur(wait)}` : p.can_attack ? `${t('v2_waves')} ${m.waves ?? 0} / ${m.max_waves ?? '-'}` : esc(why({ reason: p.attack_block_reason }))}${p.contribution?.damage ? ` · ${t('v2_damage')} ${fmt(p.contribution.damage)}` : ''}</p>
  <div class="acts"><button class="go" data-hit="1" ${off ? 'disabled' : ''}>${t('v2_attack')}</button><button class="go" data-hit="5" title="${esc(t('wb_attack_x5_hint'))}" ${off ? 'disabled' : ''}>×5</button><button class="go alt" data-auto="${p.auto_attack_enabled ? 0 : 1}">${t(p.auto_attack_enabled ? 'v2_auto_off' : 'v2_auto_on')}</button>${c.can_attempt ? `<button class="go alt" data-tame title="${esc(t('wb_catch_hint'))}">${t('wb_catch_attempt')}</button>` : ''}<button class="go alt" data-page="world_boss">${t('v2_more')}</button></div></div>`;
  const e = $('#boss'); World.rage((35 - hp) / 25); if (e.dataset.h !== h) { e.innerHTML = h; e.dataset.h = h; } e.hidden = false;
}
async function bossDo(path, body, hit) {
  if (!boss || boss.wait) return; boss.wait = true; drawBoss(); const old = boss.e.event.current_hp, r = await api('/api/world-boss/' + path, { event_id: boss.e.event.id, request_id: rid(), ...body }); if (!boss) return; boss.wait = false; if (!r.ok) toast(why(r), true);
  if (r.ok && hit) World.shoot(); const e = await loadBoss(); if (!boss) return; if (e === null) return bossGone(boss, r.ok && hit); if (!e) return drawBoss(); boss.e = e; drawBoss(); const d = old - e.event.current_hp; if (r.ok && hit && d > 0) { const n = document.createElement('div'); n.className = 'dmg'; n.textContent = '-' + fmt(d); n.style.cssText = 'left:calc(50% - 90px);top:42%'; document.body.append(n); setTimeout(() => n.remove(), 1200); }
}

// ---------- Raeume ----------
const NATIVE = { overview: () => go('colony'), galaxy: () => go('system'), bld_resources: () => openRoom('metal_mine'), bld_research: () => openRoom('research_lab'), bld_military: () => openRoom('barracks'), bld_infra: () => openRoom('nanofactory'), research: () => openRoom('research_lab'), shipyard: () => openRoom('orbital_shipyard'), defense: () => openRoom('defense_factory') };
async function openPage(key, url) { // Raum vor Fenster; aus einem Gebaeude heraus fuehrt derselbe Knopf zur vollen Seite
  const inside = !!room; Pages.menu(false); if (!url && NATIVE[key] && !inside) return NATIVE[key](); if (url || !Decks.has(key)) return Pages.open(key, url); await Decks.open(key);
}
let was = 'colony';
Ride.init({ api, t, esc, fmt, toast, why, volume: BOOT.alarm, busy: v => { $('#load').classList.toggle('soft', v); document.body.classList.toggle('wait', v); }, took: r => refresh(true) });
Decks.init({ titans: !!BOOT.titans, war: d => filmed(d) ? () => watch(d) : null, api, t, esc, fmt, dur, now, toast, why, rid, have: k => Math.floor(have(k)), cost: (c, k) => costHtml(c, k), planet: () => G.gs.active_planet_id, me: () => Number(BOOT.player_id), view: () => G.view, name: k => BOOT.pages.list.find(p => p.key === k)?.name || '', place: u => BOOT.pages.list.find(p => p.url.split('?')[0] === u)?.name || '',
  csrf: BOOT.csrf, gs: () => G.gs || {}, rows: () => G.rows, at: () => G.at || coords(home()), land: () => landOf(home()), building: k => jobs().find(j => j.kind === 'build' && j.key === k && j.active)?.end || 0,
  room: openRoom, visit: toPlanet, go, boss: openBoss, async load(p) { // Vorlage mit Ziel fuehrt direkt dorthin, sonst waehlt man das Ziel selbst
    G.preset = preset(p); if (!(p.target_galaxy && p.target_system && p.target_position)) { await go('system'); return toast(t('v2_pick_target')); }
    await aimAtTarget(p.target_galaxy, p.target_system, p.target_position); }, sys(c) { const q = coords({ coordinates_formatted: c }); return goSys(q[0], q[1]); }, classic: (k, u) => Pages.open(k, u), route(p) { const k = BOOT.pages.list.find(q => q.url.split('?')[0].slice(1) === p)?.key; if (k) openPage(k); },
  learn: x => Object.assign(BOOT.text, x), busy: v => document.body.classList.toggle('wait', v), defense: () => G.yard.defense_factory?.items || [],
  enter() { closePop(); if (room) { room = null; $('#room').className = ''; } if (boss) closeBoss(); document.body.classList.remove('in'); if (G.view !== 'hall') was = G.view; G.view = 'hall'; document.body.dataset.v = 'hall'; World.unlabel(() => true); $('#labels').innerHTML = ''; tagKey = ''; $('#hop').hidden = true; drawJobs(jobs()); loadYard('defense_factory'); },
  leave() { G.view = was; draw(); if (G.gs.initiation?.active) refresh(true); }, async took(r) { if (r?.state) take(r.state); G.busy = false; await full(); draw(); },
  async upload(url, f) { const b = new FormData(); for (const k in f) if (f[k] != null) b.append(k, f[k]); const r = await fetch(url, { method: 'POST', body: b, credentials: 'same-origin', headers: { Accept: 'application/json', 'X-CSRF-Token': BOOT.csrf, 'X-Requested-With': 'XMLHttpRequest' } }).catch(() => null); return r ? r.json().catch(() => ({ ok: false })) : { ok: false, reason: 'v2_offline' }; } });

// ---------- Eingaben ----------
let toastT, toastAt = 0; const later = []; function toast(m, bad, mine) { // mehrere Meldungen kommen nacheinander; nur die Antwort auf den eigenen Klick kommt sofort
  const free = toastAt + 1900 - Date.now(); if (free > 0 && !mine) { if (later.length < 4 && !later.some(q => q[0] === m)) { later.push([m, bad]); if (later.length === 1) setTimeout(function next() { const q = later.shift(); if (!q) return; toastAt = 0; toast(...q); if (later.length) setTimeout(next, 1950); }, free); } return; } toastAt = Date.now(); under(); const e = $('#toast'); e.innerHTML = `<h2>${esc(m)}</h2>`; e.className = 'on' + (bad ? ' bad' : ''); clearTimeout(toastT); toastT = setTimeout(() => { e.className = ''; }, 3200); }
document.addEventListener('click', ev => {
  const e = ev.target.closest('button'); if (!e) return; const d = e.dataset;
  if ('menu' in d) Pages.menu(); else if (d.page) openPage(d.page, d.url); else if ('pageClose' in d) Pages.close(); else if ('bossClose' in d) closeBoss(); else if (d.hit) bossDo('attack', { auto_select: true, hit_mult: Number(d.hit) }, true); else if (d.auto) bossDo('auto-attack', { enabled: d.auto === '1', auto_select: true }); else if ('tame' in d) bossDo('catch', {});
  else if (d.need) toNeed(d.need); else if (d.roomDo) roomDo(e); else if (d.cancel) cancel(e); else if (d.far) { const c = d.far.split(':').map(Number); aimAtTarget(c[0], c[1], c[2]); } else if (d.news) openNews(d.news); else if (d.turn) turn(e); else if (d.recall) { if (!(Date.now() - pop?.turned < 500)) recall(d.recall); } else if (d.to) { const c = coords({ coordinates_formatted: d.to }); goSys(c[0], c[1]); } else if (d.mis) { if (pop?.L && d.mis !== pop.mis) mission(d.mis); } else if (d.pick) { if (pop?.L) choose(d.pick); } else if (d.set) { const q = G.sets.find(q => String(q.id) === d.set); if (q) { fill(preset(q)); drawPop(); } } else if (d.allMen) { const i = $(`#pop [data-troop=${d.allMen}]`), free = Math.max(0, (pop.v?.troop_berths || 0) - seated() + num(i.value) * i.dataset.seat), top = Math.min(i.dataset.of, Math.floor(free / i.dataset.seat)); i.value = num(i.value) === top ? '' : top || ''; preview(); } else if (d.all) { const i = $(`[data-ship-n=${d.all}]`); i.value = i.value === i.dataset.of ? '' : i.dataset.of; pop.own = true; preview(); } else if (d.fill) { if (pop?.L) want(d.fill); }
  else if (d.v) go(d.v); else if (d.w) toPlanet(d.w); else if (d.hop) { if (!G.at) return; const [g, s] = G.at; goSys(g, Math.max(1, s + Number(d.hop))); } else if ('close' in d) closeRoom(); else if ('xpop' in d) closePop(); else if (d.job) $('#jobs').list.find(j => j.id === d.job)?.open();
  else if (d.visit) toPlanet(d.visit); else if ('send' in d) send(); else if ('keep' in d) keep(e); else if ('do' in d) act(); else if ('duelOpen' in d) { Sheet.close(); Duel.on ? Duel.close() : Duel.open(); } else if (pop && Duel.pick(pop, d)) { const y = $('#pop').scrollTop; readPop(); drawPop(); $('#pop').scrollTop = y; } else if ('sheet' in d) { Duel.close(); Sheet.on ? Sheet.close() : sheet(); } else if ('item' in d) { room.item = d.item || null; room.amt = 1; if (G.view === 'orbit') aim(); drawRoom(); if (Sheet.on) sheet(); } else if (d.max) { room.amt = Math.max(1, Number(d.max)); drawRoom(); } else if (d.more) { room.amt = Math.max(1, room.amt + Number(d.more)); drawRoom(); $(`#room [data-more="${d.more}"]:not(:disabled)`)?.focus(); }
  else if (d.air) openAir(d.air); else if (d.b) openRoom(d.b); else if (d.ship) openRoom('orbital_shipyard', d.ship); else if (d.p) openPop(d.p);
});
document.addEventListener('input', e => { if (e.target.matches('.amt input')) { room.amt = Math.max(1, parseInt(e.target.value.replace(/\D/g, '')) || 1); const asked = room.amt; let v = e.target.value; drawRoom(); if (room.amt < asked) v = String(room.amt); /* mehr Stufen, als jetzt gehen */ const i = $('.amt input'); i.value = v; i.focus(); i.setSelectionRange(v.length, v.length); } else if (e.target.closest('#pop') && !('presetName' in e.target.dataset)) { const q = e.target.dataset; if (q.shipN) pop.own = true; if (q.res) { pop.wish = pop.wish.filter(k => k !== q.res); const me = pop; suit().then(() => pop === me && preview()); return; } preview(); } });
$('#coord').addEventListener('change', e => { e.target.blur(); jump(e.target.value); });
$('#coord').inputMode = 'decimal'; // die reine Zifferntastatur des iPhones hat weder Doppelpunkt noch Komma
addEventListener('keydown', e => { if (e.key !== 'Escape') return; if (Pages.on) Pages.close(); else if ($('#menu').hidden && Decks.on) Decks.back(); else if (!$('#menu').hidden) Pages.menu(false); else if (Duel.on) Duel.close(); else if (Sheet.on) Sheet.close(); else if (room) closeRoom(); else if (boss) closeBoss(); else closePop(); });

// ---------- Start ----------
async function start() {
  const gl = document.createElement('canvas'), stop = m => { $('#load').innerHTML = `<b>Genesis Colonies</b><span>${esc(m)}</span><div class="acts"><a class="go" href="">${esc(t('v2_reload'))}</a><a href="/overview?classic=1">${esc(t('v2_classic'))}</a></div>`; };
  if (!window.THREE || !(gl.getContext('webgl2') || gl.getContext('webgl'))) return stop(t('v2_no_3d'));
  World.init($('#world'), { drop: Decks.drop, lost: () => { $('#load').classList.remove('off'); stop(t('v2_no_3d')); }, pick(p) { if (G.view === 'hall') return Decks.pick(p?.t === 'h' ? p.k : null); if (!p) return closePop(); if (p.t === 'p') openPop(p.k); else if (p.t === 'b') openRoom(p.k); else if (p.t === 'ship') openRoom('orbital_shipyard', p.k); else if (p.t === 'air') openAir(p.k); else if (p.t === 'dig') Dig.open(p.k); else if (p.t === 'titan') Decks.open('world_boss'); }, hover(p) { $$('#labels .hov').forEach(e => e.classList.remove('hov')); if (p) $(`#labels [data-${p.t}="${p.k}"]`)?.classList.add('hov'); }, move: () => { if (pop) closePop(); } });
  const ok = await Promise.all([full(), planets(), World.prime(), ...Object.values(window.GC_V2_MESHES || {}).map(Mesh.load)]); if (!ok[0] || !G.planets.length) return stop(t('v2_failed'));
  Pages.init({ ...BOOT.pages, esc, t, unread: () => Number(G.gs.unread_messages_count) || 0, async closed() { G.yard = {}; G.q = {}; G.ships = {}; const was = G.gs.active_planet_id; await Promise.all([planets(), fleetState()]); if (G.at) await loadSys(...G.at); G.busy = false; await queues(true); await refresh(true); if (Decks.on) Decks.reload(); if (G.gs.active_planet_id !== was && G.view !== 'hall') { G.sys = null; G.at = null; if (G.view === 'system') G.view = 'colony'; draw(); } } });
  Duel.init({ t, esc, fmt, dur, api, why, toast, now, flags: BOOT.duel, planet: () => G.gs.active_planet_id });
  Sheet.init({ t, esc, fmt, dur, api, cost: costHtml, name: k => k ? BOOT.text[k] || G.yard.research_lab?.items.find(i => i.key === k)?.name || '' : '', img: (type, key, icon) => type === 'ship' && CRAFT[key] ? World.thumb('ship', key) : Gear.shot(webp(icon)), stamp: () => `${G.gs.active_planet_id}:${room ? level(room.key) : 0}`, go: (type, key) => openRoom(type === 'ship' ? 'orbital_shipyard' : 'defense_factory', key).then(sheet) });
  Dig.init({ t, esc, fmt, now, toast, name: bName, room: openRoom, data: digData });
  Hud.init({ goal(I) { const p = String(I.route || '').split('?')[0].slice(1), k = I.highlight; if (PLACE[k]) openRoom(k); else if (p === 'research') openRoom('research_lab', k); else if (p === 'fleet') go('system').then(() => { if (I.hint_key) toast(t(I.hint_key)); }); else { const q = BOOT.pages.list.find(q => q.url.split('?')[0].slice(1) === p)?.key; if (q) openPage(q); } }, strike: q => { if (!War.on && q.at > now() - QUIET) World.strike(); }, api, why, dur, time: () => G.gs.timekeeper || {}, async boosted(tk) { if (tk) G.gs.timekeeper = tk; G.busy = false; await refresh(true); }, t, esc, fmt, now, toast, me: BOOT.player_id, volume: BOOT.alarm, building: bName, hall: () => G.view === 'hall', planet: () => G.gs.active_planet_id, world: id => G.planets.find(p => p.planet_id === id), page: openPage, name: k => BOOT.pages.list.find(p => p.key === k)?.name || '', redraw: draw, refresh: () => refresh(true),
    free(k) { if (k === 'tech') return openRoom('research_lab'); const L = Object.values(G.rows).filter(r => PLACE[r.key]); openRoom((L.filter(buildable).sort((a, b) => level(a.key) - level(b.key))[0] || G.rows.command_center || L[0]).key); } });
  seat(); addEventListener('resize', seat); draw(); queues(true).then(draw); await World.ready(); setTimeout(() => World.warm([...new Set(G.planets.map(landOf))]), 2500); $('#load').classList.add('off'); { const [h, tab] = location.hash.slice(1).split('/'); if (h) { history.replaceState(null, '', location.pathname); if (Decks.has(h)) Decks.open(h, tab && { tab }); else if (NATIVE[h]) NATIVE[h](); } } $('#labels').addEventListener('pointerover', e => { const b = e.target.closest('button'), d = b?.dataset; World.hover(b ? { t: d.air ? 'air' : d.b ? 'b' : d.p ? 'p' : G.view === 'hall' ? 'h' : 'ship', k: d.air || d.b || d.p || d.ship || d.h } : null); });
  loadFoes(); setInterval(() => { if (document.visibilityState === 'visible') loadFoes(); }, 300000); setInterval(tick, 500); poll(); document.addEventListener('focusout', () => setTimeout(() => { if (!document.activeElement?.matches('input,select,textarea')) scrollTo(0, 0); }, 80)); let gone = 0; document.addEventListener('visibilitychange', () => { if (away()) { gone = Date.now(); return; } backHere(); if (gone && Date.now() - gone > 60000) resys(); queues(true).then(() => refresh(true)); });
}
start();
{ const m = (window.GC_V2_FLASH || []).pop(); if (m) setTimeout(() => toast(new DOMParser().parseFromString(m[1], 'text/html').body.textContent, m[0] === 'error'), 1800); }
})();
