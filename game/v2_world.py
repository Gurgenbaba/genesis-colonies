"""GC-V2-WORLD-001: the playable 3D world (``/v2``) - feature flag and page data.

The page is a second view on the SAME game: it reads and writes only through the existing JSON APIs,
so costs, requirements, queues and fights stay server rules. Flag off (default) -> the routes answer 404.
"""

from __future__ import annotations

import os
from typing import Any, Dict

THREE_JS_URL = "https://cdn.jsdelivr.net/npm/three@0.147.0/build/three.min.js"

_TEXT_PREFIXES = ("building_", "fleet_ship_", "fleet_mission_", "fleet_err_", "defense_", "troop_", "v2_")
_TEXT_KEYS = ("metal", "crystal", "fuel_cells")


def v2_world_mode() -> str:
    """``GC_V2_WORLD``: ``off`` (default) | ``test`` (only ``GC_V2_WORLD_USER_IDS``) | ``on``. Read per call."""
    raw = str(os.environ.get("GC_V2_WORLD", "off") or "off").strip().lower()
    if raw in ("1", "true", "yes", "on", "all"):
        return "on"
    if raw in ("test", "allowlist", "beta"):
        return "test"
    return "off"


def is_v2_world_enabled_for(player_id: int | None) -> bool:
    mode = v2_world_mode()
    if mode == "on":
        return True
    if mode != "test" or not player_id:
        return False
    raw = str(os.environ.get("GC_V2_WORLD_USER_IDS", "") or "").replace(";", ",")
    return str(int(player_id)) in {part.strip() for part in raw.split(",")}


def build_v2_texts() -> Dict[str, str]:
    """Only the strings the page needs, in the player's language."""
    from .i18n import get_locale_dict
    from .research import RESEARCH_TECHS

    exact = set(_TEXT_KEYS) | set(RESEARCH_TECHS)
    return {
        key: text
        for key, text in get_locale_dict().items()
        if key in exact or (key.startswith(_TEXT_PREFIXES) and not key.endswith("_desc"))
    }


def build_v2_research(player_id: int) -> Dict[str, Any]:
    """Research cards for the lab. Read-only: due jobs are finished by the worker and the game-state poll."""
    from .research import get_research_status

    status = get_research_status(int(player_id), skip_finish=True)
    return {
        "techs": status.get("techs") or [],
        "jobs": status.get("mini_queue_jobs") or [],
        "summary": status.get("summary") or {},
    }
