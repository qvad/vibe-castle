// A hall has 17 columns. Column 16 is beside the door. Rows 5 and 6 are paths.
import { hashStr, mulberry32 } from "./names.js";
import { PIECES } from "./plans.js";

export const ELEMENTS = {
  wood:  { walls: 4, accents: ["plant_yellow", "statue"], ink: "green" },
  fire:  { walls: 5, accents: ["plant_red", "armour"], ink: "red" },
  earth: { walls: 2, accents: ["statue", "armour"], ink: "orange" },
  metal: { walls: 0, accents: ["armour", "statue"], ink: "white" },
  water: { walls: 3, accents: ["plant_red", "statue"], ink: "blue" },
};

const FEEDS = { wood: "fire", fire: "earth", earth: "metal", metal: "water", water: "wood" };
const between = (a, b) => a === b ? 0 : FEEDS[a] === b || FEEDS[b] === a ? 2 : -2;

export const limits = { readers: 3, workers: 3, sleepers: 2 };

export function sizes({ context = 0, lines = 0 } = {}) {
  const used = Number.isFinite(context) ? context : 0;
  const changed = Number.isFinite(lines) ? Math.max(0, lines) : 0;
  return {
    cases: used < 60000 ? 1 : used < 200000 ? 2 : 3,
    fire: !changed ? "cold" : changed < 150 ? "embers" : changed < 800 ? "forge" : "hearth",
    crates: Math.min(9, Math.ceil(changed / 150)),
  };
}

// Reserve room for the largest fireplace and library, plus an aisle beside the desk.
// Growing a workshop never moves its neighbours or cuts off the dwarf behind the desk.
const bay = (id, element, w) => ({ id, element, w });
const orders = list => list.length < 2 ? [list] : list.flatMap((item, i) =>
  orders(list.filter((_, j) => i !== j)).map(rest => [item, ...rest]));
const upper = orders([bay("forge", "fire", 4), bay("library", "wood", 6), bay("desk", "earth", 4), bay("levers", "metal", 3)])
  .filter(row => {
    const index = key => row.findIndex(s => s.id === key);
    // Separate paper from sparks, even when the fire grows to its full width.
    return index("desk") < 2 && Math.abs(index("forge") - index("library")) > 1;
  })
  .map(row => {
    let c = 0;
    return row.map(s => { const start = c; c += s.w; return { ...s, c: start }; });
  });

const overlaps = (a, b) => a.c < b.c + b.w && b.c < a.c + a.w;
function score(top, bottom) {
  const index = key => top.findIndex(s => s.id === key);
  const beside = (a, b) => Math.abs(index(a) - index(b)) === 1;
  let n = 0;
  // Keep the noisy work together and put the reference books within reach.
  if (beside("library", "desk")) n += 6;
  if (beside("forge", "levers")) n += 4;
  if (bottom[3].id === "bell") n += 4;
  if (bottom[1].id === "garden" || bottom[2].id === "garden") n += 2;
  if (top[0].id === "desk") n += 2;
  if (overlaps(top[index("forge")], { c: 7, w: 3 })) n += 3;
  for (const s of bottom) for (const u of top) {
    if (!overlaps(u, s)) continue;
    if (s.id === "store" && u.id === "forge") n += 3;
    if (s.id === "bed" && u.id === "levers") n -= 5;
    n += between(u.element, s.element) / 2;
  }
  return n;
}

// The stairwell separates the sleeping quarters from the bell. Leave one
// column between the neighbours in each wing for a different ornament.
function plans(water) {
  const lower = orders([bay("store", "earth", 3), bay("garden", water ? "water" : "wood", 3),
    bay("bed", "earth", 3), bay("bell", "metal", 3)])
    .filter(row => row.slice(0, 2).some(s => s.id === "bed") && row.slice(2).some(s => s.id === "bell"))
    .map(row => row.map((s, i) => ({ ...s, c: [0, 4, 10, 14][i] })));
  const lawful = [];
  for (const top of upper) {
    const forge = top.find(s => s.id === "forge");
    for (const bottom of lower) {
      if (bottom.some(s => (s.id === "bed" || s.element === "water") && overlaps(s, forge))) continue;
      lawful.push({ top, bottom, score: score(top, bottom) });
    }
  }
  const best = Math.max(...lawful.map(l => l.score));
  return lawful.filter(l => l.score >= best - 10);
}
const dry = plans(false), pond = plans(true);

/** Only the name selects the plan. Context is in tokens, PR size in changed lines. */
export function layout(name, data = {}) {
  const title = name.trim().normalize(), seed = hashStr(title), rnd = mulberry32(seed);
  const roll = n => Math.floor(rnd() * n);
  const elements = Object.keys(ELEMENTS), element = elements[roll(elements.length)];
  const [left, right] = ELEMENTS[element].accents;
  const garden = roll(3) + 1, pool = garden === 1 ? dry : pond;
  // Keep the plan independent of how many decorative choices we make.
  const pick = mulberry32(hashStr("plan/" + title));
  const { top, bottom } = pool[Math.floor(pick() * pool.length)];
  const shops = [...top, ...bottom], order = shops.map(s => s.id);
  const at = Object.fromEntries(shops.map(s => [s.id, s.c]));
  const size = sizes(data), { cases, fire } = size;
  const crew = {};
  for (const [role, max] of Object.entries(limits)) {
    const count = data[role];
    crew[role] = Number.isFinite(count) ? Math.max(0, Math.min(max, Math.floor(count))) : 0;
  }

  // Use the aisle as a buffer beside a neighbouring machine or bookcase.
  const desk = at.desk + (["library", "levers"].includes(order[0]) ? 1 : 0);
  const aisle = desk === at.desk ? desk + 3 : desk - 1;
  const rackAt = at.store, furnace = fire === "hearth" ? "fireplace" : "forge";
  const pieces = [
    ["seats", desk, 1], ["desk_long", desk, 3], ["machine", at.levers, 1],
    ["store_rack", rackAt, 7], ["garden" + garden, at.garden, 7], ["belfry", at.bell, 7],
    ["bed_blue", at.bed, 7], ["nightstand", at.bed + 1, 7], ["bed_green", at.bed + 2, 7],
    [left, 3, 7 + roll(2)], [right, 13, 7 + roll(2)], ["mine_lantern", aisle, 1],
    [furnace, at.forge, 1], ["anvil_big", at.forge + 1, 3],
  ];
  if (furnace === "fireplace") pieces.push(["anvil_big", at.forge + 2, 3]);
  if (crew.workers === 3) pieces.push(["stool", at.levers + 1, 3]);

  // Start at the middle, then grow outwards. The first case never moves.
  const library = at.library, slots = roll(2) ? [2, 0, 4] : [2, 4, 0];
  const shelves = slots.slice(0, cases);
  for (const offset of shelves) pieces.push(["bookcase", library + offset, 1]);
  if (cases === 1) pieces.push(["globe_stand", library + (slots[1] ? 5 : 0), 1]);
  if (cases < 3) pieces.push(["lamp", library + (slots[2] ? 5 : 0), 1]);
  for (let i = 0; i < crew.readers; i++) pieces.push(["armchair", library + slots[i], 3]);

  // Floor widths cover the actual furniture group (including active reading chairs).
  const covered = slots.slice(0, Math.max(cases, crew.readers));
  const first = Math.min(...covered), end = Math.max(...covered) + PIECES.bookcase.w;
  const floors = [
    ["forge", at.forge, 1, PIECES[furnace].w], ["library", library + first, 1, end - first],
    ["desk", desk, 1, 3], ["tools", at.levers, 1, 3],
    ["store", rackAt, 7, 3], ["night", at.bed, 7, 3], ["bell", at.bell, 7, 3],
  ];
  return { seed, element, size, crew, pieces, floors, rackAt, desk, aisle, order, at, shelves, library };
}

/** Lawful feng-shui hall plan for the live castle (always keeps garden clear of forge even if upgraded to a pond). */
export function hallPlan(name, { context = 0, lines = 0, tier = 1 } = {}) {
  const title = String(name || "hall").trim().normalize(), seed = hashStr(title), rnd = mulberry32(seed);
  const roll = n => Math.floor(rnd() * n);
  const elements = Object.keys(ELEMENTS), element = elements[roll(elements.length)];
  const [left, right] = ELEMENTS[element].accents;
  const pick = mulberry32(hashStr("plan/" + title));
  const { top, bottom } = pond[Math.floor(pick() * pond.length)];
  const shops = [...top, ...bottom], order = shops.map(s => s.id);
  const at = Object.fromEntries(shops.map(s => [s.id, s.c]));
  const size = sizes({ context, lines }), { cases, fire } = size;

  const desk = at.desk + (["library", "levers"].includes(order[0]) ? 1 : 0);
  const aisle = desk === at.desk ? desk + 3 : desk - 1;
  const rackAt = at.store, furnace = fire === "hearth" ? "fireplace" : "forge";
  const gardenTier = Math.max(1, Math.min(3, tier || 1));
  const pieces = [
    ["seats", desk, 1], ["desk_long", desk, 3], ["machine", at.levers, 1],
    ["store_rack", rackAt, 7], ["garden" + gardenTier, at.garden, 7], ["belfry", at.bell, 7],
    ["bed_blue", at.bed, 7], ["nightstand", at.bed + 1, 7], ["bed_green", at.bed + 2, 7],
    ["mine_lantern", aisle, 1],
    [furnace, at.forge, 1], ["anvil_big", at.forge + 1, 3],
  ];
  // Place elemental accents in free upper alcoves without blocking the lower wing aisles (cols 3 and 13).
  if (furnace === "forge") pieces.push([left, at.forge + 3, 1]);
  if (furnace === "fireplace") pieces.push(["anvil_big", at.forge + 2, 3]);

  const library = at.library, slots = roll(2) ? [2, 0, 4] : [2, 4, 0];
  const shelves = slots.slice(0, cases);
  for (const offset of shelves) pieces.push(["bookcase", library + offset, 1]);
  const globeCol = cases < 3 ? library + (slots[cases === 1 ? 1 : 2] ? 5 : 0) : null;
  if (cases === 1) {
    pieces.push(["globe_stand", library + (slots[1] ? 5 : 0), 1]);
    pieces.push(["lamp", library + (slots[2] ? 5 : 0), 1]);
    pieces.push([right, library + (slots[1] ? 4 : 1), 1]);
  } else if (cases === 2) {
    pieces.push(["globe_stand", library + (slots[2] ? 5 : 0), 1]);
    pieces.push(["lamp", library + (slots[2] ? 4 : 1), 1]);
  }

  const first = Math.min(...shelves), end = Math.max(...shelves) + PIECES.bookcase.w;
  const libC = library + first, libW = end - first, forgeW = PIECES[furnace].w;
  const floors = [
    ["levers", "green", "tools", at.levers, 1, 3, 4],
    ["forge", "orange", "forge", at.forge, 1, forgeW, 4],
    ["library", "yellow", "library", libC, 1, libW, 4],
    ["desk", "white", "desk", desk, 1, 3, 4],
    ["stockpile", "orange", "store", rackAt, 7, 3, 3],
    ["bed", "cyan", "night", at.bed, 7, 3, 3],
    ["bell", "yellow", "bell", at.bell, 7, 3, 3],
  ];
  const zones = {
    levers: [at.levers, at.levers + 2, 1, 4],
    forge: [at.forge, at.forge + forgeW - 1, 1, 4],
    library: [library, library + 5, 1, 4],
    desk: [at.desk, at.desk + 3, 1, 4],
    stockpile: [rackAt, rackAt + 2, 7, 9],
    garden: [at.garden, at.garden + 2, 7, 9],
    bed: [at.bed, at.bed + 2, 7, 9],
    bell: [at.bell, at.bell + 2, 7, 9],
  };
  const libCols = Array.from({ length: libW }, (_, i) => libC + i);
  const libSpots = [...libCols.map(c => [c, 3]), ...libCols.map(c => [c, 4])];
  const searchSpots = globeCol === null ? libSpots : [...libSpots].sort((a, b) => Math.abs(a[0] - globeCol) - Math.abs(b[0] - globeCol) || a[1] - b[1]);
  const forgeSpots = furnace === "fireplace"
    ? [[at.forge, 3, 1], [at.forge + 3, 3, -1], [at.forge + 1, 4], [at.forge + 2, 4], [at.forge, 4], [at.forge + 3, 4]]
    : [[at.forge, 3, 1], [at.forge + 2, 3, -1], [at.forge + 1, 4], [at.forge, 4], [at.forge + 2, 4]];
  const places = {
    forge: forgeSpots,
    library: libSpots,
    search: searchSpots,
    desk: [[desk + 1, 2], [desk, 2], [desk + 2, 2], [desk + 1, 4], [desk, 4], [desk + 2, 4], [aisle, 2], [aisle, 3], [aisle, 4]],
    levers: [[at.levers + 1, 3], [at.levers, 3], [at.levers + 2, 3], [at.levers + 1, 4], [at.levers, 4], [at.levers + 2, 4]],
    bell: [[at.bell + 1, 9], [at.bell, 9], [at.bell + 2, 9]],
    bed: [[at.bed, 7], [at.bed + 2, 7], [at.bed + 1, 9], [at.bed, 9], [at.bed + 2, 9]],
    stockpile: [[rackAt + 1, 9], [rackAt, 9], [rackAt + 2, 9]],
    door: [[16, 5], [13, 6], [10, 6], [3, 6], [0, 6]],
  };
  return {
    seed, element, walls: ELEMENTS[element].walls, size, pieces, floors, zones, places,
    rackAt, desk, aisle, order, at, shelves, library, libC, libW, forgeW, furnace,
  };
}
