"""Pictures that help to judge something: every expression on the real head, sharpness variants of one frame, a report about a rig file, and a small test render for the doctor."""
import math
import os
from pathlib import Path

import bpy
from mathutils import Vector

from vdlib import png, skins

from . import film as assembly, render
from .core import fresh_scene, light, link, node_of
from .skeleton import Pose

V = Vector
AWAY = V((0, -5000, 0))                                                    # the studio stands far from every stage


def snap(path):
    part = f"{path}.part"
    bpy.context.scene.render.filepath = part
    bpy.ops.render.render(write_still=True)
    os.replace(part, path)


def faces(project, job):
    """For each actor: every expression from the front; then the profile, a three-quarter view and deep bends; then the face in the light of its own shots."""
    film = assembly.make(project)
    folder, sc, made = Path(job["folder"]), bpy.context.scene, []
    folder.mkdir(parents=True, exist_ok=True)
    prof = project.profile("preview")
    prof.update(size=[job.get("tile", 256)] * 2, samples=12, motion_blur=False, bloom=False, reflections=False)
    render.setup(prof)
    sc.timeline_markers.clear()
    sky = sc.world
    for who, fig in film.figures.items():
        if job.get("actor") and who != job["actor"]:
            continue
        for f, name, cam in shot_faces(film, who):
            sc.frame_set(f)
            sc.camera = cam
            made.append([who, f"in the film, frame {f} {name}", str(folder / f"{who}_film_{f:05d}.png")])
            snap(made[-1][2])
        studio = fig_studio(fig, sc)
        k = fig.scale * fig.map.height
        eye = AWAY + V((0, 0, .875 * k))
        views = {"front": (0, .9), "three quarter": (38, .9), "profile": (90, .9)}
        if fig.face is not None:
            for i, e in enumerate(skins.EXPRESSIONS):
                fig.face["expr"] = i
                aim(studio, eye, 0, .9 * k)
                fig.show(Pose(AWAY))
                made.append([who, e, str(folder / f"{who}_expr_{i:02d}.png")])
                snap(made[-1][2])
            fig.face["expr"] = skins.EXPRESSIONS.index("smile")
        for n, (a, dist) in views.items():
            fig.show(Pose(AWAY))
            aim(studio, eye, a, dist * k)
            made.append([who, n, str(folder / f"{who}_view_{n.replace(' ', '_')}.png")])
            snap(made[-1][2])
        for n, p in bends().items():
            fig.show(p)
            aim(studio, AWAY + V((0, 0, .5 * k)), 35, 2.1 * k)
            made.append([who, n, str(folder / f"{who}_bend_{n.replace(' ', '_')}.png")])
            snap(made[-1][2])
        for o in studio:
            bpy.data.objects.remove(o)
        for o in fig.meshes:                                               # leave the studio to the next actor
            o.hide_render = True
        sc.world = sky
    return made


def shot_faces(film, who):
    """One frame of every shot in which the actor's head is well on screen, seen by the film's own camera with a crop on the head."""
    out = []
    for i, s in enumerate(film.p.shots):
        best = None
        for f in range(s.first, s.last + 1, 3):
            if film.actors[who].stage(f) != s.stage:
                continue
            head, m = film.anchors[who, f]["head"], film.director.on_screen(f, film.anchors[who, f]["head"])
            if m[2] > .3 and .1 < m[0] < .9 and .1 < m[1] < .9 and (best is None or abs(m[0] - .5) + abs(m[1] - .5) < best[0]):
                best = (abs(m[0] - .5) + abs(m[1] - .5), f, head, m)
        if best:
            _, f, head, m = best
            cd = bpy.data.cameras.new("Face crop")
            cam = link(bpy.data.objects.new("Face crop", cd), "Cameras")
            pos, q, _, _ = film.director.world(f)
            d = head - pos
            cam.location, cam.rotation_mode, cam.rotation_quaternion = pos, "QUATERNION", d.to_track_quat("-Z", "Y")
            cd.lens, cd.clip_start = 36 * d.length / (.62 * film.actors[who].height), .03
            out.append((f, s.id, cam))
    return out


def fig_studio(fig, sc):
    """A plain, even light and a grey ground round one figure, far away from the sets."""
    for o in [*fig.meshes, fig.rig]:
        o.animation_data_clear()
        o.hide_render = o.hide_viewport = False
    grey = bpy.data.worlds.get("Studio") or bpy.data.worlds.new("Studio")
    back = node_of(grey.node_tree, "BACKGROUND")
    back.inputs["Color"].default_value, back.inputs["Strength"].default_value = (.17, .18, .21, 1), 1.0
    sc.world = grey
    cam = link(bpy.data.objects.new("Studio camera", bpy.data.cameras.new("Studio camera")), "Cameras")
    cam.data.lens = 60
    sun = light("Studio sun", "Lights", "sun", (0, 0, 9), 4.2, (1, 1, 1), 6)
    sun.rotation_euler = V((.4, 1, -.8)).to_track_quat("-Z", "Y").to_euler()
    soft = light("Studio fill", "Lights", "sun", (0, 0, 9), 1.6, (1, 1, 1), 40, shadow=False)
    soft.rotation_euler = V((-.8, .6, -.3)).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    return [cam, sun, soft]


def aim(studio, target, angle, dist):
    a = math.radians(angle)
    cam = studio[0]
    cam.location = target + V((math.sin(a), -math.cos(a), .12)) * dist
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam


def bends():
    """Poses that show gaps at elbows, knees and waist at once."""
    out = {}
    p = Pose(AWAY)
    p.hand = {"L": ("fk", 90, 10, 90, 0), "R": ("fk", 150, 25, 60, 0)}
    p.chest = [18, 20, 0]
    p.foot = {"L": (AWAY + V((.12, -.45, .25)), 0, 10), "R": (AWAY + V((-.12, .1, 0)), 0, 0)}
    out["arms and step"] = p
    p = Pose(AWAY)
    p.hips = [0, -.1, -.35]
    p.chest, p.hip = [38, 0, 0], [12, 0, 0]
    p.hand = {"L": ("fk", 45, 6, 110, 0), "R": ("fk", 45, 6, 110, 0)}
    p.foot = {"L": (AWAY + V((.13, 0, 0)), 6, 0), "R": (AWAY + V((-.13, 0, 0)), -6, 0)}
    p.head = [-30, 0, 0]
    out["deep crouch"] = p
    return out


def variants(job):
    """The same frame four times: as it is, without depth of field, without bloom and without motion blur. Comparing them shows which one softens the picture."""
    sc, folder, made = bpy.context.scene, Path(job["folder"]), []
    folder.mkdir(parents=True, exist_ok=True)
    render.setup(job["profile"])
    f = job["frame"]
    for name in ("as rendered", "no depth of field", "no bloom", "no motion blur"):
        sc.frame_set(f)
        cam = sc.camera.data
        old = cam.dof.use_dof, sc.render.use_compositing, sc.render.use_motion_blur
        if name == "no depth of field":
            cam.dof.use_dof = False
        elif name == "no bloom":
            sc.render.use_compositing = False
        elif name == "no motion blur":
            sc.render.use_motion_blur = False
        made.append([name, str(folder / f"{name.replace(' ', '_')}_{f:05d}.png")])
        snap(made[-1][1])
        cam.dof.use_dof, sc.render.use_compositing, sc.render.use_motion_blur = old
    return made


def inspect(job):
    """What is in a rig file: collections, settings, driver targets, which adapter fits."""
    from . import rigs
    fresh_scene()
    c, rig = rigs.load(Path(job["file"]), job.get("collection"))
    bpy.context.scene.collection.children.link(c)
    bpy.context.view_layer.update()
    out = rigs.report(c, rig)
    out["adapter"] = "woodplank" if not out["missing_for_woodplank"] else "map (write a bone map)"
    if out["adapter"] == "woodplank":
        value, off = rigs.answers(rig)
        out["fk_when_switch_is"], out["fk_error_rad"] = value, round(off, 4)
    out["bone_names"] = [b.name for b in rig.data.bones if not b.name.startswith(("MCH", "WGT"))][:400]
    return out


def hello(job):
    """Doctor: does this Blender start, know what we need, and render?"""
    out = {"python": __import__("sys").version.split()[0], "background": bpy.app.background, "engines": []}
    sc = bpy.context.scene
    for e in ("BLENDER_EEVEE", "CYCLES", "BLENDER_WORKBENCH"):
        try:
            sc.render.engine = e
            out["engines"].append(e)
        except TypeError:
            pass
    out["compositor"] = hasattr(sc, "compositing_node_group")
    out["slotted_actions"] = hasattr(bpy.types.Action, "slots")
    if job.get("render"):
        sc.render.engine = "BLENDER_EEVEE"
        sc.render.resolution_x = sc.render.resolution_y = 64
        sc.eevee.taa_render_samples = 4
        if hasattr(sc.render.image_settings, "media_type"):
            sc.render.image_settings.media_type = "IMAGE"
        sc.render.image_settings.file_format = "PNG"
        sc.render.use_file_extension = False
        snap(job["render"])
        out["rendered"] = png.size_if_complete(job["render"]) == (64, 64)
        os.remove(job["render"])
    return out
