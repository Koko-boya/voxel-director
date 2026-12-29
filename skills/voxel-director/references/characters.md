# Characters

## The built-in travelers

`"look": "moss"` (classic arms, leaf hood) and `"look": "ember"` (slim arms, scarf). Both are original designs of this toolkit. Limbs are closed boxes with a stretching ring at elbow, knee and waist, so bends show no gaps.

```json
{"id": "ada", "look": "ember", "stage": "river", "at": [0, 0, 0], "yaw": 20, "height": 1.7, "blink": true, "idle": 1.0}
```

`idle` scales breathing and weight shift. `blink` adds natural blinks where a face is open.

## Actions

`{"actor": "ada", "do": "walk", "start": 0, "end": 2.6, "to": [1.4, 0, 0], "face": 20}`

| Feet | Settings |
|---|---|
| `walk`, `run` | `to` or `path` (list of points), `face` (yaw at the end), `stride` (.58 / 1.0 m), `ease` |
| `turn` | `yaw` |
| `jump` | `height` (.7) |
| `enter` | appears on a stage: `stage`, `at`, `yaw`. Use it at a cut |

| Body | Settings |
|---|---|
| `wave`, `cheer` | `hand`, `rate` |
| `nod`, `shake` | `times` |
| `bow`, `crouch`, `sit` | `depth`, `seat` |
| `offer` | both hands forward: `reach` (.42 m), `height` (.62 of the body) |
| `reach` | one hand to a `target` |
| `join_hands` | `with` another actor, `hand` |
| `look` | head to a `target`, chest follows a little: `share`, `limit` |
| `face` | `expression`; without `end` it stays |

Feet stay planted until their own step moves them. Foot moves of one actor may not overlap; gestures may. A walk of 3 m needs about 2.5 s, a run of 5 m about 2.2 s.

Expressions: neutral, blink, smile, happy, sad, surprised, talk, look_left, look_right, look_down, wink. `look_left` is the character's own left.

`"held_by": "ada", "hand": "L"` on a lantern lets an actor carry it.

## Your own skin

`"skin": "skins/hero.png"`: 64 x 64, base and outer layer. The file is only read. The arm type is found on the skin (`"arms": "auto"`).

Expressions are painted from the skin's own colours, so beards, scars and hair stay. For that the toolkit looks for painted eyes and a mouth. If it finds none, it says so. Then give a face map, columns 0 to 7 from the left of the picture and rows 0 to 7 from the top:

```json
{"eyes": [[[1, 4], [2, 4]], [[5, 4], [6, 4]]], "white": [[1, 4], [6, 4]], "mouth": [[3, 6], [4, 6]]}
```

with `"face": "skins/hero_face.json"`. Single expressions can be replaced by your own 8 x 8 pictures: `"expressions": {"happy": "skins/hero_happy.png"}`.

## Your own rig

```
python "SKILL_DIR/scripts/vd.py" rig "rigs/hero.blend"
```

It lists collections, settings and bones, and says which adapter fits. Nothing in the file is changed or run.

- **woodplank**: rigs with the control names of the Woodplank family. The settings are read, the working side of the IK-FK switch is measured, driver targets are checked, each actor gets its own copy with its own materials. When the skin has painted eyes, the rig's modelled face is replaced by a plain head with expressions; without painted eyes, or with `"keep_face_geometry": true`, the rig's own face stays.
- **map**: any other armature, described by a JSON file:

```json
{"bones": {"pelvis": "hips", "chest": "spine2", "head": "head",
           "upper.L": "arm.L", "lower.L": "forearm.L", "thigh.L": "leg.L", "shin.L": "shin.L", "foot.L": "foot.L",
           "upper.R": "arm.R", "lower.R": "forearm.R", "thigh.R": "leg.R", "shin.R": "shin.R", "foot.R": "foot.R"},
 "height": 2.0, "hand": 0.375, "settings": [{"bone": "Settings", "property": "IK", "value": 0}], "hide": ["Eyes*"], "own_head": true}
```

The rig must stand upright, face -y, and have limb bones that point down the limb. `height` is its size in its own units, `hand` the length from elbow to hand.

```json
"rig": {"file": "rigs/hero.blend", "adapter": "auto", "map": "rigs/hero_bones.json", "collection": "Hero"}
```

## Checking faces and bends

`faces` renders every expression, front, three-quarter and profile views, two deep bends, and each face in the light of its own shots. Look at it whenever skin, rig, light or schedule changed. `qa` proves that Blender poses each rig exactly as planned, that feet do not slide and that hands reach.
