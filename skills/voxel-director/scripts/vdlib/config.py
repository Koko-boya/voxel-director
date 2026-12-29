"""Reads and checks project.json. Every problem is found here, before Blender starts, and says where it is and what to do."""
import copy
import difflib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import UserError, cues as cue_table, glyphs, skins, spec, textures, timing

NAME = "project.json"
SOUND = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus"}


@dataclass
class Shot:
    id: str
    first: int
    last: int
    stage: str
    cfg: dict


@dataclass
class Project:
    root: Path
    data: dict
    fps: object = None
    frames: int = 0
    shots: list = field(default_factory=list)
    cues: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    assets: dict = field(default_factory=dict)
    font: dict = field(default_factory=dict)
    cue_file: Path = None

    def __getitem__(self, k):
        return self.data[k]

    @property
    def errors(self):
        return [p for p in self.problems if p[0] == "error"]

    @property
    def safe(self):
        s = self.data["safe_area"]
        return s["left"], s["bottom"], s["right"], s["top"]

    @property
    def cuts(self):
        """First frame of every shot after the first."""
        return [s.first for s in self.shots[1:]]

    def frame(self, t):
        return timing.moment(t, self.fps, self.frames)

    def profile(self, name):
        q = {k: v for k, (_, v) in spec.QUALITY.items()}
        q.update(spec.PROFILES.get(name, {}))
        q.update((self.data["quality"] or {}).get(name, {}))
        w, h = self.data["picture"]
        even = lambda v: max(2, 2 * round(v * q["scale"] / 2))
        q["size"] = [even(w), even(h)]
        return q

    def shot_at(self, f):
        return next((s for s in self.shots if s.first <= f <= s.last), self.shots[-1])

    def check(self):
        if self.errors:
            raise UserError("The project cannot be built yet:\n" + "\n".join(show(p) for p in self.errors), "Fix the lines above, then run the command again. Nothing was rendered.")
        return self


def show(p):
    level, where, message, fix = p
    return f"  {level.upper():7} {where}: {message}" + (f"\n          fix: {fix}" if fix else "")


# ---------------------------------------------------------------- one value
def _value(kind, v, where, say, fps=None):
    number = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    if isinstance(kind, tuple):
        if v not in kind:
            say("error", where, f"{v!r} is not one of {', '.join(kind)}", _guess(v, kind))
    elif kind == "num" and not number(v):
        say("error", where, f"needs a number, got {v!r}", "")
    elif kind == "int" and not (number(v) and v == int(v)):
        say("error", where, f"needs a whole number, got {v!r}", "")
    elif kind == "bool" and not isinstance(v, bool):
        say("error", where, f"needs true or false, got {v!r}", "")
    elif kind in ("text", "path") and not isinstance(v, str):
        say("error", where, f"needs text, got {v!r}", "")
    elif kind == "point" and not (isinstance(v, list) and len(v) == 3 and all(map(number, v))):
        say("error", where, f"needs [x, y, z], got {v!r}", "")
    elif kind == "pair" and not (isinstance(v, list) and len(v) == 2 and all(map(number, v))):
        say("error", where, f"needs two numbers, got {v!r}", "")
    elif kind == "colour" and not (isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v)):
        say("error", where, f"needs a colour such as \"#ffb46a\", got {v!r}", "")
    elif kind == "list" and not isinstance(v, list):
        say("error", where, f"needs a list, got {v!r}", "")
    elif kind == "dict" and not isinstance(v, dict):
        say("error", where, f"needs an object {{...}}, got {v!r}", "")
    elif kind == "time":
        try:
            timing.moment(v, fps or 24, 1)
        except ValueError as e:
            say("error", where, str(e), "")
    elif kind == "target" and not (isinstance(v, list) and len(v) == 3 and all(map(number, v))) and not isinstance(v, dict):
        say("error", where, f"needs a point [x, y, z] or a target such as {{\"actor\": \"ada\", \"part\": \"head\"}}, got {v!r}", "")


def _guess(word, options):
    near = difflib.get_close_matches(str(word), list(options), 1)
    return f"Did you mean {near[0]}?" if near else ""


def _table(table, d, where, say, fps=None, ignore=()):
    """Defaults filled in, unknown names and wrong values reported."""
    if not isinstance(d, dict):
        say("error", where, f"needs an object {{...}}, got {d!r}", "")
        return {k: copy.deepcopy(v) for k, (_, v) in table.items() if v is not spec.REQUIRED}
    out = {}
    for k in d:
        if k not in table and k not in ignore and not k.startswith("_"):
            say("error", f"{where}.{k}".strip("."), "is not a known setting", _guess(k, table) or f"Known here: {', '.join(table)}")
    for k, (kind, default) in table.items():
        spot = f"{where}.{k}".strip(".")
        if k not in d or d[k] is None:
            if default is spec.REQUIRED:
                say("error", spot, "is missing", "")
            else:
                out[k] = copy.deepcopy(default)
            continue
        if kind == "target" and isinstance(d[k], str):                     # an actor's name alone is short for {"actor": name}
            out[k] = {"actor": d[k]}
            continue
        if kind != "rate":
            _value(kind, d[k], spot, say, fps)
        out[k] = d[k]
    return out


# ---------------------------------------------------------------- the whole file
def load(root, text=None):
    root = Path(root).resolve()
    path = root / NAME
    if text is None:
        if not path.is_file():
            raise UserError(f"There is no {NAME} in {root}", "Run `vd.py init --project <folder>` first, or point --project at an existing project.")
        text = path.read_text(encoding="utf-8-sig")
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as e:
        raise UserError(f"{path} is not valid JSON: line {e.lineno}, column {e.colno}: {e.msg}", "A missing or extra comma is the usual reason.") from None
    p = Project(root, {})
    say = lambda *a: p.problems.append(tuple(a))
    d = p.data = _table(spec.TOP, raw, "", say)
    if p.errors:
        for k, v in {"stages": [], "shots": [], "picture": [2, 2], "duration": 1, "fps": 24, "schema": 1}.items():
            if d.get(k) is None or any(e[1] == k for e in p.errors):
                d[k] = v
    if d["schema"] != 1:
        say("error", "schema", f"this version reads schema 1, got {d['schema']!r}", "")
    try:
        p.fps = timing.rate(d["fps"])
    except ValueError as e:
        say("error", "fps", str(e), "")
        p.fps = timing.Fraction(24)
    if not 0 < float(d["duration"]) <= 3600:
        say("error", "duration", f"{d['duration']} s is outside 0 to 3600", "")
        d["duration"] = 1
    p.frames = timing.frame_count(d["duration"], p.fps)
    if min(d["picture"]) < 16 or max(d["picture"]) > 8192 or any(v != int(v) or v % 2 for v in d["picture"]):
        say("error", "picture", f"{d['picture']} needs two even whole numbers from 16 to 8192", "Video encoders need even sizes, for example [1080, 1080], [1920, 1080] or [1080, 1920].")
        d["picture"] = [2 * max(8, round(float(v) / 2)) for v in d["picture"]]
    if d["delivery"]:
        d["delivery"] = _table(spec.DELIVERY, d["delivery"], "delivery", say)
        c = d["delivery"].get("canvas")
        if c and (c[0] < d["picture"][0] or c[1] < d["picture"][1] or any(v % 2 for v in c)):
            say("error", "delivery.canvas", f"{c} must be even and at least as large as the picture {d['picture']}", "The canvas only adds bars; it never scales the picture.")
    if d["safe_area"] is None:
        d["safe_area"] = dict(left=.05, bottom=.05, right=.95, top=.95)
    d["safe_area"] = s = _table(spec.SAFE, d["safe_area"], "safe_area", say)
    if len(s) == 4 and not (0 <= s["left"] < s["right"] <= 1 and 0 <= s["bottom"] < s["top"] <= 1):
        say("error", "safe_area", f"left {s['left']}, bottom {s['bottom']}, right {s['right']}, top {s['top']} is not a rectangle inside the picture",
            "All four are measured from the bottom left corner as shares of the picture: right and top are positions, not margins. Example: left .04, bottom .04, right .88, top .96")
        d["safe_area"] = dict(left=.05, bottom=.05, right=.95, top=.95)
    d["style"] = _table(spec.STYLE, d["style"], "style", say)
    if d["style"].get("moon"):
        d["style"]["moon"] = _table(spec.MOON, d["style"]["moon"], "style.moon", say)
    for name, q in (d["quality"] or {}).items():
        if name not in spec.PROFILES:
            say("error", f"quality.{name}", "is not a known profile", f"Profiles are {', '.join(spec.PROFILES)}")
        for k in q:
            if k not in spec.QUALITY:
                say("error", f"quality.{name}.{k}", "is not a known setting", _guess(k, spec.QUALITY))
            else:
                _value(spec.QUALITY[k][0], q[k], f"quality.{name}.{k}", say)
    _audio(p, say)
    _textures(p, say)
    _stages(p, say)
    _shots(p, say)
    _cast(p, say)
    _cues(p, say)
    _actions(p, say)
    _effects(p, say)
    return p


def asset(p, value, where, say, kinds=None):
    """A creator's file. Relative paths start at the project folder; spaces are fine; web addresses are refused."""
    if not isinstance(value, str) or not value:
        return None
    if re.match(r"^[a-z][a-z0-9+.-]+://", value, re.I):
        say("error", where, f"{value} is a web address", "Save the file into the project folder and name it here; this tool never downloads anything.")
        return None
    path = Path(value)
    if path.is_absolute():
        say("warning", where, "is an absolute path, so the project will not work on another computer", "Copy the file into the project folder.")
    full = path if path.is_absolute() else p.root / path
    if not full.is_file():
        near = _guess(full.name, [q.name for q in full.parent.iterdir()] if full.parent.is_dir() else [])
        say("error", where, f"there is no file {value}", near or f"Looked for {full}")
        return None
    if kinds and full.suffix.lower() not in kinds:
        say("error", where, f"{full.suffix or 'a file without ending'} is not supported here", f"Use one of {' '.join(sorted(kinds))}")
    p.assets[where] = full.resolve()
    return full


def _audio(p, say):
    a = p.data["audio"]
    if a:
        p.data["audio"] = a = _table(spec.AUDIO, a, "audio", say)
        asset(p, a.get("file"), "audio.file", say, SOUND)
        if a["in"] < 0 or a["delay"] < 0:
            say("error", "audio", "in and delay cannot be negative", "in skips the beginning of the song; delay adds silence before it.")


def _textures(p, say):
    for name, f in p.data["textures"].items():
        if name not in textures.BLOCKS:
            say("error", f"textures.{name}", "is not a block of this toolkit", _guess(name, textures.BLOCKS) or f"Blocks: {', '.join(sorted(textures.BLOCKS))}")
        asset(p, f, f"textures.{name}", say, {".png"})


def _ids(items, where, say):
    seen = {}
    for i, it in enumerate(items):
        k = it.get("id")
        if k is None:
            continue
        if k in seen:
            say("error", f"{where}[{i}].id", f"{k!r} is already used by {where}[{seen[k]}]", "Give each one its own id.")
        seen.setdefault(k, i)
    return seen


def _stages(p, say):
    out = []
    for i, s in enumerate(p.data["stages"]):
        w = f"stages[{i}]"
        s = _table(spec.STAGE, s, w, say)
        if s.get("set") in spec.SETS:
            s["options"] = _table(spec.SETS[s["set"]], s["options"] or {}, f"{w}.options", say)
            if s["set"] == "import":
                asset(p, s["options"].get("file"), f"{w}.options.file", say, {".blend", ".obj"})
        props = []
        for j, q in enumerate(s.get("props") or []):
            kind = q.get("type") if isinstance(q, dict) else None
            if kind not in spec.PROPS:
                say("error", f"{w}.props[{j}].type", f"{kind!r} is not a prop", _guess(kind, spec.PROPS) or f"Props: {', '.join(spec.PROPS)}")
                continue
            q = {"type": kind, **_table(spec.PROPS[kind], q, f"{w}.props[{j}]", say, ignore=("type",))}
            if kind == "lantern" and not q["at"] and not q["held_by"]:
                say("error", f"{w}.props[{j}]", "a lantern needs at or held_by", "")
            props.append(q)
        s["props"] = props
        s["lights"] = [_table(spec.LIGHT, q, f"{w}.lights[{j}]", say) for j, q in enumerate(s.get("lights") or [])]
        out.append(s)
    p.data["stages"] = out
    _ids(out, "stages", say)
    _ids([q for s in out for q in s["props"]], "props", say)
    if not out:
        say("error", "stages", "needs at least one stage", "")
    for i, s in enumerate(out):                                            # far apart, so one set never shows up in another
        s["origin"] = s.get("origin") or [i * 1200.0, 0.0, 0.0]


def _known(kind, value, table, where, say):
    if value is not None and value not in table:
        say("error", where, f"there is no {kind} {value!r}", _guess(value, table) or f"Known: {', '.join(map(str, table)) or 'none'}")
        return False
    return value is not None


def target(p, v, where, say):
    if isinstance(v, dict):
        keys = set(v) - {"part", "offset"}
        if len(keys) != 1 or not keys <= {"actor", "prop", "cue", "camera"}:
            say("error", where, f"a target names exactly one of actor, prop, cue or camera, got {sorted(v)}", "")
            return
        if "actor" in v:
            _known("actor", v["actor"], [c.get("id") for c in p.data["cast"]], where, say)
            if v.get("part", "head") not in ("head", "chest", "hands", "hand.L", "hand.R", "feet"):
                say("error", f"{where}.part", f"{v['part']!r} is not a part", "Parts: head, chest, hands, hand.L, hand.R, feet")
        if "prop" in v:
            _known("prop", v["prop"], [q.get("id") for s in p.data["stages"] for q in s["props"] if q.get("id")], where, say)
        if "cue" in v:
            _known("cue", v["cue"], [c.id for c in p.cues] or [v["cue"]], where, say)
        if "offset" in v:
            _value("point", v["offset"], f"{where}.offset", say)


def _targets(p, table, d, where, say):
    for k, (kind, _) in table.items():
        if kind == "target" and d.get(k) is not None:
            target(p, d[k], f"{where}.{k}", say)


def _shots(p, say):
    d = p.data
    joins = {}
    for k, v in d["joins"].items():
        j = joins[k] = _table(spec.JOIN, v, f"joins.{k}", say)
        if j.get("pitch") is None:
            j["pitch"] = 58.0 if j.get("kind") == "sky" else -58.0
    d["joins"] = joins
    stages, shots = [s.get("id") for s in d["stages"]], []
    for i, s in enumerate(d["shots"]):
        w = f"shots[{i}]"
        s = _table(spec.SHOT, s, w, say, p.fps)
        _known("stage", s.get("stage"), stages, f"{w}.stage", say)
        c = s.get("camera")
        if isinstance(c, dict):
            move = c.get("move") or ("keys" if "keys" in c else None)
            if move not in spec.CAMERA:
                say("error", f"{w}.camera.move", f"{move!r} is not a camera move", _guess(move, spec.CAMERA) or f"Moves: {', '.join(spec.CAMERA)}")
            else:
                c = {"move": move, **_table(spec.CAMERA[move], c, f"{w}.camera", say, p.fps, ignore=("move",))}
                for k in ("join", "join_out"):
                    if c.get(k):
                        _known("join", c[k], joins, f"{w}.camera.{k}", say)
                if move == "keys":
                    c["keys"] = [_table(spec.CAMERA_KEY, k, f"{w}.camera.keys[{j}]", say, p.fps) for j, k in enumerate(c["keys"])]
                    if not c["keys"]:
                        say("error", f"{w}.camera.keys", "needs at least one key", "")
                if c.get("lens") and not 8 <= c["lens"] <= 300:
                    say("error", f"{w}.camera.lens", f"{c['lens']} mm is outside 8 to 300", "")
                s["camera"] = c
        try:
            first = p.frame(s["start"])
        except (ValueError, KeyError):
            continue
        shots.append(Shot(s.get("id"), first, 0, s.get("stage"), s))
    _ids([s.cfg for s in shots], "shots", say)
    if not shots:
        say("error", "shots", "needs at least one shot", "")
        p.shots = [Shot("?", 1, p.frames, stages[0] if stages else "?", {"camera": {}})]
        return
    if shots[0].first != 1:
        say("error", "shots[0].start", f"the first shot starts at frame {shots[0].first}, so the film would open without a camera", "Set its start to 0.")
    for a, b in zip(shots, shots[1:]):
        a.last = b.first - 1
        if b.first <= a.first:
            say("error", f"shots ({b.id})", f"starts at frame {b.first}, not after {a.id} (frame {a.first})", "List the shots in order; each one lasts until the next begins.")
        elif b.first > p.frames:
            say("error", f"shots ({b.id})", f"starts at frame {b.first}, after the last frame {p.frames}", "")
    shots[-1].last = p.frames
    for s in shots:                                                        # a join carries one camera path through the cut
        c = s.cfg["camera"] if isinstance(s.cfg.get("camera"), dict) else {}
        i = shots.index(s)
        if c.get("move") in ("sky_rise", "water_dive", "water_pass"):
            c = {**c, "join": c.get("join_out") or c.get("join")}
            n = shots[i + 1].cfg["camera"] if i + 1 < len(shots) else shots[0].cfg["camera"] if d["loop"] else None
            if (n or c["move"] != "water_pass") and (not n or n.get("join") != c.get("join") or n.get("move") not in ("sky_fall", "water_rise", "water_pass")):
                say("error", f"shots ({s.id})", f"ends in the join {c.get('join')!r}, but the next shot does not come out of it", "Follow sky_rise with sky_fall, and water_dive with water_rise, using the same join.")
    p.shots = shots


def _cast(p, say):
    out, stages = [], [s.get("id") for s in p.data["stages"]]
    for i, c in enumerate(p.data["cast"]):
        w = f"cast[{i}]"
        c = _table(spec.CAST, c, w, say)
        _known("stage", c.get("stage"), stages, f"{w}.stage", say)
        if c["skin"]:
            f = asset(p, c["skin"], f"{w}.skin", say, {".png"})
            if f:
                try:
                    info = skins.inspect(skins.read(f))
                except ValueError as e:
                    info = {"problems": [str(e)], "arms": None, "eyes": None}
                for t in info["problems"]:
                    say("error", f"{w}.skin", t, "")
                c["_skin"] = info
                if info["arms"] and c["arms"] not in ("auto", info["arms"]):
                    say("warning", f"{w}.arms", f"is {c['arms']}, but the skin is drawn for {info['arms']} arms", "Use \"auto\" to follow the skin.")
                if not info["problems"] and not info["eyes"] and not c["face"]:
                    say("warning", f"{w}.skin", "no eyes were found on the painted face, so expressions cannot be made from it",
                        "Give a face map (\"face\"), or keep the rig's own eyes with rig.keep_face_geometry. See references/characters.md.")
        if c["face"]:
            f = asset(p, c["face"], f"{w}.face", say, {".json"})
            if f:
                try:
                    c["_face"] = face_map(json.loads(f.read_text(encoding="utf-8")))
                except (ValueError, TypeError) as e:
                    say("error", f"{w}.face", str(e), "Example: {\"eyes\": [[[1,4],[2,4]], [[5,4],[6,4]]], \"white\": [[1,4],[6,4]], \"mouth\": [[3,6],[4,6]]}")
        for name, f in (c["expressions"] or {}).items():
            if name not in skins.EXPRESSIONS:
                say("error", f"{w}.expressions.{name}", "is not an expression", _guess(name, skins.EXPRESSIONS) or f"Expressions: {', '.join(skins.EXPRESSIONS)}")
            q = asset(p, f, f"{w}.expressions.{name}", say, {".png"})
            if q:
                try:
                    t = skins.read(q)
                    if (t.w, t.h) != (8, 8):
                        say("error", f"{w}.expressions.{name}", f"is {t.w} x {t.h}; a painted face tile is 8 x 8", "")
                except ValueError as e:
                    say("error", f"{w}.expressions.{name}", str(e), "")
        if c["rig"]:
            c["rig"] = _table(spec.RIG, c["rig"], f"{w}.rig", say)
            asset(p, c["rig"].get("file"), f"{w}.rig.file", say, {".blend"})
            if c["rig"]["map"]:
                asset(p, c["rig"]["map"], f"{w}.rig.map", say, {".json"})
            elif c["rig"]["adapter"] == "map":
                say("error", f"{w}.rig.map", "is missing", "The map adapter needs a JSON file with the bone names; see references/characters.md.")
        out.append(c)
    p.data["cast"] = out
    _ids(out, "cast", say)
    who = [c.get("id") for c in out]
    for s in p.data["stages"]:
        for j, q in enumerate(s["props"]):
            if q.get("held_by"):
                _known("actor", q["held_by"], who, f"stage {s.get('id')}.props[{j}].held_by", say)
    for i, s in enumerate(p.shots):
        c = s.cfg.get("camera") or {}
        if c.get("move") in ("lateral", "chase"):
            _known("actor", c.get("subject"), who, f"shots ({s.id}).camera.subject", say)
        if s.cfg.get("subject"):
            _known("actor", s.cfg["subject"], who, f"shots ({s.id}).subject", say)
        if c.get("move") in spec.CAMERA:
            _targets(p, spec.CAMERA[c["move"]], c, f"shots ({s.id}).camera", say)
            for j, k in enumerate(c.get("keys") or []):
                _targets(p, spec.CAMERA_KEY, k, f"shots ({s.id}).camera.keys[{j}]", say)


def face_map(d):
    if not isinstance(d, dict) or not isinstance(d.get("eyes"), list) or len(d["eyes"]) != 2:
        raise ValueError("a face map needs two eyes, each a list of [column, row] on the 8 x 8 face")
    for q in [q for e in d["eyes"] for q in e] + d.get("white", []) + d.get("mouth", []):
        if not (isinstance(q, list) and len(q) == 2 and all(isinstance(v, int) and 0 <= v < 8 for v in q)):
            raise ValueError(f"{q!r} is not a [column, row] between 0 and 7")
    return {"eyes": d["eyes"], "white": d.get("white", []), "mouth": d.get("mouth") or [[3, 6], [4, 6]], "glint": d.get("glint", [])}


def _cues(p, say):
    d = p.data
    p.font = dict(glyphs.FONT)
    if d["glyphs"]:
        f = asset(p, d["glyphs"], "glyphs", say, {".json"})
        if f:
            try:
                p.font = glyphs.load_font(f)
            except (ValueError, TypeError, AttributeError) as e:
                say("error", "glyphs", str(e), "")
    stages = [s.get("id") for s in d["stages"]]
    for k, v in d["placements"].items():
        w = f"placements.{k}"
        v = d["placements"][k] = _table(spec.PLACEMENT, v, w, say)
        _known("stage", v.get("stage"), stages, f"{w}.stage", say)
        if v["at"] is None and v["screen"] is None:
            say("error", w, "needs at [x, y, z] or screen [x, y]", "screen puts the middle of the word at that share of the picture when it is sung; at fixes it in the world.")
        if v["screen"] and not all(0 <= t <= 1 for t in v["screen"]):
            say("error", f"{w}.screen", f"{v['screen']} must lie between 0 and 1", "")
    if not d["cues"]:
        return
    f = asset(p, d["cues"], "cues", say, {".csv", ".json", ".tsv", ".txt"})
    if not f:
        return
    p.cue_file = f
    found, bad = cue_table.parse(f.read_text(encoding="utf-8-sig"), f.name)
    p.problems += bad
    p.problems += cue_table.resolve(found, p.fps, p.frames, p.font, f.name)
    p.cues = found
    places = d["placements"]
    for c in found:
        w = f"{f.name} row {c.row} ({c.id})"
        if not c.placement:
            say("error", w, "has no placement", f"Name one of: {', '.join(places) or 'none defined yet; add one under placements'}")
            continue
        if not _known("placement", c.placement, places, w, say):
            continue
        shot = p.shot_at(c.f_emphasis)
        if places[c.placement].get("stage") != shot.stage:
            say("error", w, f"is sung at frame {c.f_emphasis} in shot {shot.id} (stage {shot.stage}), but its placement {c.placement} stands on stage {places[c.placement].get('stage')}", "Use a placement on the stage of that shot.")
    for i, a in enumerate(found):
        for b in found[i + 1:]:
            if a.placement and a.placement == b.placement and a.f_start <= b.f_last and b.f_start <= a.f_last:
                say("error", f"{f.name} rows {a.row} and {b.row}", f"{a.id} and {b.id} would stand in the same place ({a.placement}) at the same time", "End the first one earlier, or give one its own placement.")


def _span(p, d, where, say, need_end=True):
    """Frames of a start / end pair. Returns False when it cannot be used."""
    try:
        a = p.frame(d["start"])
        b = p.frame(d["end"]) if d.get("end") is not None else None
    except (KeyError, ValueError):
        return False
    if a < 1 or a > p.frames:
        say("error", where, f"starts at frame {a}, outside the film (1 to {p.frames})", "")
        return False
    if b is not None:
        if b <= a:
            say("error", where, f"ends (frame {b}) before it starts (frame {a})", "")
            return False
        if b > p.frames + 1:
            say("error", where, f"ends at frame {b}, after the film ({p.frames})", "Use \"end\" for the end of the film.")
            return False
    return True


def _actions(p, say):
    who, out = [c.get("id") for c in p.data["cast"]], []
    for i, a in enumerate(p.data["actions"]):
        w = f"actions[{i}]"
        kind = a.get("do") if isinstance(a, dict) else None
        if kind not in spec.ACTIONS:
            say("error", f"{w}.do", f"{kind!r} is not an action", _guess(kind, spec.ACTIONS) or f"Actions: {', '.join(spec.ACTIONS)}")
            continue
        a = _table(spec.ACTIONS[kind], a, w, say, p.fps)
        w = f"{w} ({a.get('actor')} {kind})"
        _known("actor", a.get("actor"), who, w, say)
        _targets(p, spec.ACTIONS[kind], a, w, say)
        if kind in ("walk", "run") and bool(a["to"]) == bool(a["path"]):
            say("error", w, "needs either to [x, y, z] or path [[...], ...]", "")
        if kind == "join_hands":
            _known("actor", a.get("with"), who, f"{w}.with", say)
        if kind == "enter":
            _known("stage", a.get("stage"), [s.get("id") for s in p.data["stages"]], w, say)
        if kind == "face" and a.get("expression") not in skins.EXPRESSIONS:
            say("error", f"{w}.expression", f"{a.get('expression')!r} is not an expression", _guess(a.get("expression"), skins.EXPRESSIONS) or f"Expressions: {', '.join(skins.EXPRESSIONS)}")
        if _span(p, a, w, say):
            out.append(a)
    p.data["actions"] = out
    for who_ in who:
        moves = sorted((p.frame(a["start"]), p.frame(a["end"]), a["do"]) for a in out if a["actor"] == who_ and a["do"] in ("walk", "run", "turn", "jump"))
        for (a0, a1, x), (b0, _, y) in zip(moves, moves[1:]):
            if b0 < a1:
                say("error", f"actions of {who_}", f"{y} starts at frame {b0} while {x} is still going (to frame {a1})", "Let one movement of the feet end before the next begins.")


def _effects(p, say):
    out, stages = [], [s.get("id") for s in p.data["stages"]]
    for i, e in enumerate(p.data["effects"]):
        w = f"effects[{i}]"
        kind = e.get("type") if isinstance(e, dict) else None
        if kind not in spec.EFFECTS:
            say("error", f"{w}.type", f"{kind!r} is not an effect", _guess(kind, spec.EFFECTS) or f"Effects: {', '.join(spec.EFFECTS)}")
            continue
        e = {"type": kind, **_table(spec.EFFECTS[kind], e, w, say, p.fps, ignore=("type",))}
        w = f"{w} ({kind})"
        if "stage" in e:
            _known("stage", e.get("stage"), stages, f"{w}.stage", say)
        if "actor" in e:
            _known("actor", e.get("actor"), [c.get("id") for c in p.data["cast"]], f"{w}.actor", say)
        if "box" in e and not (isinstance(e["box"], list) and len(e["box"]) == 2 and all(isinstance(c, list) and len(c) == 3 for c in e["box"]) and all(a < b for a, b in zip(*e["box"]))):
            say("error", f"{w}.box", f"needs two corners [[x0, y0, z0], [x1, y1, z1]] with the first one lower, got {e['box']}", "")
            continue
        if kind == "heart":
            e["keys"] = [_table(spec.HEART_KEY, k, f"{w}.keys[{j}]", say, p.fps) for j, k in enumerate(e["keys"])]
            for j, k in enumerate(e["keys"]):
                if (k.get("at") is None) == (k.get("screen") is None):
                    say("error", f"{w}.keys[{j}]", "needs either at or screen", "")
                if k.get("at") is not None:
                    target(p, k["at"], f"{w}.keys[{j}].at", say)
        if kind == "stream" and len(e.get("path") or []) != 3:
            say("error", f"{w}.path", "needs three points: where it begins, where it bends, where it ends", "")
            continue
        if "start" not in e or _span(p, e, w, say):
            out.append(e)
    p.data["effects"] = out
