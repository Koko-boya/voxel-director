"""Measurements on the decoded picture. They work on any video; a project adds what it knows about its cuts, words and loop."""
import operator
from statistics import median

from . import glyphs, media


def small(w, h, longest=160):
    k = longest / max(w, h)
    return max(2, round(w * k)), max(2, round(h * k))


def difference(a, b):
    return sum(map(abs, map(operator.sub, a, b))) / len(a)


def scan(source, w, h, fps=None, first=1, crop=None):
    """Every frame once: how light it is and how far it is from the one before (mean of 255), plus the last-to-first step."""
    sw, sh = small(crop[2], crop[3]) if crop else small(w, h)
    light, step, prev, start, second = [], [None], None, None, None
    for b in media.raw_frames(source, sw, sh, fps, first, crop):
        light.append(sum(b) / len(b))
        if prev is None:
            start = b
        else:
            step.append(difference(b, prev))
        prev = b
    return {"frames": len(light), "light": light, "step": step[:len(light)], "seam": difference(start, prev) if light else None, "size": [sw, sh]}


def around(step, f, reach=4, skip=()):
    """Typical step near frame f (1-based), without f itself."""
    v = [step[k - 1] for k in range(f - reach, f + reach + 1) if k != f and k not in skip and 2 <= k <= len(step)]
    return median(v) if v else 0.0


def findings(s, still=.05, black=3.0, flash=14.0):
    """Repeated, black and flashing frames, and places that look like hard cuts."""
    step, light, n = s["step"], s["light"], s["frames"]
    calm = [k for k in range(2, n + 1) if step[k - 1] < still]
    runs, out = [], []
    for k in calm:
        if out and k == out[-1] + 1:
            out.append(k)
        else:
            if len(out) > 1:
                runs.append(out)
            out = [k]
    if len(out) > 1:
        runs.append(out)
    flashes = [k for k in range(2, n) if light[k - 1] - light[k - 2] > flash and any(light[k - 1] - light[j - 1] > .6 * flash for j in range(k + 1, min(n, k + 6) + 1))]
    cuts = [k for k in range(2, n + 1) if step[k - 1] > 9 and step[k - 1] > 3.2 * max(around(step, k), .6)]
    return {"repeated": calm, "frozen": [k for r in runs for k in r], "black": [k for k in range(1, n + 1) if light[k - 1] < black], "flashes": flashes, "cuts": cuts}


GAMMA = [(v / 255) ** 2.2 for v in range(256)]


def cell_points(box, ch, font):
    """(lit points, empty points) of one letter on the picture. box = its corners: bottom left, bottom right, top right, top left, each (x, y) from the bottom left of the picture."""
    lit, gap = [], []
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = box
    for c in range(glyphs.COLS):
        for r in range(glyphs.ROWS):
            s, t = (c + .5) / glyphs.COLS, (r + .5) / glyphs.ROWS
            x = (1 - t) * ((1 - s) * ax + s * bx) + t * ((1 - s) * dx + s * cx)
            y = (1 - t) * ((1 - s) * ay + s * by) + t * ((1 - s) * dy + s * cy)
            (lit if (c, r) in font[ch] else gap).append((x, y))
    return lit, gap


def word_light(source, w, h, log, words, font=glyphs.FONT, fps=None, first=1, crop=None):
    """{cue id: {frame: (light of the letters, light between them, weakest letter's contrast)}} measured in the decoded picture.

    log = {cue id: {frame: {"boxes": [...]}}} from the Blender check; words = {cue id: text}. Contrast 1.0 means a letter is no brighter than its gaps."""
    k = min(1.0, 960 / max(w, h))
    dw, dh = max(2, round(w * k)), max(2, round(h * k))
    out = {i: {} for i in words}
    for n, b in enumerate(media.raw_frames(source, dw, dh, fps, first, crop)):
        f = first + n
        for i, text in words.items():
            e = log.get(i, {}).get(str(f)) or log.get(i, {}).get(f)
            if not e:
                continue
            on, off, ratio = [], [], []
            for ch, box in zip([c for c in glyphs.fold(text, font) if c != " "], e["boxes"]):
                lit, gap = cell_points(box, ch, font)
                val = []
                for pts in (lit, gap):
                    v = []
                    for x, y in pts:
                        px, py = int(x * dw), int((1 - y) * dh)
                        if 0 <= px < dw and 0 <= py < dh:
                            j = 3 * (py * dw + px)
                            v.append(.2126 * GAMMA[b[j]] + .7152 * GAMMA[b[j + 1]] + .0722 * GAMMA[b[j + 2]])
                    val.append(sum(v) / len(v) if v else None)
                if None not in val:
                    on.append(val[0])
                    off.append(val[1])
                    ratio.append((val[0] + .01) / (val[1] + .01))
            if on:
                out[i][f] = (sum(on) / len(on), sum(off) / len(off), min(ratio))
    return out


def judge_cues(light, cues, log, tolerance=2, contrast=1.5, reach=12):
    """One result per cue. The emphasis is the brightest frame near the wanted one; its signed error is positive when the word is late."""
    out = []
    for c in cues:
        d = light.get(c.id, {})
        near = [f for f in d if c.f_emphasis - reach <= f <= min(c.f_emphasis + reach, max(c.f_last, c.f_emphasis + tolerance + 2))]
        main = max(near, key=lambda f: d[f][0]) if near else None
        entry = lambda f: log.get(c.id, {}).get(str(f)) or log.get(c.id, {}).get(f) or {}
        good = [f for f in d if d[f][2] >= contrast and entry(f).get("safe", True) and entry(f).get("visible", 1) >= .95]
        read = [f for f in good if c.f_emphasis - 1 <= f <= c.f_last]
        want = max(1, c.f_last - c.f_emphasis + 1)
        out.append({"id": c.id, "text": c.text, "status": c.status, "wanted": c.f_emphasis, "measured": main, "error": None if main is None else main - c.f_emphasis, "readable_first": min(good) if good else None,
                    "readable_last": max(good) if good else None, "readable_share": min(1.0, round(len(read) / want, 2)), "contrast": round(median([d[f][2] for f in read]), 2) if read else 0.0,
                    "ok": main is not None and abs(main - c.f_emphasis) <= tolerance})
    return out


def region_light(source, w, h, regions, crop=None):
    """Mean light per frame inside named rectangles (left, bottom, right, top as shares of the picture): cue checks on a video without its project."""
    k = min(1.0, 640 / max(w, h))
    dw, dh = max(2, round(w * k)), max(2, round(h * k))
    out = {n: [] for n in regions}
    for b in media.raw_frames(source, dw, dh, crop=crop):
        for name, (l, bo, r, t) in regions.items():
            x0, x1, y0, y1 = int(l * dw), max(int(l * dw) + 1, int(r * dw)), int((1 - t) * dh), max(int((1 - t) * dh) + 1, int((1 - bo) * dh))
            v = [sum(b[3 * (y * dw + x0):3 * (y * dw + x1)]) for y in range(y0, y1)]
            out[name].append(sum(v) / (3 * (x1 - x0) * (y1 - y0)))
    return out


def rises(level, smallest=2.0):
    """Frames at which a region gets clearly brighter, strongest first."""
    d = [(level[i] - level[i - 1], i + 1) for i in range(1, len(level))]
    return [f for v, f in sorted(d, reverse=True) if v > smallest][:8]


def sharpness(rgb, w, h):
    """Mean difference between neighbouring pixels: a plain number to compare two crops of the same picture."""
    g = [(rgb[i] * 3 + rgb[i + 1] * 6 + rgb[i + 2]) / 10 for i in range(0, len(rgb), 3)]
    across = sum(abs(g[y * w + x] - g[y * w + x - 1]) for y in range(h) for x in range(1, w))
    down = sum(abs(g[y * w + x] - g[(y - 1) * w + x]) for y in range(1, h) for x in range(w))
    return (across + down) / max(1, 2 * w * h - w - h)


def optical_flow(source, w, h, fps, crop=None):
    """Median speed of tracked details in % of picture height per second, or None without OpenCV. It includes actors, effects and lettering, not only the camera."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    k = 360 / max(w, h)
    dw, dh = max(2, round(w * k)), max(2, round(h * k))
    prev, out = None, [None]
    for b in media.raw_frames(source, dw, dh, crop=crop):
        g = cv2.cvtColor(np.frombuffer(b, np.uint8).reshape(dh, dw, 3), cv2.COLOR_RGB2GRAY)
        if prev is not None:
            speed, p = None, cv2.goodFeaturesToTrack(prev, 300, .01, 6)
            if p is not None and len(p) >= 15:
                q, a, _ = cv2.calcOpticalFlowPyrLK(prev, g, p, None, winSize=(21, 21), maxLevel=4)
                back, c, _ = cv2.calcOpticalFlowPyrLK(g, prev, q, None, winSize=(21, 21), maxLevel=4)
                ok = (a[:, 0] == 1) & (c[:, 0] == 1) & (np.linalg.norm((back - p)[:, 0], axis=1) < 1.0)
                if ok.sum() >= 15:
                    speed = round(float(np.median(np.linalg.norm((q - p)[ok, 0], axis=1))) / dh * float(fps) * 100, 2)
            out.append(speed)
        prev = g
    return out
