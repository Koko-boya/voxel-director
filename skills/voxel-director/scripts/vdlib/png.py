"""Small PNG reader and writer (8-bit, no interlacing), so the host needs no imaging package. Pictures are (width, height, bytearray RGBA)."""
import struct
import zlib
from pathlib import Path

SIGN = b"\x89PNG\r\n\x1a\n"


class Picture:
    def __init__(self, w, h, data=None, fill=(0, 0, 0, 255)):
        self.w, self.h = w, h
        self.data = bytearray(data) if data is not None else bytearray(bytes(fill) * (w * h))
        if len(self.data) != w * h * 4:
            raise ValueError("pixel data does not match the size")

    def get(self, x, y):
        i = 4 * (y * self.w + x)
        return tuple(self.data[i:i + 4])

    def put(self, x, y, rgba):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = 4 * (y * self.w + x)
            self.data[i:i + 4] = bytes(rgba if len(rgba) == 4 else (*rgba, 255))

    def fill(self, x, y, w, h, rgba):
        x0, x1 = max(0, x), min(self.w, x + w)
        row = bytes(rgba if len(rgba) == 4 else (*rgba, 255)) * max(0, x1 - x0)
        for k in range(max(0, y), min(self.h, y + h)):
            i = 4 * (k * self.w + x0)
            self.data[i:i + len(row)] = row

    def paste(self, other, x, y):
        w = min(other.w, self.w - x)
        for k in range(other.h):
            if 0 <= y + k < self.h and w > 0:
                i = 4 * ((y + k) * self.w + x)
                self.data[i:i + 4 * w] = other.data[4 * k * other.w:4 * (k * other.w + w)]

    def crop(self, x, y, w, h):
        out = Picture(w, h)
        for k in range(h):
            i = 4 * ((y + k) * self.w + x)
            out.data[4 * k * w:4 * (k + 1) * w] = self.data[i:i + 4 * w]
        return out

    def enlarge(self, n):
        out = bytearray()
        for y in range(self.h):
            row = self.data[4 * y * self.w:4 * (y + 1) * self.w]
            wide = b"".join(bytes(row[i:i + 4]) * n for i in range(0, len(row), 4))
            out += wide * n
        return Picture(self.w * n, self.h * n, out)

    @classmethod
    def from_rgb(cls, w, h, rgb):
        out = bytearray(b"\xff" * (w * h * 4))
        out[0::4], out[1::4], out[2::4] = rgb[0::3], rgb[1::3], rgb[2::3]
        return cls(w, h, out)

    def save(self, path):
        """Written beside the target and moved into place, so nobody ever sees half a file."""
        raw = bytearray()
        for y in range(self.h):
            raw += b"\0" + self.data[4 * y * self.w:4 * (y + 1) * self.w]
        chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        blob = SIGN + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        part.write_bytes(blob)
        part.replace(path)
        return path


def chunks(blob):
    if blob[:8] != SIGN:
        raise ValueError("not a PNG file")
    i = 8
    while i + 12 <= len(blob):
        n, kind = struct.unpack(">I4s", blob[i:i + 8])
        body = blob[i + 8:i + 8 + n]
        if len(body) != n or i + 12 + n > len(blob):
            raise ValueError("cut off")
        if struct.unpack(">I", blob[i + 8 + n:i + 12 + n])[0] != zlib.crc32(kind + body):
            raise ValueError("damaged")
        yield kind, body
        i += 12 + n
        if kind == b"IEND":
            return
    raise ValueError("cut off")


def size_if_complete(path):
    """(width, height) of a PNG whose every chunk is present and intact, else None. Used to decide which rendered frames can be kept."""
    try:
        size = None
        for kind, body in chunks(Path(path).read_bytes()):
            if kind == b"IHDR":
                size = struct.unpack(">II", body[:8])
        return size
    except (OSError, ValueError, struct.error):
        return None


def load(path):
    head, pal, alpha, data = None, None, b"", b""
    for kind, body in chunks(Path(path).read_bytes()):
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            pal = body
        elif kind == b"tRNS":
            alpha = body
        elif kind == b"IDAT":
            data += body
    w, h, depth, colour, _, _, lace = head
    if lace or depth not in (1, 2, 4, 8) or (depth != 8 and colour not in (0, 3)):
        raise ValueError("only 8-bit PNG files without interlacing are supported; save the picture again as a plain 8-bit PNG")
    n = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[colour]
    raw, stride, bpp = zlib.decompress(data), (w * n * depth + 7) // 8, max(1, n * depth // 8)
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(h):
        how, row = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = row[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if how == 1:
                row[x] = (row[x] + a) & 255
            elif how == 2:
                row[x] = (row[x] + b) & 255
            elif how == 3:
                row[x] = (row[x] + (a + b) // 2) & 255
            elif how == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                row[x] = (row[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(row)
        prev = row
    out = bytearray()
    for row in rows:
        if depth < 8:
            mask = (1 << depth) - 1
            vals = [(row[x * depth // 8] >> (8 - depth - x * depth % 8)) & mask for x in range(w)]
        else:
            vals = row
        for x in range(w):
            if colour == 3:
                k = vals[x]
                out += bytes((*pal[3 * k:3 * k + 3], alpha[k] if k < len(alpha) else 255))
            elif colour == 0:
                v = vals[x] * 255 // ((1 << depth) - 1)
                out += bytes((v, v, v, 0 if len(alpha) == 2 and vals[x] == alpha[1] else 255))
            elif colour == 2:
                out += bytes((*vals[3 * x:3 * x + 3], 0 if len(alpha) == 6 and bytes(vals[3 * x:3 * x + 3]) == alpha[1::2] else 255))
            elif colour == 4:
                out += bytes((vals[2 * x],) * 3 + (vals[2 * x + 1],))
            else:
                out += vals[4 * x:4 * x + 4]
    return Picture(w, h, out)
