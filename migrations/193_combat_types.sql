-- GC-COMBAT-TYPES-001: selectable weapon and shield types for player-versus-player combat.
-- Inert while GC_COMBAT_TYPES is off. Fleets already in flight keep NULL = nothing chosen.
-- GC-REQUIRES-TABLES: fleet_movements

-- Choice of the attacker, and a copy of the setting of the target planet at departure.
ALTER TABLE fleet_movements ADD COLUMN combat_weapon TEXT;
ALTER TABLE fleet_movements ADD COLUMN combat_shield TEXT;
ALTER TABLE fleet_movements ADD COLUMN combat_target_weapon TEXT;
ALTER TABLE fleet_movements ADD COLUMN combat_target_shield TEXT;

-- Setting of the defender. An own table, so that no planet payload changes.
CREATE TABLE IF NOT EXISTS planet_combat_types (
    planet_id INTEGER NOT NULL,
    player_id INTEGER NOT NULL,
    weapon TEXT,
    shield TEXT,
    weapon_ruled_out TEXT,
    shield_ruled_out TEXT,
    changed_at INTEGER NOT NULL,
    changeable_at INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (planet_id)
);
CREATE INDEX IF NOT EXISTS idx_planet_combat_types_player
    ON planet_combat_types(player_id);

-- Weak-point intel against exactly one opponent. Used up = expires_at 0; the row stays as the
-- record for the weekly limits.
CREATE TABLE IF NOT EXISTS player_combat_intel (
    player_id INTEGER NOT NULL,
    target_player_id INTEGER NOT NULL,
    level INTEGER NOT NULL CHECK (level BETWEEN 1 AND 3),
    source_report INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    PRIMARY KEY (player_id, target_player_id)
);
CREATE INDEX IF NOT EXISTS idx_player_combat_intel_target
    ON player_combat_intel(target_player_id, player_id);
