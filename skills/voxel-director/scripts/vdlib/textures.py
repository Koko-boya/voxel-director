"""Original 16 x 16 block textures, painted by small rules. Nothing here is copied from a resource pack; a project can replace any of them with its own PNG
through "textures" in project.json."""
import random

from .png import Picture

N = 16


def shade(rgb, k):
    return tuple(max(0, min(255, round(c * k))) for c in rgb)


def hexa(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def noise(base, spread, seed, alpha=None):
    rng, p = random.Random(seed), Picture(N, N)
    for y in range(N):
        for x in range(N):
            p.put(x, y, (*shade(base, 1 + rng.uniform(-spread, spread)), 255))
    return p


def planks(base, seed):
    rng, p = random.Random(seed), Picture(N, N)
    for b in range(4):
        tone, seam = rng.uniform(.90, 1.08), rng.randrange(N)
        for y in range(4 * b, 4 * b + 4):
            for x in range(N):
                k = tone * (1 + rng.uniform(-.05, .05))
                if y % 4 == 3:
                    k *= .66
                elif x == seam:
                    k *= .72
                elif y % 4 == 0:
                    k *= 1.06
                p.put(x, y, shade(base, k))
    return p


def bricks(base, seed, w=8, h=4, gap=.58):
    rng, p, tones = random.Random(seed), Picture(N, N), {}
    for y in range(N):
        row = y // h
        for x in range(N):
            col = (x + (w // 2) * (row % 2)) % N // w
            k = tones.setdefault((row, col), rng.uniform(.86, 1.12)) * (1 + rng.uniform(-.06, .06))
            u = (x + (w // 2) * (row % 2)) % w
            if y % h == h - 1 or u == w - 1:
                k = gap * (1 + rng.uniform(-.08, .08))
            elif y % h == 0 or u == 0:
                k *= 1.10
            p.put(x, y, shade(base, k))
    return p


def cobble(base, seed):
    rng, p = random.Random(seed), Picture(N, N)
    spots = [(rng.uniform(0, N), rng.uniform(0, N), rng.uniform(.82, 1.16)) for _ in range(11)]
    for y in range(N):
        for x in range(N):
            d = sorted((min(abs(x - a), N - abs(x - a)) ** 2 + min(abs(y - b), N - abs(y - b)) ** 2, k) for a, b, k in spots)
            edge = d[1][0] ** .5 - d[0][0] ** .5 < 1.0
            p.put(x, y, shade(base, .60 if edge else d[0][1] * (1 + rng.uniform(-.05, .05))))
    return p


def bark(base, seed):
    rng, p = random.Random(seed), Picture(N, N)
    cols = [rng.choice((.74, .90, 1.0, 1.08)) for _ in range(N)]
    for y in range(N):
        for x in range(N):
            if rng.random() < .06:
                cols[x] = rng.choice((.74, .90, 1.0, 1.08))
            p.put(x, y, shade(base, cols[x] * (1 + rng.uniform(-.04, .04))))
    return p


def rings(base, rim, seed):
    rng, p = random.Random(seed), Picture(N, N)
    for y in range(N):
        for x in range(N):
            d = int(max(abs(x - 7.5), abs(y - 7.5)))
            p.put(x, y, shade(rim if d >= 7 else base, (.84 if d % 2 else 1.02) * (1 + rng.uniform(-.04, .04))))
    return p


def leaves(base, seed, holes=.0, light=1.22):
    rng, p = random.Random(seed), Picture(N, N)
    for y in range(N):
        for x in range(N):
            r = rng.random()
            p.put(x, y, shade(base, .62 if r < .20 else light if r > .84 else rng.uniform(.88, 1.06)))
    return p


def turf_side(earth, grass, seed):
    rng, p = random.Random(seed), noise(earth, .12, seed)
    for x in range(N):
        for y in range(rng.choice((2, 3, 3, 4))):
            p.put(x, y, shade(grass, rng.uniform(.88, 1.10)))
    return p


def slab(base, seed):
    rng, p = random.Random(seed), noise(base, .05, seed)
    for i in range(N):
        for x, y, k in ((i, 0, 1.10), (0, i, 1.08), (i, 15, .70), (15, i, .72)):
            p.put(x, y, shade(base, k * (1 + rng.uniform(-.04, .04))))
    return p


def shingles(base, seed):
    return bricks(base, seed, w=4, h=4, gap=.62)


BLOCKS = {
    "turf": lambda: noise(hexa("#5f8a43"), .12, 1), "turf_side": lambda: turf_side(hexa("#7a5638"), hexa("#5f8a43"), 2), "earth": lambda: noise(hexa("#7a5638"), .12, 3),
    "path": lambda: noise(hexa("#9b8558"), .09, 4), "sand": lambda: noise(hexa("#cdbb86"), .06, 5), "snow": lambda: noise(hexa("#e6eef5"), .03, 6),
    "planks": lambda: planks(hexa("#a97f4d"), 7), "planks_dark": lambda: planks(hexa("#5a3b22"), 8), "planks_pale": lambda: planks(hexa("#cbb184"), 9),
    "log": lambda: bark(hexa("#6b4a2e"), 10), "log_end": lambda: rings(hexa("#b08a57"), hexa("#6b4a2e"), 11), "stone": lambda: noise(hexa("#808388"), .07, 12),
    "cobble": lambda: cobble(hexa("#85888c"), 13), "bricks": lambda: bricks(hexa("#7e8389"), 14), "bricks_warm": lambda: bricks(hexa("#a45f47"), 15),
    "slab": lambda: slab(hexa("#8b9096"), 16), "leaves": lambda: leaves(hexa("#4c7a3a"), 17), "blossom": lambda: leaves(hexa("#e79ab6"), 18), "autumn": lambda: leaves(hexa("#cf7a35"), 19),
    "roof": lambda: shingles(hexa("#4b4f63"), 20), "roof_red": lambda: shingles(hexa("#8a3f3a"), 21), "plaster": lambda: noise(hexa("#d8ccb2"), .035, 22), "iron": lambda: slab(hexa("#4a4d55"), 23),
}


def paint(name):
    if name not in BLOCKS:
        raise KeyError(f"no block texture {name!r}; there are: {', '.join(sorted(BLOCKS))}")
    return BLOCKS[name]()
