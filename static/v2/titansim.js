'use strict';
// GC-TITAN-001: Flug des Titanen, Schritt fuer Schritt. Der Server rechnet denselben Flug aus denselben Eingaben nach (game/titan_sim.py)
// und entscheidet das Ergebnis. Nur ganze Zahlen, beide Dateien immer zusammen aendern. 100 = eine Einheit in der Szene, 20 Schritte = eine Sekunde.
const TitanSim = (() => {
  const X = 2400, Y = 1300, EN = 1000, D = (a, b) => Math.floor(a / b), abs = Math.abs, lim = (v, a, b) => Math.max(a, Math.min(b, v));
  const RING = [[520, 0], [368, 368], [0, 520], [-368, 368], [-520, 0], [-368, -368], [0, -520], [368, -368]];
  const tri = (t, p, a) => { const q = t % p; return D((q * 2 < p ? 4 * q - p : 3 * p - 4 * q) * a, p); };
  class Sim {
    constructor(c) {
      this.c = c; this.s = c.seed; this.t = this.x = this.y = this.en = this.inv = this.dash = this.dcd = this.gcd = this.xcd = this.abt = 0; this.hp = c.hp; this.sh = c.shield * 100;
      this.combo = this.best = this.score = this.killed = this.total = this.got = this.drop = this.hits = this.boss = this.end = this.over = this.dead = this.n = this.at = this.sum = this.vx = this.vy = 0;
      this.foes = []; this.bul = []; this.pick = []; this.shot = []; this.ev = []; // ev = Ereignisse fuer Bild und Ton, ohne Einfluss auf das Ergebnis
    }
    rnd(n) { this.s = this.s * 48271 % 2147483647; return this.s % n; }
    spawn(key, count) {
      const k = this.c.kinds[key], bx = this.rnd(X * 2) - X, by = this.rnd(Y * 2) - Y;
      for (let i = 0; i < count; i++) {
        let x = lim(bx + (i * 2 - count + 1) * 350, -X, X), y = lim(by + i % 2 * 300, -Y, Y);
        if (k.rock) { if (this.rnd(2)) { x = this.x + this.rnd(500) - 250; y = this.y + this.rnd(500) - 250; } else { x = this.rnd(X * 2) - X; y = this.rnd(Y * 2) - Y; } } else if (k.boss) x = y = 0;
        this.n++; const hp = Math.max(1, D(k.hp * this.c.fhp, 100));
        this.foes.push({ id: this.n, k: key, hp, mx: hp, bx: x, by: y, x, y, z: 18000 + i * 500, age: 0, ph: i * 9, cd: 20 + this.rnd(30) }); if (!k.rock) this.total += k.val;
      }
    }
    hurt(d) {
      if (this.inv > 0 || this.over) return; d = Math.max(1, D(d * this.c.fdm, 100)); const soak = Math.min(d, D(this.sh, 100)); this.sh -= soak * 100; this.hp -= d - soak; this.hits++; this.combo = D(this.combo, 2); this.inv = 6; this.ev.push(['hurt', d, soak]);
      if (this.hp <= 0) { this.hp = 0; this.dead = this.over = 1; }
    }
    harm(f, d) {
      if (f.hp <= 0) return; f.hp -= d; this.ev.push(['hit', f, d]); if (f.hp > 0) return; const c = this.c, k = c.kinds[f.k];
      this.combo++; this.best = Math.max(this.best, this.combo); this.score += k.val * (10 + Math.min(this.combo, 20)); this.en = Math.min(EN, this.en + D(k.en * c.gain, 100)); this.hp = Math.min(c.hp, this.hp + c.heal); if (!k.rock) this.killed += k.val;
      for (let i = 0; i < k.drop; i++) { this.drop++; this.pick.push([f.x + (i * 2 - k.drop + 1) * 130, f.y + i % 2 * 160, Math.max(600, f.z)]); }
      this.ev.push(['kill', f]); if (k.boss) { this.boss = 1; this.end = this.t + 80; this.bul = []; }
    }
    fire(f, k) {
      let pat = k.pat, aims; if (pat === 9) pat = [3, 4, 2, 5][D(f.age, 90) % 4]; // ein Endgegner wechselt seine Angriffe
      if (pat === 1) aims = [[0, 0]]; else if (pat === 2) aims = [[-190, 0], [190, 0]]; else if (pat === 3) aims = [[0, 0], [-430, 60], [430, -60]]; else if (pat === 4) aims = RING; else { const gap = this.rnd(7); aims = []; for (let i = 0; i < 7; i++) if (i !== gap) aims.push([(i - 3) * 420, 0]); }
      const n = Math.max(8, D(f.z, this.c.vb)); let gx = this.x, gy = this.y; if (this.rnd(5) < 3) { gx = lim(gx + lim(this.vx * n, -1100, 1100), -X, X); gy = lim(gy + lim(this.vy * n, -700, 700), -Y, Y); } /* die meisten Schuesse zielen voraus */ for (const [ax, ay] of aims) { if (this.bul.length >= 60) break; this.bul.push([f.x, f.y, f.z, D(gx + ax - f.x, n), D(gy + ay - f.y, n), k.dmg]); } this.ev.push(['fire', f]);
    }
    step(ix, iy, b) {
      const c = this.c; if (this.over) return; const t = ++this.t; while (this.at < c.script.length && c.script[this.at][0] <= t) { this.spawn(c.script[this.at][1], c.script[this.at][2]); this.at++; }
      // Titan
      if (this.inv > 0) this.inv--; if (this.dcd > 0) this.dcd--; if (this.dash > 0) this.dash--;
      if (b & 1 && this.dcd === 0) { this.dash = 8; this.dcd = c.dash; this.inv = Math.max(this.inv, 8 + c.ghost); this.ev.push(['dash']); }
      const sp = this.dash > 0 ? c.spd * 3 : c.spd; this.x += this.vx = lim(D(lim(ix * 10, -X, X) - this.x, 3), -sp, sp); this.y += this.vy = lim(D(lim(iy * 10, -Y, Y) - this.y, 3), -sp, sp);
      if (c.shield && this.inv === 0 && this.sh < c.shield * 100) this.sh = Math.min(c.shield * 100, this.sh + c.regen);
      // Gegner
      const px = this.x, py = this.y, keep = [];
      for (const f of this.foes) {
        if (f.hp <= 0) continue; const k = c.kinds[f.k], age = ++f.age; if (k.rock || age > k.life) f.z -= k.vz; else f.z = Math.max(k.z, f.z - k.vz);
        if (!k.rock) { f.x = f.bx + tri(age + f.ph, k.per, k.ax); f.y = f.by + tri(age + f.ph + D(k.per, 4), k.per, k.ay); }
        if (f.z <= 0) { const r = k.r + 130; if (abs(f.x - px) < r && abs(f.y - py) < r) { this.ev.push(['ram', f]); this.hurt(k.dmg * 2); } continue; }
        if (k.fire && age <= k.life && f.z <= k.z + 2500 && --f.cd <= 0) { f.cd = k.fire + this.rnd(12); this.fire(f, k); } keep.push(f);
      } this.foes = keep;
      // Schuesse der Gegner
      const left = []; for (const q of this.bul) { q[0] += q[3]; q[1] += q[4]; q[2] -= c.vb; if (q[2] > 0) left.push(q); else if ((q[0] - px) * (q[0] - px) + (q[1] - py) * (q[1] - py) < 28900) this.hurt(q[5]); } this.bul = left;
      // Beute treibt zum Titanen
      const rest = []; for (const q of this.pick) { q[2] -= 260; if (q[2] < 3000) { q[0] += lim(px - q[0], -c.pull, c.pull); q[1] += lim(py - q[1], -c.pull, c.pull); } if (q[2] > 0) rest.push(q); else if (abs(q[0] - px) < c.pick && abs(q[1] - py) < c.pick) { this.got++; this.en = Math.min(EN, this.en + 25); this.ev.push(['got']); } } this.pick = rest;
      this.weapons(px, py); this.ability(b, px, py);
      const fly = []; for (const q of this.shot) { if (--q[1] > 0) { fly.push(q); continue; } const f = this.foes.find(e => e.id === q[0]); if (f) this.harm(f, q[2]); } this.shot = fly;
      if (t % 10 === 0) this.sum = (this.sum * 31 + this.x + this.y * 3 + this.hp * 7 + this.en + this.score + this.foes.length * 11 + this.bul.length + 100000) % 1000003;
      if (t >= c.len || this.end && t >= this.end) this.over = 1;
    }
    weapons(px, py) {
      const c = this.c; if (this.gcd > 0) this.gcd--; if (this.xcd > 0) this.xcd--;
      if (this.gcd === 0) {
        let aim = null, low = 1 << 30; for (const f of this.foes) { if (f.hp <= 0 || f.z < 200) continue; const k = c.kinds[f.k], dx = abs(f.x - px), dy = abs(f.y - py), reach = k.r + (k.rock ? 120 : c.lock); if (dx < reach && dy < reach) { const q = dx + dy + D(f.z, 20); if (q < low) { aim = f; low = q; } } }
        if (aim) { this.gcd = c.rate; this.shot.push([aim.id, 2 + D(aim.z, 1400), c.dmg]); this.ev.push(['shot', aim, 2 + D(aim.z, 1400)]); } this.aim = aim;
      }
      if (c.gun === 2 && this.xcd === 0) { const hit = this.foes.filter(f => f.hp > 0 && abs(f.x - px) < c.kinds[f.k].r + 260 && abs(f.y - py) < c.kinds[f.k].r + 260); if (hit.length) { this.xcd = 26; this.ev.push(['lance', hit[hit.length - 1]]); for (const f of hit) this.harm(f, c.gdmg); } }
      else if (c.gun === 3 && this.xcd === 0) { const hit = this.foes.filter(f => f.hp > 0 && !c.kinds[f.k].rock && abs(f.x - px) < 1500 && abs(f.y - py) < 1500).slice(0, 4); if (hit.length) { this.xcd = 36; for (const f of hit) { this.shot.push([f.id, 8 + D(f.z, 900), c.gdmg]); this.ev.push(['rocket', f, 8 + D(f.z, 900)]); } } }
    }
    ability(b, px, py) {
      const c = this.c; if (b & 2 && this.en >= EN && this.abt === 0) { this.en = 0; this.abt = 60; this.ev.push(['power']); } if (this.abt === 0) return; const a = --this.abt, p = c.abp;
      if (c.ab === 0) { if (a % 6 === 0) for (const f of this.foes.filter(f => f.hp > 0).sort((q, w) => q.z - w.z || q.id - w.id).slice(0, 3)) { this.ev.push(['zap', f]); this.harm(f, D(26 * p, 100)); } } // Sturm
      else if (c.ab === 1) { const n = this.bul.length; this.bul = this.bul.filter(q => !(q[2] < 4200 && abs(q[0] - px) < 1100 && abs(q[1] - py) < 1100)); this.hp = Math.min(c.hp, this.hp + (n - this.bul.length) * 2); for (const f of this.foes) if (f.hp > 0 && abs(f.x - px) < 1100 && abs(f.y - py) < 1100) { if (c.kinds[f.k].rock && f.z < 4200) this.harm(f, 9999); else if (a % 4 === 0) this.harm(f, D(18 * p, 100)); } } // Verschlingen
      else if (c.ab === 2) { if (a % 12 === 0) { const hit = this.foes.filter(f => f.hp > 0 && !c.kinds[f.k].rock); if (hit.length) for (let i = 0; i < 4; i++) { const f = hit[i % hit.length]; this.shot.push([f.id, 6 + i * 2, D(34 * p, 100)]); this.ev.push(['rocket', f, 6 + i * 2]); } } } // Schwarm
      else if (a % 20 === 0) { this.bul = []; this.ev.push(['cut']); for (const f of this.foes) this.harm(f, D(95 * p, 100)); } // Klinge
    }
    result() { const { t, dead, boss, hp, score, best, killed, total, got, drop, hits, sum } = this; return { t, dead, boss, hp, score, best, killed, total, got, drop, hits, sum }; }
  }
  const replay = (c, log) => { const s = new Sim(c); let x = 0, y = 0, b = 0, i = 0; while (!s.over) { const n = s.t + 1; while (i < log.length && log[i] <= n) { x = log[i + 1]; y = log[i + 2]; b = log[i + 3]; i += 4; } s.step(x, y, b); s.ev.length = 0; } return s.result(); };
  return { Sim, replay, X, Y, EN };
})();
if (typeof module !== 'undefined') module.exports = TitanSim;
