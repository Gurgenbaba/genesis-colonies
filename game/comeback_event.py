"""GC-COMEBACK-001: comeback event with daily gifts, a welcome back package, a farewell gift and a shop discount.

Off by default (``GC_COMEBACK_EVENT``). The event ends by itself: every check compares the clock with the end moment,
so nothing has to be switched off on the last night. Days are calendar days in Europe/Berlin.

Every number a player can win is in ``DAYS``, ``WELCOME`` and ``FAREWELL``. Nothing the shop sells is given away.
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Mapping, Optional, Tuple
from zoneinfo import ZoneInfo

from .db import begin_write_transaction, commit, db, rollback, table_exists

logger = logging.getLogger(__name__)

ZONE = ZoneInfo("Europe/Berlin")
DEFAULT_KEY = "2027-01"
DEFAULT_END = "2027-01-10 23:59:59"
DEFAULT_SHOP_PERCENT = 25
MAX_SHOP_PERCENT = 50
AWAY_SEC = 14 * 86400  # away at least this long: welcome back package
CATCH_UP_PER_DAY = 2  # missed days a player can collect on one day, besides the gift of the day
MIN_ACCOUNT_AGE_SEC = 24 * 3600
MIN_PLANET_LEVEL = 3
OLD_ACCOUNT_SEC = 14 * 86400  # accounts this old are always welcome, whatever their planet level
FLOOR_PER_HOUR = {"metal": 15000, "crystal": 10000}  # small colonies get at least this for one hour of production
REFERENCE_WINDOW_SEC = 30 * 86400
PENDING_CACHE_SEC = 60.0


def _gift(items=(), *, tk=0, hours=0, shards=0, xp=0, big=False) -> Dict[str, Any]:
    """``tk`` = Timekeeper minutes, ``hours`` = hours of the active colony's own production."""
    return {"items": tuple(items), "tk": tk * 60, "hours": hours, "shards": shards, "xp": xp, "big": big}


EVENT, LAB, ARMY, WRECK = "container_event_special", "container_research_cache", "container_military_cache", "container_wreckage"
WORK, SPEED, FIND, LUCK = "booster_production_25", "booster_fleet_speed_25_24h", "booster_expedition_loot_25_24h", "booster_container_luck_24h"

# Counted back from the last day: the last entry is the last day (10 January), the fourth is New Year's Eve.
DAYS: Tuple[Dict[str, Any], ...] = (
    _gift([(EVENT, 1)], tk=30, shards=60),
    _gift([(LAB, 1), (WORK, 2)], hours=2),
    _gift([(ARMY, 1), (SPEED, 1)], tk=30),
    _gift([(EVENT, 2)], tk=60, shards=100, xp=100, big=True),
    _gift([(EVENT, 2), (LUCK, 1)], tk=120, hours=4, big=True),
    _gift([(LAB, 1), (FIND, 1)], xp=100),
    _gift([(WRECK, 1)], tk=30, shards=80),
    _gift([(ARMY, 1), (WORK, 2)], hours=2),
    _gift([(LAB, 2)], tk=30, xp=100),
    _gift([(EVENT, 2)], tk=60, hours=3, shards=120, big=True),
    _gift([(WRECK, 1), (SPEED, 1)], hours=2),
    _gift([(ARMY, 1), (FIND, 1)], tk=30),
    _gift([(LAB, 1), (LUCK, 1)], shards=90, xp=100),
    _gift([(EVENT, 2)], tk=120, hours=4, shards=150, xp=200, big=True),
)
WELCOME = _gift([(EVENT, 2), (LAB, 2), (ARMY, 2), (WORK, 3), (SPEED, 1), (LUCK, 1)], tk=360, hours=12, shards=150, xp=200, big=True)
FAREWELL = _gift([(EVENT, 3)], tk=180, hours=6, xp=200, big=True)

PIC = {"tk": "img/pass/timekeeper.webp", "xp": "img/pass/xp.webp", "shards": "img/collectibles/fragment_alien.webp",
       "metal": "img/res/Ferronit.webp", "crystal": "img/res/Crytite.webp",
       # these boosters have no picture of their own in the catalog
       SPEED: "img/collectibles/fleet_hyperdrive_module.webp", FIND: "img/collectibles/fleet_nav_chip.webp",
       LUCK: "img/collectibles/fragment_artifact_alpha.webp"}

_started: Dict[str, int] = {}
_pending: Dict[Tuple[str, int], Tuple[float, int]] = {}


# ---------- switch and clock ----------

def comeback_mode() -> str:
    """``GC_COMEBACK_EVENT``: ``off`` (default) | ``test`` (only ``GC_COMEBACK_USER_IDS``) | ``on``."""
    raw = str(os.environ.get("GC_COMEBACK_EVENT", "off") or "off").strip().lower()
    if raw in ("1", "true", "yes", "on", "all"):
        return "on"
    return "test" if raw in ("test", "allowlist", "beta") else "off"


def _listed(player_id: Optional[int]) -> bool:
    raw = str(os.environ.get("GC_COMEBACK_USER_IDS", "") or "").replace(";", ",")
    return bool(player_id) and str(int(player_id)) in {part.strip() for part in raw.split(",")}


def _moment(raw: str) -> Optional[int]:
    """ISO time; without an offset it is Berlin time."""
    try:
        value = datetime.fromisoformat(str(raw).strip())
    except ValueError:
        return None
    return int((value if value.tzinfo else value.replace(tzinfo=ZONE)).timestamp())


def end_ts() -> int:
    """First second after the event."""
    raw = str(os.environ.get("GC_COMEBACK_END", "") or "").strip()
    last = _moment(raw) if raw else None
    if raw and last is None:
        logger.error("GC_COMEBACK_END is not a valid time, using the default")
    return int(last if last is not None else _moment(DEFAULT_END) or 0) + 1


def fixed_start() -> Optional[int]:
    raw = str(os.environ.get("GC_COMEBACK_START", "") or "").strip()
    start = _moment(raw) if raw else None
    if raw and start is None:
        logger.error("GC_COMEBACK_START is not a valid time, starting at once")
    return start


def is_running_for(player_id: Optional[int], *, now: Optional[float] = None) -> bool:
    """The one cheap check: environment and clock only, no database."""
    mode = comeback_mode()
    if mode == "off" or not player_id or (mode == "test" and not _listed(player_id)):
        return False
    ts = float(time.time() if now is None else now)
    return (fixed_start() or 0) <= ts < end_ts()


def event_key() -> str:
    key = str(os.environ.get("GC_COMEBACK_KEY", "") or "").strip() or DEFAULT_KEY
    return key + (":test" if comeback_mode() == "test" else "")


def schema_ready(conn) -> bool:
    return bool(table_exists(conn, "comeback_claims") and table_exists(conn, "comeback_returns") and table_exists(conn, "comeback_events"))


def berlin_day(ts: float) -> date:
    return datetime.fromtimestamp(float(ts), ZONE).date()


def day_label(day: date) -> str:
    return f"{day.day:02d}.{day.month:02d}."


def last_day_label() -> str:
    return day_label(berlin_day(end_ts() - 1))


def _midnight(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=ZONE).timestamp())


# ---------- start: the moment the switch was turned on ----------

def _start_ts(conn, now: float) -> int:
    fixed = fixed_start()
    if fixed is not None:
        return fixed
    key = event_key()
    if key not in _started:
        row = conn.execute("SELECT started_at FROM comeback_events WHERE event_key = ?;", (key,)).fetchone()
        if row:
            _started[key] = int(dict(row)["started_at"])
    return _started.get(key, int(now))


def _write_start(conn, now: float) -> None:
    if fixed_start() is None:
        conn.execute(
            "INSERT INTO comeback_events (event_key, started_at) VALUES (?, ?) ON CONFLICT(event_key) DO NOTHING;",
            (event_key(), int(now)),
        )


def ensure_started(now: Optional[float] = None) -> None:
    """Remember once when the event began. Uses its own connection; costs nothing after the first call."""
    if fixed_start() is not None or event_key() in _started:
        return
    ts = float(time.time() if now is None else now)
    conn = db()
    try:
        if not schema_ready(conn):
            return
        if conn.execute("SELECT 1 FROM comeback_events WHERE event_key = ?;", (event_key(),)).fetchone() is None:
            begin_write_transaction(conn)
            _write_start(conn, ts)
            commit(conn)
        _start_ts(conn, ts)
    except Exception:
        rollback(conn)
        logger.warning("comeback event start could not be stored", exc_info=True)
    finally:
        conn.close()


# ---------- who came back ----------

def may_be_return(previous_seen: int, on_roster: bool, now: float) -> bool:
    return bool(on_roster) or int(previous_seen or 0) < now - AWAY_SEC


def note_return(conn, player_id: int, previous_seen: int, *, on_roster: bool = False, now: Optional[float] = None) -> None:
    """Called when a player shows up, before presence is updated. No query unless the player was away for long."""
    ts = float(time.time() if now is None else now)
    if not may_be_return(previous_seen, on_roster, ts) or not is_running_for(player_id, now=ts) or not schema_ready(conn):
        return
    seen = int(previous_seen or 0)
    if on_roster:  # the server played for this account, so its presence is not the player's own
        from .inactive_autoplay import _load_roster

        for item in _load_roster(conn=conn):
            if int(item["player_id"]) == int(player_id):
                seen = int(float(item.get("presence_before_shift") or item.get("joined_at") or 0))
                break
    if not seen:
        seen = _registered_at(player_id, conn)
    if seen >= ts - AWAY_SEC:
        return
    conn.execute(
        """
        INSERT INTO comeback_returns (event_key, player_id, last_seen, returned_at) VALUES (?, ?, ?, ?)
        ON CONFLICT(event_key, player_id) DO NOTHING;
        """,
        (event_key(), int(player_id), seen, int(ts)),
    )
    _pending.pop((event_key(), int(player_id)), None)


def _registered_at(player_id: int, conn) -> int:
    """0 = unknown, which means an account from before registrations were dated."""
    row = conn.execute("SELECT registered_at FROM users WHERE id = ?;", (int(player_id),)).fetchone()
    return int((dict(row).get("registered_at") if row else 0) or 0)


def _standing(player_id: int, conn, now: float) -> Dict[str, Any]:
    """Fresh accounts wait: a day old and a planet at level 3, or two weeks old."""
    from .referrals import _player_max_planet_level

    born = _registered_at(player_id, conn)
    age = now - born
    level = _player_max_planet_level(player_id, conn=conn)
    ok = age >= OLD_ACCOUNT_SEC or (age >= MIN_ACCOUNT_AGE_SEC and level >= MIN_PLANET_LEVEL)
    return {"ok": ok, "born": born, "level": level, "need_level": MIN_PLANET_LEVEL, "open_at": born + MIN_ACCOUNT_AGE_SEC if age < MIN_ACCOUNT_AGE_SEC else 0}


# ---------- which gifts exist ----------

def _days(start: int) -> List[date]:
    first, last = berlin_day(start), berlin_day(end_ts() - 1)
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def _day_gift(day: date) -> Dict[str, Any]:
    left = (berlin_day(end_ts() - 1) - day).days
    return DAYS[(len(DAYS) - 1 - left) % len(DAYS)]


def _claims(player_id: int, conn) -> Dict[str, str]:
    rows = conn.execute(
        "SELECT gift, slot FROM comeback_claims WHERE event_key = ? AND player_id = ?;", (event_key(), int(player_id))
    ).fetchall()
    return {str(dict(r)["gift"]): str(dict(r)["slot"]) for r in rows}


def _plan(player_id: int, conn, now: float) -> Dict[str, Any]:
    """Status of every gift of this player."""
    today = berlin_day(now)
    done = _claims(player_id, conn)
    who = _standing(player_id, conn, now)
    used = sum(1 for slot in done.values() if slot.startswith(f"catch:{today.isoformat()}:"))
    left = max(0, CATCH_UP_PER_DAY - used)
    born = berlin_day(who["born"])
    gifts: Dict[str, str] = {}
    for day in _days(_start_ts(conn, now)):
        key = f"day:{day.isoformat()}"
        if key in done:
            gifts[key] = "claimed"
        elif day > today:
            gifts[key] = "wait"
        elif day < born:
            gifts[key] = "gone"  # the account did not exist yet
        elif not who["ok"]:
            gifts[key] = "locked"
        elif day == today:
            gifts[key] = "open"
        else:
            gifts[key] = "late" if left else "later"
    back = conn.execute(
        "SELECT last_seen FROM comeback_returns WHERE event_key = ? AND player_id = ?;", (event_key(), int(player_id))
    ).fetchone()
    if back:
        gifts["welcome"] = "claimed" if "welcome" in done else "open" if who["ok"] else "locked"
    last = berlin_day(end_ts() - 1)
    gifts["farewell"] = "claimed" if "farewell" in done else "wait" if today < last else "open" if who["ok"] else "locked"
    late = sum(1 for status in gifts.values() if status == "late")
    count = sum(1 for status in gifts.values() if status == "open") + min(late, left)
    return {"gifts": gifts, "who": who, "left": left, "count": count, "today": today, "last": last}


# ---------- what is in a gift ----------

def _amounts(player_id: int, gift: Mapping[str, Any], conn, now: float, per_hour: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    """The gift for this player. Parts that do not exist for the player are replaced or left out."""
    from .battle_pass import get_active_season
    from .titan_missions import is_titan_missions_enabled_for

    items = dict(gift["items"])
    shards = int(gift["shards"])
    if shards and not (is_titan_missions_enabled_for(player_id) and table_exists(conn, "titan_wallet")):
        shards = 0
        items[EVENT] = items.get(EVENT, 0) + 1
    xp = int(gift["xp"]) if gift["xp"] and get_active_season(conn, now=now) else 0
    out: Dict[str, Any] = {"items": items, "tk": int(gift["tk"]), "shards": shards, "xp": xp, "metal": 0, "crystal": 0, "planet_id": 0}
    if gift["hours"]:
        rate = per_hour or _per_hour(player_id, conn)
        out.update(planet_id=rate["planet_id"], metal=rate["metal"] * gift["hours"], crystal=rate["crystal"] * gift["hours"])
    return out


def _per_hour(player_id: int, conn) -> Dict[str, int]:
    from .titan_missions import _production_minutes

    own = _production_minutes(player_id, 60, conn=conn)
    return {"planet_id": int(own["planet_id"]), **{k: max(int(own[k]), floor) for k, floor in FLOOR_PER_HOUR.items()}}


def _time_label(seconds: int, text: Mapping[str, str]) -> str:
    hours, minutes = divmod(int(seconds) // 60, 60)
    parts = [f"{hours} {text.get('comeback_unit_h', 'h')}"] if hours else []
    return " ".join(parts + ([f"{minutes} {text.get('comeback_unit_min', 'min')}"] if minutes else []))


def _loot(got: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Parts of a gift for display."""
    from .i18n import current_locale, get_locale_dict
    from .inventory_catalog import item_catalog_entry

    text = get_locale_dict(current_locale())
    out: List[Dict[str, Any]] = []
    for key, amount in got["items"].items():
        spec = item_catalog_entry(key) or {}
        out.append({"key": key, "name_key": spec.get("name_key") or key, "image": spec.get("image") or PIC.get(key, ""), "amount": amount})
    if got["tk"]:
        out.append({"key": "tk", "name_key": "login_rewards_tk", "image": PIC["tk"], "amount": _time_label(got["tk"], text)})
    if got["shards"]:
        out.append({"key": "shards", "name_key": "titan_shards", "image": PIC["shards"], "amount": got["shards"]})
    for key in ("metal", "crystal"):
        if got[key]:
            out.append({"key": key, "name_key": "resource_" + key, "image": PIC[key], "amount": got[key]})
    if got["xp"]:
        out.append({"key": "xp", "name_key": "comeback_xp", "image": PIC["xp"], "amount": got["xp"]})
    for row in out:
        row["name_text"] = text.get(row["name_key"]) or row["name_key"]
    return out


# ---------- reading ----------

def build_state(player_id: int, *, conn, now: Optional[float] = None) -> Dict[str, Any]:
    """Everything the page and the 3D hall show. Never writes."""
    ts = float(time.time() if now is None else now)
    if not is_running_for(player_id, now=ts) or not schema_ready(conn):
        return {"on": False}
    pid = int(player_id)
    plan = _plan(pid, conn, ts)
    rate = _per_hour(pid, conn)

    def show(key: str, gift: Mapping[str, Any], **more: Any) -> Dict[str, Any]:
        return {"id": key, "status": plan["gifts"][key], "big": bool(gift["big"]), "loot": _loot(_amounts(pid, gift, conn, ts, rate)), **more}

    days = []
    for number, key in enumerate((k for k in plan["gifts"] if k.startswith("day:")), 1):
        day = date.fromisoformat(key[4:])
        days.append(show(key, _day_gift(day), day=number, date=day.isoformat(), label=day_label(day), opens_at=_midnight(day), today=day == plan["today"]))
    out = {
        "on": True,
        "now": int(ts),
        "end": end_ts(),
        "next_at": min(end_ts(), _midnight(plan["today"] + timedelta(days=1))),
        "days": days,
        "farewell": show("farewell", FAREWELL, label=last_day_label(), opens_at=_midnight(plan["last"])),
        "catch_left": plan["left"],
        "catch_max": CATCH_UP_PER_DAY,
        "count": plan["count"],
        "eligible": plan["who"]["ok"],
        "need_level": plan["who"]["need_level"],
        "level": plan["who"]["level"],
        "open_at": plan["who"]["open_at"],
        "discount": saving_percent(shop_percent() * 100, reference_bps(conn, now=ts)),
    }
    if "welcome" in plan["gifts"]:
        out["welcome"] = show("welcome", WELCOME)
    return out


def pending(player_id: Optional[int], *, now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """Entry point on full page loads: ``None`` when there is no event, else how many gifts wait. Cached per player."""
    ts = float(time.time() if now is None else now)
    if not is_running_for(player_id, now=ts):
        return None
    pid = int(player_id or 0)
    slot = (event_key(), pid)
    known = _pending.get(slot)
    midnight = _midnight(berlin_day(ts) + timedelta(days=1))
    if not known or known[0] <= ts:
        try:
            ensure_started(ts)
            conn = db()
            try:
                count = _plan(pid, conn, ts)["count"] if schema_ready(conn) else -1
            finally:
                conn.close()
        except Exception:
            logger.warning("comeback entry could not be read", exc_info=True)
            return None
        if len(_pending) > 5000:
            _pending.clear()
        known = _pending[slot] = (min(ts + PENDING_CACHE_SEC, midnight), count)
    return None if known[1] < 0 else {"count": known[1], "now": int(ts), "next_at": min(midnight, end_ts()), "end": end_ts()}


# ---------- collecting ----------

def claim(player_id: int, gift_id: str, *, conn, now: Optional[float] = None) -> Tuple[bool, str, Dict[str, Any]]:
    """Take one gift and pay it in the caller's transaction. The table's keys make it exactly once."""
    ts = float(time.time() if now is None else now)
    pid, key = int(player_id), str(gift_id or "")
    if not is_running_for(pid, now=ts) or not schema_ready(conn):
        return False, "comeback_over", {}
    _write_start(conn, ts)
    plan = _plan(pid, conn, ts)
    status = plan["gifts"].get(key)
    if status not in ("open", "late"):
        return False, {
            None: "comeback_unknown", "claimed": "comeback_claimed", "wait": "comeback_wait", "locked": "comeback_locked",
            "later": "comeback_catch_used", "gone": "comeback_gone",
        }[status], {}
    today = plan["today"].isoformat()
    slots = [key] if status == "open" else [f"catch:{today}:{n}" for n in range(1, CATCH_UP_PER_DAY + 1)]
    if not any(_take(conn, pid, key, slot, ts) for slot in slots):
        return False, "comeback_claimed" if key in _claims(pid, conn) else "comeback_catch_used", {}
    gift = WELCOME if key == "welcome" else FAREWELL if key == "farewell" else _day_gift(date.fromisoformat(key[4:]))
    got = _amounts(pid, gift, conn, ts)
    _pay(pid, key, got, conn=conn, now=ts)
    conn.execute(
        "UPDATE comeback_claims SET reward = ? WHERE event_key = ? AND player_id = ? AND gift = ?;",
        (json.dumps(got, sort_keys=True), event_key(), pid, key),
    )
    _pending.pop((event_key(), pid), None)
    return True, "ok", {"gift": key, "rewards": _loot(got)}


def _take(conn, player_id: int, gift: str, slot: str, now: float) -> bool:
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO comeback_claims (event_key, player_id, gift, slot, created_at) VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING;",
        (event_key(), int(player_id), gift, slot, int(now)),
    )
    return cur.rowcount == 1


def _pay(player_id: int, gift: str, got: Mapping[str, Any], *, conn, now: float) -> None:
    """Every part must arrive, otherwise the caller rolls the whole claim back."""
    from .battle_pass import credit_xp
    from .inventory import grant_inventory_item
    from .queue_refund import apply_planet_refund
    from .timekeeper import credit, schema_ready as timekeeper_ready

    source = f"comeback:{gift}"
    if got["planet_id"]:  # planets first, then the player's own rows
        apply_planet_refund(conn, got["planet_id"], metal=got["metal"], crystal=got["crystal"])
    for item, amount in got["items"].items():
        if not grant_inventory_item(player_id, item, int(amount), conn=conn, metadata={"source": source}):
            raise RuntimeError(f"comeback gift item {item} could not be granted")
    if got["tk"]:
        if not timekeeper_ready(conn):
            raise RuntimeError("comeback gift timekeeper is not available")
        credit(player_id, int(got["tk"]), source, conn=conn)
    if got["shards"]:
        conn.execute(
            """
            INSERT INTO titan_wallet (player_id, shards) VALUES (?, ?)
            ON CONFLICT(player_id) DO UPDATE SET shards = titan_wallet.shards + excluded.shards;
            """,
            (int(player_id), int(got["shards"])),
        )
    if got["xp"] and not credit_xp(player_id, int(got["xp"]), conn=conn, now=now).get("granted"):
        raise RuntimeError("comeback gift pass XP could not be granted")


# ---------- shop discount ----------

def shop_percent() -> int:
    try:
        value = int(str(os.environ.get("GC_COMEBACK_SHOP_PERCENT", "") or DEFAULT_SHOP_PERCENT).strip())
    except ValueError:
        value = DEFAULT_SHOP_PERCENT
    return max(0, min(MAX_SHOP_PERCENT, value))


def shop_discount_bps(player_id: Optional[int], *, now: Optional[float] = None) -> int:
    """Discount for this buyer right now, 0 outside the event. The shop takes the better of this and a code, never both."""
    return shop_percent() * 100 if is_running_for(player_id, now=now) else 0


def reference_bps(conn, *, now: Optional[float] = None) -> int:
    """Highest general shop discount of the 30 days before the event, so that a crossed out price was really the lowest."""
    from .server_events import KIND_SHOP_DISCOUNT_BPS, list_events

    ts = float(time.time() if now is None else now)
    start = _start_ts(conn, ts) if table_exists(conn, "comeback_events") else int(ts)
    best = 0
    for event in list_events(conn=conn, limit=200):
        if float(event.get("starts_at") or 0) >= start or float(event.get("ends_at") or 0) <= start - REFERENCE_WINDOW_SEC:
            continue
        for effect in event.get("effects") or []:
            if str(effect.get("kind") or "") == KIND_SHOP_DISCOUNT_BPS:
                best = max(best, int(effect.get("bps") or 0))
    return best


def saving_percent(bps: int, used_bps: int) -> int:
    """The only percentage players may see: the saving against the lowest price of the last 30 days, not the list price."""
    return max(0, int(bps) - int(used_bps)) * 100 // max(1, 10000 - int(used_bps))


def sale_fields(price_cents: int, bps: int, used_bps: int) -> Dict[str, Any]:
    """Sale price of one product. The crossed out price is the lowest price of the last 30 days, never a made up one."""
    from .shop_promos import price_breakdown

    sale = price_breakdown(price_cents, bps, 0)["paid_cents"]
    reference = price_breakdown(price_cents, used_bps, 0)["paid_cents"]
    out: Dict[str, Any] = {"sale_cents": sale}
    if sale < reference:
        out.update(reference_cents=reference, sale_percent=int((reference - sale) * 100 // reference))
    return out
