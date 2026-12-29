#!/usr/bin/env python3
"""Voxel Director: block-style animation with Blender, from a project file to a checked video.

  python vd.py doctor                       what this computer can do (writes nothing)
  python vd.py demo --project my-demo       a small film: created, built, previewed and checked
  python vd.py init --project film --template lyric-square

Every command takes --help. The project folder is always given with --project (default: the current folder); nothing is ever written into the skill folder."""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True                                             # the installed skill may be read-only and must stay clean
sys.path.insert(0, str(Path(__file__).resolve().parent))

from vdlib import VERSION, UserError, analyse, config, doctor, manifest, media, quality, sheets, starter, timing, tools, viewer, work  # noqa: E402
from vdlib.png import Picture  # noqa: E402


def say(*text):
    print(*text, flush=True)


def region(text):
    m = re.fullmatch(r"([^=]+)=([\d.]+),([\d.]+),([\d.]+),([\d.]+)", text)
    if not m:
        raise argparse.ArgumentTypeError(f"{text!r} is not ID=left,bottom,right,top, for example home_1=0.2,0.6,0.8,0.8")
    box = tuple(float(v) for v in m.groups()[1:])
    if not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        raise argparse.ArgumentTypeError(f"{text!r}: left < right and bottom < top, all between 0 and 1, measured from the bottom left")
    return m[1], box


def do_doctor(a):
    found = doctor.look(a.project, a.blender, a.render_test)
    good = doctor.ready(found)
    if a.json:
        say(json.dumps({"ready": good, "checks": [dict(zip(("status", "name", "found", "fix"), f)) for f in found]}, indent=1))
    else:
        say(doctor.text(found))
        say("\nReady." if good else "\nNot ready yet: see the fixes above.")
    return 0 if good else 3


def do_init(a):
    if a.list:
        for n, t in starter.available().items():
            say(f"  {n:16} {t}")
        return 0
    made = starter.init(a.project, a.template, a.title, a.fps, a.duration, a.size)
    say(f"Created {Path(a.project).resolve()} from the template {a.template}:")
    for f in made:
        say(f"  {f.relative_to(Path(a.project).resolve())}")
    if a.template == "demo" and not a.silent:
        file, times = starter.clicks(a.project)
        project = Path(a.project) / config.NAME
        text = project.read_text(encoding="utf-8")
        project.write_text(text.replace('"cues": "cues.csv",', '"cues": "cues.csv",\n  "audio": {"file": "clicks.wav"},', 1), encoding="utf-8")
        say(f"  {file.name}: test ticks at {', '.join(f'{t:.3f}' for t in times)} s (a measuring sound, not music)")
    problems = config.load(a.project).problems
    for p in problems:
        say(config.show(p))
    say("Next: vd.py validate, then vd.py preview.")
    return 0


def do_validate(a):
    p = config.load(a.project)
    if a.json:
        say(json.dumps({"ok": not p.errors, "problems": [dict(zip(("level", "where", "message", "fix"), x)) for x in p.problems], "fps": timing.fps_text(p.fps), "frames": p.frames, "shots": [[s.id, s.first, s.last] for s in p.shots],
                        "cues": [[c.id, c.f_start, c.f_emphasis, c.f_last, c.status] for c in p.cues]}, indent=1))
        return 2 if p.errors else 0
    for x in p.problems:
        say(config.show(x))
    if not p.errors:
        say(f"{p['title']}: {p.frames} frames at {timing.fps_text(p.fps)} fps, {p['picture'][0]} x {p['picture'][1]}")
        for s in p.shots:
            say(f"  shot {s.id:16} frames {s.first:5}-{s.last:<5} {timing.stamp(s.first, p.fps)}  {s.cfg['camera']['move']}  {s.cfg['intent']}")
        for c in p.cues:
            say(f"  cue  {c.id:16} frames {c.f_start:5}-{c.f_last:<5} main light {c.f_emphasis} ({timing.stamp(c.f_emphasis, p.fps)})  {c.text}  [{c.status}]")
    say(f"{len(p.errors)} errors, {len(p.problems) - len(p.errors)} warnings")
    return 2 if p.errors else 0


def do_status(a):
    w = work.Work(a.project, a.blender)
    w.p.check()
    fresh, why = w.state()
    say(f"Scene {w.key}: " + ("built and up to date" if fresh else "needs a build (" + ", ".join(why) + ")"))
    for d, r in w.runs():
        n = sum(z - s + 1 for s, z in r.get("done", []))
        say(f"  render {d.name}: {r['status']}, {n} frames, {'present scene' if r['build'] == w.key else 'older scene'}")
    for v, n in w.videos(whole=False):
        say(f"  video  {v.relative_to(w.root)}: {n['size'][0]} x {n['size'][1]}, {n['count']} frames")
    ok = w.approval()
    say(f"Approval: \"{ok['note']}\" ({ok['at']})" if ok else "Approval: none for the present scene")
    return 0


def do_build(a):
    work.Work(a.project, a.blender).build(a.force)
    return 0


def do_preview(a):
    w = work.Work(a.project, a.blender)
    p = w.p.check()
    if a.loop_seam:
        n = min(p.frames // 2, timing.half_up(1.5 * p.fps))
        frames, tag, sound = [*range(p.frames - n + 1, p.frames + 1), *range(1, n + 1)], "_seam", False
        w.preview(a.quality, frames, a.jobs, tag, sound)
    else:
        w.preview(a.quality, w.frames_from(a.start, a.end, a.shots.split(",") if a.shots else None), a.jobs)
    return 0


def do_stills(a):
    w = work.Work(a.project, a.blender)
    p = w.p.check()
    frames = sorted({p.frame(t) for t in a.at.split(",")}) if a.at else sorted({c.f_emphasis for c in p.cues} | {(s.first + s.last) // 2 for s in p.shots})
    bad = [f for f in frames if not 1 <= f <= p.frames]
    if bad:
        raise UserError(f"Frame {bad[0]} is outside the film (1 to {p.frames})", "")
    folder, q = w.render(a.quality, frames, a.jobs)
    out = w.root / "preview" / "stills"
    out.mkdir(parents=True, exist_ok=True)
    for f in frames:
        goal = out / f"{w.name}_{a.quality}_{w.key[:8]}_{f:05d}.png"
        goal.write_bytes((folder / manifest.frame_name(f)).read_bytes())
        say(f"Still: {goal}")
    return 0


def do_approve(a):
    work.Work(a.project, a.blender).approve(a.note, a.without_preview)
    return 0


def do_render(a):
    w = work.Work(a.project, a.blender)
    folder, _ = w.final(a.jobs)
    say(f"Frames: {folder}\nNext: vd.py export")
    return 0


def do_resume(a):
    work.Work(a.project, a.blender).resume(a.jobs)
    return 0


def do_export(a):
    work.Work(a.project, a.blender).export(a.variant, a.quality, a.name)
    return 0


def finish(r, path):
    say(r.text())
    say(f"\n{r.summary()}\nReport: {path}")
    return 0 if r.ok else 3


def do_qa(a):
    w = work.Work(a.project, a.blender)
    return finish(*quality.qa(w, a.tolerance, a.against, not a.no_scene, not a.no_video, a.onsets, a.file))


def do_review(a):
    out = Path(a.out) if a.out else Path.cwd() / f"review-{media.clean_name(Path(a.video).stem)}"
    r, path = quality.review(a.video, out, a.compare or (), a.offset or (), dict(a.region) if a.region else None, a.cues, a.motion, a.tolerance)
    code = finish(r, path)
    say(f"Contact sheet: {out / 'contact.png'}\nViewer: {out / 'viewer.html'}")
    return code


def do_faces(a):
    w = work.Work(a.project, a.blender)
    w.p.check()
    r = w.job("faces", folder=str(w.home / "faces"), actor=a.actor, tile=a.tile)
    for who in dict.fromkeys(x[0] for x in r["pictures"]):
        say(f"Face sheet: {quality.face_sheet([x for x in r['pictures'] if x[0] == who], w.root / 'qa' / f'faces_{who}.png', who)}")
    return 0


def do_sharpness(a):
    w = work.Work(a.project, a.blender)
    p = w.p.check()
    w.build()
    f = p.frame(a.at)
    q = p.profile(a.quality)
    r = w.job("sharp", blend=w.blend, folder=str(w.home / "sharp"), profile=q, frame=f)
    box = region(f"x={a.region}")[1]
    tiles, rows = [], []
    for name, file in r["pictures"]:
        c = quality.crop_of(file, box)
        rows.append((name, analyse_sharp(c)))
        tiles.append((c, f"{name} {rows[-1][1]:.2f}"))
    for v, n in w.videos():
        if n["profile"] == a.quality:                                      # what the encoder left of the same frame
            size = n.get("picture") or n["size"]
            crop = ((n["size"][0] - size[0]) // 2, (n["size"][1] - size[1]) // 2, *size) if n.get("picture") else None
            for i, b in enumerate(media.raw_frames(v, *size, crop=crop), 1):
                if i == f:
                    whole = Picture.from_rgb(*size, b)
                    l, bo, rr, t = box
                    c = whole.crop(int(l * size[0]), int((1 - t) * size[1]), max(8, int((rr - l) * size[0])), max(8, int((t - bo) * size[1])))
                    rows.append((f"decoded {v.name}", analyse_sharp(c)))
                    tiles.append((c, f"decoded video {rows[-1][1]:.2f}"))
                    break
            break
    out = sheets.grid(tiles, 2, f"frame {f}, native pixels").save(w.root / "qa" / f"sharpness_{f:05d}.png")
    base = rows[0][1]
    for name, v in rows:
        say(f"  {name:28} {v:6.2f}  {v / base - 1:+.0%}")
    say(f"Higher = more local contrast. Look at the crops before trusting the number.\nSheet: {out}")
    return 0


def analyse_sharp(pic):
    return analyse.sharpness(quality.rgb_of(pic), pic.w, pic.h)


def do_viewer(a):
    w = work.Work(a.project, a.blender)
    p = w.p.check()
    clips = [{"file": v, "name": v.name, "offset": 0, "fps": float(p.fps), "motion": []} for v, _ in w.videos()[:2]] + [{"file": Path(c), "name": Path(c).name, "offset": 0, "fps": float(p.fps), "motion": []} for c in a.compare or ()]
    if not clips:
        raise UserError("There is no complete preview of the present scene.", "Run `vd.py preview` first.")
    t = lambda f: float((f - 1) / p.fps)
    notes = [{"title": s.id, "at": t(s.first), "length": t(s.last + 1) - t(s.first), "text": s.cfg["intent"] or s.cfg["camera"]["move"]} for s in p.shots]
    say(f"Viewer: {viewer.write(w.root / 'qa' / 'viewer.html', p['title'], clips, notes, [{'t': t(c.f_emphasis), 'label': c.text} for c in p.cues])}")
    return 0


def do_mark(a):
    p = config.load(a.project)
    words = [{"id": c.id, "text": c.text, "start": float(c.start), "emphasis": float(c.emphasis), "end": float(c.end), "placement": c.placement, "style": c.style, "status": c.status, "note": c.note} for c in p.cues] if not a.words else \
        [{"id": "", "text": t.strip()} for t in a.words.split(",") if t.strip()]
    if not words:
        raise UserError("There are no words to mark.", 'Give them in order: --words "FIRST,SECOND,THIRD". Use the real lyrics or the script; this tool never makes them up.')
    audio = Path(a.audio) if a.audio else p.assets.get("audio.file")
    if not audio or not Path(audio).is_file():
        raise UserError("There is no sound to listen to.", "Add audio to project.json or pass --audio FILE.")
    say(f"Marking page: {viewer.marker(p.root / 'qa' / 'mark.html', p['title'], words, p.fps, audio, p['audio']['delay'] - p['audio']['in'] if p['audio'] else 0.0)}\nOpen it in a browser, tap the words while listening, save the CSV into the project, then run vd.py validate.")
    return 0


def do_clicks(a):
    file, times = starter.clicks(a.project, [float(timing.seconds(t)) for t in a.at.split(",")] if a.at else None, a.out)
    say(f"{file}: ticks at {', '.join(f'{t:.3f}' for t in times)} s")
    return 0


def do_rig(a):
    file = Path(a.file)
    if not file.is_file():
        raise UserError(f"There is no file {file}", "")
    exe, _ = tools.find_blender(None, a.blender)
    with tempfile.TemporaryDirectory(prefix="voxel-director-") as d:       # nothing is written next to the rig
        job, result = Path(d) / "job.json", Path(d) / "result.json"
        manifest.write_json(job, {"job": "rig", "file": str(file.resolve()), "collection": a.collection, "result": str(result)})
        run = tools.start_blender(exe, job, Path(d) / "log.txt")
        run.wait()
        r = manifest.read_json(result) or {"ok": False, "error": tools.tail(Path(d) / "log.txt", 8)}
    if not r["ok"]:
        raise UserError(r["error"], "", 1)
    r = r["rig"]
    if a.json:
        say(json.dumps(r, indent=1))
        return 0
    say(f"Collection {r['collection']}, armature {r['armature']}, {r['bones']} bones\nAdapter: {r['adapter']}")
    if r["missing_for_woodplank"] and "map" in r["adapter"]:
        say(f"Not the Woodplank control set: {len(r['missing_for_woodplank'])} names are missing, first {', '.join(r['missing_for_woodplank'][:4])}")
    for k in ("fk_when_switch_is", "fk_error_rad", "drivers_outside_the_rig", "drivers_that_need_scripts", "settings"):
        if r.get(k) not in (None, [], {}):
            say(f"  {k}: {r[k]}")
    say(f"  meshes: {', '.join(r['meshes'])}\n  bones: {', '.join(r['bone_names'])}")
    return 0


def do_clean(a):
    work.Work(a.project, a.blender).clean(a.yes)
    return 0


def do_demo(a):
    root = Path(a.project).resolve()
    if not (root / config.NAME).exists():
        do_init(argparse.Namespace(project=str(root), list=False, template="demo", title=None, fps=None, duration=None, size=None, silent=a.silent))
    w = work.Work(root, a.blender)
    w.p.check()
    video = w.preview(a.quality, None, a.jobs)
    r, path = quality.qa(w, onsets=bool(w.p["audio"]))
    code = finish(r, path)
    do_viewer(argparse.Namespace(project=str(root), blender=a.blender, compare=None))
    say(f"\nThe demo is ready: {video}")
    return code


def parser():
    ap = argparse.ArgumentParser(prog="vd.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"Voxel Director {VERSION}")
    sub = ap.add_subparsers(dest="command", metavar="command", required=True)

    def cmd(name, fn, text, project=True, blender=True, jobs=False, qual=None):
        c = sub.add_parser(name, help=text, description=text)
        c.set_defaults(run=fn)
        if project:
            c.add_argument("--project", default=".", metavar="DIR", help="the project folder (default: the current folder)")
        if blender:
            c.add_argument("--blender", metavar="FILE", help="the Blender program, if it is not found by itself")
        if jobs:
            c.add_argument("--jobs", type=int, metavar="N", help="render with N Blenders side by side (each needs its own graphics memory)")
        if qual:
            c.add_argument("--quality", default=qual, choices=list(work.spec.PROFILES), help=f"quality profile (default: {qual})")
        return c
    c = cmd("doctor", do_doctor, "Check Python, FFmpeg, Blender and optional parts. Writes nothing into a project.", project=False)
    c.add_argument("--project", metavar="DIR", help="also check this folder")
    c.add_argument("--render-test", action="store_true", help="prove with a 64 x 64 picture that this machine renders headless")
    c.add_argument("--json", action="store_true")
    c = cmd("init", do_init, "Create a project folder from a template. Existing files are never overwritten.", blender=False)
    c.add_argument("--template", default="demo", help="see --list (default: demo)")
    c.add_argument("--list", action="store_true", help="show the templates")
    c.add_argument("--title")
    c.add_argument("--fps", help="24, 30, 23.976, 30000/1001 ...")
    c.add_argument("--duration", help="seconds; shots, actions and words of the template are stretched to fit")
    c.add_argument("--size", help="picture size, for example 1920x1080")
    c.add_argument("--silent", action="store_true", help="demo template: no test sound")
    c = cmd("demo", do_demo, "Create the demo if needed, build it, render the preview and check it.", jobs=True, qual="preview")
    c.add_argument("--silent", action="store_true", help="without the test sound")
    c = cmd("validate", do_validate, "Check project.json, cue table and files. Starts no Blender.", blender=False)
    c.add_argument("--json", action="store_true")
    cmd("status", do_status, "What is built, rendered, previewed and approved.")
    c = cmd("build", do_build, "Build build/scene.blend if anything it depends on has changed.")
    c.add_argument("--force", action="store_true", help="build again even if nothing changed")
    c = cmd("preview", do_preview, "Render a cheap moving preview with sound and a contact sheet.", jobs=True, qual="preview")
    c.add_argument("--from", dest="start", metavar="T", help="start: seconds (2.5) or frame (f61)")
    c.add_argument("--to", dest="end", metavar="T", help="last moment shown: seconds or frame")
    c.add_argument("--shots", metavar="A,B", help="only these shots")
    c.add_argument("--loop-seam", action="store_true", help="the last and the first 1.5 seconds joined, to judge a loop")
    c = cmd("stills", do_stills, "Render single frames (default: every cue and the middle of every shot).", jobs=True, qual="preview")
    c.add_argument("--at", metavar="T,T", help="seconds or frames, for example 1.5,f90")
    c = cmd("approve", do_approve, "Record that the creator approved the preview. Needed once before `render`; ends when the scene changes.")
    c.add_argument("--note", required=True, help="the creator's own words")
    c.add_argument("--without-preview", action="store_true", help="only if the creator ordered the full render without seeing a preview")
    cmd("render", do_render, "Render the full film in final quality. Refuses without an approval of the present scene.", jobs=True)
    cmd("resume", do_resume, "Go on with an interrupted render. Only complete frames of the same scene and settings are kept.", jobs=True)
    c = cmd("export", do_export, "Encode finished frames to MP4 (silent, with sound, or both), pad to the delivery canvas and verify the files.", qual="final")
    c.add_argument("--variant", default="both", choices=["silent", "audio", "both"])
    c.add_argument("--name", help="file name without ending")
    c = cmd("qa", do_qa, "Check the scene and the decoded video: lettering, sync, contact, joins, loop, repeated frames, sound.")
    c.add_argument("--tolerance", type=int, metavar="FRAMES", help="allowed cue error (default: 2 at 24 fps, scaled to the frame rate)")
    c.add_argument("--against", metavar="CSV", help="measure the words against another cue table, for example times marked by ear")
    c.add_argument("--onsets", action="store_true", help="also list attacks in the sound near every cue (a hint, not proof)")
    c.add_argument("--file", help="check this video instead of the newest one")
    c.add_argument("--no-scene", action="store_true", help="skip the checks inside Blender where possible")
    c.add_argument("--no-video", action="store_true", help="skip the decoded video")
    c = cmd("review", do_review, "Review any existing video without a project or Blender.", project=False, blender=False)
    c.add_argument("video")
    c.add_argument("--out", metavar="DIR", help="where the report goes (default: ./review-<name>)")
    c.add_argument("--compare", action="append", metavar="VIDEO", help="show another video beside it")
    c.add_argument("--offset", action="append", type=float, metavar="S", help="start of the compared video in seconds")
    c.add_argument("--cues", metavar="CSV", help="cue table with the wanted word times")
    c.add_argument("--region", action="append", type=region, metavar="ID=L,B,R,T", help="where a word stands, as shares from the bottom left")
    c.add_argument("--motion", action="store_true", help="measure motion with OpenCV if it is installed")
    c.add_argument("--tolerance", type=int, metavar="FRAMES")
    c = cmd("faces", do_faces, "Proof sheet of every expression, view, bend and the faces in their own shots.")
    c.add_argument("--actor", help="only this actor")
    c.add_argument("--tile", type=int, default=256)
    c = cmd("sharpness", do_sharpness, "One frame with and without depth of field, bloom and motion blur, and as decoded from the video.", qual="final")
    c.add_argument("--at", required=True, metavar="T", help="seconds or frame")
    c.add_argument("--region", default="0.3,0.3,0.7,0.7", metavar="L,B,R,T", help="crop to compare")
    c = cmd("viewer", do_viewer, "Write a local page to play previews side by side with shots and cues marked.")
    c.add_argument("--compare", action="append", metavar="VIDEO")
    c = cmd("mark", do_mark, "Write a local page to mark word times by ear.", blender=False)
    c.add_argument("--words", help="words in order, separated by commas (default: the project's cues)")
    c.add_argument("--audio", help="a sound file (default: the project's audio)")
    c = cmd("clicks", do_clicks, "Write a test sound with a tick on every cue: a fixture for measuring sync.", blender=False)
    c.add_argument("--at", metavar="S,S", help="times in seconds instead of the cues")
    c.add_argument("--out", default="clicks.wav")
    c = cmd("rig", do_rig, "Inspect a rig file: collections, settings, bones, and the adapter that fits. Changes nothing.", project=False)
    c.add_argument("file")
    c.add_argument("--collection")
    c.add_argument("--json", action="store_true")
    c = cmd("clean", do_clean, "List (or with --yes remove) render folders of older versions of the scene.")
    c.add_argument("--yes", action="store_true")
    return ap


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")                                # a narrow console code page must not stop a render
    a = parser().parse_args(argv)
    try:
        return a.run(a) or 0
    except UserError as e:
        print(f"\n{e}" + (f"\nfix: {e.fix}" if e.fix else ""), file=sys.stderr, flush=True)
        return e.code
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return work.STOPPED


if __name__ == "__main__":
    sys.exit(main())
