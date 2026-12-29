import unittest
from fractions import Fraction

import common  # noqa: F401
from vdlib import cues, glyphs, timing


class Timing(unittest.TestCase):
    def test_frame_is_one_plus_rounded_seconds(self):
        self.assertEqual(timing.frame_at(timing.seconds("0"), timing.rate(24)), 1)
        self.assertEqual(timing.frame_at(timing.seconds("3.48"), timing.rate(24)), 85)
        self.assertEqual(timing.frame_at(timing.seconds("1.0"), timing.rate(30)), 31)

    def test_halves_round_up_not_to_even(self):
        self.assertEqual([timing.half_up(Fraction(n, 2)) for n in (1, 3, 5)], [1, 2, 3])
        self.assertEqual(timing.frame_at(Fraction(5, 48), timing.rate(24)), 4)                   # 2.5 frames -> 3 -> frame 4

    def test_broadcast_rates_are_exact(self):
        self.assertEqual(timing.rate("29.97"), Fraction(30000, 1001))
        self.assertEqual(timing.rate(23.976), Fraction(24000, 1001))
        self.assertEqual(timing.frame_count(3600, timing.rate("30000/1001")), 107892)
        for f in (1, 2, 1000, 107892):
            self.assertEqual(timing.frame_at(timing.time_of(f, timing.rate("29.97")), timing.rate("29.97")), f)

    def test_end_is_exclusive(self):
        fps = timing.rate(24)
        self.assertEqual(timing.last_frame_before(Fraction(1), fps), 24)                         # the frame that begins at 1.0 s is number 25

    def test_moments(self):
        fps = timing.rate(24)
        self.assertEqual((timing.moment("f49", fps, 240), timing.moment(2, fps, 240), timing.moment("end", fps, 240)), (49, 49, 241))
        with self.assertRaises(ValueError):
            timing.moment("soon", fps, 240)


class Cues(unittest.TestCase):
    def read(self, text, total=240, fps=24, name="cues.csv"):
        found, bad = cues.parse(text, name)
        return found, bad + cues.resolve(found, timing.rate(fps), total)

    def test_repeated_words_get_their_own_ids(self):
        found, bad = self.read("text,start,end\nHOME,1,2\nHOME,3,4\nROAD,5,6\n")
        self.assertEqual([c.id for c in found], ["home_1", "home_2", "road_1"])
        self.assertEqual([c.f_emphasis for c in found], [25, 73, 121])

    def test_the_same_id_twice_is_an_error(self):
        _, bad = self.read("id,text,start,end\nx,HOME,1,2\nx,HOME,3,4\n")
        self.assertIn("already used in row 2", common.words(bad))

    def test_leading_silence_is_kept(self):
        found, bad = self.read("text,start,emphasis,end\nLATE,7.25,7.5,9\n")
        self.assertEqual((found[0].f_start, found[0].f_emphasis), (175, 181))
        self.assertFalse([b for b in bad if b[0] == "error"])

    def test_reveal_emphasis_and_end_are_separate(self):
        c = self.read("text,start,emphasis,end\nHOLD,1,1.5,3\n")[0][0]
        self.assertEqual((c.f_start, c.f_emphasis, c.f_last), (25, 37, 72))

    def test_wrong_order_empty_text_and_late_cues_are_errors(self):
        _, bad = self.read("text,start,emphasis,end\nA,2,1,3\n,1,1,2\nB,50,50,51\n")
        t = common.words(bad)
        for part in ("start <= emphasis < end", "without text", "after the last frame"):
            self.assertIn(part, t)

    def test_estimates_are_the_default(self):
        self.assertEqual(self.read("text,start,end\nA,1,2\n")[0][0].status, "estimate")

    def test_json_and_semicolons(self):
        a = self.read('{"cues": [{"text": "HEY", "start": 1, "end": 2}]}', name="c.json")[0]
        b = self.read("text;start;end\nHEY;1;2\n")[0]
        self.assertEqual((a[0].f_emphasis, a[0].f_last), (b[0].f_emphasis, b[0].f_last))

    def test_a_table_survives_writing_and_reading(self):
        a = self.read("id,text,start,emphasis,end,placement,status\nh,HEY,1.041,1.083,2,sky,verified\n")[0]
        b = self.read(cues.to_csv(a))[0]
        self.assertEqual([(c.id, c.f_start, c.f_emphasis, c.f_last, c.placement, c.status) for c in a], [(c.id, c.f_start, c.f_emphasis, c.f_last, c.placement, c.status) for c in b])

    def test_missing_letters_are_named(self):
        _, bad = self.read("text,start,end\nनमस्ते,1,2\n")
        self.assertIn("no block letter", common.words(bad))

    def test_letters_are_all_different(self):
        shapes = {}
        for ch, cells in glyphs.FONT.items():
            if ch != " ":
                self.assertNotIn(frozenset(cells), shapes, ch)
                shapes[frozenset(cells)] = ch


if __name__ == "__main__":
    unittest.main()
