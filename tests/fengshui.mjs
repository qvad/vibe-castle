import assert from "node:assert/strict";
import { hallPlan, layout, sizes } from "../web/fengshui.js";
import { PIECES, HALL } from "../web/plans.js";

const names = Array.from({ length: 2000 }, (_, i) => `Synthetic hall ${i}`);
const workloads = [0, 60000, 200000].flatMap(context => [0, 1, 150, 2400].map(lines => ({ context, lines })));
const inside = (c, r) => c >= 0 && c < HALL.w - 2 && r > 0 && r < HALL.h - 1;
const key = (c, r) => `${c},${r}`;

function footprints(plan, name) {
  const solid = new Set(), occupied = new Set();
  const [forge, fireX] = plan.pieces.find(([p]) => p === "forge" || p === "fireplace");
  assert(plan.order.slice(0, 2).includes("desk") && plan.order[7] !== "bed", name);
  for (const [piece, c, r] of plan.pieces) {
    const p = PIECES[piece];
    assert(p, `${name}: missing ${piece}`);
    if (["garden2", "garden3", "bed_blue", "bed_green", "nightstand"].includes(piece)) {
      assert(c >= fireX + PIECES[forge].w || c + p.w <= fireX, name + ": water or bed under the fire");
    }
    for (let dr = 0; dr < p.h; dr++) for (let dc = 0; dc < p.w; dc++) {
      const x = c + dc, y = r + dr, k = key(x, y);
      assert(inside(x, y), `${name}: ${piece} footprint outside hall at ${k}`);
      assert(!occupied.has(k), `${name}: overlapping ${piece} at ${k}`);
      occupied.add(k);
      if (p.solid) solid.add(k);
      assert(!(x >= HALL.stairs.col && x < HALL.stairs.col + 3 && y >= HALL.stairs.row),
        `${name}: stair bay blocked by ${piece} at ${k}`);
      assert(y !== HALL.lane && y !== HALL.lane + 1, `${name}: runner blocked by ${piece} at ${k}`);
    }
  }
  for (const [piece, c] of plan.pieces) {
    if (piece === "bed_blue" || piece === "bed_green") assert(c < 7, name + ": bed across staircase");
    if (piece === "belfry") assert(c >= 10, name + ": bell across staircase");
    if (piece === "bookcase") assert(c + PIECES[piece].w < fireX || fireX + PIECES[forge].w < c,
      name + ": bookcase and fire have no gap");
  }
  const desk = plan.pieces.find(([piece]) => piece === "desk_long");
  assert(plan.aisle === desk[1] - 1 || plan.aisle === desk[1] + PIECES.desk_long.w,
    name + ": desk gap is not beside desk");
  for (let r = 2; r <= HALL.lane; r++) assert(!occupied.has(key(plan.aisle, r)), name + ": blocked desk aisle");
  return solid;
}

function reachable(plan, solid) {
  const desk = plan.pieces.find(([piece]) => piece === "desk_long");
  assert(desk, "missing desk_long");
  const target = key(desk[1] + 1, 2), start = key(16, HALL.lane);
  const queue = [[16, HALL.lane]], seen = new Set([start]);
  for (let i = 0; i < queue.length; i++) {
    const [c, r] = queue[i];
    if (key(c, r) === target) return true;
    for (const [dc, dr] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const x = c + dc, y = r + dr, k = key(x, y);
      if (!inside(x, y) || seen.has(k) || solid.has(k)) continue;
      seen.add(k); queue.push([x, y]);
    }
  }
  return false;
}

assert.deepEqual([0, 59999, 60000, 199999, 200000].map(context => sizes({ context }).cases), [1, 1, 2, 2, 3]);
assert.deepEqual([0, 1, 149, 150, 799, 800].map(lines => sizes({ lines }).fire),
  ["cold", "embers", "embers", "forge", "forge", "hearth"]);
assert.deepEqual([-1, 0, 1, 150, 151, 1200, 1201, 1350, 1900].map(lines => sizes({ lines }).crates),
  [0, 0, 1, 1, 2, 8, 9, 9, 9]);
assert.deepEqual(layout(" Café  "), layout("Cafe\u0301"));
assert.notDeepEqual(layout("Chart the tides").floors, layout("Map the mines").floors);

// A mat starts at the first occupied column and ends at the last (including reading chairs).
function checkMats(plan, name) {
  for (const [kind, items] of [["library", ["bookcase", "armchair"]], ["forge", ["forge", "fireplace"]]]) {
    const furniture = plan.pieces.filter(([piece]) => items.includes(piece));
    const start = Math.min(...furniture.map(([, c]) => c));
    const end = Math.max(...furniture.map(([piece, c]) => c + (piece === "armchair" ? 2 : PIECES[piece].w)));
    const floor = plan.floors.find(([key]) => key === kind);
    assert.deepEqual(floor, [kind, start, 1, end - start], name + ": " + kind + " footprint");
    if (kind === "library") assert.equal(end - start, 2 * Math.max(plan.size.cases, plan.crew.readers));
  }
}

for (const name of names) {
  const first = layout(name);
  const shelves = layout(name, { context: 200000 }).pieces.filter(([p]) => p === "bookcase");
  for (const data of workloads) {
    const plan = layout(name, data);
    assert.deepEqual(layout(name, data), plan, name + ": repeated result");
    for (const field of ["order", "at", "element", "aisle", "desk", "rackAt"]) {
      assert.deepEqual(plan[field], first[field], name + ": " + field + " across workloads");
    }
    checkMats(plan, name);
    assert.deepEqual(plan.pieces.filter(([p]) => p === "bookcase"), shelves.slice(0, plan.size.cases),
      name + ": a shelf moved as the library grew");
    assert(reachable(plan, footprints(plan, name)), name + ": desk seat unreachable");
  }
}
console.log("ok:", names.length, "synthetic names,", workloads.length, "workloads");

for (const name of names.slice(0, 50)) {
  const first = layout(name);
  const slots = layout(name, { context: 200000 }).pieces.filter(([p]) => p === "bookcase").map(([, c]) => c);
  for (let readers = 0; readers <= 3; readers++) for (let workers = 0; workers <= 3; workers++) {
    for (let sleepers = 0; sleepers <= 2; sleepers++) for (const context of [0, 60000, 200000]) {
      const plan = layout(name, { readers, workers, sleepers, context, lines: 900 });
      assert.deepEqual(plan.crew, { readers, workers, sleepers });
      assert.deepEqual(plan.at, first.at);
      assert.deepEqual(plan.pieces.filter(([p]) => p === "armchair"), slots.slice(0, readers).map(c => ["armchair", c, 3]));
      assert.equal(plan.pieces.filter(([p]) => p === "stool").length, Number(workers === 3));
      checkMats(plan, name);
      assert(reachable(plan, footprints(plan, name)), name);
    }
  }
}
console.log("ok: 50 names, all 48 crew combinations at all 3 library sizes");

// Live castle hallPlan: verify all 7 workshop floors hold the first 3 places, no overlaps, and EVERY work spot is reachable from the door.
function reachableSet(solid) {
  const start = key(16, HALL.lane), queue = [[16, HALL.lane]], seen = new Set([start]);
  for (let i = 0; i < queue.length; i++) {
    const [c, r] = queue[i];
    for (const [dc, dr] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const x = c + dc, y = r + dr, k = key(x, y);
      if (!inside(x, y) || seen.has(k) || solid.has(k)) continue;
      seen.add(k); queue.push([x, y]);
    }
  }
  return seen;
}

for (const name of names.slice(0, 200)) {
  for (const opts of [{ context: 0, lines: 0, tier: 1 }, { context: 120000, lines: 300, tier: 2 }, { context: 250000, lines: 1200, tier: 3 }]) {
    const plan = hallPlan(name, opts);
    const solid = footprints(plan, name);
    const reached = reachableSet(solid);
    for (const [kind, , , fc, fr, fw, fh] of plan.floors) {
      const spots = plan.places[kind];
      assert(spots.length >= 3, `${name}: ${kind} needs >=3 spots`);
      for (const [sc, sr] of spots) {
        assert(!solid.has(key(sc, sr)), `${name}: ${kind} spot (${sc},${sr}) is solid`);
        assert(reached.has(key(sc, sr)), `${name}: ${kind} spot (${sc},${sr}) unreachable from door`);
      }
      for (const [sc, sr] of spots.slice(0, 3)) {
        assert(sc >= fc && sc < fc + fw && sr >= fr && sr < fr + fh, `${name}: ${kind} spot (${sc},${sr}) outside floor`);
      }
    }
  }
}
console.log("ok: 200 live hall plans across 3 tiers/workloads (all spots reachable)");
