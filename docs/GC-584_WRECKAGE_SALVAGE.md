# GC-584 — Wreckage / Salvage Fields

**Status:** ✅ Phase 1  
**Owner:** `game/planet_evolution/world_colonization.py`, `game/fleet.py`, `game/expedition_events.py`

## Ziel

`wreckage_field` wird vom „Prepared“-Hinweis zu einem spielbaren Map-Ziel:

```text
Wrackfeld → Bergung starten → Fleet (mission=expedition + world_key) → Bericht
```

## Scope Phase 1

| In | Out |
|----|-----|
| `SALVAGE_WORLD_TYPES` (`wreckage_field`) | Recycler / `recycle`-Mission |
| `validate_world_salvage_target` + Preview API | Neue Loot-Tabellen |
| Inspector: Bergung vorbereiten / starten | Combat |
| Fleet nutzt kanonische `expedition`-Pipeline | Classic Slot-16-Änderung |
| Report `report_kind: world_salvage` + Weltname | Migration |

## APIs

- `GET /api/worlds/salvage-preview?world_key=…` — `can_salvage`, `can_start_salvage`, `has_salvage_ships`

## Fleet

- Send: `mission=expedition` + `world_key` (wie GC-583A)
- `_expedition_fleet_target` akzeptiert Expedition- **und** Salvage-Worlds
- Outcome: bestehende Expedition-Events, bei `wreckage_field` nur salvage-taugliche Keys (`debris_salvage`, `mineral_deposit`, `fuel_cache`, `distress_beacon`)

## UI

- Map-Badge: „Bergung aktiv“ / Rückkehr / Bergungsbericht
- Inspector: Salvage-Aktionen, Activity wie GC-583C (gleiche `fleet_movements`)
- Fleet-Prefill: `/fleet?mission=expedition&world_key=…`

## Tests

- `tests/test_gc584_wreckage_salvage.py`

---

## Player Article

```yaml
---
codex_id: salvage
title: "Bergung"
band: III
difficulty: intermediate
estimated_read: 3 min
surfaces:
  - quick_help
  - codex
  - faq
  - commander_tips
  - discord
routes:
  - empire_view
  - fleet_view
  - galaxy_view
related_codex:
  - expeditions
  - fleet
  - asteroids
  - combat
terminology: GENESIS_TERMINOLOGY
unlock:
  type: route_visit
  route: empire_view
teaser_key: codex_unlock_salvage_teaser
---
```

## Quick Help

Schick eine **Expedition** zu einem Wrackfeld auf der Weltkarte.

## Summary

Mit einer **Bergung** holst du Beute aus Wrackfeldern auf der Weltkarte.

## Why

Du bekommst Rohstoffe, ohne gegen einen anderen Spieler zu kämpfen.

## How it works

- Öffne die **Weltkarte** und such ein Wrackfeld.
- Klick es an und prüfe, ob auf dem ausgewählten Planeten passende Schiffe stehen.
- Schick **Odyssey**-Schiffe und Frachter mit **Expedition** los.
- Der Bericht in den **Nachrichten** zeigt, was du geborgen hast.

## Related Systems

- expeditions
- fleet
- asteroids
- combat
- galaxy

## Commander Tips

- Nimm genug Frachtraum mit.
- Ein Trümmerfeld nach einem Kampf ist etwas anderes. Das sammeln **Vulture Reclaimer** ein.
- Lies den Bericht, bevor du die nächste Flotte schickst.

## FAQ

**Muss ich kämpfen?**
Du greifst hier keinen Spieler an.

**Was ist der Unterschied zu Asteroiden?**
Asteroiden liegen in Sternensystemen, **Vulture Reclaimer** holen sie mit **Recycler**. Wrackfelder liegen auf der Weltkarte.

**Brauche ich ein besonderes Gebäude?**
Nein, nur die Werft für die Schiffe.

## Discord Summary

**Bergung**

Mit einer **Bergung** holst du Beute aus Wrackfeldern auf der Weltkarte.
