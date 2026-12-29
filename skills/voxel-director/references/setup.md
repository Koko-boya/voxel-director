# Setup

## What is needed

| Part | Needed for | Note |
|---|---|---|
| Python 3.9 or newer | everything | Standard library only. Nothing is installed with pip. |
| FFmpeg and ffprobe | previews, checks, review, export | A build with libx264. |
| Blender 5.2 LTS | build, render, scene checks, faces, rig | Not needed for `validate`, `review`, `mark`, `clicks`. |
| OpenCV in the host Python | only `review --motion` | Optional. Skipped with a note when missing. |

Blender has its own Python. Packages of the host Python and of Blender never mix here, and nothing is installed into Blender.

No add-on, no MCP server and no other skill is needed. See [integrations](integrations.md) for what can be used if it is there.

## Check

```
python "SKILL_DIR/scripts/vd.py" doctor
python "SKILL_DIR/scripts/vd.py" doctor --render-test
```

`--render-test` renders 64 x 64 pixels in the system's temporary folder. It is the only proof that this computer can render without a window. `doctor` installs nothing and changes no settings.

Blender is searched in this order: `--blender`, `VOXEL_DIRECTOR_BLENDER`, `BLENDER_EXE`, `<project>/.voxel-director/local.json` (`{"blender": "path"}`), PATH, the usual install folders. FFmpeg is taken from PATH, or from `VOXEL_DIRECTOR_FFMPEG` and `VOXEL_DIRECTOR_FFPROBE`.

## First film

```
python "SKILL_DIR/scripts/vd.py" demo --project my-demo
```

This creates the project, builds the scene, renders 8 seconds at 540 x 540, encodes them with a test sound, checks the result and writes a page to play it. `--silent` leaves the sound out. Expect about one minute on a desktop computer with a recent graphics card; integrated graphics take several times longer. For a quicker look use `--quality draft`.

You then have

- `preview/*.mp4` and a contact sheet `*.png`
- `qa/report.md` and `qa/viewer.html`
- `project.json` and `cues.csv` to change

## Usual problems

| Message | Reason |
|---|---|
| Blender was not found | Set `VOXEL_DIRECTOR_BLENDER` to the program file. On macOS that is `Blender.app/Contents/MacOS/Blender`. |
| Test render fails | EEVEE needs a graphics driver with OpenGL 4.3, Vulkan or Metal. On a server without one, set `"engine": "cycles"` in the profiles under `quality`. It is much slower. |
| Another program is already working | A build or render of the same project is running. Wait or stop it. |
| Only 5.2 was tested | Newer versions may work. Make a short preview before a long render. |
