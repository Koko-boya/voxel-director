"""Sky, sun and moon, water, mist. The sky is a shader on the world itself: it has no position, so it stays exactly the same when a shot moves on to another stage."""
import math

import bpy
from mathutils import Vector

from .core import FACES, Builder, Nodes, light, linear, link, node_of, principled, write_curve

#        horizon     middle     zenith    strength  key light: colour, power, yaw, height; fill colour, power
MOODS = {
    "night": ("#343a80", "#20245e", "#0e0d30", 1.25, "#a9c2ff", 1.5, 150, 46, "#7f95e0", .42),
    "dusk": ("#e08a5c", "#6a4a86", "#1c1f52", .85, "#ffb27a", 1.1, -115, 16, "#7a83d8", .25),
    "dawn": ("#f2b98a", "#a98fb8", "#4a6aa8", .95, "#ffd0a0", 1.5, 110, 18, "#a9b8ee", .3),
    "day": ("#cfe6f5", "#8fc0ea", "#4c8fd6", 1.0, "#fff1d8", 3.4, -140, 52, "#cfe2ff", .5),
    "overcast": ("#b8c2cb", "#9aa6b2", "#7c8997", .95, "#e8eef5", 1.0, -150, 62, "#c6d2de", .4),
}


def sky_direction(yaw, pitch):
    y, p = math.radians(yaw), math.radians(pitch)
    return Vector((math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), math.sin(p)))


def build_sky(style):
    m = MOODS[style["mood"]]
    low, mid, high = linear(style["sky_low"] or m[0]), linear(m[1]), linear(style["sky_high"] or m[2])
    if style["sky_low"] or style["sky_high"]:
        mid = tuple((a + b) / 2 for a, b in zip(low, high))
    w = bpy.data.worlds.new("Sky")
    bpy.context.scene.world = w
    g = Nodes(w.node_tree)
    bg = node_of(w.node_tree, "BACKGROUND")
    where = g.N.new("ShaderNodeTexCoord").outputs["Generated"]
    d = g.vec("NORMALIZE", where)
    z = g.split(d)[2]
    ramp = g.N.new("ShaderNodeValToRGB")
    g.L.new(z, ramp.inputs[0])
    e = ramp.color_ramp.elements
    e[0].position, e[0].color, e[1].position, e[1].color = 0.0, (*low, 1), .6, (*high, 1)
    e.new(.2).color = (*mid, 1)
    colour = ramp.outputs[0]
    amount = style["stars"] * {"night": 1.0, "dusk": .35, "dawn": .1}.get(style["mood"], 0.0)
    if amount > 0:
        cell = g.vec("FLOOR", g.vec("SCALE", d, 210.0))                    # square stars: cells of a lattice cut by the sky sphere
        white = g.N.new("ShaderNodeTexWhiteNoise")
        g.L.new(cell, white.inputs["Vector"])
        chance, kind = white.outputs["Value"], white.outputs["Color"]
        lit = g.math("GREATER_THAN", chance, 1 - .0007 * amount)
        bright = g.math("MULTIPLY_ADD", g.math("POWER", g.split(kind)[0], 4.0), 5.0, .6)
        up = g.map(z, .02, .25, 0.0, 1.0)
        star = g.math("MULTIPLY", g.math("MULTIPLY", lit, bright), up)
        colour = g.vec("ADD", colour, g.vec("SCALE", g.vec("ADD", (.72, .82, 1.0), g.vec("SCALE", kind, .25)), star))
    moon = style["moon"]
    if moon is None and style["mood"] == "night":
        moon = {"yaw": 14.0, "elevation": 34.0, "size": 7.0}
    if moon and moon["size"] > 0:
        m_dir = sky_direction(moon["yaw"], moon["elevation"])
        right = m_dir.cross(Vector((0, 0, 1))).normalized()
        up = right.cross(m_dir)
        front = g.math("MAXIMUM", g.vec("DOT_PRODUCT", d, tuple(m_dir)), 1e-4)
        half = math.tan(math.radians(moon["size"] / 2))
        a, b = (g.math("DIVIDE", g.vec("DOT_PRODUCT", d, tuple(v)), front) for v in (right, up))
        inside = g.math("MULTIPLY", g.math("LESS_THAN", g.math("MAXIMUM", g.math("ABSOLUTE", a), g.math("ABSOLUTE", b)), half), g.math("GREATER_THAN", front, .5))
        spot = g.N.new("ShaderNodeTexWhiteNoise")
        g.L.new(g.vec("FLOOR", g.join(g.math("DIVIDE", a, half / 4), g.math("DIVIDE", b, half / 4), 3.0)), spot.inputs["Vector"])
        face = g.map(g.math("GREATER_THAN", spot.outputs["Value"], .76), 0.0, 1.0, 1.0, .74)
        halo = g.math("MULTIPLY", g.math("POWER", front, 90.0), .10)
        glow = g.math("ADD", g.math("MULTIPLY", g.math("MULTIPLY", inside, face), 2.6), halo)
        colour = g.vec("ADD", colour, g.vec("SCALE", (.86, .92, 1.0), glow))
    g.L.new(colour, bg.inputs["Color"])
    bg.inputs["Strength"].default_value = m[3]
    return w


def build_key_light(style):
    """One sun (or moon) for all stages, plus a soft light from the other side, so faces are never flat silhouettes."""
    m = MOODS[style["mood"]]
    for name, colour, power, yaw, height, soft in (("Key", m[4], m[5] * style["key_light"], m[6], m[7], 1.5), ("Fill", m[8], m[9] * style["fill_light"], m[6] + 150, 38, 40)):
        ob = light(name, "Lights", "sun", (0, 0, 60), power, linear(colour), size=soft, shadow=name == "Key")
        ob.rotation_euler = (-sky_direction(yaw, height)).to_track_quat("-Z", "Y").to_euler()


def water_material(name="Water", ripple=.02, cells=8.0, colour=(.30, .42, .62), frames=240):
    """A dark mirror whose reflection breaks into small square shards. The pattern belongs to the object's own space, so two stages can share the same water."""
    old = bpy.data.materials.get(name)
    if old:
        return old
    m = bpy.data.materials.new(name)
    g, p = Nodes(m.node_tree), principled(m)
    p.inputs["Base Color"].default_value, p.inputs["Metallic"].default_value, p.inputs["Roughness"].default_value = (*colour, 1), .92, .03
    place = g.N.new("ShaderNodeTexCoord").outputs["Object"]
    drift = g.N.new("ShaderNodeVectorMath")
    drift.operation = "ADD"
    fr = list(range(0, frames + 3, 2))                                     # one slow circle per film: the ripples close with the loop
    path = drift.inputs[1].path_from_id("default_value")
    turns = max(1, round(frames / 240))
    for i, fn in enumerate((math.cos, math.sin)):
        write_curve(m.node_tree, path, i, fr, [.9 * fn((f - 1) * math.tau * turns / frames) for f in fr])
    g.L.new(g.vec("SNAP", place, (1 / cells,) * 3), drift.inputs[0])
    noise = g.N.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 1.1, 2
    g.L.new(drift.outputs[0], noise.inputs["Vector"])
    lean = g.vec("MULTIPLY", g.vec("SUBTRACT", noise.outputs["Color"], (.5, .5, .5)), (ripple * 4, ripple * 4, 0))
    g.L.new(g.vec("NORMALIZE", g.vec("ADD", lean, (0, 0, 1))), p.inputs["Normal"])
    return m


def water(name, where, origin, z, lo, hi, mats, frames, ripple=.02, cells=None, probe=True):
    """A sheet of water from lo to hi (x, y) in stage space, or a blocky pool over `cells` of 0.25 m. The mirror probe also reflects what is outside the frame."""
    m = water_material(frames=frames, ripple=ripple)
    b = Builder(name, mats)
    if cells:
        for i, j in sorted(cells):
            b.face((i * .25, j * .25, -.01), ((i + 1) * .25, (j + 1) * .25, 0), FACES[4], m)
        xs, ys = [i * .25 for i, _ in cells], [j * .25 for _, j in cells]
        lo, hi = (min(xs), min(ys)), (max(xs) + .25, max(ys) + .25)
    else:
        b.face((*lo, -.1), (*hi, 0), FACES[4], m)
    ob = b.build(where, Vector(origin) + Vector((0, 0, z)))
    ob.hide_probe_plane, ob.visible_shadow = True, False                   # otherwise the water blocks its own mirror
    if probe:
        d = bpy.data.lightprobes.new(name + " mirror", "PLANE")
        pr = link(bpy.data.objects.new(name + " mirror", d), where)
        half = [min(70.0, (hi[i] - lo[i]) / 2 + .2) for i in (0, 1)]
        mid = [(lo[i] + hi[i]) / 2 if hi[i] - lo[i] < 140 else 0.0 for i in (0, 1)]
        pr.location, pr.scale = Vector(origin) + Vector((*mid, z)), (*half, 1)
    return ob


def pool_cells(x, y, rx, ry, rng):
    """A stepped blob of 0.25 m cells round (x, y)."""
    out = set()
    for i in range(int((x - rx) / .25) - 1, int((x + rx) / .25) + 2):
        for j in range(int((y - ry) / .25) - 1, int((y + ry) / .25) + 2):
            d = (((i + .5) * .25 - x) / rx) ** 2 + (((j + .5) * .25 - y) / ry) ** 2
            if d < .82 or (d < 1.05 and rng.random() < .5):
                out.add((i, j))
    return out


def mist(name, where, origin, lo, hi, mats, density=.02, colour=(.55, .68, 1.0)):
    """A low volume that thins out with height. It costs render time; keep it off for quick previews."""
    m = bpy.data.materials.new(name)
    g = Nodes(m.node_tree)
    g.N.remove(principled(m))
    vol = g.N.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value, vol.inputs["Anisotropy"].default_value = (*colour, 1), .35
    place = g.N.new("ShaderNodeTexCoord").outputs["Object"]
    noise = g.N.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = .16, 2
    g.L.new(place, noise.inputs["Vector"])
    thin = g.map(g.split(place)[2], lo[2], lo[2] + (hi[2] - lo[2]) * .6, 1.0, .08)
    g.L.new(g.math("MULTIPLY", g.math("MULTIPLY", thin, g.map(noise.outputs[0], .35, .65, .35, 1.5)), density), vol.inputs["Density"])
    g.L.new(vol.outputs[0], node_of(m.node_tree, "OUTPUT_MATERIAL").inputs["Volume"])
    ob = Builder(name, mats).box(lo, hi, m).build(where, origin)
    ob.display_type, ob.visible_shadow = "WIRE", False
    return ob
