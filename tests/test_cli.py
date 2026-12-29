import hashlib
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

import common
from common import SKILL, Folder, vd
from vdlib import media

COMMANDS = "doctor init demo validate status build preview stills approve render resume export qa review faces sharpness viewer mark clicks rig clean".split()


def snapshot(folder):
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(folder).rglob("*") if p.is_file()}


class Cli(unittest.TestCase):
    def test_help_of_every_command(self):
        code, text = vd("--help")
        self.assertEqual(code, 0)
        for c in COMMANDS:
            self.assertRegex(text, rf"(?m)^    {c}\b")
            self.assertEqual(vd(c, "--help")[0], 0, c)

    def test_doctor_reports_missing_parts_with_a_fix_and_writes_nothing(self):
        with tempfile.TemporaryDirectory(prefix="vd test ") as d:
            code, text = vd("doctor", "--json", cwd=d, env={"PATH": "", "BLENDER_EXE": "", "VOXEL_DIRECTOR_BLENDER": str(Path(d) / "no blender here"), "ProgramFiles": d, "ProgramW6432": d})
            found = {c["name"]: c for c in json.loads(text)["checks"]}
            self.assertEqual(code, 3)
            for name in ("ffmpeg", "ffprobe"):
                self.assertEqual(found[name]["status"], "missing")
                self.assertTrue(found[name]["fix"])
            self.assertEqual(os.listdir(d), [])

    def test_init_touches_only_its_own_files_and_never_overwrites(self):
        with tempfile.TemporaryDirectory(prefix="vd test ") as d:
            root = Path(d) / "my film"
            root.mkdir()
            (root / "notes.txt").write_text("mine")
            self.assertEqual(vd("init", "--project", root, "--template", "landscape-loop", "--fps", "25", "--duration", "8", "--size", "1920x1080", "--title", 'A "quoted" title')[0], 0)
            data = json.loads((root / "project.json").read_text(encoding="utf-8"))
            self.assertEqual((data["fps"], data["duration"], data["picture"], data["title"]), (25, 8, [1920, 1080], 'A "quoted" title'))
            before = snapshot(root)
            code, text = vd("init", "--project", root)
            self.assertEqual(code, 2)
            self.assertIn("nothing was written", text)
            self.assertEqual(snapshot(root), before)
            self.assertEqual((root / "notes.txt").read_text(), "mine")

    def test_a_new_duration_stretches_the_whole_schedule(self):
        from vdlib import config
        for name in ("demo", "lyric-square", "landscape-loop", "silent-short"):
            with tempfile.TemporaryDirectory(prefix="vd test ") as d:
                self.assertEqual(vd("init", "--project", Path(d) / "a", "--template", name)[0], 0)
                a = config.load(Path(d) / "a")
                self.assertEqual(vd("init", "--project", Path(d) / "b", "--template", name, "--duration", a["duration"] * 1.5)[0], 0)
                b = config.load(Path(d) / "b")
                self.assertEqual(b.errors, [], name)
                self.assertEqual([c.placement for c in a.cues], [c.placement for c in b.cues])
                for x, y in [(s.first, t.first) for s, t in zip(a.shots, b.shots)] + [(c.f_emphasis, e.f_emphasis) for c, e in zip(a.cues, b.cues)]:
                    self.assertAlmostEqual((x - 1) * 1.5, y - 1, delta=1)

    def test_validate_gives_the_frames_and_exit_codes(self):
        with Folder() as root:
            code, text = vd("validate", "--json", "--project", root)
            self.assertEqual((code, json.loads(text)["cues"][0]), (0, ["hey", 13, 19, 36, "verified"]))
        with Folder(fps="fast") as root:
            self.assertEqual(vd("validate", "--project", root)[0], 2)

    def test_no_project_is_explained(self):
        with tempfile.TemporaryDirectory() as d:
            code, text = vd("validate", cwd=d)
            self.assertEqual(code, 2)
            self.assertIn("init", text)
            self.assertNotIn("Traceback", text)

    def test_marking_needs_real_words_and_sound(self):
        with Folder(cues=None) as root:
            data = json.loads((root / "project.json").read_text())
            data["cues"] = None
            (root / "project.json").write_text(json.dumps(data))
            code, text = vd("mark", "--project", root)
            self.assertEqual(code, 2)
            self.assertIn("never makes them up", text)

    def test_clicks_and_marker_page(self):
        with Folder() as root:
            self.assertEqual(vd("clicks", "--project", root)[0], 0)
            self.assertEqual(vd("clicks", "--project", root)[0], 2)        # never over an existing file
            self.assertEqual(vd("mark", "--project", root, "--audio", root / "clicks.wav")[0], 0)
            page = (root / "qa" / "mark.html").read_text(encoding="utf-8")
            self.assertIn("HEY", page)
            self.assertNotRegex(page, r"(src|href)=[\"']https?://")

    def test_the_marker_works_in_film_time_and_keeps_the_table(self):
        with Folder(audio={"file": "song.wav", "in": 2.0, "delay": 0.5}) as root:
            media.click_track(root / "song.wav", [2.75], 6)
            self.assertEqual(vd("mark", "--project", root)[0], 0)
            page = (root / "qa" / "mark.html").read_text(encoding="utf-8")
            data = json.loads(re.search(r"^const D=(.*);$", page, re.M)[1])
            self.assertEqual(data["shift"], -1.5)                          # film time = time in the file - in + delay
            self.assertEqual((data["words"][0]["text"], data["words"][0]["placement"], data["words"][0]["emphasis"]), ("HEY", "mid", 0.75))
            self.assertIn("...w}", page)                                   # the page takes over whole rows, not only their text
            self.assertIn("au.currentTime+D.shift", page)

    @unittest.skipUnless(common.HAVE_FFMPEG, "needs ffmpeg")
    def test_review_of_something_that_is_no_video(self):
        with Folder() as root:
            code, text = vd("review", root / "cues.csv", cwd=root)
            self.assertNotEqual(code, 0)
            self.assertNotIn("Traceback", text)


class Package(unittest.TestCase):
    def test_frontmatter(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        m = re.match(r"---\n(.*?)\n---\n", text, re.S)
        self.assertTrue(m)
        fields = dict(re.findall(r"^([a-z-]+): *(.*)$", m[1], re.M))
        self.assertEqual(fields["name"], SKILL.name)
        self.assertRegex(fields["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertTrue(40 < len(fields["description"]) <= 1024)
        self.assertLessEqual(set(fields), {"name", "description", "license", "compatibility", "metadata", "allowed-tools"})
        self.assertLessEqual(len(fields.get("compatibility", "")), 500)
        self.assertLess(len(text.splitlines()), 500)

    def test_links_in_all_documents_lead_somewhere(self):
        docs = [SKILL / "SKILL.md", *(SKILL / "references").glob("*.md")]
        if (common.ROOT / "README.md").exists():
            docs.append(common.ROOT / "README.md")
        for doc in docs:
            for link in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", doc.read_text(encoding="utf-8")):
                if not re.match(r"[a-z]+:", link):
                    self.assertTrue((doc.parent / link).exists(), f"{doc.name}: {link}")

    def test_every_reference_is_named_in_the_skill(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for r in (SKILL / "references").glob("*.md"):
            self.assertIn(f"references/{r.name}", text)

    def test_documented_commands_and_settings_exist(self):
        """Every `vd.py command --flag` in the documents is one the program knows."""
        helps = {c: vd(c, "--help")[1] for c in COMMANDS}
        docs = [SKILL / "SKILL.md", *(SKILL / "references").glob("*.md"), common.ROOT / "README.md"]
        for doc in filter(Path.exists, docs):
            for cmd, rest in re.findall(r"vd\.py[\"']? ([a-z]+)((?: +(?:--?[\w-]+|[^`\n|]+?))*)(?=`|\n|\|)", doc.read_text(encoding="utf-8")):
                self.assertIn(cmd, helps, f"{doc.name}: {cmd}")
                for flag in re.findall(r"(?<!\S)--[a-z][\w-]*", rest):
                    self.assertIn(flag, helps[cmd], f"{doc.name}: {cmd} {flag}")

    def test_the_toolkit_needs_only_the_standard_library(self):
        import ast
        import sys
        inside = {p.stem for p in (SKILL / "scripts" / "vdlib").glob("*.py")} | {"vdlib"}
        optional = {"cv2", "numpy"}                                        # only in functions that say so when they are missing
        for p in [SKILL / "scripts" / "vd.py", *(SKILL / "scripts" / "vdlib").glob("*.py")]:
            tree = ast.parse(p.read_text(encoding="utf-8"), feature_version=(3, 9))
            for node in tree.body:
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
                for n in names:
                    top = n.split(".")[0]
                    self.assertTrue(top in inside or top in getattr(sys, "stdlib_module_names", {top}), f"{p.name} imports {n}")      # the list of names exists from Python 3.10 on
                    self.assertNotIn(top, optional, p.name)

    def test_scripts_never_use_a_shell_or_the_network(self):
        for p in (SKILL / "scripts").rglob("*.py"):
            text = p.read_text(encoding="utf-8")
            for bad in ("shell=True", "os.system", "urllib.request", "import socket", "import requests", "eval(", "exec(", "use_scripts_auto_execute"):
                self.assertNotIn(bad, text, p.name)
        self.assertIn("--disable-autoexec", (SKILL / "scripts" / "vdlib" / "tools.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
