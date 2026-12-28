"""A refusal of the server reaches the player as a sentence, in every language."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ("de", "en", "es", "fr", "pl", "pt", "ru", "tr")
CODES = (
    "world_boss_defeated",
    "world_boss_no_damage",
    "world_boss_wave_limit",
    "world_boss_unavailable",
    "already_owned",
    "mail_hub_unavailable",
)
BUSY = ("db_busy", "database_locked", "queue_busy", "busy")


@pytest.mark.parametrize("locale", LOCALES)
def test_refusals_have_a_sentence(locale):
    text = json.loads((ROOT / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
    for key in ["v2_busy", *("v2_" + code for code in CODES)]:
        assert " " in text[key].strip(), key


def test_every_busy_answer_uses_the_same_sentence():
    source = (ROOT / "static" / "v2" / "live.js").read_text(encoding="utf-8")
    say = re.search(r"const SAY = \{(.*?)\};", source, re.S).group(1)
    for code in BUSY:
        assert re.search(rf"\b{code}: 'v2_busy'", say), code


def test_an_unknown_message_falls_back_to_the_error_code():
    # the mail hub says "Forbidden"; the player reads the sentence for mail_hub_unavailable
    source = (ROOT / "static" / "v2" / "live.js").read_text(encoding="utf-8")
    why = next(line for line in source.splitlines() if line.startswith("const why = "))
    assert "why({ error: r.error })" in why
