"""Forschung, Verteidigung, Truppen und Planetenentwicklung als Modelle, nach static/img/research, defense, troops, evo.

Vorderseite zeigt nach +z, Boden bei y = 0, etwa vier Einheiten breit. Bewegte Teile, siehe Gear.tick in static/v2/gear.js:
spin/back drehen um y, bob schwebt, aim schwenkt, roll dreht um z."""

import contextlib
import math

from mathutils import Matrix

from kit import TAU, X90, Model, V, sec


# ---------- Bausteine ----------
def base(m, glow="cy", r=2.1, claws=4):
    """Laborsockel mit Leuchtring und Klammern; Oberkante bei .62"""
    m.ngon("blk", 12, r, .3, .06, .95)
    with m.at(0, .3):
        m.ngon("gun", 12, r * .9, .32, .06, .88)
        with m.at(0, .33):
            m.torus(glow, r * .72, .045, 32, 4)
            m.cyl("blk", r * .62, r * .58, .06, 24, .02)
    for _ in m.around(claws, r * .9, X90 / 2, .1):
        m.box("gun", .5, .5, .5, .06, .7)
        with m.at(0, .22, .24):
            m.box(glow, .22, .12, .06, 0)


@contextlib.contextmanager
def along(m, a, b):
    """y-Achse von a nach b; liefert die Laenge."""
    a, b = V(a), V(b)
    d, old = b - a, m.m
    m.m = old @ Matrix.Translation(a) @ d.to_track_quat("Y", "Z").to_matrix().to_4x4()
    yield d.length
    m.m = old


def limb(m, a, b, w0, w1, mat="gun", lit=None):
    with along(m, a, b) as n:
        m.armor(w0, n, w0, mat=mat, t=w1 / w0, size=.45, b=.04, ph=.03, lit=lit, p=.12 if lit else 0, tech=.02)


def shard(m, mat, h, r, seg=6):
    m.lathe(mat, [(0, 0), (r, h * .28), (r * .82, h * .66), (0, h)], seg, thr=8)


def cluster(m, mat, n, h, spread, seed=0):
    for i in range(n):
        a, d = i * 2.4 + seed, spread * math.sqrt(i / n)
        k = h * (1.1 - .6 * i / n)
        with m.at(math.cos(a) * d, 0, math.sin(a) * d, math.sin(a) * d * .5, a, -math.cos(a) * d * .5):
            shard(m, mat, k, k * .13)


def arm(m, x, z, tip, glow="cy"):
    """Roboterarm vom Sockelrand zur Spitze."""
    a, t = V((x, .5, z)), V(tip)
    k = a.lerp(t, .42) + V((x * .28, 1.0, z * .28))
    with m.at(*a):
        m.cyl("blk", .3, .26, .3, 12)
    m.beam("gun", a + V((0, .25, 0)), k, .24, .3)
    with m.at(*k):
        m.ball("met", .2, 10)
    m.beam("gun", k, k.lerp(t, .86), .17, .2)
    with m.at(*k.lerp(t, .86)):
        m.ball("met", .12, 8)
    m.rod(glow, k.lerp(t, .86), t, .045)


def jar(m, r, h, y=.66, cap="gun", glow="cy"):
    """Glaszylinder mit Deckel."""
    with m.at(0, y):
        m.cyl("glass", r, r, h, 24, 0)
        for q in (0, h - .02):
            with m.at(0, q):
                m.torus(glow, r * 1.02, .04, 28, 4)
        with m.at(0, h):
            m.cyl("blk", r * 1.08, r * 1.02, .16, 24, .04)
            with m.at(0, .16):
                m.cyl(cap, r * .94, r * .6, .26, 24, .05)
    for _ in m.around(4, r * 1.08, .4, y):
        m.beam("met", (0, 0, 0), (0, h, 0), .07)


def world(m, r, sea="cryst", land="leaf"):
    """Kleiner Planet: Kugel mit aufgesetzten Kontinenten."""
    m.ball(sea, r, 28)
    for i in range(9):
        y, a = 1 - 2 * (i + .5) / 9, i * 2.4
        q = math.sqrt(1 - y * y)
        n = V((math.cos(a) * q, y, math.sin(a) * q))
        s = r * (.3 + .22 * m.r.random())
        x = n.cross(V((.2, 1, .1))).normalized()
        z = n.cross(x)
        pts = []
        for k in range(9):
            w, e = k / 9 * TAU, s * (.65 + .5 * m.r.random())
            pts.append((n * r + x * math.cos(w) * e + z * math.sin(w) * e).normalized() * r * 1.03)
        m.emit(land, [n * r * 1.045] + pts, [(0, 1 + (k + 1) % 9, 1 + k) for k in range(9)], thr=60)


# ---------- Forschung ----------
def torso(m, w, d, h, lit="cy", mat="gun"):
    with m.at(rx=-X90):
        m.body([sec(0, w * .6, d * .74), sec(h * .28, w * .66, d * .8), sec(h * .62, w, d), sec(h * .88, w * .96, d * .9), sec(h, w * .5, d * .6)], mat=mat, size=.55, h=.04, tech=.03)
    with m.at(0, h * .62, d * .5):
        m.ngon("blk", 6, w * .13, .06, .01)
        with m.at(0, 0, .02, X90):
            m.ngon(lit, 6, w * .1, .06, .01)
    for s in m.sides():
        with m.at(w * .55, h * .78, 0, 0, 0, -.35):
            m.ball("gun", w * .27, 12, 0, 1, .85)
            m.torus("blk", w * .27, .05, 14, 4)
            with m.at(0, w * .1, w * .2):
                m.box(lit, w * .16, .05, .06, 0)


def armor_tech(m):
    base(m)
    with m.at(0, .6):
        m.cyl("blk", .3, .18, .7, 12)
        with m.at(0, .55):
            torso(m, 2.0, 1.15, 2.0)
    with m.moving("spin", 0, 1.9, 0):
        for i in m.around(3, 1.95):
            with m.at(0, -.7, 0, .06):
                m.prism("gun", [(-.5, -.05), (.5, -.05), (.5, .05), (-.5, .05)], 1.4, .02)
                m.clad([V((-.46, .04, .06)), V((.46, .04, .06)), V((.46, 1.36, .06)), V((-.46, 1.36, .06))], "met", .5, .03, .03, 1)
                for y in (-.04, 1.4):
                    with m.at(0, y):
                        m.box("cy", 1.0, .05, .12, 0)


def buildtime_tech(m):
    base(m, "cy", 2.2)
    with m.at(0, .66):
        for i, (x, z, w, h) in enumerate(((0, 0, .5, 2.7), (.62, .2, .34, 1.7), (-.58, .3, .36, 1.5), (.2, -.62, .34, 1.9), (-.4, -.5, .3, 1.2), (.75, -.5, .26, 1.0), (-.95, -.1, .24, .9), (.15, .8, .3, .8))):
            with m.at(x, 0, z):
                m.box("cryst", w, h * .6, w, .03)
                with m.at(0, h * .6):
                    m.box("cryst", w * .7, h * .4, w * .7, .03, .4)
                for q in range(int(h * 3)):
                    with m.at(0, .15 + q * .28):
                        m.box("wht" if (q + i) % 3 == 0 else "blk", w * 1.04, .05, w * 1.04, 0)
    with m.moving("spin", 0, .7, 0):  # Kran
        with m.at(1.5, 0, 0):
            m.beam("ylw", (0, 0, 0), (0, 3.3, 0), .14)
            m.beam("ylw", (.5, 3.2, 0), (-1.7, 3.2, 0), .12)
            m.rod("blk", (0, 3.7, 0), (-1.5, 3.25, 0), .02, 4)
            m.rod("blk", (0, 3.7, 0), (.5, 3.25, 0), .02, 4)
            m.beam("ylw", (0, 3.2, 0), (0, 3.75, 0), .08)
            m.rod("blk", (-1.4, 3.2, 0), (-1.4, 2.6, 0), .02, 4)
            with m.at(-1.4, 2.35, 0):
                m.box("cy", .26, .26, .26, .02)
            with m.at(.42, 2.85, 0):
                m.box("blk", .34, .34, .3, .04)


def crystal_tech(m):
    base(m, "cy")
    with m.at(0, .66):
        cluster(m, "cryst", 9, 2.3, .55)
    jar(m, .95, 2.7)
    arm(m, 1.75, .6, (.98, 2.2, .3))
    arm(m, -1.75, .6, (-.98, 1.6, .3))


def drone(m, glow="grn", s=1):
    with m.at(s=s):
        m.ball("gun", .26, 12, sy=.6)
        m.torus(glow, .27, .03, 16, 4)
        for _ in m.around(4, 0, X90 / 2):
            m.beam("blk", (0, 0, .2), (0, .05, .55), .07)
            with m.at(0, .06, .6):
                m.tubeh("gun", .22, .18, .07, 14, .01)
                m.cyl("met", .16, .16, .02, 6, 0)


def drone_tech(m):
    base(m, "grn")
    with m.at(0, .66):
        for y in (.25, .85, 1.45, 2.05):
            with m.at(0, y):
                m.torus("grn", .42 + .12 * math.sin(y * 3), .035, 20, 4)
        m.cyl("grn", .1, .1, 2.5, 8, 0)
    jar(m, .72, 2.5, glow="grn")
    with m.moving("spin", 0, 2.0, 0):
        for i in m.around(4, 1.62):
            with m.at(0, (-.8, .5, -.2, .9)[i], 0, .1, 0, .1):
                drone(m, "grn", 1.05)


def energy_tech(m):
    base(m, "amb")
    with m.at(0, .66):
        m.cyl("amb", .5, .5, 2.4, 20, 0)
        for y in (.0, 2.1):
            with m.at(0, y):
                m.tubeh("gun", .98, .5, .36, 16, .06)
                for _ in m.around(8, .98, y=.1):
                    m.box("blk", .2, .2, .14, .02)
        with m.at(0, 2.46):
            m.cyl("blk", .8, .4, .4, 16, .05)
        for q in (.75, 1.2, 1.65):
            with m.at(0, q):
                m.torus("met", .68, .06, 20, 5)
    for i in m.around(6, 0):
        m.tube("gun", [(0, 2.9, .9), (0, 2.7, 1.5), (0, 1.6, 1.75), (0, .5, 1.7)], .11, 7, 5)
        m.tube("amb", [(0, 2.35, 1.72), (0, 1.8, 1.78)], .125, 7)
    for _ in m.around(6, 1.6, TAU / 12, .5):
        m.box("blk", .4, .34, .4, .05, .8)


def engine_tech(m):
    for x in (-1.2, 1.2):
        with m.at(0, 0, x):
            m.armor(2.6, .7, .5, t=.7, size=.6, lit="cy", p=.2, b=.05, ph=.03)
            for s in m.sides():
                m.beam("gun", (.9, .5, 0), (1.05, 1.5, 0), .28)
    with m.at(0, 1.9, 0, X90):  # Achse liegt auf z, Duese vorn
        m.lathe("gun", [(0, -2.3), (.55, -2.3), (.8, -2), (1.0, -1.5), (1.0, -.9), (1.16, -.8), (1.16, .5), (1.0, .6), (.95, 1.1), (1.2, 1.9), (1.08, 1.9), (.7, 1.2), (0, 1.1)], 24)
        for y, r in ((-1.45, 1.05), (-.75, 1.2), (.45, 1.2), (1.15, 1.02)):
            with m.at(0, y):
                m.torus("met", r, .06, 28, 5)
        m.lathe("cy", [(1.05, 1.86), (.68, 1.25), (0, 1.5)], 20)
        for i in m.around(12, 1.17):
            with m.at(0, -.7, 0):
                m.box("cy" if i % 3 == 0 else "blk", .24, 1.1, .08, .02)
        for _ in m.around(5, 0):
            m.tube("met", [(0, -1.9, .85), (0, -1.6, 1.3), (0, .2, 1.32), (0, .9, 1.05)], .06, 6, 4)
    with m.moving("roll", 0, 1.9, 1.55):
        for _ in range(9):
            with m.at(0, 0, 0, 0, 0, _ / 9 * TAU):
                m.beam("met", (0, .1, 0), (.12, .85, .05), .16, .03, 0)


def fuel_efficiency(m):
    base(m, "amb")
    with m.at(0, .66):
        def cell(r, h):
            m.cyl("amb", r * .78, r * .78, h, 12, 0)
            for y in (0, h * .45, h - .16):
                with m.at(0, y):
                    m.cyl("gun", r, r, .18, 12, .03)
            with m.at(0, h):
                m.cyl("met", r * .5, r * .3, .16, 10, .02)
        cell(.34, 2.3)
        for i in m.around(6, .82):
            cell(.3, 1.9)
        with m.at(0, .5):
            m.tubeh("blk", 1.24, 1.12, .2, 24, .03)
        with m.at(0, 1.55):
            m.tubeh("blk", 1.24, 1.12, .2, 24, .03)
    for i in m.around(3, 1.75, .5):
        m.beam("gun", (0, .4, 0), (0, 2.6, -.1), .22)
        m.beam("gun", (0, 2.3, 0), (0, 2.3, -.55), .16)
        m.tube("amb", [(0, 2.6, -.1), (0, 3.1, -.6), (0, 3.0, -1.4)], .06, 6, 5)


def navigation_tech(m):
    base(m, "cy")
    with m.at(0, .75):
        for r in (.5, 1.0, 1.5):
            m.torus("cy", r, .022, 40, 4)
        for i in m.around(8, 0):
            m.rod("cy", (0, 0, .5), (0, 0, 1.5), .012, 4)
    P = [V((math.cos(i * 2.4) * (.5 + .24 * i), .9 + (i * .37) % .5, math.sin(i * 2.4) * (.5 + .24 * i))) for i in range(6)]
    for i, p in enumerate(P):
        with m.at(*p):
            m.ball("wht" if i % 2 else "cy", .1, 8)
    for a, b in ((0, 3), (1, 4), (2, 5), (0, 5), (3, 4)):
        q = (P[a] + P[b]) / 2 + V((0, 1.1, 0))
        m.tube("cy", [P[a], q, P[b]], .025, 5, 8)
    with m.moving("spin", 0, 2.5, 0):
        for k, t in ((1.05, .5), (.85, 1.3)):
            with m.at(rx=t, rz=t * .6):
                m.torus("gold", k, .05, 36, 6)
        shard_two(m, "cryst", .55, .2)


def shard_two(m, mat, h, r):
    """Kristall um den Mittelpunkt."""
    with m.at(0, -h):
        m.lathe(mat, [(0, 0), (r, h), (0, 2 * h)], 6, thr=8)


def interstellar_expansion(m):
    m.armor(3.4, .55, 1.5, t=.82, size=.7, lit="cy", p=.25, b=.05, ph=.04)
    with m.at(0, 2.2, 0, X90):
        m.torus("gun", 1.75, .24, 40, 8)
        m.torus("blk", 1.75, .3, 12, 5, sy=.6)
        for q in (-.2, .2):
            with m.at(0, q):
                m.torus("cy", 1.52, .035, 40, 4)
        for i in m.around(12, 1.98):
            m.box("met" if i % 2 else "blk", .3, .34, .3, .04)
    for s in m.sides():
        m.beam("gun", (1.5, .4, 0), (1.85, 1.6, 0), .34)
    with m.moving("roll", 0, 2.2, 0):  # Wirbel im Tor
        for i in range(5):
            m.tube("vio" if i % 2 else "cy", [(math.cos(i / 5 * TAU + t * .5) * (1.42 - t * .33), math.sin(i / 5 * TAU + t * .5) * (1.42 - t * .33), -t * .16) for t in range(5)], lambda u: .075 * (1 - u) + .015, 5, 3)
    with m.moving("bob", 0, 2.2, .7):
        m.body([sec(-.5, .3, .22), sec(.1, .36, .28), sec(.7, .1, .08)], size=.3, h=.02, lit="cy", p=.2)
        for s in m.sides():
            m.fin("gun", [(.15, 0, .2), (.15, 0, -.4)], [(.6, -.05, -.3), (.6, -.05, -.5)], .06)


def mining_tech(m):
    base(m, "hot")
    for s in m.sides():
        m.beam("gun", (1.35, .5, -.6), (.95, 3.1, -.6), .32)
    with m.at(0, 3.0, -.4):
        m.box("gun", 2.4, .34, .7, .06)
    with m.at(0, 2.15, -.1, .5):  # Tiegel
        m.lathe("blk", [(0, 0), (.45, 0), (.72, .3), (.8, .9), (.7, .9), (.6, .4), (0, .35)], 18)
        m.lathe("lava", [(.69, .78), (0, .8)], 18)
        m.torus("met", .78, .06, 18, 5)
        with m.at(0, .5):
            m.torus("met", .77, .05, 18, 5)
    m.tube("lava", [(0, 2.85, .62), (0, 2.6, .92), (0, 1.7, 1.0), (0, .95, 1.0)], .09, 7, 4)
    with m.at(0, .62, .95):
        m.box("blk", 1.3, .28, .7, .04)
        with m.at(0, .22):
            m.box("lava", 1.1, .1, .5, 0)
    for x, y, z, ry in ((-1.1, .66, .35, .5), (-1.1, .9, .3, .4), (1.15, .66, .4, -.4), (1.0, .66, -.35, .2), (-.95, .66, -.4, -.2)):
        with m.at(x, y, z, 0, ry):
            m.box("ingot", .72, .22, .32, .03, .82)


def dome(m, r, glow, ribs=8, y=0):
    with m.at(0, y):
        m.ball("glass", r, 28, 0, 1)
        m.torus(glow, r, .05, 40, 4)
        for i in range(ribs // 2):
            with m.at(ry=i / (ribs // 2) * math.pi, rx=0):
                with m.at(rx=-X90):
                    m.torus(glow, r, .025, 28, 4, math.pi)
        for q in (.45, .8):
            with m.at(0, r * q):
                m.torus(glow, r * math.sqrt(1 - q * q), .02, 32, 4)


def shield_tech(m):
    base(m, "grn", 2.3, 6)
    dome(m, 1.75, "grn", 8, .7)
    with m.at(0, .66):
        m.cyl("gun", .5, .3, .5, 12)
        with m.at(0, .5):
            m.cyl("blk", .16, .12, .4, 10)
    with m.moving("spin", 0, 1.75, 0):
        shard_two(m, "grn", .4, .24)
        for r, t in ((.52, .4), (.66, 1.2)):
            with m.at(rx=t):
                m.torus("met", r, .035, 28, 5)


def storage_tech(m):
    base(m, "vio")
    with m.moving("bob", 0, 2.05, 0):
        for x in range(3):
            for y in range(3):
                for z in range(3):
                    if x == y == z == 1:
                        continue
                    with m.at((x - 1) * .74, (y - 1) * .74 - .33, (z - 1) * .74):
                        m.box("gun" if (x + y + z) % 2 else "dark", .66, .66, .66, .06)
        with m.at(0, -1.0):
            m.box("vio", 2.0, 2.0, 2.0, 0)
        for s in (-1, 1):
            for k in range(3):
                with m.at(((k - 1) * .74), 0, s * 1.09):
                    m.box("vio", .3, .08, .04, 0)
    for i in m.around(4, 1.75, X90 / 2):
        m.beam("gun", (0, .5, 0), (0, 1.1, -.1), .24)
        with m.at(0, 1.1, -.1):
            m.ball("vio", .12, 8)


def cannon(m, glow, l=3.0, r=.34):
    """Rohr entlang +z ab dem Drehpunkt."""
    with m.at(0, 0, 0, X90):
        m.lathe("gun", [(0, -.9), (r * 1.5, -.9), (r * 1.7, -.7), (r * 1.7, .3), (r * 1.15, .5), (r, l * .8), (r * 1.3, l * .82), (r * 1.3, l), (r * .7, l), (r * .6, l * .9), (0, l * .88)], 16)
        for q in (.62, .8, .98, 1.16, 1.34):
            with m.at(0, q * l / 3 + .25):
                m.torus(glow if round(q * 100) % 4 == 0 else "met", r * 1.16, .05, 18, 5)
        with m.at(0, l * .9):
            m.cyl(glow, r * .58, r * .58, .04, 14, 0)


def weapon_tech(m):
    base(m, "red")
    with m.at(0, .6):
        m.cyl("blk", .7, .55, .4, 16)
    with m.moving("aim", 0, 1.9, -.3):
        with m.at(0, -.95, 0):
            m.armor(.9, .9, .9, t=.7, size=.5, b=.05, ph=.03)
        with m.at(0, .1, .0, -.12):
            cannon(m, "red", 2.5, .3)
            for s in m.sides():
                with m.at(.55, -.25, -.1):
                    m.armor(.24, .6, 1.3, size=.4, b=.04, ph=.02, lit="red", p=.3)
            with m.at(0, .5, -.2):
                m.box("blk", .24, .18, .9, .03)
                with m.at(0, .06, .46):
                    m.box("red", .14, .08, .04, 0)


# ---------- Verteidigung ----------
def bastion(m, lit, r=2.5, h=1.3):
    m.ngon("blk", 8, r, .3, .06, .97)
    with m.at(0, .3):
        m.ngon("blk", 8, r * .84, h - .3, .08, .72)
        for i in m.around(8, r * .6, TAU / 16):
            with m.at(0, 0, 0, -.0):
                m.armor(r * .52, h - .22, r * .5, t=.66, u=.5, sz=-r * .1, size=.55, lit=lit, p=.25, b=.05, ph=.04)
        for i in m.around(4, r * .86):
            m.armor(.5, h * .62, .7, t=.7, u=.5, sz=-.16, size=.4, b=.04, ph=.03)
            with m.at(0, h * .2, .36, -.35):
                m.box(lit, .2, h * .26, .05, 0)
    with m.at(0, h):
        m.cyl("gun", r * .42, r * .38, .18, 24, .04)
        m.torus(lit, r * .41, .035, 28, 4)


def head(m, w, h, d, lit):
    with m.at(0, -.15):
        m.cyl("blk", w * .42, w * .4, .3, 18, .04)
    with m.at(0, .1):
        m.armor(w, h, d, t=.76, u=.8, size=.6, lit=lit, p=.2, tech=.1, b=.06, ph=.05)


def barrel(m, x, y, z, l, r, lit, tilt=-.12):
    with m.at(x, y, z, tilt):
        with m.at(rx=X90):
            m.cyl("gun", r * 1.5, r * 1.4, l * .34, 12, .03)
            m.cyl("met", r, r * .9, l, 12, .02)
            for q in (.4, .56):
                with m.at(0, l * q):
                    m.torus("blk", r * 1.1, r * .2, 12, 4)
            with m.at(0, l * .86):
                m.tubeh("blk", r * 1.4, r * .7, l * .15, 12, .02)
            with m.at(0, l * .9):
                m.cyl(lit, r * .7, r * .7, .03, 10, 0)


def slug_launcher(m):
    bastion(m, "cy")
    with m.moving("aim", 0, 1.6, 0):
        head(m, 1.5, 1.0, 1.8, "cy")
        with m.at(0, .72, .3, -.14):  # Schienen
            for s in m.sides():
                with m.at(.24, -.16, 1.5):
                    m.box("gun", .18, .36, 3.4, .04)
                for i in range(5):
                    with m.at(.35, -.2, .4 + i * .62):
                        m.box("blk", .12, .46, .26, .03)
            with m.at(0, -.06, 1.5):
                m.box("cy", .14, .1, 3.3, 0)


def sentinel_turret(m):
    bastion(m, "cy")
    with m.moving("aim", 0, 1.6, 0):
        head(m, 1.7, 1.05, 1.9, "cy")
        for x in (-.4, .4):
            barrel(m, x, .72, .6, 2.6, .17, "cy")
        with m.at(0, 1.18, -.2):
            m.box("blk", .5, .26, .6, .05)
            with m.at(0, .06, .3):
                m.box("cy", .34, .1, .04, 0)
        m.rod("met", (.6, 1.1, -.6), (.6, 2.0, -.7), .02, 5)


def plasma_arc(m):
    bastion(m, "vio")
    with m.moving("aim", 0, 1.6, 0):
        head(m, 1.5, .8, 1.5, "vio")
        with m.at(0, 1.05, -.2, X90 - .22):
            m.lathe("gun", [(0, -1.2), (.5, -1.2), (.72, -.9), (.72, .5), (.6, .6), (.6, 1.5), (.45, 1.5), (.4, 1.2), (0, 1.1)], 18)
            for q in (-.6, -.25, .1, .8, 1.1):
                with m.at(0, q):
                    m.torus("vio" if q > .5 or q == -.25 else "met", .74 if q < .5 else .63, .06, 20, 5)
            for _ in m.around(4, 0, X90 / 2):  # Greifer um den Strahl
                m.beam("gun", (0, 1.2, .55), (0, 2.1, .74), .2)
                m.beam("gun", (0, 2.1, .74), (0, 2.6, .4), .15)
            with m.at(0, 1.9):
                m.ball("vio", .26, 12)
            m.cyl("vio", .16, .16, 1.9, 8, 0)


def ion_bastion(m):
    bastion(m, "cy", 2.6, 1.4)
    with m.moving("aim", 0, 1.7, 0):
        head(m, 1.7, .8, 1.6, "cy")
        with m.at(0, 1.2, -.3, X90 - .2):
            m.lathe("gun", [(0, -1.3), (.55, -1.3), (.85, -1), (.85, .6), (.7, .7), (.7, 1.2), (1.2, 2.0), (1.24, 2.3), (1.1, 2.3), (1.05, 2.05), (.55, 1.3), (0, 1.25)], 22)
            for q, r in ((-.8, .88), (-.3, .88), (.3, .88), (.95, .73), (2.28, 1.2)):
                with m.at(0, q):
                    m.torus("cy" if q in (-.3, 2.28) else "met", r, .06, 26, 5)
            with m.at(0, 1.75):
                m.ball("cy", .4, 14)
            for i in m.around(6, .86):
                with m.at(0, -.75):
                    m.box("blk", .28, 1.2, .16, .03)


def flak_array(m):
    bastion(m, "hot", 2.7, 1.1)
    with m.moving("aim", 0, 1.4, 0):
        head(m, 1.7, .95, 1.5, "hot")
        for x in (-.55, -.2, .2, .55):
            barrel(m, x, .8, .3, 2.5, .1, "hot", -.62)
        for s in m.sides():
            with m.at(1.0, .3, -.1):
                m.armor(.35, .8, 1.1, size=.4, lit="hot", p=.3, b=.04, ph=.03)
    for s in m.sides():
        with m.at(1.95, .7, .9):
            m.cyl("blk", .4, .34, .24, 12)
            with m.at(0, .22):
                m.armor(.6, .4, .6, t=.7, size=.35, b=.03, ph=.02)
            for x in (-.12, .12):
                m.rod("met", (x, .45, .1), (x + .05, 1.15, .9), .05, 6)


def pylon(m, glow, h=2.4):
    m.armor(.7, h, .6, t=.5, u=.5, size=.5, lit=glow, p=.3, b=.05, ph=.04)
    with m.at(0, h):
        shard(m, glow, .5, .12)


def pulse_barrier(m):
    bastion(m, "grn", 2.4, .8)
    for _ in m.around(4, 1.9, X90 / 2, .2):
        pylon(m, "grn", 1.7)
    with m.at(0, 2.05, 0, X90):
        m.torus("gun", 1.0, .2, 28, 8)
        for i in m.around(8, 1.18):
            m.box("blk", .3, .2, .2, .03)
    for s in m.sides():
        m.beam("gun", (.7, .9, 0), (.95, 1.6, 0), .3)
    with m.moving("roll", 0, 2.05, 0):
        m.ball("grn", .42, 14)
        for i in range(3):
            with m.at(rx=X90, rz=0):
                with m.at(ry=i / 3 * TAU):
                    m.torus("grn", .68, .04, 12, 4, TAU / 5)
    dome(m, 2.75, "grn", 6, .25)


def orbital_shield(m):
    bastion(m, "cy", 2.5, .8)
    for _ in m.around(4, 1.85, X90 / 2, .2):
        pylon(m, "cy", 2.0)
    with m.at(0, .8):
        for i in m.around(3, .3):
            m.armor(.7, 3.2, .6, t=.34, u=.4, sz=-.2, size=.6, lit="cy", p=.4, b=.05, ph=.04)
        m.cyl("cy", .16, .06, 4.3, 8, 0)
    with m.moving("spin", 0, 3.6, 0):
        for r, y in ((.95, 0), (.7, .45)):
            with m.at(0, y):
                m.torus("met", r, .05, 32, 5)
                for i in m.around(4, r):
                    m.box("cy", .2, .1, .1, 0)
    dome(m, 2.8, "cy", 8, .25)


# ---------- Truppen und Kommandanten ----------
def soldier(m, lit="cy", mat="gun", bulk=1.0, aim=0.0, helmet=True, coat=None, skirt=True):
    """Gepanzerte Gestalt, 5.4 hoch. Haende liegen bei hand[0] (rechts, x < 0) und hand[1]."""
    b = bulk
    for s in m.sides():
        with m.at(.42 * b, 0, .12, 0, .16):
            m.armor(.5 * b, .3, .95, t=.85, u=.8, size=.4, b=.05, ph=.03)
        limb(m, (.42 * b, .28, 0), (.4 * b, 1.3, .06), .42 * b, .48 * b, mat)
        with m.at(.4 * b, 1.3, .24, .1):
            m.box(mat, .36 * b, .4, .16, .05, .8)
            with m.at(0, .16, .09):
                m.box(lit, .16, .06, .02, 0)
        limb(m, (.4 * b, 1.38, .04), (.3 * b, 2.35, 0), .46 * b, .56 * b, mat)
    with m.at(0, 2.2):
        m.box("blk", 1.05 * b, .36, .66 * b, .06)
        if skirt:
            for x in (-.34, 0, .34):
                with m.at(x * b, -.12, .36 * b):
                    m.box(mat, .26, .4, .1, .03)
        with m.at(0, .12, .4 * b):
            m.box(lit, .2, .1, .04, 0)
    with m.at(0, 2.5):
        torso(m, 1.5 * b, .92 * b, 1.55, lit, mat)
        with m.at(0, .2, -.55 * b):  # Rueckentornister
            m.armor(.95 * b, 1.1, .42, size=.45, b=.05, ph=.03, lit=lit, p=.2)
    with m.at(0, 4.02):
        m.cyl("blk", .2, .2, .22, 10)
        if helmet:
            with m.at(0, .16, .04, -X90):
                m.body([sec(0, .44, .5), sec(.2, .58, .66), sec(.48, .58, .66), sec(.68, .36, .42)], mat=mat, size=.35, h=.025, tech=0)
            with m.at(0, .42, .33, -.08):
                m.box("blk", .5, .22, .12, .03)
                with m.at(0, .05, .05):
                    m.box(lit, .42, .1, .04, .01)
            for s in m.sides():
                with m.at(.3, .3, .0):
                    m.box("blk", .1, .26, .24, .03)
    return b


def hands(m, r, l, bulk=1.0, mat="gun"):
    """Arme von den Schultern zu den Haenden r und l."""
    for s, h in ((-1, r), (1, l)):
        a, h = V((s * .86 * bulk, 3.62, 0)), V(h)
        k = a.lerp(h, .5) + V((s * .22, -.28, -.18))
        limb(m, a, k, .36 * bulk, .32 * bulk, mat)
        with m.at(*k):
            m.ball("blk", .19 * bulk, 8)
        limb(m, k, h, .34 * bulk, .28 * bulk, mat)
        with m.at(*h):
            m.ball("blk", .17 * bulk, 8)


def rifle(m, lit="cy", s=1):
    """Gewehr entlang +z."""
    with m.at(s=s):
        with m.at(0, -.12, 0):
            m.box("gun", .2, .3, 1.3, .04)
        with m.at(0, .12, .1):
            m.box("blk", .12, .14, .7, .03)
        with m.at(0, -.02, .9):
            m.box("blk", .14, .16, .9, .03)
        m.rod("met", (0, .06, 1.2), (0, .06, 1.8), .05, 8)
        with m.at(0, -.46, -.05, .15):
            m.box("blk", .14, .4, .26, .03)
        with m.at(0, -.2, -.85):
            m.box("gun", .16, .36, .6, .05, 1, .7)
        for x in (-.11, .11):
            with m.at(x, 0, .5):
                m.box(lit, .02, .07, 1.1, 0)


def tower_shield(m, lit="cy", w=1.7, h=3.4):
    """Gewoelbter Schild, Mitte unten im Ursprung, Aussenseite +z."""
    for i, (x, a) in enumerate(((-w * .36, -.35), (0, 0), (w * .36, .35))):
        with m.at(x, 0, -abs(a) * .4, 0, a):
            m.armor(w * .4, h, .16, size=.7, b=.04, ph=.04, fill=1)
            with m.at(0, h * .72, .12):
                if i == 1:
                    m.box("glass", w * .3, h * .16, .06, .02)
                    with m.at(0, -.08):
                        m.box(lit, w * .32, .05, .07, 0)
            with m.at(0, h * .1, .1):
                m.box(lit, w * .04 if i == 1 else .05, h * (.3 if i == 1 else .75), .05, 0)


def militia(m):
    soldier(m, "cy")
    hands(m, (-.42, 2.95, .75), (.42, 3.05, 1.15))
    with m.at(-.36, 3.05, .75, -.06, .42):
        rifle(m, "cy", 1.15)


def breach_team(m):
    soldier(m, "cy", "dark", 1.12)
    hands(m, (-.75, 2.7, 1.0), (.95, 2.9, .75), 1.12, "dark")
    with m.at(1.15, .35, .95, 0, .25):
        tower_shield(m, "hot", 1.7, 3.7)
    with m.at(-.75, 2.75, 1.0, .15, .1):  # Schneidbrenner
        rifle(m, "hot", .95)
        with m.at(0, .06, 1.75, X90):
            m.lathe("hot", [(0, 0), (.07, .1), (.05, .6), (0, 1.0)], 8)
    m.tube("hot", [(-.75, 2.6, .5), (-1.3, 2.0, .1), (-1.0, 2.4, -.6), (-.3, 3.0, -.7)], .06, 6, 5)


def vault_guard(m):
    soldier(m, "cy", "gun", 1.2)
    hands(m, (-1.35, 2.75, .45), (1.0, 2.8, .7), 1.2)
    with m.at(1.15, 0, .9, 0, .2):
        tower_shield(m, "cy", 2.0, 4.2)
        with m.at(0, 2.1, .16, X90):
            m.torus("cy", .36, .05, 24, 5)
            m.cyl("gun", .28, .2, .1, 16, .02)
    m.rod("met", (-1.35, .1, .5), (-1.35, 4.9, .5), .07, 8)  # Energiespeer
    for a in (0, X90):
        with m.at(-1.35, 4.7, .5, 0, a):
            m.prism("cy", [(-.2, -.03), (.2, -.03), (.2, .03), (-.2, .03)], 1.2, 0, .05)
    with m.at(-1.35, 4.6, .5):
        m.cyl("gun", .16, .2, .3, 10)


# ---------- Planetenentwicklung ----------
def planet_dna(m):
    base(m, "grn")
    with m.at(0, .7):
        m.torus("cy", 1.05, .04, 32, 4)
    with m.moving("spin", 0, .8, 0):
        n, h = 26, 3.1
        for k, mat in ((0, "grn"), (math.pi, "cy")):
            m.tube(mat, [(math.cos(i / n * TAU * 1.5 + k) * .72, i / n * h, math.sin(i / n * TAU * 1.5 + k) * .72) for i in range(n + 1)], .085, 7)
        for i in range(1, n, 2):
            a = i / n * TAU * 1.5
            p, q = V((math.cos(a) * .7, i / n * h, math.sin(a) * .7)), V((-math.cos(a) * .7, i / n * h, -math.sin(a) * .7))
            m.rod("met", p, q, .035, 5)
            for e in (p, q):
                with m.at(*e):
                    m.ball("wht", .11, 7)
    with m.at(0, 3.95):
        m.cyl("gun", .9, .7, .2, 20, .04)
    for _ in m.around(3, 1.5, .3):
        m.tube("gun", [(0, .4, 0), (0, 2.2, .25), (0, 4.0, -.6)], .1, 6, 5)


def planet_level(m):
    base(m, "cy")
    with m.moving("spin", 0, 2.3, 0):
        world(m, 1.05)
    for i, (r, y) in enumerate(((1.2, 1.35), (1.6, 2.3), (1.25, 3.3))):
        with m.moving("back" if i % 2 else "ring", 0, y, 0) if i < 2 else m.at(0, y):
            m.torus("cy", r, .04, 44, 4)
            for _ in m.around(4, r):
                m.box("met", .3, .1, .16, .02)
    for _ in m.around(3, 1.85, .5):
        with m.at(0, .4):
            pylon(m, "cy", 1.5)


def traits(m):
    base(m, "wht")
    with m.moving("spin", 0, 2.2, 0):
        m.ball("grn", .5, 16)
        m.ball("gun", .8, 18, -.35, .35)
        for i in range(10):
            a, y = i * 2.4, (i / 9 - .5) * 1.9
            mat = ("grn", "red", "cryst")[i % 3]
            with m.at(math.cos(a) * 1.35, y, math.sin(a) * 1.35, .4, a, .5):
                shard_two(m, mat, .38 + .16 * (i % 2), .15)
    for i in m.around(3, 1.6, .5, .6):
        cluster(m, ("grn", "red", "cryst")[i], 4, .8, .22)


def specialization(m):
    base(m, "gold", 1.5, 3)
    for i, (mat, f) in enumerate((("amb", 0), ("cy", 1), ("red", 2))):
        a = i / 3 * TAU + X90
        with m.at(math.cos(a) * 1.25, .3, math.sin(a) * 1.25):
            m.ngon("blk", 6, .8, .4, .05, .9)
            with m.at(0, .42):
                m.torus(mat, .55, .05, 24, 4)
                if f == 0:  # Industrie: Zahnrad
                    m.cyl("gold", .36, .36, .3, 16, .03)
                    for _ in m.around(8, .4, y=.02):
                        m.box("gold", .14, .26, .16, .02)
                elif f == 1:  # Wissenschaft
                    shard(m, "cryst", 1.0, .24)
                else:  # Militaer
                    m.prism("red", [(-.2, -.04), (.2, -.04), (.2, .04), (-.2, .04)], 1.1, 0, .1)
                    with m.at(0, .22):
                        m.box("met", .6, .1, .14, .02)
    m.cyl("gold", .1, .1, 2.2, 8, 0)
    with m.moving("spin", 0, 2.9, 0):
        world(m, .75)
        for t in (.4, -.4):
            with m.at(rz=t):
                m.torus("gold", 1.05, .05, 36, 5)


def policies(m):
    m.cyl("blk", 1.9, 1.7, .4, 32, .06)
    with m.at(0, .4):
        m.cyl("gun", 1.5, 1.6, .2, 32, .04)
        with m.at(0, .2):
            m.ball("cryst", 1.1, 24, 0, 1, .25)
            m.torus("cy", 1.35, .04, 40, 4)
    P = [V((0, 3.6, 0))] + [V((math.cos(i / 6 * TAU) * 1.35, 2.3 + (i % 2) * .5, math.sin(i / 6 * TAU) * 1.35)) for i in range(6)]
    with m.moving("spin", 0, 0, 0):
        for i, p in enumerate(P):
            with m.at(*p, X90):
                r = .5 if i == 0 else .3
                m.ngon("gold", 6, r, .14, .03)
                with m.at(0, .1):
                    m.ngon("amb" if i == 0 else "cy", 6, r * .62, .08, .01)
                with m.at(0, -.04):
                    m.ngon("amb" if i == 0 else "cy", 6, r * .62, .06, .01)
        for i in range(1, 7):
            m.rod("amb", P[0], P[i], .022, 5)
            m.rod("cy", P[i], P[i % 6 + 1], .018, 5)
            m.rod("cy", P[i], P[i] * .5 + V((0, -.5, 0)), .014, 4)


def saucer(m, r, lit="vio"):
    m.lathe("gun", [(0, -.42 * r), (.3 * r, -.36 * r), (r, -.04 * r), (r, .05 * r), (.55 * r, .16 * r), (0, .2 * r)], 24)
    m.torus(lit, r * 1.0, r * .035, 28, 4)
    with m.at(0, .14 * r):
        m.ball("glass", r * .5, 18, 0, 1)
        with m.at(0, .02):
            m.cyl(lit, r * .14, r * .06, r * .34, 8, 0)
    with m.at(0, -.44 * r):
        m.cyl(lit, r * .12, r * .16, .1 * r, 10, 0)


def planet_research(m):
    base(m, "vio")
    m.cyl("vio", .13, .13, 3.0, 8, 0)
    with m.moving("bob", 0, 3.1, 0):
        saucer(m, 1.6)
        for i in m.around(6, 1.2, y=.1):
            with m.at(0, 0, 0):
                m.box("blk", .24, .22, .3, .03)
    with m.moving("spin", 0, 1.8, 0):
        for i in m.around(3, 1.6):
            with m.at(0, (i - 1) * .4, 0):
                saucer(m, .5, "cy")
    for _ in m.around(4, 1.7, .3, .4):
        pylon(m, "vio", 1.0)


def ascension(m):
    m.ngon("blk", 12, 2.3, .4, .07, .92)
    for s in m.sides():
        with m.at(1.75, .4, 0):
            m.armor(.7, 2.6, .8, mat="gold", t=.5, sx=.25, size=.6, b=.05, ph=.04, lit="vio", p=.3)
    with m.at(0, 2.7, 0, X90):
        m.torus("gold", 1.95, .2, 48, 8)
        m.torus("vio", 1.7, .04, 48, 4)
        for i in m.around(16, 2.12):
            m.box("gold", .16, .2, .34, .03, .6)
    with m.moving("spin", 0, 2.7, 0):
        world(m, .95, "vio", "gold")
        for t in (.3, 1.2):
            with m.at(rz=t):
                m.torus("wht", 1.3, .03, 40, 4)
    m.cyl("wht", .07, .07, 5.0, 8, 0)
    for i, (r, h) in enumerate(((1.4, .55), (1.0, .7), (.6, .85))):
        m.cyl("gun", r, r, h, 24, .04)


def industry_t2_mining_path(m):
    base(m, "hot", 2.2)
    for i in m.around(3, 1.35, .3):
        m.beam("ylw", (0, .4, .2), (0, 3.4, -.85), .24)
        m.beam("met", (0, 1.7, -.22), (.9, 1.0, -.5), .1)
    with m.at(0, 3.3):
        m.ngon("gun", 6, .85, .5, .07)
        with m.at(0, .5):
            m.cyl("blk", .5, .35, .4, 12)
        m.torus("hot", .86, .05, 24, 4)
    with m.moving("spin", 0, 0, 0):
        with m.at(0, 1.2):
            m.cyl("met", .2, .2, 2.2, 10, .02)
            for i in range(4):
                with m.at(0, .3 + i * .42, 0, .22, i):
                    m.torus("dark", .3, .07, 14, 5)
        with m.at(0, .62, 0):
            m.lathe("met", [(0, 0), (.42, .5), (.42, .75), (0, .8)], 8, thr=8)
    for a in (.9, 2.6, 4.6):
        with m.at(math.cos(a) * 1.25, .62, math.sin(a) * 1.25):
            cluster(m, "hot", 3, .6, .16, a)


GEAR = {f.__name__: f for f in (armor_tech, buildtime_tech, crystal_tech, drone_tech, energy_tech, engine_tech, fuel_efficiency, navigation_tech, interstellar_expansion, mining_tech, shield_tech, storage_tech, weapon_tech,
                                slug_launcher, sentinel_turret, plasma_arc, ion_bastion, flak_array, pulse_barrier, orbital_shield, militia, breach_team, vault_guard,
                                planet_dna, planet_level, traits, specialization, policies, planet_research, ascension, industry_t2_mining_path)}


def make(name):
    m = Model(sum(map(ord, name)))
    GEAR[name](m)
    return m
