"""The built-in block character: an original figure on the classic 64 x 64 skin layout, with its own small skeleton. A creator's skin fits it as well.

Each limb is one closed box with a ring of points at the joint. The ring has its own bone, which the solver turns by half the bend and stretches, so elbows and knees stay solid."""
from pathlib import Path

import bpy

from vdlib import skins

from .core import FACES, Nodes, linear, link, node_of, picture_image
from .skeleton import Figure, Map

BONES = {"root": ((0, 0, 0), (0, 0, .2), None), "pelvis": ((0, 0, .75), (0, 0, .95), "root"), "waist": ((0, 0, 1.125), (0, 0, 1.25), "pelvis"), "chest": ((0, 0, 1.125), (0, 0, 1.4), "pelvis"),
         "head": ((0, 0, 1.5), (0, 0, 1.9), "chest")}
HEAD_UV = "FaceTile"


def skin_material(name, image, clear=True):
    m = bpy.data.materials.new(name)
    g = Nodes(m.node_tree)
    p, tex = node_of(m.node_tree, "BSDF_PRINCIPLED"), g.N.new("ShaderNodeTexImage")
    tex.image, tex.interpolation, tex.extension = image, "Closest", "EXTEND"
    g.L.new(tex.outputs["Color"], p.inputs["Base Color"])
    if clear:
        g.L.new(g.math("GREATER_THAN", tex.outputs["Alpha"], .5), p.inputs["Alpha"])
    p.inputs["Roughness"].default_value, p.inputs["Specular IOR Level"].default_value = .85, .15
    return m


def face_material(name, atlas, count):
    """The front of the head shows one tile of the expression atlas; the object property "expr" picks it, in whole steps."""
    m = skin_material(name, atlas, False)
    g = Nodes(m.node_tree)
    tex, uv, at = node_of(m.node_tree, "TEX_IMAGE"), g.N.new("ShaderNodeUVMap"), g.attribute("expr")
    uv.uv_map = HEAD_UV
    u, v, _ = g.split(uv.outputs[0])
    tile = g.math("ROUND", next(o for o in at.outputs if o.name in ("Fac", "Factor")), 0.0)
    x = g.math("DIVIDE", g.math("ADD", g.math("MULTIPLY_ADD", u, 8.0, float(skins.PAD)), g.math("MULTIPLY", tile, float(skins.CELL))), float(skins.CELL * count))
    y = g.math("DIVIDE", g.math("MULTIPLY_ADD", v, 8.0, float(skins.PAD)), float(skins.CELL))
    g.L.new(g.join(x, y, 0.0), tex.inputs[0])
    return m


class Body:
    """Collects weighted boxes with skin coordinates."""

    def __init__(self, slim):
        self.slim, self.v, self.f, self.uv, self.mi, self.w = slim, [], [], [], [], []

    def quad(self, pts, uv, mat, groups):
        n = len(self.v)
        self.v += pts
        self.w += groups
        self.f.append((n, n + 1, n + 2, n + 3))
        self.uv.append(uv)
        self.mi.append(mat)

    def part(self, name, cx, levels, grow=0.0, front=0):
        """levels = [(height, skin row from the top of the part, bone)] from the top down."""
        px = 1 / 16
        w, h, d = skins.LAYOUT[name][2:5]
        w = 3 if self.slim and name.startswith("arm") else w
        x0, x1, y0, y1 = cx - w * px / 2 - grow, cx + w * px / 2 + grow, -d * px / 2 - grow, d * px / 2 + grow
        box = skins.box_uv(name, self.slim)
        U = lambda x, y: (x / 64, 1 - y / 64)
        z = [lv[0] + (grow if i == 0 else -grow if i == len(levels) - 1 else 0) for i, lv in enumerate(levels)]
        for side, (ax, ay), (bx, by) in (("front", (x0, y0), (x1, y0)), ("back", (x1, y1), (x0, y1)), ("right", (x0, y1), (x0, y0)), ("left", (x1, y0), (x1, y1))):
            u, v, uw, _ = box[side]
            for i in range(len(levels) - 1):
                (_, r0, g0), (_, r1, g1) = levels[i], levels[i + 1]
                self.quad([(ax, ay, z[i + 1]), (bx, by, z[i + 1]), (bx, by, z[i]), (ax, ay, z[i])], [U(u, v + r1), U(u + uw, v + r1), U(u + uw, v + r0), U(u, v + r0)], front if side == "front" else 0, [g1, g1, g0, g0])
        u, v, uw, uh = box["top"]
        t = levels[0][2]
        self.quad([(x0, y0, z[0]), (x1, y0, z[0]), (x1, y1, z[0]), (x0, y1, z[0])], [U(u, v + uh), U(u + uw, v + uh), U(u + uw, v), U(u, v)], 0, [t] * 4)
        u, v, uw, uh = box["bottom"]
        t = levels[-1][2]
        self.quad([(x0, y0, z[-1]), (x0, y1, z[-1]), (x1, y1, z[-1]), (x1, y0, z[-1])], [U(u, v), U(u, v + uh), U(u + uw, v + uh), U(u + uw, v)], 0, [t] * 4)

    def block(self, lo, hi, mat, bone):
        for _, corners, _ in FACES:
            self.quad([tuple(hi[a] if c[a] else lo[a] for a in range(3)) for c in corners], [(0, 0)] * 4, mat, [bone] * 4)


def head_cube(name, mat, face, neck_z=1.5, size=.5):
    """A plain head whose front takes the expression atlas; also used to replace a rig's cut-open face shell."""
    b = Body(False)
    b.part("head", 0, [(neck_z + size, 0, "head"), (neck_z, 8, "head")], front=1)
    me = mesh_of(b, name, [mat, face])
    return me


def mesh_of(b, name, mats):
    me = bpy.data.meshes.new(name)
    me.from_pydata(b.v, [], b.f)
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", [c for q in b.uv for p in q for c in p])
    me.uv_layers.new(name=HEAD_UV).data.foreach_set("uv", [c for _ in b.f for p in ((0, 0), (1, 0), (1, 1), (0, 1)) for c in p])
    me.uv_layers.active = me.uv_layers["UVMap"]
    me.uv_layers["UVMap"].active_render = True
    for m in mats:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", b.mi)
    return me


def armature(name, arm_x, where):
    data = bpy.data.armatures.new(name)
    rig = link(bpy.data.objects.new(name, data), where)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    made = {}

    def bone(n, head, tail, parent, down=False):
        e = made[n] = data.edit_bones.new(n)
        e.head, e.tail = head, tail
        e.parent = made.get(parent)
        e.align_roll((0, 1, 0) if down else (0, -1, 0))
    for n, (h, t, p) in BONES.items():
        bone(n, h, t, p)
    for s, g in (("L", 1), ("R", -1)):
        a, l = g * arm_x, g * .125
        bone(f"upper.{s}", (a, 0, 1.375), (a, 0, 1.125), "chest", True)
        bone(f"elbow.{s}", (a, 0, 1.125), (a, 0, 1.0), f"upper.{s}", True)
        bone(f"lower.{s}", (a, 0, 1.125), (a, 0, .75), f"upper.{s}", True)
        bone(f"thigh.{s}", (l, 0, .75), (l, 0, .375), "pelvis", True)
        bone(f"knee.{s}", (l, 0, .375), (l, 0, .25), f"thigh.{s}", True)
        bone(f"shin.{s}", (l, 0, .375), (l, 0, 0), f"thigh.{s}", True)
        bone(f"foot.{s}", (l, 0, 0), (l, 0, -.1), f"shin.{s}", True)
    bpy.ops.object.mode_set(mode="OBJECT")
    for b in rig.pose.bones:
        b.rotation_mode = "QUATERNION"
    data.display_type = "STICK"
    return rig


def extras(b, look, mats):
    """Small solid parts that make each traveler their own figure. Returns the materials they need."""
    flat = lambda n, c: mats.plain(n, linear(c), .9)
    if look == "moss":
        out = [flat("pack", "#7b4c2b"), flat("roll", "#c9a25e"), flat("leaf", "#86b54e")]
        b.block((-.17, .125, 1.02), (.17, .30, 1.42), 2, "chest")
        b.block((-.22, .14, 1.42), (.22, .28, 1.54), 3, "chest")
        b.block((-.03, -.05, 2.02), (.03, .01, 2.12), 4, "head")
        b.block((.03, -.05, 2.08), (.15, .01, 2.16), 4, "head")
        b.block((-.13, -.05, 2.11), (-.03, .01, 2.18), 4, "head")
    else:
        out = [flat("scarf", "#f0b14a"), flat("satchel", "#4b2f2a"), flat("clasp", "#f7e2a6")]
        b.block((-.275, -.155, 1.42), (.275, .155, 1.53), 2, "chest")
        b.block((-.16, .155, 1.02), (-.02, .20, 1.50), 2, "chest")
        b.block((.03, .155, 1.16), (.15, .195, 1.50), 2, "chest")
        b.block((.245, -.10, .72), (.33, .10, .93), 3, "pelvis")
        b.block((.33, -.03, .80), (.345, .03, .86), 4, "pelvis")
    return out


def tiles(cast, base, project_root):
    """(features, custom tiles) for a skin: the built-in map, the creator's face map, or what was found on the skin."""
    features = cast.get("_face") or (skins.EYES if not cast["skin"] else {k: (cast.get("_skin") or {}).get(k) for k in ("eyes", "mouth", "white")})
    if features.get("eyes") is None:
        features = {**features, "eyes": []}
    custom = {k: skins.read(v if v.is_absolute() else project_root / v) for k, v in ((k, Path(v)) for k, v in (cast["expressions"] or {}).items())}
    return features, custom


def images(cast, root):
    """Skin and expression atlas as packed images. The creator's own file is only read."""
    pic = skins.read(Path(cast["skin"]) if Path(cast["skin"]).is_absolute() else root / cast["skin"]) if cast["skin"] else skins.paint_traveler(cast["look"])
    skin = picture_image(f"{cast['id']} skin", pic)
    features, custom = tiles(cast, pic, root)
    atlas = picture_image(f"{cast['id']} expressions", skins.atlas(skins.face_patch(pic), features, custom))
    skin.pack()
    atlas.pack()
    return skin, atlas, pic


def arms_of(cast):
    if cast["arms"] != "auto":
        return cast["arms"]
    if cast["skin"]:
        return (cast.get("_skin") or {}).get("arms") or "classic"
    return "slim" if skins.LOOKS[cast["look"]]["slim"] else "classic"


def build(cast, mats, root, where="Cast"):
    slim = arms_of(cast) == "slim"
    arm_x = .34375 if slim else .375
    skin, atlas, _ = images(cast, root)
    rig = armature(f"{cast['id']} rig", arm_x, where)
    b, half, quarter = Body(slim), 1 / 32, 1 / 64
    b.part("head", 0, [(2.0, 0, "head"), (1.5, 8, "head")], front=1)
    b.part("head+", 0, [(2.0, 0, "head"), (1.5, 8, "head")], half)
    trunk = [(1.5, 0, "chest"), (1.125, 6, "waist"), (.75, 12, "pelvis")]
    b.part("torso", 0, trunk)
    b.part("torso+", 0, trunk, quarter)
    for s, g in (("L", 1), ("R", -1)):
        arm = [(1.5, 0, f"upper.{s}"), (1.125, 6, f"elbow.{s}"), (.75, 12, f"lower.{s}")]
        leg = [(.75, 0, f"thigh.{s}"), (.375, 6, f"knee.{s}"), (0.0, 12, f"foot.{s}")]
        for grow, mark in ((0, ""), (quarter, "+")):
            b.part(f"arm.{s}{mark}", g * arm_x, arm, grow)
            b.part(f"leg.{s}{mark}", g * .125, leg, grow if grow == 0 else quarter * .8)
    extra = extras(b, cast["look"], mats) if not cast["skin"] else []
    me = mesh_of(b, f"{cast['id']} body", [skin_material(f"{cast['id']} skin", skin), face_material(f"{cast['id']} face", atlas, len(skins.EXPRESSIONS)), *extra])
    ob = link(bpy.data.objects.new(f"{cast['id']} body", me), where)
    groups = {}
    for i, n in enumerate(b.w):
        groups.setdefault(n, []).append(i)
    for n, idx in groups.items():
        ob.vertex_groups.new(name=n).add(idx, 1.0, "REPLACE")
    ob.parent = rig
    ob.modifiers.new("Skeleton", "ARMATURE").object = rig
    ob["expr"] = 0
    ob.id_properties_ui("expr").update(min=0, max=len(skins.EXPRESSIONS) - 1, description=" | ".join(f"{i} {n}" for i, n in enumerate(skins.EXPRESSIONS)))
    bones = {p: p for p in ("pelvis", "chest", "head")} | {f"{p}.{s}": f"{p}.{s}" for s in "LR" for p in ("upper", "lower", "thigh", "shin", "foot")}
    helpers = {"waist": "waist"} | {f"{p}.{s}": f"{p}.{s}" for s in "LR" for p in ("elbow", "knee", "foot")}
    bpy.context.view_layer.update()
    return Figure(cast["id"], rig, [ob], Map(bones, 2.0, .5, helpers), cast["height"], ob)
