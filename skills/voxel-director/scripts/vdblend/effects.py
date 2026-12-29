"""The effects list of a project: particle fields, ripples, lightning, a voxel heart that flies on the picture, and a character that dissolves into light."""
import math
import random

import bpy
from mathutils import Quaternion, Vector

from . import particles as pt
from .core import Builder, Nodes, empty, light, linear, link, principled, show, smooth, write_curve, write_vector

V = Vector
HEART = [".##...##.", "####.####", "#########", "#########", ".#######.", "..#####..", "...###...", "....#...."]


def build_effects(film):
    made = {}
    for n, e in enumerate(film.p["effects"]):
        made[f"{e['type']} {n}"] = globals()[f"make_{e['type']}"](film, e, n)
    return made


def _glow(film, e, name):
    c = linear(e["colour"])
    return film.mats.plain(f"{name}_{e['colour']}_{e['glow']}", c, .85, e["glow"], c)


def make_petals(film, e, n):
    st, k = film.stages[e["stage"]], e["size"]
    model = pt.part(f"petal {n}", film.mats, _glow(film, e, "petal"), (1, .22, .8))
    return [pt.drift(f"Petals {n}", st.where, st.origin, V(e["box"][0]), V(e["box"][1]), e["count"], model, k, e["drift"], e["sway"], film.frames, film.seed + n)]


def make_fireflies(film, e, n):
    st = film.stages[e["stage"]]
    model = pt.part(f"firefly {n}", film.mats, _glow(film, e, "firefly"))
    return [pt.drift(f"Fireflies {n}", st.where, st.origin, V(e["box"][0]), V(e["box"][1]), e["count"], model, e["size"], e["drift"], e["sway"], film.frames, film.seed + n, 0)]


def make_stream(film, e, n):
    st, fr = film.stages[e["stage"]], film.frame
    model = pt.part(f"spark {n}", film.mats, _glow(film, e, "spark"))
    life = e["life"] * float(film.fps)
    a, z = fr(e["start"]), fr(e["end"])
    ob = pt.stream(f"Stream {n}", st.where, st.origin, e["path"], (a, max(a + 1, z - life * .6)), life, e["count"], model, e["size"], e["spread"], film.frames, film.seed + n)
    return [ob]


def make_rain(film, e, n):
    st = film.stages[e["stage"]]
    lo, hi = V(e["box"][0]), V(e["box"][1])
    ground = lo.z if e["ground"] is None else e["ground"]
    drop = pt.part("raindrop", film.mats, film.mats.plain("raindrop", (.42, .60, .95), .4, .9, (.42, .66, 1.0)))
    out = [pt.rain(f"Rain {n}", st.where, st.origin, lo, hi, e["count"], drop, e["speed"], e["slant"], float(film.fps), film.frames, film.seed + n, ground)]
    if e["splashes"]:
        out.append(pt.splashes(f"Splashes {n}", st.where, st.origin, lo, hi, ground + .015, e["splashes"], pt.ring_part(film.mats), .38 * float(film.fps), film.frames, film.seed + n))
    return out


def make_ripple(film, e, n):
    st, ring, out = film.stages[e["stage"]], pt.ring_part(film.mats), []
    a, life = film.frame(e["start"]), e["life"] * float(film.fps)
    for k in range(e["rings"]):
        ob = link(bpy.data.objects.new(f"Ripple {n} {k}", ring.data), st.where)
        ob.location, ob.visible_shadow = st.origin + V(e["at"]), False
        b = a + k * life * .28
        fr = [b + life * i / 10 for i in range(11)]
        write_vector(ob, "scale", fr, [[max(.001, 2 * e["radius"] * (i / 10) ** .7)] * 2 + [max(.001, 2 * (1 - i / 10))] for i in range(11)])
        show([ob], [(max(1, math.floor(b)), min(film.frames, math.ceil(b + life)))], film.frames)
        out.append(ob)
    return []


def make_lightning(film, e, n):
    """A stepped bolt and a flash that lights the whole stage for a few frames. Mind viewers: one or two flashes, never a flicker."""
    st, f = film.stages[e["stage"]], film.frame(e["start"])
    at, rng = st.origin + V(e["at"]), random.Random(e["seed"])
    flash = light(f"Flash {n}", st.where, "sun", at + V((0, 0, 30)), 0, (.72, .82, 1.0), 4, shadow=True)
    flash.rotation_euler = V((.35, .5, -1)).to_track_quat("-Z", "Y").to_euler()
    q = max(1, round(float(film.fps) / 24))
    write_curve(flash.data, "energy", 0, [f - 1, f, f + 2 * q, f + 3 * q, f + 4 * q, f + 11 * q], [0, 7 * e["power"], 1.5 * e["power"], 4.5 * e["power"], 1.6 * e["power"], 0], eps=0)
    if e["bolt"]:
        b, m = Builder(f"Bolt {n}", film.mats), film.mats.plain("bolt", (.8, .9, 1.0), .5, 26.0, (.72, .84, 1.0))
        x, y, z = 0.0, 0.0, 0.0
        while z < e["height"]:
            h = rng.choice((.5, .75, 1.0, 1.5))
            b.box((x - .07, y - .07, z), (x + .07, y + .07, z + h), m)
            step = rng.choice((-.5, -.25, .25, .5))
            b.box((min(x, x + step) - .07, y - .07, z + h - .14), (max(x, x + step) + .07, y + .07, z + h), m)
            x, z = x + step, z + h
        ob = b.build(st.where, at)
        ob.visible_shadow = False
        show([ob], [(f, f + 5 * q)], film.frames)
    return []


# ---------------------------------------------------------------- the heart
def heart_path(film, e):
    """{frame: (world place, width)}. It moves in the space of the camera, so a cut to another stage does not disturb it. On its way between a place in the world and a place on the picture it stays inside the picture, even when the camera turns faster than it flies."""
    d, fr, out = film.director, film.frame, {}
    ks = sorted(e["keys"], key=lambda k: fr(k["t"]))
    a, z = fr(e["start"]), min(film.frames + 1, fr(e["end"]))
    size = [k["size"] or e["size"] for k in ks]

    def inside(c, f):
        w, h = d.spread(d.world(f)[2])
        return V((max(-.4 * w, min(.4 * w, c.x)), max(-.4 * h, min(.4 * h, c.y)), c.z))

    def seen(k, f):
        """A key as (x, y, distance) in camera units at frame f."""
        p, q, lens, _ = d.world(f)
        if k["screen"]:
            w, h = d.spread(lens)
            return V(((k["screen"][0] - .5) * w, (k["screen"][1] - .5) * h, k["distance"]))
        v = q.inverted() @ (film.world_target(k["at"], f) - p)
        dist = max(.35, -v.z)
        return V((v.x / dist, v.y / dist, dist))
    for f in range(a, z + 2):
        i = max(0, min(len(ks) - 2, sum(fr(k["t"]) <= f for k in ks) - 1)) if len(ks) > 1 else 0
        j = min(i + 1, len(ks) - 1)
        f0, f1 = fr(ks[i]["t"]), fr(ks[j]["t"])
        t = smooth((f - f0) / (f1 - f0)) if f1 > f0 else 0.0
        c = seen(ks[i], f).lerp(seen(ks[j], f), t)
        if f0 < f < f1 and bool(ks[i]["screen"]) != bool(ks[j]["screen"]):
            c = inside(c, f)
        p, q, _, _ = d.world(f)
        bob = .012 * math.sin(f * math.tau / 34)
        out[f] = (p + q @ V((c.x * c.z, (c.y + bob) * c.z, -c.z)), size[i] + (size[j] - size[i]) * t, q)
    return a, z, out


def make_heart(film, e, n):
    rng, fps = random.Random(film.seed + n), float(film.fps)
    a, z, path = heart_path(film, e)
    film.paths[e["id"]] = path
    base = linear(e["colour"])
    tone = lambda k, w: tuple(min(1.0, c * k + w) for c in base)
    P = film.mats.plain
    mats = {"rim": P(f"heart_rim{n}", tone(.35, 0), .5, 1.3, tone(.45, 0)), "front": P(f"heart_front{n}", tone(.8, 0), .5, 1.6, base), "light": P(f"heart_light{n}", tone(1, .15), .5, 2.1, tone(1, .10))}
    cells = {(x, 7 - r) for r, row in enumerate(HEART) for x, ch in enumerate(row) if ch == "#"}
    root = empty(f"Heart {e['id']}", "Effects")
    fr = list(range(a, z + 2))
    cuts = {c - 1 for c in film.p.cuts}
    turn = [path[f][2] @ Quaternion((1, 0, 0), math.radians(-90)) @ Quaternion((0, 0, 1), math.radians(13 * math.sin(f * math.tau / 56))) for f in fr]
    for i in range(1, len(turn)):
        if turn[i].dot(turn[i - 1]) < 0:
            turn[i].negate()
    root.rotation_mode = "QUATERNION"
    write_vector(root, "location", fr, [path[f][0] for f in fr], held=cuts)
    write_vector(root, "rotation_quaternion", fr, turn, held=cuts, eps=1e-5)
    write_vector(root, "scale", fr, [[path[f][1] / 9] * 3 for f in fr], held=cuts)
    models, cubes = {}, []
    for x, y in sorted(cells):
        rim = any((x + i, y + j) not in cells for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        kind = "rim" if rim else "light" if (x, y) in ((2, 5), (2, 4), (1, 5), (3, 5)) else "front"
        if kind not in models:
            b = Builder(f"Heart {kind} {n}", film.mats)
            b.box((-.48, -1.25 if rim else -1.45, -.48), (.48, 1.2, .48), mats[kind])
            t = b.build("Effects")
            models[kind] = t.data
            bpy.data.objects.remove(t)
        ob = link(bpy.data.objects.new(f"Heart {e['id']} {x}{y}", models[kind]), "Effects")
        ob.parent, ob.visible_shadow = root, False
        home = V((x - 4, 0, y - 3.6))
        near, far = V((rng.uniform(-5, 5), rng.uniform(-4, 1), rng.uniform(-6, -1))), V((home.x * rng.uniform(.6, 1.6), rng.uniform(-3, 1), rng.uniform(3, 9)))
        g, s = max(2.0, e["gather"] * fps), max(2.0, e["scatter"] * fps)
        rows, late = [], 2.0 * rng.random()
        for f in fr:                                                       # it builds itself from loose cubes and ends as small lights
            t, u = smooth((f - a - late) / g), max(0.0, min(1.0, (f - (z - s) - late * .5) / (s * .9)))
            place = home + (near * (1 - t) if e["gather"] > 0 else V()) + (far * u * u if e["scatter"] > 0 else V())
            size = (.05 + .95 * t if e["gather"] > 0 else 1.0) * (1 - u if e["scatter"] > 0 else 1.0)
            rows.append((place, [max(.001, size)] * 3))
        write_vector(ob, "location", fr, [r[0] for r in rows], eps=1e-3)
        write_vector(ob, "scale", fr, [r[1] for r in rows], eps=1e-3)
        cubes.append(ob)
    out = [root, *cubes]
    if e["light"] > 0:
        lamp = light(f"Heart {e['id']} light", "Effects", "point", (0, 0, 0), e["light"], base, .1, shadow=False, reach=4)
        write_vector(lamp, "location", fr, [path[f][0] + path[f][2] @ V((0, 0, .15)) for f in fr], held=cuts)
        write_curve(lamp.data, "energy", 0, fr, [e["light"] * smooth((f - a) / 8) * smooth((z - f) / 8) for f in fr])
        out.append(lamp)
    show(out, [(a, min(z, film.frames))], film.frames)
    return []


def make_dissolve(film, e, n):
    """The actor turns into light, pixel by pixel from the feet up, with a glowing edge and a few embers."""
    who = film.figures[e["actor"]]
    a, z = film.frame(e["start"]), film.frame(e["end"])
    perf = film.actors[e["actor"]]
    ground = perf.body(a)[0].z + film.origin(perf.stage(a)).z
    colour, height = linear(e["colour"]), perf.height * 1.12
    for m in {s.material for o in who.meshes for s in o.material_slots if s.material}:
        g, p = Nodes(m.node_tree), principled(m)
        gone = g.N.new("ShaderNodeValue")
        gone.name = gone.label = "dissolve"
        write_curve(m.node_tree, gone.outputs[0].path_from_id("default_value"), 0, [1, a, z], [0, 0, 1], eps=0)
        geo = g.N.new("ShaderNodeNewGeometry")
        up = g.math("MULTIPLY", g.math("DIVIDE", g.math("SUBTRACT", g.split(geo.outputs["Position"])[2], ground), height), .55)
        white, uv = g.N.new("ShaderNodeTexWhiteNoise"), g.N.new("ShaderNodeTexCoord")
        g.L.new(g.vec("SNAP", uv.outputs["UV"], (1 / 64,) * 3), white.inputs["Vector"])
        left = g.math("SUBTRACT", g.math("ADD", up, g.math("MULTIPLY", white.outputs["Value"], .45)), g.math("SUBTRACT", g.math("MULTIPLY", gone.outputs[0], 1.12), .06))
        there = g.math("GREATER_THAN", left, 0.0)
        s = p.inputs["Alpha"]
        g.L.new(g.math("MULTIPLY", there, s.links[0].from_socket if s.links else s.default_value), s)
        edge = g.math("MULTIPLY", g.math("SUBTRACT", 1.0, g.math("DIVIDE", left, .09), clamp=True), g.math("GREATER_THAN", gone.outputs[0], .001))
        p.inputs["Emission Color"].default_value = (*colour, 1)
        g.L.new(g.math("MULTIPLY", edge, 3.2), p.inputs["Emission Strength"])
    if e["embers"]:
        at, st = perf.body(a)[0], film.stages[perf.stage(a)]
        model = pt.part(f"ember {n}", film.mats, film.mats.plain(f"ember_{e['colour']}", colour, .8, 7.0, colour))
        h = perf.height
        pt.stream(f"Embers {n}", st.where, st.origin, [at + V((0, 0, .3 * h)), at + V((.1, 0, .9 * h)), at + V((.7, .2, 1.9 * h))], (a, z), 1.3 * float(film.fps), e["embers"], model, .035, (.35, .25, .45), film.frames, film.seed + n)
    return []
