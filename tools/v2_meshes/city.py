"""Alle 19 Gebaeude, nach den Bildern in static/img/buildings. Vorderseite zeigt nach +z.
level(1)/level(2) kommen ab Stufe 5 bzw. 10 dazu; moving(...) sind bewegte Teile (Takt in static/v2/models.js)."""

import math

from kit import TAU, X90, Model, V


# ---------- Bausteine ----------
def pad(m, r, h=.5, n=8, lit=None):
    m.ngon("conc", n, r, h, .12, .96)
    with m.at(0, h - .02):
        m.ngon("blk", n, r * .9, .12, .05)
    if lit:
        for _ in m.around(n, r * .93, y=h * .5):
            m.box(lit, 1.1, .1, .16, 0)


def slab(m, w, d, h=.5):
    m.box("conc", w, h, d, .12)
    x, z = w / 2 - .3, d / 2 - .3
    m.clad([V((-x, h, z)), V((x, h, z)), V((x, h, -z)), V((-x, h, -z))], "conc", 3.2, .03, .04, .96, ("blk", .06))


def roof(m, w, d, n=5):
    """Dachtechnik: Luefter, Kaesten, Rohre."""
    for _ in range(n):
        x, z = m.r.uniform(-w * .36, w * .36), m.r.uniform(-d * .36, d * .36)
        with m.at(x, 0, z):
            k = m.r.random()
            if k < .4:
                m.cyl("blk", .42, .42, .32, 10)
                with m.at(0, .3):
                    m.torus("met", .34, .05, 10, 5)
            elif k < .75:
                m.box("gun", m.r.uniform(.5, 1.3), m.r.uniform(.3, .7), m.r.uniform(.5, 1.1), .05)
            else:
                m.rod("met", (0, 0, 0), (0, m.r.uniform(1, 2.2), 0), .035, 5)


def pylon(m, h, w=1.6, lit="cy", lean=0, d=None):
    """Hoher Panzerpfeiler mit Lichtschlitz."""
    d = d or w * 1.3
    m.armor(w, h, d, t=.55, u=.6, size=1.5, tech=.06, sz=-lean, b=.1)
    F = m.frame([V((-w / 2, 0, d / 2)), V((w / 2, 0, d / 2)), V((w * .275, h, d * .3 - lean)), V((-w * .275, h, d * .3 - lean))])
    m.emit(lit, [F(.43, .12, .14), F(.57, .12, .14), F(.57, .86, .14), F(.43, .86, .14)], [(0, 1, 2, 3)])


def tower(m, r, h, lit="cy", n=8, mat="gun", top=True):
    """Runder Panzerturm mit Fensterbaendern."""
    m.cyl("blk", r, r * .86, h, n * 2, .1)
    for _ in m.around(n):
        a = math.pi / n * .96
        x0, z0, x1, z1 = math.sin(a) * r, math.cos(a) * r, math.sin(a) * r * .86, math.cos(a) * r * .86
        m.clad([V((-x0, .1, z0)), V((x0, .1, z0)), V((x1, h - .1, z1)), V((-x1, h - .1, z1))], mat, 1.5, .1, .06, .92, lit=lit, p=.2, tech=.06)
    if top:
        with m.at(0, h):
            m.cyl("blk", r * 1.02, r * .9, .35, n * 2)
            with m.at(0, .3):
                m.ball(mat, r * .72, n * 2, 0, 1, .5)
                m.rod("met", (0, r * .3, 0), (0, r * .3 + r * 1.4, 0), .05)
                with m.at(0, r * 1.7):
                    m.ball("red" if lit != "red" else "amb", .12, 6)


def tank(m, r, h, mat="gun", band="acc", lit=None):
    m.cyl("blk", r * 1.08, r * 1.04, .4, 20)
    with m.at(0, .35):
        m.lathe(mat, [(0, 0), (r, 0), (r, h), (r * .86, h + r * .28), (r * .45, h + r * .46), (0, h + r * .5)], 24)
        for k in (.12, .5, .88):
            with m.at(0, h * k):
                m.torus("blk" if k != .5 else band, r * 1.01, .07, 24, 5)
        for _ in m.around(6, r * 1.03):
            m.box("blk", .14, h, .1, .02)
        if lit:
            for _ in m.around(3, r * 1.02, .5, h * .2):
                m.box(lit, .22, h * .6, .06, 0)
        with m.at(0, h + r * .46):
            m.cyl("met", .2, .16, .5, 8)
    # Leiter
    for x in (-.14, .14):
        m.rod("met", (x, .2, r * 1.14), (x, h + .5, r * 1.14), .025, 4)
    for i in range(int(h / .45)):
        m.rod("met", (-.14, .4 + i * .45, r * 1.14), (.14, .4 + i * .45, r * 1.14), .02, 4)


def fence(m, pts, lit=None):
    for a, b in zip(pts, pts[1:]):
        a, b = V((a[0], 0, a[1])), V((b[0], 0, b[1]))
        n = max(1, round((b - a).length / 1.6))
        for i in range(n + 1):
            p = a.lerp(b, i / n)
            m.rod("met", p, p + V((0, .8, 0)), .04, 5)
        for y in (.4, .78):
            m.rod("met", a + V((0, y, 0)), b + V((0, y, 0)), .025, 4)
        if lit:
            m.rod(lit, a + V((0, .06, 0)), b + V((0, .06, 0)), .04, 4)


def crate(m, w, h, d, mat, lit=None):
    m.box("blk", w, h, d, .05)
    for a, b, k in ((w, d, 0), (d, w, X90), (w, d, math.pi), (d, w, -X90)):
        with m.at(0, 0, 0, 0, k):
            m.plate(mat, [(-a / 2, .06, b / 2), (a / 2, .06, b / 2), (a / 2, h - .06, b / 2), (-a / 2, h - .06, b / 2)], .06, .05)
            if lit:
                m.emit(lit, [(-a * .3, h * .3, b / 2 + .07), (a * .3, h * .3, b / 2 + .07), (a * .3, h * .7, b / 2 + .07), (-a * .3, h * .7, b / 2 + .07)], [(0, 1, 2, 3)])
    m.plate(mat, [(-w / 2, h, d / 2), (w / 2, h, d / 2), (w / 2, h, -d / 2), (-w / 2, h, -d / 2)], .07, .05)


def rover(m, mat="acc"):
    """Kipplaster."""
    for _ in m.sides():
        for z in (-1.1, 0, 1.1):
            with m.at(.75, .42, z, 0, 0, -X90):
                m.cyl("blk", .42, .42, .34, 12, .08)
                with m.at(0, .3):
                    m.cyl("met", .2, .16, .08, 8)
    with m.at(0, .5):
        m.box("blk", 1.3, .3, 3.2, .06)
        with m.at(0, .25, 1.1):
            m.armor(1.5, .9, .9, mat=mat, t=.8, u=.7, size=.8, b=.05, ph=.04)
            m.emit("wht", [(-.5, .5, .43), (.5, .5, .43), (.45, .72, .37), (-.45, .72, .37)], [(0, 1, 2, 3)])
        with m.at(0, .3, -.5):
            m.box(mat, 1.5, .85, 2.1, .06, 1.15)
            m.box("rust", 1.4, .98, 1.9, .2, .8)


def gate(m, w, h, lit, d=.5):
    """Leuchtendes Tor mit Rahmen."""
    m.box("blk", w + .9, h + .5, d, .08, .92)
    with m.at(0, 0, d / 2 + .02):
        m.emit(lit, [(-w / 2, .1, .01), (w / 2, .1, .01), (w * .43, h, .01), (-w * .43, h, .01)], [(0, 1, 2, 3)])
        for _ in m.sides():
            m.beam("gun", (w / 2 + .12, 0, .05), (w * .43 + .1, h + .1, .05), .3, .35)
        m.beam("gun", (-w * .5, h + .12, .05), (w * .5, h + .12, .05), .3, .35)
        for i in range(1, 4):
            m.beam("blk", (-w * .48, h * i / 4, .03), (w * .48, h * i / 4, .03), .06, .06, 0)


def stairs(m, w, n, st=.22, run=.42):
    for i in range(n):
        with m.at(0, 0, -i * run):
            m.box("conc", w, st * (i + 1), run + .02, .03)


def pipe(m, pts, r=.22, mat="met", n=4):
    m.tube(mat, pts, r, 10, n)
    for p in pts[1:-1]:
        with m.at(*p):
            m.ball("blk", r * 1.35, 8)


def pit(m, r0, r1, depth, steps, mat="soil", lit=None):
    """Terrassierte Grube unter Bodenhoehe."""
    prof = []
    for i in range(steps + 1):
        r, y = r0 + (r1 - r0) * i / steps, -depth * i / steps
        prof += [(r, y), (r - (r0 - r1) / steps * .55, y - .02)]
    prof += [(0, -depth - .05)]
    m.lathe(mat, prof[::-1], 28, thr=20)
    if lit:
        with m.at(0, -depth):
            m.cyl(lit, r1 * .9, r1 * .9, .12, 24, 0)


def spikes(m, mat, n, r, h0, h1, lo=0, w=.5):
    for i in range(n):
        a, d, h = m.r.uniform(0, TAU), math.sqrt(m.r.random()) * r, m.r.uniform(h0, h1)
        with m.at(math.cos(a) * d, lo, math.sin(a) * d, m.r.uniform(-.45, .45), m.r.uniform(0, 3), m.r.uniform(-.45, .45)):
            q = w * m.r.uniform(.6, 1.2)
            m.lathe(mat, [(0, 0), (q * .8, 0), (q, h * .65), (0, h)], 6, thr=5)


# ---------- Gebaeude ----------
def command_center(m):
    pad(m, 11.4, .6, 8, "cy")
    with m.at(0, .6):
        m.ngon("blk", 8, 8.6, 1, .15, .92)
        for i in m.around(8, 8.1):
            m.armor(4.6, 1.4, 1.6, t=.9, size=1.4, lit="cy", p=.3, tech=.12)
        with m.at(0, 0, 9.4):
            stairs(m, 4, 7, .2, .4)
        # Doppelturm mit Lichtportal
        for _ in m.sides():
            with m.at(3.3, .8, 0):
                m.armor(3.4, 14, 6.6, t=.6, u=.62, sx=-.5, size=2, lit="cy", p=.22, tech=.05)
                with m.at(1.4, 0, 1.2):
                    m.armor(2, 9.5, 4, t=.45, u=.6, sx=-.7, size=1.7, lit="cy", p=.15)
                with m.at(2.6, 0, 2.6):
                    m.armor(1.6, 5, 3.4, t=.4, u=.5, sx=-.6, size=1.4)
                with m.at(-.5, 13.9, -.4):
                    m.fin("gun", [(.7, 0, 1.9), (.7, 0, -1.8)], [(.1, 3.4, .2), (.1, 3.4, -1.4)], .5)
        m.box("blk", 4.4, 13.5, 4.6, .1, .8)
        with m.at(0, .8, 2.5):
            m.box("glass", 3.2, 9.6, .3, 0, .86)
            m.box("cy", 2.5, 9, .1, 0, .86)
            for i in range(6):
                with m.at(0, 1.4 + i * 1.45, .12):
                    m.box("blk", 3.2 - i * .06, .14, .3, .02)
            for x in (-.62, .62):
                m.box("blk", .1, 9.4, .2, .02)
                with m.at(x, 0, .15):
                    m.box("blk", .1, 9.3, .14, 0)
        with m.at(0, 13.6):
            m.armor(4.4, 1.4, 5, t=.8, size=1, lit="cy", p=.5, tech=.2)
            with m.at(0, 1.4):
                roof(m, 3.4, 3.6, 6)
                m.rod("met", (0, 0, 0), (0, 6, 0), .09)
                m.rod("met", (.6, 0, -.6), (.6, 3.6, -.6), .05)
                with m.at(0, 6):
                    m.ball("red", .2, 8)
        with m.level(1):
            for _ in m.around(4, 9.4, X90 / 2):
                pylon(m, 6.5, 1.7)
        with m.level(2):
            for _ in m.sides():
                with m.at(7.4, 1, -4):
                    tower(m, 1.7, 9)
        with m.moving("ring", 0, 17.6, 0):
            m.torus("cy", 4.6, .09, 48, 6, TAU * .7)
            m.torus("met", 4.6, .2, 48, 6, TAU * .22, TAU * .74)


def metal_mine(m):
    pit(m, 9.6, 3, 6.4, 5, "rust")
    m.torus("conc", 9.7, .35, 36, 6, sy=.5)
    with m.at(0, -6.3):
        m.cyl("hot", 1.1, .9, .1, 14, 0)
        spikes(m, "rust", 10, 2.6, .5, 1.4, -.2, .7)
    # Foerderturm
    with m.at(-8.4, 0, -6.4):
        slab(m, 5.4, 5.4)
        for x in (-1.7, 1.7):
            for z in (-1.7, 1.7):
                m.beam("gun", (x, .4, z), (x * .6, 13, z * .6), .34)
        for i in range(5):
            y, k = 1.6 + i * 2.4, 1 - (1.6 + i * 2.4) / 32.5
            q, k2 = 1.7 * k, 1.7 * (1 - (4 + i * 2.4) / 32.5)
            for a, b in (((-q, -q), (q, -q)), ((q, -q), (q, q)), ((q, q), (-q, q)), ((-q, q), (-q, -q))):
                m.beam("met", (a[0], y, a[1]), (b[0], y, b[1]), .16)
                if i < 4:
                    m.beam("met", (a[0], y, a[1]), (b[0] / q * k2, y + 2.4, b[1] / q * k2), .1)
        with m.at(0, 13):
            m.armor(3.4, 1.8, 3.4, mat="acc", t=.85, size=1.2, lit="hot", p=.5)
            with m.at(0, 1.8):
                roof(m, 2, 2, 3)
        with m.at(0, .5):
            m.armor(2.6, 3, 2.6, size=1.1, lit="hot", p=.3)
    # Baggerarme am Rand
    for i, (a, st) in enumerate(((.75, 0), (2.45, 0), (-.9, 1), (3.9, 2))):
        with m.level(st), m.at(math.cos(a) * 9.6, .2, math.sin(a) * 9.6, 0, -a - X90):
            m.cyl("blk", 1.5, 1.3, .7, 14)
            with m.moving(f"arm{i}", 0, .7, 0):
                with m.at(0, 0, 0, 0, -a - X90):
                    m.armor(2, 1.5, 2.6, mat="acc", t=.85, size=.9, lit="wht", p=.2, b=.07)
                    m.beam("acc", (0, 1.2, .6), (0, 6, 3), .6, .75)
                    m.beam("acc", (0, 6, 3), (0, 1.4, 6.2), .42, .55)
                    m.rod("met", (.36, 1.5, .4), (.36, 4.4, 2.5), .1)
                    m.rod("met", (-.36, 1.5, .4), (-.36, 4.4, 2.5), .1)
                    for y, z in ((6, 3), (1.4, 6.2)):
                        with m.at(-.45, y, z, 0, 0, -X90):
                            m.cyl("met", .42, .42, .9, 12)
                    with m.at(0, 1.2, 6.3):
                        for w in range(5):
                            with m.at(-.5 + w * .25, -.1, .1, .7):
                                m.box("met", .12, .16, .7, .02)
                        with m.at(0, -1, -.1):
                            m.box("blk", 1.4, 1.1, .9, .1, 1.15)
                        m.ball("hot", .2, 6)
    with m.at(9.2, 0, -6.4, 0, -.5):
        slab(m, 5, 6)
        with m.at(0, .5):
            m.armor(3.8, 3.6, 4.6, t=.9, size=1.4, lit="hot", p=.35, tech=.1)
            with m.at(0, 3.6):
                roof(m, 3, 4, 5)
                with m.at(.9, 0, -1):
                    m.cyl("gun", .5, .4, 4, 12)
                    with m.at(0, 3.6):
                        m.torus("hot", .43, .05, 12, 5)
    with m.at(3.4, 0, 9.9, 0, 1.3):
        rover(m)
    with m.level(1), m.at(-4.4, 0, 10, 0, -1.1):
        rover(m)
    with m.level(1):
        m.beam("blk", (-6.4, .9, -4.4), (-1.6, -5.4, -1.2), .9, .3)
        for i in range(7):
            p = V((-6.4, 1.15, -4.4)).lerp(V((-1.6, -5.15, -1.2)), (i + .5) / 7)
            with m.at(*p):
                m.ball("rust", .34, 6)
    with m.level(2), m.at(8.2, 0, 7.6):
        tank(m, 1.5, 3.6, "acc", "blk")


def crystal_mine(m):
    pit(m, 8.6, 4.6, 5.4, 4, "conc")
    with m.at(0, -5.3):
        m.cyl("cy", 4.4, 4.4, .06, 24, 0)
        spikes(m, "cryst", 26, 4.2, 1.6, 5.6, -.4, .75)
        spikes(m, "cy", 7, 3.6, 1, 3, -.3, .4)
    m.tubeh("gun", 9.6, 8.5, .7, 36, .1)
    for _ in m.around(12, 9.05, y=.7):
        m.box("blk", .9, .3, .7, .06)
        with m.at(0, .3):
            m.box("cy", .4, .08, .3, 0)
    # Bohrbruecke
    for _ in m.sides():
        with m.at(9.4, 0, 0):
            m.armor(2.6, 8.4, 3.4, t=.6, u=.7, sx=-.8, size=1.6, lit="cy", p=.2)
        m.beam("gun", (8.6, 8, 0), (0, 9.4, 0), 1, 1.5)
        m.beam("met", (8.8, 6, 1), (2, 9, .6), .22)
        m.beam("met", (8.8, 6, -1), (2, 9, -.6), .22)
    with m.at(0, 8.6):
        m.cyl("blk", 1.9, 1.7, 2, 18)
        for _ in m.around(8, 1.75, y=.2):
            m.box("gun", .8, 1.5, .3, .06)
        with m.at(0, 2):
            m.armor(2.2, 2.6, 2.2, t=.7, size=1, lit="cy", p=.4)
            m.rod("met", (0, 2.5, 0), (0, 5, 0), .06)
    with m.moving("drill", 0, 8.6, 0):
        m.cyl("met", .7, .7, .1, 12)
        with m.at(0, -7.4):
            m.cyl("met", .34, .34, 7.4, 12)
            for i in range(7):
                with m.at(0, .6 + i * .9):
                    m.torus("gun", .5, .1, 12, 5)
            m.lathe("cy", [(0, -1.4), (.5, -.2), (.34, 0), (0, 0)], 10)
    for i, (x, z, h) in enumerate(((-7.6, -7.4, 4.4), (-4.4, -9.4, 5.4), (7.6, -7.6, 4.8))):
        with m.level(i), m.at(x, 0, z):
            tank(m, 1.5, h, "gun", "met", "cy")
    pipe(m, [(-7.6, 1, -6), (-7.6, 1, -3), (-8.6, 1, -1.4)], .26)
    with m.at(5.8, 0, 8.4, 0, .5):
        slab(m, 4.6, 3.4, .4)
        with m.at(0, .4):
            m.armor(3.6, 2.4, 2.4, t=.9, size=1.1, lit="cy", p=.5, tech=.1)
            with m.at(0, 2.4):
                roof(m, 3, 2, 3)
    with m.level(1), m.at(-6, 0, 8.4, 0, -.9):
        rover(m, "gun")


def planet_core_nexus(m):
    for r, h in ((10.2, .5), (8.6, 1.1)):
        m.tubeh("blk", r, r - 1.9, h, 40, .1)
    for i in m.around(20, 9.4, y=.5):
        m.box("gun", 1.9, .35, 1.2, .08)
        with m.at(0, .35):
            m.box("mag", 1.1, .05, .14, 0)
    for i in m.around(20, 7.6, .16, 1.1):
        m.box("gun", 1.6, .3, 1.1, .08, .9)
        with m.at(0, .06, -.56):
            m.box("mag", .9, .14, .06, 0)
    pit(m, 6.7, 4.4, 2.6, 3, "blk")
    with m.at(0, -2.6):
        m.cyl("mag", 4.2, 4.2, .1, 32, 0)
        for i, r in enumerate((3.4, 2.4, 1.4)):
            with m.at(0, .1):
                m.tubeh("blk", r, r - .4, .5 + i * .5, 28, .05)
    for i in m.around(6, 9.3, .3):
        with m.at(0, .5):
            tower(m, 1, 4.6 + (i % 2) * 1.4, "mag", 6)
    for _ in m.around(6, 0, .3 + math.pi / 6):
        m.beam("gun", (0, .9, 8.4), (0, 3.2, 3.6), .8, .7)
        m.beam("mag", (0, 1.32, 8), (0, 3.6, 3.7), .12, .06, 0)
        m.beam("gun", (0, 3.2, 3.6), (0, 6.4, 2.2), .6, .6)
    with m.at(0, -1.2):
        m.cyl("blk", 1.5, 1.1, 8, 16, .1)
        for i in range(6):
            with m.at(0, 1.4 + i * 1.05):
                m.torus("mag", 1.42 - i * .06, .06, 20, 5)
    with m.at(0, 6.2):
        m.lathe("gun", [(1, 0), (2.6, .5), (2.8, .9), (2.4, 1.3), (1, 1.5)], 24, thr=25)
        m.torus("mag", 2.75, .07, 28, 5)
    for i, (r, y, st) in enumerate(((3.6, 8.6, 0), (2.8, 10.6, 0), (4.4, 6.2, 1), (2, 12.4, 2))):
        with m.level(st), m.moving(f"ring{i}", 0, y, 0):
            m.torus("met", r, .16, 40, 6)
            m.torus("mag", r - .2, .05, 40, 5)
            for _ in m.around(6, r):
                m.box("gun", .8, .4, .5, .06)


def geothermal_nexus(m):
    pit(m, 7.4, 4.8, 3.2, 3, "conc")
    with m.at(0, -3.1):
        m.cyl("lava", 5, 5, .1, 32, 0)
        spikes(m, "blk", 12, 4.4, .4, 1.1, -.2, .8)
    m.tubeh("gun", 8.4, 7.3, .8, 36, .1)
    for _ in m.around(16, 7.85, y=.8):
        m.box("blk", 1.2, .25, .8, .05)
        with m.at(0, .06, -.42):
            m.box("hot", .8, .12, .05, 0)
    # Zentraler Schlot auf Stelzen
    for _ in m.around(6, 0, .2):
        m.beam("blk", (0, .6, 7.6), (0, 5, 3), .8, .9)
        m.beam("hot", (0, 1.15, 7.3), (0, 5.3, 3), .14, .06, 0)
    with m.at(0, 4.4):
        m.lathe("blk", [(3.2, 0), (3.7, .5), (3.5, 1.1), (2.2, 2.2), (1.8, 5), (2.1, 5.6), (1.7, 5.8), (1.4, 5.2), (1.4, 0), (3.2, 0)], 24, thr=25)
        for i in m.around(12, 3.1, y=.8):
            m.box("gun", 1.3, .5, .5, .08, .8)
        for i in m.around(8, 1.98, y=2.4):
            m.box("gun", 1, 2.4, .22, .06, .85)
        for y in (2.2, 4.9):
            with m.at(0, y):
                m.torus("hot", 2.05 - y * .03, .08, 24, 5)
        with m.at(0, 4.9):
            m.cyl("lava", 1.4, 1.4, .1, 16, 0)
    m.cyl("lava", .5, .5, 4.6, 10, 0)
    for i in m.around(5, 10, .55):
        with m.level([0, 0, 1, 0, 2][i]):
            with m.at(0, 0):
                m.cyl("conc", 1.9, 1.7, .5, 12)
                with m.at(0, .5):
                    tower(m, 1.25, 5.4, "hot", 6, top=False)
                    with m.at(0, 5.3):
                        m.tubeh("blk", 1.35, .85, .7, 16)
                        with m.at(0, .3):
                            m.cyl("hot", .86, .86, .06, 12, 0)
            pipe(m, [(.9, 3.4, -.6), (.9, 4.4, -2.4), (.4, 2.6, -4)], .28, "acc")


def radar_array(m):
    pad(m, 8.2, .5, 8, "grn")
    with m.at(0, .5):
        m.ngon("blk", 8, 4.4, 2.6, .15, .8)
        for _ in m.around(8, 3.6):
            m.armor(2.6, 2.4, 1, t=.8, size=1.1, lit="grn", p=.4, tech=.1)
        with m.at(0, 2.6):
            m.cyl("gun", 2.4, 2, 1.2, 20)
            m.torus("grn", 2.45, .07, 24, 5)
    with m.moving("dish", 0, 4.4, 0):
        m.cyl("blk", 1.7, 1.5, 1, 16)
        for _ in m.sides():
            m.beam("gun", (1.2, .6, 0), (1.5, 3.4, -.4), .5, 1.4)
        with m.at(0, 3.6, .2, .85):
            m.cyl("blk", 1, 1.3, .9, 14)
            with m.at(0, .8):
                R = 5.4
                pro = [(0, 0), (1.6, .24), (3.2, .95), (4.6, 1.95), (R, 2.7)]
                m.lathe("hull", pro + [(R, 2.85), (4.5, 2.1), (3.1, 1.12), (1.6, .42), (0, .16)], 32, thr=30)
                for k in (1.6, 3.2, 4.6):
                    with m.at(0, {1.6: .24, 3.2: .95, 4.6: 1.95}[k] - .06):
                        m.torus("blk", k, .09, 32, 5)
                for _ in m.around(12):
                    m.tube("gun", [(0, -.02, .6), (0, .16, 1.6), (0, .87, 3.2), (0, 1.88, 4.6), (0, 2.62, R)], .09, 5)
                with m.at(0, 2.78):
                    m.torus("grn", R, .07, 40, 5)
                for _ in m.around(3):
                    m.rod("met", (0, 1.1, 3), (0, 4.6, .16), .06, 5)
                with m.at(0, 4.4):
                    m.cyl("blk", .34, .24, .6, 10)
                    m.ball("grn", .3, 8)
    for i, (x, z, h) in enumerate(((-6, -4, 11), (6, -3.6, 9), (5.6, 4.4, 6.4))):
        with m.level(i), m.at(x, .5, z):
            m.armor(1.8, h * .62, 1.8, t=.6, size=1.1, lit="grn", p=.3)
            with m.at(0, h * .6):
                m.armor(1, h * .3, 1, t=.4, size=.8, lit="grn", p=.3, ph=.05)
                m.rod("met", (0, h * .28, 0), (0, h * .55, 0), .05)
                with m.at(0, h * .55):
                    m.ball("grn", .14, 6)
    with m.at(-5, .5, 4.6):
        m.cyl("blk", 1.7, 1.7, .6, 18)
        with m.at(0, .6):
            m.ball("hull", 1.5, 18, 0, 1)
            m.torus("grn", 1.55, .05, 20, 5)


def _hangar(m, w, h, d, lit, cargo):
    """Offene Halle mit schraegen Stuetzen und Ladung im Licht."""
    m.box("blk", w, .3, d, .05)
    with m.at(0, .25, -d / 2 + .3):
        m.armor(w, h, .6, size=2, lit=lit, p=.1)
    for s in m.sides():
        for z in (-d / 2 + 1, d / 2 - .8):
            with m.at(w / 2, 0, z):
                m.armor(1.5, h, 1.7, t=.7, sx=-.5, size=1.4, tech=.1)
        with m.at(w / 2 - .4, .2, 0):
            m.box("blk", .4, h - .4, d - 2, .05)
        m.beam(lit, (w / 2 - .7, h - .5, -d / 2 + 1), (w / 2 - .7, h - .5, d / 2 - .6), .12, .12, 0)
    with m.at(0, h - .1):
        m.armor(w + .6, 1.1, d + .4, t=.88, u=.92, size=2, tech=.2, lit=lit, p=.1)
        with m.at(0, 1.1):
            m.armor(w * .5, .8, d * .6, t=.85, size=1.5, tech=.15)
            with m.at(0, .8):
                roof(m, w * .4, d * .5, 5)
    m.emit(lit, [(-w * .4, .34, d / 2 - .4), (w * .4, .34, d / 2 - .4), (w * .4, .34, d / 2 - .2), (-w * .4, .34, d / 2 - .2)], [(3, 2, 1, 0)])
    n = int((w - 3) / 1.5)
    for i in range(n):
        for j in range(3):
            if m.r.random() < .9:
                with m.at(-(n - 1) * .75 + i * 1.5, .3, -d / 2 + 1.6 + j * 1.5):
                    cargo(m)


def _ingots(m):
    for k in range(3):
        for i in range(3 - k):
            with m.at((i - (2 - k) / 2) * .42, k * .26, 0):
                m.box("ingot", .38, .24, 1.15, .04, .8, .92)


def metal_storage(m):
    slab(m, 19, 17, .35)
    with m.at(0, .35, -3.4):
        _hangar(m, 13.6, 5, 8, "hot", _ingots)
    for i, (x, z, st) in enumerate(((-6, 5.4, 0), (-2.6, 5.8, 0), (6.6, 5.2, 1), (3.2, 5.8, 1), (0.2, 6.2, 2))):
        with m.level(st), m.at(x, .35, z):
            m.box("blk", 2.8, .2, 2.4, .04)
            for a in (-.7, .7):
                for b in (-.6, .6):
                    with m.at(a, .2, b):
                        _ingots(m)
                    if i % 2 == 0:
                        with m.at(a, .98, b, 0, X90, 0, (.9, 1, .9)):
                            _ingots(m)
    with m.at(5.4, .35, 2.6, 0, .4):
        rover(m)
    with m.level(1), m.at(-8.2, .35, 3):
        pylon(m, 6, 1.4, "hot")
    with m.level(2), m.at(8.2, .35, 3):
        pylon(m, 6, 1.4, "hot")


def crystal_storage(m):
    slab(m, 15.5, 14.5, .4)
    P = [(-3.9, -3.2), (0, -4), (3.9, -3.2), (-5.6, .6), (5.6, .6)]
    for i, (x, z) in enumerate(P):
        with m.level(0 if i < 3 else i - 2), m.at(x, .4, z):
            r, h = 1.75, 6.4
            m.cyl("blk", r * 1.12, r * 1.05, 1, 20, .1)
            with m.at(0, 1):
                m.cyl("glass", r * .96, r * .96, h, 24, 0)
                m.cyl("cy", r * .5, r * .5, h * .9, 10, 0)
                spikes(m, "cryst", 9, r * .62, h * .5, h * .92, 0, .42)
                for _ in m.around(6, r):
                    m.box("gun", .3, h, .22, .04)
                for y in (h * .33, h * .66):
                    with m.at(0, y):
                        m.torus("gun", r, .1, 24, 5)
                with m.at(0, h):
                    m.lathe("gun", [(0, 0), (r * 1.1, 0), (r * 1.1, .4), (r * .7, 1.1), (r * .3, 1.3), (0, 1.3)], 20, thr=30)
                    m.torus("cy", r * 1.1, .05, 24, 5)
                    m.rod("met", (0, 1.2, 0), (0, 2.4, 0), .06)
    pipe(m, [(-3.9, 1, -5.2), (-3.9, 1, -6.3), (3.9, 1, -6.3), (3.9, 1, -5.2)], .24)
    n = 0
    for x in range(-2, 3):
        for z in (3.6, 5.2):
            n += 1
            with m.level(0 if n % 3 else 1), m.at(x * 1.9, .4, z):
                crate(m, 1.4, .95, 1.2, "gun", "cy")
    for x in (-1, 1):
        with m.level(2), m.at(x * 1.9, 1.38, 4.4):
            crate(m, 1.3, .9, 1.2, "gun", "cy")


def nanofactory(m):
    pad(m, 9.4, .5, 8, "vio")
    with m.at(0, .5):
        m.ngon("blk", 8, 5, 3.4, .2, .85)
        for i in m.around(8, 4.4):
            m.armor(3.4, 3.4, 1, t=.8, size=1.3, lit="vio", p=.4, tech=.1)
        with m.at(0, 3.3):
            m.ngon("blk", 8, 3.6, 1.8, .15, .8)
            for _ in m.around(8, 3.1):
                m.armor(2.2, 1.7, .7, t=.75, size=1, lit="vio", p=.6)
            with m.at(0, 1.8):
                m.lathe("gun", [(2.7, 0), (2.8, .3), (2.3, .5), (2.1, .3), (2.1, 0)], 24, thr=25)
                m.cyl("vio", 2.1, 2.1, .1, 20, 0)
        for _ in m.sides():
            m.beam("blk", (3, 5, 1.5), (7.4, 1, 3.4), 1, .8)
            m.beam("vio", (3, 5.45, 1.5), (7.4, 1.45, 3.4), .16, .06, 0)
        for i in m.around(4, 7.2, X90 / 2):
            with m.level(0 if i in (0, 3) else i):
                m.cyl("blk", 1.5, 1.4, 1, 14)
                with m.at(0, 1):
                    m.cyl("vio", .95, .95, 2, 12, 0)
                    for _ in m.around(6, 1.1):
                        m.box("gun", .3, 2, .3, .04)
                    with m.at(0, 2):
                        m.cyl("gun", 1.4, 1.2, .5, 14)
                        m.ball("gun", 1, 14, 0, 1, .7)
        for _ in m.sides():
            with m.at(3.2, 0, 6.2, -.12):
                m.box("blk", 4.2, .6, 2.8, .1)
                for a in range(5):
                    for b in range(3):
                        with m.at(-1.6 + a * .8, .6, -.85 + b * .85):
                            m.box("vio" if (a + b) % 3 == 0 else "gun", .62, .14, .66, .03)
        gate_z = 5.1
        with m.at(0, 0, gate_z):
            gate(m, 1.6, 2, "vio")
    with m.moving("cube", 0, 8.6, 0):
        for x in range(3):
            for y in range(3):
                for z in range(3):
                    if m.r.random() < .82:
                        with m.at((x - 1) * .74, (y - 1) * .74 - .33, (z - 1) * .74):
                            m.box("vio" if m.r.random() < .3 else "met", .62, .62, .62, .06)


def terraformer(m):
    pad(m, 11, .5, 12, "grn")
    with m.at(0, .5):
        m.cyl("blk", 7, 6.6, 1.2, 36, .12)
        for _ in m.around(16, 6.6):
            m.box("gun", 2, 1.1, .5, .08, .85)
            with m.at(0, .4, .28):
                m.box("grn", 1.1, .16, .06, 0)
        with m.at(0, 1.2):
            m.cyl("soil", 6, 6, .12, 28, 0)
            m.ball("glass", 6, 32, 0, 1, .82)
            for i in range(8):
                with m.at(0, 0, 0, 0, i / 8 * math.pi):
                    m.tube("met", [(math.cos(a / 14 * math.pi) * 6.05, math.sin(a / 14 * math.pi) * 4.96, 0) for a in range(15)], .08, 5)
            for y, r in ((1.9, 5.55), (3.5, 4.26)):
                with m.at(0, y):
                    m.torus("met", r, .07, 36, 5)
            with m.at(0, 4.8):
                m.cyl("blk", 1.4, 1.1, .7, 16)
                m.torus("grn", 1.42, .06, 18, 5)
            for i in range(26):
                a, d, h = m.r.uniform(0, TAU), 1 + m.r.random() * 4.4, m.r.uniform(.8, 2.2)
                with m.at(math.cos(a) * d, .1, math.sin(a) * d):
                    m.rod("rust", (0, 0, 0), (0, h * .5, 0), .06, 4)
                    with m.at(0, h * .3):
                        m.lathe("leaf", [(0, 0), (h * .3, .1), (h * .16, h * .45), (h * .2, h * .48), (0, h)], 6)
        for i in m.around(6, 8.8, .5):
            with m.level([0, 0, 1, 0, 2, 1][i]):
                with m.at(0, 0, .3):
                    tower(m, 1, 5 + (i % 3), "grn", 6)
            m.tube("glass", [(0, .7, 0), (0, 1.1, -1.4), (0, 1, -2.4)], .42, 10, 4)
            m.tube("grn", [(0, .7, 0), (0, 1.1, -1.4), (0, 1, -2.4)], .2, 6, 4)
        for i in m.around(6, 9.2, .5 + math.pi / 6):
            m.box("conc", 2.6, .4, 1.6, .06)
            with m.at(0, .4):
                m.box("leaf", 2.3, .3, 1.3, .1)


def _panel(m):
    """Nachgefuehrtes Solarfeld."""
    m.beam("blk", (-2, 0, 0), (2, 0, 0), .22)
    for i in range(3):
        for j in range(2):
            with m.at(-1.46 + i * 1.46, .1, -.9 + j * 1.8):
                m.box("sol", 1.4, .08, 1.7, .02)
                m.box("met", 1.46, .05, 1.76, 0)


def solar_plant(m):
    n = 0
    for r in range(3):
        for c in range(4):
            x, z = -9 + c * 5, -5.6 + r * 5.6
            if c == 3 and r != 1 or c == 2 and r == 1 and False:
                continue
            n += 1
            with m.level(0 if n <= 6 else 1 if n <= 8 else 2):
                with m.at(x, 0, z):
                    m.ngon("blk", 6, 1.1, .5, .08)
                    with m.at(0, .5):
                        m.cyl("gun", .42, .28, 1.6, 10)
                    m.beam("blk", (0, .16, 0), (0, .16, 2.8), .3, .24)
                with m.moving(f"pan{n}", x, 2.3, z):
                    _panel(m)
    with m.at(9, 0, 0):
        pad(m, 3.6, .5, 8, "hot")
        with m.at(0, .5):
            for _ in m.around(4, 2):
                m.armor(1.4, 3, 1.4, t=.6, size=1, lit="hot", p=.3)
            m.cyl("blk", 1.5, .9, 4, 14)
            with m.at(0, 4):
                m.cyl("gun", .7, .5, 6.5, 12)
                for y in (1, 2.6, 4.2):
                    with m.at(0, y):
                        m.torus("met", .75, .1, 14, 5)
                with m.at(0, 6.5):
                    m.lathe("gun", [(.5, 0), (2, .5), (2.2, .8), (1.7, 1), (.6, .7)], 20, thr=25)
                    m.torus("hot", 2.15, .07, 24, 5)
                    with m.at(0, .7):
                        m.cyl("wht", .5, .3, 2, 10, 0)


def fuel_cell_plant(m):
    slab(m, 18, 15, .4)
    with m.at(-3.4, .4, -2.4):
        m.armor(8, 4, 6.4, size=1.7, lit="amb", p=.4, tech=.12)
        with m.at(0, 4):
            m.armor(5.4, 1.6, 4, t=.88, size=1.3, lit="amb", p=.4, tech=.2)
            with m.at(0, 1.6):
                roof(m, 4, 3, 6)
    for i, (x, z, r, h) in enumerate(((3, -4.6, 1.2, 8.6), (5.6, -4.8, 1, 10.4), (7.4, -2.4, .9, 7.4), (3.6, -1.8, .9, 6.4))):
        with m.level([0, 0, 1, 2][i]), m.at(x, .4, z):
            m.cyl("blk", r * 1.3, r * 1.2, .5, 16)
            m.lathe("ylw", [(r, .4), (r, h * .55), (r * .8, h * .62), (r * .8, h), (r * .5, h + .5), (0, h + .6)], 18, thr=30)
            for y in (.2, .4, .55, .8):
                with m.at(0, h * y):
                    m.torus("blk", r * (1.05 if y < .6 else .85), .1, 18, 5)
            with m.at(0, h * .3):
                m.torus("amb", r * 1.03, .06, 18, 5)
            m.rod("met", (r * .95, .4, .2), (r * .82, h, .2), .07)
    pipe(m, [(3, 5.6, -3.6), (3, 6, -2.4), (.6, 5, -2.4)], .26, "ylw")
    pipe(m, [(5.6, 4, -3.8), (5.6, 4, -2), (3.6, 3, -1)], .22, "met")
    pipe(m, [(-7.4, 3, -2), (-8.2, 3, -.6), (-8.2, .8, 2)], .3, "ylw")
    for i in range(4):
        with m.level([0, 0, 1, 2][i]), m.at(-7 + i * 2.1, 1.5, 3.6, X90):
            m.cyl("ylw", .85, .85, 3.6, 16, .2)
            for y in (.5, 1.8, 3.1):
                with m.at(0, y):
                    m.torus("blk", .87, .07, 16, 5)
            with m.at(0, 3.6):
                m.cyl("amb", .3, .3, .06, 10, 0)
    for i in range(3):
        for j in range(3):
            with m.level(j), m.at(3 + i * 1.6, .4, 2.4 + j * 1.5):
                m.box("blk", 1.4, .2, 1.3, .03)
                for a in (-.35, .35):
                    with m.at(a, .2, 0):
                        m.cyl("ylw", .3, .3, 1, 10, .06)
                        with m.at(0, .4):
                            m.cyl("amb", .315, .315, .24, 10, 0)


def research_lab(m):
    pad(m, 10.4, .5, 8, "cy")
    with m.at(0, .5):
        for _ in m.sides():
            with m.at(4.8, 0, -.6):
                m.armor(5, 5.2, 7.6, t=.72, u=.8, sx=-.5, size=1.7, lit="cy", p=.22, tech=.08)
                m.slits([V((-1.7, 1.2, 3.72)), V((1.7, 1.2, 3.72)), V((1.3, 4, 3.3)), V((-1.7, 4, 3.3))], "cy", .2, 4, 3, (.08, .92, .05, .95))
                with m.at(.4, 5.2):
                    roof(m, 2.6, 4, 4)
            m.beam("gun", (4.6, 4.6, -.6), (2.4, 9.8, -.6), 1.2, 2.4)
            with m.at(8.2, 0, 3.6):
                m.armor(2, 3, 2.6, t=.8, size=1.1, lit="cy", p=.4)
        m.cyl("blk", 2.6, 2.4, 1, 24)
        with m.at(0, 1):
            m.cyl("glass", 1.9, 1.9, 8, 24, 0)
            m.cyl("cy", .8, .8, 8, 14, 0)
            for i in range(5):
                with m.at(0, .9 + i * 1.6):
                    m.torus("met", 1.95, .1, 24, 5)
            for _ in m.around(4, 2.05, X90 / 2):
                m.box("gun", .5, 8, .4, .06)
        with m.at(0, 9):
            m.lathe("gun", [(2, 0), (4, .4), (4.3, .9), (3.8, 1.4), (1.6, 1.7), (0, 1.8)], 32, thr=25)
            m.torus("cy", 4.25, .08, 36, 5)
            for _ in m.around(12, 3.5, y=.95):
                m.box("blk", 1, .3, .8, .06)
            with m.at(0, 1.7):
                m.rod("met", (.8, 0, .4), (.8, 2.4, .4), .05)
                roof(m, 2.4, 2.4, 3)
        with m.at(0, 0, 6.8):
            stairs(m, 3, 5, .2, .4)
        for i in m.around(3, 8.4, 2.2):
            with m.level(i):
                m.cyl("blk", 1.9, 1.8, .9, 18)
                with m.at(0, .9):
                    m.ball("glass", 1.7, 20, 0, 1)
                    m.ball("cy", .55, 10, -.2, 1)
                    m.torus("cy", 1.72, .05, 20, 5)
    with m.moving("atom", 0, 13.6, 0):
        for k in range(3):
            with m.at(0, 0, 0, X90 * .7, k * TAU / 3):
                m.torus("cy" if k else "met", 1.7, .07, 32, 5)
        m.ball("cy", .55, 12)


def shield_generator(m):
    pad(m, 8.6, .6, 12, "cy")
    with m.at(0, .6):
        m.cyl("blk", 5.6, 5.2, .9, 28, .1)
        for _ in m.around(12, 5):
            m.armor(2.1, 1, .9, t=.85, size=1.2, lit="cy", p=.4)
        with m.at(0, .9):
            m.cyl("blk", 3.6, 3.2, .9, 24, .1)
            m.torus("cy", 3.6, .07, 28, 5)
        with m.at(0, 4.4):
            m.ball("cy", 2.35, 20)
            for i in m.around(8):
                for lo, hi in ((-.62, -.12), (-.02, .5), (.58, .86)):
                    a = math.pi / 8 * .82
                    f = lambda s, e: V((math.sin(a) * s * math.cos(e * X90) * 2.62, math.sin(e * X90) * 2.62, math.cos(a) * math.cos(e * X90) * 2.62))
                    q = [f(-1, lo), f(1, lo), f(1, hi), f(-1, hi)]
                    m.plate("gun", q, .03, .22, .08)
            m.torus("met", 2.75, .16, 32, 6)
            with m.at(0, 2.5):
                m.cyl("blk", .9, .5, .8, 12)
                m.rod("met", (0, .7, 0), (0, 2.6, 0), .08)
                with m.at(0, 2.6):
                    m.ball("cy", .26, 8)
        for i in m.around(6, 7.1, .2):
            with m.level([0, 1, 0, 2, 0, 1][i]):
                pylon(m, 6.4, 1.3, "cy", .5)
                with m.at(0, 6.4, -.5):
                    m.lathe("cy", [(.2, 0), (.26, .2), (0, 1.8)], 6)
    for i in range(3):
        with m.level(i), m.moving(f"ring{i}", 0, 5, 0):
            m.torus("met", 3.3 + i * .5, .1, 44, 5)
            for _ in m.around(4, 3.3 + i * .5):
                m.box("cy", .5, .16, .2, .03)


def academy(m):
    slab(m, 17, 13, .5)
    with m.at(0, .5):
        with m.at(0, 0, -1.6):
            m.armor(5, 7.4, 4.4, t=.8, size=1.6, lit="vio", p=.2)
            with m.at(0, .1, 2.2):
                m.box("vio", 1.5, 5, .1, 0, .8)
                for _ in m.sides():
                    m.beam("gun", (.95, 0, .1), (.78, 5.2, .1), .3, .4)
        for i, (x, h, z) in enumerate(((2, 11.6, -2), (3.3, 9.4, -2.6), (4.5, 7, -2.2))):
            for _ in m.sides():
                with m.level(0 if i < 2 else 1), m.at(x, 0, z):
                    m.prism("hull", [(-.62, -.9), (.62, -.7), (.62, .7), (-.62, 1)], h, .08, .34)
                    with m.at(.1, .6, .72):
                        m.box("vio", .12, h * .5, .2, 0, .7)
        for i, (x, z, r) in enumerate(((5.6, 2.4, 1.5), (7, -1.8, 1.2), (3, 4, 1.1))):
            for _ in m.sides():
                with m.level(i), m.at(x, 0, z):
                    m.cyl("blk", r * 1.15, r * 1.08, .9, 18)
                    m.torus("vio", r * 1.14, .05, 20, 5)
                    with m.at(0, .9):
                        m.ball("glass", r, 18, 0, 1)
                        m.ball("vio", r * .4, 10)
        with m.at(0, 0, 5.4):
            stairs(m, 3.4, 6, .16, .5)
        for _ in m.sides():
            with m.at(2.4, 0, 4.6):
                m.cyl("conc", .3, .22, 2, 10)
                with m.at(0, 2):
                    m.ball("vio", .3, 10)
        with m.at(0, 11, -1.8):
            m.torus("hull", 2, .16, 32, 6)
            for _ in m.around(3, 0):
                m.beam("hull", (0, 0, 2), (0, -3, 1.3), .2, .3)
    with m.moving("orb", 0, 13.4, -1.8):
        m.ball("vio", 1.1, 16)
        for k in range(3):
            with m.at(0, 0, 0, 0, k * math.pi / 3):
                with m.at(0, 0, 0, X90):
                    m.torus("met", 1.32, .05, 24, 5)
        m.torus("met", 1.32, .06, 24, 5)


def barracks(m):
    slab(m, 21, 17, .4)
    with m.at(0, .4, -4.4):
        m.armor(17, 4, 4.4, size=2, lit="hot", p=.25, tech=.08)
        with m.at(0, 0, .3):
            m.armor(7.6, 6, 5.4, t=.82, size=1.7, lit="hot", p=.25, tech=.08)
            with m.at(0, 6):
                m.armor(4.4, 1.3, 3.2, t=.85, size=1.1, lit="hot", p=.6)
                with m.at(0, 1.3):
                    roof(m, 3.4, 2.4, 5)
        for _ in m.sides():
            with m.at(3.8, 0, 2.6):
                m.armor(1.8, 8.4, 3, t=.5, u=.5, sx=-.5, sz=-1.2, size=1.6)
            with m.at(6.6, 4, 0):
                roof(m, 3, 3, 3)
        with m.at(0, 0, 3.1):
            gate(m, 3, 3.6, "hot")
        for _ in m.sides():
            with m.at(6.6, 0, 2.3):
                gate(m, 1.8, 2, "hot", .3)
    # Exerzierplatz mit Trupps
    for _ in m.sides():
        fence(m, [(1.7, .6), (9.6, .6), (9.6, 7.6), (1.7, 7.6), (1.7, 3)], "hot")
    for sx in (-1, 1):
        for i in range(4):
            for j in range(4):
                with m.level([0, 0, 1, 2][j]), m.at(sx * (3.2 + i * 1.35), .4, 2 + j * 1.35):
                    for a in (-.1, .1):
                        m.box("blk", .13, .42, .16, .02) if a < 0 else None
                    m.box("blk", .3, .4, .2, .03)
                    with m.at(0, .38):
                        m.box("gun", .44, .5, .28, .06, 1.1)
                        with m.at(0, .54):
                            m.ball("gun", .16, 8)
                            m.emit("hot", [(-.09, -.02, .15), (.09, -.02, .15), (.09, .05, .15), (-.09, .05, .15)], [(0, 1, 2, 3)])
                        m.rod("blk", (.26, .1, -.1), (.26, .3, .5), .035, 5)
    for i, s in enumerate((-1, 1)):
        with m.level(i + 1), m.at(s * 9.4, .4, -6):
            tower(m, 1.1, 7.6, "hot", 6)


def defense_factory(m):
    slab(m, 21, 17, .4)
    with m.at(0, .4, -3.8):
        for _ in m.sides():
            with m.at(5.6, 0, 0):
                m.armor(3.4, 6.4, 6, t=.72, sx=-.8, size=1.7, lit="red", p=.2, tech=.1)
            with m.at(8.2, 0, .4):
                m.armor(2.6, 3.4, 5, t=.8, size=1.4, lit="red", p=.2)
        m.box("blk", 9, 6, 4.4, .1)
        with m.at(0, 5.4, .3):
            m.armor(11.4, 2.4, 6.6, t=.86, size=1.9, lit="red", p=.3, tech=.15)
            m.slits([V((-3.6, .3, 3.3)), V((3.6, .3, 3.3)), V((3.4, 1.9, 3.1)), V((-3.4, 1.9, 3.1))], "red", .18, 8, 2, (.05, .95, .1, .9))
            with m.at(0, 2.4):
                roof(m, 8, 5, 8)
        with m.at(0, 0, 2.4):
            gate(m, 5.6, 4.2, "red", .3)
        # Fertigungsbahn im Tor
        for i in range(3):
            with m.at(-1.8 + i * 1.8, .1, 3.8, 0, 0, 0, 1):
                m.gun(0, .3, 0, 1.1, "red")
                m.box("blk", 1, .3, 1.2, .05)
    for i, (x, z, st) in enumerate(((-7, 4.6, 0), (7, 4.6, 0), (-2.6, 6, 1), (2.6, 6, 2))):
        with m.level(st):
            with m.at(x, .4, z):
                m.ngon("conc", 8, 1.9, .4, .08)
                m.cyl("blk", 1.4, 1.2, .9, 14)
            with m.moving(f"gun{i}", x, 1.3, z):
                m.armor(1.9, 1.1, 2.2, t=.7, u=.75, size=.9, lit="red", p=.2, b=.07, ph=.06)
                for a in (-.42, .42):
                    m.rod("met", (a, .6, .7), (a, 1.5, 4), .15, 8)
                    m.rod("blk", (a, 1.32, 3.35), (a, 1.56, 4.2), .22, 8)
                    m.rod("blk", (a, .62, .8), (a, .9, 1.8), .24, 8)
                m.box("red", .5, .1, .1, 0)
                with m.at(0, .55, 1.0):
                    m.box("red", .6, .14, .16, 0)
    for _ in m.sides():
        with m.at(9.2, .4, -7):
            m.armor(1.4, 8.6, 1.4, t=.6, size=1.1, lit="red", p=.3)
            m.rod("met", (0, 8.5, 0), (0, 11, 0), .05)
            with m.at(0, 11):
                m.ball("red", .16, 6)


def fuel_storage(m):
    slab(m, 19, 17, .35)
    with m.at(0, .35, -4):
        _hangar(m, 12.4, 4.4, 6.6, "amb", lambda k: (k.cyl("ylw", .5, .5, 1.3, 12, .08), k.torus("blk", .52, .06, 12, 5)))
    for i, x in enumerate((-7.8, 7.8)):
        with m.at(x, .35, -5):
            tank(m, 1.3, 6.4, "ylw", "blk", "amb")
    n = 0
    for z in range(4):
        for x in range(7):
            n += 1
            with m.level(0 if z < 2 else z - 1), m.at(-6.3 + x * 2.1, .35, 1.2 + z * 1.9):
                m.box("blk", 1.7, .16, 1.5, .03)
                for a in (-.4, .4):
                    for b in (-.36, .36):
                        with m.at(a, .16, b):
                            m.lathe("ylw", [(0, 0), (.34, 0), (.34, 1.05), (.22, 1.2), (0, 1.22)], 9, thr=30)
                            with m.at(0, .38):
                                m.lathe("amb", [(.35, 0), (.35, .32)], 9)


def orbital_shipyard(m):
    m.box("conc", 26, .7, 25, .2)
    x, z = 12.6, 12.1
    m.clad([V((-x, .7, z)), V((x, .7, z)), V((x, .7, -z)), V((-x, .7, -z))], "conc", 4.4, .03, .05, .97, ("blk", .1))
    for _ in m.sides():
        for i in range(9):
            with m.at(5.4, .72, -10 + i * 2.5):
                m.box("cy", .16, .08, 1.3, 0)
        m.beam("met", (6.6, .85, -11.6), (6.6, .85, 11.6), .3, .3)
        # Portalkran
        for k, z in enumerate((-6.5, 3.6)):
            with m.level(0 if k == 0 else 1):
                with m.at(9.4, .7, z):
                    m.armor(3, 13, 3.4, t=.62, u=.66, sx=-1.4, size=2, lit="cy", p=.2, tech=.06)
                    with m.at(-2.1, 0, 0):
                        m.box("blk", 1, 1.2, 4.4, .1)
        with m.at(10.8, .7, -1.4):
            m.armor(3, 3, 4.4, size=1.4, lit="cy", p=.4, tech=.1)
    for k, z in enumerate((-6.5, 3.6)):
        with m.level(0 if k == 0 else 1), m.at(0, 12.6, z):
            m.armor(16.6, 1.9, 2.8, t=.95, size=2, lit="cy", p=.3, tech=.12)
            with m.at(0, 1.9):
                roof(m, 13, 2, 7)
            m.beam("cy", (-6.8, -.06, 1.1), (6.8, -.06, 1.1), .14, .1, 0)
        with m.level(0 if k == 0 else 1), m.moving(f"hook{k}", 0, 12.4, z):
            m.box("acc", 1.9, .5, 1.9, .08)
            for a in (-.5, .5):
                m.rod("met", (a, 0, 0), (a, -5, 0), .04, 4)
            with m.at(0, -5.7):
                m.box("acc", 1.5, .7, 1.1, .08)
                with m.at(0, -.5):
                    m.torus("met", .34, .1, 10, 5)
    with m.at(-10.9, .7, -10):
        tower(m, 1.7, 15, "cy", 8)
    with m.level(2), m.at(10.9, .7, -10):
        tower(m, 1.7, 12, "cy", 8)
    for i in range(6):
        with m.level(i // 2), m.at(-10.6 + (i % 2) * 2, .72, 5.6 + (i // 2) * 2):
            crate(m, 1.6, 1.1, 1.5, ("gun", "acc", "tan")[i % 3])
    with m.at(10.2, .72, 9.4, 0, .5):
        rover(m, "gun")


CITY = {f.__name__: f for f in (command_center, metal_mine, crystal_mine, planet_core_nexus, geothermal_nexus, radar_array, metal_storage, crystal_storage, nanofactory, terraformer, solar_plant, fuel_cell_plant, research_lab, shield_generator, academy, barracks, defense_factory, fuel_storage, orbital_shipyard)}


def make(name):
    m = Model(sum(map(ord, name)), ground=True)
    CITY[name](m)
    return m
