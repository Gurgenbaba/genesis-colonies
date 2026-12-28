"""GC-COMBAT-ONCE-001 on a real PostgreSQL: one result per attack, no deadlock between two players.

Needs a migrated, disposable PostgreSQL (.github/workflows/combat-resolve-once-pg.yml):

    GC_RESOLVE_ONCE_BACKEND=postgres GC_TEST_POSTGRES_URL=postgresql://... pytest <this file>

``GC_RESOLVE_ONCE_BACKEND=sqlite`` runs the same steps on a temporary SQLite file. That checks the
test itself, not the row locks. Without the variable everything here is skipped.

The gates hold two transactions at the point where the old code went wrong, so the old code fails
every time and not only by luck. With the fix one side waits at a row lock before it reaches the
gate; the other one then passes after ``GATE_SECONDS``.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid

import pytest

import game.db as gdb
from game.db import begin_write_transaction, commit, db, rollback
from game.fleet import add_planet_ships, get_planet_ships, process_fleet_tick, send_fleet
from game.messages import get_message, list_messages
from game.models import create_user, ensure_player_and_homeworld, get_planets_by_player, init_db

BACKEND = os.environ.get("GC_RESOLVE_ONCE_BACKEND", "").strip().lower()
URL = os.environ.get("GC_TEST_POSTGRES_URL", "").strip()
pytestmark = pytest.mark.skipif(
    BACKEND != "sqlite" and (BACKEND != "postgres" or not URL),
    reason="needs GC_RESOLVE_ONCE_BACKEND=postgres + GC_TEST_POSTGRES_URL",
)
FLEET = {"falcon_interceptor": 20, "ironclad_frigate": 3}
STRONG = {k: v * 3 for k, v in FLEET.items()}
ROUNDS = 5
GATE_SECONDS = 2.0
TK = 5_000_000
# Ids restart with the wipe; these tables keep rows by movement, player or place.
EXTRA_TABLES = (
    "combat_hall_of_fame",
    "timekeeper_balances",
    "player_inventory_items",
    "player_score_dirty",
    "auction_house_listings",
    "auction_house_bids",
    "world_boss_events",
    "world_boss_contributions",
    "pirate_bases",
    "pirate_base_contributions",
)


class _LockTrouble(logging.Handler):
    """Optional steps of a fight log and swallow their errors; lock trouble there counts as well."""

    WORDS = ("deadlock", "lock timeout", "current transaction is aborted")

    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.seen = []

    def emit(self, record):
        text = f"{record.getMessage()} {record.exc_info[1] if record.exc_info else ''}"
        if any(word in text.lower() for word in self.WORDS):
            self.seen.append(text)


@pytest.fixture
def world(tmp_path, monkeypatch):
    from tests.pg_fixtures import close_pg_pool, wipe_postgres_game_data_direct

    monkeypatch.setenv("GC_SKIP_MIGRATION_CHECK", "1")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SECRET_KEY", "resolve-once-test-secret-key-not-for-production")
    monkeypatch.setenv("GC_FLEET_WORKER_MAX_MS", "60000")
    if BACKEND == "postgres":
        import psycopg

        close_pg_pool()
        monkeypatch.setenv("GC_DB_BACKEND", "postgres")
        monkeypatch.setenv("DATABASE_URL", URL)
        monkeypatch.setenv("GC_PG_POOL_MAX", "16")
        monkeypatch.setenv("GC_PG_LOCK_TIMEOUT", "15s")
        wipe_postgres_game_data_direct(URL)
        with psycopg.connect(URL, autocommit=True) as raw:
            raw.execute(f"TRUNCATE TABLE {', '.join(EXTRA_TABLES)} CASCADE;")
        init_db()
    else:
        import migrate

        monkeypatch.setenv("GC_DB_BACKEND", "sqlite")
        monkeypatch.setenv("GC_DB_PATH", str(tmp_path / "once.db"))
        gdb._DB_PATH = None
        init_db()
        migrate.main()
    conn = db()
    players = [_new_player(conn, f"Pilot{i}") for i in range(2)]
    log = _LockTrouble()
    logging.getLogger().addHandler(log)
    yield conn, *players
    logging.getLogger().removeHandler(log)
    conn.rollback()
    conn.close()
    close_pg_pool()
    gdb._DB_PATH = None
    assert log.seen == []


def _new_player(conn, name):
    conn.commit()
    ok, err, user = create_user(f"once{uuid.uuid4().hex[:8]}", "test-pass-123")
    assert ok, err
    uid = int(user["id"])
    ensure_player_and_homeworld(uid, player_name=name, conn=conn)
    planet = int(get_planets_by_player(uid, conn=conn)[0]["id"])
    conn.execute(
        "UPDATE planets SET metal = 50000, crystal = 50000, fuel_cells = 5000000 WHERE id = ?;", (planet,)
    )
    conn.execute("UPDATE players SET last_seen = ? WHERE id = ?;", (int(time.time()), uid))
    conn.commit()
    return uid, planet


def _colony(conn, player):
    home = conn.execute("SELECT galaxy, system FROM planets WHERE id = ?;", (player[1],)).fetchone()
    pid = int(
        conn.execute(
            """
            INSERT INTO planets (player_id, name, galaxy, system, position, metal, crystal, fuel_cells, last_update)
            VALUES (?, 'Outpost', ?, ?, 14, 0, 0, 5000000, ?);
            """,
            (player[0], int(home["galaxy"]), int(home["system"]) + (3 if int(home["system"]) < 250 else -3), time.time()),
        ).lastrowid
    )
    conn.execute("INSERT INTO planet_buildings (planet_id) VALUES (?) ON CONFLICT DO NOTHING;", (pid,))
    conn.commit()
    return pid


def _stock(conn, player, ships, *, planet=None):
    pid = planet or player[1]
    conn.execute("DELETE FROM planet_ships WHERE planet_id = ?;", (pid,))
    if ships:
        add_planet_ships(pid, player[0], ships, conn=conn)
    conn.commit()


def _launch(conn, attacker, target_planet, ships, *, origin=None):
    """Attack that is due but not resolved yet; ``ships`` come on top of the stock at the origin."""
    start = origin or attacker[1]
    add_planet_ships(start, attacker[0], ships, conn=conn)
    row = conn.execute("SELECT galaxy, system, position FROM planets WHERE id = ?;", (target_planet,)).fetchone()
    conn.commit()
    ok, reason, result = send_fleet(
        player_id=attacker[0],
        origin_planet_id=start,
        target_galaxy=row["galaxy"],
        target_system=row["system"],
        target_position=row["position"],
        mission_type="attack",
        ships=dict(ships),
        conn=conn,
    )
    assert ok, reason
    fleet_id = int(result["fleet"]["id"])
    conn.execute("UPDATE fleet_movements SET arrival_at = ? WHERE id = ?;", (int(time.time()) - 5, fleet_id))
    conn.commit()
    return fleet_id


def _tick(player_id):
    """One worker pass with its own connection and one short transaction per movement."""
    out = process_fleet_tick(player_id=player_id)
    assert out["errors"] == []
    return out["processed_arrivals"]


def _together(*jobs):
    """Start all jobs at the same moment; every error is a failure."""
    barrier, results, problems = threading.Barrier(len(jobs)), [None] * len(jobs), []

    def run(index, job):
        try:
            barrier.wait(timeout=20)
            results[index] = job()
        except Exception as exc:  # noqa: BLE001 - reported below
            problems.append(repr(exc))

    threads = [threading.Thread(target=run, args=item, daemon=True) for item in enumerate(jobs)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not any(thread.is_alive() for thread in threads), "a job hangs"
    assert problems == []
    return results


def _gate(monkeypatch, module, name):
    """After ``module.name`` ran for the first time in a job, wait until both jobs got there."""
    if BACKEND != "postgres":  # SQLite allows one writer, nobody could ever arrive second
        return
    original, barrier, passed = getattr(module, name), threading.Barrier(2), threading.local()

    def wrapped(*args, **kwargs):
        out = original(*args, **kwargs)
        if not getattr(passed, "done", False):
            passed.done = True
            try:
                barrier.wait(timeout=GATE_SECONDS)
            except threading.BrokenBarrierError:
                pass
        return out

    monkeypatch.setattr(module, name, wrapped)


def _deadlocks():
    if BACKEND != "postgres":
        return 0
    conn = db()
    try:
        conn.execute("SELECT pg_stat_force_next_flush();")
        conn.commit()
        row = conn.execute("SELECT deadlocks AS n FROM pg_stat_database WHERE datname = current_database();")
        return int(row.fetchone()["n"])
    finally:
        conn.close()


def _rows(conn, sql, params=()):
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.commit()
    return rows


def _kills(conn, player):
    rows = _rows(conn, "SELECT score_destroyed_raw AS n FROM player_scores WHERE player_id = ?;", (player[0],))
    return int(rows[0]["n"] or 0) if rows else 0


def _balance(conn, player):
    rows = _rows(conn, "SELECT balance_sec AS n FROM timekeeper_balances WHERE player_id = ?;", (player[0],))
    return int(rows[0]["n"]) if rows else 0


def _debris(conn, planet_id):
    rows = _rows(
        conn,
        """
        SELECT d.metal, d.crystal FROM debris_fields d
        JOIN planets p ON p.galaxy = d.galaxy AND p.system = d.system AND p.position = d.position
        WHERE p.id = ?;
        """,
        (planet_id,),
    )
    return (int(rows[0]["metal"]), int(rows[0]["crystal"])) if rows else (0, 0)


def _stock_of(conn, planet_id):
    return _rows(conn, "SELECT metal, crystal, fuel_cells FROM planets WHERE id = ?;", (planet_id,))[0]


def _reports(player, fleet_id):
    found = []
    for row in list_messages(player[0], category="combat")["data"]["messages"]:
        meta = get_message(player[0], int(row["id"]))["data"]["message"].get("metadata") or {}
        meta = json.loads(meta) if isinstance(meta, str) else meta
        if int(meta.get("fleet_id") or 0) == fleet_id:
            found.append(meta)
    return found


def _report(player, fleet_id):
    found = _reports(player, fleet_id)
    assert len(found) == 1, "exactly one report per attack and side"
    return found[0]


def _worth(losses):
    from game.scoring import compute_destroyed_raw_from_losses

    return compute_destroyed_raw_from_losses(losses)


# ------------------------------------------------------------------ (1) one result per attack


@pytest.mark.parametrize("gated", [True, False])
def test_two_workers_book_one_attack_once(world, monkeypatch, gated):
    """Old code: both workers read ``outbound``, fought, robbed and committed; only the return
    flight was claimed once. Kills, debris, vault loot and planet loot were booked twice."""
    from game.combat import calculate_combat_debris
    from game.timekeeper import credit
    from game.vault_raid import VAULT_TK_CAP_SEC

    conn, me, other = world
    if gated:
        import game.fleet as fleet

        _gate(monkeypatch, fleet, "_load_movement_row")
    credit(other[0], TK, "test", conn=conn)
    conn.commit()
    before = _deadlocks()
    for _ in range(1 if gated else ROUNDS):
        _stock(conn, other, FLEET)
        conn.execute("UPDATE planets SET metal = 900000, crystal = 900000 WHERE id = ?;", (other[1],))
        conn.commit()
        fleet_id = _launch(conn, me, other[1], STRONG)
        conn.execute(
            "UPDATE fleet_movements SET troops_json = ? WHERE id = ?;", (json.dumps({"militia": 50}), fleet_id)
        )
        conn.commit()
        start, debris = _stock_of(conn, other[1]), _debris(conn, other[1])
        kills = _kills(conn, me), _kills(conn, other)
        robbed, gained = _balance(conn, other), _balance(conn, me)

        done = _together(*[lambda: _tick(me[0])] * (2 if gated else 4))

        assert sum(done) == 1
        mine = _report(me, fleet_id)
        _report(other, fleet_id)
        assert mine["winner"] == "attacker"
        end = _stock_of(conn, other[1])
        assert sum(int(v) for v in mine["loot"].values()) > 0
        for key, had in start.items():
            assert int(end[key]) == int(had) - int(mine["loot"].get(key) or 0)
        metal, crystal = calculate_combat_debris(mine["attacker_losses"], mine["defender_losses"])
        assert _debris(conn, other[1]) == (debris[0] + metal, debris[1] + crystal)
        ground = mine["vault_raid"]["ground"]  # the troops of the raid count as kills as well
        assert _kills(conn, me) == kills[0] + _worth(mine["defender_losses"]) + _worth(ground["defender_losses"])
        assert _kills(conn, other) == kills[1] + _worth(mine["attacker_losses"]) + _worth(ground["attacker_losses"])
        take = min(robbed, VAULT_TK_CAP_SEC)
        assert take > 0
        assert (_balance(conn, other), _balance(conn, me)) == (robbed - take, gained + take)
        conn.execute("DELETE FROM fleet_movements;")
        conn.commit()
    assert _deadlocks() == before


@pytest.mark.parametrize("kind", ["pirate_base", "world_boss"])
def test_two_workers_hit_a_base_or_boss_once(world, monkeypatch, kind):
    """These targets have no planet; the movement row alone must stop the second worker."""
    import game.fleet as fleet

    conn, me, other = world
    if kind == "pirate_base":
        from game.pirates.bases import spawn_pirate_base

        spawned = spawn_pirate_base(conn, galaxy=1, faction_key="crimson_corsairs", announce=False, force=True)
        table, contributions, link = "pirate_bases", "pirate_base_contributions", "base_id"
    else:
        from game.world_boss import spawn_world_boss

        spawned = spawn_world_boss("ancient_leviathan", conn=conn, announce=False, force=True)
        table, contributions, link = "world_boss_events", "world_boss_contributions", "event_id"
    assert spawned["ok"], spawned
    conn.commit()
    (place,) = _rows(conn, f"SELECT id, galaxy, system, position FROM {table} WHERE status = 'active';")
    fleet_id = _launch(conn, me, other[1], STRONG)
    conn.execute(
        """
        UPDATE fleet_movements
        SET target_planet_id = NULL, target_galaxy = ?, target_system = ?, target_position = ?
        WHERE id = ?;
        """,
        (place["galaxy"], place["system"], place["position"], fleet_id),
    )
    conn.commit()
    before = _deadlocks()
    _gate(monkeypatch, fleet, "_load_movement_row")
    assert sum(_together(lambda: _tick(me[0]), lambda: _tick(me[0]))) == 1
    (row,) = _rows(conn, f"SELECT waves FROM {contributions} WHERE {link} = ?;", (place["id"],))
    assert int(row["waves"]) == 1
    _report(me, fleet_id)
    assert _deadlocks() == before


# ------------------------------------------------------------------ (2) one order for two players


@pytest.mark.parametrize("gated", [True, False])
def test_two_players_hit_each_other_at_the_same_moment(world, monkeypatch, gated):
    """Old code: each fight credited its attacker first, so the two held one score row each and
    waited for the other one. The gate sits right after the first credit."""
    import game.scoring as scoring
    from game.ranking import recalculate_ranks

    conn, me, other = world
    if gated:
        _gate(monkeypatch, scoring, "increment_destroyed_raw")
    before = _deadlocks()
    for _ in range(1 if gated else ROUNDS):
        _stock(conn, me, FLEET)
        _stock(conn, other, FLEET)
        there = _launch(conn, me, other[1], FLEET)
        back = _launch(conn, other, me[1], FLEET)
        kills = _kills(conn, me), _kills(conn, other)
        jobs = [lambda: _tick(me[0]), lambda: _tick(other[0])]
        if not gated:
            jobs.append(lambda: recalculate_ranks() and 0)  # rewrites every score row
        assert sum(_together(*jobs)) == 2
        first, second = _report(me, there), _report(other, back)
        for report in (first, second):  # both sides must be credited or the test proves nothing
            assert _worth(report["attacker_losses"]) > 0 and _worth(report["defender_losses"]) > 0
        assert _kills(conn, me) == kills[0] + _worth(first["defender_losses"]) + _worth(second["attacker_losses"])
        assert _kills(conn, other) == kills[1] + _worth(first["attacker_losses"]) + _worth(second["defender_losses"])
        conn.execute("DELETE FROM fleet_movements;")
        conn.commit()
    assert _deadlocks() == before


def test_two_players_rob_each_other(world, monkeypatch):
    """Old code: debit the defender, then credit the attacker - crosswise for two robbers."""
    import game.timekeeper as timekeeper
    from game.inventory import grant_inventory_item, inventory_amount
    from game.vault_raid import apply_vault_steal

    conn, me, other = world
    for player in (me, other):
        timekeeper.credit(player[0], TK, "test", conn=conn)
        assert grant_inventory_item(player[0], "container_basic", 3, conn=conn)
    conn.commit()
    before = _deadlocks()
    _gate(monkeypatch, timekeeper, "debit")

    def rob(attacker, defender):
        own = db()
        try:
            begin_write_transaction(own)
            out = apply_vault_steal(attacker_id=attacker[0], defender_id=defender[0], conn=own)
            commit(own)
            return out["timekeeper_stolen"], len(out["boxes_stolen"])
        except Exception:
            rollback(own)
            raise
        finally:
            own.close()

    mine, theirs = _together(lambda: rob(me, other), lambda: rob(other, me))
    assert mine[0] > 0 and theirs[0] > 0
    assert _balance(conn, me) == TK + mine[0] - theirs[0]
    assert _balance(conn, other) == TK + theirs[0] - mine[0]
    assert inventory_amount(me[0], "container_basic", conn=conn) == 3 + mine[1] - theirs[1]
    assert inventory_amount(other[0], "container_basic", conn=conn) == 3 + theirs[1] - mine[1]
    assert _deadlocks() == before


def test_two_players_outbid_each_other(world, monkeypatch):
    """Old code: pay from the own planet, then refund the other one - crosswise for two lots."""
    import game.auction_house as auction

    conn, me, other = world
    now, lots = int(time.time()), []
    for player in (me, other):
        lot = int(
            conn.execute(
                """
                INSERT INTO auction_house_listings (
                    box_key, currency, start_price, current_bid, starts_at, ends_at, status, created_at
                ) VALUES ('generic_supply_container', 'metal', 1000, 0, ?, ?, 'active', ?);
                """,
                (now, now + 3600, now),
            ).lastrowid
        )
        conn.commit()
        assert _bid(auction, player, lot, 1000)[:2] == (True, "bid_placed")
        lots.append(lot)
    before = _deadlocks()
    start = [int(_stock_of(conn, player[1])["metal"]) for player in (me, other)]
    _gate(monkeypatch, auction, "_debit_planet_resource")
    results = _together(lambda: _bid(auction, me, lots[1], 2000), lambda: _bid(auction, other, lots[0], 2000))
    assert [r[:2] for r in results] == [(True, "bid_placed")] * 2
    end = [int(_stock_of(conn, player[1])["metal"]) for player in (me, other)]
    assert end == [value - 2000 + 1000 for value in start]
    assert _deadlocks() == before


def _bid(auction, player, lot, amount):
    return auction.place_bid(
        player_id=player[0], planet_id=player[1], listing_id=lot, amount=amount, currency="metal"
    )


def test_colony_is_wiped_while_its_own_attack_lands(world):
    """The wipe recalls the attacks that started on the colony; one of them is being resolved."""
    conn, me, other = world
    before = _deadlocks()
    for _ in range(ROUNDS):
        colony = _colony(conn, other)
        _stock(conn, me, FLEET)
        _launch(conn, other, me[1], FLEET, origin=colony)
        _stock(conn, other, {}, planet=colony)
        wipe = _launch(conn, me, colony, {**STRONG, "planet_breaker": 1})
        done = _together(lambda: _tick(me[0]), lambda: _tick(other[0]))
        assert done[0] == 1 and done[1] in (0, 1)
        _report(me, wipe)
        assert _rows(conn, "SELECT id FROM planets WHERE id = ?;", (colony,)) == []
        conn.execute("DELETE FROM fleet_movements;")
        conn.commit()
    assert _deadlocks() == before


def test_the_garrison_is_read_under_the_lock(world):
    """Two different fleets on one planet: the second one meets what the first one left."""
    conn, me, other = world
    colony = _colony(conn, me)
    garrison = {k: v * 4 for k, v in FLEET.items()}
    before = _deadlocks()
    for _ in range(ROUNDS):
        _stock(conn, other, garrison)
        ids = [_launch(conn, me, other[1], FLEET, origin=origin) for origin in (me[1], colony)]
        assert sum(_together(lambda: _tick(me[0]), lambda: _tick(me[0]))) == 2
        reports = [_report(other, fleet_id) for fleet_id in ids]
        left = get_planet_ships(other[1], conn=conn)
        conn.commit()
        for key, had in garrison.items():
            assert left.get(key, 0) == had - sum(int(r["defender_losses"].get(key, 0)) for r in reports)
        conn.execute("DELETE FROM fleet_movements;")
        conn.commit()
    assert _deadlocks() == before
