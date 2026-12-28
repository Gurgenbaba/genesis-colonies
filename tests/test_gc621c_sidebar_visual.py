"""GC-621C — Sidebar accordion visual alignment (CSS contract)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_gc621c_sidebar_genesis_glow_tokens():
    css = _read("static/style.css")
    block = css.split("/* Sidebar - GC-621C", 1)[1].split("/* Main */", 1)[0]

    assert "linear-gradient(180deg, rgba(3, 12, 22" in block
    assert "border: 1px solid rgba(70, 229, 255, 0.28)" in block
    assert ".gc-nav-section.is-expanded > .gc-nav-section-body" in block
    assert ":has(.gc-nav-sub-link.active)" not in block
    assert ".gc-nav-submenu-group.is-expanded > .gc-nav-group-body" in block
    assert "border-left: 2px solid rgba(70, 229, 255, 0.14)" in block


def test_gc806_dual_sidebar_layout_contract():
    """GC-806C: dual sidebar shell + bottom utility bar."""
    base = _read("templates/base.html")
    css = _read("static/style.css")
    src = _read("static/main.js")
    utility = _read("templates/partials/bottom_utility_bar.html")

    assert "gc-app-shell" in base
    assert "fonts.googleapis.com" in base
    assert "preconnect" in base
    assert "@import url('https://fonts.googleapis.com" not in css
    assert "gc-layout--dual" in base
    assert "gc-layout--wide" not in base
    assert 'include "partials/sidebar_right.html"' in base
    assert 'include "partials/bottom_utility_bar.html"' in base
    assert 'include "partials/header_utility_bar.html"' not in base
    assert 'id="gc-sidebar-nav-right"' in _read("templates/partials/sidebar_right.html") or (
        "_nav_id = 'gc-sidebar-nav-right'" in _read("templates/partials/sidebar_right.html")
    )
    assert "gc-sidebar-right-rails" in _read("templates/partials/sidebar_right.html")
    assert 'id="gc-sidebar-right-stack"' in _read("templates/partials/sidebar_right.html") or (
        "_stack_id = 'gc-sidebar-right-stack'" in _read("templates/partials/sidebar_right.html")
    )
    assert "planet_registry.html" in _read("templates/partials/sidebar_right.html")
    assert "gc-layout--dual" in css
    assert "gc-layout--wide" not in css
    assert "--gc-shell-max-width" in css
    assert "var(--gc-sidebar-rail-w" in css
    assert "--gc-registry-rail-w" in css
    assert "--gc-shell-max-width: 1500px" in css
    assert "--gc-registry-rail-w: 196px" in css
    assert "gc-body-ingame .gc-layout.gc-layout--dual" not in css
    assert "display: contents" in css
    assert "repeat(4, minmax(0, 1fr))" in css
    assert "gc-sidebar--right" in css
    assert "gc-bottom-util-link" in css
    assert "gc-bottom-util-version" in css
    assert "gc-bottom-util-version" in utility
    assert "gc-sidebar-rail-head" not in _read("templates/partials/sidebar_right.html")
    assert "NAV_SECTION_STORAGE_KEY_RIGHT" in src
    assert "syncLayoutShellMode" not in src
    assert "WIDE_LAYOUT_PAGES" not in src
    assert "initBottomUtilityBar" in src
    assert "initSidebarRightDrawer" in src


def test_gc621c_desktop_special_window_stacks_above_bottom_dock():
    """Desktop Codex opens from bottom utility bar — panel must not sit under z-index 201 dock."""
    css = _read("static/style.css")
    base_root = css.index(".gc-special-root{")
    desktop_fix = css.index("/* GC-806C desktop: bottom utility dock entry")
    assert desktop_fix > base_root, "desktop special-window fix must come after base .gc-special-root"
    desktop = css.split("/* GC-806C desktop: bottom utility dock entry", 1)[1].split("@media", 2)[1]
    assert "gc-bottom-util-h" in desktop
    assert "gc-special-window" in desktop
    assert "z-index: calc(var(--gc-z-sticky, 200) + 2)" in desktop
    assert "gc-z-sticky" in css.split(".gc-bottom-utility-bar", 1)[1][:260]


def test_gc621c_landscape_sidebar_sub_link_glow():
    css = _read("static/style.css")
    chunk = css.split("gc-has-planet-landscape .gc-nav-sub-link.active")[1][:220]
    assert "linear-gradient(90deg" in chunk


def test_gc805_desktop_sidebar_sticky_scroll_contract():
    """GC-805: desktop sidebar stays sticky with internal scroll on long pages."""
    css = _read("static/style.css")
    src = _read("static/main.js")

    assert "--gc-sidebar-max-height" in css
    assert "--gc-sidebar-bottom-gap" in css

    desktop = css.split("@media (min-width: 981px)", 1)[1].split("/* =========================", 2)[0]
    assert ".gc-sidebar-desktop{" in desktop
    assert "position: sticky" in desktop.split(".gc-sidebar-desktop{", 1)[1].split("}", 1)[0]
    assert "max-height: var(--gc-sidebar-max-height" in desktop
    assert "overflow-y: auto" in desktop.split(".gc-sidebar-desktop{", 1)[1].split("}", 1)[0]
    assert "overscroll-behavior: contain" in desktop

    tablet = css.split("@media (max-width: 980px)", 1)[1].split("@media", 1)[0]
    assert "max-height: none" in tablet.split(".gc-sidebar-desktop", 1)[1][:200]
    assert "overflow: visible" in tablet.split(".gc-sidebar-desktop", 1)[1][:200]

    assert ".gc-sidebar-desktop{ display: none !important; }" in css

    sticky = src.split("function syncSidebarSticky()", 1)[1].split("function initSidebarSticky", 1)[0]
    assert "--gc-sidebar-max-height" in sticky
    assert "100dvh" in sticky


def test_style_css_symbols_are_not_lost_to_a_wrong_encoding():
    """An editor once saved style.css as ANSI and turned check marks and arrows into "?"."""
    css = _read("static/style.css")
    assert re.findall(r'content:\s*"\s*\?+\s*"', css) == []
