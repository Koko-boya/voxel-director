# Render, resume, export

## What is kept and what is made again

Everything a picture depends on is part of a fingerprint: project file, cue table, skins, rigs, textures, the toolkit's code and the Blender version. Title, notes and sound are not, because they change no pixel.

- Same fingerprint: `build` does nothing, `preview` and `render` only fill gaps.
- Changed fingerprint: the scene is rebuilt, new frames go into a new folder, an approval ends. Old frames stay until `clean`.
- `status` shows all of it.

```
render/preview-6081d697c939/   f_00001.png ...  run.json
render/final-0c52...           f_00001.png ...  run.json
```

A frame counts as done only if the PNG is complete and has the right size.

## Stop and go on

Ctrl+C ends after the current frame. If the program is killed or the computer goes down, the background Blender ends by itself and `resume` goes on with what is missing or damaged. Frames of an older scene are never mixed in; `resume` says what changed.

`--jobs 2` renders with two Blenders side by side. It helps when the graphics card is not busy; each one needs its own graphics memory.

## Approval

`render` needs `approve --note "<the creator's words>"` for the present scene. Exit code 4 means that it is missing.

Estimate the time before starting: seconds per frame at `stills --quality final` times the number of frames. Tell the person.

## Export

```
python "SKILL_DIR/scripts/vd.py" export --project my-film --variant both
```

- Silent and synced MP4: H.264, 4:2:0, BT.709 with tags, square pixels, constant rate, AAC 48 kHz.
- `delivery.canvas` adds bars. The picture itself is not scaled.
- Sound starts exactly at `in` and `delay`. The end is cut or filled with silence to the picture's length.
- Each file is decoded again and compared with the order: frames, rate, size, colour tags, length and start of the sound. Its facts and SHA-256 stand beside it in a .json.
- An earlier export with the same name moves to `export/previous/`.

Then run `qa` again: it picks the newest and largest video of the scene.

## Own work is protected

`init` never overwrites. A `scene.blend` changed by hand moves to `build/edited/` before a rebuild. `clean` lists render folders of older scenes and removes them only with `--yes`, and only files this toolkit made. Put lasting changes into `project.json`, because `build/` is made again.
