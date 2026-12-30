-- GC-SHOP-MAIL-001: which paid orders still need their confirmation mail. No mail address is stored here.
CREATE TABLE IF NOT EXISTS shop_order_mails (
    order_id INTEGER PRIMARY KEY REFERENCES shop_orders(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'waiting',
    fails INTEGER NOT NULL DEFAULT 0,
    created_at BIGINT NOT NULL DEFAULT 0,
    next_at BIGINT NOT NULL DEFAULT 0,
    sent_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_shop_order_mails_due ON shop_order_mails (status, next_at);
