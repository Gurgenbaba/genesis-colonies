"""GC-V2-PERF-002: fewer PostgreSQL round trips inside one HTTP request.

Private helper of ``game.db_pg``. Two things, both only for the checkout that is pinned to the request:

1. *Same read, same answer.* A plain ``SELECT`` with the same text and parameters is sent once. What can
   change the answer removes it, no matter on which connection of the request it happens:
   an INSERT/UPDATE removes the reads that name its table; a row or advisory lock, BEGIN and COMMIT remove
   everything except ``REFERENCE_TABLES``; DELETE (cascades), DDL, ROLLBACK (also to a SAVEPOINT), an error and
   anything unknown empty the store. "Read, lock, read again" therefore still reads again after the lock.
   Nothing survives the request.
2. *Late savepoints.* ``SAVEPOINT`` and ``RELEASE`` wait until a statement needs them and travel together.
   A savepoint around reads that were all answered from the store is never sent. As long as only plain reads
   followed a savepoint, the next one marks exactly the same state: the old one is used again under its new
   name instead of being released and set anew.
3. *Read ahead.* A page asks for the same rows every time. The process remembers which reads a player's last two
   calls of this address had in common and sends them together as soon as the first of them is needed: one round
   trip instead of dozens. The answers go into the store of point 1 and obey its rules. After a lock the store is
   empty and the reads behind the lock are fetched behind the lock (a "wave"). ``GC_PG_READ_AHEAD=off`` stops it.

``GC_PG_REQUEST_READS=off`` switches everything off without a new build.
"""

from __future__ import annotations

import os
import re
import threading
import time
from collections import OrderedDict
from functools import lru_cache
from typing import Any, Dict, List, Optional

_LOCKING = re.compile(r"\bFOR\s+(NO\s+KEY\s+UPDATE|KEY\s+SHARE|UPDATE|SHARE)\b", re.I)
_FUNCTION = re.compile(r"\b(PG_\w+|TXID_\w+|SETVAL|NEXTVAL|CURRVAL|LASTVAL|SET_CONFIG)\s*\(", re.I)
_VOLATILE = re.compile(r"\b(RANDOM|GEN_RANDOM_UUID|CLOCK_TIMESTAMP|NOW|STATEMENT_TIMESTAMP|CURRENT_SETTING)\s*\(|\bCURRENT_(TIME|DATE|TIMESTAMP)\b", re.I)
_WRITES = re.compile(r"\b(INSERT|UPDATE|DELETE|MERGE|INTO)\b", re.I)

READ, PLAIN, BARRIER, SAVEPOINT, RELEASE = "read", "plain", "barrier", "savepoint", "release"
WRITE, LOCK = "write", "lock"

_TARGET = re.compile(r"^\s*(?:UPDATE|INSERT(?:\s+OR\s+\w+)?\s+INTO|REPLACE\s+INTO)\s+\"?(\w+)", re.I)
_SOURCES = re.compile(r"\b(?:FROM|JOIN)\s+(\(|\"?\w+)", re.I)

# Account and galaxy facts that no planet or player lock protects: another request may change them before or
# after this one with the same right, so waiting for a lock does not make them outdated.
REFERENCE_TABLES = frozenset({
    "game_settings", "gd_galaxy_state", "gd_galaxy_personality_state", "gd_resolution_state", "gd_emergency_state",
    "alliance_technologies", "alliance_buildings", "player_commander", "player_commander_skills",
    "player_active_boosters", "server_events", "users", "alliances", "alliance_members",
})

# One id, no ORDER BY (LIMIT 1 only behind the primary key): the only shape ``prime`` may turn into an IN list.
_ONE_ID = re.compile(r"^\s*SELECT\s+(.+?)\s+FROM\s+(\w+)\s+WHERE\s+(\w+)\s*=\s*\?((?:\s+AND\s+\w+\s*[<>=]+\s*\d+)?)\s*(LIMIT\s+1)?\s*;?\s*$", re.I | re.S)

# Safety net for a request that lives unusually long: answers older than this are read again.
MAX_AGE_S = 2.0


@lru_cache(maxsize=4096)
def statement_kind(sql: str) -> str:
    head = sql.lstrip()[:24].upper()
    if head.startswith("SAVEPOINT "):
        return SAVEPOINT
    if head.startswith("RELEASE "):
        return RELEASE
    if head.startswith("SET LOCAL "):
        return PLAIN
    if not head.startswith(("SELECT", "WITH")):
        if head.startswith("BEGIN"):
            return LOCK
        return WRITE if _TARGET.match(sql) else BARRIER
    if _WRITES.search(_LOCKING.sub(" ", sql)):
        return BARRIER
    if _LOCKING.search(sql) or _FUNCTION.search(sql):
        return LOCK
    return PLAIN if _VOLATILE.search(sql) else READ


@lru_cache(maxsize=4096)
def _words(sql: str) -> frozenset:
    return frozenset(re.findall(r"\w+", sql.lower()))


@lru_cache(maxsize=4096)
def _is_reference(sql: str) -> bool:
    names = {name.strip('"').lower() for name in _SOURCES.findall(sql)}
    return bool(names) and names <= REFERENCE_TABLES


def savepoint_name(sql: str) -> str:
    return sql.strip().rstrip(";").split()[-1].strip('"').lower()


def _g() -> Any:
    try:
        from flask import g, has_request_context

        return g if has_request_context() else None
    except Exception:
        return None


def forget_reads() -> None:
    """Something may have changed: the next read of this request goes to the database."""
    ctx = _g()
    store = getattr(ctx, "gc_pg_reads", None) if ctx is not None else None
    if store:
        store.clear()
        _next_wave(ctx)


def forget_for(kind: str, sql: str) -> None:
    """Drop what this statement can make outdated (see the module text)."""
    if kind in (READ, PLAIN, SAVEPOINT, RELEASE):
        return
    store = read_store()
    if not store:
        return
    if kind == WRITE:
        table = _TARGET.match(sql).group(1).lower()
        gone = [key for key in store if table in _words(key[0])]
    elif kind == LOCK:
        gone = [key for key in store if not _is_reference(key[0])]
        if gone:
            _next_wave(_g())
    else:
        store.clear()
        _next_wave(_g())
        return
    for key in gone:
        del store[key]


def read_store() -> Optional[Dict[Any, Any]]:
    ctx = _g()
    return getattr(ctx, "gc_pg_reads", None) if ctx is not None else None


def enable_for_request(conn: Any) -> None:
    """Switch both savings on for the pinned checkout until the request ends."""
    ctx = _g()
    if ctx is None or getattr(ctx, "gc_pg_request_connection", None) is not conn:
        return
    if os.environ.get("GC_PG_REQUEST_READS", "on").strip().lower() in ("0", "off", "false", "no"):
        return
    if getattr(ctx, "gc_pg_reads", None) is None:
        ctx.gc_pg_reads = {}
        ctx.gc_pg_habit = _habit_of_request()
    conn._gc_saves_round_trips = True


# Classic pages that only show something. They load the same live state as ``/api/game-state``, once per colony and
# once more for the head of the page: hundreds of statements. Addresses that act when they are opened
# (``/upgrade/..``, ``/research_start/..``, ``/shop/return``, sign-in, ``/admin``) stay out.
PAGES = frozenset({
    "/overview", "/empire", "/trader-hub", "/buildings", "/research", "/techtree", "/galaxy", "/shipyard", "/defense",
    "/combat-simulator", "/logistics", "/fleet", "/alliance", "/inventory", "/space-lottery", "/auction-house",
    "/vote-center", "/galactic-politics", "/skilltree", "/login-rewards", "/comeback", "/premium", "/shop", "/creator",
    "/referrals", "/imperial-directives", "/initiation", "/story", "/ranking", "/search", "/records",
    "/banned-players", "/news", "/devlog", "/hall-of-fame", "/world-boss", "/chronicles", "/options", "/messages",
    "/planet-evolution",
})


def wanted_for_request() -> bool:
    """Read-only API calls and pages use it from the first statement on. Everything else has to ask for it."""
    try:
        from flask import has_request_context, request

        if not has_request_context() or request.method != "GET":
            return False
        if request.headers.get("Upgrade"):  # a WebSocket request lives for hours
            return False
        path = str(request.path or "")
        return path == "/v2" or path in PAGES or path.startswith("/api/") and not path.startswith("/api/admin/")
    except Exception:
        return False


def prime(conn: Any, sql: str, ids: Any) -> None:
    """Answer ``SELECT .. FROM t WHERE column = ?`` for many ids with one statement (request store only).

    The callers keep their simple one-row reads; without the store nothing is sent here.
    """
    store = read_store() if getattr(conn, "_gc_saves_round_trips", False) else None
    match = _ONE_ID.match(sql) if store is not None else None
    if match is None or (match.group(5) and match.group(3).lower() != "id"):
        return
    from game.db_pg import rewrite_sqlite_placeholders

    single = rewrite_sqlite_placeholders(sql)
    wanted = [i for i in dict.fromkeys(int(i) for i in ids) if remembered(store, read_key(single, (i,))) is None]
    if len(wanted) < 2:
        return
    columns, table, column, rest, _limit = match.groups()
    marks = ",".join("?" for _ in wanted)
    found: Dict[int, list] = {i: [] for i in wanted}
    rows = conn.execute(f"SELECT {column} AS gc_prime_id, {columns} FROM {table} WHERE {column} IN ({marks}) {rest};", tuple(wanted)).fetchall()
    for row in rows:
        data = {key: row[key] for key in row.keys()}
        found[int(data.pop("gc_prime_id"))].append(data)
    now = time.perf_counter()
    for i, known in found.items():
        store[read_key(single, (i,))] = (now, None, len(known), known)


# (player, address) -> one dict per wave: read -> number of calls in a row that needed it
_HABITS: "OrderedDict[Any, List[Dict[Any, int]]]" = OrderedDict()
_HABITS_LOCK = threading.Lock()
MAX_HABITS = 96  # per process, about 20 KB each
MAX_AHEAD = 120
MIN_AHEAD = 4
WARM_UP = 2  # an idle poll ends after its first read and must stay that cheap
_CHANGING_ARGS = frozenset({"since", "_", "t", "ts"})


class _Habit:
    __slots__ = ("name", "known", "used", "fetched", "sent")

    def __init__(self, name: Any, known: List[Dict[Any, int]]) -> None:
        self.name, self.known = name, known
        self.used: List[Dict[Any, int]] = [{}]
        self.fetched: set = set()  # waves that were read ahead
        self.sent = 0


def _habit_of_request() -> Optional[_Habit]:
    if os.environ.get("GC_PG_READ_AHEAD", "on").strip().lower() in ("0", "off", "false", "no"):
        return None
    try:
        from flask import request, session

        player = int(session.get("user_id") or 0)
        args = tuple(sorted((k, v) for k, v in request.args.items() if k not in _CHANGING_ARGS))
        name = (player, str(request.path), args)
    except Exception:
        return None
    if not player or len(str(args)) > 200:
        return None
    with _HABITS_LOCK:
        known = _HABITS.get(name) or []
        if known:
            _HABITS.move_to_end(name)
    return _Habit(name, known)


def _next_wave(ctx: Any) -> None:
    habit = getattr(ctx, "gc_pg_habit", None) if ctx is not None else None
    if habit is not None and habit.used[-1]:
        habit.used.append({})


def ahead_of(key: Any, store: Dict[Any, Any], missing: bool) -> List[Any]:
    """Note that this request needs the read. When it is missing: everything worth sending together with it."""
    habit = getattr(_g(), "gc_pg_habit", None)
    if habit is None:
        return []
    wave = len(habit.used) - 1
    known = habit.known[wave] if wave < len(habit.known) else {}
    if len(habit.used[wave]) < 2 * MAX_AHEAD and (key[1] or "%" not in key[0]):  # % means something else without values
        habit.used[wave][key] = known.get(key, 0) + 1
    if not missing:
        return []
    habit.sent += 1
    if wave in habit.fetched or known.get(key, 0) < 2 or habit.sent <= WARM_UP:
        return []
    keys = [k for k, calls in known.items() if calls >= 2 and remembered(store, k) is None][:MAX_AHEAD]
    if len(keys) < MIN_AHEAD or key not in keys:
        return []
    habit.fetched.add(wave)
    return keys


def forget_habit() -> None:
    """A read of the bundle failed: this address starts learning from zero."""
    ctx = _g()
    habit = getattr(ctx, "gc_pg_habit", None) if ctx is not None else None
    if habit is not None:
        ctx.gc_pg_habit = None
        with _HABITS_LOCK:
            _HABITS.pop(habit.name, None)


def keep_habit() -> None:
    """End of the request: what it needed is what the next call will probably need."""
    ctx = _g()
    habit = getattr(ctx, "gc_pg_habit", None) if ctx is not None else None
    if habit is None:
        return
    ctx.gc_pg_habit = None
    if sum(len(wave) for wave in habit.used) < MIN_AHEAD:
        return  # an idle poll: keep what the full answer taught us
    with _HABITS_LOCK:
        _HABITS[habit.name] = habit.used
        _HABITS.move_to_end(habit.name)
        while len(_HABITS) > MAX_HABITS:
            _HABITS.popitem(last=False)


def read_key(sql: str, params: Any) -> Any:
    try:
        values = tuple(params or ())
        key = (sql, values, tuple(type(v) for v in values))  # 1, 1.0 and True are not the same question
        hash(key)
        return key
    except TypeError:
        return None


def remembered(store: Dict[Any, Any], key: Any) -> Any:
    hit = store.get(key)
    if hit is None or time.perf_counter() - hit[0] > MAX_AGE_S:
        return None
    return hit


class LateSavepoints:
    """The savepoints of one connection: what the game asked for and what the server has to know."""

    __slots__ = ("pending", "open", "clean")

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.pending: List[tuple] = []  # (SAVEPOINT or RELEASE, name on the server), not sent yet
        self.open: List[tuple] = []  # (name in the game, name on the server), oldest first
        self.clean = ""  # newest savepoint on the server while only plain reads followed it

    def _index(self, name: str) -> int:
        for index in range(len(self.open) - 1, -1, -1):
            if self.open[index][0] == name:
                return index
        return -1

    def defer(self, kind: str, sql: str) -> bool:
        """True when the statement does not have to be sent now."""
        name = savepoint_name(sql)
        if kind == SAVEPOINT:
            if self.clean and self.pending == [(RELEASE, self.clean)]:
                self.pending = []
                self.open.append((name, self.clean))
            else:
                self.pending.append((SAVEPOINT, name))
                self.open.append((name, name))
            return True
        index = self._index(name)
        if index < 0:
            return False
        server_name = self.open[index][1]
        if self.pending and self.pending[-1] == (SAVEPOINT, server_name):
            self.pending.pop()  # nothing happened in between
        else:
            self.pending.append((RELEASE, server_name))
        del self.open[index:]
        return True

    def before(self, kind: str) -> List[str]:
        """Statements that have to reach the server in front of a statement of this kind."""
        if kind in (READ, PLAIN):
            if not any(what == SAVEPOINT for what, _name in self.pending):
                return []  # a release can wait, reads do not care
            self.clean = self.pending[-1][1] if self.pending[-1][0] == SAVEPOINT else ""
        else:
            self.clean = ""
        out = [("SAVEPOINT " if what == SAVEPOINT else "RELEASE SAVEPOINT ") + name for what, name in self.pending]
        self.pending = []
        return out

    def rollback_target(self, name: str) -> Optional[str]:
        """Server name for ROLLBACK TO; an empty text when nothing was sent since that savepoint."""
        index = self._index(name)
        if index < 0:
            return None
        server_name = self.open[index][1]
        del self.open[index + 1:]
        if (SAVEPOINT, server_name) in self.pending:
            del self.pending[self.pending.index((SAVEPOINT, server_name)) + 1:]
            return ""
        self.pending = []  # everything waiting belongs to savepoints that end here
        self.clean = server_name
        return server_name
