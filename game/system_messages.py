"""Messages the game sends to everyone are stored once in the default language.

Here they are shown in the reader's language: from the metadata when a message is opened, by the
subject pattern in the inbox list, which carries no metadata.
"""

from __future__ import annotations

import re
from typing import Any, Dict

from .i18n import DEFAULT_LOCALE, current_locale, get_locale_dict, tr

_SUBJECT_KEYS = ("gd_results_subject", "bp_season_started", "bp_season_soon_title")


def localize_subject(subject: str) -> str:
    locale = current_locale()
    if locale == DEFAULT_LOCALE or not subject:
        return subject
    stored = get_locale_dict(DEFAULT_LOCALE)
    for key in _SUBJECT_KEYS:
        parts = re.split(r"(%\(\w+\)\w+|\{\w+\})", str(stored.get(key) or ""))
        if len(parts) < 2:
            continue
        names = [re.sub(r"%\(|\)\w+$|[{}]", "", part) for part in parts[1::2]]
        pattern = "".join(re.escape(part) if i % 2 == 0 else r"(\d+)" for i, part in enumerate(parts))
        match = re.fullmatch(pattern, subject)
        if match:
            return tr(key, subject, locale=locale, **{name: int(value) for name, value in zip(names, match.groups())})
    return subject


def localize_message(message: Dict[str, Any]) -> Dict[str, Any]:
    """Fill subject and body of an opened message in the reader's language."""
    meta = message.get("metadata") or {}
    if message.get("sender_player_id") or not isinstance(meta, dict):
        return message
    try:
        if meta.get("kind") == "bp_season":
            from .battle_pass import season_message

            message["subject"], message["body"] = season_message(meta["event"], meta["number"], meta["ends_at"])
        elif meta.get("kind") == "gd_results":
            from .galactic_directives.results import results_view

            message["subject"] = localize_subject(message["subject"])
            message["results"] = results_view(meta)
    except (KeyError, TypeError, ValueError):
        pass  # an old or broken entry keeps the stored text
    return message
