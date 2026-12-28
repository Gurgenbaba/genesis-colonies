// GC-V2-WORLD-001: die Stimme der Uebertragungen. Gleiche Quelle und gleiche Einstellungen wie die klassische Story-Seite.
const Voice = (() => {
  const KEY = 'gc_story_tts_v1', LANG = { de: 'de-DE', en: 'en-US', es: 'es-ES', fr: 'fr-FR', pl: 'pl-PL', pt: 'pt-BR', ru: 'ru-RU', tr: 'tr-TR' }, synth = window.speechSynthesis;
  let C, cur = null, run = 0, state = 'idle', audio = null, url = null, abort = null, wait = 0, said = null;
  const prefs = () => { try { const p = JSON.parse(localStorage.getItem(KEY)) || {}; return { volume: Math.max(0, Math.min(1, Number(p.volume ?? .85))), auto: p.auto === true, tones: p.tones !== false }; } catch { return { volume: .85, auto: false, tones: true }; } };
  const save = p => { try { localStorage.setItem(KEY, JSON.stringify({ ...prefs(), ...p })); } catch { } };
  const set = s => { state = s; paint(); };
  function stop() { run++; clearTimeout(wait); abort?.abort(); abort = null; if (audio) { audio.pause(); audio.src = ''; audio = null; } if (url) { URL.revokeObjectURL(url); url = null; } synth?.cancel(); set('idle'); }
  function ended(me) { if (me !== run) return; set('idle'); const next = cur?.next; if (next) wait = setTimeout(() => { if (me === run && state === 'idle') next(); }, 450); }
  async function neural(text, me) {
    abort = new AbortController(); const r = await fetch('/api/story/tts', { method: 'POST', credentials: 'same-origin', signal: abort.signal, headers: { 'Content-Type': 'application/json', Accept: 'audio/mpeg,application/json', 'X-CSRF-Token': C.csrf }, body: JSON.stringify({ text }) });
    if (!r.ok || !/audio/.test(r.headers.get('content-type') || '')) throw new Error('tts'); const b = await r.blob(); if (me !== run) return; url = URL.createObjectURL(b); audio = new Audio(url); audio.volume = prefs().volume; audio.onended = () => ended(me); audio.onplay = () => me === run && set('speaking'); audio.onpause = () => me === run && audio && !audio.ended && set('paused'); await audio.play();
  }
  function browser(text, me) {
    if (!synth || !window.SpeechSynthesisUtterance) throw new Error('unsupported'); const u = new SpeechSynthesisUtterance(text.replace(/\s+/g, ' ')), l = document.documentElement.lang.slice(0, 2); u.lang = LANG[l] || 'en-US'; u.rate = .96; u.pitch = .92; u.volume = prefs().volume;
    const own = synth.getVoices().filter(v => v.lang.toLowerCase().startsWith(l)), man = /male|mann|stefan|conrad|klaus|markus|georg|thomas|david|mark|daniel|paul|james|alex/i, fem = /female|weiblich|frau|hedda|katja|petra|zira|susan|samantha|anna|linda/i; u.voice = own.find(v => man.test(v.name) && !fem.test(v.name)) || own.find(v => !fem.test(v.name)) || null;
    u.onend = () => ended(me); u.onerror = () => me === run && set('idle'); set('speaking'); synth.speak(u);
  }
  async function speak() {
    const text = cur?.text.trim(); if (!text) return C.toast(C.t('story_tts_empty'), true); stop(); const me = run; said = cur.id; set('loading');
    try { return await neural(text, me); } catch (e) { if (me !== run || e.name === 'AbortError') return; } if (cur?.neural) { set('idle'); return C.toast(C.t('story_tts_neural_failed'), true); }
    try { browser(text, me); } catch { set('idle'); C.toast(C.t('story_tts_unsupported'), true); }
  }
  function play() { if (state === 'loading') return; if (state === 'speaking') { if (audio) audio.pause(); else { synth.pause(); set('paused'); } } else if (state === 'paused') { if (audio) audio.play(); else { synth.resume(); set('speaking'); } } else speak(); }
  const bars = Array.from({ length: 28 }, (_, i) => `<i style="--d:${(i * 37 % 11) / 10}s;--h:${30 + i * 53 % 70}%"></i>`).join('');
  function html(v) {
    const p = prefs(), t = C.t, e = C.esc; return `<div class="voice" data-state="${state}"><div class="who">${v.face ? `<img src="${e(v.face)}" alt="">` : ''}<p><small>${e(t('story_tts_console'))}</small><b>${e(v.who || t('story_tts_bender_label'))}</b></p><div class="wave" aria-hidden="true">${bars}</div></div>
    <div class="keys"><button data-voice="play">${e(t('story_tts_play'))}</button><button data-voice="back" title="${e(t('story_tts_seek_back_hint'))}">${e(t('story_tts_seek_back'))}</button><button data-voice="stop">${e(t('story_tts_stop'))}</button></div>
    <label><span>${e(t('story_tts_volume'))}</span><input type="range" min="0" max="1" step=".05" value="${p.volume}" data-voice-vol aria-label="${e(t('story_tts_volume'))}"></label><label><input type="checkbox" data-voice-auto ${p.auto ? 'checked' : ''}><span>${e(t('story_tts_auto'))}</span></label></div>`;
  }
  function paint() { const b = document.querySelector('.voice'); if (!b) return; b.dataset.state = state; b.querySelector('[data-voice=play]').textContent = C.t(state === 'speaking' ? 'story_tts_pause' : state === 'paused' ? 'story_tts_resume' : state === 'loading' ? 'v2_loading' : 'story_tts_play'); b.querySelector('[data-voice=back]').disabled = !audio; b.querySelector('[data-voice=stop]').disabled = state === 'idle'; }
  // Tafel gewechselt: alte Uebertragung verstummt sofort, neue spricht auf Wunsch von selbst
  function show(v) { const same = v && cur && v.id === cur.id; cur = v || null; if (!v) said = null; if (!same) { if (state !== 'idle') stop(); clearTimeout(wait); if (v && prefs().auto && said !== v.id) wait = setTimeout(speak, 350); } paint(); }
  document.addEventListener('click', e => { const k = e.target.closest?.('[data-voice]')?.dataset.voice; if (!k) return; e.stopImmediatePropagation(); if (k === 'play') play(); else if (k === 'stop') stop(); else if (audio) audio.currentTime = Math.max(0, audio.currentTime - 10); }, true);
  document.addEventListener('input', e => { if ('voiceVol' in e.target.dataset) { save({ volume: Number(e.target.value) }); if (audio) audio.volume = Number(e.target.value); } else if ('voiceAuto' in e.target.dataset) save({ auto: e.target.checked }); });
  addEventListener('pagehide', stop);
  // Toene der Bedienung: sehr leise Sinustoene ohne Datei, Lautstaerke wie die Stimme, im Menue abschaltbar. [Hz, Beginn, Dauer]
  const TONES = { tap: [.007, [740, 0, .05]], ok: [.013, [523, 0, .12], [784, .07, .2]], bad: [.013, [233, 0, .14], [196, .1, .2]], gain: [.015, [523, 0, .16], [659, .08, .16], [784, .16, .18], [1047, .25, .42]] }; let box = null, last = 0;
  function tone(k) {
    const p = prefs(), now = performance.now(); if (!p.tones || !p.volume || state === 'speaking' || document.hidden || now - last < (k === 'tap' ? 70 : /ok|bad/.test(k) ? 700 : 0)) return; if (k !== 'tap') last = now; try { box ??= new (window.AudioContext || window.webkitAudioContext)(); } catch { return; } if (box.state !== 'running') box.resume().catch(() => { });
    const [vol, ...L] = TONES[k], t0 = box.currentTime + .01; for (const [f, at, len] of L) { const o = box.createOscillator(), g = box.createGain(); o.frequency.value = f; g.gain.setValueAtTime(0, t0 + at); g.gain.linearRampToValueAtTime(vol * p.volume, t0 + at + .012); g.gain.exponentialRampToValueAtTime(.00001, t0 + at + len); o.connect(g).connect(box.destination); o.start(t0 + at); o.stop(t0 + at + len + .02); }
  }
  return { init(c) { C = c; }, html, show, stop, tone, get tones() { return prefs().tones; }, set tones(v) { save({ tones: !!v }); if (v) tone('ok'); }, get on() { return state === 'speaking'; } };
})();
