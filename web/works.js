// The works beside the brook: a mill (CPU), a cistern (RAM) and a smelter hall (GPUs/VRAM).
import { G } from "./palette.js";
import { BEAT_MS, IS_TV, POSE_MS } from "./cadence.js";

export const WORKS = { x: 45, y: 0, w: 38, h: 10 };
export const MILL_WHEEL = { x: 46, y: 2, w: 3, h: 3 };
export const MILL_HOUSE = { x: 45, y: 0, w: 8, h: 4 };
export const CISTERN = { x: 55, y: 5, w: 8, h: 5 };
export const SMELTER = { x: 64, y: 4, w: 19, h: 6 };
export const CHIMNEYS = [66, 73, 80];

const buildings = [
  { id: "mill", ...MILL_HOUSE }, { id: "mill", ...MILL_WHEEL },
  { id: "cistern", ...CISTERN }, { id: "cistern", x: 61, y: 3, w: 1, h: 2 },
  { id: "smelter", ...SMELTER }, ...CHIMNEYS.map(x => ({ id: "smelter", x, y: 3, w: 1, h: 1 })),
];

export function buildWorks(world) {
  // The short towers share the sill of the works. Leave their battlements in front.
  const put = (x, y, gl, fg, furn) => {
    if (world.furn[world.idx(x, y)] !== "tower") world.setTile(x, y, gl, fg, { kind: null, furn });
  };
  for (let x = 45; x <= 52; x++) {
    const end = x === 45 || x === 52;
    put(x, 0, end ? (x === 45 ? G.SLASH : G.BSLASH) : G.SHADE2, "orange", "roof");
    put(x, 1, G.H2, "dyellow", "eaves");
    put(x, 2, x === 49 ? G.HASH : G.X1, x === 49 ? "yellow" : "dyellow", x === 49 ? "mill_window" : "timber");
    put(x, 3, x === 51 ? G.DOOR : G.H2, "dyellow", x === 51 ? "mill_door" : "mill_base");
  }
  for (const y of [3, 4]) put(61, y, G.V2, "blue", "sluice_v");
  for (let y = 5; y <= 9; y++) for (let x = 55; x <= 62; x++) {
    const edge = x === 55 || x === 62;
    if (y === 5) put(x, y, x === 55 ? G.TL2 : x === 62 ? G.TR2 : G.H2, "gray", "coping");
    else if (y === 9) put(x, y, x === 55 ? G.BL2 : x === 62 ? G.BR2 : G.H2, "gray", "foundation");
    else put(x, y, edge ? G.V2 : G.FDOT, edge ? "gray" : "dblue", edge ? "ashlar" : "cistern_floor");
  }
  put(61, 5, G.T2, "cyan", "sluice_in");
  for (const x of CHIMNEYS) put(x, 3, G.V2, "gray", "chimney");
  for (let x = 64; x <= 82; x++) {
    put(x, 4, G.H2, "gray", "coping");
    for (let y = 5; y <= 8; y++) put(x, y, G.FDOT, "dred", "smelter_floor");
    put(x, 9, G.H2, "gray", "foundation");
  }
  world.places.unshift(...buildings);
  world.worksSpot = { x: 64, y: 5 };
}

export function worksHit(world, tx, ty) {
  return world.works && buildings.some(({ x, y, w, h }) => tx >= x && tx < x + w && ty >= y && ty < y + h);
}

/** Column layout for n graphics cards inside the 19-column smelter hall. */
export function smelterSlots(n) {
  if (!n || n <= 0) return { shown: 0, extra: 0, colW: 0, slots: [] };
  const extra = n > 19 ? n - 17 : 0;
  const shown = extra ? 17 : n;
  const colW = Math.max(1, Math.min(5, Math.floor(SMELTER.w / shown)));
  const slots = [];
  if (extra) {
    for (let i = 0; i < shown; i++) slots.push({ x: SMELTER.x + i, w: 1 });
    return { shown, extra, colW: 1, slots };
  }
  const free = SMELTER.w - shown * colW;
  if (shown === 1) {
    slots.push({ x: SMELTER.x + Math.floor(free / 2), w: colW });
  } else if (free >= shown + 1) {
    // Space evenly with outer margins and stone piers between bays (2 or 3 cards).
    const gaps = shown + 1;
    let cur = SMELTER.x;
    for (let i = 0; i < shown; i++) {
      const g = Math.floor((free * (i + 1)) / gaps) - Math.floor((free * i) / gaps);
      cur += g;
      slots.push({ x: cur, w: colW });
      cur += colW;
    }
  } else if (free >= shown - 1) {
    // One stone pier between each pair of bays (4 or 5 cards).
    const rem = free - (shown - 1);
    let cur = SMELTER.x + Math.floor(rem / 2);
    for (let i = 0; i < shown; i++) {
      slots.push({ x: cur, w: colW });
      cur += colW + 1;
    }
  } else {
    let cur = SMELTER.x + Math.floor(free / 2);
    for (let i = 0; i < shown; i++) {
      slots.push({ x: cur, w: colW });
      cur += colW;
    }
  }
  return { shown, extra, colW, slots };
}

/** Smoothly glides wheel speed, cistern water, furnace glow and magma gauges (~1 s). */
export function createWorksAnim() {
  return { ready: false, lastMs: 0, wheelAngle: 0, wheelSpeed: 0, ram: 0, cards: [] };
}

export function stepWorksAnim(st, view, nowMs, reducedMotion) {
  if (nowMs - st.lastMs > 1000) st.ready = false;   // it was out of sight: show at once what is true now
  const dt = st.lastMs ? Math.min(IS_TV ? 0.32 : 0.1, Math.max(0, (nowMs - st.lastMs) / 1000)) : 0;
  st.lastMs = nowMs;
  const tWheel = view && view.cpu && view.cpu.load != null ? view.cpu.load : 0;
  const tRam = view && view.ram && view.ram.part != null ? view.ram.part : 0;
  const gpus = view && view.gpus ? view.gpus : [];
  const shown = gpus.length > 19 ? 17 : gpus.length;
  const k = !st.ready || reducedMotion ? 1 : 1 - Math.exp(-dt * 4.8);
  const glide = (cur, tgt) => (Math.abs(tgt - cur) < 0.002 ? tgt : cur + (tgt - cur) * k);

  st.wheelSpeed = glide(st.wheelSpeed, tWheel);
  if (!reducedMotion && st.wheelSpeed > 0.005) {
    // Keep the eight spokes moving forward even at full load on a quiet TV.
    const turnSec = Math.min(dt, POSE_MS / 1000) * (BEAT_MS / POSE_MS);
    st.wheelAngle = (st.wheelAngle + turnSec * st.wheelSpeed * (Math.PI * 2 / 3)) % (Math.PI * 2);
  }
  st.ram = glide(st.ram, tRam);

  while (st.cards.length < shown) {
    const g = gpus[st.cards.length];
    st.cards.push({
      glow: g && !g.asleep && g.load != null ? g.load : 0,
      magma: g && !g.asleep && g.vram && g.vram.part != null ? g.vram.part : 0,
    });
  }
  st.cards.length = shown;
  for (let i = 0; i < shown; i++) {
    const g = gpus[i], c = st.cards[i];
    c.glow = glide(c.glow, g.asleep || g.load == null ? 0 : g.load);
    c.magma = glide(c.magma, g.asleep || !g.vram || g.vram.part == null ? 0 : g.vram.part);
  }
  st.ready = true;
}
