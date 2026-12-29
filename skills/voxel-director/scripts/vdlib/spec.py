"""What a project file may contain. One table per kind of thing; the validator, the builder and the reference pages all follow these names.

A parameter is written  name: (kind, default)  with REQUIRED for the ones that must be given.
kinds: num, int, text, bool, point (x, y, z), pair, colour ("#rrggbb"), time, target, list, dict, path, or a tuple of allowed words.
A target is a point, or {"actor": id, "part": "head|chest|hands|hand.L|hand.R|feet", "offset": [x, y, z]}, {"prop": id}, {"cue": id} or {"camera": true}.
All positions are metres in the stage's own space (x right, y away from a camera that looks north, z up). yaw 0 faces -y, towards that camera; 90 faces +x.
"""
REQUIRED = object()
R = REQUIRED
TARGET = "target"

TOP = {
    "schema": ("int", R), "title": ("text", "Untitled"), "fps": ("rate", R), "duration": ("num", R), "picture": ("pair", R), "delivery": ("dict", None), "safe_area": ("dict", None),
    "loop": ("bool", False), "seed": ("int", 1), "style": ("dict", {}), "quality": ("dict", {}), "audio": ("dict", None), "cues": ("path", None), "glyphs": ("path", None), "textures": ("dict", {}),
    "cast": ("list", []), "stages": ("list", R), "placements": ("dict", {}), "joins": ("dict", {}), "shots": ("list", R), "actions": ("list", []), "effects": ("list", []), "notes": ("text", ""),
}
DELIVERY = {"canvas": ("pair", R), "background": ("colour", "#000000")}
SAFE = {"left": ("num", R), "bottom": ("num", R), "right": ("num", R), "top": ("num", R)}
AUDIO = {"file": ("path", R), "in": ("num", 0.0), "delay": ("num", 0.0), "gain_db": ("num", 0.0)}
STYLE = {"mood": (("night", "dusk", "dawn", "day", "overcast"), "night"), "exposure": ("num", 0.0), "bloom": ("num", .18), "sharp_filter": ("num", 1.2), "stars": ("num", 1.0), "moon": ("dict", None),
         "sky_low": ("colour", None), "sky_high": ("colour", None), "key_light": ("num", 1.0), "fill_light": ("num", 1.0), "face_light": ("num", 1.0), "text": ("text", "amber"), "text_styles": ("dict", {}), "read_shutter": ("num", .08), "shutter": ("num", .22), "mist": ("num", 0.0)}
MOON = {"yaw": ("num", 14.0), "elevation": ("num", 34.0), "size": ("num", 7.0)}
QUALITY = {"scale": ("num", 1.0), "samples": ("int", 32), "engine": (("eevee", "cycles", "workbench"), "eevee"), "motion_blur": ("bool", True), "reflections": ("bool", True), "bloom": ("bool", True), "crf": ("int", 16), "jobs": ("int", 1)}
PROFILES = {"draft": {"scale": .33, "samples": 6, "motion_blur": False, "crf": 23}, "preview": {"scale": .5, "samples": 12, "crf": 20}, "final": {"scale": 1.0, "samples": 48, "crf": 16}}

CAST = {"id": ("text", R), "look": (("moss", "ember"), "moss"), "skin": ("path", None), "face": ("path", None), "expressions": ("dict", {}), "arms": (("auto", "classic", "slim"), "auto"), "height": ("num", 1.8), "rig": ("dict", None),
        "stage": ("text", R), "at": ("point", R), "yaw": ("num", 0.0), "blink": ("bool", True), "idle": ("num", 1.0)}
RIG = {"file": ("path", R), "adapter": (("auto", "woodplank", "map"), "auto"), "map": ("path", None), "collection": ("text", None), "keep_face_geometry": ("bool", False)}

STAGE = {"id": ("text", R), "set": (("riverside", "hilltop", "plaza", "flat", "import"), R), "origin": ("point", None), "options": ("dict", {}), "props": ("list", []), "lights": ("list", [])}
SETS = {
    "riverside": {"trees": ("int", 5), "leaves": (("blossom", "leaves", "autumn"), "blossom"), "houses": ("int", 3), "rail": ("bool", True), "ripple": ("num", .02), "seed": ("int", 3)},
    "hilltop": {"trees": ("int", 4), "leaves": (("blossom", "leaves", "autumn"), "leaves"), "houses": ("int", 2), "pool": ("list", None), "height": ("num", 3.0), "seed": ("int", 5)},
    "plaza": {"houses": ("int", 6), "wet": ("num", .6), "puddles": ("int", 7), "pool": ("list", None), "trees": ("int", 2), "leaves": (("blossom", "leaves", "autumn"), "autumn"), "seed": ("int", 7)},
    "flat": {"size": ("num", 40.0), "block": ("text", "turf"), "wet": ("num", 0.0)},
    "import": {"file": ("path", R), "collection": ("text", None), "scale": ("num", 1.0), "at": ("point", [0, 0, 0]), "rotate_z": ("num", 0.0), "nearest": ("bool", True)},
}
PROPS = {
    "lantern": {"id": ("text", None), "at": ("point", None), "held_by": ("text", None), "hand": (("L", "R"), "R"), "hanging": ("bool", False), "power": ("num", 26.0), "mirrored": ("bool", True), "scale": ("num", 1.0)},
    "post": {"id": ("text", None), "at": ("point", R), "height": ("num", 3.0), "lamp": ("bool", True), "power": ("num", 26.0), "arm": ("num", 0.0), "mirrored": ("bool", True)},
    "tree": {"id": ("text", None), "at": ("point", R), "height": ("int", 5), "spread": ("int", 3), "leaves": (("blossom", "leaves", "autumn"), "blossom"), "seed": ("int", 1)},
    "house": {"id": ("text", None), "at": ("point", R), "width": ("int", 7), "depth": ("int", 5), "wall": ("int", 3), "lit": ("bool", True), "yaw": ("num", 0.0)},
    "sign": {"id": ("text", None), "at": ("point", R), "width": ("num", 3.0), "height": ("num", 1.0), "yaw": ("num", 0.0), "posts": ("bool", True)},
    "crate": {"id": ("text", None), "at": ("point", R), "size": ("num", 1.0), "block": ("text", "planks"), "yaw": ("num", 0.0)},
    "flower": {"id": ("text", None), "at": ("point", R), "size": ("num", .3), "colour": ("colour", "#ef9ab8"), "yaw": ("num", 0.0), "tilt": ("num", 0.0)},
    "reeds": {"id": ("text", None), "at": ("point", R), "count": ("int", 7), "height": ("num", 1.2), "seed": ("int", 1)},
}
LIGHT = {"kind": (("point", "area", "spot"), "point"), "at": ("point", R), "target": ("point", None), "power": ("num", 40.0), "colour": ("colour", "#ffb46a"), "size": ("num", .3), "shadow": ("bool", True)}

PLACEMENT = {"stage": ("text", R), "mode": (("solid", "water", "sign", "sky"), "solid"), "at": ("point", None), "yaw": ("num", 0.0), "cell": ("num", None), "screen": ("pair", None), "distance": ("num", 6.0), "height": ("num", .1),
             "style": ("text", ""), "mirror": ("num", .42), "glow": ("num", 1.0), "light": ("num", 12.0), "board": ("bool", True), "posts": ("bool", True)}
JOIN = {"kind": (("sky", "water"), R), "at": ("point", R), "yaw": ("num", 0.0), "pitch": ("num", None), "lens": ("num", 30.0), "roll": ("num", 0.0)}
SHOT = {"id": ("text", R), "start": ("time", R), "stage": ("text", R), "camera": ("dict", R), "take": ("text", None), "fstop": ("num", 11.0), "shutter": ("num", None), "subject": ("text", None), "intent": ("text", "")}

_C = {"lens": ("num", 35.0), "lens_to": ("num", None), "roll": ("num", 0.0), "roll_to": ("num", None), "focus": (TARGET, None), "ease": ("bool", True)}
CAMERA = {
    "keys": {"keys": ("list", R), **_C},
    "hold": {"at": ("point", R), "aim": (TARGET, R), **_C},
    "dolly": {"from": ("point", R), "to": ("point", R), "aim": (TARGET, R), "aim_to": (TARGET, None), **_C},
    "push_in": {"subject": (TARGET, R), "from_distance": ("num", 5.0), "to_distance": ("num", 2.2), "angle": ("num", 20.0), "height": ("num", .2), **_C},
    "crane": {"at": ("point", R), "rise": ("num", 4.0), "aim": (TARGET, R), "aim_to": (TARGET, None), **_C},
    "orbit": {"centre": (TARGET, R), "radius": ("num", 4.0), "radius_to": ("num", None), "from_angle": ("num", -40.0), "to_angle": ("num", 40.0), "height": ("num", .6), "height_to": ("num", None), **_C},
    "lateral": {"subject": ("text", R), "offset": ("point", [0, -4.5, 1.3]), "lead": ("num", .5), "aim_height": ("num", 1.1), **_C},
    "chase": {"subject": ("text", R), "distance": ("num", 3.6), "height": ("num", 1.7), "side": ("num", .7), "aim_height": ("num", 1.2), **_C},
    "handoff": {"at": ("point", R), "to": ("point", None), "first": (TARGET, R), "then": (TARGET, R), "switch": ("num", .5), **_C},
    "sky_rise": {"from": ("point", R), "aim": (TARGET, R), "join": ("text", R), "hold": ("num", .35), **_C},
    "sky_fall": {"to": ("point", R), "aim": (TARGET, R), "join": ("text", R), "hold": ("num", .35), **_C},
    "water_dive": {"from": ("point", R), "aim": (TARGET, R), "join": ("text", R), "hold": ("num", .35), **_C},
    "water_rise": {"to": ("point", R), "aim": (TARGET, R), "join": ("text", R), "hold": ("num", .35), **_C},
    "water_pass": {"high": ("point", R), "aim": (TARGET, R), "join": ("text", R), "join_out": ("text", None), "hold": ("num", .3), **_C},
}
CAMERA_KEY = {"t": ("time", R), "at": ("point", R), "aim": (TARGET, R), "lens": ("num", None), "roll": ("num", None), "focus": (TARGET, None), "v": ("point", None)}

_SPAN = {"actor": ("text", R), "do": ("text", R), "start": ("time", R), "end": ("time", R)}
ACTIONS = {
    "enter": {"actor": ("text", R), "do": ("text", R), "start": ("time", R), "stage": ("text", R), "at": ("point", R), "yaw": ("num", 0.0)},
    "walk": {**_SPAN, "to": ("point", None), "path": ("list", None), "face": ("num", None), "stride": ("num", .58), "ease": ("num", .18)},
    "run": {**_SPAN, "to": ("point", None), "path": ("list", None), "face": ("num", None), "stride": ("num", 1.0), "ease": ("num", .12)},
    "turn": {**_SPAN, "yaw": ("num", R)},
    "jump": {**_SPAN, "height": ("num", .7)},
    "crouch": {**_SPAN, "depth": ("num", .28), "blend": ("num", .35)},
    "sit": {**_SPAN, "seat": ("num", .45), "blend": ("num", .5)},
    "wave": {**_SPAN, "hand": (("L", "R"), "R"), "rate": ("num", 1.8), "blend": ("num", .35)},
    "cheer": {**_SPAN, "blend": ("num", .3)},
    "nod": {**_SPAN, "times": ("int", 2)},
    "shake": {**_SPAN, "times": ("int", 2)},
    "bow": {**_SPAN, "depth": ("num", 30.0), "blend": ("num", .4)},
    "offer": {**_SPAN, "reach": ("num", .42), "height": ("num", .62), "blend": ("num", .4)},
    "reach": {**_SPAN, "target": (TARGET, R), "hand": (("L", "R"), "R"), "blend": ("num", .4)},
    "join_hands": {**_SPAN, "with": ("text", R), "hand": (("L", "R"), "R"), "height": ("num", .62), "blend": ("num", .5)},
    "look": {**_SPAN, "target": (TARGET, R), "share": ("num", .85), "limit": ("num", 65.0), "blend": ("num", .3)},
    "face": {"actor": ("text", R), "do": ("text", R), "start": ("time", R), "end": ("time", None), "expression": ("text", R)},
}
EFFECTS = {
    "petals": {"stage": ("text", R), "box": ("list", R), "count": ("int", 90), "colour": ("colour", "#ef9ab8"), "size": ("num", .07), "drift": ("point", [1, 0, -2]), "sway": ("num", .25), "glow": ("num", 0.0)},
    "fireflies": {"stage": ("text", R), "box": ("list", R), "count": ("int", 40), "colour": ("colour", "#ffd27a"), "size": ("num", .035), "drift": ("point", [0, 0, 0]), "sway": ("num", .5), "glow": ("num", 9.0)},
    "stream": {"stage": ("text", R), "path": ("list", R), "start": ("time", R), "end": ("time", R), "count": ("int", 60), "life": ("num", 1.6), "colour": ("colour", "#ffb14d"), "size": ("num", .05), "spread": ("point", [.3, .3, .3]), "glow": ("num", 6.0)},
    "rain": {"stage": ("text", R), "box": ("list", R), "count": ("int", 500), "speed": ("num", 11.0), "slant": ("num", .06), "ground": ("num", None), "splashes": ("int", 60)},
    "ripple": {"stage": ("text", R), "at": ("point", R), "start": ("time", R), "rings": ("int", 3), "radius": ("num", 1.6), "life": ("num", 1.6)},
    "lightning": {"stage": ("text", R), "at": ("point", R), "start": ("time", R), "height": ("num", 14.0), "power": ("num", 1.0), "seed": ("int", 1), "bolt": ("bool", True)},
    "heart": {"id": ("text", "heart"), "keys": ("list", R), "start": ("time", R), "end": ("time", R), "colour": ("colour", "#2f8dff"), "size": ("num", .3), "gather": ("num", .5), "scatter": ("num", .4), "light": ("num", 2.0)},
    "dissolve": {"actor": ("text", R), "start": ("time", R), "end": ("time", R), "colour": ("colour", "#ffab3a"), "embers": ("int", 90)},
}
HEART_KEY = {"t": ("time", R), "at": (TARGET, None), "screen": ("pair", None), "distance": ("num", 3.0), "size": ("num", None)}
