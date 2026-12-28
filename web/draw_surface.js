// The surface is painted in native 16 px units, then enlarged by whole steps.
import { drawBoard, drawWorksTiles } from "./works_draw.js";
import { BANNERS, SLITS, nextTask } from "./surface.js";

export const SURFACE_ROWS = 13;
const ink = "#140c1c", plum = "#442434", wood = "#854c30", oak = "#d27d2c";
const iron = "#4e4a4e", steel = "#8595a1", white = "#deeed6", stone = "#757161";
const deep = "#30346d", blue = "#597dce", cyan = "#6dc2ca";
const noise = n => ((Math.imul(n, 2654435761) >>> 16) ^ n * 31) & 255;

function brush(ctx) {
  return (color, x, y, w = 1, h = 1) => {
    ctx.fillStyle = color;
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

export function drawSurfaceStatic(ctx, drawer, world, t) {
  if (!world.towers) return; // The sprite sheet can arrive before the first state.
  ctx.save();
  ctx.scale(t / 16, t / 16);
  const rect = brush(ctx);
  const spr = (name, x, y, flip) => drawer._spr(ctx, name, 0, x * 16, y * 16, 16, flip);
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
  ctx.restore();
}

function current(rect, time) {
  for (let i = 0; i < 69; i++) {
    const x = 1335 - Math.floor((time / 80 + i * 197 + noise(i)) % 1336);
    if (x > 627 && x < 709 || x > 837 && x < 889) continue;
    const y = (x >= 880 ? 16 : 48 + bend(x)) + 10 + noise(i) % 13;
    rect(cyan, x, y, 2 + i % 6);
    if (i % 4 === 0) rect(white, x + 4, y - 1, 3);
  }
  for (let i = 0; i < 10; i++) {
    const y = 45 + Math.floor((time / 23 + i * 17) % 27);
    rect(white, 852 + (i * 7) % 24, y, 1, 2 + i % 4);
    rect(i % 2 ? cyan : white, 855 - Math.floor((time / 31 + i * 17) % 141), 73 + noise(i) % 13, 4);
  }
}

export function drawSurfaceLive(ctx, drawer, r, nowMs) {
  const { sim, tile: t, camX, camY, reducedMotion } = r;
  if (!r.world.towers || camY >= 13 * t) return;
  ctx.save();
  ctx.translate(-camX, -camY);
  ctx.scale(t / 16, t / 16);
  current(brush(ctx), reducedMotion ? 0 : nowMs);
  ctx.restore();
  drawWorksTiles(ctx, drawer, r, nowMs);
  const car = sim.caravanPosition();
  if (car) {
    for (const x of [car.x - 1, car.x]) drawer._spr(ctx, "caravan", 0, x * t - camX, car.y * t - camY, t);
  }
  if (car) drawBoard(ctx, drawer, r, 29.5, 6, 14, [[nextTask(car), "yellow"]]);
}

// The portcullis passes in front of a dwarf entering the castle.
export function drawSurfaceOver(ctx, drawer, r) {
  const { tile: t, camX, camY, viewW } = r;
  if (!r.world.towers || camY >= 12 * t || camX >= 47 * t || camX + viewW < 37 * t) return;
  ctx.save();
  ctx.translate(40 * t - camX, 9 * t - camY);
  ctx.scale(t / 16, t / 16);
  const rect = brush(ctx);
  for (let i = 0; i < 4; i++) drawer._spr(ctx, "coping", 0, 16 * i, 0, 16);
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
  ctx.restore();
  drawBoard(ctx, drawer, r, 42, 9, 8, [[document.title.toUpperCase(), "yellow"]]);
}
