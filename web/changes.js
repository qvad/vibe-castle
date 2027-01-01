// What a new build() of the map has changed. Most builds change one hall, so the painters leave the rest of their pictures alone.
import { SPRITES } from "./sprites.js";
import { SURFACE_ROWS } from "./draw_surface.js";

const FIELDS = ["glyph", "fg", "alpha", "walkable", "roomKind", "torchLight", "isRock", "earth", "furn", "wset", "ring", "wall"];
const NEAR = 3;             // rock and walls look different so many tiles beside a change
const BX = 7, BY = 4;       // the change is gathered in blocks of so many tiles
const MOST = 10;            // boxes. More of them are joined

/** What is needed to compare the map with a later one. Takes no copy of the tiles: build() makes new lists for them. */
export function photo(world) {
  const { width, height, builtWorks: works, hideLimits } = world;   // world.works can be that of the next map already
  return { width, height, works, hideLimits, tiles: FIELDS.map(f => world[f]), things: things(world) };
}

/** Everything that the pictures show and that no tile tells, by all that matters for its looks, with the tiles that it covers. */
function things(world) {
  const all = new Map();
  for (const d of [...world.decor, ...world.kegs]) {
    const [, , , w = 16, h = 16] = SPRITES[d.spr] || [];
    all.set(`${d.spr}|${d.x}|${d.y}|${d.row}|${d.flip}|${d.live}|${d.over}|${d.flat}|${d.sliceW}|${d.sliceH}|${d.hall}`, [d.x, d.y, d.x + (d.sliceW || w / 16), d.y + Math.max(d.sliceH || 0, h / 16)]);
  }
  for (const { x, y, r, box: b } of world.lights) {
    all.set(`light|${x}|${y}|${r}|${b.x}|${b.y}|${b.w}|${b.h}`, [Math.max(b.x, x - r), Math.max(b.y, y - r), Math.min(b.x + b.w, x + r), Math.min(b.y + b.h, y + r)]);
  }
  for (const h of world.halls.values()) {
    const { x, y, w, h: high } = h.bounds;
    all.set(`hall|${h.id}|${h.planSig}|${h.stockCount}|${h.side}|${x}|${y}`, [x, y, x + w, y + high]);
  }
  const p = world.platinoPos;
  if (p) all.set(`platino|${p.x}|${p.y}`, [p.x, p.y, p.x + 1, p.y + 1]);
  return all;
}

/** The boxes of tiles that look different from those in the photo, or null when nothing can be kept. */
export function differences(before, world) {
  const { width: w, height: h } = world;
  if (before.width !== w || before.hideLimits !== world.hideLimits) return null;
  const columns = Math.ceil(w / BX), rows = Math.ceil(h / BY), blocks = new Uint8Array(columns * rows);
  const mark = (x0, y0, x1, y1) => {
    for (let y = Math.max(0, Math.floor(y0 / BY)); y < Math.min(rows, y1 / BY); y++) {
      for (let x = Math.max(0, Math.floor(x0 / BX)); x < Math.min(columns, x1 / BX); x++) blocks[y * columns + x] = 1;
    }
  };
  const both = Math.min(h, before.height), old = before.tiles, now = FIELDS.map(f => world[f]);
  // Past the edge of the map is no rock, so the last rows look different when it grows
  if (h !== before.height) mark(0, both - NEAR, w, h);
  if (before.works !== world.works) mark(0, 0, w, SURFACE_ROWS);
  const changed = new Uint8Array(w * both);
  old.forEach((list, f) => unlike(list, now[f], changed));
  for (let i = 0; i < changed.length; i++) {
    if (!changed[i]) continue;
    const x = i % w, y = (i / w) | 0;
    mark(x - NEAR, y - NEAR, x + NEAR + 1, y + NEAR + 1);
  }
  const after = things(world);
  for (const [key, box] of before.things) if (!after.has(key)) mark(...box);
  for (const [key, box] of after) if (!before.things.has(key)) mark(...box);
  return join(blocks, columns, rows).map(b => ({ x: b.x0 * BX, y: b.y0 * BY, w: Math.min(w, b.x1 * BX) - b.x0 * BX, h: Math.min(h, b.y1 * BY) - b.y0 * BY }));
}

function unlike(a, b, changed) {
  for (let i = 0; i < changed.length; i++) if (a[i] !== b[i]) changed[i] = 1;
}

/** Few boxes around all marked blocks. No two of them overlap. */
function join(blocks, columns, rows) {
  let boxes = [];
  for (let y = 0; y < rows; y++) {
    for (let x = 0; x < columns; x++) {
      if (!blocks[y * columns + x]) continue;
      const x0 = x;
      while (x < columns && blocks[y * columns + x]) x++;
      const above = boxes.find(b => b.x0 === x0 && b.x1 === x && b.y1 === y);
      if (above) above.y1 = y + 1; else boxes.push({ x0, y0: y, x1: x, y1: y + 1 });
    }
  }
  const around = (a, b) => ({ x0: Math.min(a.x0, b.x0), y0: Math.min(a.y0, b.y0), x1: Math.max(a.x1, b.x1), y1: Math.max(a.y1, b.y1) });
  const size = b => (b.x1 - b.x0) * (b.y1 - b.y0), meet = (a, b) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
  for (;;) {
    let best = null;
    for (let i = 0; i < boxes.length; i++) {
      for (let j = i + 1; j < boxes.length; j++) {
        const more = meet(boxes[i], boxes[j]) ? -Infinity : size(around(boxes[i], boxes[j])) - size(boxes[i]) - size(boxes[j]);
        if (!best || more < best.more) best = { more, i, j };
      }
    }
    if (!best || (best.more > 2 && boxes.length <= MOST)) return boxes;
    const one = around(boxes[best.i], boxes[best.j]);
    boxes = boxes.filter((_, n) => n !== best.i && n !== best.j);
    boxes.push(one);
  }
}

/** The part of a box that lies in another, or null. */
export function overlap(a, b) {
  const x = Math.max(a.x, b.x), y = Math.max(a.y, b.y), w = Math.min(a.x + a.w, b.x + b.w) - x, h = Math.min(a.y + a.h, b.y + b.h) - y;
  return w > 0 && h > 0 ? { x, y, w, h } : null;
}

/** Takes what lies in a box out of a list of boxes, and gives it back. */
export function takeOut(todo, box) {
  const out = [];
  for (let n = todo.length; n-- > 0;) {
    const a = todo[n], one = overlap(a, box);
    if (!one) continue;
    out.push(one);
    const right = one.x + one.w, bottom = one.y + one.h;
    todo.splice(n, 1, ...[   // what is left above, below and on both sides
      { x: a.x, y: a.y, w: a.w, h: one.y - a.y }, { x: a.x, y: bottom, w: a.w, h: a.y + a.h - bottom },
      { x: a.x, y: one.y, w: one.x - a.x, h: one.h }, { x: right, y: one.y, w: a.x + a.w - right, h: one.h },
    ].filter(b => b.w > 0 && b.h > 0));
  }
  return out;
}

/** The same tiles in fewer boxes, for a painter who was away for several changes. What lies below the map is left out. */
export function together(all, height) {
  const boxes = [];
  for (const box of all) {
    let one = { ...box, h: Math.min(box.h, height - box.y) };
    if (one.h <= 0) continue;
    for (let i = 0; i < boxes.length;) {
      const b = boxes[i], x = Math.min(b.x, one.x), y = Math.min(b.y, one.y), w = Math.max(b.x + b.w, one.x + one.w) - x, h = Math.max(b.y + b.h, one.y + one.h) - y;
      if (w * h > b.w * b.h + one.w * one.h) { i++; continue; }
      one = { x, y, w, h };
      boxes.splice(i, 1);
      i = 0;
    }
    boxes.push(one);
  }
  return boxes;
}
