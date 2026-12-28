-- GC-DISCORD-ASK-001: the player ticked "no Discord", so the sign-in reminder stays away.
ALTER TABLE users ADD COLUMN discord_ask_off INTEGER NOT NULL DEFAULT 0;
