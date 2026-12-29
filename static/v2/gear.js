// GC-V2-WORLD-001: jedes flache Bild der Hallen hat ein Modell. Pakete werden erst geladen, wenn ein Raum sie zeigt.
const Gear = (() => {
  // Bilddatei -> Modell; in Klammern der Ordner unter static/img
  const MAP = {
    research: { panzerungstechnik: 'armor_tech', bauoptimierung: 'buildtime_tech', 'crytite-synthese': 'crystal_tech', drohnenoptimierung: 'drone_tech', energieeffizienz: 'energy_tech', 'kryo-antriebstechnik': 'engine_tech', brennzellenoptimierung: 'fuel_efficiency', 'hyperraum-navigation': 'navigation_tech', metallveredelung: 'mining_tech', energietechnik: 'energy_tech', bergbautechnik: 'mining_tech', schildtechnologie: 'shield_tech', lagertechnik: 'storage_tech', waffenentwicklung: 'weapon_tech' },
    defense: 0, troops: 0, collectibles: 0,
    evo: { dna: 'planet_dna', planetary: 'planet_level', trait: 'traits', specialization: 'specialization', policy: 'policies', planet_research_institute: 'planet_research', ascension_monument: 'ascension' },
    lootboxes: { Basic_Container: 'basic_container', Generic_Supply_Container: 'supply_container', Rare_Container: 'rare_container', Epic_Container: 'epic_container', Event_Container: 'event_container', Birthday_Gift_Container: 'birthday_container', Relic_Container: 'relic_container', Military_Cache: 'military_cache', Research_Cache: 'research_cache', Wreckage_Container: 'wreckage_container' },
    res: { Ferronit: 'ferronit', Crytite: 'crytite', Brennzellen: 'fuel_cell', Energie: 'energy' }, bosses: { _placeholder: '!ancient_leviathan', ancient_leviathan: '!ancient_leviathan', planet_eater: '!planet_eater', rogue_ai_nexus: '!rogue_ai_nexus', void_titan: '!void_titan' },
    pass: { stan_container: 'basic_container' },
    shop: { rare: 'rare_container', booster: 'build_boost', pass: 'season_pass', commander: 'premium', time_s: 'timekeeper', time_m: 'timekeeper', time_l: 'timekeeper' },
    badges: { architect: 'badge_architect', builder: 'badge_builder', commander: 'badge_commander', default: 'badge_commander', legend: 'badge_legend', community: 'badge_galaxy', genesis: 'badge_galaxy', galactic_legend: 'badge_galactic_legend', founder: 'badge_founder', researcher: 'badge_scientist', scientist: 'badge_scientist', bughunter: 'badge_bughunter' },
    classes: { Vanguard: 'vanguard', Forge_Lord: 'forge_lord', Archivist: 'archivist', Void_Admiral: 'void_admiral', Envoy: 'envoy' },
    'classes/icons': { armor: 'armor_tech', build: 'buildtime_tech', cargo: 'supply_container', codex: 'fleet_computer', data: 'research_data_mining', fleet: '#ironclad_frigate', fuel: 'fuel_efficiency', industry: 'mining_tech', lab: '@research_lab', production: 'prod_boost', raid: 'combat_order', research: 'crystal_tech', scan: '@radar_array', shield: 'shield_tech', shipyard: '@orbital_shipyard', signal: 'expedition_ticket', storage: 'storage_tech', support: 'drone_tech', weapon: 'weapon_tech' },
    'classes/skills': { admiral_armada: '#ironclad_frigate', admiral_dockyard: '@orbital_shipyard', admiral_fuel_thrift: 'fuel_efficiency', admiral_hold_capacity: 'storage_tech', admiral_void_crown: 'premium', admiral_warp_lanes: 'interstellar_expansion', archivist_codex: 'fleet_computer', archivist_deep_archive: 'storage_tech', archivist_lab_network: '@research_lab', archivist_omniscience: 'navigation_tech', archivist_prime_axiom: 'badge_scientist', archivist_synthesis: 'crystal_tech', envoy_galactic_voice: 'expedition_ticket', envoy_grand_mandate: 'policies', envoy_logistics_aid: '#atlas_hauler', envoy_rapid_response: 'engine_tech', envoy_shield_doctrine: 'orbital_shield', envoy_signal_net: '@radar_array', forge_extraction: 'mining_tech', forge_industrial_surge: 'prod_boost', forge_nanoforge: '@nanofactory', forge_omniforge: 'fragment_wreck_reactor', forge_planetforge: 'planet_level', forge_vaults: '@metal_storage', vanguard_apex_raider: 'plasma_arc', vanguard_assault_protocol: 'breach_team', vanguard_barrier: 'pulse_barrier', vanguard_hull_focus: 'armor_tech', vanguard_strike_doctrine: 'combat_order', vanguard_war_sovereign: 'ion_bastion' },
    'politics/directives': { defensive: 'orbital_shield', expansion: 'planet_level', exploration: 'navigation_tech', industrial: 'mining_tech', logistics: '#atlas_hauler', military: '#ironclad_frigate', scientific: 'crystal_tech' },
    'politics/blocs': { frontier_bloc: 'interstellar_expansion', industrial_bloc: 'mining_tech', military_bloc: 'combat_order', neutral_bloc: 'policies', scientific_bloc: 'badge_scientist' },
    'politics/chamber': { tab_politics: 'policies', resolution_mark: 'policies', mandate_ring: 'policies', tab_vote: 'policies', tab_now: 'navigation_tech' },
    buildings: { fuel_cell_storage: '@fuel_storage', shipyard: '@orbital_shipyard' }, ships: 0,
  };
  const LOOT = /^(\w+_(container|cache|boost|booster|accelerator|ticket|pass|protocol|order|matter|computer|module|chip)|fragment_\w+|research_data_\w+|badge_\w+|ferronit|crytite|fuel_cell|timekeeper|credits|premium|xp|spy|energy|vanguard|forge_lord|archivist|void_admiral|envoy)$/;
  const wait = {}, urls = () => window.GC_V2_PACKS || {}, pack = k => LOOT.test(k) ? 'loot' : 'gear';
  // '#' Schiff, '@' Gebaeude, '!' Titan, sonst Modell aus gear.bin oder loot.bin
  function of(url) {
    if (/^model:/.test(url)) return url.slice(6); // Eintraege ohne eigenes Bild nennen ihr Modell direkt
    const m = /\/img\/([\w/]+)\/([\w-]+?)(?:-(?:sm|md|lg))?\.(?:png|webp|jpe?g)/.exec(url || ''); if (!m || !(m[1] in MAP)) return null; const [, d, f] = m, k = MAP[d][f];
    if (k) return k; if (d === 'ships') return CRAFT[f] ? '#' + f : null; if (d === 'buildings') return PLACE[f] ? '@' + f : null; return MAP[d] === 0 || d === 'pass' ? f : null;
  }
  const own = k => k && !/^[#@!]/.test(k), ready = k => !!k && (own(k) ? Mesh.has(k) : k[0] !== '!' || Mesh.has(k.slice(1)));
  // Ein Paket wird nur einmal geholt. Hakt das Netz, darf der naechste Aufruf es nach kurzer Pause noch einmal versuchen
  const failed = {}, PAUSE = 2000, HANG = 18000; // haengt der Abruf, gilt er danach als gescheitert; kommt er doch noch an, sind die Modelle trotzdem da
  function fetchPack(p) {
    if (wait[p]) return wait[p]; if (!urls()[p]) return false; const rest = failed[p] ? Math.max(0, failed[p] + PAUSE - Date.now()) : 0; // in der Pause wartet der Aufruf, statt gleich zu scheitern
    let late; const hang = new Promise(f => { late = setTimeout(() => f(false), HANG); });
    return wait[p] = Promise.race([(rest ? new Promise(f => setTimeout(f, rest)) : Promise.resolve()).then(() => Mesh.load(urls()[p])).catch(() => false), hang]).then(ok => { clearTimeout(late); if (!ok && window.DecompressionStream) { failed[p] = Date.now(); delete wait[p]; } return ok; }); // ohne Entpacker im Browser hilft kein neuer Versuch
  }
  const need = L => Promise.all([...[...new Set(L)].filter(k => k?.[0] === '!').map(k => needTitan(k.slice(1))), ...[...new Set(L.filter(k => own(k) && !Mesh.has(k)).map(pack))].map(fetchPack)]);
  const MOVE = { spin: (o, t) => { o.rotation.y = t * .5; }, back: (o, t) => { o.rotation.y = -t * .7; }, ring: (o, t) => { o.rotation.y = t * .9; }, roll: (o, t) => { o.rotation.z = t * .8; }, bob: (o, t) => { o.position.y = o.userData.y + Math.sin(t * 1.3) * .09; }, aim: (o, t) => { o.rotation.y = Math.sin(t * .45) * .55; } };
  function make(k) {
    if (k[0] === '#') return craft(k.slice(1)); if (k[0] === '@') return house(k.slice(1), 2, []); if (k[0] === '!') return titan(k.slice(1), 4);
    const o = Mesh.make(k, 2, false), P = Object.entries(o.userData.parts).filter(([n]) => MOVE[n]); P.forEach(([, e]) => { e.userData.y = e.position.y; }); o.userData.tick = t => P.forEach(([n, e]) => MOVE[n](e, t)); return o;
  }
  // Bild aus dem Modell, sobald es geladen ist; sonst das alte Bild
  const what = k => k[0] === '#' ? ['ship', k.slice(1)] : k[0] === '@' ? ['b', k.slice(1)] : k[0] === '!' ? ['titan', k.slice(1)] : ['gear', k];
  const shot = url => { const k = of(url); if (!ready(k)) return /^model:/.test(url) ? 'data:,' : url; return World.thumb(...what(k)); };
  const pic = url => { const k = of(url); return k ? ready(k) && World.pic(...what(k)) || '' : url; };
  const soon = async url => { const k = of(url); if (ready(k)) await World.thumbSoon(...what(k)); };
  // Breites Fensterbild: ganze Figur, nichts abgeschnitten
  const art = url => { const k = of(url); return own(k) && ready(k) ? World.thumb('gear', k, 480, 206) : shot(url); };
  return { art, of, need, ready, make, shot, pic, soon, MAP, pack };
})();
