// The hall of a project: workshops along the walls, a runner from the door on, and the stairs to the mine below it.
import { GREAT } from "./commons.js";
import { G } from "./palette.js";
import { buildMine, digsOf } from "./mine.js";
import { HALL, HALL_FLOORS, HALL_PLACES, HALL_PLAN, HALL_ZONES, PIECES, columnOf, furnish, lay } from "./plans.js";

const HALL_THEMES = [
  { wall: "gray",    accent: "dyellow", ore: "yellow",  gem: "cyan",    oreGlyph: G.STAR },
  { wall: "dcyan",   accent: "cyan",    ore: "cyan",    gem: "magenta", oreGlyph: G.DIAMOND },
  { wall: "dyellow", accent: "orange",  ore: "orange",  gem: "yellow",  oreGlyph: G.STAR },
  { wall: "dblue",   accent: "blue",    ore: "blue",    gem: "cyan",    oreGlyph: G.DIAMOND },
  { wall: "dgreen",  accent: "green",   ore: "green",   gem: "yellow",  oreGlyph: G.STAR },
  { wall: "dred",    accent: "red",     ore: "orange",  gem: "magenta", oreGlyph: G.DIAMOND },
  { wall: "gray",    accent: "magenta", ore: "magenta", gem: "cyan",    oreGlyph: G.STAR },
];

/**
 * The first row of the halls: their upper walls are the lower wall of the Great Hall and the rooms beside it.
 * The next row lies a hall, a mine of one gallery and a row of rock below, and further if a mine in this row is deeper.
 * Four halls stand in a row: two at the corridor, and an outer one behind each, which is reached through it.
 */
export const HALLS_Y = GREAT.y + GREAT.h - 1, HALL_STEP = 16, IN_ROW = 4;
const LEFT = { inner: 21, outer: 3 }, RIGHT = { inner: 44, outer: 62 };   // neighbours share a wall
const STOCK_INKS = ["dyellow", "gray", "orange", "cyan", "yellow"];

export function buildHall(world, info, orderIdx) {
  const { y: top, h: step } = world.rows[(orderIdx / IN_ROW) | 0], side = orderIdx % 2 ? "right" : "left", outer = orderIdx % IN_ROW > 1;
  const pid = info.id, left = side === "left", dir = left ? -1 : 1;
  const no = orderIdx % HALL_THEMES.length, theme = HALL_THEMES[no], work = info.work || 0;
  const tier = work >= 80000 ? 3 : work >= 8000 ? 2 : 1;   // more work: a finer garden, and a longer mine
  const box = { x: (left ? LEFT : RIGHT)[outer ? "outer" : "inner"], y: top, w: HALL.w, h: HALL.h };
  const col = columnOf(side, box), laneY = box.y + HALL.lane;
  const spot = ([c, r, face]) => ({ x: col(c), y: box.y + r, ...(face ? { face: -dir * face } : {}) });

  world.room(box, "hall", pid, String(no), theme.wall);
  const zone = (kind, x, y) => { const i = world.idx(x, y); world.roomKind[i] = kind; world.roomProj[i] = pid; };
  for (const [kind, [c0, c1, r0, r1]] of Object.entries(HALL_ZONES)) {
    for (let c = c0; c <= c1; c++) for (let r = r0; r <= r1; r++) zone(kind, col(c), box.y + r);
  }
  const doorX = left ? box.x + box.w - 1 : box.x;
  world.setTile(doorX, laneY, G.DOOR, "dyellow", { walk: true, kind: "door", proj: pid, furn: "door_side" });

  for (const [kind, ink, name, c, r] of HALL_FLOORS) {
    const { w, h } = PIECES[`floor_of_${name}`], x = col(c, w), y = box.y + r;
    furnish(world, `floor_of_${name}`, x, y, { flip: !left });
    world.floors.push({ hall: pid, kind, ink, edge: `edge_of_${name}`, x, y, w, h });
  }

  // The runner through the middle
  for (let c = 0; c <= 16; c++) {
    const end = c === 0 || c === 16;
    lay(world, `runner${no}${end ? "_end" : ""}`, col(c), laneY, { flip: (c === 16) === left });
    world.setTile(col(c), laneY, G.SHADE1, theme.accent, { walk: true, alpha: 0.5 });
  }

  for (const [name, c, r] of HALL_PLAN) {
    const p = name === "garden" ? `garden${tier}` : name;
    furnish(world, p, col(c, PIECES[p].w), box.y + r, { flip: !left, hall: pid });
    if (name !== "lamp") continue;
    world.addLight(col(c) + 0.5, box.y + r + 0.4, 5, box, pid);
    world.torches.push({ x: col(c), y: box.y + r, hall: pid });
  }
  world.addLight(col(6) + 0.5, box.y + 2.4, 6, box, pid);   // the fire of the forge

  const rooms = { hall: [], mine: [] };
  for (const [kind, list] of Object.entries(HALL_PLACES)) rooms[kind] = list.map(spot);
  for (const p of rooms.door) zone("door", p.x, p.y);
  for (let x = box.x + 1; x < box.x + box.w - 1; x++) {
    for (const y of [laneY, laneY + 1]) if (world.roomKind[world.idx(x, y)] === "hall") rooms.hall.push({ x, y });
  }

  // Its name stands in the middle of the top wall, the context of its agents at work at the end of it
  world.signs.push({ hall: pid, name: true, cx: box.x + (left ? 11.35 : 7.65), x: box.x + (left ? 4.6 : 0.9), y: box.y, w: 13.5 });
  world.signs.push({ hall: pid, context: true, cx: box.x + (left ? 2.9 : 16.1), x: box.x + (left ? 1 : 14.2), y: box.y, w: 3.8 });

  const hall = {
    id: pid, name: info.name, side, outer, step, tier, theme, rooms, bounds: box, dug: [],
    label: String(info.name || pid).toUpperCase(),
    doorPos: { x: doorX, y: laneY, inX: doorX + dir },
    stock: { x: col(0, 3), y: box.y + 7 },
    stockCount: info.stockCount || 2,
  };
  world.halls.set(pid, hall);
  info.digs = digsOf(info);
  buildMine(world, hall, info.digs);
  drawStock(world, hall);
}

/** The letters of the blocks on the rack: six signs for nine blocks, the lower shelf first. */
function drawStock(world, hall) {
  const { x, y } = hall.stock;
  for (let k = 0; k < 6; k++) {
    const full = hall.stockCount >= Math.ceil((k + 1) * 1.5);
    world.setTile(x + (k % 3), y + 1 - ((k / 3) | 0), full ? G.CRATE : G.H1, full ? STOCK_INKS[k % 5] : "dyellow", { walk: false });
  }
}

export function addStockpileBlock(world, projectId) {
  const hall = world.halls.get(projectId);
  if (!hall) return;
  hall.stockCount = Math.min(9, hall.stockCount + 1);
  const info = world.projectInfo.get(projectId);
  if (info) info.stockCount = hall.stockCount;
  drawStock(world, hall);
  world.touch(hall.stock.x, hall.stock.y - 1, 3, 3);
}
