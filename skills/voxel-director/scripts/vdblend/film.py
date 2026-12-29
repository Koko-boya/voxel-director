"""The build: one checked project in, one .blend out. Film holds what the parts need from each other."""
import math

import bpy
from mathutils import Matrix, Quaternion, Vector

from vdlib import manifest, timing

from . import acting, camera, effects, rigs, sets, traveler, typography, world
from .core import Materials, collection, fresh_scene, light, linear, show, write_curve, write_vector

V = Vector


class Film:
    def __init__(self, project):
        self.p, self.fps, self.frames, self.loop, self.seed = project, project.fps, project.frames, project["loop"], project["seed"]
        self.notes, self.stages, self.figures, self.paths, self.held, self.reach = [], {}, {}, {}, {}, {}
        self.actors = {c["id"]: acting.Performance(c, project["actions"], self) for c in project["cast"]}
        self.at = {s["id"]: V(s["origin"]) for s in project["stages"]}
        for s in project["stages"]:
            for q in s["props"]:
                if q.get("held_by"):
                    self.held.setdefault(q["held_by"], {})[q["hand"]] = s["id"]
        self.anchors, self.words = {}, {}

    def say(self, text):
        self.notes.append(text)
        print(f"NOTE {text}", flush=True)

    def frame(self, t):
        return self.p.frame(t)

    def origin(self, stage):
        return self.at[stage]

    def join(self, name):
        return camera.join_key(self.p["joins"][name])

    def wave(self, f, period, phase=0.0):
        """A slow swing; in a loop it closes after a whole number of turns."""
        n = self.frames / (period * float(self.fps))
        n = max(1, round(n)) if self.loop else n
        return math.sin(math.tau * (n * (f - 1) / self.frames + phase))

    def local(self, t, f):
        """Any target as a point in stage space, before anything is posed."""
        if not isinstance(t, dict):
            return V(t)
        off = V(t.get("offset", (0, 0, 0)))
        if "actor" in t:
            return self.actors[t["actor"]].place(f, t.get("part", "head")) + off
        if "prop" in t:
            for s in self.p["stages"]:
                for q in s["props"]:
                    if q.get("id") == t["prop"]:
                        if q.get("held_by"):
                            return self.actors[q["held_by"]].place(f, f"hand.{q['hand']}") + off
                        return V(q["at"]) + off
        if "cue" in t and t["cue"] in self.words:
            w = self.words[t["cue"]]
            return w.centre - self.origin(w.place["stage"]) + off
        if "camera" in t:
            return self.director.local(f)[0] + off
        return off

    def world_target(self, t, f):
        """Any target as a world point, with the real hands and heads once they are known."""
        if isinstance(t, dict):
            off = V(t.get("offset", (0, 0, 0)))
            if "actor" in t:
                a = self.anchors.get((t["actor"], max(1, min(self.frames + 1, round(f)))))
                part = t.get("part", "head")
                if a and part in a:
                    return a[part] + off
                return self.local(t, f) + self.origin(self.actors[t["actor"]].stage(f))
            if "cue" in t and t["cue"] in self.words:
                return self.words[t["cue"]].centre + off
            if "camera" in t:
                return self.director.world(f)[0] + off
        return self.local(t, f) + self.origin(self.p.shot_at(max(1, min(self.frames, round(f)))).stage)

    def spans(self, stage):
        """Frames in which a stage is on screen."""
        out = []
        for s in self.p.shots:
            if s.stage == stage:
                if out and out[-1][1] == s.first - 1:
                    out[-1][1] = s.last
                else:
                    out.append([s.first, s.last])
        return [tuple(s) for s in out]


def markers(fig, f, world_hands=None):
    hands = {s: fig.hand(s) for s in "LR"}
    return {"hand.L": hands["L"], "hand.R": hands["R"], "hands": (hands["L"] + hands["R"]) / 2, "head": fig.head(), "chest": fig.chest(), "feet": fig.W.translation.copy()}


def perform(film):
    """Two passes: first everybody without reaches, so hands and heads are known; then the final poses."""
    N = film.frames
    frames = list(range(1, N + 3))
    for who, act in film.actors.items():
        fig = film.figures[who]
        film.reach[who] = fig.reach
    for final in (False, True):
        found = {}
        for who, act in film.actors.items():
            fig = film.figures[who]
            act.contacts.clear()

            def free(p, fig=fig):
                fig.solve(p)
                return {s: fig.hand(s) for s in "LR"}
            for f in frames:
                p = act.pose(f, film, lambda t, ff, _: film.world_target(t, ff), free if final else None)
                if final:
                    fig.record(f, p)
                else:
                    fig.solve(p)
                found[who, f] = markers(fig, f)
        film.anchors = found
    for who, act in film.actors.items():
        fig = film.figures[who]
        jumps = [e[0] for e in act.enters if e[0] > 1]
        fig.bake(jumps + film.p.cuts if len(act.enters) > 1 else jumps)
        film.say(f"{who}: face schedule {', '.join(f'{f} {e}' for f, e in act.key_face(fig, film)[:14])}") if fig.face is not None else film.say(f"{who}: the rig keeps its own face geometry")
        spans = []
        for s in film.p.shots:                                             # an actor is on screen only where their stage is
            on = [f for f in range(s.first, s.last + 1) if act.stage(f) == s.stage]
            if on:
                spans.append((on[0], on[-1]))
        show(fig.meshes, spans or [(0, 0)], N)
        act.spans = spans


def face_lights(film):
    """A soft lamp stays with the subject of a shot, on the camera's side, so a face can be read at night. It leaves no highlight and lights nothing far away."""
    st = film.p["style"]
    if st["face_light"] <= 0:
        return
    colour = linear({"night": "#ffd3a1", "dusk": "#ffd9b0"}.get(st["mood"], "#ffffff"))
    for s in film.p.shots:
        who = s.cfg.get("subject")
        if not who:
            continue
        lamp = light(f"Face light {s.id}", "Lights", "area", (0, 0, 0), 20 * st["face_light"], colour, 1.1, shadow=False, reach=5)
        fr, at, turn = list(range(s.first, s.last + 2)), [], []
        for f in fr:
            head = film.anchors[who, f]["head"]
            d = film.director.world(f, film.p.shots.index(s))[0] - head
            d = Matrix.Rotation(math.radians(-32), 3, "Z") @ V((d.x, d.y, 0)).normalized() if d.xy.length > .05 else V((0, -1, 0))
            d = (d + V((0, 0, .5))).normalized()
            at.append(head + d * 1.9)
            turn.append(d.to_track_quat("Z", "Y"))
            if len(turn) > 1 and turn[-1].dot(turn[-2]) < 0:
                turn[-1].negate()
        lamp.rotation_mode = "QUATERNION"
        write_vector(lamp, "location", fr, at, eps=1e-3)
        write_vector(lamp, "rotation_quaternion", fr, turn, eps=1e-3)
        show([lamp], [(s.first, s.last)], film.frames)


def hold_props(film):
    """Lanterns in a hand hang straight down and swing a little behind the movement."""
    N = film.frames
    for st in film.stages.values():
        for name, q in st.props.items():
            who = q["cfg"].get("held_by")
            if not who:
                continue
            ob, s = q["object"], q["cfg"]["hand"]
            fr = list(range(1, N + 2))
            pos = [film.anchors[who, f][f"hand.{s}"] + V((0, 0, -.01)) for f in fr]
            lean, tilt, speed = [], V((0, 0, 0)), V((0, 0, 0))
            for i in range(len(fr)):
                v = pos[i] - pos[i - 1] if i and fr[i] not in film.p.cuts else V()
                v = v if v.length < 1 else V()
                speed += (-v * 2.6 - tilt) * .16 - speed * .22             # a damped pendulum
                tilt += speed
                yaw = film.actors[who].body(fr[i])[1]
                lean.append(Matrix.Rotation(math.radians(yaw), 3, "Z").to_quaternion() @ Quaternion((1, 0, 0), max(-.5, min(.5, -tilt.y))) @ Quaternion((0, 1, 0), max(-.5, min(.5, tilt.x))))
                if i and lean[i].dot(lean[i - 1]) < 0:
                    lean[i].negate()
            ob.rotation_mode = "QUATERNION"
            write_vector(ob, "location", fr, pos, held={c - 1 for c in film.p.cuts})
            write_vector(ob, "rotation_quaternion", fr, lean)
            show([ob, *ob.children_recursive], film.actors[who].spans or [(0, 0)], N)


def scene_settings(film):
    sc, p = bpy.context.scene, film.p
    r, st = sc.render, p["style"]
    base = max(1, round(float(film.fps)))
    r.fps, r.fps_base = base, base / float(film.fps)
    sc.frame_start, sc.frame_end = 1, film.frames
    r.resolution_x, r.resolution_y, r.resolution_percentage = *[int(v) for v in p["picture"]], 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    r.use_sequencer, r.film_transparent, r.filter_size = False, False, st["sharp_filter"]
    if hasattr(r.image_settings, "media_type"):
        r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = "PNG", "RGB", "8"
    r.engine = "BLENDER_EEVEE"
    r.use_motion_blur, r.motion_blur_position = True, "START"
    sc.view_settings.view_transform = "AgX"
    for look in ("AgX - Punchy", "AgX - Medium High Contrast"):
        try:
            sc.view_settings.look = look
            break
        except TypeError:
            continue
    sc.view_settings.exposure = st["exposure"]
    e = sc.eevee
    e.motion_blur_steps, e.use_shadows = 1, True
    e.use_volumetric_shadows = False
    e.volumetric_tile_size, e.volumetric_samples, e.volumetric_end = "8", 32, 80
    e.shadow_pool_size = "1024"
    grade(sc, st)


def grade(sc, style):
    """Bloom only. Mute the node to remove it; words are real objects, so nothing is laid on top of the picture."""
    if style["bloom"] <= 0 or not hasattr(sc, "compositing_node_group"):
        return
    g = bpy.data.node_groups.new("Finish", "CompositorNodeTree")
    g.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    layers, glare, out = (g.nodes.new(t) for t in ("CompositorNodeRLayers", "CompositorNodeGlare", "NodeGroupOutput"))
    layers.scene = sc
    s = {i.name: i for i in glare.inputs}
    s["Type"].default_value, s["Quality"].default_value = "Bloom", "High"
    s["Threshold"].default_value, s["Strength"].default_value, s["Size"].default_value = 1.2, style["bloom"], .3
    g.links.new(layers.outputs["Image"], glare.inputs["Image"])
    g.links.new(glare.outputs["Image"], out.inputs[0])
    sc.compositing_node_group, sc.render.use_compositing = g, True


def make(project):
    """Everything in order: sky, stages, cameras, words, acting, props in hands, effects, visibility."""
    fresh_scene()
    film = Film(project)
    p = project
    film.mats = Materials({k: p.assets[f"textures.{k}"] for k in p["textures"] if f"textures.{k}" in p.assets})
    for c in ("Lights", "Cameras", "Cast", "Words", "Effects"):
        collection(c)
    scene_settings(film)
    world.build_sky(p["style"])
    world.build_key_light(p["style"])
    for i, s in enumerate(p["stages"]):
        film.stages[s["id"]] = sets.build_stage(s, film.mats, film.frames, p["style"], p.assets.get(f"stages[{i}].options.file"))
    film.director = camera.Director(film)
    film.director.bake()
    film.shutter = film.director.shutter()
    film.words = typography.build_words(film)
    for c in p["cast"]:
        film.figures[c["id"]] = rigs.build(c, film.mats, p.root) if c["rig"] else traveler.build(c, film.mats, p.root)
    if film.actors:
        perform(film)
        hold_props(film)
        face_lights(film)
    before = {k: set(st.objects) for k, st in film.stages.items()}
    effects.build_effects(film)
    held = {o for st in film.stages.values() for q in st.props.values() if q["cfg"].get("held_by") for o in [q["object"], *q["object"].children_recursive]}
    for k, st in film.stages.items():
        spans = film.spans(k)
        own = [o for o in st.objects if o not in held and (o in before[k] or not _keyed(o))]
        show(own, spans or [(0, 0)], film.frames)
    for c in p.cues:
        bpy.context.scene.timeline_markers.new(f"{c.text} ({c.id})", frame=c.f_emphasis)
    bpy.context.scene.frame_set(1)
    return film


def _keyed(ob):
    from .core import curves
    return any(c.data_path == "hide_render" for c in curves(ob))


def timeline(film):
    """What the checks and the host need to know about the finished film."""
    p, d = film.p, film.director
    contacts = []
    for who, act in film.actors.items():
        for f, s, point, kind, other in act.contacts:
            if f <= film.frames:
                contacts.append({"actor": who, "frame": f, "hand": s, "action": kind, "with": other, "gap": round((film.anchors[who, f][f"hand.{s}"] - point).length, 4)})
    cam = {}
    for f in range(1, film.frames + 1):
        pos, q, lens, focus = d.local(f)
        cam[f] = [round(v, 4) for v in (*pos, *q, lens, focus)]
    return {"fps": timing.fps_text(film.fps), "frames": film.frames, "picture": p["picture"], "loop": film.loop, "notes": film.notes, "facts": {k: getattr(v, "facts", {"rig": "built-in traveler"}) for k, v in film.figures.items()},
            "shots": [{"id": s.id, "stage": s.stage, "first": s.first, "last": s.last, "move": s.cfg["camera"]["move"], "take": film.director.group[i]} for i, s in enumerate(p.shots)],
            "cues": [{"id": c.id, "text": c.text, "start": c.f_start, "emphasis": c.f_emphasis, "last": c.f_last, "placement": c.placement, "status": c.status, "cell_m": round(film.words[c.id].cell, 4)} for c in p.cues],
            "contacts": contacts, "camera": cam, "stands": {w: {str(f): [s for s in "LR" if act.planted[f][s]] for f in range(1, film.frames + 1)} for w, act in film.actors.items()},
            "shutter": [round(v, 3) for v in film.shutter[:film.frames]]}


def save(film, blend, key):
    sc = bpy.context.scene
    sc["vd_key"], sc["vd_frames"] = key, film.frames
    bpy.data.orphans_purge(do_recursive=True)
    part = str(blend) + ".part.blend"
    bpy.ops.wm.save_as_mainfile(filepath=part, compress=True, check_existing=False)
    manifest.write_json(blend.parent / "timeline.json", timeline(film))
    return part
