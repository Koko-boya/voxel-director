#!/usr/bin/env python3
"""Build the release archive from an explicit list of files.

  python tools/package.py            dist/voxel-director-<version>.zip, .zip.sha256 and RELEASE_NOTES-<version>.md

The archive holds exactly one folder, voxel-director/. A file that is not on the list stops the build, so nothing gets in by accident. The same input gives the same bytes. Publishes nothing."""
import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "voxel-director"
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "tools"), str(SKILL / "scripts")]
import scan  # noqa: E402
from vdlib import VERSION  # noqa: E402

ALLOW = """
SKILL.md
THIRD_PARTY_NOTICES.md
scripts/vd.py
scripts/vdlib/__init__.py
scripts/vdlib/{analyse,config,cues,doctor,glyphs,manifest,media,png,quality,report,sheets,skins,spec,starter,textures,timing,tools,viewer,work}.py
scripts/vdblend/{__init__,acting,camera,checks,core,effects,entry,film,particles,proofs,render,rigs,sets,skeleton,traveler,typography,world}.py
references/{setup,workflow,project-file,cues-and-lyrics,camera,characters,sets-and-effects,checks-and-review,render-and-export,integrations}.md
assets/{viewer,marker}.html
assets/templates/demo/{project.json,cues.csv}
assets/templates/landscape-loop/{project.json,cues.csv}
assets/templates/lyric-square/{project.json,cues.csv}
assets/templates/silent-short/project.json
"""
STAMP = (2026, 1, 1, 0, 0, 0)                                              # fixed, so that the checksum depends on the content alone


def expand(text):
    out = []
    for line in text.split():
        m = re.match(r"(.*)\{(.*)\}(.*)", line)
        out += [m[1] + x + m[3] for x in m[2].split(",")] if m else [line]
    return sorted(out)


def notes(version):
    """The section of this version in CHANGELOG.md."""
    m = re.search(rf"^## {re.escape(version)}[^\n]*\n(.*?)(?=^## |\Z)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.S | re.M)
    if not m:
        sys.exit(f"CHANGELOG.md has no section for {version}")
    return m[1].strip()


def main():
    allow = expand(ALLOW)
    extra = [x for x in ("LICENSE", "LICENSE.txt") if (SKILL / x).is_file()]           # joins the package as soon as the maintainers add one
    there = {p.relative_to(SKILL).as_posix() for p in SKILL.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    missing, unknown = set(allow) - there, there - set(allow) - set(extra)
    if missing or unknown:
        sys.exit("The skill folder and the list in tools/package.py differ.\n" + "".join(f"  missing: {x}\n" for x in sorted(missing)) + "".join(f"  not on the list: {x}\n" for x in sorted(unknown)))
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    out = dist / f"voxel-director-{VERSION}.zip"
    part = out.with_suffix(".part")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(allow + extra):
            data = (SKILL / name).read_bytes().replace(b"\r\n", b"\n")
            info = zipfile.ZipInfo(f"voxel-director/{name}", STAMP)
            info.compress_type, info.create_system = zipfile.ZIP_DEFLATED, 3
            info.external_attr = (0o755 if name == "scripts/vd.py" else 0o644) << 16
            z.writestr(info, data)
    found = scan.scan(part) if zipfile.is_zipfile(part) else [("archive", 0, "damaged", "")]
    if found:
        part.unlink()
        sys.exit("Not packaged:\n" + "\n".join(f"  {n}:{l}: {k}: {t}" for n, l, k, t in found))
    part.replace(out)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    out.with_name(out.name + ".sha256").write_text(f"{digest}  {out.name}\n", encoding="ascii", newline="\n")
    text = f"# Voxel Director {VERSION} (draft)\n\n{notes(VERSION)}\n\n## Files\n\n| File | SHA-256 |\n|---|---|\n| `{out.name}` | `{digest}` |\n"
    if not extra:
        text += "\n> **Draft note for the maintainers:** no licence has been chosen yet. Without one, nobody may legally use or share this code. Decide before publishing.\n"
    (dist / f"RELEASE_NOTES-{VERSION}.md").write_text(text, encoding="utf-8", newline="\n")
    print(f"{out}\n{len(allow) + len(extra)} files, {out.stat().st_size / 1024:.0f} KB\nSHA-256 {digest}")
    if not extra:
        print("Note: no licence file. Choose one before publishing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
