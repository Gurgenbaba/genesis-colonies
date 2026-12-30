"""
PostgreSQL adapter for game.db (GC-PERF-DB-002).

Owner remains game.db — this module is a private dialect adapter:
- ``?`` placeholders → ``%s``
- sqlite3.Row-like access via dict rows
- Connection checkout from a process-local pool
"""

from __future__ import annotations

import logging
import os
import threading
import time
from contextlib import contextmanager
from functools import lru_cache
from typing import Any, Iterable, Iterator, Optional, Sequence

from game import pg_request_reads

_LOG = logging.getLogger(__name__)


# Both only look at the text of the statement. The game has a few hundred texts and sends them again and again.
@lru_cache(maxsize=4096)
def _needs_sqlite_dialect_rewrite(sql: str) -> bool:
    """True when runtime SQL still uses SQLite-only idioms (ensure_* / legacy helpers)."""
    upper = str(sql or "").upper()
    if "PRAGMA" in upper:
        return True
    if "AUTOINCREMENT" in upper:
        return True
    if "INSERT OR IGNORE" in upper or "INSERT OR REPLACE" in upper:
        return True
    if "REPLACE INTO" in upper:
        return True
    if "BEGIN IMMEDIATE" in upper or "BEGIN EXCLUSIVE" in upper or "BEGIN DEFERRED" in upper:
        return True
    if "DATETIME('NOW')" in upper or 'DATETIME("NOW")' in upper:
        return True
    if "STRFTIME" in upper:
        return True
    # SQLite scalar MAX(a,b) / MIN(a,b) — Postgres only has aggregate MAX/MIN
    from game.sql_pg_rewrite import has_sqlite_scalar_minmax

    if has_sqlite_scalar_minmax(sql):
        return True
    return False


@lru_cache(maxsize=4096)
def rewrite_sqlite_placeholders(sql: str) -> str:
    """Rewrite unbound ``?`` placeholders to psycopg ``%s`` (skip quotes/comments)."""
    out: list[str] = []
    i = 0
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False
    text = str(sql or "")
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_line_comment:
            out.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue
        if in_block_comment:
            out.append(ch)
            if ch == "*" and nxt == "/":
                out.append(nxt)
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_single:
            out.append(ch)
            if ch == "'" and nxt == "'":
                out.append(nxt)
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            out.append(ch)
            if ch == '"':
                in_double = False
            i += 1
            continue
        if ch == "-" and nxt == "-":
            out.append(ch)
            out.append(nxt)
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            out.append(ch)
            out.append(nxt)
            in_block_comment = True
            i += 2
            continue
        if ch == "'":
            in_single = True
            out.append(ch)
            i += 1
            continue
        if ch == '"':
            in_double = True
            out.append(ch)
            i += 1
            continue
        if ch == "?":
            out.append("%s")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


class PgRow(dict):
    """Mapping row with optional integer index access (sqlite3.Row compatibility)."""

    __slots__ = ("_keys",)

    def __init__(self, mapping: dict[str, Any]):
        super().__init__(mapping)
        self._keys = tuple(mapping.keys())

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return super().__getitem__(self._keys[key])
        return super().__getitem__(key)

    def keys(self):  # type: ignore[override]
        return self._keys


def _invalidate_request_hot_read_caches_for_sql(sql: str) -> None:
    """Invalidate request memos when legacy code writes their backing tables."""
    if not str(sql or "").lstrip()[:8].upper().startswith(("INSERT", "UPDATE", "DELETE", "REPLACE")):
        return
    text = " ".join(str(sql or "").strip().upper().split())
    if not text.startswith(("INSERT ", "UPDATE ", "DELETE ", "REPLACE ")):
        return
    try:
        from flask import g, has_request_context

        if not has_request_context():
            return
        if "GAME_SETTINGS" in text:
            g.gc_game_settings_cache = None
        if "PLANET_BUILDINGS" in text:
            g.gc_planet_buildings_cache = {}
        if "RESEARCH_LEVELS" in text:
            g.gc_research_levels_cache = {}
        if "PLANETS" in text:
            g.gc_planet_row_cache = {}
            g.gc_context_planet_cache = {}
            g.gc_active_planet_id_cache = {}
        if "PLAYER_CONTEXT" in text or " PLAYERS " in f" {text} ":
            g.gc_context_planet_cache = {}
            g.gc_active_planet_id_cache = {}
        if "PLAYER_COMMANDER" in text:
            g.gc_commander_row_cache = {}
        if "PLAYER_COMMANDER_SKILLS" in text:
            g.gc_commander_skills_cache = {}
        if "PLANET_MINE_EVOLUTION" in text:
            g.gc_mine_evolution_ranks_cache = {}
    except Exception:
        pass


def _changes_schema_metadata(sql: str) -> bool:
    """DDL that can add or remove tables or columns. Indexes are not part of the cached metadata."""
    words = str(sql or "").lstrip()[:60].upper().split()
    return bool(words) and words[0] in ("CREATE", "ALTER", "DROP") and "INDEX" not in words[1:3]


def _row_count(cur: Any) -> int:
    """Rows touched, as sqlite3 reports it: 0 means nothing matched, -1 only that the driver does not know."""
    count = getattr(cur, "rowcount", None)
    return -1 if count is None else int(count)


class PgCursor:
    def __init__(self, raw_cursor: Any, connection: Any = None) -> None:
        self._cur = raw_cursor
        # sqlite3.Cursor.connection — used by _ensure_game_settings commit path
        self.connection = connection
        self._lastrowid: Optional[int] = None
        # True after INSERT until lastrowid is read — avoid lastval() RTT on bulk seeds
        self._lastrowid_pending = False
        self.rowcount: int = -1
        self.description = None
        self._skipped_result = False
        self._replay: Optional[list] = None  # rows of a read this request already knows (GC-V2-PERF-002)

    @property
    def lastrowid(self) -> Optional[int]:
        if self._lastrowid_pending:
            self._resolve_lastrowid()
        return self._lastrowid

    @lastrowid.setter
    def lastrowid(self, value: Optional[int]) -> None:
        self._lastrowid = value
        self._lastrowid_pending = False

    def _resolve_lastrowid(self) -> None:
        """Resolve serial/identity id via lastval() (SAVEPOINT — must not abort TX)."""
        self._lastrowid_pending = False
        self._lastrowid = None
        try:
            self._cur.execute("SAVEPOINT gc_lastval")
            try:
                lv = self._cur.execute("SELECT lastval() AS id").fetchone()
                if lv is not None:
                    self._lastrowid = int(lv["id"] if isinstance(lv, dict) else lv[0])
                self._cur.execute("RELEASE SAVEPOINT gc_lastval")
            except Exception:
                self._lastrowid = None
                try:
                    self._cur.execute("ROLLBACK TO SAVEPOINT gc_lastval")
                except Exception:
                    pass
        except Exception:
            self._lastrowid = None

    def execute(self, sql: str, params: Sequence[Any] | None = None):
        text = str(sql or "")
        self._skipped_result = False
        self._replay = None
        if _needs_sqlite_dialect_rewrite(text):
            from game.sql_pg_rewrite import rewrite_sqlite_statement

            dialect = rewrite_sqlite_statement(text)
            if not dialect:
                # e.g. PRAGMA — no-op on Postgres (fetchall → [])
                self.description = None
                self.rowcount = -1
                # keep lastrowid (sqlite keeps it across no-ops)
                self._skipped_result = True
                return self
            text = dialect
        rewritten = rewrite_sqlite_placeholders(text)
        kind = pg_request_reads.statement_kind(text)
        store = key = None
        if getattr(self.connection, "_gc_saves_round_trips", False):
            if kind in (pg_request_reads.SAVEPOINT, pg_request_reads.RELEASE):
                if self.connection.defer_savepoint(kind, text):
                    self.description = None
                    self.rowcount = -1
                    self._skipped_result = True
                    return self
            elif kind == pg_request_reads.READ:
                store = pg_request_reads.read_store()
                key = pg_request_reads.read_key(rewritten, params) if store is not None else None
                hit = pg_request_reads.remembered(store, key) if key is not None else None
                if key is not None:
                    ahead = pg_request_reads.ahead_of(key, store, hit is None)
                    if ahead and self.connection.read_ahead(ahead, store):
                        hit = pg_request_reads.remembered(store, key)
                if hit is not None:
                    self.description, self.rowcount = hit[1], hit[2]
                    self._replay = list(hit[3])
                    return self
            if kind == pg_request_reads.BARRIER and rewritten.lstrip()[:12].upper() == "ROLLBACK TO ":
                target = self.connection.rollback_target(rewritten)
                if target is not None:
                    pg_request_reads.forget_reads()
                    if not target:
                        self.description = None
                        self.rowcount = -1
                        self._skipped_result = True
                        return self
                    rewritten = f"ROLLBACK TO SAVEPOINT {target}"
            self.connection.send_late_savepoints(self._cur, kind)
        pg_request_reads.forget_for(kind, text)
        perf_timing = bool(getattr(self.connection, "_gc_perf_cursor_timing", False))
        perf_t0 = time.perf_counter() if perf_timing else 0.0
        try:
            if params is None:
                self._cur.execute(rewritten)
            else:
                self._cur.execute(rewritten, tuple(params))
        except Exception:
            pg_request_reads.forget_reads()
            raise
        finally:
            if perf_timing:
                try:
                    from game.live_state import record_request_perf_sql_timing

                    record_request_perf_sql_timing(
                        text,
                        (time.perf_counter() - perf_t0) * 1000.0,
                    )
                except Exception:
                    pass
        self.description = self._cur.description
        self.rowcount = _row_count(self._cur)
        _invalidate_request_hot_read_caches_for_sql(text)
        # GC-PERF-PG-SCHEMA-CACHE-001: tests/migrations may execute DDL through
        # this wrapper. Runtime schema is immutable after migrate, but clearing
        # on real DDL keeps metadata caches correct for migration/tests too.
        if _changes_schema_metadata(rewritten):
            clear_postgres_schema_metadata_cache()
        # Match sqlite3: lastrowid persists across non-INSERT statements.
        # Resolve lazily — bulk INSERT seeds (game_settings) must not pay lastval RTT.
        if rewritten.lstrip().upper().startswith("INSERT"):
            self._lastrowid = None
            self._lastrowid_pending = True
        if key is not None:
            rows = self._cur.fetchall() or []
            store[key] = (time.perf_counter(), self.description, self.rowcount, rows)
            self._replay = list(rows)
        return self

    def executemany(self, sql: str, seq_of_params: Iterable[Sequence[Any]]):
        text = str(sql or "")
        if _needs_sqlite_dialect_rewrite(text):
            from game.sql_pg_rewrite import rewrite_sqlite_statement

            dialect = rewrite_sqlite_statement(text)
            if not dialect:
                self.rowcount = -1
                return self
            text = dialect
        rewritten = rewrite_sqlite_placeholders(text)
        self._replay = None
        if getattr(self.connection, "_gc_saves_round_trips", False):
            self.connection.send_late_savepoints(self._cur, pg_request_reads.WRITE)
        pg_request_reads.forget_reads()
        perf_timing = bool(getattr(self.connection, "_gc_perf_cursor_timing", False))
        perf_t0 = time.perf_counter() if perf_timing else 0.0
        try:
            self._cur.executemany(rewritten, list(seq_of_params))
        finally:
            if perf_timing:
                try:
                    from game.live_state import record_request_perf_sql_timing

                    record_request_perf_sql_timing(
                        text,
                        (time.perf_counter() - perf_t0) * 1000.0,
                    )
                except Exception:
                    pass
        self.rowcount = _row_count(self._cur)
        _invalidate_request_hot_read_caches_for_sql(text)
        if rewritten.lstrip().upper().startswith(("CREATE ", "ALTER ", "DROP ")):
            clear_postgres_schema_metadata_cache()
        if rewritten.lstrip().upper().startswith("INSERT"):
            self._lastrowid = None
            self._lastrowid_pending = True
        return self

    def _wrap_row(self, row: Any) -> Any:
        if row is None:
            return None
        if isinstance(row, dict):
            return PgRow(row)
        if hasattr(row, "keys"):
            return PgRow({k: row[k] for k in row.keys()})
        return row

    def fetchone(self):
        if self._skipped_result:
            return None
        if self._replay is not None:
            return self._wrap_row(self._replay.pop(0)) if self._replay else None
        return self._wrap_row(self._cur.fetchone())

    def fetchall(self):
        if self._skipped_result:
            return []
        if self._replay is not None:
            known, self._replay = self._replay, []
            return [self._wrap_row(r) for r in known]
        rows = self._cur.fetchall() or []
        return [self._wrap_row(r) for r in rows]

    def close(self) -> None:
        try:
            self._cur.close()
        except Exception:
            pass


class PgConnection:
    """Thin sqlite3.Connection-shaped wrapper around a psycopg connection."""

    def __init__(self, raw_conn: Any) -> None:
        self._conn = raw_conn
        self.row_factory = None
        self._in_tx = False
        self._gc_saves_round_trips = False
        self._late_savepoints = pg_request_reads.LateSavepoints()

    def _status(self) -> Optional[int]:
        """psycopg transaction status: 0 idle, 2 in transaction, 3 aborted; None when unknown."""
        try:
            return int(self._conn.info.transaction_status)
        except Exception:
            return None

    def defer_savepoint(self, kind: str, sql: str) -> bool:
        """Hold SAVEPOINT / RELEASE back, only inside a healthy open transaction."""
        status = self._status()
        healthy = status == 2 or (status == 0 and self._in_tx)
        return healthy and self._late_savepoints.defer(kind, sql)

    def rollback_target(self, sql: str) -> Optional[str]:
        target = self._late_savepoints.rollback_target(pg_request_reads.savepoint_name(sql))
        # "" means nothing was sent since; an aborted transaction has to be rewound for real
        return None if target == "" and self._status() == 3 else target

    def send_late_savepoints(self, raw_cursor: Any, kind: str) -> None:
        waiting = self._late_savepoints.before(kind)
        if len(waiting) == 1:
            raw_cursor.execute(waiting[0])
        elif waiting:  # one message; several commands can not be a prepared statement
            raw_cursor.execute("; ".join(waiting), prepare=False)

    def read_ahead(self, keys: Sequence[Any], store: dict) -> bool:
        """Send known reads in one message and put the answers into the request store.

        A failing read must not hurt the request: inside a transaction a savepoint of its own surrounds the bundle.
        """
        import psycopg
        from psycopg.rows import dict_row

        status = self._status()
        if status not in (0, 2) or not psycopg.Pipeline.is_supported():
            return False
        guarded = status == 2 or getattr(self._conn, "autocommit", None) is not True
        started = time.perf_counter()
        cursors = []
        try:
            with self._conn.pipeline():
                if guarded:
                    self._conn.execute("SAVEPOINT gc_read_ahead")
                for key in keys:
                    cur = self._conn.cursor(row_factory=dict_row)
                    cur.execute(key[0], key[1] or None)
                    cursors.append(cur)
                if guarded:
                    self._conn.execute("RELEASE SAVEPOINT gc_read_ahead")
            answers = [(cur.description, _row_count(cur), cur.fetchall() or []) for cur in cursors]
        except psycopg.Error as exc:
            _LOG.warning("read ahead of %d reads failed: %s", len(keys), type(exc).__name__)
            pg_request_reads.forget_habit()
            if guarded and self._status() == 3:
                if status == 0:  # nothing but the bundle happened in this transaction
                    self._conn.rollback()
                else:
                    self._conn.execute("ROLLBACK TO SAVEPOINT gc_read_ahead")
                    self._conn.execute("RELEASE SAVEPOINT gc_read_ahead")
            return False
        now = time.perf_counter()
        for key, answer in zip(keys, answers):
            store[key] = (now, *answer)
        if getattr(self, "_gc_perf_cursor_timing", False):
            try:
                from game.live_state import record_request_perf_sql_timing

                record_request_perf_sql_timing("SELECT read_ahead", (now - started) * 1000.0)
            except Exception:
                pass
        return True

    def begin(self) -> bool:
        """Open a transaction without a message of its own. False: the caller has to send BEGIN.

        psycopg sends BEGIN by itself in front of the first statement when autocommit is off.
        """
        if getattr(self._conn, "autocommit", None) is not False or self._status() != 0:
            return False
        self._in_tx = True
        pg_request_reads.forget_for(pg_request_reads.LOCK, "")
        return True

    @contextmanager
    def single_reads(self) -> Iterator[None]:
        """Reads that stand alone: no BEGIN in front and no ROLLBACK behind. Inside a transaction nothing changes."""
        alone = getattr(self._conn, "autocommit", None) is False and self._status() == 0 and not self._in_tx
        if alone:
            self._conn.autocommit = True  # only a flag of the client, psycopg sends nothing
        try:
            yield
        finally:
            if alone:
                self._conn.autocommit = False

    @property
    def in_transaction(self) -> bool:
        try:
            info = getattr(self._conn, "info", None)
            if info is not None and getattr(info, "transaction_status", None) is not None:
                # 0 = IDLE in psycopg
                status = int(info.transaction_status)
                return status != 0 or bool(self._in_tx)
        except Exception:
            pass
        return bool(self._in_tx)

    def cursor(self) -> PgCursor:
        from psycopg.rows import dict_row

        return PgCursor(self._conn.cursor(row_factory=dict_row), connection=self)

    def execute(self, sql: str, params: Sequence[Any] | None = None) -> PgCursor:
        cur = self.cursor()
        cur.execute(sql, params)
        return cur

    def commit(self) -> None:
        self._late_savepoints.reset()
        if self._gc_saves_round_trips:
            pg_request_reads.forget_for(pg_request_reads.LOCK, "")
        else:  # another connection of the request: only now its writes are visible to the pinned one
            pg_request_reads.forget_reads()
        self._conn.commit()
        self._in_tx = False

    def rollback(self) -> None:
        self._late_savepoints.reset()
        pg_request_reads.forget_reads()
        self._conn.rollback()
        self._in_tx = False

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass

    def set_trace_callback(self, callback) -> None:  # noqa: ANN001
        """No-op — Postgres path uses optional logging elsewhere."""
        return None


_POOL_LOCK = threading.Lock()
_POOL: Any = None


def get_database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url.startswith("postgres://"):
        # psycopg expects postgresql://
        url = "postgresql://" + url[len("postgres://") :]
    return url


def get_pool_max_size() -> int:
    raw = os.environ.get("GC_PG_POOL_MAX", "10").strip()
    try:
        return max(1, min(64, int(raw)))
    except ValueError:
        return 10


def get_connect_timeout_s() -> int:
    raw = os.environ.get("GC_PG_CONNECT_TIMEOUT", "20").strip()
    try:
        return max(3, min(120, int(raw)))
    except ValueError:
        return 20


def get_pool_checkout_timeout_s() -> float:
    # Short default: waiting 30s occupies a gunicorn thread and starves the pool.
    raw = os.environ.get("GC_PG_POOL_TIMEOUT", "3").strip()
    try:
        return float(max(1, min(300, int(raw))))
    except ValueError:
        return 3.0


def _pool_configure(conn: Any) -> None:
    """Apply session timeouts so remote PG (Railway proxy) cannot hang forever."""
    stmt = os.environ.get("GC_PG_STATEMENT_TIMEOUT", "60s").strip() or "60s"
    lock = os.environ.get("GC_PG_LOCK_TIMEOUT", "15s").strip() or "15s"
    # SET does not accept bind params for these units; values come from env only.
    conn.execute(f"SET statement_timeout = '{stmt}'")
    conn.execute(f"SET lock_timeout = '{lock}'")
    # Persist session SETs even if a later TX rolls back (see PostgreSQL SET docs).
    conn.commit()


def _ensure_pool() -> Any:
    global _POOL
    if _POOL is not None:
        return _POOL
    with _POOL_LOCK:
        if _POOL is not None:
            return _POOL
        try:
            from psycopg_pool import ConnectionPool
        except ImportError as exc:
            raise NotImplementedError(
                "PostgreSQL backend requires psycopg and psycopg_pool. "
                "Install: pip install 'psycopg[binary]' psycopg_pool"
            ) from exc
        url = get_database_url()
        if not url:
            raise NotImplementedError(
                "GC_DB_BACKEND=postgres requires DATABASE_URL (postgresql://…)."
            )
        _POOL = ConnectionPool(
            conninfo=url,
            min_size=1,
            max_size=get_pool_max_size(),
            timeout=get_pool_checkout_timeout_s(),
            open=True,
            kwargs={
                "autocommit": False,
                "connect_timeout": get_connect_timeout_s(),
            },
            configure=_pool_configure,
        )
        return _POOL


def connect_postgres_migration() -> PgConnection:
    """
    Direct autocommit connection for migrate.py (not pooled).

    GC-PERF-PG-SCHEMA-001: migration runner must not hold pool checkout across DDL.
    """
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise NotImplementedError(
            "PostgreSQL migrations require: pip install 'psycopg[binary]'"
        ) from exc
    url = get_database_url()
    if not url:
        raise NotImplementedError(
            "GC_DB_BACKEND=postgres requires DATABASE_URL for migrate.py"
        )
    raw = psycopg.connect(
        url,
        autocommit=True,
        row_factory=dict_row,
        connect_timeout=get_connect_timeout_s(),
    )
    return PgConnection(raw)


def connect_postgres() -> PgConnection:
    """Checkout a pooled connection wrapped for sqlite-style call sites."""
    pool = _ensure_pool()
    raw = pool.getconn()
    wrapped = PgConnection(raw)

    # Return to pool on close. This must be idempotent: request teardown may
    # defensively close a wrapper that a domain helper already closed.
    returned = False
    return_lock = threading.Lock()

    def _close_and_return() -> None:
        nonlocal returned
        with return_lock:
            if returned:
                return
            returned = True
        try:
            if wrapped.in_transaction:
                wrapped.rollback()
        except Exception:
            pass
        try:
            pool.putconn(raw)
        except Exception:
            try:
                raw.close()
            except Exception:
                pass

    wrapped.close = _close_and_return  # type: ignore[method-assign]
    return wrapped


def close_pool() -> None:
    global _POOL
    with _POOL_LOCK:
        if _POOL is not None:
            try:
                _POOL.close()
            except Exception:
                pass
            _POOL = None
    clear_postgres_schema_metadata_cache()


# Schema is immutable mid-process after migrate. Per-table metadata caching still
# costs one Railway/Postgres round-trip for every distinct table touched by a cold
# worker (50-100+ on game-state). Warm the complete public schema in one query.
_PG_SCHEMA_CACHE_LOCK = threading.RLock()
_PG_TABLE_EXISTS_CACHE: dict[str, bool] = {}
_PG_TABLE_COLUMNS_CACHE: dict[str, frozenset[str]] = {}
_PG_TABLES_WARM = False
_PG_COLUMNS_WARM = False


def clear_postgres_schema_metadata_cache(table_name: str | None = None) -> None:
    """Invalidate process-local PG schema metadata after DDL or between test databases."""
    global _PG_TABLES_WARM, _PG_COLUMNS_WARM
    with _PG_SCHEMA_CACHE_LOCK:
        if table_name is None:
            _PG_TABLE_EXISTS_CACHE.clear()
            _PG_TABLE_COLUMNS_CACHE.clear()
        else:
            key = str(table_name)
            _PG_TABLE_EXISTS_CACHE.pop(key, None)
            _PG_TABLE_COLUMNS_CACHE.pop(key, None)
        # Any DDL can alter dependent metadata. The next read bulk-refreshes the
        # schema instead of paying one query per table.
        _PG_TABLES_WARM = False
        _PG_COLUMNS_WARM = False


def _warm_postgres_table_cache(conn: PgConnection) -> None:
    global _PG_TABLES_WARM
    with _PG_SCHEMA_CACHE_LOCK:
        if _PG_TABLES_WARM:
            return
        rows = conn.execute(
            """
            SELECT table_name AS name
            FROM information_schema.tables
            WHERE table_schema = 'public';
            """,
            (),
        ).fetchall()
        _PG_TABLE_EXISTS_CACHE.clear()
        _PG_TABLE_EXISTS_CACHE.update({str(row["name"]): True for row in rows})
        _PG_TABLES_WARM = True


def _warm_postgres_columns_cache(conn: PgConnection) -> None:
    global _PG_COLUMNS_WARM
    with _PG_SCHEMA_CACHE_LOCK:
        if _PG_COLUMNS_WARM:
            return
        rows = conn.execute(
            """
            SELECT table_name, column_name AS name
            FROM information_schema.columns
            WHERE table_schema = 'public';
            """,
            (),
        ).fetchall()
        by_table: dict[str, set[str]] = {}
        for row in rows:
            table = str(row["table_name"])
            by_table.setdefault(table, set()).add(str(row["name"]))
        _PG_TABLE_COLUMNS_CACHE.clear()
        _PG_TABLE_COLUMNS_CACHE.update(
            {table: frozenset(columns) for table, columns in by_table.items()}
        )
        _PG_COLUMNS_WARM = True


def postgres_table_exists(conn: PgConnection, table_name: str) -> bool:
    key = str(table_name)
    _warm_postgres_table_cache(conn)
    with _PG_SCHEMA_CACHE_LOCK:
        return bool(_PG_TABLE_EXISTS_CACHE.get(key, False))


def postgres_index_exists(conn: PgConnection, index_name: str) -> bool:
    cur = conn.execute(
        """
        SELECT 1
        FROM pg_indexes
        WHERE schemaname = 'public' AND indexname = ?
        LIMIT 1;
        """,
        (str(index_name),),
    )
    return cur.fetchone() is not None


def postgres_table_columns(conn: PgConnection, table_name: str) -> set[str]:
    key = str(table_name)
    _warm_postgres_columns_cache(conn)
    with _PG_SCHEMA_CACHE_LOCK:
        cached = _PG_TABLE_COLUMNS_CACHE.get(key, frozenset())
        # Callers historically receive a mutable set. Never expose cache storage.
        return set(cached)
