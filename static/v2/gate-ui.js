// GC-V2-WORLD-001: Formulare, Cookie-Hinweis und Sprungeffekt der Seiten vor dem Spiel. Laeuft auch ohne 3D-Szene.
const GateUI = (() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)], cfg = JSON.parse($('#gc-gate').textContent), t = k => cfg.text[k] || k;
  let warp = () => { };
  // Links mit Sprung: erst beschleunigt die Szene, dann wechselt die Seite
  document.addEventListener('click', e => {
    const a = e.target.closest?.('a[data-warp]'); if (!a || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || matchMedia('(prefers-reduced-motion:reduce)').matches) return;
    e.preventDefault(); warp(1); document.body.classList.add('leave'); setTimeout(() => { location.href = a.href; }, 620);
  });
  addEventListener('pageshow', () => { document.body.classList.remove('leave'); warp(0); });
  // Pruefungen wie im klassischen Formular; der Server prueft danach alles noch einmal
  const RULES = {
    login: f => { const u = f.username.value.trim(), p = f.password.value; return u.length < 3 ? ['username', 'err_username_short'] : u.length > 40 ? ['username', 'err_username_long'] : p.length < (u.toLowerCase() === 'admin' ? 4 : 6) ? ['password', 'err_password_short'] : null; },
    register: f => {
      const u = f.username.value.trim(), p = f.password.value, q = f.password2.value;
      return u.length < 3 ? ['username', 'err_username_short'] : u.length > 40 ? ['username', 'err_username_long'] : /\s/.test(u) ? ['username', 'err_username_spaces'] : p.length < 8 ? ['password', 'err_password_short'] : q.length < 8 ? ['password2', 'err_password2_short'] : p !== q ? ['password2', 'err_password_mismatch'] : !f.age_ok.checked ? ['age_ok', 'register_age_required'] : !f.legal_ack.checked ? ['legal_ack', 'register_legal_required'] : null;
    },
  };
  const plain = s => s.replace(/^[\p{Extended_Pictographic}\uFE0F\s]+/u, ''); $$('button[type=submit]').forEach(b => { b.textContent = plain(b.textContent.trim()); if (b.dataset.loadingText) b.dataset.loadingText = plain(b.dataset.loadingText); });
  $$('form').forEach(f => {
    const rule = RULES[f.dataset.validate], box = $('#client-error', f), b = $('button[type=submit]', f); f.addEventListener('input', e => e.target.removeAttribute('aria-invalid'));
    f.addEventListener('submit', e => {
      const bad = rule?.(f); if (box) { box.textContent = bad ? t(bad[1]) : ''; box.classList.toggle('hidden', !bad); }
      if (bad) { e.preventDefault(); const i = f.elements[bad[0]]; i.setAttribute('aria-invalid', 'true'); i.focus(); return; }
      if (!b || f.method === 'dialog') return; const old = b.textContent; setTimeout(() => { b.disabled = true; if (b.dataset.loadingText) b.textContent = b.dataset.loadingText; warp(.6); }); setTimeout(() => { b.disabled = false; b.textContent = old; warp(0); }, 12000);
    });
  });
  // Discord-Registrierung verlangt dieselben Zustimmungen
  document.addEventListener('click', e => { const a = e.target.closest?.('[data-auth-discord-register]'); if (!a) return; const box = $('#client-error'), bad = !$('[data-register-age]')?.checked ? ['age', 'register_age_required'] : !$('[data-register-legal]')?.checked ? ['legal', 'register_legal_required'] : null; if (bad) { e.preventDefault(); box.textContent = t(bad[1]); box.classList.remove('hidden'); $(`[data-register-${bad[0]}]`).focus(); } });
  document.addEventListener('change', e => { if (e.target.name === 'network_target') $$('.auth-universe-choice-option').forEach(l => l.classList.toggle('is-selected', $('input', l).checked)); });
  const ck = $('[data-cookie-notice]'), CK = 'gc_cookie_notice'; if (ck) {
    let seen = document.cookie.split(';').some(c => c.trim() === CK + '=1'); try { seen ||= localStorage.getItem(CK) === '1'; } catch { } ck.hidden = seen;
    $('[data-cookie-notice-accept]', ck).addEventListener('click', () => { try { localStorage.setItem(CK, '1'); } catch { } document.cookie = CK + '=1;path=/;max-age=31536000;SameSite=Lax'; ck.hidden = true; });
  }
  const tr = $('#trailer'); if (tr) { $('[data-trailer]').addEventListener('click', () => { tr.showModal(); $('video', tr).play(); }); tr.addEventListener('close', () => $('video', tr).pause()); }
  return { cfg, $, $$, onWarp(f) { warp = f; } };
})();
