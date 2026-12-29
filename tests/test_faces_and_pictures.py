import tempfile
import unittest
from pathlib import Path

import common  # noqa: F401
from vdlib import manifest, png, skins


class Faces(unittest.TestCase):
    def test_arms_and_eyes_are_found_on_the_painted_skin(self):
        self.assertEqual(skins.inspect(skins.paint_traveler("moss"))["arms"], "classic")
        slim = skins.inspect(skins.paint_traveler("ember"))
        self.assertEqual(slim["arms"], "slim")
        self.assertTrue(slim["eyes"])

    def test_a_blank_face_has_no_eyes(self):
        p = skins.paint_traveler("moss")
        p.fill(8, 8, 8, 8, (200, 150, 120, 255))
        self.assertIsNone(skins.inspect(p)["eyes"])

    def test_old_and_wrong_layouts_are_refused(self):
        self.assertIn("64 x 32", skins.inspect(png.Picture(64, 32))["problems"][0])
        self.assertIn("not a skin", skins.inspect(png.Picture(50, 70))["problems"][0])

    def test_every_expression_is_its_own_picture_and_keeps_the_rest_of_the_face(self):
        base = skins.face_patch(skins.paint_traveler("ember"))
        seen = {}
        for name in skins.EXPRESSIONS:
            p = skins.expression(base, skins.EYES, name)
            self.assertNotIn(bytes(p.data), seen, name)
            seen[bytes(p.data)] = name
            self.assertEqual([p.get(x, 0) for x in range(8)], [base.get(x, 0) for x in range(8)], name)       # hair stays
        self.assertEqual(bytes(skins.expression(base, skins.EYES, "neutral").data), bytes(base.data))

    def test_the_shader_formula_hits_the_right_tile_and_never_a_neighbour(self):
        base = skins.face_patch(skins.paint_traveler("moss"))
        atlas = skins.atlas(base, skins.EYES)
        for i, name in enumerate(skins.EXPRESSIONS):
            tile = skins.expression(base, skins.EYES, name)
            for x in range(8):
                for y in range(8):
                    u, v = skins.tile_uv(i, (x + .5) / 8, 1 - (y + .5) / 8)
                    self.assertEqual(atlas.get(int(u * atlas.w), int((1 - v) * atlas.h)), tile.get(x, y), (name, x, y))
            for u in (0, 1):                                               # the very edge of the face still reads its own guard border
                a, _ = skins.tile_uv(i, u, .5)
                self.assertTrue(i * skins.CELL < a * atlas.w < (i + 1) * skins.CELL)


class Frames(unittest.TestCase):
    def test_half_written_and_wrong_size_frames_do_not_count(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for f in (1, 2, 3, 4, 5):
                png.Picture(16, 16).save(d / manifest.frame_name(f))
            whole = (d / manifest.frame_name(2)).read_bytes()
            (d / manifest.frame_name(2)).write_bytes(whole[:-20])
            (d / manifest.frame_name(3)).write_bytes(whole[:40] + b"\0\0\0" + whole[43:])
            png.Picture(8, 8).save(d / manifest.frame_name(4))
            self.assertEqual(manifest.frames_done(d, 1, 6, [16, 16]), [1, 5])

    def test_spans(self):
        self.assertEqual(manifest.spans([8, 1, 2, 3, 7]), [[1, 3], [7, 8]])

    def test_pictures_survive_saving(self):
        with tempfile.TemporaryDirectory() as d:
            p = skins.paint_traveler("moss")
            q = png.load(p.save(Path(d) / "a.png"))
            self.assertEqual(bytes(p.data), bytes(q.data))


if __name__ == "__main__":
    unittest.main()
