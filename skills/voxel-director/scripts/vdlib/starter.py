"""Creates a project folder from a template. Existing files are never overwritten."""
import json
import re
import shutil
from pathlib import Path

from . import ASSETS, UserError, config, media

TEMPLATES = ASSETS / "templates"


def available():
    out = {}
    for d in sorted(TEMPLATES.iterdir()):
        if (d / config.NAME).is_file():
            p = json.loads((d / config.NAME).read_text(encoding="utf-8"))
            out[d.name] = f"{p['picture'][0]} x {p['picture'][1]}, {p['fps']} fps, {p['duration']} s: {p.get('notes', '').split('. ')[0]}"
    return out


def init(root, template="demo", title=None, fps=None, duration=None, size=None):
    root, src = Path(root).resolve(), TEMPLATES / template
    if not (src / config.NAME).is_file():
        raise UserError(f"There is no template {template!r}", f"Templates: {', '.join(available())}")
    files = [f for f in src.rglob("*") if f.is_file()]
    there = [f.relative_to(src).as_posix() for f in files if (root / f.relative_to(src)).exists()]
    if there:
        raise UserError(f"{root} already has {', '.join(there)}; nothing was written.", "Choose a new folder, or edit the project that is there.")
    text = (src / config.NAME).read_text(encoding="utf-8")
    try:                                                                   # plain replacements keep the file's layout and comments readable
        if title:
            text = _set(text, "title", json.dumps(title, ensure_ascii=False))
        if fps:
            text = _set(text, "fps", fps if re.fullmatch(r"\d+(\.\d+)?", fps) else json.dumps(fps))
        k = 1.0
        if duration:
            k = float(duration) / float(re.search(r'"duration"\s*:\s*([\d.]+)', text)[1])
            if not k > 0:
                raise ValueError(duration)
            text = _set(text, "duration", f"{float(duration):g}")
            text = re.sub(r'("(?:start|end|t)"\s*:\s*)([\d.]+)', lambda m: m[1] + _times(m[2], k), text)       # shots, actions, effects and words keep their places in the story
        if size:
            w, h = re.fullmatch(r"(\d+)[xX](\d+)", size).groups()
            text = _set(text, "picture", f"[{w}, {h}]", r"\[[^\]]*\]")
    except (AttributeError, ValueError):
        raise UserError(f"--size {size} or --duration {duration} cannot be read", "Examples: --size 1920x1080 --duration 12.5") from None
    root.mkdir(parents=True, exist_ok=True)
    made = []
    for f in files:
        goal = root / f.relative_to(src)
        goal.parent.mkdir(parents=True, exist_ok=True)
        if f.name == config.NAME and f.parent == src:
            goal.write_text(text, encoding="utf-8")
        elif f.name == "cues.csv" and k != 1:
            goal.write_text(_stretch(f.read_text(encoding="utf-8"), k), encoding="utf-8")
        else:
            shutil.copyfile(f, goal)
        made.append(goal)
    if not (root / ".gitignore").exists():
        (root / ".gitignore").write_text("# made again by Voxel Director\n/build/\n/render/\n/preview/\n/qa/\n/export/\n/.voxel-director/\n", encoding="utf-8")
        made.append(root / ".gitignore")
    return made


def _times(text, k):
    return f"{round(float(text) * k, 3):g}"


def _stretch(table, k):
    """A cue table with all its times multiplied; comments and other columns stay as they are."""
    out, head = [], None
    for line in table.splitlines():
        cells = line.split(",")
        if head is None and not line.startswith("#"):
            head = [c.strip() for c in cells]
        elif head and line.strip() and not line.startswith("#"):
            for i, name in enumerate(head):
                if name in ("start", "emphasis", "end") and i < len(cells) and cells[i].strip():
                    cells[i] = _times(cells[i], k)
        out.append(",".join(cells))
    return "\n".join(out) + "\n"


def _set(text, key, value, old=r"\"(?:[^\"\\]|\\.)*\"|[\d./]+"):
    new, n = re.subn(rf'("{key}"\s*:\s*)(?:{old})', lambda m: m[1] + value, text, count=1)
    if not n:
        raise ValueError(key)
    return new


def clicks(root, times=None, file="clicks.wav"):
    """The test sound of a project: one tick on the emphasis of every cue, or at the given seconds."""
    p = config.load(root)
    if times is None:
        times = [float((c.f_emphasis - 1) / p.fps) for c in p.cues]
    if not times:
        raise UserError("There are no cues to click on.", "Give times: --at 0.5,1.0,2.25")
    goal = p.root / file
    if goal.exists():
        raise UserError(f"{goal} exists already; nothing was written.", "Choose another name with --out.")
    return media.click_track(goal, times, float(p.frames / p.fps)), times
