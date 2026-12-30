"""Die vier Titanen nach den Bildern in static/img/bosses. Kopf zeigt nach -z, oben ist +y.

Nur der Uralte Leviathan hat Fluegel. Der Planetenfresser ist ein Wurm mit Kiefer und Schweif,
das KI-Nexus eine Maschinenkugel im Ring, der Leerentitan ein gepanzerter Riese.
Bewegte Teile (Fluegel, Kiefer, Schweif, Ringe, Arme) sind eigene Gruppen; ihre Wurzel steckt
tief im Koerper, damit beim Bewegen nie eine Luecke entsteht."""

import math

from kit import TAU, X90, Model, V
from rig import Rig, ease
from skin import Path, Skin, ball, blade, coat, eye, scale_plate, tooth, vein


def at(m, fn, name, piv):
    """Teil in Weltkoordinaten bauen, aber relativ zum Drehpunkt speichern."""
    with m.moving(name, *piv):
        with m.at(-piv[0], -piv[1], -piv[2]):
            fn()


def crest(m, skin, path, t0, t1, n, size, mat="plate", lean=0.9, pair=0.0):
    """Rueckenkamm: Klingen, die aus der Haut wachsen und nach hinten zeigen."""
    for i in range(n):
        t = t0 + (t1 - t0) * i / max(1, n - 1)
        p, (x, y, d), _ = path.at(t)
        h = size(i / max(1, n - 1)) * m.r.uniform(0.8, 1.2)
        for s in ((-1, 1) if pair else (0,)):
            q, nn = skin.first(p, y + x * s * pair)
            if q is None:
                continue
            up = (y + x * s * pair * 1.1).normalized()
            blade(m, mat, q - up * h * 0.25, q + up * h + d * h * lean, h * 0.62, h * 0.14, d, 0.1)


# ---------- Uralter Leviathan ----------
def crystal_wing(m, g, s, k):
    """Schwinge, flach ausgebreitet gebaut: Panzerarm mit vier Gelenken, sechs Finger aus Kristallfedern, dazwischen gespannte Haut."""
    r = m.r
    arm = [V((s * x, y, z)) for x, y, z in ((1.2, 1.0, -0.6), (4.0, 1.3, -1.9), (7.7, 1.35, -1.6), (10.0, 1.3, -0.4), (11.5, 1.25, 1.2))]
    thick = ((1.3, 1.5), (1.05, 1.1), (0.72, 0.78), (0.46, 0.5), (0.15, 0.16))
    names = [n + k for n in ("wing", "elbow", "wrist", "tip")]
    bend = g.limb(names, "chest", arm)
    m.wt = (bend, False)
    path = Path([(*a, *t) for a, t in zip(arm, thick)], up=(0, 0, -1), n=6)
    shapes = [path.mesh(18)]
    a, b = V((s * 1.5, 1.9, -0.9)), arm[1].lerp(arm[2], 0.45) + V((0, 0.35, 0))
    shapes.append(Path([(*a, 0.6, 0.6), (*a.lerp(b, 0.45), 0.72, 0.62), (*b, 0.2, 0.2)], n=5).mesh(12))  # Schultermuskel
    a, b = V((s * 1.6, 0.1, -0.7)), arm[1].lerp(arm[2], 0.3) - V((0, 0.3, 0))
    shapes.append(Path([(*a, 0.6, 0.7), (*a.lerp(b, 0.5), 0.62, 0.66), (*b, 0.18, 0.18)], n=5).mesh(12))  # Flugmuskel, zieht den Schlag nach unten
    sk = Skin(shapes, 0.12, 3, 2300, 0.14, 0.7, seed=3 + s)
    sk.put(m, "hide", 80)
    coat(m, sk, path, 0.2, 0.95, 12, 6, "plate", 0.13, 0.2, 0.6, math.radians(5), math.radians(175), skip=0.02, alt=("plate2", 0.35))
    with m.level(1):
        coat(m, sk, path, 0.24, 0.95, 11, 3, "plate2", 0.1, 0.14, 0.5, math.radians(200), math.radians(340), skip=0.08, alt=("plate", 0.4))
    for i in range(9):  # Dornen an der Vorderkante, am Handgelenk eine Kralle
        p, (x, y, d), _ = path.at(0.22 + i * 0.085)
        q, _ = sk.first(p, y)
        if q:
            blade(m, "plate" if i % 2 else "plate2", q - y * 0.2, q + y * (1.05 - i * 0.07) + d * 0.8, 0.34, 0.12, d)
    p, (x, y, d), _ = path.at(0.62)
    blade(m, "horn", p + y * 0.4, p + y * 2.0 - d * 0.5 + V((0, 0.25, 0)), 0.3, 0.2, d, -0.25, 5)
    # Finger
    F = []
    for i, (t, dx, dz, l) in enumerate(((0.2, 0.1, 1, 5.6), (0.4, 0.26, 1, 7.4), (0.57, 0.45, 1, 8.7), (0.72, 0.7, 0.9, 8.4), (0.86, 0.95, 0.62, 7.0), (0.97, 1, 0.3, 4.8))):
        p, _, _ = path.at(t)
        d = V((s * dx, -0.03, dz)).normalized()
        e = p + d * l * r.uniform(0.96, 1.05)
        near = m.bones[max(bend(p), key=lambda q: q[1])[0]][0]
        n = "ray%s%d" % (k, i)
        F.append((p, d, e, g.limb([n + "a", n + "b"], near, [p, p.lerp(e, 0.5), e]), near))
    for i, (p, d, e, wt, _) in enumerate(F):
        side, l = V((d.z * s, 0, -d.x * s)), (e - p).length
        with m.bound(wt):
            blade(m, "shard", p, e, 0.82, 0.19, side, 0.03, 6, "vein" if i % 2 else None, 0.05, 0.35)
            blade(m, "shard", p + V((0, 0.16, 0)) + side * 0.35, p.lerp(e, 0.8) + side * 1.0 + V((0, 0.22, 0)), 0.62, 0.14, side, 0.02, 5, None, 0.05, 0.35)
            blade(m, "shard2", p + V((0, 0.24, 0)), p.lerp(e, 0.6) - side * 0.35 + V((0, 0.3, 0)), 0.44, 0.12, side, 0, 5, None, 0.05, 0.25)
            blade(m, "shard2", p - V((0, 0.2, 0)), p.lerp(e, 0.66) - side * 0.5 - V((0, 0.2, 0)), 0.52, 0.12, side, 0, 5, None, 0.05, 0.25)
            m.tube("vein", [p.lerp(e, q) + V((0, 0.24 - 0.1 * q, 0)) for q in (0, 0.2, 0.45, 0.72)], lambda t: 0.085 * (1 - t * 0.7), 4)
    top = lambda w: max(w, key=lambda q: q[1])[0]  # noqa: E731
    for i in range(6):  # Haut: Feld 0 reicht vom Rumpf zum ersten Finger
        p1, d1, e1, w1, near = F[i]
        if i:
            p0, d0, e0, w0, near = F[i - 1]
        else:
            p0, e0 = V((s * 1.2, 0.75, -0.2)), V((s * 0.9, 0.45, 6.2))
            w0 = lambda p: [(g.id["chest"], 1)] if p.z < 0.7 else [(g.id["s%d" % min(3, 1 + int((p.z - 0.7) / 1.4))], 1)]  # noqa: E731
        c = p0.lerp(p1, 0.5)
        mid = g.bone("skin%s%d" % (k, i), near, c + (d1 if i else V((0, 0, 1))) * 1.5)
        nu, nv = 7, 6
        vs = []
        for lay in (0.04, -0.04):
            for a in range(nv):
                for b in range(nu):
                    u, v = b / (nu - 1), a / (nv - 1) * (0.7 - 0.2 * math.sin(math.pi * b / (nu - 1)))
                    vs.append(p0.lerp(e0, v).lerp(p1.lerp(e1, v), u) + V((0, lay, 0)))
        fs = []
        for a in range(nv - 1):
            for b in range(nu - 1):
                q = (a * nu + b, a * nu + b + 1, (a + 1) * nu + b + 1, (a + 1) * nu + b)
                fs += [q, tuple(nu * nv + x for x in q[::-1])]
        if (vs[fs[0][1]] - vs[fs[0][0]]).cross(vs[fs[0][2]] - vs[fs[0][0]]).y < 0:
            fs = [f[::-1] for f in fs]

        def skin(p, p0=p0, e0=e0, p1=p1, e1=e1, w0=w0, w1=w1, mid=mid):  # Lage quer zum Feld entscheidet, wer zieht
            def dist(a, b):
                q = b - a
                t = max(0, min(1, (p - a).dot(q) / q.length_squared))
                return (a + q * t - p).length
            a, b = dist(p0, e0), dist(p1, e1)
            u = a / max(1e-6, a + b)
            x = max(0, min(1, (1 - abs(2 * u - 1)) * 1.15))
            w = w0(p) if u < 0.5 else w1(p)
            return w if x < 0.02 else [(top(w), 1 - x), (mid, x)]
        with m.bound(skin):
            m.emit("cape", vs, fs, thr=80)
            row = [vs[(nv - 1) * nu + b] for b in range(nu)]
            m.tube("vein", row, 0.045, 4)  # gluehender Saum
            for q in (2, 4):
                m.tube("vein", [vs[a * nu + q] + V((0, 0.02, 0)) for a in range(1, nv)], 0.028, 4)
        if i:  # Zwischenfeder ueber der Naht
            with m.bound(lambda p, a=w0, b=w1: [(top(a(p)), 0.5), (top(b(p)), 0.5)]):
                a, b = p0.lerp(p1, 0.5), e0.lerp(e1, 0.5)
                b = a.lerp(b, 0.82)
                d = (b - a).normalized()
                side = V((d.z * s, 0, -d.x * s))
                blade(m, "shard", a + V((0, 0.1, 0)), b + V((0, 0.12, 0)), 0.72, 0.15, side, 0.02, 5, None, 0.05, 0.35)
                blade(m, "shard2", a + V((0, 0.22, 0)), a.lerp(b, 0.55) + V((0, 0.26, 0)), 0.28, 0.1, side, 0, 4, None, 0.05, 0.2)
    sk.armor(m)
    m.wt = (bend, False)
    P = path.P
    for i in range(7):
        p, _, _ = path.at(0.12 + i * 0.12)
        vein(m, sk, p + V((0, 1, 0)), P[-1] - P[0], 7, 0.42, 0.065, fork=0.35)
        vein(m, sk, p - V((0, 1, 0)), P[-1] - P[0], 7, 0.42, 0.06, fork=0.35)


def flipper(m, s, base, out, w, seed, mat="plate", tris=1500):
    """Panzerflosse: Gelenkkugel, Knochen und Klinge aus Platten."""
    a = V((base[0] * s, base[1], base[2]))
    e = V((out[0] * s, out[1], out[2]))
    mid = a.lerp(e, 0.4)
    p = Path([(*a, w * 0.75, w * 0.62), (*mid, w * 0.85, w * 0.4), (*a.lerp(e, 0.72), w * 0.62, w * 0.24), (*e, 0.08, 0.05)], up=(0, 1, 0), n=6)
    sk = Skin([p.mesh(14), ball(a, w * 0.8)], 0.11, 3, tris, 0.12, 0.8, seed=seed)
    sk.put(m, "hide")
    coat(m, sk, p, 0.14, 0.94, 8, 6, mat, 0.09, 0.13, 0.6, alt=("plate2", 0.3))
    sk.armor(m)
    for i in range(4):
        vein(m, sk, a.lerp(e, 0.08 + i * 0.12) + V((0, 0.6, 0)), e - a, 7, 0.36, 0.05, fork=0.3)


def ancient_leviathan(m):
    """Drachenwal: tragende Schwingen, tiefer Brustkorb, beweglicher Hals, langer Schweif mit Fluke."""
    r, g = m.r, Rig(m)
    g.bone("chest", None, (0, 0.4, -0.8))
    g.bone("rib", "chest", (0, 0.1, -0.2))
    g.bone("neck", "chest", (0, 0.6, -2.7))
    g.bone("head", "neck", (0, 0.75, -4.9))
    g.bone("jaw", "head", (0, 0.05, -5.3))
    back = [1.3 + i * 1.25 for i in range(9)]
    for i, z in enumerate(back):
        g.bone("s%d" % (i + 1), "s%d" % i if i else "chest", (0, 0.05 - 0.05 * i, z))
    names = ["head", "neck", "rib"] + ["s%d" % (i + 1) for i in range(9)]
    spine = g.along(names, [-4.9, -2.7] + back, lambda p: p.z)

    def flesh(p):  # Wangen haengen zwischen Schaedel und Unterkiefer
        w = ease(-4.6, -6.4, p.z) * ease(0.5, -0.8, p.y)
        return [(b, x * (1 - w)) for b, x in spine(p)] + [(g.id["jaw"], w)] if w > 0 else spine(p)
    body = Path([(0, 0.7, -5.3, 1.3, 1.25), (0, 0.65, -4.1, 1.45, 1.5), (0, 0.5, -2.4, 2.1, 2.15), (0, 0.3, -0.6, 2.5, 2.45), (0, 0.1, 1.5, 2.05, 2.0), (0, -0.1, 4.0, 1.5, 1.45)], n=8)
    skull = Path([(0, 0.3, -10.0, 0.34, 0.2), (0, 0.65, -8.7, 1.2, 0.8), (0, 0.95, -7.0, 1.7, 1.15), (0, 0.95, -5.4, 1.75, 1.3), (0, 0.8, -4.3, 1.4, 1.3)], n=8)
    shapes = [body.mesh(26), skull.mesh(22), ball((0, -0.1, -5.2), 1.35)]
    for s in (1, -1):
        shapes += [ball((s * 1.75, 0.9, -0.9), 1.45, (0.95, 1.1, 1.35)), ball((s * 1.55, -0.95, -1.4), 1.25, (0.9, 0.95, 1.7)), ball((s * 1.5, 0.15, -6.0), 0.95, (0.75, 1.1, 1.25))]
        shapes.append(Path([(s * 0.8, 1.35, -9.4, 0.26, 0.22), (s * 1.25, 1.75, -8.0, 0.4, 0.34), (s * 1.55, 1.95, -6.5, 0.46, 0.4), (s * 1.3, 1.8, -4.8, 0.5, 0.45)], n=5).mesh(12))  # Brauenwulst
        shapes.append(Path([(s * 1.0, 1.7, -4.9, 0.55, 0.5), (s * 1.35, 1.7, -3.2, 0.65, 0.6), (s * 1.8, 1.5, -1.4, 0.55, 0.5)], n=5).mesh(12))  # Nackenstrang
        shapes.append(Path([(s * 0.7, -0.45, -5.3, 0.45, 0.4), (s * 0.95, -0.9, -3.6, 0.6, 0.55), (s * 1.3, -1.2, -1.8, 0.5, 0.45)], n=5).mesh(12))  # Kehle
        for i in range(5):  # Rippen
            z, k = 0.2 + i * 0.72, 1 - i * 0.07
            shapes.append(Path([(s * 1.7 * k, 1.2 * k, z - 0.3, 0.15, 0.18), (s * 2.2 * k, 0.1, z, 0.18, 0.22), (s * 1.7 * k, -1.15 * k, z + 0.35, 0.15, 0.18)], up=(0, 0, 1), n=4).mesh(8))
    sk = Skin(shapes, 0.115, 4, 6800, 0.17, 0.55, (1, 1, 0.6), 1)
    m.wt = (flesh, False)
    sk.put(m, "hide", 80)
    coat(m, sk, body, 0.08, 0.98, 10, 7, "plate", 0.22, 0.32, 0.7, 0.15, math.pi - 0.15, alt=("plate2", 0.35))
    with m.level(1):
        for s in (1, -1):
            a = -0.5 if s > 0 else math.pi - 0.15
            coat(m, sk, body, 0.52, 0.98, 8, 2, "plate2", 0.12, 0.16, 0.6, a, a + 0.65, alt=("plate", 0.5), skip=0.1)
    coat(m, sk, body, 0.1, 0.97, 13, 3, "plate2", 0.12, 0.12, 0.35, math.pi * 1.25, math.pi * 1.75, alt=("plate", 0.3))
    m.wt = (g.one("head"), True)
    coat(m, sk, skull, 0.05, 0.86, 7, 5, "plate", 0.17, 0.18, 0.5, 0.08, math.pi - 0.08, alt=("plate2", 0.35))
    for s in (1, -1):
        for j in range(3):  # Wangenplatten
            for i in range(3):
                q3 = []
                for q in range(3):
                    z = -7.9 + (j + q * 0.62) * 0.85
                    q3.append([sk.out((0, 0.6, z), (s * math.cos(w), math.sin(w), 0)) for w in (math.radians(-18 + (i + k * 0.48 + 0.4 * (j % 2)) * 17) for k in range(3))])
                if all(p is not None for row in q3 for p, _ in row):
                    scale_plate(m, "plate2" if r.random() < 0.35 else "plate", q3, 0.15, 0.5, 0.18)
        for i, (x, y, z, l) in enumerate(((1.45, 2.2, -5.2, 3.0), (1.85, 1.55, -5.0, 2.4), (1.9, 0.75, -4.9, 1.8), (0.65, 2.5, -5.3, 2.4))):  # Hoernerkranz am Hinterkopf
            a = V((s * x, y, z))
            blade(m, "plate2" if i % 2 else "plate", a, a + V((s * (0.55 - 0.4 * (i == 3)), 0.55 - 0.3 * i + 1.1 * (i == 3), 1.25)).normalized() * l, 0.44, 0.24, (0, 0, 1), 0.12, 4)
    crest(m, sk, skull, 0.3, 0.85, 4, lambda t: 0.55 + t * 0.5)
    blade(m, "horn", (0, 0.5, -9.7), (0, -0.6, -10.5), 0.46, 0.34, (1, 0, 0), 0, 4)  # Schnabelhaken
    blade(m, "plate2", (0, 1.25, -8.3), (0, 0.42, -10.55), 0.62, 0.3, (1, 0, 0), 0.1, 5)  # Nasenschild
    for s in (1, -1):
        blade(m, "plate", (s * 0.75, 0.85, -8.3), (s * 0.32, 0.12, -10.35), 0.46, 0.24, (0, 1, 0), 0.1, 5)
    m.wt = (spine, True)
    crest(m, sk, body, 0.1, 0.97, 10, lambda t: 1.15 + 0.8 * math.sin(math.pi * min(1, t * 1.1 + 0.1)), lean=0.8)
    crest(m, sk, body, 0.14, 0.95, 8, lambda t: 0.85 - t * 0.2, "plate2", 1.0, 0.75)
    sk.armor(m)
    m.wt = (flesh, False)
    for s in (1, -1):
        with m.bound(g.one("head"), True):
            for x, y, z, q in ((1.4, 1.55, -7.7, 0.29), (1.1, 1.2, -8.7, 0.19), (1.75, 0.85, -7.1, 0.2), (1.75, 1.65, -6.5, 0.21), (1.85, 1.45, -5.7, 0.14), (1.95, 0.3, -6.0, 0.22)):
                eye(m, sk, (x * s, y, z), (s, 0.35, -0.55), q, slit=True)
            for x, y, z in ((1.05, 1.95, -8.6), (1.45, 2.2, -7.4)):  # Brauenplatten
                a = V((s * x, y, z))
                blade(m, "plate2", a + V((-s * 0.1, 0.1, 0.7)), a + V((s * 0.42, -0.28, -0.85)), 0.44, 0.15, (s, 0.1, 0.3))
            for i in range(10):  # Oberkiefer
                z = -9.75 + i * 0.37
                q, _ = sk.near((s * (0.5 + i * 0.12), 0.05, z))
                tooth(m, q + V((0, 0.08, 0)), (s * 0.1, -1, -0.1), 0.72 - 0.02 * i + 0.3 * (i % 3 == 0), 0.14, bend=(0, 0, 0.5))
        for i in range(12):
            with m.level(0 if i % 3 else 1):
                vein(m, sk, sk.out((0, 0.2, -4.6 + i * 0.7), (s, (-0.7, 0.4, -0.25)[i % 3], 0))[0] or (s, 0, 0), (s * 0.1, r.uniform(-0.5, 0.4), 1), 9, 0.42, (0.085, 0.055, 0.07)[i % 3], fork=0.3)
        with m.bound(g.one("neck"), True):
            with m.at(s * 1.72, 0.45, -4.0, 0, 0, -s * X90):  # Kiemenmaschine
                m.tubeh("blk", 0.62, 0.36, 0.4, 14, 0.05)
                m.lathe("vein", [(0.35, 0.1), (0.2, 0.2), (0, 0.22)], 12)
                for _ in m.around(8, 0.62):
                    m.box("met", 0.12, 0.34, 0.12, 0.02)
        for i in range(4):
            m.tube("blk", [(s * 1.75, 0.8 - i * 0.26, -3.7), (s * 2.2, 0.65 - i * 0.28, -2.9), (s * 2.3, 0.45 - i * 0.3, -2.1)], 0.085, 6, 4)

    # Unterkiefer
    m.wt = (g.one("jaw"), False)
    p = Path([(0, -0.45, -9.7, 0.24, 0.13), (0, -0.7, -8.3, 0.98, 0.42), (0, -0.75, -6.8, 1.4, 0.58), (0, -0.45, -5.2, 1.45, 0.8)], n=7)
    j = Skin([p.mesh(18)] + [ball((s * 1.35, -0.05, -5.4), 0.7, (0.7, 1.2, 1.1)) for s in (1, -1)], 0.11, 3, 1400, 0.13, 0.7, seed=5)
    j.put(m, "hide", 80)
    coat(m, j, p, 0.03, 0.88, 7, 6, "plate", 0.14, 0.15, 0.55, math.pi - 0.1, TAU + 0.1, alt=("plate2", 0.35))
    for s in (1, -1):
        for i in range(9):
            q, _ = j.near((s * (0.42 + i * 0.115), 0.1, -9.45 + i * 0.4))
            tooth(m, q, (s * 0.12, 1, -0.1), 0.55 + 0.25 * (i % 3 == 1), 0.12, bend=(0, 0, 0.5))
        blade(m, "plate", (s * 0.6, -0.75, -8.3), (s * 0.12, -0.5, -10.0), 0.42, 0.24, (0, 1, 0), 0.1, 5)
        for i in range(5):  # Kinnstacheln
            blade(m, "plate2" if i % 2 else "plate", (s * (0.32 + i * 0.26), -0.8 - 0.05 * i, -9.1 + i * 0.75), (s * (0.45 + i * 0.36), -2.15 + i * 0.16, -9.3 + i * 0.95), 0.32, 0.14, (0, 0, 1))
        j.armor(m)
        vein(m, j, (s * 0.9, -0.8, -8.6), (0, 0.2, 1), 7, 0.4, 0.06)

    for s, k in ((1, "R"), (-1, "L")):
        crystal_wing(m, g, s, k)
        a, e = V((1.65, -0.95, -2.4)), V((5.7, -4.1, 0.9))
        w = [V((s * q.x, q.y, q.z)) for q in (a, a.lerp(e, 0.34), a.lerp(e, 0.67), e)]
        m.wt = (g.limb(["fin%s%d" % (k, i) for i in (1, 2, 3)], "chest", w), False)
        flipper(m, s, tuple(a), tuple(e), 1.0, 7, tris=800)
        a, e = V((1.25, -0.7, 2.6)), V((4.1, -2.7, 5.2))
        w = [V((s * q.x, q.y, q.z)) for q in (a, a.lerp(e, 0.5), e)]
        m.wt = (g.limb(["back%s%d" % (k, i) for i in (1, 2)], "s1", w), False)
        flipper(m, s, tuple(a), tuple(e), 0.7, 9, tris=550)

    # Schweif aus einem Zug, vorn von der Rumpfhaut ueberdeckt
    line = [(0, 0.05, 2.6, 1.72, 1.66), (0, -0.1, 4.8, 1.42, 1.36), (0, -0.25, 7.0, 1.05, 1.05), (0, -0.35, 9.2, 0.72, 0.76), (0, -0.4, 11.2, 0.42, 0.46), (0, -0.4, 12.6, 0.2, 0.22)]
    full = Path(line, n=8)
    N = len(full.P) - 1
    for k, (c0, c1) in enumerate(((0, round(N * 0.52)), (round(N * 0.52) - 2, N))):
        p = Path(line, n=8)
        p.P, p.S, p.F = p.P[c0:c1 + 1], p.S[c0:c1 + 1], p.F[c0:c1 + 1]
        t = Skin([p.mesh(18)], 0.12 - k * 0.03, 3, (1800, 1200)[k], 0.15 - k * 0.04, 0.6, seed=11 + k)
        m.wt = (spine, False)
        t.put(m, "hide", 80)
        coat(m, t, p, 0.04, 0.95, 8, 8 - k, "plate", 0.16 - k * 0.04, 0.24 - k * 0.06, 0.65, alt=("plate2", 0.35))
        m.wt = (spine, True)
        crest(m, t, p, 0.06, 0.94, 7, lambda q, k=k: (1.2 - k * 0.35) * (1 - q * 0.25), lean=0.8)
        t.armor(m)
        m.wt = (spine, False)
        for i in range(8):
            q, (x, y, d), _ = p.at(0.05 + i * 0.1)
            vein(m, t, q + x * (2 if i % 2 else -2) + y * r.uniform(-0.5, 0.9), d, 7, 0.42, 0.07 - k * 0.015, wild=0.45)
    for s, k in ((1, "R"), (-1, "L")):  # Fluke: Klingenfaecher mit eigenem Gelenk je Seite
        a, e = V((s * 0.15, -0.4, 11.6)), V((s * 3.4, -0.4, 13.0))
        m.wt = (g.limb(["fluke%s1" % k, "fluke%s2" % k], "s9", [a, a.lerp(e, 0.5), e]), False)
        for i in range(6):
            blade(m, "plate" if i % 2 else "plate2", V((s * 0.05, -0.4, 11.3 + i * 0.16)), V((s * (3.7 - i * 0.56), -0.4 + 0.06 * i, 12.5 + i * 0.5)), 0.55 - i * 0.04, 0.14, (0, 0, 1), 0.12, 5, "vein" if i % 2 == 0 else None, 0.055)
        for i in range(3):
            blade(m, "shard", V((s * 0.3, -0.3, 11.7 + i * 0.25)), V((s * (3.0 - i * 0.8), -0.22, 13.2 + i * 0.5)), 0.34, 0.1, (0, 0, 1), 0.1, 4)
    m.wt = None


# ---------- Planetenfresser: keine Fluegel, riesiger Schlund, gepanzerter Schweif, Fangarme ----------
def tendril(m, a, d, l, r0, forks=1):
    """Fangarm: wurzelt in der Haut, haengt, verzweigt sich, dazu eine leuchtende Naht. Liefert seine Achse."""
    r = m.r
    d = V(d).normalized()
    pts, p = [V(a) - d * 0.3], V(a)
    for i in range(6):
        d = (d + V((r.uniform(-0.3, 0.3), r.uniform(-0.35, 0.05), r.uniform(-0.1, 0.4)))).normalized()
        p = p + d * l / 6
        pts.append(p)
    yield pts
    for i in (2, 3):
        if forks and r.random() < 0.75:
            q = pts[i + 1]
            e = (pts[i + 1] - pts[i]).normalized()
            for _ in tendril(m, q, e + V((r.uniform(-0.8, 0.8), 0, r.uniform(-0.7, 0.7))), l * 0.45, r0 * 0.5, 0):
                pass
    m.tube("hide", pts, lambda t: r0 * (1 - t * 0.9), 5 if forks else 4, 2 if forks else 1)
    m.tube("vein", [q + V((r0 * 0.7 * (1 - i / 7), 0, 0)) for i, q in enumerate(pts)], lambda t: r0 * 0.4 * (1 - t * 0.6), 3, 1)


def planet_eater(m):
    """Raubfisch aus einem Stueck: gerade gestreckt gebaut, das Skelett biegt ihn im Spiel."""
    r, g = m.r, Rig(m)
    # Skelett: Brust als Wurzel, nach vorn Hals und Schaedel, nach hinten vierzehn Wirbel bis zur Schwanzspitze
    g.bone("chest", None, (0, 0.5, -0.6))
    g.bone("rib", "chest", (0, 0.2, 0.2))
    g.bone("neck", "chest", (0, 0.8, -2.5))
    g.bone("head", "neck", (0, 1.1, -4.4))
    g.bone("jaw", "head", (0, -0.1, -4.7))
    back = [1.3 + i * 1.38 for i in range(14)]
    for i, z in enumerate(back):
        g.bone("s%d" % (i + 1), "s%d" % i if i else "chest", (0, 0.1 if i < 2 else -0.1, z))
    names = ["head", "neck", "rib"] + ["s%d" % (i + 1) for i in range(14)]
    spine = g.along(names, [-4.4, -2.5] + back, lambda p: p.z)

    def flesh(p):  # Wange und Kehle haengen zwischen Schaedel und Unterkiefer und dehnen sich mit
        w = ease(-3.4, -5.8, p.z) * ease(1.1, -1.0, p.y)
        return [(b, x * (1 - w)) for b, x in spine(p)] + [(g.id["jaw"], w)] if w > 0 else spine(p)

    body = Path([(0, 0.75, -4.4, 2.2, 2.35), (0, 0.85, -2.9, 1.95, 2.25), (0, 0.65, -1.0, 2.5, 2.6), (0, 0.25, 1.2, 2.2, 2.35), (0, -0.05, 3.2, 1.75, 1.9), (0, -0.1, 4.8, 1.75, 1.75), (0, -0.05, 6.4, 1.4, 1.5)], n=8)
    top = Path([(0, 2.35, -10.9, 0.7, 0.38), (0, 2.55, -9.8, 1.35, 0.72), (0, 2.6, -8.0, 1.75, 0.95), (0, 2.45, -6.2, 2.25, 1.25), (0, 1.9, -4.3, 2.35, 1.6)], n=8)
    shapes = [body.mesh(26), top.mesh(20), ball((0, 0.7, -5.7), 2.35, (1, 0.95, 0.75))]
    for s in (1, -1):
        shapes += [ball((s * 2.0, 0.6, -5.0), 1.05, (0.7, 1.6, 1.3)), ball((s * 1.95, 0.35, -1.5), 1.45, (0.85, 1.15, 1.25)), ball((s * 1.35, -1.15, -0.7), 1.2, (0.9, 0.8, 1.6)), ball((s * 1.35, -0.45, 4.4), 1.05, (0.9, 1.0, 1.5))]
        shapes += [Path([(s * 1.1, 3.1, -9.9, 0.3, 0.26), (s * 1.6, 3.25, -8.2, 0.42, 0.34), (s * 1.9, 3.1, -6.3, 0.5, 0.42), (s * 1.6, 2.7, -4.2, 0.6, 0.5)], n=5).mesh(12)]  # Augenwulst
        shapes += [Path([(s * 1.3, 2.4, -4.6, 0.7, 0.55), (s * 1.7, 2.0, -2.8, 0.75, 0.6), (s * 2.0, 1.2, -1.2, 0.5, 0.5)], n=5).mesh(12)]  # Nackenmuskel
        for i in range(6):  # Rippen zeichnen sich an der Flanke ab
            z = -0.1 + i * 0.78
            k = 1 - i * 0.055
            shapes.append(Path([(s * 1.75 * k, 1.35 * k, z - 0.35, 0.17, 0.2), (s * 2.28 * k, 0.2, z, 0.2, 0.24), (s * 1.85 * k, -1.15 * k, z + 0.4, 0.17, 0.2), (s * 0.9 * k, -1.95 * k, z + 0.6, 0.1, 0.12)], up=(0, 0, 1), n=4).mesh(8))
    sk = Skin(shapes, 0.115, 4, 9000, 0.17, 0.55, (1, 1, 0.6), 21, cut=[ball((0, 0.55, -7.3), 1.0, (1.85, 1.5, 3.3))])
    m.wt = (flesh, False)
    sk.put(m, "hide", 80)
    # Panzer: grosse Platten auf dem Ruecken, zur Flanke hin kleiner, die Rippen bleiben frei
    coat(m, sk, body, 0.1, 0.99, 9, 7, "plate", 0.24, 0.34, 0.75, 0.22, math.pi - 0.22, alt=("plate2", 0.35))
    with m.level(1):
        for s in (1, -1):
            a = -0.42 if s > 0 else math.pi - 0.3
            coat(m, sk, body, 0.12, 0.97, 13, 2, "plate2", 0.12, 0.16, 0.7, a, a + 0.72, alt=("plate", 0.5), skip=0.12)
    coat(m, sk, body, 0.3, 0.98, 10, 3, "plate", 0.12, 0.12, 0.4, math.pi * 1.28, math.pi * 1.72, alt=("plate2", 0.4))  # Bauchschilde
    m.wt = (g.one("head"), True)
    coat(m, sk, top, 0.05, 0.88, 7, 5, "plate", 0.18, 0.18, 0.5, 0.1, math.pi - 0.1, alt=("plate2", 0.35))
    for s in (1, -1):  # Wangenplatten rund um den offenen Rachen, Hoerner am Hinterkopf
        for j in range(4):
            for i in range(5):
                q3 = []
                for q in range(3):
                    z = -7.05 + (j + q * 0.62) * 0.72
                    q3.append([sk.out((0, 0.55, z), (s * math.cos(w), math.sin(w), 0)) for w in (math.radians(-22 + (i + k * 0.48 + 0.4 * (j % 2)) * 19) for k in range(3))])
                if all(p is not None for row in q3 for p, _ in row):
                    scale_plate(m, "plate2" if r.random() < 0.35 else "plate", q3, 0.17 * r.uniform(0.8, 1.3), 0.5, 0.22)
        for i, (x, y, z, l) in enumerate(((2.2, 2.75, -5.2, 3.4), (2.45, 1.9, -5.0, 2.7), (2.5, 1.0, -4.9, 2.0), (1.3, 3.5, -5.2, 2.9))):
            a = V((s * x, y, z))
            blade(m, "plate2" if i % 2 else "plate", a, a + V((s * (0.95 - 0.5 * (i == 3)), 0.6 - 0.35 * i + 1.4 * (i == 3), 1)).normalized() * l, 0.5, 0.26, (0, 0, 1), 0.12, 4)
        for i in range(8):  # Kiemenklingen am Rand des Rachens; die unteren wandern mit dem Unterkiefer
            w = math.radians(-58 + i * 15)
            q, _ = sk.out((0, 0.55, -6.35 + abs(i - 3.5) * 0.06), (s * math.cos(w), math.sin(w), 0))
            if q:
                d = V((s * math.cos(w), math.sin(w), 0))
                with m.bound(flesh, True):
                    blade(m, "plate2" if i % 2 else "plate", q - d * 0.2 - V((0, 0, 0.35)), q + d * 0.75 + V((0, 0, 1.25)), 0.34, 0.13, (-math.sin(w), s * math.cos(w), 0), 0.1, 3)
    crest(m, sk, top, 0.35, 0.98, 5, lambda t: 0.6 + t * 0.6, pair=0.35)
    m.wt = (spine, True)
    crest(m, sk, body, 0.06, 0.97, 9, lambda t: 1.75 - 0.5 * t, lean=0.75)
    crest(m, sk, body, 0.06, 0.97, 9, lambda t: 1.05 - 0.2 * t, "plate2", 1.0, 0.75)
    sk.armor(m)
    m.wt = (flesh, False)
    # Schlund: gluehende Hoehle mit Ringrippen
    for i in range(7):
        u = 0.1 + i * 0.125
        k = math.sqrt(max(0.05, 1 - u * u)) * 0.97
        with m.at(0, 0.55, -7.3 + u * 3.3, X90, s=(1.85 * k, 1, 1.5 * k)):
            m.torus("hide", 0.97, 0.07 + 0.015 * i, 26, 6)
        with m.at(0, 0.55, -7.3 + (u + 0.06) * 3.3, X90, s=(1.85 * k, 1, 1.5 * k)):
            m.torus("vein", 0.98, 0.035, 26, 4)
    with m.bound(g.one("head")):
        with m.at(0, 0.55, -5.25):
            m.ball("core", 0.72, 16, sy=0.95)
    with m.level(1):
        for i in range(26):  # Hautfaeden im Schlund
            a = i / 26 * TAU
            m.tube("vein" if i % 2 else "hide", [(math.cos(a) * 1.78, 0.55 + math.sin(a) * 1.44, -6.7), (math.cos(a) * 1.5, 0.55 + math.sin(a) * 1.2, -5.5), (math.cos(a) * 0.6, 0.55 + math.sin(a) * 0.5, -4.6)], 0.045, 4, 3)
    head = g.one("head")
    for s in (1, -1):
        with m.bound(head, True):
            for x, y, z, q in ((1.5, 2.85, -8.8, 0.25), (1.95, 2.85, -7.5, 0.36), (2.35, 2.65, -6.2, 0.24), (1.15, 2.9, -9.8, 0.15), (2.1, 2.25, -6.9, 0.13), (1.75, 2.35, -8.2, 0.12), (2.65, 1.2, -5.2, 0.24), (2.7, 0.4, -4.9, 0.15)):
                eye(m, sk, (x * s, y, z), (s, 0.35, -0.55), q, slit=True)
            for i, (x, y, z) in enumerate(((1.35, 3.45, -9.0), (1.75, 3.5, -7.7), (2.2, 3.25, -6.3))):  # Brauenplatten ueber den grossen Augen: finsterer Blick
                a = V((s * x, y, z))
                blade(m, "plate2", a + V((-s * 0.1, 0.12, 0.8)), a + V((s * 0.42, -0.3, -0.95)), 0.5, 0.16, (s, 0.1, 0.3))
            for i in range(13):  # obere Zahnreihen
                z = -10.9 + i * 0.41
                q, _ = sk.near((s * (0.62 + i * 0.105), 1.7, z))
                tooth(m, q + V((0, 0.12, 0)), (s * 0.08, -1, 0.05), (1.3 if i % 3 == 0 else 0.78) * (1 - i * 0.02), 0.19, bend=(0, 0, 0.7))
                if i < 9:
                    with m.level(1):
                        tooth(m, q + V((-s * 0.35, 0.16, 0.15)), (-s * 0.15, -1, 0.3), 0.45, 0.1, bend=(0, 0, 0.6))
        for i in range(9):  # Adern: eine dicke am Ruecken, feine an der Flanke
            with m.level(0 if i % 2 == 0 else 1):
                vein(m, sk, sk.out((0, 0.1, -4.2 + i * 1.0), (s, (-0.7, 0.35, -0.2)[i % 3], 0))[0] or (s, 0, 0), (0, r.uniform(-0.5, 0.35), 1), 9, 0.46, (0.085, 0.055, 0.07)[i % 3], fork=0.3)
        for i in range(4):
            vein(m, sk, sk.out((0, 0.5, -3.6 + i * 2.3), (s * 0.85, 1, 0))[0], (0, 0, 1), 6, 0.5, 0.075, wild=0.25, fork=0.15)
        with m.bound(g.one("chest"), True):
            with m.at(s * 2.5, -0.1, -1.5, 0, 0, -s * X90):  # Schultergelenk
                m.tubeh("blk", 1.15, 0.75, 0.7, 18, 0.08)
                for _ in m.around(12, 1.13):
                    m.box("met", 0.2, 0.6, 0.14, 0.03)
        for i in range(8):  # Fangarme an der Unterseite, jeder mit drei eigenen Gliedern
            z = -3.3 + i * 1.2 + r.uniform(-0.3, 0.3)
            q, _ = sk.first((0, 0, z), (s * r.uniform(0.25, 0.95), -1, 0))
            if q:
                n = "t%s%d" % ("R" if s > 0 else "L", i)
                near = max(spine(q), key=lambda e: e[1])[0]
                near = m.bones[near][0] if m.bones[near][0] != "rib" else "chest"
                old = m.wt
                for pts in tendril(m, q, (s * 0.35, -1, 0.35), r.uniform(2.4, 4.4), r.uniform(0.13, 0.22)):
                    m.wt = (g.limb([n + c for c in "abc"], near, [pts[1], pts[3], pts[5], pts[6]]), False)
                m.wt = old
    with m.level(1):
        with m.bound(lambda p: [(g.id["head"], ease(-1.2, 1.9, p.y)), (g.id["jaw"], 1 - ease(-1.2, 1.9, p.y))]):
            for i in range(8):  # Sehnen zwischen Ober- und Unterkiefer
                s = r.choice((-1, 1))
                m.tube("shard2", [(s * r.uniform(1.2, 1.9), 1.7, -6.4 - i * 0.12), (s * r.uniform(1.1, 1.7), 0.3, -6.3 - i * 0.12), (s * r.uniform(1.2, 1.8), -0.9, -6.1 - i * 0.12)], 0.025, 3, 4)

    # Unterkiefer
    m.wt = (g.one("jaw"), False)
    p = Path([(0, -2.85, -10.0, 0.6, 0.36), (0, -2.65, -8.8, 1.1, 0.5), (0, -1.95, -6.9, 1.6, 0.66), (0, -0.9, -4.8, 1.95, 0.98)], n=7)
    j = Skin([p.mesh(18)] + [ball((s * 1.75, -0.2, -5.0), 0.88, (0.7, 1.35, 1.1)) for s in (1, -1)], 0.12, 3, 2300, 0.14, 0.6, seed=25)
    j.put(m, "hide", 80)
    coat(m, j, p, 0.03, 0.9, 8, 7, "plate", 0.15, 0.16, 0.55, math.pi - 0.15, TAU + 0.15, alt=("plate2", 0.35))
    for s in (1, -1):
        for i in range(12):
            q, _ = j.near((s * (0.52 + i * 0.105), -2.1 + max(0, i - 3) * 0.13, -10.2 + i * 0.42))
            tooth(m, q - V((0, 0.1, 0)), (s * 0.1, 1, -0.1), 1.15 if i % 3 == 0 else 0.66, 0.17, bend=(0, 0, 0.7))
        for i in range(4):
            blade(m, "plate", (s * (0.35 + i * 0.38), -3.05 + i * 0.22, -9.8 + i * 0.85), (s * (0.6 + i * 0.5), -4.25 + i * 0.35, -9.9 + i * 1.1), 0.36, 0.14, (0, 0, 1))
    j.armor(m)
    for s in (1, -1):
        for i in range(4):
            vein(m, j, (s * (0.8 + i * 0.25), -2.2 + i * 0.3, -9.2 + i * 0.9), (0, 0.25, 1), 6, 0.4, 0.06)

    # Flossen: drei Glieder vorn, zwei hinten
    for s, k in ((1, "R"), (-1, "L")):
        a, e = V((2.4, -0.15, -1.5)), V((8.2, -3.5, 2.6))
        w = [V((s * q.x, q.y, q.z)) for q in (a, a.lerp(e, 0.34), a.lerp(e, 0.67), e)]
        m.wt = (g.limb(["fin%s%d" % (k, i) for i in (1, 2, 3)], "chest", w), False)
        flipper(m, s, tuple(a), tuple(e), 1.35, 27, tris=1000)
        a, e = V((1.6, -0.5, 4.2)), V((5.2, -2.6, 7.2))
        w = [V((s * q.x, q.y, q.z)) for q in (a, a.lerp(e, 0.5), e)]
        m.wt = (g.limb(["back%s%d" % (k, i) for i in (1, 2)], "s3", w), False)
        flipper(m, s, tuple(a), tuple(e), 0.85, 29, tris=650)

    # Schweif: gerade gebaut, im Spiel rollt oder schlaengelt er sich
    line = [(0, -0.1, 5.0, 1.72, 1.72), (0, -0.05, 7.4, 1.38, 1.5), (0, -0.05, 10.0, 1.08, 1.22), (0, -0.1, 12.6, 0.82, 0.95), (0, -0.1, 15.0, 0.58, 0.7), (0, -0.1, 17.2, 0.38, 0.46), (0, -0.1, 19.2, 0.2, 0.24), (0, -0.1, 20.8, 0.06, 0.06)]
    full = Path(line, n=8)
    N = len(full.P) - 1
    cut = [0, round(N * 0.3), round(N * 0.6), N]
    for k in range(3):
        p = Path(line, n=8)
        a, b = max(0, cut[k] - 2), cut[k + 1]
        p.P, p.S, p.F = p.P[a:b + 1], p.S[a:b + 1], p.F[a:b + 1]
        t = Skin([p.mesh(18)], (0.12, 0.1, 0.07)[k], 3, (1700, 1400, 1000)[k], 0.15 * (1 - k * 0.25), 0.6, seed=31 + k)
        m.wt = (spine, False)
        t.put(m, "hide", 80)
        coat(m, t, p, 0.04, 0.95, (7, 8, 9)[k], (7, 7, 6)[k], "plate", 0.16 - k * 0.04, 0.26 - k * 0.06, 0.7, alt=("plate2", 0.35))
        m.wt = (spine, True)
        sz = (1.35, 1.15, 0.8)[k]
        crest(m, t, p, 0.06, 0.94, 7, lambda q, sz=sz: sz * (1 - q * 0.2), lean=0.8)
        with m.level(0 if k < 2 else 1):
            crest(m, t, p, 0.06, 0.94, 6, lambda q, sz=sz: sz * 0.65, "plate2", 1.0, 0.75)
        t.armor(m)
        m.wt = (spine, False)
        for i in range(10 - k * 2):
            q, (x, y, d), _ = p.at(0.04 + i * 0.1)
            vein(m, t, q + x * (2 if i % 2 else -2) + y * r.uniform(-0.5, 0.9), d, 7, 0.45, 0.075 - k * 0.012, wild=0.45)
    # Schwanzfaecher: Klingen nach allen Seiten mit leuchtender Kante, von hinten als Ruder zu erkennen
    m.wt = (spine, True)
    for i in range(7):
        z = 15.2 + i * 0.85
        q, _, (w, h) = full.at((z - 5) / 15.8)
        l = (1.5, 2.0, 2.5, 2.8, 2.7, 2.2, 1.6)[i]
        for x, y in ((1, 0.12), (-1, 0.12), (0, 1), (0, -1)):
            d = V((x * 0.8, y * 0.72, 0.85)).normalized()
            blade(m, "plate" if i % 2 else "plate2", q - d * 0.1, q + d * l * (1 if y > -0.5 else 0.75), 0.36, 0.09, (0, 0, 1), 0.18, 4, "vein" if i % 2 and y > -0.5 else None, 0.04)
    for i in range(5):  # Fangarme am Schweif
        for s in (1, -1):
            z = 6.4 + i * 1.9 + r.uniform(-0.4, 0.4)
            q, (x, y, _), (w, h) = full.at((z - 5) / 15.8)
            q = q + V((s * w * 0.7, -h * 0.7, 0))
            n = "u%s%d" % ("R" if s > 0 else "L", i)
            near = m.bones[max(spine(q), key=lambda e: e[1])[0]][0]
            old = m.wt
            for pts in tendril(m, q, (s * 0.6, -0.8, 0.6), 2.3 - i * 0.25, 0.12, 0):
                m.wt = (g.limb([n + c for c in "ab"], near, [pts[1], pts[4], pts[6]]), False)
            m.wt = old
    m.wt = None


# ---------- KI-Nexus: Maschinenkugel mit Augen, Ring, Drohnen ----------
def lens(m, r):
    """Linsenauge aus Ringen, schaut entlang +y."""
    m.lathe("blk", [(r * 1.3, -r * 0.5), (r * 1.34, 0.05), (r * 1.2, r * 0.2), (r * 1.02, r * 0.2), (r * 0.96, 0.02), (0, 0.0)], 30, thr=30)
    with m.at(0, r * 0.14):
        m.torus("vein", r * 0.98, r * 0.035, 36, 5)
    for k, (q, h) in enumerate(((0.84, 0.1), (0.66, 0.02), (0.5, -0.05))):
        with m.at(0, r * h):
            m.tubeh("gun" if k % 2 else "met", r * q, r * (q - 0.12), r * 0.12, 30, r * 0.02)
        n = (24, 18, 12)[k]
        for i in m.around(n, r * (q - 0.06), y=r * (h + 0.12)):
            if (i + k) % 3:
                m.box("vein" if (i * 7 + k) % 5 == 0 else "blk", r * 0.1, r * 0.05, r * 0.08, 0)
    for _ in m.around(16, r * 1.18, y=r * 0.18):
        m.box("gun", r * 0.2, r * 0.12, r * 0.14, r * 0.02)
    m.lathe("vein", [(r * 0.36, 0), (r * 0.3, r * 0.06), (r * 0.2, r * 0.02)], 24)
    m.lathe("core", [(r * 0.24, r * 0.02), (r * 0.16, r * 0.14), (0, r * 0.2)], 18, thr=80)


def rogue_ai_nexus(m):
    """Maschine: jedes Stueck haengt starr an genau einem Gelenk. Zwoelf Blaetter der Huelle klappen am Aequator auf."""
    r, g = m.r, Rig(m)
    R = 4.6
    eyes = [((-0.62, -0.02, -1), 1.35), ((0.75, 0.42, -0.75), 1.65), ((0.25, -0.72, -0.8), 0.72), ((-0.9, 0.3, 0.7), 1.2), ((0.5, -0.1, 1), 1.4)]
    dirs = [(V(d).normalized(), q) for d, q in eyes]
    P = lambda a, b, q: V((math.cos(b) * math.sin(a) * q, math.sin(b) * q, -math.cos(b) * math.cos(a) * q))  # noqa: E731
    free = lambda c, k: not any(c.dot(d) > math.cos(q / R * k) for d, q in dirs)  # noqa: E731
    on = lambda n: m.bound(g.one(n), True)  # noqa: E731
    HIP = math.radians(-5.5)
    g.bone("core", None, (0, 0, 0))
    m.wt = (g.one("core"), True)
    # Innenleben: dunkler Kern mit Lichtgitter, zu sehen, sobald die Huelle aufgeht
    m.ball("blk", R * 0.84, 32)
    for i in range(12):
        a = (i + 0.5) / 12 * TAU
        m.tube("vein", [P(a, math.radians(-70 + k * 17.5), R * 0.85) for k in range(9)], 0.12 if i % 2 else 0.05, 4)
        with m.level(1):
            for k in range(4):
                b = math.radians(-52 + k * 32)
                m.beam("gun", P(a + 0.26, b, R * 0.82), P(a + 0.26, b + 0.34, R * 0.88), 0.7, 0.35, 0.05)
    for b in (-48, -25, 25, 48):
        with m.at(0, math.sin(math.radians(b)) * R * 0.85):
            m.torus("vein", math.cos(math.radians(b)) * R * 0.85, 0.09, 48, 4)
    with m.at(0, math.sin(HIP) * R):
        m.torus("met", math.cos(HIP) * R + 0.04, 0.13, 72, 6)
    # Huelle: sechs Segel oben, sechs unten; Scharnier am Aequator
    for i in range(6):
        for up in (1, 0):
            n = "leaf%s%d" % ("T" if up else "B", i)
            mid = i / 6 * TAU
            g.bone(n, "core", P(mid, HIP, R * 0.98))
            with on(n):
                a0, a1 = (i - 0.48) / 6 * TAU, (i + 0.48) / 6 * TAU
                b0, b1 = (-3, 66) if up else (-80, -8)
                nb, na = 12, 9  # Traegerschale mit Aussparung fuer die Augen
                vs, fs = [], []
                for lay in (R, R * 0.93):
                    for j in range(nb + 1):
                        for k in range(na + 1):
                            vs.append(P(a0 + (a1 - a0) * k / na, math.radians(b0 + (b1 - b0) * j / nb), lay))
                w, off = na + 1, (nb + 1) * (na + 1)
                keep = {(j, k) for j in range(nb) for k in range(na) if free(P(a0 + (a1 - a0) * (k + 0.5) / na, math.radians(b0 + (b1 - b0) * (j + 0.5) / nb), 1), 1.0)}
                for j, k in keep:
                    q = (j * w + k, j * w + k + 1, (j + 1) * w + k + 1, (j + 1) * w + k)
                    fs += [q, tuple(off + e for e in q[::-1])]
                    for (dj, dk), (e0, e1) in zip(((-1, 0), (0, 1), (1, 0), (0, -1)), ((q[1], q[0]), (q[2], q[1]), (q[3], q[2]), (q[0], q[3]))):
                        if (j + dj, k + dk) not in keep:
                            fs.append((e0, e1, off + e1, off + e0))
                if fs and (vs[fs[0][1]] - vs[fs[0][0]]).cross(vs[fs[0][2]] - vs[fs[0][0]]).dot(vs[fs[0][0]]) < 0:
                    fs = [f[::-1] for f in fs]
                m.emit("blk", vs, fs, thr=40)
                for lo, hi, cnt in (((-3, 20, 4), (23, 44, 3), (47, 66, 2)) if up else ((-80, -58, 1), (-55, -34, 2), (-31, -8, 3))):
                    for k in range(cnt):
                        c0, c1 = a0 + (a1 - a0) * (k + 0.02) / cnt, a0 + (a1 - a0) * (k + 0.98) / cnt
                        c = P((c0 + c1) / 2, math.radians((lo + hi) / 2), 1)
                        if not free(c, 1.14):
                            continue
                        h = 0.13 + r.choice((0, 0.06, 0.13))
                        grid = [[(P(c0 + (c1 - c0) * x / 2, math.radians(lo + (hi - lo) * y / 2), R), P(c0 + (c1 - c0) * x / 2, math.radians(lo + (hi - lo) * y / 2), 1)) for x in range(3)] for y in range(3)]
                        scale_plate(m, r.choice(("gun", "gun", "plate", "plate2")), grid, h, 0, 0)
                        q = [grid[0][0][0], grid[0][2][0], grid[2][2][0], grid[2][0][0]]
                        q = [p + p.normalized() * (h + 0.01) for p in q]
                        if (q[2] - q[0]).cross(q[3] - q[1]).dot(c) < 0:
                            q = [q[1], q[0], q[3], q[2]]
                        with m.level(1):
                            m.clad([p.lerp(sum(q, V()) / 4, 0.12) for p in q], "gun", 0.85, 0.05, 0.04, 0.75, ("plate2", 0.3), "red" if r.random() < 0.45 else "vein", 0.16, 0.2)
                for b in ((21.5, 45.5) if up else (-56.5, -32.5)):  # Zierreif laeuft mit dem Blatt
                    e = math.radians(b)
                    with m.at(0, math.sin(e) * R):
                        m.torus("met", math.cos(e) * R + 0.02, 0.09, 10, 5, a1 - a0, a0 - X90)
                for k in range(3):  # Leuchtnaht in der Mitte des Blattes
                    b = [math.radians(x) for x in ((4, 16), (27, 40), (50, 62))[k]] if up else [math.radians(x) for x in ((-12, -27), (-37, -51), (-60, -74))[k]]
                    c = [P(mid, b[0] + (b[1] - b[0]) * x / 3, R + 0.34) for x in range(4)]
                    if all(free(q.normalized(), 1.25) for q in c):
                        m.tube("vein", c, 0.06, 4)
    for i in range(6):  # Spanten von Pol zu Pol, sie bleiben stehen
        a = (i + 0.5) / 6 * TAU
        c = [P(a, math.radians(-66 + k * 7.5), R + 0.16) for k in range(18)]
        for k in range(17):
            mid = (c[k] + c[k + 1]).normalized()
            if free(mid, 1.35):
                m.beam("blk", c[k], c[k + 1], 0.42, 0.2, 0.04)
                if k % 3 == 1:
                    m.beam("red", c[k] + mid * 0.12, c[k + 1] + mid * 0.12, 0.05, 0.05, 0)
    # Augen: Fassung am Kern, Linse im Kugelgelenk, drei Augen mit klappbaren Lamellen
    for i, (d, q) in enumerate(dirs):
        c = d * (R * math.cos(q / R) + 0.32)
        g.bone("eye%d" % i, "core", c)
        old, m.m = m.m, facing(m, c, d)
        with m.at(0, -q * 0.9):
            m.tubeh("gun", q * 1.5, q * 1.2, q * 0.72, 30, 0.06)
        for _ in m.around(10, q * 1.42, y=-q * 0.25):
            m.box("plate2", q * 0.5, q * 0.24, q * 0.2, 0.03)
        with on("eye%d" % i):
            lens(m, q)
            with m.at(0, -q * 0.8):
                m.cyl("blk", q * 0.9, q * 1.1, q * 0.5, 20, 0.05)
        m.m = old
        if i in (0, 1, 4):
            z = V((0, 1, 0)).cross(d).normalized()
            w = d.cross(z).normalized()
            for k in range(6):
                a = k / 6 * TAU
                e, f = z * math.cos(a) + w * math.sin(a), w * math.cos(a) - z * math.sin(a)
                h = c + e * q * 1.22 + d * q * 0.16
                g.bone("lid%d%d" % (i, k), "eye%d" % i, h)
                with on("lid%d%d" % (i, k)):
                    n = [[(h + f * q * 0.62 * x * (1 - v * 0.86) + d * q * 1.12 * v + e * 0.1 * math.sin(v * 3) * q, e) for x in (-1, 0, 1)] for v in (0, 0.5, 1)]
                    scale_plate(m, "plate2" if k % 2 else "plate", n, 0.1, 0, 0)
                    m.tube("vein", [n[0][1][0] - e * 0.08 + d * 0.2, n[2][1][0] - e * 0.08 - d * 0.1], 0.045, 4)
                    m.rod("met", h - f * q * 0.4, h + f * q * 0.4, 0.1, 6)
    for s, n in ((1, "capT"), (-1, "capB")):  # Polkappen
        g.bone(n, "core", (0, s * R * 0.9, 0))
        with m.at(0, s * R * 0.9, 0, 0 if s > 0 else math.pi):
            m.cyl("blk", 1.5, 1.5, 0.3, 24, 0.05)
            with on(n):
                m.lathe("gun", [(2.0, 0), (1.95, 0.35), (1.55, 0.6), (1.4, 0.6), (1.35, 0.45), (0, 0.45)], 28, thr=30)
                with m.at(0, -1.0):
                    m.cyl("met", 0.7, 0.7, 1.0, 14, 0.05)
                with m.at(0, 0.52):
                    m.torus("vein", 1.2, 0.07, 36, 5)
                    m.torus("vein", 0.7, 0.04, 28, 5)
                for i in m.around(14, 1.75):
                    m.box("plate2" if i % 2 else "blk", 0.4, 0.62, 0.3, 0.05)
    k, took = 0, []
    for i in range(40):  # Greifarme: zwei Gelenke, Zange am Ende
        d = P(r.uniform(0, TAU), r.uniform(-0.8, 0.8), 1)
        if k == 10 or not free(d, 1.75) or any(d.dot(e) > 0.8 for e in took):
            continue
        took.append(d)
        a = d * (R + 0.05)
        t = V((0, 1, 0)).cross(d).normalized()
        b = a + (d + t * r.choice((-0.35, 0.35)) + V((0, 0.25, 0))) * 0.95
        c = b + (d * 0.75 - t * r.uniform(-0.6, 0.6) + V((0, r.uniform(-0.5, 0.7), 0))) * 0.95
        g.bone("armA%d" % k, "core", a)
        g.bone("armB%d" % k, "armA%d" % k, b)
        m.beam("gun", d * (R - 0.3), a + d * 0.1, 0.45, 0.45, 0.06)
        with on("armA%d" % k):
            m.beam("met", a, b, 0.19, 0.19, 0.03)
        with on("armB%d" % k):
            with m.at(*b):
                m.ball("blk", 0.17, 8)
            m.beam("plate2", b, c, 0.15, 0.15, 0.03)
            for q in (-1, 1):
                blade(m, "met", c, c + (c - b).normalized() * 0.55 + t * 0.2 * q, 0.1, 0.06, t)
        k += 1

    # Ring: zwoelf Glieder, die sich loesen, drehen und wieder einrasten
    R2, H = 9.2, V((0, -1.1, 0))
    g.bone("ring", None, H)
    with m.at(*H):
        with on("ring"):
            for i in range(3):  # Traeger nach innen, halten den Abstand zur Kugel
                with m.at(0, 0, 0, 0, (i + 0.5) / 3 * TAU):
                    with m.at(0, 0, R2 - 1.2):
                        m.beam("gun", (0, 0.25, 0.3), (0, 0.25, -3.0), 0.7, 0.4, 0.06)
                        m.beam("vein", (0, 0.5, 0.2), (0, 0.5, -2.8), 0.12, 0.05, 0)
                        m.beam("plate2", (0, 0.25, -2.7), (0, 0.25, -3.3), 1.0, 0.65, 0.08)
            m.torus("met", R2, 0.2, 72, 6)  # Schiene, auf der die Glieder laufen
            m.torus("vein", R2 - 0.62, 0.05, 72, 4)
        w = TAU * R2 / 36
        for s12 in range(12):
            n = "link%d" % s12
            am = (s12 + 0.5) / 12 * TAU
            g.bone(n, "ring", H + V((math.sin(am) * R2, 0.28, math.cos(am) * R2)))
            with on(n):
                a0, a1 = s12 / 12 * TAU + 0.012, (s12 + 1) / 12 * TAU - 0.012
                q4 = [(R2 - 0.8, 0.0), (R2 + 0.8, 0.0), (R2 + 0.85, 0.08), (R2 + 0.85, 0.48), (R2 + 0.8, 0.55), (R2 - 0.8, 0.55), (R2 - 0.85, 0.48), (R2 - 0.85, 0.08)]
                vs, fs, N = [], [], 6
                for j in range(N + 1):
                    a = a0 + (a1 - a0) * j / N
                    vs += [V((math.sin(a) * x, y, math.cos(a) * x)) for x, y in q4]
                for j in range(N):
                    fs += [(j * 8 + e, (j + 1) * 8 + e, (j + 1) * 8 + (e + 1) % 8, j * 8 + (e + 1) % 8) for e in range(8)]
                fs += [tuple(range(8)), tuple(range(N * 8 + 7, N * 8 - 1, -1))]
                if (vs[fs[0][1]] - vs[fs[0][0]]).cross(vs[fs[0][2]] - vs[fs[0][0]]).y > 0:  # Flaeche 0 ist der Boden
                    fs = [f[::-1] for f in fs]
                m.emit("blk", vs, fs, thr=30)
                for i in range(s12 * 3, s12 * 3 + 3):
                    with m.at(0, 0, 0, 0, (i + 0.5) / 36 * TAU):
                        with m.at(0, 0, R2):
                            for s in (1, -1):
                                with m.at(0, 0.55 if s > 0 else 0, 0, 0 if s > 0 else math.pi):
                                    with m.level(0 if s > 0 else 1):
                                        m.clad([(-w * 0.47, 0, 0.8), (w * 0.47, 0, 0.8), (w * 0.42, 0, -0.8), (-w * 0.42, 0, -0.8)], "gun", 0.9, 0.09, 0.04, 0.85, ("plate2", 0.35), "vein", 0.12, 0.25)
                                with m.at(0, 0.06, s * 0.82):
                                    m.box("gun" if i % 3 else "plate", w * 0.8, 0.42, 0.24, 0.05)
                                    if i % 2:
                                        with m.at(0, 0.16, s * 0.12):
                                            m.box("red" if i % 6 == 1 else "vein", w * 0.5, 0.09, 0.05, 0)
                            if i % 4 == 0:
                                with m.at(0, 0.5):
                                    m.armor(1.2, 0.6 + (i % 3) * 0.3, 1.1, t=0.8, size=0.6, lit="vein", p=0.3, tech=0.2, b=0.05, ph=0.05)
                                m.rod("met", (0.3, 1, 0), (0.3, 1.9 + (i % 5) * 0.2, 0), 0.03, 4)
                            elif i % 4 == 2:
                                m.gun(0, 0.55, 0.2, 0.9, "vein")
                            if i % 12 == 1:  # Werfer nach aussen
                                with m.at(0, -0.35, 0.8):
                                    m.armor(1.4, 1.2, 3.2, t=0.85, u=0.95, size=0.8, lit="vein", p=0.25, tech=0.2, b=0.08, ph=0.06)
                                with m.at(0, 0.25, 2.3, X90):
                                    m.tubeh("met", 0.5, 0.36, 1.0, 14, 0.05)
                                    m.lathe("vein", [(0.35, 0.4), (0.15, 0.6), (0, 0.65)], 12)

    # Drohnen: Auge voraus, drei Ausleger falten sich im Flug an
    for k, p in enumerate(((-8.2, 4.6, -1.5), (8.6, 5.6, 1.0), (1.5, -7.2, -4.2))):
        n = "drone%d" % (k + 1)
        g.bone(n, None, p)
        with m.at(*p):
            with m.at(0, 0, 0, -X90):  # schaut nach -z
                with on(n):
                    lens(m, 0.95)
                    with m.at(0, -1.0):
                        m.cyl("gun", 0.75, 1.15, 0.8, 18, 0.06)
                        for i in m.around(8, 1.02):
                            m.box("plate2" if i % 2 else "blk", 0.3, 1.1, 0.3, 0.05)
                    with m.at(0, -2.1):
                        m.armor(0.9, 1.2, 0.7, size=0.5, lit="vein", p=0.3, b=0.05)
                    with m.at(0, -2.75):
                        m.cyl("blk", 0.42, 0.3, 0.7, 12, 0.04)
                        with m.at(0, -0.02, 0, math.pi):
                            m.lathe("vein", [(0.34, 0), (0.2, 0.08), (0, 0.1)], 12, thr=80)
                for q in range(3):
                    a = q / 3 * TAU + X90
                    x, z = math.cos(a), math.sin(a)
                    at0 = m.m @ V((x * 0.95, -1.3, z * 0.95))
                    g.bone("%sfin%d" % (n, q), n, at0)
                    with on("%sfin%d" % (n, q)):
                        m.beam("met", (x * 0.9, -1.3, z * 0.9), (x * 2.0, -1.55, z * 2.0), 0.18, 0.14, 0.02)
                        blade(m, "plate2", (x * 1.75, -0.4, z * 1.75), (x * 2.3, -3.2, z * 2.3), 0.42, 0.12, (-z, 0, x), 0, 4, "vein", 0.05)
                        m.beam("gun", (x * 1.9, -0.9, z * 1.9), (x * 2.0, -2.0, z * 2.0), 0.3, 0.26, 0.04)
    m.wt = None


# ---------- Leerentitan: gepanzerter Riese mit Schwert, Schulterkanonen und zerrissenem Umhang ----------
def guard(m, p, t0, t1, a0, a1, h=0.16, up=0.06, flare=(0, 0), tip=0.0, mat="plate", inset="plate2", line=None, trim=True, ni=7):
    """Getriebene Panzerschale um ein Glied: Grundplatte, aufgesetzte zweite Lage, helle Randleiste, auf Wunsch eine Leuchtnaht."""
    def grid(u0, u1, b0, b1, lift, nj, ni):
        g = []
        for j in range(nj):
            q = j / (nj - 1)
            t = u0 + (u1 - u0) * q
            k = (t - t0) / (t1 - t0)
            c, (x, y, _), (w, hh) = p.at(t)
            row = []
            for i in range(ni):
                a = b0 + (b1 - b0) * i / (ni - 1)
                d = x * math.cos(a) * w + y * math.sin(a) * hh
                n = (x * math.cos(a) / w + y * math.sin(a) / hh).normalized()
                row.append((c + d + n * (up + lift + flare[0] * (1 - k) ** 2 + flare[1] * k * k), n))
            g.append(row)
        return g
    g = grid(t0, t1, a0, a1, 0, 5, ni)
    scale_plate(m, mat, g, h, tip, 0)
    dt, da = (t1 - t0) * 0.16, (a1 - a0) * 0.17
    if inset:
        scale_plate(m, inset, grid(t0 + dt, t1 - dt, a0 + da, a1 - da, h * 0.8, 4, ni - 2), 0.1, tip * 0.6, 0)
    if trim:
        for row in (g[0], *(() if tip else (g[-1],))):
            m.tube("met", [q + n * h * 0.62 for q, n in row], 0.055, 5)
    if line is not None:
        with m.bound(m.wt[0], True):
            m.tube("vein", [q + n * 0.13 for q, n in (r[0] for r in grid(t0 + dt * 1.4, t1 - dt * 1.4, line, line + 0.01, h * 0.8, 6, 2))], 0.06, 4)


def runes(m, path, a, t0, t1, up, n=6, s=0.2):
    """Leuchtende Zeichenreihe auf einer Schale."""
    r = m.r
    for i in range(n):
        p, (x, y, d), (w, h) = path.at(t0 + (t1 - t0) * (i + 0.5) / n)
        o = x * math.cos(a) * w + y * math.sin(a) * h
        c, nn = p + o + o.normalized() * up, o.normalized()
        side = d.cross(nn).normalized()
        g = [c + side * u * s * 0.6 + d * v * s * 0.7 for u in (-1, 0, 1) for v in (-1, 0, 1)]
        q = r.sample(range(9), 4)
        for e, f in zip(q, q[1:]):
            m.beam("vein", g[e], g[f], 0.055, 0.055, 0)


def facing(m, p, y, z=None):
    """Lage: Punkt p, y-Achse entlang y; z legt die Drehung fest."""
    from mathutils import Matrix
    y = V(y).normalized()
    if z is None:
        q = y.to_track_quat("Y", "Z").to_matrix()
    else:
        z = V(z).normalized()
        q = Matrix((y.cross(z), y, z)).transposed()
    return m.m @ Matrix.Translation(V(p)) @ q.to_4x4()


def joint(m, p, r, d=(0, 0, 1)):
    """Kugelgelenk mit leuchtendem Kern."""
    old, m.m = m.m, facing(m, p, d)
    m.lathe("blk", [(0, -r), (r * 0.8, -r * 0.7), (r, 0), (r * 0.95, r * 0.4), (r * 0.7, r * 0.62), (r * 0.62, r * 0.5), (0, r * 0.5)], 18, thr=40)
    m.lathe("vein", [(r * 0.55, r * 0.52), (r * 0.4, r * 0.66), (0, r * 0.72)], 14, thr=80)
    m.torus("met", r * 0.98, r * 0.12, 18, 6)
    m.m = old


def hand(m, s, grip, palm, fist):
    """Panzerhand: Handteller am Handgelenk, die vorderen Fingerglieder am eigenen Knochen."""
    with m.bound(palm, True):
        with m.at(0, -0.62, 0):
            m.box("plate", 0.98, 0.72, 0.6, 0.12, t=0.85, u=0.9)
        with m.at(0, -0.5, 0.3):
            m.box("plate2", 0.8, 0.5, 0.16, 0.05, t=0.8)
        m.beam("plate2", (s * 0.42, -0.05, -0.1), (s * 0.68, -0.5, -0.3), 0.26, 0.26, 0.05)
    for i in range(4):
        x = -0.38 + i * 0.253
        a = [(x, -0.5, 0.12), (x, -1.0, 0.1), (x, -1.12, -0.38), (x, -0.62, -0.58)] if grip else [(x, -0.5, 0.1), (x * 1.12, -1.02, 0.02), (x * 1.2, -1.45, -0.2), (x * 1.24, -1.78, -0.5)]
        for j, (p, q) in enumerate(zip(a, a[1:])):
            with m.bound(fist if j else palm, True):
                m.beam("plate2" if j else "plate", p, q, 0.24 - j * 0.02, 0.25 - j * 0.03, 0.05)
                with m.at(*p):
                    m.ball("met", 0.14 - j * 0.01, 7)
        if not grip:
            with m.bound(fist, True):
                p, q = V(a[2]), V(a[3])
                blade(m, "met", q - (q - p) * 0.1, q + (q - p).normalized() * 0.42, 0.1, 0.07, (1, 0, 0))
    with m.bound(fist, True):
        m.beam("plate2", (s * 0.68, -0.5, -0.3), (s * (0.4 if grip else 0.66), -0.95, -0.62), 0.22, 0.22, 0.05)


def cloth(m, rows, front, seed, nj=15, ni=9):
    """Zerrissene Stoffbahn entlang rows = [(x, y, z, halbe Breite)], unten in Zacken, Raender gluehen."""
    r = m.r
    r.seed(seed)
    p = Path([(*q, 0.1) for q in rows], up=front, n=5)
    L = [1 - (0.3 if i % 2 else 0.04) * r.uniform(0.6, 1.2) - 0.1 * abs(i / (ni - 1) * 2 - 1) for i in range(ni)]
    top = []
    for j in range(nj):
        for i in range(ni):
            u, t = i / (ni - 1) * 2 - 1, j / (nj - 1) * L[i]
            c, (x, y, _), (w, _) = p.at(t)
            top.append(c + x * w * u + y * ((1 - u * u) * 0.22 + math.cos(i * 2.2 + t * 4) * 0.16 * t))
    y0 = V(front).normalized() * 0.05
    hole = {(j, i) for j in range(nj * 2 // 3, nj - 1) for i in range(1, ni - 2) if r.random() < 0.14}
    f = [(j * ni + i, j * ni + i + 1, (j + 1) * ni + i + 1, (j + 1) * ni + i) for j in range(nj - 1) for i in range(ni - 1) if (j, i) not in hole]
    a, b, c = (top[f[0][k]] for k in (0, 1, 2))
    if (b - a).cross(c - a).dot(y0) < 0:
        f = [q[::-1] for q in f]
    m.emit("cape", [q + y0 for q in top], f, thr=80)
    m.emit("cape", top, [q[::-1] for q in f], thr=80)
    for i in (0, ni - 1):
        m.tube("vein", [top[j * ni + i] + y0 * 0.5 for j in range(1, nj)], lambda t: 0.06 * (1 - t * 0.5), 4)
    for i in range(1, ni - 1):  # die Zacken gluehen aus
        q, o = top[(nj - 1) * ni + i], top[(nj - 3) * ni + i]
        m.tube("vein", [o.lerp(q, 0.55) + y0, q + y0 * 0.5], lambda t: 0.045 * (1 - t * 0.7), 4)


def void_titan(m):
    r, g = m.r, Rig(m)
    # Skelett: Becken als Wurzel; Arme und Beine stehen gespreizt, damit Haut nie zusammenwaechst
    g.bone("hips", None, (0, -1.5, 0.1))
    g.bone("belly", "hips", (0, -0.4, 0.05))
    g.bone("chest", "belly", (0, 1.5, 0))
    g.bone("neck", "chest", (0, 4.75, 0.05))
    g.bone("head", "neck", (0, 5.45, 0))
    mid = g.along(["hips", "belly", "chest", "neck", "head"], [-0.7, 1.1, 4.95, 5.55], lambda p: p.y)
    A, B = {}, {}
    for s, k in ((1, "R"), (-1, "L")):
        S, d = V((s * 3.2, 3.9, 0.05)), V((s * 0.6, -0.8, 0))
        E = S + d * 2.95 + V((0, 0, 0.1))
        W = E + d * 2.95 - V((0, 0, 0.12))
        g.bone("pad" + k, "chest", (s * 1.5, 4.1, 0.1))
        g.bone("gun" + k, "pad" + k, (s * 2.3, 5.0, 0.9))
        A[s] = (S, E, W, d, g.limb(["arm%s%d" % (k, i) for i in (1, 2)] + ["hand" + k], "pad" + k, [S, E, W, W + d]))
        g.bone("fist" + k, "hand" + k, W + d * 1.0)
        H, K, F = V((s * 1.2, -2.0, 0.1)), V((s * 1.75, -5.6, -0.1)), V((s * 2.15, -8.95, 0.2))
        B[s] = (H, K, F, g.limb(["leg%s%d" % (k, i) for i in (1, 2)] + ["foot" + k], "hips", [H, K, F, F + V((0, -1, 0))]))
    grip = A[-1][2] + A[-1][3] * 0.95
    g.bone("sword", "handL", grip)

    def pull(p):  # 0 = Rumpf, 1 = Arm, dazwischen dehnt sich die Achsel
        S, _, _, d, _ = A[1 if p.x > 0 else -1]
        if abs(p.x) <= 1.9 or p.y <= -3.5:
            return 0
        q = (p - S).dot(d)
        if q > 2.2:
            return 1 if abs(p.x) > 2.9 - (p.y - 1) * 0.35 else 0
        # die Flanke liegt dicht am Oberarm: nur was wirklich an ihm sitzt, geht mit ihm hoch
        return ease(-1.0, 0.75, q) * ease(0.35, 0.05, (p - S - d * q).length - 0.95)

    def calm(p):  # wo die Haut sich dehnt, wuerde eine Leuchtader zum Keil
        return not 0.06 < pull(p) < 0.94

    def flesh(p):  # Schulter und Leiste dehnen sich zwischen Rumpf und Glied
        s = 1 if p.x > 0 else -1
        arm, leg, a = A[s][4], B[s][3], pull(p)
        if a:
            return arm(p) if a >= 1 else [(g.id["chest"], 1 - a), (g.id["arm%s1" % ("R" if s > 0 else "L")], a)]
        a = ease(-1.7, -3.0, p.y)
        if a:
            return leg(p) if a >= 1 else [(g.id["hips"], 1 - a), (g.id["leg%s1" % ("R" if s > 0 else "L")], a)]
        return mid(p)
    # Haut: Rumpf, Arme und Beine aus einem Stueck
    trunk = Path([(0, -2.2, 0.1, 0.9, 0.75), (0, -1.3, 0.1, 1.45, 1.0), (0, -0.1, 0.02, 1.2, 0.86), (0, 1.0, -0.02, 1.4, 0.98), (0, 2.5, -0.08, 2.15, 1.35), (0, 3.7, 0, 2.5, 1.35), (0, 4.5, 0.1, 1.6, 1.05), (0, 5.2, 0.05, 0.72, 0.72), (0, 5.7, 0, 0.62, 0.65)], up=(0, 0, -1), n=6)
    shapes = [trunk.mesh(24)]
    up, fore, thigh, shin = {}, {}, {}, {}
    for s in (1, -1):
        S, E, W, d, _ = A[s]
        H, K, F, _ = B[s]
        shapes += [ball((s * 1.05, 3.05, -0.8), 1.2, (1.05, 0.85, 0.75)), ball((s * 1.95, 2.3, 0.35), 1.1, (0.75, 1.5, 0.95)), ball((s * 3.15, 3.95, 0.05), 1.12), ball((s * 0.85, -1.95, 0.6), 0.98, (0.95, 1.05, 0.8))]
        shapes.append(Path([(s * 0.4, 5.5, 0.15, 0.4, 0.4), (s * 1.4, 4.8, 0.2, 0.6, 0.6), (s * 2.7, 4.3, 0.15, 0.7, 0.7)], n=5).mesh(12))
        up[s] = Path([(*S, 0.95, 0.95), (*S.lerp(E, 0.45), 0.88, 0.92), (*E, 0.55, 0.58)], up=(0, 0, -1), n=6)
        fore[s] = Path([(*E, 0.56, 0.58), (*E.lerp(W, 0.33), 0.85, 0.82), (*E.lerp(W, 0.8), 0.55, 0.55), (*W, 0.43, 0.43)], up=(0, 0, -1), n=6)
        thigh[s] = Path([(*H, 1.02, 1.05), (*H.lerp(K, 0.38), 1.08, 1.14), (*K, 0.66, 0.7)], up=(0, 0, -1), n=6)
        shin[s] = Path([(*K, 0.64, 0.66), (*(K.lerp(F, 0.32) + V((s * 0.05, 0, 0.16))), 0.9, 0.98), (*K.lerp(F, 0.8), 0.54, 0.56), (*F, 0.5, 0.52)], up=(0, 0, -1), n=6)
        shapes += [q.mesh(16) for q in (up[s], fore[s], thigh[s], shin[s])]
    sk = Skin(shapes, 0.105, 3, 9000, 0.1, 0.8, (1, 0.5, 1), 41)
    m.wt = (flesh, False)
    sk.put(m, "hide", 80)

    def on(pts, mat, h, lift=0.0, tip=0.0):  # Schale ueber der Haut: Raster aus Blickrichtungen
        q3 = []
        for row in pts:
            q = []
            for x, y, z in row:
                a, n = sk.out((x, y, 0.0), (x * 0.35, 0, z))
                if a is None:
                    a, n = sk.near((x, y, z * 1.5))
                q.append((a, (n + V((x * 0.2, 0, z)).normalized() * 0.6).normalized()))
            q3.append(q)
        scale_plate(m, mat, q3, h, tip, lift)
    for s in (1, -1):
        X = lambda *v: [(s * x, y, -1) for x, y in v]  # noqa: E731
        Y = lambda *v: [(s * x, y, 1) for x, y in v]  # noqa: E731
        on([X((0.1, 4.45), (1.1, 4.6), (2.1, 4.4)), X((0.4, 3.7), (1.3, 3.7), (2.45, 3.6)), X((0.66, 2.85), (1.4, 2.65), (2.35, 2.75)), X((0.4, 2.05), (1.05, 1.75), (1.9, 2.0))], "plate", 0.34)
        on([X((0.8, 4.2), (1.4, 4.25), (2.0, 4.1)), X((0.95, 3.55), (1.5, 3.5), (2.1, 3.4)), X((1.05, 3.0), (1.5, 2.9), (2.0, 2.95))], "plate2", 0.52)
        for i in range(4):  # Bauchplatten
            y, w = 1.6 - i * 0.58, 1.0 - i * 0.06
            on([X((0.05, y), (w * 0.55, y + 0.1), (w, y + 0.24)), X((0.05, y - 0.32), (w * 0.55, y - 0.22), (w, y - 0.06)), X((0.05, y - 0.62), (w * 0.5, y - 0.52), (w * 0.9, y - 0.36))], "plate" if i % 2 else "plate2", 0.18, 0.08)
        on([Y((0.1, 4.55), (1.1, 4.7), (2.2, 4.3)), Y((0.12, 3.3), (1.15, 3.3), (2.3, 3.2)), Y((0.1, 2.0), (0.9, 1.85), (1.9, 2.0))], "plate", 0.3)
        on([Y((0.45, 4.2), (1.2, 4.3), (2.0, 4.05)), Y((0.5, 3.5), (1.2, 3.35), (1.95, 3.4)), Y((0.45, 2.9), (0.8, 2.6), (1.5, 2.6))], "plate2", 0.46)
        for i in range(4):
            on([Y((0.06, 1.7 - i * 0.62), (0.6, 1.8 - i * 0.62), (1.2, 1.95 - i * 0.62)), Y((0.06, 1.12 - i * 0.62), (0.6, 1.2 - i * 0.62), (1.12, 1.35 - i * 0.62))], "plate2" if i % 2 else "plate", 0.17, 0.08)
        on([X((0.1, -1.05), (0.8, -0.85), (1.55, -0.75)), X((0.08, -1.75), (0.7, -1.75), (1.4, -1.6)), X((0.05, -2.7), (0.35, -2.5), (0.75, -2.2))], "plate", 0.24)
        on([Y((0.1, -0.95), (0.8, -0.85), (1.55, -0.75)), Y((0.1, -1.5), (0.8, -1.5), (1.5, -1.4))], "plate", 0.24)
        m.tube("met", [sk.out((s * x, y, 0), (s * x * 0.35, 0, z))[0] + V((s * x * 0.12, 0, z * 0.3)) for x, y, z in ((0.05, -0.82, -1), (0.9, -0.62, -1), (1.5, -0.55, -0.2), (1.5, -0.55, 0.3), (0.9, -0.62, 1), (0.05, -0.8, 1))], 0.13, 6, 3)
        q, _ = sk.out((s * 1.75, 2.6, 0), (0, 0, -1))
        joint(m, q + V((0, 0, -0.3)), 0.34, (0, 0, -1))
    sk.armor(m)
    for s in (1, -1):  # Leuchtlinien: von vorn ein Kragen um das Herz, von hinten ein grosses V
        for z, w, P3 in ((-1, 0.055, ((0.62, 3.25), (1.0, 3.8), (1.9, 4.2), (2.3, 4.0))), (-1, 0.05, ((0.5, 2.55), (0.62, 1.9), (1.05, 1.4), (1.05, 0.2))), (1, 0.085, ((2.25, 4.15), (1.25, 3.55), (0.4, 2.35), (0.3, 1.2), (0.3, -0.7)))):
            pts = []
            for x, y in P3:
                a, n = sk.out((s * x, y, 0), (s * x * 0.2, 0, z))
                pts.append(sk.top(a, V((0, 0, z)), 1.2) + V((0, 0, z * 0.02)))
            m.tube("vein", pts, w, 4, 5)
        for i in range(6):
            vein(m, sk, (s * r.uniform(1.2, 2.3), r.uniform(-0.4, 2.8), -1.0 if i % 2 else 1.0), (0, 1, 0), 6, 0.3, 0.045, calm=calm)
        for i in range(3):
            vein(m, sk, up[s].at(0.2)[0] + V((0, 0, (-1, 1, 0.4)[i])), A[s][3], 6, 0.35, 0.05, calm=calm)
            vein(m, sk, thigh[s].at(0.1)[0] + V((-s * 0.6, 0, (-0.9, 0.9, 0.2)[i])), (0, -1, 0), 7, 0.4, 0.05)
    with m.bound(mid, True):
        for i in range(8):  # Rueckgrat
            y = 4.5 - i * 0.72
            q, _ = sk.out((0, y, 0), (0, 0, 1))
            blade(m, "plate2" if i % 2 else "plate", q - V((0, 0, 0.15)), q + V((0, 0.55, 0.85 - i * 0.05)), 0.42, 0.18, (0, 1, 0))
        q, _ = sk.out((0, 3.05, 0), (0, 0, -1))  # Herz
        with m.at(q.x, q.y, q.z - 0.36, -X90):
            lens(m, 0.72)
        for z in (-1, 1):  # Guertelschloss
            q, _ = sk.out((0, -0.95, 0), (0, 0, z))
            joint(m, q + V((0, 0, z * 0.32)), 0.4, (0, 0, z))
    for i in range(9):  # Halskragen: Sehnen und ein hoher Ring aus Platten
        a = i / 9 * TAU
        m.tube("met", [(math.sin(a) * 0.72, 4.75, math.cos(a) * 0.72), (math.sin(a) * 0.62, 5.7, math.cos(a) * 0.62)], 0.08, 5, 2)
    with m.bound(g.one("chest"), True):
        for i in range(7):
            a = -2.1 + i * 0.7  # hinten hoch, vorn offen
            c, d = V((0, 4.65, 0.1)), V((math.sin(a), 0, math.cos(a)))
            sd = V((d.z, 0, -d.x))
            hh = 1.15 - abs(a) * 0.3
            scale_plate(m, "plate" if i % 2 else "plate2", [[(c + d * (1.2 + v * 0.35) + sd * u * (0.52 - 0.12 * v) + V((0, v * hh, 0)), d) for u in (-1, 0, 1)] for v in (0, 0.5, 1)], 0.14, 0.35)

    # Kopf: geschlossener Helm mit Gesichtsmaske, Schwingenhoernern und Kamm
    m.wt = (g.one("head"), True)
    hp = Path([(0, 5.5, -0.42, 0.5, 0.46), (0, 6.0, -0.32, 0.74, 0.8), (0, 6.65, -0.1, 0.84, 0.92), (0, 7.25, 0.05, 0.58, 0.68)], up=(0, 0, -1), n=6)
    k = Skin([hp.mesh(20)], 0.075, 2, 1300, 0.03, 1.2, seed=43)
    with m.at(0, 5.5 * (1 - 1.18), 0, s=1.18):
        k.put(m, "hide")
        for s in (1, -1):
            A3 = lambda *v: [k.out((s * x, y, -0.1), (s * x * 0.9, 0, z)) for x, y, z in v]  # noqa: E731
            scale_plate(m, "plate", [A3((0.03, 7.3, -1), (0.32, 7.28, -0.6), (0.5, 7.2, 0.1)), A3((0.03, 6.95, -1), (0.42, 6.95, -1), (0.72, 6.85, -0.1)), A3((0.04, 6.62, -1), (0.42, 6.72, -1), (0.8, 6.7, -0.2))], 0.16, 0.25)
            scale_plate(m, "plate2", [A3((0.18, 6.32, -1), (0.5, 6.42, -1), (0.8, 6.45, -0.2)), A3((0.12, 5.95, -1), (0.42, 5.95, -1), (0.72, 6.05, -0.2)), A3((0.05, 5.5, -1), (0.28, 5.5, -1), (0.52, 5.6, -0.3))], 0.14, 0.3)
            scale_plate(m, "plate", [A3((0.5, 7.2, 0.2), (0.35, 7.25, 0.7), (0.03, 7.3, 1)), A3((0.85, 6.6, 0.1), (0.6, 6.6, 0.8), (0.03, 6.6, 1)), A3((0.75, 5.95, 0.1), (0.5, 5.95, 0.8), (0.03, 5.95, 1))], 0.15, 0.2)
            a, _ = k.out((s * 0.36, 6.5, -0.1), (s * 0.2, 0, -1))  # Augenschlitz, schraeg nach unten zur Nase
            m.beam("vein", a + V((-s * 0.26, -0.1, -0.1)), a + V((s * 0.32, 0.12, 0.05)), 0.13, 0.12, 0)
            a, _ = k.out((s * 0.3, 6.12, -0.1), (s * 0.2, 0, -1))
            m.beam("vein", a + V((-s * 0.12, -0.08, -0.12)), a + V((s * 0.18, 0.04, -0.06)), 0.07, 0.08, 0)
            blade(m, "plate2", (s * 0.62, 6.85, -0.25), (s * 1.75, 8.35, 0.75), 0.34, 0.16, (0, 0.3, 1), 0.16, 5)
            blade(m, "plate", (s * 0.75, 6.35, -0.05), (s * 1.6, 7.0, 0.9), 0.26, 0.12, (0, 0.3, 1), 0.1, 4)
            blade(m, "plate2", (s * 0.25, 5.75, -0.85), (s * 0.42, 5.0, -1.05), 0.17, 0.12, (1, 0, 0))
        blade(m, "plate2", (0, 7.0, -0.75), (0, 8.5, 1.2), 0.42, 0.13, (0, 0.4, 1), 0.12, 5, "vein", 0.045)
        a, _ = k.out((0, 6.95, 0), (0, 0, -1))
        with m.at(a.x, a.y, a.z - 0.16, -X90):
            m.lathe("vein", [(0.16, 0), (0.1, 0.1), (0, 0.13)], 10, thr=80)

    # Winkel am Glied: 0 = aussen, 90 = vorn, 180 = innen, -90 = hinten
    def W2(s, f):
        f = math.radians(f)
        return math.pi - f if s > 0 else f
    for s, n in ((1, "R"), (-1, "L")):
        S, E, W, d, arm = A[s]
        H, K, F, leg = B[s]
        # Schulterpanzer: drei Lagen, die oberste mit hochgezogenem Rand
        m.wt = (g.one("pad" + n), True)
        for i, (q, y) in enumerate(((1.75, 0.45), (1.55, -0.1), (1.36, -0.65))):
            p = Path([(s * 1.95, 4.25 + y, 0.05, q * 0.95, q), (s * 3.2, 4.3 + y, 0.05, q, q), (s * (4.75 - i * 0.2), 3.55 + y, 0.05, q * 0.72, q * 0.7)], up=(0, 1, 0), n=5)
            guard(m, p, 0.08 + i * 0.12, 0.97, -0.08, math.pi + 0.08, 0.22, 0, (0.32 if i == 0 else 0, 0.12), 0.4, "plate" if i % 2 == 0 else "plate2", None, trim=i == 0, ni=9)
            if i == 0:
                for a0, a1 in ((0.1, 0.92), (1.08, 2.06), (2.22, 3.04)):
                    guard(m, p, 0.2, 0.86, a0, a1, 0.13, 0.2, (0.12, 0.1), 0.3, "plate2", None, trim=False, ni=4)
                for a0 in (0.5, 2.64):
                    runes(m, p, a0, 0.24, 0.82, 0.42, 4, 0.26)
            c = [p.at(0.985) for _ in (0,)][0]
            m.tube("vein", [c[0] + c[1][0] * math.cos(a) * (c[2][0] + 0.2) + c[1][1] * math.sin(a) * (c[2][1] + 0.2) for a in (0.0, 0.4, 0.8, 1.15)], 0.06, 4)
            m.tube("vein", [c[0] + c[1][0] * math.cos(a) * (c[2][0] + 0.2) + c[1][1] * math.sin(a) * (c[2][1] + 0.2) for a in (2.0, 2.35, 2.75, math.pi)], 0.06, 4)
        for i, (x, z, l) in enumerate(((3.3, 0.35, 2.0), (4.1, 0.25, 1.6), (4.75, 0.15, 1.1))):  # Hoerner auf der Schulter
            a = V((s * x, 5.95 - i * 0.55, z))
            blade(m, "plate2" if i % 2 else "plate", a, a + V((s * (0.5 + i * 0.3), 1.0 - i * 0.2, 0.3)).normalized() * l, 0.46, 0.2, (0, 0.2, 1), 0.12, 4)
        # Kanone
        m.wt = (g.one("gun" + n), True)
        with m.at(s * 2.3, 5.3, 0.9, 0.2, -s * 0.22):
            m.beam("met", (0, -0.9, 0.2), (0, 0.6, 0.2), 0.7, 0.7, 0.1)
            with m.at(0, 1.0, 1.6, -X90):
                m.cyl("blk", 0.8, 0.95, 1.6, 18, 0.12)
                with m.at(0, -0.05, 0, math.pi):  # Abluft: auch von hinten ein Licht
                    m.lathe("vein", [(0.5, 0.0), (0.3, 0.1), (0, 0.14)], 14, thr=80)
                    m.torus("met", 0.62, 0.1, 18, 6)
                with m.at(0, 1.5):
                    m.cyl("plate", 0.72, 0.72, 2.6, 18, 0.08)
                for y in (0.35, 0.95, 1.9, 2.5, 3.1):
                    with m.at(0, y):
                        m.torus("met", 0.96 if y < 1.5 else 0.78, 0.09, 18, 6)
                for i in m.around(8, 0.86):
                    m.box("plate2" if i % 2 else "blk", 0.34, 1.35, 0.26, 0.05)
                    with m.at(0, 1.75, -0.12):
                        m.box("vein" if i % 4 == 0 else "blk", 0.12, 1.9, 0.12, 0)
                with m.at(0, 4.0):
                    m.tubeh("blk", 0.95, 0.6, 0.85, 20, 0.1)
                    with m.at(0, 0.75):
                        m.torus("vein", 0.72, 0.07, 22, 5)
                    m.lathe("core", [(0.6, 0.35), (0.3, 0.5), (0, 0.58)], 16, thr=80)
        # Arm
        a1, a2 = g.one("arm%s1" % n), g.one("arm%s2" % n)
        m.wt = (a1, True)
        guard(m, up[s], 0.42, 0.93, *sorted((W2(s, -75), W2(s, 75))), 0.17, 0.06, (0, 0.12), line=W2(s, 0))
        guard(m, up[s], 0.5, 0.9, *sorted((W2(s, 95), W2(s, 170))), 0.12, 0.05, mat="plate2", inset=None, ni=4)
        m.wt = (a2, True)
        q = fore[s]
        guard(m, q, 0.06, 0.92, *sorted((W2(s, -60), W2(s, 60))), 0.2, 0.1, (0.3, 0.1), line=W2(s, -34))
        guard(m, q, 0.12, 0.92, *sorted((W2(s, 70), W2(s, 140))), 0.17, 0.08, (0.14, 0.08), mat="plate2", inset="plate", ni=5)
        guard(m, q, 0.12, 0.92, *sorted((W2(s, 220), W2(s, 292))), 0.17, 0.08, (0.14, 0.08), mat="plate2", inset="plate", line=W2(s, 256), ni=5)
        runes(m, q, W2(s, 10), 0.25, 0.8, 0.42, 5, 0.2)
        o = V((s * 0.8, 0.6, 0))
        joint(m, E + o * 0.25 + V((0, 0, 0.42)), 0.42, (s * 0.35, 0, 1))
        for i in range(3):  # Ellenbogenklingen ragen nach hinten oben
            c = E.lerp(W, 0.12 + i * 0.2) + o * 0.72
            blade(m, "plate2" if i == 1 else "plate", c, c + o * (1.35 - i * 0.3) - d * (1.0 - i * 0.2) + V((0, 0, 0.45)), 0.42 - i * 0.05, 0.14, d, 0.1, 4)
        palm, fist = g.one("hand" + n), g.one("fist" + n)
        old, m.m = m.m, facing(m, W, -d, o)
        with m.bound(palm, True):
            with m.at(0, -0.12):
                m.torus("met", 0.5, 0.12, 16, 6)
        hand(m, s, s < 0, palm, fist)
        m.m = old
        # Bein
        m.wt = (g.one("leg%s1" % n), True)
        p = thigh[s]
        guard(m, p, 0.2, 0.86, *sorted((W2(s, 28), W2(s, 142))), 0.2, 0.08, (0, 0.14), tip=0.3, line=None)
        guard(m, p, 0.14, 0.84, *sorted((W2(s, -52), W2(s, 20))), 0.18, 0.08, (0.05, 0.1), mat="plate2", inset="plate", line=W2(s, -16), ni=5)
        guard(m, p, 0.3, 0.84, *sorted((W2(s, -138), W2(s, -60))), 0.17, 0.06, (0, 0.08), ni=5)
        runes(m, p, W2(s, 85), 0.3, 0.78, 0.4, 6, 0.27)
        m.wt = (g.one("leg%s2" % n), True)
        p = shin[s]
        joint(m, K + V((0, 0, -0.5)), 0.6, (0, 0.1, -1))
        guard(m, p, 0.12, 0.93, *sorted((W2(s, 30), W2(s, 150))), 0.22, 0.1, (0.28, 0.12), ni=7)
        guard(m, p, 0.12, 0.93, *sorted((W2(s, -80), W2(s, 22))), 0.19, 0.08, (0.16, 0.12), mat="plate2", inset="plate", line=W2(s, -40), ni=5)
        guard(m, p, 0.12, 0.93, *sorted((W2(s, 158), W2(s, 260))), 0.19, 0.08, (0.16, 0.12), mat="plate2", inset="plate", ni=5)
        c = K + V((0, 0.2, -0.75))
        blade(m, "plate2", c, c + V((s * 0.1, 1.55, -0.45)), 0.62, 0.2, (1, 0, 0), 0, 4)
        for x in (1, -1):
            blade(m, "plate", K + V((x * 0.55, 0.0, -0.25)), K + V((x * 1.15, 1.25, 0.15)), 0.36, 0.13, (0, 0, 1), 0.05)
        c = K.lerp(F, 0.35) + V((0, 0, 1.0))
        blade(m, "plate", c, c + V((s * 0.15, 1.35, 1.05)), 0.5, 0.15, (0, 1, 0), 0.1, 4, "vein", 0.05)
        m.wt = (g.one("foot" + n), True)  # Fuss: Schaft, Rist, drei Zehen, Sporn
        with m.at(F.x, F.y - 0.98, F.z):
            m.box("blk", 1.0, 1.0, 1.1, 0.1, t=0.85)
            m.poly("plate", [(-0.62, 0, 0.75), (0.62, 0, 0.75), (0.7, 0, -1.15), (-0.7, 0, -1.15), (-0.45, 0.95, 0.5), (0.45, 0.95, 0.5), (0.5, 0.42, -1.05), (-0.5, 0.42, -1.05)], [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], 0.09)
            for x in (-1, 0, 1):
                m.beam("plate2", (x * 0.42, 0.24, -0.9), (x * 0.5, 0.13, -1.75), 0.38, 0.38, 0.07)
                blade(m, "met", (x * 0.5, 0.14, -1.65), (x * 0.56, 0.0, -2.25), 0.15, 0.12, (1, 0, 0))
            blade(m, "plate2", (0, 0.35, 0.6), (0, 0.55, 1.65), 0.3, 0.14, (0, 1, 0))
        with m.bound(lambda p, n=n: [(g.id["hips"], 0.45), (g.id["leg%s1" % n], 0.55)], True):  # Hueftschuerze
            for i, (z, l) in enumerate(((0.45, 2.7), (-0.35, 2.3), (0.05, 3.1))):
                a = H + V((s * (0.95 + 0.12 * (i == 2)), 0.95, z))
                b = a + V((s * 0.95, -l, z * 0.6))
                blade(m, "plate" if i == 2 else "plate2", a, b, 0.62, 0.15, (0, 0, 1), 0, 4, "vein" if i == 2 else None, 0.05)

    # Schwert: Griff in der Faust, breite Klinge aus Leere, quer zum Unterarm
    m.wt = (g.one("sword"), True)
    b, u = V((0, 0, -1)), A[-1][3]
    x = b.cross(u).normalized()
    m.tube("met", [grip - b * 1.5, grip + b * 1.0], 0.17, 8)
    for i in range(5):
        c = grip - b * (0.9 - i * 0.36)
        m.beam("blk", c - b * 0.08, c + b * 0.08, 0.42, 0.42, 0.04)
    blade(m, "plate", grip - b * 1.4, grip - b * 2.6, 0.42, 0.2, u, 0, 3)
    c = grip + b * 1.05
    for q in (1, -1):
        joint(m, c + x * q * 0.12, 0.55, x * q)
        blade(m, "plate", c, c + u * q * 1.9 - b * 0.75, 0.5, 0.24, b, 0.1, 4)
        blade(m, "plate2", c + b * 0.3, c + u * q * 1.35 + b * 1.3, 0.4, 0.2, b)
        for i in range(4):  # gezackte Fassung laeuft an der Klinge entlang
            e = c + b * (0.5 + i * 1.45) + u * q * 0.5
            blade(m, "plate" if i % 2 else "plate2", e, e + b * 1.9 + u * q * (0.62 - i * 0.06), 0.3, 0.19, u * q, 0, 3)
    blade(m, "shard", c + b * 0.1, c + b * 9.6, 1.2, 0.12, u, 0, 6, "vein", 0.085)
    blade(m, "shard2", c + b * 0.4, c + b * 7.8, 0.5, 0.24, u, 0, 4)

    # Umhang aus zwei Bahnen von den Schultern, Schoesse am Guertel, vorn ein kurzer Lendenschurz
    for s, n in ((1, "R"), (-1, "L")):
        rows = [(s * 2.35, 4.9, 1.45, 0.95), (s * 2.75, 2.9, 2.0, 1.15), (s * 3.05, 0.6, 2.35, 1.3), (s * 3.3, -1.8, 2.6, 1.35), (s * 3.5, -4.2, 2.75, 1.25), (s * 3.65, -6.4, 2.85, 1.1)]
        m.wt = (g.limb(["cape%s%d" % (n, i) for i in range(1, 6)], "pad" + n, [q[:3] for q in rows]), False)
        cloth(m, rows, (0, 0, 1), 5 + s)
        with m.bound(g.one("pad" + n), True):
            for x in (-0.6, 0.6):
                joint(m, (s * 2.35 + x, 4.85, 1.5), 0.26, (0, 0.3, 1))
        rows = [(s * 0.72, -1.2, 1.35, 0.62), (s * 0.95, -3.1, 1.75, 0.78), (s * 1.2, -5.2, 2.0, 0.82), (s * 1.4, -7.3, 2.2, 0.7)]
        m.wt = (g.limb(["coat%s%d" % (n, i) for i in range(1, 4)], "hips", [q[:3] for q in rows]), False)
        cloth(m, rows, (0, 0, 1), 15 + s, 11, 7)
    rows = [(0, -1.75, -1.3, 0.55), (0, -3.2, -1.55, 0.6), (0, -5.0, -1.7, 0.5)]
    m.wt = (g.limb(["flap1", "flap2"], "hips", rows and [q[:3] for q in rows]), False)
    cloth(m, rows, (0, 0, -1), 22, 8, 5)

    # Truemmer: abgesprengte Panzerschalen, jede zieht ihre eigene Bahn
    r.seed(5)
    for i in range(14):
        a = i * 2.4 + r.uniform(-0.3, 0.3)
        c = V((math.cos(a) * r.uniform(5.6, 7.6), (-6.2, 1.5, 5.2, -2.6, 3.4, -4.4, 0.2)[i % 7] + r.uniform(-0.7, 0.7), math.sin(a) * r.uniform(4.6, 7.0)))
        g.bone("bit%d" % i, None, c)
        m.wt = (g.one("bit%d" % i), True)
        u = V((r.uniform(-1, 1), r.uniform(0.3, 1), r.uniform(-1, 1))).normalized()
        v = u.cross(V((c.x, 0, c.z))).normalized()
        if i % 2:
            n = v.cross(u).normalized()
            n = n if n.dot(c) > 0 else -n
            l, w = r.uniform(0.7, 1.15), r.uniform(0.45, 0.75)
            q3 = [[(c + u * l * j + v * w * e * (1 - 0.35 * abs(j)) - n * 0.35 * e * e, n) for e in (-1, 0, 1)] for j in (-1, 0, 1)]
            scale_plate(m, "plate" if i % 4 == 1 else "plate2", q3, 0.2, 0.5)
            m.tube("vein", [q3[1][0][0] + n * 0.2, q3[1][1][0] + n * 0.24, q3[2][1][0] + n * 0.2], 0.05, 4)
        else:
            blade(m, "plate2" if i % 4 else "plate", c - u * r.uniform(0.5, 0.9), c + u * r.uniform(0.7, 1.5), r.uniform(0.3, 0.6), 0.16, v, 0.2, 3, "vein" if i % 4 == 0 else None, 0.045)
    m.wt = None
    m.f = [(q[0], q[1], "blk" if q[2] == "gun" else q[2], *q[3:]) for q in m.f]  # ein Material weniger, ein Aufruf weniger


TITANS = ("ancient_leviathan", "planet_eater", "rogue_ai_nexus", "void_titan")


def make(name):
    m = Model(sum(map(ord, name)))
    globals()[name](m)
    return m
