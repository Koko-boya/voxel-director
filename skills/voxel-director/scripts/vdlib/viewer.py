"""Local review pages: videos side by side with their own time offsets, and a page for marking words by ear. Both are single files that load nothing from the web."""
import html
import json
import os
from pathlib import Path
from urllib.parse import quote

from . import ASSETS


def link(target, page):
    """A video as the page can reach it: relative when possible, so the folder can be moved."""
    try:
        path = os.path.relpath(Path(target).resolve(), Path(page).resolve().parent).replace(os.sep, "/")
    except ValueError:                                                     # another drive on Windows
        return Path(target).resolve().as_uri()
    return "/".join(p if p == ".." else quote(p) for p in path.split("/"))


def fill(template, data, title):
    text = (ASSETS / template).read_text(encoding="utf-8")
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return text.replace("__TITLE__", html.escape(title)).replace("/*__DATA__*/null", blob)


def write(path, title, clips, notes=(), marks=()):
    """clips = [{"file", "name", "offset", "motion": [...], "fps"}]; notes = [{"title", "at", "length", "text"}]; marks = [{"t", "label"}]"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"clips": [{**c, "file": link(c["file"], path)} for c in clips], "notes": list(notes), "marks": list(marks)}
    path.write_text(fill("viewer.html", data, title), encoding="utf-8")
    return path


def marker(path, title, words, fps, audio=None, shift=0.0):
    """shift = film time minus time in the sound file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(fill("marker.html", {"words": words, "fps": float(fps), "shift": round(float(shift), 6), "audio": link(audio, path) if audio else None}, title), encoding="utf-8")
    return path
