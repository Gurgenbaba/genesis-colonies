"""Every player reads the game in their own language.

A value of four or more words that is identical to English is a sentence
somebody forgot to translate.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

LOCALES = Path(__file__).resolve().parents[1] / "locales"
OTHER_LANGUAGES = ("de", "es", "fr", "pl", "pt", "ru", "tr")
MIN_WORDS = 4

# codex_ is rewritten separately, legal_ needs the owner's wording,
# admin_ is not visible to players.
SKIPPED_PREFIXES = ("codex_", "legal_", "admin_")

# Deliberately identical to English. Keep this list short.
ALLOWED = {
    # German keeps the English item and Side Op names.
    ("de", "inv_exchange_dna_common_to_rare"),
    ("de", "inv_exchange_dna_rare_to_epic"),
    ("de", "side_expo_done_subj"),
    ("de", "side_fort_done_subj"),
    ("de", "side_rare_done_subj"),
    ("de", "side_salt_done_subj"),
    ("de", "side_teeth_done_subj"),
    # "Format [G:S:P]" is the same word in German and French.
    ("de", "story_ch_coords_gsp_title"),
    ("fr", "story_ch_coords_gsp_title"),
}

_NOT_TEXT = re.compile(r"%\([^)]*\)[a-zA-Z]|%[sd]|\{[^{}]*\}|<[^>]+>")
_WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")


def _load(lang: str) -> dict:
    return json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))


def _word_count(value: str) -> int:
    return len(_WORD.findall(_NOT_TEXT.sub(" ", value)))


def _untranslated(lang: str) -> set[str]:
    english, other = _load("en"), _load(lang)
    return {
        key
        for key, value in english.items()
        if not key.startswith(SKIPPED_PREFIXES)
        and _word_count(value) >= MIN_WORDS
        and other.get(key) == value
    }


@pytest.mark.parametrize("lang", OTHER_LANGUAGES)
def test_sentences_are_translated(lang):
    allowed = {key for allowed_lang, key in ALLOWED if allowed_lang == lang}
    missing = sorted(_untranslated(lang) - allowed)
    assert not missing, f"{lang}.json still has English sentences: {missing}"


@pytest.mark.parametrize("lang", OTHER_LANGUAGES)
def test_allow_list_has_no_stale_entries(lang):
    allowed = {key for allowed_lang, key in ALLOWED if allowed_lang == lang}
    stale = sorted(allowed - _untranslated(lang))
    assert not stale, f"remove from ALLOWED, already translated: {stale}"


def test_word_count_ignores_placeholders_and_tags():
    assert _word_count("%(ships)s <b>{count}</b> · Cargo") == 1
    assert _word_count("Build your Empire. Conquer the Galaxy.") == 6
