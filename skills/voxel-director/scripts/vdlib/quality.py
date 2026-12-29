"""Two reports: qa() for a project (scene and decoded video), review() for any video file without a project."""
from pathlib import Path

from . import UserError, analyse, cues as cue_table, manifest, media, png, sheets, timing, viewer
from .report import Report

LIMITS = {"slip_mm": 15, "ground_mm": 25, "hand_mm": 45, "solver_mm": 3, "head": .9, "join_mm": 1.0, "join_deg": .1}


def tolerance_for(fps):
    """Two frames at 24 fps, the same time at other rates."""
    return max(1, timing.half_up(2 * fps / 24))


# ---------------------------------------------------------------- the scene
def _clear(read):
    """What a passed visibility check really found: something small may cover a block or two (limit 95 %)."""
    if not read:
        return "it is never readable in this part"
    f, e = min(read.items(), key=lambda x: x[1]["visible"])
    return "every block of every letter is visible while it can be read" if e["visible"] >= 1 else f"at least {e['visible']:.0%} of its blocks are visible; at frame {f} a little is behind {e['blocked_by']}"


def scene_lines(r, p, s):
    word = {c.id: c for c in p.cues}
    for i, log in s.get("glyphs", {}).items():
        c = word[i]
        read = {int(f): e for f, e in log.items() if c.f_emphasis - 1 <= int(f) <= c.f_last}
        bad = [f for f, e in read.items() if e["visible"] < .95]
        by = max((e["blocked_by"] for f, e in read.items() if f in bad and e["blocked_by"]), key=lambda b: sum(read[f]["blocked_by"] == b for f in bad), default="")
        r.judge(not bad, f"{c.text} ({i}) is unobstructed", _clear(read) if not bad else f"down to {min(read[f]['visible'] for f in bad):.0%} visible, mostly behind {by}", bad,
                "Move the word or the thing in front of it, or bring the word closer to the camera.", soft=bool(read) and len(bad) <= .15 * len(read) and min(e["visible"] for e in read.values()) > .75)
        out = [f for f, e in read.items() if not e["safe"]]
        r.judge(not out, f"{c.text} ({i}) stays in the safe area", f"left {p.safe[0]}, bottom {p.safe[1]}, right {p.safe[2]}, top {p.safe[3]}", out, "Change the placement or slow the camera while the word is read.", soft=len(out) <= .1 * max(1, len(read)))
        small = min((e["height"] for e in read.values()), default=0)
        r.judge(small >= .035, f"{c.text} ({i}) is large enough", f"smallest letter height {small:.1%} of the picture", [], "Raise height or cell in its placement.", soft=True)
    rig = s.get("rig")
    if rig:
        r.judge(not rig["shared"], "actors are independent", "no body, skin or face is shared" if not rig["shared"] else f"shared: {rig['shared'][:3]}")
        for who, a in rig["actors"].items():
            r.judge(a["error_m"] * 1000 <= LIMITS["solver_mm"], f"{who}: Blender poses the rig as planned", f"largest joint difference {a['error_m'] * 1000:.2f} mm" + (f" ({a['worst'][1]} at frame {a['worst'][0]})" if a["worst"] else ""), [a["worst"][0]] if a["worst"] else [],
                    "A constraint or driver of the rig moves the bone as well; see references/characters.md.")
    feet = s.get("contact")
    if feet:
        for who, a in feet["feet"].items():
            if a["planted_frames"]:
                r.judge(a["slip_mm"] <= LIMITS["slip_mm"], f"{who}: planted feet stand still", f"largest slip {a['slip_mm']} mm per frame", [a["slip_at"]] if a["slip_at"] else [], "Shorten the stride or give the walk more time.", soft=a["slip_mm"] < 40)
                r.judge(a["off_ground_mm"] <= LIMITS["ground_mm"], f"{who}: soles meet the ground", f"largest distance {a['off_ground_mm']} mm", [a["off_ground_at"]] if a["off_ground_at"] else [], "The leg is too short for this pose: lower the hips (crouch) or shorten the step.", soft=a["off_ground_mm"] < 60)
        for h in feet["hands"]:
            r.judge(h["gap_mm"] <= LIMITS["hand_mm"], f"{h['actor']}: {h['action']} with hand {h['hand']} (frames {h['first']}-{h['last']})", f"largest gap {h['gap_mm']} mm", [h["gap_at"]], "Bring the goal nearer or move the actor; the arm is at full stretch.", soft=True)
    m = s.get("motion")
    if m:
        r.judge(not m["through"], "the camera never passes through blocks", "checked between every two frames" if not m["through"] else f"through {m['through'][0][1]}", [f for f, _ in m["through"]], "Move the camera path or the object.")
        for j in m["joins"]:
            r.judge(j["place_mm"] <= LIMITS["join_mm"] and j["angle_deg"] <= LIMITS["join_deg"], f"join {j['from']} to {j['to']}", f"{j['place_mm']} mm, {j['angle_deg']} degrees apart; {j['speed_before']} m/s before, {j['speed_after']} m/s after", [j["frame"]], "Give both shots the same join or the same take.")
        fast = [v for v in m["speed"] if v is not None]
        r.facts["camera speed, fastest"] = f"{max(fast, default=0):.1f} m/s"
    if s.get("jumps"):
        r.judge(not s["jumps"]["count"], "no particle streaks", f"checked every {s['jumps']['every']} frame(s)" if not s["jumps"]["count"] else f"{s['jumps']['count']} jumps while the shutter is open, first {s['jumps']['found'][0]}", [f[0] for f in s["jumps"]["found"]], "A particle must have size 0 when it changes place.")
    for f in s.get("framing") or []:
        if f["leaves_by_design"]:
            r.add("pass", f"shot {f['shot']}: {f['subject']}", f"head in the safe area for {f['head_in_safe_area']:.0%}; the camera leaves on purpose through a join")
        else:
            r.judge(f["head_in_safe_area"] >= LIMITS["head"], f"shot {f['shot']}: {f['subject']} stays in frame", f"head in the safe area for {f['head_in_safe_area']:.0%} of the shot", [], "Change the camera, or drop \"subject\" from the shot if a close crop is wanted.", soft=True)
    if p["loop"]:
        l = s["loop"]
        r.judge(not l["count"], "the scene closes as a loop", f"frame {p.frames + 1} equals frame 1" + (" in everything both sets share" if l["changes_stage"] else "") if not l["count"] else f"{l['count']} things differ, first {l['differences'][0]}", [], "Let effects and actions end where they began, or cross the seam with \"end\".")
        if l["camera_wraps"]:
            r.judge(l["camera_place_mm"] <= LIMITS["join_mm"] and l["camera_angle_deg"] <= LIMITS["join_deg"], "the camera path closes", f"{l['camera_place_mm']} mm, {l['camera_angle_deg']} degrees")
        else:
            r.add("warning", "the camera path closes", "the loop restarts with a hard cut of the camera", (), "Give the first and last shot the same join or take for a seamless loop.")


# ---------------------------------------------------------------- the picture
def picture_lines(r, s, fps, cuts=None, loop=False, joins=()):
    """cuts = first frames of the planned shots, or None when nothing is known about the video."""
    f = analyse.findings(s)
    r.judge(not f["frozen"], "no frozen passage", "no two neighbouring steps without change" if not f["frozen"] else f"{len(f['frozen'])} frames repeat the one before", f["frozen"], "Missing motion or duplicated frames: compare these frames with the native ones.", soft=cuts is None)
    single = [k for k in f["repeated"] if k not in f["frozen"]]
    if single:
        r.add("warning", "single repeated frames", f"{len(single)} frames look like the one before", single, "Check for a wrong frame rate conversion.")
    r.judge(not f["black"], "no black frames", f"darkest frame {min(s['light']):.0f} of 255", f["black"], "", soft=cuts is None)
    r.judge(not f["flashes"], "no single-frame flashes", "light never jumps up and back within six frames" if not f["flashes"] else "sudden light", f["flashes"], "Intended lightning is fine; anything else is a glitch.", soft=True)
    if cuts is None:
        r.add("pass", "hard cuts found", f"{len(f['cuts'])}" + (f": frames {', '.join(map(str, f['cuts'][:14]))}" if f["cuts"] else ""))
    else:
        odd = [k for k in f["cuts"] if all(abs(k - c) > 1 for c in cuts)]
        r.judge(not odd, "no unplanned jumps", "every hard change of the picture is a planned cut" if not odd else "the picture jumps where no cut is planned", odd, "Look for objects that appear, or a camera that turns too fast.", soft=True)
    for f0, name in joins:
        usual = analyse.around(s["step"], f0)
        r.judge(s["step"][f0 - 1] <= max(2.2 * usual, 1.5), f"join {name} cannot be seen", f"picture change {s['step'][f0 - 1]:.2f} at the join, {usual:.2f} around it", [f0], "Only the shared sky or water may be in view at the join: point the camera farther up or down, or enlarge the pool.")
    if loop:
        usual = sorted(x for x in s["step"][1:4] + s["step"][-3:] if x is not None)
        worst = max(usual) if usual else 0
        r.judge(s["seam"] <= max(1.8 * worst, .8), "the seam plays like any other step", f"last to first frame {s['seam']:.2f}, neighbours up to {worst:.2f}", [s["frames"]], "The state at the end differs from the first frame; run the scene check for the reason.")
    return f


def cue_lines(r, judged, tolerance, fps, against=None):
    for c in judged:
        name = f"{c['text']} ({c['id']}) lands on its cue"
        if c["measured"] is None:
            r.add("fail", name, "the word could not be found near its time in the video", [c["wanted"]], "Check its placement and times.")
            continue
        r.judge(c["ok"], name + (f" from {against}" if against else ""), f"wanted frame {c['wanted']}, brightest at {c['measured']}: {c['error']:+d} frames ({float(c['error'] / fps) * 1000:+.0f} ms), allowed {tolerance}", [c["measured"]], "Correct the emphasis time in the cue table; positive means the word comes late.")
        r.judge(c["readable_share"] >= .85, f"{c['text']} ({c['id']}) can be read", f"contrast {c['contrast']}, readable for {c['readable_share']:.0%} of its time (frames {c['readable_first']}-{c['readable_last']})", [], "Raise glow, choose a darker background or enlarge the word.", soft=c["readable_share"] >= .6)
        if c["status"] == "estimate":
            r.add("warning", f"{c['text']} ({c['id']}) is an estimate", "its time was not confirmed by ear", [c["wanted"]], "Mark it with `vd.py mark` and set the status to verified.")


def sound_lines(r, p, video, first=1, tolerance_ms=20):
    a = p["audio"]
    start = float((first - 1) / p.fps) - a["delay"]
    song = media.samples(p.assets["audio.file"], start=a["in"] + max(0, start), length=60)
    lead = max(0.0, -start)
    film = media.samples(video, start=lead, length=60)
    d = media.offset(song, film)
    if d is None:
        r.add("untested", "sound stays aligned", "too little sound to compare", (), "Listen to the start of the video.")
    else:
        r.judge(abs(d) * 1000 <= tolerance_ms, "sound stays aligned", f"the video's sound is {d * 1000:+.1f} ms from the source at the loudest passage", [], "Export again; do not shift the cues to hide this.")


def onset_lines(r, p, tolerance, strict=False):
    a = p["audio"]
    times = media.onsets(media.samples(p.assets["audio.file"], start=a["in"]))
    hits = [t + a["delay"] for t in times]
    r.facts["attacks in the sound"] = len(hits)
    for c in p.cues:
        want = float((c.f_emphasis - 1) / p.fps)
        near = min(hits, key=lambda t: abs(t - want), default=None)
        e = None if near is None else timing.frame_at(near, p.fps) - c.f_emphasis
        r.judge(e is not None and abs(e) <= tolerance, f"an attack in the sound near {c.text} ({c.id})", "none found" if e is None else f"nearest attack {-e:+d} frames from the cue" if e else "on the same frame", [c.f_emphasis],
                "An attack is only a hint: drums hide voices. Decide by ear.", soft=not strict)


def qa(work, tolerance=None, against=None, scene=True, video=True, onsets=False, file=None):
    p = work.p.check()
    r = Report(f"QA: {p['title']}", p.fps, f"Scene {work.key}, {p.frames} frames at {timing.fps_text(p.fps)} fps, {p['picture'][0]} x {p['picture'][1]}.")
    tol = tolerance if tolerance is not None else tolerance_for(p.fps)
    for level, where, message, fix in p.problems:
        r.add("warning", f"project: {where}", message, (), fix)
    folder = work.root / "qa"
    cache = folder / f"scene_{work.key[:8]}.json"
    log, joins = {}, []
    if scene or p.cues:
        found = manifest.read_json(cache)
        if not found:
            print("Checking the scene in Blender ...", flush=True)
            found = work.job("check")["found"]
            manifest.write_json(cache, found)
        log = found["glyphs"]
        joins = [(j["frame"], f"{j['from']} to {j['to']}") for j in found["motion"]["joins"] if j["frame"] <= p.frames]
        scene_lines(r, p, found)
    if video:
        pick = [(Path(file), manifest.read_json(Path(file).with_suffix(".json"), {}))] if file else work.videos()
        if not pick:
            r.add("untested", "decoded video", "there is no complete preview or export of the present scene", (), "Run `vd.py preview`.")
        else:
            path, note = pick[0]
            info = media.probe(path)
            v = info["video"]
            r.facts.update(video=str(path), codec=v["codec"], size=f"{v['width']} x {v['height']}", fps=v["fps"], frames=v["frames"], duration=f"{v['duration'] or info['duration']:.3f} s", sound="yes" if info["audio"] else "no")
            crop = None
            if note.get("picture") and note["picture"] != [v["width"], v["height"]]:
                w, h = note["picture"]
                crop = ((v["width"] - w) // 2, (v["height"] - h) // 2, w, h)
                r.facts["active picture"] = f"{w} x {h} inside the canvas"
            r.judge(v["frames"] == p.frames, "frame count", f"{v['frames']} decoded, {p.frames} planned")
            r.judge(timing.rate(v["fps"]) == p.fps, "frame rate", f"{v['fps']} decoded, {timing.fps_text(p.fps)} planned")
            s = analyse.scan(path, v["width"], v["height"], crop=crop)
            picture_lines(r, s, p.fps, p.cuts, p["loop"], joins)
            if p.cues:
                light = analyse.word_light(path, *(crop[2:] if crop else (v["width"], v["height"])), log, {c.id: c.text for c in p.cues}, p.font, crop=crop)
                wanted, source = p.cues, None
                if against:
                    wanted, source = other_cues(against, p), Path(against).name
                cue_lines(r, analyse.judge_cues(light, wanted, log, tol), tol, p.fps, source)
            if p["audio"] and info["audio"]:
                sound_lines(r, p, path)
            elif p["audio"]:
                r.add("untested", "sound stays aligned", "this video is silent")
    if onsets:
        if p["audio"]:
            onset_lines(r, p, tol)
        else:
            r.add("untested", "attacks in the sound", "the project has no audio")
    r.add("untested", "what only a person can judge", "whether words match the voice by ear, whether the acting reads, whether the film feels right", (), "Watch it once with sound at full size.")
    return r, r.save(folder, "report")


def other_cues(file, p):
    """A second cue table to measure against, for example times marked by ear."""
    f = Path(file)
    if not f.is_file():
        raise UserError(f"There is no cue table {file}", "")
    found, bad = cue_table.parse(f.read_text(encoding="utf-8-sig"), f.name)
    bad = [*bad, *cue_table.resolve(found, p.fps, p.frames, p.font, f.name)]
    err = [b for b in bad if b[0] == "error"]
    if err:
        raise UserError(f"{f.name}: {err[0][1]}: {err[0][2]}", err[0][3])
    known = {c.id for c in p.cues}
    miss = [c.id for c in found if c.id not in known]
    if miss:
        raise UserError(f"{f.name} has cues the project does not have: {', '.join(miss)}", f"Use the same ids as the project: {', '.join(known)}")
    return found


# ---------------------------------------------------------------- any video
def review(video, out, compare=(), offsets=(), regions=None, cue_file=None, motion=False, tolerance=None, columns=6, count=24):
    """Looks at a finished video. It reads the file, writes into `out` and nowhere else."""
    out, video = Path(out), Path(video)
    info = media.probe(video)
    v = info["video"]
    if not v:
        raise UserError(f"{video.name} has no picture", "Give a video file.")
    fps = timing.rate(v["fps"])
    w, h = v["width"], v["height"]
    r = Report(f"Review: {video.name}", fps, "Measured on the decoded file, without its project. Numbers describe the picture; they do not replace watching it.")
    sample = next(media.raw_frames(video, *analyse.small(w, h, 320)))
    sw, sh = analyse.small(w, h, 320)
    x, y, bw, bh = _active(video, sw, sh, sample)
    crop = None
    if (bw, bh) != (sw, sh):
        k = w / sw
        crop = tuple(int(2 * round(t * k / 2)) for t in (x, y, bw, bh))
    s = analyse.scan(video, w, h, crop=crop)
    r.facts.update(file=str(video), codec=v["codec"], size=f"{w} x {h}", fps=v["fps"], frames=v["frames"], duration=f"{info['duration']:.3f} s", pixel_aspect=v["pixel_aspect"], colour=f"{v['colour']} {v['range']}", sound=f"{info['audio']['codec']} {info['audio']['duration'] or 0:.3f} s" if info["audio"] else "none",
                   active_picture=f"{crop[2]} x {crop[3]} at {crop[0]}, {crop[1]}" if crop else "full frame")
    r.judge(v["constant_rate"], "constant frame rate", f"{v['fps']} fps", [], "Convert to a constant rate before measuring words on it.", soft=True)
    r.judge(v["pixel_aspect"] in ("1:1", "unknown"), "square pixels", v["pixel_aspect"], [], "Players may stretch the picture.", soft=True)
    if info["audio"]:
        gap = (info["audio"]["start"] or 0) - (v["start"] or 0)
        r.judge(abs(gap) < .03, "sound and picture start together", f"{gap * 1000:+.0f} ms in the file's own time stamps", [], "Compensate this offset before judging lip or lyric sync.", soft=True)
    found = picture_lines(r, s, fps)
    marks = [{"t": float((f - 1) / fps), "label": f"cut {f}"} for f in found["cuts"]]
    tol = tolerance if tolerance is not None else tolerance_for(fps)
    if regions:
        level = analyse.region_light(video, w, h, regions, crop)
        table = {}
        if cue_file:
            cues, bad = cue_table.parse(Path(cue_file).read_text(encoding="utf-8-sig"), Path(cue_file).name)
            font = _any_font(cues)
            err = [b for b in [*bad, *cue_table.resolve(cues, fps, v["frames"], font, Path(cue_file).name)] if b[0] == "error"]
            if err:
                raise UserError(f"{err[0][1]}: {err[0][2]}", err[0][3])
            table = {c.id: c for c in cues}
        for name, lv in level.items():
            c = table.get(name)
            if not c:
                r.add("untested" if cue_file else "pass", f"region {name}", f"brightens most at frames {', '.join(map(str, analyse.rises(lv)[:5])) or 'none'}", analyse.rises(lv)[:5])
                continue
            a, z = max(1, c.f_emphasis - 12), min(len(lv), c.f_emphasis + 12)
            up = [f for f in analyse.rises(lv) if a <= f <= z]
            if not up:
                r.add("fail", f"{c.text} ({name}) lands on its cue", "its region does not get brighter within 12 frames of the cue", [c.f_emphasis], "Check the region and the cue time.")
                continue
            peak = max(range(a, z + 1), key=lambda f: lv[f - 1])
            best = min((up[0], peak), key=lambda f: abs(f - c.f_emphasis))
            e = best - c.f_emphasis
            r.judge(abs(e) <= tol, f"{c.text} ({name}) lands on its cue", f"wanted frame {c.f_emphasis}; region rises at {up[0]}, brightest at {peak}: {e:+d} frames, allowed {tol}", [best], "Positive means the word comes late.")
    elif cue_file:
        r.add("untested", "cue table", "without a region per word the light of a word cannot be measured", (), "Add --region ID=left,bottom,right,top for each word.")
    clips = [{"file": video, "name": video.name, "offset": 0, "fps": float(fps), "motion": s["step"]}]
    if motion:
        flow = analyse.optical_flow(video, w, h, fps, crop)
        if flow is None:
            r.add("untested", "motion speed", "OpenCV is not installed", (), "pip install opencv-python-headless")
        else:
            clips[0]["motion"] = flow
            good = sorted(f for f in flow if f is not None)
            if good:
                r.facts["motion, median"], r.facts["motion, fastest"] = f"{good[len(good) // 2]:.0f} % of the height per second", f"{good[-1]:.0f} %"
    for i, other in enumerate(compare):
        o = media.probe(other)
        ofps = timing.rate(o["video"]["fps"])
        os_ = analyse.scan(other, o["video"]["width"], o["video"]["height"])
        clips.append({"file": Path(other), "name": Path(other).name, "offset": offsets[i] if i < len(offsets) else 0, "fps": float(ofps), "motion": analyse.optical_flow(other, o["video"]["width"], o["video"]["height"], ofps) if motion else os_["step"]})
        r.facts[f"compared with {Path(other).name}"] = f"{o['video']['width']} x {o['video']['height']}, {o['video']['fps']} fps, {o['video']['frames']} frames"
    out.mkdir(parents=True, exist_ok=True)
    aw, ah = crop[2:] if crop else (w, h)
    pick = sorted(set(sheets.even_spread(v["frames"], count)) | {f for f in found["cuts"][:12]})
    sheets.contact(video, aw, ah, pick, fps, out / "contact.png", video.name, columns, crop=crop)
    viewer.write(out / "viewer.html", f"Review: {video.name}", clips, [{"title": x["check"], "at": float((x["frames"][0] - 1) / fps) if x["frames"] else 0, "length": 1, "text": x["evidence"] + (" Fix: " + x["fix"] if x["fix"] else "")}
                                                                                       for x in r.lines if x["status"] in ("fail", "warning")], marks)
    r.add("untested", "content", "story, acting, wording and taste cannot be measured", (), f"Look at {out / 'contact.png'} and play {out / 'viewer.html'}.")
    return r, r.save(out, "review")


def _active(video, sw, sh, first):
    """Black bars that stay for the whole video, judged on a handful of frames."""
    x0, y0, x1, y1 = sw, sh, 0, 0
    for n, b in enumerate(media.raw_frames(video, sw, sh)):
        if n % 12 == 0:
            x, y, w, h = media.bars(b, sw, sh)
            x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x + w), max(y1, y + h)
        if n > 600:
            break
    return (x0, y0, x1 - x0, y1 - y0) if x1 > x0 and y1 > y0 else (0, 0, sw, sh)


def _any_font(cues):
    """A review only needs the times, so any writing is fine."""
    return {ch: ((0, 0),) for c in cues for ch in c.text.upper() + c.text}


def face_sheet(pictures, path, title):
    """[(actor, label, file)] to one sheet."""
    return sheets.grid([(png.load(f), n) for _, n, f in pictures], 6, title).save(path)


def crop_of(path, box):
    p = png.load(path)
    l, b, r, t = box
    x, y = int(l * p.w), int((1 - t) * p.h)
    return p.crop(x, y, max(8, int((r - l) * p.w)), max(8, int((t - b) * p.h)))


def rgb_of(pic):
    return bytes(v for y in range(pic.h) for x in range(pic.w) for v in pic.get(x, y)[:3])

