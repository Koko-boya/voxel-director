"""Turns the action list into one pose per frame. Feet stand still in the world until their own step moves them; hands reach real points; the head leads and the chest follows."""
import math
import random

from mathutils import Vector

from vdlib import skins

from .core import direction, envelope, heading, smooth, turn_between, write_curve
from .skeleton import Pose

V = Vector


def cruise(u, r):
    """0 to 1 with an even middle and soft ends of length r."""
    u, r = max(0.0, min(1.0, u)), max(1e-6, min(.5, r))
    if u < r:
        return u * u / (2 * r * (1 - r))
    if u > 1 - r:
        return 1 - (1 - u) ** 2 / (2 * r * (1 - r))
    return (u - r / 2) / (1 - r)


def stance(at, yaw, side, out=.115, turn=6):
    """Where a foot stands beside the body: (sole point, yaw, pitch)."""
    left, _ = direction(yaw)
    g = 1 if side == "L" else -1
    return V(at) + left * g * out, yaw + g * turn, 0.0


class Step:
    __slots__ = ("side", "a", "b", "goal", "height", "run")

    def __init__(self, side, a, b, goal, height=.09, run=False):
        self.side, self.a, self.b, self.goal, self.height, self.run = side, a, b, goal, height, run


class Path:
    """A walked line through points, with rounded corners."""

    def __init__(self, points):
        self.p = [V(q) for q in points]
        self.d = [0.0]
        for a, b in zip(self.p, self.p[1:]):
            self.d.append(self.d[-1] + (b - a).length)
        self.length = self.d[-1]

    def raw(self, s):
        s = max(0.0, min(self.length, s))
        for i in range(1, len(self.p)):
            if s <= self.d[i] or i == len(self.p) - 1:
                n = self.d[i] - self.d[i - 1]
                return self.p[i - 1].lerp(self.p[i], (s - self.d[i - 1]) / n if n else 0)
        return self.p[-1].copy()

    def at(self, s, r=.3):
        if len(self.p) < 3 or s <= r or s >= self.length - r:
            return self.raw(s)
        return (self.raw(s - r) + self.raw(s - r / 2) + self.raw(s) + self.raw(s + r / 2) + self.raw(s + r)) / 5

    def yaw(self, s):
        a, b = self.at(max(0, min(s, self.length - .2))), self.at(min(self.length, max(s, 0) + .25))
        d = b - a
        return heading(d) if d.xy.length > 1e-4 else 0.0


class Move:
    """One travelling or turning action: body path, yaw and the steps that belong to it."""

    def __init__(self, kind, a, z, at, yaw, cfg, height=1.8):
        self.kind, self.a, self.z, self.at0, self.yaw0, self.cfg, self.height = kind, a, z, V(at), yaw, cfg, height
        self.at1, self.yaw1, self.steps, self.period = V(at), yaw, [], 1.0
        if kind in ("walk", "run"):
            self.path = Path([at] + (cfg["path"] or [cfg["to"]]))
            self.at1 = self.path.p[-1].copy()
            last = self.path.yaw(self.path.length)
            self.yaw1 = cfg["face"] if cfg["face"] is not None else last
        elif kind == "turn":
            self.yaw1 = cfg["yaw"]

    def body(self, f):
        if self.kind in ("walk", "run"):
            s = cruise((f - self.a) / (self.z - self.a), self.cfg["ease"]) * self.path.length
            way = self.path.yaw(s)
            lead = min(.35 * (self.z - self.a), 9.0)
            yaw = self.yaw0 + turn_between(self.yaw0, way) * smooth((f - self.a) / lead + .15)
            yaw += turn_between(yaw, self.yaw1) * smooth(1 - (self.z - f) / lead)
            return self.path.at(s), yaw
        if self.kind == "turn":
            return self.at0.copy(), self.yaw0 + turn_between(self.yaw0, self.yaw1) * smooth((f - self.a) / (self.z - self.a))
        return self.at0.copy(), self.yaw0

    def leash(self, leg, dip):
        """No leg may be longer than it is: a foot leaves the ground before the body has gone too far, and lands only when the body is near enough. leg and dip in metres."""
        far = math.sqrt(leg ** 2 - (leg - dip) ** 2)
        feet = {s: (stance(self.at0, self.yaw0, s)[0], self.a) for s in "LR"}
        gone = lambda f, spot, side: (stance(*self.body(min(self.z, f)), side, .10)[0] - spot).xy.length
        for s in self.steps:
            spot, since = feet[s.side]
            f = since
            while f < s.a:
                if gone(f, spot, s.side) > far:
                    s.a = f
                    break
                f += .25
            while gone(s.b, s.goal[0], s.side) > far and s.b < self.z:
                s.b += .25
            feet[s.side] = (s.goal[0], s.b)

    def plan(self, first):
        """Footsteps. The last two bring both feet beside the body, so every walk ends in a stand."""
        if self.kind in ("walk", "run"):
            run = self.kind == "run"
            n = max(2, round(self.path.length / self.cfg["stride"]) + 1)
            T = self.period = (self.z - self.a) / (n - .6)
            for k in range(n):
                side = first if k % 2 == 0 else "LR"[first == "L"]
                late = k >= n - 2
                a = self.a + k * T
                swing = (1.3 if run and not late else .8) * T
                at, yaw = self.body(min(self.z, a + T + swing / 2))
                self.steps.append(Step(side, a, a + swing, stance(at, yaw, side, .10), (.20 if run and not late else .085), run and not late))
            self.leash(.375 * self.height, .13 if run else .10)
        elif self.kind == "turn":
            by = turn_between(self.yaw0, self.yaw1)
            n = 2 if abs(by) <= 100 else 4
            w = (self.z - self.a) / n
            lead = "L" if by > 0 else "R"
            for k in range(n):
                side = lead if k % 2 == 0 else "LR"[lead == "L"]
                share = min(1.0, (k // 2 + 1) / (n / 2))
                self.steps.append(Step(side, self.a + k * w, self.a + (k + .92) * w, stance(self.at0, self.yaw0 + by * share, side), .06))
        return self.steps


class Performance:
    """Everything one actor does. body() and place() need no rig, so cameras can follow an actor before anything is posed."""

    def __init__(self, cast, actions, film):
        self.cast, self.film, self.id = cast, film, cast["id"]
        self.height, self.idle = cast["height"], cast["idle"]
        fr = film.frame
        mine = [a for a in actions if a["actor"] == self.id]
        self.enters = [(-10 ** 6, cast["stage"], V(cast["at"]), cast["yaw"])] + sorted(((fr(a["start"]), a["stage"], V(a["at"]), a["yaw"]) for a in mine if a["do"] == "enter"), key=lambda e: e[0])
        self.tracks = []
        for i, (f0, stage, at, yaw) in enumerate(self.enters):
            f1 = self.enters[i + 1][0] if i + 1 < len(self.enters) else 10 ** 6
            moves, here, face = [], at.copy(), yaw
            for a in sorted((a for a in mine if a["do"] in ("walk", "run", "turn", "jump") and f0 <= fr(a["start"]) < f1), key=lambda a: fr(a["start"])):
                m = Move(a["do"], fr(a["start"]), fr(a["end"]), here, face, a, self.height)
                m.plan("R")
                here, face = m.at1, m.yaw1
                moves.append(m)
            self.tracks.append((f0, f1, stage, at, yaw, moves, [s for m in moves for s in m.steps]))
        self.gestures = sorted((a for a in mine if a["do"] not in ("walk", "run", "turn", "jump", "enter", "face")), key=lambda a: fr(a["start"]))
        self.faces = sorted((a for a in mine if a["do"] == "face"), key=lambda a: fr(a["start"]))
        self.contacts, self.planted = [], {}

    def track(self, f):
        return next(t for t in reversed(self.tracks) if f >= t[0])

    def stage(self, f):
        return self.track(f)[2]

    def body(self, f):
        """(position in stage space, yaw)"""
        _, _, _, at, yaw, moves, _ = self.track(f)
        now = None
        for m in moves:
            if m.a <= f:
                now = m
        if now is None:
            return at.copy(), yaw
        return now.body(f) if f < now.z else (now.at1.copy(), now.yaw1)

    def place(self, f, part="head"):
        """Rough position of a body part in stage space, good enough to aim a camera."""
        at, yaw = self.body(f)
        _, fwd = direction(yaw)
        up = {"head": .88, "chest": .66, "hands": .55, "hand.L": .5, "hand.R": .5, "feet": 0.0}[part] * self.height
        return at + V((0, 0, up + self.lift(f))) + fwd * (.32 if part == "hands" else 0)

    def moving(self, f):
        return next((m for m in self.track(f)[5] if m.a <= f < m.z), None)

    def lift(self, f):
        m = self.moving(f)
        if m and m.kind == "jump":
            u = ((f - m.a) / (m.z - m.a) - .25) / .55
            return m.cfg["height"] * 4 * u * (1 - u) if 0 < u < 1 else 0.0
        return 0.0

    # ------------------------------------------------------------ feet
    def feet(self, f):
        _, _, _, at, yaw, _, steps = self.track(f)
        out, still = {}, {}
        for side in "LR":
            here, rest = stance(at, yaw, side), True
            for s in steps:
                if s.side != side:
                    continue
                if f >= s.b:
                    here = s.goal
                elif f > s.a:
                    t = (f - s.a) / (s.b - s.a)
                    e = t * t * (3 - 2 * t)
                    p = here[0].lerp(s.goal[0], e)
                    p.z = here[0].z + (s.goal[0].z - here[0].z) * e + s.height * math.sin(math.pi * t ** (.8 if s.run else 1))
                    toe = (44 if s.run else 28) * math.sin(math.pi * min(1, t * 1.6)) * (1 - t) - 10 * math.sin(math.pi * max(0, t - .5) * 2)
                    here, rest = (p, here[1] + turn_between(here[1], s.goal[1]) * e, toe), False
                    break
                else:
                    break
            out[side], still[side] = here, rest
        return out, still

    # ------------------------------------------------------------ whole body
    def pose(self, f, film, world, hands=None):
        """One frame. world(target, f) gives world points; hands = positions of everybody's free hands from the first pass, for reaches."""
        at, yaw = self.body(f)
        o = film.origin(self.stage(f))
        p = Pose(at + o, yaw)
        feet, still = self.feet(f)
        p.foot = {s: (q[0] + o, q[1], q[2]) for s, q in feet.items()}
        self.planted[f] = still
        breath, sway = film.wave(f, 3.4, hash_(self.id) % 7 / 7), film.wave(f, 6.1, hash_(self.id) % 5 / 5)
        p.chest = [.9 * breath * self.idle, 0, .5 * sway * self.idle]
        p.head = [-.8 * breath * self.idle, 0, .6 * sway * self.idle]
        p.hips = [.010 * sway * self.idle, 0, .004 * breath * self.idle]
        arms = {s: [4 + 1.5 * breath, 5 + 1.5 * sway, 10, 0] for s in "LR"}
        m = self.moving(f)
        if m and m.kind in ("walk", "run"):
            run = m.kind == "run"
            c = (f - m.a) / m.period
            w = min(1.0, max(0.0, min(c / .8, (m.z - f) / m.period / .9)))
            swing, elbow = (52, 82) if run else (27, 16)
            lead = m.steps[0].side
            for s in "LR":
                g = 1 if s == lead else -1                                 # the arm swings against the leg of its own side
                arms[s] = [arms[s][0] + (swing * g * math.cos(math.pi * c) + (8 if run else 0) - arms[s][0]) * w, 5 + 2 * w, 10 + (elbow - 10) * w, 0]
            p.hips[2] += (.045 if run else .018) * math.sin(2 * math.pi * c - .6) * w
            p.chest[0] += (13 if run else 3) * w
            p.head[0] -= (9 if run else 2) * w
            p.chest[1] += (9 if run else 5) * math.cos(math.pi * c) * w * (1 if lead == "L" else -1)
            p.hip[1] -= .4 * p.chest[1]
        elif m and m.kind == "jump":
            u = (f - m.a) / (m.z - m.a)
            dip = max(smooth(u / .18) * smooth((.32 - u) / .12), smooth((u - .74) / .08) * smooth((1 - u) / .18))
            up = smooth((u - .22) / .2) * smooth((.8 - u) / .2)
            p.lift = self.lift(f)
            p.hips[2] -= .24 * dip
            p.chest[0] += 16 * dip - 4 * up
            for s in "LR":
                arms[s] = [arms[s][0] - 30 * dip + 120 * up, 6 + 18 * up, 12 + 14 * up, 0]
                q = p.foot[s]
                p.foot[s] = (q[0] + V((0, 0, p.lift + .10 * up)), q[1], 22 * up)
        self.hold_arms(arms, film, f)
        reach, look = {}, None
        for g in self.gestures:
            a, z = film.frame(g["start"]), film.frame(g["end"])
            if not a <= f <= z:
                continue
            kind, blend = g["do"], g.get("blend", .3) * float(film.fps)
            w = envelope(f, a, z, blend)
            t = (f - a) / float(film.fps)
            if kind == "wave":
                s, q = g["hand"], math.sin(2 * math.pi * g["rate"] * t)
                self.blend(arms[s], [158, 20 + 13 * q, 30 + 18 * q, 0], w)
                p.chest[2] += (3 if s == "R" else -3) * -w
            elif kind == "cheer":
                q = abs(math.sin(math.pi * 1.7 * t))
                for s in "LR":
                    self.blend(arms[s], [168, 22 + 6 * q, 14 + 16 * (1 - q), 0], w)
                p.head[0] -= 10 * w
                p.hips[2] -= .03 * q * w
            elif kind in ("nod", "shake"):
                q = math.sin(2 * math.pi * g["times"] * (f - a) / (z - a)) * smooth((f - a) / 4) * smooth((z - f) / 4)
                if kind == "nod":
                    p.head[0] += 13 * abs(q)
                else:
                    p.head[1] += 20 * q
            elif kind == "bow":
                p.chest[0] += .62 * g["depth"] * w
                p.hip[0] += .38 * g["depth"] * w
                p.hips[1] -= .09 * w
                p.head[0] += .25 * g["depth"] * w
            elif kind == "crouch":
                p.hips[2] -= g["depth"] * w
                p.chest[0] += 14 * w
                p.head[0] -= 10 * w
            elif kind == "sit":
                left, fwd = direction(yaw)
                p.hips[2] -= max(0.0, .375 * self.height - g["seat"] - .06) * w
                p.hips[1] -= .10 * w
                for s in "LR":
                    q = p.foot[s]
                    p.foot[s] = (q[0] + fwd * (.36 * self.height / 1.8) * w, q[1], q[2])
                    self.blend(arms[s], [38, 6, 42, 0], w)
            elif kind == "look":
                if look is None or w >= look[1]:
                    look = (world(g["target"], f, self), w, g)
            elif kind == "offer":
                left, fwd = direction(yaw)
                for s, k in (("L", 1), ("R", -1)):
                    spot = p.at + fwd * g["reach"] * self.height / 1.8 + left * k * .11 + V((0, 0, g["height"] * self.height))
                    reach[s] = (spot, left * k * .5 - V((0, 0, 1)), w, g)
                p.head[0] += 8 * w
            elif kind == "reach":
                left, fwd = direction(yaw)
                reach[g["hand"]] = (world(g["target"], f, self), left * (.5 if g["hand"] == "L" else -.5) - V((0, 0, 1)) - fwd * .3, w, g)
            elif kind == "join_hands":
                other = film.actors[g["with"]].body(f)[0] + film.origin(film.actors[g["with"]].stage(f))
                mid = (p.at + other) / 2 + V((0, 0, g["height"] * self.height))
                away = (p.at - other)
                away = away.normalized() * .03 if away.length > 1e-3 else V()
                left, _ = direction(yaw)
                reach[g["hand"]] = (mid + away, left * (.5 if g["hand"] == "L" else -.5) - V((0, 0, 1)), w, g)
        if look:
            point, w, g = look
            p.look = (point, g["share"] * w, g["limit"])
            aside = turn_between(yaw, heading(point - p.at))
            p.chest[1] += max(-16, min(16, .22 * aside)) * w
        for s in "LR":
            p.hand[s] = ("fk", *arms[s])
        self.settle(p, film.reach[self.id], .15 if m and m.kind == "run" else .24)
        if reach and hands is not None:
            free = hands(p)
            for s, (point, pole, w, g) in reach.items():
                p.hand[s] = (free[s].lerp(point, w), pole)
                if w >= .995:
                    self.contacts.append((f, s, point.copy(), g["do"], g.get("with")))
        return p

    @staticmethod
    def blend(arm, goal, w):
        for i in range(4):
            arm[i] += (goal[i] - arm[i]) * w

    def hold_arms(self, arms, film, f):
        for s in film.held.get(self.id, {}):
            if film.held[self.id][s] == self.stage(f):
                arms[s] = [6 + .3 * (arms[s][0] - 4), 13, 34, 0]

    def settle(self, p, leg, deepest):
        """Lower the pelvis until both legs can reach their soles. Feet in the air count too, so the height never jumps when one lands."""
        left, fwd = direction(p.yaw)
        low = 0.0
        for s, g in (("L", 1), ("R", -1)):
            q = p.foot[s][0]
            hip = p.at + left * (g * .117 + p.hips[0]) + fwd * p.hips[1]
            d = math.hypot(q.x - hip.x, q.y - hip.y)
            low = min(low, q.z + math.sqrt(max(.05, (leg - .012) ** 2 - d * d)) - leg - p.at.z - p.lift)
        p.hips[2] = max(low, -deepest) + min(0.0, p.hips[2])

    # ------------------------------------------------------------ face
    def expressions(self, film):
        """[(frame, expression)]: the scheduled faces plus natural blinks where the face is otherwise open."""
        plan = {1: "neutral"}
        for g in self.faces:                                               # the end of one face never wipes out the next
            if g["end"] is not None:
                plan[film.frame(g["end"])] = "neutral"
        for g in self.faces:
            a, z = film.frame(g["start"]), film.frame(g["end"]) if g["end"] is not None else film.frames + 1
            plan = {f: e for f, e in plan.items() if not a < f < z}
            plan[a] = g["expression"]
        plan = dict(sorted(plan.items()))
        at = lambda f: plan[max(k for k in plan if k <= f)]
        if self.cast["blink"]:
            rng, t, fps = random.Random(f"{self.id}{film.seed}"), 0.0, float(film.fps)
            while True:
                t += rng.uniform(2.3, 4.6)
                f = 1 + round(t * fps)
                n = max(2, round(.11 * fps))
                if f + n + 2 > film.frames:
                    break
                if at(f) in ("neutral", "smile", "sad", "look_left", "look_right") and all(k <= f - 3 or k > f + n + 2 for k in plan if k > 1):
                    plan[f + n] = at(f)
                    plan[f] = "blink"
                    plan = dict(sorted(plan.items()))
        if film.loop:
            plan[film.frames + 1] = plan[1]
        return sorted(plan.items())

    def key_face(self, figure, film):
        if figure.face is None:
            return []
        plan = self.expressions(film)
        fr = [f for f, _ in plan]
        write_curve(figure.face, '["expr"]', 0, fr, [skins.EXPRESSIONS.index(e) for _, e in plan], "CONSTANT")
        figure.face["expr"] = skins.EXPRESSIONS.index(plan[0][1])
        return plan


def hash_(text):
    return sum((i + 1) * ord(c) for i, c in enumerate(text))
