"""The cue table: one CSV or JSON file, one row per sung or spoken word (or phrase).

    id,text,start,emphasis,end,placement,style,status,note
    home_1,HOME,2.10,2.35,3.60,river,amber,verified,
    home_2,HOME,5.00,,6.40,sky,,estimate,breath before it

id         names this occurrence, so a repeated word can have its own time and place. Left out: the text plus a counter (home_1, home_2 ...).
start      the word begins to appear          emphasis   its main light; left out = start          end   exclusive: gone from here on
status     verified (checked by ear or measured) or estimate. Estimates are reported as such by every check.
"""
import csv
import io
import json
import re
from dataclasses import dataclass, field

from . import glyphs, timing

FIELDS = ["id", "text", "start", "emphasis", "end", "placement", "style", "status", "note"]
STATUS = ("verified", "estimate")


@dataclass
class Cue:
    id: str
    text: str
    start: object
    emphasis: object
    end: object
    placement: str = ""
    style: str = ""
    status: str = "estimate"
    note: str = ""
    row: int = 0
    f_start: int = 0
    f_emphasis: int = 0
    f_last: int = 0
    extra: dict = field(default_factory=dict)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "word"


def rows_of(text, name):
    if name.lower().endswith(".json"):
        data = json.loads(text)
        rows = data.get("cues", []) if isinstance(data, dict) else data
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("a JSON cue file is a list of objects, or {\"cues\": [...]}")
        return [(i, r) for i, r in enumerate(rows, 1)]
    sample = [line for line in text.lstrip("\ufeff").splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if not sample:
        return []
    sep = max(",;\t", key=sample[0].count)
    reader = csv.DictReader(io.StringIO("\n".join(sample)), delimiter=sep, skipinitialspace=True)
    names = [(n or "").strip().lower() for n in reader.fieldnames or []]
    if "text" not in names or "start" not in names:
        raise ValueError("the first line must name the columns; text and start are required, for example: id,text,start,emphasis,end,placement")
    reader.fieldnames = names
    return [(i, r) for i, r in enumerate(reader, 2)]


def parse(text, name="cues.csv"):
    """(cues, problems). A problem is (level, where, message, fix)."""
    cues, bad, count = [], [], {}
    try:
        rows = rows_of(text, name)
    except (ValueError, json.JSONDecodeError) as e:
        return [], [("error", name, str(e), "Start from the sample cue sheet that `init` writes.")]
    for n, row in rows:
        where = f"{name} row {n}"
        get = lambda k: "" if row.get(k) is None else str(row.get(k)).strip()
        word = get("text")
        if not word:
            bad.append(("error", where, "a cue without text", "Write the word, or delete the row. Missing words are never invented."))
            continue
        count[slug(word)] = count.get(slug(word), 0) + 1
        cid = get("id") or f"{slug(word)}_{count[slug(word)]}"
        times = {}
        for k in ("start", "emphasis", "end"):
            if not get(k):
                times[k] = None
                continue
            try:
                times[k] = timing.seconds(get(k))
            except ValueError as e:
                bad.append(("error", f"{where} ({cid})", f"{k}: {e}", ""))
                times[k] = None
        if times["start"] is None:
            bad.append(("error", f"{where} ({cid})", "start is missing", "Mark the word with `vd.py mark`, or type its time."))
            continue
        status = get("status").lower() or "estimate"
        if status not in STATUS:
            bad.append(("error", f"{where} ({cid})", f"status {status!r}", "Use verified or estimate."))
        cues.append(Cue(cid, word, times["start"], times["emphasis"] if times["emphasis"] is not None else times["start"], times["end"],
                        get("placement"), get("style"), status, get("note"), n))
    seen = {}
    for c in cues:
        if c.id in seen:
            bad.append(("error", f"{name} row {c.row}", f"the id {c.id!r} is already used in row {seen[c.id]}", "Give every occurrence of a repeated word its own id."))
        seen[c.id] = c.row
    return cues, bad


def resolve(cues, fps, total, font=glyphs.FONT, name="cues.csv", hold=1.2):
    """Work out frames in place and return problems that would make a cue impossible to show."""
    bad = []
    for c in cues:
        where = f"{name} row {c.row} ({c.id})"
        if c.end is None:
            c.end = min(c.emphasis + timing.Fraction(str(hold)), timing.time_of(total + 1, fps))
            bad.append(("warning", where, f"no end given; it leaves {hold} s after its emphasis", "Write an end time if the word should stay longer or leave earlier."))
        c.f_start, c.f_emphasis = timing.frame_at(c.start, fps), timing.frame_at(c.emphasis, fps)
        c.f_last = timing.last_frame_before(c.end, fps)
        if c.start < 0:
            bad.append(("error", where, f"starts before the film ({float(c.start):.3f} s)", "Times count from the first frame of the film, not from the song file."))
        if not c.start <= c.emphasis < c.end:
            bad.append(("error", where, f"needs start <= emphasis < end, got {float(c.start):.3f} / {float(c.emphasis):.3f} / {float(c.end):.3f} s", ""))
        elif c.f_last < c.f_emphasis:
            bad.append(("error", where, "is shorter than one frame", "Move the end later."))
        elif float(c.end - c.start) < .25:
            bad.append(("warning", where, f"is on screen for {float(c.end - c.start):.2f} s, too short to read", "Give it at least 0.25 s, better 0.6 s."))
        if c.f_emphasis > total:
            bad.append(("error", where, f"its emphasis (frame {c.f_emphasis}) lies after the last frame ({total})", "Shorten the cue list or lengthen the film."))
        elif c.f_last > total:
            bad.append(("warning", where, f"ends after the film; cut at frame {total}", ""))
            c.f_last = total
        gone = glyphs.missing(c.text, font)
        if gone:
            bad.append(("error", where, f"no block letter for {' '.join(map(repr, gone))}", "Change the text, or add the characters in a glyph file (\"glyphs\" in project.json)."))
    return bad


def to_csv(cues):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(FIELDS)
    for c in cues:
        t = lambda v: "" if v is None else f"{float(v):.3f}"
        w.writerow([c.id, c.text, t(c.start), t(c.emphasis), t(c.end), c.placement, c.style, c.status, c.note])
    return out.getvalue()
