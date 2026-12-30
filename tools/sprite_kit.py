"""Helpers for the sprite builder: the DB16 palette, tiles from DawnLike, own pixel maps and colour changes."""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DL = ROOT / "tools" / "dawnlike"

# DawnBringer 16 palette (key: RGBA)
DB16 = {
    ".": (0, 0, 0, 0),
    "k": (0x14, 0x0c, 0x1c, 255),  # black/outline
    "p": (0x44, 0x24, 0x34, 255),  # dark plum
    "b": (0x30, 0x34, 0x6d, 255),  # dark blue
    "d": (0x4e, 0x4a, 0x4e, 255),  # dark grey
    "n": (0x85, 0x4c, 0x30, 255),  # brown
    "g": (0x34, 0x65, 0x24, 255),  # dark green
    "r": (0xd0, 0x46, 0x48, 255),  # red
    "t": (0x75, 0x71, 0x61, 255),  # warm grey / stone
    "u": (0x59, 0x7d, 0xce, 255),  # sky blue
    "o": (0xd2, 0x7d, 0x2c, 255),  # orange
    "s": (0x85, 0x95, 0xa1, 255),  # light steel grey
    "l": (0x6d, 0xaa, 0x2c, 255),  # light green
    "f": (0xd2, 0xaa, 0x99, 255),  # peach / parchment
    "c": (0x6d, 0xc2, 0xca, 255),  # cyan
    "y": (0xda, 0xd4, 0x5e, 255),  # yellow
    "w": (0xde, 0xee, 0xd6, 255),  # ivory white
}

_CACHE = {}


def load_sheet(rel):
    if rel not in _CACHE:
        _CACHE[rel] = Image.open(DL / rel).convert("RGBA")
    return _CACHE[rel]


def grab(rel, col, row):
    im = load_sheet(rel)
    return im.crop((col * 16, row * 16, col * 16 + 16, row * 16 + 16)).copy()


def grid(rows):
    assert len(rows) == 16 and all(len(r) == 16 for r in rows), f"bad grid {len(rows)}"
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    px = im.load()
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            px[x, y] = DB16[ch]
    return im


def darken(im, factor=0.45, base=(0x14, 0x0c, 0x1c)):
    out = im.copy()
    px = out.load()
    for y in range(16):
        for x in range(16):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            nr = int(base[0] + (r - base[0]) * factor)
            ng = int(base[1] + (g - base[1]) * factor)
            nb = int(base[2] + (b - base[2]) * factor)
            px[x, y] = (max(0, min(255, nr)), max(0, min(255, ng)), max(0, min(255, nb)), a)
    return out


def recolor_dwarf(im, primary, highlight, dark, step=0):
    """Fit a cap and tunic to Player (0, 11). The second frame sits one pixel lower."""
    # The source colours differ slightly from DB16. A dot keeps the original pixel.
    cloth = {"k": DB16["k"], "c": primary, "h": highlight, "d": dark}
    out = im.copy()
    px = out.load()
    for y, row in enumerate((
        ".....kkkkk......",
        "....khhccck.....",
        "...khcccccdk....",
        "...kcccccccdk...",
        "..........d.....",
        "..........cd....",
        "..........d.....",
        ".........cd.....",
        "...........hc...",
        "..........hccd..",
        "......c.c.cc.d..",
        "....chcccd...d..",
        "....ddddd..d....",
    )):
        for x, ink in enumerate(row):
            if ink != ".":
                px[x, y + step] = cloth[ink]
    return out


def make_apprentice(im):
    """Smaller 12x12 apprentice dwarf centred on bottom of 16x16 cell."""
    small = im.resize((12, 12), Image.NEAREST)
    out = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    out.alpha_composite(small, (2, 4))
    return out


def make_tucked(im, blanket, dark, light):
    """A dwarf in bed: his head on the pillow, the rest under a blanket."""
    out = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    out.alpha_composite(im.crop((0, 0, 16, 9)), (0, 0))
    px, line = out.load(), DB16["k"]
    for y in range(8, 16):
        for x in range(2, 14):
            edge = x in (2, 13) or y == 15
            px[x, y] = line if edge else DB16["w"] if y == 8 else light if x == 3 or y == 9 else dark if x == 12 or y == 14 else blanket
    return out


def tint_water(im):
    out = im.copy()
    px = out.load()
    for y in range(16):
        for x in range(16):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            if (r, g, b) == (0x6d, 0xc2, 0xca):
                px[x, y] = (0x30, 0x52, 0x8f, a)
            elif (r, g, b) == (0xde, 0xee, 0xd6):
                px[x, y] = (0x6d, 0xc2, 0xca, a)
    return out
