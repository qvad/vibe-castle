// The light in the rooms: warm beside a lamp or a fire, dark far from it. It ends at the walls of its room.
import { SURFACE_ROWS } from "./draw_surface.js";

const CELLS = 8;   // for each tile, in both directions
// Between two steps of light the cells mix in a fixed pattern of 4 x 4, as on an old screen
const SIEVE = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(n => (n + 0.5) / 16);
const DARK = [20, 12, 28], WARM = [210, 125, 44];
const STEPS = [[DARK, 0.62], [DARK, 0.5], [DARK, 0.38], [DARK, 0.26], [DARK, 0.13], [DARK, 0], [WARM, 0.07], [WARM, 0.14], [WARM, 0.2]];
/** How bright a room is without its lamps. */
const AMBIENT = { great: 0.46, corridor: 0.36, infirmary: 0.46, dormitory: 0.12, mine: 0.22 }, INDOORS = 0.38;

/** How many tiles far the shine of a screen reaches. */
export const SHINE_REACH = 2.25;
const shines = new Map();

/** Parse a #rrggbb hex string (or any CSS color via 1x1 canvas fallback) into [r, g, b]. */
function parseRgb(color) {
  if (typeof color === "string" && /^#[0-9a-f]{6}$/i.test(color)) {
    const v = parseInt(color.slice(1), 16);
    return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
  }
  const c = document.createElement("canvas");
  c.width = c.height = 1;
  const g = c.getContext("2d");
  g.fillStyle = color;
  g.fillRect(0, 0, 1, 1);
  const d = g.getImageData(0, 0, 1, 1).data;
  return [d[0], d[1], d[2]];
}

/** The shine of a screen or of a cave-in: strong in the middle, gone at the edge, in the same cells as the light of the lamps. */
export function shineOf(color) {
  let canvas = shines.get(color);
  if (!canvas) {
    const n = 2 * SHINE_REACH * CELLS;
    canvas = document.createElement("canvas");
    canvas.width = canvas.height = n;
    const ctx = canvas.getContext("2d"), img = ctx.createImageData(n, n), data = img.data;
    const [r, g, b] = parseRgb(color);
    const half = n / 2;
    for (let y = 0; y < n; y++) {
      const dy = y + 0.5 - half, rowOff = (y & 3) * 4;
      for (let x = 0; x < n; x++) {
        const near = Math.max(0, 1 - Math.hypot(x + 0.5 - half, dy) / half);
        const a = Math.floor(near * 5 + SIEVE[rowOff + (x & 3)]) / 5;
        if (a <= 0) continue;
        const at = (y * n + x) * 4;
        data[at] = r; data[at + 1] = g; data[at + 2] = b; data[at + 3] = Math.round(a * 255);
      }
    }
    ctx.putImageData(img, 0, 0);
    shines.set(color, canvas);
  }
  return canvas;
}

/** Paints the light on a small picture that lies over the rooms, from the row SURFACE_ROWS on. */
export class LightPainter {
  constructor() {
    this.canvas = document.createElement("canvas");
    this.ctx = this.canvas.getContext("2d");
    this.paintVer = 0;
  }

  picture(world) {
    const { whole, boxes } = world.news(this);
    if (whole) this._shine(world);
    if (whole || boxes.length) this.paintVer++;
    for (const { x, y, w, h } of boxes) {
      const top = Math.max(SURFACE_ROWS, y);
      if (y + h > top) this._paint(world, x, top, w, y + h - top);
    }
    return this.canvas;
  }

  /** How much of the light of lamps and fires falls on each cell. */
  _shine(world) {
    const w = world.width * CELLS, h = (world.height - SURFACE_ROWS) * CELLS, lit = this.lit = new Float32Array(w * h);
    this.canvas.width = w;
    this.canvas.height = h;
    for (const { x, y, r, box } of world.lights) {
      const x0 = Math.max(0, box.x, Math.floor(x - r)) * CELLS, x1 = Math.min(world.width, box.x + box.w, Math.ceil(x + r)) * CELLS;
      const y0 = Math.max(SURFACE_ROWS, box.y, Math.floor(y - r)), y1 = Math.min(world.height, box.y + box.h, Math.ceil(y + r));
      for (let cy = (y0 - SURFACE_ROWS) * CELLS; cy < (y1 - SURFACE_ROWS) * CELLS; cy++) {
        for (let cx = x0; cx < x1; cx++) {
          const far = Math.hypot((cx + 0.5) / CELLS - x, ((cy + 0.5) / CELLS + SURFACE_ROWS - y) * 1.2) / r;
          if (far < 1) lit[cy * w + cx] += (1 - lit[cy * w + cx]) * (1 - far) ** 1.4;
        }
      }
    }
  }

  _paint(world, x0, y0, wide, high) {
    const w = wide * CELLS, img = this.ctx.createImageData(w, high * CELLS);
    const rock = (x, y) => !world.inBounds(x, y) || (world.isRock[world.idx(x, y)] && !world.wset[world.idx(x, y)]);
    for (let y = y0; y < y0 + high; y++) {
      for (let x = x0; x < x0 + wide; x++) {
        if (rock(x, y)) continue;
        const tile = world.idx(x, y), base = AMBIENT[world.roomKind[tile]] ?? INDOORS, wall = world.wset[tile];
        // Outside a wall the rock stays dark
        const left = wall && rock(x - 1, y) ? 2 : 0, right = wall && rock(x + 1, y) ? CELLS - 2 : CELLS;
        const end = wall && rock(x, y + 1) && !/[EW]/.test(world.wall[tile]) ? 5 : CELLS;
        for (let j = 0; j < end; j++) {
          for (let i = left; i < right; i++) {
            const cx = x * CELLS + i, cy = (y - SURFACE_ROWS) * CELLS + j, bright = base + (1 - base) * this.lit[cy * this.canvas.width + cx];
            const step = Math.min(STEPS.length - 1, Math.floor(bright * (STEPS.length - 1) + SIEVE[(cy % 4) * 4 + (cx % 4)]));
            const [[red, green, blue], strength] = STEPS[step], at = (((y - y0) * CELLS + j) * w + (x - x0) * CELLS + i) * 4;
            img.data[at] = red; img.data[at + 1] = green; img.data[at + 2] = blue; img.data[at + 3] = Math.round(strength * 255);
          }
        }
      }
    }
    this.ctx.putImageData(img, x0 * CELLS, (y0 - SURFACE_ROWS) * CELLS);
  }
}
