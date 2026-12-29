"""Renders frames of a built film: each picture is written beside its place and moved there when it is whole, so a stopped render leaves only complete frames."""
import os
import time
from pathlib import Path

import bpy

from vdlib import manifest


def setup(profile):
    sc = bpy.context.scene
    r, e = sc.render, sc.eevee
    r.resolution_x, r.resolution_y, r.resolution_percentage, r.use_border = *profile["size"], 100, False
    if hasattr(r.image_settings, "media_type"):
        r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGB"
    r.use_motion_blur = bool(profile["motion_blur"])
    r.use_file_extension = False
    if profile["engine"] == "cycles":
        r.engine = "CYCLES"
        sc.cycles.samples, sc.cycles.use_denoising = profile["samples"], True
        r.use_persistent_data = True
    elif profile["engine"] == "workbench":
        r.engine = "BLENDER_WORKBENCH"
        sc.display.shading.light, sc.display.shading.color_type = "STUDIO", "TEXTURE"
    else:
        r.engine = "BLENDER_EEVEE"
        e.taa_render_samples = profile["samples"]
        e.use_raytracing = bool(profile["reflections"])
        if profile["reflections"]:
            e.ray_tracing_options.resolution_scale = "1" if profile["samples"] >= 24 else "2"
        else:
            for o in bpy.data.objects:
                if o.type == "LIGHT_PROBE":
                    o.animation_data_clear()
                    o.hide_render = True
    if not profile["bloom"]:
        r.use_compositing = False


def frames(job, alive):
    folder, sc = Path(job["folder"]), bpy.context.scene
    if sc.get("vd_key") != job["build"]:
        raise RuntimeError(f"the .blend belongs to build {sc.get('vd_key')}, the job to {job['build']}")
    setup(job["profile"])
    n, t0 = 0, time.time()
    for a, z in job["spans"]:
        for f in range(a, z + 1):
            if not alive():
                print(f"STOPPED after {n} frames", flush=True)
                return n
            goal = folder / manifest.frame_name(f)
            part = folder / f".{manifest.frame_name(f)}.{os.getpid()}.part"
            t = time.time()
            sc.frame_set(f)
            sc.render.filepath = str(part)
            bpy.ops.render.render(write_still=True)
            os.replace(part, goal)
            n += 1
            print(f"FRAME {f} {time.time() - t:.2f}", flush=True)
    print(f"DONE {n} {time.time() - t0:.1f}", flush=True)
    return n
