"""GC-PG-DEADLOCK-190 - finishing queue jobs must not deadlock on PostgreSQL.

Production (UNI1 + DEV, December 2026): the queue worker, the game-state poll and player actions
finished jobs of the same player at the same time and locked planets, research rows and account rows
in different orders. These tests need a real, migrated, disposable PostgreSQL:

    GC_DEADLOCK_TEST_BACKEND=postgres GC_TEST_POSTGRES_URL=postgresql://... pytest <this file>
"""

from __future__ import annotations

import os
import threading
import time

import pytest

import game.models as models

URL = os.environ.get("GC_TEST_POSTGRES_URL", "").strip()
pytestmark = pytest.mark.skipif(
    os.environ.get("GC_DEADLOCK_TEST_BACKEND", "").strip().lower() != "postgres" or not URL,
    reason="needs GC_DEADLOCK_TEST_BACKEND=postgres + GC_TEST_POSTGRES_URL",
)
SHIP = "spark_drone"
SHIPS_PER_JOB = 3


@pytest.fixture()
def world(monkeypatch):
    from tests.pg_fixtures import close_pg_pool, wipe_postgres_game_data_direct

    close_pg_pool()
    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("GC_DB_BACKEND", "postgres")
    monkeypatch.setenv("DATABASE_URL", URL)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SECRET_KEY", "deadlock-pg-test-secret-key-not-for-production")
    monkeypatch.setenv("GC_PG_POOL_MAX", "16")
    monkeypatch.setenv("GC_PG_LOCK_TIMEOUT", "15s")
    wipe_postgres_game_data_direct(URL)
    models.init_db()
    ok, err, info = models.create_user("deadlock_user", "secret123")
    assert ok, err
    uid = int(info["id"])
    home = int(models.get_homeworld(player_id=uid)["id"])
    conn = models.db()
    planets = [home]
    for idx in range(3):
        row = conn.execute(
            "INSERT INTO planets (player_id, name, metal, crystal, fuel_cells, last_update, galaxy, system, position)"
            " VALUES (?, ?, 5000, 5000, 100, ?, 1, ?, 5) RETURNING id;",
            (uid, f"Colony {idx}", time.time(), 900 + idx),
        ).fetchone()
        planets.append(int(row["id"]))
    for pid in planets:
        conn.execute("INSERT INTO planet_buildings (planet_id) VALUES (?) ON CONFLICT DO NOTHING;", (pid,))
        conn.execute("UPDATE planet_buildings SET orbital_shipyard = 5 WHERE planet_id = ?;", (pid,))
    conn.commit()
    conn.close()
    yield uid, planets
    close_pg_pool()


def _enqueue_ships(conn, uid: int, pid: int) -> None:
    now = time.time()
    conn.execute(
        "INSERT INTO shipyard_queue (player_id, planet_id, ship_key, amount, status, started_at, finish_at,"
        " created_at, queue_position) VALUES (?, ?, ?, ?, 'queued', ?, ?, ?, 0);",
        (uid, pid, SHIP, SHIPS_PER_JOB, now - 900, now - 5, now - 900),
    )


def _enqueue_round(uid: int, planets: list[int]) -> None:
    conn = models.db()
    now = time.time()
    for pid in planets:
        _enqueue_ships(conn, uid, pid)
        conn.execute(
            "INSERT INTO build_queue (planet_id, building_type, start_time, finish_time) VALUES (?, 'metal_mine', ?, ?);",
            (pid, now - 60, now - 5),
        )
    conn.execute(
        "INSERT INTO research_queue (user_id, tech_key, start_at, finish_at) VALUES (?, 'mining_tech', ?, ?);",
        (uid, now - 60, now - 5),
    )
    conn.commit()
    conn.close()


def _scalar(sql: str, params=()) -> int:
    conn = models.db()
    try:
        return int(list(dict(conn.execute(sql, params).fetchone()).values())[0] or 0)
    finally:
        conn.close()


def _deadlocks() -> int:
    conn = models.db()
    try:
        conn.execute("SELECT pg_stat_force_next_flush();")
        conn.commit()
        row = conn.execute(
            "SELECT deadlocks AS n FROM pg_stat_database WHERE datname = current_database();"
        ).fetchone()
        return int(row["n"])
    finally:
        conn.close()


def _worker(uid: int, pid: int) -> dict:
    from game.queue_engine import finish_due_work

    return finish_due_work(
        player_id=uid, planet_id=pid, source="cron", recalc_ranks=False, include_account_research=False,
        include_fleet=False, include_relocations=False, skip_locked_planets=True,
    )


def _worker_research(uid: int) -> dict:
    from game.queue_engine import finish_due_work

    return finish_due_work(
        player_id=uid, source="cron", recalc_ranks=False, include_planet_queues=False,
        include_fleet=False, include_relocations=False,
    )


def _caller_tx(uid: int, *, planet_id=None, source: str, lock: bool) -> dict:
    """A request: it owns the transaction and (for an action) already holds its planet."""
    from game.db import begin_write_transaction, commit, lock_planet_for_update, rollback
    from game.queue_engine import finish_due_work

    conn = models.db()
    try:
        begin_write_transaction(conn)
        if lock:
            lock_planet_for_update(conn, planet_id)
        out = finish_due_work(
            player_id=uid, planet_id=planet_id, conn=conn, source=source, recalc_ranks=False,
            include_fleet=False, include_relocations=False,
        )
        commit(conn)
        return out
    except Exception:
        rollback(conn)
        raise
    finally:
        conn.close()


def test_parallel_worker_poll_and_actions_never_deadlock_and_deliver_once(world):
    uid, planets = world
    rounds = 14
    before = _deadlocks()
    problems: list[str] = []
    level0 = _scalar("SELECT SUM(metal_mine) FROM planet_buildings WHERE planet_id = ANY(?);", (planets,))

    for _ in range(rounds):
        _enqueue_round(uid, planets)
        jobs = [
            *[lambda p=p: _worker(uid, p) for p in planets],
            lambda: _worker_research(uid),
            lambda: _caller_tx(uid, source="game_state", lock=False),
            lambda: _caller_tx(uid, source="live_state", lock=False),
            *[lambda p=p: _caller_tx(uid, planet_id=p, source="action", lock=True) for p in reversed(planets)],
        ]
        barrier = threading.Barrier(len(jobs))

        def run(job):
            try:
                barrier.wait(timeout=20)
                problems.extend(str(e) for e in job()["errors"])
            except Exception as exc:  # noqa: BLE001 - reported below
                problems.append(repr(exc))

        threads = [threading.Thread(target=run, args=(j,)) for j in jobs]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        # The next worker beat takes whatever a contended pass left behind.
        for p in planets:
            _worker(uid, p)
        _worker_research(uid)

    assert _deadlocks() - before == 0, problems[:5]
    assert problems == []
    for table in ("shipyard_queue", "build_queue", "research_queue"):
        assert _scalar(f"SELECT COUNT(*) FROM {table};") == 0, table
    assert _scalar("SELECT SUM(amount) FROM planet_ships WHERE planet_id = ANY(?) AND ship_key = ?;", (planets, SHIP)) == (
        rounds * len(planets) * SHIPS_PER_JOB
    )
    assert _scalar("SELECT SUM(metal_mine) FROM planet_buildings WHERE planet_id = ANY(?);", (planets,)) - level0 == rounds * len(planets)
    assert _scalar("SELECT level FROM research_levels WHERE user_id = ? AND tech_key = 'mining_tech';", (uid,)) == rounds


def test_account_wide_pass_skips_a_planet_another_transaction_holds(world):
    from game.db import begin_write_transaction, lock_planet_for_update, rollback

    uid, planets = world
    _enqueue_round(uid, planets)
    busy = planets[1]
    holder = models.db()
    try:
        begin_write_transaction(holder)
        lock_planet_for_update(holder, busy)
        started = time.monotonic()
        out = _caller_tx(uid, source="game_state", lock=False)
        assert time.monotonic() - started < 5.0
        assert out["errors"] == [] and out["skipped_locked_planets"] == [busy]
        assert out["finished"]["shipyard"] == len(planets) - 1 and out["finished"]["research"] == 1
        assert _scalar("SELECT COUNT(*) FROM shipyard_queue WHERE planet_id = ?;", (busy,)) == 1
    finally:
        rollback(holder)
        holder.close()
    assert _worker(uid, busy)["finished"]["shipyard"] == 1  # nothing is lost, the next beat delivers


def test_planet_lock_does_not_block_child_rows(world):
    from game.db import begin_write_transaction, lock_planet_for_update, rollback, try_lock_planet_for_update

    uid, planets = world
    holder, other = models.db(), models.db()
    try:
        begin_write_transaction(holder)
        lock_planet_for_update(holder, planets[0])
        begin_write_transaction(other)
        other.execute("SET LOCAL lock_timeout = '1s';")
        assert try_lock_planet_for_update(other, planets[0]) is False  # still exclusive between owners
        other.execute(
            "INSERT INTO planet_ships (player_id, planet_id, ship_key, amount, created_at, updated_at)"
            " VALUES (?, ?, ?, 1, 0, 0);",
            (uid, planets[0], SHIP),
        )
    finally:
        rollback(other)
        rollback(holder)
        other.close()
        holder.close()


def test_failed_xp_grant_does_not_abort_the_ship_delivery(world, monkeypatch):
    import game.activity_xp as axp

    uid, planets = world
    conn = models.db()
    _enqueue_ships(conn, uid, planets[0])
    conn.commit()
    conn.close()

    def broken(*_a, conn, **_kw):
        conn.execute("SELECT * FROM gc_table_that_does_not_exist;")

    monkeypatch.setattr(axp, "grant_queue_job_activity_xp", broken)
    out = _worker(uid, planets[0])
    assert out["errors"] == [] and out["finished"]["shipyard"] == 1
    assert _scalar("SELECT amount FROM planet_ships WHERE planet_id = ? AND ship_key = ?;", (planets[0], SHIP)) == SHIPS_PER_JOB
