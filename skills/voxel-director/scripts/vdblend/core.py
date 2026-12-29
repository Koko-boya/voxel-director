"""Shared Blender helpers: collections, block materials, the voxel mesh builder, animation keys and visibility."""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector

from vdlib import textures

STAGE_GAP = 1200.0


# ---------------------------------------------------------------- scene
def fresh_scene():
    """An empty file in memory. Only ever used in the background process that this toolkit started itself."""
    for kind in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights, bpy.data.collections, bpy.data.worlds):
        for item in list(kind):
            kind.remove(item)
    sc = bpy.context.scene
    sc.name = "Film"
    sc.timeline_markers.clear()
    return sc


def collection(name, parent=None):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def link(ob, where):
    collection(where).objects.link(ob)
    return ob


def empty(name, where, loc=(0, 0, 0)):
    ob = link(bpy.data.objects.new(name, None), where)
    ob.empty_display_size, ob.location = .2, loc
    return ob


def linear(colour):
    """"#rrggbb" to the linear values that shaders use."""
    out = []
    for i in (1, 3, 5):
        c = int(colour[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4)
    return tuple(out)


# ---------------------------------------------------------------- shader nodes (always looked up by type; names change with the language)
def node_of(tree, kind):
    return next(n for n in tree.nodes if n.type == kind)


def principled(mat):
    return node_of(mat.node_tree, "BSDF_PRINCIPLED")


def factor(node):
    """The single-value output of an Attribute node; it was renamed between Blender versions."""
    return next(o for o in node.outputs if o.name in ("Fac", "Factor"))


class Nodes:
    """Short notation for shader and geometry sums."""

    def __init__(self, tree):
        self.t, self.N, self.L = tree, tree.nodes, tree.links

    def put(self, value, socket):
        if hasattr(value, "links"):
            self.L.new(value, socket)
        else:
            socket.default_value = value

    def math(self, how, *args, clamp=False):
        n = self.N.new("ShaderNodeMath")
        n.operation, n.use_clamp = how, clamp
        for a, s in zip(args, n.inputs):
            self.put(a, s)
        return n.outputs[0]

    def vec(self, how, *args):
        n = self.N.new("ShaderNodeVectorMath")
        n.operation = how
        for i, a in enumerate(args):
            self.put(a, n.inputs["Scale"] if how == "SCALE" and i == 1 else n.inputs[i])
        return n.outputs["Value"] if how in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else n.outputs[0]

    def map(self, value, a, b, c, d):
        n = self.N.new("ShaderNodeMapRange")
        for s, v in zip(n.inputs, (value, a, b, c, d)):
            self.put(v, s)
        return n.outputs[0]

    def split(self, vector):
        n = self.N.new("ShaderNodeSeparateXYZ")
        self.put(vector, n.inputs[0])
        return n.outputs

    def join(self, x, y, z):
        n = self.N.new("ShaderNodeCombineXYZ")
        for s, v in zip(n.inputs, (x, y, z)):
            self.put(v, s)
        return n.outputs[0]

    def attribute(self, name, kind="OBJECT"):
        n = self.N.new("ShaderNodeAttribute")
        n.attribute_type, n.attribute_name = kind, name
        return n


# ---------------------------------------------------------------- materials
class Materials:
    """Block materials by name. A project's own 16 x 16 textures replace the built-in ones."""

    def __init__(self, own=None):
        self.own, self.made = own or {}, {}

    def block(self, name, wet=0.0):
        key = (name, round(wet, 2))
        if key in self.made:
            return self.made[key]
        m = bpy.data.materials.new(f"VD_{name}" + (f"_wet{int(wet * 100)}" if wet else ""))
        g, p = Nodes(m.node_tree), principled(m)
        tex = g.N.new("ShaderNodeTexImage")
        tex.image, tex.interpolation = self.image(name), "Closest"
        if self.repeats(name):
            geo = g.N.new("ShaderNodeNewGeometry")                         # every block a little lighter or darker, so large areas don't look tiled
            cell = g.vec("FLOOR", g.vec("ADD", geo.outputs["Position"], (.5, .5, .002)))
            white = g.N.new("ShaderNodeTexWhiteNoise")
            g.L.new(cell, white.inputs["Vector"])
            tone = g.map(next(o for o in white.outputs if o.type == "VALUE"), 0.0, 1.0, .86, 1.10)
            g.L.new(g.vec("SCALE", tex.outputs["Color"], tone), p.inputs["Base Color"])
        else:
            g.L.new(tex.outputs["Color"], p.inputs["Base Color"])
        p.inputs["Roughness"].default_value, p.inputs["Specular IOR Level"].default_value = .88, .2
        if wet:
            self.soak(g, p, wet)
        self.made[key] = m
        return m

    @staticmethod
    def repeats(name):
        return name not in ("log", "log_end")

    def image(self, name):
        im = bpy.data.images.get(f"VD_{name}.png")
        if im:
            return im
        if name in self.own:
            im = bpy.data.images.load(str(self.own[name]))
            im.name = f"VD_{name}.png"
        else:
            pic = textures.paint(name)
            im = picture_image(f"VD_{name}.png", pic)
        im.pack()
        return im

    @staticmethod
    def soak(g, p, amount):
        """Rain-soaked look: patches of low roughness that keep the pixel grid."""
        geo, noise = g.N.new("ShaderNodeNewGeometry"), g.N.new("ShaderNodeTexNoise")
        g.L.new(g.vec("SNAP", g.vec("ADD", geo.outputs["Position"], (1 / 32,) * 3), (1 / 16,) * 3), noise.inputs["Vector"])
        noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 1.3, 3
        g.L.new(g.map(noise.outputs[0], .62 - amount * .3, .74 - amount * .3, .82, .14), p.inputs["Roughness"])
        p.inputs["Specular IOR Level"].default_value = .55

    def plain(self, name, colour, rough=.85, glow=0.0, glow_colour=None, spec=.3):
        """One flat colour (linear RGB), optionally shining."""
        key = ("plain", name)
        if key not in self.made:
            m = self.made[key] = bpy.data.materials.new(f"VD_{name}")
            p = principled(m)
            p.inputs["Base Color"].default_value = (*colour, 1)
            p.inputs["Roughness"].default_value, p.inputs["Specular IOR Level"].default_value = rough, spec
            if glow:
                p.inputs["Emission Color"].default_value = (*(glow_colour or colour), 1)
                p.inputs["Emission Strength"].default_value = glow
        return self.made[key]


def picture_image(name, pic):
    """A Blender image from a host-side picture (rows run upwards in Blender)."""
    im = bpy.data.images.new(name, pic.w, pic.h, alpha=True)
    a = np.frombuffer(bytes(pic.data), np.uint8).reshape(pic.h, pic.w, 4)[::-1].astype(np.float32) / 255
    im.pixels.foreach_set(a.ravel())
    im.update()
    return im


# ---------------------------------------------------------------- voxel geometry
FACES = [((1, 0, 0), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)), (1, 2)), ((-1, 0, 0), ((0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)), (1, 2)),
         ((0, 1, 0), ((1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)), (0, 2)), ((0, -1, 0), ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)), (0, 2)),
         ((0, 0, 1), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)), (0, 1)), ((0, 0, -1), ((0, 1, 0), (1, 1, 0), (1, 0, 0), (0, 0, 0)), (0, 1))]


class Builder:
    """Collects boxes and voxels, then writes them as one mesh. One metre is one block; textures keep 16 pixels per metre."""

    def __init__(self, name, mats, wet=0.0):
        self.name, self.lib, self.wet = name, mats, wet
        self.v, self.f, self.uv, self.mi, self.mats = [], [], [], [], []

    def material(self, m):
        m = self.lib.block(m, self.wet) if isinstance(m, str) else m
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def face(self, lo, hi, face, mat, turn=False):
        _, corners, (u, w) = face
        n = len(self.v)
        for c in corners:
            p = [hi[a] if c[a] else lo[a] for a in range(3)]
            self.v.append(p)
            uv = (p[u] + .5, p[w] + (.5 if w == 1 else 0))
            self.uv.append(uv[::-1] if turn else uv)
        self.f.append((n, n + 1, n + 2, n + 3))
        self.mi.append(self.material(mat))

    def box(self, lo, hi, mat, top=None, along=None, skip=()):
        """Corners in metres. top = material of the end faces; along = 0 or 1 for a log that lies on its side."""
        for face in FACES:
            if face[0] in skip:
                continue
            axis = [abs(a) for a in face[0]].index(1)
            end = top is not None and axis == (2 if along is None else along)
            self.face(lo, hi, face, top if end else mat, turn=along in (0, 1) and not end and face[2][0] == along)
        return self

    def voxels(self, cells, size=1.0, origin=(0, 0, 0)):
        """{(i, j, k): material or (side, top)}; cell (0, 0, 0) is centred on the origin and stands on it. Hidden faces are left out."""
        for (i, j, k), mat in cells.items():
            lo = [origin[0] + (i - .5) * size, origin[1] + (j - .5) * size, origin[2] + k * size]
            hi = [c + size for c in lo]
            for face in FACES:
                n = face[0]
                if (i + n[0], j + n[1], k + n[2]) not in cells:
                    self.face(lo, hi, face, (mat[1] if n[2] else mat[0]) if isinstance(mat, tuple) else mat)
        return self

    def terrain(self, xs, ys, height, top="turf", side="turf_side", under="earth", size=1.0, bottom=-6.0):
        """A block landscape: height(x, y) -> top in metres or None for a hole. Only faces that can be seen are made."""
        H = {(i, j): height(i * size, j * size) for i in range(*xs) for j in range(*ys)}
        for (i, j), z in H.items():
            if z is None:
                continue
            lo, hi = (i - .5) * size, (i + .5) * size
            yo, yi = (j - .5) * size, (j + .5) * size
            self.face((lo, yo, z - size), (hi, yi, z), FACES[4], top)
            for n, (dx, dy) in enumerate(((1, 0), (-1, 0), (0, 1), (0, -1))):
                other = H.get((i + dx, j + dy), bottom)
                other = z - size if other is None else other
                k = z
                while k > other + 1e-6:
                    low = max(k - size, other)
                    self.face((lo, yo, low), (hi, yi, k), FACES[n], side if k == z else under)
                    k = low
        return self

    def build(self, where, loc=(0, 0, 0), smooth=False):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(self.v, [], self.f)
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", [c for uv in self.uv for c in uv])
        for m in self.mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", self.mi)
        weld(me)
        ob = link(bpy.data.objects.new(self.name, me), where)
        ob.location = loc
        return ob


def weld(me, dist=1e-5):
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    bm.to_mesh(me)
    bm.free()
    me.update()


def light(name, where, kind, loc, power, colour, size=.1, target=None, shadow=True, reach=None):
    """Lamps never add their own round highlight to wet blocks; the mirror shows the real lantern instead."""
    d = bpy.data.lights.new(name, kind.upper())
    d.energy, d.color, d.use_shadow, d.specular_factor = power, colour, shadow, 0.0
    if kind == "sun":
        d.angle = math.radians(size)
    elif kind == "area":
        d.size = size
    else:
        d.shadow_soft_size = size
    if reach:
        d.use_custom_distance, d.cutoff_distance = True, reach
    ob = link(bpy.data.objects.new(name, d), where)
    ob.location = loc
    if target is not None:
        ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ob


# ---------------------------------------------------------------- animation
def bag_of(owner, make=False):
    """The channel bag that holds an owner's curves (layered actions)."""
    ad = owner.animation_data or (owner.animation_data_create() if make else None)
    if not ad:
        return None
    if not ad.action:
        if not make:
            return None
        ad.action = bpy.data.actions.new(f"{owner.name}_motion")
        ad.action_slot = ad.action.slots.new(owner.id_type, owner.name)
    from bpy_extras import anim_utils
    if make:
        return anim_utils.action_ensure_channelbag_for_slot(ad.action, ad.action_slot)
    return anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)


def curves(owner):
    b = bag_of(owner)
    return list(b.fcurves) if b else []


def write_curve(owner, path, index, frames, values, mode="LINEAR", held=(), eps=2e-5):
    """One channel in one go. Keys that a straight line already gives are left out. held: frames whose value stays until the next key."""
    bag = bag_of(owner, True)
    v = np.asarray(values, float)
    hold = np.array([f in held for f in frames]) if held else np.zeros(len(v), bool)
    keep = [0]
    if mode == "LINEAR":
        for i in range(1, len(v) - 1):
            a = keep[-1]
            fr = np.asarray(frames[a:i + 2], float)
            line = v[a] + (v[i + 1] - v[a]) * (fr - fr[0]) / (fr[-1] - fr[0])
            if hold[i] or hold[i - 1] or i - a >= 12 or np.abs(v[a:i + 2] - line).max() > eps:
                keep.append(i)
    else:
        keep += [i for i in range(1, len(v) - 1) if v[i] != v[i - 1]]
    if len(v) > 1:
        keep.append(len(v) - 1)
    fc = bag.fcurves.find(path, index=index) or bag.fcurves.new(path, index=index)
    fc.keyframe_points.clear()
    fc.keyframe_points.add(len(keep))
    co = np.empty(2 * len(keep), np.float32)
    co[0::2], co[1::2] = [frames[i] for i in keep], v[keep]
    fc.keyframe_points.foreach_set("co", co)
    code = {"CONSTANT": 0, "LINEAR": 1, "BEZIER": 2}
    fc.keyframe_points.foreach_set("interpolation", np.array([0 if hold[i] else code[mode] for i in keep], np.int32))
    fc.update()
    return len(keep)


def write_vector(owner, path, frames, rows, mode="LINEAR", held=(), eps=2e-5):
    rows = np.asarray(rows, float)
    for i in range(rows.shape[1]):
        write_curve(owner, path, i, frames, rows[:, i], mode, held, eps)


def key(owner, path, pairs, mode="LINEAR", index=-1):
    """A few named moments: [(frame, value)]."""
    pairs = sorted(dict(pairs).items())
    write_curve(owner, path, 0 if index < 0 else index, [f for f, _ in pairs], [v for _, v in pairs], mode)
    fc = bag_of(owner).fcurves.find(path, index=0 if index < 0 else index)
    if mode == "LINEAR" and len(fc.keyframe_points) < len(pairs):          # keep every moment that was asked for
        fc.keyframe_points.clear()
        fc.keyframe_points.add(len(pairs))
        fc.keyframe_points.foreach_set("co", [c for f, v in pairs for c in (f, v)])
        fc.keyframe_points.foreach_set("interpolation", [1] * len(pairs))
        fc.update()


def show(objects, spans, last):
    """Visible only inside the given (first, last) spans. A span that reaches the end also covers the loop frame."""
    marks = {0: 1.0}
    for a, z in sorted(spans):
        marks[a] = 0.0
        marks[(z if z < last else last + 2) + 1] = 1.0
    if any(a <= 1 for a, _ in spans):
        marks[0] = 0.0
    fr = sorted(marks)
    for o in objects:
        for path in ("hide_render", "hide_viewport"):
            write_curve(o, path, 0, fr, [marks[f] for f in fr], "CONSTANT")
        o.hide_render = o.hide_viewport = bool(marks[max(f for f in fr if f <= 1)])


def out_of_mirror(objects, spans=None, last=0):
    """Keep things out of the water's reflection, always or only inside (first, last) spans."""
    for o in objects:
        if spans is None:
            o.hide_probe_plane = True
            continue
        marks = {0: 0.0}
        for a, z in sorted(spans):
            marks[a], marks[z + 1] = 1.0, 0.0
        fr = sorted(marks)
        write_curve(o, "hide_probe_plane", 0, fr, [marks[f] for f in fr], "CONSTANT")


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def envelope(f, a, z, blend):
    """0 to 1 to 0 around a span; it is full between a + blend and z - blend."""
    blend = max(1e-6, min(blend, (z - a) / 2))
    return smooth((f - a) / blend) * smooth((z - f) / blend)


def direction(yaw):
    """(own left, own forward) of somebody turned by yaw degrees; 0 faces -y, 90 faces +x."""
    a = math.radians(yaw)
    return Vector((math.cos(a), math.sin(a), 0)), Vector((math.sin(a), -math.cos(a), 0))


def heading(v):
    return math.degrees(math.atan2(v[0], -v[1]))


def turn_between(a, b):
    """Shortest signed way from yaw a to yaw b."""
    return (b - a + 180) % 360 - 180
