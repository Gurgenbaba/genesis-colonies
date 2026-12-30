"""GC-V2-PERF-005: the 3D world opens without a freeze right after the loading screen."""

import re
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parent.parent / "static" / "v2"
CODE = {path.name: path.read_text(encoding="utf-8") for path in V2.glob("*.js")}


@pytest.mark.parametrize("module, file", [("Life", "life.js"), ("Space", "space.js")])
def test_every_used_function_is_handed_out(module, file):
    """A name missing in the return line only fails in the browser, behind the loading screen."""
    out = CODE[file][CODE[file].rindex("\n  return {"):]
    used = {name for text in CODE.values() for name in re.findall(rf"(?<![\w.]){module}\.(\w+)\(", text)}
    assert used and not [name for name in sorted(used) if not re.search(rf"\b{name}\b", out)]


def test_first_picture_is_drawn_behind_the_loading_screen():
    ready = next(line for line in CODE["world.js"].splitlines() if "async ready()" in line)
    assert ready.index("Life.settle()") < ready.index("brew(col.s, cam)")
    assert "frameN <= n" in CODE["world.js"]


def test_space_sky_is_painted_one_side_at_a_time():
    world = CODE["world.js"]
    assert "deep.todo.shift()?.()" in world and "while (deep.todo.length)" in world
    assert world.count("new T.PMREMGenerator(r)") == 1


def test_room_list_does_not_wait_for_its_pictures():
    """The names in a room show at once; ship, gun and research pictures follow without stopping the scene."""
    js = (Path(__file__).resolve().parent.parent / "static/v2/live.js").read_text(encoding="utf-8")
    load = js.split("async function loadYard(", 1)[1].split("async function pictures(", 1)[0]
    assert "Gear.need" not in load and "thumbSoon" not in load and "\n  pictures(k, pics);" in load
    assert "${i.pic ? `src=" in js and "World.thumbSoon('ship', key)" in js
