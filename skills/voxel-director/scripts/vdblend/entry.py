"""Starts one job inside Blender: blender --background [file.blend] --python entry.py -- job.json      (vd.py writes the job file)"""
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

gone = threading.Event()


def watch():
    """The program that started us keeps our input open. When it ends, for whatever reason, we stop after the current frame."""
    try:
        while os.read(0, 4096):                                            # the plain descriptor: sys.stdin would hold a lock when Blender closes
            pass
    except OSError:
        pass
    gone.set()


def alive():
    time.sleep(.001)
    return not gone.is_set()


def main():
    job = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text(encoding="utf-8"))
    threading.Thread(target=watch, daemon=True).start()
    import bpy
    from vdlib import UserError, config, manifest
    result = {"ok": True, "blender": bpy.app.version_string}
    try:
        kind = job["job"]
        if kind in ("build", "check", "faces"):
            project = config.load(job["project"]).check()
        if kind == "build":
            from vdblend import film
            made = film.make(project)
            result["part"] = film.save(made, Path(job["target"]), job["key"])
            result["notes"] = made.notes
        elif kind == "render":
            from vdblend import render
            result["rendered"] = render.frames(job, alive)
        elif kind == "check":
            from vdblend import checks
            result["found"] = checks.run(project, job)
        elif kind == "faces":
            from vdblend import proofs
            result["pictures"] = proofs.faces(project, job)
        elif kind == "sharp":
            from vdblend import proofs
            result["pictures"] = proofs.variants(job)
        elif kind == "rig":
            from vdblend import proofs
            result["rig"] = proofs.inspect(job)
        elif kind == "hello":
            from vdblend import proofs
            result.update(proofs.hello(job))
        else:
            raise ValueError(f"unknown job {kind!r}")
    except UserError as e:
        result = {"ok": False, "error": str(e), "fix": e.fix}
    except Exception as e:
        traceback.print_exc()
        result = {"ok": False, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-3000:]}
    manifest.write_json(job["result"], result)
    print("RESULT", "ok" if result["ok"] else result["error"], flush=True)


main()
