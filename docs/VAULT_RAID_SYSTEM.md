# Secret Vault Raid — Planetary Bunker

**Stand:** GC-VAULT Phase 1 · Owner: `game/troops.py`, `game/troop_defs.py`, ground resolve in `game/combat.py` (`simulate_ground_raid`), steal in `game/vault_raid.py`; Barracks train UI = Defense page tab **Bodentruppen**

After a successful **orbital** `attack` battle, a optional **ground phase** resolves against planet troop stock trained at **Barracks**. Win steals capped account meta (Timekeeper + containers); fail wipes most attacking troops.

## Caps (locked)

| Vault slice | Cap |
|-------------|-----|
| Timekeeper | `min(defender_balance, 21600)` sec (6 h) |
| Meta containers | up to **5** from account inventory (`planet_id IS NULL`) |

Whitelist: catalog `item_type=container` keys in `CONTAINER_KEYS` except event exclusives blocked for raid (`container_event_special`).

## Incoming fleets vs Threat Net

| Layer | Owner | What the player sees |
|-------|--------|----------------------|
| **Incoming HUD** | `build_fleet_incoming_attack_alerts` | Every foreign `outbound` with target = owned planet: `attack`, `spy`, `deploy`, `transport` — always, no radar required |
| **Threat Net** | `build_radar_contacts` | Foreign `attack`/`spy`/`deploy` inside a radar bubble — Fleet-HUD rows + **Galaxy → Radar tab** list (mission, route, ETA from tier 1; owner/ships at higher tiers) |

Spy aimed at your world is therefore visible in the Incoming HUD even without a Radar Array.

## Barracks troop capacity

Owner: `barracks_troop_capacity` in `game/troop_defs.py` (server-only; UI displays server value).

```text
capacity = 20 + level × 200 + level⁴ × 16   (level ≤ 0 → 0)
```

Approximate breakpoints: L1 ≈ 236 · L10 ≈ 162k · L25 ≈ 6.3M · L50 ≈ 100M.

Ground combat power and vault steal caps are independent of this curve.

## Training costs (locked Phase 1)

| Troop | Metal | Crystal | Base train time |
|-------|-------|---------|-----------------|
| Militia | 5 000 | 2 000 | 180 s |
| Breach-Team | 18 000 | 12 000 | 420 s |
| Vault-Wache | 35 000 | 28 000 | 720 s |

## Fleet embarkation (crew berths)

Owner: `fleet_troop_berth_capacity` / `troop_cargo_slots` in `game/troop_defs.py`.

```text
berths = Σ ship.crew × ship_count
need   = Σ troop.cargo_slots × troop_count
need ≤ berths   (enforced on attack send)
```

Militia = 1 slot · Breach/Vault Guard = 2 slots. Ships without crew (e.g. spy probes) carry no troops.
## Training cycles (Werft/Defense pattern)

Owner: `game/troops.py` — reuses `orbital_production_batch_capacity` + `production_job_duration_seconds` from `game/shipyard.py`.

```text
cycle_seconds = ceil(train_seconds × 0.975^(barracks_level − 1))
batch_capacity = orbital_production_batch_capacity(barracks_level)
order_duration = ceil(amount / batch_capacity) × cycle_seconds
```

Progressive delivery mid-order (same batch helpers as defense). No frontend formula.

## Flow

1. Train troops on planet via Barracks → `troop_queue` → `planet_troops`.
2. Load troops onto outbound `attack` fleet (`fleet_movements.troops_json`).
3. Orbital `simulate_battle` as today.
4. If attacker wins **and** `troops_json` non-empty → `simulate_ground_raid`.
5. Win → `apply_vault_steal`; Fail → survivors ~5–10%, no steal, bad-news report.

## Schema

- `planet_troops (planet_id, troop_key, amount)`
- `troop_queue` (defense-queue pattern)
- `fleet_movements.troops_json`

## APIs

| Route | Role |
|-------|------|
| `GET /api/troops/state` | Stock + queue + capacity |
| `POST /api/troops/train` | `{ troop_key, amount }` → `{ ok, state }` |
| `POST /api/troops/cancel` | Cancel queue head/job |
| `GET /api/troop-units/<troop_key>` | Technical detail modal (HTML partial) |
| `GET /api/vault/state` | Own Secret Vault exposure (caps + currently lootable TK/boxes) |
| Fleet send | optional `troops` map on attack |

## Player Vault UI

Defense → **Bodentruppen** shows `partials/secret_vault_panel.html` (owner: `build_vault_panel_state` in `game/vault_raid.py`):

- Cap meters: max 6h Timekeeper, max 5 meta containers (fill bars)
- **Currently lootable** = grouped loot cards (TK + box stacks with catalog images / rarity borders)
- Full TK balance + amount protected above the cap
- Account-wide (not per planet); ground troops on the active planet defend the vault

## Architecture

- No parallel combat/fleet/inventory/timekeeper engines.
- Barracks keeps `shipyard_time_speed` +2%/level; troop training is additional.
- Planet scope: troops per planet; steal hits defender **account** meta (by design).

## Player Article

```yaml
---
codex_id: vault_raid
title: "Vault-Überfall"
band: III
difficulty: intermediate
estimated_read: 3 min
surfaces:
  - quick_help
  - codex
  - faq
routes:
  - defense_view
  - fleet_view
related_codex:
  - defense
  - combat
  - fleet
  - buildings
terminology: GENESIS_TERMINOLOGY
unlock:
  type: building
  building: barracks
teaser_key: codex_unlock_vault_raid_teaser
---
```

## Quick Help

Nimm bei einem **Angriff** Bodentruppen mit, um den gegnerischen Vault zu plündern.

## Summary

Ein **Vault-Überfall** ist ein Angriff auf den **Secret Vault** eines anderen Spielers. Nach deinem Sieg im Orbit landen deine Bodentruppen.

## Why

Du kannst **Timekeeper**-Zeit und Container erbeuten. Dafür musst du auch deinen eigenen Vault schützen.

## How it works

- Baue die **Orbital-Kaserne**.
- Bilde unter **Verteidigung** im Bereich **Bodentruppen** Truppen aus.
- Lade Truppen ein, wenn du einen **Angriff** startest. Größere Schiffe haben mehr Platz für sie.
- Gewinnst du im Orbit, kämpfen die Truppen von selbst am Boden.
- Siegen sie, bekommst du bis zu 6 Stunden Timekeeper-Zeit und bis zu 5 Container.

## Related Systems

- defense
- combat
- fleet
- buildings

## Commander Tips

- **Breach-Teams** sind gut für den Angriff, **Vault-Wachen** für die Verteidigung.
- Geht der Überfall schief, verlierst du fast alle mitgeschickten Truppen.

## FAQ

**Wann beginnt der Überfall?**
Direkt nach deinem Sieg im Orbit, wenn Truppen an Bord sind.

**Was kann gestohlen werden?**
Höchstens 6 Stunden Timekeeper-Zeit und 5 Container. Rohstoffe gehören zur normalen Beute.
