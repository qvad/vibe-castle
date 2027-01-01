// The surface is painted in native 16 px units, then enlarged by whole steps.
import { whenLost } from "./bake.js";
import { drawBoard, drawWorksTiles } from "./works_draw.js";
import { BANNERS, SLITS, nextTask } from "./surface.js";
import { PAL } from "./palette.js";
import { shineOf } from "./light.js";
import { CHIMNEYS } from "./works.js";

export const SURFACE_ROWS = 13;
const ink = "#140c1c", plum = "#442434", wood = "#854c30", oak = "#d27d2c";
const iron = "#4e4a4e", steel = "#8595a1", white = "#deeed6", stone = "#757161";
const deep = "#30346d", blue = "#597dce", cyan = "#6dc2ca";
const noise = n => ((Math.imul(n, 2654435761) >>> 16) ^ n * 31) & 255;

function brush(ctx) {
  let last;
  return (color, x, y, w = 1, h = 1) => {
    if (color !== last) ctx.fillStyle = last = color;
    ctx.fillRect(x, y, w, h);
  };
}

// The banks turn together west of the bridge. Round the four lips of the race.
function bend(x) {
  return Math.round(16 * Math.min(1, Math.max(0, (x - 268) / 56)));
}

function brook(rect, works) {
  for (let x = 0; x < 84 * 16; x++) {
    const a = noise(x >> 2), b = noise((x + 71) >> 2);
    const wave = Math.round(Math.sin(x / 13) + Math.sin(x / 7));
    const left = x < 848, right = x >= 880;
    let top = left ? 48 + bend(x) : 16;
    let bottom = right ? 48 : 80 + bend(x);
    if (x >= 840 && x < 856) top = x < 848 ? 64 - Math.floor((x - 840) ** 2 / 8) : 16 + Math.floor((855 - x) ** 2 / 8);
    if (x >= 872 && x < 888) bottom = x < 880 ? 96 - Math.floor((x - 872) ** 2 / 8) : 48 + Math.floor((887 - x) ** 2 / 8);
    const mill = works && x >= 720 && x < 848;
    const intake = works && x >= 981 && x < 987;
    const y = mill ? 64 : top + 5 + Math.max(0, wave + a % 3 - 1);
    const end = intake ? 48 : bottom - 5 + Math.min(0, wave - b % 3 + 1);
    if (!mill) {
      rect("#346524", x, y - 5, 1, 3);
      rect(a < 65 ? stone : wood, x, y - 4, 1, 2);
      rect(plum, x, y - 2, 1, 2);
    }
    rect(deep, x, y, 1, end - y);
    rect(blue, x, y + 2 + a % 2, 1, end - y - 4 - a % 2 - b % 2);
    if (a < 100) rect(cyan, x, y + 3);
    if (b < 110) rect(cyan, x, end - 3);
    if (!intake) {
      rect(ink, x, end);
      rect(b < 75 ? stone : wood, x, end + 1, 1, 2);
      rect("#346524", x, end + 3, 1, 1 + b % 2);
    }
  }
  // Stone cheeks and the beam across the head of the fall.
  for (const x of [846, 878]) {
    const y = x === 846 ? 24 : 44;
    rect(ink, x, y, 5, 36);
    for (let j = 0; j < 6; j++) {
      rect(steel, x + 1, y + j * 6, 3, 5);
      rect(iron, x + 3, y + j * 6 + 1, 1, 4);
    }
  }
  rect(deep, 851, 41, 27, 31);
  rect(ink, 850, 40, 29, 4);
  rect(wood, 850, 41, 29, 2);
  for (let i = 0; i < 27; i++) {
    const height = 27 + noise(i) % 7;
    rect([cyan, blue, blue, cyan, deep][i % 5], 851 + i, 43, 1, height);
    rect(white, 851 + i, 43, 1, 1 + i % 3);
    rect(cyan, 851 + i, 42 + height, 1, 3);
    rect(white, 851 + i, 43 + height);
  }
}

function road(rect) {
  const dirt = "#69422f", track = "#563428";
  for (let x = 0; x < 640; x++) {
    const y = 112 + noise(x >> 2) % 4, end = 143 - noise(x >> 1) % 4;
    rect(dirt, x, y, 1, end - y);
    if (noise(x) < 120) rect(wood, x, y - 1, 1, 2);
    if (noise(x) > 140) rect(wood, x, end - 1, 1, 2);
    if (noise(x >> 3) < 200) for (const j of [122, 134]) rect(track, x, j + Math.round(Math.sin(x / 17)), 1, 2);
  }
  for (let y = 0; y < 160; y++) {
    const x = y >= 112 && y < 144 ? 637 : 640 + noise(y >> 2) % 4;
    const end = 704 - noise(y >> 1) % 4;
    rect(dirt, x, y, end - x);
    if (x >= 640) rect(wood, x - 1, y, 2);
    rect(wood, end - 1, y, 2);
    if (noise(y >> 2) < 200) for (const i of [660, 683]) rect(track, i, y, 2);
  }
  for (let i = 0; i < 120; i++) {
    const x = i < 80 ? i * 8 : 647 + noise(i) % 49;
    const y = i < 80 ? 118 + noise(i) % 20 : (i - 80) * 4;
    rect(i % 4 ? wood : stone, x, y, 1 + i % 3);
    rect(track, x + 1, y + 1, 2);
  }
}

function crossing(rect, spr) {
  rect(deep, 636, 72, 72, 16);
  for (const y of [3, 6]) for (let x = 40; x <= 43; x++) spr("ashlar", x, y);
  rect(ink, 640, 58, 64, 44);
  for (let y = 59; y <= 99; y += 6) {
    rect(wood, 641, y, 62, 5);
    rect(oak, 642, y, 60);
    rect(plum, 642 + noise(y) % 26, y + 3, 8 + noise(y) % 13);
    for (const x of [648, 695]) rect(ink, x, y + 2);
  }
  for (const x of [640, 698]) {
    rect(ink, x, 48, 6, 64);
    rect(wood, x + 1, 48, 4, 63);
    rect(oak, x + 1, 48, 1, 63);
    for (const y of [48, 65, 84, 103]) {
      rect(ink, x - 1, y, 8, 9);
      rect(wood, x, y + 1, 6, 7);
      rect(oak, x, y + 1, 6, 4);
      rect(steel, x + 2, y + 2, 2, 2);
      rect(iron, x, y + 6, 6);
    }
  }
}

function platform(rect, spr, world) {
  rect(ink, 400, 110, 144, 50);
  for (let i = 0; i < 18; i++) {
    const x = 401 + i * 8;
    rect(i % 3 ? wood : "#70402b", x, 111, 7, 46);
    rect(plum, x + 3, 116 + noise(i) % 20, 1, 8);
    rect(oak, x + 2, 155, 2);
  }
  for (const x of [401, 536]) {
    rect(ink, x, 104, 7, 38);
    rect(wood, x + 1, 104, 5, 35);
    rect(oak, x + 1, 104, 1, 35);
    rect(steel, x, 135, 7, 2);
  }
  for (let x = 25; x <= 33; x++) {
    const item = world.furn[world.idx(x, 9)];
    if (item !== "platform") spr(item, x, 9);
    const c = x % 2 ? "#d04648" : "#d2aa99";
    rect(ink, x * 16, 96, 16, 19);
    rect(c, x * 16, 97, 15, 16);
    rect(x % 2 ? wood : stone, x * 16, 113, 15, 2);
    rect(ink, x * 16 + 2, 115, 12, 2);
    rect(c, x * 16 + 3, 114, 10, 2);
  }
  spr("lantern", 33, 7.25);
}

function castle(rect, spr, world) {
  for (let x = 0; x < 84; x++) {
    if (x >= 40 && x <= 43) continue;
    const tower = world.towers.find(a => x >= a.x && x < a.x + a.w);
    const top = tower?.y ?? 10;
    if (tower?.y === 9 && world.works && x >= 60 && x < 83) spr("foundation", x, 9);
    for (let y = top + 1; y <= 12; y++) spr(y === 12 ? "foundation" : "ashlar", x, y);
    spr("merlon", x, top);
    rect(ink, x * 16, 204, 16, 4);
    rect(stone, x * 16, 204, 15);
    rect(iron, x * 16, 205, 15);
    if (SLITS.includes(x)) spr("slit", x, 11);

  }
  for (const { x, y } of world.towers) {
    const l = x * 16, top = y * 16;
    for (let j = top + 8; j < 202; j += 8) {
      rect(ink, l, j, 6, 8);
      rect(steel, l + 1, j, 5, 7);
      rect(white, l + 1, j, 1, 7);
      rect(ink, l + 42, j, 6, 8);
      rect(iron, l + 42, j, 5, 7);
      rect(stone, l + 42, j, 2, 7);
    }
    rect(ink, l, 201, 48, 7);
    rect(steel, l + 1, 202, 46);
    rect(iron, l + 1, 203, 46, 4);
    if (y === 8) {
      spr("pennant", x + 1, 7.25, x > 40);
      for (const dx of [0, 2]) spr("slit", x + dx, 10);
    } else spr("slit", x + 1, 11);
  }
  for (const x of BANNERS) spr("banner", x, 11);
}

let surfaceCache = null;
let portcullisCache = null;
whenLost(() => { surfaceCache = portcullisCache = null; });

export function drawSurfaceStatic(ctx, drawer, world, t) {
  if (!world.towers) return; // The sprite sheet can arrive before the first state.
  const key = `${world.width}|${world.works ? 1 : 0}|${drawer.ready ? 1 : 0}`;
  if (drawer.ready && surfaceCache?.key === key) {
    ctx.drawImage(surfaceCache.canvas, 0, 0, world.width * t, SURFACE_ROWS * t);
    return;
  }
  const paintInto = (target) => {
    const rect = brush(target);
    const spr = (name, x, y, flip) => drawer._spr(target, name, 0, x * 16, y * 16, 16, flip);
    for (let y = 0; y < 11; y++) for (let x = 0; x < world.width; x++) {
      spr("floor_grass0", x, y);
      const f = world.furn[world.idx(x, y)];
      if (f && /^(tree|grass|flower|stones)/.test(f)) spr(f, x, y);
    }
    brook(rect, world.works);
    road(rect);
    crossing(rect, spr);
    platform(rect, spr, world);
    if (world.works) {
      for (let x = 45; x < 83; x++) for (let y = 0; y < 10; y++) {
        const i = world.idx(x, y);
        if (world.roomKind[i] === null && world.furn[i] !== "tower") spr(world.furn[i], x, y);
      }
      // Recess the bearing in the mill wall behind the moving spokes.
      rect(ink, 735, 32, 50, 32);
      for (let i = 0; i < 8; i++) {
        rect(plum, 736 + i * 6, 33, 5, 29);
        rect(wood, 736 + i * 6, 33, 1, 29);
      }
      rect(ink, 736, 51, 48, 10);
      rect(wood, 736, 52, 48, 6);
      rect(oak, 736, 52, 48);
      rect(iron, 754, 50, 12, 12);
      // Hip the two ends of the roof and finish the eaves with a heavy beam.
      for (let j = 0; j < 24; j++) {
        const w = 12 - (j >> 1);
        for (const x of [720, 848 - w]) rect("#2b4c21", x, j, w);
        for (const x of [720 + w, 845 - w]) {
          rect(ink, x - 1, j, 5);
          rect(oak, x, j, 3);
        }
      }
      rect(ink, 720, 29, 128, 3);
      rect(wood, 721, 29, 126);
      rect(ink, 845, 32, 3, 32);
      rect(wood, 845, 33, 2, 25);
      rect(ink, 880, 80, 1, 80);
      rect(ink, 1007, 80, 1, 80);
      rect(ink, 896, 95, 80);
      rect(ink, 1024, 64, 1, 96);
      rect(ink, 1327, 64, 1, 96);
    }
    for (let x = 40; x <= 43; x++) for (let y = 10; y <= 12; y++) spr("floor_corridor", x, y);
    castle(rect, spr, world);
  };
  if (drawer.ready && typeof document !== "undefined") {
    const cv = document.createElement("canvas");
    cv.width = world.width * 16;
    cv.height = SURFACE_ROWS * 16;
    const g = cv.getContext("2d");
    g.imageSmoothingEnabled = false;
    paintInto(g);
    surfaceCache = { key, canvas: cv };
    ctx.drawImage(cv, 0, 0, world.width * t, SURFACE_ROWS * t);
    return;
  }
  ctx.save();
  ctx.scale(t / 16, t / 16);
  paintInto(ctx);
  ctx.restore();
}

function current(ctx, time, minX, maxX) {
  // Batch by fillStyle and cull ripples outside the visible horizontal viewport.
  ctx.fillStyle = cyan;
  for (let i = 0; i < 69; i++) {
    const x = 1335 - Math.floor((time / 80 + i * 197 + noise(i)) % 1336);
    if (x < minX || x > maxX || (x > 627 && x < 709) || (x > 837 && x < 889)) continue;
    const y = (x >= 880 ? 16 : 48 + bend(x)) + 10 + noise(i) % 13;
    ctx.fillRect(x, y, 2 + i % 6, 1);
  }
  if (maxX >= 710 && minX <= 860) {
    for (let i = 1; i < 10; i += 2) {
      const rx = 855 - Math.floor((time / 31 + i * 17) % 141);
      if (rx >= minX && rx <= maxX) ctx.fillRect(rx, 73 + noise(i) % 13, 4, 1);
    }
  }
  ctx.fillStyle = white;
  for (let i = 0; i < 69; i += 4) {
    const x = 1335 - Math.floor((time / 80 + i * 197 + noise(i)) % 1336);
    if (x < minX || x > maxX || (x > 627 && x < 709) || (x > 837 && x < 889)) continue;
    const y = (x >= 880 ? 16 : 48 + bend(x)) + 10 + noise(i) % 13;
    ctx.fillRect(x + 4, y - 1, 3, 1);
  }
  if (maxX >= 710 && minX <= 880) {
    for (let i = 0; i < 10; i++) {
      const y = 45 + Math.floor((time / 23 + i * 17) % 27);
      const wx = 852 + (i * 7) % 24;
      if (wx >= minX && wx <= maxX) ctx.fillRect(wx, y, 1, 2 + i % 4);
      if ((i & 1) === 0) {
        const rx = 855 - Math.floor((time / 31 + i * 17) % 141);
        if (rx >= minX && rx <= maxX) ctx.fillRect(rx, 73 + noise(i) % 13, 4, 1);
      }
    }
  }
}

let sun = null, sunMinute = -1;

/** How much dawn, dusk and night there is. It is worked out once a minute. */
function solar(simTime) {
  const minute = Math.floor(simTime / 60000);
  if (minute !== sunMinute) { sunMinute = minute; sun = solarAt(simTime); }
  return sun;
}

function solarAt(simTime) {
  const d = new Date(simTime), h = d.getHours() + d.getMinutes() / 60;
  const smooth = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
  const dawn = h >= 5 && h <= 8 ? Math.sin(((h - 5) / 3) * Math.PI) : 0;
  const dusk = h >= 17.5 && h <= 20.5 ? Math.sin(((h - 17.5) / 3) * Math.PI) : 0;
  const night = h >= 19.5 ? smooth(19.5, 21.0, h) : h <= 6.5 ? 1 - smooth(5.0, 6.5, h) : 0;
  return {
    dawn, dusk, night,
    dawnWash: dawn > 0.04 ? `rgba(242,168,122,${(0.14 * dawn).toFixed(3)})` : "",
    dawnMist: dawn > 0.04 ? `rgba(235,230,220,${(0.18 * dawn).toFixed(3)})` : "",
    duskWash: dusk > 0.04 ? `rgba(218,108,66,${(0.19 * dusk).toFixed(3)})` : "",
    duskGlint: dusk > 0.04 ? `rgba(245,213,92,${(0.45 * dusk).toFixed(3)})` : "",
    nightWash: night > 0.04 ? `rgba(14,18,46,${(0.40 * night).toFixed(3)})` : "",
    star: night > 0.04 ? `rgba(235,230,220,${(0.55 * night).toFixed(3)})` : "",
    flyOn: night > 0.04 ? `rgba(255,239,155,${(0.85 * night).toFixed(3)})` : "",
    flyOff: night > 0.04 ? `rgba(242,148,70,${(0.45 * night).toFixed(3)})` : "",
    millLit: night > 0.04 ? `rgba(245,213,92,${(0.85 * night).toFixed(3)})` : "",
    millHalo: night > 0.04 ? `rgba(242,148,70,${(0.28 * night).toFixed(3)})` : "",
    moonBright: night > 0.04 ? `rgba(235,230,220,${(0.65 * night).toFixed(3)})` : "",
    moonCut: night > 0.04 ? `rgba(14,18,46,${(0.55 * night).toFixed(3)})` : "",
  };
}

function drawSkyTint(ctx, r, nowMs) {
  const { world, sim, tile: t, camX, camY, viewW, reducedMotion } = r;
  const s = solar(sim.simTime), { dawn, dusk, night } = s;
  const time = reducedMotion ? 0 : nowMs, minX = (camX * 16) / t - 8, maxX = ((camX + viewW) * 16) / t + 8;
  if (dawn <= 0.04 && dusk <= 0.04 && night <= 0.04) return;

  ctx.save();
  ctx.translate(-camX, -camY);
  ctx.scale(t / 16, t / 16);
  const rect = brush(ctx);

  // Dawn mist, golden-hour dusk glaze, or starry indigo night painted over grass & brook (before works so furnace glow pops).
  if (dawn > 0.04) {
    rect(s.dawnWash, 0, 0, 1344, 166);
    for (let i = 0; i < 6; i++) {
      const mx = Math.floor((time / 90 + i * 230) % 1344) - 40;
      const my = 52 + (i % 3) * 10;
      rect(s.dawnMist, mx, my, 46 + (i % 3) * 14, 3);
    }
  }
  if (dusk > 0.04) {
    rect(s.duskWash, 0, 0, 1344, 166);
    for (let i = 0; i < 14; i++) {
      const gx = (i * 97 + Math.floor(time / 70)) % 1300;
      if (gx < minX || gx > maxX || gx > 630 && gx < 710) continue;
      const gy = (gx >= 880 ? 28 : 60 + bend(gx)) + (i % 7);
      rect(s.duskGlint, gx, gy, 4 + (i % 4), 1);
    }
  }
  if (night > 0.04) {
    rect(s.nightWash, 0, 0, 1344, 166);
    // Warm mill window glow at night
    if (world.works) {
      rect(s.millLit, 49 * 16 + 3, 2 * 16 + 3, 10, 10);
      rect(s.millHalo, 49 * 16 - 2, 3 * 16 + 2, 20, 12);
    }
    // Moon & twinkling star reflections in the brook
    const shimmer = reducedMotion ? 0 : Math.round(Math.sin(time / 340));
    rect(s.moonBright, 216 + shimmer, 68, 5, 4);
    rect(s.moonCut, 218 + shimmer, 68, 3, 3);
    for (let i = 0; i < 18; i++) {
      const sx = 24 + ((i * 73) % 1280);
      if (sx < minX || sx > maxX || sx > 632 && sx < 708 || sx > 840 && sx < 886) continue;
      const sy = (sx >= 880 ? 24 : 56 + bend(sx)) + ((i * 11) % 12);
      const tw = reducedMotion || ((Math.floor(time / 320) + i * 3) % 5 !== 0);
      if (tw) rect(s.star, sx, sy, 1, 1);
    }
    // Surface fireflies over grass and brook
    if (!reducedMotion) {
      for (let i = 0; i < 12; i++) {
        const a = time * 0.001 + i * 1.9;
        const fx = Math.round(60 + ((i * 113) % 1220) + Math.cos(a) * 14);
        if (fx < minX || fx > maxX) continue;
        const fy = Math.round(18 + ((i * 37) % 120) + Math.sin(a * 1.5) * 8);
        const on = ((Math.floor(time / 220) + i) % 4) < 2;
        rect(on ? s.flyOn : s.flyOff, fx, fy, 2, 2);
      }
    }
  }
  ctx.restore();
}

function drawWeather(ctx, r, nowMs) {
  const { world, sim, tile: t, camX, camY, viewW, reducedMotion } = r;
  const { dusk, night } = solar(sim.simTime);
  const time = reducedMotion ? 0 : nowMs;
  const minX = (camX * 16) / t - 24, maxX = ((camX + viewW) * 16) / t + 24;

  if (camY < 10.5 * t) {
    ctx.save();
    ctx.translate(-camX, -camY);
    ctx.scale(t / 16, t / 16);
    const rect = brush(ctx);

  // 1. GPU smelter chimney smoke & hot embers + CPU mill waterwheel spray
  if (world.works && !reducedMotion && maxX >= 720) {
    const gpus = sim.health?.gpus || [];
    const loads = gpus.filter(g => !g.asleep && g.load != null).map(g => g.load / 100);
    const avgGpu = loads.length ? loads.reduce((a, b) => a + b, 0) / loads.length : 0.12;
    const maxTemp = gpus.reduce((m, g) => Math.max(m, g.temp || 0), 0);
    const hot = avgGpu >= 0.65 || maxTemp >= 75;
    const puffs = Math.max(2, Math.min(6, Math.round(2 + avgGpu * 4)));
    for (let c = 0; c < CHIMNEYS.length; c++) {
      const cx = CHIMNEYS[c] * 16 + 7, cy = 3 * 16;
      if (cx + 24 < minX || cx - 8 > maxX) continue;
      for (let i = 0; i < puffs; i++) {
        const age = ((time / (1800 - avgGpu * 700)) + i / puffs + c * 0.31) % 1;
        const sx = cx + Math.round(age * 16 + Math.sin(age * 5 + c + i) * 3);
        const sy = cy - Math.round(age * (26 + avgGpu * 18));
        const sz = Math.round(3 + age * 5);
        rect(`rgba(133,149,161,${((1 - age) * (0.28 + avgGpu * 0.25)).toFixed(3)})`, sx - (sz >> 1), sy - (sz >> 1), sz, sz);
        if (hot && i % 2 === 0 && age < 0.7) {
          rect(age < 0.35 ? PAL.yellow : PAL.orange, sx + ((i % 3) - 1) * 2, sy + 2, 2, 2);
        }
      }
    }
    // Mill waterwheel mist spray when CPU is busy
    const cpuLoad = (sim.health?.cpu?.load ?? 0) / 100;
    if (cpuLoad > 0.3 && maxX >= 740 && minX <= 790) {
      const drops = Math.min(8, Math.round(cpuLoad * 8));
      for (let i = 0; i < drops; i++) {
        const age = ((time / 550) + i / drops) % 1;
        const sx = 744 + ((i * 7) % 28) + Math.round(age * 6);
        const sy = 70 - Math.round(Math.sin(age * Math.PI) * (6 + cpuLoad * 8));
        rect(i % 2 ? white : cyan, sx, sy, 2, 1);
      }
    }
  }

  // 2. Failure rain over the surface (keep smelter interior rows 5..9 clean so furnace seams stay crisp)
  let failed = 0;
  for (const u of sim.activeUnits.values()) if (u.status === "failed") failed++;
  const recentCaveIn = sim._lastCaveInAt && (sim.simTime - sim._lastCaveInAt) < 90000;
  if (!reducedMotion && (failed >= 2 || recentCaveIn)) {
    const count = recentCaveIn ? 42 : 24;
    const drop = "rgba(154,196,226,0.45)";
    for (let i = 0; i < count; i++) {
      const rx = ((i * 79 + Math.floor(time / 12)) % 1344);
      if (rx < minX || rx > maxX) continue;
      const ry = ((i * 43 + Math.floor(time / 5)) % 156);
      if (world.works && rx >= 64 * 16 && ry >= 4 * 16) continue;
      rect(drop, rx, ry, 1, 5);
      rect(drop, rx - 1, ry + 5, 1, 4);
    }
    // Brook rain ripples
    for (let i = 0; i < 8; i++) {
      const age = ((time / 600) + i * 0.13) % 1;
      const rx = 40 + ((i * 157) % 1240);
      if (rx < minX || rx > maxX || (rx > 632 && rx < 708)) continue;
      const ry = (rx >= 880 ? 28 : 60 + bend(rx)) + (i % 9);
      const rad = Math.round(1 + age * 4);
      rect(`rgba(222,238,214,${((1 - age) * 0.5).toFixed(3)})`, rx - rad, ry, rad * 2, 1);
    }
  }

  // 3. Gate-tower raven (hops or takes brief flight as a caravan approaches)
  const car = sim.caravanPosition();
  const excited = car && car.dt < 120000 && !reducedMotion;
  const rx = 38 * 16 + 5 + (excited ? Math.round(Math.sin(time / 240) * 8) : 0);
  const ry = 8 * 16 + 1 - (excited ? Math.abs(Math.round(Math.cos(time / 180) * 6)) : 0);
  rect(ink, rx, ry, 5, 3);
  rect(iron, rx + 1, ry + 1, 3, 2);
  rect(PAL.yellow, rx + 4, ry + 1, 1, 1);
  if (excited && ((Math.floor(time / 140)) & 1)) rect(ink, rx - 2, ry - 2, 3, 2);

  // 4. Freshly unloaded cargo chest on the depot platform when a caravan is at the depot
  if (car && car.dt <= 0 && car.dt > -45000) {
    rect(ink, 29 * 16 + 3, 8 * 16 + 3, 10, 8);
    rect(oak, 29 * 16 + 4, 8 * 16 + 4, 8, 6);
    rect(PAL.yellow, 29 * 16 + 4, 8 * 16 + 6, 8, 1);
    rect(PAL.yellow, 29 * 16 + 7, 8 * 16 + 4, 2, 6);
  }

    ctx.restore();
  }

  // Warm sconce & depot lantern halos at dusk/night (screen space)
  const glow = Math.max(night, dusk * 0.7);
  if (glow > 0.08) {
    const halo = Math.round(3.6 * t);
    ctx.save();
    ctx.globalAlpha = 0.34 * glow;
    const spots = [[33.5, 7.5], [11.5, 11.5], [31.5, 11.5], [38.5, 11.5], [45.5, 11.5], [52.5, 11.5], [72.5, 11.5]];
    for (const [sx, sy] of spots) {
      const x = Math.round(sx * t - camX - halo / 2);
      if (x + halo > 0 && x < viewW) ctx.drawImage(shineOf(PAL.orange), x, Math.round(sy * t - camY - halo / 2), halo, halo);
    }
    ctx.restore();
  }
}

export function drawSurfaceLive(ctx, drawer, r, nowMs, slowMs = nowMs) {
  const { sim, tile: t, camX, camY, viewW, reducedMotion } = r;
  if (!r.world.towers || camY >= 13 * t) return;
  const minX = (camX * 16) / t - 8, maxX = ((camX + viewW) * 16) / t + 8;
  // River ripples sit in rows 1..6; skip completely when camera is scrolled below the brook.
  if (camY < 6.5 * t) {
    ctx.save();
    ctx.translate(-camX, -camY);
    ctx.scale(t / 16, t / 16);
    current(ctx, reducedMotion ? 0 : nowMs, minX, maxX);
    ctx.restore();
  }
  if (camY < 10.5 * t) {
    drawSkyTint(ctx, r, slowMs);
    drawWorksTiles(ctx, drawer, r, nowMs, slowMs);
  }
  drawWeather(ctx, r, nowMs);
  if (camY < 10 * t) {
    const car = sim.caravanPosition();
    if (car) {
      for (const x of [car.x - 1, car.x]) drawer._spr(ctx, "caravan", 0, x * t - camX, car.y * t - camY, t);
      drawBoard(ctx, drawer, r, 29.5, 6, 14, [[nextTask(car), "yellow"]]);
    }
  }
}

function getPortcullis(drawer) {
  if (portcullisCache) return portcullisCache;
  if (!drawer.ready || typeof document === "undefined") return null;
  const cv = document.createElement("canvas");
  cv.width = 64; cv.height = 32;
  const g = cv.getContext("2d");
  g.imageSmoothingEnabled = false;
  const rect = brush(g);
  for (let i = 0; i < 4; i++) drawer._spr(g, "coping", 0, 16 * i, 0, 16);
  rect(ink, 0, 14, 64, 6);
  for (let i = 3; i < 64; i += 8) {
    rect(ink, i - 1, 16, 4, 13);
    rect(steel, i, 17, 2, 10);
    rect(iron, i - 1, 26, 4, 2);
    rect(steel, i, 28, 2, 2);
    rect(ink, i, 30, 2);
  }
  rect(ink, 0, 20, 64, 4);
  rect(stone, 0, 21, 64, 2);
  for (let i = 0; i < 32; i++) {
    const h = 2 + Math.round(14 * (1 - Math.sqrt(1 - ((32 - i) / 32) ** 2)));
    for (const x of [i, 63 - i]) {
      rect(ink, x, 16, 1, h + 2);
      rect(i % 6 === 0 ? iron : steel, x, 16, 1, h);
      rect(stone, x, 15 + h);
    }
  }
  portcullisCache = cv;
  return cv;
}

// The portcullis passes in front of a dwarf entering the castle.
export function drawSurfaceOver(ctx, drawer, r) {
  const { tile: t, camX, camY, viewW } = r;
  if (!r.world.towers || camY >= 12 * t || camX >= 47 * t || camX + viewW < 37 * t) return;
  const spr = getPortcullis(drawer);
  if (spr) {
    ctx.drawImage(spr, Math.round(40 * t - camX), Math.round(9 * t - camY), 4 * t, 2 * t);
  }
  drawBoard(ctx, drawer, r, 42, 9, 8, [[document.title.toUpperCase(), "yellow"]]);
}
