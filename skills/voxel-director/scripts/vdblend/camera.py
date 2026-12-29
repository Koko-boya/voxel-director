"""Camera paths. Travel, aim, roll, lens and focus are separate curves, sampled to one key per frame.

Shots of one take share one path in stage space. Because each stage has its own origin, the camera can leave one set and arrive in another while its path, the sky
(or the water) and everything that flies along go on without a jump. Joins ("sky", "water") build such takes by themselves."""
import math

import bpy
import numpy as np
from mathutils import Quaternion, Vector

from .acting import cruise
from .core import link, write_curve, write_vector
from .world import sky_direction

V = Vector


def curve(xs, ys, vel, x, sigma=1.2):
    """Smooth curve through keys. Between two keys it never runs past either, so a quiet reading move stays quiet before a fast one."""
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    if len(xs) == 1:
        return np.full(len(x), ys[0])
    d, n = np.diff(ys) / np.diff(xs), len(xs)
    m = np.zeros(n)
    for i in range(1, n - 1):
        h0, h1 = xs[i] - xs[i - 1], xs[i + 1] - xs[i]
        m[i] = (h1 * d[i - 1] + h0 * d[i]) / (h0 + h1)
        lim = 3 * min(abs(d[i - 1]), abs(d[i])) if d[i - 1] * d[i] > 0 else 0.0
        m[i] = max(-lim, min(lim, m[i]))
    m[0], m[-1] = d[0], d[-1]
    for i, v in vel.items():
        m[i] = v
    X = np.arange(xs[0] - 8, xs[-1] + 9)
    k = np.clip(np.searchsorted(xs, X, side="right") - 1, 0, n - 2)
    h = xs[k + 1] - xs[k]
    t = np.clip((X - xs[k]) / h, 0, 1)
    y = (2 * t**3 - 3 * t**2 + 1) * ys[k] + (t**3 - 2 * t**2 + t) * h * m[k] + (-2 * t**3 + 3 * t**2) * ys[k + 1] + (t**3 - t**2) * h * m[k + 1]
    y = np.where(X < xs[0], ys[0] + m[0] * (X - xs[0]), np.where(X > xs[-1], ys[-1] + m[-1] * (X - xs[-1]), y))
    if sigma:
        r = np.arange(-5, 6)
        w = np.exp(-r**2 / (2 * sigma**2))
        y = np.convolve(np.pad(y, 5, mode="reflect", reflect_type="odd"), w / w.sum(), "valid")
    return np.interp(x, X, y)


class Take:
    """Keys per track: {"at": {frame: (value, velocity or None)}, "aim": ..., "lens": ..., "roll": ..., "focus": ...}"""

    def __init__(self):
        self.t = {k: {} for k in ("at", "aim", "lens", "roll", "focus")}

    def add(self, f, vel=None, **tracks):
        for k, v in tracks.items():
            if v is not None:
                self.t[k][float(f)] = (list(v) if hasattr(v, "__len__") else [float(v)], vel if k == "at" else None)

    def shifted(self, by):
        out = Take()
        out.t = {k: {f + by: v for f, v in t.items()} for k, t in self.t.items()}
        return out

    def merge(self, other):
        for k in self.t:
            self.t[k] = dict(sorted({**other.t[k], **self.t[k]}.items()))
        return self

    def track(self, name, x, default):
        t = self.t[name]
        if not t:
            return np.tile(np.asarray(default, float), (len(x), 1))
        fr = sorted(t)
        rows = np.array([t[f][0] for f in fr])
        return np.array([curve(fr, rows[:, c], {i: t[f][1][c] for i, f in enumerate(fr) if t[f][1] is not None}, x) for c in range(rows.shape[1])]).T

    def sample(self, frames):
        x = np.asarray(frames, float)
        at, aim = self.track("at", x, [0, 0, 0]), self.track("aim", x, [0, 1, 0])
        lens, roll = self.track("lens", x, [35.0])[:, 0], self.track("roll", x, [0.0])[:, 0]
        focus = self.track("focus", x, [0, 0, 0]) if self.t["focus"] else aim
        out, prev = [], None
        for i in range(len(x)):
            p, d = V(at[i]), V(aim[i]) - V(at[i])
            q = d.to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), math.radians(-roll[i]))
            if prev and prev.dot(q) < 0:
                q.negate()
            prev = q
            out.append((p, q, float(np.clip(lens[i], 8, 300)), max(.15, (V(focus[i]) - p).dot(d.normalized()))))
        return out


def around(point, angle, distance, height):
    """A camera place round a subject: angle 0 looks from -y (the front of a set), positive angles move towards +x."""
    a = math.radians(angle)
    return V(point) + V((distance * math.sin(a), -distance * math.cos(a), height))


class Director:
    """Plans every shot's keys from the project and samples them. All positions here are in stage space."""

    def __init__(self, film):
        self.film, self.cache = film, {}
        shots = film.p.shots
        self.keys = [self.plan(s) for s in shots]
        group, n = [0] * len(shots), 0
        for i in range(1, len(shots)):
            a, b = shots[i - 1].cfg, shots[i].cfg
            joined = a["camera"].get("join_out", None) or (a["camera"].get("join") if a["camera"]["move"] in ("sky_rise", "water_dive", "water_pass") else None)
            same = (a.get("take") and a.get("take") == b.get("take")) or (joined and joined == b["camera"].get("join") and b["camera"]["move"] in ("sky_fall", "water_rise", "water_pass"))
            n += not same
            group[i] = n
        self.group = group
        a, b = shots[-1].cfg["camera"], shots[0].cfg["camera"]
        last = a.get("join_out") or (a.get("join") if a["move"] in ("sky_rise", "water_dive", "water_pass") else None)
        self.wrap = film.loop and bool((last and last == b.get("join")) or (shots[0].cfg.get("take") and shots[0].cfg.get("take") == shots[-1].cfg.get("take")))
        self.path = []
        N = film.frames
        for i, s in enumerate(shots):
            t = Take()
            for j, k in enumerate(self.keys):
                if group[j] == group[i]:
                    t.merge(k)
            if self.wrap and group[i] in (group[0], group[-1]):            # the end of the film flows into its beginning
                for j, k in enumerate(self.keys):
                    if group[j] == group[0]:
                        t.merge(k.shifted(N))
                    if group[j] == group[-1]:
                        t.merge(k.shifted(-N))
            self.path.append(t)

    # ------------------------------------------------------------ planning
    def target(self, t, f):
        return self.film.local(t, f)

    def follow(self, take, aim, a, z, key="aim", every=.5):
        """Aim at something that may move: one key every half second."""
        moving = isinstance(aim, dict) and "actor" in aim
        n = max(1, round((z - a) / (every * float(self.film.fps)))) if moving else 1
        for i in range(n + 1):
            f = a + (z - a) * i / n
            take.add(f, **{key: self.target(aim, f)})

    def plan(self, s):
        c, t, f0, f1 = s.cfg["camera"], Take(), s.first, s.last + 1
        move, n = c["move"], f1 - f0
        lens = c.get("lens") or 35.0
        at = lambda u: f0 + n * u
        if move != "keys":
            t.add(f0, lens=lens, roll=c["roll"])
            t.add(f1, lens=c["lens_to"] or lens, roll=c["roll"] if c["roll_to"] is None else c["roll_to"])
        soft = lambda u: cruise(u, .25) if c["ease"] else u
        grid = [i / 8 for i in range(9)]
        if move == "keys":
            fr = self.film.frame
            ks = sorted(c["keys"], key=lambda k: fr(k["t"]))
            for i, k in enumerate(ks):
                f = fr(k["t"])
                t.add(f, vel=[v / float(self.film.fps) for v in k["v"]] if k["v"] else None, at=k["at"], aim=self.target(k["aim"], f), lens=k["lens"] if k["lens"] else lens if i == 0 else None, roll=k["roll"] if k["roll"] is not None else (c["roll"] if i == 0 else None),
                      focus=self.target(k["focus"], f) if k["focus"] else None)
        elif move == "hold":
            t.add(f0, at=c["at"])
            self.follow(t, c["aim"], f0, f1)
        elif move in ("dolly", "crane"):
            a = V(c["from"] if move == "dolly" else c["at"])
            b = V(c["to"]) if move == "dolly" else a + V((0, 0, c["rise"]))
            for u in grid:
                t.add(at(u), at=a.lerp(b, soft(u)))
            if c["aim_to"] is None:
                self.follow(t, c["aim"], f0, f1)
            else:
                for u in grid:
                    t.add(at(u), aim=V(self.target(c["aim"], at(u))).lerp(self.target(c["aim_to"], at(u)), soft(u)))
        elif move == "push_in":
            for u in grid:
                p = self.target(c["subject"], at(u))
                t.add(at(u), at=around(p, c["angle"], c["from_distance"] + (c["to_distance"] - c["from_distance"]) * soft(u), c["height"]), aim=p)
        elif move == "orbit":
            for u in [i / 16 for i in range(17)]:
                p, e = self.target(c["centre"], at(u)), soft(u)
                r = c["radius"] + ((c["radius_to"] or c["radius"]) - c["radius"]) * e
                h = c["height"] + ((c["height"] if c["height_to"] is None else c["height_to"]) - c["height"]) * e
                t.add(at(u), at=around(p, c["from_angle"] + (c["to_angle"] - c["from_angle"]) * e, r, h), aim=p)
        elif move in ("lateral", "chase"):
            who = self.film.actors[c["subject"]]
            step = max(1, round(n / (.4 * float(self.film.fps))))
            for i in range(step + 1):
                f = at(i / step)
                p, yaw = who.body(f)
                fwd = V((math.sin(math.radians(yaw)), -math.cos(math.radians(yaw)), 0))
                if move == "lateral":                                      # beside the walker, looking a little ahead of them
                    d = who.body(min(f + 3, f1))[0] - who.body(max(f - 3, f0))[0]
                    d = d.normalized() if d.length > .02 else V()
                    t.add(f, at=p + V(c["offset"]), aim=p + d * c["lead"] + V((0, 0, c["aim_height"])))
                else:
                    side = V((-fwd.y, fwd.x, 0))
                    t.add(f, at=p - fwd * c["distance"] + side * c["side"] + V((0, 0, c["height"])), aim=p + fwd * .8 + V((0, 0, c["aim_height"])))
        elif move == "handoff":
            a, b = V(c["at"]), V(c["to"] or c["at"])
            for u in grid:
                e = cruise((u - c["switch"] + .22) / .44, .35)             # the eye leaves the first target and lands on the second
                t.add(at(u), at=a.lerp(b, soft(u)), aim=V(self.target(c["first"], at(u))).lerp(self.target(c["then"], at(u)), e))
        elif move == "water_pass":
            a, b = self.film.join(c["join"]), self.film.join(c["join_out"] or c["join"])
            h, high = c["hold"] / 2, V(c["high"])
            for f, j in ((f0, a), (f1, b)):
                t.add(f, at=j["at"], aim=j["aim"], lens=j["lens"], roll=j["roll"])
            side = V((b["at"][0] - a["at"][0], 0, 0)) * .25
            for u, k in ((.5 - h, -1), (.5 + h, 1)):
                t.add(at(u), at=high + side * k + V((.10 * k, 0, 0)), aim=self.target(c["aim"], at(u)), lens=lens, roll=c["roll"])
        else:                                                              # sky_rise, sky_fall, water_dive, water_rise: one end is the shared join
            j = self.film.join(c["join"])
            out = move in ("sky_rise", "water_dive")
            home = V(c["from"] if out else c["to"])
            drift = V((.12, .10, 0)) * (1 if out else -1)                  # the held part keeps breathing
            a, b = (0.0, c["hold"]) if out else (1 - c["hold"], 1.0)
            for u, p in ((a, home - drift * .5), (b, home + drift * .5)):
                t.add(at(u), at=p, lens=lens, roll=c["roll"])
            self.follow(t, c["aim"], at(a), at(b))
            t.add(f1 if out else f0, at=j["at"], aim=j["aim"], lens=j["lens"], roll=j["roll"])
        if c.get("focus") is not None:
            self.follow(t, c["focus"], f0, f1, "focus")
        elif s.cfg.get("subject") and move != "keys" and not c.get("join"):
            self.follow(t, {"actor": s.cfg["subject"], "part": "head"}, f0, f1, "focus")
        return t

    # ------------------------------------------------------------ reading
    def index(self, f):
        shots = self.film.p.shots
        return next((i for i, s in enumerate(shots) if s.first <= f <= s.last), len(shots) - 1 if f > shots[-1].last else 0)

    def local(self, f, shot=None):
        """(position in stage space, rotation, lens, focus distance) of the camera that is live at frame f."""
        i = self.index(f) if shot is None else shot
        if i not in self.cache:
            s = self.film.p.shots[i]
            fr = list(range(s.first - 2, s.last + 5))
            self.cache[i] = dict(zip(fr, self.path[i].sample(fr)))
        c = self.cache[i]
        return c[f] if f in c else self.path[i].sample([f])[0]

    def world(self, f, shot=None):
        i = self.index(f) if shot is None else shot
        p, q, lens, focus = self.local(f, i)
        return p + self.film.origin(self.film.p.shots[i].stage), q, lens, focus

    def spread(self, lens):
        """Width and height of the picture in metres at one metre distance."""
        w, h = self.film.p["picture"]
        return 36 / lens * w / max(w, h), 36 / lens * h / max(w, h)

    def on_screen(self, f, point):
        """World point to (x, y, distance), x and y as shares of the picture from the bottom left."""
        p, q, lens, _ = self.world(f)
        v = q.inverted() @ (V(point) - p)
        d = -v.z
        w, h = self.spread(lens)
        return (.5 + v.x / (d * w), .5 + v.y / (d * h), d) if d > 1e-3 else (9.0, 9.0, d)

    def from_screen(self, f, x, y, d):
        p, q, lens, _ = self.world(f)
        w, h = self.spread(lens)
        return p + q @ V(((x - .5) * w * d, (y - .5) * h * d, -d))

    # ------------------------------------------------------------ writing
    def bake(self):
        """One camera per shot, bound to a timeline marker, so nothing ever blurs across a cut."""
        sc, made = bpy.context.scene, []
        for i, s in enumerate(self.film.p.shots):
            cd = bpy.data.cameras.new(f"Camera {s.id}")
            cd.sensor_width, cd.sensor_fit, cd.clip_start, cd.clip_end = 36, "AUTO", .03, 500
            cd.dof.use_dof, cd.dof.aperture_fstop = s.cfg["fstop"] > 0, max(.5, s.cfg["fstop"] or 11)
            ob = link(bpy.data.objects.new(f"Camera {s.id}", cd), "Cameras")
            ob.rotation_mode = "QUATERNION"
            fr = list(range(s.first - 1, s.last + 4))
            rows = [self.world(f, i) for f in fr]
            write_vector(ob, "location", fr, [r[0] for r in rows], eps=1e-5)
            write_vector(ob, "rotation_quaternion", fr, [r[1] for r in rows], eps=1e-6)
            write_curve(cd, "lens", 0, fr, [r[2] for r in rows], eps=1e-4)
            write_curve(cd, "dof.focus_distance", 0, fr, [r[3] for r in rows], eps=1e-4)
            sc.timeline_markers.new(s.id, frame=s.first).camera = ob
            made.append(ob)
        sc.camera = made[0]
        return made

    def shutter(self):
        """Motion blur per frame: the shot's own value, almost none while there is a word to read."""
        film, st = self.film, self.film.p["style"]
        N, v = film.frames, []
        for f in range(1, N + 2):
            s = film.p.shots[self.index(f)]
            v.append(st["shutter"] if s.cfg["shutter"] is None else s.cfg["shutter"])
        for c in film.p.cues:
            for f in range(max(1, c.f_start - 2), min(N, c.f_last + 1) + 1):
                away = max(0, c.f_start - f, f - c.f_last)
                v[f - 1] = min(v[f - 1], st["read_shutter"] + away * .05)
        if film.loop:
            v[N] = v[0]
        write_curve(bpy.context.scene, "render.motion_blur_shutter", 0, list(range(1, N + 2)), v, eps=1e-3)
        return v


def join_key(j):
    p = V(j["at"])
    return {"at": p, "aim": p + 8 * sky_direction(j["yaw"], j["pitch"]), "lens": j["lens"], "roll": j["roll"]}
