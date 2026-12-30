"""GC-SHOP-MAIL-001: every paid order gets one confirmation mail, and never disturbs the purchase."""

from __future__ import annotations

import re
import uuid

import pytest

from game.db import db
from game.models import create_user, ensure_player_and_homeworld, init_db
from game.shop import SKU_HYPERDRIVE_PROTOCOL, get_order, start_checkout

NOW = 1_800_000_000


@pytest.fixture
def shop_db(tmp_path, monkeypatch):
    monkeypatch.setenv("GC_DB_PATH", str(tmp_path / "shop_mail.db"))
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-not-default-value-32chars")
    monkeypatch.setenv("SHOP_ENABLED", "1")
    monkeypatch.setenv("SHOP_TEST_PROVIDER", "1")
    monkeypatch.setenv("GC_SHOP_CONFIRMATION_MAIL", "1")
    import game.db as gdb
    import migrate

    gdb._DB_PATH = None
    init_db()
    migrate.main()
    yield
    gdb._DB_PATH = None


@pytest.fixture
def outbox(monkeypatch):
    box = {"mails": [], "up": True}

    def send(to, subject, text, html=None, **_):
        if box["up"]:
            box["mails"].append((to, subject, text, html))
        return box["up"]

    monkeypatch.setattr("game.mail.send_mail", send)
    return box


def _player(*, verified=1, locale="de") -> int:
    ok, err, user = create_user(f"mail_{uuid.uuid4().hex[:10]}", "test-pass-123")
    assert ok, err
    uid = int(user["id"])
    conn = db()
    ensure_player_and_homeworld(uid, player_name="ShopMail", conn=conn)
    conn.execute(
        "UPDATE users SET email = ?, email_verified = ?, locale = ? WHERE id = ?;",
        (f"buyer{uid}@example.com", verified, locale, uid),
    )
    conn.commit()
    conn.close()
    return uid


def _buy(uid: int) -> int:
    conn = db()
    ok, reason, out = start_checkout(
        uid, SKU_HYPERDRIVE_PROTOCOL, "test", conn=conn, success_url="", cancel_url="", now=NOW, legal_ack=True
    )
    assert ok, reason
    conn.commit()
    conn.close()
    return out["order_id"]


def _tick(now):
    from game.shop_mail import run_shop_mail_tick

    return run_shop_mail_tick(now)


def _row(order_id):
    conn = db()
    row = conn.execute("SELECT * FROM shop_order_mails WHERE order_id = ?;", (order_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def test_a_paid_order_gets_one_mail_with_price_consent_and_the_full_legal_text(shop_db, outbox):
    from game.i18n import tr
    from game.legal_panel import LEGAL_TEXT_VERSION

    order_id = _buy(_player())
    assert outbox["mails"] == []  # not inside the purchase
    assert _tick(NOW)["sent"] == 1
    _tick(NOW + 90000)
    assert len(outbox["mails"]) == 1

    to, subject, text, html = outbox["mails"][0]
    conn = db()
    order = get_order(order_id, conn=conn)
    conn.close()
    assert to.startswith("buyer") and str(order_id) in subject
    assert f"{order['amount_cents'] / 100:.2f} €".replace(".", ",") in text
    assert "ausdrücklich verlangt" in text and LEGAL_TEXT_VERSION in text
    for key in ("legal_withdrawal_info_body", "legal_withdrawal_form_body", "legal_terms_liability_body"):
        assert tr(key, locale="de").replace("**", "") in text
    assert "**" not in text and "**" not in html and html.startswith("<!DOCTYPE html>")


@pytest.mark.parametrize("locale", ["de", "en", "es", "fr", "pl", "pt", "ru", "tr"])
def test_the_mail_never_shows_a_raw_key(shop_db, outbox, locale):
    _buy(_player(locale=locale))
    _tick(NOW)
    _, subject, text, _ = outbox["mails"][0]
    assert not re.search(r"(shop_|legal_)[a-z]+_|[{}]", subject + text)


def test_a_mail_server_that_is_down_costs_nothing_and_is_tried_again(shop_db, outbox):
    uid = _player()
    outbox["up"] = False
    first, second = _buy(uid), _buy(uid)
    conn = db()
    assert get_order(first, conn=conn)["status"] == "fulfilled"
    conn.close()
    assert _tick(NOW) == {"ok": False, "failed": 1}  # stops at the first failure
    assert _row(first)["fails"] == 1 and _row(second)["fails"] == 0
    outbox["up"] = True
    assert _tick(NOW + 1)["sent"] == 1
    assert _tick(NOW + 61)["sent"] == 1
    assert _row(first)["status"] == _row(second)["status"] == "sent"


def test_an_unconfirmed_address_waits_until_it_is_confirmed(shop_db, outbox):
    uid = _player(verified=0)
    order_id = _buy(uid)
    assert _tick(NOW) == {"ok": True, "no_address": 1}
    assert outbox["mails"] == [] and _row(order_id)["fails"] == 0
    conn = db()
    conn.execute("UPDATE users SET email_verified = 1 WHERE id = ?;", (uid,))
    conn.commit()
    conn.close()
    assert _tick(NOW + 6 * 3600)["sent"] == 1


def test_an_order_is_given_up_after_two_weeks(shop_db, outbox):
    order_id = _buy(_player(verified=0))
    _tick(NOW + 15 * 86400)
    assert _row(order_id)["status"] == "gave_up" and outbox["mails"] == []


def test_two_workers_send_an_order_once(shop_db, outbox):
    from game.shop_mail import _claim

    row = _row(_buy(_player()))
    conn = db()
    assert _claim(conn, row, NOW) is True
    assert _claim(conn, row, NOW) is False
    conn.close()
    assert "sent" not in _tick(NOW)


def test_switched_off_nothing_is_noted_or_sent(shop_db, outbox, monkeypatch):
    monkeypatch.delenv("GC_SHOP_CONFIRMATION_MAIL")
    order_id = _buy(_player())
    assert _row(order_id) is None and _tick(NOW) == {"ok": True, "skipped": True}
    monkeypatch.setenv("GC_SHOP_CONFIRMATION_MAIL", "1")
    _tick(NOW)
    assert outbox["mails"] == []


def test_a_broken_mail_note_never_undoes_a_purchase(shop_db, outbox, monkeypatch):
    def boom(*_, **__):
        raise RuntimeError("note failed")

    monkeypatch.setattr("game.shop_mail.queue_order", boom)
    order_id = _buy(_player())
    conn = db()
    assert get_order(order_id, conn=conn)["status"] == "fulfilled"
    conn.close()
