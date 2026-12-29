"""Contact sheets and side-by-side pictures, composed without an imaging package."""
from . import glyphs, media, timing
from .png import Picture

BACK, INK, DIM = (24, 26, 34, 255), (245, 243, 236), (150, 156, 170)


def even_spread(total, count):
    """Frame numbers spread over a clip, always with the first and the last."""
    count = min(count, total)
    return [1] if count < 2 else sorted({1 + round(i * (total - 1) / (count - 1)) for i in range(count)})


def grid(tiles, columns, title="", gap=8, size=2):
    """tiles = [(Picture, label)]"""
    if not tiles:
        raise ValueError("no pictures for the sheet")
    w, h = max(t.w for t, _ in tiles), max(t.h for t, _ in tiles)
    text, rows = 7 * size + 6, -(-len(tiles) // columns)
    top = 7 * (size + 1) + 14 if title else gap
    out = Picture(columns * (w + gap) + gap, top + rows * (h + text + gap), fill=BACK)
    if title:
        glyphs.label(out, gap, 8, title, INK, size + 1)
    for i, (t, name) in enumerate(tiles):
        x, y = gap + (i % columns) * (w + gap), top + (i // columns) * (h + text + gap)
        out.paste(t, x, y)
        glyphs.label(out, x, y + h + 4, name[:w // (glyphs.ADVANCE * size)], DIM, size)
    return out


def from_video(source, w, h, frames, fps, first=1, tile=240, crop=None):
    """Pictures of chosen frames (1-based, counted from `first`)."""
    k = tile / max(w, h)
    tw, th, want, out = max(2, round(w * k)), max(2, round(h * k)), set(frames), []
    for n, b in enumerate(media.raw_frames(source, tw, th, timing.fps_text(fps), first, crop)):
        f = first + n
        if f in want:
            out.append((Picture.from_rgb(tw, th, b), f"{f}  {timing.stamp(f, fps)}"))
        if f >= max(want):
            break
    return out


def contact(source, w, h, frames, fps, path, title="", columns=6, first=1, tile=240, crop=None):
    return grid(from_video(source, w, h, frames, fps, first, tile, crop), columns, title).save(path)
