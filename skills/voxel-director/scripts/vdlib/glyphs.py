"""The block lettering: 5 x 7 cells per character, written by hand as plain bit patterns. No font file was used or converted.

A project can add or replace characters (other scripts, symbols) with a JSON file named in "glyphs": {"\u00d1": ["#####", ...7 rows of 5...]}.
"""
import json

ROWS, COLS, ADVANCE = 7, 5, 6

_DRAWN = """
A .###. #...# #...# ##### #...# #...# #...#
B ####. #...# #...# ####. #...# #...# ####.
C .#### #.... #.... #.... #.... #.... .####
D ###.. #..#. #...# #...# #...# #..#. ###..
E ##### #.... #.... ####. #.... #.... #####
F ##### #.... #.... ####. #.... #.... #....
G .#### #.... #.... #.### #...# #...# .####
H #...# #...# #...# ##### #...# #...# #...#
I ##### ..#.. ..#.. ..#.. ..#.. ..#.. #####
J ..### ...#. ...#. ...#. ...#. #..#. .##..
K #...# #..#. #.#.. ##... #.#.. #..#. #...#
L #.... #.... #.... #.... #.... #.... #####
M #...# ##.## #.#.# #.#.# #...# #...# #...#
N #...# ##..# ##..# #.#.# #..## #..## #...#
O .###. #...# #...# #...# #...# #...# .###.
P ####. #...# #...# ####. #.... #.... #....
Q .###. #...# #...# #...# #.#.# #..#. .##.#
R ####. #...# #...# ####. #.#.. #..#. #...#
S .#### #.... #.... .###. ....# ....# ####.
T ##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..
U #...# #...# #...# #...# #...# #...# .###.
V #...# #...# #...# #...# #...# .#.#. ..#..
W #...# #...# #...# #.#.# #.#.# ##.## #...#
X #...# #...# .#.#. ..#.. .#.#. #...# #...#
Y #...# #...# .#.#. ..#.. ..#.. ..#.. ..#..
Z ##### ....# ...#. ..#.. .#... #.... #####
0 .###. #..## #.#.# #.#.# #.#.# ##..# .###.
1 ..#.. .##.. ..#.. ..#.. ..#.. ..#.. .###.
2 .###. #...# ....# ...#. ..#.. .#... #####
3 ####. ....# ....# .###. ....# ....# ####.
4 ...#. ..##. .#.#. #..#. ##### ...#. ...#.
5 ##### #.... ####. ....# ....# #...# .###.
6 .###. #.... #.... ####. #...# #...# .###.
7 ##### ....# ...#. ..#.. ..#.. ..#.. ..#..
8 .###. #...# #...# .###. #...# #...# .###.
9 .###. #...# #...# .#### ....# ....# .###.
. ..... ..... ..... ..... ..... .##.. .##..
, ..... ..... ..... ..... .##.. .##.. .#...
' ..##. ..##. ..#.. ..... ..... ..... .....
- ..... ..... ..... ##### ..... ..... .....
! ..#.. ..#.. ..#.. ..#.. ..#.. ..... ..#..
? .###. #...# ....# ...#. ..#.. ..... ..#..
: ..... .##.. .##.. ..... .##.. .##.. .....
+ ..... ..#.. ..#.. ##### ..#.. ..#.. .....
/ ....# ....# ...#. ..#.. .#... #.... #....
& .##.. #..#. #.#.. .#... #.#.# #..#. .##.#
( ...#. ..#.. .#... .#... .#... ..#.. ...#.
) .#... ..#.. ...#. ...#. ...#. ..#.. .#...
"""


def _parse(rows, name):
    rows = list(rows)
    if len(rows) != ROWS or any(len(r) != COLS or set(r) - set("#.") for r in rows):
        raise ValueError(f"glyph {name!r} needs {ROWS} rows of {COLS} characters, each # or .")
    return frozenset((c, ROWS - 1 - r) for r, row in enumerate(rows) for c, bit in enumerate(row) if bit == "#")


FONT = {line.split()[0]: _parse(line.split()[1:], line.split()[0]) for line in _DRAWN.strip().splitlines()}
FONT[" "] = frozenset()


def load_font(path=None):
    """The built-in characters plus the ones a project supplies."""
    font = dict(FONT)
    if path:
        with open(path, encoding="utf-8") as f:
            for ch, rows in json.load(f).items():
                if len(ch) != 1:
                    raise ValueError(f"glyph names are single characters, got {ch!r}")
                font[ch] = _parse(rows, ch)
    return font


def fold(text, font=FONT):
    """Capitals for characters the font has only as capitals."""
    return "".join(ch if ch in font else ch.upper() for ch in text)


def missing(text, font=FONT):
    return sorted({ch for ch in fold(text, font) if ch not in font})


def width(text):
    """Width of a word in cells, without the gap after the last letter."""
    return len(text) * ADVANCE - 1


def lines(text, font=FONT):
    return ["".join(("#" if (c, r) in font[ch] else ".") if c < COLS else " " for ch in fold(text, font) for c in range(ADVANCE)).rstrip()
            for r in range(ROWS - 1, -1, -1)]


def label(picture, x, y, text, rgb=(255, 255, 255), size=2):
    """Write a small label into a host-side picture."""
    for ch in fold(text.replace("_", " ")):
        for c, r in FONT.get(ch, FONT["?"]):
            picture.fill(x + c * size, y + (ROWS - 1 - r) * size, size, size, rgb)
        x += ADVANCE * size
    return x
