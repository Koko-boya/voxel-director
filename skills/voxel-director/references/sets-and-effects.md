# Sets, props and effects

## Stages

| `set` | What it is | Options (default) |
|---|---|---|
| `riverside` | boardwalk over water, bank with trees and lit houses | `trees` (5), `leaves` (blossom, leaves, autumn), `houses` (3), `rail` (true), `ripple` (.02), `seed` |
| `hilltop` | grassy top above a valley | `trees` (4), `leaves`, `houses` (2), `pool` ([x, y, half width, half depth]), `height` (3), `seed` |
| `plaza` | stone square between houses | `houses` (6), `wet` (0 to 1, .6), `puddles` (7), `pool`, `trees`, `leaves`, `seed` |
| `flat` | plain ground for tests | `size` (40), `block` (turf), `wet` |
| `import` | your own world | see [integrations](integrations.md) |

Actors stand around x = 0, y = 0. The boardwalk of `riverside` runs along x, its water lies half a block lower. Houses and trees stand behind.

## Props

`{"type": "lantern", "id": "camp", "at": [-1.3, 0.8, 0], "power": 30}`

| Type | Settings (default) |
|---|---|
| `lantern` | `at` or `held_by` + `hand`, `hanging`, `power` (26), `scale`, `mirrored` |
| `post` | `at`, `height` (3), `lamp` (true), `power`, `arm`, `mirrored` |
| `tree` | `at`, `height` (5), `spread` (3), `leaves`, `seed` |
| `house` | `at`, `width`, `depth`, `wall`, `lit`, `yaw` |
| `sign` | `at`, `width`, `height`, `yaw`, `posts`: an empty board |
| `crate` | `at`, `size`, `block`, `yaw` |
| `flower` | `at`, `size`, `colour`, `yaw`, `tilt` |
| `reeds` | `at`, `count`, `height`, `seed`: good for a pass close to the lens |

`lights` of a stage: `kind` (point, area, spot), `at`, `target`, `power`, `colour`, `size`, `shadow`.

Blocks: turf, earth, path, sand, snow, planks, planks_dark, planks_pale, log, stone, cobble, bricks, bricks_warm, slab, leaves, blossom, autumn, roof, roof_red, plaster, iron. All are painted by the toolkit when a scene is built. `textures` in the project file replaces single ones with your own pictures.

`"mirrored": false` keeps a lantern out of the reflection when it would shine through a word.

## Effects

| Type | Settings (default) |
|---|---|
| `petals` | `stage`, `box` ([[x0, y0, z0], [x1, y1, z1]]), `count` (90), `colour`, `size`, `drift` (box lengths per film, whole numbers), `sway` |
| `fireflies` | the same, glowing |
| `stream` | `path` (three points), `start`, `end`, `count`, `life`, `colour`, `spread`: sparks, a gust, a trail |
| `rain` | `box`, `count` (500), `speed` (11 m/s), `slant`, `ground`, `splashes` (60) |
| `ripple` | `at`, `start`, `rings`, `radius`, `life` |
| `lightning` | `at`, `start`, `height`, `power`, `bolt` |
| `heart` | `keys`, `start`, `end`, `colour`, `size`, `gather`, `scatter`, `light` |
| `dissolve` | `actor`, `start`, `end`, `colour`, `embers` |

**heart** is a small voxel heart that builds itself from loose cubes. Its keys are either places (`"at"`: any target) or places on the picture (`"screen": [x, y], "distance"`), so it can leave a pair of hands, lead the camera through the sky and arrive in another set:

```json
{"t": 3.7, "at": {"actor": "ada", "part": "hands", "offset": [0, 0, 0.2]}, "size": 0.28},
{"t": 4.5, "screen": [0.5, 0.5], "distance": 2.6, "size": 0.42}
```

In a fast camera turn the heart stays inside the picture between a place and a `screen` key.

Keep boxes of petals and rain out of the air between the lens and a word, and one metre away from the lens. In a loop, drift and sway close by themselves.

**lightning:** one or two flashes, never a flicker. Fast repeated flashes can trigger seizures.
