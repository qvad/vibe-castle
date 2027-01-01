// The light in the rooms: warm beside a lamp or a fire, dark far from it. It ends at the walls of its room.
import { whenLost } from "./bake.js";
import { SURFACE_ROWS } from "./draw_surface.js";
import { takeOut, together } from "./changes.js";
import { roomFor, taller } from "./still.js";

const CELLS = 8;   // for each tile, in both directions
// Between two steps of light the cells mix in a fixed pattern of 4 x 4, as on an old screen
const SIEVE = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(n => (n + 0.5) / 16);
const DARK = [20, 12, 28], WARM = [210, 125, 44];
const STEPS = [[DARK, 0.62], [DARK, 0.5], [DARK, 0.38], [DARK, 0.26], [DARK, 0.13], [DARK, 0], [WARM, 0.07], [WARM, 0.14], [WARM, 0.2]];
const STEPS_U32 = new Uint32Array(STEPS.map(([[r, g, b], a]) => ((Math.round(a * 255) << 24) | (b << 16) | (g << 8) | r) >>> 0));
const FALLOFF = new Float32Array(257);
for (let i = 0; i <= 256; i++) FALLOFF[i] = (1 - Math.sqrt(i / 256)) ** 1.4;
/** How bright a room is without its lamps. */
const AMBIENT = { great: 0.46, corridor: 0.36, infirmary: 0.46, lodge: 0.4, dormitory: 0.12, mine: 0.22 }, INDOORS = 0.38;

/** How many tiles far the shine of a screen reaches. */
export const SHINE_REACH = 2.25;
const shines = new Map();
whenLost(() => shines.clear());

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
    this._todo = [];        // boxes that are not painted yet
    this._moved = false;    // other lamps shine there
  }

  /** Asks what has changed. */
  news(world) {
    const { whole, boxes } = world.news(this), wide = world.width * CELLS, rows = world.height - SURFACE_ROWS;
    if (whole) {
      this.canvas.width = wide;
      this.canvas.height = roomFor(rows, CELLS, wide);
      this.lit = new Float32Array(wide * this.canvas.height);
      this._todo = [];
    } else if (this.canvas.height < rows * CELLS) {
      const { lit } = this;
      this.canvas = taller(this.canvas, rows, CELLS);
      this.ctx = this.canvas.getContext("2d");
      this.lit = new Float32Array(wide * this.canvas.height);
      this.lit.set(lit);
    }
    if (boxes.length) this._todo = together(this._todo.concat(boxes), world.height);
    if (whole || this._lights !== world.lights) this._moved = true;   // digging moves no lamps
    this._lights = world.lights;
  }

  /** The light of a whole map at once. */
  picture(world) {
    this.news(world);
    this.paint(world, { x: 0, y: 0, w: world.width, h: world.height });
    return this.canvas;
  }

  /** Brings a box up to date. */
  paint(world, box) {
    if (!this._todo.length) return;
    for (const { x, y, w, h } of takeOut(this._todo, box)) {
      const top = Math.max(SURFACE_ROWS, y);
      if (y + h <= top) continue;
      if (this._moved) this._shineBox(world, x, top, w, y + h - top);
      this._paint(world, x, top, w, y + h - top);
    }
    if (!this._todo.length) this._moved = false;
  }

  /** How much of the light of lamps and fires falls on each cell. */
  _shineBox(world, bx, by, bw, bh) {
    const w = this.canvas.width, lit = this.lit;
    const cx0 = bx * CELLS, cx1 = (bx + bw) * CELLS;
    const cy0 = (by - SURFACE_ROWS) * CELLS, cy1 = (by + bh - SURFACE_ROWS) * CELLS;
    for (let cy = cy0; cy < cy1; cy++) lit.fill(0, cy * w + cx0, cy * w + cx1);
    this._accumLights(world, bx, by, bx + bw, by + bh);
  }

  _accumLights(world, clipX0, clipY0, clipX1, clipY1) {
    const w = this.canvas.width, lit = this.lit;
    for (const { x, y, r, box } of world.lights) {
      if (box.x + box.w <= clipX0 || box.x >= clipX1 || box.y + box.h <= clipY0 || box.y >= clipY1) continue;
      const x0 = Math.max(clipX0, box.x, Math.floor(x - r)) * CELLS;
      const x1 = Math.min(clipX1, box.x + box.w, Math.ceil(x + r)) * CELLS;
      const y0 = Math.max(clipY0, SURFACE_ROWS, box.y, Math.floor(y - r));
      const y1 = Math.min(clipY1, world.height, box.y + box.h, Math.ceil(y + r));
      if (x0 >= x1 || y0 >= y1) continue;
      const r2 = r * r, scale = 256 / r2, invC = 1 / CELLS;
      const cy0 = (y0 - SURFACE_ROWS) * CELLS, cy1 = (y1 - SURFACE_ROWS) * CELLS;
      for (let cy = cy0; cy < cy1; cy++) {
        const dy = ((cy + 0.5) * invC + SURFACE_ROWS - y) * 1.2;
        const dy2 = dy * dy;
        if (dy2 >= r2) continue;
        const row = cy * w;
        for (let cx = x0; cx < x1; cx++) {
          const dx = (cx + 0.5) * invC - x;
          const d2 = dx * dx + dy2;
          if (d2 < r2) {
            const cur = lit[row + cx];
            lit[row + cx] = cur + (1 - cur) * FALLOFF[(d2 * scale) | 0];
          }
        }
      }
    }
  }

  _paint(world, x0, y0, wide, high) {
    const w = wide * CELLS, img = this.ctx.createImageData(w, high * CELLS), out = new Uint32Array(img.data.buffer);
    const ww = world.width, wh = world.height, isRock = world.isRock, wset = world.wset, roomKind = world.roomKind, wallMap = world.wall;
    const cw = this.canvas.width, lit = this.lit, maxStep = STEPS_U32.length - 1;
    const isDarkRock = (x, y) => x < 0 || y < 0 || x >= ww || y >= wh || (isRock[y * ww + x] === 1 && !wset[y * ww + x]);
    for (let y = y0; y < y0 + high; y++) {
      const rowTile = y * ww, baseCy = (y - SURFACE_ROWS) * CELLS, outRowBase = (y - y0) * CELLS * w;
      for (let x = x0; x < x0 + wide; x++) {
        const tile = rowTile + x;
        if (isRock[tile] === 1 && !wset[tile]) continue;
        const base = AMBIENT[roomKind[tile]] ?? INDOORS, wall = wset[tile];
        const left = wall && isDarkRock(x - 1, y) ? 2 : 0;
        const right = wall && isDarkRock(x + 1, y) ? CELLS - 2 : CELLS;
        const wArm = wall ? wallMap[tile] : null;
        const end = wall && isDarkRock(x, y + 1) && !(wArm && (wArm.includes("E") || wArm.includes("W"))) ? 5 : CELLS;
        const oneMinus = 1 - base, baseCx = x * CELLS, ox0 = (x - x0) * CELLS;
        for (let j = 0; j < end; j++) {
          const cy = baseCy + j, litRow = cy * cw + baseCx, outRow = outRowBase + j * w + ox0, sieveRow = (cy & 3) * 4;
          for (let i = left; i < right; i++) {
            const bright = base + oneMinus * lit[litRow + i];
            const s = (bright * maxStep + SIEVE[sieveRow + ((baseCx + i) & 3)]) | 0;
            out[outRow + i] = STEPS_U32[s > maxStep ? maxStep : s];
          }
        }
      }
    }
    this.ctx.putImageData(img, x0 * CELLS, (y0 - SURFACE_ROWS) * CELLS);
  }
}
