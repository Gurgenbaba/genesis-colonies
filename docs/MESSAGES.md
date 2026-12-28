# Messages — Inbox

**Owner:** `game/messages.py` · UI `static/js/messages.js`  
**Route:** `/messages` (`messages_view`)  
**Related:** [ARCHITECTURE.md](ARCHITECTURE.md) · [COMBAT_SYSTEM.md](COMBAT_SYSTEM.md) · [FLEET_SYSTEM.md](FLEET_SYSTEM.md)

Server-authored inbox for combat reports, expedition/logistics outcomes, and system notices. Chat remains a separate live surface.

---

## Player Article

```yaml
---
codex_id: messages
title: "Nachrichten"
band: I
difficulty: beginner
estimated_read: 3 min
surfaces:
  - quick_help
  - codex
  - faq
  - commander_tips
  - discord
routes:
  - messages_view
related_codex:
  - combat
  - fleet
  - logistics
  - expeditions
terminology: GENESIS_TERMINOLOGY
unlock:
  type: always
---
```

## Quick Help

Hier landen alle Berichte über Kämpfe, Flüge und Expeditionen.

## Summary

In den **Nachrichten** findest du alle Berichte: Kämpfe, Spionage, Expeditionen, Transporte und Post von anderen Spielern.

## Why

Du siehst, was passiert ist, während du weg warst.

## How it works

- Öffne **Nachrichten** und wähle eine Kategorie.
- Klick eine Nachricht an, um Details zu sehen.
- Archiviere, was du im Posteingang nicht mehr brauchst.
- Berichte verschwinden nach 7 Tagen. Post von Spielern bleibt.

## Related Systems

- combat
- fleet
- logistics
- expeditions

## Commander Tips

- Schau hier zuerst rein, wenn du zurückkommst.
- Die Zahl im Menü zeigt, was ungelesen ist.
- Lies wichtige Kampfberichte, bevor sie verschwinden.

## FAQ

**Was ist der Unterschied zum Chat?**
Der Chat ist für direkte Gespräche. In den Nachrichten sammeln sich Berichte und Post.

**Wo sehe ich, wie ein Kampf lief?**
Öffne den Kampfbericht. Er zeigt Runden, Verluste und Beute.

## Discord Summary

**Nachrichten**

In den **Nachrichten** findest du alle Berichte: Kämpfe, Spionage, Expeditionen, Transporte und Post von anderen Spielern.
