-- GC-FLEET-EVADE-001: what the stationed fleet does when an attack arrives. Inert while GC_FLEET_EVADE is off.
-- No row = defend, the behaviour before this feature. An own table, so that no planet payload changes.
CREATE TABLE IF NOT EXISTS planet_fleet_evade (
    planet_id INTEGER NOT NULL,
    player_id INTEGER NOT NULL,
    mode TEXT NOT NULL DEFAULT 'defend',
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (planet_id)
);
CREATE INDEX IF NOT EXISTS idx_planet_fleet_evade_player
    ON planet_fleet_evade(player_id);

-- One row per attack whose target fleet left. The primary key makes a second start impossible.
CREATE TABLE IF NOT EXISTS fleet_evade_events (
    attack_movement_id INTEGER NOT NULL,
    planet_id INTEGER NOT NULL,
    player_id INTEGER NOT NULL,
    evade_movement_id INTEGER NOT NULL,
    mode TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (attack_movement_id)
);
CREATE INDEX IF NOT EXISTS idx_fleet_evade_events_player
    ON fleet_evade_events(player_id);
