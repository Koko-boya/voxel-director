"""Skins and faces on the classic 64 x 64 layout: two original travelers, checks for a creator's own skin, and a guarded atlas of face expressions.

The creator's skin file is never changed. Expressions are painted on a copy of its own 8 x 8 face patch, so scars, beards or freckles stay.
"""
import random

from .png import Picture, load

FACE = (8, 8)                                                              # top left of the front of the head in the skin
CELL, PAD = 16, 4                                                          # one atlas tile with its guard border, in pixels
EXPRESSIONS = ["neutral", "blink", "smile", "happy", "sad", "surprised", "talk", "look_left", "look_right", "look_down", "wink"]

# where each part sits: name -> (left, top, width, height, depth) of its unwrapped box; "+": outer layer
LAYOUT = {"head": (0, 0, 8, 8, 8), "head+": (32, 0, 8, 8, 8), "torso": (16, 16, 8, 12, 4), "torso+": (16, 32, 8, 12, 4), "arm.R": (40, 16, 4, 12, 4), "arm.R+": (40, 32, 4, 12, 4),
          "arm.L": (32, 48, 4, 12, 4), "arm.L+": (48, 48, 4, 12, 4), "leg.R": (0, 16, 4, 12, 4), "leg.R+": (0, 32, 4, 12, 4), "leg.L": (16, 48, 4, 12, 4), "leg.L+": (0, 48, 4, 12, 4)}


def box_uv(part, slim=False):
    """{side: (x, y, w, h)} in skin pixels. right / left are the character's own."""
    x, y, w, h, d = LAYOUT[part]
    if slim and part.startswith("arm"):
        w = 3
    return {"top": (x + d, y, w, d), "bottom": (x + d + w, y, w, d), "right": (x, y + d, d, h), "front": (x + d, y + d, w, h), "left": (x + d + w, y + d, d, h), "back": (x + 2 * d + w, y + d, w, h)}


def _hex(h):
    return (*(int(h[i:i + 2], 16) for i in (1, 3, 5)), 255)


# ---------------------------------------------------------------- the two travelers
LOOKS = {
    "moss": dict(slim=False, skin="#c98f62", hood="#2f6a55", hood2="#255343", coat="#3d7f63", trim="#e2c98a", belt="#6b4326", sleeve="#e6dcc3", glove="#7b4c2b", legs="#4a4337", boots="#7b4c2b",
                 eye="#1d2b33", glint="#f3fbff", brow="#7d5234", lip="#9a5b45", cheek="#dd9a74", hair=None),
    "ember": dict(slim=True, skin="#e9b994", hood="#2b3357", hood2="#222947", coat="#c25634", trim="#f0b14a", belt="#2b3357", sleeve="#c25634", glove="#f0b14a", legs="#2b3357", boots="#4b2f2a",
                  eye="#3a2222", glint="#fff6ea", brow="#8a5a3f", lip="#b5605a", cheek="#f0a488", hair="#7d4229"),
}
EYES = {"eyes": [[[1, 3], [1, 4]], [[6, 3], [6, 4]]], "glint": [[1, 3], [6, 3]], "white": [], "mouth": [[3, 6], [4, 6]]}


def paint_traveler(look):
    """The whole skin of one of the original travelers."""
    c = {k: _hex(v) if isinstance(v, str) else v for k, v in LOOKS[look].items()}
    p, rng, slim = Picture(64, 64, fill=(0, 0, 0, 0)), random.Random(look), c["slim"]

    def tone(rgba, k=.05):
        f = 1 + rng.uniform(-k, k)
        return (*(max(0, min(255, round(v * f))) for v in rgba[:3]), 255)

    def side(part, name, paint):
        x, y, w, h = box_uv(part, slim)[name]
        for j in range(h):
            for i in range(w):
                q = paint(i, j, w, h)
                if q is not None:
                    p.put(x + i, y + j, tone(q))
    ALL = ("top", "bottom", "right", "front", "left", "back")
    for s in ALL:
        side("head", s, lambda i, j, w, h, s=s: c["skin"] if s in ("front", "bottom") else c["hair"] or c["skin"])
    if c["hair"]:                                                          # a straight fringe and side locks
        side("head", "front", lambda i, j, w, h: c["hair"] if j == 0 or (j == 1 and i in (0, 3, 4, 7)) or (i in (0, 7) and j < 4) else None)
        for s in ("top", "right", "left", "back"):
            side("head+", s, lambda i, j, w, h, s=s: (c["trim"] if s != "top" and j == 2 else c["hood"] if s == "top" and 2 <= i < 6 and 2 <= j < 6 else None))
        side("head+", "front", lambda i, j, w, h: c["trim"] if j == 1 and i in (0, 7) else c["hood"] if j == 1 and i in (2, 3, 4, 5) else None)
    else:                                                                  # a hood with a leaf-coloured seam and an open face
        for s in ("top", "right", "left", "back"):
            side("head+", s, lambda i, j, w, h: c["hood2"] if (i + 2 * j) % 7 == 0 else c["hood"])
        side("head+", "front", lambda i, j, w, h: c["trim"] if (j == 0 and i in (3, 4)) else c["hood"] if j == 0 or i in (0, 7) or (j == 1 and i in (1, 6)) else None)
        side("head", "front", lambda i, j, w, h: c["brow"] if j == 0 else None)
    for s in ALL:
        side("torso", s, lambda i, j, w, h: c["belt"] if j == 8 else c["coat"])
    side("torso", "front", lambda i, j, w, h: c["trim"] if (i in (3, 4) and j < 8) or (j == 0) else None)
    side("torso", "back", lambda i, j, w, h: c["trim"] if j == 0 else None)
    for s in ("front", "back", "right", "left"):
        side("torso+", s, lambda i, j, w, h: c["trim"] if j == 11 else c["coat"] if j > 8 else None)
    for arm in ("arm.R", "arm.L"):
        for s in ALL:
            side(arm, s, lambda i, j, w, h, s=s: c["glove"] if s == "bottom" else c["sleeve"] if s == "top" else c["coat"] if j < 4 else c["trim"] if j == 4 else c["glove"] if j > 9 else c["sleeve"])
    for leg in ("leg.R", "leg.L"):
        for s in ALL:
            side(leg, s, lambda i, j, w, h, s=s: c["boots"] if s == "bottom" or (s != "top" and j > 7) else c["legs"])
        for s in ("front", "back", "right", "left"):
            side(leg + "+", s, lambda i, j, w, h: c["boots"] if j in (7, 8) else None)
    fx, fy = FACE
    for eye in EYES["eyes"]:
        for x, y in eye:
            p.put(fx + x, fy + y, c["glint"] if [x, y] in EYES["glint"] else c["eye"])
    for x in (1, 6):
        p.put(fx + x, fy + 6, c["cheek"])
    for x, y in EYES["mouth"]:
        p.put(fx + x, fy + y, c["lip"])
    return p


# ---------------------------------------------------------------- looking at a supplied skin
def lum(c):
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def inspect(picture):
    """What a skin offers: arm type, eyes and mouth painted on the face, and anything that will not work."""
    out = {"size": [picture.w, picture.h], "problems": [], "arms": None, "eyes": None, "mouth": None, "outer_layer": False}
    if (picture.w, picture.h) == (64, 32):
        out["problems"].append("this is the old 64 x 32 layout; convert it to 64 x 64 first")
        return out
    if picture.w != picture.h or picture.w % 64:
        out["problems"].append(f"{picture.w} x {picture.h} is not a skin; the classic layout is 64 x 64")
        return out
    if picture.w != 64:
        out["problems"].append(f"{picture.w} x {picture.h}: high-resolution skins can be worn, but face expressions need 64 x 64")
        return out
    clear = lambda box: all(picture.get(x, y)[3] == 0 for x in range(box[0], box[2]) for y in range(box[1], box[3]))
    out["arms"] = "slim" if clear((54, 20, 56, 32)) else "classic"
    out["outer_layer"] = not clear((40, 8, 48, 16)) or not clear((20, 36, 28, 48))
    fx, fy = FACE
    if any(picture.get(fx + x, fy + y)[3] < 255 for x in range(8) for y in range(8)):
        out["problems"].append("the base face has transparent pixels; the head would show holes")
    out.update({k: v for k, v in find_features(picture).items()})
    return out


def find_features(picture):
    """Eyes and mouth on the 8 x 8 face, or None. Eyes must come as a mirrored pair that stands out from the skin around them; a guess is never presented as certain."""
    fx, fy = FACE
    px = {(x, y): picture.get(fx + x, fy + y) for x in range(8) for y in range(8)}
    skin = _median([px[x, y] for x in range(1, 7) for y in range(4, 7)])
    far = lambda c: max(abs(c[i] - skin[i]) for i in range(3))
    best = None
    for y in range(2, 6):
        for a, b in (((1, 2), (6, 5)), ((2,), (5,)), ((1,), (6,))):
            left, right = [px[x, y] for x in a], [px[x, y] for x in b]
            same = sum(max(abs(u[i] - v[i]) for i in range(3)) < 40 for u, v in zip(left, right))
            if same < len(a) or min(map(far, left)) < 45:
                continue
            between = [px[x, y] for x in (3, 4)]
            if min(far(c) for c in between) > 60:                          # hair or a mask right across: no eyes
                continue
            score = sum(map(far, left)) / len(a) + 30 * (len(a) == 2)
            if best is None or score > best[0]:
                best = (score, y, a, b)
    eyes = None
    if best:
        _, y, a, b = best
        rows = [y] + ([y - 1] if y > 0 and all(far(px[x, y - 1]) > 45 and lum(px[x, y - 1]) > lum(skin) + 40 for x in a + b) else [])
        eyes = [sorted([x, r] for x in a for r in rows), sorted([x, r] for x in b for r in rows)]
    mouth = None
    for y in (6, 7, 5):
        if best and y <= best[1]:
            continue
        c = [px[3, y], px[4, y]]
        if all(far(k) > 16 for k in c) and max(abs(c[0][i] - c[1][i]) for i in range(3)) < 40:
            mouth = [[3, y], [4, y]]
            break
    white = [q for e in eyes or [] for q in e if lum(px[tuple(q)]) > 185 and max(px[tuple(q)][:3]) - min(px[tuple(q)][:3]) < 40] if eyes and len(eyes[0]) > 1 else []
    return {"eyes": eyes, "mouth": mouth, "white": white, "glint": []}


def _median(colours):
    return tuple(sorted(c[i] for c in colours)[len(colours) // 2] for i in range(3)) + (255,)


# ---------------------------------------------------------------- expressions
def face_patch(picture):
    return picture.crop(FACE[0], FACE[1], 8, 8)


def expression(base, features, name):
    """An 8 x 8 face for one expression, painted from the base face with its own colours."""
    if name not in EXPRESSIONS:
        raise KeyError(f"no expression {name!r}; there are: {', '.join(EXPRESSIONS)}")
    p = Picture(8, 8, base.data)
    eyes, mouth, white = features.get("eyes") or [], features.get("mouth") or [[3, 6], [4, 6]], [tuple(q) for q in features.get("white") or []]
    used = {tuple(q) for e in eyes for q in e} | {tuple(q) for q in mouth}
    skin = _median([base.get(x, y) for x in range(1, 7) for y in range(4, 7) if (x, y) not in used] or [base.get(3, 5)])
    dark = lambda c, k: (*(round(v * k) for v in c[:3]), 255)
    lid, lash, lip = dark(skin, .93), dark(skin, .42), base.get(*mouth[0])
    lip = lip if max(abs(lip[i] - skin[i]) for i in range(3)) > 12 else dark(skin, .66)
    rows = lambda e: sorted({y for _, y in e})

    def close(which):
        for e in which:
            low = rows(e)[-1]
            for x, y in e:
                p.put(x, y, lash if y == low else lid)

    def shift(dx):                                                         # whole pixels: the pupil trades places with the white, or the eye moves over
        for e in eyes:
            for y in rows(e):
                xs = sorted(x for x, r in e if r == y)
                row = [base.get(x, y) for x in xs]
                if len(xs) > 1 and any((x, y) in white for x in xs):
                    row.sort(key=lum, reverse=dx > 0)                      # viewer's right is dx > 0: dark pixel to the right
                    for x, c in zip(xs, row):
                        p.put(x, y, c)
                else:
                    for x in xs:
                        p.put(x, y, base.get(min(7, max(0, xs[0] - dx)), y) if (xs[0] - dx, y) not in used else skin)
                    for x, c in zip(xs, row):
                        p.put(x + dx, y, c)

    def corners(dy, colour):
        y = mouth[0][1]
        x0, x1 = min(m[0] for m in mouth), max(m[0] for m in mouth)
        for x in (x0 - 1, x1 + 1):
            if 0 <= x < 8 and 0 <= y + dy < 8 and (x, y + dy) not in {tuple(q) for e in eyes for q in e}:
                p.put(x, y + dy, colour)
    if name == "blink":
        close(eyes)
    elif name == "wink":
        close(eyes[1:])
        corners(-1, lip)
    elif name == "smile":
        corners(-1, lip)
    elif name == "happy":
        for e in eyes:
            xs, ys = sorted({q[0] for q in e}), rows(e)
            if len(xs) == 1 and len(ys) == 2 and 0 < xs[0] < 7:            # closed in a laugh: a small arch
                for x, y, c in ((xs[0], ys[1], skin), (xs[0], ys[0], lash), (xs[0] - 1, ys[1], lash), (xs[0] + 1, ys[1], lash)):
                    p.put(x, y, c)
            else:
                close([e])
        corners(-1, lip)
        for x, y in mouth:
            p.put(x, y, dark(lip, .8))
    elif name == "sad":
        corners(1, lip)
        for e, inner in zip(eyes, (1, -1)):
            x = (max if inner > 0 else min)(q[0] for q in e) + (0 if len({q[0] for q in e}) > 1 else inner)
            y = rows(e)[0] - 1
            if y >= 0 and x not in (3.5,):
                p.put(x, y, dark(skin, .72))
    elif name == "surprised":
        for e in eyes:
            top = rows(e)[0]
            for x in {q[0] for q in e}:
                if top - 1 >= 0:
                    p.put(x, top - 1, max((base.get(q[0], q[1]) for q in e), key=lum) if len(e) > 1 else base.get(x, top))
        for x, y in mouth:
            p.put(x, y, dark(lip, .5))
    elif name == "talk":
        for x, y in mouth:
            p.put(x, y, dark(lip, .45))
    elif name == "look_left":                                              # the character's own left = the viewer's right
        shift(1)
    elif name == "look_right":
        shift(-1)
    elif name == "look_down":
        for e in eyes:
            ys = rows(e)
            for x, y in e:
                if y == ys[0]:
                    p.put(x, y, lid)
            low = ys[-1] + (1 if len(ys) == 1 else 0)
            for x in sorted({q[0] for q in e}):
                if low < 8:
                    p.put(x, low, base.get(x, ys[-1]))
    return p


def atlas(base, features, custom=None, names=EXPRESSIONS):
    """All expressions side by side. The edge pixels of each tile run on into its guard border, so no neighbour can bleed in."""
    out = Picture(CELL * len(names), CELL)
    for i, name in enumerate(names):
        tile = (custom or {}).get(name) or expression(base, features, name)
        for y in range(CELL):
            for x in range(CELL):
                out.put(i * CELL + x, y, tile.get(min(7, max(0, x - PAD)), min(7, max(0, y - PAD))))
    return out


def tile_uv(index, u, v, count=len(EXPRESSIONS)):
    """Atlas coordinates (0..1, v upwards) of a point (u, v) on the face, for one expression. The shader does the same sum."""
    return (index * CELL + PAD + 8 * u) / (CELL * count), (PAD + 8 * v) / CELL


def read(path):
    return load(path)
