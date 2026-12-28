// GC-V2-WORLD-001: jede klassische Seite als Fenster in der 3D-Welt. Gleiche Seite, gleiche Funktionen, nur ohne die alte Huelle.
const Pages = (() => {
const SHELL = `.gc-header,.gc-sidebar,.gc-sidebar-right-rails,.gc-bottom-nav,.gc-nav-drawer,.gc-bottom-utility-bar,#gc-bottom-buildings-menu,.gc-skip-link,#gc-planet-registry-sheet{display:none!important}
html,body{background:#050b16!important;--gc-header-h:0px!important;--gc-bottom-util-h:0px!important}
.gc-layout,.gc-layout--dual{display:block!important;max-width:1380px!important;margin:0 auto!important;padding:14px 14px 40px!important}.gc-main{max-width:none!important;width:auto!important;padding:0!important;margin:0!important}.fleet-no-ships-panel[hidden],.v2-nochat #gc-chat-root{display:none!important}`;
const ALONE = `.gc-main{visibility:hidden}.gc-special-window{left:50%!important;right:auto!important;top:24px!important;bottom:auto!important;transform:translateX(-50%);width:min(860px,calc(100vw - 20px))!important;max-height:calc(100vh - 48px)!important}`;
const CHAT = '[data-alliance-chat-open],[data-chat-launcher],[data-special-open-window=chat]';
let box, cfg, now = null;
const at = p => cfg.list.find(q => q.key === p);
function dress(f) {
  let d; try { d = f.contentDocument; } catch { return; } if (!d?.body || f.src === 'about:blank') return; const path = f.contentWindow.location.pathname;
  if (path === '/login') { location.href = '/login'; return; } if (path === '/v2') return close();
  if (!now?.shell) { const s = d.createElement('style'); s.textContent = SHELL + (now?.window ? ALONE : ''); d.head.append(s); if (now?.key !== 'chat') d.documentElement.classList.add('v2-nochat'); }
  // Anmeldedienste und fremde Seiten lassen sich nicht einbetten
  d.addEventListener('click', e => { if (e.target.closest?.(CHAT)) d.documentElement.classList.remove('v2-nochat'); const a = e.target.closest?.('a[href]'); if (!a) return; const u = new URL(a.href, f.contentWindow.location.href); if (u.origin !== location.origin) { if (/^http/.test(u.protocol)) a.target = '_blank'; } else if (/^\/(auth|logout)/.test(u.pathname)) a.target = '_top'; }, true);
  d.addEventListener('keydown', e => { if (e.key === 'Escape' && !e.defaultPrevented && !d.querySelector('dialog[open],[aria-modal=true]:not([hidden])')) close(); });
  if (now?.window && !now.shown) { now.shown = true; let n = 0; const go = () => { const b = d.querySelector(`[data-special-open-window="${now?.window}"]`); if (b && f.contentWindow.GC !== undefined || b && n > 12) b.click(); else if (n++ < 40) setTimeout(go, 100); }; setTimeout(go, 250); }
  setTimeout(() => f.classList.add('on'), 60);
}
function open(key, url) {
  const p = at(key) || { key, name: '', url }; if (p.top) { location.href = p.url; return; } if (p.blank) { window.open(p.url, '_blank', 'noopener'); return; }
  menu(false); if (now) close(); now = { ...p }; box.innerHTML = `<header><h2></h2><button class="x" data-page-close aria-label="×">×</button></header><iframe title=""></iframe>`; box.querySelector('h2').textContent = p.name; const f = box.querySelector('iframe'); f.title = p.name; f.addEventListener('load', () => dress(f)); f.src = url || p.url; box.hidden = false; document.body.classList.add('paged'); World.pause(true); box.querySelector('.x').focus({ preventScroll: true });
}
function close() { if (!now) return; now = null; box.hidden = true; box.innerHTML = ''; document.body.classList.remove('paged'); World.pause(false); cfg.closed(); }
function menu(v = document.getElementById('menu').hidden) {
  const m = document.getElementById('menu'); if (v) { const esc = cfg.esc; m.innerHTML = `<button class="x" data-menu aria-label="×">×</button>` + cfg.groups.map(g => `<section><h2>${esc(g.name)}</h2><div>${cfg.list.filter(p => p.group === g.key).map(p => `<button data-page="${p.key}"><img src="${World.thumb('b', p.home)}" alt=""><span>${esc(p.name)}</span>${p.key === 'messages' && cfg.unread() ? `<b>${cfg.unread()}</b>` : ''}</button>`).join('')}</div></section>`).join('') + `<section><h2>${esc(cfg.t('v2_sound'))}</h2><nav>${[1, 0].map(v => `<button data-tones="${v}" aria-pressed="${Voice.tones === !!v}">${esc(cfg.t(v ? 'v2_on' : 'v2_off'))}</button>`).join('')}</nav></section><section><h2>${esc(cfg.t('v2_quality'))}</h2><nav>${['auto', 'high', 'mid', 'low'].map(k => `<button data-quality="${k}" aria-pressed="${(Q.auto ? 'auto' : ['low', 'mid', 'high'][Q.l]) === k}">${esc(cfg.t('v2_quality_' + k))}</button>`).join('')}</nav><p>${esc(cfg.t('v2_quality_hint'))}</p></section>`; m.querySelectorAll('[data-quality]').forEach(b => b.addEventListener('click', () => Q.choose(b.dataset.quality))); m.querySelectorAll('[data-tones]').forEach(b => b.addEventListener('click', () => { Voice.tones = b.dataset.tones === '1'; m.querySelectorAll('[data-tones]').forEach(q => q.setAttribute('aria-pressed', q === b)); })); Gear.need(['planet_dna', 'basic_container']); }
  const was = !m.hidden; m.hidden = !v; if (v) { m.scrollTop = 0; if (!was) from = document.activeElement; } else if (was && from?.isConnected) { from.focus({ preventScroll: true }); from = null; }
}
// Pfeiltasten gehen im Menue zum naechsten Feld in dieser Richtung
let from = null; document.addEventListener('keydown', e => {
  const m = document.getElementById('menu'), d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; if (!d || !m || m.hidden || now) return; e.preventDefault(); e.stopImmediatePropagation(); const L = [...m.querySelectorAll('section button')], at = L.includes(document.activeElement) ? document.activeElement : null; if (!at) return L[0]?.focus();
  const mid = b => { const r = b.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }, [x, y] = mid(at); let best = null, low = Infinity; for (const b of L) { const [p, q] = mid(b), along = (p - x) * d[0] + (q - y) * d[1], off = Math.abs((p - x) * d[1]) + Math.abs((q - y) * d[0]); if (b === at || along < 4) continue; const w = along + off * 3; if (w < low) { low = w; best = b; } } best?.focus();
}, true);
return {
  init(c) { cfg = c; box = document.getElementById('page'); }, open, close, menu, of: home => cfg.list.filter(p => p.home === home && p.group !== 'utility'), get on() { return !!now; },
};
})();
