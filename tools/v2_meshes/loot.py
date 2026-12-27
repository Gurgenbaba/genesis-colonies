"""Kisten, Booster, Sammelstuecke, Abzeichen und Kommandanten, nach static/img/lootboxes, pass, collectibles, badges, classes.

Masse und bewegte Teile wie in gear.py."""

import math

from gear import base, cluster, hands, jar, rifle, shard, shard_two, soldier, world
from kit import TAU, X90, Model, V, sec


# ---------- Kisten ----------
def chest(m, lit="cy", mat="gun", frame="blk", w=3.0, h=2.6, d=2.8, broken=False, strips=True):
    m.armor(w, h, d, mat=mat, size=.9, b=.12, ph=.06, tech=.1)
    x, z = w / 2, d / 2
    for i, (sx, sz) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        if broken and i == 2:
            continue
        with m.at(sx * (x - .08), -.05, sz * (z - .08)):
            m.box(frame, .56, h + .12, .56, .08)
        for y in (-.08, h - .34):
            with m.at(sx * (x - .1), y, sz * (z - .1)):
                m.box(mat, .72, .48, .72, .1)
    for y in (0, h - .24):
        for s in (-1, 1):
            with m.at(0, y, s * (z + .02)):
                m.box(frame, w * .74, .26, .16, .04)
            with m.at(s * (x + .02), y, 0):
                m.box(frame, .16, .26, d * .74, .04)
    with m.at(0, h * .46, z + .08):  # Verschluss
        m.box(frame, .8, .95, .22, .06)
        with m.at(0, .28, .12):
            m.box(lit, .34, .34, .06, .02)
    if strips:
        for a in range(4):
            with m.at(0, 0, 0, 0, a * X90):
                q = z if a % 2 == 0 else x
                for s in (-1, 1):
                    with m.at(s * .82, h * .22, q + .07):
                        m.box(lit, .1, h * .5, .06, 0)
    with m.at(0, h + .02):
        m.box(frame, w * .5, .12, d * .5, .04)
        with m.at(0, .1):
            m.torus(lit, .42, .04, 24, 4)


def halo_ring(m, mat="gold", r=2.5, y=1.25, tilt=.12):
    with m.moving("spin", 0, y, 0):
        with m.at(rz=tilt):
            m.torus(mat, r, .055, 56, 5)
            for i in m.around(5, r):
                m.box("wht", .16, .08, .1, 0)


def bow(m, mat, y=2.65):
    for s in m.sides():
        with m.at(0, y, 0):
            m.tube(mat, [(0, .05, 0), (.5, .75, .1), (1.05, .7, .1), (.95, .2, 0), (0, .05, 0)], .1, 6, 5)
            m.tube(mat, [(0, .05, .05), (.45, .1, .7), (.7, -.2, 1.35)], .08, 6, 4)
    with m.at(0, y + .1):
        m.ball(mat, .22, 10)
    for a in (0, X90):
        with m.at(0, 0, 0, 0, a):
            for z in (-1.46, 1.46):
                with m.at(0, -.02, z):
                    m.box(mat, .34, 2.72, .1, .02)
            with m.at(0, 2.66):
                m.box(mat, .34, .08, 2.95, .02)


def basic_container(m):
    chest(m, "wht", "gun", strips=False)


def supply_container(m):
    chest(m, "cy", "gun", h=1.5)
    with m.moving("spin", 0, 2.7, 0):
        with m.at(0, -.55):
            m.box("glass", 1.2, 1.2, 1.2, .03)
        shard_two(m, "cryst", .5, .26)
    with m.at(0, 1.7):
        for r in (1.0, 1.2):
            m.torus("cy", r, .035, 36, 4)


def rare_container(m):
    chest(m, "cy", "gun")


def epic_container(m):
    chest(m, "vio", "dark", "gold")
    for s in (-1, 1):
        with m.at(s * .75, .1, 1.5, .35):
            cluster(m, "vio", 3, .9, .16, s)


def myth_container(m):
    m.ngon("rust", 8, 2.0, 1.9, .14, .9, )
    with m.at(0, 1.9):
        m.ngon("dark", 8, 1.95, .45, .1, .8)
        with m.at(0, .46):
            m.torus("hot", .9, .06, 32, 4)
            m.cyl("hot", .4, .3, .06, 8, 0)
    for _ in m.around(8, 1.72, TAU / 16):
        m.beam("gold", (0, .05, .12), (0, 2.1, -.05), .3, .2)
    for _ in m.around(8, 1.74):
        with m.at(0, .45):
            m.box("lava", .5, .9, .08, 0)


def event_container(m):
    chest(m, "cy", "tan")
    bow(m, "gold")
    halo_ring(m)


def birthday_container(m):
    chest(m, "cy", "tan")
    bow(m, "mag")
    halo_ring(m, "gold", 2.5, .4)


def relic_container(m):
    chest(m, "amb", "tan", "gold")
    halo_ring(m, "amb", 2.55)


def military_cache(m):
    chest(m, "red", "rust")
    for s in m.sides():
        with m.at(1.55, .7, 0):
            m.box("dark", .3, 1.2, 1.3, .06)
            with m.at(.14, .5, 0):
                m.box("red", .06, .14, .9, 0)


def research_cache(m):
    chest(m, "cy", "tan")
    with m.at(0, .8, 1.5):
        m.cyl("cryst", .34, .34, 1.0, 14, .03)
    halo_ring(m, "cy")


def wreckage_container(m):
    chest(m, "hot", "gun", broken=True, strips=False)
    for x, y, z, a, b in ((1.5, 1.9, 1.35, .5, .3), (1.75, .5, 1.6, -.3, .8), (.7, 2.75, .9, .3, .4), (1.95, .02, .7, 0, .5)):
        with m.at(x, y, z, a, b, a):
            m.prism("met", [(-.5, -.35), (.4, -.42), (.5, .2), (0, .45), (-.45, .3)], .1, .03)
    for i in range(4):
        m.tube("hot" if i % 2 else "blk", [(1.2, 1.2 + i * .25, 1.35), (1.5, 1.3 + i * .2, 1.7), (1.55, .8 + i * .2, 1.9)], .035, 5, 4)
    with m.at(1.1, .9, 1.42):
        m.box("lava", .5, .9, .1, 0)


# ---------- Booster und Paesse ----------
def hourglass(m, r=.62, h=1.9, sand="cy"):
    with m.at(0, -h / 2):
        m.lathe("glass", [(r, 0), (r * .95, h * .2), (r * .14, h * .5), (r * .95, h * .8), (r, h)], 20, thr=60)
        m.lathe(sand, [(0, .02), (r * .85, .02), (r * .7, h * .16), (0, h * .32)], 14)
        m.lathe(sand, [(0, h * .52), (r * .55, h * .7), (0, h * .74)], 14)
        for y in (-.14, h):
            with m.at(0, y):
                m.cyl("gold", r * 1.25, r * 1.25, .14, 20, .03)
        for _ in m.around(3, r * 1.1):
            m.rod("gold", (0, 0, 0), (0, h, 0), .045, 6)


def timekeeper(m):
    base(m, "cy", 1.7)
    with m.at(0, 2.3):
        hourglass(m)
    with m.moving("spin", 0, 2.3, 0):
        for r, t in ((1.5, .35), (1.75, -.5)):
            with m.at(rx=t, rz=t * .7):
                m.torus("gun", r, .06, 48, 6)
                for i in m.around(12, r):
                    m.box("cy" if i % 3 == 0 else "met", .08, .14, .16, 0)


def genesis_accelerator(m):
    m.armor(3.6, .6, 1.9, t=.88, size=.7, lit="cy", p=.3, b=.06, ph=.04)
    with m.at(0, 2.05):
        hourglass(m, .7, 2.1, "amb")
    for s in m.sides():
        with m.at(1.35, .6, .1):
            m.cyl("cy", .32, .32, 1.2, 14, 0)
            for y in (0, 1.05):
                with m.at(0, y):
                    m.cyl("gun", .42, .42, .22, 14, .04)
    with m.moving("spin", 0, 2.1, 0):
        for t in (.5, -.5):
            with m.at(rx=t):
                m.torus("gold", 1.55, .06, 44, 6)


def build_boost(m):
    base(m, "cy", 1.8)
    for i in m.around(3, 0):
        m.tube("gun", [(0, .7, .3), (0, 2.4, .5), (0, 2.8, 1.4), (0, 2.0, 1.85)], .15, 8, 6)
        with m.at(0, 1.0, 1.85):
            m.cyl("cy", .26, .26, .8, 12, 0)
            with m.at(0, .75):
                m.cyl("gun", .36, .3, .28, 12, .04)
            with m.at(0, -.2):
                m.cyl("gun", .3, .36, .24, 12, .04)
    with m.moving("bob", 0, 2.9, 0):
        shard_two(m, "cryst", .8, .3)


def research_booster(m):
    base(m, "cy", 1.9, 6)
    with m.at(0, .7):
        m.ngon("gun", 6, 1.25, .5, .06, .8)
        with m.at(0, .5):
            m.lathe("cy", [(.7, 0), (.85, .05), (.2, 1.3), (.15, 1.3)], 6, thr=5)
    with m.moving("spin", 0, 2.5, 0):
        m.ball("cy", .28, 12)
        for t in (0, 1.05, 2.1):
            with m.at(rz=t):
                m.torus("met", .85, .035, 36, 5, sy=1)
                with m.at(.85):
                    m.ball("wht", .1, 8)


def prod_boost(m):
    for y, r, h in ((0, 2.0, .55), (.55, 1.5, 1.0), (1.55, 1.7, .4), (1.95, 1.0, .8), (2.75, 1.2, .3)):
        with m.at(0, y):
            glow = h > .6
            m.cyl("cy" if glow else "gun", r, r * (.94 if not glow else 1), h, 24, 0 if glow else .06)
            if glow:
                for _ in m.around(8, r * 1.04):
                    m.box("blk", .3, h, .16, .03)
            else:
                m.torus("cy", r * .98, .04, 32, 4)
    with m.moving("spin", 0, 3.1, 0):
        for _ in m.around(3, .0):
            m.beam("met", (0, .1, 0), (.3, .16, 1.0), .24, .06)


def expedition_ticket(m):
    base(m, "cy", 1.9, 3)
    m.lathe("glass", [(.35, .8), (1.9, 2.6)], 32, thr=60)
    for r, y in ((.8, 1.32), (1.35, 1.95), (1.9, 2.6)):
        with m.at(0, y):
            m.torus("cy", r, .03, 44, 4)
    with m.moving("spin", 0, 2.5, 0):
        m.ball("cy", .18, 10)
        for i in range(7):
            a = i * 2.4
            with m.at(math.cos(a) * .2 * (i + 1), (i % 3) * .14, math.sin(a) * .2 * (i + 1)):
                m.ball("wht" if i % 2 else "amb", .07, 7)


def medallion(m, rim="gun", lit="cy", r=1.8):
    """Stehende Scheibe um (0, 2.1, 0)."""
    with m.at(0, 2.1, 0, X90):
        m.torus(rim, r, .2, 48, 8)
        with m.at(0, -.08):
            m.cyl("blk", r * .95, r * .95, .16, 40, .02)
        m.torus(lit, r * .84, .035, 48, 4, sy=3)
        for i in m.around(12, r * 1.06):
            with m.at(0, -.14):
                m.box("met" if i % 3 else lit, .2, .28, .2, .03)


def star4(m, mat, r, w, up=.12):
    """Vierzackiger Stern in der x-z-Ebene."""
    p = []
    for i in range(8):
        a, q = i / 8 * TAU, r if i % 2 == 0 else w
        p.append((math.cos(a) * q, math.sin(a) * q))
    m.prism(mat, p, up, .02)


def credits(m):
    with m.moving("spin", 0, 0, 0):
        medallion(m, "gun", "cy")
        for s in (0, math.pi):
            with m.at(0, 2.1, 0, 0, s):
                with m.at(0, 0, .1, X90):
                    star4(m, "cy", 1.2, .24)
                    m.torus("gold", .62, .05, 28, 5)


def season_pass(m):
    with m.moving("spin", 0, 0, 0):
        medallion(m, "gold", "amb", 1.6)
        for s in (0, math.pi):
            with m.at(0, 2.1, 0, 0, s):
                with m.at(0, 0, .1, X90):
                    star4(m, "gold", 2.15, .34, .1)
                    with m.at(0, .08, 0, 0, X90 / 2):
                        star4(m, "amb", .95, .24, .1)


def premium(m):
    m.cyl("cy", 1.5, 1.5, .06, 40, 0)
    m.torus("cy", 1.75, .035, 48, 4)
    with m.moving("bob", 0, 1.1, 0):
        m.tubeh("gold", 1.4, 1.22, .55, 32, .06)
        with m.at(0, .27):
            m.torus("dark", 1.42, .07, 40, 5)
        for i in m.around(8, 1.3):
            h = 1.9 if i % 2 == 0 else 1.1
            with m.at(0, .4, 0, .16):
                m.prism("gold", [(-.32, -.06), (.32, -.06), (.32, .06), (-.32, .06)], h, .02, .06)
                with m.at(0, .2, .06):
                    shard(m, "amb" if i % 2 == 0 else "cryst", .6, .12)


def xp(m):
    base(m, "cy", 1.8)
    with m.moving("bob", 0, 2.3, 0):
        shard_two(m, "cryst", 1.45, .62)
    for r, y in ((.8, .95), (1.1, .8)):
        with m.at(0, y):
            m.torus("cy", r, .03, 32, 4)


def hyperdrive_protocol(m):
    with m.at(0, 2.1, 0, X90):
        m.torus("dark", 1.3, .3, 36, 8)
        for i in m.around(10, 1.6):
            with m.at(0, -.2):
                m.armor(.6, .42, .7, mat="rust", size=.4, b=.05, ph=.03)
                with m.at(0, .42, .1):
                    m.box("red", .26, .06, .36, 0)
    with m.moving("roll", 0, 2.1, 0):
        m.ball("hot", .5, 16)
        for t in (0, 1.05, 2.1):
            with m.at(rx=.7, rz=t):
                m.torus("met", .85, .05, 32, 5)
    m.armor(1.6, .5, 1.1, size=.5, lit="red", p=.3, b=.05, ph=.03)


def spy(m):
    with m.moving("bob", 0, 2.1, 0):
        m.body([sec(-.9, .7, .7, n=10), sec(-.5, 1.1, 1.1, n=10), sec(.5, 1.1, 1.1, n=10), sec(.9, .8, .8, n=10)], size=.45, h=.03, lit="cy", p=.2)
        with m.at(0, 0, .9, X90):
            m.torus("met", .4, .08, 20, 5)
            m.cyl("cy", .34, .34, .08, 16, 0)
        for s in m.sides():
            m.rod("met", (.5, 0, 0), (1.1, 0, 0), .06, 6)
            with m.at(1.75, -.04, 0):
                m.box("sol", 1.3, .06, .9, 0)
                m.box("met", 1.36, .04, .06, 0)
        with m.at(0, .6, -.1, -.5):
            m.cyl("met", .06, .06, .4, 8, 0)
            with m.at(0, .4):
                m.lathe("gun", [(0, 0), (.5, .12), (.85, .4), (.8, .42), (.45, .18), (0, .08)], 22, thr=60)
                m.rod("cy", (0, 0, 0), (0, .6, 0), .03, 5)


def combat_order(m):
    with m.at(0, 1.9, 0):
        for s in m.sides():
            with m.at(0, 0, .1, 0, 0, .75):
                m.prism("cy", [(-.14, -.04), (.14, -.04), (.14, .04), (-.14, .04)], 2.1, .01, .3)
                with m.at(0, -.2):
                    m.box("gold", .8, .16, .24, .04)
                with m.at(0, -.9):
                    m.cyl("dark", .1, .1, .75, 8)
        with m.at(0, -.9, 0):
            m.prism("gun", [(-1.05, -.12), (1.05, -.12), (1.05, .12), (-1.05, .12)], 1.9, .08, .8)
            with m.at(0, .55, .16, X90):
                m.ngon("dark", 6, .55, .1, .03)
                with m.at(0, .1):
                    star4(m, "hot", .45, .14, .06)


def dark_matter(m):
    with m.moving("spin", 0, 2.1, 0):
        m.ball("blk", .85, 24)
        for i in range(9):
            a = i * .7
            m.tube("vio", [(math.cos(a + t * .9) * (.9 + t * .32) * math.cos(i + t * .4), math.sin(i * 1.7 + t * .8) * (.9 + t * .2), math.sin(a + t * .9) * (.9 + t * .32)) for t in range(5)], lambda u: .08 * (1 - u) + .01, 5, 4)
        for i in range(8):
            a, y = i * 2.4, (i / 7 - .5) * 2.6
            with m.at(math.cos(a) * 1.6, y, math.sin(a) * 1.6, a, a):
                shard_two(m, "dark", .22, .12)


def energy(m):
    with m.moving("spin", 0, 2.1, 0):
        m.ball("cy", .95, 22)
        for t in (0, X90):
            with m.at(rx=t):
                m.torus("gun", 1.35, .16, 44, 8)
                for i in m.around(8, 1.4):
                    m.box("met", .2, .3, .2, .03)
        with m.at(rz=X90):
            m.torus("met", 1.62, .07, 48, 6)


# ---------- Rohstoffe ----------
def ferronit(m):
    m.armor(3.6, .4, 2.6, size=.7, b=.06, ph=.04)
    for y, n in ((0, 3), (1, 2), (2, 1)):
        for i in range(n):
            with m.at((i - (n - 1) / 2) * 1.12, .42 + y * .72, 0):
                m.prism("ingot" if (i + y) % 2 == 0 else "met", [(-.52, -1.05), (.52, -1.05), (.52, 1.05), (-.52, 1.05)], .66, .06, .8)
                with m.at(0, .67):
                    m.box("blk", .34, .03, .9, 0)


def crytite(m):
    m.lathe("dark", [(1.9, 0), (1.7, .35), (.9, .55), (0, .6)], 9, thr=10)
    with m.at(0, .35):
        cluster(m, "cryst", 9, 2.7, .42, 3)
    for i in m.around(6, 1.35, .4):
        with m.at(0, .25, 0, .5):
            shard(m, "shard2" if i % 2 else "cryst", 1.1, .2)


def fuel_cell(m):
    for x, z in ((-.85, .25), (.85, .25), (0, -.75)):
        with m.at(x, 0, z):
            m.cyl("gun", .74, .7, .4, 16, .06)
            with m.at(0, .4):
                m.cyl("grn", .54, .54, 1.9, 16, 0)
                for _ in m.around(4, .6):
                    m.box("blk", .16, 1.9, .14, .03)
            with m.at(0, 2.3):
                m.cyl("gun", .7, .74, .36, 16, .06)
                with m.at(0, .36):
                    m.cyl("met", .26, .22, .22, 12, .03)


# ---------- Sammelstuecke ----------
def fleet_computer(m):
    chest(m, "cy", "dark", w=2.6, h=2.2, d=2.6)
    with m.moving("bob", 0, 2.9, 0):
        for x in range(3):
            for z in range(3):
                with m.at((x - 1) * .4, .12 * ((x * 5 + z * 3) % 4), (z - 1) * .4):
                    m.box("cy", .24, .18, .24, .02)


def fleet_hyperdrive_module(m):
    with m.at(0, 1.7, 0, X90, 0, 0):
        with m.at(0, -1.7):
            m.cyl("vio", .95, .95, 3.4, 24, 0)
            for y, w in ((0, .6), (1.0, .4), (1.95, .4), (2.8, .6)):
                with m.at(0, y):
                    m.cyl("dark", 1.25, 1.25, w, 20, .08)
                    m.torus("gold", 1.27, .06, 32, 5)
            with m.at(0, 3.4):
                m.torus("gold", .7, .09, 28, 6)
                m.cyl("vio", .6, .5, .06, 20, 0)
    for z in (-1.0, 1.0):
        with m.at(0, 0, z):
            m.armor(1.9, .7, .5, t=.7, size=.5, b=.05, ph=.03)


def fleet_nav_chip(m):
    m.armor(3.2, .5, 3.2, size=.8, b=.08, ph=.04, lit="amb", p=.2)
    for a in range(4):
        with m.at(0, .1, 0, 0, a * X90):
            for i in range(7):
                with m.at(-1.2 + i * .4, 0, 1.68):
                    m.box("gold", .16, .24, .2, .02)
    with m.at(0, .56):
        for r in (1.15, .8):
            m.torus("amb", r, .035, 40, 4)
    with m.moving("bob", 0, 1.5, 0):
        shard_two(m, "amb", .75, .36)


def dna_vial(m, lit):
    m.cyl("gun", 1.25, 1.2, .5, 8, .08)
    jar(m, .95, 2.4, .5, glow=lit)
    with m.moving("spin", 0, .6, 0):
        n, h = 18, 2.2
        for k in (0, math.pi):
            m.tube(lit, [(math.cos(i / n * TAU * 1.2 + k) * .5, i / n * h, math.sin(i / n * TAU * 1.2 + k) * .5) for i in range(n + 1)], .07, 6)
        for i in range(1, n, 2):
            a = i / n * TAU * 1.2
            m.rod("met", (math.cos(a) * .5, i / n * h, math.sin(a) * .5), (-math.cos(a) * .5, i / n * h, -math.sin(a) * .5), .03, 4)


def fragment_dna_common(m):
    dna_vial(m, "grn")


def fragment_dna_rare(m):
    dna_vial(m, "cy")
    halo_ring(m, "gold", 1.7, .5)


def fragment_dna_epic(m):
    dna_vial(m, "vio")
    halo_ring(m, "vio", 1.7, 1.7, .3)
    for i in m.around(4, 1.25, X90 / 2):
        with m.at(0, 0, 0, .3):
            shard(m, "vio", .9, .16)


def fragment_wreck_hull(m):
    with m.at(0, .55, 0, .5, .35, .3):
        m.prism("blk", [(-1.8, -1.2), (-.4, -1.45), (1.5, -1.1), (1.8, .2), (1.0, 1.3), (-.6, 1.1), (-1.6, .7)], .4, .08)
        m.clad([V((-1.5, .4, 1.0)), V((1.2, .4, 1.0)), V((1.5, .4, -1.0)), V((-1.5, .4, -1.1))], "gun", .75, .1, .05, .85, ("met", .2), tech=.3)
        for i in range(5):
            m.tube("blk", [(1.5, .2, -.6 + i * .3), (2.0, .3 + i * .05, -.7 + i * .35), (2.3, .1, -.6 + i * .4)], .04, 5, 4)
        with m.at(.3, .44, .2):
            m.box("hot", .6, .06, .08, 0)
    for i, (x, z) in enumerate(((-1.6, 1.3), (1.5, 1.5), (-.3, 1.8))):
        with m.at(x, 0, z, .2, i):
            m.prism("gun", [(-.3, -.2), (.25, -.25), (.2, .3)], .14, .03)


def fragment_wreck_reactor(m):
    with m.at(0, 0, 0, 0, .3, .07):
        m.ngon("dark", 8, 1.6, 2.6, .16, .92)
        for i in m.around(8, 1.45, TAU / 16):
            m.beam("gun", (0, 0, .1), (0, 2.6, .0), .34, .24)
        for i in m.around(8, 1.5):
            with m.at(0, .5):
                m.box("lava", .7, 1.6, .1, 0)
            if i % 2:
                with m.at(0, .9, .06):
                    m.box("rust", .8, .5, .12, .03)
        with m.at(0, 2.6):
            m.cyl("rust", 1.2, .8, .35, 8, .06)
            m.torus("hot", .9, .07, 24, 4)
    for a in (.3, 2, 4.4):
        with m.at(math.cos(a) * 1.7, 0, math.sin(a) * 1.7):
            m.ball("lava", .24, 10, 0, 1, .5)


def data_core(m, lit, n=6):
    with m.at(0, 1.9, 0, X90 - .15):
        with m.at(0, -.7):
            m.ngon("dark", 8, 1.75, 1.3, .16, .95)
            for i in m.around(8, 1.62, TAU / 16):
                m.box("gun", .8, 1.36, .3, .06)
            with m.at(0, 1.3):
                m.ngon("gun", n, 1.25, .16, .04)
                with m.at(0, .1):
                    m.ngon(lit, n, 1.05, .1, .02)
                with m.at(0, .22):
                    m.torus("met", .5, .04, n, 4)
                    for i in m.around(n, 0):
                        m.rod("met", (0, 0, .5), (0, 0, 1.0), .03, 4)
    halo_ring(m, lit, 2.3, 1.7, .25)
    m.armor(2.0, .4, 1.4, size=.5, b=.05, ph=.03)


def research_data_energy(m):
    data_core(m, "amb")


def research_data_mining(m):
    data_core(m, "cy", 8)


def research_data_weapons(m):
    data_core(m, "red")


def fragment_alien(m):
    with m.at(0, 1.9):
        m.lathe("hide", [(0, -1.7), (.7, -1.5), (1.15, -.7), (1.1, .1), (.75, 1.0), (0, 1.8)], 9, thr=70)
        with m.at(0, .1, .92, X90 - .15):
            m.ball("grn", .5, 16, 0, 1, .7)
            m.torus("plate", .56, .13, 22, 6)
            with m.at(0, .33):
                m.box("blk", .12, .06, .62, .02)
        for i in range(16):
            a, y = i * 2.4, -1.2 + i * .15
            r = 1.12 * math.sqrt(max(.05, 1 - ((y + .3) / 1.9) ** 2))
            with m.at(math.cos(a) * r, y, math.sin(a) * r, 0, -a, -1.1):
                m.lathe("plate2" if i % 3 else "grn", [(0, -.05), (.2, 0), (0, .42)], 5, thr=10)
    for i in m.around(5, 1.5, .5):
        m.tube("horn", [(0, 0, .1), (0, .9, .45), (0, 2.1, .3), (0, 3.0, -.35)], lambda u: .2 * (1 - u) + .015, 7, 5)


def fragment_artifact_alpha(m):
    base(m, "amb", 1.9)
    m.lathe("dark", [(1.3, .6), (1.0, 1.3), (0, 1.3)], 10)
    for i in m.around(5, 1.05, .2, .7):
        m.beam("gold", (0, 0, .25), (0, .75, -.1), .22)
    with m.moving("bob", 0, 2.6, 0):
        with m.at(0, -1.2, 0, 0, .4, .1):
            m.poly("amb", [(-.6, 0, -.4), (.6, 0, -.4), (.7, 0, .4), (-.5, 0, .5), (-.8, 1.5, -.3), (.5, 2.2, -.35), (.7, 1.9, .3), (-.6, 1.4, .45)], [(0, 1, 2, 3), (7, 6, 5, 4), (4, 5, 1, 0), (5, 6, 2, 1), (6, 7, 3, 2), (7, 4, 0, 3)], .1)
        with m.at(-.05, -.25, .52, X90):
            m.torus("wht", .26, .05, 20, 5)
            m.tube("wht", [(.2, 0, -.15), (.34, 0, .1), (.45, 0, .28)], .05, 5, 3)
            m.tube("wht", [(.2, 0, .15), (.34, 0, -.1), (.45, 0, -.28)], .05, 5, 3)


# ---------- Abzeichen ----------
def badge(m, rim, lit, motif):
    with m.at(0, 2.1, 0, X90):
        with m.at(0, -.16):
            m.ngon(rim, 6, 1.9, .32, .08, 1, .5)
            with m.at(0, .26):
                m.ngon("blk", 6, 1.55, .1, .03)
        for i in range(6):
            a, b = i / 6 * TAU + TAU / 12, (i + 1) / 6 * TAU + TAU / 12
            m.beam(lit, (math.cos(a) * 1.5, .22, math.sin(a) * 1.5), (math.cos(b) * 1.5, .22, math.sin(b) * 1.5), .07, .07, 0)
            with m.at(math.cos(a) * 1.8, -.2, math.sin(a) * 1.8, 0, -a):
                m.box("met", .4, .42, .5, .06)
    with m.moving("bob", 0, 2.1, .35):
        motif(m, lit)
    m.armor(1.7, .4, .9, mat=rim, size=.5, b=.05, ph=.03)
    m.beam("blk", (0, .3, -.1), (0, 1.0, -.1), .5, .3)


def tower_m(m, lit):
    for x, h in ((0, 1.9), (-.42, 1.2), (.42, 1.2), (-.78, .7), (.78, .7)):
        with m.at(x, -.95, 0):
            m.box(lit if x == 0 else "met", .3, h, .2, .03, .5)


def star_m(m, lit):
    p = [(math.cos(i / 10 * TAU + X90) * (.8 if i % 2 == 0 else .34), -math.sin(i / 10 * TAU + X90) * (.8 if i % 2 == 0 else .34)) for i in range(10)]
    with m.at(0, .1, 0, X90):
        m.prism(lit, p, .16, .03)
    for s in m.sides():
        for i in range(3):
            m.beam("met", (.35, -.35 - i * .2, 0), (1.15 - i * .15, .15 - i * .28, 0), .12, .08)


def galaxy_m(m, lit):
    m.ball("wht", .26, 12)
    with m.at(rx=.5, rz=.25):
        for k in range(3):
            m.tube(lit, [(math.cos(k / 3 * TAU + t * .55) * (.25 + t * .2), 0, math.sin(k / 3 * TAU + t * .55) * (.25 + t * .2)) for t in range(6)], lambda u: .09 * (1 - u) + .02, 5, 4)
    with m.at(0, -1.3, 0):
        m.prism("wht", [(-.09, -.03), (.09, -.03), (.09, .03), (-.09, .03)], 2.6, 0, .2)


def rocket_m(m, lit):
    with m.at(0, -.8):
        m.lathe("met", [(0, 0), (.24, .05), (.32, .7), (.2, 1.4), (0, 1.8)], 12, thr=60)
        for s in m.sides():
            m.fin("gold", [(.26, .1, 0), (.28, .7, 0)], [(.7, -.2, 0), (.6, .1, 0)], .08)
        with m.at(0, -.35):
            shard(m, lit, .4, .16)


def atom_m(m, lit):
    m.ball(lit, .24, 12)
    for t in (0, 1.05, 2.1):
        with m.at(rz=t):
            m.torus("met", .9, .04, 32, 5, sy=1)
            with m.at(.9):
                m.ball(lit, .1, 8)


def bug_m(m, lit):
    with m.at(0, 0, 0, 0, 0, .6):
        m.ball("dark", .5, 14, sy=1.3)
        with m.at(0, .75):
            m.ball("gun", .28, 12)
        for s in m.sides():
            for y in (-.4, 0, .4):
                m.tube("met", [(.3, y, 0), (.8, y + .15, .1), (1.05, y - .2, 0)], .05, 5, 3)
        with m.at(0, 0, .45):
            m.box(lit, .08, .9, .1, 0)
    with m.at(rx=X90):
        m.torus(lit, 1.1, .05, 36, 5)


def badge_architect(m):
    badge(m, "gun", "cy", tower_m)


def badge_builder(m):
    badge(m, "tan", "amb", tower_m)


def badge_commander(m):
    badge(m, "gun", "cy", star_m)


def badge_legend(m):
    badge(m, "gold", "amb", star_m)


def badge_galaxy(m):
    badge(m, "hull", "cy", galaxy_m)


def badge_galactic_legend(m):
    badge(m, "gold", "mag", galaxy_m)
    with m.at(0, 4.0, 0):
        for x in (-.7, -.35, 0, .35, .7):
            with m.at(x, 0, 0):
                m.prism("gold", [(-.17, -.08), (.17, -.08), (.17, .08), (-.17, .08)], .8 - abs(x) * .4, .02, .1)


def badge_founder(m):
    badge(m, "gold", "amb", rocket_m)


def badge_scientist(m):
    badge(m, "gun", "vio", atom_m)


def badge_bughunter(m):
    badge(m, "dark", "grn", bug_m)


# ---------- Kommandanten ----------
def cape(m, mat, w0=.75, w1=1.35, top=3.95, low=.25, z0=-.62, z1=-1.15):
    n, k = 7, 6
    P = [[V(((i / (n - 1) * 2 - 1) * (w0 + (w1 - w0) * j / k), top + (low - top) * j / k, z0 + (z1 - z0) * j / k + math.cos(i * 2.1 + j * .3) * .1 * j / k + abs(i / (n - 1) * 2 - 1) * .25)) for i in range(n)] for j in range(k + 1)]
    v = [p for r in P for p in r]
    f = [(j * n + i, (j + 1) * n + i, (j + 1) * n + i + 1, j * n + i + 1) for j in range(k) for i in range(n - 1)]
    m.emit(mat, v, f, thr=70)
    m.emit(mat, [p + V((0, 0, -.05)) for p in v], [q[::-1] for q in f], thr=70)


def robe(m, mat, lit):
    m.lathe(mat, [(1.0, .05), (.8, 1.2), (.56, 2.4), (.5, 2.75)], 14, thr=50)
    for i in range(3):
        with m.at((i - 1) * .3, .2, .82, -.18):
            m.box(lit, .06, 2.2, .05, 0)


def vanguard(m):
    soldier(m, "cy", "hull", 1.2)
    hands(m, (-.55, 2.75, .9), (.5, 2.95, 1.3), 1.2, "hull")
    with m.at(-.5, 2.9, .85, -.05, .4):
        rifle(m, "cy", 1.35)
    cape(m, "red")


def forge_lord(m):
    soldier(m, "hot", "rust", 1.35)
    hands(m, (-1.3, 2.7, .7), (1.3, 2.6, .7), 1.35, "rust")
    m.rod("met", (-1.3, .3, .8), (-1.3, 4.3, .6), .09, 8)  # Hammer
    with m.at(-1.3, 4.1, .6):
        m.armor(.8, .7, 1.5, mat="gun", size=.4, b=.06, ph=.03, lit="hot", p=.4)
        for z in (-.77, .77):
            with m.at(0, .12, z):
                m.box("hot", .46, .46, .06, 0)
    for s in m.sides():
        with m.at(.7, 3.7, -.8, -.25):
            m.cyl("dark", .2, .24, 1.1, 10)
            with m.at(0, 1.1):
                m.cyl("lava", .15, .15, .05, 10, 0)


def archivist(m):
    soldier(m, "cy", "dark", .95, helmet=False, skirt=False)
    robe(m, "blk", "cy")
    with m.at(0, 4.15, -.02):  # Kapuze
        m.lathe("blk", [(.42, -.2), (.5, .3), (.34, .75), (0, .95)], 14, math.radians(290), 60, math.radians(125))
        with m.at(0, .22, .12):
            m.ball("dark", .3, 12, sy=1.2)
        for x in (-.11, .11):
            with m.at(x, .26, .4):
                m.box("cy", .1, .05, .04, 0)
    hands(m, (-.75, 2.9, 1.0), (.75, 2.9, 1.0), .95, "blk")
    with m.moving("bob", 0, 3.0, 1.3):  # schwebender Foliant
        for s in m.sides():
            with m.at(.36, 0, 0, .5, 0, .2):
                m.box("cy", .66, .05, .85, .01)
                with m.at(0, -.06):
                    m.box("gold", .74, .05, .95, .02)
    with m.moving("spin", 0, 3.4, 0):
        for i in m.around(4, 1.6):
            with m.at(0, (i % 2) * .5, 0):
                m.box("cy", .5, .6, .03, 0)
    cape(m, "blk", .6, 1.1)


def void_admiral(m):
    soldier(m, "vio", "gun", 1.0, helmet=False)
    with m.at(0, 4.15):
        m.ball("tan", .3, 14, sy=1.15)
        m.ball("blk", .33, 14, -.1, 1, 1.15)
        with m.at(0, .3):
            m.cyl("dark", .4, .46, .2, 18, .03)
            with m.at(0, .04, .36, .2):
                m.box("blk", .56, .05, .3, .02)
            with m.at(0, .06, .42):
                m.box("gold", .16, .14, .04, .02)
        for x in (-.1, .1):
            with m.at(x, .0, .27):
                m.box("vio", .08, .05, .05, 0)
    hands(m, (-.85, 2.4, .5), (.7, 3.2, 1.0))
    m.rod("vio", (-.85, 2.45, .5), (-1.15, .7, 1.3), .05, 6)
    with m.moving("spin", .95, 3.7, 1.1):
        world(m, .34, "cryst", "vio")
        m.torus("vio", .52, .025, 28, 4)
    for s in m.sides():
        with m.at(.85, 4.1, 0):
            m.box("gold", .5, .08, .55, .03)
    cape(m, "dark", .7, 1.2)


def envoy(m):
    soldier(m, "grn", "hull", .9, helmet=False, skirt=False)
    robe(m, "hull", "grn")
    with m.at(0, 4.15):
        m.ball("hull", .32, 16, sy=1.2)
        with m.at(0, -.04, .22):
            m.box("grn", .34, .1, .12, .02)
        with m.at(0, .1, -.1, -.4):
            m.torus("gold", .62, .035, 32, 5)
    hands(m, (-1.05, 3.0, .8), (.9, 3.3, .9), .9, "hull")
    m.rod("gold", (-1.05, .1, .85), (-1.05, 4.6, .8), .055, 8)
    with m.at(-1.05, 4.9, .8):
        shard_two(m, "grn", .42, .18)
        with m.at(rx=X90):
            m.torus("gold", .4, .04, 24, 5)
    with m.moving("bob", .95, 3.8, .95):
        shard_two(m, "grn", .2, .12)
    cape(m, "hull", .55, 1.05)


LOOT = {f.__name__: f for f in (basic_container, supply_container, rare_container, epic_container, myth_container, event_container, birthday_container, relic_container, military_cache, research_cache, wreckage_container,
                                timekeeper, genesis_accelerator, build_boost, research_booster, prod_boost, expedition_ticket, credits, season_pass, premium, xp, hyperdrive_protocol, spy, combat_order, dark_matter, energy,
                                ferronit, crytite, fuel_cell, fleet_computer, fleet_hyperdrive_module, fleet_nav_chip, fragment_dna_common, fragment_dna_rare, fragment_dna_epic, fragment_wreck_hull, fragment_wreck_reactor, research_data_energy, research_data_mining, research_data_weapons, fragment_alien, fragment_artifact_alpha,
                                badge_architect, badge_builder, badge_commander, badge_legend, badge_galaxy, badge_galactic_legend, badge_founder, badge_scientist, badge_bughunter,
                                vanguard, forge_lord, archivist, void_admiral, envoy)}


def make(name):
    m = Model(sum(map(ord, name)))
    LOOT[name](m)
    return m
