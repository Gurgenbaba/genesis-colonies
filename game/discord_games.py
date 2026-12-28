"""
Discord games that pay Timekeeper (GC-DISCORD-GAMES-001).

Owner of the rules, limits and payouts. Knows nothing about Discord messages:
game/discord_interactions.py turns the results into replies.

Every function runs inside the caller's write transaction. Timekeeper can be bought,
so nothing here ever takes a stake: players can only win.
"""

from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from .db import table_exists

DAY_TZ = ZoneInfo("Europe/Berlin")

DAILY_SEC = 10 * 60
QUIZ_SEC = 10 * 60
WEEK_SEC = 60 * 60
WEEK_DAYS_NEEDED = 5
ACTIVITIES = ("daily", "quiz", "hunt")

HUNT_SIZE = 4
HUNT_ASTEROIDS = 3
HUNT_SHOTS = 6
HUNT_REWARD_SEC = {0: 0, 1: 5 * 60, 2: 10 * 60, 3: 15 * 60}

# On a holiday every game pays double and the daily bonus brings a gift on top.
HOLIDAY_FACTOR = 2
HOUR = 3600
# (month, day): (key, gift). Easter moves and is worked out in holiday().
HOLIDAYS = {
    (1, 1): ("new_year", 3 * HOUR),
    (2, 14): ("valentine", HOUR),
    (10, 31): ("halloween", HOUR),
    (12, 6): ("nicholas", HOUR),
    (12, 24): ("christmas", 2 * HOUR),
    (12, 25): ("christmas", HOUR),
    (12, 26): ("christmas", HOUR),
    (12, 31): ("new_years_eve", 2 * HOUR),
}
EASTER_GIFT_SEC = HOUR
FIREWORKS = ("new_years_eve", "new_year")

MIN_DISCORD_AGE_DAYS = 14
DISCORD_EPOCH_MS = 1_420_070_400_000

GIVEAWAY_MAX_PRIZE_SEC = 72 * 3600
GIVEAWAY_MAX_WINNERS = 20
GIVEAWAY_MAX_HOURS = 14 * 24
GIVEAWAY_ANNOUNCE_TRIES = 5

TABLES = ("discord_game_claims", "discord_hunts", "discord_giveaways", "discord_giveaway_entries")


class Refused(Exception):
    """The player may not do this; args[0] is the reason key."""


def schema_ready(conn) -> bool:
    return all(table_exists(conn, name) for name in TABLES) and table_exists(conn, "timekeeper_balances")


# ---- time -------------------------------------------------------------------

def _local(now: float) -> datetime:
    return datetime.fromtimestamp(float(now), tz=DAY_TZ)


def day_id(now: float) -> str:
    return _local(now).date().isoformat()


def week_id(now: float) -> str:
    year, week, _ = _local(now).isocalendar()
    return f"{year}-W{week:02d}"


def _week_days(now: float) -> List[str]:
    today = _local(now).date()
    monday = today - timedelta(days=today.weekday())
    return [(monday + timedelta(days=i)).isoformat() for i in range(7)]


def next_day_ts(now: float) -> int:
    tomorrow = _local(now).date() + timedelta(days=1)
    return int(datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=DAY_TZ).timestamp())


def easter_sunday(year: int) -> date:
    """Gregorian Easter (anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def holiday(now: float) -> Optional[Dict[str, Any]]:
    today = _local(now).date()
    found = HOLIDAYS.get((today.month, today.day))
    if found is None and today - easter_sunday(today.year) in (timedelta(0), timedelta(days=1)):
        found = ("easter", EASTER_GIFT_SEC)
    if found is None:
        return None
    return {"key": found[0], "gift_sec": found[1], "fireworks": found[0] in FIREWORKS}


def reward_today(seconds: int, now: float) -> int:
    return seconds * HOLIDAY_FACTOR if holiday(now) else seconds


# ---- who may play -----------------------------------------------------------

def discord_created_at(discord_id: str) -> float:
    return ((int(discord_id) >> 22) + DISCORD_EPOCH_MS) / 1000.0


def require_player(conn, discord_id: str, now: float) -> int:
    """Game account behind a Discord account, or Refused."""
    did = str(discord_id or "").strip()
    if not did.isdigit():
        raise Refused("not_linked")
    row = conn.execute(
        """
        SELECT p.id AS id, p.banned_until AS banned_until
        FROM users u JOIN players p ON p.id = u.id
        WHERE u.discord_id = ? LIMIT 1;
        """,
        (did,),
    ).fetchone()
    if row is None:
        raise Refused("not_linked")
    if float(row["banned_until"] or 0) > now:
        raise Refused("banned")
    if now - discord_created_at(did) < MIN_DISCORD_AGE_DAYS * 86400:
        raise Refused("discord_too_young")
    return int(row["id"])


# ---- payouts ----------------------------------------------------------------

def _claim(conn, kind: str, period: str, player_id: int, discord_id: str, reward_sec: int, now: float) -> bool:
    """Take the one claim of this period and pay it. False when it is already taken."""
    from .timekeeper import credit

    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO discord_game_claims (kind, period, player_id, discord_id, reward_sec, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT DO NOTHING;
        """,
        (kind, period, int(player_id), str(discord_id), int(reward_sec), int(now)),
    )
    if cur.rowcount != 1:
        return False
    if reward_sec > 0:
        credit(int(player_id), int(reward_sec), f"discord:{kind}", conn=conn)
    return True


def _days_played(conn, player_id: int, now: float) -> int:
    days = _week_days(now)
    marks = ",".join("?" for _ in days)
    kinds = ",".join("?" for _ in ACTIVITIES)
    row = conn.execute(
        f"""
        SELECT COUNT(DISTINCT period) AS n FROM discord_game_claims
        WHERE player_id = ? AND kind IN ({kinds}) AND period IN ({marks});
        """,
        (int(player_id), *ACTIVITIES, *days),
    ).fetchone()
    return int(row["n"] or 0)


def _finish_activity(conn, kind: str, player_id: int, discord_id: str, reward_sec: int, now: float) -> Dict[str, Any]:
    done = _claim(conn, kind, day_id(now), player_id, discord_id, reward_sec, now)
    days = _days_played(conn, player_id, now)
    week_paid = 0
    if done and days >= WEEK_DAYS_NEEDED:
        if _claim(conn, "week", week_id(now), player_id, discord_id, WEEK_SEC, now):
            week_paid = WEEK_SEC
    return {"done": done, "reward_sec": reward_sec if done else 0, "days": days, "week_sec": week_paid}


def _todays_claim(conn, kind: str, player_id: int, discord_id: str, now: float) -> Optional[int]:
    """Reward of today's claim, None when it is still open."""
    row = conn.execute(
        """
        SELECT reward_sec FROM discord_game_claims
        WHERE kind = ? AND period = ? AND (player_id = ? OR discord_id = ?) LIMIT 1;
        """,
        (kind, day_id(now), int(player_id), str(discord_id)),
    ).fetchone()
    return None if row is None else int(row["reward_sec"] or 0)


def claim_daily(conn, player_id: int, discord_id: str, now: float) -> Dict[str, Any]:
    out = _finish_activity(conn, "daily", player_id, discord_id, reward_today(DAILY_SEC, now), now)
    special = holiday(now)
    out["gift_sec"] = 0
    if out["done"] and special and _claim(
        conn, "gift", day_id(now), player_id, discord_id, special["gift_sec"], now
    ):
        out["gift_sec"] = special["gift_sec"]
    return out


def status(conn, player_id: int, discord_id: str, now: float) -> Dict[str, Any]:
    from .timekeeper import get_balance

    return {
        "today": {kind: _todays_claim(conn, kind, player_id, discord_id, now) for kind in ACTIVITIES},
        "days": _days_played(conn, player_id, now),
        "balance_sec": get_balance(int(player_id), conn=conn),
    }


# ---- quiz -------------------------------------------------------------------

def quiz_answered(conn, player_id: int, discord_id: str, now: float) -> bool:
    return _todays_claim(conn, "quiz", player_id, discord_id, now) is not None


def answer_quiz(conn, player_id: int, discord_id: str, day: str, choice: int, now: float) -> Dict[str, Any]:
    from .discord_games_quiz import question_for

    if day != day_id(now):
        raise Refused("old_day")
    question = question_for(discord_id, day)
    correct = int(choice) == question["answer"]
    out = _finish_activity(conn, "quiz", player_id, discord_id, reward_today(QUIZ_SEC, now) if correct else 0, now)
    out.update(correct=correct, question=question)
    return out


# ---- asteroid hunt ----------------------------------------------------------

def _cells(text: Any) -> List[int]:
    return [int(part) for part in str(text or "").split(",") if part != ""]


def _neighbours(cell: int) -> List[int]:
    x, y = cell % HUNT_SIZE, cell // HUNT_SIZE
    return [
        ny * HUNT_SIZE + nx
        for ny in range(max(0, y - 1), min(HUNT_SIZE, y + 2))
        for nx in range(max(0, x - 1), min(HUNT_SIZE, x + 2))
        if (nx, ny) != (x, y)
    ]


def _hunt_view(asteroids: List[int], shots: List[int], day: str) -> Dict[str, Any]:
    hits = len(set(asteroids) & set(shots))
    over = hits == HUNT_ASTEROIDS or len(shots) >= HUNT_SHOTS
    cells: List[Dict[str, Any]] = []
    for cell in range(HUNT_SIZE * HUNT_SIZE):
        if cell in shots:
            if cell in asteroids:
                cells.append({"state": "hit"})
            else:
                cells.append({"state": "miss", "near": len(set(_neighbours(cell)) & set(asteroids))})
        else:
            # Hidden asteroids only leave the server once the round is over.
            cells.append({"state": "missed" if over and cell in asteroids else "hidden"})
    return {
        "day": day, "cells": cells, "hits": hits, "over": over,
        "shots_left": max(0, HUNT_SHOTS - len(shots)), "reward_sec": HUNT_REWARD_SEC[hits],
    }


def _hunt_row(conn, player_id: int, day: str):
    return conn.execute(
        "SELECT asteroids, shots, discord_id FROM discord_hunts WHERE day = ? AND player_id = ? LIMIT 1;",
        (day, int(player_id)),
    ).fetchone()


def open_hunt(conn, player_id: int, discord_id: str, now: float) -> Dict[str, Any]:
    """Today's board; created on the first call, afterwards the running one."""
    day = day_id(now)
    asteroids = secrets.SystemRandom().sample(range(HUNT_SIZE * HUNT_SIZE), HUNT_ASTEROIDS)
    conn.execute(
        """
        INSERT INTO discord_hunts (day, player_id, discord_id, asteroids, shots, created_at)
        VALUES (?, ?, ?, ?, '', ?)
        ON CONFLICT DO NOTHING;
        """,
        (day, int(player_id), str(discord_id), ",".join(map(str, sorted(asteroids))), int(now)),
    )
    row = _hunt_row(conn, player_id, day)
    if row is None or str(row["discord_id"]) != str(discord_id):
        raise Refused("already_today")
    return _hunt_view(_cells(row["asteroids"]), _cells(row["shots"]), day)


def shoot(conn, player_id: int, discord_id: str, day: str, cell: int, now: float) -> Dict[str, Any]:
    if day != day_id(now):
        raise Refused("old_day")
    row = _hunt_row(conn, player_id, day)
    if row is None or str(row["discord_id"]) != str(discord_id):
        raise Refused("already_today")
    asteroids, shots = _cells(row["asteroids"]), _cells(row["shots"])
    view = _hunt_view(asteroids, shots, day)
    if view["over"] or cell in shots or not 0 <= cell < HUNT_SIZE * HUNT_SIZE:
        return view
    cur = conn.cursor()
    cur.execute(
        "UPDATE discord_hunts SET shots = ? WHERE day = ? AND player_id = ? AND shots = ?;",
        (",".join(map(str, [*shots, cell])), day, int(player_id), str(row["shots"] or "")),
    )
    if cur.rowcount != 1:  # a second click was faster: show what it left behind
        row = _hunt_row(conn, player_id, day)
        return _hunt_view(asteroids, _cells(row["shots"]), day)
    view = _hunt_view(asteroids, [*shots, cell], day)
    if view["over"]:
        reward = reward_today(view["reward_sec"], now)
        view["result"] = _finish_activity(conn, "hunt", player_id, discord_id, reward, now)
    return view


# ---- giveaways --------------------------------------------------------------

def start_giveaway(
    conn, *, giveaway_id: str, channel_id: str, lang: str, title: str,
    prize_sec: int, winners: int, hours: int, created_by: str, now: float,
) -> Dict[str, Any]:
    if not (
        60 <= prize_sec <= GIVEAWAY_MAX_PRIZE_SEC
        and 1 <= winners <= GIVEAWAY_MAX_WINNERS
        and 1 <= hours <= GIVEAWAY_MAX_HOURS
    ):
        raise Refused("giveaway_limits")
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO discord_giveaways
            (id, channel_id, lang, title, prize_sec, winners, ends_at, created_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT DO NOTHING;
        """,
        (
            str(giveaway_id), str(channel_id), lang, title[:100], int(prize_sec), int(winners),
            int(now) + int(hours) * 3600, str(created_by), int(now),
        ),
    )
    return get_giveaway(conn, giveaway_id)


def get_giveaway(conn, giveaway_id: str) -> Dict[str, Any]:
    row = conn.execute("SELECT * FROM discord_giveaways WHERE id = ? LIMIT 1;", (str(giveaway_id),)).fetchone()
    if row is None:
        raise Refused("giveaway_gone")
    return dict(row)


def join_giveaway(
    conn, player_id: int, discord_id: str, giveaway_id: str, message_id: str, now: float,
) -> Dict[str, Any]:
    giveaway = get_giveaway(conn, giveaway_id)
    if giveaway["status"] != "open" or int(giveaway["ends_at"]) <= now:
        raise Refused("giveaway_over")
    if message_id and not giveaway["message_id"]:
        conn.execute(
            "UPDATE discord_giveaways SET message_id = ? WHERE id = ? AND message_id IS NULL;",
            (str(message_id), str(giveaway_id)),
        )
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO discord_giveaway_entries (giveaway_id, player_id, discord_id, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT DO NOTHING;
        """,
        (str(giveaway_id), int(player_id), str(discord_id), int(now)),
    )
    new = cur.rowcount == 1
    count = conn.execute(
        "SELECT COUNT(*) AS n FROM discord_giveaway_entries WHERE giveaway_id = ?;", (str(giveaway_id),)
    ).fetchone()
    return {"new": new, "entries": int(count["n"] or 0), "giveaway": giveaway}


def due_giveaways(conn, now: float) -> List[str]:
    rows = conn.execute(
        "SELECT id FROM discord_giveaways WHERE status = 'open' AND ends_at <= ? ORDER BY ends_at LIMIT 20;",
        (int(now),),
    ).fetchall()
    return [str(row["id"]) for row in rows]


def draw_giveaway(conn, giveaway_id: str, now: float) -> bool:
    """Close, draw and pay in one transaction. False when somebody else already did."""
    from .timekeeper import credit

    cur = conn.cursor()
    cur.execute(
        "UPDATE discord_giveaways SET status = 'done' WHERE id = ? AND status = 'open' AND ends_at <= ?;",
        (str(giveaway_id), int(now)),
    )
    if cur.rowcount != 1:
        return False
    giveaway = get_giveaway(conn, giveaway_id)
    # Accounts that were banned, deleted or unlinked in the meantime cannot win.
    rows = conn.execute(
        """
        SELECT e.player_id AS player_id
        FROM discord_giveaway_entries e
        JOIN players p ON p.id = e.player_id
        JOIN users u ON u.id = e.player_id AND u.discord_id = e.discord_id
        WHERE e.giveaway_id = ? AND COALESCE(p.banned_until, 0) <= ?
        ORDER BY e.player_id;
        """,
        (str(giveaway_id), int(now)),
    ).fetchall()
    pool = [int(row["player_id"]) for row in rows]
    lucky = secrets.SystemRandom().sample(pool, min(len(pool), int(giveaway["winners"])))
    for player_id in sorted(lucky):
        conn.execute(
            "UPDATE discord_giveaway_entries SET won = 1 WHERE giveaway_id = ? AND player_id = ?;",
            (str(giveaway_id), player_id),
        )
        credit(player_id, int(giveaway["prize_sec"]), "discord:giveaway", conn=conn)
    return True


def take_announcement(conn) -> Optional[Dict[str, Any]]:
    """Reserve one attempt to announce a drawn giveaway, so two workers never post it together."""
    row = conn.execute(
        """
        SELECT * FROM discord_giveaways
        WHERE status = 'done' AND announced = 0 AND announce_tries < ?
        ORDER BY announce_tries, ends_at LIMIT 1;
        """,
        (GIVEAWAY_ANNOUNCE_TRIES,),
    ).fetchone()
    if row is None:
        return None
    cur = conn.cursor()
    cur.execute(
        "UPDATE discord_giveaways SET announce_tries = announce_tries + 1 WHERE id = ? AND announce_tries = ?;",
        (str(row["id"]), int(row["announce_tries"])),
    )
    if cur.rowcount != 1:
        return None
    entries = conn.execute(
        "SELECT discord_id, won FROM discord_giveaway_entries WHERE giveaway_id = ? ORDER BY player_id;",
        (str(row["id"]),),
    ).fetchall()
    out = dict(row)
    out["entries"] = len(entries)
    out["winner_ids"] = [str(e["discord_id"]) for e in entries if int(e["won"] or 0)]
    return out


def mark_announced(conn, giveaway_id: str) -> None:
    conn.execute("UPDATE discord_giveaways SET announced = 1 WHERE id = ?;", (str(giveaway_id),))


def forget_player(conn, player_id: int) -> None:
    """Account deletion: drop everything that ties a Discord account to this player."""
    for table in ("discord_game_claims", "discord_hunts", "discord_giveaway_entries"):
        if table_exists(conn, table):
            conn.execute(f"DELETE FROM {table} WHERE player_id = ?;", (int(player_id),))
