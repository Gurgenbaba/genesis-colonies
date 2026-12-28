# World Boss System — Genesis Colonies

Server-wide PvE bosses: shared HP, multi-player contribution, exclusive meta rewards, recurring LiveOps windows.

**Status:** ✅ EPIC-20 (GC-W01…GC-W08) · 🔄 Encounter Stage · ✅ GC-WB-TAME (Catch + Companions)  
**Owner:** `game/world_boss.py` (+ companions helper `game/world_boss_companions.py`)  
**Epic:** EPIC-20 — World Boss Events

---

## Architecture (GC-000)

| Concern | Owner | Notes |
|---------|--------|--------|
| Event state, HP, schedule, contribution, claims, **instant attack** | `game/world_boss.py` | Single domain owner |
| Catch / tame, ownership, companion missions | `game/world_boss_companions.py` | EPIC-20 subdomain — **no** combat/fleet math |
| Legacy fleet arrival resolve | `game/fleet.py` | Outbound WB sends **blocked** (`use_world_boss_attack`); arrival path kept for in-flight leftovers |
| World-native target type | `game/fleet_target.py` | `world_boss` in `WORLD_NATIVE_TARGET_TYPES` (galaxy attach) |
| Ship combat stats / research mods | `game/combat.py` + `combat_models` | Instant path reuses stats + EffectResolver mods — **no** second combat engine |
| Galaxy visibility | `game/galaxy.py` | Slot attach like debris |
| Loot pools | `game/inventory_loot.py` | Meta-only (`item` / `booster`) |
| Grants | `game/inventory.py` | `grant_inventory_item` (incl. Ark-Token `story_scrap_token` from missions) |
| Cron spawn/expire (+ auto-attack + mission ready) | `game/fleet_worker.py` piggyback | No module-owned polling |
| Overview landscape hotspots | `game/overview_page.py` + templates | Display-only companions from companions payload |
| Directives | `game/directives/progress.py` | Event kind `world_boss_damage` |
| News | `game/universe_news.py` | `category="EVENT"` |
| Alliance aggregation | `game/alliance.py` + world_boss | Contribution `alliance_id`; Ally XP via `grant_alliance_xp` |

**Forbidden:** expedition pirate ratio combat for bosses; Command Map as live gate; frontend HP math / catch RNG; parallel fleet/combat modules; resource/ship loot boxes; new WB attacks as `fleet_movements`; companion combat/fleet stat buffs; second Ark-Token currency.

---

## Tables

| Table | Role |
|-------|------|
| `world_boss_definitions` | Catalog (key, stacks JSON, max_hp, duration, loot tiers) |
| `world_boss_events` | Active/ended instances (coords, HP, phase, schedule) |
| `world_boss_contributions` | Per player (+ alliance) damage ledger |
| `world_boss_claims` | Idempotent reward claims |
| `player_boss_companions` | One tamed companion per `boss_key` per player |
| `player_boss_catch_state` | Catch attempt CD / counters per boss |
| `player_boss_missions` | Companion mission status (`idle` / `away` / `ready`) + `variant_key` / `fail_chance` / `outcome` |
| `player_boss_capacity` | Shop bonus slots (`bonus_slots`; capacity = min(4, 1 + bonus)) |

---

## Combat contract (instant encounter)

1. Player posts `POST /api/world-boss/attack` with `event_id`, optional `ships`, optional `request_id` / `X-Request-Id`.
2. Server validates cooldown, wave limit, active HP, and that selected ships ⊆ active-planet hangar (**ships are not deducted**).
3. `attack_power` = Σ effective ship attack × qty (`combat_stats_for_ship` + research weapon bonus via EffectResolver).
4. HP damage from prestige score ratio vs current phase stacks (`compute_instant_hp_damage`) with same band as before: even fight ≈ **2%** `max_hp`, soft overkill, hard cap **8%**. Optional crit (`INSTANT_CRIT_CHANCE`).
5. Boss HP reduced atomically (`MAX(0, current_hp - damage)`); never below 0; further attacks blocked when defeated.
6. Contribution + `last_attack_at` updated; `cooldown_until = now + 300`.
7. Response: `{ ok, attack, boss, player, state }` — `state` is the slim post-mutation HUD/queue state (no full page panel); client animates only; no client damage math.
8. Ally XP = `min(40, damage // 40_000)` via `grant_alliance_xp` when applicable.
9. When HP ≤ 0 → status `defeated`; rewards unlock. On `ends_at` with HP > 0 → `expired`.

### Legacy arrival path

`resolve_attack_arrival` + `simulate_battle` remain for any pre-cutover outbound movements. New sends via `send_fleet` with `target_type=world_boss` return `use_world_boss_attack`.

### Anti-farm

| Rule | Default |
|------|---------|
| Account cooldown between waves | 300 s — starts on **instant attack** |
| Max waves per player per event | 40 |
| Even-fight strike HP | ~2% of `max_hp` (`WAVE_HP_FRACTION`) |
| Overkill scaling | `1 + 0.15 × log2(max(1, attacker_score / wave_score))` |
| Cap HP per wave | 8% of `max_hp` (`MAX_WAVE_HP_FRACTION`) |
| Ship losses | **None** (Community DPS; hangar unchanged) |
| Contribution | Server-only; never client-reported |

---

## Rewards

Claim once per player after `defeated` or `expired` (if contribution > 0).
Participate / discoverer / top10 bonus use the boss definition `loot_pool_key`
(e.g. Leviathan → Event-Container, Void Titan → Void-Artefakt, Nexus → Antikes Relikt).

| Tier | Condition | Grant |
|------|-----------|--------|
| `participate` | any contribution | `loot_pool_key` ×2 |
| `top10` | top 10% by damage | `container_void_artifact` ×1 + `loot_pool_key` ×1 |
| `top1` | rank 1 | `container_mythic` ×1 |
| `alliance_top` | member of #1 alliance by sum damage | `container_ancient_relic` ×1 |
| `discoverer` | Expo-Finder (must also deal damage) | `loot_pool_key` ×1 extra |

Same item keys stack. Each World Boss card shows:
- **`reward_outlook`** — concrete grants for this player (`claimable` / `projected` / `claimed`) so UI can show “Deine Belohnung”
- **`rewards_preview`** — full tier catalog with `earned` flags for reached tiers, including the Ally-XP rule (`+1 / 40k damage`, max 40 / wave)

Auction/vote remain free of event inflation.

Expo discovery ≈ **5.5%** per expedition resolve when under the concurrent cap; spawn is server-wide for everyone.

---

## Catch & companions (GC-WB-TAME)

Meta retention loop: **fight → HP Phase 3 → tame attempt → Overview companion → mission → Ark-Token** (Free Shop). Companions are **flavor + missions only** — no combat/fleet bonuses.

| Rule | Value |
|------|--------|
| Catch gate | Event `active` + UI phase **3** (≤25% HP) + free companion capacity |
| Catch chance | **10%** (server RNG only) |
| Catch cost | **10h Timekeeper** (`36000` sec) via `timekeeper.debit` |
| Catch cooldown | **1h** between attempts (independent of attack CD) |
| Ownership | **1** companion per `boss_key`; **capacity** starts at **1**, Shop SKU `titan_slot_plus` +1 (max **4**) |
| Mission picks | Always **3** variants: `patrol` (2h, 10% fail), `strike` (4h, 25% fail), `void_run` (8h, 40% fail) |
| Mission reward | `base (2–4) + (capacity - 1) + variant_bonus` Ark-Token (`story_scrap_token`); fail grants **0** |
| Concurrent missions | 1 per companion (up to capacity) |

### Catch contract

1. `POST /api/world-boss/catch` with `event_id` (+ optional `request_id`).
2. Server validates phase 3, not owned, catch CD free, TK ≥ 10h.
3. Debit TK → record attempt/CD → roll 10%.
4. On success: insert `player_boss_companions` + idle mission row → event status **`tamed`** (HP 0, removed from live galaxy/auto-attack) → **auto-claim** contribution rewards for every damage participant → news banner.
5. Response `{ ok, catch, state }` — UI toasts; no client RNG. Manual `/api/world-boss/claim` remains for defeat/expire leftover cases (`already_claimed` after tame payout).

### Mission contract

1. Overview hotspot / `POST /api/world-boss/companion/mission` with `action=start|claim`, `boss_key`, optional `variant_key`.
2. Idle companions always expose `mission_offers` (3 server-authored picks).
3. Start: owned + idle + valid variant → `away` until `ends_at` (stores `fail_chance`).
4. Worker (`tick_companion_missions`) rolls success/fail once, marks `away` → `ready` with `outcome`.
5. Claim grants Ark-Token on success (0 on fail), resets to `idle`. Starting again auto-claims if `ready`.
6. Due missions resolve on live-state refresh + `action=sync` (countdown zero) — not only the 60s fleet_worker tick.

Overview: landscape hotspots on `#overview-planet-hero` (locked silhouettes + owned companions); popover shows flavor stats + **3 mission cards**. Encounter: Attack / Auto / Catch share one action row.

---

## Schedule

- Up to **3** concurrent `active` events (distinct `boss_key`).
- Active bosses never share the same `[G:S:P]` — auto-pick skips occupied boss slots; explicit coords return `coords_occupied`.
- Cron (`fleet_worker`): expire due events; if `active < 3` and ≥ **4 h** since last spawn (÷ LiveOps `world_boss_spawn_mult`, floor 30m — see [SERVER_EVENTS.md](SERVER_EVENTS.md)), weighted spawn (`spawn_weight`).
- Rare **expedition discovery** (~3%) may spawn when under cap.
- Admin: `POST /api/admin/world-boss/spawn` (`force` may exceed cap / replace same key).

Default window: **48 h**; inter-spawn gap: **4 h**.

---

## Catalog keys

| Key | Role |
|-----|------|
| `ancient_leviathan` | High HP tank |
| `void_titan` | Heavy combat stacks |
| `planet_eater` | Dense-system spawn bias |
| `rogue_ai_nexus` | Phase stack swaps |

---

## APIs / UI

| Route | Role |
|-------|------|
| `GET /world-boss` | Encounter stage + contribution board |
| `GET /api/world-boss` | JSON payload |
| `POST /api/world-boss/attack` | Instant strike `{ ok, attack, boss, player, state }` (idempotent via `request_id`) |
| `POST /api/world-boss/auto-attack` | Toggle server auto-attack `{ ok, auto_attack, attack?, boss?, player?, state }` — enable fires immediately when CD free; follow-ups via `fleet_worker` (also on idle-skip) + opportunistic flush on WB page/API load |
| `POST /api/world-boss/claim` | Claim rewards `{ ok, claim, state }` — ended events leave `events[]` once claimed; UI removes the card live (no soft reload) |
| `POST /api/world-boss/catch` | Phase-3 tame attempt `{ ok, catch, state }` |
| `POST /api/world-boss/companion/mission` | Start/claim companion mission `{ ok, mission, state }` |
| `POST /api/admin/world-boss/spawn` | Admin force spawn |
| `GET /api/admin/world-boss` | Admin status + definitions catalog |
| Galaxy system slots | `slot.world_boss` + `has_world_boss`; deep-link → `/world-boss` |

### Admin LiveOps tab

Admin panel tab **World Boss** (`templates/admin_panel.html` + `static/admin.js`):

- Loads `GET /api/admin/world-boss` → `{ ok, event, schedule, definitions }`
- Spawn form posts to existing `POST /api/admin/world-boss/spawn` (`boss_key`, optional G/S/P, `force`, `announce`)
- No second spawn owner — same `spawn_world_boss` path as cron/admin API

Galaxy deep-link: `/world-boss` (encounter). Fleet mission send for `target_type=world_boss` is rejected.

Boss art: `static/img/bosses/{boss_key}.png|.webp` with alpha cutout (fallback `_placeholder.png`); stage glow/phase is CSS `drop-shadow` + aura — no art panel border.

Hero loop video: `static/video/bosses/{boss_key}.mp4` plays in the Encounter Stage (Attack/Auto/Catch remain immediately available). Studio plates (white/grey) are pre-keyed onto stage dark (`#081426`) via `scripts/key_boss_video_white.py`. Stage is borderless with soft edge dissolve + `gc-wb-stage-corner` HUD ticks (no art panel frame). Video float is steady. **Reel audio:** `IntersectionObserver` — only the most-visible in-view boss plays with UI-SFX volume (`sfxVolumeForKind("ui", …)`); scrolled-away clips pause+mute. Hard reload boots via `wbEnsureBossVideoBoot` (layout seed + soft-boot activate) so clips start without a second nav click. Portrait fallback still uses `gc-wb-boss-float`. Reduced-motion / error → static portrait. **UI chrome** (borders/glows/stage accent) follows PlayerCard identity (`body[data-identity-theme]` → `--gc-id-rgb` / `--wb-ui-rgb`); phase-2/3 combat colors stay amber/red. **Attack SFX:** projectile waves call Theater owner `GC.playFightSalvoSound()` (same `theater_fight_sound*.mp3` pool / combat volume scale).

Active event UI: borderless Encounter Arena (soft vignette dissolve, HUD corner ticks instead of a picture frame, steady hero video, ambient nebula/particles, HP bar, in-frame V-formation with ship counts + attack FX). Phase glow is bloom via `--wb-stage-glow`, not a box border. Fleet counts live only on formation slots (no duplicate fleet strip). Sidebar nav pulses via `nav_badges.world_boss` + SSR `WORLD_BOSS_ACTIVE`.

### Idle / Help UX

Payload always includes `schedule`:

| Field | Meaning |
|-------|---------|
| `next_eligible_at` | Earliest next spawn (`last_ended_at + inter_event_cooldown_sec`, or `server_now` if never ended) |
| `spawn_ready` | Cooldown elapsed and no active boss (spawn on next fleet cron tick) |
| `has_active` | Active event currently running |

UI: countdown via `data-countdown-at` when idle; `event.ends_at` countdown when active. Panel `?` opens a help modal (shared HP, attack, boards, rewards, limits, schedule).

---

## Tickets

| Ticket | Focus |
|--------|--------|
| GC-W01…W11 | Original EPIC-20 delivery |
| GC-WB-VISUAL-001 | Encounter Stage layout + CSS phase glow |
| GC-WB-ATTACK-002 | Instant attack contract (no flight / no losses) |
| GC-WB-COMBAT-FX-003 | Formation + projectile / hit FX |
| GC-WB-AUTO-004 | Server-side auto-attack tick |
| GC-WB-REWARD-005 | Collapsible rewards + progress UX |
| GC-WB-TAME-01…06 | Catch schema/API, Encounter CTA, Overview hotspots, missions, i18n/docs |

---

## Tests

`tests/test_world_boss.py` — schema, spawn, instant attack, claim, schedule, admin GET, galaxy UI, HP damage mapping, encounter/nav contracts, `nav_badges.world_boss`.

`tests/test_world_boss_companions.py` — companions schema, Phase-3 catch + TK + CD + once-per-boss, 3 mission variants, success/fail rolls, Ark-Token claim.

---

## Player Article

```yaml
---
codex_id: world_boss
title: "World Boss"
band: III
difficulty: intermediate
estimated_read: 5 min
surfaces:
  - quick_help
  - codex
  - faq
  - commander_tips
  - discord
routes:
  - world_boss_view
related_codex:
  - titans
  - fleet
  - alliance
  - inventory
terminology: GENESIS_TERMINOLOGY
unlock:
  type: route_visit
  route: world_boss_view
teaser_key: codex_unlock_world_boss_teaser
---
```

## Quick Help

Greif den Boss zusammen mit allen an. Deine Schiffe gehen dabei nicht verloren.

## Summary

Der **World Boss** ist ein riesiger Gegner, den alle Spieler gemeinsam bekämpfen. Wer Schaden macht, bekommt eine Belohnung.

## Why

Du gewinnst Container, ohne Schiffe zu verlieren.

## How it works

- Öffne **World Boss** und schau, ob einer aktiv ist.
- Wähle Kampfschiffe vom aktiven Planeten und greif an. Sie bleiben zu Hause und gehen nicht verloren.
- Nach einem Angriff wartest du 5 Minuten. Pro Boss hast du bis zu 40 Angriffe.
- Der **Auto-Angriff** übernimmt die Wiederholungen.
- Ist der Kampf vorbei, hol deine Belohnung ab.

## Related Systems

- titans
- fleet
- alliance
- inventory
- galaxy

## Commander Tips

- Fang früh an. Ein Boss bleibt normalerweise 48 Stunden.
- Mehr Kampfschiffe machen mehr Schaden.
- Greif zusammen mit deiner Allianz an, dafür gibt es Extra-Belohnungen.

## FAQ

**Verliere ich Schiffe?**
Nein.

**Wo finde ich den Boss?**
Unter **World Boss** und in der Galaxie.

**Wann bekomme ich meine Belohnung?**
Wenn der Boss besiegt oder seine Zeit um ist und du Schaden gemacht hast.

## Discord Summary

**World Boss**

Der **World Boss** ist ein riesiger Gegner, den alle Spieler gemeinsam bekämpfen. Wer Schaden macht, bekommt eine Belohnung.


## Player Article

```yaml
---
codex_id: titans
title: "Titanen"
band: III
difficulty: intermediate
estimated_read: 4 min
surfaces:
  - quick_help
  - codex
  - faq
  - commander_tips
  - discord
routes:
  - world_boss_view
  - overview
related_codex:
  - world_boss
  - story_ops
  - shop_identity
  - inventory
terminology: GENESIS_TERMINOLOGY
unlock:
  type: route_visit
  route: world_boss_view
teaser_key: codex_unlock_titans_teaser
---
```

## Quick Help

Zähme einen geschwächten World Boss und schick ihn auf Einsätze.

## Summary

**Titanen** sind World Bosse, die du gezähmt hast. Sie leben bei dir und du schickst sie auf Einsätze.

## Why

Einsätze bringen **Ark-Token** für den Free Shop.

## How it works

- Warte, bis ein World Boss höchstens noch ein Viertel seines Lebens hat.
- Versuch, ihn zu zähmen. Ein Versuch kostet 10 Stunden **Timekeeper**-Zeit und klappt in 10 Prozent der Fälle.
- Nach einem Fehlversuch wartest du eine Stunde.
- Schick deinen Titanen auf einen Einsatz. Längere Einsätze bringen mehr, gehen aber öfter schief.
- In der **Titanenhalle** fliegst du Einsätze selbst und verbesserst deinen Titanen mit Splittern.

## Related Systems

- world_boss
- story_ops
- shop_identity
- inventory

## Commander Tips

- Spare genug Timekeeper-Zeit, bevor du es versuchst.
- Halte einen Platz für einen neuen Titanen frei.
- Wähle kurze Einsätze, wenn du sichergehen willst.

## FAQ

**Helfen Titanen in Flottenkämpfen?**
Nein, sie machen deine Flotten nicht stärker.

**Wie viele Titanen kann ich haben?**
Am Anfang einen. Im Shop gibt es weitere Plätze, bis zu vier.

**Wofür sind Ark-Token?**
Du löst sie im **Shop** unter **Free Shop** ein.

## Discord Summary

**Titanen**

**Titanen** sind World Bosse, die du gezähmt hast. Sie leben bei dir und du schickst sie auf Einsätze.
