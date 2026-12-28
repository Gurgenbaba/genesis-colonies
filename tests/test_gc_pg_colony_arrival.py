"""A colony ship on a real PostgreSQL: a founding that works and one that is refused on arrival.

Runs in .github/workflows/pg-navigation-performance.yml.
"""

from __future__ import annotations

import json

import pytest

from tests.pg_fixtures import requires_postgres


@requires_postgres
@pytest.mark.parametrize("own_transaction", (True, False))
@pytest.mark.parametrize("refused", (False, True))
def test_colony_ship_arrives_once(pg_parity_db, monkeypatch, own_transaction, refused):
    from game.db import db
    from game.fleet import process_fleet_tick
    from game.models import get_planets_by_player
    from tests.test_fleet import _colonizable_world_field, _force_outbound_arrival, _fund_planet, _player, _send_world_colonize

    conn = db()
    try:
        uid = _player(conn=conn)
        pid = int(get_planets_by_player(uid, conn=conn)[0]["id"])
        _fund_planet(conn.cursor(), pid)
        conn.commit()
        ok, reason, result = _send_world_colonize(conn, uid, pid, _colonizable_world_field())
        assert ok, reason
        conn.commit()
        fleet_id = result["fleet"]["id"]
        _force_outbound_arrival(conn, fleet_id)
        if refused:
            monkeypatch.setattr("game.logic.check_planet_cap_available", lambda *a, **k: (False, "max_colonies"))
        for processed in (1, 0):
            tick = process_fleet_tick(player_id=uid, conn=conn, manage_transaction=own_transaction)
            conn.commit()
            assert tick["errors"] == []
            assert tick["processed_arrivals"] == processed
        row = conn.execute("SELECT status, ships_json FROM fleet_movements WHERE id = ?;", (fleet_id,)).fetchone()
        planets = conn.execute("SELECT COUNT(*) AS n FROM planets WHERE player_id = ?;", (uid,)).fetchone()["n"]
        conn.commit()
        if refused:
            assert (row["status"], planets) == ("returning", 1)
            assert json.loads(row["ships_json"]) == {"seed_ark": 1}
        else:
            assert planets == 2
            assert row is None or row["status"] != "outbound"
    finally:
        conn.rollback()
        conn.close()
