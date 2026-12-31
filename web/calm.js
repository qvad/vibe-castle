// Calm view: full-window map, slow autonomous camera tour, and one status line at the bottom.
import { GREAT } from "./commons.js";
import { HALLS_Y, HALL_STEP } from "./halls.js";

const GFX_SIZES = [16, 32, 48], TEXT_SIZES = [8, 16, 24, 32, 40, 48];
const HOLD_S = 14, REST_S = 20, HINT_S = 5, FADE_S = 10, IDLE_S = 3;
const HINT = "z or Escape: back. m: sound.";
const mean = (list, k) => list.reduce((s, p) => s + p[k], 0) / list.length;

export class Calm {
  constructor(world, sim, renderer) {
    this.world = world; this.sim = sim; this.renderer = renderer;
    this.lineEl = document.getElementById("calm-line");
    this.on = false; this.stop = this.glide = this._saved = this._lastLog = null;
    this.x = this.y = this.hold = this.hint = this.idle = this._seq = this._rest = this._logAge = 0;
    this._visited = new Map(); this._lineSig = "";
    window.addEventListener("pointermove", (e) => {
      if (this.on && e.pointerType !== "touch") { this.idle = 0; document.body.classList.remove("calm-idle"); }
    });
  }

  enter() {
    if (this.on) return;
    const r = this.renderer;
    this._saved = { x: r.camX, y: r.camY, tile: r.tile, gfx: r.gfx, selected: r.selectedId, follow: r.follow, savedView: r._savedView && { ...r._savedView } };
    this.manualUntil = 0;
    this.on = true; r.selectedId = null; r.follow = false;
    document.body.classList.add("calm");
    r.resize();
    r.tile = this.autoTile = this._fitHalls();
    this._visited.clear(); this._seq = this._rest = this.hold = this.idle = this._logAge = 0;
    this.stop = this.glide = null; this.hint = HINT_S; this._lastLog = this.sim.log.at(-1) || null; this._lineSig = "";
    this.stop = this._pickNext();
    this._visited.set(this.stop.key, ++this._seq);
    Object.assign(this, this._frame(this.stop));
    r.centerOn(this.x, this.y);
    this._renderLine();
  }

  leave(keep = false) {
    if (!this.on) return;
    const r = this.renderer, s = this._saved;
    const cx = (r.camX + r.viewW / 2) / r.tile, cy = (r.camY + r.viewH / 2) / r.tile;
    this.on = false; this.stop = this.glide = this._saved = null;
    document.body.classList.remove("calm", "calm-idle");
    r.resize();
    if (!keep && s) {
      const sizes = r.gfx ? GFX_SIZES : TEXT_SIZES;
      if (r.gfx === s.gfx || sizes.includes(s.tile)) { r.tile = s.tile; r.camX = s.x; r.camY = s.y; r._savedView = s.savedView; r._clampCam(); }
      else {
        r.tile = sizes.reduce((a, b) => (Math.abs(b - s.tile) < Math.abs(a - s.tile) ? b : a), 16);
        r.camX = Math.round(((s.x + r.viewW / 2) / s.tile) * r.tile - r.viewW / 2);
        r.camY = Math.round(((s.y + r.viewH / 2) / s.tile) * r.tile - r.viewH / 2);
        r._clampCam();
      }
      r.selectedId = s.selected; r.follow = s.follow;
    } else if (keep) {
      r.follow = false;
      r.camX = Math.round(cx * r.tile - r.viewW / 2); r.camY = Math.round(cy * r.tile - r.viewH / 2); r._clampCam();
    }
  }

  update(dtSec) {
    if (!this.on) return;
    if (this.idle < IDLE_S && (this.idle += dtSec) >= IDLE_S) document.body.classList.add("calm-idle");
    if (this.hint > 0) this.hint = Math.max(0, this.hint - dtSec);
    const last = this.sim.log.at(-1) || null;
    if (last !== this._lastLog) { this._lastLog = last; this._logAge = 0; }
    else if (this.hint <= 0) this._logAge += dtSec;
    this._renderLine();
    const r = this.renderer;
    if (this.manualUntil && this.manualUntil > performance.now()) return;
    if (this.sim.paused) { r.centerOn(this.x, this.y); return; }   // the window may have another size now
    // Make room for another row once. Never undo a manual zoom or zoom back and forth between jobs.
    if (r.tile !== this.autoTile) this.autoTile = null;
    if (this.autoTile) r.tile = this.autoTile = Math.min(r.tile, this._fitHalls());
    if (!this.stop) this._advance();
    if (this.glide) {
      const g = this.glide, aim = this._aim(g.to);
      if (!aim) this._advance();
      else {
        Object.assign(g.to, aim); this._step(g, "tx", "ty", this._frame(aim), dtSec);
        // At its fastest (1.875 times the mean) the picture needs five seconds to cross the window, however far the way is and also after a zoom.
        g.u = Math.min(1, g.u + dtSec / Math.max(4, (1.875 * Math.hypot(g.tx - g.fx, g.ty - g.fy) * 5) / (r.viewW / r.tile)));
        const u = g.u, s = u * u * u * (u * (6 * u - 15) + 10);
        this.x = g.fx + (g.tx - g.fx) * s; this.y = g.fy + (g.ty - g.fy) * s;
        if (u >= 1) { this.glide = null; this.hold = 0; }
      }
    } else {
      const aim = this._aim(this.stop), limit = this.stop.kind === "rest" ? REST_S : HOLD_S;
      if (!aim || (this.hold += dtSec) >= limit) this._advance();
      else {
        Object.assign(this.stop, aim);
        const frame = this._frame(aim);
        if (r.reducedMotion) Object.assign(this, frame);
        else this._step(this, "x", "y", frame, dtSec);
      }
    }
    r.centerOn(this.x, this.y);
  }

  _step(o, kx, ky, to, dtSec) {
    const a = 1 - Math.exp(-dtSec / 2.5), cap = 3 * dtSec;
    let dx = (to.x - o[kx]) * a, dy = (to.y - o[ky]) * a, d = Math.hypot(dx, dy);
    if (d > cap) { dx *= cap / d; dy *= cap / d; }
    o[kx] += dx; o[ky] += dy;
  }

  _fitHalls() {
    const { gfx, viewW, viewH } = this.renderer;
    const rows = this.world.hallRows;
    return (gfx ? GFX_SIZES : TEXT_SIZES).reduce((best, size) =>
      size >= 16 && size * GREAT.w <= viewW && size * (rows * HALL_STEP + 1) <= viewH ? size : best, 16);
  }

  /**
   * The middle of the picture for a stop: the hall with its mine, or the corridor if the halls of both sides fit in.
   * Everybody who works there is in it, also far out in the mine, and it does not go beyond the map.
   */
  _frame({ x, y, ids, project }) {
    const { viewW, viewH, tile } = this.renderer, wide = viewW / tile, high = viewH / tile, { width, halls } = this.world;
    const hall = halls.get(project);
    // At a shared scale the message can rotate between projects without moving the map. A rest has nobody to keep in sight.
    const height = this.world.hallRows * HALL_STEP;
    if (wide >= GREAT.w && high >= height + 1) {
      const up = hall ? Math.max(0, Math.ceil(HALLS_Y + height - high)) : 0;
      const left = (width - wide) / 2;
      const inside = id => {
        const u = this.sim.activeUnits.get(id), dest = u.path.at(-1) || u;
        return dest.x >= left && dest.x + 1 <= left + wide;
      };
      if (ids.length && ids.every(inside)) return { x: (width - 1) / 2, y: up + high / 2 - 0.5 };
    }
    if (hall) {
      const { x: left, y: top, w, h } = hall.bounds;
      x = left + (w - 1) / 2;
      y = high >= HALL_STEP ? top + (HALL_STEP - 1) / 2 : y < top + h ? top + (h - 1) / 2 : top + h + 2;
    }
    if (wide >= 44 && Math.abs(x - width / 2) < 20) x = (width - 1) / 2;
    if (hall) {
      const at = ids.map(id => this.sim.activeUnits.get(id)).filter(Boolean).map(u => (u.path.at(-1) || u).x), half = wide / 2 - 2;
      const from = Math.min(...at), to = Math.max(...at);
      if (to - from <= 2 * half) x = Math.max(to - half, Math.min(from + half, x));
    }
    if (wide < width) x = Math.max(wide / 2, Math.min(width - wide / 2, x + 0.5)) - 0.5;
    let up = Math.floor(y + 0.5 - high / 2);   // whole tiles at the upper edge, so it cuts no sign
    if (up > GREAT.y && up <= GREAT.y + 3) up = GREAT.y;   // nor the barrels on the wall of the Great Hall
    return { x, y: up + high / 2 - 0.5 };
  }

  _waiting() {
    const tOf = u => (u.ask && u.ask.t) || u.since || 0;
    return [...this.sim.activeUnits.values()].filter(u => u.status === "waiting").sort((a, b) => tOf(a) - tOf(b) || (a.id < b.id ? -1 : 1));
  }

  _pickNext() {
    const waits = this._waiting(), byProj = new Map(), ord = p => { const i = this.world.projectOrder.indexOf(p); return i < 0 ? 9999 : i; };
    for (const u of this.sim.activeUnits.values()) if (u.status !== "waiting" && this.sim.needsHall(u)) (byProj.get(u.project) || byProj.set(u.project, []).get(u.project)).push(u);
    const halls = [...byProj].map(([project, us]) => ({ kind: "hall", key: `h:${project}`, project, ids: us.map(u => u.id), x: mean(us, "x"), y: mean(us, "y") }))
      .sort((a, b) => (this._visited.get(a.key) || 0) - (this._visited.get(b.key) || 0) || ord(a.project) - ord(b.project));
    if (waits.length && (!this.stop || this.stop.kind !== "wait" || !halls.length)) {
      const u = [...waits].sort((a, b) => (this._visited.get(`w:${a.id}`) || 0) - (this._visited.get(`w:${b.id}`) || 0))[0];
      return { kind: "wait", key: `w:${u.id}`, project: u.project, x: u.x, y: u.y, ids: [u.id] };
    }
    if (halls.length) return halls[0];
    // Nobody works or waits: it rests in the Great Hall, at the works while they show something, and at the gate.
    const g = this.world.greatSpots, gate = this.world.gateSpot || { x: 41, y: 12 }, b = this.world.brook, works = this.sim.health && this.world.worksSpot;
    const rests = [{ key: "r:great", x: g.length ? mean(g, "x") : 41.5, y: g.length ? mean(g, "y") : 19 }, ...(works ? [{ key: "r:works", ...works }] : []),
      { key: "r:gate", x: gate.x, y: (gate.y + (b.length ? mean(b, "y") : 4)) / 2 }];
    return { kind: "rest", ids: [], ...rests[this._rest++ % rests.length] };
  }

  _aim(stop) {
    if (!stop) return null;
    if (stop.kind === "rest") return [...this.sim.activeUnits.values()].some(u => this.sim.needsHall(u)) ? null : { x: stop.x, y: stop.y, ids: [] };
    const us = stop.kind === "wait"
      ? [this.sim.activeUnits.get(stop.ids[0])].filter(u => u && u.status === "waiting")
      : [...this.sim.activeUnits.values()].filter(u => u.project === stop.project && u.status !== "waiting" && this.sim.needsHall(u));
    return us.length ? { project: stop.project, x: mean(us, "x"), y: mean(us, "y"), ids: us.map(u => u.id) } : null;
  }

  _advance() {
    const next = this._pickNext(), r = this.renderer, to = this._frame(next);
    this._visited.set(next.key, ++this._seq); this.stop = next; this.hold = 0;
    const vcx = (r.camX + r.viewW / 2) / r.tile - 0.5, vcy = (r.camY + r.viewH / 2) / r.tile - 0.5;
    if (r.reducedMotion) { this.glide = null; Object.assign(this, to); return; }
    if (Math.abs(to.x - vcx) <= r.viewW / r.tile / 4 && Math.abs(to.y - vcy) <= r.viewH / r.tile / 4) { this.glide = null; return; }
    this.x = vcx; this.y = vcy;   // start from the visible centre so edge clamping causes no dead time
    this.glide = { fx: vcx, fy: vcy, tx: to.x, ty: to.y, u: 0, to: next };
  }

  _renderLine() {
    if (!this.lineEl) return;
    let text = "", color = "gray", faded = false;
    const waits = this._waiting();
    const past = this.sim.mode === "replay" && this.sim.replay;
    if (this.hint > 0) text = this.hintText || HINT;
    else if (!this.sim.connected && !this.sim.held) {
      text = this.sim.unread ? "T3 Code's data cannot be read. Trying again." : "Connection lost. Trying again.";
      color = "red";
    } else if (this.sim.paused) text = past && past.time >= past.to ? "The replay is over. z or Escape: back." : this.pauseText || "Paused. Space: go on.";
    else if (waits.length) {
      const who = (this.stop && this.stop.kind === "wait" && waits.find(u => u.id === this.stop.ids[0])) || waits[0];
      text = this.sim.waitLine(who) + (waits.length > 1 ? ` (and ${waits.length - 1} more)` : "");
      color = "yellow";
    } else if (this._lastLog) { text = this._lastLog.text; color = this._lastLog.color || "gray"; faded = this._logAge >= FADE_S; }
    else faded = true;
    if (this.sim.environment && text) text = this.sim.environment.name + " · " + text;
    const sig = `${color}|${faded}|${text}`;
    if (sig === this._lineSig) return;
    this._lineSig = sig;
    if (text) this.lineEl.textContent = text;
    this.lineEl.className = `c-${color}${faded ? " faded" : ""}`;
  }
}
