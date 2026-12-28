"""GC-V2-WORLD-001: every codex article belongs to exactly one topic, and every topic has a name."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _topics() -> dict[str, list[str]]:
    source = (ROOT / "static" / "v2" / "decks.js").read_text(encoding="utf-8")
    block = source.split("const TOPIC = {", 1)[1].split("};", 1)[0]
    return {key: re.findall(r"'([a-z_]+)'", row) for key, row in re.findall(r"(\w+): \[([^\]]*)\]", block)}


def test_every_article_has_exactly_one_topic():
    articles = json.loads((ROOT / "generated" / "codex" / "catalog.json").read_text(encoding="utf-8"))["articles"]
    listed = [article for row in _topics().values() for article in row]
    assert sorted(listed) == sorted(articles)
    assert max(len(row) for row in _topics().values()) <= 10  # above ten the hall hides the names


def test_every_topic_is_named_in_every_language():
    from game.v2_pages import V2_PAGE_TEXTS

    assert "codex_topic_" in V2_PAGE_TEXTS["codex"]
    for path in sorted((ROOT / "locales").glob("*.json")):
        texts = json.loads(path.read_text(encoding="utf-8"))
        assert all(texts.get(f"codex_topic_{key}") for key in _topics()), path.name


def test_huge_numbers_have_short_units_in_every_language():
    """Browsers stop at trillions, so a rich empire's stock used to overflow the bar on phones."""
    live = (ROOT / "static" / "v2" / "live.js").read_text(encoding="utf-8")
    units = dict(re.findall(r"(\w\w): \[([^\]]*)\]", live.split("const HUGE = {", 1)[1].split("};", 1)[0]))
    assert set(units) == {path.stem for path in (ROOT / "locales").glob("??.json")}
    assert all(row.count(",") == 3 for row in units.values())
