"""Words as real objects in the scene: block letters that stand on the ground, float above water, hang on a sign or glow in the sky.

Every letter is its own object with a "glow" property (0 = unlit block, 1 = lit, above 1 = flash). The front face is always the brightest side, so D, O and G keep their corners.
Letters over water float one cell above it: the dark gap separates them from their reflection, and "mirror" dims that reflection."""
import math
import random

import bpy
from mathutils import Vector

from vdlib import glyphs

from . import sets
from .core import FACES, Nodes, collection, factor, light, linear, link, principled, show, weld, write_curve

#           front        side       top        lamp       strength
STYLES = {
    "amber": ("#ff9c2e", "#4d1e02", "#7c3c08", "#ffc27a", 1.7), "gold": ("#ffc766", "#6b3a0c", "#94601f", "#ffd9a0", 1.7), "cream": ("#fff0d2", "#8a6238", "#b8925c", "#ffe2bd", 1.6),
    "rose": ("#ff8fa6", "#4a0c1f", "#7d2038", "#ffb3c2", 1.8), "ice": ("#c4ecff", "#1b4a66", "#3f86a8", "#bfe6ff", 1.6), "mint": ("#9ff0c4", "#0e4a35", "#2b7a5b", "#b8f5d6", 1.6),
}
DOT = {"sky": .56, "sign": .82}


def style_of(name, own):
    if name in own:
        s = own[name]
        base = STYLES["amber"]
        return tuple(s.get(k, d) for k, d in zip(("front", "side", "top", "lamp", "strength"), base))
    if name not in STYLES:
        raise ValueError(f"no text style {name!r}; there are: {', '.join([*STYLES, *own])}")
    return STYLES[name]


def glow_material(name, strength):
    m = bpy.data.materials.get(f"VD_text_{name}")
    if m:
        return m
    m = bpy.data.materials.new(f"VD_text_{name}")
    g, p = Nodes(m.node_tree), principled(m)
    colour = g.attribute("Col", "GEOMETRY").outputs["Color"]
    level = g.math("MULTIPLY_ADD", factor(g.attribute("glow")), float(strength), .03)
    path = g.N.new("ShaderNodeLightPath").outputs["Is Reflection Ray"]     # mirror probes render as reflection rays
    dim = g.math("ADD", g.math("SUBTRACT", 1.0, path), g.math("MULTIPLY", path, factor(g.attribute("mirror"))))
    g.L.new(g.vec("SCALE", colour, .22), p.inputs["Base Color"])
    g.L.new(colour, p.inputs["Emission Color"])
    g.L.new(g.math("MULTIPLY", level, dim), p.inputs["Emission Strength"])
    p.inputs["Roughness"].default_value, p.inputs["Specular IOR Level"].default_value = .8, .2
    return m


def letter_mesh(name, cells_flat, cell, depth, dot, style, mat, seed, loose):
    front, side, top = (linear(c) for c in style[:3])
    rng, v, f, colours = random.Random(seed), [], [], []
    cells = {(c, d, r) for c, r in cells_flat for d in range(depth)}
    for c, d, r in sorted(cells):
        tone = rng.uniform(.55, 1.3) if loose else rng.uniform(.88, 1.08)
        jit = [rng.uniform(-.14, .14) for _ in range(3)] if loose else (0, 0, 0)
        lo = [(c + .5 - dot / 2 + jit[0]) * cell, (d - depth / 2 + .5 - dot / 2 + jit[1]) * cell, (r + .5 - dot / 2 + jit[2]) * cell]
        for n, corners, _ in FACES:
            if dot == 1.0 and (c + n[0], d + n[1], r + n[2]) in cells:
                continue
            i = len(v)
            v += [[lo[a] + k[a] * dot * cell for a in range(3)] for k in corners]
            f.append((i, i + 1, i + 2, i + 3))
            base = front if n[1] == -1 else top if n[2] == 1 else side
            colours += [(*(min(1.0, x * tone) for x in base), 1.0)] * 4
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    me.attributes.new("Col", "FLOAT_COLOR", "CORNER").data.foreach_set("color", [x for q in colours for x in q])
    me.materials.append(mat)
    weld(me, cell * .01)
    return me


class Word:
    def __init__(self, film, cue, place):
        self.film, self.cue, self.place = film, cue, place
        st = film.stages[place["stage"]]
        name = cue.style or place["style"] or film.p["style"]["text"]
        style = style_of(name, film.p["style"]["text_styles"])
        text = glyphs.fold(cue.text, film.p.font)
        mode = place["mode"]
        self.cell, self.centre, self.yaw = self.where(text, st)
        depth, dot = {"solid": 2, "water": 2}.get(mode, 1), DOT.get(mode, 1.0)
        w, h = glyphs.width(text) * self.cell, glyphs.ROWS * self.cell
        self.w, self.h = w, h
        self.root = link(bpy.data.objects.new(f"Word {cue.id}", None), "Words")
        self.root.empty_display_size, self.root.location, self.root.rotation_euler.z = .1, self.centre - Vector((0, 0, h / 2)), math.radians(self.yaw)
        self.letters, self.other = [], []
        mat = glow_material(name, style[4])
        for i, ch in enumerate(text):
            if ch == " ":
                continue
            me = letter_mesh(f"Letter {cue.id} {i}", film.p.font[ch], self.cell, depth, dot, style, mat, i * 31 + len(text), mode == "sky")
            ob = link(bpy.data.objects.new(f"Letter {cue.id} {i:03d}", me), "Words")
            ob["glow"], ob["mirror"] = 0.0, float(place["mirror"])
            ob["vd_cue"], ob["vd_index"], ob["vd_cell"], ob["vd_front"] = cue.id, i, self.cell, -depth / 2 * self.cell
            ob.parent, ob.location = self.root, (i * glyphs.ADVANCE * self.cell - w / 2, 0, 0)
            ob.visible_shadow = mode != "sky"
            self.letters.append(ob)
        if mode == "sign" and place["board"]:
            down = self.root.location.z - st.origin.z - 2 * self.cell + (1.5 if st.water_z is not None else 0)
            board = sets.sign(st, f"board {cue.id}", (0, 0, down), w + 4 * self.cell, h + 4 * self.cell, 0, place["posts"])
            for c in list(board.users_collection):
                c.objects.unlink(board)
            link(board, "Words")
            board.parent, board.location, board.rotation_euler = self.root, (0, .75 * self.cell, -2 * self.cell), (0, 0, 0)
            self.other.append(board)
        if place["light"] > 0:                                             # as wide as the word, so the letters really light what is around them
            lamp = light(f"Word {cue.id} lamp", "Words", "area", (0, -.35, h / 2), place["light"], linear(style[3]), max(w, .3), shadow=False)
            lamp.data.shape, lamp.data.size_y = "RECTANGLE", max(h, .2)
            lamp.parent, lamp.rotation_euler = self.root, Vector((0, -1, -.35)).to_track_quat("-Z", "Y").to_euler()
            self.other.append(lamp)
            self.lamp = lamp
        else:
            self.lamp = None
        self.time()

    def where(self, text, st):
        """(cell size, middle of the word in the world, yaw). A screen placement puts the word where it sits at that share of the picture halfway through its reading time."""
        p, film, c = self.place, self.film, self.cue
        n = glyphs.width(text)
        lift = 1.0 if p["mode"] == "water" else 0.0
        if p["screen"] is None:
            cell = p["cell"] or .09
            return cell, st.origin + Vector(p["at"]) + Vector((0, 0, (glyphs.ROWS / 2 + lift) * cell)), p["yaw"]
        cam, f = film.director, (c.f_emphasis + c.f_last) // 2
        pos, q, lens, _ = cam.world(f)
        x, y, d = *p["screen"], p["distance"]
        look = cam.from_screen(f, x, y, 1.0) - pos
        w, h = cam.spread(lens)
        if p["mode"] == "water":                                           # on the water where the line of sight meets it
            level = st.water_z
            if level is None:
                raise ValueError(f"placement of {c.id}: stage {st.id} has no water; use mode solid or a set with water or a pool")
            for _ in range(4):
                cell = p["cell"] or p["height"] * h * d / glyphs.ROWS
                if look.z >= -.02:
                    raise ValueError(f"placement of {c.id}: at screen {p['screen']} the camera does not look down at the water; lower the second number or move the camera")
                d = (level + st.origin.z + (glyphs.ROWS / 2 + 1) * cell - pos.z) / look.z
        cell = p["cell"] or p["height"] * h * d / glyphs.ROWS
        L, B, R, T = film.p.safe
        room = .94 * 2 * min(x - L, R - x) * w * d
        if n * cell > room:                                                # shrink rather than leave the safe area
            film.say(f"{c.id}: {c.text} is wider than the safe area at x = {x}; letters scaled to {room / n / cell:.0%}")
            cell = room / n
        spot = pos + look * d
        back = pos - spot
        return cell, spot, math.degrees(math.atan2(back.x, -back.y)) + p["yaw"]

    def time(self):
        """Reveal, emphasis and retirement are three separate moments; the brightest frame is exactly the emphasis."""
        c, film, k = self.cue, self.film, self.place["glow"]
        fps, N = float(film.fps), film.frames
        s, e, z = c.f_start, c.f_emphasis, c.f_last
        out, settle = max(2, round(.12 * fps)), max(3, round(.2 * fps))
        g = {}
        if e - s >= 4:
            g.update({s - 1: 0.0, s + min(3, (e - s) // 2): .36, e - 2: .36})
        else:
            g.update({e - 3: 0.0, e - 1: .5})
        g[e] = 1.5
        g[min(e + settle, z)] = 1.0
        if z - out > e + settle:
            g[z - out] = 1.0
        g[z] = max(.55, 1.0 - .45)
        g[z + 1] = 0.0
        keys = {f: v for f, v in g.items() if f >= 1}
        if min(g) < 1:                                                     # already there when the film opens
            low, first = [f for f in sorted(g) if f < 1][-1], min(keys)
            keys[1] = keys.get(1, g[low] + (g[first] - g[low]) * (1 - low) / (first - low))
            if film.loop:
                keys.update({N - 6: 0.0, N + 1: keys[1]})
        fr = sorted(keys)
        val = [keys[f] * k for f in fr]
        lit = [(max(1, min(s - 1, e - 3)), min(N, z + 1))]
        if film.loop and min(g) < 1:
            lit.append((N - 6, N))
        for ob in self.letters:
            write_curve(ob, '["glow"]', 0, fr, val, eps=0)
            ob["glow"] = val[0]
        if self.lamp:
            full = self.lamp.data.energy
            write_curve(self.lamp.data, "energy", 0, fr, [full * min(1.15, v) for v in val], eps=0)
        spans = sorted({(max(1, a), b) for a, b in lit if b >= 1})
        show(self.letters + self.other, spans, N)


def build_words(film):
    collection("Words")
    return {c.id: Word(film, c, film.p["placements"][c.placement]) for c in film.p.cues}
