// GC-V2-MAIL-ASK-001: Hinweis auf E-Mail-Updates. Kommt erst, wenn die Kolonie ruhig dasteht; "Spaeter" gilt 14 Tage.
(() => {
  'use strict';
  const box = document.getElementById('mailask'); if (!box) return;
  const KEY = 'gc_mail_updates_prompt_dismissed_at', QUIET = 'gc_v2_mail_quiet_until', DAY = 86400000, O = '/api/options/mail-updates/', note = box.querySelector('.mailask-note'), go = box.querySelector('[data-mail-go]');
  const read = k => { try { return Number(localStorage.getItem(k)) || 0; } catch { return 0; } }, keep = (k, v) => { try { localStorage.setItem(k, String(v)); } catch { /* privates Fenster */ } };
  const quiet = days => keep(QUIET, Date.now() + days * DAY), call = async (path, post) => { const r = await fetch(O + path, { method: post ? 'POST' : 'GET', credentials: 'same-origin', headers: { Accept: 'application/json', ...(post ? { 'Content-Type': 'application/json', 'X-CSRF-Token': box.dataset.csrf } : {}) }, ...(post ? { body: '{}' } : {}) }); return r.json(); };
  if (Date.now() - read(KEY) < 14 * DAY || Date.now() < read(QUIET)) return;
  box.querySelector('[data-mail-later]').addEventListener('click', () => { keep(KEY, Date.now()); box.hidden = true; });
  go.addEventListener('click', async () => {
    if (box.dataset.state !== 'ask') { box.hidden = true; quiet(1); return Decks.open('options', { focus: 'mail' }); }
    go.disabled = true; let r = null; try { r = await call('enable', true); } catch { /* Hinweis unten */ }
    note.textContent = r?.ok ? box.dataset.sent : box.dataset.error; go.disabled = false;
    if (r?.ok) { go.hidden = true; quiet(3); setTimeout(() => { box.hidden = true; }, 7000); }
  });
  // Neue Spieler zuerst in Ruhe die ersten sechs Startziele machen lassen
  const fresh = () => { const g = document.getElementById('goal'); return !!g && !g.hidden && Number(g.go?.step_index) < 6; };
  const load = document.getElementById('load'), calm = () => !fresh() && load.classList.contains('off') && document.body.dataset.v === 'colony' && !document.querySelector('dialog[open]') && !document.body.matches('.in,.deck,.film') && document.visibilityState === 'visible';
  (async function wait(n) {
    if (!calm()) return setTimeout(wait, 2000, 0); if (n < 4) return setTimeout(wait, 2000, n + 1);
    if (box.dataset.state === 'ask') {
      let s = null; try { s = (await call('status')).data?.status; } catch { /* spaeter wieder */ }
      if (s === 'confirmed') return quiet(30); if (s !== 'none' && s !== 'pending' && s !== 'revoked') return quiet(1);
      if (s === 'pending') { note.textContent = box.dataset.pending; go.textContent = box.dataset.resend; }
    }
    box.hidden = false;
  })(0);
})();
