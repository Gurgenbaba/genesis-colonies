"""Skelett fuer die Titanen: Ketten von Knochen und weiche Gewichte entlang einer Achse.

Alle Knochen stehen in der Grundhaltung ohne Drehung; Drehungen im Spiel laufen also um die Achsen des Koerpers."""

from mathutils import Vector as V


def ease(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


class Rig:
    def __init__(self, m):
        self.m, self.id = m, {}

    def bone(self, name, parent, p):
        self.id[name] = len(self.m.bones)
        self.m.bones.append([name, self.id[parent] if parent else -1, *[round(c, 3) for c in p]])
        return self.id[name]

    def pos(self, name):
        return V(self.m.bones[self.id[name]][2:])

    def one(self, name):
        i = self.id[name]
        return lambda p: [(i, 1)]

    def along(self, names, cuts, f):
        """names[k] fuehrt den Bereich zwischen cuts[k-1] und cuts[k]; an den Grenzen gehen sie ineinander ueber. f(p) = Lage auf der Achse."""
        ids = [self.id[n] for n in names]

        def w(p):
            x = f(p)
            k = min(range(len(cuts)), key=lambda i: abs(cuts[i] - x))
            half = min([abs(cuts[k] - cuts[j]) for j in (k - 1, k + 1) if 0 <= j < len(cuts)] or [1]) / 2
            t = max(0.0, min(1.0, (x - cuts[k]) / (2 * half) + 0.5))
            return [(ids[k], 1 - t), (ids[k + 1], t)]
        return w

    def limb(self, names, parent, pts):
        """Kette durch pts; liefert die Gewichte: Lage = Projektion auf den Streckenzug, die Wurzel haengt weich am Elternknochen."""
        pts = [V(p) for p in pts]
        for i, n in enumerate(names):
            self.bone(n, names[i - 1] if i else parent, pts[i])
        L = [0.0]
        for a, b in zip(pts, pts[1:]):
            L.append(L[-1] + (b - a).length)

        def f(p):
            best = (1e9, 0)
            for i, (a, b) in enumerate(zip(pts, pts[1:])):
                d = b - a
                t = (p - a).dot(d) / d.length_squared
                t = max(-9 if i == 0 else 0, min(9 if i == len(pts) - 2 else 1, t))
                best = min(best, ((a + d * t - p).length, L[i] + d.length * t))
            return best[1]
        return self.along(names, L[1:len(names)], f) if len(names) > 1 else self.one(names[0])
