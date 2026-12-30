"""Plain text for Discord messages (GC-DISCORD-LOGS-001).

Standard library only: scripts/discord_git_log.py uses it in GitHub Actions without the game's packages.
"""

from __future__ import annotations

import re
import unicodedata

NO_PINGS = {"parse": []}
SUPPRESS_EMBEDS = 1 << 2  # a link in a log line never opens a preview


def plain(value: object, limit: int = 40) -> str:
    """One line of foreign text that Discord shows as typed: no formatting, links or mentions."""
    text = "".join(
        " " if ch.isspace() else ch
        for ch in str(value or "")
        if ch.isspace() or unicodedata.category(ch)[0] != "C"  # control and direction characters
    )
    text = re.sub(r" {2,}", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    # Every ASCII sign can be escaped, which also breaks <@id>, @everyone and https://
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", text) or "?"
