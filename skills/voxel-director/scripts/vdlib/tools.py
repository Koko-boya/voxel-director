"""Finding and starting the programs this toolkit needs. Arguments always travel as lists, never through a shell, so odd file names are harmless."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import SCRIPTS, UserError

TESTED_BLENDER = ("5.2",)
LOCAL = Path(".voxel-director") / "local.json"


def local_settings(root):
    """Paths that belong to this computer; kept out of project.json."""
    try:
        return json.loads((Path(root) / LOCAL).read_text(encoding="utf-8")) if root else {}
    except (OSError, ValueError):
        return {}


def blender_candidates(root=None, given=None):
    """(path, where it came from) in order of preference."""
    exe = "blender.exe" if os.name == "nt" else "blender"
    if given:
        yield given, "--blender"
        return
    for name in ("VOXEL_DIRECTOR_BLENDER", "BLENDER_EXE"):
        if os.environ.get(name):
            yield os.environ[name], f"${name}"
    if local_settings(root).get("blender"):
        yield local_settings(root)["blender"], str(LOCAL)
    if shutil.which("blender"):
        yield shutil.which("blender"), "PATH"
    if os.name == "nt":
        spots = [os.path.join(os.environ.get(v, ""), "Blender Foundation", "Blender*", exe) for v in ("ProgramFiles", "ProgramW6432") if os.environ.get(v)]
    elif sys.platform == "darwin":
        spots = ["/Applications/Blender*.app/Contents/MacOS/Blender", os.path.expanduser("~/Applications/Blender*.app/Contents/MacOS/Blender")]
    else:
        spots = ["/usr/bin/blender", "/snap/bin/blender", "/usr/local/bin/blender", os.path.expanduser("~/blender*/blender"), "/opt/blender*/blender"]
    found = {p for s in spots for p in glob.glob(s)}
    for p in sorted(found, key=lambda p: [int(n) for n in re.findall(r"\d+", p)], reverse=True):
        yield p, "usual install folder"


def find_blender(root=None, given=None):
    tried = []
    for path, source in blender_candidates(root, given):
        p = Path(os.path.expanduser(str(path).strip('"')))
        if p.is_dir():
            p = p / ("blender.exe" if os.name == "nt" else "blender")
        if p.is_file():
            return str(p), source
        tried.append(f"{source}: {path}")
    raise UserError("Blender was not found." + (f" Tried {'; '.join(tried)}." if tried else ""),
                    "Install Blender 5.2 LTS from blender.org, then either add it to PATH, set VOXEL_DIRECTOR_BLENDER to the program file, or pass --blender <file>.")


def find(name):
    given = os.environ.get(f"VOXEL_DIRECTOR_{name.upper()}")
    path = given or shutil.which(name)
    if not path or (given and not Path(given).is_file()):
        raise UserError(f"{name} was not found.", f"Install FFmpeg (ffmpeg and ffprobe come together) from ffmpeg.org or your package manager, and make sure `{name} -version` works in a new terminal.")
    return path


def quiet(cmd, timeout=120, **kw):
    """Run and capture. Returns the finished process."""
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    return subprocess.run([str(c) for c in cmd], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, **flags, **kw)


def version_of(path, args=("-version",)):
    try:
        out = quiet([path, *args], 60).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"(?:version|Blender)\s+n?([0-9][\w.\-]*)", out)
    return m[1] if m else None


def blender_command(blender, job_file, blend=None):
    """Headless, factory settings, embedded scripts off: nothing of the creator's Blender setup is used or changed."""
    cmd = [blender, "--background", "--factory-startup", "--disable-autoexec"]
    if blend:
        cmd.append(str(blend))
    return cmd + ["--python-exit-code", "9", "--python", str(SCRIPTS / "vdblend" / "entry.py"), "--", str(job_file)]


def blender_env():
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"                                   # the skill folder may be read-only and stays clean
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    return env


def start_blender(blender, job_file, log, blend=None):
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}     # Ctrl+C reaches only us; the child then ends after its frame
    out = open(log, "wb")
    try:                                                                   # the open stdin tells the child that we are still here; it stops by itself when we are gone
        return subprocess.Popen(blender_command(blender, job_file, blend), stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT, env=blender_env(), **flags)
    finally:
        out.close()


def running(pid):
    """Is a process with this number alive?"""
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))                         # query only
        if not h:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return code.value == 259
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def tail(log, n=25):
    try:
        lines = Path(log).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    keep = [x for x in lines if x.strip() and not x.startswith(("Fra:", "Saved:", "Time:"))]
    return "\n".join(keep[-n:])
