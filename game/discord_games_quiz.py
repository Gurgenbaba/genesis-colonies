"""
Questions of the daily Discord quiz (GC-DISCORD-GAMES-001).

Requirement questions are read from the live catalogs, so a balance change can never make an
answer wrong. The other questions only name a building or technology; its name comes from the
locale files.
"""

from __future__ import annotations

import hashlib
import random
from datetime import date
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from .i18n import tr

LANGS = ("de", "en")
CHOICES = 4

# answer key, German, English, keys that would also be a fair answer
_PURPOSE: Tuple[Tuple[str, str, str, Tuple[str, ...]], ...] = (
    ("metal_mine", "Welches Gebäude fördert Ferronit?", "Which building produces Ferronite?", ()),
    ("crystal_mine", "Welches Gebäude fördert Crytite?", "Which building produces Crytite?", ()),
    ("solar_plant", "Welches Gebäude erzeugt Aetherion für deine Minen?",
     "Which building generates Aetherion for your mines?", ("geothermal_nexus",)),
    ("fuel_cell_plant", "Wo entstehen die Brennzellen für deine Flotten?",
     "Where are the fuel cells for your fleets made?", ("fuel_storage",)),
    ("fuel_storage", "Welches Gebäude lagert deine Brennzellen?",
     "Which building stores your fuel cells?", ("fuel_cell_plant",)),
    ("metal_storage", "Welches Gebäude lagert dein Ferronit?",
     "Which building stores your Ferronite?", ("terraformer",)),
    ("crystal_storage", "Welches Gebäude lagert dein Crytite?",
     "Which building stores your Crytite?", ("terraformer",)),
    ("orbital_shipyard", "Welches Gebäude baut deine Schiffe?",
     "Which building constructs your ships?", ("defense_factory",)),
    ("barracks", "Welches Gebäude bildet Bodentruppen für Vault-Raids aus?",
     "Which building trains ground troops for vault raids?", ()),
    ("radar_array", "Welches Gebäude zeigt dir fremde Flotten in deiner Umgebung?",
     "Which building shows you foreign fleets nearby?", ()),
    ("defense_factory", "Welches Gebäude schaltet Abwehreinheiten frei?",
     "Which building unlocks defense units?", ("orbital_shipyard", "shield_generator")),
    ("navigation_tech", "Welche Forschung schaltet zusätzliche Flottenslots frei?",
     "Which research unlocks additional fleet slots?", ()),
    ("fuel_efficiency", "Welche Forschung senkt den Treibstoffverbrauch deiner Flotten?",
     "Which research lowers the fuel consumption of your fleets?", ()),
    ("mining_tech", "Welche Forschung erhöht nur die Ferronit-Produktion?",
     "Which research raises Ferronite production only?", ("drone_tech",)),
    ("crystal_tech", "Welche Forschung erhöht nur die Crytite-Produktion?",
     "Which research raises Crytite production only?", ("drone_tech",)),
    ("drone_tech", "Welche Forschung erhöht Ferronit- und Crytite-Produktion zugleich?",
     "Which research raises both Ferronite and Crytite production?", ()),
    ("storage_tech", "Welche Forschung vergrößert deine Lager?",
     "Which research increases your storage capacity?", ()),
    ("energy_tech", "Welche Forschung senkt den Aetherion-Verbrauch deiner Minen?",
     "Which research lowers the Aetherion consumption of your mines?", ()),
    ("buildtime_tech", "Welche Forschung verkürzt deine Bauzeiten?",
     "Which research shortens your construction times?", ()),
)


def _name(key: str, lang: str) -> str:
    for candidate in (key, f"building_{key}"):
        text = tr(candidate, locale=lang)
        if text and text != candidate:
            return text
    raise KeyError(key)


def _requirements(key: str) -> Dict[str, Dict[str, int]]:
    from .buildings import BUILDING_REQUIREMENTS
    from .research import RESEARCH_TECHS

    if key in RESEARCH_TECHS:
        return dict(RESEARCH_TECHS[key].get("requirements") or {})
    return dict(BUILDING_REQUIREMENTS.get(key) or {})


@lru_cache(maxsize=1)
def catalog() -> List[Dict[str, Any]]:
    """All questions, each with its possible wrong answers."""
    from .buildings import BUILDING_ORDER
    from .research import RESEARCH_TECHS

    buildings, techs = list(BUILDING_ORDER), list(RESEARCH_TECHS)
    out: List[Dict[str, Any]] = []
    for key, de, en, also in _PURPOSE:
        group = techs if key in techs else buildings
        out.append({
            "id": f"purpose:{key}", "text": {"de": de, "en": en},
            "right": {lang: _name(key, lang) for lang in LANGS},
            "wrong": [{lang: _name(k, lang) for lang in LANGS} for k in group if k != key and k not in also],
        })
    for key in buildings + techs:
        for needed, level in (_requirements(key).get("buildings") or {}).items():
            if int(level) < 2:
                continue
            thing = {lang: _name(key, lang) for lang in LANGS}
            base = {lang: _name(needed, lang) for lang in LANGS}
            out.append({
                "id": f"level:{key}:{needed}",
                "text": {
                    "de": f"{thing['de']}: Welche Stufe brauchst du dafür bei „{base['de']}“?",
                    "en": f"{thing['en']}: Which level of “{base['en']}” does it require?",
                },
                "right": {"de": f"Stufe {level}", "en": f"Level {level}"},
                "wrong": [
                    {"de": f"Stufe {n}", "en": f"Level {n}"} for n in range(1, int(level) + 4) if n != int(level)
                ],
            })
    return out


def question_for(discord_id: str, day: str, questions: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """
    The question of one player for one day.

    Everybody walks through the whole catalog in an order of their own, so nothing repeats
    before the list is through and an answer posted in the chat does not help the others.
    """
    pool = catalog() if questions is None else questions
    order = list(range(len(pool)))
    random.Random(_seed("order", discord_id)).shuffle(order)
    question = pool[order[date.fromisoformat(day).toordinal() % len(order)]]
    rng = random.Random(_seed("choices", discord_id, day))
    choices = [question["right"], *rng.sample(question["wrong"], CHOICES - 1)]
    rng.shuffle(choices)
    return {
        "id": question["id"], "day": day, "text": question["text"],
        "choices": choices, "answer": choices.index(question["right"]),
    }


def _seed(*parts: str) -> int:
    return int.from_bytes(hashlib.sha256("|".join(parts).encode("utf-8")).digest()[:8], "big")
