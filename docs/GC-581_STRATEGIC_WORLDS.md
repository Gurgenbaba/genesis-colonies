# GC-581 — Strategic Worlds (Presentation)

> **Epic:** EPIC-15 · **Status:** ✅ Implementiert · **Stand:** 2026-06-13

Freie Felder auf der Command Map werden zu **Strategic Worlds** — benannte Orte mit Typ, Risiko, Versprechen und Zukunftsaktion. Rein Präsentation + Payload, kein Gameplay.

## Ziel

```text
Vorher:  🟡 Freier Siedlungsplatz
Nachher: ☀ Helios Prime · Mining World · +Ferronit-Potenzial · Risiko: Piratenaktivität
```

Die Karte beantwortet nicht mehr nur „wo kann ich hin“, sondern „**wo will ich hin**“.

## Owner

| Domäne | Modul |
|--------|--------|
| Strategic World Metadaten | `game/planet_evolution/strategic_worlds.py` |
| Feld-Platzierung (Grid) | `game/planet_evolution/world_map.py` |
| Inspector + Nodes | `templates/partials/galaxy_command_map_panel.html` |
| Inspector JS | `static/main.js` — `initCommandMapSiteInspector()` |
| Tests | `tests/test_strategic_worlds.py` |

## Strategic World Types

| `world_type` | Beispiel-Rolle |
|--------------|----------------|
| `mining_world` | Ferronit-Potenzial, Piratenrisiko |
| `research_world` | Scan-Fokus, Forschungsbonus-Hint |
| `industrial_world` | Schiffsbau-Hint |
| `fortress_world` | Verteidigungsposition |
| `expedition_zone` | Artefakte, Wracks, Forschung |
| `ruins_world` | Antike Strukturen |
| `anomaly_zone` | Energie-Anomalie |
| `wreckage_field` | Bergung / Trümmer |

## Node-Payload (pro Feld)

| Feld | Beschreibung |
|------|----------------|
| `name_key` | Deterministischer Ortsname (Pool, z. B. `strategic_world_name_helios_prime`) |
| `world_type` | Kanonischer Typ-Slug |
| `type_key` | Locale-Key für Typ-Label |
| `role_icon` | Map-Marker |
| `risk_level` / `risk_key` | Risiko (Präsentation) |
| `promise_key` | Versprechen / Flavor |
| `reward_hint_key` | Bonus-Hint (**kein echter Bonus**) |
| `future_action_key` | Geplante Aktion (Kolonisierung / Expedition später) |
| `owner_key` | Immer `strategic_world_owner_unclaimed` |

Determinismus: `world_x`, `world_y` → Name + Typ (stable hash, seed 581).

## Inspector (rechts)

Bei Klick auf Strategic World:

- **Typ** (Kicker)
- **Name**
- **Status:** Unbeansprucht
- **Besitzer:** Niemand
- **Risiko**
- **Versprechen**
- **Bonus** (Hint only)
- **Zukünftige Aktion**

## Explizit nicht enthalten

- Keine Kolonisierung (→ GC-582)
- Keine echten Boni / Effekte
- Keine Migration
- Kein `/empire`, kein `/galaxy?view=system`
- Kein Sector Loader, Presence, Warfare

## Akzeptanz

- [x] Freie Felder tragen `name_key`, `world_type`, Risiko, Versprechen, Reward-Hint, Future-Action
- [x] Inspector zeigt Strategic-World-Daten rechts
- [x] Deterministische Namen/Typen pro Koordinate
- [x] Keine Gameplay-Wirkung

## Folge-Tickets

| Ticket | Inhalt |
|--------|--------|
| GC-582 | Dynamic Colonization — [GC-582_DYNAMIC_COLONIZATION.md](GC-582_DYNAMIC_COLONIZATION.md) |
| GC-583 | Expedition Worlds |
| GC-566B | Dynamic Influence |

---

## Player Article

```yaml
---
codex_id: strategic_worlds
title: "Strategische Welten"
band: IV
difficulty: advanced
estimated_read: 4 min
surfaces:
  - quick_help
  - codex
  - faq
  - commander_tips
  - discord
routes:
  - galaxy_view
  - planet_evolution_view
  - empire_view
related_codex:
  - expansion
  - command_map
  - planet_evolution
  - expeditions
  - galaxy
terminology: GENESIS_TERMINOLOGY
unlock:
  type: homeworld_level
  value: 15
teaser_key: codex_unlock_strategic_worlds_teaser
---
```

## Quick Help

Besondere Welten auf der Karte kannst du besiedeln, erkunden oder bergen.

## Summary

**Strategische Welten** sind besondere Orte auf der Weltkarte. Einige kannst du besiedeln, andere erkundest oder plünderst du.

## Why

Je nach Art bekommst du eine Kolonie mit eigenen Stärken oder Beute aus einer Expedition.

## How it works

- Öffne die **Weltkarte** und klick eine Welt an. Du siehst Art, Risiko und was sie bietet.
- Bergbau-, Industrie-, Forschungs-, Festungs- und Handelswelten kannst du besiedeln.
- Expeditionszonen, Anomaliezonen und Ruinenwelten erkundest du mit **Expedition**.
- Wrackfelder birgst du ebenfalls mit **Expedition**.

## Related Systems

- expansion
- command_map
- planet_evolution
- expeditions
- galaxy
- genesis_ark

## Commander Tips

- Schau auf die Art, bevor du eine Flotte schickst.
- Auch deine Kolonien gelten als strategische Welten, sobald sie eine Spezialisierung haben.
- Deine Heimatwelt bleibt immer deine Hauptstadt.

## FAQ

**Kann ich jede besondere Welt besiedeln?**
Nein. Expeditionszonen, Anomalien, Ruinen und Wrackfelder kannst du nur anfliegen.

## Discord Summary

**Strategische Welten**

**Strategische Welten** sind besondere Orte auf der Weltkarte. Einige kannst du besiedeln, andere erkundest oder plünderst du.
