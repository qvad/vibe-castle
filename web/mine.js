// The mine of a project, below its hall. Stairs lead down to a gallery with a terminal for every command that runs.
// When they do not suffice, the gallery is dug on beside the hall, and then further ones above it.
import { G } from "./palette.js";
import { hashStr, mulberry32 } from "./names.js";
import { HALL, furnish, glyphOf } from "./plans.js";

const BELOW = 13;   // the row of the gallery below the hall, where the dwarves stand

/**
 * The parts of a mine in the order in which they are dug. The columns and rows are those of the hall: plans.js.
 * from, to: its columns. stand: the row where the dwarves stand. at: the left columns of its terminals, the one that is taken first in front. lamps: the columns of its lanterns.
 */
const PARTS = [{ from: -1, to: 16, stand: BELOW, at: [4, 11, 0, 15, 2, 13], lamps: [-1, 6, 10] }];
for (const stand of [BELOW, 10, 7, 4]) {
  PARTS.push(
    { from: -9, to: -2, stand, at: [-4, -6, -8], lamps: [-9], ladder: stand !== BELOW },
    { from: -16, to: -10, stand, at: [-11, -13, -15], lamps: [-16] },
    { from: -20, to: -17, stand, at: [-18, -20], lamps: [] },
  );
}

/** Columns and rows of a hall as places on the map. w: how many tiles wide the thing is. */
const grid = ({ side, bounds }) => ({ X: (c, w = 1) => side === "left" ? 22 + c : 62 - c - w, Y: r => bounds.y + r });

/** The stairs, and the light of every lantern that this mine may get one day. */
export function buildMine(world, hall, digs) {
  const { X, Y } = grid(hall), { col, row, h } = HALL.stairs, x = X(col, 3);
  hall.stairsX = x;
  furnish(world, "stairs", x, Y(row));
  for (let r = row; r < row + h; r++) {
    for (let i = 0; i < 3; i++) {
      const at = world.idx(x + i, Y(r));
      world.walkable[at] = i === 1 ? 1 : 0;   // between two stone rails
      world.roomKind[at] = "mine";
      world.roomProj[at] = hall.id;
      if (r >= HALL.h) world.earth[at] = 1;
    }
  }
  world.decor.push({ spr: "mine_mouth", x: x - 3 / 16, y: Y(HALL.h - 1) + 2 / 16, row: Y(HALL.h) + 1, over: true, hall: hall.id });
  for (const [dx, i] of [[-5 / 16, 0], [37 / 16, 2]]) {
    world.decor.push({ spr: "stair_lamp", x: x + dx, y: Y(row) - 1 - 2 / 16, row: Y(row), live: true, over: true, hall: hall.id });
    world.addLight(x + i + 0.5, Y(row) - 0.4, 6, hall.bounds, hall.id);
    world.torches.push({ x: x + i, y: Y(row), hall: hall.id });
  }
  for (const { stand, lamps } of PARTS) {
    const c = stand === BELOW ? 17 : -2, box = { x: Math.min(X(-22), X(c)), y: Y(stand - 2), w: c + 23, h: 4 };
    for (const at of lamps) world.addLight(X(at) + 0.5, Y(stand - 1) + 0.5, 6.5, box, hall.id);
  }
  for (let n = 0; n <= digs; n++) world.terminals.add(hall.id, digPart(world, hall, n));
}

/** Digs one part and gives its terminals. The same part always looks the same, whenever it is dug. */
function digPart(world, hall, n) {
  const { id, theme } = hall, { from, to, stand, at, lamps, ladder } = PARTS[n], { X, Y } = grid(hall), rng = mulberry32(hashStr(`${id}/${n}`));
  const earth = (c, r, walk = true) => {
    const x = X(c), y = Y(r);
    if (world.earth[world.idx(x, y)]) return;
    world.setTile(x, y, rng() < 0.2 ? G.COMMA : G.FDOT, "dgray", { walk, kind: "mine", proj: id });
    world.earth[world.idx(x, y)] = 1;
  };
  for (let c = from; c <= to; c++) {
    earth(c, stand - 1);
    earth(c, stand);
    if (stand !== BELOW) continue;
    earth(c, stand + 1);
    furnish(world, "rail", X(c), Y(stand + 1));
    if (c > from + 1 && c < to && !(n === 0 && c === 8)) hall.rooms.mine.push({ x: X(c), y: Y(stand + 1) });
  }
  if (n === 0) {
    hall.cartHome = X(8);
    world.setTile(X(8), Y(stand + 1), glyphOf("û"), "gray", { walk: false });
    furnish(world, "mine_heap", X(16), Y(stand + 1));
  }
  if (ladder) for (const r of [stand + 1, stand + 2]) {
    earth(-2, r);
    furnish(world, "ladder", X(-2), Y(r));
  }
  for (const c of lamps) {
    furnish(world, "mine_lantern", X(c), Y(stand - 1), { hall: id });
    world.torches.push({ x: X(c), y: Y(stand - 1), hall: id });
  }
  // The rock goes on behind the screen of a terminal. Its desk stands on the earth.
  const terminals = at.map(c => {
    const x = X(c, 2), y = Y(stand - 2);
    for (const i of [0, 1]) world.setTile(x + i, y + 1, G.H1, "dyellow", { walk: false });
    world.decor.push({ spr: "terminal_off", x, y, row: y + 1, hall: id });
    return { x, y, w: 2, h: 2, standX: x + 0.5, standY: Y(stand), face: 0 };
  });

  // Ore and gems in the rock around it
  const box = { x: Math.min(X(from), X(to)), y: Y(stand - 1), w: to - from + 1, h: stand === BELOW ? 3 : ladder ? 4 : 2 };
  hall.dug.push(box);
  for (let y = box.y - 1; y <= box.y + box.h; y++) {
    for (let x = box.x - 1; x <= box.x + box.w; x++) {
      if (!world.inBounds(x, y) || !world.isRock[world.idx(x, y)] || terminals.some(t => y === t.y && x >= t.x && x <= t.x + 1)) continue;
      const r = rng();
      if (r < 0.12) world.setTile(x, y, G.DIAMOND, theme.gem, { walk: false, rock: true, furn: "gem" });
      else if (r < 0.30) world.setTile(x, y, theme.oreGlyph, theme.ore, { walk: false, rock: true, furn: "ore" });
    }
  }
  return terminals;
}

/** The mine is dug further. Gives the new terminals, none when there is no rock left for it. */
export function growMine(world, project) {
  const hall = world.halls.get(project), info = world.projectInfo.get(project), n = (info?.digs ?? 0) + 1;
  if (!hall || !info || !PARTS[n]) return [];
  info.digs = n;
  world.decor = world.decor.slice();   // the painters look through the pieces again when the list is a new one
  const terminals = digPart(world, hall, n), { x, y, w, h } = hall.dug.at(-1);
  world.shadeRock();
  world.touch(x - 5, y - 5, w + 10, h + 10);
  return terminals;
}
