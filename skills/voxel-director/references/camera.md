# Camera

Each shot names one move. Points are metres in the stage. Angles: 0 looks from the front (-y), positive goes towards +x. Distances and heights are measured from the subject unless a point is given.

| Move | What it does | Settings (default) |
|---|---|---|
| `hold` | stands still. Use rarely | `at`, `aim` |
| `dolly` | straight travel | `from`, `to`, `aim`, `aim_to` |
| `push_in` | towards or away from a subject | `subject`, `from_distance` (5), `to_distance` (2.2), `angle` (20), `height` (.2) |
| `crane` | rises or sinks | `at`, `rise` (4), `aim`, `aim_to` |
| `orbit` | part of a circle | `centre`, `radius` (4), `radius_to`, `from_angle` (-40), `to_angle` (40), `height` (.6), `height_to` |
| `lateral` | travels beside a walking actor | `subject`, `offset` ([0, -4.5, 1.3]), `lead` (.5), `aim_height` (1.1) |
| `chase` | follows behind | `subject`, `distance` (3.6), `height` (1.7), `side` (.7), `aim_height` (1.2) |
| `handoff` | the eye moves from one target to another | `at`, `to`, `first`, `then`, `switch` (.5) |
| `sky_rise`, `sky_fall` | leaves into, or arrives from, the shared sky | `from` or `to`, `aim`, `join`, `hold` (.35 of the shot stays with the set) |
| `water_dive`, `water_rise` | the same through a reflection | as above |
| `water_pass` | up from one reflection, down into the next | `high`, `aim`, `join`, `join_out`, `hold` (.3) |
| `keys` | free path | `keys`: list of `{"t", "at", "aim", "lens", "roll", "focus", "v"}` |

All moves also take `lens` (35), `lens_to`, `roll`, `roll_to`, `focus`, `ease` (true).

## Joins

```json
"joins": {"night sky": {"kind": "sky", "at": [0.6, -1.0, 7.0], "yaw": 10, "pitch": 58, "lens": 30}}
```

`at` is the meeting point in the space of **both** stages. `pitch` is 58 upwards for the sky and -58 for water by default. In flat pools use -74 or steeper, so that no tree or house is reflected at the join. The scene check proves that place, angle and lens agree; the video check proves that nobody sees it.

## Choosing

- **Lens:** 24 to 28 close and wide for speed, 32 to 40 for figures, 50 to 85 for faces and calm. A short lens near the ground makes block figures tall.
- **Three-quarter view** (`angle` 15 to 40, or a `lateral` offset ahead of the walker) shows face and depth. A pure side view hides one eye.
- **Free keys:** give `v` (metres per second) at a key when the camera must pass it without slowing down, for example at a self-made join. Between keys the path never overshoots, so a quiet stretch stays quiet before a fast one.
- **Focus** follows `subject`. Use `focus` to hand it over on purpose.
- **Rolling** up to 4 degrees adds energy; more looks like a mistake unless the shot is about falling.

## Softness and blur

Travel is measured in `qa` as metres per second, and `check join` compares both sides. If a picture looks soft, find the reason before changing anything: `sharpness --at <time>` shows the same crop with and without depth of field, bloom and motion blur, and as decoded from the video.
