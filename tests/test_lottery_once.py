"""Lottery: a week is drawn once and a round is paid once, also when requests arrive at the same moment.

Runs on SQLite, and on PostgreSQL with GC_DEADLOCK_TEST_BACKEND=postgres and GC_TEST_POSTGRES_URL.
"""

from __future__ import annotations

import json
import threading
import time

import pytest

import game.space_lottery as lottery
from game.db import begin_write_transaction, commit, db, rollback
from game.timekeeper import credit, get_balance
from tests.test_fleet_send_once import game as game  # noqa: F401 - the fixture

OLD_WEEK = "2020-W10"


def _do(sql, *args):
    conn = db()
    try:
        rows = conn.execute(sql, args)
        rows = [dict(r) for r in rows.fetchall()] if sql.lstrip().upper().startswith("SELECT") else None
        conn.commit()
        return rows
    finally:
        conn.close()


def _together(*jobs):
    """Run the jobs at the same moment, each in its own transaction; returns answers and errors."""
    gate, got, bad = threading.Barrier(len(jobs)), [], []

    def run(job):
        conn = db()
        try:
            gate.wait()
            begin_write_transaction(conn)
            answer = job(conn)
            (commit if answer[0] else rollback)(conn)
            got.append(answer[:2])
        except Exception as exc:  # noqa: BLE001 - reported below
            rollback(conn)
            bad.append(repr(exc))
        finally:
            conn.close()

    threads = [threading.Thread(target=run, args=(j,)) for j in jobs]
    [t.start() for t in threads]
    [t.join(60) for t in threads]
    assert not bad and len(got) == len(jobs), bad
    return got


def _rich(p, seconds=36000):
    conn = db()
    credit(p.uid, seconds, "test", conn=conn)
    conn.commit()
    conn.close()
    return p


def _balance(p):
    conn = db()
    try:
        return get_balance(p.uid, conn=conn)
    finally:
        conn.close()


def _past_week(players, pool=5000):
    for table in ("space_lottery_tickets", "space_lottery_weeks"):
        _do(f"DELETE FROM {table} WHERE week_id = ?;", OLD_WEEK)
    _do("INSERT INTO space_lottery_weeks (week_id, pool_sec, status, ticket_price_sec, created_at, updated_at) VALUES (?, ?, 'open', 60, 1, 1);", OLD_WEEK, pool)
    for p in players:
        _do("INSERT INTO space_lottery_tickets (week_id, player_id, ticket_count, spent_sec, updated_at) VALUES (?, ?, 1, 60, 1);", OLD_WEEK, p.uid)


def test_everybody_opens_the_page_after_the_draw(game):  # noqa: F811
    players = [_rich(game.player()) for _ in range(3)]
    for _ in range(4):
        _past_week(players)
        before = sum(map(_balance, players))
        _together(*[lambda c, p=p: (True, "ok", lottery.serialize_state(p.uid, conn=c)) for p in players * 2])
        assert sum(map(_balance, players)) == before + 5000, "the pool is paid once"
        assert _do("SELECT status FROM space_lottery_weeks WHERE week_id = ?;", OLD_WEEK)[0]["status"] == "paid"


def test_tickets_and_draw_at_the_same_moment(game, monkeypatch):  # noqa: F811
    """Players buy for the running week while others draw the last one: no deadlock, nothing lost."""
    monkeypatch.setattr(lottery, "current_week_id", lambda now=None: "2020-W11")
    players = [_rich(game.player()) for _ in range(3)]
    for _ in range(12):
        _past_week(players)
        for table in ("space_lottery_tickets", "space_lottery_weeks"):
            _do(f"DELETE FROM {table} WHERE week_id = '2020-W11';")  # nobody has seen the new week yet
        before = sum(map(_balance, players))
        # The running week of this test lies in the past too: keep it open by moving its draw away.
        monkeypatch.setattr(lottery, "week_draw_at", lambda w: 0 if w == OLD_WEEK else time.time() + 9999)
        got = _together(*[lambda c, p=p: lottery.buy_tombola_tickets(p.uid, 1, conn=c) for p in players],
                        *[lambda c, p=p: (True, "ok", lottery.serialize_state(p.uid, conn=c)) for p in players])
        assert all(ok for ok, _ in got), got
        sold = _do("SELECT pool_sec FROM space_lottery_weeks WHERE week_id = '2020-W11';")[0]["pool_sec"]
        assert sold == 3 * lottery.TICKET_PRICE_SEC
        assert sum(map(_balance, players)) == before + 5000 - 3 * lottery.TICKET_PRICE_SEC


def test_the_new_week_exists_before_a_winner_is_paid(game, monkeypatch):  # noqa: F811
    p = _rich(game.player())
    _past_week([p])
    for table in ("space_lottery_tickets", "space_lottery_weeks"):
        _do(f"DELETE FROM {table} WHERE week_id = ?;", lottery.current_week_id())
    seen, pay = [], lottery.credit

    def credit_(*a, conn, **k):
        seen.append(conn.execute("SELECT COUNT(*) AS n FROM space_lottery_weeks WHERE week_id = ?;", (lottery.current_week_id(),)).fetchone()["n"])
        return pay(*a, conn=conn, **k)

    monkeypatch.setattr(lottery, "credit", credit_)
    _together(lambda c: (True, "ok", lottery.serialize_state(p.uid, conn=c)))
    assert seen == [1], "same lock order as a purchase: week, then balance"


def test_a_drawn_week_sells_no_ticket(game):  # noqa: F811
    p = _rich(game.player())
    week = lottery.current_week_id()
    _do("DELETE FROM space_lottery_weeks WHERE week_id = ?;", week)
    _do("INSERT INTO space_lottery_weeks (week_id, pool_sec, status, ticket_price_sec, created_at, updated_at) VALUES (?, 0, 'paid', 60, 1, 1);", week)
    before = _balance(p)
    assert _together(lambda c: lottery.buy_tombola_tickets(p.uid, 1, conn=c)) == [(False, "week_closed")]
    assert _balance(p) == before


@pytest.mark.parametrize("kind", ["mines", "crash"])
def test_a_round_is_paid_once(game, kind):  # noqa: F811
    p = _rich(game.player())
    for turn in range(4):
        payload = {"grid": 25, "mine_count": 5, "revealed": [1, 2, 3], "mine_positions": [20, 21, 22, 23, 24]} if kind == "mines" else {"crash_point": 50.0}
        _do("INSERT INTO space_lottery_rounds (player_id, game, status, bet_sec, payout_sec, seed_hash, seed, payload_json, request_id, created_at) VALUES (?, ?, 'active', 600, 0, 'h', 's', ?, ?, ?);",
            p.uid, kind, json.dumps(payload), f"r{turn}", time.time() - lottery.crash_bust_after_ms(50.0) / 2000)
        before = _balance(p)
        pay = (lambda c: lottery.cashout_mines(p.uid, conn=c)) if kind == "mines" else (lambda c: lottery.cashout_crash(p.uid, 1.5, conn=c))
        got = _together(*[pay] * 6)
        assert sorted(got) == [(False, "no_active_round")] * 5 + [(True, "ok")]
        paid = _do("SELECT payout_sec FROM space_lottery_rounds WHERE player_id = ? AND request_id = ?;", p.uid, f"r{turn}")[0]["payout_sec"]
        assert paid > 600 and _balance(p) == before + paid


def test_a_repeated_purchase_buys_once(game):  # noqa: F811
    p = _rich(game.player())
    client, url = p.login(), "/api/space-lottery/tombola/buy"
    mine = lambda: sum(r["ticket_count"] for r in _do("SELECT ticket_count FROM space_lottery_tickets WHERE player_id = ?;", p.uid))
    _do("UPDATE space_lottery_weeks SET status = 'open' WHERE week_id = ?;", lottery.current_week_id())
    before, price = _balance(p), lottery.TICKET_PRICE_SEC
    first = client.post(url, json={"count": 2, "request_id": "t1"}).get_json()
    again = client.post(url, json={"count": 2, "request_id": "t1"}).get_json()
    assert first["ok"] and again["ok"] and again["replayed"] is True and "replayed" not in first
    assert mine() == 2 and _balance(p) == before - 2 * price and again["space_lottery"]["tombola"]["my_tickets"] == 2
    assert client.post(url, json={"count": 99, "request_id": "t2"}).get_json()["reason"] == "invalid_ticket_count"
    assert client.post(url, json={"count": 1, "request_id": "t2"}).get_json()["ok"] and mine() == 3, "a refusal keeps the number free"
    for _ in range(2):
        assert client.post(url, json={"count": 1}).get_json()["ok"]
    assert mine() == 5


def test_only_one_draws_when_two_weeks_are_due(game, monkeypatch):  # noqa: F811
    drawn = []
    monkeypatch.setattr(lottery, "draw_week", lambda w, conn: (drawn.append(w), (False, "week_busy", None))[1])
    for w in ("2020-W09", OLD_WEEK):
        _do("DELETE FROM space_lottery_tickets WHERE week_id = ?;", w)
        _do("DELETE FROM space_lottery_weeks WHERE week_id = ?;", w)
        _do("INSERT INTO space_lottery_weeks (week_id, pool_sec, status, ticket_price_sec, created_at, updated_at) VALUES (?, 10, 'open', 60, 1, 1);", w)
    conn = db()
    assert lottery.maybe_settle_due_weeks(conn=conn) == 0 and drawn == ["2020-W09"]
    conn.close()
