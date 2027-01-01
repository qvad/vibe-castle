"""Castle walls below the ground, seen from above and a little from the south.

A wall that looks into the room below it shows its cap and its face. A wall with its back to us shows only the cap.
A sprite is named after its arms: n, s and e, w for walls that show only the cap, E, W for walls that also show the face.
"""
from pixels import Pic

ARMS = ["EW", "ew", "ns", "sE", "sW", "ne", "nw", "sEW", "new", "W", "E", "sw", "se", "nsW", "nsw", "nsE", "nse", "n", "s", "w", "e", "nsEw", "nseW", "nsew", "sEw", "seW"]
# the coloured line in the cap: light and dark. The seven last ones are the colours of the project halls.
DYES = {
    "great": ("y", "o"), "dorm": ("u", "b"), "infirm": ("r", "p"), "corridor": ("d", "k"),
    "0": ("o", "n"), "1": ("c", "u"), "2": ("f", "n"), "3": ("u", "b"), "4": ("l", "g"), "5": ("r", "p"), "6": ("t", "d"),
}
LO, HI = 3, 12  # the cap of a wall that runs up and down
COURSE = [      # one row of stones, five pixels high and sixteen wide, light from the upper left
    "pttttttpttttttdt",
    "pttddddpttdddddd",
    "ptdddddptddddddd",
    "pddddddpdddddddd",
    "ppppppppppppppkp",
]


def _stones(pic, x0, x1, y0, y1, top=6):
    """Dressed stone from x0 to x1. The joints of every second course are shifted by half a stone."""
    for y in range(y0, y1 + 1):
        course, row = divmod(y - top, 5)
        for x in range(x0, x1 + 1):
            pic.dot(x, y, COURSE[row][(x + 4 * (course % 2)) % 16])


def wall(arms, dye):
    n, s = "n" in arms, "s" in arms
    east, west = "e" in arms.lower(), "w" in arms.lower()
    he, hw = 0 if "E" in arms else 5, 0 if "W" in arms else 5  # first row of a cap that runs to the right, and to the left
    h0 = min(he, hw)
    pic, cap = Pic(16, 16), set()
    if n:
        cap |= {(x, y) for x in range(LO, HI + 1) for y in range(0, (h0 + 6) if (east or west or s) else 9)}
    if s:
        cap |= {(x, y) for x in range(LO, HI + 1) for y in range(h0 if (east or west or n) else 1, 16)}
    if n and s:
        cap |= {(x, y) for x in range(LO, HI + 1) for y in range(16)}
    if east:
        cap |= {(x, y) for x in range(LO, 16) for y in range(he, he + 6)}
    if west:
        cap |= {(x, y) for x in range(0, HI + 1) for y in range(hw, hw + 6)}

    if "W" in arms:
        _stones(pic, 0, HI if not (east or s) else 15 if "E" in arms else HI, 6, 15)
    if "E" in arms:
        _stones(pic, LO if not (west or s) else 0 if "W" in arms else LO, 15, 6, 15)
    if arms in ("E", "W"):  # the end of the wall beside an opening
        edge = HI if arms == "W" else LO
        pic.box(edge, 6, 1, 10, "k")
    if arms == "n":
        _stones(pic, LO, HI, 9, 15, top=8)
        pic.box(LO, 9, 1, 7, "k").box(HI, 9, 1, 7, "k").box(LO, 15, 10, 1, "k")

    def inside(x, y):
        if (x, y) in cap:
            return True
        return (y < 0 and n and LO <= x <= HI) or (y > 15 and s and LO <= x <= HI) or \
               (x > 15 and east and he <= y < he + 6) or (x < 0 and west and hw <= y < hw + 6)

    def edge(x, y):
        return not all(inside(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))

    for x, y in cap:
        if edge(x, y):
            c = "k"
        elif not inside(x - 2, y) or not inside(x, y - 2) or not inside(x - 1, y - 1):
            c = "s"
        elif not inside(x + 2, y) or not inside(x, y + 2) or not inside(x + 1, y + 1):
            c = "d"
        else:
            c = "t"
        pic.dot(x, y, c)

    light, dark = dye
    mid = h0 + 2
    if n:
        pic.box(7, 0, 1, mid + (2 if (east or west or s) else 4), light).box(8, 0, 1, mid + (2 if (east or west or s) else 4), dark)
    if s:
        top = mid if (east or west or n) else 4
        pic.box(7, top, 1, 16 - top, light).box(8, top, 1, 16 - top, dark)
    if east:
        x0 = 7 if (west or n or s) else 6
        pic.box(x0, he + 2, 16 - x0, 1, light).box(x0, he + 3, 16 - x0, 1, dark)
    if west:
        x1 = 8 if (east or n or s) else 9
        pic.box(0, hw + 2, x1 + 1, 1, light).box(0, hw + 3, x1 + 1, 1, dark)
    return pic


def apron():
    """The lower part of a wall's face. It stands over the upper half of the floor below the wall."""
    pic = Pic(16, 10)
    for y in range(0, 7):
        course, row = divmod(y + 10, 5)
        for x in range(16):
            pic.dot(x, y, COURSE[row][(x + 4 * (course % 2)) % 16])
    pic.box(0, 6, 16, 1, "d").box(0, 7, 16, 1, "k")
    for x in range(16):  # its shadow on the floor
        pic.px[x, 8] = (0x14, 0x0C, 0x1C, 150)
        pic.px[x, 9] = (0x14, 0x0C, 0x1C, 80)
    return pic


def flagstone(base):
    """A large stone tile for the floor of the Great Hall."""
    pic = Pic(16, 16)
    for y in range(16):
        for x in range(16):
            f = 0.72 if x == 15 or y == 15 else 1.14 if x == 0 or y == 0 else 0.93 if (x * 7 + y * 5) % 23 == 0 else 1.0
            pic.px[x, y] = tuple(min(255, round(c * f)) for c in base) + (255,)
    return pic


def planks(base, joint, light, shift):
    """Floor boards from left to right, four pixels wide."""
    pic = Pic(16, 16)
    for y in range(16):
        board, row = divmod(y, 4)
        end = (board * 7 + shift) % 16
        for x in range(16):
            pic.px[x, y] = (joint if row == 3 or x == end else light if row == 0 else base) + (255,)
    return pic


def doorstep():
    """The floor of a doorway in a side wall: boards between two iron strips."""
    pic = Pic(16, 16).box(0, 0, 16, 16, "n")
    for x in range(2, 14, 4):
        pic.box(x, 0, 1, 16, "o").box(x + 3, 0, 1, 16, "p")
    pic.box(0, 0, 1, 16, "k").box(1, 0, 1, 16, "t").box(14, 0, 1, 16, "d").box(15, 0, 1, 16, "k")
    return pic


def walls(add):
    add("floor_great", flagstone((0x47, 0x43, 0x4C)), flagstone((0x38, 0x33, 0x3F)))
    add("floor_dorm", planks((0x2A, 0x2B, 0x4A), (0x18, 0x14, 0x26), (0x34, 0x36, 0x5C), 3), planks((0x2A, 0x2B, 0x4A), (0x18, 0x14, 0x26), (0x34, 0x36, 0x5C), 11))
    oak = (0x45, 0x30, 0x26), (0x1E, 0x15, 0x18), (0x56, 0x3D, 0x2E)
    add("floor_lodge", planks(*oak, 5), planks(*oak, 13))
    add("door_side", doorstep())
    for name, dye in DYES.items():
        for arms in ARMS:
            add(f"wall_{name}_{arms}", wall(arms, dye))
    add("wall_apron", apron())
