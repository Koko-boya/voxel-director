"""Looks at what this computer offers. It installs nothing, writes nothing to a project and changes no preferences."""
import importlib.util
import os
import platform
import re
import shutil
import sys
import tempfile
from pathlib import Path

from . import SKILL, VERSION, UserError, manifest, tools


def look(root=None, blender=None, render=False):
    """[(status, name, what was found, fix)] with status ok, missing, warning, or optional."""
    out = []
    v = sys.version_info
    out.append(("ok" if v >= (3, 9) else "missing", "Python (host)", f"{platform.python_version()} at {sys.executable}", "" if v >= (3, 9) else "Install Python 3.9 or newer."))
    for n in ("ffmpeg", "ffprobe"):
        try:
            p = tools.find(n)
            ver = tools.version_of(p)
            out.append(("ok" if ver else "missing", n, f"{ver or 'does not start'} at {p}", "" if ver else f"Reinstall FFmpeg; `{n} -version` must work."))
        except UserError as e:
            out.append(("missing", n, str(e), e.fix))
    have_x264 = False
    if shutil.which("ffmpeg"):
        try:
            have_x264 = b"libx264" in tools.quiet([tools.find("ffmpeg"), "-hide_banner", "-encoders"], 60).stdout
        except (OSError, UserError):
            pass
        out.append(("ok" if have_x264 else "missing", "H.264 encoder", "libx264 is available" if have_x264 else "this FFmpeg has no libx264", "" if have_x264 else "Use a full FFmpeg build."))
    try:
        exe, source = tools.find_blender(root, blender)
        ver = tools.version_of(exe, ("--version",))
        num = tuple(int(x) for x in re.findall(r"\d+", ver or "")[:2])
        if not ver:
            out.append(("missing", "Blender", f"{exe} does not answer to --version", "Point --blender at the Blender program itself."))
        elif num < (5, 0):
            out.append(("missing", "Blender", f"{ver} at {exe}", "This toolkit needs the animation and compositor API of Blender 5. Install 5.2 LTS."))
        else:
            tested = ".".join(map(str, num)) in tools.TESTED_BLENDER
            out.append(("ok" if tested else "warning", "Blender", f"{ver} at {exe} (found through {source})", "" if tested else f"Only {', '.join(tools.TESTED_BLENDER)} was tested. Make a short preview before a long render."))
            if render:
                out += trial(exe)
    except UserError as e:
        out.append(("missing", "Blender", str(e), e.fix))
    if importlib.util.find_spec("cv2") and importlib.util.find_spec("numpy"):
        out.append(("ok", "OpenCV (optional)", "motion curves can be measured", ""))
    else:
        out.append(("optional", "OpenCV (optional)", "not installed: `review --motion` is skipped, everything else works", "pip install opencv-python-headless (into the host Python, not into Blender)"))
    out.append(("ok", "Voxel Director", f"{VERSION} at {SKILL}", ""))
    if root:
        root = Path(root)
        if root.exists():
            free = shutil.disk_usage(root).free / 1e9
            can = os.access(root, os.W_OK)
            out.append(("ok" if can and free > 2 else "warning", "Project folder", f"{root.resolve()}, {free:.0f} GB free" + ("" if can else ", not writable"), "" if can and free > 2 else "Choose a folder you can write to with a few GB free."))
    return out


def trial(exe):
    """A 64 x 64 test render in the system's temporary folder: the only honest proof that this machine can render headless."""
    with tempfile.TemporaryDirectory(prefix="voxel-director-") as d:
        d = Path(d)
        job, result = d / "job.json", d / "result.json"
        manifest.write_json(job, {"job": "hello", "result": str(result), "render": str(d / "test.png")})
        run = tools.start_blender(exe, job, d / "log.txt")
        run.wait()
        r = manifest.read_json(result) or {}
        if not r.get("ok"):
            return [("missing", "Test render", (r.get("error") or tools.tail(d / "log.txt", 4)).replace("\n", " | "), "EEVEE needs a GPU driver with OpenGL 4.3, Vulkan or Metal. On a machine without one, set \"engine\": \"cycles\" in the quality profiles.")]
        return [("ok" if r.get("rendered") else "missing", "Test render", f"64 x 64 with EEVEE; Blender's own Python {r['python']}; engines {', '.join(r['engines'])}", "" if r.get("rendered") else "See the text above.")]


def ready(found):
    return not any(s == "missing" for s, *_ in found)


def text(found):
    mark = {"ok": "ok      ", "missing": "MISSING ", "warning": "warning ", "optional": "optional"}
    return "\n".join(f"  {mark[s]} {n}: {t}" + (f"\n           fix: {fix}" if fix else "") for s, n, t, fix in found)
