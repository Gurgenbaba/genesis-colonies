"""
Discord side of the Discord games (GC-DISCORD-GAMES-001).

Discord sends every slash command and button press as a signed HTTPS request, so no bot
process has to stay online. This module checks the signature, picks the language and turns
the results of game/discord_games.py into Discord messages.

Only German and English exist here on purpose: the Discord server has exactly these two.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

from . import discord_games as games
from .config import _env_str
from .db import begin_write_transaction, commit, db, rollback

logger = logging.getLogger(__name__)

PING, COMMAND, COMPONENT = 1, 2, 3
REPLY, UPDATE = 4, 7
EPHEMERAL = 64
ADMINISTRATOR = 0x8
MAX_REQUEST_AGE_SEC = 300
BLURPLE, GREY, GREEN, RED, LINK = 1, 2, 3, 4, 5
ASTEROID, FIREWORK = "☄️", "🚀"
GOLD, CYAN, DIM = 0xE8B44A, 0x3FC6D8, 0x5B6675

TEXT: Dict[str, Dict[str, str]] = {
    "de": {
        "hours": "{n} Std.", "minutes": "{n} Min.",
        "not_linked": "Dein Discord-Konto ist noch mit keinem Spielkonto verbunden. Logge dich im Spiel ein und verbinde es, dann kannst du sofort mitmachen.",
        "link_button": "Konto verbinden",
        "banned": "Dein Spielkonto ist gesperrt. Solange gibt es hier keine Gewinne.",
        "discord_too_young": "Dein Discord-Konto ist noch keine {days} Tage alt. Danach kannst du mitmachen.",
        "old_day": "Das war eine Runde von gestern. Starte einfach die heutige.",
        "already_today": "Mit diesem Konto wurde heute schon gespielt.",
        "giveaway_limits": "Das geht nicht: höchstens {hours} Stunden Laufzeit, {winners} Gewinner und {prize} pro Gewinner.",
        "giveaway_gone": "Diese Verlosung gibt es nicht mehr.",
        "giveaway_over": "Diese Verlosung ist schon beendet.",
        "admin_only": "Das können nur Administratoren.",
        "wrong_server": "Die Spiele gibt es nur auf dem Discord-Server von Genesis Colonies.",
        "failed": "Das hat gerade nicht geklappt. Versuch es bitte gleich noch einmal.",
        "daily_title": "Tagesbonus",
        "daily_done": "**+{reward} Timekeeper** sind auf deinem Konto.",
        "daily_taken": "Deinen Tagesbonus hast du heute schon abgeholt.",
        "next": "Weiter geht es {when}.",
        "new_year": "Frohes neues Jahr!", "new_years_eve": "Silvester", "valentine": "Valentinstag",
        "easter": "Frohe Ostern!", "halloween": "Halloween", "nicholas": "Nikolaus", "christmas": "Frohe Weihnachten!",
        "holiday": "**{name}** Heute zahlt jedes Spiel doppelt, und beim Tagesbonus liegt ein Geschenk bei: {gift} Timekeeper.",
        "gift_done": "**{name} Dein Geschenk: +{gift} Timekeeper extra!**",
        "fireworks_title": "Feuerwerk-Jagd",
        "fireworks_hint": "{total} Raketen sind versteckt. Eine Zahl sagt dir, wie viele direkt um das Feld herum liegen, auch schräg.",
        "week_progress": "Wochenaufgabe: {days} von {need} Tagen",
        "week_paid": "**Wochenaufgabe geschafft: +{reward} Timekeeper extra!**",
        "quiz_title": "Genesis-Quiz",
        "quiz_hint": "Du hast einen Versuch. Richtig bringt {reward} Timekeeper.",
        "quiz_right": "**Richtig! +{reward} Timekeeper.**",
        "quiz_wrong": "**Leider falsch.** Richtig ist: {answer}.",
        "quiz_taken": "Deine Frage von heute hast du schon beantwortet.",
        "hunt_title": "Asteroiden-Jagd",
        "hunt_hint": "{total} Asteroiden sind versteckt. Eine Zahl sagt dir, wie viele direkt um das Feld herum liegen, auch schräg.",
        "hunt_state": "Treffer: {hits} von {total} · Schüsse übrig: {shots}",
        "hunt_won": "**{hits} von {total} getroffen: +{reward} Timekeeper.**",
        "hunt_lost": "**Kein Treffer.** Morgen gibt es ein neues Feld.",
        "hunt_over": "Deine Jagd von heute ist vorbei. Getroffen: {hits} von {total}.",
        "status_title": "Dein Stand",
        "status_open": "offen", "status_done": "erledigt", "status_reward": "erledigt, +{reward}",
        "status_balance": "Timekeeper auf dem Konto: **{balance}**",
        "panel_title": "Timekeeper verdienen",
        "panel_text": "Jeden Tag neu, jeweils einmal pro Spieler:\n\n**Tagesbonus:** {daily}\n**Genesis-Quiz:** eine Frage, {quiz}\n**Asteroiden-Jagd:** bis zu {hunt}\n\nWer an {need} Tagen in der Woche mitmacht, bekommt {week} extra.\n\n**An Feiertagen** zahlt jedes Spiel doppelt, und beim Tagesbonus gibt es ein Geschenk dazu. Am meisten gibt es an Silvester und Neujahr.\n\nDein Spielkonto muss mit Discord verbunden sein.",
        "status_button": "Mein Stand",
        "gw_title": "Verlosung: {title}",
        "gw_text": "**{winners} × {prize} Timekeeper**\nZiehung {when}\n\nMitmachen ist kostenlos. Dein Spielkonto muss mit Discord verbunden sein.",
        "gw_default": "Timekeeper", "gw_join": "Mitmachen", "gw_closed": "Beendet",
        "gw_joined": "Du bist dabei. Teilnehmer bisher: {n}",
        "gw_again": "Du bist schon dabei. Teilnehmer bisher: {n}",
        "gw_result": "**{prize} Timekeeper** gehen an: {names}\nDer Gewinn ist schon auf dem Spielkonto. Teilnehmer: {n}",
        "gw_nobody": "Niemand konnte gewinnen, weil keine gültige Teilnahme da war.",
    },
    "en": {
        "hours": "{n} hr", "minutes": "{n} min",
        "not_linked": "Your Discord account is not connected to a game account yet. Log in to the game and connect it, then you can join right away.",
        "link_button": "Connect account",
        "banned": "Your game account is banned. There are no rewards here until the ban ends.",
        "discord_too_young": "Your Discord account is less than {days} days old. You can join after that.",
        "old_day": "That was yesterday's round. Just start today's.",
        "already_today": "This account has already been used to play today.",
        "giveaway_limits": "That is not possible: at most {hours} hours, {winners} winners and {prize} per winner.",
        "giveaway_gone": "This giveaway no longer exists.",
        "giveaway_over": "This giveaway has already ended.",
        "admin_only": "Only administrators can do that.",
        "wrong_server": "The games are only available on the Genesis Colonies Discord server.",
        "failed": "That did not work just now. Please try again in a moment.",
        "daily_title": "Daily bonus",
        "daily_done": "**+{reward} Timekeeper** added to your account.",
        "daily_taken": "You have already collected today's bonus.",
        "next": "You can play again {when}.",
        "new_year": "Happy New Year!", "new_years_eve": "New Year's Eve", "valentine": "Valentine's Day",
        "easter": "Happy Easter!", "halloween": "Halloween", "nicholas": "St. Nicholas Day", "christmas": "Merry Christmas!",
        "holiday": "**{name}** Every game pays double today, and the daily bonus comes with a gift: {gift} of Timekeeper.",
        "gift_done": "**{name} Your gift: +{gift} Timekeeper extra!**",
        "fireworks_title": "Fireworks hunt",
        "fireworks_hint": "{total} rockets are hidden. A number tells you how many are right next to that field, diagonals included.",
        "week_progress": "Weekly task: {days} of {need} days",
        "week_paid": "**Weekly task complete: +{reward} Timekeeper extra!**",
        "quiz_title": "Genesis quiz",
        "quiz_hint": "You have one try. A correct answer earns {reward} of Timekeeper.",
        "quiz_right": "**Correct! +{reward} Timekeeper.**",
        "quiz_wrong": "**Sorry, that is wrong.** The answer is: {answer}.",
        "quiz_taken": "You have already answered today's question.",
        "hunt_title": "Asteroid hunt",
        "hunt_hint": "{total} asteroids are hidden. A number tells you how many are right next to that field, diagonals included.",
        "hunt_state": "Hits: {hits} of {total} · Shots left: {shots}",
        "hunt_won": "**{hits} of {total} hit: +{reward} Timekeeper.**",
        "hunt_lost": "**No hits.** A new field is waiting tomorrow.",
        "hunt_over": "Today's hunt is over. Hits: {hits} of {total}.",
        "status_title": "Your progress",
        "status_open": "open", "status_done": "done", "status_reward": "done, +{reward}",
        "status_balance": "Timekeeper on your account: **{balance}**",
        "panel_title": "Earn Timekeeper",
        "panel_text": "New every day, once per player:\n\n**Daily bonus:** {daily}\n**Genesis quiz:** one question, {quiz}\n**Asteroid hunt:** up to {hunt}\n\nPlay on {need} days in a week to get {week} extra.\n\n**On holidays** every game pays double and the daily bonus comes with a gift. New Year's Eve and New Year's Day pay the most.\n\nYour game account must be connected to Discord.",
        "status_button": "My progress",
        "gw_title": "Giveaway: {title}",
        "gw_text": "**{winners} × {prize} Timekeeper**\nDraw {when}\n\nJoining is free. Your game account must be connected to Discord.",
        "gw_default": "Timekeeper", "gw_join": "Join", "gw_closed": "Ended",
        "gw_joined": "You are in. Entries so far: {n}",
        "gw_again": "You are already in. Entries so far: {n}",
        "gw_result": "**{prize} Timekeeper** each for: {names}\nThe prize is already on the game account. Entries: {n}",
        "gw_nobody": "Nobody could win because there was no valid entry.",
    },
}


# ---- setup ------------------------------------------------------------------

def enabled() -> bool:
    """On only with a key to check requests and the one server whose admins may give things away."""
    return (
        _env_str("GC_DISCORD_GAMES").lower() == "on"
        and bool(_env_str("DISCORD_PUBLIC_KEY"))
        and bool(_env_str("DISCORD_GAMES_GUILD_ID"))
    )


def command_definitions() -> List[Dict[str, Any]]:
    def command(name: str, de_name: str, en: str, de: str, **extra: Any) -> Dict[str, Any]:
        return {
            "name": name, "name_localizations": {"de": de_name},
            "description": en, "description_localizations": {"de": de},
            "type": 1, "dm_permission": False, **extra,
        }

    def option(name: str, de_name: str, en: str, de: str, kind: int, required: bool, **extra: Any) -> Dict[str, Any]:
        return {
            "name": name, "name_localizations": {"de": de_name},
            "description": en, "description_localizations": {"de": de},
            "type": kind, "required": required, **extra,
        }

    admin = {"default_member_permissions": str(ADMINISTRATOR)}
    return [
        command("daily", "tagesbonus", "Collect your daily Timekeeper", "Hol dir deine täglichen Timekeeper"),
        command("quiz", "quiz", "Answer today's question", "Beantworte die Frage des Tages"),
        command("hunt", "jagd", "Shoot today's asteroids", "Schieß die Asteroiden von heute ab"),
        command("progress", "stand", "See what is still open today", "Zeigt, was heute noch offen ist"),
        command("panel", "tafel", "Post the game buttons here", "Postet die Spiel-Knöpfe in diesen Kanal", **admin),
        command(
            "giveaway", "verlosung", "Start a Timekeeper giveaway here", "Startet hier eine Timekeeper-Verlosung",
            options=[
                option("minutes", "minuten", "Prize per winner in minutes", "Gewinn pro Person in Minuten", 4, True,
                       min_value=1, max_value=games.GIVEAWAY_MAX_PRIZE_SEC // 60),
                option("winners", "gewinner", "Number of winners", "Anzahl der Gewinner", 4, True,
                       min_value=1, max_value=games.GIVEAWAY_MAX_WINNERS),
                option("hours", "stunden", "How long it runs, in hours", "Laufzeit in Stunden", 4, True,
                       min_value=1, max_value=games.GIVEAWAY_MAX_HOURS),
                option("title", "titel", "Name of the giveaway", "Name der Verlosung", 3, False, max_length=100),
            ],
            **admin,
        ),
    ]


def signature_ok(body: bytes, signature: str, timestamp: str, now: float) -> bool:
    try:
        from nacl.signing import VerifyKey

        if abs(now - int(timestamp)) > MAX_REQUEST_AGE_SEC:
            return False
        VerifyKey(bytes.fromhex(_env_str("DISCORD_PUBLIC_KEY"))).verify(
            timestamp.encode("ascii") + body, bytes.fromhex(signature)
        )
        return True
    except ImportError:
        logger.error("discord games: PyNaCl is missing, every request is refused")
        return False
    except Exception:  # bad key, bad hex, bad signature: all the same to the caller
        return False


# ---- small builders ---------------------------------------------------------

def _say(lang: str, key: str, **values: Any) -> str:
    return TEXT[lang][key].format(**values)


def duration(lang: str, seconds: int) -> str:
    minutes = max(0, int(seconds)) // 60
    hours, rest = divmod(minutes, 60)
    parts = [_say(lang, "hours", n=hours)] if hours else []
    if rest or not hours:
        parts.append(_say(lang, "minutes", n=rest))
    return " ".join(parts)


def _button(label: str, custom_id: str, style: int = GREY, disabled: bool = False) -> Dict[str, Any]:
    face = {"emoji": {"name": label}} if label in (ASTEROID, FIREWORK) else {"label": label}
    return {"type": 2, "style": style, **face, "custom_id": custom_id, "disabled": disabled}


def _rows(buttons: List[Dict[str, Any]], width: int) -> List[Dict[str, Any]]:
    return [{"type": 1, "components": buttons[i:i + width]} for i in range(0, len(buttons), width)]


def _message(title: str, text: str, color: int, rows: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    return {
        "embeds": [{"title": title, "description": text, "color": color}],
        "components": rows or [],
        "allowed_mentions": {"parse": []},
    }


def _private(data: Dict[str, Any]) -> Dict[str, Any]:
    return {"type": REPLY, "data": {**data, "flags": EPHEMERAL}}


def _public(data: Dict[str, Any]) -> Dict[str, Any]:
    return {"type": REPLY, "data": data}


def _refusal(lang: str, reason: str) -> Dict[str, Any]:
    text = _say(
        lang, reason if reason in TEXT[lang] else "failed", days=games.MIN_DISCORD_AGE_DAYS,
        hours=games.GIVEAWAY_MAX_HOURS, winners=games.GIVEAWAY_MAX_WINNERS,
        prize=duration(lang, games.GIVEAWAY_MAX_PRIZE_SEC),
    )
    data: Dict[str, Any] = {"content": text, "allowed_mentions": {"parse": []}}
    base = (_env_str("PUBLIC_BASE_URL") or _env_str("GC_PUBLIC_URL")).rstrip("/")
    if reason == "not_linked" and base:
        data["components"] = _rows(
            [{"type": 2, "style": LINK, "label": _say(lang, "link_button"), "url": f"{base}/auth/discord/link"}], 1
        )
    return _private(data)


def _language(interaction: Dict[str, Any]) -> str:
    channel = str(interaction.get("channel_id") or "")
    if channel and channel == _env_str("DISCORD_GAMES_CHANNEL_DE"):
        return "de"
    if channel and channel == _env_str("DISCORD_GAMES_CHANNEL_EN"):
        return "en"
    return "de" if str(interaction.get("locale") or "").lower().startswith("de") else "en"


def _after_play(lang: str, out: Dict[str, Any]) -> str:
    lines = [_say(lang, "week_progress", days=out["days"], need=games.WEEK_DAYS_NEEDED)]
    if out["week_sec"]:
        lines.append(_say(lang, "week_paid", reward=duration(lang, out["week_sec"])))
    return "\n".join(lines)


def _holiday_name(lang: str, special: Dict[str, Any]) -> str:
    name = _say(lang, special["key"])
    return name if name.endswith("!") else f"{name}!"


def _holiday_line(lang: str, now: float) -> str:
    """Announces the holiday above a game; empty on ordinary days."""
    special = games.holiday(now)
    if special is None:
        return ""
    gift = duration(lang, special["gift_sec"])
    return _say(lang, "holiday", name=_holiday_name(lang, special), gift=gift) + "\n\n"


def _next(lang: str, now: float) -> str:
    return _say(lang, "next", when=f"<t:{games.next_day_ts(now)}:R>")


# ---- the games --------------------------------------------------------------

def _daily(conn, lang: str, pid: int, did: str, now: float) -> Dict[str, Any]:
    out = games.claim_daily(conn, pid, did, now)
    head = _say(lang, "daily_done", reward=duration(lang, out["reward_sec"])) if out["done"] else _say(lang, "daily_taken")
    if out["gift_sec"]:
        name = _holiday_name(lang, games.holiday(now))
        head += "\n" + _say(lang, "gift_done", name=name, gift=duration(lang, out["gift_sec"]))
    text = f"{head}\n{_next(lang, now)}\n\n{_after_play(lang, out)}"
    return _private(_message(_say(lang, "daily_title"), text, GOLD if out["done"] else DIM))


def _quiz(conn, lang: str, pid: int, did: str, now: float) -> Dict[str, Any]:
    from .discord_games_quiz import question_for

    title = _say(lang, "quiz_title")
    if games.quiz_answered(conn, pid, did, now):
        return _private(_message(title, f"{_say(lang, 'quiz_taken')}\n{_next(lang, now)}", DIM))
    question = question_for(did, games.day_id(now))
    buttons = [
        _button(choice[lang][:80], f"quiz:{question['day']}:{i}", BLURPLE)
        for i, choice in enumerate(question["choices"])
    ]
    hint = _say(lang, "quiz_hint", reward=duration(lang, games.reward_today(games.QUIZ_SEC, now)))
    return _private(_message(title, f"**{question['text'][lang]}**\n\n{hint}", CYAN, _rows(buttons, 2)))


def _quiz_answer(conn, lang: str, pid: int, did: str, day: str, choice: int, now: float) -> Dict[str, Any]:
    out = games.answer_quiz(conn, pid, did, day, choice, now)
    title, question = _say(lang, "quiz_title"), out["question"]
    if not out["done"]:
        text = f"{_say(lang, 'quiz_taken')}\n{_next(lang, now)}"
        return {"type": UPDATE, "data": _message(title, text, DIM)}
    if out["correct"]:
        result = _say(lang, "quiz_right", reward=duration(lang, out["reward_sec"]))
    else:
        result = _say(lang, "quiz_wrong", answer=question["choices"][question["answer"]][lang])
    buttons = []
    for i, option in enumerate(question["choices"]):
        style = GREEN if i == question["answer"] else RED if i == choice else GREY
        buttons.append(_button(option[lang][:80], f"quiz:{day}:{i}", style, disabled=True))
    text = f"**{question['text'][lang]}**\n\n{result}\n{_after_play(lang, out)}"
    return {"type": UPDATE, "data": _message(title, text, GOLD if out["correct"] else DIM, _rows(buttons, 2))}


def _hunt(lang: str, view: Dict[str, Any], now: float, fresh: bool) -> Dict[str, Any]:
    special = games.holiday(now)
    theme = "fireworks" if special and special["fireworks"] else "hunt"
    target = FIREWORK if theme == "fireworks" else ASTEROID
    faces = {"hidden": ("·", GREY), "hit": (target, GREEN), "missed": (target, RED)}
    buttons = []
    for i, cell in enumerate(view["cells"]):
        label, style = faces.get(cell["state"]) or (str(cell["near"]), BLURPLE)
        buttons.append(_button(label, f"hunt:{view['day']}:{i}", style, view["over"] or cell["state"] != "hidden"))
    total = games.HUNT_ASTEROIDS
    result = view.get("result")
    if result and result["done"]:
        head = (
            _say(lang, "hunt_won", hits=view["hits"], total=total, reward=duration(lang, result["reward_sec"]))
            if result["reward_sec"] else _say(lang, "hunt_lost")
        )
        text, color = f"{head}\n{_after_play(lang, result)}", GOLD if result["reward_sec"] else DIM
    elif view["over"]:
        text, color = f"{_say(lang, 'hunt_over', hits=view['hits'], total=total)}\n{_next(lang, now)}", DIM
    else:
        state = _say(lang, "hunt_state", hits=view["hits"], total=total, shots=view["shots_left"])
        text, color = f"{_say(lang, theme + '_hint', total=total)}\n\n{state}", CYAN
    data = _message(_say(lang, theme + "_title"), text, color, _rows(buttons, games.HUNT_SIZE))
    return _private(data) if fresh else {"type": UPDATE, "data": data}


def _status(conn, lang: str, pid: int, did: str, now: float) -> Dict[str, Any]:
    out = games.status(conn, pid, did, now)
    lines = []
    for kind in games.ACTIVITIES:
        reward = out["today"][kind]
        if reward is None:
            state = _say(lang, "status_open")
        else:
            state = _say(lang, "status_reward", reward=duration(lang, reward)) if reward else _say(lang, "status_done")
        lines.append(f"**{_say(lang, kind + '_title')}:** {state}")
    lines += [
        "", _say(lang, "week_progress", days=out["days"], need=games.WEEK_DAYS_NEEDED),
        _say(lang, "status_balance", balance=duration(lang, out["balance_sec"])),
    ]
    return _private(_message(_say(lang, "status_title"), _holiday_line(lang, now) + "\n".join(lines), CYAN))


def _panel(lang: str) -> Dict[str, Any]:
    text = _say(
        lang, "panel_text", daily=duration(lang, games.DAILY_SEC), quiz=duration(lang, games.QUIZ_SEC),
        hunt=duration(lang, max(games.HUNT_REWARD_SEC.values())), need=games.WEEK_DAYS_NEEDED,
        week=duration(lang, games.WEEK_SEC),
    )
    buttons = [
        _button(_say(lang, "daily_title"), "go:daily", GREEN), _button(_say(lang, "quiz_title"), "go:quiz", BLURPLE),
        _button(_say(lang, "hunt_title"), "go:hunt", BLURPLE), _button(_say(lang, "status_button"), "go:progress"),
    ]
    return _public(_message(_say(lang, "panel_title"), text, GOLD, _rows(buttons, 4)))


def _giveaway_message(giveaway: Dict[str, Any], closed: bool = False) -> Dict[str, Any]:
    lang = giveaway["lang"]
    text = _say(
        lang, "gw_text", winners=giveaway["winners"], prize=duration(lang, giveaway["prize_sec"]),
        when=f"<t:{int(giveaway['ends_at'])}:R>",
    )
    button = _button(_say(lang, "gw_closed" if closed else "gw_join"), f"gw:{giveaway['id']}", GREY if closed else GREEN, closed)
    title = _say(lang, "gw_title", title=giveaway["title"])
    return _message(title, text, DIM if closed else GOLD, _rows([button], 1))


def _start_giveaway(conn, lang: str, interaction: Dict[str, Any], did: str, now: float) -> Dict[str, Any]:
    options = {o.get("name"): o.get("value") for o in (interaction["data"].get("options") or [])}
    giveaway = games.start_giveaway(
        conn, giveaway_id=str(interaction["id"]), channel_id=str(interaction.get("channel_id") or ""), lang=lang,
        title=str(options.get("title") or "").strip() or _say(lang, "gw_default"),
        prize_sec=int(options.get("minutes") or 0) * 60, winners=int(options.get("winners") or 0),
        hours=int(options.get("hours") or 0), created_by=did, now=now,
    )
    return _public(_giveaway_message(giveaway))


def _join(conn, lang: str, pid: int, did: str, giveaway_id: str, message_id: str, now: float) -> Dict[str, Any]:
    out = games.join_giveaway(conn, pid, did, giveaway_id, message_id, now)
    return _private({"content": _say(lang, "gw_joined" if out["new"] else "gw_again", n=out["entries"])})


# ---- requests ---------------------------------------------------------------

def _dispatch(conn, interaction: Dict[str, Any], lang: str, now: float) -> Dict[str, Any]:
    if str(interaction.get("guild_id") or "") != _env_str("DISCORD_GAMES_GUILD_ID"):
        raise games.Refused("wrong_server")
    member = interaction.get("member") or {}
    did = str((member.get("user") or {}).get("id") or "")
    data = interaction.get("data") or {}

    if interaction.get("type") == COMMAND:
        action, args = str(data.get("name") or ""), []
    else:
        action, *args = str(data.get("custom_id") or "").split(":")
        if action == "go":  # a panel button is the command of the same name
            action, args = (args or [""])[0], []

    if action in ("panel", "giveaway"):
        if interaction.get("type") != COMMAND or not int(member.get("permissions") or 0) & ADMINISTRATOR:
            raise games.Refused("admin_only")
        return _panel(lang) if action == "panel" else _start_giveaway(conn, lang, interaction, did, now)

    pid = games.require_player(conn, did, now)
    if action == "daily":
        return _daily(conn, lang, pid, did, now)
    if action == "progress":
        return _status(conn, lang, pid, did, now)
    if action == "quiz":
        return _quiz_answer(conn, lang, pid, did, args[0], int(args[1]), now) if args else _quiz(conn, lang, pid, did, now)
    if action == "hunt":
        if args:
            return _hunt(lang, games.shoot(conn, pid, did, args[0], int(args[1]), now), now, fresh=False)
        return _hunt(lang, games.open_hunt(conn, pid, did, now), now, fresh=True)
    if action == "gw" and args:
        message_id = str((interaction.get("message") or {}).get("id") or "")
        return _join(conn, lang, pid, did, args[0], message_id, now)
    raise games.Refused("failed")


def handle_interaction(interaction: Dict[str, Any], now: Optional[float] = None) -> Dict[str, Any]:
    now = time.time() if now is None else float(now)
    lang = _language(interaction)
    conn = db()
    try:
        if not games.schema_ready(conn):
            return _refusal(lang, "failed")
        begin_write_transaction(conn)
        reply = _dispatch(conn, interaction, lang, now)
        commit(conn)
        return reply
    except games.Refused as refused:
        rollback(conn)
        return _refusal(lang, str(refused.args[0]))
    except Exception:
        rollback(conn)
        logger.exception("discord interaction failed")
        return _refusal(lang, "failed")
    finally:
        conn.close()


def handle_request(body: bytes, signature: str, timestamp: str) -> Tuple[Dict[str, Any], int]:
    if not enabled():
        return {"error": "not found"}, 404
    if not signature_ok(body, signature, timestamp, time.time()):
        return {"error": "invalid request signature"}, 401
    try:
        interaction = json.loads(body)
        kind = interaction.get("type")
    except (ValueError, AttributeError):
        return {"error": "bad request"}, 400
    if kind == PING:
        return {"type": PING}, 200
    if kind not in (COMMAND, COMPONENT):
        return {"error": "unsupported"}, 400
    return handle_interaction(interaction), 200


# ---- giveaway worker --------------------------------------------------------

def _announce(giveaway: Dict[str, Any]) -> None:
    from .discord_support import _discord_bot_patch_json, _discord_bot_post_json

    lang, winner_ids = giveaway["lang"], giveaway["winner_ids"]
    if winner_ids:
        text = _say(
            lang, "gw_result", prize=duration(lang, giveaway["prize_sec"]),
            names=", ".join(f"<@{w}>" for w in winner_ids), n=giveaway["entries"],
        )
    else:
        text = _say(lang, "gw_nobody")
    channel = f"/channels/{giveaway['channel_id']}/messages"
    title = _say(lang, "gw_title", title=giveaway["title"])
    _discord_bot_post_json(channel, {
        "content": f"**{title}**\n{text}",
        "allowed_mentions": {"parse": [], "users": winner_ids},
    })
    if giveaway["message_id"]:
        try:
            _discord_bot_patch_json(f"{channel}/{giveaway['message_id']}", _giveaway_message(giveaway, closed=True))
        except Exception:  # the result is out; an open looking button only answers "already ended"
            logger.warning("discord giveaway %s: could not close the message", giveaway["id"])


def run_giveaway_tick(now: Optional[float] = None) -> Dict[str, Any]:
    """Draw what is due and announce it. Called by the maintenance worker."""
    if not enabled():
        return {"ok": True, "skipped": True}
    now = time.time() if now is None else float(now)
    drawn = announced = 0
    conn = db()
    try:
        if not games.schema_ready(conn):
            return {"ok": True, "skipped": True}
        for giveaway_id in games.due_giveaways(conn, now):
            try:
                begin_write_transaction(conn)
                drawn += int(games.draw_giveaway(conn, giveaway_id, now))
                commit(conn)
            except Exception:
                rollback(conn)
                logger.exception("discord giveaway %s: draw failed", giveaway_id)
        for _ in range(10):
            begin_write_transaction(conn)
            giveaway = games.take_announcement(conn)
            commit(conn)
            if giveaway is None:
                break
            try:
                _announce(giveaway)  # network call, outside of any transaction
            except Exception as exc:
                logger.warning("discord giveaway %s: announcement failed: %s", giveaway["id"], type(exc).__name__)
                break
            begin_write_transaction(conn)
            games.mark_announced(conn, giveaway["id"])
            commit(conn)
            announced += 1
    finally:
        conn.close()
    return {"ok": True, "drawn": drawn, "announced": announced}
