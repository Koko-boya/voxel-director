# The project file

`project.json` holds the whole film. `validate` checks every name and value and suggests corrections. Units: metres and seconds. Times may also be frames (`"f61"`) or `"end"`. Paths are relative to the project folder.

```json
{
  "schema": 1, "title": "Night Walk", "fps": 24, "duration": 6, "picture": [1080, 1080],
  "safe_area": {"left": 0.05, "bottom": 0.05, "right": 0.95, "top": 0.95},
  "stages": [{"id": "river", "set": "riverside", "props": [{"type": "lantern", "at": [1, 1, 0]}]}],
  "cast": [{"id": "ada", "look": "ember", "stage": "river", "at": [-2, 0, 0], "yaw": 90}],
  "shots": [{"id": "walk", "start": 0, "stage": "river", "subject": "ada", "camera": {"move": "lateral", "subject": "ada"}}],
  "actions": [{"actor": "ada", "do": "walk", "start": 0, "end": 5, "to": [2, 0, 0]}]
}
```

## Top level

| Setting | Meaning |
|---|---|
| `fps` | `24`, `30`, `23.976`, `"30000/1001"` |
| `duration` | seconds. Frame count = round(duration x fps) |
| `picture` | rendered size, two even numbers |
| `delivery` | `{"canvas": [1080, 1920], "background": "#000000"}`: bars added at export |
| `safe_area` | left, bottom, right, top as shares of the picture, measured from the **bottom left**. Right and top are positions, not margins |
| `loop` | the frame after the last equals the first |
| `seed` | changes all random placements |
| `cues` | the cue table, see [cues and lyrics](cues-and-lyrics.md) |
| `audio` | `{"file": "song.wav", "in": 12.5, "delay": 0, "gain_db": 0}`. `in` skips the start of the song, `delay` adds silence before it |
| `glyphs` | JSON file with extra block letters |
| `textures` | own block pictures, `{"planks": "textures/planks.png"}` |
| `quality` | changes to a profile, `{"preview": {"scale": 0.4, "samples": 8}}` |

## Coordinates

x to the right, y away from the camera, z up. Each stage has its own origin, usually where the actors stand. `yaw` 0 faces the camera side (-y), 90 faces right (+x).

A **target** (for `aim`, `look`, `reach` ...) is a point `[x, y, z]`, the name of an actor (its head), or one of
`{"actor": "ada", "part": "head"}` with head, chest, hands, hand.L, hand.R or feet, `{"prop": "lamp"}`, `{"cue": "home_1"}`, `{"camera": true}`; each may have `"offset": [x, y, z]`.

## Shots

A shot has `id`, `start`, `stage` and `camera`, and lasts until the next one starts. Cuts are never written twice: frame numbers, markers and checks all come from this list.

| Setting | Meaning |
|---|---|
| `subject` | an actor: gets focus and a soft face light, and is checked against the safe area |
| `take` | shots with the same take share one camera path across the cut |
| `fstop` | depth of field, default 11 (subtle). 0 switches it off |
| `shutter` | motion blur in frames. Default: `style.shutter`, reduced while a word is on screen |
| `intent` | one sentence on what the shot is for; appears in lists and in the viewer |

Camera moves: [camera](camera.md). Actions: [characters](characters.md). Stages, props, effects: [sets and effects](sets-and-effects.md).

## Style

| Setting | Default | Meaning |
|---|---|---|
| `mood` | `night` | night, dusk, dawn, day, overcast |
| `exposure` | 0 | stops |
| `key_light`, `fill_light`, `face_light` | 1 | strength of the sun or moon, the soft counter light, the lamp that follows a shot's subject |
| `moon` | yaw 14, elevation 34, size 7 | degrees; size 0 removes it. A moon at the `yaw` of a sky join stays upright |
| `stars`, `mist`, `bloom` | 1, 0, .18 | `mist` costs render time |
| `sky_low`, `sky_high` | by mood | colours |
| `text`, `text_styles` | `amber` | amber, gold, cream, rose, ice, mint, or your own: `{"neon": {"front": "#7dffea", "side": "#0b3f3a", "top": "#1d7a70", "strength": 1.8}}` |
| `shutter`, `read_shutter` | .22, .08 | motion blur, and its limit while a word can be read |
| `sharp_filter` | 1.2 | pixel filter width; larger is softer |

## Profiles

| Profile | Scale | Samples | Use |
|---|---|---|---|
| `draft` | .33 | 6, no motion blur | rhythm and order |
| `preview` | .5 | 12 | faces, words, approval |
| `final` | 1 | 48 | delivery |

Settings of a profile: `scale`, `samples`, `engine` (eevee, cycles, workbench), `motion_blur`, `reflections`, `bloom`, `crf`, `jobs`.
