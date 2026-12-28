# GC-COMBAT-TYPES-001: weapon and shield types

Selectable weapon and shield types for player-versus-player fights. Players choose in the
3D view only (`static/v2/duel.js`): attack window, planet defence, combat report, simulator. The classic
pages show and send no types.
Flag `GC_COMBAT_TYPES` = `off` (default) | `on`, read per call. With `off` nothing is stored, read or
shown, and fleets that left while it was on fight as before.

Code: `game/combat_types.py` (rules, storage, intel), hook in `game/combat.py` `simulate_battle`,
migration `193_combat_types.sql`, report `scripts/combat_types_report.py`, tests
`tests/test_combat_types.py`.

## The rule

| Weapon | Strong against | Weak against | Even |
|---|---|---|---|
| Missiles (`missile`) | Mirror (`mirror`) | Interceptor (`interceptor`) | Damper (`damper`) |
| Disruptor pulse (`pulse`) | Interceptor | Damper | Mirror |
| Beams (`beam`) | Damper | Mirror | Interceptor |

A fight has two matchups: attacker weapon against defender shield, and defender weapon against attacker
shield. In each one at most one side profits: a strong weapon lets its owner hit more often, a weak
weapon lets the shield's owner be hit less often. How much depends only on the strength of the
**profiting** side compared with the enemy:

| Own strength | Gain | Both matchups right |
|---|---|---|
| up to 80 % | x1.35 | x1.82 |
| 100 % | x1.15 | x1.32 |
| 125 % and more | x1.05 | x1.10 |

Linear in between. Strength = square root of (total attack x total shield and hull), research included,
so twice the same fleet is exactly 200 %.

- The gain changes the number of shots, not the attack value. An attack bonus would do nothing for
  ships that already destroy their target with one shot; more shots work the same for every unit mix.
- Nothing chosen on either side: factor 1, no extra random number, same result bit for bit.
- Against an enemy without a type the chooser gets half the gain while he is not stronger; it fades to
  zero at 110 %. A strong attacker therefore gains nothing from a weaker player who never set a type.
- Unit values, research, costs, loot, debris, noob protection and attack limit are unchanged. Nothing
  can be bought.

## Why these numbers

- **x1.35 per matchup.** Fleet strength counts squared in this combat system. Two halves of a fleet are
  worth half of the whole, so a total gain below x2 can never make splitting profitable. 1.35 x 1.35 = 1.82
  stays below. In the wave table two waves destroy at most 3 points more than one, but cost the attacker
  far more ships.
- **Gain by relative strength.** With one flat gain, strong attackers who can spy would profit most and
  weak players would lose more than today. With the curve the strong side gets at most x1.10 in total.
- **More ships never hurt.** Strength squared times gain rises over the whole range (tested).
- **No best pick.** All nine combinations are equal on average (tested).

## Who knows what

- A spy report with enough probes for the defence section tells whether a type is set and rules out
  **one** wrong type for weapon and shield. Every spy gets the same answer until the type changes.
- The defender's setting is copied into the fleet **at departure**. A later change does not reach fleets
  already flying, so nobody can flip after seeing the attack.
- A planet can change its types every 6 hours, so spying keeps its value.
- After a real fight (attacker at 50 % strength or more, or attacker won) the report shows both sides
  everything, and the defender may change at once. A smaller attack that loses learns nothing: a one-ship
  scout attack is no cheap spy.
- The defender never sees the attacker's choice before the fight. Alerts and radar are unchanged. The
  attacker's own fleet list shows only his own choice.
- The public hall of fame does not store the types.

## Weak-point intel

`grant_intel(player_id, target_player_id, level, *, conn, source, now=None) -> (granted, reason)` and
`get_intel(player_id, target_player_id, *, conn, now=None) -> dict | None`.

- The holder sees the current types of exactly this opponent while planning an attack.
- A right choice counts 4 points more per level (level 3: x1.47 instead of x1.35), full up to 60 %
  strength, fading to zero at 85 %. Nothing for wrong or even choices, nothing against others.
- Valid 72 hours, only for fleets that leave while it is valid, used up by the holder's next real fight
  as attacker against this opponent. If two fleets are flying, only the first one uses it.
- **Secret:** the target is not told. Only if the target loses a fight against the holder while the intel
  is active, the target's own report carries `intel_revealed: {level}`. If the holder loses again, the
  target's report shows the fight as if there had been no intel.
- Guards against two accounts feeding each other: `source` must be the holder's own combat report
  (`player_messages.id`) of a lost fight against this opponent, at most 7 days old; own force 5 to 80 % of
  the enemy by build cost and at least half of it lost; one grant per opponent and week; no grant in both
  directions within a week; three grants per week in total; no bots.

## Can it still go wrong? Weak points found

- **Fleet against defence is harder than the strength number says.** Defence with barriers and shields
  already wins at 100 % today; an attacker needs 108 to 119 %. With both types right he needs 96 to 109 %.
  So types help here too, but do not make a clearly weaker attacker win against defence.
- **Below about 78 % nobody wins by types alone.** At 60 to 75 % the weaker side destroys clearly more and
  loses less, but still loses. That is on purpose: a higher gain would make split fleets profitable.
- **At 10 to 30 % the types do not save anybody.** The damage done grows by about two thirds, from single
  digits to roughly ten percent at 30 % strength. The own fleet is still lost completely.
- **Intel helps mostly by certainty.** Knowing both types moves the needed strength from about 91 % (one
  right) to 79 % (both right); the extra gain of level 3 only adds 1 to 2 points and otherwise shows as damage.
- **Close fights flip completely.** At 100 to 120 % the choice decides who wins. That is the wanted skill
  part, but a stronger attacker who guesses wrong will notice it.
- **A strong defender can stay without types.** He then gives weaker attackers a sure half gain, about the
  same as being spied on once. Choosing is never clearly worse, but against a spy it is not better either.
- **Fast launches carry no choice.** Bulk launch of presets sends no types; the fleet then counts as
  "nothing chosen" and gives a weaker defender with types the half gain.
- **Strength is an estimate.** It ignores rapid fire. A fleet built for rapid fire counts as a bit weaker
  than it is and may get a slightly larger gain; the gain itself stays bounded.
- Two friendly accounts can still give each other easy wins by setting wrong types on purpose, just as
  they already can by leaving a planet empty. The attack limit is unchanged.
- Bots and AI empires never use types. They are fought as today.

## Calculated figures

Real combat code, same battle seeds in every column. Repeat with `python scripts/combat_types_report.py`.

### What a choice is worth

Hit factors by own strength (own / enemy).

| Own strength | Own hits, right weapon | Enemy hits, right shield | Own hits, enemy has no type | Right weapon + intel 3 |
|---|---|---|---|---|
| 10 % | x1.350 | x0.741 | x1.175 | x1.470 |
| 45 % | x1.350 | x0.741 | x1.175 | x1.470 |
| 60 % | x1.350 | x0.741 | x1.175 | x1.470 |
| 80 % | x1.350 | x0.741 | x1.175 | x1.374 |
| 90 % | x1.250 | x0.800 | x1.125 | x1.250 |
| 100 % | x1.150 | x0.870 | x1.075 | x1.150 |
| 110 % | x1.110 | x0.901 | x1.000 | x1.110 |
| 125 % | x1.050 | x0.952 | x1.000 | x1.050 |
| 150 % | x1.050 | x0.952 | x1.000 | x1.050 |
| 200 % | x1.050 | x0.952 | x1.000 | x1.050 |

### Should a defender choose at all?

Average effect on the ratio attacker hits / defender hits; above 1 is good for the attacker.

| Attacker strength | Defender set nothing | Set, attacker spied | Set, attacker guesses | Set, attacker knows it | Set, attacker set nothing |
|---|---|---|---|---|---|
| 60 % | 1.38 | 1.35 | 1.18 | 1.82 | 1.00 |
| 80 % | 1.38 | 1.35 | 1.18 | 1.82 | 1.00 |
| 100 % | 1.16 | 1.15 | 1.00 | 1.32 | 0.87 |
| 125 % | 1.00 | 1.05 | 0.85 | 1.10 | 0.72 |
| 160 % | 1.00 | 1.05 | 0.85 | 1.10 | 0.72 |

### Strength an attacker needs to win every second fight

| Case | Today | Both right + intel 3 | Both right | One right | Neutral | Both wrong | Defender set nothing | Attacker set nothing |
|---|---|---|---|---|---|---|---|---|
| small, vs fleet | 100 % | 78 % | 79 % | 94 % | 100 % | 123 % | 92 % | 108 % |
| small, vs defence | 108 % | 96 % | 96 % | 104 % | 108 % | 128 % | 103 % | 116 % |
| middle, vs fleet | 100 % | 77 % | 79 % | 91 % | 100 % | 128 % | 91 % | 109 % |
| middle, vs defence | 119 % | 109 % | 109 % | 114 % | 119 % | 150 % | 119 % | 136 % |
| large, vs fleet | 100 % | 77 % | 79 % | 91 % | 100 % | 127 % | 91 % | 109 % |
| large, vs defence | 116 % | 103 % | 103 % | 110 % | 116 % | 148 % | 116 % | 132 % |

### Fights at 60 to 150 % strength

Each cell: attacker wins / attacker losses % / defender losses %. Defender has both types set.
100 % = same strength (square root of firepower times staying power) as the defender.

#### small account, fleet vs fleet

| Strength | Today | Both right | One right | Neutral | Both wrong |
|---|---|---|---|---|---|
| 60 % | 0 % / 91 / 24 | 0 % / 65 / 38 | 0 % / 87 / 33 | 0 % / 91 / 24 | 0 % / 96 / 22 |
| 70 % | 0 % / 77 / 30 | 0 % / 54 / 47 | 0 % / 73 / 42 | 0 % / 77 / 30 | 0 % / 81 / 28 |
| 85 % | 0 % / 62 / 40 | 86 % / 44 / 58 | 0 % / 58 / 53 | 0 % / 62 / 40 | 0 % / 67 / 36 |
| 100 % | 48 % / 51 / 51 | 100 % / 42 / 60 | 100 % / 48 / 58 | 48 % / 51 / 51 | 0 % / 60 / 42 |
| 120 % | 100 % / 39 / 64 | 100 % / 36 / 69 | 100 % / 38 / 68 | 100 % / 39 / 64 | 22 % / 57 / 45 |
| 150 % | 100 % / 28 / 82 | 100 % / 26 / 86 | 100 % / 27 / 85 | 100 % / 28 / 82 | 100 % / 44 / 57 |

#### small account, fleet vs defence

| Strength | Today | Both right | One right | Neutral | Both wrong |
|---|---|---|---|---|---|
| 60 % | 0 % / 90 / 14 | 0 % / 64 / 22 | 0 % / 88 / 19 | 0 % / 90 / 14 | 0 % / 95 / 13 |
| 70 % | 0 % / 74 / 18 | 0 % / 52 / 27 | 0 % / 73 / 24 | 0 % / 74 / 18 | 0 % / 79 / 17 |
| 85 % | 0 % / 60 / 24 | 0 % / 44 / 33 | 0 % / 58 / 31 | 0 % / 60 / 24 | 0 % / 66 / 21 |
| 100 % | 0 % / 50 / 29 | 86 % / 42 / 35 | 0 % / 48 / 34 | 0 % / 50 / 29 | 0 % / 58 / 24 |
| 120 % | 100 % / 40 / 37 | 100 % / 37 / 40 | 100 % / 40 / 39 | 100 % / 40 / 37 | 0 % / 56 / 26 |
| 150 % | 100 % / 31 / 48 | 100 % / 29 / 50 | 100 % / 30 / 50 | 100 % / 31 / 48 | 100 % / 44 / 33 |

#### middle account, fleet vs fleet

| Strength | Today | Both right | One right | Neutral | Both wrong |
|---|---|---|---|---|---|
| 60 % | 0 % / 100 / 20 | 0 % / 75 / 37 | 0 % / 100 / 29 | 0 % / 100 / 20 | 0 % / 100 / 18 |
| 70 % | 0 % / 94 / 28 | 0 % / 58 / 49 | 0 % / 85 / 41 | 0 % / 94 / 28 | 0 % / 100 / 26 |
| 85 % | 0 % / 69 / 41 | 100 % / 45 / 63 | 0 % / 62 / 55 | 0 % / 69 / 41 | 0 % / 78 / 35 |
| 100 % | 47 % / 54 / 53 | 100 % / 42 / 67 | 100 % / 50 / 64 | 47 % / 54 / 53 | 0 % / 67 / 42 |
| 120 % | 100 % / 39 / 71 | 100 % / 35 / 80 | 100 % / 37 / 78 | 100 % / 39 / 71 | 0 % / 62 / 46 |
| 150 % | 100 % / 25 / 100 | 100 % / 23 / 100 | 100 % / 24 / 100 | 100 % / 25 / 100 | 100 % / 45 / 63 |

#### middle account, fleet vs defence

| Strength | Today | Both right | One right | Neutral | Both wrong |
|---|---|---|---|---|---|
| 60 % | 0 % / 100 / 14 | 0 % / 97 / 25 | 0 % / 100 / 19 | 0 % / 100 / 14 | 0 % / 100 / 13 |
| 70 % | 0 % / 100 / 19 | 0 % / 77 / 33 | 0 % / 100 / 27 | 0 % / 100 / 19 | 0 % / 100 / 17 |
| 85 % | 0 % / 91 / 28 | 0 % / 60 / 43 | 0 % / 85 / 37 | 0 % / 91 / 28 | 0 % / 99 / 24 |
| 100 % | 0 % / 71 / 36 | 0 % / 58 / 45 | 0 % / 69 / 42 | 0 % / 71 / 36 | 0 % / 88 / 29 |
| 120 % | 70 % / 54 / 48 | 100 % / 49 / 53 | 98 % / 53 / 52 | 70 % / 54 / 48 | 0 % / 82 / 31 |
| 150 % | 100 % / 39 / 66 | 100 % / 36 / 71 | 100 % / 38 / 70 | 100 % / 39 / 66 | 50 % / 61 / 43 |

#### large account, fleet vs fleet

| Strength | Today | Both right | One right | Neutral | Both wrong |
|---|---|---|---|---|---|
| 60 % | 0 % / 100 / 22 | 0 % / 71 / 38 | 0 % / 99 / 30 | 0 % / 100 / 22 | 0 % / 100 / 20 |
| 70 % | 0 % / 87 / 29 | 0 % / 57 / 48 | 0 % / 80 / 41 | 0 % / 87 / 29 | 0 % / 93 / 27 |
| 85 % | 0 % / 67 / 41 | 100 % / 45 / 61 | 0 % / 61 / 55 | 0 % / 67 / 41 | 0 % / 74 / 36 |
| 100 % | 38 % / 53 / 53 | 100 % / 42 / 65 | 100 % / 49 / 62 | 38 % / 53 / 53 | 0 % / 65 / 42 |
| 120 % | 100 % / 39 / 69 | 100 % / 35 / 76 | 100 % / 38 / 74 | 100 % / 39 / 69 | 0 % / 60 / 46 |
| 150 % | 100 % / 27 / 93 | 100 % / 24 / 99 | 100 % / 26 / 98 | 100 % / 27 / 93 | 100 % / 45 / 62 |

#### large account, fleet vs defence

| Strength | Today | Both right | One right | Neutral | Both wrong |
|---|---|---|---|---|---|
| 60 % | 0 % / 100 / 16 | 0 % / 97 / 29 | 0 % / 100 / 22 | 0 % / 100 / 16 | 0 % / 100 / 15 |
| 70 % | 0 % / 100 / 22 | 0 % / 80 / 39 | 0 % / 100 / 30 | 0 % / 100 / 22 | 0 % / 100 / 20 |
| 85 % | 0 % / 92 / 32 | 0 % / 64 / 52 | 0 % / 85 / 44 | 0 % / 92 / 32 | 0 % / 100 / 28 |
| 100 % | 0 % / 74 / 43 | 0 % / 60 / 55 | 0 % / 70 / 51 | 0 % / 74 / 43 | 0 % / 90 / 34 |
| 120 % | 100 % / 56 / 59 | 100 % / 50 / 66 | 100 % / 54 / 64 | 100 % / 56 / 59 | 0 % / 85 / 37 |
| 150 % | 100 % / 38 / 84 | 100 % / 35 / 90 | 100 % / 37 / 89 | 100 % / 38 / 84 | 100 % / 63 / 52 |

### Nobody chose, or only one side did (middle account, fleet vs fleet)

| Attacker strength | Today = nobody chose | Only attacker chose | Only defender chose |
|---|---|---|---|
| 60 % | 0 % / 100 / 20 | 0 % / 94 / 29 | 0 % / 100 / 20 |
| 70 % | 0 % / 94 / 28 | 0 % / 72 / 38 | 0 % / 94 / 28 |
| 85 % | 0 % / 69 / 41 | 0 % / 55 / 51 | 0 % / 69 / 41 |
| 100 % | 47 % / 54 / 53 | 100 % / 47 / 60 | 0 % / 60 / 47 |
| 120 % | 100 % / 39 / 71 | 100 % / 39 / 71 | 100 % / 51 / 56 |
| 150 % | 100 % / 25 / 100 | 100 % / 25 / 100 | 100 % / 35 / 79 |

### The much weaker player: 10 to 45 % strength

Each cell: attacker wins / attacker losses % / defender losses %. Intel = weak-point intel level 3.

#### small account, fleet vs fleet

| Strength | Today | Both right | Both right + intel |
|---|---|---|---|
| 10 % | 0 % / 100 / 0.7 | 0 % / 100 / 1.3 | 0 % / 100 / 1.6 |
| 20 % | 0 % / 100 / 2.8 | 0 % / 100 / 5.1 | 0 % / 100 / 6.1 |
| 30 % | 0 % / 100 / 6.2 | 0 % / 100 / 11.1 | 0 % / 100 / 13.3 |
| 45 % | 0 % / 100 / 13.7 | 0 % / 90 / 24.1 | 0 % / 82 / 27.9 |
| 60 % | 0 % / 91 / 23.6 | 0 % / 65 / 38.0 | 0 % / 59 / 42.8 |
| 70 % | 0 % / 77 / 30.5 | 0 % / 54 / 47.2 | 0 % / 51 / 50.4 |
| 75 % | 0 % / 71 / 34.0 | 0 % / 50 / 51.5 | 4 % / 47 / 53.9 |

#### small account, fleet vs defence

| Strength | Today | Both right | Both right + intel |
|---|---|---|---|
| 10 % | 0 % / 100 / 0.5 | 0 % / 100 / 0.9 | 0 % / 100 / 1.0 |
| 20 % | 0 % / 100 / 1.6 | 0 % / 100 / 2.9 | 0 % / 100 / 3.5 |
| 30 % | 0 % / 100 / 3.6 | 0 % / 100 / 6.5 | 0 % / 100 / 7.7 |
| 45 % | 0 % / 100 / 8.0 | 0 % / 88 / 14.1 | 0 % / 80 / 16.3 |
| 60 % | 0 % / 90 / 13.9 | 0 % / 64 / 22.0 | 0 % / 58 / 24.7 |
| 70 % | 0 % / 74 / 18.0 | 0 % / 52 / 27.5 | 0 % / 49 / 29.3 |
| 75 % | 0 % / 70 / 19.7 | 0 % / 49 / 29.7 | 0 % / 47 / 31.2 |

#### middle account, fleet vs fleet

| Strength | Today | Both right | Both right + intel |
|---|---|---|---|
| 10 % | 0 % / 100 / 0.8 | 0 % / 100 / 1.2 | 0 % / 100 / 1.5 |
| 20 % | 0 % / 100 / 2.6 | 0 % / 100 / 4.3 | 0 % / 100 / 5.1 |
| 30 % | 0 % / 100 / 5.5 | 0 % / 100 / 9.3 | 0 % / 100 / 11.1 |
| 45 % | 0 % / 100 / 11.6 | 0 % / 100 / 21.0 | 0 % / 100 / 25.1 |
| 60 % | 0 % / 100 / 20.2 | 0 % / 75 / 37.0 | 0 % / 65 / 43.2 |
| 70 % | 0 % / 94 / 28.2 | 0 % / 58 / 48.8 | 0 % / 54 / 52.7 |
| 75 % | 0 % / 85 / 32.1 | 0 % / 53 / 54.2 | 7 % / 50 / 57.3 |

#### middle account, fleet vs defence

| Strength | Today | Both right | Both right + intel |
|---|---|---|---|
| 10 % | 0 % / 100 / 0.7 | 0 % / 100 / 1.0 | 0 % / 100 / 1.2 |
| 20 % | 0 % / 100 / 2.1 | 0 % / 100 / 3.3 | 0 % / 100 / 3.8 |
| 30 % | 0 % / 100 / 3.7 | 0 % / 100 / 6.5 | 0 % / 100 / 7.7 |
| 45 % | 0 % / 100 / 8.1 | 0 % / 100 / 14.6 | 0 % / 100 / 17.5 |
| 60 % | 0 % / 100 / 14.1 | 0 % / 97 / 25.4 | 0 % / 85 / 29.7 |
| 70 % | 0 % / 100 / 19.1 | 0 % / 77 / 33.4 | 0 % / 71 / 36.2 |
| 75 % | 0 % / 100 / 21.7 | 0 % / 68 / 37.5 | 0 % / 65 / 39.6 |

#### large account, fleet vs fleet

| Strength | Today | Both right | Both right + intel |
|---|---|---|---|
| 10 % | 0 % / 100 / 1.2 | 0 % / 100 / 1.8 | 0 % / 100 / 2.0 |
| 20 % | 0 % / 100 / 3.2 | 0 % / 100 / 5.1 | 0 % / 100 / 5.9 |
| 30 % | 0 % / 100 / 6.1 | 0 % / 100 / 10.2 | 0 % / 100 / 11.9 |
| 45 % | 0 % / 100 / 12.3 | 0 % / 100 / 22.3 | 0 % / 94 / 26.3 |
| 60 % | 0 % / 100 / 21.7 | 0 % / 71 / 37.7 | 0 % / 63 / 43.3 |
| 70 % | 0 % / 87 / 29.2 | 0 % / 57 / 48.2 | 0 % / 53 / 52.2 |
| 75 % | 0 % / 80 / 33.1 | 0 % / 52 / 53.6 | 0 % / 49 / 56.5 |

#### large account, fleet vs defence

| Strength | Today | Both right | Both right + intel |
|---|---|---|---|
| 10 % | 0 % / 100 / 1.1 | 0 % / 100 / 1.5 | 0 % / 100 / 1.6 |
| 20 % | 0 % / 100 / 2.5 | 0 % / 100 / 4.1 | 0 % / 100 / 4.6 |
| 30 % | 0 % / 100 / 4.7 | 0 % / 100 / 8.0 | 0 % / 100 / 9.2 |
| 45 % | 0 % / 100 / 9.4 | 0 % / 100 / 16.5 | 0 % / 100 / 19.5 |
| 60 % | 0 % / 100 / 16.0 | 0 % / 97 / 29.4 | 0 % / 88 / 34.6 |
| 70 % | 0 % / 100 / 21.7 | 0 % / 80 / 39.4 | 0 % / 74 / 43.1 |
| 75 % | 0 % / 100 / 25.1 | 0 % / 73 / 44.4 | 0 % / 69 / 47.2 |

### Splitting one fleet into waves to look weak (middle account)

Each cell: attacker losses % / defender losses %, all waves together.

#### fleet vs fleet

| Total strength | Types | 1 wave | 2 waves | 3 waves | 5 waves |
|---|---|---|---|---|---|
| 85 % | today | 69 / 41 | 100 / 22 | 100 / 15 | 100 / 10 |
| 85 % | right | 45 / 63 | 95 / 44 | 100 / 29 | 100 / 18 |
| 100 % | today | 54 / 53 | 100 / 31 | 100 / 21 | 100 / 14 |
| 100 % | right | 42 / 67 | 78 / 64 | 100 / 42 | 100 / 25 |
| 120 % | today | 40 / 72 | 89 / 49 | 100 / 31 | 100 / 19 |
| 120 % | right | 35 / 79 | 58 / 80 | 86 / 69 | 100 / 38 |
| 150 % | today | 25 / 100 | 62 / 80 | 94 / 56 | 100 / 32 |
| 150 % | right | 23 / 100 | 34 / 100 | 58 / 100 | 93 / 72 |
| 200 % | today | 14 / 100 | 32 / 100 | 57 / 100 | 95 / 68 |
| 200 % | right | 13 / 100 | 23 / 100 | 31 / 100 | 56 / 100 |

#### fleet vs defence

| Total strength | Types | 1 wave | 2 waves | 3 waves | 5 waves |
|---|---|---|---|---|---|
| 85 % | today | 90 / 28 | 100 / 15 | 100 / 10 | 100 / 8 |
| 85 % | right | 60 / 43 | 100 / 27 | 100 / 18 | 100 / 13 |
| 100 % | today | 71 / 36 | 100 / 20 | 100 / 14 | 100 / 10 |
| 100 % | right | 58 / 46 | 99 / 39 | 100 / 26 | 100 / 17 |
| 120 % | today | 54 / 49 | 100 / 30 | 100 / 20 | 100 / 13 |
| 120 % | right | 49 / 53 | 82 / 56 | 100 / 37 | 100 / 23 |
| 150 % | today | 39 / 66 | 91 / 48 | 100 / 32 | 100 / 19 |
| 150 % | right | 36 / 72 | 62 / 71 | 90 / 63 | 100 / 36 |
| 200 % | today | 24 / 99 | 55 / 82 | 92 / 60 | 100 / 35 |
| 200 % | right | 21 / 100 | 43 / 98 | 58 / 97 | 93 / 73 |

# GC-COMBAT-HONOR-001: honour points and the titan

Own flag `GC_COMBAT_HONOR` = `off` (default) | `test` | `on`, read per call; `test` = only attackers in
`GC_COMBAT_HONOR_USER_IDS`. Works with or without the weapon and shield types. All rules and numbers are in
`game/combat_honor.py`, tables in migration `194_combat_honor.sql`, tests in `tests/test_combat_honor.py`.

## The rule

The total scores of both players are compared when the fleet leaves, with the same function as the noob
protection (`get_noob_protection_status`). The attacker therefore gets what the warning said.

| Target | Honour of the attacker |
|---|---|
| active player below 50 % of the own score | -10 |
| active player from 80 % of the own score on | +5, once per opponent in 24 hours |
| in between, inactive player, bot, AI empire, world boss, pirate base | no change |

- Honour stays between -100 and +30. Everybody starts at 0.
- +5 needs a real fight: the attacking fleet has at least half of the defender's strength and shots were fired.
- Below -25 (after three bad attacks from 0) the next attack on a clearly weaker active player meets a
  **titan** on the defender's side: 40 % of the attacker's hits are taken by the titan and the defenders land
  50 % more hits. After that fight the honour is back to 0.
- The titan is no unit. It cannot be shot, takes no loot, adds no losses. The ships it shot (a third of the
  attacker's losses, because hits rose from 100 to 150 %) do not count as kills for the defender, neither in
  the ranking nor in an alliance war. Debris is unchanged: every lost ship leaves debris.
- The titan does not come for a one-ship attack: the attacking fleet must be worth at least 50 % of the biggest
  fleet that cost honour since the last titan. Otherwise one cheap ship would clear the account.
- He does not come either if the defender has no units or less than 8 % of the attacker's strength. He could
  not change anything there, and the honour stays low until a fight in which he can.
- Exactly once per fight: the row of the attack is settled in the arrival transaction with
  `resolved_at IS NULL`, under a lock on the attacker's honour row. Fleets sent before the flag was on have no row
  and never touch honour.

Report `metadata.honor`: the attacker sees `{before, change, after, target, titan}`, the defender only
`{titan: {tank_pct, boost_pct, boss_key}}` when one came. The public hall of fame stores nothing of it.

## What it can and cannot do

- It makes the fourth raid in a row expensive. At 45 % strength the attacker's losses more than double and
  the defender keeps part of the fleet. From about 60 to 70 % on, the attacker can lose the fight.
- At 10 to 20 % strength the defender still loses everything, with or without a titan.
- With the right types of the defender on top, the titan can turn fights from about 60 % strength on.
- The first three raids on weaker players are not slowed down at all. Attacks on equal players in between
  pay them back: two real fights against different equal opponents per raid.
- The attacker can plan the titan fight and pick a target that is just weak enough. The minimum fleet value
  limits that, it does not remove it.
- The score decides who is weaker, not the fleet. A player with a high score and no fleet is not protected.
- A second account with a similar score can feed +5 per day. That needs a real fight with real losses each time.

## Calculated figures

The titan takes 40 % of the attacker's hits and adds 50 % to the defender's.
Each cell: attacker wins / attacker losses % / defender losses %.

### small account, defender with a fleet

| Defender strength | Today | With titan | Defender's types right | Types right + titan |
|---|---|---|---|---|
| 10 % | 100 % / 0.7 / 100 | 100 % / 1.8 / 100 | 100 % / 1.3 / 100 | 100 % / 3.2 / 100 |
| 20 % | 100 % / 2.8 / 100 | 100 % / 7.0 / 100 | 100 % / 5.2 / 100 | 100 % / 12.3 / 100 |
| 30 % | 100 % / 6.1 / 100 | 100 % / 15.1 / 100 | 100 % / 11.2 / 100 | 100 % / 26.0 / 81 |
| 45 % | 100 % / 13.5 / 100 | 100 % / 30.3 / 72 | 100 % / 24.1 / 90 | 100 % / 46.3 / 50 |
| 60 % | 100 % / 23.6 / 91 | 100 % / 45.7 / 51 | 100 % / 38.1 / 65 | 6 % / 66.1 / 34 |
| 70 % | 100 % / 30.6 / 77 | 88 % / 55.2 / 42 | 100 % / 46.8 / 54 | 0 % / 77.9 / 27 |

### small account, defender with defence

| Defender strength | Today | With titan | Defender's types right | Types right + titan |
|---|---|---|---|---|
| 10 % | 100 % / 0.7 / 100 | 100 % / 2.1 / 100 | 100 % / 1.6 / 100 | 100 % / 4.2 / 100 |
| 20 % | 100 % / 3.7 / 100 | 100 % / 9.7 / 97 | 100 % / 7.1 / 100 | 100 % / 16.3 / 70 |
| 30 % | 100 % / 8.8 / 100 | 100 % / 18.8 / 64 | 100 % / 15.1 / 79 | 100 % / 28.0 / 46 |
| 45 % | 100 % / 17.7 / 71 | 100 % / 31.5 / 41 | 100 % / 27.1 / 52 | 100 % / 45.8 / 29 |
| 60 % | 100 % / 26.4 / 53 | 100 % / 44.7 / 30 | 100 % / 38.8 / 38 | 10 % / 63.5 / 20 |
| 70 % | 100 % / 32.1 / 45 | 92 % / 53.5 / 24 | 100 % / 46.6 / 31 | 0 % / 75.7 / 16 |

### middle account, defender with a fleet

| Defender strength | Today | With titan | Defender's types right | Types right + titan |
|---|---|---|---|---|
| 10 % | 100 % / 0.8 / 100 | 100 % / 1.7 / 100 | 100 % / 1.2 / 100 | 100 % / 2.9 / 100 |
| 20 % | 100 % / 2.6 / 100 | 100 % / 5.8 / 100 | 100 % / 4.4 / 100 | 100 % / 10.5 / 100 |
| 30 % | 100 % / 5.2 / 100 | 100 % / 12.5 / 100 | 100 % / 9.5 / 100 | 100 % / 23.8 / 99 |
| 45 % | 100 % / 11.5 / 100 | 100 % / 28.7 / 87 | 100 % / 21.0 / 100 | 100 % / 48.6 / 54 |
| 60 % | 100 % / 20.4 / 100 | 100 % / 47.5 / 55 | 100 % / 37.3 / 75 | 0 % / 76.2 / 33 |
| 70 % | 100 % / 28.0 / 95 | 23 % / 60.2 / 43 | 100 % / 48.5 / 58 | 0 % / 96.7 / 25 |

### middle account, defender with defence

| Defender strength | Today | With titan | Defender's types right | Types right + titan |
|---|---|---|---|---|
| 10 % | 100 % / 0.9 / 100 | 100 % / 2.4 / 100 | 100 % / 1.7 / 100 | 100 % / 4.5 / 100 |
| 20 % | 100 % / 3.8 / 100 | 100 % / 8.9 / 100 | 100 % / 6.7 / 100 | 100 % / 17.0 / 100 |
| 30 % | 100 % / 8.1 / 100 | 100 % / 20.7 / 99 | 100 % / 15.3 / 100 | 100 % / 35.5 / 66 |
| 45 % | 100 % / 19.0 / 100 | 100 % / 41.6 / 57 | 100 % / 34.2 / 73 | 90 % / 64.2 / 37 |
| 60 % | 100 % / 33.1 / 76 | 32 % / 62.3 / 38 | 100 % / 52.2 / 50 | 0 % / 97.3 / 23 |
| 70 % | 100 % / 42.0 / 61 | 0 % / 78.8 / 29 | 3 % / 65.6 / 39 | 0 % / 100.0 / 17 |

### large account, defender with a fleet

| Defender strength | Today | With titan | Defender's types right | Types right + titan |
|---|---|---|---|---|
| 10 % | 100 % / 1.2 / 100 | 100 % / 2.2 / 100 | 100 % / 1.8 / 100 | 100 % / 3.4 / 100 |
| 20 % | 100 % / 3.2 / 100 | 100 % / 6.5 / 100 | 100 % / 5.1 / 100 | 100 % / 11.1 / 100 |
| 30 % | 100 % / 6.1 / 100 | 100 % / 13.5 / 100 | 100 % / 10.3 / 100 | 100 % / 24.3 / 93 |
| 45 % | 100 % / 12.4 / 100 | 100 % / 29.4 / 82 | 100 % / 22.3 / 100 | 100 % / 47.7 / 54 |
| 60 % | 100 % / 21.7 / 100 | 100 % / 46.8 / 55 | 100 % / 37.7 / 72 | 0 % / 72.0 / 34 |
| 70 % | 100 % / 29.2 / 87 | 2 % / 58.7 / 43 | 100 % / 48.2 / 57 | 0 % / 88.4 / 26 |

### large account, defender with defence

| Defender strength | Today | With titan | Defender's types right | Types right + titan |
|---|---|---|---|---|
| 10 % | 100 % / 1.5 / 100 | 100 % / 3.0 / 100 | 100 % / 2.4 / 100 | 100 % / 4.6 / 100 |
| 20 % | 100 % / 4.4 / 100 | 100 % / 9.0 / 100 | 100 % / 7.0 / 100 | 100 % / 15.5 / 100 |
| 30 % | 100 % / 8.4 / 100 | 100 % / 19.2 / 100 | 100 % / 14.3 / 100 | 100 % / 34.9 / 85 |
| 45 % | 100 % / 17.3 / 100 | 100 % / 42.0 / 73 | 100 % / 32.1 / 96 | 100 % / 67.1 / 45 |
| 60 % | 100 % / 31.3 / 97 | 0 % / 65.8 / 46 | 100 % / 53.7 / 62 | 0 % / 97.9 / 27 |
| 70 % | 100 % / 42.0 / 78 | 0 % / 81.7 / 35 | 0 % / 68.1 / 48 | 0 % / 100.0 / 20 |

# GC-FLEET-EVADE-001: the stationed fleet escapes

Own flag `GC_FLEET_EVADE` = `off` (default) | `test` | `on`, read per call; `test` = only defenders in
`GC_FLEET_EVADE_USER_IDS`. Rules and numbers in `game/fleet_evade.py`, tables in migration
`195_fleet_evade.sql`, tests in `tests/test_fleet_evade.py`.

## The rule

The owner chooses per planet what the fleet there does when an attack arrives:

| Mode | The fleet leaves when | Fuel |
|---|---|---|
| `defend` (default) | never | - |
| `evade_stronger` | the attacker is more than 50 % stronger than fleet and defences together | 2 x normal |
| `evade_always` | every serious attack | 5 x normal |

- Strength is the same number as above: square root of (attack x shields and hulls), research included. The
  number of ships does not matter.
- An attack is not serious below 10 % of the strength of fleet and defences, or if its guns could remove less than
  2 % of their shields and hulls in a whole fight (this one matters for unarmed haulers, whose strength is 0).
  Such attacks never start the fleet, so tiny waves burn no fuel.
- Target is the nearest other own planet (distance, then lowest id). Normal distance, fuel and flight time
  functions at full speed.
- Not enough fuel on the planet or no other planet: the fleet stays and fights as today. The production since the
  owner's last visit counts as fuel.
- Decided once, when the attack arrives, in the transaction of the fight and before it. If anything in it fails, it
  is undone and the fleet fights.
- The fleet becomes an ordinary visible `deploy` flight, without cargo. The owner can recall it like any other; the
  fuel is not refunded. It needs no free fleet slot, but occupies one while it flies.
- Defences, troops and resources stay. The attack goes on, loot and debris rules are unchanged.

## Which attacks count

| Attack | Applies? | Why |
|---|---|---|
| player attack on a planet | yes | fights the stationed fleet |
| pirate and AI attack on a player's planet | yes | same mission and same arrival code |
| attack on a pirate base, world boss or expedition fight | no | the stationed fleet does not take part |
| spying, transport, recycling | no | no fight with the fleet |
| attack during vacation mode | no | turned back before, as today |
| holding fleets of allies | not moved | they are separate flights and do not take part in planet fights |

Bots have no setting and always defend.

## What each side sees

- Before the fight the attacker sees nothing: spy report and send preview are the same for every mode (tested).
- Afterwards both reports have `metadata.evade` = `{mode, ships, fuel, target_coords}` and a text line. The
  attacker's report has no `target_coords`. The flight itself is as visible on radar as every other flight.
- If the fleet wanted to leave but could not, only the owner's report has `metadata.evade_failed` =
  `{mode, reason: "no_planet" | "not_enough_fuel", fuel_needed, fuel_have}`.
- The public hall of fame stores nothing of it.

## Together with honour points, titan and weak-point intel

- **Attack on a clearly weaker player: still -10.** The attack was sent and the planet is still robbed. If an escape
  made it free, the setting would protect the bully's honour.
- **Attack on an equal or stronger player: no +5.** Nobody fought that fleet. Otherwise two friends could collect
  honour without losing a ship.
- **Titan:** he helps the defences that stayed. If nothing stayed, there is no fight, he does not come and the honour
  is not reset to 0; it drops by 10 as usual.
- **Weak-point intel** is not used up when the fleet escaped, because its holder did not meet the fleet.
- **Weapon and shield types** count for the defences that stay; the strength in the report is then measured
  against them alone.

## Weak points found

- **The defences pay.** Without the fleet they fall much faster. Against an attacker of equal strength a middle
  account loses about 43 % of everything when the fleet stays, but all defences when it leaves. `evade_always` is
  good for expensive or unarmed fleets, not for a strong planet. `evade_stronger` avoids that, because it only
  leaves fights that are nearly lost anyway.
- **An empty colony can be destroyed.** A colony without ships and defences can be wiped out with a planet breaker, as
  today. After an escape that is reached sooner. The escaped fleet survives and flies on (tested). Today every *other* flight that started
  from a destroyed colony is deleted with it; that is old behaviour and was not changed.
- **Burning fuel is still possible, but not cheap.** An attack of 10 % strength or more starts an
  `evade_always` fleet at five times the fuel. Per attack only one start, and after that the fleet is gone from there.
- **It can be followed.** The new planet may be weaker. Its own setting applies to the next attack.
- **Fuel can be robbed first.** A first attack that takes the fuel makes the second one hit a fleet that cannot leave.
  An attack that starts the fleet anyway cannot do that, a very small one with haulers wins nothing.
- **Production:** if the stored fuel is too low, the production since the last visit is booked at that moment. The
  attacker can then rob that production too, and it does not count for the owner's daily production goals.

## Calculated figures

Planet with a fleet and defences. Strength of the attacker compared with both together.

### small account

| Attacker strength | evade_stronger | evade_always | Fleet stays: attacker / defender losses % | Fleet gone: attacker / defence losses % |
|---|---|---|---|---|
| 5 % | fights | fights | 100 / 0.2 | 100 / 0.9 |
| 9 % | fights | fights | 100 / 0.4 | 100 / 2.5 |
| 15 % | fights | leaves | 100 / 1.3 | 100 / 7.2 |
| 50 % | fights | leaves | 100 / 13.1 | 31 / 41.5 |
| 100 % | fights | leaves | 51 / 39.0 | 12 / 83.9 |
| 140 % | fights | leaves | 33 / 58.6 | 7 / 100.0 |
| 160 % | leaves | leaves | 28 / 68.2 | 5 / 100.0 |
| 200 % | leaves | leaves | 20 / 86.8 | 3 / 100.0 |
| 300 % | leaves | leaves | 9 / 100.0 | 2 / 100.0 |

### middle account

| Attacker strength | evade_stronger | evade_always | Fleet stays: attacker / defender losses % | Fleet gone: attacker / defence losses % |
|---|---|---|---|---|
| 5 % | fights | fights | 100 / 0.3 | 100 / 0.9 |
| 9 % | fights | fights | 100 / 0.6 | 100 / 2.7 |
| 15 % | fights | leaves | 100 / 1.2 | 100 / 6.1 |
| 50 % | fights | leaves | 100 / 11.5 | 48 / 53.4 |
| 100 % | fights | leaves | 61 / 43.6 | 13 / 100.0 |
| 140 % | fights | leaves | 36 / 74.8 | 7 / 100.0 |
| 160 % | leaves | leaves | 28 / 92.2 | 6 / 100.0 |
| 200 % | leaves | leaves | 18 / 100.0 | 4 / 100.0 |
| 300 % | leaves | leaves | 8 / 100.0 | 2 / 100.0 |

### large account

| Attacker strength | evade_stronger | evade_always | Fleet stays: attacker / defender losses % | Fleet gone: attacker / defence losses % |
|---|---|---|---|---|
| 5 % | fights | fights | 100 / 0.6 | 100 / 1.5 |
| 9 % | fights | fights | 100 / 1.0 | 100 / 3.5 |
| 15 % | fights | leaves | 100 / 1.8 | 100 / 8.0 |
| 50 % | fights | leaves | 100 / 13.2 | 45 / 71.1 |
| 100 % | fights | leaves | 60 / 48.4 | 12 / 100.0 |
| 140 % | fights | leaves | 35 / 80.4 | 7 / 100.0 |
| 160 % | leaves | leaves | 27 / 96.8 | 5 / 100.0 |
| 200 % | leaves | leaves | 17 / 100.0 | 4 / 100.0 |
| 300 % | leaves | leaves | 8 / 100.0 | 2 / 100.0 |

### Fuel of one emergency start

Without fuel research, full speed, to the nearest own planet.

| Account | Nearest own planet | Normal flight | evade_stronger | evade_always |
|---|---|---|---|---|
| small | same system | 88 | 176 | 440 |
| small | 10 systems away | 313 | 626 | 1 565 |
| small | next galaxy | 1 715 | 3 430 | 8 575 |
| middle | same system | 569 | 1 138 | 2 845 |
| middle | 10 systems away | 2 034 | 4 068 | 10 170 |
| middle | next galaxy | 11 143 | 22 286 | 55 715 |
| large | same system | 163 492 | 326 984 | 817 460 |
| large | 10 systems away | 585 043 | 1 170 086 | 2 925 215 |
| large | next galaxy | 3 205 715 | 6 411 430 | 16 028 575 |

# API of all three parts

| Call | Fields |
|---|---|
| `POST /api/fleet/send` | optional `combat_weapon`, `combat_shield` |
| `GET /api/combat-types?planet_id=` | `weapons`, `shields`, `rules`, `planet {weapon, shield, changed_at, changeable_at, can_change}` |
| `POST /api/combat-types/planet` | send `planet_id`, `weapon`, `shield` (both needed, `null` = none); 409 `combat_types_cooldown` |
| `GET /api/combat-types/target?planet_id=` | `intel {level, expires_at}` or null, `types` or null |
| `GET /api/combat-honor` | `honor`, `titan_ready`, `rules` |
| `/api/fleet/preview`, mission attack | `honor {honor, expected_before, target, change, titan_expected, warning, warning_key, rules}` |
| `GET /api/fleet-evade?planet_id=` | `modes [{key, fuel_factor, name_key, hint_key}]`, `rules`, `planet` |
| `POST /api/fleet-evade/planet` | send `planet_id`, `mode`; answers with `planet` |
| combat simulator | optional `attacker_types`, `defender_types` = `{weapon, shield}`, `honor` = `{before, target}`; `target` = `weaker`, `equal_or_stronger` or `other` |

`planet` of the escape rule: `{planet_id, mode, ships, fuel_have, target {target_planet_id, target_name, target_coords,
flight_seconds}, emergency_start {evade_stronger, evade_always: {fuel_cost, enough, problem}}}`; `problem` is null,
`no_planet` or `not_enough_fuel`. With a flag off its routes answer 404 and its fields are missing.

PostgreSQL: `.github/workflows/fairness-pg.yml` runs all migrations and `tests/test_gc_pg_fairness.py` on a real server
with all three flags on, including workers, attackers and the owner acting at the same moment. Every attack locks the
planet and then its movement before it reads the defender (GC-COMBAT-ONCE-001, `tests/test_gc_pg_combat_resolve_once.py`).
