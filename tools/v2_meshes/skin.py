"""Organische Koerper fuer die Titanen: Grundformen verschmelzen zu EINER Haut (Voxel), werden geglaettet,
bekommen Relief und dienen danach als Unterlage fuer Panzerplatten, Dornen, Adern und Augen."""

import math

import bpy
from kit import TAU
from mathutils import Matrix, Vector as V, noise
from mathutils.bvhtree import BVHTree


def spline(P, n):
    P = [V(p) for p in P]
    out = []
    for i in range(len(P) - 1):
        a, b, c, d = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, len(P) - 1)]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return out + [P[-1]]


def lerp_row(R, t):
    x = t * (len(R) - 1)
    i = min(int(x), len(R) - 2)
    f = x - i
    return [a + (b - a) * f for a, b in zip(R[i], R[i + 1])]


class Path:
    """Weiche Achse mit Querschnitt: rows = [(x, y, z, halbe Breite, halbe Hoehe)], up = Oben des Querschnitts."""

    def __init__(self, rows, up=(0, 1, 0), n=6):
        self.P = spline([r[:3] for r in rows], n)
        self.S = [V((*s, 0)) if len(s) == 2 else s for s in ([r[3], r[4]] for r in rows)]
        w = spline([(r[3], r[4], 0) for r in rows], n)
        self.S = [(max(0.02, q.x), max(0.02, q.y)) for q in w]
        self.F, u = [], V(up).normalized()
        for i in range(len(self.P)):
            d = (self.P[min(i + 1, len(self.P) - 1)] - self.P[max(i - 1, 0)]).normalized()
            x = u.cross(d).normalized()
            u = d.cross(x).normalized()
            self.F.append((x, u.copy(), d))

    def at(self, t):
        x = max(0, min(1, t)) * (len(self.P) - 1)
        i = min(int(x), len(self.P) - 2)
        f = x - i
        a, b = self.F[i], self.F[i + 1]
        s = [self.S[i][k] + (self.S[i + 1][k] - self.S[i][k]) * f for k in (0, 1)]
        return self.P[i].lerp(self.P[i + 1], f), [a[k].lerp(b[k], f).normalized() for k in range(3)], s

    def ring(self, i, seg=20, k=1):
        p, (x, y, _), (w, h) = self.P[i], self.F[i], self.S[i]
        return [p + x * math.cos(a / seg * TAU) * w * k + y * math.sin(a / seg * TAU) * h * k for a in range(seg)]

    def mesh(self, seg=20):
        vs, fs, n = [], [], len(self.P)
        for i in range(n):
            vs += self.ring(i, seg)
        for i in range(n - 1):
            fs += [(i * seg + a, i * seg + (a + 1) % seg, (i + 1) * seg + (a + 1) % seg, (i + 1) * seg + a) for a in range(seg)]
        for i, s in ((0, -1), (n - 1, 1)):  # runde Enden
            p, (_, _, d), (w, h) = self.P[i], self.F[i], self.S[i]
            c = len(vs)
            mid = [p.lerp(q, 0.72) + d * s * min(w, h) * 0.55 for q in self.ring(i, seg)]
            vs += mid + [p + d * s * min(w, h) * 0.8]
            for a in range(seg):
                b = (a + 1) % seg
                q = (i * seg + a, i * seg + b, c + b, c + a)
                e = (c + a, c + b, c + seg)
                fs += [q, e] if s > 0 else [q[::-1], e[::-1]]
        return vs, fs


def ball(c, r, s=(1, 1, 1)):
    vs, fs, n, m = [], [], 14, 20
    for i in range(1, n):
        a = math.pi * i / n
        vs += [V((c[0] + math.sin(a) * math.cos(b / m * TAU) * r * s[0], c[1] - math.cos(a) * r * s[1], c[2] - math.sin(a) * math.sin(b / m * TAU) * r * s[2])) for b in range(m)]
    lo, hi = len(vs), len(vs) + 1
    vs += [V((c[0], c[1] - r * s[1], c[2])), V((c[0], c[1] + r * s[1], c[2]))]
    for i in range(n - 2):
        fs += [(i * m + b, i * m + (b + 1) % m, (i + 1) * m + (b + 1) % m, (i + 1) * m + b) for b in range(m)]
    fs += [(lo, (b + 1) % m, b) for b in range(m)] + [(hi, (n - 2) * m + b, (n - 2) * m + (b + 1) % m) for b in range(m)]
    return vs, fs


class Skin:
    def __init__(self, shapes, voxel=0.12, smooth=6, tris=12000, relief=0.1, scale=0.55, flow=(1, 1, 1), seed=0, cut=()):
        vs, fs = [], []
        for a, b in shapes:
            o = len(vs)
            vs += [tuple(p) for p in a]
            fs += [tuple(o + i for i in q) for q in b]
        me = bpy.data.meshes.new("skin")
        me.from_pydata(vs, [], fs)
        ob = bpy.data.objects.new("skin", me)
        bpy.context.scene.collection.objects.link(ob)
        md = ob.modifiers.new("r", "REMESH")
        md.mode, md.voxel_size = "VOXEL", voxel
        md = ob.modifiers.new("s", "SMOOTH")
        md.factor, md.iterations = 0.5, smooth
        me = self._take(ob)
        off = V((seed * 7.3, seed * 3.1, seed * 5.7))
        nor = [v.normal.copy() for v in me.vertices]
        for v, n in zip(me.vertices, nor):
            q = V((v.co.x * flow[0], v.co.y * flow[1], v.co.z * flow[2])) * scale + off
            v.co += n * relief * (noise.ridged_multi_fractal(q, 0.9, 2.1, 4, 1.0, 2.0) - 0.9)
        ob.data = me
        ob.modifiers.clear()
        for vs, fs in cut:  # Hoehlen aushoehlen (Rachen)
            c = bpy.data.meshes.new("cut")
            c.from_pydata([tuple(p) for p in vs], [], fs)
            co = bpy.data.objects.new("cut", c)
            bpy.context.scene.collection.objects.link(co)
            md = ob.modifiers.new("c", "BOOLEAN")
            md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", co
        md = ob.modifiers.new("d", "DECIMATE")
        md.ratio = min(1, tris / max(1, sum(len(p.vertices) - 2 for p in me.polygons)))
        me = self._take(ob)
        self.v = [v.co.copy() for v in me.vertices]
        self.f = [tuple(p.vertices) for p in me.polygons]
        bpy.data.objects.remove(ob)
        self.tree = BVHTree.FromPolygons(self.v, self.f)
        self.over = None

    def armor(self, m):
        """Merkt sich die Panzerung, damit Adern und Augen darauf statt darunter sitzen."""
        inv, vs, fs = m.m.inverted(), [], []
        for part, _, _, pts, *_ in m.f:
            if part == m.part:
                fs.append(tuple(range(len(vs), len(vs) + len(pts))))
                vs += [inv @ p for p in pts]
        self.over = BVHTree.FromPolygons(vs, fs)

    def top(self, p, n, far=0.8):
        if self.over is None:
            return p
        h = self.over.ray_cast(p + n * far, -n, far + 0.1)
        return h[0] if h[0] else p

    @staticmethod
    def _take(ob):
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        return bpy.data.meshes.new_from_object(ob.evaluated_get(dg), depsgraph=dg)

    def put(self, m, mat, thr=70):
        m.emit(mat, self.v, self.f, thr=thr)

    def out(self, p, d, far=60):
        """Aeusserster Hautpunkt von p in Richtung d."""
        d = V(d).normalized()
        h = self.tree.ray_cast(V(p) + d * far, -d)
        return (h[0], h[1]) if h[0] else (None, None)

    def first(self, p, d, far=60):
        """Erste Hautstelle von innen nach aussen: bleibt am gemeinten Glied."""
        d = V(d).normalized()
        h = self.tree.ray_cast(V(p), d, far)
        return (h[0], h[1]) if h[0] else (None, None)

    def near(self, p):
        h = self.tree.find_nearest(V(p))
        return h[0], h[1]


def scale_plate(m, mat, q, h, tip=0.0, lift=0.0, rim=True):
    """Gewoelbte Platte ueber einem Raster q[j][i] = (Punkt, Normale); hinten spitz und abgehoben."""
    nj, ni = len(q), len(q[0])
    top, base = [], []
    for j in range(nj):
        t = j / (nj - 1)
        for i in range(ni):
            p, n = q[j][i]
            e = min(i, ni - 1 - i) / ((ni - 1) / 2)
            top.append(p + n * (h * (0.45 + 0.55 * e) + lift * t))
            base.append(p - n * 0.06 + n * lift * t * 0.55)
    back = q[-1][ni // 2][0] - q[-2][ni // 2][0]
    if tip:
        for i in range(ni):
            e = 1 - abs(i - (ni - 1) / 2) / ((ni - 1) / 2)
            top[(nj - 1) * ni + i] += back * tip * e
            base[(nj - 1) * ni + i] += back * tip * e
    k = len(top)
    a = q[0][0][0]
    s = (q[0][-1][0] - a).cross(q[-1][0][0] - a).dot(q[nj // 2][ni // 2][1]) > 0
    fs, ed = [], []
    for j in range(nj - 1):
        for i in range(ni - 1):
            f = (j * ni + i, j * ni + i + 1, (j + 1) * ni + i + 1, (j + 1) * ni + i)
            fs.append(f if s else f[::-1])
            ed.append(False)
    rimv = [i for i in range(ni)] + [j * ni + ni - 1 for j in range(1, nj)] + [(nj - 1) * ni + i for i in range(ni - 2, -1, -1)] + [j * ni for j in range(nj - 2, 0, -1)]
    for a, b in zip(rimv, rimv[1:] + rimv[:1]):
        f = (b, a, a + k, b + k)
        fs.append(f if s else f[::-1])
        ed.append(rim)
    m.emit(mat, top + base, fs, ed, thr=38)


def coat(m, skin, path, t0, t1, rows, around, mat="plate", h=0.1, lift=0.12, tip=0.5, a0=0.0, a1=TAU, over=1.5, skip=0.0, alt=None, grow=None, fill=0.94):
    """Schuppenpanzer: Reihen versetzter Platten rund um eine Achse, dachziegelartig nach hinten."""
    full = a1 - a0 > TAU - 0.01
    for j in range(rows):
        t = t0 + (t1 - t0) * j / rows
        dt = (t1 - t0) / rows * over
        n = around
        for i in range(n):
            if m.r.random() < skip:
                continue
            o = (0.5 if j % 2 else 0) if full else 0
            u0, u1 = a0 + (a1 - a0) * (i + o + (1 - fill) / 2) / n, a0 + (a1 - a0) * (i + o + 1 - (1 - fill) / 2) / n
            if not full and j % 2 and i == n - 1 and n > 2:
                pass
            grid, ok = [], True
            for b in range(3):
                row = []
                for a in range(3):
                    ang = u0 + (u1 - u0) * a / 2
                    p, (x, y, _), (w, hh) = path.at(t + dt * b / 2)
                    d = x * math.cos(ang) / max(w, 0.05) + y * math.sin(ang) / max(hh, 0.05)
                    d = x * math.cos(ang) + y * math.sin(ang) if d.length < 1e-6 else (x * math.cos(ang) * w + y * math.sin(ang) * hh)
                    q, nn = skin.first(p, d)
                    if q is None or (q - p).length > max(w, hh) * 2.1:
                        ok = False
                        break
                    row.append((q, nn if nn.dot(d) > 0 else -nn))
                if not ok:
                    break
                grid.append(row)
            if not ok:
                continue
            k = grow(t, (u0 + u1) / 2) if grow else 1
            scale_plate(m, alt[0] if alt and m.r.random() < alt[1] else mat, grid, h * k * m.r.uniform(0.75, 1.3), tip * m.r.uniform(0.7, 1.3), lift * k * m.r.uniform(0.6, 1.4))


def blade(m, mat, base, tip, w, th, side, bend=0.0, seg=3, edge=None, ew=0.12, belly=0.0):
    """Klinge oder Dorn: rautenfoermiger Querschnitt, laeuft spitz zu. side = Richtung der Breite."""
    a, b = V(base), V(tip)
    d = b - a
    s = (V(side) - d * (V(side).dot(d) / max(d.length_squared, 1e-9))).normalized()
    n = d.cross(s).normalized()
    rs = []
    for i in range(seg):
        t = i / seg
        k = (1 - t) ** 0.75 * (0.8 + 0.9 * t if t < 0.35 else 1.12)
        k += belly * math.sin(math.pi * min(1, t * 1.25)) * (1 - t * 0.5)
        c = a + d * t + s * bend * d.length * math.sin(t * math.pi * 0.5) ** 2
        rs.append((c, k))
    end = b + s * bend * d.length
    vs = [p for c, k in rs for p in (c + s * w * k, c + n * th * k, c - s * w * k * 0.75, c - n * th * k)] + [end]
    fs = [(i * 4 + (j + 1) % 4, i * 4 + j, (i + 1) * 4 + j, (i + 1) * 4 + (j + 1) % 4) for i in range(seg - 1) for j in range(4)]
    e = len(vs) - 1
    fs += [((seg - 1) * 4 + (j + 1) % 4, (seg - 1) * 4 + j, e) for j in range(4)]
    fs.append((0, 1, 2, 3))
    c = sum(vs[:-1], V()) / (len(vs) - 1)
    f = fs[0]
    if (vs[f[1]] - vs[f[0]]).cross(vs[f[2]] - vs[f[0]]).dot(sum((vs[i] for i in f), V()) / 4 - c) < 0 and seg > 1:
        fs = [q[::-1] for q in fs]
    m.emit(mat, vs, fs, [True] * len(fs), thr=12)
    if edge:
        m.tube(edge, [c0 + s * w * k * 1.01 for c0, k in rs] + [end], lambda t: ew * (1 - t * 0.8), 4)


def vein(m, skin, p, d, n, step, r, mat="vein", wild=0.6, fork=0.18, deep=0, sink=0.35, calm=None):
    """Leuchtende Ader, die ueber die Haut laeuft und sich verzweigt. calm(p): nur dort bleibt sie stehen."""
    p, nn = skin.near(p)
    if p is None:
        return
    d = V(d).normalized()
    pts = [skin.top(p, nn) + nn * r * (1 - sink)]
    for i in range(n):
        w = V((m.r.uniform(-1, 1), m.r.uniform(-1, 1), m.r.uniform(-1, 1))) * wild
        d2 = d + w
        d2 -= nn * d2.dot(nn)
        if d2.length < 1e-3:
            break
        q, nq = skin.near(p + d2.normalized() * step * m.r.uniform(0.6, 1.3))
        if q is None or (q - p).length < step * 0.2:
            break
        if deep < 2 and m.r.random() < fork:
            vein(m, skin, q, d + nn.cross(d) * m.r.choice((-1.3, 1.3)), max(2, (n - i) // 2), step * 0.8, r * 0.65, mat, wild, fork, deep + 1, sink, calm)
        p, nn = q, nq
        pts.append(skin.top(p, nn) + nn * r * (1 - sink))
    if calm:  # laengstes ruhiges Stueck; der Weg selbst bleibt gleich, damit sich sonst nichts verschiebt
        runs = [[]]
        for q in pts:
            if calm(q):
                runs[-1].append(q)
            elif runs[-1]:
                runs.append([])
        pts = max(runs, key=len)
    if len(pts) > 1:
        m.tube(mat, pts, lambda t: r * (1 - t * 0.75), 4)


def eye(m, skin, p, d, r, glow="vein", slit=False):
    """Auge in einer Fassung, sitzt auf der Haut."""
    q, n = skin.near(p)
    n = (n + V(d).normalized() * 0.6).normalized()
    q = skin.top(q, n)
    old = m.m
    m.m = old @ Matrix.Translation(q) @ n.to_track_quat("Y", "Z").to_matrix().to_4x4()
    m.lathe("blk", [(r * 1.75, -r * 0.7), (r * 1.6, r * 0.15), (r * 1.2, r * 0.42), (r * 0.9, r * 0.2), (r * 0.8, -r * 0.4)], 12, thr=50)
    m.lathe(glow, [(r * 0.95, -r * 0.1), (r * 0.75, r * 0.4), (r * 0.36, r * 0.66), (0, r * 0.74)], 10, thr=80)
    if slit:  # Pupille: schmaler Spalt
        with m.at(0, r * 0.45, 0, s=(1, 1, 0.2)):
            m.lathe("blk", [(r * 0.78, -r * 0.2), (r * 0.62, r * 0.16), (r * 0.3, r * 0.32), (0, r * 0.36)], 8, thr=80)
    m.m = old


def tooth(m, p, d, l, r, mat="horn", bend=(0, 0, 0)):
    p, d = V(p), V(d).normalized()
    m.tube(mat, [p - d * l * 0.15, p + d * l * 0.45 + V(bend) * l * 0.12, p + d * l + V(bend) * l * 0.45], lambda t: r * max(0.04, 1 - t), 5)
