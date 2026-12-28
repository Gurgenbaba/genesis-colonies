-- GC-DISCORD-LOGS-001: how far the Discord log has reported registrations and server members.
-- Numbers only: no names, mail addresses or Discord ids. Accounts that exist now are not reported.
CREATE TABLE IF NOT EXISTS discord_log_state (
    kind TEXT PRIMARY KEY,
    reported_to BIGINT,
    seen_to BIGINT NOT NULL DEFAULT 0,
    seen_at BIGINT NOT NULL DEFAULT 0,
    total BIGINT NOT NULL DEFAULT 0,
    fails INTEGER NOT NULL DEFAULT 0,
    next_at BIGINT NOT NULL DEFAULT 0
);
