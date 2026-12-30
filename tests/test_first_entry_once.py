"""Two first actions of a player at the same moment: both look, both find nothing, both create the entry.

On PostgreSQL the duplicate key of the second one aborted its whole action (a launched fleet, a started building).
Runs on SQLite, and on PostgreSQL with GC_DEADLOCK_TEST_BACKEND=postgres and GC_TEST_POSTGRES_URL.
"""

from __future__ import annotations

import time

import pytest

from game.battle_pass import _ensure_player_row, ensure_default_season
from game.codex import record_codex_route_visit
from game.commander_classes import _ensure_row
from game.db import db
from game.inventory import grant_inventory_item
from game.login_rewards import _insert_progress
from game.models import get_planet_buildings
from game.planet_evolution.economy import ensure_special_resource_row
from game.planet_evolution.repository import ensure_planet_culture
from game.playercard import ensure_player_card
from tests.test_fleet_send_once import game as game  # noqa: F401 - the fixture

ITEM = "container_basic"


def _season(conn):
    ensure_default_season(conn=conn)
    return int(conn.execute("SELECT MIN(id) AS n FROM battle_pass_seasons;").fetchone()["n"])


# table, whose id, the action
FIRST = {
    "battle_pass": ("player_battle_pass", "player_id", lambda p, c: _ensure_player_row(p.uid, _season(c), conn=c, now=time.time())),
    "login_reward": ("login_reward_progress", "player_id", lambda p, c: _insert_progress(p.uid, conn=c, now=time.time())),
    "codex": ("player_unlocks", "user_id", lambda p, c: record_codex_route_visit(p.uid, "/fleet", conn=c)),
    "commander": ("player_commander", "player_id", lambda p, c: _ensure_row(p.uid, conn=c)),
    "buildings": ("planet_buildings", "planet_id", lambda p, c: get_planet_buildings(p.home, conn=c)),
    "special": ("planet_special_resources", "planet_id", lambda p, c: ensure_special_resource_row(p.home, "test_dust", c)),
    "culture": ("planet_culture", "planet_id", lambda p, c: ensure_planet_culture(p.home, c)),
    "card": ("player_cards", "player_id", lambda p, c: ensure_player_card(p.uid, conn=c)),
    "inventory": ("player_inventory_items", "user_id", lambda p, c: grant_inventory_item(p.uid, ITEM, 3, conn=c)),
}


class Blind:
    """The first look at the table finds nothing, exactly as if the other action were not committed yet."""

    def __init__(self, conn, table, left=None):
        self.conn, self.table, self.left = conn, table, left if left is not None else [1]

    def __getattr__(self, name):
        return getattr(self.conn, name)

    def cursor(self):
        return Blind(self.conn.cursor(), self.table, self.left)

    def execute(self, sql, params=()):
        if self.left and sql.lstrip().upper().startswith("SELECT") and self.table in sql:
            self.left.pop()
            return self.conn.execute("SELECT 1 AS n WHERE 1 = 0;")
        return self.conn.execute(sql, params)


@pytest.mark.parametrize("kind", list(FIRST))
def test_the_second_first_action_goes_on(game, kind):  # noqa: F811
    p, (table, owner, act) = game.player(), FIRST[kind]
    conn = db()
    try:
        whose = p.home if owner == "planet_id" else p.uid
        rows = lambda: [dict(r) for r in conn.execute(f"SELECT * FROM {table} WHERE {owner} = ?;", (whose,)).fetchall()]
        conn.execute(f"DELETE FROM {table} WHERE {owner} = ?;", (whose,))
        act(p, conn)
        first = rows()
        assert len(first) == 1
        if kind == "battle_pass":
            conn.execute("UPDATE player_battle_pass SET xp = 70 WHERE player_id = ?;", (p.uid,))
        if kind == "login_reward":
            conn.execute("UPDATE login_reward_progress SET current_day = 4 WHERE player_id = ?;", (p.uid,))
        answer = act(p, Blind(conn, table, [] if kind == "login_reward" else [1]))
        after = rows()  # on PostgreSQL this read fails when the action was aborted
        assert len(after) == 1
        if kind == "battle_pass":
            assert answer["xp"] == 70, "points stored by the other action stay"
        elif kind == "login_reward":
            assert answer["current_day"] == 4 and answer["cycle_id"] == first[0]["cycle_id"]
        elif kind == "codex":
            assert answer is False
        elif kind == "inventory":
            assert after[0]["amount"] == 6, "both gifts arrive"
        else:
            assert after == first
    finally:
        conn.rollback()
        conn.close()


def test_nothing_changed_is_reported_as_zero(game):  # noqa: F811
    """The PostgreSQL cursor said -1, and code that asks for 0 took "nothing happened" for a success."""
    p, conn = game.player(), db()
    try:
        assert conn.execute("UPDATE planets SET metal = metal WHERE id = ?;", (-5,)).rowcount == 0
        assert conn.execute("DELETE FROM planets WHERE id = ?;", (-5,)).rowcount == 0
        assert conn.execute("UPDATE planets SET metal = metal WHERE id = ?;", (p.home,)).rowcount == 1
    finally:
        conn.rollback()
        conn.close()
