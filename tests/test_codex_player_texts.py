"""Codex texts are read by players: no developer language in any locale."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from game.knowledge_parser import build_locale_map, load_player_articles_from_docs
from scripts import generate_knowledge
from scripts.codex_en_content import en_locale_keys

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ("de", "en", "es", "fr", "pl", "pt", "ru", "tr")
MAX_TITLE_LENGTH = 26  # shown as a name tag in the 3D view

ROUTE = re.compile(r"(?<![\w/])/[a-z]", re.IGNORECASE)
SNAKE_CASE = re.compile(r"\w+_\w+")
PLACEHOLDER_TITLE = re.compile(r"^codex_(?!faq_title|related_title|locked_preview_title|commander_tip_title).+_title$")

# Upper-case terms are matched exactly, the others in any case.
JARGON_EXACT = ("API", "UI", "UX", "SKU", "SSR", "PJAX", "HUD", "JSON", "SFX", "PvE", "P2W", "GC", "MVP")
JARGON = (
    "EffectResolver",
    "idempotent",
    "webhook",
    "server-authoritative",
    "server-authoritativ",
    "serverseitig",
    "server-side",
    "prefill",
    "client math",
    "client-side",
    "world_key",
    "view=",
    "backend",
    "frontend",
    "endpoint",
    "payload",
    "LiveOps",
    "Ledger",
    "Tooltip",
    "Tick",
    "Slot-Cap",
    "Scope",
)
JARGON_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(w) for w in JARGON_EXACT) + r")(?!\w)"
    r"|(?i:(?<!\w)(?:" + "|".join(re.escape(w) for w in JARGON) + r")(?!\w))"
    r"|view="
)


def _codex_texts(locale: str) -> dict[str, str]:
    data = json.loads((ROOT / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if k.startswith("codex_")}


@pytest.mark.parametrize("locale", LOCALES)
def test_codex_texts_have_no_developer_language(locale):
    problems = []
    for key, text in _codex_texts(locale).items():
        if "`" in text:
            problems.append((key, "backtick"))
        for name, pattern in (("route", ROUTE), ("snake_case", SNAKE_CASE), ("jargon", JARGON_RE)):
            hit = pattern.search(text)
            if hit:
                problems.append((key, f"{name}: {hit.group(0)}"))
    assert not problems, problems


@pytest.mark.parametrize("text", ["Open `x`", "go to /logistics", "energy_ratio", "the API", "a webhook", "?view=map"])
def test_developer_language_is_detected(text):
    assert "`" in text or ROUTE.search(text) or SNAKE_CASE.search(text) or JARGON_RE.search(text)


@pytest.mark.parametrize("locale", LOCALES)
def test_codex_titles_fit_the_name_tag(locale):
    titles = {k: v for k, v in _codex_texts(locale).items() if PLACEHOLDER_TITLE.match(k)}
    assert titles
    assert not {k: v for k, v in titles.items() if not v.strip() or len(v) > MAX_TITLE_LENGTH}


def test_generator_sources_match_the_locale_files():
    """A generator run must not bring old texts back."""
    sources = {
        "de": build_locale_map(load_player_articles_from_docs()),
        "en": en_locale_keys(),
    }
    for locale in LOCALES:
        expected = {k: v[locale] for k, v in generate_knowledge.CODEX_UI.items()}
        expected.update(sources.get(locale, {}))
        texts = _codex_texts(locale)
        assert not {k: v for k, v in expected.items() if texts.get(k) != v}, locale


def test_every_article_text_has_a_source():
    keys = {k for k in _codex_texts("en") if not k.startswith("codex_topic_")}
    ui = set(generate_knowledge.CODEX_UI)
    assert keys <= ui | set(en_locale_keys())
    assert keys <= ui | set(build_locale_map(load_player_articles_from_docs()))


def test_generator_does_not_translate_by_default(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(generate_knowledge, "translate_codex_articles", lambda **_k: calls.append(1) or {})
    monkeypatch.setattr(generate_knowledge, "_merge_locale_file", lambda *_a: 0)
    monkeypatch.setattr(generate_knowledge, "_apply_locale_core_patches", lambda: 0)
    monkeypatch.setattr(generate_knowledge, "GENERATED", tmp_path / "codex")
    monkeypatch.setattr(generate_knowledge, "DOCS_EXPORT", tmp_path / "discord")

    monkeypatch.setattr("sys.argv", ["generate_knowledge.py"])
    assert generate_knowledge.main() == 0
    assert calls == []

    monkeypatch.setattr("sys.argv", ["generate_knowledge.py", "--translate"])
    assert generate_knowledge.main() == 0
    assert calls == [1]
