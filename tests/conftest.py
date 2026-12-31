"""
Pytest hooks for Genesis Colonies.

GC-PERF-PG-PARITY-001: load isolated Postgres fixtures from pg_fixtures.py
so session-scoped dependencies resolve correctly.
"""

import uuid

import pytest

pytest_plugins = ["pg_fixtures"]


def _uuids_that_pass_the_name_filter():
    """About 150 tests build player names from ``uuid4()``. Now and then such a random part hits
    the name filter (for example 1488) and an unrelated test fails, so draw again in that case."""
    import uuid

    from game.name_policy import validate_player_name

    draw = uuid.uuid4

    def uuid4():
        while True:
            value = draw()
            parts = [value.hex[:n] for n in range(4, 13)] + [f"{value.int % 10**n:0{n}d}" for n in range(4, 13)]
            if all(validate_player_name(f"x_{part}")[0] for part in parts):
                return value

    uuid.uuid4 = uuid4


_uuids_that_pass_the_name_filter()


def _own_database_for_each_worker_while_collecting():
    """Many files import ``app`` at the top, and that import builds the schema. Without GC_DB_PATH all workers
    did that in the same new game/game.db: now and then two added one column at once ("duplicate column name")."""
    import os
    import tempfile
    from pathlib import Path

    worker = os.environ.get("PYTEST_XDIST_WORKER")
    if not worker or os.environ.get("GC_DB_PATH"):
        return None
    import game.db as dbmod

    dbmod.DB_PATH = Path(tempfile.mkdtemp(prefix=f"gc-{worker}-")) / "game.db"
    return dbmod.DB_PATH


_COLLECTING_DB = _own_database_for_each_worker_while_collecting()


@pytest.fixture(scope="session")
def _session_default_db(tmp_path_factory):
    """Empty core-schema database for tests that never choose one themselves."""
    import game.db as dbmod
    from game.models import init_db

    path = tmp_path_factory.mktemp("default_db") / "game.db"
    with pytest.MonkeyPatch.context() as mp:
        mp.delenv("DATABASE_URL", raising=False)
        mp.setenv("GC_DB_BACKEND", "sqlite")
        mp.setenv("GC_DB_PATH", str(path))
        init_db()
    return dbmod.BASE_DIR / "game.db", path


@pytest.fixture(autouse=True)
def _never_use_the_developers_database(_session_default_db):
    """Without GC_DB_PATH the game falls back to game/game.db: some tests only passed
    when an older run had left that file behind, and they wrote into the local save.
    """
    import game.db as dbmod

    default, replacement = _session_default_db
    if str(dbmod.DB_PATH) in (str(default), str(_COLLECTING_DB)):
        dbmod.DB_PATH = replacement
    yield


@pytest.fixture(autouse=True)
def _reset_auth_rate_limits_between_tests():
    """`game.security._LOGIN_BUCKETS`/`_REGISTER_BUCKETS` are process-global
    dicts keyed by client IP, and the Flask test client always uses the same
    IP. Since `game.security` is never `importlib.reload()`-ed between tests
    (only `app`/`game.models`/`game.db` typically are), those buckets
    otherwise accumulate across the whole pytest session and start
    rate-limiting unrelated tests' logins once ~10 logins have happened
    anywhere before them — a real, reproducible cross-test contamination
    bug, not flakiness. `game.security.reset_auth_rate_limits()` already
    existed as the canonical fix for exactly this (previously only called
    manually by a couple of test files); making it autouse closes the gap
    for every test instead of leaving most of the suite exposed.
    """
    from game.security import reset_auth_rate_limits

    reset_auth_rate_limits()
    yield


@pytest.fixture(autouse=True)
def _own_ban_signal_for_each_test(tmp_path_factory):
    """`signal_ban_change` touches one file in the temp folder that every process on this machine watches.
    A ban in another test run emptied the login cache in the middle of an unrelated test, and an old file
    did the same to the first request of every run.
    """
    import game.auth as auth

    before = auth._BAN_SIGNAL_PATH, auth._ban_signal_seen
    auth._BAN_SIGNAL_PATH = str(tmp_path_factory.getbasetemp() / f"ban_signal_{uuid.uuid4().hex}")
    auth._ban_signal_seen = 0
    yield
    auth._BAN_SIGNAL_PATH, auth._ban_signal_seen = before


@pytest.fixture(autouse=True)
def _reset_presence_suppression_between_tests():
    """`touch_player_online` skips its DB write while a player id is "fresh" in a
    process-global dict. Every test starts with the same small player ids in a new
    database, so an earlier test's login could hide the online mark of a later one.
    """
    from game.models import clear_presence_local_for_tests

    clear_presence_local_for_tests()
    yield


class _HomesFarFromTestCoordinates:
    """New players start at a random place. About 60 tests found colonies at fixed places such as 1:2:3, and now
    and then the start planet already stood there ("coordinate_occupied"). Test players therefore start in
    systems 420 to 490, which no test names; everything else stays as random as in the game."""

    def __getattr__(self, name):
        import random

        return getattr(random, name)

    def randint(self, low, high):
        import random

        from game.galaxy import SYSTEM_MAX, SYSTEM_MIN

        return random.randint(420, 490) if (low, high) == (SYSTEM_MIN, SYSTEM_MAX) else random.randint(low, high)


@pytest.fixture(autouse=True)
def _start_planets_never_take_a_tests_coordinates(monkeypatch):
    import game.galaxy as galaxy

    monkeypatch.setattr(galaxy, "random", _HomesFarFromTestCoordinates())


@pytest.fixture(autouse=True)
def _reset_galaxy_count_cache_between_tests():
    """`get_galaxy_max` caches the admin setting for a few seconds across databases."""
    import game.galaxy as galaxy

    galaxy._GALAXY_MAX_CACHE = (0.0, 0)
    yield


def unlock_colony_slots(conn, homeworld_id: int, slots: int = 1) -> None:
    """Bump a homeworld's `planet_level` to unlock `slots` additional colony
    slots for `colonize_planet()` (GC-976A gate,
    `game/planet_evolution/expansion_protocol.py::EXPANSION_SLOT_GATES`).

    Fixtures predating GC-976A used to assume a fresh homeworld could found a
    2nd/3rd colony unconditionally; the evolution-slot gate now blocks that
    with `planet_evolution_colony_slot_required` unless the homeworld has
    reached the required level. Shared here (instead of duplicated per test
    file) since it's pure test setup, not game logic under test.

    `slots` beyond the hardcoded `EXPANSION_SLOT_GATES` table (currently up to
    6) are resolved via the same extrapolation the production code uses for
    later slots (`next_expansion_slot_homeworld_level`), instead of capping at
    the last table entry — needed by tests that colonize more than 6 times.

    Monotonic (`MAX(planet_level, required)`): a test that first unlocks 1
    slot and later needs a 2nd (e.g. via a second helper call after already
    founding a colony) must not have its homeworld's level *lowered* back
    down to the 1-slot threshold, which would re-lock the slot it already
    used.

    Also matures existing non-homeworld colonies to
    `COLONY_MATURITY_REQUIRED_LEVEL` so the PE maturity gate allows the next
    founding (breadth-follows-depth rule).
    """
    from game.planet_evolution.expansion_protocol import (
        next_expansion_slot_homeworld_level,
    )

    required_level = next_expansion_slot_homeworld_level(int(slots) - 1)
    if required_level is None:
        # Late empire: Ark table maxed — keep HW at least at last table gate.
        required_level = 30
    conn.execute(
        "UPDATE planets SET planet_level = MAX(planet_level, ?) WHERE id = ?;",
        (int(required_level), int(homeworld_id)),
    )
    row = conn.execute(
        "SELECT player_id FROM planets WHERE id = ? LIMIT 1;",
        (int(homeworld_id),),
    ).fetchone()
    if row is not None:
        mature_owned_colonies(conn, int(row["player_id"] if hasattr(row, "keys") else row[0]))
    conn.commit()


def mature_owned_colonies(conn, player_id: int, level: int | None = None) -> None:
    """Raise all non-homeworld colonies to at least the PE maturity gate level."""
    from game.planet_evolution.expansion_protocol import COLONY_MATURITY_REQUIRED_LEVEL

    target = int(level if level is not None else COLONY_MATURITY_REQUIRED_LEVEL)
    conn.execute(
        """
        UPDATE planets
        SET planet_level = MAX(COALESCE(planet_level, 0), ?)
        WHERE player_id = ? AND COALESCE(is_homeworld, 0) = 0;
        """,
        (target, int(player_id)),
    )
    conn.commit()
