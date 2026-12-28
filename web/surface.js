// The land above the castle. The brook continues under both the bridge and the wheel.
import { G } from "./palette.js";
import { fmtElapsed } from "./names.js";

export const BRIDGE = { x: 40, y: 3, w: 4, h: 4 };
export const DEPOT = { x: 25, y: 6, w: 9, h: 4 };
export const BANNERS = [5, 17, 29, 39, 44, 54, 66, 78];
export const SLITS = [8, 14, 25, 33, 50, 58, 69, 75];
const cargo = ["crate", "crate_iron", "sack", "barrel", null, "sack", null, "barrel", "crate"];
export const nextTask = car => "NEXT TASK " + (car.dt <= 0 ? "NOW" : fmtElapsed(car.dt));

function stream(world) {
  // Overlapping turns are one body of water, including the tile at the western bend.
  const reaches = [
    [55, 1, 29, 2], [53, 1, 2, 5], [19, 4, 34, 2], [18, 3, 1, 3], [0, 3, 18, 2],
  ];
  for (const [x, y, w, h] of reaches) {
    world.places.push({ id: "brook", x, y, w, h });
    for (let i = x; i < x + w; i++) for (let j = y; j < y + h; j++) {
      world.brook.push({ x: i, y: j });
      world.setTile(i, j, G.WATER, i >= 53 && i <= 54 ? "cyan" : "blue", { furn: "water" });
    }
  }
}

function highway(world) {
  for (let x = 0; x < 40; x++) {
    world.road.push({ x, y: 7 });
    for (const y of [7, 8]) world.setTile(x, y, G.FDOT, "dyellow", { walk: true, furn: "road" });
  }
  for (let y = 0; y <= 12; y++) for (let x = 40; x <= 43; x++) {
    const bridge = y >= BRIDGE.y && y < BRIDGE.y + BRIDGE.h;
    const rail = bridge && (x === 40 || x === 43);
    const glyph = rail ? G.V2 : bridge ? G.H1 : y === 9 ? G.H2 : y === 10 ? 31 : G.MIDDOT;
    world.setTile(x, y, glyph, y >= 9 ? "gray" : "dyellow", {
      walk: true, kind: y >= 10 ? "corridor" : "surface", furn: bridge ? "bridge" : "road",
    });
  }
  for (let x = 25; x <= 33; x++) {
    const item = cargo[x - 25];
    world.setTile(x, 6, G.H2, "orange", { furn: "awning" });
    world.setTile(x, 7, G.MIDDOT, "dyellow", { walk: true, furn: "platform" });
    world.setTile(x, 8, G.H1, "dyellow", { walk: true, furn: "platform" });
    world.setTile(x, 9, item === "barrel" ? G.BARREL : item === "sack" ? G.SPADE : item ? G.CRATE : G.H1,
      "orange", { furn: item || "platform" });
    world.depotSpots.push({ x, y: 8 });
  }
  world.setTile(33, 7, G.TORCH, "yellow", { walk: true, furn: "lantern" });
}

function castle(world) {
  world.gateSpot = { x: 41, y: 12 };
  world.towers = [];
  for (const left of [0, 21, 37]) for (const x of [left, 81 - left]) {
    const y = left === 37 ? 8 : 9;
    world.towers.push({ x, y, w: 3, h: 13 - y });
    if (y === 9) world.places.push({ id: "wall", x, y, w: 3, h: 1 });
  }
  for (const x of [0, 47]) world.places.push({ id: "wall", x, y: 10, w: 37, h: 3 });
  for (let x = 0; x < world.width; x++) {
    if (x >= 40 && x <= 43) continue;
    const tower = world.towers.find(a => x >= a.x && x < a.x + a.w);
    const top = tower?.y ?? 10;
    for (let y = top; y <= 12; y++) {
      const middle = tower && x === tower.x + 1;
      const flag = middle && y === 8, banner = BANNERS.includes(x) && y === 11;
      const slit = tower ? (top === 8 ? !middle && y === 10 : middle && y === 11) : SLITS.includes(x) && y === 11;
      let glyph = y === 12 ? G.H2 : G.SHADE2;
      if (y === top) glyph = middle || !tower && Math.min(x, 83 - x) % 2 ? G.LOWER : G.BLOCK;
      if (slit) glyph = G.V2;
      if (flag) glyph = x < 42 ? 16 : 17;
      if (banner) glyph = 31;
      world.setTile(x, y, glyph, flag || banner ? "red" : slit || y === 12 ? "dgray" : "gray",
        { kind: null, furn: tower ? "tower" : "ashlar" });
    }
  }
  for (const x of [11, 31, 38, 45, 52, 72]) {
    world.setTile(x, 11, G.TORCH, "yellow", { kind: null, furn: "sconce" });
    world.torches.push({ x, y: 11 });
  }
}

export function buildSurface(world, rng) {
  const grass = [G.COMMA, G.DOT, G.TICK, G.FDOT, G.MIDDOT];
  const plants = ["flower0", "flower1", "stones", "grass_tuft", "grass_tuft"];
  for (let y = 0; y < 10; y++) for (let x = 0; x < world.width; x++) {
    const furn = rng() < 0.15 ? plants[Math.floor(rng() * plants.length)] : null;
    world.setTile(x, y, grass[Math.floor(rng() * grass.length)], "dgreen", { walk: true, kind: "surface", furn });
  }
  world.places.push({ id: "gate", x: 37, y: 8, w: 10, h: 5 }, { id: "bridge", ...BRIDGE }, { id: "depot", ...DEPOT });
  stream(world);
  highway(world);
  castle(world);

  // Staggered stands with clearings beside the road and the two banks.
  const groves = [[1,0,5], [9,1,3], [14,0,4], [22,0,3], [29,1,4], [36,0,3],
    [1,6,3], [11,6,2], [21,3,2], [33,3,3], [48,7,3], [52,8,2],
    [57,0,3], [66,0,5], [76,0,2], [80,0,4], [56,3,3], [63,3,2], [75,3,3]];
  if (!world.works) groves.push([46,1,5], [50,3,3], [56,6,4], [64,8,4], [69,4,5], [74,7,5], [80,5,4]);
  for (const [x, y, count] of groves) for (let i = 0; i < count; i++) {
    const row = y === 0 && x < 40 && i % 2 ? 1 : y;
    const type = [0, 0, 1, 2, 3, 5][Math.floor(rng() * 6)];
    if (!world.isWalkable(x + i, row)) continue;
    world.setTile(x + i, row, type === 2 ? G.TREE_PINE : type % 2 ? G.SPADE : G.CLUB,
      type === 1 ? "dgreen" : "green", { furn: "tree" + type });
  }
}

// Compact CP437 lettering leaves the waterline and the wheel unobstructed.
export function textBoard(ctx, drawer, r, x, y, span, parts) {
  const t = r.tile, size = Math.max(8, Math.floor(t / 16) * 8);
  const count = parts.reduce((sum, [s]) => sum + s.length, 0);
  const limit = t < 16 ? count : Math.floor(span * t / size);   // seen from far away, a board is as wide as its words
  const length = Math.min(limit, count);
  const left = Math.round(x * t - r.camX - length * size / 2), top = y * t - r.camY;
  if (left >= r.viewW || left + length * size < 0 || top + t < 0) return;
  ctx.fillStyle = "#07080a";
  ctx.fillRect(left, top, length * size, t);
  let i = 0;
  for (const [text, color] of parts) for (const ch of text) {
    if (i >= length) return;
    const code = ch === "…" || count > length && i === length - 1 ? G.GT : ch.charCodeAt(0);
    ctx.drawImage(drawer.atlas.get(color), (code < 128 ? code : G.QUEST) * 8, 0, 8, 8,
      left + i * size, top + (t - size) / 2, size, size);
    i++;
  }
}
