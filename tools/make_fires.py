#!/usr/bin/env python3
"""Build the fire atlas, its ES module and a six-times contact sheet."""
import json
from bisect import bisect_right
from math import cos, pi, sin, tau
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
PREVIEW = ROOT / "out" / "element-gallery" / "fires-preview.png"
RAMPS = {
    "warm": "59181c b8292b eb6b26 f7c23e fff7cc",
    "crimson": "42101a a61b29 e84a20 ffda4c fff9d8",
    "blue": "1b2966 2c5ec7 3fa8eb 8cf2ff f0fcff",
    "emerald": "173c24 2c8036 5ccc44 bcf564 f2ffd8",
    "violet": "2d1648 6d32ad c458db f2a6ff fff2ff",
    "gold": "5e2a14 cc6c1f f2b533 ffe86e fffce2",
}
STYLES = {
    "warm": ("classic_hearth", "brass_smelter", "jade_pagoda", "rosewood_stove", "sandstone_adobe", "copper_cauldron"),
    "crimson": ("crimson_kiln", "obsidian_magma", "iron_gothic"),
    "blue": ("blue_dragonfire", "frost_brazier", "starlight_forge", "cobalt_glassworks"),
    "emerald": ("emerald_alchemical",),
    "violet": ("violet_arcane",),
    "gold": ("gilded_royal",),
}
# Positions within a palette strip, frame sizes and counts.
STRIPS = {
    "hearth": (0, 0, 38, 18, 8),
    "forge": (0, 18, 26, 14, 8),
    "hearth_embers": (0, 32, 38, 8, 4),
    "forge_embers": (152, 32, 26, 7, 4),
}

# Plumes in hearth coordinates: root, radius, height, bend, lean, phase.
# Leave more air between the tongues at forge scale.
PLUMES = {
    38: [(7.7, 4.75, 9.45, 1.5, -0.4, 1.9), (17.5, 5.9, 12.3, 2.35, 0.1, 0),
         (26, 4.65, 10, 1.55, 1.55, 3.5), (31.1, 3.45, 6.35, -0.8, 2.0, 5.1)],
    26: [(8.2, 5.2, 9.6, 1.6, -0.1, 2.1), (18.5, 6.8, 12, 2.25, 0.5, 0),
         (28.4, 5.3, 9.4, 1.8, 1.5, 4)],
}


def union(a, b, radius):
    """Join two heat fields with a rounded saddle."""
    return max(a, b) + max(0, radius - abs(a - b)) ** 2 / (4 * radius)


def flame(x, z, t, plumes):
    # z rises from the logs. The waves travel up one wavelength per cycle.
    wave = sin(0.77 * x + 0.56 * z - t)
    eddy = sin(1.12 * x - 0.8 * z + t + 0.55 * wave)
    bed = 4.35 - 0.022 * (x - 18.5) ** 2 + 0.6 * wave + 0.35 * eddy
    floor = z + 2.18 - 0.0076 * (x - 18.5) ** 2 + 0.47 * sin(1.02 * x + 0.7 * wave)
    heat = min(bed - z, floor * 1.94)
    for root, width, height, bend, lean, phase in plumes:
        p = t + phase
        top = height + 1.1 * sin(p) + 0.38 * sin(2 * p + 0.7)
        v = min(1, max(0, z / top))
        # Roll each tip back against the rising wave and pinch the neck below it.
        axis = root + lean * v ** 3 + bend * sin(tau * (v ** 0.93))
        axis += (0.42 + 1.1 * v) * sin(0.6 * z - p) + v * sin(p)
        radius = width * (1 - v ** 1.56) ** 1.05
        radius += 0.5 * sin(0.94 * z - p) * sin(pi * v) + 0.65
        radius -= (0.14 + 1.4 * max(0, cos(p + 1.3))) * max(0, 1 - ((v - 0.77) / 0.13) ** 2)
        side = radius - abs(x - axis) + 0.42 * sin(0.81 * x - z + p)
        plume = min(side, (top - z) * 1.5 + 0.5, floor * 1.94)
        plume *= 1 - 0.12 * v
        heat = union(heat, plume, 1.5)
    return heat + 0.28 * wave + 0.18 * eddy - max(0, abs(x - 18.5) - 15) ** 2 * 0.56


def embers(x, z, t):
    # Two interlocking rows of coals, each with a steady outline and pulsing face.
    heat = -10
    coals = (
        (5, -0.3, 2.4), (9, 0.8, 3.3), (14, 1.1, 2.8), (19.2, 1.55, 3.4),
        (25, 0.9, 3.2), (31, 0.3, 3), (11, -0.9, 3.4), (17, -0.5, 2.4),
        (22, -0.7, 3.8), (28, -1, 2.5),
    )
    for i, (cx, cz, r) in enumerate(coals):
        pulse = sin(t + i * 2.4)
        dx, dz = x - cx, z - cz
        d = ((dx + 0.51 * dz) / r) ** 2 + (dz / (0.46 * r)) ** 2
        heat = max(heat, (1 - d + 0.28 * dz - 0.07 * dx) * (2.6 + 1.06 * pulse))
    return heat


def sparks(im, colors, t):
    """Stagger the lift and fade so no visible spark teleports to the logs."""
    for x, start, phase in [(4, 7.6, 0.1), (11, 6.4, 0.77), (32, 8.2, 0.41)]:
        age = (t / tau + phase) % 1
        light = sin(pi * age)
        if light < 0.31:
            continue
        sx = round((x + 1.4 * sin(t + x)) * im.width / 38)
        sy = max(1, round((start - 6.3 * age) * im.height / 18))
        if im.getpixel((sx, sy))[3] == 0:
            im.putpixel((sx, sy), colors[int(3.8 * light)])
            if light > 0.93 and im.getpixel((sx, sy + 1))[3] == 0:
                im.putpixel((sx, sy + 1), colors[1])


def cluster(im):
    """Merge isolated flecks into an adjacent shade before adding the sparks."""
    src = im.copy()
    for y in range(1, im.height - 1):
        for x in range(1, im.width - 1):
            level = src.getpixel((x, y))
            if level <= 1:
                continue
            near = [src.getpixel((x + dx, y + dy))
                    for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]
            if level not in near:
                shades = [v for v in near if v and abs(v - level) == 1]
                if len(shades) >= 3:
                    im.putpixel((x, y), max(shades, key=near.count))


def frame(w, h, t, colors, smolder, intensity):
    levels = Image.new("L", (w, h))
    for y in range(1, h - 1):
        z = (h - 1 - y) * (1 if w == 38 else 1.3) - 3
        for x in range(1, w - 1):
            u = (x + 0.5) * 38 / w - 0.5
            value = embers(u, z, t) if smolder else intensity * flame(u, z, t, PLUMES[w])
            level = bisect_right((0, 0.48, 1.62, 2.86, 4.24), value)
            levels.putpixel((x, y), level)
    cluster(levels)
    im = Image.new("RGBA", (w, h))
    ramp = [(0, 0, 0, 0)] + colors
    im.putdata([ramp[v] for v in levels.getdata()])
    if not smolder:
        sparks(im, colors, t)
    # One pixel of low-alpha light. Keep the body entirely opaque.
    mask = im.getchannel("A").filter(ImageFilter.MaxFilter(3))
    halo = Image.new("RGBA", im.size)
    halo.paste(colors[0][:3] + (110,), (0, 0, w, h), mask)
    return Image.alpha_composite(halo, im)


def module(sheet, table):
    lines = [
        "// Generated by tools/make_fires.py. Do not edit by hand.",
        f"export const FIRE_SHEET = {{ w: {sheet.width}, h: {sheet.height} }};",
        "// [x, y, frames, width, height]. Frame i starts at x + i * width.",
        "export const FIRES = {",
    ]
    lines.extend(f'  "{name}": {json.dumps(data)},' for name, data in table.items())
    lines.extend(["};", "", "const PALETTES = {"])
    for palette, styles in STYLES.items():
        lines.extend(f'  {style}: "{palette}",' for style in styles)
    lines.extend(["};", "", "export function firePaletteFor(styleId) {",
                  '  return Object.hasOwn(PALETTES, styleId) ? PALETTES[styleId] : "warm";', "}"])
    return "\n".join(lines) + "\n"


def contact(sheet, table):
    """Read back every atlas rectangle at 6x against the actual firebox color."""
    scale, stride, band, left = 6, 240, 352, 176
    preview = Image.new("RGB", (left + 8 * stride + 16, band * len(RAMPS) + 16), "#100d19")
    draw = ImageDraw.Draw(preview)
    small, large = (ImageFont.truetype(str(WEB / "fort.ttf"), size) for size in (16, 32))
    for i, (palette, ramp) in enumerate(RAMPS.items()):
        top = i * band + 16
        stops = ramp.split()
        draw.text((20, top), palette.upper(), "#" + stops[3], font=large)
        for j, color in enumerate(stops):
            draw.rectangle((20 + j * 26, top + 38, 45 + j * 26, top + 51), "#" + color)
        for key, dy in (("hearth", 40), ("forge", 160), ("hearth_embers", 288), ("forge_embers", 288)):
            x, y, count, w, h = table[f"{key}_{palette}"]
            col = 4 if key == "forge_embers" else 0
            if not col:
                label = "EMBERS" if count == 4 else key.upper()
                draw.text((20, top + dy + h * 3 - 16), label, "#deeed6", font=small)
                size = "4 + 4 FRAMES" if count == 4 else f"{w} x {h} PX"
                draw.text((20, top + dy + h * 3 + 2), size, "#8595a1", font=small)
            for j in range(count):
                cx = left + (col + j) * stride + stride // 2
                if key == "hearth":
                    draw.text((cx - 4, top + 8), str(j), "#deeed6", font=small)
                if count == 4:
                    label = f"{key.split('_')[0].upper()}   {w} x {h}   /   {j}"
                    draw.text((cx - 4 * len(label), top + dy - 24), label, "#a7a1b7", font=small)
                sx = x + j * w
                cell = Image.new("RGB", (w, h), "#18101a")
                sprite = sheet.crop((sx, y, sx + w, y + h))
                cell.paste(sprite, mask=sprite)
                cell = cell.resize((w * scale, h * scale), Image.Resampling.NEAREST)
                preview.paste(cell, (cx - cell.width // 2, top + dy))
    return preview


def main():
    sheet = Image.new("RGBA", (304, 40 * len(RAMPS)))
    table = {}
    for i, (name, ramp) in enumerate(RAMPS.items()):
        colors = [tuple(bytes.fromhex(stop)) + (255,) for stop in ramp.split()]
        # Keep more of the red-orange body around the smaller wood-fire cores.
        intensity = 0.92 if name in ("warm", "crimson") else 1.0
        for key, (x, offset, w, h, count) in STRIPS.items():
            y = 40 * i + offset
            table[f"{key}_{name}"] = [x, y, count, w, h]
            for j in range(count):
                t = tau * j / count + (i - 2) * 0.93 - 0.16
                im = frame(w, h, t, colors, key.endswith("_embers"), intensity)
                if name in ("warm", "violet", "gold"):
                    im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                sheet.paste(im, (x + j * w, y))
    (WEB / "gfx").mkdir(exist_ok=True)
    PREVIEW.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(WEB / "gfx" / "fires.png", compress_level=9, compress_type=0)
    (WEB / "fires.js").write_text(module(sheet, table), encoding="utf-8")
    contact(sheet, table).save(PREVIEW, optimize=True)
    print(f"Built {len(table)} loops, {sum(v[2] for v in table.values())} frames, {sheet.width}x{sheet.height} px")


if __name__ == "__main__":
    main()
