"""Decoded-video checks on small synthetic films: what is right must pass and what is wrong must fail."""
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import common
from vdlib import analyse, config, cues, glyphs, media, png, quality, report, timing

W = H = 128
BOX = [[.1, .3], [.4, .3], [.4, .72], [.1, .72]]


def paint(f, on, n):
    """A moving stripe and one letter H that lights up."""
    p = png.Picture(W, H, fill=(24, 28, 60, 255))
    p.fill(8 + 2 * f, 100, 12, 20, (90, 120, 90, 255))
    if on:
        for c, r in glyphs.FONT["H"]:
            x, y = .1 + .3 * c / 5, .3 + .42 * r / 7
            p.fill(int(x * W), int((1 - y - .06) * H), int(.06 * W) + 1, int(.06 * H) + 1, (int(255 * on), int(150 * on), int(40 * on), 255))
    return p


def film(folder, peak, n=48, first=12, last=40, repeat=()):
    old = None
    for f in range(1, n + 1):
        lit = 0 if not first <= f <= last else 1.0 if f == peak else .62
        p = old if f in repeat else paint(f, lit, n)
        old = p
        p.save(folder / f"f_{f:05d}.png")


def table(at):
    found, _ = cues.parse(f"id,text,start,emphasis,end,placement,status\nh,H,0.4583,{at},1.6667,mid,verified\n")
    cues.resolve(found, timing.rate(24), 48)
    return found


@unittest.skipUnless(common.HAVE_FFMPEG, "needs ffmpeg")
class Video(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="vd test ")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def project(self, **more):
        root = self.dir / "p"
        root.mkdir(exist_ok=True)
        import json
        (root / "project.json").write_text(json.dumps({**common.SMALL, "picture": [W, H], "cues": None, **more}), encoding="utf-8")
        return config.load(root).check()

    def encode(self, peak, **more):
        fr = self.dir / f"frames{peak}"
        fr.mkdir(exist_ok=True)
        film(fr, peak, repeat=more.pop("repeat", ()))
        return media.encode(fr, self.dir / f"film {peak}.mp4", self.project(**more), 1, 48, 14)

    def judge(self, video, wanted):
        log = {"h": {f: {"boxes": [BOX], "visible": 1.0, "safe": True} for f in range(10, 43)}}
        return analyse.judge_cues(analyse.word_light(video, W, H, log, {"h": "H"}), wanted, log, 2)[0]

    def test_a_word_on_its_cue_passes(self):
        r = self.judge(self.encode(20), table(19 / 24))
        self.assertEqual((r["measured"], r["error"], r["ok"]), (20, 0, True))

    def test_a_late_word_fails_even_when_the_sound_is_perfect(self):
        times = [19 / 24]
        media.click_track(self.dir / "p.wav", times, 2)
        (self.dir / "p").mkdir(exist_ok=True)
        (self.dir / "p" / "clicks.wav").write_bytes((self.dir / "p.wav").read_bytes())
        video = self.encode(26, audio={"file": "clicks.wav"})
        p = self.project(audio={"file": "clicks.wav"})
        r = report.Report("x", p.fps)
        quality.sound_lines(r, p, video)
        self.assertEqual(r.lines[0]["status"], "pass", r.text())           # the mux is aligned
        late = self.judge(video, table(19 / 24))
        self.assertEqual((late["error"], late["ok"]), (6, False))          # and the word is still six frames late
        quality.cue_lines(r, [late], 2, p.fps)
        self.assertFalse(r.ok)
        self.assertIn("+6 frames", r.text())

    def test_an_early_word_has_a_negative_error(self):
        self.assertEqual(self.judge(self.encode(16), table(19 / 24))["error"], -4)

    def test_repeated_frames_are_found(self):
        s = analyse.scan(self.encode(20, repeat=(30, 31, 32)), W, H)
        self.assertEqual(s["frames"], 48)
        self.assertEqual(analyse.findings(s)["frozen"], [30, 31, 32])

    def test_a_shifted_sound_is_measured(self):
        media.click_track(self.dir / "a.wav", [.5, 1.0, 1.6], 2)
        media.click_track(self.dir / "b.wav", [.55, 1.05, 1.65], 2)
        a, b = media.samples(self.dir / "a.wav"), media.samples(self.dir / "b.wav")
        self.assertAlmostEqual(media.offset(a, b), .05, places=2)
        self.assertAlmostEqual(media.offset(a, a), 0, places=3)

    def test_clicks_are_found_after_leading_silence(self):
        media.click_track(self.dir / "a.wav", [1.25, 1.75], 2.5)
        got = media.onsets(media.samples(self.dir / "a.wav"))
        self.assertEqual(len(got), 2)
        for a, b in zip(got, (1.25, 1.75)):
            self.assertAlmostEqual(a, b, delta=.004)

    def test_encoding_keeps_frames_size_rate_and_bars(self):
        p = self.project(delivery={"canvas": [W, 2 * H], "background": "#000000"}, fps="30000/1001", duration=1)
        fr = self.dir / "fr"
        fr.mkdir()
        film(fr, 20, n=30)
        out = media.encode(fr, self.dir / "o.mp4", p, 1, 30, 16, False, p["delivery"])
        found, info = media.verify(out, [W, 2 * H], Fraction(30000, 1001), 30, False)
        self.assertTrue(all(ok for ok, _ in found), found)
        first = next(media.raw_frames(out, W, 2 * H))
        self.assertEqual(media.bars(first, W, 2 * H)[1:], (H // 2, W, H))

    def test_review_reads_a_video_without_a_project(self):
        video, out = self.encode(20), self.dir / "report"
        before = sorted(x.name for x in self.dir.iterdir())
        (self.dir / "c.csv").write_text("id,text,start,emphasis,end\nh,H,0.4583,0.79167,1.6667\n")
        r, path = quality.review(video, out, regions={"h": (.1, .3, .4, .72)}, cue_file=self.dir / "c.csv")
        self.assertTrue(r.ok, r.text())
        self.assertTrue((out / "contact.png").is_file() and (out / "viewer.html").is_file() and path.is_file())
        self.assertEqual(sorted(x.name for x in self.dir.iterdir()), sorted([*before, "c.csv", "report"]))
        (self.dir / "c.csv").write_text("id,text,start,emphasis,end\nh,H,0.1,0.25,1.6667\n")
        r, _ = quality.review(video, self.dir / "report2", regions={"h": (.1, .3, .4, .72)}, cue_file=self.dir / "c.csv")
        self.assertFalse(r.ok)

    def test_a_missing_optional_part_is_named_and_the_rest_still_works(self):
        video = self.encode(20)
        (self.dir / "no cv").mkdir()
        (self.dir / "no cv" / "cv2.py").write_text("raise ImportError('not installed')")
        code, text = common.vd("review", video, "--out", self.dir / "r", "--motion", cwd=self.dir, env={"PYTHONPATH": str(self.dir / "no cv")})
        self.assertEqual(code, 0, text)
        self.assertIn("OpenCV", text)
        self.assertNotIn("Traceback", text)
        self.assertTrue((self.dir / "r" / "review.md").is_file())

    def test_two_videos_with_their_own_start(self):
        code, text = common.vd("review", self.encode(20), "--out", self.dir / "r", "--compare", self.encode(26), "--offset", "0.25", cwd=self.dir)
        self.assertEqual(code, 0, text)
        page = (self.dir / "r" / "viewer.html").read_text(encoding="utf-8")
        self.assertIn("film%2026.mp4", page)
        self.assertRegex(page, r'"offset": 0\.25')

    def test_loop_seam(self):
        good = {"frames": 5, "light": [50] * 5, "step": [None, 1, 1, 1, 1], "seam": 1.1, "size": [1, 1]}
        for seam, ok in ((1.1, True), (9.0, False)):
            r = report.Report("x", timing.rate(24))
            quality.picture_lines(r, {**good, "seam": seam}, timing.rate(24), [], True)
            self.assertEqual(r.ok, ok, r.text())


if __name__ == "__main__":
    unittest.main()
