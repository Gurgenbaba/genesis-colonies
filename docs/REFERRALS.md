# Referrals — Invite System

**Owner:** `game/referrals.py`  
**UI:** `/referrals` (`referrals_view`)  
**Related:** [INVENTORY_SYSTEM.md](INVENTORY_SYSTEM.md) · [LIVEOPS_RETENTION.md](LIVEOPS_RETENTION.md)

Unique referral codes and activity-gated tier rewards (meta containers into Inventory). Same-IP referrals are recorded but do not count toward tiers.

**Creator bridge:** Active `shop_promo_codes` resolve to the creator `player_id` inside `_resolve_referrer_by_code` when no native referral code matches — one vanity code for invites + shop. See [PAYMENT_SHOP.md](PAYMENT_SHOP.md) Creator Partner Program.

---

## Player Article

```yaml
---
codex_id: referrals
title: "Empfehlungen"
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
  - referrals_view
related_codex:
  - inventory
  - liveops_retention
  - genesis_ark
terminology: GENESIS_TERMINOLOGY
unlock:
  type: route_visit
  route: referrals_view
teaser_key: codex_unlock_referrals_teaser
---
```

## Quick Help

Lade Freunde mit deinem Link ein und sammle Container.

## Summary

Mit **Empfehlungen** lädst du Freunde ein. Wenn sie wirklich spielen, bekommt ihr beide Belohnungen.

## Why

Du bekommst Container, und deine Freunde starten mit einem Geschenk.

## How it works

- Öffne **Empfehlungen** und kopiere deinen Link oder Code.
- Schick ihn deinen Freunden.
- Eine Einladung zählt, wenn das Konto mindestens 24 Stunden alt ist und einen Planeten auf Entwicklungsstufe 3 hat.
- Hol deine Belohnungen bei 1, 3, 5, 10, 25 und 50 Freunden ab.

## Related Systems

- inventory
- liveops_retention
- genesis_ark

## Commander Tips

- Gib deinen Link gleich weiter, wenn sich Freunde anmelden.
- Hilf deinen Freunden bis Entwicklungsstufe 3.
- Zweitkonten am selben Anschluss zählen nicht.

## FAQ

**Kann ich ändern, wer mich eingeladen hat?**
Nein, ein Code gilt pro Konto nur einmal.

**Was bekomme ich?**
Container für dein **Inventar**. Je mehr Freunde, desto besser der Container.

## Discord Summary

**Empfehlungen**

Mit **Empfehlungen** lädst du Freunde ein. Wenn sie wirklich spielen, bekommt ihr beide Belohnungen.
