import json
import unittest

import common
from common import Folder, words
from vdlib import UserError, config, cues, manifest, spec, starter


def load(**changes):
    with Folder(**changes) as root:
        return config.load(root)


class Validation(unittest.TestCase):
    def test_the_small_project_is_fine(self):
        p = load()
        self.assertEqual(p.errors, [])
        self.assertEqual((p.frames, p.shots[0].first, p.shots[0].last), (48, 1, 48))

    def test_every_template_is_valid(self):
        for name in starter.available():
            p = config.load(starter.TEMPLATES / name)
            self.assertEqual(p.errors, [], name)

    def test_a_name_is_enough_as_a_target(self):
        cam = {"move": "push_in", "subject": "ada"}
        p = load(shots=[{"id": "one", "start": 0, "stage": "a", "camera": cam}])
        self.assertEqual((p.errors, p.shots[0].cfg["camera"]["subject"]), ([], {"actor": "ada"}))
        cam["subject"] = "adda"
        self.assertIn("Did you mean ada?", words(load(shots=[{"id": "one", "start": 0, "stage": "a", "camera": cam}]).errors))

    def test_the_examples_are_valid(self):
        examples = common.ROOT / "examples"
        with Folder(json.loads((examples / "silent-short.json").read_text(encoding="utf-8")), cues=None) as root:
            self.assertEqual(config.load(root).errors, [])
        found, bad = cues.parse((examples / "timed-words.csv").read_text(encoding="utf-8"), "timed-words.csv")
        self.assertEqual(([c.id for c in found], bad), (["light_1", "home_1", "home_2"], []))

    def test_safe_area_is_left_bottom_right_top(self):
        p = load(safe_area={"left": .04, "bottom": .1, "right": .88, "top": .96})
        self.assertEqual(p.safe, (.04, .1, .88, .96))
        swapped = load(safe_area={"left": .88, "bottom": .1, "right": .04, "top": .96})
        self.assertIn("not a rectangle", words(swapped.errors))
        margins = load(safe_area={"left": .05, "bottom": .05, "right": .05, "top": .05})        # margins instead of positions, a usual mistake
        self.assertIn("positions, not margins", words(margins.errors))

    def test_shots_end_where_the_next_begins(self):
        cam = common.SMALL["shots"][0]["camera"]
        shots = [{"id": "one", "start": 0, "stage": "a", "camera": cam}, {"id": "two", "start": 1, "stage": "b", "camera": {**cam, "aim": [0, 0, 1]}}]
        p = load(shots=shots)
        self.assertEqual([(s.first, s.last) for s in p.shots], [(1, 24), (25, 48)])
        self.assertEqual(p.cuts, [25])
        self.assertEqual([p.shot_at(f).id for f in (24, 25)], ["one", "two"])

    def test_first_shot_must_start_at_zero_and_order_matters(self):
        cam = common.SMALL["shots"][0]["camera"]
        self.assertIn("without a camera", words(load(shots=[{"id": "one", "start": .5, "stage": "a", "camera": cam}]).errors))
        self.assertIn("List the shots in order", words(load(shots=[{"id": "a", "start": 0, "stage": "a", "camera": cam}, {"id": "b", "start": 0, "stage": "a", "camera": cam}]).errors))

    def test_a_word_must_stand_on_the_stage_that_is_on_screen(self):
        p = load(cues=common.CUES.replace(",mid,", ",far,"))
        self.assertIn("stands on stage b", words(p.errors))

    def test_two_words_in_one_place_at_once(self):
        p = load(cues=common.CUES + "you,YOU,1.0,1.1,1.9,mid,verified\n")
        self.assertIn("at the same time", words(p.errors))

    def test_typing_mistakes_get_a_suggestion(self):
        p = load(shots=[{"id": "one", "start": 0, "stage": "a", "camera": {"move": "orbitt", "centre": [0, 0, 1]}}])
        self.assertIn("Did you mean orbit?", words(p.errors))
        self.assertIn("is not a known setting", words(load(durationn=3).errors))

    def test_overlapping_foot_moves(self):
        acts = [{"actor": "ada", "do": "walk", "start": 0, "end": 1.2, "to": [1, 0, 0]}, {"actor": "ada", "do": "turn", "start": 1, "end": 1.5, "yaw": 90}]
        self.assertIn("is still going", words(load(actions=acts).errors))

    def test_odd_sizes_web_addresses_and_missing_files(self):
        self.assertIn("even whole numbers", words(load(picture=[321, 320]).errors))
        self.assertIn("web address", words(load(audio={"file": "https://example.com/a.mp3"}).errors))
        self.assertIn("there is no file", words(load(audio={"file": "gone.wav"}).errors))

    def test_broken_json_names_the_line(self):
        with Folder() as root:
            (root / "project.json").write_text('{"schema": 1,\n "title": "x"\n "fps": 24}', encoding="utf-8")
            with self.assertRaises(UserError) as e:
                config.load(root)
            self.assertIn("line 3", str(e.exception))

    def test_a_join_needs_both_ends(self):
        j = {"up": {"kind": "sky", "at": [0, 0, 6]}}
        shots = [{"id": "one", "start": 0, "stage": "a", "camera": {"move": "sky_rise", "from": [0, -4, 1], "aim": [0, 0, 1], "join": "up"}}, {"id": "two", "start": 1, "stage": "b", "camera": {"move": "hold", "at": [0, -4, 1], "aim": [0, 0, 1]}}]
        self.assertIn("does not come out of it", words(load(joins=j, shots=shots, cues=common.CUES).errors))

    def test_other_rate_shape_and_length(self):
        p = load(fps=30, duration=3.5, picture=[1920, 1080])
        self.assertEqual((p.frames, p.cues[0].f_emphasis, p.profile("preview")["size"]), (105, 24, [960, 540]))

    def test_defaults_do_not_leak_between_projects(self):
        a, b = load(), load()
        a.data["style"]["mood"] = "day"
        self.assertEqual(b["style"]["mood"], "night")
        self.assertEqual(spec.STYLE["mood"][1], "night")


class Fingerprint(unittest.TestCase):
    def key(self, cues=common.CUES, edit=None, version="5.2.6", **changes):
        with Folder(cues=cues, **changes) as root:
            if edit:
                edit(root)
            return manifest.inputs(config.load(root), version)

    def test_same_inputs_same_key(self):
        self.assertEqual(self.key()["key"], self.key()["key"])

    def test_title_notes_and_sound_do_not_change_the_picture(self):
        sound = self.key(edit=lambda r: ((r / "a.wav").write_bytes(b"RIFF"), (r / "project.json").write_text(json.dumps({**common.SMALL, "title": "Other", "audio": {"file": "a.wav"}}))))
        self.assertEqual(self.key()["key"], sound["key"])

    def test_everything_that_changes_the_picture_changes_the_key(self):
        a = self.key()
        for name, b in {"cue": self.key(cues=common.CUES.replace("0.75", "0.80")), "scene": self.key(seed=2), "blender": self.key(version="5.3.1")}.items():
            self.assertNotEqual(a["key"], b["key"], name)
        self.assertEqual(manifest.changed(a, self.key(cues=common.CUES.replace("0.75", "0.80"))), ["cue table"])
        self.assertEqual(manifest.changed(a, self.key(seed=2)), ["project.json"])

    def test_render_settings_have_their_own_key(self):
        q = {"size": [320, 320], "samples": 8, "engine": "eevee", "motion_blur": True, "reflections": True, "bloom": True, "crf": 20, "jobs": 1}
        self.assertEqual(manifest.render_key("k", q), manifest.render_key("k", {**q, "jobs": 3, "crf": 10}))
        self.assertNotEqual(manifest.render_key("k", q), manifest.render_key("k", {**q, "samples": 9}))


if __name__ == "__main__":
    unittest.main()
