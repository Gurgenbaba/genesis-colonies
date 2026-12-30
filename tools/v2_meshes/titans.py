"""Die vier Titanen nach den Bildern in static/img/bosses. Kopf zeigt nach -z, oben ist +y.

Nur der Uralte Leviathan hat Fluegel. Der Planetenfresser ist ein Wurm mit Kiefer und Schweif,
das KI-Nexus eine Maschinenkugel im Ring, der Leerentitan ein gepanzerter Riese.
Bewegte Teile (Fluegel, Kiefer, Schweif, Ringe, Arme) sind eigene Gruppen; ihre Wurzel steckt
tief im Koerper, damit beim Bewegen nie eine Luecke entsteht."""

import math

from kit import TAU, X90, Model, V, sec
from rig import Rig, ease
from skin import Path, Skin, ball, blade, coat, eye, scale_plate, spline, tooth, vein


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
def crystal_wing(m, s):
    """Schwinge: Panzerarm aus der Schulter, daran Kristallfedern, die einander ueberlappen."""
    r = m.r
    arm = [V((s * x, y, z)) for x, y, z in ((1.1, 0.7, -0.6), (3.2, 1.9, -0.9), (5.6, 3.5, -0.7), (8.2, 5.2, 0.3), (10.4, 6.6, 1.8))]
    thick = ((1.3, 1.15), (1.25, 0.95), (0.95, 0.72), (0.62, 0.5), (0.24, 0.2))
    path = Path([(*a, *t) for a, t in zip(arm, thick)], up=(0, 0.3, -1), n=6)
    sk = Skin([path.mesh(16)], 0.13, 3, 2600, 0.16, 0.7, seed=3 + s)
    sk.put(m, "hide")
    coat(m, sk, path, 0.16, 0.93, 11, 7, "plate", 0.12, 0.16, 0.55, skip=0.03, alt=("plate2", 0.3))
    # Membran: gespannte Haut zwischen Arm und Federn, haengt am ganzen Arm und am Rumpf
    P = path.P
    roots, tips = [], []
    n = 13
    for i in range(n):
        t = 0.1 + 0.88 * i / (n - 1)
        p, _, (w, h) = path.at(t)
        f = i / (n - 1)
        back = V((s * (0.10 + 0.95 * f), 0.05 + 0.62 * f, 1.0 - 0.45 * f)).normalized()
        l = (3.0 + 5.4 * math.sin(math.pi * (0.16 + 0.62 * f))) * r.uniform(0.92, 1.1)
        roots.append(p + V((0, -0.05, 0.1)))
        tips.append(p + back * l + V((0, -0.35 + 0.3 * f, 0)))
    for lay, (mat, k, off, wid) in enumerate((("shard", 1.0, 0.0, 0.8), ("shard", 0.78, 0.2, 0.66), ("shard2", 0.46, 0.34, 0.42))):
        for i in range(n):
            a, b = roots[i], tips[i]
            b = a.lerp(b, k * r.uniform(0.9, 1.05))
            j = min(i + 1, n - 1)
            side = (roots[j] - roots[max(0, j - 1)]) if j else V((s, 0, 0))
            blade(m, mat, a + V((0, off, 0)), b + V((0, off * 1.6, 0)), wid * (1.18 - 0.35 * i / n), 0.15, side, 0.02 * s, 5, None, 0.05, 0.42 if lay < 2 else 0.2)
    for i in range(n - 1):  # Haut zwischen den Federn, schliesst jede Luecke zum Arm
        q = [roots[i], roots[i + 1], roots[i + 1].lerp(tips[i + 1], 0.42), roots[i].lerp(tips[i], 0.42)]
        up = (q[1] - q[0]).cross(q[3] - q[0]).normalized() * 0.07
        vs = [p + up for p in q] + [p - up for p in q]
        m.emit("hide", vs, [(0, 1, 2, 3), (7, 6, 5, 4), (3, 2, 6, 7), (1, 0, 4, 5), (2, 1, 5, 6), (0, 3, 7, 4)], thr=30)
    for i in range(7):  # Dornen an der Vorderkante
        p, (x, y, d), (w, h) = path.at(0.24 + i * 0.11)
        q, _ = sk.first(p, y)
        if q:
            blade(m, "plate", q - y * 0.2, q + y * (0.95 - i * 0.07) + d * 0.7, 0.3, 0.09, d)
    sk.armor(m)
    for i in range(7):
        p, _, _ = path.at(0.08 + i * 0.12)
        vein(m, sk, p + V((0, 1, 0)), P[-1] - P[0], 7, 0.42, 0.06, fork=0.35)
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
    r = m.r
    body = Path([(0, 0.25, -5.6, 1.5, 1.35), (0, 0.45, -3.8, 2.15, 1.95), (0, 0.4, -1.4, 2.55, 2.35), (0, 0.1, 1.4, 2.3, 2.1), (0, -0.2, 4.0, 1.65, 1.5)], n=8)
    skull = Path([(0, 0.35, -9.3, 0.75, 0.42), (0, 0.6, -8.2, 1.25, 0.8), (0, 0.85, -6.8, 1.6, 1.1), (0, 0.7, -5.2, 1.7, 1.35)], n=8)
    sk = Skin([body.mesh(24), skull.mesh(20), ball((0, -0.3, -4.9), 1.55), *[ball((s * 1.7, 0.95, -0.9), 1.35) for s in (1, -1)], *[ball((s * 1.75, -0.9, -2.7), 0.95) for s in (1, -1)], *[ball((s * 1.05, 1.15, -7.0), 0.62, (1, 0.7, 1.7)) for s in (1, -1)]], 0.12, 5, 9000, 0.2, 0.5, (1, 1, 0.6), 1)
    sk.put(m, "hide")
    coat(m, sk, body, 0.04, 0.97, 12, 13, "plate", 0.16, 0.2, 0.5, -0.45, math.pi + 0.45, skip=0.02, alt=("plate2", 0.28))
    coat(m, sk, body, 0.05, 0.96, 13, 5, "plate2", 0.1, 0.09, 0.25, math.pi + 0.55, TAU - 0.55, skip=0.03)
    coat(m, sk, skull, 0.06, 0.9, 7, 8, "plate", 0.13, 0.12, 0.5, -0.1, math.pi + 0.1, alt=("plate2", 0.3))
    crest(m, sk, skull, 0.45, 0.98, 4, lambda t: 0.6 + t * 0.5)
    crest(m, sk, body, 0.06, 0.96, 11, lambda t: 1.0 + 0.75 * math.sin(math.pi * min(1, t * 1.1 + 0.1)))
    crest(m, sk, body, 0.02, 0.9, 8, lambda t: 0.8 - t * 0.2, "plate2", pair=0.75)
    sk.armor(m)
    for s in (1, -1):
        for x, y, z, q in ((1.35, 1.35, -7.3, 0.24), (1.15, 0.95, -8.2, 0.17), (1.6, 0.75, -6.8, 0.19), (1.75, 1.35, -6.2, 0.16), (1.9, 1.3, -5.5, 0.13), (1.98, 1.3, -4.9, 0.11), (1.9, 0.05, -5.7, 0.2)):
            eye(m, sk, (x * s, y, z), (s, 0.35, -0.5), q)
        for i in range(9):  # Oberkiefer
            z = -9.35 + i * 0.36
            q, _ = sk.near((s * (0.62 + i * 0.12), 0.0, z))
            tooth(m, q + V((0, 0.05, 0)), (s * 0.12, -1, -0.12), 0.62 - 0.03 * i + 0.2 * (i % 3 == 0), 0.12, bend=(0, 0, 0.5))
        for i in range(17):
            vein(m, sk, sk.out((0, 0.2, -5.0 + i * 0.46), (s, r.uniform(-0.9, 0.75), 0))[0] or (s, 0, 0), (s * 0.1, r.uniform(-0.6, 0.6), 1), 8, 0.4, r.uniform(0.045, 0.085), fork=0.3)
        with m.at(s * 1.98, 0.5, -4.3, 0, 0, -s * X90):  # Kiemenmaschine
            m.tubeh("blk", 0.62, 0.36, 0.36, 14, 0.05)
            m.lathe("vein", [(0.35, 0.1), (0.2, 0.2), (0, 0.22)], 12)
            for _ in m.around(8, 0.62):
                m.box("met", 0.12, 0.3, 0.12, 0.02)
        for i in range(5):
            m.tube("blk", [(s * 2.0, 0.75 - i * 0.24, -4.0), (s * 2.42, 0.65 - i * 0.24, -3.3), (s * 2.35, 0.5 - i * 0.26, -2.5)], 0.075, 6, 4)

    def jaw():
        p = Path([(0, -0.35, -9.0, 0.55, 0.26), (0, -0.62, -8.0, 0.98, 0.36), (0, -0.7, -6.6, 1.35, 0.5), (0, -0.5, -5.1, 1.35, 0.7)], n=7)
        j = Skin([p.mesh(18)], 0.11, 3, 1800, 0.13, 0.7, seed=5)
        j.put(m, "hide")
        coat(m, j, p, 0.03, 0.85, 7, 6, "plate", 0.12, 0.12, 0.5, math.pi - 0.1, TAU + 0.1, alt=("plate2", 0.3))
        for s in (1, -1):
            for i in range(8):
                q, _ = j.near((s * (0.5 + i * 0.11), 0.1, -9.1 + i * 0.4))
                tooth(m, q, (s * 0.15, 1, -0.1), 0.5 + 0.2 * (i % 3 == 1), 0.1, bend=(0, 0, 0.5))
            for i in range(4):
                blade(m, "plate", (s * (0.45 + i * 0.27), -0.75, -8.8 + i * 0.75), (s * (0.6 + i * 0.32), -1.75 + i * 0.12, -8.9 + i * 0.85), 0.28, 0.1, (0, 0, 1))
    at(m, jaw, "jaw", (0, 0.0, -5.1))
    for s, k in ((1, "R"), (-1, "L")):
        at(m, lambda s=s: crystal_wing(m, s), "wing" + k, (s * 1.7, 0.95, -0.8))
        at(m, lambda s=s: flipper(m, s, (1.65, -0.95, -2.7), (5.6, -4.1, 0.6), 0.95, 7), "fin" + k, (s * 1.7, -0.9, -2.7))
        at(m, lambda s=s: flipper(m, s, (1.3, -0.8, 2.0), (4.1, -2.7, 4.6), 0.68, 9), "back" + k, (s * 1.2, -0.7, 2.0))

    def tail(rows, up, seed, a, b, last):
        def f():
            p = Path(rows, n=6)
            t = Skin([p.mesh(18)], 0.12, 3, 1900, 0.16, 0.6, seed=seed)
            t.put(m, "hide")
            coat(m, t, p, a, b, 7, 10, "plate", 0.13, 0.17, 0.5, alt=("plate2", 0.3))
            crest(m, t, p, a, b, 5, lambda q: up * (1 - q * 0.4))
            t.armor(m)
            for i in range(8):
                vein(m, t, p.at(0.12 + i * 0.09)[0] + V((r.choice((-2, 2)), r.uniform(-1, 1), 0)), (0, 0, 1), 6, 0.4, 0.055)
            if last:  # Schwanzfluke aus Klingen
                e = V(rows[-1][:3])
                for s in (1, -1):
                    for i in range(6):
                        blade(m, "plate" if i % 2 else "plate2", e + V((0, 0, -0.9 + i * 0.12)), e + V((s * (3.3 - i * 0.5), -0.15 * i, 1.1 + i * 0.55)), 0.55 - i * 0.04, 0.13, (0, 0, 1), 0.12, 4, "vein" if i % 2 == 0 else None, 0.05)
        return f
    at(m, tail([(0, 0.0, 2.6, 1.75, 1.6), (0, -0.25, 4.8, 1.5, 1.35), (0, -0.5, 6.8, 1.1, 1.0), (0, -0.55, 8.2, 0.85, 0.78)], 0.95, 11, 0.14, 0.95, 0), "tail1", (0, -0.15, 3.4))
    at(m, tail([(0, -0.5, 7.0, 0.95, 0.88), (0, -0.5, 8.8, 0.8, 0.72), (0, -0.35, 10.8, 0.5, 0.45), (0, -0.2, 12.4, 0.26, 0.22)], 0.7, 12, 0.2, 0.95, 1), "tail2", (0, -0.5, 7.6))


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
    r = m.r
    R = 4.6
    eyes = [((-0.62, -0.02, -1), 1.35), ((0.75, 0.42, -0.75), 1.65), ((0.25, -0.72, -0.8), 0.72), ((-0.9, 0.3, 0.7), 1.2), ((0.5, -0.1, 1), 1.4)]
    dirs = [(V(d).normalized(), q) for d, q in eyes]
    m.ball("blk", R, 48)
    # Panzerfelder in Baendern, um die Augen frei
    bands = [(-80, -58, 8), (-55, -34, 14), (-31, -8, 20), (-3, 20, 22), (23, 44, 17), (47, 66, 11)]
    P = lambda a, b, q: V((math.cos(b) * math.sin(a) * q, math.sin(b) * q, -math.cos(b) * math.cos(a) * q))  # noqa: E731
    for b0, b1, n in bands:
        for i in range(n):
            a0, a1 = (i + 0.03) / n * TAU, (i + 0.97) / n * TAU
            c = P((a0 + a1) / 2, math.radians((b0 + b1) / 2), 1)
            if any(c.dot(d) > math.cos(q / R * 1.12) for d, q in dirs):
                continue
            up = 0.05 + r.choice((0, 0.06, 0.13))
            grid = [[(P(a0 + (a1 - a0) * k / 2, math.radians(b0 + (b1 - b0) * j / 2), R), P(a0 + (a1 - a0) * k / 2, math.radians(b0 + (b1 - b0) * j / 2), 1)) for k in range(3)] for j in range(3)]
            scale_plate(m, r.choice(("gun", "gun", "plate", "blk")), grid, 0.08 + up, 0, 0)
            q = [grid[0][0][0], grid[0][2][0], grid[2][2][0], grid[2][0][0]]
            q = [p + p.normalized() * (0.09 + up) for p in q]
            if (q[2] - q[0]).cross(q[3] - q[1]).dot(c) < 0:
                q = [q[1], q[0], q[3], q[2]]
            z = [p.lerp(sum(q, V()) / 4, 0.12) for p in q]
            m.clad(z, "gun", 0.8, 0.05, 0.04, 0.75, ("blk", 0.3), "red" if r.random() < 0.5 else "vein", 0.14, 0.22)
    for b in (-56.5, -32.5, -5.5, 21.5, 45.5):
        a = math.radians(b)
        with m.at(0, math.sin(a) * R):
            m.torus("met", math.cos(a) * R + 0.02, 0.09, 72, 6)
    for i in range(6):  # Spanten von Pol zu Pol
        a = (i + 0.5) / 6 * TAU
        c = [P(a, math.radians(-66 + k * 7.5), R + 0.16) for k in range(18)]
        for k in range(17):
            mid = (c[k] + c[k + 1]).normalized()
            if not any(mid.dot(d) > math.cos(q / R * 1.35) for d, q in dirs):
                m.beam("blk", c[k], c[k + 1], 0.42, 0.2, 0.04)
                if k % 3 == 1:
                    m.beam("red", c[k] + mid * 0.12, c[k + 1] + mid * 0.12, 0.05, 0.05, 0)
    for d, q in dirs:
        old = m.m
        from mathutils import Matrix
        m.m = old @ Matrix.Translation(d * (R * math.cos(q / R) + 0.32)) @ d.to_track_quat("Y", "Z").to_matrix().to_4x4()
        lens(m, q)
        m.m = old
    for s in (1, -1):  # Polkappen
        with m.at(0, s * R * 0.9, 0, 0 if s > 0 else math.pi):
            m.lathe("gun", [(2.0, 0), (1.95, 0.35), (1.55, 0.6), (1.4, 0.6), (1.35, 0.45), (0, 0.45)], 28, thr=30)
            with m.at(0, 0.52):
                m.torus("vein", 1.2, 0.07, 36, 5)
                m.torus("vein", 0.7, 0.04, 28, 5)
            for _ in m.around(14, 1.75):
                m.box("blk", 0.4, 0.62, 0.3, 0.05)
    for i in range(16):  # Greifarme an der Kugel
        d = P(r.uniform(0, TAU), r.uniform(-0.9, 1.0), 1)
        if any(d.dot(e) > math.cos(q / R * 1.4) for e, q in dirs):
            continue
        a = d * R
        b = a + (d + V((r.uniform(-0.4, 0.4), r.uniform(-0.2, 0.5), r.uniform(-0.4, 0.4)))) * 0.85
        c = b + (d * 0.4 + V((r.uniform(-0.9, 0.9), r.uniform(-0.6, 0.9), r.uniform(-0.9, 0.9)))) * 0.8
        m.beam("met", a, b, 0.13, 0.13, 0.02)
        m.beam("blk", b, c, 0.1, 0.1, 0.02)
        for k in (-1, 1):
            m.rod("met", c, c + (c - b).normalized() * 0.3 + V((0.1 * k, 0.08 * k, 0)), 0.03, 4)

    def ring():
        R2 = 9.2
        m.tubeh("blk", R2 + 0.85, R2 - 0.85, 0.55, 72, 0.1)
        n = 36
        for i in m.around(n, R2):
            w = TAU * R2 / n
            for s in (1, -1):
                with m.at(0, 0.55 if s > 0 else 0, 0, 0 if s > 0 else math.pi):
                    m.clad([(-w * 0.52, 0, 0.8), (w * 0.52, 0, 0.8), (w * 0.44, 0, -0.8), (-w * 0.44, 0, -0.8)], "gun", 0.9, 0.09, 0.04, 0.85, ("plate", 0.35), "vein", 0.12, 0.3)
            for s in (1, -1):
                with m.at(0, 0.06, s * 0.82):
                    m.box("gun" if i % 3 else "blk", w * 0.8, 0.42, 0.24, 0.05)
                    if i % 2:
                        with m.at(0, 0.16, s * 0.12):
                            m.box("red" if i % 6 == 1 else "vein", w * 0.5, 0.07, 0.04, 0)
            if i % 4 == 0:
                with m.at(0, 0.5):
                    m.armor(1.2, 0.6 + (i % 3) * 0.3, 1.1, t=0.8, size=0.6, lit="vein", p=0.3, tech=0.3, b=0.05, ph=0.05)
                m.rod("met", (0.3, 1, 0), (0.3, 1.9 + (i % 5) * 0.2, 0), 0.03, 4)
            elif i % 4 == 2:
                m.gun(0, 0.55, 0.2, 0.9, "vein")
        for i in m.around(3, R2 + 0.6, 0.55):  # drei Werfer nach aussen
            with m.at(0, -0.35, 0.2):
                m.armor(1.5, 1.2, 3.6, t=0.85, u=0.95, size=0.8, lit="vein", p=0.25, tech=0.25, b=0.08, ph=0.06)
            with m.at(0, 0.25, 1.9, X90):
                m.tubeh("met", 0.5, 0.36, 1.0, 14, 0.05)
                m.lathe("vein", [(0.35, 0.4), (0.15, 0.6), (0, 0.65)], 12)
        for i in m.around(3, R2 - 1.2, 0.55):  # Traeger nach innen, halten die Kugel
            m.beam("gun", (0, 0.25, 0.6), (0, 0.25, -3.1), 0.7, 0.4, 0.06)
            m.beam("vein", (0, 0.5, 0.4), (0, 0.5, -2.9), 0.12, 0.05, 0)
    with m.at(0, -1.1, 0, 0.0):
        with m.moving("ring", 0, 0, 0):
            ring()

    def drone(k):
        with m.at(0, 0, 0, X90):
            lens(m, 0.95)
            with m.at(0, -1.0):
                m.cyl("gun", 0.75, 1.15, 0.8, 18, 0.06)
                for _ in m.around(8, 1.02):
                    m.box("blk", 0.3, 1.1, 0.3, 0.05)
            with m.at(0, -2.1):
                m.armor(0.9, 1.2, 0.7, size=0.5, lit="vein", p=0.3, b=0.05)
            with m.at(0, -3.0):
                m.cyl("blk", 0.2, 0.32, 1.0, 10)
            for q in (0, 1, 2):
                a = q / 3 * TAU
                m.beam("met", (math.cos(a) * 0.9, -0.6, math.sin(a) * 0.9), (math.cos(a) * 1.9, -1.4 - 0.3 * q, math.sin(a) * 1.9), 0.14, 0.1, 0.02)
                m.beam("gun", (math.cos(a) * 1.9, -1.4 - 0.3 * q, math.sin(a) * 1.9), (math.cos(a) * 2.1, -2.8, math.sin(a) * 2.1), 0.22, 0.12, 0.03)
    for i, p in enumerate(((-8.2, 4.6, -1.5), (8.6, 5.6, 1.0), (1.5, -7.2, -4.2))):
        with m.moving("drone%d" % (i + 1), *p):
            drone(i)


# ---------- Leerentitan: gepanzerter Riese mit Schwert und Schulterkanonen ----------
def shell(m, path, t0, t1, a0, a1, mat="plate", h=0.12, up=0.0, k=1.0, nj=5, ni=5, tip=0.0):
    """Glatte Panzerschale um ein Glied, mit Abstand up."""
    g = []
    for j in range(nj):
        p, (x, y, _), (w, hh) = path.at(t0 + (t1 - t0) * j / (nj - 1))
        row = []
        for i in range(ni):
            a = a0 + (a1 - a0) * i / (ni - 1)
            d = x * math.cos(a) * w * k + y * math.sin(a) * hh * k
            row.append((p + d + d.normalized() * up, d.normalized()))
        g.append(row)
    scale_plate(m, mat, g, h, tip, 0)
    if k == 1 and not tip and abs(a1 - a0) < 2:  # zweite Lage: Rahmen, Rippen, Kleinteile
        q = lambda j, i, o: g[j][i][0] + g[j][i][1] * (h + o)  # noqa: E731
        for b0, b1 in ((0, 1), (nj - 2, nj - 1)):
            f = [[(g[b][i][0] + g[b][i][1] * h * 0.75, g[b][i][1]) for i in range(1, ni - 1)] for b in (b0, b1)]
            f = [f[0], [(x[0].lerp(y[0], 0.5), y[1]) for x, y in zip(*f)], f[1]]
            if ni - 2 > 1:
                scale_plate(m, "plate2" if mat == "plate" else "plate", [[r0[0], (r0[0][0].lerp(r0[-1][0], 0.5) + r0[0][1] * 0.03, r0[0][1]), r0[-1]] for r0 in f], 0.09, 0, 0)
        for i in range(1, ni - 1):
            m.beam("blk", q(1, i, 0.0), q(nj - 2, i, 0.0), 0.07, 0.05, 0.01)
        c = [q(1, 1, 0.01), q(1, ni - 2, 0.01), q(nj - 2, ni - 2, 0.01), q(nj - 2, 1, 0.01)]
        if (c[2] - c[0]).cross(c[3] - c[1]).dot(g[nj // 2][ni // 2][1]) < 0:
            c = [c[1], c[0], c[3], c[2]]
        m.bits(c, 3)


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
            m.beam("vein", g[e], g[f], 0.045, 0.045, 0)


def joint(m, p, r, d=(0, 0, 1)):
    from mathutils import Matrix
    m.ball  # Kugelgelenk mit leuchtendem Kern
    old = m.m
    m.m = old @ Matrix.Translation(V(p)) @ V(d).normalized().to_track_quat("Y", "Z").to_matrix().to_4x4()
    m.lathe("blk", [(0, -r), (r * 0.8, -r * 0.7), (r, 0), (r * 0.95, r * 0.4), (r * 0.7, r * 0.62), (r * 0.62, r * 0.5), (0, r * 0.5)], 20, thr=40)
    m.lathe("vein", [(r * 0.55, r * 0.52), (r * 0.4, r * 0.66), (0, r * 0.72)], 16, thr=80)
    m.torus("met", r * 0.98, r * 0.1, 20, 6)
    m.m = old


def hand(m, s, w, grip):
    """Panzerhand mit Fingern; grip = Faust."""
    m.box("plate", 0.95, 0.5, 0.95, 0.12)
    for i in range(4):
        x = -0.36 + i * 0.24
        a = [(x, 0.1, -0.35), (x, -0.45, -0.55), (x, -0.85, -0.3), (x, -0.85, 0.12)] if grip else [(x, 0.1, -0.2), (x * 1.15, -0.5, -0.35), (x * 1.25, -1.0, -0.25), (x * 1.3, -1.4, 0.0)]
        for p, q in zip(a, a[1:]):
            m.beam("plate2", p, q, 0.21, 0.24, 0.05)
        for p in a[1:3]:
            with m.at(*p):
                m.ball("met", 0.12, 8)
    m.beam("plate2", (s * 0.45, 0.1, 0.2), (s * 0.62, -0.5, 0.35), 0.24, 0.24, 0.05)
    m.beam("plate2", (s * 0.62, -0.5, 0.35), (s * (0.2 if grip else 0.6), -0.9, 0.3), 0.2, 0.2, 0.04)


def limb(m, rows, seed, up=(0, 0, -1)):
    p = Path(rows, up=up, n=6)
    k = Skin([p.mesh(16)], 0.09, 2, 1000, 0.07, 0.9, seed=seed)
    k.put(m, "hide")
    return p


def void_titan(m):
    r = m.r
    H = math.pi / 2
    # Rumpf: Muskelhaut, darauf Brust-, Bauch- und Rueckenschalen
    trunk = Path([(0, -1.6, 0.1, 1.15, 0.85), (0, -0.4, 0.05, 1.15, 0.85), (0, 1.0, 0, 1.45, 1.05), (0, 2.8, -0.05, 2.2, 1.35), (0, 4.2, 0.05, 2.15, 1.25), (0, 5.0, 0.1, 0.9, 0.8)], up=(0, 0, -1), n=6)
    sk = Skin([trunk.mesh(24), ball((0, -1.7, 0.1), 1.35, (1.15, 0.75, 0.85)), *[ball((s * 1.05, 2.9, -0.75), 1.15, (1.05, 0.85, 0.7)) for s in (1, -1)], *[ball((s * 2.35, 4.0, 0.1), 1.05) for s in (1, -1)]], 0.1, 3, 5200, 0.1, 0.8, seed=41)
    sk.put(m, "hide")

    def on(pts, mat, h, lift=0.0, tip=0.0):  # Schale ueber der Haut: Raster aus Blickrichtungen
        g = []
        for row in pts:
            q = []
            for x, y, z in row:
                a, n = sk.out((x, y, 0.0), (x * 0.35, 0, z))
                if a is None:
                    a, n = sk.near((x, y, z * 1.5))
                n = (n + V((x * 0.2, 0, z)).normalized() * 0.6).normalized()
                q.append((a, n))
            g.append(q)
        scale_plate(m, mat, g, h, tip, lift)
    for s in (1, -1):
        X = lambda *v: [(s * x, y, -1) for x, y in v]  # noqa: E731
        on([X((0.12, 4.25), (1.1, 4.45), (2.0, 4.3)), X((0.42, 3.6), (1.25, 3.65), (2.3, 3.6)), X((0.62, 2.85), (1.35, 2.75), (2.25, 2.85)), X((0.35, 2.1), (1.0, 1.9), (1.85, 2.15))], "plate", 0.3)
        on([X((0.75, 4.05), (1.35, 4.12), (1.85, 4.0)), X((0.85, 3.5), (1.35, 3.5), (1.9, 3.45))], "plate2", 0.46)
        for i in range(5):  # Bauchplatten
            y = 1.75 - i * 0.55
            w = 0.95 - i * 0.05
            on([X((0.05, y), (w * 0.55, y + 0.08), (w, y + 0.18)), X((0.05, y - 0.28), (w * 0.55, y - 0.2), (w, y - 0.08)), X((0.05, y - 0.56), (w * 0.5, y - 0.48), (w * 0.92, y - 0.34))], "plate" if i % 2 else "plate2", 0.16, 0.08)
            m.tube("vein", [(s * (w + 0.12), y + 0.1, -1.15 + i * 0.06), (s * (w + 0.2), y - 0.35, -1.05 + i * 0.06)], 0.045, 4)
        B = lambda *v: [(s * x, y, 1) for x, y in v]  # noqa: E731
        on([B((0.1, 4.4), (1.1, 4.5), (2.1, 4.2)), B((0.1, 3.2), (1.1, 3.2), (2.1, 3.2)), B((0.1, 1.9), (0.9, 1.9), (1.7, 2.1))], "plate", 0.28)
        for i in range(5):
            on([B((0.06, 1.7 - i * 0.6), (0.6, 1.75 - i * 0.6), (1.15, 1.85 - i * 0.6)), B((0.06, 1.15 - i * 0.6), (0.6, 1.2 - i * 0.6), (1.1, 1.3 - i * 0.6))], "plate2", 0.16, 0.06)
        on([X((0.1, -1.0), (0.8, -0.8), (1.5, -0.75)), X((0.08, -1.7), (0.7, -1.7), (1.35, -1.6)), X((0.05, -2.5), (0.35, -2.4), (0.7, -2.2))], "plate", 0.22)
        q, _ = sk.out((s * 1.7, 2.75, 0), (0, 0, -1))
        joint(m, q + V((0, 0, -0.32)), 0.34, (0, 0, -1))
        m.tube("vein", [(s * 0.6, 3.1, -1.98), (s * 1.1, 3.75, -1.8), (s * 1.9, 4.05, -1.35)], 0.04, 4, 4)
    sk.armor(m)
    for s in (1, -1):
        for i in range(8):
            vein(m, sk, (s * r.uniform(0.7, 2.2), r.uniform(-0.8, 3.6), -1.2 if i % 3 else 1.2), (0, 1, 0), 6, 0.3, 0.04)
    for i in range(7):
        with m.at(0, 4.3 - i * 0.85, 1.35 - abs(i - 2) * 0.05):
            blade(m, "plate", (0, 0, -0.2), (0, 0.5, 1.0 - i * 0.05), 0.4, 0.14, (0, 1, 0))
    q, _ = sk.out((0, 3.05, 0), (0, 0, -1))  # Herz
    with m.at(q.x, q.y, q.z - 0.34, -X90):
        lens(m, 0.66)
    m.tube("vein", [(0, 2.3, -1.75), (0, 1.2, -1.35), (0, -0.6, -1.1)], 0.05, 4, 4)
    m.tube("blk", [(0, 4.6, 0.1), (0, 5.7, 0.0)], 0.55, 12)
    for s in (1, -1):
        for i in range(3):
            m.tube("met", [(s * 0.35, 4.6, -0.5 + i * 0.4), (s * 0.55, 5.15, -0.45 + i * 0.36), (s * 0.35, 5.6, -0.4 + i * 0.35)], 0.07, 5, 3)

    def head():
        h = Path([(0, 5.35, -0.35, 0.45, 0.42), (0, 5.8, -0.3, 0.62, 0.68), (0, 6.35, -0.12, 0.72, 0.78), (0, 6.85, 0.02, 0.52, 0.6)], up=(0, 0, -1), n=6)
        k = Skin([h.mesh(18)], 0.07, 2, 1500, 0.04, 1.2, seed=43)
        k.put(m, "hide")
        for s in (1, -1):
            A = lambda *v: [k.out((s * x, y, -0.1), (s * x * 0.9, 0, z)) for x, y, z in v]  # noqa: E731
            scale_plate(m, "plate", [A((0.05, 6.9, -1), (0.3, 6.88, -1), (0.42, 6.8, -0.4)), A((0.05, 6.6, -1), (0.36, 6.62, -1), (0.6, 6.55, -0.3)), A((0.05, 6.3, -1), (0.3, 6.38, -1), (0.62, 6.35, -0.3))], 0.1)
            scale_plate(m, "plate", [A((0.12, 6.05, -1), (0.4, 6.1, -1), (0.62, 6.1, -0.2)), A((0.1, 5.8, -1), (0.32, 5.8, -1), (0.55, 5.8, -0.2)), A((0.07, 5.5, -1), (0.22, 5.5, -1), (0.42, 5.55, -0.2))], 0.1)
            for x, y, w in ((0.28, 6.22, 0.17), (0.4, 6.42, 0.11), (0.22, 6.0, 0.07)):
                a, _ = k.out((s * x, y, -0.1), (s * x * 0.5, 0, -1))
                m.beam("vein", a + V((-s * w, -0.03, -0.05)), a + V((s * w, 0.05, -0.02)), 0.07, 0.06, 0)
            blade(m, "plate", (s * 0.45, 6.6, 0), (s * 0.95, 7.55, 0.1), 0.2, 0.09, (0, 0, 1), 0.05)
            blade(m, "plate", (s * 0.6, 6.25, 0.05), (s * 1.15, 6.85, 0.3), 0.2, 0.08, (0, 0, 1))
            blade(m, "plate2", (s * 0.22, 6.8, -0.35), (s * 0.35, 7.5, -0.35), 0.13, 0.07, (0, 0, 1))
            for i in range(3):
                tooth(m, (s * (0.05 + i * 0.09), 5.62 - i * 0.0, -1.02 + i * 0.05), (0, -1, -0.1), 0.2, 0.045)
        a, _ = k.out((0, 6.62, 0), (0, 0, -1))
        with m.at(a.x, a.y, a.z - 0.02, -X90):
            m.lathe("vein", [(0.15, 0), (0.1, 0.1), (0, 0.13)], 10, thr=80)
        blade(m, "plate", (0, 6.75, -0.2), (0, 7.6, 0.25), 0.3, 0.09, (0, 0, 1))
    at(m, head, "head", (0, 5.3, 0))

    def shoulder(s):  # Schulterpanzer, drei Lagen
        for i, (q, y) in enumerate(((1.62, 0.25), (1.45, -0.15), (1.3, -0.55))):
            p = Path([(s * 2.1, 4.35 + y, 0.05, q, q * 0.98), (s * 3.1, 4.3 + y, 0.05, q * 0.96, q * 0.92), (s * (4.05 - i * 0.12), 3.75 + y, 0.05, q * 0.6, q * 0.6)], up=(0, 1, 0), n=4)
            shell(m, p, 0.05, 1, 0.0, math.pi, "plate" if i % 2 == 0 else "plate2", 0.2, 0, 1, 5, 7, 0.35)
            if i == 0:  # Zierplatten, Rippen und Zeichen auf der obersten Lage
                for a0, a1 in ((0.12, 0.85), (1.0, 2.14), (2.29, 3.02)):
                    shell(m, p, 0.12, 0.5, a0, a1, "plate2", 0.1, 0.22, 1.0, 4, 4)
                    shell(m, p, 0.55, 0.9, a0 + 0.08, a1 - 0.08, "plate", 0.1, 0.22, 1.0, 4, 4)
                for a0 in (0.5, 2.62):
                    runes(m, p, a0, 0.16, 0.86, 0.42, 4, 0.24)
        for i in range(3):
            blade(m, "plate", (s * (2.7 + i * 0.4), 5.5 - i * 0.25, 0.0), (s * (3.3 + i * 0.5), 6.4 - i * 0.35, 0.35), 0.34, 0.12, (0, 0, 1))
        m.tube("vein", [(s * 2.3, 5.55, -1.2), (s * 3.1, 5.25, -1.32), (s * 3.75, 4.5, -1.05)], 0.05, 4, 4)

    def cannon(s):  # Schulterkanone
        with m.at(s * 2.3, 5.3, 0.9, 0.2, -s * 0.22):
            m.beam("met", (0, -0.9, 0.2), (0, 0.6, 0.2), 0.7, 0.7, 0.1)
            with m.at(0, 1.0, 1.6, -X90):
                m.cyl("blk", 0.85, 0.95, 1.6, 20, 0.12)
                with m.at(0, 1.5):
                    m.cyl("gun", 0.72, 0.72, 2.6, 20, 0.08)
                for y in (0.35, 0.95, 1.9, 2.5, 3.1):
                    with m.at(0, y):
                        m.torus("met", 0.96 if y < 1.5 else 0.78, 0.09, 20, 6)
                for i in m.around(8, 0.86):
                    m.box("gun" if i % 2 else "blk", 0.34, 1.35, 0.26, 0.05)
                    with m.at(0, 1.75, -0.12):
                        m.box("vein" if i % 4 == 0 else "blk", 0.12, 1.9, 0.12, 0)
                with m.at(0, 4.0):
                    m.tubeh("blk", 0.95, 0.6, 0.85, 20, 0.1)
                    with m.at(0, 0.75):
                        m.torus("vein", 0.72, 0.07, 24, 5)
                    m.lathe("core", [(0.6, 0.35), (0.3, 0.5), (0, 0.58)], 16, thr=80)

    def arm(s):
        a, e, w = V((s * 3.05, 3.85, 0.05)), V((s * 4.35, 1.1, 0.15)), V((s * (5.0 if s < 0 else 4.7), -1.6, -1.0))
        p = limb(m, [(*a, 0.85, 0.85), (*a.lerp(e, 0.45), 0.78, 0.8), (*e, 0.5, 0.52)], 45)
        shell(m, p, 0.3, 0.9, 0.2, math.pi - 0.2, "plate", 0.13, 0.05)
        shell(m, p, 0.3, 0.9, math.pi + 0.3, TAU - 0.3, "plate2", 0.12, 0.05)
        f = limb(m, [(*e, 0.55, 0.55), (*e.lerp(w, 0.35), 0.82, 0.8), (*e.lerp(w, 0.8), 0.55, 0.55), (*w, 0.42, 0.42)], 46)
        for i in range(4):
            shell(m, f, 0.1, 0.92, H * i + 0.12, H * (i + 1) - 0.12, "plate" if i % 2 else "plate2", 0.16, 0.05, 1, 5, 4)
        runes(m, f, H * 0.5, 0.25, 0.8, 0.26, 5, 0.17)
        joint(m, e + V((s * 0.1, 0, -0.35)), 0.5, (s * 0.8, 0, -0.7))
        d = (w - e).normalized()
        for i in range(3):  # Ellenbogenklingen
            q = e.lerp(w, 0.15 + i * 0.2)
            blade(m, "plate", q + V((s * 0.4, 0, 0.45)), q + V((s * 0.95, 0.9 - i * 0.15, 1.45)), 0.35, 0.11, d)
        from mathutils import Matrix
        old = m.m
        m.m = old @ Matrix.Translation(w) @ (-d).to_track_quat("Y", "X").to_matrix().to_4x4()
        with m.at(0, -0.35):
            hand(m, s, 1, s < 0)
        m.m = old
        if s < 0:  # Schwert: Griff in der Faust, Klinge nach vorn unten
            g = w + d * 0.95
            b = V((-0.42, -0.42, -1)).normalized()
            m.tube("met", [g - b * 1.6, g + b * 0.9], 0.17, 8)
            blade(m, "plate", g - b * 1.5, g - b * 2.7, 0.4, 0.16, (0, 1, 0))
            c = g + b * 1.0
            x = b.cross(V((0, 1, 0))).normalized()
            up = x.cross(b).normalized()
            joint(m, c - x * 0.1, 0.55, -x)
            for q in (1, -1):
                blade(m, "plate", c, c + up * q * 1.6 - b * 0.5, 0.45, 0.2, b)
                blade(m, "plate2", c + b * 0.3, c + up * q * 1.1 + b * 1.0, 0.35, 0.18, b)
                blade(m, "plate", c + b * 0.2 + up * q * 0.42, c + b * 5.8 + up * q * 0.45, 0.34, 0.16, up * q, 0, 4)
            blade(m, "shard", c + b * 0.1, c + b * 9.4, 1.0, 0.13, up, 0, 5, "vein", 0.06)
            blade(m, "shard2", c + b * 0.4, c + b * 7.6, 0.45, 0.22, up, 0, 4)

    def leg(s):
        h, k, f = V((s * 1.05, -1.9, 0.1)), V((s * 1.75, -5.4, -0.45)), V((s * 2.05, -9.0, 0.35))
        p = limb(m, [(*h, 0.98, 1.0), (*h.lerp(k, 0.4), 1.0, 1.05), (*k, 0.62, 0.66)], 47)
        for i in range(4):
            shell(m, p, 0.16, 0.88, H * i + 0.1, H * (i + 1) - 0.1, "plate" if i < 2 else "plate2", 0.17, 0.06, 1, 5, 4)
        runes(m, p, H * (0.45 if s < 0 else 1.55), 0.26, 0.8, 0.28, 6, 0.24)
        q = limb(m, [(*k, 0.6, 0.62), (*k.lerp(f, 0.32), 0.85, 0.9), (*k.lerp(f, 0.8), 0.52, 0.55), (*f, 0.5, 0.5)], 48)
        for i in range(4):
            shell(m, q, 0.1, 0.95, H * i + 0.1, H * (i + 1) - 0.1, "plate" if i < 2 else "plate2", 0.18, 0.06, 1, 5, 4)
        joint(m, k + V((0, 0, -0.45)), 0.62, (0, 0.1, -1))
        blade(m, "plate", k + V((0, 0.3, -0.75)), k + V((0, 1.5, -1.25)), 0.5, 0.14, (1, 0, 0))
        blade(m, "plate", k + V((s * 0.55, 0, 0)), k + V((s * 1.3, 1.4, 0.4)), 0.45, 0.13, (0, 0, 1))
        for i in range(2):  # Hueftschuerze
            blade(m, "plate" if i else "plate2", h + V((s * (0.75 + i * 0.25), 0.7, 0.1)), h + V((s * (1.35 + i * 0.35), -1.9 + i * 0.5, 0.05)), 0.85 - i * 0.2, 0.15, (0, 0, 1))
        with m.at(f.x, f.y - 0.95, f.z):
            m.armor(1.25, 0.85, 1.7, size=0.6, t=0.75, u=0.8, b=0.1, mat="plate", alt=("plate2", 0.4))
            for i in (-1, 0, 1):
                m.beam("plate2", (i * 0.42, 0.35, -0.7), (i * 0.52, 0.12, -1.75), 0.38, 0.42, 0.08)
    for s, k in ((1, "R"), (-1, "L")):
        shoulder(s)
        at(m, lambda s=s: arm(s), "arm" + k, (s * 2.9, 4.0, 0.05))
        at(m, lambda s=s: leg(s), "leg" + k, (s * 1.05, -1.9, 0.1))
        at(m, lambda s=s: cannon(s), "gun" + k, (s * 2.3, 5.0, 0.9))

    def shards(seed):  # Truemmerplatten schweben um den Riesen
        r.seed(seed)
        for i in range(9):
            a = r.uniform(0, TAU)
            q = r.uniform(6.2, 8.0)
            c = V((math.cos(a) * q, r.uniform(-5, 6.5), math.sin(a) * q))
            u = V((r.uniform(-1, 1), r.uniform(0.3, 1), r.uniform(-1, 1))).normalized()
            blade(m, r.choice(("plate", "plate2")), c - u * r.uniform(0.3, 0.8), c + u * r.uniform(0.5, 1.4), r.uniform(0.25, 0.6), 0.12, (r.uniform(-1, 1), 0, r.uniform(-1, 1)), 0.2, 3, "vein" if i % 3 == 0 else None, 0.04)
    at(m, lambda: shards(5), "orbit1", (0, 0, 0))
    at(m, lambda: shards(9), "orbit2", (0, 0, 0))


TITANS = ("ancient_leviathan", "planet_eater", "rogue_ai_nexus", "void_titan")


def make(name):
    m = Model(sum(map(ord, name)))
    globals()[name](m)
    return m
