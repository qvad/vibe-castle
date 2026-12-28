"""What stands and lies in the mines. The rock itself, with its ore, is painted by web/rock.js."""
from pixels import Pic
from sprite_kit import DB16


def cart():
    return Pic(16, 16).art(0, 0, ["................", "....ky.kyk......", "...kyokyook.....", "..kyyoyyoyok....", ".kkkkkkkkkkkkkk.", ".kssssssssssddk.", ".ksddddddddddpk.", ".ksddddddddddpk.", "..ksddddddddpk..", "..ksddddddddpk..",
                                   "..kkkkkkkkkkkk..", "..kskk.kk.kksk..", ".kswsk....kswsk.", "..ksk......ksk..", "...k........k...", "................"])


def rail():
    p = Pic(16, 16)
    for x in (1, 6, 11):
        p.box(x, 3, 3, 11, "k").box(x, 4, 2, 9, "n").box(x, 4, 1, 9, "o")
    for y in (5, 10):
        p.box(0, y, 16, 1, "s").box(0, y + 1, 16, 1, "k")
    return p


def _shade(c, f):
    """A colour on its way into the dark."""
    return tuple(round(n + (v - n) * f) for v, n in zip(DB16[c][:3], (9, 7, 13))) + (255,)


STEPS, STEP = 12, 8   # so many steps, each so many pixels high in the picture


def stairs():
    """The way down from a hall into its mine, three tiles wide and six high. Seen from below: every step shows its top and its front."""
    p = Pic(48, STEPS * STEP)
    for n in range(STEPS):
        y, light = n * STEP, 1 - 0.62 * n / (STEPS - 1)
        for x in range(4, 44):
            edge = 0.72 if x < 8 else 0.86 if x < 11 or x > 40 else 1   # the shadow of the rail
            for dy in range(STEP):
                c = "s" if dy == 0 else "t" if dy < 4 else "d" if dy < 7 else "k"
                worn = 0.86 if dy in (1, 2, 3) and (x * 7 + n * 13 + dy * 5) % 17 == 0 else 1
                p.px[x, y + dy] = _shade(c, light * edge * worn * (0.8 if dy in (4, 5, 6) else 1))
    for x in (0, 43):     # a stone rail on both sides
        for y in range(p.h):
            light = 1 - 0.45 * y / p.h
            for dx, c in enumerate("ktstk" if x == 0 else "ktsdk"):
                p.px[x + dx, y] = _shade(c, light) if c != "k" else DB16["k"]
    return p


def mouth():
    """The timber frame where the stairs leave the hall. Its beam joins the wall on both sides and carries a hammer and a pick."""
    p = Pic(54, 46)
    for x in (2, 46):
        p.solid(x, 7, 6, 39, "n", "o", "p").box(x + 1, 21, 4, 1, "p").box(x + 1, 34, 4, 1, "p")
    p.solid(0, 3, 54, 8, "n", "o", "p")
    for x in (9, 16, 37, 44):
        p.box(x, 5, 1, 4, "p")
    for x in (4, 49):
        p.dot(x, 6, "k").dot(x, 8, "k")
    return p.art(18, 0, [
        "...kkkkkkkkkkkk...",
        "..kyyyyyyyyyyyyk..",
        ".kykkkkkkkkkkkkyk.",
        "kykkkssskkwwwkkkyk",
        "kykkswsskkkkswkkyk",
        "kykksssskkkokswkyk",
        "kykkksskokokkswkyk",
        "kykkkkkkoonkkskkyk",
        "kykkkkkoonokkkkkyk",
        "kykkkkoonkkookkkyk",
        "kykkkoonkkkkookkyk",
        ".kykkokkkkkkkokyk.",
        "..kyyyyyyyyyyyyk..",
        "...kkkkkkkkkkkk...",
    ])


def stair_lamp(step):
    """A lantern on the post at the head of the stairs, 0 and 1 flicker, None is out."""
    glass, core = ("y", "w") if step == 0 else ("o", "y") if step == 1 else ("d", "p")
    p = Pic(16, 24)
    p.solid(4, 13, 8, 11, "t", "s", "d").solid(3, 11, 10, 4, "t", "s", "d")
    p.art(4, 0, ["...kk...", "..kook..", ".kyoonk.", "kkkkkkkk", ".k....k.", ".k....k.", ".k....k.", ".k....k.", ".k....k.", "kkkkkkkk", "kyooonnk", "kkkkkkkk"])
    p.box(6, 4, 4, 5, glass).box(7, 5, 2, 3, core)
    return p


def ladder():
    """The way from one gallery up to the next."""
    p = Pic(16, 16)
    for y in (2, 7, 12):
        p.box(3, y, 10, 3, "k").box(3, y, 10, 1, "o").box(3, y + 1, 10, 1, "n")
    for x in (1, 11):
        p.box(x, 0, 4, 16, "k").box(x + 1, 0, 1, 16, "o").box(x + 2, 0, 1, 16, "n")
    return p


# What scrolls over the screen: where words begin and how long they are
LINES = [[(0, 2), (4, 7), (12, 5)], [(2, 5), (8, 9)], [(2, 9), (12, 3)], [(0, 2), (4, 4), (9, 8)], [(2, 12)], [(2, 4), (7, 6), (14, 3)]]


def terminal(state, step=0):
    """A terminal on its desk, two tiles wide and high."""
    p = Pic(32, 32)
    # the desk and what stands under it
    p.solid(3, 25, 7, 7, "n", "o", "p").solid(22, 25, 7, 7, "n", "o", "p").box(10, 26, 12, 5, "k")
    p.solid(1, 21, 30, 6, "n", "o", "p")
    p.box(7, 22, 17, 3, "k")
    for x in range(8, 23, 2):
        p.dot(x, 22, "s").dot(x + (x // 2) % 2, 24, "s")
    p.box(26, 22, 2, 2, "f")
    # the case
    p.solid(2, 0, 28, 21, "d", "s", "k").box(3, 1, 26, 1, "s").box(28, 2, 1, 18, "p").box(4, 19, 24, 1, "p")
    p.box(5, 2, 22, 16, "k")
    ink = {"off": "k", "run": "k", "ok": "g", "fail": "R"}[state]
    p.box(6, 3, 20, 14, ink)
    if state == "off":
        p.box(8, 5, 2, 1, "d").box(9, 6, 2, 1, "d").box(8, 7, 2, 1, "d")
        for n in range(5):
            p.dot(20 + n, 7 - n, "p").dot(18 + n, 11 - n, "p")
    elif state == "run":
        for row in range(4):
            line, y = LINES[(row + step) % len(LINES)], 4 + row * 3
            for n, (x, w) in enumerate(line):
                p.box(7 + x, y, w, 2, "l" if row == 3 or n == 0 else "g")
        last = LINES[(3 + step) % len(LINES)][-1]
        p.box(min(24, 8 + sum(last)), 13, 2, 2, "w")
    else:
        tick = [(9 + n, 9 + n) for n in range(3)] + [(12 + n, 12 - n) for n in range(9)]
        cross = [(12 + n, 5 + n) for n in range(9)] + [(20 - n, 5 + n) for n in range(9)]
        for x, y in tick if state == "ok" else cross:
            p.box(x - 1, y - 2, 4, 5, "k")
        for x, y in tick if state == "ok" else cross:
            p.box(x, y - 1, 2, 3, "w")
    p.box(25, 19, 2, 1, {"off": "k", "run": "l", "ok": "l", "fail": "r"}[state])
    return p


def lantern(step):
    """A lantern on a post, 0 and 1 flicker, None is out."""
    glass, core = ("y", "w") if step == 0 else ("o", "y") if step == 1 else ("d", "p")
    p = Pic(16, 16).art(0, 0, [
        "................", ".....kkkkkkk....", "....knooooonk...", "....knkkkkksk...", "....knk...ksk...", "....knk..kkkkk..", "....knk..ksssk..", "....knk..k...k..",
        "....knk..k...k..", "....knk..k...k..", "....knk..kdddk..", "....knk..kkkkk..", "....knk.........", "...kknkk........", "..kttnttk.......", "..kkkkkkk.......",
    ])
    p.box(10, 7, 3, 3, glass).box(11, 7, 1, 2, core)
    return p


def heap():
    """Broken rock with a glint of ore in it."""
    return Pic(16, 16).art(0, 0, [
        "................", "................", "................", "................", "................", ".......kkk......", ".....kkfttk.....", "....kfttddkkk...",
        "...ktttddkfttk..", "..kkkddkktttdk..", ".kfttkkkfttyddk.", ".kttddkfttddkkk.", "kkddddktyddkfttk", "kttkkkkkddkkttdk", "kddkfttkkkkkdddk", ".kkkkkkk..kkkkk.",
    ])


FALLEN = [   # stones that fall when a command fails, each lies on the lower edge of its picture
    ["......kkkk......", "....kkfttkk.....", "...kfftttttk....", "...kfttttddk....", "..kfttttdddk....", "..kttttddddk....", "..kkttddddkk....", "...kkkkkkkk....."],
    [".....kkkk.......", "....kfttkk......", "...kftttddk.....", "...ktttdddk.....", "...kktddddk.....", "....kkkkkk......"],
    ["......kkk.......", ".....kftdk......", ".....ktddk......", "......kkk......."],
    [".......kkk......", ".....kkfttk.....", "....kfttytdk....", "....kttdddkk....", ".....kkkkkk....."],
]


def fallen(rows):
    return Pic(16, 16).art(0, 16 - len(rows), rows)


def mine(add):
    add("cart", cart())
    add("rail", rail())
    add("stairs", stairs())
    add("mine_mouth", mouth())
    add("stair_lamp", stair_lamp(0), stair_lamp(1), stair_lamp(None))
    add("ladder", ladder())
    add("terminal_off", terminal("off"))
    add("terminal_run", *(terminal("run", n) for n in range(len(LINES))))
    add("terminal_ok", terminal("ok"))
    add("terminal_fail", terminal("fail"))
    add("mine_lantern", lantern(0), lantern(1), lantern(None))
    add("mine_heap", heap())
    add("fallen_stone", *map(fallen, FALLEN))
