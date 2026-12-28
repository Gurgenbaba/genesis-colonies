"""GC-COMEBACK-001 on a real PostgreSQL: eight clicks at once pay one gift, and every part of it arrives.

Runs in .github/workflows/pg-navigation-performance.yml.
"""

from __future__ import annotations

import threading
import time

from tests.pg_fixtures import requires_postgres


@requires_postgres
def test_parallel_claims_pay_once_on_postgres(pg_parity_db, monkeypatch):
    from game import comeback_event as ce
    from game.db import begin_write_transaction, commit, db, rollback
    from game.models import create_user, ensure_player_and_homeworld

    now = time.time()
    monkeypatch.setenv("GC_COMEBACK_EVENT", "on")
    monkeypatch.setenv("GC_TITAN_MISSIONS", "on")
    monkeypatch.setenv("GC_COMEBACK_KEY", f"pg-{int(now)}")
    monkeypatch.setenv("GC_COMEBACK_START", time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(now - 3 * 86400)))
    monkeypatch.setenv("GC_COMEBACK_END", time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(now + 5 * 86400)))
    ok, reason, user = create_user("comebackpilot", "Come!Back99xx")
    assert ok, reason
    uid = int(user["id"])
    ensure_player_and_homeworld(uid)
    conn = db()
    conn.execute("UPDATE users SET registered_at = ? WHERE id = ?;", (int(now) - 90 * 86400, uid))
    ce.note_return(conn, uid, int(now) - 30 * 86400, now=now)
    conn.commit()
    state = ce.build_state(uid, conn=conn, now=now)
    conn.commit()
    today = next(d["id"] for d in state["days"] if d["today"])
    assert state["welcome"]["status"] == "open"

    def balance():
        row = conn.execute("SELECT balance_sec FROM timekeeper_balances WHERE player_id = ?;", (uid,)).fetchone()
        conn.commit()
        return int(row["balance_sec"]) if row else 0

    for gift, seconds in ((today, None), ("welcome", ce.WELCOME["tk"])):
        before, results, gate = balance(), [], threading.Barrier(8)

        def click(gift=gift):
            own = db()
            try:
                gate.wait(20)
                begin_write_transaction(own)
                results.append(ce.claim(uid, gift, conn=own, now=now)[:2])
                commit(own)
            except Exception as exc:  # noqa: BLE001 - shown by the assertion below
                rollback(own)
                results.append((None, repr(exc)))
            finally:
                own.close()

        threads = [threading.Thread(target=click) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        assert sorted(results) == [(False, "comeback_claimed")] * 7 + [(True, "ok")]
        if seconds is not None:
            assert balance() - before == seconds
    rows = conn.execute("SELECT gift FROM comeback_claims WHERE player_id = ? ORDER BY gift;", (uid,)).fetchall()
    conn.commit()
    assert [r["gift"] for r in rows] == [today, "welcome"]
    conn.close()
