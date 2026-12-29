"""Results of checks: every line is pass, fail, warning or untested, with the frames, the evidence and what to do about it."""
import datetime
from pathlib import Path

from . import VERSION, manifest, timing

ORDER = ("fail", "warning", "untested", "pass")


class Report:
    def __init__(self, title, fps=None, scope=""):
        self.title, self.fps, self.scope, self.lines, self.facts = title, fps, scope, [], {}

    def add(self, status, check, evidence, frames=(), fix=""):
        assert status in ORDER, status
        frames = sorted({int(f) for f in frames})
        self.lines.append({"status": status, "check": check, "evidence": evidence, "frames": frames, "times": [timing.stamp(f, self.fps) for f in frames[:12]] if self.fps else [], "fix": fix if status != "pass" else ""})

    def judge(self, ok, check, evidence, frames=(), fix="", soft=False):
        self.add("pass" if ok else "warning" if soft else "fail", check, evidence, () if ok else frames, fix)
        return ok

    def count(self, status):
        return sum(x["status"] == status for x in self.lines)

    @property
    def ok(self):
        return not self.count("fail")

    def summary(self):
        return ", ".join(f"{self.count(s)} {s}" for s in ("pass", "fail", "warning", "untested"))

    def save(self, folder, name="report"):
        folder = Path(folder)
        manifest.write_json(folder / f"{name}.json", {"title": self.title, "scope": self.scope, "toolkit": VERSION, "written": datetime.datetime.now().isoformat(timespec="seconds"), "summary": {s: self.count(s) for s in ORDER},
                                                     "facts": self.facts, "checks": self.lines})
        md = [f"# {self.title}", "", self.scope, "", f"**{self.summary()}**", ""]
        if self.facts:
            md += ["| Measured | Value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in self.facts.items() if not isinstance(v, (list, dict))] + [""]
        for s in ORDER:
            rows = [x for x in self.lines if x["status"] == s]
            if rows:
                md += [f"## {s.capitalize()}", ""]
                for x in rows:
                    where = f" Frames {spans_text(x['frames'])}" + (f" ({x['times'][0]})" if x["times"] else "") + "." if x["frames"] else ""
                    md.append(f"- **{x['check']}**: {x['evidence']}{where}" + (f" *Fix:* {x['fix']}" if x["fix"] else ""))
                md.append("")
        path = folder / f"{name}.md"
        part = path.with_name(path.name + ".part")
        part.write_text("\n".join(md), encoding="utf-8")
        part.replace(path)
        return path

    def text(self):
        out = []
        for s in ORDER:
            for x in self.lines:
                if x["status"] == s:
                    where = f" [frames {spans_text(x['frames'])}]" if x["frames"] else ""
                    out.append(f"  {s.upper():8} {x['check']}: {x['evidence']}{where}" + (f"\n           fix: {x['fix']}" if x["fix"] else ""))
        return "\n".join(out)


def spans_text(frames, most=6):
    s = manifest.spans(frames)
    return ", ".join(f"{a}-{b}" if b > a else str(a) for a, b in s[:most]) + (f" and {len(s) - most} more" if len(s) > most else "")
