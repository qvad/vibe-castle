// The hall of a project: feng-shui workshops along the walls, a crested runner from the door, and stairs to the mine below.
import { GREAT } from "./commons.js";
import { hallPlan } from "./fengshui.js";
import { G } from "./palette.js";
import { buildMine, digsOf } from "./mine.js";
import { HALL, PIECES, columnOf, furnish, lay } from "./plans.js";

const HALL_THEMES = [
  { wall: "gray",    accent: "dyellow", ore: "yellow",  gem: "cyan",    oreGlyph: G.STAR },
  { wall: "dcyan",   accent: "cyan",    ore: "cyan",    gem: "magenta", oreGlyph: G.DIAMOND },
  { wall: "dyellow", accent: "orange",  ore: "orange",  gem: "yellow",  oreGlyph: G.STAR },
  { wall: "dblue",   accent: "blue",    ore: "blue",    gem: "cyan",    oreGlyph: G.DIAMOND },
  { wall: "dgreen",  accent: "green",   ore: "green",   gem: "yellow",  oreGlyph: G.STAR },
  { wall: "dred",    accent: "red",     ore: "orange",  gem: "magenta", oreGlyph: G.DIAMOND },
  { wall: "gray",    accent: "magenta", ore: "magenta", gem: "cyan",    oreGlyph: G.STAR },
];

const FLOOR_INK = { tools: "dgreen", forge: "dred", library: "dyellow", desk: "dgray", store: "gray", night: "dblue", bell: "orange" };

/**
 * The first row of the halls: their upper walls are the lower wall of the Great Hall and the rooms beside it.
 * The next row lies a hall, a mine of one gallery and a row of rock below, and further if a mine in this row is deeper.
 * Four halls stand in a row: two at the corridor, and an outer one behind each, which is reached through it.
 */
export const HALLS_Y = GREAT.y + GREAT.h - 1, HALL_STEP = 16, IN_ROW = 4;
const LEFT = { inner: 21, outer: 3 }, RIGHT = { inner: 44, outer: 62 };   // neighbours share a wall
const STOCK_INKS = ["dyellow", "gray", "orange", "cyan", "yellow"];

export function buildHall(world, info, orderIdx) {
  const rowIdx = (orderIdx / IN_ROW) | 0;
  const { y: top, h: step } = world.rows[rowIdx], side = orderIdx % 2 ? "right" : "left", outer = orderIdx % IN_ROW > 1;
  const pid = info.id, left = side === "left", dir = left ? -1 : 1, work = info.work || 0;
  const tier = work >= 80000 ? 3 : work >= 8000 ? 2 : 1;   // more work: a finer garden, and a longer mine
  const seedName = info.seed || pid;
  const plan = hallPlan(seedName, { context: info.context || 0, lines: info.lines || 0, tier });
  const no = plan.walls % HALL_THEMES.length, theme = HALL_THEMES[no];
  const box = { x: (left ? LEFT : RIGHT)[outer ? "outer" : "inner"], y: top, w: HALL.w, h: HALL.h };
  const col = columnOf(side, box), laneY = box.y + HALL.lane;
  const spot = ([c, r, face]) => ({ x: col(c), y: box.y + r, ...(face ? { face: -dir * face } : {}) });

  world.room(box, "hall", pid, String(no), theme.wall);
  const zone = (kind, x, y) => { const i = world.idx(x, y); world.roomKind[i] = kind; world.roomProj[i] = pid; };
  for (const [kind, [c0, c1, r0, r1]] of Object.entries(plan.zones)) {
    for (let c = c0; c <= c1; c++) for (let r = r0; r <= r1; r++) zone(kind, col(c), box.y + r);
  }
  const doorX = left ? box.x + box.w - 1 : box.x;
  world.setTile(doorX, laneY, G.DOOR, "dyellow", { walk: true, kind: "door", proj: pid, furn: "door_side" });

  for (const [kind, ink, name, c, r, w, h] of plan.floors) {
    const x = col(c, w), y = box.y + r;
    world.decor.push({
      spr: `floor_of_${name}`, x, y, row: y + h - 1, flip: !left, live: false, over: false, flat: true,
      hall: pid, sliceW: w, sliceH: h, trimDesk: name === "tools" || name === "desk",
    });
    for (let j = 0; j < h; j++) {
      for (let i = 0; i < w; i++) world.setTile(x + i, y + j, G.SHADE1, FLOOR_INK[name] || "dgray", { walk: true, alpha: 0.6 });
    }
    world.floors.push({ hall: pid, kind, ink, edge: `edge_of_${name}`, x, y, w, h });
  }

  // The runner through the middle
  for (let c = 0; c <= 16; c++) {
    const end = c === 0 || c === 16;
    lay(world, `runner${no}${end ? "_end" : ""}`, col(c), laneY, { flip: (c === 16) === left });
    world.setTile(col(c), laneY, G.SHADE1, theme.accent, { walk: true, alpha: 0.5 });
  }

  for (const [name, c, r] of plan.pieces) {
    const p = PIECES[name], px = col(c, p.w), py = box.y + r;
    furnish(world, name, px, py, { flip: !left, hall: pid });
    if (name === "lamp" || name === "mine_lantern") {
      world.addLight(px + 0.5, py + 0.45, name === "lamp" ? 5 : 4.5, box, pid);
      world.torches.push({ x: px, y: py, hall: pid });
    } else if (name === "nightstand") {
      world.addLight(px + 0.5, py + 0.5, 4, box, pid);
    } else if (name === "forge" || name === "fireplace") {
      const reach = { cold: 2.5, embers: 4, forge: 6, hearth: 8 }[plan.size.fire] || 6;
      world.addLight(px + p.w / 2, py + 1.4, reach, box, pid);
    }
  }

  const rooms = { hall: [], mine: [] };
  for (const [kind, list] of Object.entries(plan.places)) rooms[kind] = list.map(spot);
  for (const p of rooms.door) zone("door", p.x, p.y);
  for (let x = box.x + 1; x < box.x + box.w - 1; x++) {
    for (const y of [laneY, laneY + 1]) if (world.roomKind[world.idx(x, y)] === "hall") rooms.hall.push({ x, y });
  }

  // Its name stands in the middle of the top wall, the context of its agents at work at the end of it
  world.signs.push({ hall: pid, name: true, cx: box.x + (left ? 11.35 : 7.65), x: box.x + (left ? 4.6 : 0.9), y: box.y, w: 13.5 });
  world.signs.push({ hall: pid, context: true, cx: box.x + (left ? 2.9 : 16.1), x: box.x + (left ? 1 : 14.2), y: box.y, w: 3.8 });

  const stockCount = Math.min(9, Math.max(info.stockCount ?? 2, plan.size.crates));
  const hall = {
    id: pid, name: info.name, side, outer, step, rowIdx, tier, theme, rooms, bounds: box, dug: [],
    plan, seed: seedName, element: plan.element, fire: plan.size.fire,
    planSig: `${seedName}|${plan.size.cases}|${plan.size.fire}|${tier}`,
    pr: info.pr || null,
    label: String(info.name || pid).toUpperCase(),
    doorPos: { x: doorX, y: laneY, inX: doorX + dir },
    stock: { x: col(plan.rackAt, 3), y: box.y + 7 },
    deskBox: { x: col(plan.desk, 3), y: box.y + 1, w: 3 },
    aislePos: { x: col(plan.aisle), y: box.y + 1 },
    forgeBox: { x: col(plan.at.forge, plan.forgeW), y: box.y + 1, w: plan.forgeW },
    libBox: { x: col(plan.libC, plan.libW), y: box.y + 1, w: plan.libW },
    gardenBox: { x: col(plan.at.garden, 3), y: box.y + 7, w: 3 },
    bellBox: { x: col(plan.at.bell, 3), y: box.y + 7, w: 3 },
    bedBox: { x: col(plan.at.bed, 3), y: box.y + 7, w: 3 },
    leversBox: { x: col(plan.at.levers, 3), y: box.y + 1, w: 3 },
    stockCount,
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
