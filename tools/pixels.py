"""A small canvas for pixel maps of any size in the DB16 colours (letters as in sprite_kit.DB16)."""
import math

from PIL import Image

from sprite_kit import DB16

INKS = {**DB16, "R": (0x86, 0x34, 0x3C, 255)}  # and red in the shade, for large carpets


class Pic:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        self.px = self.im.load()

    def dot(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h and c not in ". ":
            self.px[x, y] = INKS[c]
        return self

    def box(self, x, y, w, h, c):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.dot(xx, yy, c)
        return self

    def solid(self, x, y, w, h, base, light=None, dark=None, line="k"):
        """A block with an outline, lit from the upper left."""
        self.box(x, y, w, h, line).box(x + 1, y + 1, w - 2, h - 2, base)
        if dark:
            self.box(x + 1, y + h - 2, w - 2, 1, dark).box(x + w - 2, y + 1, 1, h - 2, dark)
        if light:
            self.box(x + 1, y + 1, w - 2, 1, light).box(x + 1, y + 1, 1, h - 2, light)
        return self

    def oval(self, cx, cy, rx, ry, c):
        for y in range(math.floor(cy - ry), math.ceil(cy + ry) + 1):
            for x in range(math.floor(cx - rx), math.ceil(cx + rx) + 1):
                if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1:
                    self.dot(x, y, c)
        return self

    def art(self, x, y, rows):
        """Letters as pixels. A dot or a space leaves what is there."""
        for dy, row in enumerate(rows):
            for dx, c in enumerate(row):
                self.dot(x + dx, y + dy, c)
        return self

    def put(self, im, x, y, flip=False):
        im = im.im if isinstance(im, Pic) else im
        self.im.alpha_composite(im.transpose(Image.FLIP_LEFT_RIGHT) if flip else im, (x, y))
        return self

    def copy(self):
        out = Pic(self.w, self.h)
        out.im.alpha_composite(self.im)
        return out
