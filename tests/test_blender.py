"""Slow tests with a real Blender. They run when VOXEL_DIRECTOR_TEST_BLENDER=1 (about a minute on a desktop computer)."""
import json
import os
import signal
import subprocess
import sys
import time
import unittest

import common
from common import SKILL, VD, Folder, vd
from test_cli import snapshot
from vdlib import config, manifest, tools

TINY = {**common.SMALL, "picture": [160, 160], "quality": {"preview": {"scale": 1.0, "samples": 2, "reflections": False, "bloom": False}, "final": {"scale": 1.0, "samples": 2, "reflections": False, "bloom": False}}}


@unittest.skipUnless(common.blender() and common.HAVE_FFMPEG, "set VOXEL_DIRECTOR_TEST_BLENDER=1 and have Blender and FFmpeg")
class WithBlender(unittest.TestCase):
    def test_from_nothing_to_a_checked_export(self):
        before = snapshot(SKILL)
        with Folder(TINY) as root:
            code, text = vd("render", "--project", root)
            self.assertEqual(code, 4, text)                                # no approval, no full render
            self.assertEqual(vd("approve", "--project", root, "--note", "yes")[0], 2)            # nothing was shown yet
            code, text = vd("preview", "--project", root)
            self.assertEqual(code, 0, text)
            code, text = vd("qa", "--project", root)
            self.assertEqual(code, 0, text)
            self.assertIn("lands on its cue", text)
            self.assertEqual(vd("approve", "--project", root, "--note", "yes")[0], 0)
            code, text = vd("render", "--project", root)
            self.assertEqual(code, 0, text)
            code, text = vd("export", "--project", root)
            self.assertEqual(code, 0, text)
            video = root / "export" / "small_160x160_silent.mp4"
            self.assertTrue(video.is_file())
            old = video.read_bytes()
            self.assertEqual(vd("export", "--project", root)[0], 0)        # an earlier export is moved aside, not lost
            self.assertIn(old, [p.read_bytes() for p in (root / "export" / "previous").glob("*.mp4")])
            # a changed cue ends the approval and rebuilds; old frames stay in their own folder
            (root / "cues.csv").write_text(common.CUES.replace("0.75", "0.9"))
            self.assertEqual(vd("render", "--project", root)[0], 4)
            # the times of the first table no longer fit the new film
            code, text = vd("preview", "--project", root)
            self.assertIn("cue table", text)
            (root / "by_ear.csv").write_text(common.CUES)
            code, text = vd("qa", "--project", root, "--against", root / "by_ear.csv")
            self.assertEqual(code, 3, text)
            self.assertIn("+4 frames", text)
        self.assertEqual(snapshot(SKILL), before)                          # nothing was written into the installed skill

    def test_a_killed_render_goes_on_where_it_stopped(self):
        with Folder(TINY) as root:
            self.assertEqual(vd("build", "--project", root)[0], 0)
            run = subprocess.Popen([sys.executable, str(VD), "preview", "--project", str(root)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            count = lambda: len(list((root / "render").glob("*/f_*.png")))
            t = time.time()
            while count() < 6 and time.time() - t < 60:
                time.sleep(.02)
            run.kill() if os.name == "nt" else run.send_signal(signal.SIGKILL)                   # no chance to tidy up
            run.wait()
            t = time.time()
            while time.time() - t < 20:                                    # the Blender it started notices and ends by itself
                n = count()
                time.sleep(1.0)
                if count() == n:
                    break
            n = count()
            self.assertTrue(6 <= n < 48, n)
            folder = next((root / "render").iterdir())
            keep = sorted(folder.glob("f_*.png"))
            (folder / "f_00002.png").write_bytes((folder / "f_00002.png").read_bytes()[:200])    # one frame damaged as well
            times = {p.name: p.stat().st_mtime_ns for p in keep if p.name != "f_00002.png"}
            code, text = vd("resume", "--project", root)
            self.assertEqual(code, 0, text)
            self.assertIn(f"Rendering {48 - n + 1} of 48", text)
            self.assertEqual({k: (folder / k).stat().st_mtime_ns for k in times}, times)         # finished frames were not touched
            self.assertEqual(json.loads((folder / "run.json").read_text())["status"], "complete")
            self.assertIn("Nothing to resume", vd("resume", "--project", root)[1])

    def test_resume_refuses_frames_of_an_older_scene(self):
        with Folder(TINY) as root:
            self.assertEqual(vd("preview", "--project", root, "--to", "0.3")[0], 0)
            folder = next((root / "render").iterdir())
            run = json.loads((folder / "run.json").read_text())
            run.update(status="interrupted", wanted=[[1, 48]])
            (folder / "run.json").write_text(json.dumps(run))
            data = json.loads((root / "project.json").read_text())
            data["seed"] = 5
            (root / "project.json").write_text(json.dumps(data))
            code, text = vd("resume", "--project", root)
            self.assertEqual(code, 2, text)
            self.assertIn("project.json", text)

    def test_a_scene_edited_by_hand_is_kept(self):
        with Folder(TINY) as root:
            self.assertEqual(vd("build", "--project", root)[0], 0)
            blend = root / "build" / "scene.blend"
            blend.write_bytes(blend.read_bytes() + b"edited")
            code, text = vd("build", "--project", root)
            self.assertEqual(code, 0, text)
            self.assertEqual(len(list((root / "build" / "edited").glob("*.blend"))), 1)

    def test_an_unknown_rig_is_refused_with_its_bones(self):
        with Folder(TINY) as root:
            self.assertEqual(vd("build", "--project", root)[0], 0)
            code, text = vd("rig", root / "build" / "scene.blend", "--collection", "Cast")
            self.assertEqual(code, 0, text)
            self.assertIn("map", text)
            data = json.loads((root / "project.json").read_text())
            (root / "rig.blend").write_bytes((root / "build" / "scene.blend").read_bytes())
            data["cast"][0]["rig"] = {"file": "rig.blend", "collection": "Cast"}
            (root / "project.json").write_text(json.dumps(data))
            code, text = vd("build", "--project", root)
            self.assertNotEqual(code, 0)
            self.assertIn("map file", text)
            # described by a bone map the same rig works
            bones = {p: p for p in ("pelvis", "chest", "head")} | {f"{p}.{s}": f"{p}.{s}" for s in "LR" for p in ("upper", "lower", "thigh", "shin", "foot")}
            (root / "bones.json").write_text(json.dumps({"bones": bones, "height": 2.0, "hand": .375}))
            data["cast"][0]["rig"]["map"] = "bones.json"
            (root / "project.json").write_text(json.dumps(data))
            code, text = vd("build", "--project", root)
            self.assertEqual(code, 0, text)

    def test_the_command_line_keeps_scripts_and_preferences_out(self):
        cmd = tools.blender_command("blender", "job.json")
        self.assertIn("--factory-startup", cmd)
        self.assertIn("--disable-autoexec", cmd)
        self.assertNotIn("--enable-autoexec", cmd)

    def test_fingerprint_matches_the_saved_scene(self):
        with Folder(TINY) as root:
            self.assertEqual(vd("build", "--project", root)[0], 0)
            note = json.loads((root / "build" / "manifest.json").read_text())
            self.assertEqual(note["inputs"]["key"], manifest.inputs(config.load(root), note["blender"])["key"])


if __name__ == "__main__":
    unittest.main()
