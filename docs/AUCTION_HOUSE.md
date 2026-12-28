# Auction House — Player Surface

**Owner:** `game/auction_house.py`  
**UI:** `/auction-house` (`auction_house_view`)  
**Related:** [INVENTORY_SYSTEM.md](INVENTORY_SYSTEM.md) · [ECONOMY_SYSTEM.md](ECONOMY_SYSTEM.md)

Timed lootbox auctions: Commanders bid context-planet resources; winners receive meta containers in Inventory. Event boxes are excluded from rotation.

---

## Player Article

```yaml
---
codex_id: auction
title: "Auktionshaus"
band: III
difficulty: beginner
estimated_read: 3 min
surfaces:
  - quick_help
  - codex
  - faq
  - commander_tips
  - discord
routes:
  - auction_house_view
related_codex:
  - inventory
  - resources
  - trader
terminology: GENESIS_TERMINOLOGY
unlock:
  type: route_visit
  route: auction_house_view
teaser_key: codex_unlock_auction_teaser
---
```

## Quick Help

Biete im **Auktionshaus** Rohstoffe für Container. Das höchste Gebot gewinnt.

## Summary

Im **Auktionshaus** bietest du Rohstoffe für Container. Wenn die Zeit abläuft, gewinnt das höchste Gebot.

## Why

So machst du aus übrigen Rohstoffen Booster und Sammelstücke.

## How it works

- Wähle einen Planeten mit vielen Rohstoffen. Von dort wird dein Gebot bezahlt.
- Öffne das **Auktionshaus** und such dir einen Container aus.
- Gib dein Gebot ab. Jedes neue Gebot muss mindestens 5 Prozent höher sein.
- Wirst du überboten, bekommst du deine Rohstoffe zurück.
- Gewinnst du, liegt der Container in deinem **Inventar**.

## Related Systems

- inventory
- resources
- trader

## Commander Tips

- Prüfe vor dem Bieten den ausgewählten Planeten.
- Auktionen laufen 6 bis 12 Stunden. Schau kurz vor Schluss noch einmal rein.
- Gewonnene Container öffnest du im **Inventar**.

## FAQ

**Kann ich Schiffe ersteigern?**
Nein, nur Container.

**Welcher Planet bezahlt?**
Der, den du beim Bieten ausgewählt hast.

## Discord Summary

**Auktionshaus**

Im **Auktionshaus** bietest du Rohstoffe für Container. Wenn die Zeit abläuft, gewinnt das höchste Gebot.
