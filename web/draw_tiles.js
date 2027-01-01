// The graphics look: what stands still is painted once, then come the fires, the machines, the dwarves and the signs.
import { G, PAL } from "./palette.js";
import { IS_TV, BEAT_MS, TV_QUIET_MS } from "./cadence.js";
import { SPRITES } from "./sprites.js";
import { SURFACE_ROWS, drawSurfaceLive, drawSurfaceOver, drawSurfaceStatic } from "./draw_surface.js";
import { drawDwarf, drawOverheads, unitsInSight } from "./draw_units.js";
import { drawBuildersGfx, drawBuildersMask, drawMasonSprite } from "./builders.js";
import { drawHallSignals, drawKegDrips, drawLinkedPortal, drawLivingMines, drawMineTrains, drawSwarmAndRituals, paintHallHeraldry, trainActive } from "./hall_fx.js";
import { REPLACED_HALL_SPRITES, drawDeskCurio, drawHallVariety, drawRoomVarietyLive, hallLiveSpecs, roomStyleFor } from "./room_variety.js";
import { Bakery } from "./bake.js";
import { Ledger } from "./ledger.js";
import { LightPainter, SHINE_REACH, shineOf } from "./light.js";
import { RockPainter, isEarth } from "./rock.js";
import { census, drawEdges, drawSigns } from "./signs.js";
import { StillMap } from "./still.js";
import { fade, lift } from "./stones.js";
import { drawAprons, drawWall } from "./walls.js";

const FLOOR_SPR = { corridor: "floor_corridor", great: "floor_great", dormitory: "floor_dorm", infirmary: "floor_infirm", lodge: "floor_lodge" };
const MOST_PIXELS = (IS_TV ? 8 : globalThis.navigator?.maxTouchPoints ? 16 : 60) * 1e6;   // of one picture: TVs, phones and tablets take no larger one
const NIGHT = 0.5;   // how dark a hall is where nobody works
const KEPT_MS = 45;          // what stands still is kept for so long, and only what runs is painted in every frame. A television keeps it for a beat
const GLIDE_MS = IS_TV ? 140 : KEPT_MS;   // the same behind a camera that glides: a TV needs 0.1 ms to copy a picture, but 3.5 ms if it has just been painted
const beatOf = ms => Math.floor(ms / BEAT_MS);

/** A kept picture from then is too old by now. */
const stale = (then, now) => now < then || (IS_TV ? beatOf(now) !== beatOf(then) : now - then >= KEPT_MS);
const AHEAD = 256, LEAST = 32;   // pixels of the map that the kept pictures show beyond the screen while the camera moves: in its direction, and at least
const REST_MS = 600;             // the camera rests if it has not moved for so long
const STOCK_X = [3, 18, 33], STOCK_Y = [24, 14, 4];   // where the blocks lie on the rack, the lowest shelf first

/** The place of a hall. It stays the same when another project moves in. */
const slotOf = hall => `${hall.bounds.x},${hall.rowIdx ?? hall.bounds.y}`;

/** Gives a kept picture room for so many dots. True if it is empty now. */
function fit(kept, width, height, spare, settings) {
  const now = kept.canvas;
  if (now && now.width >= width && now.height >= height && now.width <= width + spare && now.height <= height + spare) return false;
  kept.canvas = now || document.createElement("canvas");
  kept.canvas.width = width; kept.canvas.height = height;
  kept.ctx = kept.canvas.getContext("2d", settings);
  return true;
}

/** Says what a view of the map can see. */
export const sightOf = ({ camX, camY, viewW, viewH, tile: t }) => (x, y, w = 1, h = 1) => (x + w) * t > camX && (y + h) * t > camY && x * t < camX + viewW && y * t < camY + viewH;

export class TileDrawer {
  constructor(img = new Image()) {
    this.img = img;
    this.ready = img.width > 0;
    this.still = new StillMap();
    this._light = new LightPainter();
    this._rock = new RockPainter();
    this._dusk = new Map();   // how dark each hall is just now
    this._prevVersion = -1;
    this._prevHalls = new Map();   // last settled hall at each slot for before-to-after reforge snapshots
    this._prevCrowd = null;
    this._then = 0;
    this.rockMs = IS_TV ? 16 : Infinity;   // so long a TV paints new mines in one frame
    this.bake = new Bakery();
    this._mirror = null;     // the sprites the other way round
    this._scene = null;      // see _background()
    this._front = null;      // see _foreground()
    this._sheet = null;      // the sprites on a canvas
    this._screens = [];
    this._rolling = new Set();   // halls in full light with an active or braking train: painted in every frame
    this.trains = false;         // one of them rolls in sight
    this._last = 0;              // when the last picture was painted
    img.addEventListener("load", () => { this.ready = true; });
    if (!img.src) img.src = "./gfx/sprites.png";
  }

  /** A sprite of one tile, sz wide. */
  _spr(ctx, name, frame, dx, dy, sz, flip = false, alpha = 1) {
    if (this.ready && SPRITES[name]) this.big(ctx, name, frame, dx, dy, sz / 16, flip, alpha);
  }

  /** A sprite of any size. Each of its pixels becomes u wide. globalAlpha is 1 before and after it. */
  big(ctx, name, frame, dx, dy, u, flip = false, alpha = 1) {
    const [x, y, frames, w = 16, h = 16] = SPRITES[name], from = frames > 1 ? x + (frame % frames) * Math.ceil(w / 16) * 16 : x;
    if (alpha !== 1) ctx.globalAlpha = alpha;
    if (flip) ctx.drawImage(this._mirrored(), this.img.width - from - w, y, w, h, dx, dy, w * u, h * u);
    else ctx.drawImage(this._sprites(), from, y, w, h, dx, dy, w * u, h * u);
    if (alpha !== 1) ctx.globalAlpha = 1;
  }

  /** The whole sheet. A TV copies pieces of a canvas a third faster than those of an image, because a canvas already lies on its graphics card. */
  _sprites() {
    if (!this.ready) return this.img;
    if (!this._sheet) {
      const c = this._sheet = document.createElement("canvas");
      c.width = this.img.width; c.height = this.img.height;
      c.getContext("2d").drawImage(this.img, 0, 0);
    }
    return this._sheet;
  }

  /** The whole sheet in a mirror. Turning each sprite round on the map costs a TV much more. */
  _mirrored() {
    if (!this._mirror) {
      const c = this._mirror = document.createElement("canvas"), { width, height } = this.img;
      c.width = width; c.height = height;
      const g = c.getContext("2d");
      g.translate(width, 0);
      g.scale(-1, 1);
      g.drawImage(this.img, 0, 0);
    }
    return this._mirror;
  }

  /** A part of a sprite. */
  part(ctx, name, x, y, w, h, dx, dy, u) {
    ctx.drawImage(this._sprites(), SPRITES[name][0] + x, SPRITES[name][1] + y, w, h, dx, dy, w * u, h * u);
  }

  _floor(ctx, world, x, y, dx, dy, t) {
    const i = world.idx(x, y);
    if (isEarth(world, x, y)) return;   // rock.js paints it
    this._spr(ctx, FLOOR_SPR[world.roomKind[i]] || "floor_hall", world.roomKind[i] === "dormitory" || world.roomKind[i] === "lodge" ? y & 1 : (x + y) & 1, dx, dy, t);
    if (world.furn[i] === "door_side") this._spr(ctx, "door_side", 0, dx, dy, t);
  }

  /** Something is still to be painted where the camera does not look, or a mine on a slow computer. */
  get busy() { return this.still.todo.length > 0 || this._rock.waits(); }

  /** Paints what has changed of all that stands still. With a view, only what the camera sees now and one piece of the rest in each frame that has nothing else to paint. */
  refresh(world, t, view = null) {
    const { still, _rock: rock, _light: light } = this;
    if (this._decor !== world.decor) {
      this._decor = world.decor;
      this.live = world.decor.filter(d => d.live && !d.over);
      this.over = world.decor.filter(d => d.over);
      this.flat = world.decor.filter(d => d.flat);
      this.standing = world.decor.filter(d => !d.flat && !d.live && !d.over).sort((a, b) => a.row - b.row);
      this._shown = null;
    }
    // Between two whole sizes the picture is painted twice as large, where all its pixels are whole. A screen with two dots for each pixel shows them as they are.
    const large = !IS_TV && t % 16 && t > 8 && world.width * world.height * 4 * t * t <= MOST_PIXELS ? 2 * t : t;
    if (still.version === world.version && still.seen === world.turn && still.tile === large && !this.busy) return;
    rock.news(world);
    light.news(world);
    const all = { x: 0, y: 0, w: world.width, h: world.height }, paint = (ctx, box) => {
      if (this.rockMs === Infinity) rock.paint(world, box);
      light.paint(world, box);
      this._paint(ctx, world, large, box, rock.canvas, light.canvas);
    };
    // A mine that comes after its surroundings have been painted is laid into them
    const late = this.rockMs === Infinity ? [] : rock.paint(world, view || all, this.rockMs).filter(piece => piece.late);
    if (still.update(world, large, paint, view, late)) {
      this.painted = (this.painted || 0) + 1;
      for (const piece of rock._todo) piece.late = true;
    } else if (rock.waits()) {
      const [piece] = rock._todo;
      if (rock.paint(world, piece, 0)[0]?.late) still.late(piece, paint);
    } else if (still.todo.length) still.rest(paint);
  }

  _paint(ctx, world, t, box, rock, light) {
    const u = t / 16, { x: x0, w } = box, x1 = x0 + w, y0 = Math.max(SURFACE_ROWS, box.y), y1 = box.y + box.h;
    const touches = (x, y, wide, high) => x < x1 && x + wide > x0 && y < y1 && y + high > box.y;
    const piece = d => {
      if (d.sliceW) {
        const sw = d.sliceW, sh = d.sliceH || 4;
        if (!touches(d.x, d.y, sw, sh)) return;
        const height = sh * 16;
        for (let i = 0; i < sw; i++) {
          const part = !i ? 0 : i === sw - 1 ? 2 : 1;
          const px = (d.x + i) * t, py = d.y * t;
          if (d.trimDesk) {
            this.part(ctx, d.spr, part * 16, 0, 16, 32, px, py, u);
            this.part(ctx, d.spr, part * 16, 42, 16, 22, px, py + 32 * u, u);
          } else this.part(ctx, d.spr, part * 16, 0, 16, height, px, py, u);
        }
        return;
      }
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
    paintHallHeraldry(ctx, world, t);
    each((x, y, i) => { if (world.ring[i] > 0) drawWall(ctx, this, world, x, y, t, (nx, ny, px, py) => this._floor(ctx, world, nx, ny, px, py, t)); });
    drawAprons(ctx, this, world, t, box);
    this.standing.forEach(d => {
      if (d.hall && REPLACED_HALL_SPRITES.has(d.spr) && world.halls.get(d.hall)?.plan) return;
      piece(d);
    });
    for (const hall of world.halls.values()) {
      const { stock, stockCount, bounds: b } = hall;
      if (touches(stock.x, stock.y, 3, 2)) {
        for (let k = 0; k < stockCount; k++) {
          this.big(ctx, `block${(k * 2 + stock.y) % 5}`, 0, stock.x * t + STOCK_X[k % 3] * u, stock.y * t + (STOCK_Y[(k / 3) | 0] - 2) * u, u);
        }
      }
      if (hall.plan && touches(b.x, b.y, b.w, b.h)) {   // some of it stands over the walls
        drawHallVariety(ctx, hall, 0, 0, t, 0, true, true, false, { fires: [], machines: [], lamps: [] });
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

  /** Capture the settled pixels of a hall (including its cached live variety, over sprites, and dusk) BEFORE refresh(). */
  snapshotHall(hall, world, nowMs = 0) {
    const box = hall.bounds || hall;
    const { tile: st, canvas: src, high } = this.still;
    if (!st || !high) return null;
    const slotKey = `${box.x},${hall.rowIdx ?? box.y}`;
    const prevHall = this._prevHalls.get(slotKey);
    const srcBox = prevHall?.bounds || box;
    const sx = srcBox.x * st, sy = srcBox.y * st, sw = box.w * st, sh = box.h * st;
    if (sw <= 0 || sh <= 0) return null;
    const snap = document.createElement("canvas");
    snap.width = sw;
    snap.height = sh;
    const sctx = snap.getContext("2d");
    sctx.imageSmoothingEnabled = false;
    sctx.fillStyle = "#09070d";
    sctx.fillRect(0, 0, sw, sh);
    // Copy whatever existed in that rectangle (old hall pixels, or raw bedrock if this row just opened).
    const cx0 = Math.max(0, sx), cy0 = Math.max(0, sy);
    const cx1 = Math.min(src.width, sx + sw), cy1 = Math.min(high, sy + sh);
    if (cx1 > cx0 && cy1 > cy0) {
      sctx.drawImage(src, cx0, cy0, cx1 - cx0, cy1 - cy0, cx0 - sx, cy0 - sy, cx1 - cx0, cy1 - cy0);
    }
    const u = st / 16;
    const prevLit = Boolean(prevHall && this._prevCrowd?.halls.has(prevHall.id));
    for (const d of this.live || []) {
      if (d.x >= srcBox.x && d.x < srcBox.x + srcBox.w && d.y >= srcBox.y && d.y < srcBox.y + srcBox.h) {
        if (prevHall && d.hall && REPLACED_HALL_SPRITES.has(d.spr)) continue;
        this.big(sctx, d.spr, 0, Math.round((d.x - srcBox.x) * st), Math.round((d.y - srcBox.y) * st), u, d.flip);
      }
    }
    // StillMap already includes the baked hall variety & lighting; attach live fire specs for seamless hold/sweep.
    const liveSpec = prevHall ? hallLiveSpecs(prevHall) : null;
    if (liveSpec?.fires.length) {
      snap._fires = liveSpec.fires.map(f => ({ ...f, lit: prevLit }));
    }
    // Draw over sprites (stair_lamp, mine_mouth, desk_long + curio) after variety, matching live draw order
    for (const d of this.over || []) {
      if (d.x >= srcBox.x && d.x < srcBox.x + srcBox.w && d.y >= srcBox.y && d.y < srcBox.y + srcBox.h) {
        const dx = Math.round((d.x - srcBox.x) * st), dy = Math.round((d.y - srcBox.y) * st);
        this.big(sctx, d.spr, 0, dx, dy, u, d.flip);
        if (d.spr === "desk_long" && prevHall) {
          drawDeskCurio(sctx, dx, dy, u, roomStyleFor(prevHall.seed).desk, nowMs, true, prevLit);
        }
      }
    }
    // Apply the hall's current dusk veil so a dark reused hall never flashes bright on frame 0 of a reforge
    const duskKey = prevHall ? `${srcBox.x},${prevHall.rowIdx ?? srcBox.y}` : slotKey;
    const dark = this._dusk.get(duskKey) || 0;
    if (dark > 0.01) {
      sctx.globalAlpha = dark;
      sctx.fillStyle = "#09070d";
      sctx.fillRect(0, 0, sw, sh);
      sctx.globalAlpha = 1;
    }
    return snap;
  }

  /** Halls where nobody works lie in the dark, and so do their mines. The light goes and comes slowly. */
  _drawDusk(ctx, r, crowd, nowMs) {
    const { world, tile: t, camX, camY } = r, share = r.reducedMotion ? 1 : Math.min(1, Math.max(0, nowMs - this._then) / 900);
    this._then = nowMs;
    for (const { id, side, outer, step, rowIdx, bounds: b } of world.halls.values()) {
      const slot = `${b.x},${rowIdx ?? b.y}`;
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

  /** Everything behind the dwarves, without the trains that roll and the screens of the mines. */
  _background(ctx, r, crowd, nowMs, stand) {
    const { world } = r;
    const beatMs = IS_TV ? nowMs - nowMs % BEAT_MS : nowMs;
    const slowMs = IS_TV ? nowMs - nowMs % TV_QUIET_MS : nowMs;
    this._rolling.clear();
    for (const hall of world.halls.values()) if (crowd.halls.has(hall.id) && !this._dusk.get(slotOf(hall)) && trainActive(world, hall)) this._rolling.add(hall.id);
    this.still.show(ctx, r);
    drawSurfaceLive(ctx, this, r, beatMs, slowMs);
    for (const d of this._shown.live) stand(d);
    drawRoomVarietyLive(ctx, r, crowd, nowMs, slowMs);
    drawMineTrains(ctx, r, nowMs, hall => !this._rolling.has(hall.id));
    for (const d of this.over) if (d.hall && !crowd.halls.has(d.hall)) stand(d);
    this._drawDusk(ctx, r, crowd, nowMs);
    drawHallSignals(ctx, r, crowd, slowMs, this.bake);
    drawLivingMines(ctx, r, slowMs);
    drawLinkedPortal(ctx, r, slowMs, this.bake);
    drawKegDrips(ctx, r, beatMs);
    drawEdges(ctx, this, r, crowd);
  }

  /**
   * The part of the map that the kept pictures show. While the camera rests, that is what the screen shows. While it glides, they also show what comes next,
   * so that most frames only copy them from another place. Null if the camera jumps, or if its steps are no whole dots: then a kept picture is of no use.
   */
  _aim(r, nowMs) {
    const { camX, camY, viewW, viewH, tile, dpr, world } = r, c = this._camera ??= { area: null };
    const same = c.tile === tile && c.world === world && c.viewW === viewW && c.viewH === viewH && c.dpr === dpr, dx = camX - c.camX, dy = camY - c.camY, moved = !same || dx !== 0 || dy !== 0;
    Object.assign(c, { camX, camY, viewW, viewH, tile, world, dpr });
    if (moved) c.then = nowMs;
    if (!same || Math.max(Math.abs(dx), Math.abs(dy)) > AHEAD / 4 || (moved && !Number.isInteger(dpr))) return c.area = null;
    const a = c.area;
    if (!moved && (!a || Math.abs(nowMs - c.then) >= REST_MS)) {
      if (!a || a.camX !== camX || a.camY !== camY || a.viewW !== viewW || a.viewH !== viewH) c.area = { camX, camY, viewW, viewH, fromX: camX, fromY: camY };
    } else if (!a || camX < a.camX || camY < a.camY || camX + viewW > a.camX + a.viewW || camY + viewH > a.camY + a.viewH) {
      // Both directions come to their end at the same time, if the camera goes on as it has since the last time
      const wayX = a ? camX - a.fromX : dx, wayY = a ? camY - a.fromY : dy, most = Math.max(Math.abs(wayX), Math.abs(wayY), 1);
      const moreX = Math.max(LEAST, Math.round(AHEAD * Math.abs(wayX) / most)), moreY = Math.max(LEAST, Math.round(AHEAD * Math.abs(wayY) / most));
      c.area = { camX: wayX < 0 ? camX - moreX : camX, camY: wayY < 0 ? camY - moreY : camY, viewW: viewW + moreX, viewH: viewH + moreY, fromX: camX, fromY: camY };
    }
    return c.area;
  }

  /** The renderer as the kept pictures need it: with another camera, if they show more than the screen. */
  _viewOf(r, area) {
    if (!area || (area.viewW === r.viewW && area.viewH === r.viewH)) return r;
    if (this._view?.of !== r) this._view = Object.assign(Object.create(r), { of: r });
    return Object.assign(this._view, { camX: area.camX, camY: area.camY, viewW: area.viewW, viewH: area.viewH });
  }

  /** Opens a kept picture for an area. */
  _open(kept, r, area, settings) {
    const { dpr } = r, { width, height } = r.ctx.canvas, wide = width + Math.round((area.viewW - r.viewW) * dpr), high = height + Math.round((area.viewH - r.viewH) * dpr);
    const spare = (AHEAD + LEAST) * Math.ceil(dpr), glides = area.viewW !== r.viewW;
    if (fit(kept, glides ? width + AHEAD * dpr : wide, glides ? height + AHEAD * dpr : high, spare, settings) || kept.area !== area || kept.turn !== this.bake.turn) kept.then = -Infinity;
    kept.area = area; kept.turn = this.bake.turn;
    return kept.ledger.open(kept.ctx, dpr, wide, high);
  }

  /** Copies what the camera sees of a kept picture. */
  _copy(ctx, kept, { camX, camY, dpr }) {
    const { width, height } = ctx.canvas, { area } = kept;
    ctx.drawImage(kept.canvas, (camX - area.camX) * dpr, (camY - area.camY) * dpr, width, height, 0, 0, width / dpr, height / dpr);
  }

  /** The same, kept as one picture. Its fires and its water need fewer pictures a second than a dwarf who runs. */
  _sceneOf(r, view, area, crowd, nowMs, stand) {
    const s = this._scene ??= { then: -Infinity, ledger: new Ledger() }, { width, height } = r.ctx.canvas;
    if (s.area === area && s.wide === width && s.high === height && !(view === r ? stale(s.then, nowMs) : nowMs < s.then || nowMs - s.then >= GLIDE_MS) && s.painted === this.painted) return s;
    if (s.painted !== this.painted || s.wide !== width || s.high !== height) s.then = -Infinity;
    const g = this._open(s, r, area, { alpha: false }), whole = !this._even || s.then === -Infinity;
    Object.assign(s, { then: nowMs, painted: this.painted, wide: width, high: height });
    if (!this.still.covers(view)) { g.fillStyle = PAL.black; g.fillRect(0, 0, view.viewW, view.viewH); }
    this._background(g, view, crowd, nowMs, d => stand(d, g));
    g.close(whole, false);
    return s;
  }

  /** Someone in sight walks, falls or builds, so all that stands before the map is looked at in every frame. */
  hurry({ sim, builders }, inSight) {
    const span = (x0, y0, x1, y1, m) => inSight(Math.min(x0, x1) - m, Math.min(y0, y1) - m, Math.abs(x1 - x0) + 2 * m, Math.abs(y1 - y0) + 2 * m);
    for (const f of sim.flashes) if (inSight(f.x - SHINE_REACH, f.y - SHINE_REACH, 1 + 2 * SHINE_REACH, 1 + 2 * SHINE_REACH)) return true;
    for (const b of sim.beams || []) if (span(b.fx, b.fy, b.tx, b.ty, 2)) return true;
    for (const h of sim.handoffs || []) {
      const dst = sim.activeUnits.get(h.toId);
      if (span(h.fx, h.fy, dst ? dst.x : h.tx, dst ? dst.y : h.ty, 3)) return true;
    }
    for (const m of sim.merges || []) if (inSight(m.x - 2, m.y - 4, 5, 6)) return true;
    for (const c of sim.compactions || []) if (span(c.x, c.y, c.tx, c.ty, 3)) return true;
    if (builders) {
      for (const job of builders.active.values()) if (inSight(job.bounds.x, job.bounds.y, job.bounds.w, job.bounds.h)) return true;
      if (builders.masons.some(m => m.path.length && inSight(m.x, m.y))) return true;
    }
    for (const s of sim.stones) {
      const up = lift(s);
      if (up !== 0 && inSight(s.x, s.floor - (up ?? s.high), 1, (up ?? s.high) + 1)) return true;
    }
    for (const u of sim.activeUnits.values()) if (u.path.length && inSight(u.x - 1, u.y - 1, 3, 3)) return true;
    return false;
  }

  /**
   * All that stands before the map, kept as one picture. While nobody hurries it is looked at less often, and not in the same frame as the one behind it if the next one follows soon.
   * While the camera glides it comes without the bubbles: those keep inside the screen, so they are painted in every frame.
   */
  _frontOf(r, view, area, nowMs, tools) {
    const f = this._front ??= { then: -Infinity, ledger: new Ledger() }, { width, height } = r.ctx.canvas;
    const sig = `${this.painted}|${r.selectedId}|${r.hover?.unit?.id}|${width}|${height}`;
    const waits = this._scene.then === nowMs && nowMs - this._last < (IS_TV ? BEAT_MS : BEAT_MS / 2) && nowMs - f.then < 2 * BEAT_MS;
    const moving = this.hurry(r, tools.seen);
    // Repaint the landing pose even when the last walker stops within a beat.
    if (moving || f.moving || f.area !== area || f.sig !== sig || (!waits && stale(f.then, nowMs))) {
      const g = this._open(f, r, area), whole = !this._even || f.then === -Infinity;
      f.then = nowMs; f.sig = sig; f.moving = moving;
      this._foreground(g, view, nowMs, tools);
      if (view === r) this._overheads(g, r, nowMs);
      g.close(whole);
    }
    return f;
  }

  _overheads(ctx, r, nowMs) { drawOverheads(ctx, this, r, unitsInSight(r), nowMs); }

  /** Everything before the map, without the bubbles: screens, signs and dwarves. */
  _foreground(ctx, r, nowMs, { crowd, fast, inSight, lit, stand }) {
    const { world, sim, tile: t, camX, camY, reducedMotion } = r, u = t / 16;
    const shine = (x, y, color, strength) => {
      if (!inSight(x - SHINE_REACH, y - SHINE_REACH, 2 * SHINE_REACH, 2 * SHINE_REACH)) return;   // a light is seen before its lamp is
      const wide = 2 * SHINE_REACH * t;
      ctx.globalAlpha = strength;
      ctx.drawImage(shineOf(color), Math.round((x - SHINE_REACH) * t - camX), Math.round((y - SHINE_REACH) * t - camY), wide, wide);
    };
    const screens = this._screens;
    screens.length = 0;
    for (const c of world.terminals.all) if (c.state !== "off" && inSight(c.x - SHINE_REACH, c.y - SHINE_REACH, c.w + 2 * SHINE_REACH, c.h + 2 * SHINE_REACH)) screens.push(c);
    for (const c of screens) shine(c.x + c.w / 2, c.y + 0.75, c.state === "fail" ? PAL.red : PAL.green, 0.4);
    ctx.globalAlpha = 1;
    for (const c of screens) if (inSight(c.x, c.y, c.w, c.h)) this.big(ctx, `terminal_${c.state}`, fast + c.n * 2, Math.round(c.x * t - camX), Math.round(c.y * t - camY), u);

    // A command failed: a red glow, and stones that fall. Those that lie on the floor are behind the dwarves.
    for (const f of sim.flashes) {
      shine(f.x + 0.5, f.y + 0.5, PAL.red, Math.max(0, f.ttl / f.maxTtl) * 0.8);
    }
    ctx.globalAlpha = 1;

    const stones = lying => {
      for (const s of sim.stones) {
        const up = lift(s);
        if (up === null || !up !== lying || !inSight(s.x, s.floor)) continue;
        this.big(ctx, "fallen_stone", s.kind, Math.round(s.x * t - camX), Math.round((s.floor - up) * t - camY), u, false, fade(s));
      }
    };
    stones(true);

    if (r.builders) drawBuildersMask(ctx, r, r.builders, nowMs);
    drawSigns(ctx, this, r, crowd, nowMs);

    // Who stands farther back is drawn first, and a table hides the feet of those behind it
    const units = unitsInSight(r), allUnits = [...sim.activeUnits.values()];
    const parentIds = new Set(), actors = [];
    for (const u of allUnits) if (u.parent) parentIds.add(u.parent);
    for (const unit of units) actors.push({ row: unit.y, unit });
    if (r.builders) for (const mason of r.builders.visibleMasons(world, sim, nowMs, reducedMotion)) actors.push({ row: mason.y, mason });
    for (const d of this.over) {
      if (lit(d) && inSight(d.x, d.y, 8, 8) && (!r.builders || r.builders.revealed(d.hall, d.x + 1, nowMs))) actors.push({ row: d.row - 0.5, d });
    }
    actors.sort((a, b) => a.row - b.row);
    for (const item of actors) {
      if (item.d) stand(item.d, ctx);
      else if (item.mason) drawMasonSprite(ctx, item.mason, r, nowMs);
      else drawDwarf(ctx, this, r, item.unit, nowMs, allUnits, parentIds);
    }
    drawSwarmAndRituals(ctx, r, units, nowMs);
    if (r.builders) drawBuildersGfx(ctx, r, r.builders, nowMs);
    if (!reducedMotion) stones(false);
    drawSurfaceOver(ctx, this, r, nowMs);
  }

  draw(ctx, r, nowMs) {
    if (!this.ready) return false;
    const { world, sim, tile: t, camX, camY, viewW, viewH, reducedMotion } = r, u = t / 16;
    this.bake.begin(t, r.dpr);
    this._even = t * r.dpr % 16 === 0;   // else which dot of a sprite is taken depends on the clip, and a kept picture is always painted whole
    // Sync builders BEFORE refresh() overwrites this.still so any changed hall snapshots its old pixels first.
    if (r.builders) r.builders.sync(world, sim, nowMs, reducedMotion, hall => this.snapshotHall(hall, world, nowMs));
    const area = reducedMotion ? null : this._aim(r, nowMs), view = this._viewOf(r, area);
    this.refresh(world, t, { x: view.camX / t, y: view.camY / t, w: view.viewW / t, h: view.viewH / t });
    if (this._prevVersion !== world.version) {
      this._prevVersion = world.version;
      this._prevHalls.clear();
      for (const hall of world.halls.values()) this._prevHalls.set(slotOf(hall), hall);
    }
    // The pieces that move, without those which the halls with a plan paint in their own way
    this._shown ??= { live: this.live.filter(d => !(d.hall && REPLACED_HALL_SPRITES.has(d.spr) && world.halls.get(d.hall)?.plan)) };

    const anim = reducedMotion ? 0 : Math.floor(nowMs / 360);
    const fast = reducedMotion ? 0 : Math.floor(nowMs / 240);
    const crowd = census(world, sim);
    const seen = sightOf(r), inSight = view === r ? seen : sightOf(view);   // by the screen, and by the kept pictures

    const slowMs = IS_TV ? nowMs - nowMs % TV_QUIET_MS : nowMs;
    // Fires and lamps go out where nobody works (third frame). Desk curios sit cleanly on top of desk_long.
    const lit = d => !d.hall || crowd.halls.has(d.hall);
    const stand = (d, g = ctx) => {
      const [, , frames, w = 16, h = 16] = SPRITES[d.spr];
      if (!inSight(d.x, d.y, w / 16, h / 16)) return;
      const awake = lit(d);
      let frame = 0;
      if (frames === 3) frame = awake ? (fast + Math.round(d.x)) & 1 : 2;
      else if (d.live && awake) frame = anim & 1;
      const px = Math.round(d.x * t - view.camX), py = Math.round(d.y * t - view.camY);
      this.big(g, d.spr, frame, px, py, u, d.flip);
      if (d.spr === "desk_long" && d.hall) {
        const hall = world.halls.get(d.hall);
        if (hall?.plan) drawDeskCurio(g, px, py, u, roomStyleFor(hall.seed).desk, slowMs, reducedMotion, awake);
      }
    };
    if (area) this._copy(ctx, this._sceneOf(r, view, area, crowd, nowMs, stand), r);
    else {
      ctx.fillStyle = PAL.black;
      ctx.fillRect(0, 0, viewW, viewH);
      this._background(ctx, r, crowd, nowMs, d => stand(d));
    }
    this.trains = drawMineTrains(ctx, r, nowMs, hall => this._rolling.has(hall.id));
    const tools = { crowd, fast, inSight, seen, lit, stand };
    if (area) this._copy(ctx, this._frontOf(r, view, area, nowMs, tools), r);
    else this._foreground(ctx, r, nowMs, tools);
    if (!area || view !== r) this._overheads(ctx, r, nowMs);

    // Rock chips & forge sparks
    const sz = Math.max(2, Math.floor(t / 5));
    for (const p of sim.particles) {
      if (!seen(p.x, p.y)) continue;
      ctx.globalAlpha = Math.max(0, p.ttl / p.maxTtl);
      ctx.fillStyle = PAL[p.color] || PAL.yellow;
      ctx.fillRect(Math.round(p.x * t - camX) + (t >> 1), Math.round(p.y * t - camY) + (t >> 1), sz, sz);
    }
    ctx.globalAlpha = 1;
    this._prevCrowd = crowd;
    this._last = nowMs;
    this.bake.flush();
    return true;
  }
}
