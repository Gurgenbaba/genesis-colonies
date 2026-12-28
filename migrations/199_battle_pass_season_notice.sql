-- GC-SEASON-001: seasons follow each other without a gap; remember that the "ends soon" message was sent.
ALTER TABLE battle_pass_seasons ADD COLUMN end_notice_sent INTEGER NOT NULL DEFAULT 0;
