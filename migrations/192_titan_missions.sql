-- GC-TITAN-001: steerable titan missions, upgrades, mounted mods, salvage flights after a lost fleet.
-- The server replays every flight from its seed and the recorded inputs, so a run keeps its own configuration.
-- No rewards are granted during migration.
CREATE TABLE IF NOT EXISTS titan_progress (
    player_id INTEGER NOT NULL,
    boss_key TEXT NOT NULL,
    weapon INTEGER NOT NULL DEFAULT 0,
    armor INTEGER NOT NULL DEFAULT 0,
    engine INTEGER NOT NULL DEFAULT 0,
    core INTEGER NOT NULL DEFAULT 0,
    mods TEXT NOT NULL DEFAULT '{}',
    updated_at INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (player_id, boss_key)
);

CREATE TABLE IF NOT EXISTS titan_mods (
    player_id INTEGER NOT NULL,
    boss_key TEXT NOT NULL,
    mod_key TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (player_id, boss_key, mod_key)
);

CREATE TABLE IF NOT EXISTS titan_wallet (
    player_id INTEGER PRIMARY KEY,
    shards INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS titan_runs (
    id TEXT PRIMARY KEY,
    player_id INTEGER NOT NULL,
    boss_key TEXT NOT NULL,
    mission TEXT NOT NULL,
    tier INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'open',
    config TEXT NOT NULL DEFAULT '',
    ref TEXT NOT NULL DEFAULT '',
    started_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    grade TEXT NOT NULL DEFAULT '',
    points INTEGER NOT NULL DEFAULT 0,
    score INTEGER NOT NULL DEFAULT 0,
    full_loot INTEGER NOT NULL DEFAULT 0,
    result TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_titan_runs_player
    ON titan_runs(player_id, status, updated_at);

CREATE TABLE IF NOT EXISTS titan_best (
    player_id INTEGER NOT NULL,
    mission TEXT NOT NULL,
    tier_open INTEGER NOT NULL DEFAULT 1,
    points INTEGER NOT NULL DEFAULT 0,
    score INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (player_id, mission)
);

CREATE TABLE IF NOT EXISTS titan_salvage (
    player_id INTEGER NOT NULL,
    ref TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (player_id, ref)
);
