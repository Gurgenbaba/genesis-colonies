"""Moebel der 3D-Raeume (static/v2/halls.js): Halle, Sockel, Kisten, Saeulen, Schirme, Ratstisch.
Vorderseite zeigt nach +z. Material "cy" wird im Spiel je nach Raum und Zustand umgefaerbt."""

import math

from kit import TAU, X90, Model, V


def hall(m):
    """Rundes Deck mit Rippen, offener Blick ins All nach hinten."""
    m.ngon("blk", 24, 37, 1.0, .2)
    with m.at(0, 1.0):
        for r0, r1, n, mat in ((0, 7.4, 8, "gun"), (7.8, 15.4, 16, "gun"), (15.8, 25.4, 24, "blk"), (25.8, 35.6, 32, "gun")):
            for i in range(n):
                a, b = i / n * TAU, (i + 1) / n * TAU
                m.clad([V((math.sin(a) * r0, 0, math.cos(a) * r0)), V((math.sin(b) * r0, 0, math.cos(b) * r0)), V((math.sin(b) * r1, 0, math.cos(b) * r1)), V((math.sin(a) * r1, 0, math.cos(a) * r1))], mat, 3.4, .06, .07, .97, ("blk", .1), tech=.03) if r0 else m.emit(mat, [V((0, .05, 0)), V((math.sin(a) * r1, .05, math.cos(a) * r1)), V((math.sin(b) * r1, .05, math.cos(b) * r1))], [(0, 1, 2)])
        for r in (7.6, 15.6, 25.6):
            m.torus("cy", r, .07, 72, 4, sy=.6)
    for i in range(13):  # Rippen von links ueber hinten nach rechts
        a = math.radians(-60 + i * 25)
        with m.at(-math.cos(a) * 35.4, 1, -math.sin(a) * 35.4, 0, X90 + a):
            m.beam("gun", (0, 0, 0), (0, 13, .6), 1.7, 1.5, .15)
            m.beam("gun", (0, 13, .6), (0, 21, 6.5), 1.5, 1.3, .15)
            m.beam("blk", (0, 21, 6.5), (0, 24, 15), 1.2, 1.1, .12)
            m.beam("cy", (0, 1.4, .92), (0, 12.4, 1.45), .16, .1, 0)
            for y in (3, 7.4, 11.6):
                with m.at(0, y, .2):
                    m.box("blk", 2.3, .7, 1.9, .1)
            with m.at(0, 0, .6):
                m.armor(3.2, 2.2, 2.6, size=1.4, lit="cy", p=.12, tech=.08)
    for y, r, t in ((3.0, 35.5, .34), (13.8, 35.2, .42), (22.0, 28.6, .5)):
        with m.at(0, y):
            m.torus("gun", r, t, 72, 6, math.radians(300), math.radians(120))
    with m.at(0, 24.6):
        m.tubeh("gun", 21.5, 19.6, .9, 48, .12)
        with m.at(0, -.12):
            m.torus("wht", 20.5, .14, 72, 4)


def plinth(m):
    m.ngon("blk", 8, 2.3, .5, .08, .94)
    with m.at(0, .5):
        m.ngon("gun", 8, 2.0, .7, .08, .84)
        with m.at(0, .7):
            m.ngon("blk", 8, 1.6, .16, .04)
            m.torus("cy", 1.42, .06, 32, 4, sy=1)
    for _ in m.around(4, 1.86, y=.55):
        m.box("cy", .5, .1, .12, 0)


def crate(m):
    m.armor(3.6, 2.7, 2.9, size=1.3, tech=.08, b=.14, lit="cy", p=.04)
    for x in (-1.72, 1.72):
        for z in (-1.38, 1.38):
            with m.at(x, 0, z):
                m.box("blk", .42, 2.9, .42, .08)
    with m.at(0, 2.72):
        m.box("blk", 3.7, .16, .4, .04)
        with m.at(0, .1):
            m.box("cy", 1.6, .1, .16, 0)
    with m.at(0, .3, 1.52):
        m.box("blk", 2.7, 2.1, .16, .05)


def capsule(m):
    m.cyl("blk", 1.5, 1.4, .4, 24, .06)
    with m.at(0, .4):
        m.cyl("gun", 1.32, 1.24, .35, 24, .06)
        m.torus("cy", 1.3, .05, 32, 4)
        with m.at(0, .35):
            m.cyl("glass", 1.12, 1.12, 3.1, 28, 0)
        with m.at(0, 3.45):
            m.cyl("gun", 1.26, 1.3, .3, 24, .06)
            with m.at(0, .3):
                m.cyl("blk", 1.1, .7, .3, 24, .05)
                m.torus("cy", 1.16, .05, 32, 4)
    for _ in m.around(4, 1.28, .4):
        m.beam("met", (0, .4, 0), (0, 3.9, 0), .1)


def column(m):
    """Podest-Saeule, Hoehe 1: wird nach Wert gestreckt."""
    m.box("blk", 2.6, 1, 2.6, .02)
    for a in range(4):
        with m.at(0, 0, 0, 0, a * X90):
            with m.at(0, .03, 1.3):
                m.box("gun", 1.0, .94, .1, .01)
            for x in (-.72, .72):
                with m.at(x, .03, 1.3):
                    m.box("cy", .1, .94, .07, 0)


def cap(m):
    m.box("gun", 3.0, .36, 3.0, .08)
    with m.at(0, .36):
        m.box("blk", 2.7, .1, 2.7, .03)
        m.torus("cy", 1.1, .05, 32, 4)


def orb(m):
    """Knoten der Sternkarte."""
    m.ball("cy", .62, 14)
    with m.moving("cage"):
        for k, (rx, rz) in enumerate(((0, 0), (X90, 0), (.8, .8))):
            with m.at(0, 0, 0, rx, 0, rz):
                m.torus("gun", 1.12 + k * .13, .07, 32, 5)
        for _ in m.around(3):
            with m.at(0, 0, 1.12):
                m.box("met", .3, .3, .22, .04)


def screen(m):
    """Schwebender Schirm, Bildflaeche 5.2 x 3.2."""
    for y in (-1.72, 1.72):
        with m.at(0, y - .11, 0):
            m.box("gun", 5.7, .22, .3, .05)
    for x in (-2.76, 2.76):
        with m.at(x, -1.7, 0):
            m.box("gun", .22, 3.4, .3, .05)
    with m.at(0, -1.62, -.1):
        m.box("blk", 5.4, 3.24, .08, .02)
    for x in (-2.2, 2.2):
        with m.at(x, -2.0, 0):
            m.box("cy", .9, .1, .2, 0)
    with m.at(0, -2.3, -.1):
        m.box("blk", 1.4, .5, .5, .08)


def table(m):
    m.cyl("blk", 4.6, 4.0, .5, 32, .08)
    with m.at(0, .5):
        m.cyl("gun", 2.6, 3.4, 1.2, 24, .08)
        for _ in m.around(8, 2.95, y=.3):
            m.box("cy", .7, .5, .12, 0)
        with m.at(0, 1.2):
            m.cyl("gun", 5.6, 5.9, .4, 40, .08)
            with m.at(0, .4):
                m.tubeh("blk", 5.8, 4.7, .16, 40, .04)
                m.torus("cy", 4.62, .08, 64, 4)
                m.cyl("blk", 4.5, 4.5, .06, 40, 0)


def seat(m):
    m.ngon("blk", 8, 1.5, .4, .06, .92)
    with m.at(0, .4):
        m.cyl("gun", .5, .4, .8, 12)
        with m.at(0, .8):
            m.armor(2.2, .5, 2.0, size=.9, b=.08)
            with m.at(0, .4, -.85):
                m.armor(2.3, 3.6, .5, t=.62, u=.8, size=1.0, b=.1, sz=-.3)
                with m.at(0, .5, .32):
                    m.box("cy", .16, 2.4, .06, 0)
            for x in (-1.15, 1.15):
                with m.at(x, .3, .1):
                    m.box("gun", .34, .7, 1.7, .06)


def console(m):
    m.armor(5.4, 1.5, 1.7, t=.94, size=1.2, lit="cy", p=.1, tech=.1)
    with m.at(0, 1.5, .1, .5):
        m.box("blk", 5.0, .16, 1.5, .04)
        for i in range(5):
            with m.at(-1.9 + i * .95, .16, 0):
                m.box("cy" if i % 2 else "wht", .7, .03, .9, 0)


DECK = {f.__name__: f for f in (hall, plinth, crate, capsule, column, cap, orb, screen, table, seat, console)}


def make(name):
    m = Model(sum(map(ord, name)))
    DECK[name](m)
    return m
