// The mines in the graphics look: a ragged hollow in the rock, painted pixel by pixel from the tiles that are dug.
import { SURFACE_ROWS } from "./draw_surface.js";
import { hashTile as hash } from "./names.js";
import { HALL } from "./plans.js";
import { overlap } from "./changes.js";
import { roomFor, taller } from "./still.js";

const PX = 16;     // pixels for each tile
const FACE = 9;    // how high the front of the rock stands over the ground behind which it rises
const DEEP = 17;   // so far from the hollow the rock is as dark as the mountain
const PART = 11;   // a slow computer paints the mines in pieces so many tiles wide
const TEX = 128;   // the patterns repeat after so many pixels

/** Soft noise from 0 to 1 with hills so many pixels wide, for whole pixels. The corners of a hill are kept while a row of pixels runs through it. */
function noiseOf(size, k) {
  const soft = Float64Array.from({ length: size }, (_, i) => { const u = i / size; return u * u * (3 - 2 * u); });
  let x0 = NaN, y0 = NaN, a = 0, b = 0, c = 0, d = 0;
  return (x, y) => {
    const xx = Math.floor(x / size), yy = Math.floor(y / size);
    if (xx !== x0 || yy !== y0) {
      x0 = xx; y0 = yy;
      a = hash(xx, yy, k); b = hash(xx + 1, yy, k); c = hash(xx, yy + 1, k); d = hash(xx + 1, yy + 1, k);
    }
    const su = soft[x - xx * size], sv = soft[y - yy * size];
    return a + (b - a) * su + (c - a) * sv + (a - b - c + d) * su * sv;
  };
}
const edgeWide = noiseOf(7, 1), edgeFine = noiseOf(3, 2), depthNoise = noiseOf(9, 5), patchWide = noiseOf(11, 8), patchFine = noiseOf(4, 9);

/** A pattern of broken stones, columns x rows of them. For each pixel 0 for a crack, 1 for the lit edge of a stone, else its tone, 2 to 4. */
function stones(columns, rows, k) {
  const w = TEX / columns, h = TEX / rows, ids = new Uint16Array(TEX * TEX), out = new Uint8Array(TEX * TEX);
  for (let y = 0; y < TEX; y++) {
    for (let x = 0; x < TEX; x++) {
      let near = 9, next = 9, id = 0;
      for (let gy = Math.floor(y / h) - 1; gy <= y / h + 1; gy++) {
        for (let gx = Math.floor(x / w) - 1; gx <= x / w + 1; gx++) {
          const cx = (gx + columns) % columns, cy = (gy + rows) % rows;
          const far = Math.hypot(gx + 0.15 + 0.7 * hash(cx, cy, k) - x / w, gy + 0.15 + 0.7 * hash(cx, cy, k + 1) - y / h);
          if (far < near) { next = near; near = far; id = cy * columns + cx + 1; } else if (far < next) next = far;
        }
      }
      ids[y * TEX + x] = next - near < 0.16 ? 0 : id;
    }
  }
  for (let y = 0; y < TEX; y++) {
    for (let x = 0; x < TEX; x++) {
      const id = ids[y * TEX + x];
      if (!id) continue;
      const up = ids[((y + TEX - 1) % TEX) * TEX + x], left = ids[y * TEX + (x + TEX - 1) % TEX];
      out[y * TEX + x] = !up || (!left && y & 1) ? 1 : 2 + Math.floor(hash(id, 3, k) * 3);
    }
  }
  return out;
}

const ink = ([r, g, b], light = 1) => (255 << 24 | Math.round(b * light) << 16 | Math.round(g * light) << 8 | Math.round(r * light)) >>> 0;
const mix = (a, b, f) => a.map((c, i) => c + (b[i] - c) * f);
const NIGHT = [9, 7, 13], LINE = ink([20, 12, 28]);
// crack, lit edge, three tones
const CAP = [[36, 26, 34], [92, 78, 72], [70, 58, 58], [60, 49, 52], [52, 42, 47]];
const FRONT = [[42, 27, 34], [150, 124, 98], [118, 93, 76], [103, 80, 68], [90, 69, 62]];
const CAPS = [0, 0.3, 0.55, 0.78, 0.92].map(f => CAP.map(c => ink(mix(c, NIGHT, f))));
const FRONTS = [1, 0.86, 0.7].map(light => FRONT.map(c => ink(c, light)));
const GROUND = [[46, 34, 36], [54, 40, 39], [63, 47, 43], [84, 66, 57], [120, 103, 90]].map(c => [1, 0.78, 0.56].map(light => ink(c, light)));

/** Ore and crystals: 1 the outline, 2 light, 3 the colour, 4 its shade. */
const LUMPS = [["011", "123", "134"], ["0110", "1231", "1341", "0110"], ["01110", "12331", "13341", "01410", "00100"], ["010", "131", "010"]];
const CRYSTALS = [
  ["00100", "01210", "01310", "12341", "12341", "12341", "13341", "01410", "00100"],
  ["001000", "012100", "012310", "123341", "123341", "013410", "001100"],
  ["0010", "0121", "1231", "1234", "1341", "0110"],
];
const SHINE = {   // the inks of the text look in light, colour and shade
  yellow: [[222, 238, 214], [218, 212, 94], [210, 125, 44]], orange: [[218, 212, 94], [210, 125, 44], [133, 76, 48]], green: [[218, 212, 94], [109, 170, 44], [52, 101, 36]],
  cyan: [[222, 238, 214], [109, 194, 202], [89, 125, 206]], blue: [[109, 194, 202], [89, 125, 206], [48, 52, 109]], magenta: [[210, 170, 153], [150, 98, 160], [88, 54, 104]],
};
const SHINES = Object.fromEntries(Object.entries(SHINE).map(([name, tones]) => [name, tones.map(c => ink(c))]));

export const isEarth = (world, x, y) => world.inBounds(x, y) && world.earth[world.idx(x, y)] === 1;

let patterns = null;

/** Where the mines of the halls lie, with the rock around them. */
const minesOf = world => [...world.halls.values()].filter(h => h.dug.length).map(({ bounds: b, step }) => {
  const x = Math.max(0, b.x - 1), y = Math.max(SURFACE_ROWS, b.y + HALL.h);
  return { x, y, w: Math.min(world.width, b.x + b.w + 1) - x, h: Math.min(world.height, b.y + step + 1) - y };
});

/** What is still to be painted after the mines have changed: no rock outside them, and nothing twice. */
function left(todo, areas) {
  const all = new Map();
  for (const piece of todo) {
    for (const a of areas) {
      const one = overlap(a, piece);
      if (!one) continue;
      const key = `${one.x},${one.y},${one.w},${one.h}`;
      one.late = piece.late || all.get(key)?.late;
      all.set(key, one);
    }
  }
  return [...all.values()];
}

export class RockPainter {
  constructor() {
    this.canvas = document.createElement("canvas");
    this.ctx = this.canvas.getContext("2d");
    this._todo = [];     // what has to be painted
    this._areas = [];    // the mines that are in the picture
    this._rows = 0;      // so many rows of the map lay in it
    this._baseCache = new Map();   // boxKey -> { geomSig, open, base } to re-stamp ore/gems in <1 ms without recomputing rock noise
  }

  /** Asks what has changed. The picture has sixteen pixels for each tile and begins with the row SURFACE_ROWS. */
  news(world) {
    patterns ||= { cap: stones(16, 20, 11), front: stones(20, 28, 23) };
    const { whole, boxes } = world.news(this), rows = world.height - SURFACE_ROWS;
    if (whole) {
      this.canvas.width = world.width * PX;
      this.canvas.height = roomFor(rows, PX, this.canvas.width);
      this._todo = [];
      this._areas = [];
    } else if (this.canvas.height < rows * PX) {
      this.canvas = taller(this.canvas, rows, PX);
      this.ctx = this.canvas.getContext("2d");
    } else if (rows < this._rows) this.ctx.clearRect(0, rows * PX, this.canvas.width, this.canvas.height);   // no old mine may lie there when the map grows again
    this._rows = rows;
    if (!boxes.length) return;
    const areas = minesOf(world);
    if (this._todo.length) this._todo = left(this._todo, areas);
    for (const box of boxes) {
      const { x, y, w, h } = box;
      if (this._areas.some(a => overlap(a, box))) this.ctx.clearRect(x * PX, (y - SURFACE_ROWS) * PX, w * PX, h * PX);
      for (const a of areas) {
        const one = overlap(a, box);
        if (one) for (let at = one.x; at < one.x + one.w; at += PART) this._todo.push({ ...one, x: at, w: Math.min(PART, one.x + one.w - at) });
      }
    }
    this._areas = areas;
  }

  /** Something is still to be painted, in a box or anywhere. */
  waits(box = null) { return box ? this._todo.some(a => overlap(a, box)) : this._todo.length > 0; }

  /** Brings a box up to date. After so many ms the rest of it waits for the next call. Gives the pieces that are painted, which reach beyond the box. */
  paint(world, box, ms = Infinity) {
    const done = [];
    if (!this._todo.length) return done;
    const stop = performance.now() + ms, wait = [];
    for (const piece of this._todo) {
      if ((done.length && performance.now() > stop) || !overlap(piece, box)) { wait.push(piece); continue; }
      const { x, y, w, h } = piece, y1 = Math.min(world.height, y + h) - 1;
      if (y1 < y) continue;
      this._paint(world, x, y, x + w - 1, y1);
      done.push(piece);
    }
    this._todo = wait;
    return done;
  }

  _paint(world, x0, y0, x1, y1) {
    const ww = world.width, wh = world.height, earth = world.earth;
    const dug = (x, y) => (x >= 0 && y >= 0 && x < ww && y < wh && earth[y * ww + x] === 1) ? 1 : 0;
    // The ground, with a margin for what lies beside the painted tiles
    const M = 20, w = (x1 - x0 + 1) * PX, h = (y1 - y0 + 1) * PX, W = w + 2 * M, H = h + 2 * M;
    const boxKey = `${x0},${y0},${x1},${y1}`;
    let geomSig = "";
    for (let ty = Math.max(0, y0 - 2); ty <= Math.min(wh - 1, y1 + 2); ty++) {
      let rowBits = 0;
      for (let tx = Math.max(0, x0 - 2); tx <= Math.min(ww - 1, x1 + 2); tx++) {
        rowBits = (rowBits * 3 + (earth[ty * ww + tx] ? 2 : world.isFloor(tx, ty) ? 1 : 0)) | 0;
      }
      geomSig += rowBits.toString(36) + ";";
    }
    const img = this.ctx.createImageData(w, h), out = new Uint32Array(img.data.buffer);
    let cached = this._baseCache.get(boxKey), open;
    if (cached && cached.geomSig === geomSig && cached.base.length === out.length) {
      open = cached.open;
      out.set(cached.base);
    } else {
      open = new Uint8Array(W * H);
      // Between the middles of four tiles the ground is the same everywhere, or its edge runs through there
      for (let j = 0; j < H; j++) {
        const py = y0 * PX - M + j, gy = (py + 0.5) / PX - 0.5, ty = Math.floor(gy), v = gy - ty;
        for (let i = 0; i < W;) {
          const px0 = x0 * PX - M + i, tx = Math.floor((px0 + 0.5) / PX - 0.5), end = Math.min(W, i + (tx + 1) * PX + PX / 2 - px0);
          const a = dug(tx, ty), b = dug(tx + 1, ty), c = dug(tx, ty + 1), d = dug(tx + 1, ty + 1), sum = a + b + c + d;
          if (!sum || sum === 4) { if (sum) open.fill(1, j * W + i, j * W + end); i = end; continue; }
          for (; i < end; i++) {
            const px = x0 * PX - M + i, u = (px + 0.5) / PX - 0.5 - tx;
            const f = (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v;
            open[j * W + i] = f + 0.36 * (edgeWide(px, py) - 0.5) + 0.2 * (edgeFine(px, py) - 0.5) > 0.43 ? 1 : 0;
          }
        }
      }
      // How far a pixel of the rock is from the ground, in thirds of a pixel
      const far = new Uint16Array(W * H).fill(999);
      for (let i = 0; i < W * H; i++) if (open[i]) far[i] = 0;
      for (let j = 1; j < H; j++) for (let i = 1, k = j * W + 1; i < W - 1; i++, k++) far[k] = Math.min(far[k], far[k - 1] + 3, far[k - W] + 3, far[k - W - 1] + 4, far[k - W + 1] + 4);
      for (let j = H - 2; j >= 0; j--) for (let i = W - 2, k = j * W + i; i > 0; i--, k--) far[k] = Math.min(far[k], far[k + 1] + 3, far[k + W] + 3, far[k + W + 1] + 4, far[k + W - 1] + 4);

      // How many pixels below each pixel the next ground is. Farther than the front of a rock is high, it does not matter
      const below = new Uint8Array(W * H).fill(FACE + 2);
      for (let k = W * (H - 1) - 1; k >= 0; k--) below[k] = open[k + W] ? 1 : Math.min(FACE + 2, below[k + W] + 1);

      const tiles = x1 - x0 + 1;
      const room = new Uint8Array(tiles * (y1 - y0 + 1));   // the floor of a hall or of the corridor: no rock lies on it
      for (let ty = y0; ty <= y1; ty++) for (let tx = x0; tx <= x1; tx++) room[(ty - y0) * tiles + tx - x0] = world.isFloor(tx, ty) && !dug(tx, ty) ? 1 : 0;
      for (let j = 0; j < h; j++) {
        const py = y0 * PX + j, ry = (py % TEX) * TEX;
        for (let i = 0; i < w; i++) {
          const px = x0 * PX + i, k = (j + M) * W + i + M, tex = ry + px % TEX;
          if (open[k]) { out[j * w + i] = ground(px, py, open, k, W); continue; }
          const d = far[k] / 3;
          if (d > DEEP || room[(j >> 4) * tiles + (i >> 4)]) continue;
          const up = below[k];
          if (up <= FACE) {
            out[j * w + i] = up === 1 ? LINE : up === FACE ? FRONTS[0][1] : FRONTS[up > 6 ? 0 : up > 3 ? 1 : 2][patterns.front[tex]];
          } else if (up === FACE + 1 || d <= 1.4) out[j * w + i] = LINE;
          else if (d < 2.5 && (open[k - 2 * W] || open[k - 2] || open[k - 2 * W - 1])) out[j * w + i] = CAPS[0][1];
          else {
            const depth = d + (((px ^ py) & 1) - 0.5) * 1.6 + 3 * (depthNoise(px, py) - 0.5);
            out[j * w + i] = CAPS[depth < 5 ? 0 : depth < 8 ? 1 : depth < 11 ? 2 : depth < 14 ? 3 : 4][patterns.cap[tex]];
          }
        }
      }
      if (this._baseCache.size > 16) this._baseCache.clear();
      this._baseCache.set(boxKey, { geomSig, open, base: new Uint32Array(out) });
    }
    // Ore grows in the rock, never over the ground
    const stamp = (rows, colours, left, top) => rows.forEach((row, dy) => [...row].forEach((n, dx) => {
      const i = left + dx - x0 * PX, j = top + dy - y0 * PX;
      if (n === "0" || i < 0 || j < 0 || i >= w || j >= h || open[(j + M) * W + i + M]) return;
      out[j * w + i] = n === "1" ? LINE : colours[n - 2];
    }));
    for (let ty = Math.max(0, y0 - 1); ty <= Math.min(world.height - 1, y1 + 1); ty++) {
      for (let tx = Math.max(0, x0 - 1); tx <= Math.min(world.width - 1, x1 + 1); tx++) {
        const kind = world.furn[world.idx(tx, ty)], colours = SHINES[world.fg[world.idx(tx, ty)]], any = k => hash(tx, ty, k);
        if (kind === "gem") {
          for (let n = 0; n < 2 + any(30) * 2; n++) stamp(CRYSTALS[Math.floor(any(31 + n) * 3)], colours, tx * PX + Math.round(n * 5 + any(35 + n) * 3 - 1), ty * PX + 3 + Math.round(any(40 + n) * 5));
        } else if (kind === "ore") {
          const slope = any(50) * 1.4 - 0.7;   // a vein
          for (let n = 0; n < 5; n++) stamp(LUMPS[Math.floor(any(51 + n) * 4)], colours, tx * PX + n * 3 + Math.round(any(56 + n) * 2 - 1), ty * PX + 6 + Math.round((n - 2) * 3 * slope + any(61 + n) * 5 - 2));
        }
      }
    }
    this.ctx.putImageData(img, x0 * PX, (y0 - SURFACE_ROWS) * PX);
  }
}

/** Trodden earth with grit and pebbles, dark under the rock and beside it. */
function ground(x, y, open, k, W) {
  const shade = !open[k - W] || !open[k - 2 * W] ? 2 : !open[k - 3 * W] || !open[k - 4 * W] || !open[k - 1] ? 1 : 0;
  const grit = hash(x, y, 7), patch = patchWide(x, y) + 0.35 * (patchFine(x, y) - 0.5);
  const pebble = hash(x >> 1, y, 12) < 0.012 || (hash(x >> 1, y >> 1, 13) < 0.05 && (!open[k - 5 * W] || !open[k - 5] || !open[k + 4]));
  return GROUND[pebble ? (y & 1 ? 3 : 4) : grit < 0.03 ? 3 : patch > 0.62 ? 2 : patch > 0.38 ? 1 : 0][shade];
}
