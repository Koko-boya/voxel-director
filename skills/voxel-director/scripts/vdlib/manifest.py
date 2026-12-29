"""What a build or a render was made from. Frames are kept only while every one of these inputs is unchanged.

build key   = the project file (without title and notes), the cue file, every asset, the toolkit's own code and the Blender version
render key  = build key + picture size, samples and the other settings of a quality profile
Each render key has its own folder, so changed inputs never mix with old frames and old work is never overwritten.
"""
import hashlib
import json
import os
from pathlib import Path

from . import SCRIPTS, VERSION, png

SCENE_KEYS = ("fps", "duration", "picture", "safe_area", "loop", "seed", "style", "textures", "cast", "stages", "placements", "joins", "shots", "actions", "effects")
PIXEL_KEYS = ("size", "samples", "engine", "motion_blur", "reflections", "bloom")


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                return h.hexdigest()
            h.update(b)


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)


def code_sha():
    """The scripts that decide what a picture looks like. Line ends are normalised, so a Windows checkout and a Linux one agree."""
    files = sorted((SCRIPTS / "vdblend").glob("*.py")) + [SCRIPTS / "vdlib" / n for n in ("timing.py", "glyphs.py", "skins.py", "textures.py", "spec.py", "cues.py", "config.py", "png.py")]
    return sha("\n".join(f"{p.name}:{sha(p.read_bytes().replace(chr(13).encode(), b''))}" for p in files))


def inputs(project, blender_version):
    strip = lambda d: {k: strip(v) for k, v in d.items() if not str(k).startswith("_")} if isinstance(d, dict) else [strip(v) for v in d] if isinstance(d, list) else d
    out = {"toolkit": VERSION, "code": code_sha(), "blender": blender_version, "scene": sha(canonical(strip({k: project.data[k] for k in SCENE_KEYS}))),
           "cues": sha(canonical([[c.id, c.text, c.f_start, c.f_emphasis, c.f_last, c.placement, c.style] for c in project.cues])),
           "assets": {k: file_sha(p) for k, p in sorted(project.assets.items()) if not k.startswith(("audio", "cues"))}}
    out["key"] = sha(canonical(out))[:16]
    return out


def render_key(build_key, profile):
    return sha(canonical([build_key, {k: profile[k] for k in PIXEL_KEYS}]))[:12]


def changed(old, new):
    """Which inputs differ, in words."""
    names = {"toolkit": "toolkit version", "code": "toolkit code", "blender": "Blender version", "scene": "project.json", "cues": "cue table"}
    out = [names[k] for k in names if old.get(k) != new.get(k)]
    a, b = old.get("assets", {}), new.get("assets", {})
    return out + [f"asset {k}" for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + f".{os.getpid()}.part")
    part.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    os.replace(part, path)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def frame_name(f):
    return f"f_{f:05d}.png"


def frames_done(folder, first, last, size):
    """Frames that are complete: every PNG chunk intact and the picture has the right size. Half-written files do not count."""
    return [f for f in range(first, last + 1) if png.size_if_complete(Path(folder) / frame_name(f)) == tuple(size)]


def spans(frames):
    """[1, 2, 3, 7, 8] -> [[1, 3], [7, 8]]"""
    out = []
    for f in sorted(frames):
        if out and f == out[-1][1] + 1:
            out[-1][1] = f
        else:
            out.append([f, f])
    return out
