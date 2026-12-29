---
name: voxel-director
description: Create, animate, render or review Minecraft-style voxel videos in Blender. Use for block-character acting, cinematic camera paths, music-synced 3D lyrics, seamless loops and motion or framing fixes in voxel shorts.
license: MIT
compatibility: Needs Python 3.9+, FFmpeg with ffprobe, and Blender 5.2 LTS for anything that builds or renders. Reviewing a finished video needs no Blender. Works offline.
---

# Voxel Director

One project file describes a film; one script builds, previews, checks, renders and exports it. Work through that script. Do not write loose Blender scripts for things the project file can say.

`SKILL_DIR` below is the folder of this file (in Claude Code: `${CLAUDE_SKILL_DIR}`). Always quote it.

```
python "SKILL_DIR/scripts/vd.py" <command> --project "<folder of the creator>"
```

Use `python3` where `python` is missing. Every command has `--help`. Everything is written into the project folder, never into the skill folder.

## What does the person want?

| Request | Do this, and only this | Read |
|---|---|---|
| Set up, install, "does it work here?" | `doctor`, with `--render-test` if a render is planned. Report what is missing and its fix. Create no project, start no film. | [setup](references/setup.md) |
| Just try it | `demo --project <new folder>`: about a minute to a moving, checked preview | [setup](references/setup.md) |
| New film | The steps under "A new film" | [workflow](references/workflow.md), then [project file](references/project-file.md) |
| Change one shot, word, face or move | Edit that entry in `project.json` or the cue table, `validate`, then `preview --shots <id>` | [camera](references/camera.md), [characters](references/characters.md), [sets and effects](references/sets-and-effects.md) |
| Words out of sync, add lyrics | Work on the cue table, not on the audio file | [cues and lyrics](references/cues-and-lyrics.md) |
| Own skin, own rig, odd faces | `rig <file>`, `faces`; no film render | [characters](references/characters.md) |
| Own Minecraft world, add-ons, other Blender tools | Use them only if they are there; never install or enable them unasked | [integrations](references/integrations.md) |
| Look at a finished video | `review <video>`. Report findings; change nothing unless asked | [checks and review](references/checks-and-review.md) |
| "Why is it soft / jerky / late?" | `review` or `qa`, then `sharpness` | [checks and review](references/checks-and-review.md) |
| Go on after a stop | `status`, then `resume` | [render and export](references/render-and-export.md) |
| Full render, final file | Only after the approval below: `render`, then `export`, then `qa` | [render and export](references/render-and-export.md) |

A setup or review request never leads to a build, a render or an edit of the project.

## A new film

1. **Ask only what changes the work**: story, where it will be shown (shape and length), silent or with sound, own material (song, words, skins, rig, world, references). Offer defaults for the rest. Never invent lyrics, names or a story about real people.
2. **Start from a template**: `init --list`, then `init --template <name> --project <folder>`. `silent-short` is true portrait without words, `lyric-square` is 30 s with a cue sheet and portrait bars, `landscape-loop` is 16:9 at 30 fps, `demo` is the smallest complete film.
3. **Plan picture, acting, words and set together**, one line per shot: what the eye follows, how the size changes, what passes near the lens, where a word can be read, and which shape leads into the next shot. Agree on this list before building.
4. **Write `project.json` and the cue table**, then `validate`. Fix every error; read the warnings.
5. **Cheap moving test first**: `preview --quality draft`, or `--shots` for a part. Stills cannot show rhythm. Look at the contact sheet yourself before showing anything.
6. **Check**: `qa`. Fix failures at their cause. Then `preview` and show the video.
7. **Wait for the person's answer.** This is the approval gate.
8. After a clear yes: `approve --note "<their words>"`, `render`, `export`, `qa`.

## The approval gate

- `render` refuses without an approval of exactly the present scene. Any change to the scene ends the approval.
- Record only what the person really said. Silence, a question, praise for a still or your own judgement is no approval.
- If they already ordered the full render without a preview ("just render the final"), use `approve --without-preview` and quote them.

## Rules that keep results honest

- Time runs in seconds from the first frame. Frame = 1 + round(seconds x fps), halves up. Frames count from 1. `end` is exclusive.
- Reveal, main light and disappearance of a word are three separate times. The main light must hit the sung attack within 2 frames at 24 fps, measured in the decoded video.
- Peaks in a mix are attacks, not words. Mark times by ear with `mark`, or say `estimate`. Say so when you cannot hear or watch something.
- `qa` separates pass, fail, warning and untested. Repeat untested items to the person. A good number is never a reason to call a dull shot good.
- Never edit, move or delete the person's files. Relative paths, spaces and other languages are fine. Refer to files inside the project folder.
- Embedded scripts in foreign .blend files stay off. Do not switch them on to make a rig work.
- No shipped songs, skins, rigs or texture packs of others: the person must have the right to use what they add. This toolkit is not affiliated with Mojang or Microsoft.

## When something fails

Read the message: it names the place and the fix. Exit codes: 0 fine, 1 internal error or Blender stopped, 2 something in the project or the call, 3 a check failed, 4 approval missing, 130 interrupted. Full logs are in `<project>/.voxel-director/logs/`. If Blender itself cannot do something the project file offers, say exactly what failed; do not replace it with a made-up result.
