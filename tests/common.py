"""Shared by the tests: where the skill is, and small projects to break on purpose."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(os.environ.get("VOXEL_DIRECTOR_SKILL", ROOT / "skills" / "voxel-director"))       # point this at an extracted release to test it instead
VD = SKILL / "scripts" / "vd.py"
sys.path.insert(0, str(SKILL / "scripts"))

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def blender():
    """The Blender for the slow tests, or None. They only run when VOXEL_DIRECTOR_TEST_BLENDER=1."""
    if os.environ.get("VOXEL_DIRECTOR_TEST_BLENDER") != "1":
        return None
    from vdlib import UserError, tools
    try:
        return tools.find_blender()[0]
    except UserError:
        return None


SMALL = {
    "schema": 1, "title": "Small", "fps": 24, "duration": 2, "picture": [320, 320], "cues": "cues.csv",
    "stages": [{"id": "a", "set": "flat"}, {"id": "b", "set": "flat"}],
    "cast": [{"id": "ada", "look": "ember", "stage": "a", "at": [0, 0, 0]}],
    "placements": {"mid": {"stage": "a", "at": [0, 1, 2.0], "cell": 0.08}, "far": {"stage": "b", "at": [0, 1, 1]}},
    "shots": [{"id": "one", "start": 0, "stage": "a", "camera": {"move": "dolly", "from": [-0.7, -5, 1.5], "to": [0.7, -5, 1.5], "aim": [0, 0, 1.5]}}],
}
CUES = "id,text,start,emphasis,end,placement,status\nhey,HEY,0.5,0.75,1.5,mid,verified\n"


class Folder:
    """A temporary project folder with a space in its name."""

    def __init__(self, project=None, cues=CUES, **changes):
        self.data, self.cues = {**json.loads(json.dumps(project or SMALL)), **changes}, cues

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="vd test ")
        root = Path(self.tmp.name) / "my film"
        root.mkdir()
        (root / "project.json").write_text(json.dumps(self.data), encoding="utf-8")
        if self.cues is not None:
            (root / "cues.csv").write_text(self.cues, encoding="utf-8")
        return root

    def __exit__(self, *_):
        self.tmp.cleanup()


def vd(*args, cwd=None, env=None, timeout=600):
    """Run the CLI like a user does. Returns (exit code, text)."""
    r = subprocess.run([sys.executable, str(VD), *map(str, args)], cwd=cwd, env={**os.environ, **(env or {})}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def words(problems):
    return " | ".join(f"{level} {where} {message} {fix}" for level, where, message, fix in problems)
