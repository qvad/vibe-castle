"""The floors of the workshops. Nothing is written in a hall: each place is known by its furniture and by its own floor."""
import random

from pixels import Pic

W, HIGH, LOW = 48, 64, 48   # the places at the top wall have a row more than those at the bottom


def framed(h, base, line, edge="k"):
    p = Pic(W, h)
    return p.box(0, 0, W, h, edge).box(1, 1, W - 2, h - 2, line).box(2, 2, W - 4, h - 4, base)


def tools():
    """A cutting mat with its grid and the marks of a ruler."""
    p = framed(HIGH, "g", "g")
    for y in range(10, HIGH - 3, 8):
        for x in range(3, W - 3, 2):
            p.dot(x, y, "k")
    for x in range(8, W - 3, 8):
        for y in range(3, HIGH - 3, 2):
            p.dot(x, y, "k")
    for y in range(4, HIGH - 3, 4):
        p.box(2, y, 3 if y % 8 == 0 else 2, 1, "l").box(W - (5 if y % 8 == 0 else 4), y, 3 if y % 8 == 0 else 2, 1, "l")
    for x in range(4, W - 3, 4):
        p.box(x, HIGH - (5 if x % 8 == 0 else 4), 1, 3 if x % 8 == 0 else 2, "l")
    return p


def forge():
    """Scorched slabs. The joints next to the fire still glow."""
    p, rng = framed(HIGH, "p", "d"), random.Random(5)
    for row, y in enumerate(range(2, HIGH - 2, 10)):
        p.box(2, y + 9, W - 4, 1, "k")
        for x in range(2 + (row % 2) * 7, W - 2, 14):
            p.box(x, y, 1, 9, "k").box(x + 2, y + 1, min(5, W - 4 - x), 1, "d")
    for _ in range(26):
        x, y = rng.randrange(8, W - 8), rng.choice((41, 41, 51, 51, 31))
        p.box(x, y, rng.choice((2, 3, 4)), 1, rng.choice("ror" if y > 45 else "oro"))
    for _ in range(18):
        p.dot(rng.randrange(4, W - 4), rng.randrange(34, HIGH - 4), rng.choice("nnt"))
    return p


def library():
    """A red carpet with a golden border."""
    p = framed(HIGH, "R", "y").box(3, 3, W - 6, HIGH - 6, "p").box(4, 4, W - 8, HIGH - 8, "R")
    for y in range(8, HIGH - 7, 8):
        for x in range(8 + (y // 8 % 2) * 4, W - 7, 8):
            p.art(x - 1, y - 1, [".o.", "oyo", ".o."])
    for x in range(1, W - 1, 2):   # the fringe
        p.dot(x, HIGH - 1, "f")
    return p


def desk():
    """Marble in two greys: a quiet place to think."""
    p = framed(HIGH, "d", "t")
    for row, y in enumerate(range(2, HIGH - 2, 10)):
        for col, x in enumerate(range(2, W - 2, 11)):
            w, h = min(11, W - 2 - x), min(10, HIGH - 2 - y)
            light = (row + col) % 2
            p.box(x, y, w, h, "t" if light else "d").box(x, y + h - 1, w, 1, "d" if light else "k")
            if light:
                p.box(x + 1, y + 1, 4, 1, "s").dot(x + 6, y + 5, "d").dot(x + 7, y + 6, "d")
    return p


def store():
    """A loading place: bare stone inside a striped line."""
    p, rng = framed(LOW, "t", "k"), random.Random(9)
    for x in range(W):
        for y in range(LOW):
            if min(x, y, W - 1 - x, LOW - 1 - y) in (1, 2, 3, 4):
                p.dot(x, y, "y" if (x + y) // 4 % 2 else "k")
    for _ in range(60):
        p.dot(rng.randrange(6, W - 6), rng.randrange(6, LOW - 6), rng.choice("dds"))
    return p


def night():
    """A rug with the night sky, in front of the beds."""
    p = framed(LOW, "b", "u")
    for x, y in ((6, 8), (19, 5), (29, 9), (41, 6), (12, 19), (35, 20), (24, 26), (5, 30), (43, 33), (17, 41), (30, 43)):
        p.dot(x, y, "w")
    for x, y in ((8, 38), (38, 41), (25, 37)):
        p.art(x - 1, y - 1, [".y.", "ywy", ".y."])
    return p


def bell():
    """A round floor to be called to, with rings like the sound of the bell."""
    p = Pic(W, LOW)
    for r, c in ((24, "k"), (23, "n"), (21, "k"), (20, "t"), (15, "d"), (14, "t"), (9, "y"), (8, "d")):
        p.oval(24, 24, r, r, c)
    for x, y in ((24, 2), (24, 45), (2, 24), (45, 24), (8, 8), (39, 8), (8, 39), (39, 39)):
        p.dot(x, y, "y")
    return p


def shell(h):
    """Chequered iron plate in front of the consoles, with a green line."""
    p = Pic(32, h)
    p.box(0, 0, 32, h, "k").box(1, 1, 30, h - 2, "d")
    for y in range(3, h - 3, 4):
        for x in range(3 + (y // 4 % 2) * 3, 28, 6):
            p.box(x, y, 3, 1, "t").dot(x + 1, y + 1, "k")
    p.box(29, 2, 1, h - 4, "l").box(30, 1, 1, h - 2, "g")
    return p


def lit(like, c, round_=False):
    """Only the edge of a floor, in the colour that it takes while somebody works there."""
    p = Pic(like.w, like.h)
    if round_:
        p.oval(24, 24, 24, 24, c)
        for y in range(like.h):
            for x in range(like.w):
                if ((x - 23.5) / 22) ** 2 + ((y - 23.5) / 22) ** 2 <= 1:
                    p.px[x, y] = (0, 0, 0, 0)
        return p
    for x, y, w, h in ((0, 0, p.w, 2), (0, p.h - 2, p.w, 2), (0, 0, 2, p.h), (p.w - 2, 0, 2, p.h)):
        p.box(x, y, w, h, c)
    return p


def floors(add):
    for name, picture, c in (("tools", tools(), "l"), ("forge", forge(), "o"), ("library", library(), "y"), ("desk", desk(), "w"),
                             ("store", store(), "o"), ("night", night(), "c"), ("bell", bell(), "y"), ("shell", shell(64), "l")):
        add(f"floor_of_{name}", picture)
        add(f"edge_of_{name}", lit(picture, c, name == "bell"))
