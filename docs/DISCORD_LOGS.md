# Discord logs (GC-DISCORD-LOGS-001)

Three German logs for the team. Nobody is pinged, and nothing is sent until the matching value is set.

| Log | Sent by | Example |
|---|---|---|
| New accounts | maintenance worker, every minute | 🆕 **Nova** · Beta · E-Mail · 28.12.2026 14:05 · Nr. 512 |
| Server members | maintenance worker, every 5 minutes | ➡️ **Nova** ist dem Server beigetreten |
| Git | GitHub Actions | 🔀 **New galaxy map** · #605 · von Gurgenbaba |

Use private channels: the first two logs name people.

## New accounts

The worker reads new rows of `users` by id. Registration does not know about the log, so Discord can
neither slow it down nor break it. An account appears one to two minutes after it was made.

- Up to 20 accounts share one message, at most 3 messages go out per minute.
- A mail address, IP address or Discord id is never sent.
- Game bots, admins, accounts without mail and Discord (made by scripts), test mail domains and the browser
  test accounts are left out. More names: `DISCORD_LOG_SKIP_NAMES`.
- The number continues from the accounts that exist at the first run. Those are not listed.
- A log line stays in Discord when the player deletes the account later. Delete it there by hand.

## Server members

The bot has no permanent connection, so the worker reads the member list and reports everyone who joined
since the last check. Leaving is only a number: names would need a stored copy of the member list.
Someone who joins and leaves within 5 minutes is not seen.

## Git

`.github/workflows/discord-git-log.yml` sends one line per merge into main and one per finished or failed
Railway deploy (Beta and UNI 1). It uses the pull request title, never a commit message, and removes mail
addresses, links, IP addresses and anything that looks like a token. A dead webhook shows up as a warning in
the run "Discord Git Log"; the run stays green so that it cannot hold back a deploy.

UNI 1 deploys are reported once the workflow file has reached the `u2/staging-runtime` branch.

## Settings

| Name | Where | Meaning |
|---|---|---|
| `DISCORD_LOG_ACCOUNTS_CHANNEL_ID` | Railway | channel for new accounts, empty = off |
| `DISCORD_LOG_MEMBERS_CHANNEL_ID` | Railway, only one universe | channel for members, empty = off |
| `DISCORD_LOG_SKIP_NAMES` | Railway, optional | beginnings of account names to leave out, comma separated |
| `GC_DISCORD_LOGS` | Railway, optional | `off` stops the first two logs |
| `DISCORD_GIT_WEBHOOK_URL` | GitHub Actions secret | webhook of the git channel, empty = off |

`DISCORD_BOT_TOKEN` and `DISCORD_GAMES_GUILD_ID` are the ones the Discord games already use.

After `off` the logs catch up on everything they missed. When Discord refuses a message the worker tries
again after 1, 2, 4 … up to 60 minutes and respects the wait time of a rate limit.

## Turning it on

1. Create private channels. In both log channels the bot needs View Channel and Send Messages.
2. For members: Discord developer portal, the application, Bot, switch on "Server Members Intent".
3. Set the channel ids in Railway and deploy. Each log starts with one line that says it is running.
4. For git: in the git channel create a webhook (Edit Channel, Integrations) and save its address as the
   GitHub Actions secret `DISCORD_GIT_WEBHOOK_URL`. Never put it into the repository or a chat.

Code: `game/discord_logs.py`, `game/discord_text.py`, `scripts/discord_git_log.py`,
`migrations/198_discord_logs.sql`.
