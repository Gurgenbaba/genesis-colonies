-- GC-COMBAT-HONOR-001: honour points for attacks. Inert while GC_COMBAT_HONOR is off.
CREATE TABLE IF NOT EXISTS player_combat_honor (
    player_id INTEGER NOT NULL,
    honor INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (player_id)
);

-- One row per attack that counts, written at departure and settled once at arrival.
-- fleet_value is TEXT because build costs of large fleets can exceed 64 bit.
CREATE TABLE IF NOT EXISTS combat_honor_fights (
    movement_id INTEGER NOT NULL,
    player_id INTEGER NOT NULL,
    target_player_id INTEGER NOT NULL,
    target TEXT NOT NULL,
    fleet_value TEXT NOT NULL DEFAULT '0',
    honor_change INTEGER,
    honor_after INTEGER,
    titan INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL,
    resolved_at INTEGER,
    PRIMARY KEY (movement_id)
);
CREATE INDEX IF NOT EXISTS idx_combat_honor_fights_player
    ON combat_honor_fights(player_id, movement_id);
CREATE INDEX IF NOT EXISTS idx_combat_honor_fights_target
    ON combat_honor_fights(target_player_id);
