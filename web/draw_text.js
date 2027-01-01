import { CP437 } from "./tiles.js";
import { G, PAL, PROVIDER_COLOR } from "./palette.js";
import { drawWorksText } from "./works_draw.js";
import { drawBubbles } from "./bubbles.js";
import { drawBuildersText } from "./builders.js";
import { bedOf, bubblesOf, doorSide } from "./draw_units.js";
import { glyphOf } from "./plans.js";
import { census, drawEdges, drawSigns } from "./signs.js";
import { StillMap } from "./still.js";
import { fade, lift } from "./stones.js";

// The screen of a terminal, two letters, over the edge of its desk: the paper, the ink, the letters
const SCREENS = { off: ["black", "dgray", ">_"], run: ["dgreen", "green", ">_"], ok: ["dgreen", "white", "√ "], fail: ["dred", "white", "X "] };

export class TextDrawer {
  constructor() {
    this.atlas = new Map();
    this.still = new StillMap();
    this._buildAtlases();
  }

  _buildAtlases() {
    for (const [name, hex] of Object.entries(PAL)) {
      const c = document.createElement("canvas");
      c.width = 256 * 8;
      c.height = 8;
      const ctx = c.getContext("2d");
      const img = ctx.createImageData(256 * 8, 8);
      const r = parseInt(hex.slice(1, 3), 16), g = parseInt(hex.slice(3, 5), 16), b = parseInt(hex.slice(5, 7), 16);
      const d = img.data;
      for (let ch = 0; ch < 256; ch++) {
        const base = ch * 8;
        for (let row = 0; row < 8; row++) {
          const bits = CP437[base + row];
          for (let col = 0; col < 8; col++) {
            if ((bits & (0x80 >> col)) !== 0) {
              const idx = ((row * 256 * 8) + ch * 8 + col) * 4;
              d[idx] = r; d[idx + 1] = g; d[idx + 2] = b; d[idx + 3] = 255;
            }
          }
        }
      }
      ctx.putImageData(img, 0, 0);
      this.atlas.set(name, c);
    }
  }

  _paint(ctx, world, t, { x: x0, y: y0, w, h }) {
    ctx.fillStyle = PAL.black;
    ctx.fillRect(x0 * t, y0 * t, w * t, h * t);
    for (let y = y0; y < y0 + h; y++) {
      for (let x = x0; x < x0 + w; x++) {
        const i = world.idx(x, y);
        const gl = world.glyph[i];
        if (!gl || gl === G.SPACE) continue;
        let fg = world.fg[i], alpha = world.alpha[i];
        const tl = world.torchLight[i];
        if (world.walkable[i] && (gl === G.FDOT || gl === G.MIDDOT) && fg === "dgray") {
          if (tl > 0.35) { fg = "dyellow"; alpha = 0.45 + tl * 0.35; }
          else alpha = 0.48;
        }
        const atl = this.atlas.get(fg) || this.atlas.get("gray");
        ctx.globalAlpha = alpha;
        ctx.drawImage(atl, gl * 8, 0, 8, 8, x * t, y * t, t, t);
      }
    }
  }

  draw(ctx, r, nowMs) {
    const { world, sim, tile: t, camX, camY, viewW, viewH, reducedMotion } = r;
    const { still } = this, paint = (g, box) => this._paint(g, world, t, box);
    if (!still.update(world, t, paint, { x: r.camX / t, y: r.camY / t, w: r.viewW / t, h: r.viewH / t }) && still.todo.length) still.rest(paint);
    this.still.show(ctx, r);

    const drawG = (gl, col, tx, ty, a = 1) => {
      const px = Math.round(tx * t - camX), py = Math.round(ty * t - camY);
      if (px + t < 0 || py + t < 0 || px >= viewW || py >= viewH) return;
      ctx.globalAlpha = a;
      ctx.drawImage(this.atlas.get(col) || this.atlas.get("white"), gl * 8, 0, 8, 8, px, py, t, t);
    };
    const drawBg = (col, tx, ty, a = 1) => {
      const px = Math.round(tx * t - camX), py = Math.round(ty * t - camY);
      if (px + t < 0 || py + t < 0 || px >= viewW || py >= viewH) return;
      ctx.globalAlpha = a;
      ctx.fillStyle = PAL[col] || col;
      ctx.fillRect(px, py, t, t);
    };

    const tick = Math.floor(nowMs / 360);
    const blinkOn = reducedMotion ? true : (Math.floor(nowMs / 420) % 2 === 0);

    // The water of the brook moves, and so do the flames. In a hall without work they are out.
    const crowd = census(world, sim);
    if (!reducedMotion) {
      for (const b of world.brook) {
        if ((b.x + tick) % 5 === 0) { drawBg("black", b.x, b.y); drawG(G.WATER, "cyan", b.x, b.y, 0.9); }
      }
    }
    for (const tr of world.torches) {
      const lit = !tr.hall || crowd.halls.has(tr.hall), fl = reducedMotion ? 2 : (tr.x * 7 + tr.y * 13 + Math.floor(nowMs / 240)) % 4;
      drawBg("black", tr.x, tr.y);
      drawG(G.TORCH, !lit ? "dgray" : fl === 0 ? "orange" : "yellow", tr.x, tr.y, lit && fl === 1 ? 0.78 : 1);
    }
    ctx.globalAlpha = 1;
    drawWorksText(ctx, this, r, nowMs);

    drawEdges(ctx, this, r, crowd, true);

    for (const { x, y, state } of world.terminals.all) {
      const [paper, ink, letters] = SCREENS[state];
      for (const i of [0, 1]) {
        drawBg(paper, x + i, y);
        if (i === 0 || state !== "run" || blinkOn) drawG(glyphOf(letters[i]), ink, x + i, y);
        drawBg("black", x + i, y + 1);
        drawG(glyphOf("╘╛"[i]), "dyellow", x + i, y + 1);
      }
    }

    // A command failed: a red glow, and stones that fall
    for (const f of sim.flashes) {
      const a = Math.max(0, f.ttl / f.maxTtl) * 0.75;
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) drawBg(f.color, Math.round(f.x) + dx, Math.round(f.y) + dy, a);
    }
    for (const s of sim.stones) {
      const up = lift(s);
      if (up !== null && !(up && reducedMotion)) drawG(glyphOf(s.kind % 2 ? "·" : "•"), "gray", s.x, s.floor - up, fade(s));
    }

    // Caravan
    const car = sim.caravanPosition();
    if (car) {
      drawBg("black", car.x, car.y); drawG(G.CARAVAN, "yellow", car.x, car.y);
      drawG(G.CARAVAN, "orange", car.x - 1, car.y, 0.9);
    }

    if (r.builders) r.builders.sync(world, sim, nowMs, reducedMotion);
    drawSigns(ctx, this, r, crowd, nowMs, true);

    // Dwarves
    const units = [...sim.activeUnits.values()].sort((a, b) => {
      const rk = u => (u.id === r.selectedId ? 4 : u.status === "waiting" ? 3 : u.status === "working" ? 2 : 1);
      return rk(a) - rk(b);
    });
    for (const u of units) {
      const glyph = u.parent ? G.APPRENTICE : G.DWARF;
      let col = PROVIDER_COLOR[u.provider] || "gray", alpha = 1;
      const room = world.getRoom(Math.round(u.x), Math.round(u.y));
      if (u.status === "failed") col = "red";
      else if (u.status === "stopped") { col = "gray"; alpha = 0.72; }
      else if (room && room.kind === "dormitory") alpha = 0.55;

      const px = Math.round(u.x * t - camX), py = Math.round(u.y * t - camY);

      if (u.status === "waiting" && !u.path.length && sim.isPermissionWait(u)) {
        const dir = doorSide(world, u);
        drawBg("black", u.x + dir, u.y); drawG(G.HASH, "yellow", u.x + dir, u.y, 0.95);
        drawBg("black", u.x + 2 * dir, u.y); drawG(G.DWARF, "white", u.x + 2 * dir, u.y, 0.95);
      } else if (u.blockEffect && u.blockEffect.until > sim.simTime) {
        drawBg("black", u.x + 1, u.y); drawG(G.DWARF, "red", u.x + 1, u.y, 0.95);
      }

      const job = sim.jobOf(u);

      drawBg("black", u.x, u.y, 1);
      if (u.status === "waiting") {
        drawBg(blinkOn ? "yellow" : "black", u.x, u.y, 1);
        drawG(glyph, blinkOn ? "black" : "yellow", u.x, u.y, 1);
      } else {
        drawG(glyph, col, u.x, u.y, alpha);
        if (room && room.kind === "dormitory" && u.path.length === 0) drawG(122, "blue", u.x, u.y - 1, 0.75);
        else if (u.status === "failed" && bedOf(world, u) !== undefined) drawG(G.X_UP, "red", u.x, u.y - 1);
        else if ((job || {}).k === "sleep" && u.path.length === 0) drawG(122, "cyan", u.x, u.y - 1, blinkOn ? 1 : 0.6);
      }

      if (u.id === r.selectedId) {
        ctx.globalAlpha = 1;
        ctx.strokeStyle = PAL.white;
        ctx.lineWidth = Math.max(2, Math.floor(t / 8));
        ctx.strokeRect(px - 2, py - 2, t + 4, t + 4);
      }
    }

    if (r.builders) drawBuildersText(ctx, this, r, r.builders, nowMs);
    drawBubbles(ctx, this, r, nowMs, bubblesOf(r, units), true);

    for (const p of sim.particles) drawG(p.glyph, p.color, p.x, p.y, Math.max(0, p.ttl / p.maxTtl));
    ctx.globalAlpha = 1;
  }
}
