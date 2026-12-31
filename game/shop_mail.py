"""
Confirmation mail for a paid order (GC-SHOP-MAIL-001).

fulfill_order() notes the order in the same transaction that credits it; the maintenance worker
sends the mail later, so a slow mail server can neither delay nor undo a purchase.
Off until GC_SHOP_CONFIRMATION_MAIL=1. Orders credited while it is off never get a mail.
Setup: docs/PAYMENT_SHOP.md
"""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone
from html import escape
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .config import _env_str
from .db import begin_write_transaction, commit, db, rollback, table_exists
from .i18n import get_player_locale, tr

logger = logging.getLogger(__name__)

TABLE = "shop_order_mails"
WAITING, SENT, GAVE_UP = "waiting", "sent", "gave_up"

PER_TICK = 10
CLAIM_SEC = 900  # longer than one send can take; after a crash the order is tried again
RETRY_MAX_SEC = 6 * 3600
NO_ADDRESS_RETRY_SEC = 6 * 3600
GIVE_UP_SEC = 14 * 86400

PROVIDER_NAMES = {"paypal": "PayPal", "stripe": "Stripe", "test": "Test"}


def enabled() -> bool:
    return _env_str("GC_SHOP_CONFIRMATION_MAIL").lower() in ("1", "on", "true", "yes")


def queue_order(order_id: int, *, conn, now: float) -> None:
    """Note a credited order. Runs inside the caller's transaction."""
    if not enabled() or not table_exists(conn, TABLE):
        return
    conn.execute(
        f"INSERT INTO {TABLE} (order_id, status, created_at, next_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(order_id) DO NOTHING;",
        (int(order_id), WAITING, int(now), int(now)),
    )


# ---- text -------------------------------------------------------------------

def _money(cents: int, currency: str) -> str:
    from .shop import _format_price

    return _format_price(int(cents), currency)


def _when(ts: Optional[float]) -> str:
    return datetime.fromtimestamp(float(ts or 0), timezone.utc).strftime("%d.%m.%Y %H:%M UTC")


def _legal_text(locale: str) -> List[str]:
    """Terms and withdrawal information in full: the buyer has to be able to keep them."""
    from .legal_panel import DOC_TERMS, DOC_WITHDRAWAL, LEGAL_DOCS

    parts: List[str] = []
    for doc in LEGAL_DOCS:
        if doc["id"] not in (DOC_TERMS, DOC_WITHDRAWAL):
            continue
        parts.append(f"# {tr(doc['title_key'], locale=locale)}")
        for section in doc["sections"]:
            parts.append(f"**{tr(section['title_key'], locale=locale)}**")
            parts.append(tr(section["body_key"], locale=locale))
    return parts


def _bold(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(text))


def build_mail(order: Mapping[str, Any], titles: Mapping[str, str], locale: str) -> Tuple[str, str, str]:
    """(subject, text, html) for one credited order. titles: sku -> locale key of its name."""
    from .shop import order_lines_from_order

    meta = order.get("metadata") or {}
    currency = str(order.get("currency") or "eur")

    def t(key: str, **fmt: object) -> str:
        return tr(key, locale=locale, **fmt)

    items = []
    for line in order_lines_from_order(order):
        key = line["title_key"] or titles.get(line["sku"], "")
        name = tr(key, default=line["sku"], locale=locale) if key else line["sku"]
        items.append(f"- {line['qty']} × {name}: {_money(line['list_cents'], currency)}")
    facts = [f"{t('shop_mail_order')}: {order['id']}", f"{t('shop_mail_date')}: {_when(order.get('paid_at'))}"]
    if int(order.get("discount_cents") or 0) > 0:
        facts.append(f"{t('shop_mail_discount')}: -{_money(order['discount_cents'], currency)}")
    facts.append(f"**{t('shop_mail_total')}: {_money(order['amount_cents'], currency)}**")
    facts.append(f"{t('shop_mail_paid_with')}: {PROVIDER_NAMES.get(order['provider'], order['provider'])}")

    parts = [t("shop_mail_lead"), "\n".join(items), "\n".join(facts), t("shop_mail_credited", when=_when(order.get("fulfilled_at")))]
    if meta.get("legal_ack"):
        parts.append(t("shop_mail_consent", when=_when(meta.get("legal_acked_at"))))
    parts += [tr("legal_imprint_provider_body", locale=locale), tr("legal_imprint_contact_body", locale=locale)]
    parts += _legal_text(locale)
    if meta.get("legal_text_version"):
        parts.append(t("shop_mail_version", version=meta["legal_text_version"]))

    subject = t("shop_mail_subject", order=order["id"])
    text = "\n\n".join(p.replace("**", "").removeprefix("# ") for p in [subject, *parts])
    body = "".join(
        f"<h2>{escape(p[2:])}</h2>" if p.startswith("# ") else f'<p style="white-space:pre-line">{_bold(p)}</p>'
        for p in parts
    )
    html = (
        f'<!DOCTYPE html><html lang="{locale}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width"></head>'
        '<body style="margin:0;background:#fff;color:#161616;font:15px/1.55 Arial,sans-serif">'
        f'<div style="max-width:620px;margin:auto;padding:24px 18px"><h1 style="font-size:22px">{escape(subject)}</h1>'
        f"{body}</div></body></html>"
    )
    return subject, text, html


# ---- sending ----------------------------------------------------------------

def _set(conn, order_id: int, **values: Any) -> None:
    begin_write_transaction(conn)
    columns = ", ".join(f"{name} = ?" for name in values)
    conn.execute(f"UPDATE {TABLE} SET {columns} WHERE order_id = ?;", (*values.values(), order_id))
    commit(conn)


def _claim(conn, row: Mapping[str, Any], now: int) -> bool:
    """Only one worker gets an order, also while two of them run during a deploy."""
    begin_write_transaction(conn)
    cur = conn.execute(
        f"UPDATE {TABLE} SET next_at = ? WHERE order_id = ? AND status = ? AND next_at = ?;",
        (now + CLAIM_SEC, row["order_id"], WAITING, row["next_at"]),
    )
    commit(conn)
    return cur.rowcount == 1


def _send_one(conn, row: Mapping[str, Any], now: int) -> str:
    from .mail import send_mail
    from .shop import get_order, get_product, order_lines_from_order

    order_id = int(row["order_id"])
    if now - int(row["created_at"]) > GIVE_UP_SEC:
        _set(conn, order_id, status=GAVE_UP)
        logger.error("shop mail for order %s given up: not delivered within 14 days", order_id)
        return GAVE_UP
    order = get_order(order_id, conn=conn)
    user = order and conn.execute(
        "SELECT email, email_verified FROM users WHERE id = ? LIMIT 1;", (order["player_id"],)
    ).fetchone()
    if not user or not user["email"] or not int(user["email_verified"] or 0):
        # An unconfirmed address may belong to somebody else. Confirming it later is enough.
        _set(conn, order_id, next_at=now + NO_ADDRESS_RETRY_SEC)
        return "no_address"

    titles = {}
    for line in order_lines_from_order(order):
        product = get_product(line["sku"], conn=conn, active_only=False)
        titles[line["sku"]] = product["title_key"] if product else ""
    locale = get_player_locale(order["player_id"], conn=conn)
    subject, text, html = build_mail(order, titles, locale)
    rollback(conn)  # no open transaction while the mail server answers
    if send_mail(str(user["email"]), subject, text, html=html):
        _set(conn, order_id, status=SENT, sent_at=now)
        return SENT
    fails = int(row["fails"]) + 1
    _set(conn, order_id, fails=fails, next_at=now + min(RETRY_MAX_SEC, 60 * 2 ** min(fails - 1, 9)))
    logger.warning("shop mail for order %s failed, try %s", order_id, fails)
    return "failed"


def run_shop_mail_tick(now: Optional[float] = None) -> Dict[str, Any]:
    """Send what is due. Called by the maintenance worker."""
    if not enabled():
        return {"ok": True, "skipped": True}
    at = int(time.time() if now is None else now)
    counts: Dict[str, int] = {}
    conn = db()
    try:
        if not table_exists(conn, TABLE):
            return {"ok": True, "skipped": True}
        rows = [
            dict(row)
            for row in conn.execute(
                f"SELECT * FROM {TABLE} WHERE status = ? AND next_at <= ? ORDER BY next_at, order_id LIMIT ?;",
                (WAITING, at, PER_TICK),
            ).fetchall()
        ]
        rollback(conn)
        for row in rows:
            if not _claim(conn, row, at):
                continue
            result = _send_one(conn, row, at)
            counts[result] = counts.get(result, 0) + 1
            if result == "failed":
                break  # the mail server is down: do not hold up the worker for the others
    finally:
        conn.close()
    return {"ok": not counts.get("failed"), **counts}
