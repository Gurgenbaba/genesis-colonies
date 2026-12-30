"""
Private Discord log of new accounts and new server members (GC-DISCORD-LOGS-001).

The maintenance worker calls run_log_tick(). Registration itself knows nothing about this: new
accounts are found by their id, so Discord can neither slow down nor break a registration.
Setup and environment variables: docs/DISCORD_LOGS.md
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import urllib.error
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from .config import _env_str, get_discord_bot_token
from .db import begin_write_transaction, commit, db, rollback, table_exists
from .discord_text import NO_PINGS, SUPPRESS_EMBEDS, plain

logger = logging.getLogger(__name__)

TABLE = "discord_log_state"
ACCOUNTS, MEMBERS = "accounts", "members"

LINES_PER_MESSAGE = 20
MESSAGES_PER_TICK = 3
MEMBERS_EVERY_SEC = 300
MEMBERS_PAGE = 1000
MEMBERS_MAX_PAGES = 50
RETRY_MAX_SEC = 3600

# Game bots and the accounts of the automatic browser tests.
SKIP_NAMES = ("gc_combat_bot_", "gc_pirate_", "sentinelqa")
TEST_MAILS = ("%@example.%", "%.test", "%.invalid", "%@localhost")


def enabled() -> bool:
    return _env_str("GC_DISCORD_LOGS").lower() not in ("0", "off", "false", "no") and bool(get_discord_bot_token())


def universe_name() -> str:
    from .network_auth import authority_key, current_universe_key

    key = current_universe_key()
    if key == authority_key():
        return "Beta"
    return f"UNI {key[3:]}" if re.fullmatch(r"uni\d+", key) else key.upper()


# ---- progress ---------------------------------------------------------------

def _load(conn, kind: str) -> Dict[str, Any]:
    row = conn.execute(f"SELECT * FROM {TABLE} WHERE kind = ? LIMIT 1;", (kind,)).fetchone()
    if row:
        return dict(row)
    return {"kind": kind, "reported_to": None, "seen_to": 0, "seen_at": 0, "total": 0, "fails": 0, "next_at": 0}


def _save(conn, state: Dict[str, Any], **changes: Any) -> None:
    state.update(changes)
    fields = ("kind", "reported_to", "seen_to", "seen_at", "total", "fails", "next_at")
    begin_write_transaction(conn)
    try:
        conn.execute(
            f"""
            INSERT INTO {TABLE} ({", ".join(fields)}) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(kind) DO UPDATE SET
                reported_to = excluded.reported_to, seen_to = excluded.seen_to, seen_at = excluded.seen_at,
                total = excluded.total, fails = excluded.fails, next_at = excluded.next_at;
            """,
            tuple(state[name] for name in fields),
        )
        commit(conn)
    except Exception:
        rollback(conn)
        raise


def _send(conn, channel_id: str, lines: List[str], key: str) -> None:
    from .discord_support import _discord_bot_post_json

    commit(conn)  # no transaction stays open while Discord answers
    _discord_bot_post_json(f"/channels/{channel_id}/messages", {
        "content": "\n".join(lines),
        "allowed_mentions": NO_PINGS,
        "flags": SUPPRESS_EMBEDS,
        # If only the answer got lost, Discord recognises the retry and does not post twice.
        "nonce": hashlib.sha256(key.encode()).hexdigest()[:24],
        "enforce_nonce": True,
    })


def _retry_after(exc: Exception) -> int:
    if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
        try:
            return int(float(exc.headers.get("Retry-After") or 0)) + 1
        except (AttributeError, ValueError):
            pass
    return 0


# ---- new accounts -----------------------------------------------------------

def _accounts(conn, after: int, up_to: int, limit: int) -> List[Dict[str, Any]]:
    """Accounts in the order of their id. The mail address itself never leaves the database."""
    from .network_auth import NETWORK_LINK_TABLE

    linked = (
        f"EXISTS (SELECT 1 FROM {NETWORK_LINK_TABLE} l WHERE l.local_user_id = u.id)"
        if table_exists(conn, NETWORK_LINK_TABLE) else "1 = 0"
    )
    rows = conn.execute(
        f"""
        SELECT u.id, u.username, u.is_admin, u.registered_at, COALESCE(p.name, u.username) AS name,
               CASE WHEN COALESCE(u.email, '') <> '' THEN 1 ELSE 0 END AS has_mail,
               CASE WHEN COALESCE(u.discord_id, '') <> '' THEN 1 ELSE 0 END AS has_discord,
               CASE WHEN COALESCE(u.registration_ip, '') <> '' THEN 1 ELSE 0 END AS by_form,
               CASE WHEN {" OR ".join("LOWER(u.email) LIKE ?" for _ in TEST_MAILS)} THEN 1 ELSE 0 END AS test_mail,
               CASE WHEN {linked} THEN 1 ELSE 0 END AS from_network
        FROM users u LEFT JOIN players p ON p.id = u.id
        WHERE u.id > ? AND u.id <= ?
        ORDER BY u.id LIMIT ?;
        """,
        (*TEST_MAILS, int(after), int(up_to), int(limit)),
    ).fetchall()
    return [dict(row) for row in rows]


def _way(account: Dict[str, Any]) -> Optional[str]:
    """How the account was made; None for bots, admins, test accounts and accounts made by scripts."""
    more = [part.strip().lower() for part in _env_str("DISCORD_LOG_SKIP_NAMES").split(",") if part.strip()]
    if account["is_admin"] or account["test_mail"]:
        return None
    if str(account["username"]).lower().startswith((*SKIP_NAMES, *more)):
        return None
    if account["from_network"]:
        return "Beta-Konto"
    # Only the mail form stores an address of the visitor, so linking Discord right afterwards changes nothing.
    if account["has_discord"] and not account["by_form"]:
        return "Discord"
    return "E-Mail" if account["has_mail"] else None


def _tick_accounts(conn, state: Dict[str, Any], channel_id: str, now: int) -> int:
    row = conn.execute("SELECT COALESCE(MAX(id), 0) AS n FROM users;").fetchone()
    newest, universe = int(row["n"]), universe_name()
    if state["reported_to"] is None:
        total = sum(1 for account in _accounts(conn, 0, newest, newest) if _way(account))
        _send(conn, channel_id, [f"📒 Registrierungs-Log für **{universe}** läuft. Bisher {total} Konten."],
              f"{ACCOUNTS}:{universe}:start:{newest}")
        _save(conn, state, reported_to=newest, seen_to=newest, seen_at=now, total=total, fails=0, next_at=0)
        return 0

    sent = 0
    for _ in range(MESSAGES_PER_TICK):
        accounts = _accounts(conn, state["reported_to"], state["seen_to"], LINES_PER_MESSAGE)
        if not accounts:
            break
        total, lines = state["total"], []
        for account in accounts:
            way = _way(account)
            if way:
                total += 1
                at = int(account["registered_at"] or state["seen_at"])
                lines.append(f"🆕 **{plain(account['name'])}** · {universe} · {way} · <t:{at}:f> · Nr. {total}")
        last = int(accounts[-1]["id"])
        if lines:
            _send(conn, channel_id, lines, f"{ACCOUNTS}:{universe}:{state['reported_to']}:{last}")
            sent += len(lines)
        _save(conn, state, reported_to=last, total=total, fails=0, next_at=0)
    else:
        return sent  # maybe more is waiting: the next tick goes on

    # Accounts seen now are reported by the next tick; by then the registration is finished.
    if newest > state["seen_to"]:
        _save(conn, state, reported_to=state["seen_to"], seen_to=newest, seen_at=now)
    return sent


# ---- new server members -----------------------------------------------------

def _joined_micros(member: Dict[str, Any]) -> int:
    try:
        joined = datetime.fromisoformat(str(member.get("joined_at") or "").replace("Z", "+00:00"))
        return int(joined.timestamp()) * 1_000_000 + joined.microsecond
    except ValueError:
        return 0


def _members(guild_id: str) -> List[Dict[str, Any]]:
    """Everyone on the server except bots. Needs the Server Members intent of the application."""
    from .discord_support import _discord_bot_request

    people: List[Dict[str, Any]] = []
    after = "0"
    for _ in range(MEMBERS_MAX_PAGES):
        page = json.loads(_discord_bot_request("GET", f"/guilds/{guild_id}/members?limit={MEMBERS_PAGE}&after={after}"))
        people += [member for member in page if not member["user"].get("bot")]
        if len(page) < MEMBERS_PAGE:
            return people
        after = max((member["user"]["id"] for member in page), key=int)
    raise RuntimeError("member list too long")


def _tick_members(conn, state: Dict[str, Any], channel_id: str, now: int) -> int:
    commit(conn)
    people = _members(_env_str("DISCORD_GAMES_GUILD_ID"))
    if not people:
        raise RuntimeError("member list empty")
    newest = max(_joined_micros(member) for member in people)
    done = {"seen_at": now, "total": len(people), "fails": 0, "next_at": now + MEMBERS_EVERY_SEC}
    if state["reported_to"] is None:
        _send(conn, channel_id, [f"📒 Server-Log läuft. Gerade {len(people)} Mitglieder."], f"{MEMBERS}:start:{newest}")
        _save(conn, state, reported_to=newest, seen_to=newest, **done)
        return 0

    joined = sorted((m for m in people if _joined_micros(m) > state["reported_to"]), key=_joined_micros)
    left = state["total"] + len(joined) - len(people)
    lines = [
        f"➡️ **{plain(m['user'].get('global_name') or m['user'].get('username'))}** ist dem Server beigetreten"
        f" · <t:{_joined_micros(m) // 1_000_000}:f>"
        for m in joined[:LINES_PER_MESSAGE]
    ]
    if len(joined) > LINES_PER_MESSAGE:
        lines.append(f"➡️ und {len(joined) - LINES_PER_MESSAGE} weitere")
    if left > 0:
        lines.append("⬅️ 1 Mitglied hat den Server verlassen" if left == 1
                     else f"⬅️ {left} Mitglieder haben den Server verlassen")
    if lines:
        lines.append(f"Jetzt {len(people)} Mitglieder")
        _send(conn, channel_id, lines, f"{MEMBERS}:{state['seen_at']}:{newest}:{len(people)}")
    reported_to = max(newest, state["reported_to"])
    _save(conn, state, reported_to=reported_to, seen_to=reported_to, **done)
    return len(joined)


# ---- worker -----------------------------------------------------------------

def _run(conn, kind: str, tick: Callable[..., int], channel_id: str, now: int) -> Dict[str, Any]:
    state = _load(conn, kind)
    if now < state["next_at"]:
        return {"ok": True, "waiting": True}
    try:
        return {"ok": True, "sent": tick(conn, state, channel_id, now)}
    except Exception as exc:
        # Nothing counts as reported, so the same lines are tried again later.
        rollback(conn)
        fails = state["fails"] + 1
        wait = max(_retry_after(exc), min(RETRY_MAX_SEC, 60 * 2 ** min(fails - 1, 6)))
        error = f"HTTP {exc.code}" if isinstance(exc, urllib.error.HTTPError) else type(exc).__name__
        logger.warning("discord log %s failed (%s), next try in %s s", kind, error, wait)
        _save(conn, _load(conn, kind), fails=fails, next_at=now + wait)
        return {"ok": False, "error": error, "retry_in_sec": wait}


def run_log_tick(now: Optional[float] = None) -> Dict[str, Any]:
    """Report what is new. Called by the maintenance worker; does nothing until it is set up."""
    accounts_channel = _env_str("DISCORD_LOG_ACCOUNTS_CHANNEL_ID")
    members_channel = _env_str("DISCORD_LOG_MEMBERS_CHANNEL_ID")
    jobs: List[Tuple[str, Callable[..., int], str]] = []
    if accounts_channel:
        jobs.append((ACCOUNTS, _tick_accounts, accounts_channel))
    if members_channel and _env_str("DISCORD_GAMES_GUILD_ID"):
        jobs.append((MEMBERS, _tick_members, members_channel))
    if not jobs or not enabled():
        return {"ok": True, "skipped": True}

    at = int(time.time() if now is None else now)
    conn = db()
    try:
        if not table_exists(conn, TABLE):
            return {"ok": True, "skipped": True}
        results = {kind: _run(conn, kind, tick, channel, at) for kind, tick, channel in jobs}
    finally:
        conn.close()
    return {"ok": all(result["ok"] for result in results.values()), **results}
