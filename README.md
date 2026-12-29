# Voxel Director

An agent skill for making short block-style animations with Blender: films with acting characters, camera moves and 3D words that land on the beat. It also reviews finished videos.

You describe the film in words. Your agent writes one project file, shows you a cheap moving preview, checks it, and renders the final video after you say yes.

![Two frames of the demo film in full quality](docs/images/demo-still.jpg)

*The demo as it comes out of the box: original characters, set and test words. [Watch the preview](docs/images/demo.mp4) (8 seconds, 540 x 540, with a test click on every word) or see [all its moments on one page](docs/images/demo-contact.jpg).*

> Independent and unofficial. Not approved by or associated with Mojang or Microsoft. No Minecraft files are included or needed.

## Quick start

You need [Python](https://www.python.org) 3.9 or newer, [FFmpeg](https://ffmpeg.org) with ffprobe, and [Blender](https://www.blender.org) 5.2 LTS. No add-ons, no pip packages.

**1. Install the folder.** Copy `skills/voxel-director` from this repository into the skills folder of Claude Code.

```powershell
# Windows PowerShell, all projects
git clone https://github.com/Koko-boya/voxel-director.git
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse voxel-director\skills\voxel-director "$HOME\.claude\skills\"
```

```sh
# macOS, Linux
git clone https://github.com/Koko-boya/voxel-director.git
mkdir -p ~/.claude/skills && cp -R voxel-director/skills/voxel-director ~/.claude/skills/
```

If you have a release archive (`python tools/package.py` builds one), extract it there instead:

```powershell
# Windows PowerShell, all projects
Expand-Archive voxel-director-0.1.0-rc.1.zip -DestinationPath "$HOME\.claude\skills"
```

```sh
# macOS, Linux
mkdir -p ~/.claude/skills && unzip voxel-director-0.1.0-rc.1.zip -d ~/.claude/skills
```

For one project only, use its own `.claude/skills` folder. Then start a new session, or type `/reload-skills`.

**2. Try it.** Open an empty folder in Claude Code and say:

> Use voxel-director to make the demo in a new folder `my-demo` and show me the result.

**Without an agent** the same works from a terminal:

```powershell
# Windows PowerShell
python "$HOME\.claude\skills\voxel-director\scripts\vd.py" doctor --render-test
python "$HOME\.claude\skills\voxel-director\scripts\vd.py" demo --project my-demo
```

```sh
# macOS, Linux
python3 ~/.claude/skills/voxel-director/scripts/vd.py doctor --render-test
python3 ~/.claude/skills/voxel-director/scripts/vd.py demo --project my-demo
```

If Blender is not found, set `VOXEL_DIRECTOR_BLENDER` to the full path of the program.

Other agents that read the [Agent Skills](https://agentskills.io/specification) format can use the same folder. Only Claude Code's folder layout is described here, and other agents have not been tested.

## What it can do

| | |
|---|---|
| **Film from one file** | Shots, sets, characters, actions, words and effects in `project.json`. Checked before anything is rendered |
| **Characters** | Two original travelers. Walk, run, jump, sit, wave, offer, reach, hold hands, look, 11 pixel expressions, blinks |
| **Your own** | 64 x 64 skins, Woodplank rigs, other rigs with a bone map, your own world as .blend or .obj, your own block textures |
| **Camera** | 14 moves with separate path, aim, lens, roll and focus, and hidden passages through sky or water |
| **3D words** | On signs, on water, in the sky or free in the scene; reveal, main light and end are timed separately |
| **Sound** | Your own file with start and delay. A page for marking words by ear |
| **Preview first** | Draft and preview quality, contact sheets, a local page to compare videos. The full render waits for your approval |
| **Safe rendering** | Stop and go on at any time; frames of an older version are never mixed in |
| **Checks** | Hidden letters, sliding feet, joins, loops, repeated frames, flashes, sync error with sign in the finished video |
| **Review** | Any MP4, without a project and without Blender |

## What you can ask for

- *Make a silent 7-second portrait short: a small traveler runs through the rain and waves.*
- *Here is my song and here are the words. Make a 30-second square lyric video.*
- *Look at `clip.mp4`. The second word feels late. What is wrong?*
- *Can you use my rig `hero.blend`? Show me the faces.*

More in [examples](examples/README.md).

## What you get

```
my-demo/
  project.json  cues.csv         the film, to change
  build/scene.blend              the Blender scene
  render/                        single frames
  preview/*.mp4  *.png           preview video and contact sheet
  qa/report.md  viewer.html      findings and a page to compare
  export/*.mp4                   final files: silent, with sound, or both
```

## Tested with

| | |
|---|---|
| Windows 11, Blender 5.2 LTS, Python 3.14, FFmpeg 9.1, NVIDIA RTX 3060 | everything, including full renders |
| Python 3.11 and 3.12 on Windows | tests without Blender |
| Asking for it in a live Claude Code session | **not tested yet**; the folder follows the documented layout, and every command was tested from a terminal |
| macOS, Linux | **not tested yet** |

On that computer the demo takes about a minute. Expect several times longer with integrated graphics.

## Limits

- It makes block-style scenes from its own kit or from your world. It is not a general Blender assistant and does not play or read Minecraft worlds by itself.
- It cannot hear lyrics. You mark the times by ear; unmarked times are called estimates everywhere.
- Latin letters, digits and common signs only, plus letters you draw. Joined scripts are not shaped.
- Checks measure what can be measured. Whether a joke lands or a move feels right is for you to judge.
- Your songs, skins, rigs and worlds stay your responsibility: use what you have the right to use.

## If something goes wrong

| | |
|---|---|
| Blender was not found | Set `VOXEL_DIRECTOR_BLENDER`, for example to `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` |
| ffmpeg is missing | Install it and open a new terminal, so that PATH is read again |
| The render stopped | `vd.py status`, then `vd.py resume` |
| `render` refuses | It needs your approval of the present scene first |
| A check fails | `qa/report.md` names the frame, the reason and a fix |

Details: [setup](skills/voxel-director/references/setup.md), [render and export](skills/voxel-director/references/render-and-export.md).

## Uninstall

Delete the folder `voxel-director` from your skills folder. It writes nothing outside your project folders, apart from temporary files that it removes. Your films stay.

## In this repository

```
skills/voxel-director/   the skill, complete on its own
  SKILL.md               what the agent reads first
  references/            detailed guides, read when needed
  scripts/               vd.py, vdlib (Python), vdblend (inside Blender)
  assets/                templates and local pages
examples/                requests and small files to start from
tests/                   test suite
tools/                   packaging and scan
docs/images/             pictures rendered from the demo
```

[Changes](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Third-party notices](skills/voxel-director/THIRD_PARTY_NOTICES.md)

## Licence

[MIT](LICENSE). Programs you install separately, such as Blender and FFmpeg, have their own licences.
