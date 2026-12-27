# Discord games (GC-DISCORD-GAMES-001)

Players earn Timekeeper in Discord. Nothing takes a stake, because Timekeeper can be bought.

| Command (German name) | What it does | Reward |
|---|---|---|
| `/daily` (`/tagesbonus`) | once per day | 10 min |
| `/quiz` | one question per day, one try | 10 min if correct |
| `/hunt` (`/jagd`) | 3 asteroids on a 4 x 4 field, 6 shots | 5 / 10 / 15 min for 1 / 2 / 3 hits |
| weekly task | play on 5 days of a week, paid automatically | 60 min |
| `/progress` (`/stand`) | what is still open today | |
| `/panel` (`/tafel`) | administrators: posts the game buttons | |
| `/giveaway` (`/verlosung`) | administrators: starts a giveaway | chosen at the start |

At most 5 h 5 min per player in an ordinary week, giveaways not included. The day changes at midnight in Berlin.

## Holidays

Every game pays double (the weekly task does not), and the daily bonus brings a gift on top.

| Day | Gift |
|---|---|
| New Year's Eve | 2 h |
| New Year's Day | 3 h |
| Christmas Eve | 2 h |
| 25 and 26 December | 1 h each |
| Easter Sunday and Monday | 1 h each |
| Valentine's Day, Halloween, 6 December | 1 h each |

On New Year's Eve and New Year's Day the asteroid hunt becomes a fireworks hunt.
The calendar is `HOLIDAYS` in `game/discord_games.py`.

## Who may play

A game account that is connected to Discord and not banned, with a Discord account at least 14 days
old. Every reward exists once per day for the game account and once for the Discord account.

## How it works

Discord calls `POST /api/discord/interactions`; every request is checked against the public key.
No bot process is needed. The maintenance worker draws due giveaways and posts the winners.

- `game/discord_games.py`: rules, limits, payouts
- `game/discord_games_quiz.py`: questions, mostly read from the live game catalogs
- `game/discord_interactions.py`: Discord messages in German and English
- `migrations/191_discord_games.sql`

## Turning it on

One Discord application has exactly one interactions address, so one application serves one universe.

1. Set `DISCORD_PUBLIC_KEY`, `DISCORD_GAMES_GUILD_ID` and `GC_DISCORD_GAMES=on`, then deploy.
   `DISCORD_CLIENT_ID` and `DISCORD_BOT_TOKEN` must be set too.
2. In the Discord developer portal enter `https://<host>/api/discord/interactions` as the
   interactions endpoint URL. Discord tests it while saving, so step 1 comes first.
3. Invite the application with the scopes `bot` and `applications.commands`. In the channels with
   giveaways the bot needs View Channel and Send Messages.
4. Run `python scripts/register_discord_games.py`, check the output, then run it with `--apply`.
5. Optional: set `DISCORD_GAMES_CHANNEL_DE` and `DISCORD_GAMES_CHANNEL_EN`, then use `/panel` in both.

Without `GC_DISCORD_GAMES=on` the address answers 404 and nothing is paid out.
