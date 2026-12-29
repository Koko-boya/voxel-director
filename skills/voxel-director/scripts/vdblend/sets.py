"""Stages and props, all built from code. Every stage has its own origin far from the others; positions in a project are measured from there.

x runs right, y away from a camera that looks north, z up. The walking height of every set is z = 0."""
import math
import random

import bpy
from mathutils import Vector

from .core import Builder, collection, empty, light, linear, link, out_of_mirror
from .world import mist, pool_cells, water

WARM = (1.0, .55, .20)


class Stage:
    def __init__(self, cfg, mats, frames):
        self.cfg, self.id, self.mats, self.frames = cfg, cfg["id"], mats, frames
        self.origin, self.where = Vector(cfg["origin"]), f"Stage {cfg['id']}"
        self.props, self.water_z, self.wet = {}, None, 0.0
        collection(self.where)

    def builder(self, name, wet=None):
        return Builder(f"{self.id} {name}", self.mats, self.wet if wet is None else wet)

    def add(self, b, loc=(0, 0, 0)):
        return b.build(self.where, self.origin + Vector(loc))

    @property
    def objects(self):
        return list(collection(self.where).all_objects)


# ---------------------------------------------------------------- pieces
def tree(b, at, height=5, spread=3, leaves="blossom", seed=1):
    """A log with two short branches and rounded crowns; loose strands hang from the leaves."""
    rng, cells = random.Random(seed), {}
    x, y = round(at[0]), round(at[1])
    for k in range(height):
        cells[0, 0, k] = ("log", "log_end")
    tips = [(0, 0, height)]
    for dx, dy in rng.sample([(1, 0), (-1, 0), (0, 1), (0, -1)], 2):
        for s in (1, 2):
            cells[dx * s, dy * s, height - 2 + s // 2] = ("log", "log_end")
        tips.append((dx * 2, dy * 2, height - 1))
    for tx, ty, tz in tips:
        r = spread - ((tx, ty) != (0, 0))
        for i in range(-r, r + 1):
            for j in range(-r, r + 1):
                for k in range(-1, 3):
                    d = (i * i + j * j) / (r * r + .4) + ((k - .4) / 2.3) ** 2
                    if d < 1 and (d < .72 or rng.random() < .7):
                        cells.setdefault((tx + i, ty + j, tz + k), leaves)
    for (i, j, k), m in list(cells.items()):
        if m == leaves and (i, j, k - 1) not in cells and k > 2 and rng.random() < .22:
            cells[i, j, k - 1] = leaves
    b.voxels(cells, origin=(x, y, at[2]))


def house(b, mats, at, width=7, depth=5, wall=3, lit=True, face=1, seed=1):
    """A small village house. face = 1 looks towards -y, -1 towards +y. at = middle of its front wall on the ground."""
    x, y, z = at
    x0, x1 = x - width / 2, x + width / 2
    s = 1 if face > 0 else -1
    ylo = lambda a, c: (y + s * a, y + s * c) if s > 0 else (y + s * c, y + s * a)
    def box(xa, ya, za, xb, yb, zb, m, **kw):
        a, c = ylo(ya, yb)
        b.box((xa, a, za), (xb, c, zb), m, **kw)
    glow, dim = mats.plain("window_glow", (1.0, .62, .25), .6, 3.0, (1.0, .42, .09)), mats.plain("window_dim", (.22, .18, .16), .5, .12, (1.0, .5, .2))
    rng = random.Random(seed)
    box(x0 - .125, -.125, z - 3, x1 + .125, depth + .125, z + .5, "cobble")
    box(x0, 0, z + .5, x1, depth, z + wall + .3125, rng.choice(("plaster", "planks", "bricks_warm")))
    for p in (x0, x1 - .5):
        box(p - .0625, -.0625, z + .4375, p + .5625, .5, z + wall + .0625, "log")
    box(x0 - .125, -.125, z + wall, x1 + .125, .25, z + wall + .375, "planks_dark")
    for n, p in enumerate((x - width * .27, x + width * .27)):
        box(p - .75, -.125, z + 1.0, p + .75, 0, z + 2.5, "planks_dark")
        for i in (0, 1):
            for j in (0, 1):
                q = p - .5625 + i * .625
                box(q, -.1875, z + 1.1875 + j * .625, q + .5, -.125, z + 1.6875 + j * .625, glow if lit and (n == 0 or rng.random() < .7) else dim)
    box(x - .5, -.1875, z + .25, x + .5, 0, z + 2.25, "planks_dark")
    roof = rng.choice(("roof", "roof_red"))
    for k in range(int(width) + 2):                                        # stepped gable, half a block per step
        lo, hi, zz = x0 - .5 + k * .5, x1 + .5 - k * .5, z + wall + .375 + k * .5
        if hi - lo < .5:
            break
        box(lo, -.5, zz, hi, depth + .5, zz + .5, roof)
    box(x + width * .28, depth * .6, z + wall + 1, x + width * .28 + .75, depth * .6 + .75, z + wall + 3.4, "cobble")


def lantern_parts(b, mats, size=1.0, hanging=False, z=0.0):
    """Iron frame round a warm core, 6 pixels wide. z = its underside (standing) or its hook (hanging)."""
    u, core, iron = size / 16, mats.plain("lantern_core", (1.0, .66, .28), .5, 7.0, (1.0, .47, .10)), "iron"
    z0 = z - 11 * u if hanging else z
    b.box((-3 * u, -3 * u, z0), (3 * u, 3 * u, z0 + u), iron)
    b.box((-2 * u, -2 * u, z0 + u), (2 * u, 2 * u, z0 + 7 * u), core, skip=[(0, 0, 1), (0, 0, -1)])
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = (2 * u if sx > 0 else -3 * u), (2 * u if sy > 0 else -3 * u)
            b.box((x, y, z0 + u), (x + u, y + u, z0 + 7 * u), iron)
    b.box((-3 * u, -3 * u, z0 + 7 * u), (3 * u, 3 * u, z0 + 8 * u), iron)
    b.box((-2 * u, -2 * u, z0 + 8 * u), (2 * u, 2 * u, z0 + 9 * u), iron)
    b.box((-u, -.5 * u, z0 + 9 * u), (u, .5 * u, z0 + 11 * u), iron)
    return z0 + 4 * u


def lantern(st, name, at, power=26.0, hanging=False, scale=1.0, mirrored=True, shadow=True):
    """A lantern with its lamp, moved as one object."""
    root = empty(f"{st.id} {name}", st.where, st.origin + Vector(at))
    b = st.builder(name + " body", 0)
    mid = lantern_parts(b, st.mats, scale, hanging)
    body = b.build(st.where)
    lamp = light(f"{st.id} {name} lamp", st.where, "point", (0, 0, mid), power, WARM, .12 * scale, shadow=shadow, reach=14)
    for o in (body, lamp):
        o.parent = root
    body.visible_shadow = False
    if not mirrored:
        out_of_mirror([body])
    return root


def post(st, name, at, height=3.0, lamp=True, power=26.0, arm=0.0, mirrored=True, shadow=True):
    """A square wooden post; with an arm the lantern hangs out to the side (arm = metres along x, may be negative)."""
    b = st.builder(name)
    b.box((-.125, -.125, 0), (.125, .125, height), "log", top="log_end")
    b.box((-.1875, -.1875, 0), (.1875, .1875, .25), "cobble")
    if arm:
        lo, hi = sorted((0, arm))
        b.box((lo, -.0625, height - .25), (hi, .0625, height - .125), "planks_dark", along=0)
    ob = st.add(b, at)
    if not mirrored:
        out_of_mirror([ob])
    if lamp:
        spot = (at[0] + arm * .86, at[1], at[2] + height - .25) if arm else (at[0], at[1], at[2] + height)
        lantern(st, name + " lantern", spot, power, bool(arm), 1.0, mirrored, shadow)
    return ob


def sign(st, name, at, width, height, yaw=0.0, posts=True):
    """A dark board for lettering. at = bottom middle of its front face; the front looks along yaw."""
    b = st.builder(name, 0)
    b.box((-width / 2, 0, 0), (width / 2, .125, height), "planks_dark")
    r = .125
    for z in (-r, height):
        b.box((-width / 2 - r, -.05, z), (width / 2 + r, .175, z + r), "log", along=0)
    for x in (-width / 2 - r, width / 2):
        b.box((x, -.05, 0), (x + r, .175, height), "log")
    if posts:
        for x in (-width * .36, width * .36):
            b.box((x - .1, .125, -at[2]), (x + .1, .325, height), "log")
    ob = st.add(b, at)
    ob.rotation_euler.z = math.radians(yaw)
    return ob


def flower(st, name, at, size=.3, colour="#ef9ab8", yaw=0.0, tilt=0.0):
    """An open blossom of small voxels: five notched petals round a golden middle. It faces -y; tilt leans it back."""
    c = linear(colour)
    kinds = {"edge": st.mats.plain(f"petal_{colour}", c, .8, .10, c), "mid": st.mats.plain(f"petal2_{colour}", tuple(v * .72 for v in c), .8, .08, c),
             "deep": st.mats.plain(f"petal3_{colour}", tuple(v * .42 for v in c), .8), "gold": st.mats.plain("pollen", (1.0, .62, .12), .7, .5, (1.0, .5, .08))}
    cells, half = {}, 9
    for i in range(-half, half + 1):
        for j in range(-half, half + 1):
            best = None
            for k in range(5):
                a = math.pi / 2 + k * math.tau / 5
                u, v = i * math.cos(a) + j * math.sin(a), -i * math.sin(a) + j * math.cos(a)
                d = ((u - 5.2) / 4.1) ** 2 + (v / 3.1) ** 2
                if d <= 1 and not (u > 8.0 and abs(v) < .9) and (best is None or d < best[0]):
                    best = (d, u, v)
            if best:
                u = best[1]
                cells[i, -(1 if u > 6 else 0), j] = kinds["deep" if u < 3.2 else "mid" if u < 5 else "edge"]
            if math.hypot(i, j) < 1.8:
                cells[i, -1, j] = kinds["gold"]
    b = st.builder(name, 0)
    b.voxels(cells, size / (2 * half + 1), (0, 0, 0))
    ob = st.add(b, at)
    ob.rotation_euler = (math.radians(-tilt), 0, math.radians(yaw))
    return ob


def reeds(st, name, at, count=7, height=1.2, seed=1):
    """Thin stalks with dark heads for the water's edge or right in front of the lens."""
    rng, b = random.Random(seed), st.builder(name, 0)
    green, brown = st.mats.plain("reed", (.10, .20, .07), .9), st.mats.plain("reed_head", (.13, .06, .025), .9)
    for _ in range(count):
        x, y, h = rng.uniform(-.45, .45), rng.uniform(-.3, .3), height * rng.uniform(.65, 1.1)
        x, y = round(x * 16) / 16, round(y * 16) / 16
        b.box((x, y, -.8), (x + .0625, y + .0625, h), green)
        if rng.random() < .6:
            b.box((x - .03, y - .03, h - .28), (x + .0925, y + .0925, h - .03), brown)
        else:
            b.box((x + .0625, y, h * .55), (x + .1875, y + .0625, h * .62), green)
    return st.add(b, at)


# ---------------------------------------------------------------- whole sets
def _bumps(seed):
    rng = random.Random(seed)
    waves = [(rng.uniform(.05, .17), rng.uniform(.05, .17), rng.uniform(0, 6.28), rng.uniform(.4, 1.0)) for _ in range(4)]
    return lambda x, y: sum(k * math.sin(a * x + b * y + p) for a, b, p, k in waves)


def _far_hills(st, seed, rows=((64, 7), (88, 13)), size=4.0):
    n = _bumps(seed + 9)
    b = st.builder("far hills", 0)
    for y, top in rows:
        for s in (1, -1):
            b.terrain((-40, 41), (round(s * y / size) - 1, round(s * y / size) + 2), lambda x, yy, t=top: round((t + 3.2 * n(x * .6, yy)) / size) * size, "turf", "turf", "stone", size, -8.0)
    return st.add(b)


def riverside(st, o):
    """A boardwalk over still water, a stepped bank with trees and lit houses behind it."""
    st.water_z = -.55
    n, rng = _bumps(o["seed"]), random.Random(o["seed"])
    b = st.builder("boardwalk")
    b.box((-18, -.95, -.125), (18, .95, 0), "planks")
    for y in (-.95, .80):
        b.box((-18, y, -.3125), (18, y + .15, -.125), "planks_dark", along=0)
    for x in range(-18, 19, 3):
        for y in (-.8, .8):
            b.box((x - .125, y - .125, -3), (x + .125, y + .125, -.125), "log")
    if o["rail"]:
        for x in range(-18, 19, 2):
            b.box((x - .09, .80, 0), (x + .09, .98, .92), "log", top="log_end")
        b.box((-18, .83, .78), (18, .95, .92), "planks_dark", along=0)
        b.box((-18, .86, .40), (18, .92, .50), "planks_dark", along=0)
    st.add(b)

    def bank(x, y):
        d = y - 5.5 - .8 * n(x, 0)
        if d < 0:
            return None
        return -1 + math.floor(min(5.0, d / 3.6 + .8)) + (1 if d > 7 and n(x * 1.3, y) > 1.1 else 0)

    def near(x, y):
        d = -y - 13 - .8 * n(x, 5)
        return None if d < 0 else -1 + math.floor(min(3.0, d / 5 + .8))
    b = st.builder("bank")
    b.terrain((-46, 47), (5, 40), bank)
    b.terrain((-46, 47), (-30, -12), near)
    st.add(b)
    spots = [(-11, 9.0), (7, 8.6), (15, 12.0), (-20, 13.0), (1, 15.5), (23, 10.0), (-29, 10.0), (32, 15.0), (-5, 19.0)]
    b = st.builder("trees")
    for k, (x, y) in enumerate(spots[:o["trees"]]):
        tree(b, (x, y, (bank(x, y) or 0)), rng.choice((4, 5, 6)), 3, o["leaves"], o["seed"] + k)
    st.add(b)
    b = st.builder("houses")
    for k, (x, y) in enumerate([(-4.5, 13.0), (11.5, 16.0), (-16, 17.0), (22, 18.0), (-27, 20.0)][:o["houses"]]):
        house(b, st.mats, (x, y, max(bank(x + dx, y) or 0 for dx in (-3, 0, 3))), 7 if k % 2 else 6, 5, 3, True, 1, o["seed"] + k)
    st.add(b)
    for k, x in enumerate((-13.0, -6.5, 1.5, 9.0, 17.0)):
        y = 7.5 + .8 * n(x, 0)
        post(st, f"shore post {k}", (x, y, bank(round(x), round(y)) or 0), 2.4, True, 20, 0, True, False)
    _far_hills(st, o["seed"])
    water(f"{st.id} water", st.where, st.origin, st.water_z, (-130, -130), (130, 130), st.mats, st.frames, o["ripple"])


def hilltop(st, o):
    """A grassy top with a view over lower hills and a few lit houses in the valley."""
    n, rng = _bumps(o["seed"]), random.Random(o["seed"])
    holes = set()
    if o["pool"]:
        x, y, rx, ry = o["pool"]
        holes = pool_cells(x, y, rx, ry, rng)
        st.water_z = -.12
    blocked = {(math.floor(i * .25 + .5), math.floor(j * .25 + .5)) for i, j in holes}

    def ground(x, y):
        d = math.hypot(x * .8, y - 1) - 8.5 - .9 * n(x, y)
        if d < 0:
            return None if (round(x), round(y)) in blocked else 0
        return max(-round(o["height"]) - 5, -1 - math.floor(d / 2.2)) + (1 if d > 14 and n(x * 1.2, y * 1.1) > 1.0 else 0)
    b = st.builder("hill")
    b.terrain((-46, 47), (-26, 46), ground, bottom=-14.0)
    st.add(b)
    if holes:
        b = st.builder("pool edge")                                        # quarter blocks between the pool and the grass
        for i, j in ((4 * bx + di - 2, 4 * by + dj - 2) for bx, by in blocked for di in range(4) for dj in range(4)):
            if (i, j) in holes:
                b.box((i * .25, j * .25, -1.0), ((i + 1) * .25, (j + 1) * .25, -.75), "earth", skip=[(0, 0, -1)])
            else:
                b.box((i * .25, j * .25, -1.0), ((i + 1) * .25, (j + 1) * .25, 0), "turf_side", top="turf", skip=[(0, 0, -1)])
        st.add(b)
        water(f"{st.id} pool", st.where, st.origin, st.water_z, None, None, st.mats, st.frames, .012, holes)
    b = st.builder("trees")
    for k, (x, y) in enumerate([(-5, 5), (6, 6), (12, 12), (-13, 9), (3, 14), (-8, 17), (18, 6)][:o["trees"]]):
        tree(b, (x, y, ground(x, y) or 0), rng.choice((4, 5)), 3, o["leaves"], o["seed"] + k)
    st.add(b)
    b = st.builder("houses")
    for k, (x, y) in enumerate([(-15, 24), (13, 27), (0, 33), (26, 22)][:o["houses"]]):
        house(b, st.mats, (x, y, max(ground(x + dx, y) or 0 for dx in (-3, 0, 3))), 7, 5, 3, True, 1, o["seed"] + k)
    st.add(b)
    b = st.builder("fence")
    for x in range(-8, 9, 2):
        if abs(x) > 1:
            b.box((x - .1, 6.9, 0), (x + .1, 7.1, 1.0), "log", top="log_end")
    for z in (.45, .8):
        b.box((-8, 6.95, z), (-2, 7.05, z + .12), "planks_dark", along=0)
        b.box((2, 6.95, z), (8, 7.05, z + .12), "planks_dark", along=0)
    st.add(b)
    _far_hills(st, o["seed"], ((60, 3), (84, 9)))


def plaza(st, o):
    """A stone square between houses, dry or rain-soaked, with stepped puddles that mirror lanterns and lettering."""
    rng, n = random.Random(o["seed"]), _bumps(o["seed"])
    st.wet, st.water_z = o["wet"], .012
    b = st.builder("ground")
    b.terrain((-17, 18), (-14, 15), lambda x, y: 0, "slab", "bricks", "stone")
    st.add(b)
    b = st.builder("outside", 0)
    b.terrain((-46, 47), (15, 44), lambda x, y: math.floor(max(0, (y - 16) / 7 + n(x, y) * .5)))
    b.terrain((-46, 47), (-40, -14), lambda x, y: 0)
    for xs in ((-46, -17), (18, 47)):
        b.terrain(xs, (-14, 15), lambda x, y: 0)
    st.add(b)
    b = st.builder("houses", 0)
    for k, (x, y, f) in enumerate([(-8.5, 11.0, 1), (.5, 12.0, 1), (9.0, 11.0, 1), (-15.5, 14, 1), (16.5, 13, 1), (-6, -16, -1), (5, -17, -1), (15, -15, -1)][:o["houses"]]):
        house(b, st.mats, (x, y, 0), 7 if k % 2 else 6, 5, 3 + k % 2, True, f, o["seed"] + k)
    st.add(b)
    b = st.builder("trees", 0)
    for k, (x, y) in enumerate([(-11, 6), (11, 5), (-12, -5), (12, -6)][:o["trees"]]):
        b.box((x - 1.5, y - 1.5, 0), (x + 1.5, y + 1.5, .5), "bricks", top="turf")
        tree(b, (x, y, .5), 4, 3, o["leaves"], o["seed"] + k)
    st.add(b)
    for k, (x, y) in enumerate(((-5.0, 7.5), (5.0, 7.5), (-7.5, 1.0), (7.5, 1.5))):
        post(st, f"lamp post {k}", (x, y, 0), 3.2, True, 34, 0, True, k < 2)
    cells = set()
    for _ in range(o["puddles"]):
        cells |= pool_cells(rng.uniform(-7, 7), rng.uniform(-3, 7), rng.uniform(.6, 1.6), rng.uniform(.4, 1.0), rng)
    if o["pool"]:
        cells |= pool_cells(*o["pool"], rng)
    if cells:
        water(f"{st.id} puddles", st.where, st.origin, st.water_z, None, None, st.mats, st.frames, .010, cells)
    _far_hills(st, o["seed"])


def flat(st, o):
    st.wet = o["wet"]
    n = int(o["size"] / 2)
    b = st.builder("ground")
    b.terrain((-n, n + 1), (-n, n + 1), lambda x, y: 0, o["block"], o["block"], o["block"])
    st.add(b)


def imported(st, o, file):
    """The creator's own world, from a .blend or .obj file. Scripts inside a .blend stay switched off."""
    before = set(bpy.data.objects)
    if file.suffix.lower() == ".obj":
        bpy.ops.wm.obj_import(filepath=str(file), forward_axis="NEGATIVE_Z", up_axis="Y")
        new = [x for x in bpy.data.objects if x not in before]
    else:
        with bpy.data.libraries.load(str(file), link=False) as (src, dst):
            if o["collection"]:
                if o["collection"] not in src.collections:
                    raise ValueError(f"{file.name} has no collection {o['collection']!r}; it has: {', '.join(src.collections) or 'none'}")
                dst.collections = [o["collection"]]
            else:
                dst.objects = list(src.objects)
        new = [x for x in bpy.data.objects if x not in before]
    new = [x for x in new if x.type not in ("CAMERA",)]
    root = empty(f"{st.id} world", st.where, st.origin + Vector(o["at"]))
    root.scale, root.rotation_euler.z = (o["scale"],) * 3, math.radians(o["rotate_z"])
    for x in new:
        for c in list(x.users_collection):
            c.objects.unlink(x)
        link(x, st.where)
        if x.parent is None or x.parent not in new:
            x.parent = root
        for m in [s.material for s in x.material_slots if s.material] if o["nearest"] else []:
            for t in m.node_tree.nodes if m.node_tree else ():
                if t.type == "TEX_IMAGE":
                    t.interpolation = "Closest"
    return new


SETS = {"riverside": riverside, "hilltop": hilltop, "plaza": plaza, "flat": flat}


def build_stage(cfg, mats, frames, style, asset_file=None):
    st = Stage(cfg, mats, frames)
    if cfg["set"] == "import":
        imported(st, cfg["options"], asset_file)
    else:
        SETS[cfg["set"]](st, cfg["options"])
    for k, p in enumerate(cfg["props"]):
        name, at = p.get("id") or f"{p['type']} {k}", p.get("at") or [0, 0, 0]
        t = p["type"]
        if t == "lantern":
            ob = lantern(st, name, at, p["power"], p["hanging"] or bool(p["held_by"]), p["scale"], p["mirrored"])
        elif t == "post":
            ob = post(st, name, at, p["height"], p["lamp"], p["power"], p["arm"], p["mirrored"])
        elif t == "tree":
            b = st.builder(name)
            tree(b, (0, 0, 0), p["height"], p["spread"], p["leaves"], p["seed"])
            ob = st.add(b, at)
        elif t == "house":
            b = st.builder(name, 0)
            house(b, mats, (0, 0, 0), p["width"], p["depth"], p["wall"], p["lit"])
            ob = st.add(b, at)
            ob.rotation_euler.z = math.radians(p["yaw"])
        elif t == "sign":
            ob = sign(st, name, at, p["width"], p["height"], p["yaw"], p["posts"])
        elif t == "crate":
            h = p["size"] / 2
            ob = st.add(st.builder(name).box((-h, -h, 0), (h, h, p["size"]), p["block"]), at)
            ob.rotation_euler.z = math.radians(p["yaw"])
        elif t == "flower":
            ob = flower(st, name, at, p["size"], p["colour"], p["yaw"], p["tilt"])
        else:
            ob = reeds(st, name, at, p["count"], p["height"], p["seed"])
        st.props[name] = {"cfg": p, "object": ob}
    for k, p in enumerate(cfg["lights"]):
        light(f"{st.id} light {k}", st.where, p["kind"], st.origin + Vector(p["at"]), p["power"], linear(p["colour"]), p["size"], st.origin + Vector(p["target"]) if p["target"] else None, p["shadow"])
    if style["mist"] > 0:
        mist(f"{st.id} mist", st.where, st.origin, (-40, -20, (st.water_z or 0) - .5), (40, 40, 3.5), mats, .03 * style["mist"])
    return st
