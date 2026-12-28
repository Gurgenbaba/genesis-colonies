"""Alle zwoelf Schiffe, nach den Bildern in static/img/ships. Bug zeigt nach -z."""

import math

from kit import TAU, X90, Model, V, sec


def falcon_interceptor(m):
    m.body([sec(-3.6, .16, .12, -.05), sec(-2.4, .62, .4, -.02), sec(-1, 1.15, .78, .02, top=.7), sec(.6, 1.5, .95, .05, top=.7), sec(2, 1.55, .85, .05), sec(2.9, 1.2, .7, .05)], size=.75, lit="cy", p=.12)
    m.rings("glass", [sec(-1.7, .2, .1, .3, n=10), sec(-1.1, .56, .5, .4, n=10), sec(-.2, .62, .58, .48, n=10), sec(.7, .3, .2, .52, n=10)], thr=80)
    m.rings("blk", [sec(-1.4, .2, .1, .3, n=8), sec(-.9, .36, .3, .36, n=8), sec(.4, .3, .3, .42, n=8)])
    for _ in m.sides():
        m.fin("gun", [(.6, .05, -.7), (.65, .05, 2.2)], [(3.5, -.28, 1.5), (3.5, -.28, 2.5)], .22)
        m.fin("gun", [(3.45, -.55, 1.2), (3.45, -.55, 2.7)], [(3.7, .75, 2.2), (3.7, .75, 2.9)], .12, edge="cy")
        m.fin("gun", [(.5, .4, 1.3), (.5, .4, 2.7)], [(1.05, 1.5, 2.5), (1.05, 1.5, 3.1)], .12, edge="cy")
        with m.at(1.02, -.05, 1.3):
            m.body([sec(-1.5, .5, .5), sec(-.9, .72, .66), sec(1, .74, .68), sec(1.5, .58, .56)], size=.7, lit="cy", p=.2)
        m.jet(1.02, -.05, 2.85, .3)
        m.rod("met", (2.1, -.2, 1.2), (2.1, -.2, -1.2), .05)
        m.rod("blk", (2.1, -.2, 1.6), (2.1, -.2, .2), .11, 8)
        m.rod("met", (.17, -.16, -2.4), (.17, -.18, -4), .035)
        m.tube("cy", [(.72, .12, -.6), (.8, .14, 1)], .03, 5)


def ironclad_frigate(m):
    m.body([sec(-6.2, .9, .6, -.2), sec(-5.2, 1.9, 1.2, -.1), sec(-3, 2.7, 1.8, 0), sec(0, 3.1, 2.1, 0), sec(3, 3.1, 2.1, 0), sec(4.8, 2.6, 1.7, 0)], size=1.1, h=.08, lit="hot", p=.16, tech=.1)
    for z, w, h, l in ((-1.4, 1.9, .5, 5.4), (.2, 1.5, .5, 3.8), (1.2, 1.1, .55, 2.2), (1.7, .7, .5, 1.1)):
        with m.at(0, .95 + (1.9 - w) * .95, z + .4):
            m.armor(w, h, l, t=.86, u=.9, size=.8, lit="hot", p=.4, tech=.2, b=.06, ph=.04)
    m.rod("met", (0, 2.7, 2), (0, 4, 2.1), .03)
    m.rod("met", (.2, 2.7, 1.8), (.2, 3.5, 1.8), .025)
    for z in (-3.9, -2.7):
        m.gun(0, .95 + (z + 3.9) * .12, z, .9)
    for s in m.sides():
        for i, z in enumerate((.2, 1.9, 3.6)):
            with m.at(1.66, -.1, z, 0, 0, -X90):
                m.ngon("blk", 6, .78, .22, .05)
                with m.at(0, .16):
                    m.torus("hot", .55, .055, 6, 5)
                    m.torus("met", .7, .06, 6, 5)
                    m.ngon("hot", 6, .2, .05, .01)
        with m.at(1.5, -.95, .4):
            m.armor(.8, .8, 6, size=.9, lit="hot", p=.3, t=.8, u=.95, b=.06, ph=.05)
        m.gun(1.1, .92, -.2, .7)
        m.gun(1.15, .92, 3.3, .7)
        m.rod("met", (.35, -.35, -5.4), (.35, -.35, -7.2), .06)
        m.rod("met", (.55, -.1, -5.2), (.55, -.1, -6.7), .045)
        for x, y, r in ((.45, .35, .34), (.45, -.45, .34), (1.15, 0, .3)):
            m.jet(x, y, 4.95, r, "hot")


def eclipse_runner(m):
    m.body([sec(-4.4, .08, .06, -.1), sec(-3, .5, .3, -.05), sec(-1.2, 1, .66, 0, top=.6), sec(.8, 1.7, .8, .05, top=.65), sec(2.4, 1.6, .7, .05)], size=.8, lit="cy", p=.08)
    m.rings("glass", [sec(-2.2, .12, .08, .16, n=10), sec(-1.5, .46, .42, .26, n=10), sec(-.5, .5, .5, .38, n=10), sec(.6, .2, .14, .44, n=10)], thr=80)
    for _ in m.sides():
        m.fin("gun", [(.5, .1, -1.1), (.7, .1, 2.2)], [(4.2, -.1, 1.7), (4, -.1, 2.7)], .24)
        m.fin("gun", [(.45, 0, -2.4), (.5, 0, -.9)], [(1.9, 0, -.9), (1.8, 0, -.4)], .1)
        m.fin("gun", [(.62, .4, .9), (.62, .4, 2.6)], [(1, 1.6, 2.6), (1, 1.6, 3.2)], .12, edge="cy")
        with m.at(4.15, -.12, 1.2):
            m.body([sec(-2.6, .1, .1), sec(-1.4, .3, .32), sec(1, .36, .4), sec(1.8, .2, .24)], size=.6)
            m.tube("cy", [(.2, .02, -.4), (.2, .02, 1)], .03, 5)
        m.rod("met", (2.5, -.2, .8), (2.5, -.2, -1.5), .05)
        m.box("blk", .3, .2, 1.6, .05)
        with m.at(2.5, -.3, .4):
            m.box("blk", .3, .3, 1.5, .06)
        m.jet(.52, .05, 2.5, .42, l=2)


def planet_breaker(m):
    f = [sec(-8.6, 2.4, 2.2, -.2, .4), sec(-7.4, 3, 2.6, -.1, .4), sec(-4, 3.5, 2.7, 0, .4), sec(0, 4.3, 2.9, .1, .4), sec(4.5, 5.5, 3.2, .2, .4), sec(8, 5.6, 3.2, .2, .4)]
    m.body(f, size=1.4, h=.1, lit="vio", p=.13, tech=.12)
    with m.at(0, -.2, -8.6, -X90):
        m.lathe("blk", [(1.35, -.2), (1.5, .2), (1.4, .5), (1.1, .5), (.95, .1), (0, 0)], 20)
        m.torus("cy", 1.24, .07, 20, 6)
        m.lathe("cy", [(.85, .1), (.5, .2), (0, .55)], 16)
        with m.at(0, .5):
            m.torus("met", 1.25, .1, 20, 6)
        for _ in m.around(8, 1.62):
            m.box("gun", .34, .8, .3, .05)
    for s in m.sides():
        with m.at(.52, 1.3, -2.6, .045):
            m.armor(.6, .55, 9.6, size=1, tech=.2, b=.06, ph=.05)
        with m.at(2.5, -.9, 3.6):
            m.armor(1.3, 1.5, 8, t=.75, u=.92, size=1.2, lit="vio", p=.3, tech=.12)
        for z in (-5.2, -2.6, .4):
            m.gun(1.3 + (z + 5) * .06, 1.35 + (z + 5) * .03, z, .8)
        for x, y, r in ((.75, .9, .62), (.75, -.6, .62), (2.1, .2, .7)):
            m.jet(x, y, 8, r)
    m.box("cy", .22, 1.62, 8.6, .02)
    with m.at(0, 1.42, -2.8, .045):
        m.box("cy", .2, .2, 9, .02)
    for w, h, d, y, z in ((3.4, 1.1, 5, 1.7, 5.2), (2.6, 1, 3.4, 2.8, 5.7), (1.7, 1.3, 2, 3.8, 6), (2.6, .7, 1.3, 5.1, 6.1)):
        with m.at(0, y, z):
            m.armor(w, h, d, t=.85, u=.88, size=.9, lit="vio", p=.45, tech=.2, b=.07, ph=.05)
    for x, h in ((-.5, 1.6), (.2, 2.3), (.6, 1.2)):
        m.rod("met", (x, 5.7, 6.2), (x, 5.7 + h, 6.3), .04)


def mule_courier(m):
    m.body([sec(-3.1, 1.25, 1.2, 0, .5), sec(-2.6, 1.7, 1.6, 0, .5), sec(2.2, 1.7, 1.6, 0, .5), sec(2.7, 1.3, 1.25, 0, .5)], size=.7, lit="cy", p=.14, tech=.1)
    with m.at(0, 0, -3.1, -X90):
        m.lathe("blk", [(.55, -.1), (.66, .12), (.6, .22), (.46, .16), (.4, 0), (0, 0)], 16)
        m.torus("cy", .5, .05, 16, 5)
        m.lathe("cy", [(.34, .02), (0, .12)], 12)
        for _ in m.around(6, .2):
            m.box("met", .05, .1, .3, 0)
    for i in range(7):
        z = -2 + i * .62
        with m.at(0, 0, z, X90, 0, 0):
            m.lathe("gun", [(1.0, -.16), (1.06, -.1), (1.06, .1), (1.0, .16), (.8, .16), (.8, -.16), (1.0, -.16)], 12, TAU * .5, start=math.pi)
        if i % 2:
            with m.at(0, 1.0, z):
                m.bits([(-.3, 0, .2), (.3, 0, .2), (.3, 0, -.2), (-.3, 0, -.2)], 3)
    for _ in m.sides():
        with m.at(.95, -.5, 0):
            m.armor(.4, .5, 3.6, size=.7, lit="cy", p=.3, b=.05, ph=.03)
        m.jet(.38, .3, 2.75, .28, "hot")
        m.jet(.38, -.32, 2.75, .28, "hot")
    m.fin("gun", [(0, -.7, .6), (0, -.7, 1.8)], [(0, -1.3, 1.4), (0, -1.3, 1.9)], .14)


def _container(m, w, h, d, mat):
    m.box("blk", w, h, d, .04)
    for _ in m.sides():
        q = [V((w / 2, .06, d / 2 - .06)), V((w / 2, .06, -d / 2 + .06)), V((w / 2, h - .06, -d / 2 + .06)), V((w / 2, h - .06, d / 2 - .06))]
        F = m.frame(q)
        n = 5
        for i in range(n):
            a, b = i / n, (i + .72) / n
            m.plate(mat, [F(a, 0), F(b, 0), F(b, 1), F(a, 1)], .01, .05, .03)
    m.plate(mat, [(-w / 2, h, d / 2), (w / 2, h, d / 2), (w / 2, h, -d / 2), (-w / 2, h, -d / 2)], .05, .04)


def atlas_hauler(m):
    m.body([sec(-6.8, 1, .7, -.4), sec(-6.1, 2, 1.6, -.2, top=.7), sec(-4.6, 2.5, 2.2, 0), sec(-3.9, 2.4, 2.1, 0)], size=.8, h=.06, lit="cy", p=.2, tech=.1)
    m.slits([(-.8, .32, -6.12), (.8, .32, -6.12), (.8, .62, -5.6), (-.8, .62, -5.6)][::-1], "cy", .08, 5, uv=(.05, .95, .1, .9))
    m.box("blk", 1, .1, 9, .05)
    with m.at(0, -.5, .2):
        m.armor(1.1, 1, 8.4, size=1, tech=.2)
    for i in range(4):
        for _ in m.sides():
            for j, y in enumerate((-.95, .1)):
                with m.at(1.12, y, -2.9 + i * 1.9):
                    _container(m, 1.05, .98, 1.75, ("rust", "gun", "tan", "gun")[(i + j) % 4])
    for i in range(5):
        with m.at(0, 0, -3.85 + i * 1.9):
            m.box("met", 3.5, .12, .1, .02)
            with m.at(0, 1.08):
                m.box("gun", 2.6, .16, .16, .03)
    m.body([sec(4.7, 2.6, 2.1, .1), sec(5.2, 3, 2.5, .1), sec(6.6, 2.8, 2.3, .1), sec(7, 2.2, 1.8, .1)], size=.9, h=.06, lit="cy", p=.2, tech=.1)
    with m.at(0, 1.25, 5.8):
        m.armor(1.3, .7, 1.2, t=.8, size=.6, lit="cy", p=.6, b=.05, ph=.04)
    m.rod("met", (.3, 1.9, 5.8), (.3, 3, 5.9), .03)
    m.rod("met", (-.2, 1.9, 6), (-.2, 2.6, 6), .03)
    for _ in m.sides():
        m.jet(.65, .1, 7.05, .5)
        m.box("cy", .1, .1, .1, 0)


def deep_vault_ark(m):
    m.body([sec(-7, 3, 3, 0, .55), sec(-6.6, 3.5, 3.5, 0, .55), sec(6, 3.5, 3.5, 0, .55), sec(6.6, 2.8, 2.8, 0, .55)], size=1.5, h=.1, lit="cy", p=.1, tech=.06)
    for z in (-6.2, -2.9, .5, 3.9):
        m.body([sec(z - .32, 3.75, 3.75, 0, .55), sec(z - .22, 4, 4, 0, .55), sec(z + .22, 4, 4, 0, .55), sec(z + .32, 3.75, 3.75, 0, .55)], "blk", "gold", size=1.2, h=.05, tech=.12)
    with m.at(0, 0, -7, -X90):
        m.lathe("gold", [(1.4, -.1), (1.5, .14), (1.3, .24), (1.16, .12), (1.0, .12)], 24)
        m.lathe("blk", [(1.2, 0), (1.0, .1), (0, .1)], 24)
        m.torus("hot", 1.08, .035, 24, 5)
        for _ in m.around(8):
            with m.at(0, .08, .62):
                m.box("gold", .12, .12, .62, .03)
        m.cyl("gold", .34, .26, .3, 12)
        m.cyl("hot", .12, .12, .34, 8)
        for _ in m.around(12, 1.42):
            m.cyl("met", .07, .07, .28, 6, .01)
    for _ in m.sides():
        m.tube("cy", [(1.82, .1, -2.3), (1.82, .1, -.1)], .04, 5)
        m.tube("cy", [(1.82, .1, 1.1), (1.82, .1, 3.3)], .04, 5)
    for i in range(6):
        a = i / 6 * TAU + .5
        m.jet(math.cos(a) * .95, math.sin(a) * .95, 6.6, .4)
    m.jet(0, 0, 6.7, .4)


def harvest_reclaimer(m):
    m.body([sec(-2.2, 1.7, 1.2, .3), sec(-1.4, 2.6, 1.9, .2), sec(1.6, 2.9, 2.1, .1), sec(3.2, 2.2, 1.5, .1)], size=.8, h=.07, lit="cy", p=.14, tech=.16)
    with m.at(0, 1.05, .9):
        m.armor(1.7, .6, 2.6, t=.8, size=.7, lit="cy", p=.3, tech=.3, ph=.05)
    m.gun(.3, 1.6, .6, .7)
    for s in m.sides():
        with m.at(1.42, .1, .7, 0, 0, -X90):
            m.cyl("blk", .85, .8, .3, 18)
            with m.at(0, .28):
                m.torus("cy", .56, .06, 18, 5)
                m.torus("met", .74, .07, 18, 5)
                m.cyl("cy", .22, .18, .08, 10)
        # Greifarme
        a, b, c = V((1.1, .1, -1.6)), V((2.3, .7, -2.9)), V((1.9, -.4, -4.2))
        for p in (a, b, c):
            with m.at(*p, 0, 0, X90):
                with m.at(0, -.22):
                    m.cyl("met", .26, .26, .44, 10)
        m.beam("gun", a, b, .34, .42)
        m.beam("gun", b, c, .26, .34)
        m.tube("blk", [a + V((0, .3, 0)), (a + b) / 2 + V((0, .5, 0)), b + V((0, .3, 0))], .05, 5, 4)
        for q in (-.35, 0, .35):
            m.beam("met", c, c + V((q - .15, -.35, -.55)), .1, .16)
            m.beam("met", c + V((q - .15, -.35, -.55)), c + V((q * .5 - .4, -.75, -.7)), .07, .1)
        m.jet(.7, .25, 3.25, .42)
        m.jet(1.25, -.15, 3.1, .3)
    with m.at(0, -.1, -2.3, -X90):
        m.lathe("blk", [(.6, -.1), (.72, .16), (.55, .22), (.4, .05), (0, .05)], 16)
        m.lathe("cy", [(.4, .07), (0, .2)], 12)


def veil_probe(m):
    m.body([sec(-3.6, .1, .08, 0), sec(-2.2, .8, .5, 0, top=.6), sec(-.4, 1.4, .95, .05, top=.6), sec(1.4, 1.25, .85, .05, top=.7), sec(2.5, .8, .55, .05)], size=.65, lit="cy", p=.16, tech=.08)
    for _ in m.sides():
        with m.at(.72, .05, 0, 0, 0, -X90 + .15):
            m.lathe("blk", [(.66, 0), (.7, .1), (.6, .2), (.48, .1), (0, .1)], 18)
            m.torus("cy", .54, .04, 18, 5)
            m.lathe("cy", [(.26, .12), (0, .2)], 10)
            for _ in m.around(6, .4, y=.1):
                m.box("met", .05, .08, .22, 0)
        P = [V((.5, -.1, -1.4)), V((1.7, -.2, -.6)), V((2.4, -.15, 1)), V((2.2, .1, 2.8)), V((1.5, .3, 4))]
        W = [.35, .6, .62, .4, .06]
        q = []
        for p, w in zip(P, W):
            q.append([p + V((-w * .5, 0, 0)), p + V((0, -.1 - w * .1, 0)), p + V((w * .5, 0, 0)), p + V((0, .1 + w * .1, 0))])
        m.rings("blk", [r[::-1] for r in q], thr=30)
        for a, b in zip(q, q[1:]):
            m.clad([a[3], a[2], b[2], b[3]][::-1], "gun", .7, .03, .03)
            m.clad([a[0], a[3], b[3], b[0]][::-1], "gun", .7, .03, .03)
        m.tube("cy", [p + V((w * .52, 0, 0)) for p, w in zip(P[1:4], W[1:4])], .025, 5, 4)
        m.jet(.3, .08, 2.55, .24)
    for x, h in ((-.2, .8), (.1, 1.2), (.3, .6)):
        m.rod("met", (x, .5, .2), (x, .5 + h, .3), .02, 5)


def spark_drone(m):
    m.body([sec(-2.6, .06, .05, -.05), sec(-1.6, .7, .5, 0, top=.6), sec(-.2, 1.3, .9, .05, top=.6), sec(1, 1.2, .8, .05, top=.6), sec(1.9, .6, .4, .05)], size=.55, alt=("blk", .3), lit="vio", p=.25)
    m.ball("vio", .001, 4)
    with m.at(0, .2, -1.05, 0, 0, 0, (.42, .3, .62)):
        m.ball("glass", 1, 12)
        m.ball("vio", .72, 10)
    for _ in m.sides():
        m.fin("gun", [(.4, .1, -.9), (.5, .1, 1.5)], [(1.9, -.25, 1.4), (1.7, -.25, 2.3)], .16, edge="vio")
        m.fin("gun", [(.3, .35, .3), (.3, .35, 1.6)], [(.65, 1, 1.6), (.65, 1, 2.1)], .08, edge="vio")
        m.jet(.3, .05, 1.85, .22, "vio")
        m.tube("vio", [(.5, .3, -.6), (.6, .34, .4), (.5, .3, 1.2)], .025, 5, 3)


def solar_skiff(m):
    m.body([sec(-4.2, 1, 1, 0, .5), sec(-3.7, 1.7, 1.7, 0, .5), sec(-2.2, 1.9, 1.9, 0, .5), sec(-1.9, 1.5, 1.5, 0, .5)], size=.6, lit="cy", p=.3, tech=.12)
    m.slits([(-.4, -.25, -4.2), (.4, -.25, -4.2), (.4, .3, -4.2), (-.4, .3, -4.2)][::-1], "cy", .06, 4, 2, (.05, .95, .1, .9))
    m.body([sec(-1.9, 1.3, 1.3, 0, .5), sec(3, 1.3, 1.3, 0, .5)], size=.7, tech=.2)
    for i in range(4):
        z = -1.3 + i * 1.12
        for x in (-.52, .52):
            with m.at(x, .62, z):
                _container(m, .98, .6, 1, ("rust", "tan")[(i + (x > 0)) % 2])
        for _ in m.sides():
            with m.at(1, -.65, z):
                _container(m, .6, 1, 1, ("gun", "tan", "rust", "gun")[i])
        with m.at(0, 0, z + .56, X90):
            m.tubeh("met", 1.12, .98, .1, 16, .02)
    m.body([sec(3, 1.6, 1.6, 0, .5), sec(3.3, 2.1, 2.1, 0, .5), sec(4.2, 1.9, 1.9, 0, .5)], size=.6, lit="cy", p=.25, tech=.15)
    for _ in m.sides():
        m.jet(.45, .45, 4.25, .32)
        m.jet(.45, -.45, 4.25, .32)
        m.fin("sol", [(1.1, .1, 3.2), (1.1, .1, 4.1)], [(3.4, .4, 3.7), (3.4, .4, 4.3)], .08)


def seed_ark(m):
    m.body([sec(-7.2, .9, .4, -.1, top=.8), sec(-6.2, 2.4, 1, 0, top=.75), sec(-4.4, 3, 1.4, .1, top=.7), sec(-2.8, 2.2, 1.3, .1, top=.7), sec(-2, 1.4, 1.1, .1)], mat="hull", size=.8, h=.05, lit="cy", p=.22, tech=.05)
    m.slits([(-.8, .12, -6.9), (.8, .12, -6.9), (.9, .4, -6.35), (-.9, .4, -6.35)][::-1], "cy", .1, 6, uv=(.04, .96, .1, .9))
    m.body([sec(-2, 1.6, 1.4, .1), sec(-1, 2.2, 1.9, .1), sec(2.6, 2.4, 2, .1), sec(5.2, 1.9, 1.6, .1)], mat="hull", size=.9, h=.06, lit="cy", p=.16, tech=.12)
    with m.at(0, 1, 1.4):
        m.armor(1.4, .7, 3.4, mat="hull", t=.8, size=.8, lit="cy", p=.4, tech=.2, ph=.05)
    # Schuessel und Sender
    m.cyl("met", .12, .1, 2.6, 8)
    with m.at(0, 2.2, -.4, -.35, 0, 0):
        m.lathe("blk", [(0, 0), (.5, .06), (1.1, .3), (1.5, .62), (1.44, .66), (1, .38), (.4, .14), (0, .1)], 24)
        m.torus("cy", .9, .03, 24, 5)
        with m.at(0, .62):
            m.torus("cy", 1.48, .04, 24, 5)
        m.rod("met", (0, 0, 0), (0, 1, 0), .03)
        with m.at(0, 1):
            m.ball("cy", .1, 8)
    with m.at(0, -.9, .8, math.pi):
        m.lathe("blk", [(.9, -.2), (1, .1), (.8, .3), (.6, .2), (0, .2)], 18)
        m.torus("cy", .8, .06, 18, 5)
        m.lathe("cy", [(.5, .22), (0, .4)], 12)
    for _ in m.sides():
        with m.at(1.25, .1, .3, 0, 0, -X90):
            m.cyl("hull", 1, .94, .3, 20)
            with m.at(0, .28):
                m.torus("cy", .7, .06, 20, 5)
                m.torus("met", .88, .07, 20, 5)
                for _ in m.around(8, .42):
                    m.box("met", .07, .08, .4, 0)
                m.cyl("cy", .18, .14, .1, 10)
        m.fin("hull", [(1, -.2, 2.8), (1, -.2, 4.8)], [(3.1, -.5, 4.2), (3.1, -.5, 5.2)], .14, edge="cy")
        with m.at(1.35, .4, 3.7):
            m.body([sec(-1.4, .6, .6), sec(-1, .9, .85), sec(1.4, .9, .85), sec(1.9, .7, .65)], mat="hull", size=.7, lit="cy", p=.2)
        m.jet(1.35, .4, 5.6, .34)
        m.jet(.45, .1, 5.25, .4)
    for x, h in ((-.3, 1.2), (.2, 1.7), (.5, .9)):
        m.rod("met", (x, .7, -4), (x, .7 + h, -3.9), .025, 5)


def drydock(m):
    """Orbitale Werft: Nabe, Wohnring, Dockarme, Solarfluegel."""
    for y, r, h in ((-9, 1.3, 2.4), (-6.4, 2.1, 4.4), (-1.8, 2.7, 3), (1.4, 2.1, 4), (5.6, 3.2, 1.8)):
        with m.at(0, y):
            m.cyl("blk", r, r, h, 16, .2)
            for i in m.around(16, 0):
                a = math.pi / 16
                x, z = math.sin(a) * r * .97, math.cos(a) * r * 1.0
                m.clad([V((-x, .15, z)), V((x, .15, z)), V((x, h - .15, z)), V((-x, h - .15, z))], "hull", 1.2, .08, .04, lit="cy", p=.28, tech=.1)
    with m.at(0, 7.4):
        m.ball("hull", 2.8, 20, 0, 1, .5)
        m.cyl("met", .16, .1, 6, 8)
        m.torus("cy", 2.9, .07, 28, 5)
    with m.at(0, 13.4):
        m.ball("red", .26, 8)
    with m.moving("ring", 0, 0, 0):
        m.lathe("blk", [(8.4, -.7), (9.8, -.7), (10.2, 0), (9.8, .7), (8.4, .7), (8, 0), (8.4, -.7)], 48)
        for i in m.around(48):
            a = TAU / 96
            f = lambda r, y, s: V((math.sin(a) * r * s, y, math.cos(a) * r))
            m.plate("hull", [f(9.8, .7, -1), f(9.8, .7, 1), f(8.4, .7, 1), f(8.4, .7, -1)], .05, .08)
            m.plate("hull", [f(8.4, -.7, -1), f(8.4, -.7, 1), f(9.8, -.7, 1), f(9.8, -.7, -1)], .05, .08)
            if i % 3:
                m.plate("hull", [f(10.2, 0, -1), f(10.2, 0, 1), f(9.8, .7, 1), f(9.8, .7, -1)], .05, .06)
            m.slits([f(9.8, -.7, -1), f(9.8, -.7, 1), f(10.2, 0, 1), f(10.2, 0, -1)], "cy" if i % 6 == 0 else "win", .05, 3, uv=(.08, .92, .3, .75))
        for _ in m.around(4):
            m.beam("gun", (0, 0, 2), (0, 0, 8.3), .7, .7)
            for z in (3.5, 5, 6.5):
                with m.at(0, -.42, z):
                    m.box("blk", .9, .84, .3, .05)
    for k in range(2):
        with m.at(0, 0, 0, 0, k * math.pi):
            m.beam("met", (1.2, -7.8, 0), (13, -7.8, 0), .35)
            for i in range(4):
                for s in (-1, 1):
                    with m.at(3.6 + i * 2.7, -7.8, s * 2.4):
                        m.box("sol", 2.4, .08, 4, .02)
                        m.box("met", .1, .12, 4.2, .02)
            # Dockarm
            with m.at(0, 3, 0, 0, X90):
                m.beam("gun", (2, 0, 0), (7.5, 0, 0), .8, .6)
                for x in (4.2, 6.8):
                    m.beam("met", (x, 0, -1.6), (x, 0, 1.6), .3)
                    for z in (-1.6, 1.6):
                        m.beam("met", (x, 0, z), (x, -1.4, z), .2)
                        with m.at(x, -1.5, z):
                            m.ball("cy", .13, 6)


SHIPS = {f.__name__: f for f in (falcon_interceptor, ironclad_frigate, eclipse_runner, planet_breaker, mule_courier, atlas_hauler, deep_vault_ark, harvest_reclaimer, veil_probe, spark_drone, solar_skiff, seed_ark, drydock)}


def make(name):
    m = Model(sum(map(ord, name)))
    SHIPS[name](m)
    return m
