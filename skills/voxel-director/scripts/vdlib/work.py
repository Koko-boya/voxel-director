"""Building and rendering a project: what is up to date, what must be made again, and how a stopped run goes on.

project folder/
  project.json, cues.csv, your music, skins ...   yours; only `init` writes them, and never over an existing file
  build/       scene.blend, manifest.json (what it was made from), timeline.json (cuts, cues, camera)
  render/      one folder per profile and fingerprint, frames f_00001.png ... and run.json
  preview/     short videos and contact sheets      qa/  reports      export/  deliveries
  .voxel-director/   job files, logs, paths of this computer
"""
import os
import re
import shutil
import time
from pathlib import Path

from . import UserError, config, manifest, media, sheets, spec, timing, tools
from .png import Picture

STOPPED = 130


def say(*text):
    print(*text, flush=True)


def stamp():
    return time.strftime("%Y%m%d-%H%M%S")


def aside(path, folder="previous"):
    """Move an existing file out of the way instead of overwriting it."""
    path = Path(path)
    if not path.exists():
        return None
    goal = path.parent / folder / f"{path.stem}_{stamp()}{path.suffix}"
    n = 1
    while goal.exists():
        n += 1
        goal = goal.with_name(f"{path.stem}_{stamp()}_{n}{path.suffix}")
    goal.parent.mkdir(parents=True, exist_ok=True)
    os.replace(path, goal)
    return goal


class Lock:
    """One building or rendering program per project."""

    def __init__(self, path):
        self.path = Path(path)

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    pid = int(self.path.read_text() or 0)
                except (OSError, ValueError):
                    pid = 0
                if pid and tools.running(pid):
                    raise UserError(f"Another Voxel Director program (process {pid}) is already working on this project.", "Wait for it, or stop it first.") from None
                self.path.unlink(missing_ok=True)                          # left behind by a program that is gone
        raise UserError(f"{self.path} cannot be created", "")

    def __exit__(self, *_):
        self.path.unlink(missing_ok=True)


class Work:
    def __init__(self, root, blender=None):
        self.p = config.load(root)
        self.root = self.p.root
        self.home, self.dir = self.root / ".voxel-director", self.root / "build"
        self.blend, self.note = self.dir / "scene.blend", self.dir / "manifest.json"
        self._given, self._blender, self._inputs = blender, None, None
        self.name = media.clean_name(self.p["title"])

    # ------------------------------------------------------------ inputs
    @property
    def blender(self):
        if not self._blender:
            exe, _ = tools.find_blender(self.root, self._given)
            v = tools.version_of(exe, ("--version",))
            if not v:
                raise UserError(f"{exe} did not answer to --version", "Check that this file is Blender itself.")
            if tuple(int(n) for n in re.findall(r"\d+", v)[:2]) < (5, 0):
                raise UserError(f"Blender {v} is too old for this toolkit", "Use Blender 5.2 LTS, the version it was tested with.")
            self._blender = exe, v
        return self._blender

    @property
    def inputs(self):
        if not self._inputs:
            self._inputs = manifest.inputs(self.p.check(), self.blender[1])
        return self._inputs

    @property
    def key(self):
        return self.inputs["key"]

    def state(self):
        """(up to date?, reasons in words)"""
        old = manifest.read_json(self.note)
        if not old or not self.blend.is_file():
            return False, ["not built yet"]
        why = manifest.changed(old["inputs"], self.inputs)
        if not why and manifest.file_sha(self.blend) != old["blend"]:
            why = ["scene.blend was edited by hand"]
        return not why, why

    # ------------------------------------------------------------ Blender jobs
    def job(self, kind, wait=True, blend=None, tag="", **more):
        """Start one background Blender. Returns its result, or the running process with wait=False."""
        jobs, logs = self.home / "jobs", self.home / "logs"
        jobs.mkdir(parents=True, exist_ok=True)
        logs.mkdir(parents=True, exist_ok=True)
        name = f"{kind}{tag}"
        file, result, log = jobs / f"{name}.json", jobs / f"{name}.result.json", logs / f"{name}.log"
        result.unlink(missing_ok=True)
        manifest.write_json(file, {"job": kind, "project": str(self.root), "result": str(result), **more})
        run = tools.start_blender(self.blender[0], file, log, blend)
        run.result_file, run.log_file = result, log
        if not wait:
            return run
        try:
            run.wait()
        except KeyboardInterrupt:
            run.stdin.close()
            run.wait()
            raise
        return self.answer(run)

    @staticmethod
    def answer(run):
        r = manifest.read_json(run.result_file)
        if r and r.get("ok"):
            return r
        if r:
            raise UserError(r["error"], r.get("fix") or f"The full log is {run.log_file}", 2 if "fix" in r else 1)
        raise UserError(f"Blender ended early (exit code {run.returncode}).\n{tools.tail(run.log_file, 12)}", f"The full log is {run.log_file}", 1)

    def build(self, force=False):
        fresh, why = self.state()
        if fresh and not force:
            say(f"Scene is up to date ({self.key}).")
            return False
        with Lock(self.home / "lock"):
            t = time.time()
            self.dir.mkdir(parents=True, exist_ok=True)
            old = manifest.read_json(self.note)
            if self.blend.is_file() and (not old or manifest.file_sha(self.blend) != old["blend"]):
                say(f"build/scene.blend was changed outside this toolkit; it is kept as {aside(self.blend, 'edited').relative_to(self.root)}")
            say(f"Building the scene: {', '.join(why) or 'asked for'} ...")
            r = self.job("build", key=self.key, target=str(self.blend))
            os.replace(r["part"], self.blend)
            manifest.write_json(self.note, {"inputs": self.inputs, "blend": manifest.file_sha(self.blend), "blender": self.blender[1], "written": stamp()})
            for n in r["notes"]:
                say(f"  note: {n}")
            say(f"Scene {self.key} built in {time.time() - t:.1f} s.")
        return True

    # ------------------------------------------------------------ frames
    def run_folder(self, profile):
        q = self.p.profile(profile)
        return self.root / "render" / f"{profile}-{manifest.render_key(self.key, q)}", q

    def render(self, profile, frames=None, jobs=None):
        """Render what is missing. Complete frames of exactly this scene and these settings are kept."""
        self.build()
        folder, q = self.run_folder(profile)
        want = sorted(set(frames or range(1, self.p.frames + 1)))
        with Lock(self.home / "lock"):
            folder.mkdir(parents=True, exist_ok=True)
            for old in folder.glob(".f_*.part"):
                old.unlink()
            note = folder / "run.json"
            run = manifest.read_json(note) or {"profile": profile, "build": self.key, "settings": q, "wanted": [], "history": []}
            run["wanted"] = manifest.spans(sorted({f for a, z in run["wanted"] for f in range(a, z + 1)} | set(want)))
            done = set(manifest.frames_done(folder, 1, self.p.frames, q["size"]))
            todo = [f for f in want if f not in done]
            if not todo:
                self._close(note, run, folder, q, 0, None)
                say(f"All {len(want)} frames are already there ({folder.relative_to(self.root)}).")
                return folder, q
            jobs = max(1, min(jobs or q["jobs"], 8, len(todo)))
            say(f"Rendering {len(todo)} of {len(want)} frames at {q['size'][0]} x {q['size'][1]}, {q['samples']} samples" + (f", {jobs} Blenders" if jobs > 1 else "") + f" -> {folder.relative_to(self.root)}")
            run.update(status="running", pid=os.getpid())
            manifest.write_json(note, run)
            cut = [todo[len(todo) * i // jobs:len(todo) * (i + 1) // jobs] for i in range(jobs)]
            t0, stopped, kids = time.time(), False, []
            try:
                for i, part in enumerate(cut):
                    kids.append(self.job("render", wait=False, blend=self.blend, tag=f"-{profile}-{i}", build=self.key, folder=str(folder), profile=q, spans=manifest.spans(part)))
                shown = 0.0
                while any(k.poll() is None for k in kids):
                    time.sleep(.25)
                    if time.time() - shown > 10:
                        shown, n = time.time(), self._count(folder, todo)
                        if n:
                            left = (len(todo) - n) * (time.time() - t0) / n
                            say(f"  {n}/{len(todo)} frames, {(time.time() - t0) / n:.2f} s per frame, about {timing_words(left)} left")
            except KeyboardInterrupt:
                stopped = True
                say("Stopping after the current frame ...")
            finally:
                for k in kids:
                    try:
                        k.stdin.close()
                    except OSError:
                        pass
                for k in kids:
                    k.wait()
            n = self._close(note, run, folder, q, time.time() - t0, len(todo))
            if stopped:
                raise UserError(f"Interrupted. {n} complete frames are kept in {folder.relative_to(self.root)}.", "Run `vd.py resume` to go on.", STOPPED)
            for k in kids:
                self.answer(k)
            missing = sorted(set(want) - set(manifest.frames_done(folder, 1, self.p.frames, q["size"])))
            if missing:
                raise UserError(f"{len(missing)} frames are missing or damaged after the render, the first is {missing[0]}", "Run `vd.py resume`.", 1)
            took = time.time() - t0
            say(f"Rendered {len(todo)} frames in {timing_words(took)} ({took / len(todo):.2f} s per frame).")
        return folder, q

    @staticmethod
    def _count(folder, frames):
        return sum((folder / manifest.frame_name(f)).exists() for f in frames)

    def _close(self, note, run, folder, q, took, asked):
        done = manifest.frames_done(folder, 1, self.p.frames, q["size"])
        want = {f for a, z in run["wanted"] for f in range(a, z + 1)}
        run.update(status="complete" if want <= set(done) else "interrupted", done=manifest.spans(done), updated=stamp())
        run.pop("pid", None)
        if asked:
            run["history"] = (run["history"] + [{"at": stamp(), "frames": asked, "seconds": round(took, 1)}])[-20:]
        manifest.write_json(note, run)
        return len(done)

    def runs(self):
        """[(folder, run.json)] of every render folder, newest first."""
        out = [(d.parent, manifest.read_json(d)) for d in (self.root / "render").glob("*/run.json")]
        return sorted([r for r in out if r[1]], key=lambda r: r[1].get("updated", ""), reverse=True)

    def resume(self, jobs=None):
        open_ = []
        for folder, r in self.runs():
            done = set(manifest.frames_done(folder, 1, self.p.frames, r["settings"]["size"])) if r["build"] == self.key else set()
            want = {f for a, z in r["wanted"] for f in range(a, z + 1)}
            if r.get("status") != "complete" or (r["build"] == self.key and not want <= done):
                open_.append((folder, r, sorted(want)))
        if not open_:
            say("Nothing to resume: no interrupted render in this project.")
            return None
        for folder, r, want in open_:
            if r["build"] == self.key and folder == self.run_folder(r["profile"])[0]:
                say(f"Going on with {folder.name}.")
                return self.render(r["profile"], want, jobs)
        old = manifest.read_json(self.note, {}).get("inputs", {})
        why = manifest.changed(old, self.inputs) if old.get("key") == open_[0][1]["build"] else []
        raise UserError(f"The interrupted render {open_[0][0].name} belongs to an older version of the project" + (f" (changed since: {', '.join(why)})" if why else "") + ", so its frames cannot be mixed with new ones.",
                        "Start a new preview or render. The old frames stay where they are; `vd.py clean` lists them.")

    # ------------------------------------------------------------ previews
    def frames_from(self, a=None, z=None, shots=None):
        p = self.p
        if shots:
            ids = [s.id for s in p.shots]
            for s in shots:
                if s not in ids:
                    raise UserError(f"There is no shot {s!r}", f"Shots: {', '.join(ids)}")
            return [f for s in p.shots if s.id in shots for f in range(s.first, s.last + 1)]
        try:
            first = p.frame(a) if a is not None else 1
            last = min(p.frames, p.frame(z)) if z is not None else p.frames
        except ValueError as e:
            raise UserError(str(e), "Give a time in seconds (2.5) or a frame (f61).") from None
        if not 1 <= first <= last:
            raise UserError(f"The range {a} to {z} gives frames {first} to {last}, which is empty or outside the film (1 to {p.frames})", "")
        return list(range(first, last + 1))

    def preview(self, profile="preview", frames=None, jobs=None, tag="", sound=True):
        p = self.p
        frames = frames or list(range(1, p.frames + 1))
        folder, q = self.render(profile, frames, jobs)
        spans = manifest.spans(frames)
        whole = spans == [[1, p.frames]]
        name = f"{self.name}_{profile}_{self.key[:8]}" + ("" if whole else f"_f{frames[0]}-{frames[-1]}") + tag
        out = self.root / "preview" / f"{name}.mp4"
        if len(spans) > 1:                                                 # the loop seam, or shots that are apart: put the frames in order in a folder of our own
            order = self.home / "order"
            shutil.rmtree(order, ignore_errors=True)
            order.mkdir(parents=True)
            for i, f in enumerate(frames, 1):
                shutil.copyfile(folder / manifest.frame_name(f), order / manifest.frame_name(i))
            media.encode(order, out, p, 1, len(frames), q["crf"], False)
            shutil.rmtree(order)
        else:
            media.encode(folder, out, p, frames[0], frames[-1], q["crf"], sound)
        manifest.write_json(out.with_suffix(".json"), {"build": self.key, "profile": profile, "frames": frames[0] if whole or len(spans) == 1 else frames, "count": len(frames), "whole": whole, "size": q["size"], "sound": bool(p["audio"]) and sound and len(spans) == 1, "made": stamp()})
        pick = [frames[i - 1] for i in sheets.even_spread(len(frames), 12)]
        w, h = q["size"]
        tiles = []
        for f in pick:
            for b in media.raw_frames(folder, *_tile(w, h), first=f):
                tiles.append((Picture.from_rgb(*_tile(w, h), b), f"{f}  {timing.stamp(f, p.fps)}"))
                break
        sheet = sheets.grid(tiles, 4, f"{p['title']}  {profile}").save(out.with_suffix(".png"))
        say(f"Preview: {out}\nContact sheet: {sheet}")
        return out

    def videos(self, whole=True):
        """Previews and exports of the present scene, best first: [(file, note)]"""
        out = []
        for j in [*(self.root / "export").glob("*.json"), *(self.root / "preview").glob("*.json")]:
            n, v = manifest.read_json(j), j.with_suffix(".mp4")
            if n and v.is_file() and n.get("build") == self.key and (n.get("whole") or not whole):
                out.append((v, n))
        return sorted(out, key=lambda x: (x[1]["size"][0], x[1].get("made", "")), reverse=True)

    # ------------------------------------------------------------ approval and delivery
    def approval(self):
        a = manifest.read_json(self.root / "approval.json")
        return a if a and a.get("build") == self.key else None

    def approve(self, words, without_preview=False):
        if not words.strip():
            raise UserError("An approval needs the creator's own words.", 'For example: vd.py approve --note "Looks good, render it"')
        seen = self.videos()
        if not seen and not without_preview:
            raise UserError("There is no complete preview of the present scene, so there is nothing to approve yet.", "Run `vd.py preview` and show it first. If the creator has already ordered the full render, add --without-preview.")
        manifest.write_json(self.root / "approval.json", {"build": self.key, "note": words, "preview": seen[0][0].name if seen else None, "at": stamp()})
        say(f"Recorded the approval of scene {self.key}. Any change to the scene ends it.")

    def final(self, jobs=None):
        if not self.approval():
            old = manifest.read_json(self.root / "approval.json")
            raise UserError("The full render waits for the creator's approval of a preview." + (" The recorded approval belongs to an older version of the scene." if old else ""),
                            'Show the preview. When the creator agrees, record it with `vd.py approve --note "their words"`, then render.', 4)
        return self.render("final", None, jobs)

    def export(self, variant="both", profile="final", file=None):
        p = self.p
        folder, q = self.run_folder(profile)
        done = manifest.frames_done(folder, 1, p.frames, q["size"])
        if len(done) < p.frames:
            raise UserError(f"{p.frames - len(done)} of {p.frames} {profile} frames are missing for the present scene.", "Run `vd.py render` (or `resume`) first.")
        kinds = {"silent": [False], "audio": [True], "both": [False, True]}[variant]
        if not p["audio"]:
            if variant == "audio":
                raise UserError("The project has no audio.", "Add \"audio\": {\"file\": \"music.wav\"} to project.json.")
            kinds = [False]
        canvas = p["delivery"]
        if canvas and (canvas["canvas"][0] < q["size"][0] or canvas["canvas"][1] < q["size"][1]):
            raise UserError(f"The rendered picture {q['size']} does not fit on the canvas {canvas['canvas']}", "")
        size = [int(v) for v in canvas["canvas"]] if canvas else q["size"]
        out = []
        for sound in kinds:
            name = f"{file or self.name}_{size[0]}x{size[1]}_{'synced' if sound else 'silent'}"
            goal = self.root / "export" / f"{name}.mp4"
            old = aside(goal)
            if old:
                aside(goal.with_suffix(".json"))
                say(f"The earlier {goal.name} is kept as {old.relative_to(self.root)}")
            media.encode(folder, goal, p, 1, p.frames, q["crf"], sound, canvas)
            found, info = media.verify(goal, size, p.fps, p.frames, sound)
            bad = [t for ok, t in found if not ok]
            manifest.write_json(goal.with_suffix(".json"), {"build": self.key, "profile": profile, "count": p.frames, "whole": True, "frames": 1, "size": size, "picture": q["size"], "sound": sound, "made": stamp(), "sha256": manifest.file_sha(goal),
                                                            "verified": [t for ok, t in found if ok], "problems": bad, "facts": info})
            say(f"Export: {goal}\n  " + "; ".join(t for _, t in found))
            if bad:
                raise UserError(f"{goal.name} is not as ordered: {'; '.join(bad)}", "", 3)
            out.append(goal)
        return out

    # ------------------------------------------------------------ housekeeping
    def clean(self, yes=False):
        """Old render folders, and only those this toolkit made: a folder without run.json is never touched, nor any file it did not write."""
        now = {self.run_folder(n)[0] for n in spec.PROFILES}
        old = [(d, r) for d, r in self.runs() if d not in now]
        if not old:
            say("Nothing to clean: every render folder belongs to the present scene.")
        for d, r in old:
            mine = [f for f in d.iterdir() if re.fullmatch(r"f_\d{5}\.png|\.f_\d{5}\.png\.\d+\.part|run\.json", f.name)]
            size = sum(f.stat().st_size for f in mine) / 1e6
            if yes:
                for f in mine:
                    f.unlink()
                if not any(d.iterdir()):
                    d.rmdir()
            say(f"{'Removed' if yes else 'Would remove'} {d.relative_to(self.root)}: {len(mine)} files, {size:.0f} MB")
        if old and not yes:
            say("Add --yes to remove them.")


def _tile(w, h, longest=320):
    k = longest / max(w, h)
    return 2 * round(w * k / 2), 2 * round(h * k / 2)


def timing_words(s):
    return f"{s:.0f} s" if s < 100 else f"{s / 60:.0f} min" if s < 5400 else f"{s / 3600:.1f} h"
