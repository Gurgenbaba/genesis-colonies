"""GC-000: static checks for no-reload and architecture contracts."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Documented exceptions: exact statement with its number of uses per file. Line
# numbers are deliberately not part of it (they move with every unrelated edit);
# any additional or changed use still fails.
# static/admin.js is out of scope here (see _iter_js_lines skip below); its
# admin-shell reload sites live under the separate admin contract.
ALLOWLIST_RELOAD = {
    # GC.reloadCurrentPage: fullDocument branch + navigateTo-missing fallback;
    # locale switch: GC.reloadCurrentPage-missing fallback.
    "static/main.js": {"window.location.reload();": 3},
}

ALLOWLIST_LOCATION_HREF_ASSIGN = {
    "static/main.js": {
        'window.location.href = "/login";': 1,  # auth recovery if assign() throws
        "window.location.href = url;": 1,  # radar nav fallback if GC.navigateTo missing
        # Galaxy coordinate input and arrow links: only if GC.navigateTo is missing.
        "else window.location.href = href;": 2,
    },
    "static/js/messages.js": {
        "window.location.href = href;": 3,  # navigateTo-missing fallbacks (fight, recycle, spy)
        "else if (href) window.location.href = href;": 1,  # fleet attack nav fallback
    },
    # Discord unlink fallback if navigateTo is missing.
    "static/js/options.js": {'window.location.href = "/options";': 1},
}

# The 3D world is one document without PJAX: leaving it is a real navigation.
# Exact snippets with their number of uses, so any new one still fails.
V2_DOCUMENTED = {
    "static/v2/decks.js": {
        "location.href = '/shop/return?order_id": 1,  # back from the payment
        "location.href = r.checkout_url": 1,  # payment provider
        "location.href = '/auth/discord/link'": 1,
        "location.href = '/api/options/data-export'": 1,  # download
        "location.href = '/api/creator/ledger.csv'": 1,  # download
        "location.href = u.url": 1,  # another universe
        "location.reload()": 4,  # other homeworld, other language (here or on another device), account reset: every text and mesh changes
    },
    "static/v2/core.js": {"location.reload()": 1},  # other graphics quality: renderer is rebuilt
    "static/v2/gate-ui.js": {"location.href = a.href": 1},  # landing page to login/register
    "static/v2/live.js": {"location.href = '/login'": 2},  # session is over; player was banned
    "static/v2/pages.js": {"location.href = p.url": 1, "location.href = '/login'": 1},  # pages marked "top"; session is over
    "static/v2/world.js": {"location.reload()": 1},  # graphics context lost
}

RELOAD_PATTERN = re.compile(r"\b(?:window\.)?location\.reload\s*\(")
HREF_ASSIGN_PATTERN = re.compile(
    r"\b(?:window\.)?location\.href\s*="
)


def _iter_js_lines(*, globs: tuple[str, ...]) -> list[tuple[str, int, str]]:
    rows: list[tuple[str, int, str]] = []
    for pattern in globs:
        for path in sorted(ROOT.glob(pattern)):
            if "node_modules" in path.parts:
                continue
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith("static/admin"):
                continue  # admin shell — separate contract
            text = path.read_text(encoding="utf-8")
            for snippet, uses in V2_DOCUMENTED.get(rel, {}).items():
                assert text.count(snippet) == uses, f"{rel}: {snippet}"
                text = text.replace(snippet, "documented")
            for i, line in enumerate(text.splitlines(), start=1):
                rows.append((rel, i, line))
    return rows


def _undocumented(hits: list[tuple[str, int, str]], allowlist: dict[str, dict[str, int]]) -> list[str]:
    """Hits beyond the documented count, plus documented exceptions that are gone."""
    left = {(rel, text): uses for rel, texts in allowlist.items() for text, uses in texts.items()}
    violations = []
    for rel, line_no, line in hits:
        key = (rel, line.strip())
        if left.get(key, 0) > 0:
            left[key] -= 1
        else:
            violations.append(f"{rel}:{line_no}: {line.strip()}")
    violations += [f"{rel}: stale allowlist entry ({n}x): {text}" for (rel, text), n in left.items() if n]
    return violations


def test_no_undocumented_location_reload_in_game_static():
    hits = [row for row in _iter_js_lines(globs=("static/**/*.js",)) if RELOAD_PATTERN.search(row[2])]
    violations = _undocumented(hits, ALLOWLIST_RELOAD)
    assert not violations, "Undocumented location.reload() in game static:\n" + "\n".join(violations)


def test_no_undocumented_location_href_navigation():
    hits = [
        row
        for row in _iter_js_lines(globs=("static/**/*.js",))
        if HREF_ASSIGN_PATTERN.search(row[2]) and "history.replaceState" not in row[2]
    ]
    violations = _undocumented(hits, ALLOWLIST_LOCATION_HREF_ASSIGN)
    assert not violations, (
        "Undocumented location.href = navigation in game static:\n" + "\n".join(violations)
    )


def test_core_architecture_docs_exist():
    required = [
        "docs/CORE_ARCHITECTURE.md",
        "docs/QUEUE_STATE_RULES.md",
        "docs/AJAX_PJAX_CONTRACT.md",
    ]
    missing = [p for p in required if not (ROOT / p).is_file()]
    assert not missing, f"Missing GC-000 docs: {missing}"


def test_core_architecture_v2_rules_present():
    text = (ROOT / "docs/CORE_ARCHITECTURE.md").read_text(encoding="utf-8")
    assert "Konsistenz über Komfort" in text
    for marker in (
        "## 15. No Parallel Systems",
        "## 16. No Duplicate Math",
        "## 17. Every Feature Needs An Owner",
        "game/queue_engine.py",
        "get_context_planet",
    ):
        assert marker in text, f"GC-000 v2 missing: {marker!r}"
