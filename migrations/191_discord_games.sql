-- GC-DISCORD-GAMES-001: daily bonus, quiz, asteroid hunt, weekly task and giveaways played in Discord.
-- One claim per kind and period, for the game account AND for the Discord account,
-- so relinking a Discord account cannot pay out twice.
-- No rewards are granted during migration.
CREATE TABLE IF NOT EXISTS discord_game_claims (
    kind TEXT NOT NULL,
    period TEXT NOT NULL,
    player_id INTEGER NOT NULL,
    discord_id TEXT NOT NULL,
    reward_sec INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (kind, period, player_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_discord_game_claims_discord
    ON discord_game_claims(kind, period, discord_id);
CREATE INDEX IF NOT EXISTS idx_discord_game_claims_player
    ON discord_game_claims(player_id, period);

CREATE TABLE IF NOT EXISTS discord_hunts (
    day TEXT NOT NULL,
    player_id INTEGER NOT NULL,
    discord_id TEXT NOT NULL,
    asteroids TEXT NOT NULL,
    shots TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL,
    PRIMARY KEY (day, player_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_discord_hunts_discord
    ON discord_hunts(day, discord_id);

CREATE TABLE IF NOT EXISTS discord_giveaways (
    id TEXT PRIMARY KEY,
    channel_id TEXT NOT NULL,
    message_id TEXT,
    lang TEXT NOT NULL,
    title TEXT NOT NULL,
    prize_sec INTEGER NOT NULL,
    winners INTEGER NOT NULL,
    ends_at INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    announced INTEGER NOT NULL DEFAULT 0,
    announce_tries INTEGER NOT NULL DEFAULT 0,
    created_by TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_discord_giveaways_due
    ON discord_giveaways(status, ends_at);

CREATE TABLE IF NOT EXISTS discord_giveaway_entries (
    giveaway_id TEXT NOT NULL,
    player_id INTEGER NOT NULL,
    discord_id TEXT NOT NULL,
    won INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (giveaway_id, player_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_discord_giveaway_entries_discord
    ON discord_giveaway_entries(giveaway_id, discord_id);
