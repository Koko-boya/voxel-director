# Checks and review

## A project: `qa`

```
python "SKILL_DIR/scripts/vd.py" qa --project my-film
```

It checks the scene inside Blender and the newest complete video of that scene, and writes `qa/report.md` and `qa/report.json`. Exit code 3 means that something failed.

| Checked in the scene | Limit |
|---|---|
| the blocks of every word are visible while it can be read, and inside the safe area. A pass below 100 % names the frame and what covers the rest | 95 % |
| Blender poses each rig as planned; actors share nothing | 3 mm |
| planted feet stand still and touch the ground | 15 mm per frame, 25 mm |
| hands reach their goal | 45 mm (warning) |
| the camera passes through nothing; joins agree in place, angle and lens | 1 mm, 0.1 degrees |
| no particle jumps while the shutter is open | 0.6 m |
| loop: the frame after the last equals the first | exact |

| Checked in the decoded video | |
|---|---|
| frame count and rate, frozen or repeated frames, black frames, flashes, jumps nobody planned | |
| the brightest frame of every word against its cue, with sign | 2 frames at 24 fps, scaled with the rate; `--tolerance` |
| joins and the loop seam change the picture no more than an ordinary step | |
| sound against its source file | 20 ms |

- **`--against by_ear.csv`** measures the words against a second table. Use it when the project's own times are in doubt: a film can match its table perfectly and still be late.
- **Sound aligned is not words aligned.** Both are checked separately, and one never excuses the other.
- **`untested`** lines are part of the result. Pass them on.

## Reading a result

Fix the cause, not the number. A late word: its emphasis in the cue table. A hidden word: its place or what stands in front. Sliding feet: more time or a shorter stride. A visible join: point farther into the sky or water. A warning about a deliberate choice may stay; say why.

## Any video: `review`

```
python "SKILL_DIR/scripts/vd.py" review "clip.mp4" --out review-clip
python "SKILL_DIR/scripts/vd.py" review "clip.mp4" --cues words.csv --region home_1=0.2,0.7,0.8,0.9
python "SKILL_DIR/scripts/vd.py" review "new.mp4" --compare "reference.mp4" --offset 3.5 --motion
```

No project and no Blender needed. It writes only into its report folder: `review.md`, `contact.png`, `viewer.html`.

- Size, rate, colour tags, active picture inside black bars, start difference between sound and picture
- hard cuts, repeated frames, black frames, flashes
- with `--region`: when the light of a word rises, against its cue. The region is left, bottom, right, top from the bottom left of the active picture. This is weaker than `qa`, because other light in the region counts as well
- with `--motion` and OpenCV: how fast the picture moves, as a curve in the viewer

Report in this order: what is wrong with frame and time, what it probably comes from, what you would change, and what you could not judge. You see single pictures and numbers. Say that you did not watch or hear it, unless you really could.

## Softness

```
python "SKILL_DIR/scripts/vd.py" sharpness --at 3.25 --region 0.3,0.6,0.7,0.8 --project my-film
```

One frame, same crop, native pixels: as rendered, without depth of field, without bloom, without motion blur, and as decoded from the video. The first change that makes it crisp is the reason. If only the decoded picture is soft, lower `crf`. If none is, the lens is too far away or the texture too fine for the size. An upscaled preview proves nothing about the final render.

## Proof of faces

`faces` (see [characters](characters.md)) and `stills --at <times>` for single frames at any profile.
