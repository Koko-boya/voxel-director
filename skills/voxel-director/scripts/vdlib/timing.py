"""Seconds to frames, one rule for the whole toolkit.

    frame = 1 + round(seconds * fps)        frame 1 starts at 0.0 s

Rounding is half up, on exact fractions: 2.5 becomes 3. (Python's own round() would give 2, and 0.1 + 0.2 style float dust could move a cue.)
`end` times are exclusive: a word that ends at 2.0 s is last readable on the frame before frame_at(2.0). A clip of N frames therefore ends on
frame N, and N + 1 is the virtual frame that a loop has to match with frame 1.
"""
import re
from fractions import Fraction

NTSC = {"23.976": Fraction(24000, 1001), "23.98": Fraction(24000, 1001), "29.97": Fraction(30000, 1001), "47.952": Fraction(48000, 1001),
        "59.94": Fraction(60000, 1001), "119.88": Fraction(120000, 1001)}


def rate(value):
    """fps as an exact fraction. Accepts 24, 25.0, "24000/1001" and the usual short forms 23.976, 29.97, 59.94."""
    text = str(value).strip()
    if text in NTSC:
        return NTSC[text]
    try:
        fps = Fraction(text)
    except (ValueError, ZeroDivisionError):
        raise ValueError(f"{value!r} is not a frame rate; use 24, 30 or a fraction such as \"24000/1001\"") from None
    if not 1 <= fps <= 240:
        raise ValueError(f"{value} fps is outside 1 to 240")
    return fps


def seconds(value):
    """Exact seconds from 3.48, "3.48", "0:03.480" or "1:02:03.5"."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{value!r} is not a time")
    if isinstance(value, Fraction):
        return value
    text = str(value).strip()
    if not re.fullmatch(r"-?(\d+:){0,2}\d+(\.\d+)?(e-?\d+)?", text):
        raise ValueError(f"{value!r} is not a time; use seconds (3.48) or m:ss.mmm (0:03.480)")
    sign, text = (-1, text[1:]) if text.startswith("-") else (1, text)
    total = Fraction(0)
    for part in text.split(":"):
        total = total * 60 + Fraction(part)
    return sign * total


def half_up(x):
    x = Fraction(x)
    return (2 * x.numerator + x.denominator) // (2 * x.denominator)


def frame_at(time, fps):
    return 1 + half_up(seconds(time) * fps)


def time_of(frame, fps):
    """Start of a frame in exact seconds."""
    return Fraction(frame - 1) / fps


def frame_count(duration, fps):
    return max(1, half_up(seconds(duration) * fps))


def last_frame_before(end, fps, total=None):
    """Last frame that still belongs to a span with an exclusive end, never past the clip."""
    f = frame_at(end, fps) - 1
    return min(f, total) if total else f


def moment(value, fps, total):
    """A time in the project file: seconds, "m:ss.mmm", a frame number as "f49", or "end" (= frame N + 1, the loop frame)."""
    if isinstance(value, str):
        text = value.strip().lower()
        if text == "end":
            return total + 1
        if re.fullmatch(r"f\d+", text):
            return int(text[1:])
    return frame_at(value, fps)


def stamp(frame, fps):
    """Readable time of a frame: 0:03.458"""
    t = float(time_of(frame, fps))
    return f"{int(t // 60)}:{t % 60:06.3f}"


def fps_text(fps):
    return str(fps.numerator) if fps.denominator == 1 else f"{fps.numerator}/{fps.denominator}"
