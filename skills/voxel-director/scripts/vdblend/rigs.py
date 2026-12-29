"""Adapters for a creator's own rig. Nothing is assumed: the file is inspected first, and a rig that does not answer as expected is refused with the reason.

woodplank  rigs with the control names of the Woodplank family (settings on the bone PRP-Settings, FK controls CTL-Arm..., CTL-Leg...)
map        any other armature, described by a JSON file:
           {"bones": {"pelvis": "...", "chest": "...", "head": "...", "upper.L": "...", "lower.L": "...", "thigh.L": "...", "shin.L": "...", "foot.L": "...", and the same with .R},
            "height": 2.0, "head_size": 0.5, "hand": 0.375, "settings": [{"bone": "Settings", "property": "IK", "value": 0}], "hide": ["Eyes*"], "skin_meshes": ["Body*"], "own_head": true}
Embedded scripts in the rig file are never run.
"""
import fnmatch
import json
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

from vdlib import skins

from . import traveler
from .core import link
from .skeleton import PARTS, Figure, Map, Pose, rot

SETTINGS = "PRP-Settings"
SWITCHES = [f"{k} IK-FK Switch" for k in ("Arm.L", "Arm.R", "Leg.L", "Leg.R")]
WOODPLANK = {"pelvis": "CTL-Pelvis", "chest": "CTL-Chest", "head": "CTL-Head"} | {
    f"{p}.{s}": f"{n}.{s}" for s in "LR" for p, n in (("upper", "CTL-Arm.Upper_Arm.FK"), ("lower", "CTL-Arm.Forearm.FK"), ("thigh", "CTL-Leg.Thigh.FK"), ("shin", "CTL-Leg.Knee.FK"), ("foot", "BUF-Leg.Fancy_Feet.FK"))}
FOLLOWS = [("DEF-Arm.Forearm", "CTL-Arm.Forearm.FK"), ("DEF-Leg.Knee", "CTL-Leg.Knee.FK")]                    # deform bone, the control it must follow in FK
FACE_SWITCHES = ("Eyes", "Mouth", "Jaw", "Teeth")


def load(file, wanted=None):
    """Append one character. Every call brings its own copy, so two actors never share a rig, a mesh or a material."""
    with bpy.data.libraries.load(str(file), link=False) as (src, _):
        names = list(src.collections)
    pick = wanted if wanted in names else None
    if wanted and not pick:
        raise ValueError(f"{file.name} has no collection {wanted!r}; it has: {', '.join(names) or 'none'}")
    tried = [pick] if pick else sorted(names, key=lambda n: (not n.startswith("CH"), n))
    for n in tried:
        with bpy.data.libraries.load(str(file), link=False) as (_, dst):
            dst.collections = [n]
        c = dst.collections[0]
        rigs = [o for o in c.all_objects if o.type == "ARMATURE"]
        if rigs:
            return c, max(rigs, key=lambda o: len(o.data.bones))
        bpy.data.collections.remove(c)
    raise ValueError(f"no collection with an armature in {file.name}; collections: {', '.join(names) or 'none'}")


def drivers_of(objects):
    for o in objects:
        for owner in filter(None, (o, o.data, getattr(o.data, "shape_keys", None))):
            for d in owner.animation_data.drivers if owner.animation_data else ():
                yield o, owner, d


def report(c, rig):
    """Facts about a loaded rig, for `vd.py rig` and for the decision which adapter fits."""
    objs, bones = list(c.all_objects), rig.data.bones
    st = rig.pose.bones.get(SETTINGS)
    props = {k: st[k] for k in st.keys() if isinstance(st[k], (bool, int, float))} if st else {}
    outside = sorted({t.id.name for _, _, d in drivers_of(objs) for v in d.driver.variables for t in v.targets if t.id and t.id not in objs and t.id not in [o.data for o in objs]})
    missing = [b for b in WOODPLANK.values() if b not in bones] + ([f"bone {SETTINGS}"] if not st else [f"setting {k}" for k in SWITCHES + ["Arm Type"] if k not in props])
    scripted = [d.data_path for _, _, d in drivers_of(objs) if d.driver.type == "SCRIPTED" and not d.driver.is_simple_expression]
    return {"collection": c.name, "armature": rig.name, "bones": len(bones), "settings": props, "missing_for_woodplank": missing, "drivers_outside_the_rig": outside, "drivers_that_need_scripts": len(scripted),
            "meshes": {o.name: [s.material.name if s.material else None for s in o.material_slots] for o in objs if o.type == "MESH" and not o.name.startswith(("WGT", "CS", "BS"))}}


def answers(rig, pairs=FOLLOWS):
    """Find out which way round the IK-FK switch stands: the value at which the deform bones really follow the FK controls. Measured, not assumed."""
    st = rig.pose.bones[SETTINGS]
    best = None
    for value in (1.0, 0.0):
        for k in SWITCHES:
            st[k] = type(st[k])(value)
        rig.update_tag()
        worst = 0.0
        for deform, control in pairs:
            for s in "LR":
                d, c = f"{deform}.{s}", f"{control}.{s}"
                if d not in rig.pose.bones:
                    continue
                pb = rig.pose.bones[c]
                before = pb.matrix_basis.copy()
                pb.matrix_basis = rot("X", -40 if "Arm" in control else 40)
                bpy.context.view_layer.update()
                e = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
                a, b = e.pose.bones[d].matrix.col[1].to_3d().normalized(), e.pose.bones[c].matrix.col[1].to_3d().normalized()
                worst = max(worst, a.angle(b))
                pb.matrix_basis = before
        if best is None or worst < best[0]:
            best = (worst, value)
    for k in SWITCHES:
        st[k] = type(st[k])(best[1])
    bpy.context.view_layer.update()
    return best[1], best[0]


def build(cast, mats, root, where="Cast"):
    r = cast["rig"]
    file = Path(r["file"]) if Path(r["file"]).is_absolute() else root / r["file"]
    c, rig = load(file, r["collection"])
    facts = report(c, rig)
    who, kind = cast["id"], r["adapter"]
    if kind == "auto":
        kind = "map" if r["map"] else "woodplank" if not facts["missing_for_woodplank"] else None
    if kind is None or (kind == "woodplank" and facts["missing_for_woodplank"]):
        raise ValueError(f"{file.name} is not a rig this adapter knows; it lacks {', '.join(facts['missing_for_woodplank'][:6])}. Describe its bones in a map file, see references/characters.md")
    if facts["drivers_outside_the_rig"]:
        raise ValueError(f"drivers in {file.name} point at objects outside the character: {', '.join(facts['drivers_outside_the_rig'][:5])}")
    c.name = f"{who} rig parts"
    bpy.context.scene.collection.children.link(c)
    for o in list(c.all_objects):
        o.name = f"{who} {o.name}"
    slim = traveler.arms_of(cast) == "slim"
    skin, atlas, _ = traveler.images(cast, root)
    painted = bool((cast.get("_face") or cast.get("_skin") or skins.EYES).get("eyes")) or bool(cast["expressions"]) or not cast["skin"]
    own_face = r["keep_face_geometry"] or not painted                      # a skin without painted eyes needs the rig's own ones
    mat = traveler.skin_material(f"{who} skin", skin)
    face = traveler.face_material(f"{who} face", atlas, len(skins.EXPRESSIONS))
    fig = (_woodplank if kind == "woodplank" else _mapped)(cast, c, rig, mat, face, slim, own_face, root)
    fig.facts = {**facts, "adapter": kind, "arms": "slim" if slim else "classic", "face": "rig geometry" if own_face else "expression atlas", **fig.facts}
    return fig


def _swap_head(who, rig, bone, mat, face, neck, size, where):
    me = traveler.head_cube(f"{who} head", mat, face, neck, size)
    ob = link(bpy.data.objects.new(f"{who} head", me), where)
    ob.parent, ob.parent_type, ob.parent_bone = rig, "BONE", bone
    bpy.context.view_layer.update()
    ob.matrix_world = rig.matrix_world.copy()
    ob["expr"] = 0
    ob.id_properties_ui("expr").update(min=0, max=len(skins.EXPRESSIONS) - 1)
    return ob


def _woodplank(cast, c, rig, mat, face, slim, own_face, root):
    who, st = cast["id"], rig.pose.bones[SETTINGS]
    st["Arm Type"] = type(st["Arm Type"])(2 if slim else 1)
    for k in ("Fingers", *(() if own_face else FACE_SWITCHES)):
        if k in st:
            st[k] = type(st[k])(False)
    fk, off = answers(rig)
    if off > .05:
        raise ValueError(f"the deform bones do not follow the FK controls (off by {off:.2f} rad); this variant of the rig is not supported")
    rig.update_tag()
    bpy.context.view_layer.update()
    model = "Alex" if slim else "Steve"                                    # the rig's own names for its two arm models
    base = lambda o: o.name[len(who) + 1:].split(".00")[0]
    geo = [o for o in c.all_objects if o.type == "MESH" and base(o).startswith("GEO-")]
    want = lambda n: n in ("GEO-Torso", "GEO-Torso.2nd_Layer", "GEO-Head.2nd_Layer") or n.startswith("GEO-Leg") or n.startswith(f"GEO-Arm.{model}.")
    meshes = []
    for o in geo:
        if want(base(o)) or own_face and "Arm" not in base(o) and "Finger" not in base(o):
            meshes.append(o)
            if want(base(o)) or base(o).startswith("GEO-Head"):
                for i in range(len(o.material_slots)):
                    o.data.materials[i] = mat
        else:
            bpy.data.objects.remove(o)
    bpy.context.view_layer.update()
    for o in [o for o in c.all_objects if o]:
        if o.type == "MESH":
            for d in [d for d in o.animation_data.drivers if d.data_path in ("hide_render", "hide_viewport")] if o.animation_data else []:
                o.animation_data.drivers.remove(d)
            o.hide_render = o.hide_viewport = o not in meshes
    R = rig.data.bones
    m = Map(dict(WOODPLANK), 2.0, .5, {}, 0.0, .375, 0.0)
    cube = None
    if not own_face:
        cube = _swap_head(who, rig, m.bones["head"], mat, face, R[m.bones["head"]].matrix_local.translation.z, .5, c.name)
        meshes.append(cube)
    fig = Figure(who, rig, meshes, m, cast["height"], cube)
    m.shoulder_in = _measure_shoulder(fig) if slim else 0.0
    fig.facts = {"fk_switch": fk, "shoulder_in": round(m.shoulder_in, 4), "own_face": own_face}
    return fig


def _measure_shoulder(fig):
    """How far the rig itself moves slim shoulders inwards: compared between the solver's idea and Blender's own evaluation."""
    p = Pose()
    fig.show(p)
    e = fig.rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    b = e.pose.bones.get(f"{fig.map.bones['upper.L']}")
    return max(0.0, fig.M[fig.map.bones["upper.L"]].translation.x - b.matrix.translation.x) if b else 0.0


def _mapped(cast, c, rig, mat, face, slim, own_face, root):
    who = cast["id"]
    f = Path(cast["rig"]["map"])
    d = json.loads((f if f.is_absolute() else root / f).read_text(encoding="utf-8"))
    need = [p for p in PARTS if not p.startswith("foot")]
    lost = [p for p in need if d.get("bones", {}).get(p) not in rig.data.bones]
    if lost:
        raise ValueError(f"the rig map has no valid bone for {', '.join(lost)}. The rig's bones: {', '.join(b.name for b in rig.data.bones)[:600]}")
    for s in d.get("settings", []):
        owner = rig.pose.bones.get(s.get("bone")) if s.get("bone") else rig
        if owner is None or s["property"] not in owner:
            raise ValueError(f"the rig map sets {s}, but the rig has no such property")
        owner[s["property"]] = type(owner[s["property"]])(s["value"])
    rig.update_tag()
    base = lambda o: o.name[len(who) + 1:]
    match = lambda o, pats: any(fnmatch.fnmatch(base(o), p) for p in pats)
    meshes = [o for o in c.all_objects if o.type == "MESH" and not match(o, d.get("hide", []))]
    for o in c.all_objects:
        if o.type == "MESH" and o not in meshes:
            o.hide_render = o.hide_viewport = True
    if cast["skin"]:
        for o in meshes:
            if match(o, d.get("skin_meshes", ["*"])):
                for i in range(len(o.material_slots)):
                    o.data.materials[i] = mat
    m = Map({k: v for k, v in d["bones"].items() if v in rig.data.bones}, float(d.get("height", 2.0)), float(d.get("head_size", .5)), {}, 0.0, float(d.get("hand", 0.0)), float(d.get("sole", 0.0)), int(d.get("elbow_sign", 1)))
    cube = None
    if not own_face and not d.get("own_head", True):
        cube = _swap_head(who, rig, m.bones["head"], mat, face, rig.data.bones[m.bones["head"]].matrix_local.translation.z, m.head, c.name)
        meshes.append(cube)
    for b in rig.pose.bones:
        b.matrix_basis = Matrix()
    fig = Figure(who, rig, meshes, m, cast["height"], cube)
    fig.facts = {"own_face": cube is None}
    return fig


def solver_error(fig, poses, deform=None):
    """Largest distance in metres between the solver's joints and Blender's own evaluation of the same poses."""
    worst = {}
    for p in poses:
        fig.show(p)
        e = fig.rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for part, bone in fig.map.bones.items():
            d = ((e.matrix_world @ e.pose.bones[bone].matrix).translation - (fig.W @ fig.M[bone]).translation).length
            worst[part] = max(worst.get(part, 0.0), d)
        for deform_bone, control in FOLLOWS:
            for s in "LR":
                if f"{deform_bone}.{s}" in e.pose.bones and f"{control}.{s}" in fig.M:
                    d = ((e.matrix_world @ e.pose.bones[f"{deform_bone}.{s}"].matrix).translation - (fig.W @ fig.M[f"{control}.{s}"]).translation).length
                    worst[f"{deform_bone}.{s}"] = max(worst.get(f"{deform_bone}.{s}", 0.0), d)
    return worst


def points(fig):
    """World positions of every vertex the camera can see."""
    dg, out = bpy.context.evaluated_depsgraph_get(), []
    for o in fig.meshes:
        e = o.evaluated_get(dg)
        me = e.to_mesh()
        out += [e.matrix_world @ v.co for v in me.vertices]
        e.to_mesh_clear()
    return out


def floor_of(fig):
    return min((p.z for p in points(fig)), default=0.0)


def bounds(points_):
    xs = [[p[i] for p in points_] for i in range(3)]
    return Vector([min(v) for v in xs]), Vector([max(v) for v in xs])
