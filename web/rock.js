// The mines in the graphics look: a ragged hollow in the rock, painted pixel by pixel from the tiles that are dug.
import { SURFACE_ROWS } from "./draw_surface.js";
import { hashTile as hash } from "./names.js";

const PX = 16;     // pixels for each tile
const FACE = 9;    // how high the front of the rock stands over the ground behind which it rises
const DEEP = 17;   // so far from the hollow the rock is as dark as the mountain
const TEX = 128;   // the patterns repeat after so many pixels

/** Soft noise from 0 to 1 with hills so many pixels wide. */
function noise(x, y, size, k) {
  const x0 = Math.floor(x / size), y0 = Math.floor(y / size), u = x / size - x0, v = y / size - y0;
  const su = u * u * (3 - 2 * u), sv = v * v * (3 - 2 * v);
  const a = hash(x0, y0, k), b = hash(x0 + 1, y0, k), c = hash(x0, y0 + 1, k), d = hash(x0 + 1, y0 + 1, k);
  return a + (b - a) * su + (c - a) * sv + (a - b - c + d) * su * sv;
}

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

export class RockPainter {
  constructor() {
    this.canvas = document.createElement("canvas");
    this.ctx = this.canvas.getContext("2d");
    this._mineSig = "";
  }

  /** The picture of all mines, sixteen pixels for each tile, from the row SURFACE_ROWS on. */
  picture(world) {
    patterns ||= { cap: stones(16, 20, 11), front: stones(20, 28, 23) };
    const { whole, boxes } = world.news(this);
    if (whole) {
      let sig = `${world.width}x${world.height}`;
      for (const h of world.halls.values()) {
        sig += `|${h.id}:${h.side}:${h.bounds.y}:${h.theme.ore}:`;
        for (const d of h.dug) sig += `${d.x},${d.y},${d.w},${d.h};`;
      }
      if (sig === this._mineSig && this.canvas.width === world.width * PX && this.canvas.height === (world.height - SURFACE_ROWS) * PX) {
        return this.canvas;
      }
      this._mineSig = sig;
      this.canvas.width = world.width * PX;
      this.canvas.height = (world.height - SURFACE_ROWS) * PX;
    } else if (boxes.length) {
      this._mineSig = "";
    }
    for (const { x, y, w, h } of boxes) {
      for (const { dug } of world.halls.values()) for (const m of dug) {   // each part with the rock around it
        const x0 = Math.max(0, m.x - 2, x), y0 = Math.max(SURFACE_ROWS, m.y - 2, y);
        const x1 = Math.min(world.width, m.x + m.w + 2, x + w) - 1, y1 = Math.min(world.height, m.y + m.h + 2, y + h) - 1;
        if (x0 <= x1 && y0 <= y1) this._paint(world, x0, y0, x1, y1);
      }
    }
    return this.canvas;
  }

  _paint(world, x0, y0, x1, y1) {
    const dug = (x, y) => isEarth(world, x, y) ? 1 : 0;
    // The ground, with a margin for what lies beside the painted tiles
    const M = 20, w = (x1 - x0 + 1) * PX, h = (y1 - y0 + 1) * PX, W = w + 2 * M, H = h + 2 * M, open = new Uint8Array(W * H);
    for (let j = 0; j < H; j++) {
      const py = y0 * PX - M + j, gy = (py + 0.5) / PX - 0.5, ty = Math.floor(gy), v = gy - ty;
      for (let i = 0; i < W; i++) {
        const px = x0 * PX - M + i, gx = (px + 0.5) / PX - 0.5, tx = Math.floor(gx), u = gx - tx;
        const a = dug(tx, ty), b = dug(tx + 1, ty), c = dug(tx, ty + 1), d = dug(tx + 1, ty + 1), sum = a + b + c + d;
        if (!sum || sum === 4) { open[j * W + i] = sum ? 1 : 0; continue; }
        const f = (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v;
        open[j * W + i] = f + 0.36 * (noise(px, py, 7, 1) - 0.5) + 0.2 * (noise(px, py, 3, 2) - 0.5) > 0.43 ? 1 : 0;
      }
    }
    // How far a pixel of the rock is from the ground, in thirds of a pixel
    const far = new Uint16Array(W * H).fill(999);
    for (let i = 0; i < W * H; i++) if (open[i]) far[i] = 0;
    for (let j = 1; j < H; j++) for (let i = 1, k = j * W + 1; i < W - 1; i++, k++) far[k] = Math.min(far[k], far[k - 1] + 3, far[k - W] + 3, far[k - W - 1] + 4, far[k - W + 1] + 4);
    for (let j = H - 2; j >= 0; j--) for (let i = W - 2, k = j * W + i; i > 0; i--, k--) far[k] = Math.min(far[k], far[k + 1] + 3, far[k + W] + 3, far[k + W + 1] + 4, far[k + W - 1] + 4);

    const img = this.ctx.createImageData(w, h), out = new Uint32Array(img.data.buffer), tiles = x1 - x0 + 1;
    const room = new Uint8Array(tiles * (y1 - y0 + 1));   // the floor of a hall or of the corridor: no rock lies on it
    for (let ty = y0; ty <= y1; ty++) for (let tx = x0; tx <= x1; tx++) room[(ty - y0) * tiles + tx - x0] = world.isFloor(tx, ty) && !dug(tx, ty) ? 1 : 0;
    for (let j = 0; j < h; j++) {
      const py = y0 * PX + j, ry = (py % TEX) * TEX;
      for (let i = 0; i < w; i++) {
        const px = x0 * PX + i, k = (j + M) * W + i + M, tex = ry + px % TEX;
        if (open[k]) { out[j * w + i] = ground(px, py, open, k, W); continue; }
        const d = far[k] / 3;
        if (d > DEEP || room[(j >> 4) * tiles + (i >> 4)]) continue;
        let up = 1;
        while (up <= FACE + 1 && !open[k + up * W]) up++;
        if (up <= FACE) {
          out[j * w + i] = up === 1 ? LINE : up === FACE ? FRONTS[0][1] : FRONTS[up > 6 ? 0 : up > 3 ? 1 : 2][patterns.front[tex]];
        } else if (up === FACE + 1 || d <= 1.4) out[j * w + i] = LINE;
        else if (d < 2.5 && (open[k - 2 * W] || open[k - 2] || open[k - 2 * W - 1])) out[j * w + i] = CAPS[0][1];
        else {
          const depth = d + (((px ^ py) & 1) - 0.5) * 1.6 + 3 * (noise(px, py, 9, 5) - 0.5);
          out[j * w + i] = CAPS[depth < 5 ? 0 : depth < 8 ? 1 : depth < 11 ? 2 : depth < 14 ? 3 : 4][patterns.cap[tex]];
        }
      }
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
  const grit = hash(x, y, 7), patch = noise(x, y, 11, 8) + 0.35 * (noise(x, y, 4, 9) - 0.5);
  const pebble = hash(x >> 1, y, 12) < 0.012 || (hash(x >> 1, y >> 1, 13) < 0.05 && (!open[k - 5 * W] || !open[k - 5] || !open[k + 4]));
  return GROUND[pebble ? (y & 1 ? 3 : 4) : grit < 0.03 ? 3 : patch > 0.62 ? 2 : patch > 0.38 ? 1 : 0][shade];
}
