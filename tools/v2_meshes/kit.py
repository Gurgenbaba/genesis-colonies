"""Mesh-Schmiede fuer die 3D-Welt (GC-V2-WORLD-001).

Laeuft in Blender (headless). Koordinaten wie im Spiel: y oben, Schiffe schauen nach -z.
Jede Flaeche merkt sich Material, Ausbaustufe und (bewegtes) Teil; am Ende werden Normalen,
Verschattung und Kantenabrieb berechnet und alles kompakt gepackt.
"""

import contextlib
import gzip
import json
import math
import random
import struct

import numpy as np
from mathutils import Euler, Matrix, Vector as V
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

TAU = math.pi * 2
X90 = math.pi / 2
SEE_THROUGH = {"glass"}
STIFF = {"plate", "plate2", "horn", "blk", "met", "core"}  # Panzer, Zaehne und Fassungen biegen sich nicht


class Model:
    def __init__(self, seed=1, ground=False):
        self.f = []  # (teil, stufe, material, punkte, kante, gruppe, winkel)
        self.part, self.stage, self.g = "", 0, 0
        self.piv = {}
        self.m = Matrix.Identity(4)
        self.r = random.Random(seed)
        self.ground = ground
        self.bones, self.bind, self.wt = [], {}, None  # Skelett: Knochen, Gewichte je Gruppe, gerade gueltige Regel

    @contextlib.contextmanager
    def bound(self, fn, stiff=False):
        """Was hier entsteht, haengt an Knochen: fn(Punkt) -> [(Knochen, Gewicht)]. stiff: jedes Stueck folgt als Ganzes seiner Mitte."""
        old = self.wt
        self.wt = (fn, stiff)
        yield self
        self.wt = old

    # ---- Lage ----
    @contextlib.contextmanager
    def at(self, x=0, y=0, z=0, rx=0, ry=0, rz=0, s=1):
        old = self.m
        sc = Matrix.Diagonal((*(s if isinstance(s, (tuple, list)) else (s, s, s)), 1))
        self.m = old @ Matrix.Translation((x, y, z)) @ Euler((rx, ry, rz), "XYZ").to_matrix().to_4x4() @ sc
        yield self
        self.m = old

    def sides(self):
        """Einmal normal, einmal an x gespiegelt."""
        old, state = self.m, self.r.getstate()
        for s in (1, -1):
            self.r.setstate(state)
            self.m = old @ Matrix.Diagonal((s, 1, 1, 1))
            yield s
        self.m = old

    def around(self, n, r=0, off=0, y=0):
        old = self.m
        for i in range(n):
            a = off + i / n * TAU
            self.m = old @ Matrix.Rotation(a, 4, "Y") @ Matrix.Translation((0, y, r))
            yield i
        self.m = old

    @contextlib.contextmanager
    def moving(self, name, x=0, y=0, z=0):
        """Bewegtes Teil: Punkte relativ zum Drehpunkt."""
        old, op = self.m, self.part
        p = old @ V((x, y, z))
        self.piv[name], self.part, self.m = [round(c, 4) for c in p], name, Matrix.Identity(4)
        yield self
        self.m, self.part = old, op

    @contextlib.contextmanager
    def level(self, n):
        old = self.stage
        self.stage = n
        yield self
        self.stage = old

    # ---- Rohflaechen ----
    def emit(self, mat, verts, faces, edge=None, thr=35):
        self.g += 1
        flip = self.m.determinant() < 0
        w = [self.m @ V(p) for p in verts]
        if self.wt:
            fn, stiff = self.wt
            one = fn(sum(w, V()) / len(w)) if stiff or mat in STIFF else None
            self.bind[self.g] = (lambda p, one=one: one) if one else fn
        for i, q in enumerate(faces):
            pts = [w[j] for j in (reversed(q) if flip else q)]
            self.f.append((self.part, self.stage, mat, pts, bool(edge and edge[i]), self.g, thr))

    def poly(self, mat, verts, faces, b=0, skip=()):
        """Koerper mit gefasten Kanten. Flaechen gegen den Uhrzeigersinn von aussen."""
        verts = [V(p) for p in verts]
        if b <= 0:
            return self.emit(mat, verts, [f for i, f in enumerate(faces) if i not in skip], thr=20)
        out, nf, ed, at = [], [], [], {}
        for fi, f in enumerate(faces):
            n = len(f)
            nor = sum(((verts[f[i]] - verts[f[0]]).cross(verts[f[(i + 1) % n]] - verts[f[0]]) for i in range(1, n)), V()).normalized()
            ring = []
            for i in range(n):
                p, a, c = verts[f[i]], verts[f[i - 1]], verts[f[(i + 1) % n]]
                d1, d2 = (a - p).normalized(), (c - p).normalized()
                s = d2.cross(d1).dot(nor)
                q = p + (d1 + d2) * (b / s if abs(s) > 0.15 else b)
                at[fi, f[i]] = len(out)
                ring.append(len(out))
                out.append(q)
            if fi not in skip:
                nf.append(ring)
                ed.append(False)
        edges, around = {}, {}
        for fi, f in enumerate(faces):
            for i in range(len(f)):
                a, c = f[i], f[(i + 1) % len(f)]
                edges[a, c] = fi
        for (a, c), f1 in edges.items():
            if a < c and (c, a) in edges:
                f2 = edges[c, a]
                nf.append([at[f1, c], at[f1, a], at[f2, a], at[f2, c]])
                ed.append(True)
            if (c, a) in edges:
                around.setdefault(a, {})[f1] = edges[c, a]
        for v, nx in around.items():
            st = next(iter(nx))
            ring, cur = [], st
            for _ in range(len(nx)):
                ring.append(at[cur, v])
                cur = nx.get(cur)
                if cur is None or cur == st:
                    break
            if len(ring) > 2 and cur == st:
                nf.append(ring[::-1])
                ed.append(True)
        self.emit(mat, out, nf, ed, thr=62)

    # ---- Grundkoerper ----
    def box(self, mat, w, h, d, b=0.08, t=1, u=None, sx=0, sz=0):
        """Quader auf y=0; t/u verjuengt oben in x/z, sx/sz verschiebt die Oberseite."""
        u = t if u is None else u
        x, z = w / 2, d / 2
        vs = [(-x, 0, -z), (x, 0, -z), (x, 0, z), (-x, 0, z)] + [(px * t + sx, h, pz * u + sz) for px, pz in ((-x, -z), (x, -z), (x, z), (-x, z))]
        self.poly(mat, vs, [(0, 1, 2, 3), (7, 6, 5, 4), (4, 5, 1, 0), (5, 6, 2, 1), (6, 7, 3, 2), (7, 4, 0, 3)], min(b, w * 0.3, h * 0.3, d * 0.3, w * t * 0.35, d * u * 0.35))

    def prism(self, mat, pts, h, b=0.1, t=1):
        """Grundriss [(x, z)] gegen den Uhrzeigersinn (von oben, z nach unten) hochgezogen."""
        n = len(pts)
        if sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)) < 0:
            pts = pts[::-1]
        vs = [(x, 0, z) for x, z in pts] + [(x * t, h, z * t) for x, z in pts]
        fs = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(n + i, n + (i + 1) % n, (i + 1) % n, i) for i in range(n)]
        self.poly(mat, vs, fs, b)

    def ngon(self, mat, n, r, h, b=0.1, t=1, off=0.5):
        self.prism(mat, [(math.cos((i + off) / n * TAU) * r, math.sin((i + off) / n * TAU) * r) for i in range(n)], h, b, t)

    def lathe(self, mat, prof, seg=20, arc=TAU, thr=35, start=0):
        """Drehkoerper um y: Profil [(r, y)] von unten nach oben (aussen herum)."""
        full = abs(arc - TAU) < 1e-6
        cols = seg if full else seg + 1
        vs, fs, idx = [], [], {}
        for j, (r, y) in enumerate(prof):
            for i in range(cols):
                if r < 1e-5 and i:
                    idx[j, i] = idx[j, 0]
                    continue
                a = start + i / seg * arc
                idx[j, i] = len(vs)
                vs.append((math.cos(a) * r, y, math.sin(a) * r))
        for j in range(len(prof) - 1):
            for i in range(seg):
                k = (i + 1) % cols if full else i + 1
                q = [idx[j, i], idx[j + 1, i], idx[j + 1, k], idx[j, k]]
                q = [a for n, a in enumerate(q) if a not in q[:n]]
                if len(q) > 2:
                    fs.append(q)
        self.emit(mat, vs, fs, thr=thr)

    def cyl(self, mat, r0, r1, h, seg=16, b=0.05):
        b = min(b, h * 0.3, max(r0, r1) * 0.3)
        self.lathe(mat, [(0, 0), (max(r0 - b, 0), 0), (r0, b), (r1, h - b), (max(r1 - b, 0), h), (0, h)] if b else [(0, 0), (r0, 0), (r1, h), (0, h)], seg, thr=48)

    def tubeh(self, mat, ro, ri, h, seg=24, b=0.05):
        """Hohlzylinder."""
        self.lathe(mat, [(ri + b, 0), (ro - b, 0), (ro, b), (ro, h - b), (ro - b, h), (ri + b, h), (ri, h - b), (ri, b), (ri + b, 0)], seg, thr=48)

    def ball(self, mat, r, seg=16, lo=-1, hi=1, sy=1):
        n = max(3, round(seg / 2 * (hi - lo) / 2))
        self.lathe(mat, [(max(0, math.cos(X90 * (lo + (hi - lo) * i / n))) * r, math.sin(X90 * (lo + (hi - lo) * i / n)) * r * sy) for i in range(n + 1)], seg, thr=80)

    def torus(self, mat, r, t, seg=32, sec=8, arc=TAU, start=0, sy=1):
        self.lathe(mat, [(r + math.cos(-i / sec * TAU + math.pi) * -t, math.sin(i / sec * TAU) * t * sy) for i in range(sec + 1)], seg, arc, 80, start)

    def rings(self, mat, rs, caps=True, thr=35, edge=False):
        """Haut ueber Querschnitte gleicher Punktzahl; Querschnitte laufen von -z nach +z, Punkte von vorn (-z) gesehen gegen den Uhrzeigersinn."""
        n = len(rs[0])
        vs = [p for r in rs for p in r]
        fs = [((j + 1) * n + i, (j + 1) * n + (i + 1) % n, j * n + (i + 1) % n, j * n + i) for j in range(len(rs) - 1) for i in range(n)]
        if caps:
            fs += [tuple(range(n)), tuple(range(len(rs) * n - 1, (len(rs) - 1) * n - 1, -1))]
        self.emit(mat, vs, fs, [edge] * len(fs), thr)

    def tube(self, mat, pts, r, seg=8, n=0, closed=False):
        """Rohr entlang von Punkten; n > 0 glaettet die Kurve."""
        P = [V(p) for p in pts]
        if n:
            Q = []
            for i in range(len(P) - 1):
                a, b, c, d = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, len(P) - 1)]
                for k in range(n):
                    t = k / n
                    Q.append(0.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
            P = Q + [P[-1]]
        vs, fs = [], []
        up = V((0.13, 1, 0.21)).normalized()
        for i, p in enumerate(P):
            d = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
            x = d.cross(up)
            x = (x if x.length > 0.05 else d.cross(V((1, 0, 0)))).normalized()
            y = x.cross(d).normalized()
            up = y
            rr = r(i / (len(P) - 1)) if callable(r) else r
            vs += [p + (x * math.cos(k / seg * TAU) + y * math.sin(k / seg * TAU)) * rr for k in range(seg)]
        for i in range(len(P) - 1):
            for k in range(seg):
                fs.append((i * seg + (k + 1) % seg, i * seg + k, (i + 1) * seg + k, (i + 1) * seg + (k + 1) % seg))
        fs += [tuple(range(seg)), tuple(range(len(P) * seg - 1, (len(P) - 1) * seg - 1, -1))]
        self.emit(mat, vs, fs, thr=60)

    def rod(self, mat, a, b, r=0.06, seg=6):
        self.tube(mat, [a, b], r, seg)

    def beam(self, mat, a, b, w=0.3, h=None, bev=0.04):
        """Kantiger Traeger von a nach b."""
        a, b = V(a), V(b)
        d = b - a
        old = self.m
        self.m = old @ Matrix.Translation(a) @ d.to_track_quat("Y", "Z").to_matrix().to_4x4()
        self.box(mat, w, d.length, h or w, bev)
        self.m = old

    # ---- Panzerung und Kleinteile auf Flaechen ----
    def plate(self, mat, q, gap=0.05, h=0.05, c=0.04):
        """Aufgesetzte Platte mit Fase auf einem Viereck."""
        a, b, cc, d = (V(p) for p in q)
        n = (cc - a).cross(d - b)
        if n.length < 1e-6:
            return
        n.normalize()
        mid = (a + b + cc + d) / 4

        def inset(k, up):
            r = []
            for p, l, m in ((a, d, b), (b, a, cc), (cc, b, d), (d, cc, a)):
                e1, e2 = l - p, m - p
                r.append(p + (e1.normalized() * min(k, e1.length * 0.42) if e1.length > 1e-5 else V()) + (e2.normalized() * min(k, e2.length * 0.42) if e2.length > 1e-5 else V()) + n * up)
            return r

        lo, hi = inset(gap, -0.01), inset(gap + c, h)
        if (hi[0] - mid).length < 1e-3:
            return
        self.emit(mat, lo + hi, [(4, 5, 6, 7)] + [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)], [False] + [True] * 4, thr=10)

    def cells(self, q, size, jitter=0.35):
        """Viereck in unregelmaessige Felder teilen."""
        q = [V(p) for p in q]
        w, l = ((q[1] - q[0]).length + (q[2] - q[3]).length) / 2, ((q[3] - q[0]).length + (q[2] - q[1]).length) / 2
        if max(w, l) < size * self.r.uniform(1.15, 1.9):
            return [q]
        t = 0.5 + self.r.uniform(-jitter, jitter) * 0.5
        if w > l:
            m, n = q[0].lerp(q[1], t), q[3].lerp(q[2], t)
            return self.cells([q[0], m, n, q[3]], size, jitter) + self.cells([m, q[1], q[2], n], size, jitter)
        m, n = q[0].lerp(q[3], t), q[1].lerp(q[2], t)
        return self.cells([q[0], q[1], n, m], size, jitter) + self.cells([m, n, q[2], q[3]], size, jitter)

    def clad(self, q, mat="gun", size=1.6, h=0.07, gap=0.05, fill=0.9, alt=("blk", 0.12), lit=None, p=0.0, tech=0.0):
        """Panzerplatten; mit Wahrscheinlichkeit p Fensterschlitze, mit tech Kleinteile."""
        for c in self.cells(q, size):
            k = self.r.random()
            if k > fill:
                if self.r.random() < 0.6:
                    self.bits(c, 3)
                continue
            self.plate(alt[0] if self.r.random() < alt[1] else mat, c, gap, h * self.r.uniform(0.6, 1.5))
            if lit and self.r.random() < p:
                self.slits(c, lit, h * 1.6)
            elif self.r.random() < tech:
                self.bits(c, 4, h)

    def frame(self, q):
        q = [V(p) for p in q]
        n = (q[2] - q[0]).cross(q[3] - q[1]).normalized()
        return lambda u, v, w=0: q[0].lerp(q[1], u).lerp(q[3].lerp(q[2], u), v) + n * w

    def slits(self, q, mat, up=0.1, n=None, m=1, uv=(0.18, 0.82, 0.35, 0.65), fill=1):
        """Reihe leuchtender Fenster."""
        F = self.frame(q)
        q = [V(p) for p in q]
        w = (q[1] - q[0]).length
        n = n or max(2, min(7, round(w * (uv[1] - uv[0]) / 0.28)))
        for j in range(m):
            for i in range(n):
                if self.r.random() > fill:
                    continue
                u0 = uv[0] + (uv[1] - uv[0]) * (i + 0.14) / n
                u1 = uv[0] + (uv[1] - uv[0]) * (i + 0.86) / n
                v0 = uv[2] + (uv[3] - uv[2]) * (j + (0.12 if m > 1 else 0)) / m
                v1 = uv[2] + (uv[3] - uv[2]) * (j + (0.7 if m > 1 else 1)) / m
                self.emit(mat, [F(u0, v0, up), F(u1, v0, up), F(u1, v1, up), F(u0, v1, up)], [(0, 1, 2, 3)])

    def bits(self, q, n=4, base=0.0):
        """Kleine Technik: Kaesten, Lueftungen, Rohre."""
        F = self.frame(q)
        q = [V(p) for p in q]
        w, l = (q[1] - q[0]).length, (q[3] - q[0]).length
        for _ in range(n):
            u, v = self.r.uniform(0.18, 0.7), self.r.uniform(0.18, 0.7)
            a, b = self.r.uniform(0.08, 0.26), self.r.uniform(0.08, 0.26)
            h = min(w, l) * self.r.uniform(0.05, 0.16)
            pts = [F(u, v, base), F(u + a, v, base), F(u + a, v + b, base), F(u, v + b, base)]
            top = [F(u + a * 0.1, v + b * 0.1, base + h), F(u + a * 0.9, v + b * 0.1, base + h), F(u + a * 0.9, v + b * 0.9, base + h), F(u + a * 0.1, v + b * 0.9, base + h)]
            self.emit(self.r.choice(("blk", "met", "gun")), pts + top, [(4, 5, 6, 7)] + [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)])

    def armor(self, w, h, d, base="blk", mat="gun", t=1, u=None, size=1.8, lit=None, p=0.0, tech=0.05, top=True, fill=0.92, b=0.12, ph=0.08, sx=0, sz=0, alt=("blk", 0.12)):
        """Block mit Panzerplatten auf Waenden und Dach."""
        u = t if u is None else u
        self.box(base, w, h, d, b, t, u, sx, sz)
        x, z, i = w / 2, d / 2, b
        lo = [V((-x, 0, -z)), V((x, 0, -z)), V((x, 0, z)), V((-x, 0, z))]
        hi = [V((px * t + sx, h, pz * u + sz)) for px, pz in ((-x, -z), (x, -z), (x, z), (-x, z))]
        qs = [[lo[3], lo[2], hi[2], hi[3]], [lo[1], lo[0], hi[0], hi[1]], [lo[2], lo[1], hi[1], hi[2]], [lo[0], lo[3], hi[3], hi[0]]]
        if top:
            qs.append([hi[3], hi[2], hi[1], hi[0]])
        for k, q in enumerate(qs):
            c = sum(q, V()) / 4
            q = [p + (c - p).normalized() * i * 1.4 for p in q]
            self.clad(q, mat, size, ph, 0.05, fill, alt, None if k == 4 else lit, p, tech * (3 if k == 4 else 1))
        return qs

    def body(self, secs, base="blk", mat="gun", size=1.0, h=0.05, lit=None, p=0.0, tech=0.04, fill=0.93, alt=("blk", 0.1), gap=0.035, thr=30):
        """Rumpf aus Querschnitten mit Panzerplatten."""
        self.rings(base, secs, thr=thr)
        n = len(secs[0])
        for a, b in zip(secs, secs[1:]):
            for i in range(n):
                k = (i + 1) % n
                q = [b[i], b[k], a[k], a[i]]
                if (q[0] - q[1]).length + (q[2] - q[3]).length < 0.16 or (q[0] - q[3]).length < 0.08:
                    continue
                self.clad(q, mat, size, h, gap, fill, alt, lit, p, tech)

    # ---- Schiffsteile ----
    def jet(self, x, y, z, r, glow="cy", l=1.6):
        """Triebwerk: Glocke mit Ringen und gluehendem Kern."""
        with self.at(x, y, z, X90):
            self.lathe("blk", [(r * 0.75, -r * 0.5), (r * 1.08, -r * 0.3), (r * 1.12, r * 0.3), (r * 0.95, r * 0.42), (r * 1.02, r * l), (r * 0.9, r * l), (r * 0.72, r * 0.5), (0, r * 0.45)], 14)
            self.torus("met", r * 1.12, r * 0.09, 14, 5)
            with self.at(0, r * l * 0.62):
                self.torus("met", r * 1.03, r * 0.06, 14, 5)
            self.lathe(glow, [(r * 0.7, r * 0.56), (r * 0.36, r * 0.62), (0, r * 0.9)][::1], 12)

    def gun(self, x, y, z, s=1, glow=None, twin=True):
        """Kleiner Geschuetzturm."""
        with self.at(x, y, z, s=s):
            self.cyl("blk", 0.42, 0.36, 0.16, 10)
            with self.at(0, 0.14, 0.05):
                self.box("gun", 0.62, 0.3, 0.72, 0.06, 0.7, 0.75)
            for q in (-0.14, 0.14) if twin else (0,):
                self.rod("met", (q, 0.3, -0.2), (q, 0.36, -1.15), 0.045)
                self.rod("blk", (q, 0.355, -1.0), (q, 0.37, -1.25), 0.07)
            if glow:
                self.box(glow, 0.2, 0.06, 0.1, 0)

    def fin(self, mat, root, tip, th=0.12, b=0.03, edge=None):
        """Fluegel/Finne: Wurzel und Spitze als [(vorn), (hinten)] Punktpaare, Dicke th."""
        r0, r1, t0, t1 = V(root[0]), V(root[1]), V(tip[0]), V(tip[1])
        n = (r1 - r0).cross(t0 - r0).normalized() * th / 2
        m0, m1 = r0.lerp(r1, 0.35), t0.lerp(t1, 0.35)
        k = 0.45
        vs = [r0, m0 + n, r1 + n * 0.3, r1 - n * 0.3, m0 - n, t0, m1 + n * k, t1 + n * 0.2, t1 - n * 0.2, m1 - n * k]
        fs = [(0, 5, 6, 1), (1, 6, 7, 2), (2, 7, 8, 3), (3, 8, 9, 4), (4, 9, 5, 0), (5, 9, 8, 7, 6), (0, 1, 2, 3, 4)]
        if (vs[6] - vs[1]).cross(vs[2] - vs[1]).dot(n) < 0:
            fs = [f[::-1] for f in fs]
        self.emit("blk", vs, fs, thr=25)
        for a, s in (((1, 2, 7, 6), 1), ((4, 3, 8, 9), -1)):
            q = [vs[i] for i in a]
            if (q[2] - q[0]).cross(q[3] - q[1]).dot(n * s) < 0:
                q = [q[1], q[0], q[3], q[2]]
            self.clad(q, mat, max(0.8, (t0 - r0).length * 0.3), 0.025, 0.03, 0.95)
        if edge:
            self.tube(edge, [t0.lerp(t1, 0.1), t0.lerp(t1, 0.9)], th * 0.35, 5)


def sec(z, w, h, y=0, k=0.35, n=0, top=1.0, bot=1.0):
    """Querschnitt: Achteck (k = Fase) oder n-Punkt-Oval; top/bot staucht Ober-/Unterseite in der Breite."""
    x, v = w / 2, h / 2
    if n:
        return [V((math.cos(-i / n * TAU) * x, y + math.sin(-i / n * TAU) * v, z)) for i in range(n)]
    c = 1 - k
    return [V(p) for p in ((x, y + v * c * 0.6, z), (x, y - v * c * 0.6, z), (x * c * bot, y - v, z), (-x * c * bot, y - v, z), (-x, y - v * c * 0.6, z), (-x, y + v * c * 0.6, z), (-x * c * top, y + v, z), (x * c * top, y + v, z))]


# ---------- Ausgabe ----------
def bake(model, rays=28):
    """Dreiecke, Normalen, Verschattung; verdeckte Flaechen fallen weg."""
    F = []
    for part, st, mat, pts, edge, g, thr in model.f:
        base = V(model.piv.get(part, (0, 0, 0))) if part else V()
        if model.ground and not part and all(p.y < 0.03 and p.y > -0.5 for p in pts):
            nn = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if nn.y <= 0:
                continue
        F.append((part, st, mat, pts, [p + base for p in pts], edge, g, thr))
    tv, tf = [], []
    for f in F:
        if f[2] in SEE_THROUGH:
            continue
        o = len(tv)
        tv += f[4]
        tf += [(o, o + i, o + i + 1) for i in range(1, len(f[4]) - 1)]
    tree = BVHTree.FromPolygons(tv, tf)
    P = np.array([tuple(p) for f in F for p in f[4]])
    size = float(np.max(P.max(0) - P.min(0)))
    reach = min(size * 0.22, 6)
    dirs = []
    for i in range(rays):
        u, a = (i + 0.5) / rays, i * 2.39996
        r = math.sqrt(u)
        dirs.append((r * math.cos(a), r * math.sin(a), math.sqrt(1 - u)))

    def look(p, n, far):
        x = n.cross(V((0, 1, 0)) if abs(n.y) < 0.9 else V((1, 0, 0))).normalized()
        y = n.cross(x)
        o, occ, free = p + n * 0.02, 0.0, 0
        for a, b, c in dirs:
            d = x * a + y * b + n * c
            hit = tree.ray_cast(o, d)[3]
            if model.ground and d.y < -0.01 and p.y >= 0:
                g = o.y / -d.y
                hit = g if hit is None else min(hit, g)
            if hit is None:
                free += 1
            elif hit < far:
                occ += 1 - (max(hit, 0) / far) ** 0.7 * 0.8
            else:
                free += 0.2
        return occ / rays, free

    nor = []
    for f in F:
        q = f[4]
        n = V()
        for i in range(1, len(q) - 1):
            n += (q[i] - q[0]).cross(q[i + 1] - q[0])
        nor.append((n.normalized() if n.length > 1e-12 else V((0, 1, 0)), n.length))
    near = {}
    for i, f in enumerate(F):
        for p in f[4]:
            near.setdefault((f[6], round(p.x * 300), round(p.y * 300), round(p.z * 300)), []).append(i)
    chunks, cache, gone = {}, {}, 0
    hot = [p for f in F if f[2] in ("vein", "core") for p in f[4]] if model.bind else []
    lamps = KDTree(len(hot))
    for i, p in enumerate(hot):
        lamps.insert(p, i)
    lamps.balance()
    for i, f in enumerate(F):
        n0, area = nor[i]
        if area < 1e-9:
            continue
        cos = math.cos(math.radians(f[7]))
        cor = []
        for p in f[4]:
            s = V()
            for j in near[f[6], round(p.x * 300), round(p.y * 300), round(p.z * 300)]:
                if nor[j][0].dot(n0) >= cos:
                    s += nor[j][0] * nor[j][1] ** 1.5
            n = s.normalized() if s.length > 1e-12 else n0
            k = (round(p.x * 200), round(p.y * 200), round(p.z * 200), round(n0.x * 6), round(n0.y * 6), round(n0.z * 6))
            if k not in cache:
                cache[k] = look(p + (sum(f[4], V()) / len(f[4]) - p) * 0.04, n0, reach)
            cor.append((p, n, *cache[k]))
        if f[2] not in SEE_THROUGH and not (model.bind and f[2] in ("hide", "cape")) and all(c[3] < 0.5 for c in cor) and look(sum(f[4], V()) / len(f[4]), n0, reach)[1] < 0.5:
            gone += 1
            continue
        ax = max(range(3), key=lambda a: abs(n0[a]))
        ch = chunks.setdefault((f[0], f[1], f[2]), ({}, [], []))
        ids = []
        for (p, n, occ, _), loc in zip(cor, f[3]):
            wt = (*two(model.bind[f[6]](loc), f[6]), round(248 * math.exp(-lamps.find(p)[2] / 0.3) * (1 - occ * 0.5) / 8) * 8 if hot else 0) if model.bind else ()  # zuletzt: Schein der Adern auf der Haut
            key = (round(loc.x, 3), round(loc.y, 3), round(loc.z, 3), round(n.x, 2), round(n.y, 2), round(n.z, 2), ax, f[5], wt[:4])
            if key not in ch[0]:
                ch[0][key] = len(ch[1])
                ch[1].append((loc, n, occ, ax, f[5], *((wt,) if wt else ())))
            ids.append(ch[0][key])
        for a in range(1, len(ids) - 1):
            if len({ids[0], ids[a], ids[a + 1]}) == 3:
                ch[2].append((ids[0], ids[a], ids[a + 1]))
    return chunks, gone


def two(ws, g):
    """Die zwei staerksten Knochen, Anteil des ersten in 255steln, dazu eine Kennung der Gruppe (Zerfall)."""
    ws = sorted(((b, w) for b, w in ws if w > 0.004), key=lambda q: -q[1])[:2]
    (a, x), (b, y) = ws if len(ws) > 1 else (ws[0], (ws[0][0], 0))
    return a, b, min(255, round(x / (x + y) * 32) * 8), g * 97 & 255


def planes(a):
    """Differenzen, dann Low- und High-Bytes getrennt: packt deutlich kleiner."""
    d = np.diff(np.asarray(a, dtype=np.int32), prepend=0) & 0xFFFF
    return (d & 255).astype(np.uint8).tobytes() + (d >> 8).astype(np.uint8).tobytes()


def pack(models, path):
    head, blob = {}, b""
    for name, (chunks, piv, *rig) in models.items():
        top = max(abs(c) for ch in chunks.values() for v in ch[1] for c in v[0])
        sc = top / 32767
        L = []
        for (part, st, mat), (_, vs, tris) in sorted(chunks.items()):
            # Dreiecke nach Nachbarschaft ordnen und Punkte neu zaehlen
            order, new = {}, []
            for t in tris:
                for i in t:
                    if i not in order:
                        order[i] = len(new)
                        new.append(vs[i])
            assert len(new) < 65536, (name, mat, len(new))
            idx = [order[i] for t in tris for i in t]
            pos = np.array([tuple(v[0]) for v in new]) / sc
            nrm = np.array([tuple(v[1]) for v in new])
            o = nrm / np.abs(nrm).sum(1, keepdims=True)
            ox, oz = o[:, 0].copy(), o[:, 2].copy()
            neg = o[:, 1] < 0
            sx, sz = np.where(ox >= 0, 1, -1), np.where(oz >= 0, 1, -1)
            ox[neg], oz[neg] = ((1 - np.abs(oz)) * sx)[neg], ((1 - np.abs(ox)) * sz)[neg]
            L.append([part, st, mat, len(new), len(idx)])
            for a in range(3):
                blob += planes(np.round(pos[:, a]))
            blob += planes(idx)
            blob += (np.round(ox * 127).astype(np.int8)).tobytes() + (np.round(oz * 127).astype(np.int8)).tobytes()
            blob += bytes(min(255, round(v[2] * 255)) for v in new)
            blob += bytes(v[3] | (4 if v[4] else 0) for v in new)
            if rig and rig[0]:
                for a in range(5):
                    blob += bytes(v[5][a] for v in new)
        head[name] = {"s": sc, "p": piv, "c": L}
        if rig and rig[0]:
            head[name]["b"] = rig[0]
    h = json.dumps(head, separators=(",", ":")).encode()
    raw = struct.pack("<I", len(h)) + h + blob
    with open(path, "wb") as fh:
        fh.write(gzip.compress(raw, 9, mtime=0))
    return len(raw)
