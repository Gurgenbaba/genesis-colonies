"""GC-TITAN-001: the titan mission flight, calculated tick by tick.

The browser plays the flight, the server repeats it here from the same seed and the recorded inputs and
decides the result. ``static/v2/titansim.js`` is the same calculation line by line: whole numbers only,
so both sides land on exactly the same result (``tests/test_gc_titan_missions.py`` compares them).
Change one file only together with the other.

Units: 100 = one unit in the 3D scene, 20 ticks = one second. The titan sits at z = 0, enemies come from +z.
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

TICKS_PER_SEC = 20
FIELD_X, FIELD_Y = 2400, 1300
ENERGY = 1000
RING = ((520, 0), (368, 368), (0, 520), (-368, 368), (-520, 0), (-368, -368), (0, -520), (368, -368))


def _tri(t: int, p: int, a: int) -> int:
    q = t % p
    v = 4 * q - p if q * 2 < p else 3 * p - 4 * q
    return v * a // p


class TitanSim:
    __slots__ = (
        "c", "s", "t", "x", "y", "hp", "sh", "en", "inv", "dash", "dcd", "gcd", "xcd", "abt", "combo", "best",
        "score", "killed", "total", "got", "drop", "hits", "boss", "end", "over", "dead", "n", "foes", "bul",
        "pick", "shot", "at", "sum", "vx", "vy",
    )

    def __init__(self, config: Dict[str, Any]) -> None:
        self.c = config
        self.s = int(config["seed"])
        self.t = self.x = self.y = self.en = self.inv = self.dash = self.dcd = self.gcd = self.xcd = self.abt = 0
        self.hp = int(config["hp"])
        self.sh = int(config["shield"]) * 100
        self.combo = self.best = self.score = self.killed = self.total = self.got = self.drop = self.hits = 0
        self.boss = self.end = self.over = self.dead = self.n = self.at = self.sum = self.vx = self.vy = 0
        self.foes: List[Dict[str, Any]] = []
        self.bul: List[List[int]] = []
        self.pick: List[List[int]] = []
        self.shot: List[List[int]] = []

    def rnd(self, n: int) -> int:
        self.s = self.s * 48271 % 2147483647
        return self.s % n

    def spawn(self, key: str, count: int) -> None:
        k = self.c["kinds"][key]
        bx = self.rnd(FIELD_X * 2) - FIELD_X
        by = self.rnd(FIELD_Y * 2) - FIELD_Y
        for i in range(count):
            x = max(-FIELD_X, min(FIELD_X, bx + (i * 2 - count + 1) * 350))
            y = max(-FIELD_Y, min(FIELD_Y, by + i % 2 * 300))
            if k["rock"]:
                if self.rnd(2):
                    x, y = self.x + self.rnd(500) - 250, self.y + self.rnd(500) - 250
                else:
                    x, y = self.rnd(FIELD_X * 2) - FIELD_X, self.rnd(FIELD_Y * 2) - FIELD_Y
            elif k["boss"]:
                x, y = 0, 0
            self.n += 1
            hp = max(1, k["hp"] * self.c["fhp"] // 100)
            self.foes.append({"id": self.n, "k": key, "hp": hp, "mx": hp, "bx": x, "by": y, "x": x, "y": y,
                              "z": 18000 + i * 500, "age": 0, "ph": i * 9, "cd": 20 + self.rnd(30)})
            if not k["rock"]:
                self.total += k["val"]

    def hurt(self, d: int) -> None:
        if self.inv > 0 or self.over:
            return
        d = max(1, d * self.c["fdm"] // 100)
        soak = min(d, self.sh // 100)
        self.sh -= soak * 100
        self.hp -= d - soak
        self.hits += 1
        self.combo //= 2
        self.inv = 6
        if self.hp <= 0:
            self.hp = 0
            self.dead = self.over = 1

    def harm(self, f: Dict[str, Any], d: int) -> None:
        if f["hp"] <= 0:
            return
        f["hp"] -= d
        if f["hp"] > 0:
            return
        c, k = self.c, self.c["kinds"][f["k"]]
        self.combo += 1
        self.best = max(self.best, self.combo)
        self.score += k["val"] * (10 + min(self.combo, 20))
        self.en = min(ENERGY, self.en + k["en"] * c["gain"] // 100)
        self.hp = min(c["hp"], self.hp + c["heal"])
        if not k["rock"]:
            self.killed += k["val"]
        for i in range(k["drop"]):
            self.drop += 1
            self.pick.append([f["x"] + (i * 2 - k["drop"] + 1) * 130, f["y"] + (i % 2) * 160, max(600, f["z"])])
        if k["boss"]:
            self.boss = 1
            self.end = self.t + 80
            self.bul = []

    def fire(self, f: Dict[str, Any], k: Dict[str, Any]) -> None:
        pat = k["pat"]
        if pat == 9:  # a boss changes between its attacks
            pat = (3, 4, 2, 5)[f["age"] // 90 % 4]
        if pat == 1:
            aims = ((0, 0),)
        elif pat == 2:
            aims = ((-190, 0), (190, 0))
        elif pat == 3:
            aims = ((0, 0), (-430, 60), (430, -60))
        elif pat == 4:
            aims = RING
        else:
            gap = self.rnd(7)
            aims = tuple(((i - 3) * 420, 0) for i in range(7) if i != gap)
        ticks = max(8, f["z"] // self.c["vb"])
        gx, gy = self.x, self.y
        if self.rnd(5) < 3:  # most shots lead the target, so flying straight on is no protection
            gx = max(-FIELD_X, min(FIELD_X, gx + max(-1100, min(1100, self.vx * ticks))))
            gy = max(-FIELD_Y, min(FIELD_Y, gy + max(-700, min(700, self.vy * ticks))))
        for ax, ay in aims:
            if len(self.bul) >= 60:
                break
            self.bul.append([f["x"], f["y"], f["z"], (gx + ax - f["x"]) // ticks, (gy + ay - f["y"]) // ticks, k["dmg"]])

    def step(self, ix: int, iy: int, b: int) -> None:
        c = self.c
        if self.over:
            return
        self.t += 1
        t = self.t
        script = c["script"]
        while self.at < len(script) and script[self.at][0] <= t:
            self.spawn(script[self.at][1], script[self.at][2])
            self.at += 1
        # Titan
        if self.inv > 0:
            self.inv -= 1
        if self.dcd > 0:
            self.dcd -= 1
        if self.dash > 0:
            self.dash -= 1
        if b & 1 and self.dcd == 0:
            self.dash, self.dcd, self.inv = 8, c["dash"], max(self.inv, 8 + c["ghost"])
        sp = c["spd"] * 3 if self.dash > 0 else c["spd"]
        tx = max(-FIELD_X, min(FIELD_X, ix * 10))
        ty = max(-FIELD_Y, min(FIELD_Y, iy * 10))
        self.vx = max(-sp, min(sp, (tx - self.x) // 3))
        self.vy = max(-sp, min(sp, (ty - self.y) // 3))
        self.x += self.vx
        self.y += self.vy
        if c["shield"] and self.inv == 0 and self.sh < c["shield"] * 100:
            self.sh = min(c["shield"] * 100, self.sh + c["regen"])
        # Enemies
        px, py = self.x, self.y
        keep = []
        for f in self.foes:
            if f["hp"] <= 0:
                continue
            k = c["kinds"][f["k"]]
            f["age"] += 1
            age = f["age"]
            if k["rock"] or age > k["life"]:
                f["z"] -= k["vz"]
            else:
                f["z"] = max(k["z"], f["z"] - k["vz"])
            if not k["rock"]:
                f["x"] = f["bx"] + _tri(age + f["ph"], k["per"], k["ax"])
                f["y"] = f["by"] + _tri(age + f["ph"] + k["per"] // 4, k["per"], k["ay"])
            if f["z"] <= 0:
                r = k["r"] + 130
                if abs(f["x"] - px) < r and abs(f["y"] - py) < r:
                    self.hurt(k["dmg"] * 2)
                continue
            if k["fire"] and age <= k["life"] and f["z"] <= k["z"] + 2500:
                f["cd"] -= 1
                if f["cd"] <= 0:
                    f["cd"] = k["fire"] + self.rnd(12)
                    self.fire(f, k)
            keep.append(f)
        self.foes = keep
        # Enemy shots
        left = []
        for q in self.bul:
            q[0] += q[3]
            q[1] += q[4]
            q[2] -= c["vb"]
            if q[2] > 0:
                left.append(q)
            elif (q[0] - px) * (q[0] - px) + (q[1] - py) * (q[1] - py) < 28900:
                self.hurt(q[5])
        self.bul = left
        # Loot drifts towards the titan
        rest = []
        for q in self.pick:
            q[2] -= 260
            if q[2] < 3000:
                q[0] += max(-c["pull"], min(c["pull"], px - q[0]))
                q[1] += max(-c["pull"], min(c["pull"], py - q[1]))
            if q[2] > 0:
                rest.append(q)
            elif abs(q[0] - px) < c["pick"] and abs(q[1] - py) < c["pick"]:
                self.got += 1
                self.en = min(ENERGY, self.en + 25)
        self.pick = rest
        self.weapons(px, py)
        self.ability(b, px, py)
        # Hits that arrive now
        fly = []
        for q in self.shot:
            q[1] -= 1
            if q[1] > 0:
                fly.append(q)
                continue
            for f in self.foes:
                if f["id"] == q[0]:
                    self.harm(f, q[2])
                    break
        self.shot = fly
        if t % 10 == 0:
            self.sum = (self.sum * 31 + self.x + self.y * 3 + self.hp * 7 + self.en + self.score + len(self.foes) * 11 + len(self.bul) + 100000) % 1000003
        if t >= c["len"] or (self.end and t >= self.end):
            self.over = 1

    def weapons(self, px: int, py: int) -> None:
        c = self.c
        if self.gcd > 0:
            self.gcd -= 1
        if self.xcd > 0:
            self.xcd -= 1
        if self.gcd == 0:
            aim, low = None, 1 << 30
            for f in self.foes:
                if f["hp"] <= 0 or f["z"] < 200:
                    continue
                k = c["kinds"][f["k"]]
                dx, dy = abs(f["x"] - px), abs(f["y"] - py)
                reach = k["r"] + (120 if k["rock"] else c["lock"])
                if dx < reach and dy < reach:
                    q = dx + dy + f["z"] // 20
                    if q < low:
                        aim, low = f, q
            if aim:
                self.gcd = c["rate"]
                self.shot.append([aim["id"], 2 + aim["z"] // 1400, c["dmg"]])
        if c["gun"] == 2 and self.xcd == 0:
            hit = [f for f in self.foes if f["hp"] > 0 and abs(f["x"] - px) < c["kinds"][f["k"]]["r"] + 260 and abs(f["y"] - py) < c["kinds"][f["k"]]["r"] + 260]
            if hit:
                self.xcd = 26
                for f in hit:
                    self.harm(f, c["gdmg"])
        elif c["gun"] == 3 and self.xcd == 0:
            hit = [f for f in self.foes if f["hp"] > 0 and not c["kinds"][f["k"]]["rock"] and abs(f["x"] - px) < 1500 and abs(f["y"] - py) < 1500][:4]
            if hit:
                self.xcd = 36
                for f in hit:
                    self.shot.append([f["id"], 8 + f["z"] // 900, c["gdmg"]])

    def ability(self, b: int, px: int, py: int) -> None:
        c = self.c
        if b & 2 and self.en >= ENERGY and self.abt == 0:
            self.en = 0
            self.abt = 60
        if self.abt == 0:
            return
        self.abt -= 1
        ab, p, a = c["ab"], c["abp"], self.abt
        if ab == 0 and a % 6 == 0:  # storm: lightning into the three nearest enemies
            hit = sorted((f for f in self.foes if f["hp"] > 0), key=lambda f: (f["z"], f["id"]))[:3]
            for f in hit:
                self.harm(f, 26 * p // 100)
        elif ab == 1:  # devour: shots and rocks in front of the jaw are swallowed and heal
            before = len(self.bul)
            self.bul = [q for q in self.bul if not (q[2] < 4200 and abs(q[0] - px) < 1100 and abs(q[1] - py) < 1100)]
            self.hp = min(c["hp"], self.hp + (before - len(self.bul)) * 2)
            for f in self.foes:
                if f["hp"] > 0 and abs(f["x"] - px) < 1100 and abs(f["y"] - py) < 1100:
                    if c["kinds"][f["k"]]["rock"] and f["z"] < 4200:
                        self.harm(f, 9999)
                    elif a % 4 == 0:
                        self.harm(f, 18 * p // 100)
        elif ab == 2 and a % 12 == 0:  # swarm: drones spread over the enemies
            hit = [f for f in self.foes if f["hp"] > 0 and not c["kinds"][f["k"]]["rock"]]
            if hit:
                for i in range(4):
                    f = hit[i % len(hit)]
                    self.shot.append([f["id"], 6 + i * 2, 34 * p // 100])
        elif ab == 3 and a % 20 == 0:  # blade: three cuts through everything, shots vanish
            self.bul = []
            for f in self.foes:
                self.harm(f, 95 * p // 100)

    def result(self) -> Dict[str, int]:
        return {
            "t": self.t, "dead": self.dead, "boss": self.boss, "hp": self.hp, "score": self.score, "best": self.best,
            "killed": self.killed, "total": self.total, "got": self.got, "drop": self.drop, "hits": self.hits, "sum": self.sum,
        }


def replay(config: Dict[str, Any], log: Sequence[int]) -> Dict[str, int]:
    """Fly the recorded inputs again. ``log`` = tick, x, y, buttons, tick, ... (only changes)."""
    sim = TitanSim(config)
    x = y = b = i = 0
    size = len(log)
    while not sim.over:
        nxt = sim.t + 1
        while i < size and log[i] <= nxt:
            x, y, b = log[i + 1], log[i + 2], log[i + 3]
            i += 4
        sim.step(x, y, b)
    return sim.result()
