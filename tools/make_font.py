#!/usr/bin/env python3
"""Build the two pixel fonts from Unscii, which is in the public domain (tools/unscii/SOURCE.md).

web/tiles.js   all 256 CP437 glyphs as 8x8 bitmaps, for the map
web/fort.ttf   8x16 text font with Latin, Greek, Cyrillic and box drawing, for the panels
"""
import base64
from pathlib import Path
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
LOW = "\0☺☻♥♦♣♠•◘○◙♂♀♪♫☼►◄↕‼¶§▬↨↑↓→←∟↔▲▼"
CP437 = [LOW[i] if i < 32 else "⌂" if i == 127 else bytes([i]).decode("cp437") for i in range(256)]


def hexfont(name, size):
    """{character: rows} of a .hex file, without the glyphs that are not 8 pixels wide."""
    lines = (line.split(":") for line in (HERE / "unscii" / name).read_text().split())
    return {chr(int(code, 16)): bytes.fromhex(rows) for code, rows in lines if len(rows) == 2 * size}


def draw(top, *rows, size=16):
    """Glyph rows from text, the first at line `top`."""
    return bytes(top) + bytes(int(r.replace(".", "0").replace("#", "1"), 2) for r in rows) + bytes(size - top - len(rows))


def over(glyph, top, *rows):
    """The glyph with more rows drawn on it: an accent or an upturn."""
    return bytes(a | b for a, b in zip(glyph, draw(top, *rows)))


def mirror(glyph, width):
    return bytes(int(f"{row >> (8 - width):0{width}b}"[::-1], 2) << (8 - width) for row in glyph)


# What Unscii lacks is drawn here.
small = hexfont("unscii-8.hex", 8)
small["⌐"], small["∙"] = mirror(small["¬"], 7), small["·"]
small["⌂"] = draw(0, "...##...", "..####..", ".##..##.", "##....##", "##....##", "########", size=8)
small["☼"] = draw(0, "...##...", ".#.##.#.", "..####..", "###..###", "###..###", "..####..", ".#.##.#.", "...##...", size=8)

text = hexfont("unscii-16.hex", 16)
ACUTE, STEMS, PAIR = ("....##..", "...##..."), ".##..##.", "##.##..."
text |= {
    "⌐": mirror(text["¬"], 7), "∙": text["·"],
    "⌂": draw(4, "...##...", "..####..", ".##..##.", "##....##", "##....##", "##....##", "########"),
    "☼": draw(3, "...##...", ".#.##.#.", "..####..", ".##..##.", "###..###", ".##..##.", "..####..", ".#.##.#.", "...##..."),
    "№": draw(2, "#..#....", "#..#....", "##.#....", "##.#..#.", "#.##.#.#", "#.##.#.#", "#..#..#.", "#..#....", "#..#.###", "#..#....", "#..#...."),
    "∈": draw(5, "..####..", ".##.....", "##......", "######..", "##......", ".##.....", "..####.."),
    "Є": mirror(text["Э"], 7), "є": mirror(text["э"], 7),
    "Ґ": over(text["Г"], 1, ".....##."), "ґ": over(text["г"], 5, ".....##."),
    "Ў": over(text["У"], 0, "##...##.", ".#####.."), "ў": over(text["у"], 3, ".##..##.", "..####.."),
    "Ѓ": over(text["Г"], 0, *ACUTE), "ѓ": over(text["г"], 3, *ACUTE),
    "Ќ": over(text["К"], 0, *ACUTE), "ќ": over(text["к"], 3, *ACUTE),
    "Џ": draw(2, *[STEMS] * 10, ".######.", "...##...", "...##..."), "џ": draw(6, *[STEMS] * 6, ".######.", "...##...", "...##..."),
    "Ћ": draw(2, "######..", *["..##...."] * 4, "..####..", *["..##.##."] * 5),
    "Ђ": draw(2, "######..", *["..##...."] * 4, "..####..", *["..##.##."] * 5, ".....##.", "...###.."),
    "ћ": draw(2, ".##.....", "#####...", ".##.....", ".##.....", ".#####..", *[STEMS] * 6),
    "ђ": draw(2, ".##.....", "#####...", ".##.....", ".##.....", ".#####..", *[STEMS] * 6, ".....##.", "...###.."),
    "Њ": draw(2, *[PAIR] * 5, "######..", *["##.##.#."] * 4, "##.###.."), "њ": draw(6, *[PAIR] * 3, "######..", *["##.##.#."] * 2, "##.###.."),
    "љ": draw(6, "..####..", ".##.##..", ".##.##..", ".##.###.", ".##.##.#", ".##.##.#", "##..###."),
}
for alias, real in {"―": "─", "−": "–", "‒": "–", "‐": "-", "‑": "-", "‹": "<", "›": ">", "Ω": "Ω", "Å": "Å", "∎": "■"}.items():
    text.setdefault(alias, text[real])
text |= {"‘": text["'"], "’": text["'"], "“": text['"'], "”": text['"']}   # Unscii draws them as high as accents
for space in "\xa0\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f":
    text[space] = bytes(16)

missing = [c for c in CP437[1:] if c not in small and c != "\xa0"]
data = b"".join(small.get(c, bytes(8)) for c in CP437)
(WEB / "tiles.js").write_text(
    "// 256 CP437 glyphs, 8 bytes each, one bit per pixel, most significant bit on the left.\n"
    "// Built by tools/make_font.py from Unscii, which is in the public domain.\n"
    f'export const CP437 = Uint8Array.from(atob("{base64.b64encode(data).decode()}"), c => c.charCodeAt(0));\n')

PX, names, cmap, glyf, adv = 64, [".notdef"], {}, {".notdef": TTGlyphPen(None).glyph()}, {".notdef": (512, 0)}
for ch, rows in sorted(text.items()):
    if not 32 <= ord(ch) < 0xE000:   # above are Unscii's private characters
        continue
    name, pen, left = f"u{ord(ch):04X}", TTGlyphPen(None), 8
    for y, row in enumerate(rows):
        x = 0
        while x < 8:
            if row >> (7 - x) & 1:
                end = x
                while end < 8 and row >> (7 - end) & 1:
                    end += 1
                left = min(left, x)
                top, bot = (13 - y) * PX, (12 - y) * PX
                pen.moveTo((x * PX, bot)); pen.lineTo((x * PX, top))
                pen.lineTo((end * PX, top)); pen.lineTo((end * PX, bot)); pen.closePath()
                x = end
            else:
                x += 1
    names.append(name); cmap[ord(ch)] = name; glyf[name] = pen.glyph(); adv[name] = (512, left % 8 * PX)  # the left bearing must match the glyph, or narrow letters shift
fb = FontBuilder(1024, isTTF=True)
fb.setupGlyphOrder(names); fb.setupCharacterMap(cmap); fb.setupGlyf(glyf); fb.setupHorizontalMetrics(adv)
fb.setupHorizontalHeader(ascent=832, descent=-192)
fb.setupNameTable({"familyName": "Fort", "styleName": "Regular"})
fb.setupOS2(sTypoAscender=832, sTypoDescender=-192, sTypoLineGap=0, usWinAscent=832, usWinDescent=192)
fb.setupPost(isFixedPitch=1)
fb.save(WEB / "fort.ttf")
print("tiles missing:", missing or "none", "| text glyphs:", len(cmap), "| CP437 in the text font:", all(c in text for c in CP437[1:]))
