"""The furniture of a project's hall: pieces larger than one tile, in the DB16 colours."""
import random

from PIL import Image

from pixels import Pic

BOOKS = "rguycofwlrgu"


def books(p, x, y, w, h, rng):
    """A row of books on a shelf, from x to x + w."""
    end = x + w
    while x < end:
        if rng.random() < 0.1 and end - x > 4:
            p.box(x + 1, y + h - 2, 3, 2, rng.choice("fo")).dot(x + 2, y + h - 3, "w")   # something small between them
            x += 5
            continue
        thick, high, c = rng.choice((1, 2, 2, 2, 3)), h - rng.choice((0, 0, 1, 2)), rng.choice(BOOKS)
        thick = min(thick, end - x)
        p.box(x, y + h - high, thick, high, c)
        if thick > 1:
            p.box(x + thick - 1, y + h - high, 1, high, {"r": "p", "g": "k", "u": "b", "y": "o", "c": "u", "o": "n", "f": "t", "w": "s", "l": "g"}[c])
            p.box(x, y + h - high + 2, thick, 1, "y" if c in "rgub" else "n")
        x += thick


def bookcase():
    p, rng = Pic(32, 34), random.Random(11)
    p.solid(0, 2, 32, 32, "n", "o", "p").box(0, 0, 32, 3, "k").box(1, 1, 30, 1, "o").box(1, 2, 30, 1, "n")
    for y in (5, 14, 23):
        p.box(2, y, 28, 8, "k").box(3, y, 26, 7, "p")
        books(p, 3, y, 26, 7, rng)
        p.box(2, y + 7, 28, 1, "o").box(2, y + 8, 28, 1, "p")
    return p


def globe():
    p = Pic(16, 34)
    p.box(7, 24, 2, 5, "o").box(9, 24, 1, 5, "n").box(4, 29, 8, 2, "n").box(3, 31, 10, 2, "k").box(4, 30, 8, 1, "o")
    p.oval(8, 17, 8, 8, "k").oval(8, 17, 7, 7, "u").oval(8.8, 17.8, 6, 6, "b").oval(7.2, 16.2, 5.6, 5.6, "u")
    p.art(3, 12, ["..ll.....", ".llll..l.", "lllg..ll.", ".lg....l.", "..l......", "..ll..l..", "...l.ll..", "......g..", "........."])
    p.dot(4, 12, "c").dot(5, 11, "w").dot(4, 13, "w")
    p.box(0, 16, 1, 3, "y").box(15, 16, 1, 3, "o").box(7, 8, 2, 1, "y").box(6, 25, 4, 1, "y")
    return p


def flame(p, x, y, w, h, step):
    """A flame that stands on y + h, four shapes in turn."""
    lean = (0, 1, 0, -1)[step % 4]
    for i in range(h):
        part = (i + 1) / h
        half = max(0.5, w / 2 * min(1, part * 1.25) * (1 if part < 0.85 else 0.85))
        cx = x + w / 2 + lean * (1 - part) * 1.6 + (0.5 if (i + step) % 3 == 0 and part < 0.7 else 0)
        for c, k in (("r", 1), ("o", 0.76), ("y", 0.48), ("w", 0.2)):
            if part < {"r": 0, "o": 0.22, "y": 0.45, "w": 0.7}[c]:
                continue
            for xx in range(round(cx - half * k), round(cx + half * k)):
                p.dot(xx, y + i, c)
    if step % 2:
        p.dot(round(x + w / 2 + lean * 2), y - 2, "o")
    return p


def forge(step):
    p = Pic(48, 34)
    # chimney and hood
    p.solid(17, 0, 14, 8, "t", "s", "d")
    for i in range(6):
        p.box(16 - i, 6 + i, 16 + 2 * i, 1, "k").box(17 - i, 6 + i, 14 + 2 * i, 1, "d" if i == 5 else "t").dot(17 - i, 6 + i, "s")
    # the body, of brick
    p.solid(9, 12, 30, 22, "n", "o", "p")
    for row, y in enumerate(range(14, 32, 4)):
        p.box(10, y + 3, 28, 1, "p")
        for x in range(12 + (row % 2) * 3, 38, 6):
            p.box(x, y, 1, 3, "p")
    # the mouth with the fire
    p.box(15, 18, 18, 14, "k").box(16, 16, 16, 2, "k").box(18, 15, 12, 1, "k").box(16, 18, 16, 12, "p").box(18, 17, 12, 1, "p")
    p.box(14, 17, 1, 14, "s").box(33, 17, 1, 14, "t").box(15, 15, 3, 1, "s").box(30, 15, 3, 1, "t").box(18, 14, 12, 1, "s")
    if step is None:  # the fire is out
        p.box(17, 28, 14, 2, "d").box(19, 27, 10, 1, "d").box(20, 28, 3, 1, "t").box(26, 28, 2, 1, "r").box(22, 29, 2, 1, "r")
    else:
        p.box(16, 27, 16, 3, "r").box(17, 28, 14, 2, "o").box(19, 29, 10, 1, "y")
        flame(p, 16, 18, 7, 11, step)
        flame(p, 25, 19, 7, 10, step + 2)
        flame(p, 19, 16, 10, 13, step + 1)
    p.box(13, 30, 22, 3, "k").box(14, 30, 20, 1, "s").box(14, 31, 20, 1, "d")
    # hammers and tongs at the left
    p.box(0, 10, 8, 2, "k").box(0, 9, 8, 1, "o").box(0, 10, 8, 1, "n")
    p.art(0, 12, ["..k...k.", ".ksk.ksk", ".ksk.ksk", "ksssksdk", "ksdskskk", ".kkk.kok", "..o...o.", "..o...o.", "..n...n.", "..n...n."])
    # the barrel of water at the right
    p.art(38, 18, [".kkkkkkk..", "kcucucuuk.", "kucuuuubk.", "knkkkkkpk.", "konnnnnpk.", "kssssssdk.", "konnnnnpk.", "konnnnnpk.", "konnnnnpk.", "konnnnnpk.",
                   "kssssssdk.", "konnnnnpk.", "konnnnnpk.", "konnnnnpk.", ".kkkkkkk.."])
    return p


def anvil():
    return Pic(16, 13).art(0, 0, [
        ".kkkkkkkkkkkkk..", "ksssssssssssssk.", "kwwwwwwwwwssssdk", ".kddsssssssddkk.", "..kkkddssdkkk...", "....kdssdk......", "...kdssssdk.....",
        "..kddddddddk....", ".kkkkkkkkkkkk...", ".kooonnnnnnpk...", ".konnnnnnnnpk...", ".knnnnnnnnppk...", ".kkkkkkkkkkkk..."])


def gear(p, cx, cy, r, turn, c, light, dark):
    """A toothed wheel with a hub. Two turns are enough for the eye."""
    import math
    for i in range(8):
        a = (i + turn / 2) * math.pi / 4
        x, y = cx + math.cos(a) * r, cy + math.sin(a) * r
        p.box(round(x - 1.5) - 1, round(y - 1.5) - 1, 5, 5, "k")
    p.oval(cx, cy, r + 0.6, r + 0.6, "k")
    for i in range(8):
        a = (i + turn / 2) * math.pi / 4
        x, y = cx + math.cos(a) * r, cy + math.sin(a) * r
        p.box(round(x - 1.5), round(y - 1.5), 3, 3, c)
    p.oval(cx, cy, r - 0.4, r - 0.4, dark).oval(cx - 0.4, cy - 0.4, r - 1, r - 1, c)
    p.oval(cx, cy, r * 0.62, r * 0.62, light).oval(cx + 0.3, cy + 0.3, r * 0.56, r * 0.56, dark)
    p.box(round(cx - 1.5), round(cy - 1.5), 3, 3, "k").dot(round(cx - 0.5), round(cy - 0.5), "w")
    for i in range(4):
        a = (i + turn / 2) * math.pi / 2
        for d in range(2, int(r * 0.62) + 1):
            p.dot(round(cx - 0.5 + math.cos(a) * d), round(cy - 0.5 + math.sin(a) * d), c)
    return p


def machine(step):
    p = Pic(48, 34)
    # pipes above
    p.box(4, 1, 3, 7, "k").box(5, 0, 1, 8, "s").box(41, 2, 3, 6, "k").box(42, 0, 1, 8, "s").box(4, 1, 20, 3, "k").box(5, 2, 18, 1, "s")
    p.solid(1, 7, 46, 25, "d", "s", "p").box(3, 9, 42, 21, "p").box(3, 9, 42, 1, "k").box(3, 9, 1, 21, "k")
    for x in (2, 45):
        for y in (8, 30):
            p.dot(x, y, "w")
    gear(p, 14, 19, 8, step, "o", "y", "n")
    gear(p, 27, 24, 4.6, 1 - step, "s", "w", "d")
    # a gauge
    p.oval(27, 14, 4.4, 4.4, "k").oval(27, 14, 3.4, 3.4, "w").box(27, 11 + step, 1, 3, "r").dot(25, 14, "t").dot(29, 14, "t").dot(27, 16, "k")
    # three levers in their slots
    for i, (c, d, up) in enumerate((("r", "p", 0), ("y", "o", 5), ("l", "g", 2))):
        x = 34 + i * 4
        p.box(x, 12, 3, 16, "k").box(x + 1, 13, 1, 14, "d").box(x + 1, 13 + up, 1, 8, "s")
        p.box(x, 11 + up, 3, 3, c).dot(x + 2, 13 + up, d).dot(x + 1, 13 + up, d)
    p.box(3, 32, 5, 2, "k").box(40, 32, 5, 2, "k").box(4, 32, 3, 1, "d").box(41, 32, 3, 1, "d")
    return p


def store_rack():
    p = Pic(48, 34)
    p.box(0, 1, 48, 33, "k").box(2, 3, 44, 29, "p")
    for x in (3, 18, 33):
        for y in (3, 13, 23):
            p.box(x, y, 12, 9, "k")
    for y in (12, 22, 32):
        p.box(1, y, 46, 1, "o").box(1, y + 1, 46, 1, "n")
    for x in (0, 15, 30, 45):
        p.box(x, 1, 3, 33, "k").box(x + 1, 2, 1, 31, "o")
    p.box(0, 0, 48, 3, "k").box(1, 1, 46, 1, "o").box(1, 2, 46, 1, "n")
    return p


def block(c, light, dark, band):
    """One block in the store: 12 wide, 8 high."""
    p = Pic(12, 8)
    p.solid(0, 0, 12, 8, c, light, dark)
    p.box(4, 1, 1, 6, band).box(7, 1, 1, 6, band)
    return p


def desk():
    """The long desk that stands before the three seats."""
    p, page = Pic(48, 22), ["wwwkfff", "wtwkftf", "wwwkfff", "wttkfft", "tttktt."]
    p.box(0, 4, 48, 18, "k").box(1, 5, 46, 7, "n").box(1, 5, 46, 1, "o").box(1, 11, 46, 1, "p")
    p.box(2, 13, 44, 8, "n").box(2, 13, 44, 1, "p")
    for x in (3, 18, 33):
        p.box(x, 14, 12, 6, "p").box(x + 1, 15, 10, 4, "n").box(x + 1, 15, 10, 1, "o").box(x + 5, 17, 2, 1, "y")
    for x in (5, 21, 37):
        p.box(x - 1, 5, 9, 5, "k").art(x, 5, page)
    # candle, ink and quill
    p.art(15, 0, [".y.", "yw.", ".w.", ".w.", ".f.", "kfk", "oyo"])
    p.art(30, 1, ["...w", "..ww", "..w.", ".ws.", "kskk", "kbbk", "kkkk"])
    return p


def seats():
    """What stands behind the long desk: three chairs with high backs, and a map on the wall."""
    p = Pic(48, 32)
    p.solid(9, 1, 30, 14, "f", "w", "o").box(10, 2, 28, 12, "f")
    p.art(11, 3, ["..ttt......ll...........", ".tttttt...llll....tt....", "..tttttt...lll...tttt...", "...ttttr.........ttttt..", "....tt..r...ll....ttt...",
                  ".........rr..l..........", "..uu.......rrr...uuuu...", ".uuuuu........r.uuuuuu..", "..uu...........ruuuuu..."])
    p.box(7, 1, 2, 14, "k").box(39, 1, 2, 14, "k").box(8, 0, 1, 16, "o").box(39, 0, 1, 16, "n").dot(8, 0, "y").dot(39, 0, "y")
    for x in (1, 17, 33):
        p.solid(x + 1, 14, 12, 18, "n", "o", "p").box(x + 3, 17, 8, 13, "r").box(x + 3, 17, 8, 1, "o").box(x + 10, 18, 1, 12, "p").dot(x + 2, 13, "y").dot(x + 11, 13, "y")
    return p


def bed(blanket, dark, light):
    p = Pic(16, 32)
    p.solid(0, 0, 16, 7, "n", "o", "p").dot(1, 0, "y").dot(14, 0, "y")
    p.box(0, 6, 16, 26, "k").box(1, 6, 14, 24, "w").box(14, 7, 1, 23, "s")
    p.box(2, 7, 12, 6, "w").box(2, 12, 12, 1, "s").box(3, 8, 10, 1, "f").dot(2, 7, "s").dot(13, 7, "s")
    p.box(1, 14, 14, 13, blanket).box(1, 14, 14, 2, light).box(13, 16, 2, 11, dark).box(1, 26, 14, 1, dark)
    for y in (18, 22):
        p.box(1, y, 12, 1, dark)
    p.solid(0, 27, 16, 5, "n", "o", "p")
    return p


def nightstand():
    p = Pic(16, 32)
    p.solid(2, 14, 12, 13, "n", "o", "p").box(4, 18, 8, 5, "p").box(5, 19, 6, 3, "n").dot(8, 20, "y").box(3, 27, 2, 2, "k").box(11, 27, 2, 2, "k")
    p.art(5, 4, ["..yy..", ".yyyy.", ".yyyy.", "yywwyy", "oyyyyo", "..kk..", "..tt..", "..tt..", ".kttk.", "..kk.."])
    return p


def belfry():
    p = Pic(48, 34)
    # a small roof on two posts
    for i in range(7):
        p.box(10 + 7 - i - 1, i, 16 + 2 * i, 1, "k")
        if i:
            p.box(10 + 7 - i, i, 14 + 2 * i, 1, "r" if i % 3 else "p").dot(10 + 7 - i, i, "o")
    p.box(9, 7, 30, 2, "k").box(10, 7, 28, 1, "n")
    for x in (11, 34):
        p.box(x, 9, 4, 24, "k").box(x + 1, 9, 2, 23, "n").box(x + 1, 9, 1, 23, "o")
    p.box(9, 31, 8, 3, "k").box(32, 31, 8, 3, "k").box(10, 32, 6, 1, "t").box(33, 32, 6, 1, "t").box(15, 9, 19, 3, "k").box(15, 10, 19, 1, "o")
    p.art(17, 12, ["......kkkk......", ".....kyyok......", "...kkkyyokkk....", "..kyywyyyoonk...", "..kywwyyyoonk...", ".kyywyyyyooonk..", ".kyywyyyyooonk..", ".kyywyyyyooonk..",
                   "kyyywyyyyoooonk.", "kooooooooonnnnk.", "kyyyyyyyyooooonk", "kkkkkknnkkkkkkk.", "......knk.......", "......kok.......", ".......f........", ".......f........", ".......w........", "......ff........"])
    # the notice board
    p.box(0, 10, 9, 13, "k").box(1, 11, 7, 11, "n").box(1, 11, 7, 1, "o").art(2, 13, ["ww.fff", "wt.ftf", "ww.fff", "......", "fff.w.", "ftf.w.", "fff..."]).box(1, 23, 2, 9, "k").box(6, 23, 2, 9, "k")
    p.dot(2, 12, "r").dot(6, 12, "r").dot(3, 16, "r")
    # a horn on its stand
    p.art(39, 12, [".......kk", ".....kkyk", "...kkyyok", "kkkyyoook", "kyyoooonk", "kkkooonnk", "...kkoonk", ".....kknk", ".......kk", "...kk....", "...kok...", "...kok...", "...kok...",
                   "...kok...", "...kok...", "...kok...", "..kkokk..", ".koooonk.", ".kkkkkkk."])
    return p


def lamp(step):
    """A tall candlestick with three flames."""
    p = Pic(16, 32)
    p.art(1, 6, ["..f....f....f.", "..w....w....w.", "..f....f....f.", ".kkk..kkk..kkk", ".kyk..kyk..kyk", "..kok.kok.kok.", "...koookoook..", "....kkyyokk...", ".....kyok.....", ".....kyok....."])
    p.box(6, 16, 4, 12, "k").box(7, 16, 1, 12, "y").box(8, 16, 1, 12, "o").box(6, 21, 4, 1, "o")
    p.box(3, 28, 10, 3, "k").box(4, 28, 8, 1, "y").box(4, 29, 8, 1, "o").dot(3, 28, ".")
    for i, x in enumerate((3, 8, 13) if step is not None else ()):
        up = (step + i) % 2
        p.box(x - (0 if i else 0), 3 - up, 1, 3 + up, "y").dot(x, 5, "w").dot(x, 2 - up, "o").dot(x + (1 if up else -1), 4, "o")
    return p


def garden(kind, step):
    """Three by three tiles of green in every hall: a bed of flowers, a pond or a fountain, by the hall's size."""
    p, rng = Pic(48, 48), random.Random(kind)
    p.box(1, 0, 46, 48, "k").box(0, 1, 48, 46, "k").box(1, 1, 46, 46, "t").box(1, 1, 46, 1, "s").box(1, 1, 1, 46, "s").box(3, 3, 42, 42, "k").box(4, 4, 40, 40, "g")
    for _ in range(46):
        x, y = rng.randint(4, 42), rng.randint(4, 42)
        p.dot(x, y, "l").dot(x + 1, y - 1, "l")
    for _ in range(12):
        x, y = rng.choice((rng.randint(5, 10), rng.randint(37, 41))), rng.randint(6, 41)
        c = rng.choice("rywf")
        p.dot(x, y, c).dot(x + 1, y, c).dot(x, y + 1, "g").dot(x, y - 1, c)
    if kind == 1:
        p.put(tree(), 8, 2)
        for x, c in ((8, "r"), (14, "y"), (30, "w"), (36, "r")):
            for y in (34, 39):
                p.box(x, y, 3, 3, c).dot(x + 1, y + 1, "y" if c != "y" else "o").dot(x + 1, y + 3, "l")
        return p
    if kind == 2:
        p.oval(24, 25, 17, 15, "k").oval(24, 25, 16, 14, "s").oval(24, 25.6, 14, 12, "k").oval(24, 26, 13.4, 11.4, "u").oval(25, 27.5, 11, 9, "b").oval(23, 25, 10.6, 8.6, "u")
        for x, y in ((16, 24), (28, 29), (30, 20)):
            p.oval(x, y, 3, 2, "g").oval(x - 0.5, y - 0.5, 2, 1.4, "l").dot(x, y - 2, "f").dot(x - 1, y - 2, "w")
        for i, (x, y) in enumerate(((19, 30), (25, 21), (22, 27), (31, 25))):
            p.box(x + (step + i) % 2, y, 3, 1, "c")
        return p
    # the fountain: a wide basin, a column with a bowl, and falling water
    p.oval(24, 30, 20, 13, "k").oval(24, 29.6, 19, 12, "s").oval(24, 30.6, 19, 11, "t").oval(24, 28.6, 17, 10, "k").oval(24, 29, 16, 9, "u").oval(25, 30.4, 13, 7, "b").oval(23.4, 28.4, 12.6, 6.6, "u")
    for i, (x, y, w) in enumerate(((12, 27, 4), (32, 26, 4), (15, 33, 5), (28, 34, 5), (10, 30, 3), (35, 30, 3))):
        p.box(x + (step + i) % 2, y, w, 1, "c")
    p.box(21, 14, 6, 17, "k").box(22, 14, 4, 16, "s").box(22, 14, 1, 16, "w").box(25, 14, 1, 16, "t")
    p.oval(24, 14, 10, 4.6, "k").oval(24, 13.6, 9, 3.6, "s").oval(24, 13, 8, 2.6, "u").box(18, 12, 12, 1, "c")
    p.box(23, 4, 2, 8, "c").box(23, 3 + step, 2, 3, "w").dot(22, 5 + step, "c").dot(25, 6 - step, "c")
    for i in range(12):
        c = "wc"[(i + step) % 2]
        p.dot(15 - (1 if i > 6 else 0), 15 + i, c).dot(32 + (1 if i > 6 else 0), 15 + i, c).dot(18, 17 + i, "c" if (i + step) % 2 else "u").dot(29, 17 + i, "c" if (i + step) % 2 else "u")
    for x in (13, 17, 28, 32):
        p.box(x + (step + x) % 2, 28, 3, 1, "w")
    return p


def tree():
    p = Pic(32, 32)
    p.box(14, 20, 5, 11, "k").box(15, 20, 3, 10, "n").box(15, 20, 1, 10, "o")
    blobs = ((16, 12, 9), (9, 15, 6), (23, 15, 6), (16, 7, 6))
    for x, y, r in blobs:
        p.oval(x, y, r + 1, r + 1, "k")
    for x, y, r in blobs:
        p.oval(x, y, r, r, "g")
    for x, y, r in blobs:
        p.oval(x - r * 0.3, y - r * 0.35, r * 0.55, r * 0.5, "l")
    for x, y in ((8, 17), (13, 10), (20, 13), (25, 16), (17, 5), (15, 17), (22, 9)):
        p.box(x, y, 2, 2, "r").dot(x, y, "o")
    return p


def runner(c, dark, part):
    """The strip of carpet that leads from a hall's door to its mine."""
    p = Pic(16, 16)
    p.box(0, 1, 16, 14, "k").box(0, 2, 16, 12, c).box(0, 3, 16, 1, "f").box(0, 12, 16, 1, "f").box(0, 13, 16, 1, dark)
    p.art(5, 5, ["..k..", ".kfk.", "kfffk", ".kfk.", "..k.."])
    if part == "end":
        p.im.paste((0, 0, 0, 0), (0, 0, 4, 16))
        for y in range(2, 14, 2):
            p.dot(3, y, "f").dot(2, y, "t")
        p.box(4, 1, 1, 14, "k")
    return p


THEME_DYES = [("t", "d"), ("u", "b"), ("o", "n"), ("b", "k"), ("g", "k"), ("r", "p"), ("p", "k")]


def furniture(add):
    add("bookcase", bookcase())
    add("globe_stand", globe())
    add("forge", forge(0), forge(1), forge(None))
    add("anvil_big", anvil())
    add("machine", machine(0), machine(1))
    add("store_rack", store_rack())
    for i, colours in enumerate((("o", "f", "n", "p"), ("s", "w", "d", "t"), ("n", "o", "p", "y"), ("c", "w", "u", "b"), ("y", "w", "o", "n"))):
        add(f"block{i}", block(*colours))
    add("desk_long", desk())
    add("seats", seats())
    add("bed_blue", bed("u", "b", "c"))
    add("bed_green", bed("l", "g", "y"))
    add("nightstand", nightstand())
    add("belfry", belfry())
    add("lamp", lamp(0), lamp(1), lamp(None))
    for kind in (1, 2, 3):
        add(f"garden{kind}", *([garden(kind, 0)] if kind == 1 else [garden(kind, 0), garden(kind, 1)]))
    for i, (c, dark) in enumerate(THEME_DYES):
        add(f"runner{i}", runner(c, dark, "mid"))
        add(f"runner{i}_end", runner(c, dark, "end"))
