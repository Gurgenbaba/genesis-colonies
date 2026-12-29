"""GC-V2-WORLD-001: the colony stays light, starts early and is readable on phones."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "static" / "v2"


def _js(name):
    return (V2 / f"{name}.js").read_text(encoding="utf-8")


def test_fixed_building_parts_are_drawn_as_shared_meshes():
    world = _js("world")
    apply = world[world.index("const apply = () =>"):][:1200]
    assert apply.index("bustle();") < apply.index("if (fresh) fuse(true);")
    assert "if (old) { cut(key);" in world, "a changed building must leave the shared meshes at once"
    assert "scope(Q.l && r.shadowMap.needsUpdate);" in world, "a shadow picture needs the buildings outside the view too"
    # The base height of each building travels with its points, otherwise the dust line would sit at the wrong height.
    assert "aO.z*32." in _js("core") and "color.a*32." in _js("grow") and "const BIAS = 32" in world and "e[13] / BIAS" in world


def test_distant_trees_use_the_coarse_model():
    world = _js("world")
    assert "mergeTree(kind, fine = true)" in world and "mergeTree(ti + 1, false)" in world


def test_the_models_are_requested_before_styles_and_scripts():
    html = (ROOT / "templates" / "v2_world.html").read_text(encoding="utf-8")
    assert html.index("GC_V2_EARLY") < html.index('rel="stylesheet"') < html.index("<script src=")
    line = next(row for row in html.splitlines() if "GC_V2_EARLY" in row)
    meshes = re.search(r"GC_V2_MESHES = \{\{(.*?)\}\|tojson", html).group(1)
    for name in ("city", "ships"):  # same address in both places, or the browser loads the file twice
        assert f'asset("v2/meshes/{name}.bin")' in line and f'asset("v2/meshes/{name}.bin")' in meshes
    assert "GC_V2_EARLY" in _js("mesh")


def test_portrait_has_its_own_camera_and_signs_keep_apart():
    world = _js("world")
    assert "? TALL : WIDE" in world and "typeof Halls !== 'undefined'" in world and "WIDE = CAM.colony.home" in world
    assert "colony: { home: [0, 11, -6, 96, 0, 1.33]" in world, "landscape and desktop keep their view"
    assert "classList.contains('aim')" in world and "!Halls.now?.grid" in world


def test_the_page_knows_the_names_of_expedition_events():
    from game.v2_world import _TEXT_PREFIXES

    assert "expedition_event_" in _TEXT_PREFIXES
