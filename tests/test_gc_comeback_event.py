"""GC-COMEBACK-001: comeback event with gifts, welcome back package, farewell gift and shop discount."""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from game import comeback_event as ce
from game import db as gdb
from game import models
from game.db import begin_write_transaction, commit, db, rollback

ROOT = Path(__file__).resolve().parents[1]
BERLIN = ZoneInfo("Europe/Berlin")
TABLES = ("comeback_events", "comeback_returns", "comeback_claims")


def at(day, hour=12, minute=0, second=0):
    """Moment in Berlin; days from 20 on are December 2026, the others January 2027."""
    return datetime(2026 if day >= 20 else 2027, 12 if day >= 20 else 1, day, hour, minute, second, tzinfo=BERLIN).timestamp()


@pytest.fixture(scope="module")
def template_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("comeback") / "t.db"
    env = {**os.environ, "GC_DB_PATH": str(path), "GC_SKIP_MIGRATION_CHECK": "1"}
    result = subprocess.run([sys.executable, str(ROOT / "migrate.py")], cwd=str(ROOT), capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr or result.stdout
    return path


@pytest.fixture
def me(template_db, tmp_path, monkeypatch):
    path = tmp_path / "t.db"
    shutil.copyfile(template_db, path)
    for key in ("GC_COMEBACK_START", "GC_COMEBACK_END", "GC_COMEBACK_USER_IDS", "GC_COMEBACK_SHOP_PERCENT", "GC_COMEBACK_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("GC_DB_PATH", str(path))
    monkeypatch.setenv("SHOP_ENABLED", "1")
    monkeypatch.setenv("SHOP_TEST_PROVIDER", "1")
    monkeypatch.setenv("GC_TITAN_MISSIONS", "on")
    monkeypatch.setenv("GC_COMEBACK_EVENT", "on")
    monkeypatch.setattr(gdb, "DB_PATH", path)
    monkeypatch.setattr(models, "DB_PATH", path)
    ce._started.clear()
    ce._pending.clear()
    models.init_db()
    from game.server_events import clear_factor_cache

    clear_factor_cache()
    yield player("rueckkehrer")
    ce._started.clear()
    ce._pending.clear()


def player(name, *, born=1_700_000_000, level=1):
    ok, reason, user = models.create_user(name, "test-pass-123")
    assert ok, reason
    uid = int(user["id"])
    models.ensure_player_and_homeworld(uid)
    sql("UPDATE users SET registered_at = ? WHERE id = ?", born, uid)
    sql("UPDATE planets SET planet_level = ? WHERE player_id = ?", level, uid)
    return uid


def sql(query, *args):
    conn = db()
    try:
        begin_write_transaction(conn)
        rows = [dict(r) for r in conn.execute(query, args).fetchall()] if query.lstrip().upper().startswith("SELECT") else conn.execute(query, args)
        commit(conn)
        return rows
    finally:
        conn.close()


def claim(uid, gift, now):
    conn = db()
    try:
        begin_write_transaction(conn)
        ok, reason, result = ce.claim(uid, gift, conn=conn, now=now)
        (commit if ok else rollback)(conn)
        return ok, reason, result
    except Exception:
        rollback(conn)
        raise
    finally:
        conn.close()


def state(uid, now):
    conn = db()
    try:
        begin_write_transaction(conn)
        return ce.build_state(uid, conn=conn, now=now)
    finally:
        rollback(conn)
        conn.close()


def seen(uid, previous, now, **more):
    conn = db()
    try:
        begin_write_transaction(conn)
        ce.note_return(conn, uid, int(previous), now=now, **more)
        commit(conn)
    finally:
        conn.close()


def started(monkeypatch, value="2026-12-28 00:00:00"):
    monkeypatch.setenv("GC_COMEBACK_START", value)


def belongings(uid):
    items = {r["item_key"]: r["amount"] for r in sql("SELECT item_key, SUM(amount) AS amount FROM player_inventory_items WHERE user_id = ? GROUP BY item_key", uid)}
    tk = sql("SELECT balance_sec FROM timekeeper_balances WHERE player_id = ?", uid)
    shards = sql("SELECT shards FROM titan_wallet WHERE player_id = ?", uid)
    xp = sql("SELECT xp FROM player_battle_pass WHERE player_id = ?", uid)
    metal = sql("SELECT metal, crystal FROM planets WHERE player_id = ?", uid)[0]
    return {"items": items, "tk": tk[0]["balance_sec"] if tk else 0, "shards": shards[0]["shards"] if shards else 0, "xp": xp[0]["xp"] if xp else 0, **metal}


# ---------- gifts ----------


def test_gift_table_gives_no_shop_goods_and_stays_in_proportion():
    from game.shop import DEFAULT_CATALOG

    sold = set()
    for product in DEFAULT_CATALOG:
        sold |= {i["item_key"] for i in (product.get("payload") or {}).get("items") or []}
    gifts = [*ce.DAYS, ce.WELCOME, ce.FAREWELL]
    given = {key for gift in gifts for key, _ in gift["items"]}
    assert given and not given & sold
    assert len(ce.DAYS) == 14
    assert sum(g["tk"] for g in ce.DAYS) + ce.FAREWELL["tk"] <= 12 * 3600
    assert sum(g["tk"] for g in gifts) <= 18 * 3600
    assert sum(g["hours"] for g in gifts) <= 36
    assert max(g["hours"] for g in gifts) <= 12


def test_daily_gift_is_paid_once_with_every_part(me, monkeypatch):
    started(monkeypatch)
    before = belongings(me)
    ok, reason, got = claim(me, "day:2027-01-01", at(1))
    assert ok, reason
    after = belongings(me)
    assert after["tk"] - before["tk"] == 7200
    assert after["items"]["container_event_special"] - before["items"].get("container_event_special", 0) == 2
    assert after["metal"] - before["metal"] >= 4 * ce.FLOOR_PER_HOUR["metal"]
    assert after["crystal"] - before["crystal"] >= 4 * ce.FLOOR_PER_HOUR["crystal"]
    assert {"tk", "metal", "crystal", "container_event_special"} <= {r["key"] for r in got["rewards"]}
    assert claim(me, "day:2027-01-01", at(1, 13))[:2] == (False, "comeback_claimed")
    assert belongings(me) == after


def test_shards_and_pass_xp_arrive(me, monkeypatch):
    started(monkeypatch)
    before = belongings(me)
    assert claim(me, "day:2026-12-31", at(31))[0]
    after = belongings(me)
    assert after["shards"] - before["shards"] == 100 and after["xp"] - before["xp"] == 100


def test_without_titan_missions_shards_become_a_container(me, monkeypatch):
    started(monkeypatch)
    monkeypatch.setenv("GC_TITAN_MISSIONS", "off")
    ok, _, got = claim(me, "day:2026-12-28", at(28))
    assert ok and belongings(me)["shards"] == 0
    assert {r["key"]: r["amount"] for r in got["rewards"]}["container_event_special"] == 2


def test_failed_part_rolls_the_whole_gift_back(me, monkeypatch):
    started(monkeypatch)
    before = belongings(me)
    import game.inventory as inventory

    monkeypatch.setattr(inventory, "grant_inventory_item", lambda *a, **k: False)
    with pytest.raises(RuntimeError):
        claim(me, "day:2027-01-01", at(1))
    assert belongings(me) == before and not sql("SELECT * FROM comeback_claims")


def test_concurrent_claims_pay_once(me, monkeypatch):
    started(monkeypatch)
    results, gate = [], threading.Barrier(8)

    def run():
        gate.wait()
        try:
            results.append(claim(me, "day:2027-01-01", at(1))[1])
        except Exception as exc:  # noqa: BLE001
            results.append(repr(exc))

    threads = [threading.Thread(target=run) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["comeback_claimed"] * 7 + ["ok"]
    assert belongings(me)["tk"] == 7200


def test_table_itself_refuses_doubles(me):
    conn = db()
    try:
        begin_write_transaction(conn)
        assert ce._take(conn, me, "day:a", "day:a", 1)
        assert not ce._take(conn, me, "day:a", "catch:x:1", 1)  # same gift
        assert ce._take(conn, me, "day:b", "catch:x:1", 1)
        assert not ce._take(conn, me, "day:c", "catch:x:1", 1)  # same place of the day
        rollback(conn)
    finally:
        conn.close()


def test_two_missed_days_per_day(me, monkeypatch):
    started(monkeypatch)
    now = at(2)
    view = state(me, now)
    assert [d["status"] for d in view["days"]] == ["late"] * 5 + ["open"] + ["wait"] * 8
    assert view["count"] == 3 and view["catch_left"] == 2
    assert claim(me, "day:2026-12-28", now)[0] and claim(me, "day:2026-12-30", now)[0]
    assert claim(me, "day:2026-12-29", now)[:2] == (False, "comeback_catch_used")
    assert claim(me, "day:2027-01-02", now)[0]  # the gift of the day does not use up a place
    assert state(me, now)["count"] == 0
    assert claim(me, "day:2026-12-29", at(3))[0]


def test_unknown_future_and_garbage_gifts(me, monkeypatch):
    started(monkeypatch)
    for gift, reason in (("day:2027-01-05", "comeback_wait"), ("day:2026-12-01", "comeback_unknown"), ("welcome", "comeback_unknown"), ("", "comeback_unknown"), ("day:x", "comeback_unknown"), ("farewell", "comeback_wait")):
        assert claim(me, gift, at(1))[:2] == (False, reason)


# ---------- clock ----------


def test_days_change_at_midnight_in_berlin(me, monkeypatch):
    started(monkeypatch)
    late = datetime(2026, 12, 31, 22, 59, 59, tzinfo=ZoneInfo("UTC")).timestamp()
    assert claim(me, "day:2027-01-01", late)[1] == "comeback_wait"
    assert claim(me, "day:2027-01-01", late + 1)[0]


def test_event_ends_by_itself(me, monkeypatch):
    started(monkeypatch)
    last, over = at(10, 23, 59, 59), at(10, 23, 59, 59) + 1
    assert ce.end_ts() == over
    assert state(me, last)["farewell"]["status"] == "open" and ce.shop_discount_bps(me, now=last) == 2500
    assert claim(me, "farewell", last + 0.5)[0]
    assert claim(me, "day:2027-01-10", over)[:2] == (False, "comeback_over")
    assert state(me, over) == {"on": False} and ce.pending(me, now=over) is None and ce.shop_discount_bps(me, now=over) == 0


def test_broken_end_falls_back_to_the_default_and_never_runs_forever(me, monkeypatch):
    monkeypatch.setenv("GC_COMEBACK_END", "irgendwann")
    assert ce.end_ts() == int(at(10, 23, 59, 59)) + 1
    monkeypatch.setenv("GC_COMEBACK_END", "2027-01-05T20:00:00+00:00")
    assert ce.end_ts() == int(at(5, 21)) + 1


def test_start_is_the_first_use_and_stays(me):
    ce.ensure_started(at(30))
    ce._started.clear()
    ce.ensure_started(at(2))
    assert sql("SELECT started_at FROM comeback_events")[0]["started_at"] == int(at(30))
    assert [d["date"] for d in state(me, at(2))["days"]][0] == "2026-12-30"


# ---------- who gets gifts ----------


def test_fresh_accounts_wait(me, monkeypatch):
    started(monkeypatch)
    now = at(2)
    new = player("frischling", born=int(now - 3600), level=5)
    assert claim(new, "day:2027-01-02", now)[:2] == (False, "comeback_locked")
    assert state(new, now)["count"] == 0
    low = player("anfaenger", born=int(now - 3 * 86400), level=1)
    assert claim(low, "day:2027-01-02", now)[:2] == (False, "comeback_locked")
    sql("UPDATE planets SET planet_level = 3 WHERE player_id = ?", low)
    assert claim(low, "day:2027-01-02", now)[0]
    assert claim(low, "day:2026-12-28", now)[:2] == (False, "comeback_gone")  # before the account existed


def test_new_accounts_are_dated_even_without_the_form(me):
    ok, _, user = models.create_user("ohneformular", "test-pass-123")
    assert ok and abs(sql("SELECT registered_at FROM users WHERE id = ?", int(user["id"]))[0]["registered_at"] - time.time()) < 60


def test_welcome_back_after_fourteen_days(me, monkeypatch):
    started(monkeypatch)
    now = at(3)
    seen(me, now - 13 * 86400, now)
    assert "welcome" not in state(me, now)
    seen(me, now - 15 * 86400, now)
    seen(me, now, now + 60)
    assert state(me, now)["welcome"]["status"] == "open"
    assert claim(me, "welcome", at(5))[0] and claim(me, "welcome", at(5))[1] == "comeback_claimed"
    assert belongings(me)["tk"] == ce.WELCOME["tk"]


def test_a_new_account_is_no_returning_player(me, monkeypatch):
    started(monkeypatch)
    now = at(3)
    seen(player("neuling", born=int(now - 60)), 0, now)
    assert not sql("SELECT * FROM comeback_returns")


def test_server_played_accounts_count_from_the_players_own_last_visit(me, monkeypatch):
    started(monkeypatch)
    now = at(3)
    import game.inactive_autoplay as auto

    monkeypatch.setattr(auto, "_load_roster", lambda conn=None: [{"player_id": me, "presence_before_shift": int(now - 40 * 86400)}])
    seen(me, now - 60, now, on_roster=True)
    assert sql("SELECT last_seen FROM comeback_returns")[0]["last_seen"] == int(now - 40 * 86400)


def test_login_records_the_return(me, monkeypatch):
    if not ce.is_running_for(me):
        monkeypatch.setenv("GC_COMEBACK_END", "2099-01-01")
    sql("UPDATE players SET last_seen = ? WHERE id = ?", int(time.time() - 20 * 86400), me)
    models._presence_local_clear(me) if hasattr(models, "_presence_local_clear") else models._PRESENCE_LOCAL_UNTIL.clear()
    models.touch_player_online(me)
    assert [r["player_id"] for r in sql("SELECT player_id FROM comeback_returns")] == [me]
    assert sql("SELECT last_seen FROM players WHERE id = ?", me)[0]["last_seen"] > time.time() - 60


# ---------- switch ----------


def test_off_means_nothing_happens(me, monkeypatch):
    monkeypatch.delenv("GC_COMEBACK_EVENT")
    now = at(3)
    seen(me, 1, now)
    assert ce.pending(me, now=now) is None and state(me, now) == {"on": False}
    assert claim(me, "day:2027-01-03", now)[:2] == (False, "comeback_over")
    assert ce.shop_discount_bps(me, now=now) == 0
    assert all(not sql(f"SELECT * FROM {name}") for name in TABLES)
    c = browser(me)
    assert c.get("/api/comeback/state").status_code == 404 and c.post("/api/comeback/claim", json={"gift": "farewell"}).status_code == 404
    page = c.get("/v2" if os.environ.get("GC_V2_WORLD") == "on" else "/shop?classic=1").get_data(as_text=True)
    assert "comeback_view" not in page and 'href="/comeback"' not in page
    assert all(not sql(f"SELECT * FROM {name}") for name in TABLES)


def test_test_mode_is_for_listed_players_only_and_keeps_its_own_claims(me, monkeypatch):
    started(monkeypatch)
    monkeypatch.setenv("GC_COMEBACK_EVENT", "test")
    assert not ce.is_running_for(me, now=at(1))
    monkeypatch.setenv("GC_COMEBACK_USER_IDS", f"9999; {me}")
    assert claim(me, "day:2027-01-01", at(1))[0]
    monkeypatch.setenv("GC_COMEBACK_EVENT", "on")
    assert state(me, at(1))["days"][4]["status"] == "open"


def test_entry_is_cached_per_player(me, monkeypatch):
    started(monkeypatch)
    assert ce.pending(me, now=at(1))["count"] == 3
    monkeypatch.setattr(ce, "db", lambda: pytest.fail("second look within a minute must not read the database"))
    assert ce.pending(me, now=at(1) + 30)["count"] == 3


# ---------- pages ----------


def browser(uid):
    import app as application

    application.app.config.update(TESTING=True)
    c = application.app.test_client()
    with c.session_transaction() as sess:
        sess["user_id"] = uid
    return c


def live(monkeypatch):
    """Pages use the real clock, so the event is moved around it."""
    monkeypatch.setenv("GC_COMEBACK_START", datetime.fromtimestamp(time.time() - 3 * 86400, BERLIN).isoformat())
    monkeypatch.setenv("GC_COMEBACK_END", datetime.fromtimestamp(time.time() + 5 * 86400, BERLIN).isoformat())


def test_page_hall_and_claim_over_http(me, monkeypatch):
    live(monkeypatch)
    # Played yesterday: without it the first page view also opens the welcome back gift.
    sql("UPDATE players SET last_seen = ? WHERE id = ?", int(time.time()) - 86400, me)
    monkeypatch.setenv("GC_V2_WORLD", "on")
    c = browser(me)
    boot = c.get("/v2").get_data(as_text=True)
    assert '"key": "comeback"' in boot and "v2/comeback.js" in boot
    hall = c.get("/api/v2/page/comeback").get_json()
    assert hall["data"]["on"] and hall["data"]["count"] == 3 and hall["text"]["comeback_title"]
    today = next(d for d in hall["data"]["days"] if d["today"])
    assert c.get("/comeback", headers={"Sec-Fetch-Dest": "document"}).headers["Location"].endswith("/v2#comeback")
    done = c.post("/api/comeback/claim", json={"gift": today["id"]}).get_json()
    assert done["ok"] and done["count"] == 2 and done["rewards"] and all(r["name_text"] and r["image"] for r in done["rewards"])
    again = c.post("/api/comeback/claim", json={"gift": today["id"]})
    assert again.status_code == 409 and again.get_json()["reason"] == "comeback_claimed" and again.get_json()["message"] != "comeback_claimed"
    monkeypatch.setenv("GC_V2_WORLD", "off")
    page = c.get("/comeback")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert html.count("data-comeback-claim=") == 3 and "data-comeback-badge" in html and "comeback_" not in re.sub(r"comeback_(entry|view|claim)", "", re.sub(r"<script.*?</script>", "", html, flags=re.S))
    assert c.post("/api/comeback/claim", data="[1]", content_type="application/json").status_code == 409


def test_every_gift_has_a_picture_and_a_name(me, monkeypatch):
    started(monkeypatch)
    seen(me, 1, at(3))
    view = state(me, at(3))
    for gift in [*view["days"], view["farewell"], view["welcome"]]:
        assert gift["loot"]
        for part in gift["loot"]:
            assert (ROOT / "static" / part["image"]).is_file(), part
            assert part["name_text"] != part["name_key"]


# ---------- shop ----------


def order(uid, sku="tk_pack_m", **more):
    from game.shop import create_pending_order

    conn = db()
    try:
        begin_write_transaction(conn)
        ok, reason, created = create_pending_order(uid, sku, "test", conn=conn, **more)
        assert ok, reason
        commit(conn)
        return created["order"]
    finally:
        conn.close()


def test_same_price_in_catalog_cart_checkout_and_payment(me, monkeypatch):
    live(monkeypatch)
    from game.shop import get_order, process_paid_event, serialize_cart_for_client, serialize_catalog_for_client

    conn = db()
    try:
        shop = serialize_catalog_for_client(conn=conn, player_id=me)
        product = next(p for p in shop["products"] if p["sku"] == "tk_pack_m")
        cart = serialize_cart_for_client(me, [{"sku": "tk_pack_m", "qty": 1}], conn=conn)
    finally:
        conn.close()
    assert shop["sale"]["percent"] == 25
    assert product["price_cents"] == 299 and product["sale_cents"] == cart["paid_cents"] == 225  # 299 - floor(74.75)
    assert product["reference_cents"] == 299 and cart["list_cents"] == 299
    made = order(me)
    assert (made["amount_cents"], made["list_amount_cents"], made["discount_cents"]) == (225, 299, 74)
    monkeypatch.setenv("GC_COMEBACK_EVENT", "off")  # the event ends between checkout and payment
    before = belongings(me)["tk"]
    for _ in range(2):  # providers repeat their messages
        conn = db()
        try:
            begin_write_transaction(conn)
            ok, reason, _ = process_paid_event(provider="test", event_id="evt-1", order_id=int(made["id"]), provider_payment_id="pay-1", conn=conn, payload={})
            commit(conn)
            paid = get_order(int(made["id"]), conn=conn)
        finally:
            conn.close()
    assert paid["status"] == "fulfilled" and paid["amount_cents"] == 225
    assert belongings(me)["tk"] - before == 24 * 3600
    assert order(me)["amount_cents"] == 299


def test_open_orders_keep_their_price_when_the_event_starts(me, monkeypatch):
    from game.shop import get_order

    monkeypatch.setenv("GC_COMEBACK_EVENT", "off")
    made = order(me)
    monkeypatch.setenv("GC_COMEBACK_EVENT", "on")
    live(monkeypatch)
    conn = db()
    try:
        assert get_order(int(made["id"]), conn=conn)["amount_cents"] == 299
    finally:
        conn.close()


@pytest.mark.parametrize("code_bps,paid,commission", [(1000, 225, 0), (4000, 180, 29)])
def test_codes_do_not_stack(me, monkeypatch, code_bps, paid, commission):
    live(monkeypatch)
    from game.shop_promos import create_creator, create_promo_code, preview_pricing

    conn = db()
    try:
        begin_write_transaction(conn)
        ok, reason, creator = create_creator(conn=conn, display_name="Wer", player_id=player_in(conn))
        assert ok, reason
        ok, reason, _ = create_promo_code(conn=conn, creator_id=int(creator["id"]), code="WERCODE")
        assert ok, reason
        conn.execute("UPDATE shop_promo_codes SET discount_bps = ? WHERE code = 'WERCODE'", (code_bps,))
        commit(conn)
        ok, reason, shown = preview_pricing("WERCODE", conn=conn, buyer_player_id=me, sku="tk_pack_m")
        assert ok, reason
    finally:
        conn.close()
    made = order(me, promo_code="WERCODE")
    assert made["amount_cents"] == shown["priced"][0]["paid_cents"] == paid
    assert int(made["commission_cents"] or 0) == commission


def player_in(conn):
    return int(dict(conn.execute("SELECT id FROM players ORDER BY id LIMIT 1").fetchone())["id"])


def test_discount_is_capped_and_configurable(me, monkeypatch):
    for raw, want in (("30", 30), ("0", 0), ("95", 50), ("-5", 0), ("viel", 25), ("", 25)):
        monkeypatch.setenv("GC_COMEBACK_SHOP_PERCENT", raw)
        assert ce.shop_percent() == want


def test_reference_price_is_the_lowest_of_the_last_thirty_days(me, monkeypatch):
    live(monkeypatch)
    start = ce.fixed_start()

    def event(slug, begin, end, bps):
        sql("INSERT INTO server_events (slug, title, starts_at, ends_at, enabled, effects_json, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, 1, 1)",
            slug, slug, int(begin), int(end), json.dumps([{"kind": "shop_discount_bps", "bps": bps}]))

    def used():
        conn = db()
        try:
            return ce.reference_bps(conn)
        finally:
            conn.close()

    assert used() == 0
    event("alt", start - 60 * 86400, start - 40 * 86400, 4000)
    assert used() == 0
    event("kurz", start - 9 * 86400, start - 8 * 86400, 1500)
    assert used() == 1500
    assert ce.sale_fields(1000, 2500, 1500) == {"sale_cents": 750, "reference_cents": 850, "sale_percent": 11}
    assert ce.sale_fields(1000, 2500, 3000) == {"sale_cents": 750}  # was cheaper before: no crossed out price


def test_shown_percentage_is_the_saving_against_the_crossed_out_price(me, monkeypatch):
    from game.shop import serialize_catalog_for_client

    assert [ce.saving_percent(2500, used) for used in (0, 1500, 2000, 2500, 3000)] == [25, 11, 6, 0, 0]
    live(monkeypatch)
    start = ce.fixed_start()

    def shown():
        conn = db()
        try:
            return serialize_catalog_for_client(player_id=me, conn=conn), ce.build_state(me, conn=conn)["discount"]
        finally:
            conn.close()

    shop, hall = shown()
    assert shop["sale"]["percent"] == hall == 25
    for slug, bps, want in (("zwanzig", 2000, 6), ("dreissig", 3000, 0)):
        sql("INSERT INTO server_events (slug, title, starts_at, ends_at, enabled, effects_json, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, 1, 1)",
            slug, slug, int(start - 9 * 86400), int(start - 8 * 86400), json.dumps([{"kind": "shop_discount_bps", "bps": bps}]))
        shop, hall = shown()
        assert hall == want and shop.get("sale", {}).get("percent", 0) == want
        # the general number never promises more than any single product keeps, and the price itself stays
        assert all(p.get("sale_percent", 0) >= want for p in shop["products"])
        assert next(p for p in shop["products"] if p["sku"] == "tk_pack_m")["sale_cents"] == 225


def test_recovered_full_price_payment_is_recorded_as_paid(me, monkeypatch):
    live(monkeypatch)
    assert order(me, events=False)["amount_cents"] == 299


# ---------- texts ----------


def test_texts_exist_in_all_languages_without_filler_dashes():
    want = None
    for code in ("de", "en", "es", "fr", "pl", "pt", "ru", "tr"):
        text = {k: v for k, v in json.loads((ROOT / "locales" / f"{code}.json").read_text(encoding="utf8")).items() if k.startswith("comeback_")}
        want = want or {k: sorted(re.findall(r"\{\w+\}", v)) for k, v in text.items()}
        assert {k: sorted(re.findall(r"\{\w+\}", v)) for k, v in text.items()} == want, code
        assert not [v for v in text.values() if "–" in v or "—" in v or " - " in v]
