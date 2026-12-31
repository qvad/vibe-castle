// The graphics look: what stands still is painted once, then come the fires, the machines, the dwarves and the signs.
import { G, PAL } from "./palette.js";
import { SPRITES } from "./sprites.js";
import { SURFACE_ROWS, drawSurfaceLive, drawSurfaceOver, drawSurfaceStatic } from "./draw_surface.js";
import { drawDwarf, drawOverheads, unitsInSight } from "./draw_units.js";
import { LightPainter, SHINE_REACH, shineOf } from "./light.js";
import { RockPainter, isEarth } from "./rock.js";
import { census, drawEdges, drawSigns } from "./signs.js";
import { StillMap } from "./still.js";
import { fade, lift } from "./stones.js";
import { drawAprons, drawWall } from "./walls.js";

const FLOOR_SPR = { corridor: "floor_corridor", great: "floor_great", dormitory: "floor_dorm", infirmary: "floor_infirm" };
const MOST_PIXELS = (globalThis.navigator?.maxTouchPoints ? 16 : 60) * 1e6;   // of one picture: phones and tablets take no larger one
const NIGHT = 0.5;   // how dark a hall is where nobody works
const STOCK_X = [3, 18, 33], STOCK_Y = [24, 14, 4];   // where the blocks lie on the rack, the lowest shelf first

export class TileDrawer {
  constructor(img = new Image()) {
    this.img = img;
    this.ready = img.width > 0;
    this.still = new StillMap();
    this._light = new LightPainter();
    this._rock = new RockPainter();
    this._dusk = new Map();   // how dark each hall is just now
    this._then = 0;
    img.addEventListener("load", () => { this.ready = true; });
    if (!img.src) img.src = "./gfx/sprites.png";
  }

  /** A sprite of one tile, sz wide. */
  _spr(ctx, name, frame, dx, dy, sz, flip = false, alpha = 1) {
    if (this.ready && SPRITES[name]) this.big(ctx, name, frame, dx, dy, sz / 16, flip, alpha);
  }

  /** A sprite of any size. Each of its pixels becomes u wide. */
  big(ctx, name, frame, dx, dy, u, flip = false, alpha = 1) {
    const [x, y, frames, w = 16, h = 16] = SPRITES[name], from = x + (frame % frames) * Math.ceil(w / 16) * 16;
    ctx.globalAlpha = alpha;
    if (!flip) { ctx.drawImage(this.img, from, y, w, h, dx, dy, w * u, h * u); return; }
    ctx.save();
    ctx.translate(dx + w * u, dy);
    ctx.scale(-1, 1);
    ctx.drawImage(this.img, from, y, w, h, 0, 0, w * u, h * u);
    ctx.restore();
  }

  /** A part of a sprite. */
  part(ctx, name, x, y, w, h, dx, dy, u) {
    ctx.globalAlpha = 1;
    ctx.drawImage(this.img, SPRITES[name][0] + x, SPRITES[name][1] + y, w, h, dx, dy, w * u, h * u);
  }

  _floor(ctx, world, x, y, dx, dy, t) {
    const i = world.idx(x, y);
    if (isEarth(world, x, y)) return;   // rock.js paints it
    this._spr(ctx, FLOOR_SPR[world.roomKind[i]] || "floor_hall", world.roomKind[i] === "dormitory" ? y & 1 : (x + y) & 1, dx, dy, t);
    if (world.furn[i] === "door_side") this._spr(ctx, "door_side", 0, dx, dy, t);
  }

  /** Paints what stands still, or only what has changed of it. */
  refresh(world, t) {
    const rock = this._rock.picture(world), light = this._light.picture(world);
    if (this._decor !== world.decor) {
      this._decor = world.decor;
      this.live = world.decor.filter(d => d.live && !d.over);
      this.over = world.decor.filter(d => d.over);
      this.flat = world.decor.filter(d => d.flat);
      this.standing = world.decor.filter(d => !d.flat && !d.live && !d.over).sort((a, b) => a.row - b.row);
    }
    // Between two whole sizes the picture is painted twice as large, where all its pixels are whole. A screen with two dots for each pixel shows them as they are.
    const large = t % 16 && t > 8 && world.width * world.height * 4 * t * t <= MOST_PIXELS ? 2 * t : t;
    this.still.update(world, large, (ctx, box) => this._paint(ctx, world, large, box, rock, light));
  }

  _paint(ctx, world, t, box, rock, light) {
    const u = t / 16, { x: x0, w } = box, x1 = x0 + w, y0 = Math.max(SURFACE_ROWS, box.y), y1 = box.y + box.h;
    const touches = (x, y, wide, high) => x < x1 && x + wide > x0 && y < y1 && y + high > box.y;
    const piece = d => {
      const [, , , wide = 16, high = 16] = SPRITES[d.spr];
      if (touches(d.x, d.y, wide / 16, high / 16)) this.big(ctx, d.spr, 0, d.x * t, d.y * t, u, d.flip);
    };
    const each = todo => { for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) todo(x, y, world.idx(x, y)); };
    /** Lays a picture of the rooms with so many pixels for each tile over the map. */
    const lay = (img, px) => ctx.drawImage(img, x0 * px, (y0 - SURFACE_ROWS) * px, w * px, (y1 - y0) * px, x0 * t, y0 * t, w * t, (y1 - y0) * t);

    ctx.fillStyle = "#09070d"; // near-black DawnBringer deep bedrock
    ctx.fillRect(x0 * t, box.y * t, w * t, box.h * t);
    if (box.y < SURFACE_ROWS) drawSurfaceStatic(ctx, this, world, t);
    each((x, y, i) => {
      if (world.isFloor(x, y)) this._floor(ctx, world, x, y, x * t, y * t, t);
      else if (!world.wset[i] && world.glyph[i] === G.DIAMOND) {
        // Deep rock stays almost black with rare faint ore flecks
        ctx.fillStyle = "#223442";
        ctx.fillRect((x + 0.25) * t, (y + 0.25) * t, Math.max(2, t >> 2), Math.max(2, t >> 2));
      }
    });
    ctx.globalAlpha = 1;
    lay(rock, 16);
    this.flat.forEach(piece);
    each((x, y, i) => { if (world.ring[i] > 0) drawWall(ctx, this, world, x, y, t, (nx, ny, px, py) => this._floor(ctx, world, nx, ny, px, py, t)); });
    drawAprons(ctx, this, world, t, box);
    this.standing.forEach(piece);
    for (const { stock, stockCount } of world.halls.values()) {
      if (!touches(stock.x, stock.y, 3, 2)) continue;
      for (let k = 0; k < stockCount; k++) {
        this.big(ctx, `block${(k * 2 + stock.y) % 5}`, 0, stock.x * t + STOCK_X[k % 3] * u, stock.y * t + (STOCK_Y[(k / 3) | 0] - 2) * u, u);
      }
    }
    world.kegs.forEach(piece);
    ctx.globalAlpha = 1;
    lay(light, 8);

    // Hidden guest Platino tucked deep in the sealed far south-eastern bedrock pocket
    const pl = world.platinoPos;
    if (pl && world.inBounds(pl.x, pl.y)) {
      this._spr(ctx, "floor_corridor", 0, pl.x * t, pl.y * t, t, false, 0.7);
      this._spr(ctx, "platino", 0, pl.x * t, pl.y * t, t, false, 0.9);
    }
  }

  /** Halls where nobody works lie in the dark, and so do their mines. The light goes and comes slowly. */
  _drawDusk(ctx, r, crowd, nowMs) {
    const { world, tile: t, camX, camY } = r, share = r.reducedMotion ? 1 : Math.min(1, Math.max(0, nowMs - this._then) / 900);
    this._then = nowMs;
    for (const { id, side, outer, step, bounds: b } of world.halls.values()) {
      const slot = world.idx(b.x, b.y);
      const want = crowd.halls.has(id) ? 0 : NIGHT, was = this._dusk.get(slot) ?? want;
      const dark = Math.abs(want - was) < 0.01 ? want : was + (want - was) * share;
      this._dusk.set(slot, dark);
      if (!dark) continue;
      // The wall between two halls belongs to the inner one, and the rock out to the edge of the map to the outer one
      const left = side === "left", x0 = left ? b.x : b.x + 1, end = left ? 0 : b.x + b.w;
      ctx.globalAlpha = dark;
      ctx.fillStyle = "#09070d";
      for (const [x, y, w, h] of [outer ? [x0, b.y, b.w - 1, b.h] : [b.x, b.y, b.w, b.h], [x0, b.y + b.h, b.w - 1, step - b.h],
        ...(outer ? [[end, b.y, left ? b.x : world.width - end, step]] : [])]) {
        ctx.fillRect(x * t - camX, y * t - camY, w * t, h * t);
      }
    }
    ctx.globalAlpha = 1;
  }

  draw(ctx, r, nowMs) {
    if (!this.ready) return false;
    const { world, sim, tile: t, camX, camY, viewW, viewH, reducedMotion } = r, u = t / 16;
    this.refresh(world, t);
    this.still.show(ctx, r);

    const anim = reducedMotion ? 0 : Math.floor(nowMs / 380);
    const fast = reducedMotion ? 0 : Math.floor(nowMs / 240);
    const crowd = census(world, sim);
    const inSight = (x, y, w = 1, h = 1) => (x + w) * t > camX && (y + h) * t > camY && x * t < camX + viewW && y * t < camY + viewH;

    drawSurfaceLive(ctx, this, r, nowMs);

    // Fires and lamps go out where nobody works, that is their third picture. The machines run while somebody uses them.
    const lit = d => !d.hall || crowd.halls.has(d.hall);
    const stand = d => {
      const [, , frames, w = 16, h = 16] = SPRITES[d.spr];
      if (!inSight(d.x, d.y, w / 16, h / 16)) return;
      const awake = lit(d);
      let frame = 0;
      if (frames === 3) frame = awake ? (fast + Math.round(d.x)) & 1 : 2;
      else if (d.spr === "machine") frame = crowd.shops.has(`${d.hall}|levers`) ? anim & 1 : 0;
      else if (d.live && awake) frame = anim & 1;
      this.big(ctx, d.spr, frame, Math.round(d.x * t - camX), Math.round(d.y * t - camY), u, d.flip);
    };
    this.live.forEach(stand);
    for (const d of this.over) if (!lit(d)) stand(d);
    this._drawDusk(ctx, r, crowd, nowMs);

    const shine = (x, y, color, strength) => {
      const wide = 2 * SHINE_REACH * t;
      ctx.globalAlpha = strength;
      ctx.drawImage(shineOf(color), Math.round((x - SHINE_REACH) * t - camX), Math.round((y - SHINE_REACH) * t - camY), wide, wide);
      ctx.globalAlpha = 1;
    };
    drawEdges(ctx, this, r, crowd);
    const screens = world.terminals.all.filter(c => c.state !== "off" && inSight(c.x, c.y, c.w, c.h));
    for (const c of screens) shine(c.x + c.w / 2, c.y + 0.75, c.state === "fail" ? PAL.red : PAL.green, 0.4);
    for (const c of screens) this.big(ctx, `terminal_${c.state}`, fast + c.n * 2, Math.round(c.x * t - camX), Math.round(c.y * t - camY), u);

    // A command failed: a red glow, and stones that fall. Those that lie on the floor are behind the dwarves.
    for (const f of sim.flashes) {
      if (inSight(f.x, f.y)) shine(f.x + 0.5, f.y + 0.5, PAL.red, Math.max(0, f.ttl / f.maxTtl) * 0.8);
    }

    const stones = lying => {
      for (const s of sim.stones) {
        const up = lift(s);
        if (up === null || !up !== lying || !inSight(s.x, s.floor)) continue;
        this.big(ctx, "fallen_stone", s.kind, Math.round(s.x * t - camX), Math.round((s.floor - up) * t - camY), u, false, fade(s));
      }
      ctx.globalAlpha = 1;
    };
    stones(true);

    drawSigns(ctx, this, r, crowd, nowMs);

    // Who stands farther back is drawn first, and a table hides the feet of those behind it
    const units = unitsInSight(r);
    for (const { d, unit } of [...units.map(unit => ({ row: unit.y, unit })), ...this.over.filter(lit).map(d => ({ row: d.row - 0.5, d }))].sort((a, b) => a.row - b.row)) {
      if (d) stand(d); else drawDwarf(ctx, this, r, unit, nowMs);
    }
    if (!reducedMotion) stones(false);
    drawSurfaceOver(ctx, this, r, nowMs);
    drawOverheads(ctx, this, r, units, nowMs);

    // Rock chips & forge sparks
    for (const p of sim.particles) {
      if (!inSight(p.x, p.y)) continue;
      ctx.globalAlpha = Math.max(0, p.ttl / p.maxTtl);
      ctx.fillStyle = PAL[p.color] || PAL.yellow;
      const sz = Math.max(2, Math.floor(t / 5));
      ctx.fillRect(Math.round(p.x * t - camX) + (t >> 1), Math.round(p.y * t - camY) + (t >> 1), sz, sz);
    }
    ctx.globalAlpha = 1;
    return true;
  }
}
