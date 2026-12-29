# Changes

## 0.1.0-rc.1 (release candidate)

First version.

**What it does**

- One project file and one cue table describe a film. One command line tool checks, builds, previews, renders, resumes, exports and reviews it.
- Two original block travelers with walking, running, gestures, gaze, blinks and eleven pixel expressions. Your own 64 x 64 skins and your own rigs work through an adapter or a bone map.
- Fourteen camera moves, including hidden passages through a shared sky or a reflection.
- 3D block lettering on signs, water, in the sky or free in the scene, timed to the frame.
- Checks inside the scene (hidden letters, sliding feet, joins, loop) and in the decoded video (sync with sign, repeated frames, flashes, sound).
- Review of any finished video without a project and without Blender.
- Four templates: `demo`, `silent-short`, `lyric-square`, `landscape-loop`.

**Tested**

- Windows 11, Blender 5.2 LTS, Python 3.14, FFmpeg 9.1, an NVIDIA graphics card.

**Known limits**

- The skill has not been tried in a live Claude Code session yet. All commands were tested from a terminal, from the extracted archive.
- macOS and Linux are supported in the code but no film has been rendered there yet.
- Blender versions other than 5.2 are untested.
- Lettering that joins or reorders letters (for example Arabic or Devanagari) is not shaped.
- Words are not recognised from sound. Times are marked by ear.
- Overlapping skin layers of foreign rigs are shown in the face proof, not measured.
