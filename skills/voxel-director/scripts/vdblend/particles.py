"""Petals, fireflies, sparks, rain and ripples as instanced points. All of them are plain functions of the frame number: no simulation, no cache, and drifting fields close exactly with a loop.

Two rules keep motion blur clean: a particle that jumps to another place has size 0 while it jumps, and the start position is read from a stored attribute, because the Position
field already changes once a point has moved."""
import math
import random

import bpy
from mathutils import Vector

from .core import Builder, Nodes, collection, link, write_curve


def part(name, mats, mat, size=(1, 1, 1)):
    """A small hidden model that only the particle fields show."""
    ob = bpy.data.objects.get(f"Part {name}")
    if ob:
        return ob
    c = bpy.data.collections.get("Parts") or bpy.data.collections.new("Parts")
    b = Builder(f"Part {name}", mats)
    b.box([-s / 2 for s in size], [s / 2 for s in size], mat)
    ob = b.build("Effects")
    collection("Effects").objects.unlink(ob)
    c.objects.link(ob)
    return ob


class Field:
    """A mesh of points with named attributes and an empty node tree to fill."""

    def __init__(self, name, count, where):
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0, 0, 0)] * count, [], [])
        self.me, self.ob = me, link(bpy.data.objects.new(name, me), where)
        self.tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
        self.tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        self.tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self.g = Nodes(self.tree)
        self.ob.visible_shadow = False

    def store(self, name, values):
        if hasattr(values[0], "__len__"):
            self.me.attributes.new(name, "FLOAT_VECTOR", "POINT").data.foreach_set("vector", [c for v in values for c in v])
        else:
            self.me.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", values)

    def read(self, name, vector=False):
        n = self.g.N.new("GeometryNodeInputNamedAttribute")
        n.data_type, n.inputs[0].default_value = "FLOAT_VECTOR" if vector else "FLOAT", name
        return n.outputs[0]

    @property
    def frame(self):
        return self.g.N.new("GeometryNodeInputSceneTime").outputs["Frame"]

    def value(self, name, keys):
        n = self.g.N.new("ShaderNodeValue")
        n.name = n.label = name
        fr = sorted(keys)
        write_curve(self.tree, n.outputs[0].path_from_id("default_value"), 0, fr, [keys[f] for f in fr], eps=0)
        return n.outputs[0]

    def finish(self, position, model, scale, rotation=None):
        g = self.g
        gin, gout, pts, move, inst, info = (g.N.new(k) for k in ("NodeGroupInput", "NodeGroupOutput", "GeometryNodeMeshToPoints", "GeometryNodeSetPosition", "GeometryNodeInstanceOnPoints", "GeometryNodeObjectInfo"))
        info.inputs["Object"].default_value = model
        g.L.new(gin.outputs[0], pts.inputs[0])
        g.L.new(pts.outputs[0], move.inputs["Geometry"])
        g.L.new(position, move.inputs["Position"])
        g.L.new(move.outputs[0], inst.inputs["Points"])
        g.L.new(info.outputs["Geometry"], inst.inputs["Instance"])
        g.put(scale, inst.inputs["Scale"])
        if rotation is not None:
            g.put(rotation, inst.inputs["Rotation"])
        g.L.new(inst.outputs[0], gout.inputs[0])
        self.ob.modifiers.new("Particles", "NODES").node_group = self.tree
        return self.ob


def _spread(rng, lo, hi, count):
    return [[rng.uniform(lo[a], hi[a]) for a in range(3)] for _ in range(count)]


def drift(name, where, origin, lo, hi, count, model, size, laps, sway, frames, seed, spin=2):
    """Particles that travel whole box lengths and sway in whole turns during the film, so frame N + 1 equals frame 1."""
    rng, F = random.Random(seed), Field(name, count, where)
    F.ob.location = origin
    F.store("home", _spread(rng, lo, hi, count))
    F.store("phase", [[rng.uniform(0, math.tau) for _ in range(3)] for _ in range(count)])
    F.store("size", [size * rng.uniform(.7, 1.3) for _ in range(count)])
    g, per = F.g, max(1, round(frames / 120))
    t = g.math("DIVIDE", g.math("SUBTRACT", F.frame, 1.0), float(frames))
    phase = F.read("phase", True)
    travel = g.vec("SCALE", [round(laps[a]) * (hi[a] - lo[a]) for a in range(3)], t)
    wave = g.vec("SINE", g.vec("ADD", g.vec("SCALE", [math.tau * k * per for k in (2, 1, 3)], t), phase))
    pos = g.vec("WRAP", g.vec("ADD", g.vec("ADD", F.read("home", True), travel), g.vec("SCALE", wave, float(sway))), tuple(hi), tuple(lo))
    scale = F.read("size")
    for a, c in enumerate(g.split(pos)):                                   # nothing is visible at the walls, where a particle changes sides
        if laps[a] or sway:
            edge = max(.08, .04 * (hi[a] - lo[a]))
            for sign, wall in ((1, lo[a]), (-1, hi[a])):
                scale = g.math("MULTIPLY", scale, g.math("MULTIPLY_ADD", c, sign / edge, -sign * wall / edge - .3, clamp=True))
    turn = g.vec("ADD", phase, g.vec("SCALE", [math.tau * round(spin * k * per / 2) for k in (3, 2, 4)], t))
    return F.finish(pos, model, scale, turn)


def stream(name, where, origin, path, births, life, count, model, size, spread, frames, seed, sway=.05):
    """Particles carried along a bend of three points, each born at its own frame. Nothing exists outside births + life."""
    rng, F = random.Random(seed), Field(name, count, where)
    F.ob.location = origin
    F.store("birth", [rng.uniform(*births) for _ in range(count)])
    F.store("life", [life * rng.uniform(.8, 1.2) for _ in range(count)])
    F.store("size", [size * rng.uniform(.6, 1.3) for _ in range(count)])
    F.store("aside", [[max(-1, min(1, rng.gauss(0, .45))) * s for s in spread] for _ in range(count)])
    F.store("turn", [[rng.uniform(0, math.tau) for _ in range(3)] for _ in range(count)])
    g = F.g
    t = g.math("DIVIDE", g.math("SUBTRACT", F.frame, F.read("birth")), F.read("life"))
    turn = F.read("turn", True)
    back = g.math("SUBTRACT", 1.0, t)
    mix = lambda a, b: g.vec("ADD", g.vec("SCALE", a, back), g.vec("SCALE", b, t))
    a, b, c = (tuple(q) for q in path)
    pos = mix(mix(a, b), mix(b, c))
    pos = g.vec("ADD", pos, g.vec("SCALE", F.read("aside", True), g.math("POWER", g.math("MAXIMUM", t, 0.0), .8)))
    pos = g.vec("ADD", pos, g.vec("SCALE", g.vec("SINE", g.vec("ADD", turn, g.vec("SCALE", (7.0, 5.0, 6.0), t))), float(sway)))
    alive = g.math("MULTIPLY", g.math("MULTIPLY", t, 8.0, clamp=True), g.math("MULTIPLY", back, 5.0, clamp=True))
    return F.finish(pos, model, g.math("MULTIPLY", F.read("size"), alive), g.vec("ADD", turn, g.vec("SCALE", turn, t)))


def rain(name, where, origin, lo, hi, count, model, speed, slant, fps, frames, seed, ground):
    """Voxel rain that falls whole box heights during the film. ground = the height where drops end."""
    rng, F = random.Random(seed), Field(name, count, where)
    F.ob.location = origin
    lo = Vector((lo[0], lo[1], ground))
    F.store("home", _spread(rng, lo, hi, count))
    F.store("size", [rng.uniform(.7, 1.3) for _ in range(count)])
    g, tall = F.g, hi[2] - lo[2]
    laps = max(1, round(speed * frames / fps / tall))
    fallen = g.math("MULTIPLY", g.math("SUBTRACT", F.frame, 1.0), laps * tall / frames)
    x, y, z = g.split(F.read("home", True))
    z = g.math("WRAP", g.math("SUBTRACT", z, fallen), hi[2], lo[2])
    pos = g.join(g.math("ADD", x, g.math("MULTIPLY", g.math("SUBTRACT", z, lo[2]), slant)), y, z)
    edge = laps * tall / frames * .6 + .1                                  # farther than any drop falls while the shutter is open
    gate = g.math("MULTIPLY", g.math("MULTIPLY", g.math("SUBTRACT", z, lo[2] + edge), 6.0, clamp=True), g.math("MULTIPLY", g.math("SUBTRACT", hi[2] - edge, z), 6.0, clamp=True))
    s = g.math("MULTIPLY", F.read("size"), gate)
    return F.finish(pos, model, g.join(g.math("MULTIPLY", s, .012), g.math("MULTIPLY", s, .012), g.math("MULTIPLY", s, .34)), (0.0, math.atan(slant), 0.0))


def ring_part(mats, colour=(.45, .68, 1.0)):
    ob = bpy.data.objects.get("Part ring")
    if ob:
        return ob
    c = bpy.data.collections.get("Parts") or bpy.data.collections.new("Parts")
    b, w, m = Builder("Part ring", mats), .07, mats.plain("ripple", (.42, .58, .85), .3, .35, colour)
    for lo, hi in (((-.5, -.5), (.5, -.5 + w)), ((-.5, .5 - w), (.5, .5)), ((-.5, -.5 + w), (-.5 + w, .5 - w)), ((.5 - w, -.5 + w), (.5, .5 - w))):
        b.box((*lo, 0), (*hi, .02), m, skip=[(0, 0, -1)])
    ob = b.build("Effects")
    collection("Effects").objects.unlink(ob)
    c.objects.link(ob)
    return ob


def splashes(name, where, origin, lo, hi, z, count, model, period, frames, seed, size=(.05, .32)):
    """Square rings that keep opening at new places on a wet floor. A ring changes its place only between frames and at size 0."""
    rng, F = random.Random(seed), Field(name, count, where)
    F.ob.location = origin
    F.store("phase", [rng.random() for _ in range(count)])
    F.store("number", [float(i) for i in range(count)])
    g = F.g
    cycles = max(1, round(frames / period))
    t = g.math("ADD", g.math("DIVIDE", g.math("MULTIPLY", g.math("FLOOR", g.math("ADD", g.math("SUBTRACT", F.frame, 1.0), .001)), float(cycles)), float(frames)), F.read("phase"))
    age, turn = g.math("FRACT", t), g.math("FLOORED_MODULO", g.math("FLOOR", t), float(cycles))
    white = g.N.new("ShaderNodeTexWhiteNoise")
    g.L.new(g.join(F.read("number"), turn, float(seed)), white.inputs["Vector"])
    x, y, _ = g.split(white.outputs["Color"])
    pos = g.join(g.math("MULTIPLY_ADD", x, hi[0] - lo[0], lo[0]), g.math("MULTIPLY_ADD", y, hi[1] - lo[1], lo[1]), z)
    grow = g.math("MULTIPLY", g.math("MULTIPLY_ADD", g.math("POWER", age, .6), size[1] - size[0], size[0]), g.math("LESS_THAN", age, .82))
    return F.finish(pos, model, g.join(grow, grow, g.math("MULTIPLY", g.math("SUBTRACT", 1.0, age), g.math("LESS_THAN", age, .82))))
