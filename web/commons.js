// The rooms that all projects share: the Great Hall with its feast tables and the barrels of the limits, the dormitory, the infirmary, the builders' room.
import { G } from "./palette.js";
import { aheadOf, leftOf, providerOf } from "./names.js";
import { furnish, lay } from "./plans.js";

/** The Great Hall, its interior from x 22 to 61. The right half is the mirror image of the left half. */
export const GREAT = { x: 21, y: 13, w: 42, h: 11 };
export const DORM = { x: 2, y: 13, w: 20, h: 11 };
/** The builders have the near part of the right wing, so that they are out of the door at once. The sick lie behind it, away from the noise. */
export const LODGE = { x: 62, y: 13, w: 9, h: 11 };
export const INFIRMARY = { x: 70, y: 13, w: 12, h: 11 };
/** Where the racks of the limits stand. The ones beside the way in are filled first. */
const RACKS = [34, 45, 23, 56];

const mirror = (x, w) => 84 - x - w;

function pair(world, name, x, y, w = 1) {
  furnish(world, name, x, y);
  furnish(world, name, mirror(x, w), y, { flip: true });
}

function lamps(world, room, spots, { reach = 5.5, name = "lamp" } = {}) {
  for (const [x, y] of spots) {
    const top = y + (name === "lamp" ? 0 : -1);
    furnish(world, name, x, y);
    world.addLight(x + 0.5, top + 0.4, reach, room);
    world.torches.push({ x, y });
  }
}

export function buildCommons(world) {
  // The Great Hall comes last, so that the walls between it and its neighbours are its own
  world.room(DORM, "dormitory", null, "dorm", "dblue");
  world.room(INFIRMARY, "infirmary", null, "infirm", "dred");
  world.room(LODGE, "lodge", null, "0", "dyellow");
  world.room(GREAT, "great", null, "great", "dyellow");
  const open = (x, y) => world.setTile(x, y, G.FDOT, "dgray", { walk: true, kind: "great", proj: null });
  for (let x = 40; x <= 43; x++) { open(x, GREAT.y); open(x, GREAT.y + GREAT.h - 1); }
  for (let y = 17; y <= 19; y++) { open(21, y); open(62, y); world.setTile(70, y, G.FDOT, "dgray", { walk: true, kind: "lodge", proj: null }); }

  buildDormitory(world);
  buildLodge(world);
  buildInfirmary(world);
  buildGreatHall(world);
}

function buildGreatHall(world) {
  for (let y = 13; y <= 23; y++) lay(world, `carpet_wide_${y === 13 ? "top" : y === 23 ? "end" : "mid"}`, 40, y);
  pair(world, "rug_green", 29, 16, 4);
  pair(world, "plant_red", 22, 14);
  pair(world, "banner_red", 28, 14);
  pair(world, "fireplace", 29, 14, 4);
  pair(world, "banner_blue", 33, 14);
  pair(world, "statue", 39, 14);
  for (const x of [31, 53]) world.addLight(x, 15.2, 7, GREAT);
  // Two armchairs and two places on the rug before each fire
  for (const x of [29, 51]) {
    furnish(world, "armchair", x, 16);
    furnish(world, "armchair", x + 3, 16, { flip: true });
  }
  // Two feast tables in each half, with chairs behind and stools in front of them
  for (const x of [23, 32, 45, 54]) {
    for (let i = 0; i < 7; i++) {
      furnish(world, "chair_high", x + i, 19);
      furnish(world, "stool", x + i, 21);
    }
    furnish(world, "table_feast", x, 20);
  }
  lamps(world, GREAT, [[22, 20], [39, 20], [44, 20], [61, 20]]);

  // The places at the fire first, then the tables from the middle outwards
  for (const [x, face] of [[32, -1], [51, 1], [29, 1], [54, -1]]) world.greatSpots.push({ x, y: 16, face });
  for (const x of [30, 53, 31, 52]) world.greatSpots.push({ x, y: 17 });
  for (const x of [32, 45, 23, 54]) for (let i = 0; i < 7; i++) world.greatSpots.push({ x: x + i, y: 19 }, { x: x + i, y: 21 });
}

function buildDormitory(world) {
  furnish(world, "rug_blue", 5, 17);
  let n = 0;
  for (const y of [14, 16, 20, 22]) {
    for (const x0 of [3, 13]) {
      for (let x = x0; x < x0 + 8; x++) {
        furnish(world, `bunk${n++ % 3}`, x, y);
        world.dormSpots.push({ x, y });
      }
    }
    n++;
  }
  lamps(world, DORM, [[11, 22], [12, 22]], { reach: 6.5, name: "lamp_back" });
  world.signs.push({ heads: "dormitory", ink: "blue", glyph: "z", picture: "sign_bed", cx: 12, x: 10, y: 13, w: 4 });
}

/** Where the builders wait for the next hall: their bench with hats and plans, a fire, a table, and what they build with. */
function buildLodge(world) {
  furnish(world, "workbench", 63, 14);
  furnish(world, "fireplace", 66, 14);
  world.addLight(68, 15.2, 7, LODGE);
  furnish(world, "rug_green", 66, 16);
  furnish(world, "timber_stack", 63, 21);
  furnish(world, "crew_table", 67, 21);   // one tile stays free beside it, for the way to the stools
  world.addLight(68.5, 21, 5.5, LODGE);
  for (const x of [67, 69]) furnish(world, "chair_high", x, 20);
  for (const x of [67, 69]) furnish(world, "stool", x, 22);
  // The first four places are apart from each other. They keep out of the way from the Great Hall to the hospital.
  world.lodgeSpots.push({ x: 67, y: 16, face: 1 }, { x: 64, y: 16, face: -1, bench: true }, { x: 69, y: 20, face: -1 }, { x: 67, y: 22, face: 1 },
    { x: 69, y: 16, face: -1 }, { x: 65, y: 16, face: -1, bench: true }, { x: 67, y: 20, face: 1 }, { x: 69, y: 22, face: -1 });
}

function buildInfirmary(world) {
  furnish(world, "cross_rug", 74, 17);
  furnish(world, "medicine", 75, 14);
  furnish(world, "healer", 74, 21);
  for (const x of [71, 73, 78, 80, 72, 79]) {
    for (const y of [14, 21]) {
      furnish(world, "cot", x, y);
      world.infirmarySpots.push({ x, y });
    }
  }
  lamps(world, INFIRMARY, [[74, 14], [77, 14]]);
  world.addLight(76, 19, 7, INFIRMARY);
  world.signs.push({ heads: "infirmary", ink: "green", glyph: "+", picture: "sign_cross", cx: 76, x: 74, y: 13, w: 4 });
}

/** What the barrels show. They are drawn anew when it changes, also by time alone: the pace goes on. */
export const limitsKey = world => JSON.stringify(world.limits.map(l => [l.name, leftOf(l).pct, l.burn || 0, Math.round(aheadOf(l, world.clock()) / 10)]));

/** The barrels that show what is left of the limits, and red ones for what was used ahead of pace. A place without a limit holds the larder of the Great Hall. */
export function drawLimits(world) {
  world.limitsDrawn = limitsKey(world);
  world.kegs = [];
  world.rackSigns = [];
  world.places = world.places.filter(p => p.id !== "racks");
  const racks = world.hideLimits ? [] : world.racks;
  RACKS.forEach((x, slot) => {
    const lim = racks[slot];
    if (!lim) { furnish(world, "larder", x, 14, { list: world.kegs }); return; }
    const { pct, color } = leftOf(lim), full = Math.round(pct / 10), early = full + Math.round(aheadOf(lim, world.clock()) / 10);
    furnish(world, "keg_rack", x, 14, { list: world.kegs });
    for (let i = 0; i < 10; i++) {
      // the lower row fills first
      const kx = x + (i % 5), ky = 15 - ((i / 5) | 0);
      world.kegs.push({ spr: i < full ? `keg_${color}` : i < early ? "keg_early" : "keg_empty", x: kx, y: 13.75 + ky - 14, row: 15, hall: null });
      world.setTile(kx, ky, i < full ? G.BARREL : i < early ? G.RING : G.MIDDOT, i < full ? color : i < early ? "red" : "dgray", { walk: false });
    }
    world.places.push({ id: "racks", x, y: 14, w: 5, h: 2 });
    world.rackSigns.push({ limit: lim, who: providerOf(lim), cx: x + 2.5, x: x - 1, y: 16, w: 7 });
  });
  world.touch(22, 13, 40, 4);
}
