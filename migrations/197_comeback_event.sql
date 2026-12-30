-- GC-COMEBACK-001: comeback event with daily gifts, a welcome back package and a farewell gift.
-- Additive only. No gifts are granted during migration.
CREATE TABLE IF NOT EXISTS comeback_events (
    event_key TEXT PRIMARY KEY,
    started_at INTEGER NOT NULL
);

-- Players who came back after a long break while the event was running.
CREATE TABLE IF NOT EXISTS comeback_returns (
    event_key TEXT NOT NULL,
    player_id INTEGER NOT NULL,
    last_seen INTEGER NOT NULL DEFAULT 0,
    returned_at INTEGER NOT NULL,
    PRIMARY KEY (event_key, player_id)
);

-- One row per collected gift. The slot limits how many missed days can be collected on one day.
CREATE TABLE IF NOT EXISTS comeback_claims (
    event_key TEXT NOT NULL,
    player_id INTEGER NOT NULL,
    gift TEXT NOT NULL,
    slot TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    reward TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (event_key, player_id, gift)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_comeback_claims_slot
    ON comeback_claims(event_key, player_id, slot);
