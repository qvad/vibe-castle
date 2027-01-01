import { G, PAL, PROVIDER_COLOR } from "./palette.js";
import { forgetKept } from "./bake.js";
import { TextDrawer } from "./draw_text.js";
import { TileDrawer } from "./draw_tiles.js";
import { Builders } from "./builders.js";
import { HALLS_Y } from "./halls.js";

/** The steps of the zoom: how many pixels wide a tile is, in both looks. */
export const SIZES = [8, 16, 24, 32, 40, 48];
const ROOMY = 74;   // as many rows as two rows of halls need

function loadGfxPref() {
  try {
    const v = localStorage.getItem("vibe-castle-gfx");
    return v === null ? true : v === "1";
  } catch {
    return true;
  }
}

export class Renderer {
  constructor(canvas, world, sim) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d", { alpha: false });
    this.world = world;
    this.sim = sim;

    this.gfx = loadGfxPref();
    this.tile = 16;
    this.camX = 0;
    this.camY = 0;
    this.viewW = 1;
    this.viewH = 1;
    this.dpr = 1;
    this.selectedId = null;
    this.follow = false;
    this.hover = null;
    this.numbers = null;
    this.lastBubbles = [];
    this._savedView = null;
    this.reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    this.textDrawer = new TextDrawer();
    this.tileDrawer = new TileDrawer();
    this.builders = new Builders();
    // A browser may take back the memory of its graphics card, and then every kept picture is empty
    canvas.addEventListener("contextrestored", () => {
      forgetKept();
      this.textDrawer = new TextDrawer();
      this.tileDrawer = new TileDrawer(this.tileDrawer.img);
      this._ovScale = 0;
    });

    this.ovStatic = document.createElement("canvas");
    this.ovCtx = this.ovStatic.getContext("2d", { alpha: false });
    this._ovScale = 0;
    this._ovSeen = {};   // what world.news() told the small map
  }

  resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, this.maxDpr || 2);
    const w = Math.max(1, this.canvas.clientWidth);
    const h = Math.max(1, this.canvas.clientHeight);
    if (this.canvas.width !== Math.round(w * dpr) || this.canvas.height !== Math.round(h * dpr)) {
      this.canvas.width = Math.round(w * dpr);
      this.canvas.height = Math.round(h * dpr);
    }
    this.viewW = w;
    this.viewH = h;
    this.dpr = dpr;
  }

  toggleGfx() {
    // Keep the exact world coordinate in the center of the view
    this.resize();
    const cx = (this.camX + this.viewW / 2) / this.tile;
    const cy = (this.camY + this.viewH / 2) / this.tile;
    this.gfx = !this.gfx;
    try { localStorage.setItem("vibe-castle-gfx", this.gfx ? "1" : "0"); } catch {}
    this.camX = Math.round(cx * this.tile - this.viewW / 2);
    this.camY = Math.round(cy * this.tile - this.viewH / 2);
    this._clampCam();
    return this.gfx;
  }

  startView() {
    this.resize();
    this._savedView = null;
    const w = this.world.width;
    const choices = SIZES.slice(1);
    let best = 16;
    for (const sz of choices) {
      if (w * sz <= this.viewW) best = sz;
    }
    this.tile = best;
    this.camX = Math.round((w * this.tile - this.viewW) / 2);
    const rows = this.world.rowsIn(this.viewH / this.tile), end = this.world.endOf(rows);
    this.camY = Math.max(0, Math.min((HALLS_Y - 1) * this.tile, (end - 1) * this.tile - this.viewH));
    this._showWork();
    this._opening = { x: this.camX, y: this.camY, tile: this.tile, end };
  }

  /** When the first view shows nobody at work, as in a narrow window, move to where most dwarves work or wait. */
  _showWork() {
    const busy = [...this.sim.activeUnits.values()].filter(u => u.status === "working" || u.status === "waiting");
    const seen = () => busy.filter(u => {
      const x = (u.x + 0.5) * this.tile - this.camX, y = (u.y + 0.5) * this.tile - this.camY, edge = this.tile * 2;
      return x > edge && y > edge && x < this.viewW - edge && y < this.viewH - edge;
    }).length;
    if (!busy.length || seen()) return;
    const best = { n: 0, x: this.camX, y: this.camY };
    for (const u of busy) {
      this.centerOn(u.x, u.y);
      const n = seen();
      if (n > best.n) Object.assign(best, { n, x: this.camX, y: this.camY });
    }
    this.camX = best.x;
    this.camY = best.y;
  }

  fitWhole() {
    this.resize();
    const w = this.world.width, h = this.world.height;
    let best = 8;
    for (const sz of SIZES) {
      if (w * sz <= this.viewW && h * sz <= this.viewH) best = sz;
    }
    this.tile = best;
    this._centerWhole();
  }

  toggleWhole() {
    this.follow = false;
    if (this._savedView) {
      const v = this._savedView;
      this._savedView = null;
      this.tile = v.tile;
      this.camX = v.x;
      this.camY = v.y;
      return;
    }
    this._savedView = { x: this.camX, y: this.camY, tile: this.tile };
    this.fitWhole();
  }

  _centerWhole() {
    const mapW = this.world.width * this.tile;
    const mapH = this.world.height * this.tile;
    this.camX = Math.round((mapW - this.viewW) / 2);
    this.camY = mapH <= this.viewH ? Math.round((mapH - this.viewH) / 2) : 0;
  }

  zoom(delta, anchorX = null, anchorY = null) {
    this._savedView = null;
    const sizes = SIZES;
    let idx = sizes.indexOf(this.tile);
    if (idx < 0) {
      idx = delta > 0 ? sizes.findIndex(s => s > this.tile) : sizes.length - 1;
      if (idx < 0) idx = sizes.length - 1;
    } else {
      idx = Math.max(0, Math.min(sizes.length - 1, idx + delta));
    }
    const nextTile = sizes[idx];
    if (nextTile === this.tile) return false;
    const ax = anchorX ?? this.viewW / 2;
    const ay = anchorY ?? this.viewH / 2;
    const wx = (this.camX + ax) / this.tile;
    const wy = (this.camY + ay) / this.tile;
    this.tile = nextTile;
    this.camX = Math.round(wx * this.tile - ax);
    this.camY = Math.round(wy * this.tile - ay);
    this._clampCam();
    return true;
  }

  cycleZoom() {
    this._savedView = null;
    const sizes = SIZES.slice(1);
    const idx = sizes.indexOf(this.tile);
    const nextTile = sizes[(idx + 1) % sizes.length];
    const ax = this.viewW / 2, ay = this.viewH / 2;
    const wx = (this.camX + ax) / this.tile;
    const wy = (this.camY + ay) / this.tile;
    this.tile = nextTile;
    this.camX = Math.round(wx * this.tile - ax);
    this.camY = Math.round(wy * this.tile - ay);
    this._clampCam();
    return true;
  }

  pan(dxPx, dyPx) {
    this.follow = false;
    this._savedView = null;
    this.camX += Math.round(dxPx);
    this.camY += Math.round(dyPx);
    this._clampCam();
  }

  centerOn(tx, ty) {
    this._savedView = null;
    this.camX = Math.round((tx + 0.5) * this.tile - this.viewW / 2);
    this.camY = Math.round((ty + 0.5) * this.tile - this.viewH / 2);
    this._clampCam();
  }

  _clampCam() {
    const pad = this.tile * 4;
    /** The first and the last place of the camera on a map so many pixels long. */
    const range = (map, view) => {
      const mid = Math.round((map - view) / 2);
      return map <= view ? [mid - pad, mid + pad] : [-pad, map - view + pad];
    };
    const [left, right] = range(this.world.width * this.tile, this.viewW);
    // Below a castle with one row of halls there is still room to look at: the picture must not jump when a spare row closes
    const now = range(this.world.height * this.tile, this.viewH), roomy = range(Math.max(ROOMY, this.world.height) * this.tile, this.viewH);
    this.camX = Math.max(left, Math.min(right, this.camX));
    this.camY = Math.max(Math.min(now[0], roomy[0]), Math.min(Math.max(now[1], roomy[1]), this.camY));
  }

  screenToTile(clientX, clientY) {
    const rect = this.canvas.getBoundingClientRect();
    return {
      x: Math.floor(((clientX - rect.left) * this.viewW / rect.width + this.camX) / this.tile),
      y: Math.floor(((clientY - rect.top) * this.viewH / rect.height + this.camY) / this.tile),
    };
  }

  render(nowMs) {
    this.resize();
    // A new row may open below the first view. Leave the camera alone once the player moves it.
    const start = this._opening;
    if (start) {
      if (this.camX !== start.x || this.camY !== start.y || this.tile !== start.tile || this.follow) this._opening = null;
      else if (start.end !== this.world.endOf(this.world.rowsIn(this.viewH / this.tile))) this.startView();
    }
    if (this._mapHeight !== this.world.height) {
      this._mapHeight = this.world.height;
      this._clampCam();
    }
    if (this.follow && this.selectedId) {
      const sel = this.sim.activeUnits.get(this.selectedId);
      if (sel) this.centerOn(sel.x, sel.y);
    }
    const ctx = this.ctx;
    ctx.save();
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.imageSmoothingEnabled = false;
    if (this.gfx && this.tileDrawer.ready) {
      this.tileDrawer.draw(ctx, this, nowMs);
    } else {
      ctx.fillStyle = PAL.black;
      ctx.fillRect(0, 0, this.viewW, this.viewH);
      this.textDrawer.draw(ctx, this, nowMs);
    }
    ctx.restore();
  }

  _rebuildOverview(s) {
    const w = this.world.width, h = this.world.height;
    this.ovStatic.width = w * s;
    this.ovStatic.height = h * s;
    const ctx = this.ovCtx;
    ctx.fillStyle = PAL.black;
    ctx.fillRect(0, 0, w * s, h * s);

    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const i = y * w + x;
        const rk = this.world.roomKind[i], rp = this.world.roomProj[i];
        let col = null;
        if (this.world.isRock[i]) col = "#12151c";
        else if (rk === "surface") col = this.world.glyph[i] === G.WATER ? PAL.dblue : "#1e3c26";
        else if (rk === "corridor" || rk === "great" || rk === "dormitory" || rk === "infirmary" || rk === "lodge") {
          col = rk === "infirmary" ? "#3b1c1a" : rk === "lodge" ? "#3d2a1a" : rk === "dormitory" ? "#1b2c44" : "#2f343d";
        } else if (rk === "mine") col = "#22262e";
        else if (rp) {
          const hall = this.world.halls.get(rp);
          col = hall ? PAL[hall.theme.wall] || PAL.dgray : "#303640";
          ctx.globalAlpha = this.world.walkable[i] ? 0.35 : 0.85;
          ctx.fillStyle = col; ctx.fillRect(x * s, y * s, s, s);
          ctx.globalAlpha = 1;
          continue;
        } else {
          ctx.globalAlpha = 0.7;
          ctx.fillStyle = PAL[this.world.fg[i]] || PAL.dgray;
          ctx.fillRect(x * s, y * s, s, s);
          ctx.globalAlpha = 1;
          continue;
        }
        ctx.fillStyle = col;
        ctx.fillRect(x * s, y * s, s, s);
      }
    }
    this._ovScale = s;
  }

  renderOverview(ovCanvas, nowMs) {
    if (!ovCanvas || ovCanvas.offsetParent === null) return;
    const s = 2;
    const w = this.world.width * s, h = this.world.height * s;
    if (ovCanvas.width !== w || ovCanvas.height !== h) { ovCanvas.width = w; ovCanvas.height = h; }
    const { whole, boxes } = this.world.news(this._ovSeen);
    if (this._ovScale !== s || whole || boxes.length) this._rebuildOverview(s);
    const ctx = ovCanvas.getContext("2d", { alpha: false });
    ctx.drawImage(this.ovStatic, 0, 0);

    const blinkOn = this.reducedMotion ? true : (Math.floor(nowMs / 420) % 2 === 0);
    for (const u of this.sim.activeUnits.values()) {
      const x = Math.round(u.x) * s, y = Math.round(u.y) * s;
      if (u.status === "waiting") {
        ctx.fillStyle = blinkOn ? PAL.yellow : PAL.orange;
        ctx.fillRect(x - 1, y - 1, s + 2, s + 2);
      } else if (u.status === "working") {
        ctx.fillStyle = PAL[PROVIDER_COLOR[u.provider] || "white"];
        ctx.fillRect(x - 1, y - 1, s + 1, s + 1);
      } else if (u.status === "failed") {
        ctx.fillStyle = PAL.red;
        ctx.fillRect(x, y, s, s);
      }
    }

    const fx = Math.max(0, (this.camX / this.tile) * s), fy = Math.max(0, (this.camY / this.tile) * s);
    const fw = Math.min(w - fx, (this.viewW / this.tile) * s), fh = Math.min(h - fy, (this.viewH / this.tile) * s);
    ctx.strokeStyle = PAL.white;
    ctx.lineWidth = 1;
    ctx.strokeRect(Math.round(fx) + 0.5, Math.round(fy) + 0.5, Math.max(4, Math.round(fw) - 1), Math.max(4, Math.round(fh) - 1));
  }
}
