// One hall in the workshop, using the castle's tiles, light and sign animation.
import { drawCrew } from "./fengshui_crew.js";
import { ELEMENTS, layout } from "./fengshui.js";
import { G, PAL } from "./palette.js";
import { SURFACE_ROWS } from "./draw_surface.js";
import { TileDrawer } from "./draw_tiles.js";
import { LightPainter } from "./light.js";
import { furnish, lay, HALL, PIECES } from "./plans.js";
import { World } from "./world.js";
import { drawAprons, drawWall, joinWalls } from "./walls.js";
import { forgeName } from "./forge_name.js";
import { stitchCrest } from "./hall_fx.js";
import { drawBoard } from "./works_draw.js";
import {
  REPLACED_HALL_SPRITES,
  drawBedVariety, drawBellVariety, drawDeskCurio, drawGardenVariety,
  drawHallPieces, drawRackVariety, drawWallArtVariety, fireSheetReady, roomStyleFor,
} from "./room_variety.js";

const T = 32, U = T / 16, BOX = { x: 1, y: SURFACE_ROWS, w: HALL.w, h: HALL.h };
const W = BOX.w * T, H = BOX.h * T, HEAD = 44;
const x = c => BOX.x + 1 + c, y = r => BOX.y + r;
const canvas = () => Object.assign(document.createElement("canvas"), { width: W, height: H });

// decode() may resolve before the load event. Hand the drawer an image that
// already has dimensions so its first cached floor and wall tiles are painted.
const sheet = new Image();
sheet.src = "./gfx/sprites.png";
await Promise.all([sheet.decode(), fireSheetReady(), document.fonts.load("32px Fort")]);
const drawer = new TileDrawer(sheet);

export function shield(ctx, { seed, element }) {
  ctx.clearRect(0, 0, 17, 20);
  const ink = PAL[ELEMENTS[element].ink];
  for (let row = 0; row < 20; row++) {
    const inset = Math.max(0, row - 11);
    ctx.fillStyle = "#f3bd67";
    ctx.fillRect(inset, row, 17 - 2 * inset, 1);
    if (row && row < 18) {
      ctx.fillStyle = "#241827";
      ctx.fillRect(inset + 1, row, 15 - 2 * inset, 1);
    }
    if (row > 1 && row < 16) {
      ctx.fillStyle = ink;
      ctx.fillRect(inset + 2, row, 13 - 2 * inset, 1);
    }
  }
  stitchCrest(ctx, seed, 8, 5, "#241827", 1);
}

function stand(ctx, d, frame) {
  drawer.big(ctx, d.spr, frame, Math.round(d.x * T), Math.round(d.y * T), U, d.flip);
}

// Preserve both borders and repeat only whole tiles of the middle pattern.
// A two-column mat uses just the two ends. Pixels never stretch.
function workshopFloor(ctx, [name, c, r, width]) {
  const sprite = "floor_of_" + name, height = PIECES[sprite].h * 16;
  for (let i = 0; i < width; i++) {
    const part = !i ? 0 : i === width - 1 ? 2 : 1;
    const px = x(c + i) * T, py = y(r) * T;
    if (name === "tools" || name === "desk") {
      // Leave a continuous strip of stone between the stations and the runner.
      drawer.part(ctx, sprite, part * 16, 0, 16, 32, px, py, U);
      drawer.part(ctx, sprite, part * 16, 42, 16, 22, px, py + 32 * U, U);
    } else drawer.part(ctx, sprite, part * 16, 0, 16, height, px, py, U);
  }
}

// Short contact shadows give furniture weight without blurring the pixel art.
function shadows(ctx, plan) {
  ctx.fillStyle = "#100e1888";
  for (const [name, c, r] of plan.pieces) {
    if (name === "seats" || name.startsWith("garden")) continue;
    const p = PIECES[name], px = x(c) * T, py = y(r + p.h) * T;
    if (name === "armchair") ctx.fillRect(px + 5 * U, py + 6 * U, 22 * U, 2 * U);
    else ctx.fillRect(px + U, py - U, p.w * T - 2 * U, 3 * U);
  }
}

function backdrop(world, plan) {
  const base = canvas(), ctx = base.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.fillStyle = "#17151d";
  ctx.fillRect(0, 0, W, H);
  ctx.translate(-BOX.x * T, -BOX.y * T);
  const floor = (a, b, px, py) => drawer._floor(ctx, world, a, b, px, py, T);
  const tiles = todo => {
    for (let b = BOX.y; b < BOX.y + BOX.h; b++) for (let a = BOX.x; a < BOX.x + BOX.w; a++) todo(a, b);
  };
  tiles((a, b) => { if (world.isFloor(a, b)) floor(a, b, a * T, b * T); });
  for (const mat of plan.floors) workshopFloor(ctx, mat);
  for (const d of world.decor) if (d.flat) stand(ctx, d, 0);
  shadows(ctx, plan);
  ctx.save();
  ctx.scale(U, U);
  for (let c = 2; c < 16; c += 6) {
    const cx = x(c) * 16 + 7, cy = y(HALL.lane) * 16 + 4;
    ctx.fillStyle = "#251724";
    ctx.fillRect(cx - 4, cy, 9, 8);
    stitchCrest(ctx, plan.seed, cx, cy, "#ffdb88", 1);
  }
  ctx.restore();
  tiles((a, b) => { if (world.ring[world.idx(a, b)]) drawWall(ctx, drawer, world, a, b, T, floor); });
  drawAprons(ctx, drawer, world, T, BOX);
  const stairX = x(HALL.stairs.col) * T;
  drawer.big(ctx, "stairs", 0, stairX, y(HALL.stairs.row) * T, U);
  drawer.big(ctx, "mine_mouth", 0, stairX - 3 * U, y(10) * T + 2 * U, U);
  return base;
}

export function build(state) {
  const plan = layout(state.name, state), world = new World(), no = ELEMENTS[plan.element].walls;
  world._alloc(BOX.x + BOX.w + 1, BOX.y + BOX.h + 2);
  world.room(BOX, "hall", "p", String(no), "gray");
  world.setTile(x(17), y(HALL.lane), G.DOOR, "dyellow", { walk: true, kind: "door", proj: "p", furn: "door_side" });
  for (let c = 0; c <= 16; c++) lay(world, `runner${no}${c === 0 || c === 16 ? "_end" : ""}`, x(c), y(HALL.lane), { flip: c === 16 });
  const { at, crew } = plan;
  if (crew.workers) world.addLight(x(plan.desk + 1.5), y(2.4), 5.5, BOX);
  if (crew.workers >= 3) world.addLight(x(at.levers + 1.5), y(2.9), 4, BOX);
  for (const [p, c, r] of plan.pieces) {
    furnish(world, p, x(c), y(r));
    if (p === "armchair") {
      // Centre each chair and lectern on a two-tile bookcase slot.
      const chair = world.decor.at(-1);
      chair.x += 0.5;
      chair.y += 0.25;
      world.addLight(x(c + 1), y(3.6), 4, BOX);
    }
    if (p === "nightstand") world.addLight(x(c + 0.5), y(r + 0.5), 5 - crew.sleepers, BOX);
    if (p === "mine_lantern") world.addLight(x(c + 0.5), y(r + 0.5), 4, BOX);
    if (p === "lamp") world.addLight(x(c) + 0.5, y(r) + 0.4, 5, BOX);
    if (p === "forge" || p === "fireplace") {
      const reach = { cold: 0, embers: 3, forge: 6, hearth: 9 }[plan.size.fire];
      if (reach) world.addLight(x(c) + (p === "forge" ? 1.5 : 2), y(2.4), reach, BOX);
    }
  }
  for (const dx of [-5, 37]) {
    const a = x(HALL.stairs.col) + dx / 16;
    world.decor.push({ spr: "stair_lamp", x: a, y: y(6) - 2 / 16, live: true });
    world.addLight(a + 0.5, y(6.6), 4.5, BOX);
  }
  joinWalls(world);
  return {
    name: state.name, plan, base: backdrop(world, plan), pieces: world.decor.filter(d => !d.flat),
    light: new LightPainter().picture(world), picture: canvas(),
  };
}

export function paint({ name, plan, base, pieces, light, picture }, now) {
  const ctx = picture.getContext("2d"), { fire, crates } = plan.size;
  const style = roomStyleFor(name);
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(base, 0, 0);
  ctx.save();
  ctx.translate(-BOX.x * T, -BOX.y * T);
  const overLate = [];
  for (const d of pieces) {
    if (REPLACED_HALL_SPRITES.has(d.spr)) continue;
    if (d.spr === "desk_long") {
      if (!plan.crew.workers) overLate.push(d); // drawn after wall art; active scribe draws desk_long inside drawCrew
      continue;
    }
    if (d.spr === "stair_lamp") { overLate.push(d); continue; }
    const flicker = (Math.floor(now / 240) + Math.round(d.x)) & 1;
    stand(ctx, d, d.live ? flicker : 0);
  }
  // Deterministic room-element variety & animations matching the live castle
  drawGardenVariety(ctx, x(plan.at.garden) * T, y(7) * T, U, style.tree, 2, now, false, style.seed);
  drawBedVariety(ctx, x(plan.at.bed) * T, y(7) * T, U, style.bed, now, false, true);
  drawBellVariety(ctx, x(plan.at.bell) * T, (y(7) - 2 / 16) * T, U, style.bell, now, false);
  drawWallArtVariety(ctx, x(plan.desk) * T, y(1) * T, U, style.wallArt, now, false, true);
  drawHallPieces(
    ctx,
    plan.pieces,
    (c, _w, r, dy) => [x(c) * T, (y(r) + dy) * T],
    style,
    { fireState: fire, nowMs: now, reducedMotion: false, lit: true, machineRunning: plan.crew.workers >= 3, flip: false, u: U },
  );
  for (let k = 0; k < crates; k++) {
    const dx = [3, 18, 33][k % 3], dy = [24, 14, 4][Math.floor(k / 3)] - 2;
    drawer.big(ctx, `block${k % 5}`, 0, x(plan.rackAt) * T + dx * U, y(7) * T + dy * U, U);
  }
  drawRackVariety(ctx, x(plan.rackAt) * T, (y(7) - 2 / 16) * T, U, style.rack, crates, now, false, true);
  for (const d of overLate) {
    const flicker = (Math.floor(now / 240) + Math.round(d.x)) & 1;
    stand(ctx, d, d.live ? flicker : 0);
  }
  ctx.save();
  ctx.translate(x(0) * T, y(0) * T);
  drawCrew(ctx, drawer, plan, now, U);
  ctx.restore();
  drawDeskCurio(ctx, x(plan.desk) * T, (y(3) - 6 / 16) * T, U, style.desk, now, false, true);
  ctx.drawImage(light, BOX.x * 8, 0, BOX.w * 8, BOX.h * 8, BOX.x * T, BOX.y * T, W, H);
  ctx.restore();
  return picture;
}

function paths(ctx, { desk, aisle }) {
  ctx.save();
  ctx.translate(1.5 * T, HEAD + 0.5 * T);
  ctx.beginPath();
  ctx.moveTo(17 * T, HALL.lane * T);
  ctx.lineTo(aisle * T, HALL.lane * T);
  ctx.lineTo(aisle * T, 2 * T);
  ctx.lineTo((desk + 1) * T, 2 * T);
  ctx.moveTo(Math.max(8, aisle) * T, HALL.lane * T);
  ctx.lineTo(8 * T, HALL.lane * T);
  ctx.lineTo(8 * T, 9 * T);
  ctx.strokeStyle = "#120e1be0";
  ctx.lineWidth = 8;
  ctx.stroke();
  ctx.strokeStyle = "#adfff6";
  ctx.lineWidth = 4;
  ctx.setLineDash([8, 4]);
  ctx.stroke();
  ctx.restore();
}

// Each blow advances a bright edge across a third of the hall. Composite into
// the room picture so another switch can start at the last visible frame.
function reforge(picture, old, ms) {
  const ctx = picture.getContext("2d"), beat = Math.max(0, (ms - 450) / 900);
  if (beat >= 3) return;
  const hit = Math.floor(beat), f = beat - hit;
  const edge = U * Math.round((hit + 1 - (1 - f) ** 2) * W / (3 * U));
  if (edge < W) ctx.drawImage(old, edge, 0, W - edge, H, edge, 0, W - edge, H);
  if (!edge || edge === W) return;
  ctx.fillStyle = "#f2944640";
  ctx.fillRect(edge - 14, 0, 18, H);
  ctx.fillStyle = PAL.orange;
  ctx.fillRect(edge - 4, 0, 6, H);
  ctx.fillStyle = "#fff3b5";
  ctx.fillRect(edge - 2, 0, 2, H);
  for (let i = 0; i < 54; i++) {
    const age = (f + i * 0.37) % 1;
    ctx.fillStyle = age < 0.4 ? PAL.yellow : PAL.orange;
    ctx.fillRect(edge - U * Math.round(age * (5 + i % 13)), i * 46 % H - U * Math.round(age * 6), U, U);
  }
}

// A strip of the castle roof leaves headroom for the hammer and sparks.
function skyline() {
  const sky = canvas();
  sky.height = HEAD;
  const ctx = sky.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.fillStyle = "#282039";
  ctx.fillRect(0, 0, W, HEAD);
  for (let i = 0; i < 46; i++) {
    ctx.fillStyle = i % 3 ? "#655773" : "#bb966e";
    ctx.fillRect(i * 142 % W, (i * i * 2 + 4) % 32, U, U);
  }
  for (let c = 0; c < BOX.w; c++) {
    const tower = c < 3 || c >= BOX.w - 3;
    if (c === 1 || c === BOX.w - 2) drawer.big(ctx, "pennant", 0, c * T + (c === 1 ? 10 : 6), 0, 1, c > 1);
    drawer.big(ctx, "merlon", 0, c * T, HEAD - T + (tower ? 0 : 12), U);
  }
  return sky;
}
const sky = skyline();
const view = { camX: 0, camY: -HEAD, viewW: W, tile: T };
const label = name => {
  const chars = Array.from(name.toUpperCase());
  return chars.length > 34 ? chars.slice(0, 33).join("") + "…" : chars.join("");
};

export function show(ctx, room, now, change, routes) {
  if (ctx.canvas.width !== W || ctx.canvas.height !== H + HEAD) {
    ctx.canvas.width = W;
    ctx.canvas.height = H + HEAD;
  }
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(sky, 0, 0);
  const picture = paint(room, now);
  if (change) reforge(picture, change.old, now - change.since);
  ctx.drawImage(picture, 0, HEAD);
  const parts = [[label(room.name), "white"], ["", "gray"]];
  const cx = BOX.w / 2;
  if (change) {
    const ms = now - change.since;
    forgeName(ctx, view, { cx, y: 0 }, parts, label(change.name), 16, ms, false, { first: 450, beat: 900 });
  } else if (routes) paths(ctx, room.plan);
  drawBoard(ctx, drawer, view, cx, 0, BOX.w - 1, parts);
}
