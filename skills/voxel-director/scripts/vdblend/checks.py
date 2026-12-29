"""Checks on the evaluated scene, frame by frame. The film is built again in this disposable background process, so nothing here can touch the saved file.

glyphs   where every letter stands on the picture, how much of it the camera really sees, and whether it is inside the safe area
rig      the solver against Blender's own evaluation; nothing shared between two actors
contact  planted feet and reaching hands, measured on the evaluated skeleton
motion   camera speed, passing through solid blocks, joins between shots
jumps    particles that move farther while the shutter is open than anything real would
loop     the state one frame after the end against the first frame
framing  whether the subject of a shot is on screen
"""
import math

import bpy
from mathutils import Vector

from vdlib import glyphs

from . import film as assembly

V = Vector
ALL = ("glyphs", "rig", "contact", "motion", "jumps", "loop", "framing")


def run(project, job):
    film = assembly.make(project)
    todo = job.get("only") or ALL
    out = {}
    for name in todo:
        out[name] = globals()[f"check_{name}"](film, job)
        print(f"CHECKED {name}", flush=True)
    return out


def at(f):
    whole = math.floor(f)
    bpy.context.scene.frame_set(whole, subframe=f - whole)
    return bpy.context.evaluated_depsgraph_get()


def look(sc, dg, start, goal, skip=()):
    """First object between two points, or None. Volumes and named helpers are looked through."""
    d = goal - start
    left, way, here = d.length, d.normalized(), start.copy()
    for _ in range(12):
        hit, place, _, _, ob, _ = sc.ray_cast(dg, here, way, distance=max(0.0, left))
        if not hit:
            return None
        if ob.name in skip or ob.display_type == "WIRE":
            step = (place - here).length + 1e-3
            here, left = here + way * step, left - step
            continue
        return ob.name
    return None


# ---------------------------------------------------------------- lettering
def check_glyphs(film, job):
    sc, out, L = bpy.context.scene, {}, film.p.safe
    want = {}
    for c in film.p.cues:
        if job.get("cues") and c.id not in job["cues"]:
            continue
        for f in range(max(1, c.f_start - 2), min(film.frames, c.f_last + 1) + 1):
            want.setdefault(f, []).append(c)
    for f in sorted(want):
        dg = at(f)
        for c in want[f]:
            w = film.words[c.id]
            text, eye = glyphs.fold(c.text, film.p.font), film.director.world(f)[0]
            boxes, seen, total, safe, blocked = [], 0, 0, True, {}
            for ob in w.letters:
                m, k, y = ob.matrix_world, ob["vd_cell"], ob["vd_front"]
                corners = [m @ V((x, y, z)) for x, z in ((0, 0), (glyphs.COLS * k, 0), (glyphs.COLS * k, glyphs.ROWS * k), (0, glyphs.ROWS * k))]
                on = [film.director.on_screen(f, p) for p in corners]
                boxes.append([[round(p[0], 5), round(p[1], 5)] for p in on])
                safe &= all(p[2] > 0 and L[0] <= p[0] <= L[2] and L[1] <= p[1] <= L[3] for p in on)
                for col, row in film.p.font[text[ob["vd_index"]]]:
                    p = m @ V(((col + .5) * k, y - .01 * k, (row + .5) * k))
                    x, yy, d = film.director.on_screen(f, p)
                    total += 1
                    if not (0 <= x <= 1 and 0 <= yy <= 1 and d > 0):
                        blocked["outside the picture"] = blocked.get("outside the picture", 0) + 1
                        continue
                    hit = look(sc, dg, eye, p + (eye - p).normalized() * .4 * k, {ob.name})
                    if hit is None:
                        seen += 1
                    else:
                        blocked[hit] = blocked.get(hit, 0) + 1
            height = max(b[3][1] for b in boxes) - min(b[0][1] for b in boxes)
            out.setdefault(c.id, {})[f] = {"boxes": boxes, "visible": round(seen / max(1, total), 3), "safe": safe, "glow": round(w.letters[0].evaluated_get(dg)["glow"], 3), "height": round(height, 4),
                                          "blocked_by": max(blocked, key=blocked.get) if blocked else None}
    return out


# ---------------------------------------------------------------- characters
def bone(film, who, part, dg):
    fig = film.figures[who]
    e = fig.rig.evaluated_get(dg)
    return e.matrix_world @ e.pose.bones[fig.map.bones[part]].matrix


def tip(film, who, part, dg):
    """End of an arm or a leg, read from the evaluated skeleton."""
    fig, m = film.figures[who], bone(film, who, part, dg)
    return m.translation + m.col[1].to_3d().normalized() * (fig.arm if part.startswith("lower") else fig.leg)[1] * fig.scale


def check_rig(film, job):
    out = {"actors": {}, "shared": []}
    owners = {}
    for who, fig in film.figures.items():
        for thing in {fig.rig.data.name_full: "armature", **{o.data.name_full: "mesh" for o in fig.meshes}, **{s.material.name_full: "material" for o in fig.meshes for s in o.material_slots if s.material}}.items():
            if thing in owners and thing[0].split(".")[0] not in ("pack",):
                out["shared"].append([owners[thing], who, *thing])
            owners.setdefault(thing, who)
        out["shared"] = [s for s in out["shared"] if s[2].startswith(tuple(film.figures))]     # plain block colours may be shared; bodies, skins and faces may not
    N = film.frames
    frames = sorted({1, N} | {1 + round(i * (N - 1) / 24) for i in range(25)})
    for f in frames:
        dg = at(f)
        for who, fig in film.figures.items():
            r = out["actors"].setdefault(who, {"error_m": 0.0, "worst": None, "facts": getattr(fig, "facts", {"rig": "built-in traveler"})})
            row = fig.rows[f]
            fig.solve_row(row)
            for part, name in fig.map.bones.items():
                d = (bone(film, who, part, dg).translation - (fig.W @ fig.M[name]).translation).length
                if d > r["error_m"]:
                    r["error_m"], r["worst"] = round(d, 5), [f, part]
    return out


def check_contact(film, job):
    """Slip = how far a planted sole moves from one frame to the next. Gap = distance between a reaching hand and its goal."""
    out = {"feet": {}, "hands": []}
    N, prev = film.frames, {}
    contacts = {}
    for who, act in film.actors.items():
        out["feet"][who] = {"slip_mm": 0.0, "slip_at": None, "off_ground_mm": 0.0, "off_ground_at": None, "planted_frames": 0}
        for f, s, point, kind, other in act.contacts:
            if f <= N:
                contacts.setdefault(f, []).append((who, s, point, kind, other))
    for f in range(1, N + 1):
        dg = at(f)
        for who, act in film.actors.items():
            r, stage = out["feet"][who], act.stage(f)
            want, _ = act.feet(f)
            for s in "LR":
                if f"shin.{s}" not in film.figures[who].map.bones:
                    continue
                p = tip(film, who, f"shin.{s}", dg)
                if act.planted[f][s] and not act.lift(f):
                    r["planted_frames"] += 1
                    old = prev.get((who, s))
                    if old and old[0] == stage:
                        slip = (p - old[1]).length * 1000
                        if slip > r["slip_mm"]:
                            r["slip_mm"], r["slip_at"] = round(slip, 1), f
                    off = abs(p.z - (want[s][0].z + film.origin(stage).z)) * 1000
                    if off > r["off_ground_mm"]:
                        r["off_ground_mm"], r["off_ground_at"] = round(off, 1), f
                    prev[who, s] = (stage, p)
                else:
                    prev.pop((who, s), None)
        for who, s, point, kind, other in contacts.get(f, ()):
            gap = (tip(film, who, f"lower.{s}", dg) - point).length
            row = next((h for h in out["hands"] if h["actor"] == who and h["hand"] == s and h["action"] == kind and h["last"] == f - 1), None)
            if not row:
                row = {"actor": who, "hand": s, "action": kind, "with": other, "first": f, "last": f, "gap_mm": 0.0, "gap_at": f}
                out["hands"].append(row)
            row["last"] = f
            if gap * 1000 > row["gap_mm"]:
                row["gap_mm"], row["gap_at"] = round(gap * 1000, 1), f
    return out


# ---------------------------------------------------------------- camera
def check_motion(film, job):
    d, sc, fps = film.director, bpy.context.scene, float(film.fps)
    out = {"speed": [], "turn": [], "through": [], "joins": []}
    old = None
    for f in range(1, film.frames + 1):
        dg = at(f)
        cam = sc.camera
        i = d.index(f)
        p, q = cam.evaluated_get(dg).matrix_world.translation.copy(), cam.evaluated_get(dg).matrix_world.to_quaternion()
        if old and old[0] == i:
            way = p - old[1]
            out["speed"].append(round(way.length * fps, 3))
            out["turn"].append(round(math.degrees(old[2].rotation_difference(q).angle) * fps, 2))
            if way.length > 1e-4:
                hit = look(sc, dg, old[1], p)
                if hit:
                    out["through"].append([f, hit])
        else:
            out["speed"].append(None)
            out["turn"].append(None)
        old = (i, p, q)
    shots = film.p.shots
    pairs = [(i, i + 1, shots[i + 1].first, shots[i + 1].first) for i in range(len(shots) - 1) if d.group[i] == d.group[i + 1]]
    if d.wrap:
        pairs.append((len(shots) - 1, 0, film.frames + 1, 1))
    for a, b, fa, fb in pairs:                                             # both sides of a join must agree in place, direction, lens and speed
        (p0, q0, l0, _), (p1, q1, l1, _) = d.local(fa, a), d.local(fb, b)
        v0, v1 = p0 - d.local(fa - 1, a)[0], d.local(fb + 1, b)[0] - p1
        out["joins"].append({"from": shots[a].id, "to": shots[b].id, "frame": fa, "place_mm": round((p0 - p1).length * 1000, 2), "angle_deg": round(math.degrees(q0.rotation_difference(q1).angle), 3), "lens_mm": round(abs(l0 - l1), 3),
                             "speed_before": round(v0.length * fps, 2), "speed_after": round(v1.length * fps, 2)})
    return out


def check_framing(film, job):
    out, s = [], film.p.safe
    for i, shot in enumerate(film.p.shots):
        who = shot.cfg.get("subject")
        if not who:
            continue
        inside = []
        for f in range(shot.first, shot.last + 1):
            if film.actors[who].stage(f) != shot.stage:
                continue
            x, y, d = film.director.on_screen(f, film.anchors[who, f]["head"])
            inside.append(d > 0 and s[0] <= x <= s[2] and s[1] <= y <= s[3])
        joins = shot.cfg["camera"].get("join") is not None
        out.append({"shot": shot.id, "subject": who, "head_in_safe_area": round(sum(inside) / max(1, len(inside)), 2), "leaves_by_design": joins})
    return out


# ---------------------------------------------------------------- particles and loop
def instances(dg):
    out = {}
    for i in dg.object_instances:
        if i.is_instance and i.parent and i.show_self:
            m = i.matrix_world
            size = max(m.to_scale())
            out[i.parent.name, tuple(i.persistent_id[:2])] = (m.translation.copy(), size)
    return out


def check_jumps(film, job, limit=.6):
    """Compares every particle when the shutter opens and when it closes. A visible one that travels farther than `limit` metres would leave a streak."""
    found, N = [], film.frames
    step = max(1, N // 160)
    for f in range(1, N + 1, step):
        a = instances(at(f))
        if not a:
            continue
        b = instances(at(f + film.shutter[f - 1]))
        for k, (p, s) in a.items():
            if k in b and max(s, b[k][1]) > .004 and (p - b[k][0]).length > limit:
                found.append([f, k[0], round((p - b[k][0]).length, 2)])
    return {"every": step, "limit_m": limit, "found": found[:40], "count": len(found)}


def state(film, f):
    """Everything that decides the picture at a frame."""
    dg = at(f)
    out = {}
    for o in bpy.context.scene.objects:
        e = o.evaluated_get(dg)
        if e.hide_render or o.type in ("CAMERA", "EMPTY", "LIGHT_PROBE"):
            continue
        out[o.name] = [v for r in e.matrix_world for v in r]
        if o.type == "ARMATURE":
            out[o.name] += [v for b in e.pose.bones for r in b.matrix for v in r]
        if o.type == "LIGHT":
            out[o.name] += [e.data.energy]
        for k in ("glow", "expr"):
            if k in o:
                out[o.name].append(float(e[k]))
    for k, (p, s) in instances(dg).items():
        if s > .004:
            out[f"{k[0]} {k[1]}"] = [*p, s]
    return out


def check_loop(film, job):
    if not film.loop:
        return None
    N, d = film.frames, film.director
    other = film.p.shots[0].stage != film.p.shots[-1].stage                 # the seam changes sets: what stands on only one of them cannot match, the camera and the shared sky or water must
    out = {"camera_wraps": d.wrap, "changes_stage": other, "differences": [], "count": 0}
    for a, b in ((1, N + 1), (2, N + 2)) if d.wrap else ((1, N + 1),):
        x, y = state(film, a), state(film, b)
        for k in sorted(set(x) | set(y)):
            if k not in x or k not in y:
                if other:
                    continue
                out["differences"].append([a, k, "only on one side"])
            else:
                w = max((abs(p - q) for p, q in zip(x[k], y[k])), default=0)
                if w > 2e-3:
                    out["differences"].append([a, k, round(w, 4)])
    out["count"] = len(out["differences"])
    out["differences"] = out["differences"][:40]
    p, q = d.local(1, 0), d.local(N + 1, len(film.p.shots) - 1)
    out["camera_place_mm"], out["camera_angle_deg"] = round((p[0] - q[0]).length * 1000, 2), round(math.degrees(p[1].rotation_difference(q[1]).angle), 3)
    return out
