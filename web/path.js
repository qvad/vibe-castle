// Where a dwarf goes, and his way there: a breadth-first search on the grid, and one tile for each dwarf.
import { hashStr } from "./names.js";
import { commandKey } from "./terminals.js";
import { JOB_ROOM } from "./palette.js";

const TWO_HOURS = 2 * 3600 * 1000;

export function findPath(world, sx, sy, gx, gy, maxSteps = 0) {
  const w = world.width, h = world.height;
  const limit = maxSteps > 0 ? maxSteps : w * h;
  sx = Math.max(0, Math.min(w - 1, Math.round(sx)));
  sy = Math.max(0, Math.min(h - 1, Math.round(sy)));
  gx = Math.max(0, Math.min(w - 1, Math.round(gx)));
  gy = Math.max(0, Math.min(h - 1, Math.round(gy)));
  if (sx === gx && sy === gy) return [];
  if (!world.isWalkable(gx, gy)) return [];

  const total = w * h;
  const start = sy * w + sx;
  const goal = gy * w + gx;
  const prev = new Int32Array(total);
  prev.fill(-1);
  const queue = new Int32Array(total);
  let head = 0, tail = 0;
  queue[tail++] = start;
  prev[start] = start;

  const dirs = [-1, 1, -w, w];
  let visited = 0;
  let found = false;

  while (head < tail && visited < limit) {
    const cur = queue[head++];
    visited++;
    if (cur === goal) {
      found = true;
      break;
    }
    const cx = cur % w;
    for (let i = 0; i < 4; i++) {
      const next = cur + dirs[i];
      if (next < 0 || next >= total) continue;
      if (i === 0 && cx === 0) continue;
      if (i === 1 && cx === w - 1) continue;
      if (prev[next] !== -1) continue;
      if (!world.walkable[next]) continue;
      prev[next] = cur;
      queue[tail++] = next;
    }
  }

  if (!found) return [];

  const path = [];
  let cur = goal;
  while (cur !== start) {
    path.push({ x: cur % w, y: (cur / w) | 0 });
    cur = prev[cur];
  }
  path.reverse();
  return path;
}

/** The first free place of a list, looking from the place number from on. */
function pickSpot(spots, takenSet, from = 0) {
  if (!spots || !spots.length) return null;
  const n = spots.length;
  const off = Math.abs(from) % n;
  for (let i = 0; i < n; i++) {
    const p = spots[(off + i) % n];
    const key = (p.y << 10) | p.x;
    if (!takenSet.has(key)) {
      takenSet.add(key);
      return p;
    }
  }
  return spots[off];
}

export function nearestWalkable(world, x, y) {
  x = Math.max(0, Math.min(world.width - 1, Math.round(x)));
  y = Math.max(0, Math.min(world.height - 1, Math.round(y)));
  if (world.isWalkable(x, y)) return { x, y };
  for (let r = 1; r <= 12; r++) {
    for (let dy = -r; dy <= r; dy++) {
      for (let dx = -r; dx <= r; dx++) {
        if (Math.abs(dx) !== r && Math.abs(dy) !== r) continue;
        const nx = x + dx, ny = y + dy;
        if (world.isWalkable(nx, ny)) return { x: nx, y: ny };
      }
    }
  }
  return world.gateSpot;
}

/** The tiles where somebody stands or to which he is on his way. */
export function takenSpots(units, skipId = null) {
  const taken = new Set();
  for (const u of units.values()) {
    if (u.id === skipId) continue;
    const dest = u.path.at(-1) || u;
    taken.add((Math.round(dest.y) << 10) | Math.floor(dest.x));
    taken.add((Math.round(dest.y) << 10) | Math.round(dest.x));
  }
  return taken;
}

/** The room where his job is done, or null: he stays where he is. */
function desiredRoom(sim, u) {
  if (u.status === "waiting" || (u.status === "stopped" && sim.world.halls.has(u.project))) return { project: u.project, kind: "door" };
  if (u.status === "failed") return { project: null, kind: "infirmary" };
  if (sim.stillWorks(u)) {
    const job = sim.jobOf(u);
    if (job && (job.k === "say" || job.stay)) return null;
    if (job && job.k === "search") return { project: u.project, kind: "search" };
    return { project: u.project, kind: (job && JOB_ROOM[job.k]) || "desk" };
  }
  const asleep = (u.status === "done" || u.status === "queued") && sim.simTime - (u.since || sim.simTime) > TWO_HOURS;
  return { project: null, kind: asleep ? "dormitory" : "great" };
}

export function chooseTarget(sim, u, taken) {
  const want = desiredRoom(sim, u), world = sim.world;
  if (!want) return null;
  if (want.kind === "mine") {
    const con = world.terminals.of(commandKey(u, sim.jobOf(u)));
    if (con && world.isWalkable(Math.floor(con.standX), con.standY)) {
      taken.add((con.standY << 10) | Math.round(con.standX));
      taken.add((con.standY << 10) | con.standX);
      return { x: con.standX, y: con.standY, face: con.face };
    }
  }
  // The lists of the rooms begin with their best places. In the mine every wall is as good as the next.
  return pickSpot(world.getRoomSpots(want.project, want.kind), taken, want.kind === "mine" ? hashStr(u.id) : 0);
}

/** Sends him to the place of what he does now, unless he is there already. */
export function routeUnit(sim, u) {
  const want = desiredRoom(sim, u);
  if (!want) return;
  const room = sim.world.getRoom(Math.round(u.x), Math.round(u.y)), kind = want.kind === "search" ? "library" : want.kind;
  if (kind === "mine") {
    const con = sim.world.terminals.of(commandKey(u, sim.jobOf(u))), dest = u.path.at(-1) || u;
    if (con && dest.x === con.standX && dest.y === con.standY) return;
  } else if (room && room.kind === kind && (want.project === null || room.project === want.project) && u.path.length === 0) return;
  const target = chooseTarget(sim, u, takenSpots(sim.activeUnits, u.id));
  if (target) setPath(sim.world, u, target);
}

/** Puts him on a tile. There he looks at what he works with. */
export function place(u, { x, y, face }) {
  u.x = x; u.y = y; u.path = [];
  u.facing = face || u.facing;
}

/** The farther, the faster: he is there within two seconds. */
export function setPath(world, u, target) {
  const start = nearestWalkable(world, u.x, u.y);
  const path = findPath(world, start.x, start.y, Math.floor(target.x), target.y);
  if (start.x !== u.x || start.y !== u.y) path.unshift(start);
  if (!Number.isInteger(target.x)) path.push(target);
  if (path.length === 0) { place(u, target); return; }
  u.face = target.face || 0;
  u.path = path;
  u.speed = Math.max(9, path.length / 1.35);
}
