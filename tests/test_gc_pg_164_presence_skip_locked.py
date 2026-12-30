"""Heartbeats must never wait on a player's row lock.

GC-PG-164 solved this with a ``FOR UPDATE SKIP LOCKED`` mirror into
``players.last_seen``. GC-PG-172 removed the mirror altogether, so the rule
now holds because the PostgreSQL write path never touches ``players`` at all.
"""

from game import presence_store


class _Conn:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((" ".join(str(sql).split()), tuple(params)))


def _assert_presence_table_only(conn):
    assert len(conn.calls) == 1
    sql = conn.calls[0][0]
    assert sql.startswith("INSERT INTO player_presence ")
    assert "players" not in sql
    assert "FOR UPDATE" not in sql


def test_heartbeat_never_touches_the_busy_players_row():
    conn = _Conn()
    presence_store.touch_presence(conn, 7, now=1000, backend="postgres")
    _assert_presence_table_only(conn)
    assert conn.calls[0][1] == (7, 1000, 1000)


def test_bulk_heartbeat_never_touches_the_busy_players_rows():
    conn = _Conn()
    presence_store.touch_presence_bulk(conn, [9, 7], now=1000, backend="postgres")
    _assert_presence_table_only(conn)
    assert conn.calls[0][1] == (7, 1000, 1000, 9, 1000, 1000)


def test_heartbeat_does_not_move_presence_backwards():
    conn = _Conn()
    presence_store.touch_presence(conn, 7, now=1000, backend="postgres")
    assert "WHERE player_presence.last_seen < excluded.last_seen" in conn.calls[0][0]
