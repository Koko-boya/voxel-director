#!/usr/bin/env python3
"""Look for things that must not be published: private paths, account names, secrets, media and production files.

  python tools/scan.py                       the repository (without private/, dist/ and .git/)
  python tools/scan.py dist/some-release.zip a finished archive
  python tools/scan.py --words list.txt      also look for your own words, one per line (keep that list outside the repository)

Exit code 1 when something was found."""
import argparse
import getpass
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {".git", "private", "dist", "scratch", "__pycache__"}
TEXT = {".py", ".md", ".json", ".csv", ".html", ".yml", ".yaml", ".txt", ".toml", ".cfg", ""}
NEVER = {".blend", ".blend1", ".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".mov", ".avi", ".mkv", ".exr", ".hdr", ".fbx", ".obj", ".mtl", ".ttf", ".otf", ".woff", ".woff2", ".zip", ".7z", ".rar", ".pem", ".key", ".pyc", ".log", ".env"}
MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".webm"}
MEDIA_OK = ("docs/images/",)                                               # rendered from the shipped demo; see docs/images/README.md
PATTERNS = {
    "Windows path": r"\b[A-Za-z]:[\\/](?!/|Program Files)(?:[\w .-]+[\\/])+",
    "home folder": r"/(?:home|Users)/[a-z0-9_.-]+/",
    "e-mail address": r"\b[\w.+-]+@[\w-]+\.[a-z]{2,}\b",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "access token": r"\b(?:ghp_|gho_|github_pat_|sk-[A-Za-z0-9]|xox[abp]-|AKIA[0-9A-Z]{12}|AIza[0-9A-Za-z_-]{20})[\w-]*",
    "password in text": r"(?i)\b(?:password|passwd|secret|api[_-]?key)\b\s*[:=]\s*[\"'][^\"']{6,}[\"']",
}
ALLOWED = {"tools/scan.py"}                                                # this file spells the patterns


def files(target):
    if target.is_file():
        with zipfile.ZipFile(target) as z:
            for i in z.infolist():
                if not i.is_dir():
                    yield i.filename, z.read(i)
    else:
        for p in sorted(target.rglob("*")):
            rel = p.relative_to(target)
            if p.is_file() and not SKIP & set(rel.parts):
                yield rel.as_posix(), p.read_bytes()


def scan(target, words=()):
    found = []
    user = getpass.getuser()
    words = [*words, *([user] if len(user) > 3 and user.lower() not in ("runner", "root", "user", "admin", "administrator") else [])]
    for name, data in files(Path(target)):
        end = Path(name).suffix.lower()
        if end in NEVER or Path(name).name.lower() in (".env", "id_rsa"):
            found.append((name, 0, "file type", end))
        elif end in MEDIA and not name.startswith(MEDIA_OK):
            found.append((name, 0, "picture or video outside docs/images", end))
        if end in MEDIA:                                                   # programs write paths and names into media files as well
            text = data.decode("latin-1")
            found += [(name, 0, "name inside the file", w) for w in words if w.lower() in text.lower()]
            continue
        if end not in TEXT:
            found.append((name, 0, "unexpected file type", end))
            continue
        if name in ALLOWED:
            continue
        for n, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            found += [(name, n, k, m[0]) for k, p in PATTERNS.items() for m in re.finditer(p, line)]
            found += [(name, n, "listed word", w) for w in words if re.search(rf"(?<![A-Za-z0-9]){re.escape(w)}(?![A-Za-z0-9])", line, re.I)]
    return found


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("target", nargs="?", default=str(ROOT))
    a.add_argument("--words", help="text file with further words to look for")
    a = a.parse_args()
    words = [w.strip() for w in Path(a.words).read_text(encoding="utf-8").splitlines() if w.strip()] if a.words else []
    found = scan(a.target, words)
    for name, n, kind, text in found:
        print(f"{name}:{n}: {kind}: {text}")
    print(f"{len(found)} finding(s) in {Path(a.target).name}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
