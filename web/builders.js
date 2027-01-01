// Persistent Hall Builder Guild: 4 mason dwarves who wait in a room of their own, sprint through real corridors to
// scaffold and deliberately reforge changed halls, then march back to their waiting posts (never popping in or vanishing).
import { whenLost } from "./bake.js";
import { G, PAL } from "./palette.js";
import { findPath, nearestWalkable, takenSpots } from "./path.js";
import { drawFireFlame } from "./room_variety.js";

const WORK_FULL_MS = 8000, WORK_UPG_MS = 5000;
const FULL_START = 800, FULL_BEAT = 1900;     // 3 deliberate waves: 800 -> 2700 -> 4600 -> 6500 ms, then 1500 ms pack-up
const UPG_START = 700, UPG_SWEEP = 3200;      // 700 -> 3900 ms sweep for upgrades, then 1100 ms pack-up
const MAX_TRAVEL_HOLD = 3800;                 // cap how long old hall waits before waves start on distant rows

const clamp = v => Math.max(0, Math.min(1, v));
const ease = t => t * t * (3 - 2 * t);
const MASON_ATLAS = new Map();   // tileSize -> canvas (10 poses x 4 rows: [hat0-R, hat0-L, hat1-R, hat1-L])
whenLost(() => MASON_ATLAS.clear());
const POSES = 10, MARGIN = 7;     // 0-1 rests with a mug, 2-3 runs, 4-7 hammers, 8-9 tries something at the bench. A swung hammer reaches so many of 16 dots out of its tile.

/** Fraction [0..1] of a hall's construction sweep that has revealed the new layout at elapsed ms. */
function sweepFrac(job, ms) {
  const workMs = ms - (job.travel || 0);
  if (job.kind === "full") {
    if (workMs <= FULL_START) return 0;
    const beat = (workMs - FULL_START) / FULL_BEAT;
    if (beat >= 3) return 1;
    const hit = Math.floor(beat), f = beat - hit;
    return (hit + 1 - (1 - f) ** 2.2) / 3;
  }
  if (workMs <= UPG_START) return 0;
  return ease(clamp((workMs - UPG_START) / UPG_SWEEP));
}

/** Paint a single mason pose onto an offscreen atlas cell (baked once per tile size, drawn with 1 drawImage). */
function paintMasonCell(ctx, ox, oy, t, facing, pose, hat) {
  const u = t / 16;
  const walkStep = pose === 2 ? 1 : 0;
  const bob = pose === 1 || pose === 2 || pose === 5 ? -1 : 0;
  const swing = [0, 0, -0.45, -0.25, -1.05, -0.15, 0.72, 0.12, 0.35, 1.0][pose];
  ctx.save();
  ctx.translate(ox, oy);
  if (facing < 0) {
    ctx.translate(t, 0);
    ctx.scale(-1, 1);
  }
  const r = (x, y, w, h, col) => {
    ctx.fillStyle = col;
    ctx.fillRect(Math.round(x * u), Math.round(y * u), Math.max(1, Math.round(w * u)), Math.max(1, Math.round(h * u)));
  };
  // Ground shadow
  r(1, 14, 14, 2, "#09070daa");
  // Boots
  r(4, 12 + (walkStep ? 0 : 1), 3, 3, "#261728");
  r(9, 12 + (walkStep ? 1 : 0), 3, 3, "#261728");
  // Leather carpenter apron & tunic
  r(3, 7 + bob, 10, 6, "#140c1c");
  r(4, 8 + bob, 8, 5, "#854c30");
  r(5, 8 + bob, 6, 4, "#d27d2c");
  r(5, 10 + bob, 6, 1, "#4e4a4e");
  r(7, 10 + bob, 2, 1, PAL.yellow);
  // Face & beard
  r(4, 4 + bob, 8, 4, "#d2aa99");
  r(5, 6 + bob, 6, 3, "#854c30");
  r(6, 5 + bob, 1, 1, "#140c1c");
  r(9, 5 + bob, 1, 1, "#140c1c");
  // Bright mason hardhat
  r(2, 0 + bob, 12, 5, "#140c1c");
  r(3, 1 + bob, 10, 3, hat);
  r(2, 4 + bob, 12, 1, "#fff3b5");
  r(5, 1 + bob, 4, 1, "#fff6c8");
  if (pose < 2) {   // a mug with foam, and the hand that holds it
    const up = pose ? -2 : 0;
    r(10, 7 + up, 6, 6, "#140c1c");
    r(11, 8 + up, 3, 4, PAL.yellow);
    r(11, 8 + up, 3, 1, PAL.white);
    r(14, 9 + up, 1, 2, "#8595a1");
    r(9, 9 + up, 2, 2, "#d2aa99");
    ctx.restore();
    return;
  }
  // Iron smithing hammer
  ctx.save();
  ctx.translate(Math.round(12 * u), Math.round((8 + bob) * u));
  ctx.rotate(swing);
  r(-1, -8, 2, 10, "#d27d2c");
  r(-4, -10, 8, 4, "#140c1c");
  r(-3, -9, 6, 2, "#8595a1");
  r(-3, -9, 6, 1, PAL.white);
  ctx.restore();
  ctx.restore();
}

function masonAtlasFor(t) {
  const sz = Math.max(16, Math.round(t));
  let atlas = MASON_ATLAS.get(sz);
  if (atlas) return atlas;
  if (MASON_ATLAS.size > 6) MASON_ATLAS.clear();
  atlas = document.createElement("canvas");
  const pad = Math.round(MARGIN * sz / 16), cell = sz + 2 * pad;
  atlas.width = cell * POSES;
  atlas.height = cell * 4;
  const ctx = atlas.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  const hats = [PAL.yellow, PAL.orange];
  for (let row = 0; row < 4; row++) {
    const hat = hats[row >> 1], facing = (row & 1) === 0 ? 1 : -1;
    for (let pose = 0; pose < POSES; pose++) {
      paintMasonCell(ctx, pose * cell + pad, row * cell + pad, sz, facing, pose, hat);
    }
  }
  MASON_ATLAS.set(sz, atlas);
  return atlas;
}

/** Draw one mason using the pre-baked sprite atlas (1 drawImage call). */
export function drawMasonSprite(ctx, m, r, nowMs) {
  const { tile: t, camX, camY, viewW, viewH } = r;
  const px = Math.round(m.x * t - camX), py = Math.round(m.y * t - camY);
  const reach = Math.ceil(MARGIN * t / 16);
  if (px + t + reach < 0 || py + t + reach < 0 || px - reach > viewW || py - reach > viewH) return;
  let pose = 0;
  if (m.path.length > 0) {
    pose = 2 + ((Math.floor(nowMs / 130) + m.id) & 1);
  } else if (m.state === "work") {
    const beat = ((nowMs / 145) + m.phase) % 4;
    pose = 4 + (beat < 1.1 ? 0 : beat < 1.9 ? 1 : beat < 2.8 ? 2 : 3);
  } else {
    // Subtle relaxed idle breathing / glancing while they wait
    pose = ((Math.floor((nowMs + m.id * 900) / 1400)) & 1);
    if (m.home?.bench) pose = Math.floor(nowMs / 240) % 16 < 6 ? 8 + (Math.floor(nowMs / 240) & 1) : 8;   // three taps, then a look at it
  }
  const atlas = masonAtlasFor(t);
  const cell = atlas.height >> 2, sz = Math.max(16, Math.round(t)), pad = (cell - sz) / 2 * t / sz;
  const row = (m.hatIdx ? 2 : 0) + (m.facing < 0 ? 1 : 0);
  ctx.drawImage(atlas, pose * cell, row * cell, cell, cell, px - pad, py - pad, t + 2 * pad, t + 2 * pad);
}

/** Pick a free waiting tile in the builders' room, or elsewhere if agents stand on all of them. */
function pickStandbySpot(world, sim, masons, mason, skipSpot = null) {
  const unitTaken = sim?.activeUnits ? takenSpots(sim.activeUnits) : new Set();
  const masonTaken = new Set();
  for (const other of masons) {
    if (other.id === mason.id) continue;
    const dest = other.home || other;
    masonTaken.add((Math.round(dest.y) << 10) | Math.round(dest.x));
  }
  const isFree = p => {
    if (!world.isWalkable(p.x, p.y)) return false;
    if (skipSpot && p.x === skipSpot.x && p.y === skipSpot.y) return false;
    const k = (p.y << 10) | p.x;
    if (masonTaken.has(k) || unitTaken.has(k)) return false;
    if (sim?.activeUnits) {
      for (const u of sim.activeUnits.values()) {
        if (Math.hypot(u.x - p.x, u.y - p.y) < 0.95) return false;
      }
    }
    return true;
  };
  for (const list of [world.lodgeSpots, world.greatSpots, world.dormSpots]) {
    for (let i = 0; i < list.length; i++) {
      const p = list[(i + mason.id) % list.length];
      if (isFree(p)) return { x: p.x, y: p.y, face: p.face || (mason.id % 2 ? -1 : 1), bench: p.bench };
    }
  }
  return world.lodgeSpots[mason.id % world.lodgeSpots.length] || { x: 41, y: 17, face: 1 };
}

/** Set a real walkable BFS path for a mason from its current tile to (gx, gy). */
function routeMason(world, m, gx, gy, nowMs, speedMin, speedMax, targetSec) {
  const start = nearestWalkable(world, m.x, m.y);
  const goal = nearestWalkable(world, gx, gy);
  const path = findPath(world, start.x, start.y, goal.x, goal.y);
  m.startX = m.x;
  m.startY = m.y;
  if (path.length === 0) {
    m.x = goal.x;
    m.y = goal.y;
    m.path = [];
    m.pathT0 = nowMs;
    m.speed = speedMin;
    return 0;
  }
  m.path = path;
  m.pathT0 = nowMs;
  m.speed = Math.max(speedMin, Math.min(speedMax, path.length / targetSec));
  return Math.round((path.length / m.speed) * 1000);
}

/** Pure-time path integration so hidden tabs or frame hiccups never glitch mason positions. */
function advanceMason(m, nowMs) {
  if (!m.path.length) return;
  const dist = Math.max(0, (nowMs - m.pathT0) / 1000) * m.speed;
  const steps = m.path.length;
  if (dist >= steps) {
    const last = m.path[steps - 1];
    m.x = last.x;
    m.y = last.y;
    m.path = [];
    if (m.state === "outbound") {
      m.state = "work";
      if (m.workFace) m.facing = m.workFace;
    } else if (m.state === "return") {
      m.state = "idle";
      if (m.home?.face) m.facing = m.home.face;
    }
    return;
  }
  const idx = Math.floor(dist);
  const frac = dist - idx;
  const prev = idx === 0 ? { x: m.startX, y: m.startY } : m.path[idx - 1];
  const next = m.path[idx];
  const dx = next.x - prev.x;
  if (Math.abs(dx) > 0.02) m.facing = dx > 0 ? 1 : -1;
  m.x = prev.x + dx * frac;
  m.y = prev.y + (next.y - prev.y) * frac;
}

/** Tracks hall-slot identities across world rebuilds and manages the persistent 4-mason builder guild. */
export class Builders {
  constructor() {
    this.slots = new Map();   // slotIdx -> { id, seed, planSig }
    this.active = new Map();  // hallId -> job
    this.masons = [];         // 4 persistent mason dwarves
    this.version = -1;
    this.ready = false;
    this._lastIdleCheck = 0;
  }

  _ensureMasons(world, sim, nowMs) {
    if (this.masons.length || !world.lodgeSpots?.length) return;   // not before the map is built
    for (let i = 0; i < 4; i++) {
      const m = {
        id: i,
        hatIdx: i & 1,
        state: "idle",
        x: 41, y: 17,
        startX: 41, startY: 17,
        facing: i % 2 ? -1 : 1,
        workFace: 1,
        path: [], pathT0: nowMs, speed: 8,
        home: null, jobId: null, stationIdx: 0,
        phase: i * 1.35,
        nextStroll: nowMs + 12000 + i * 4500,
      };
      const spot = pickStandbySpot(world, sim, this.masons, m);
      m.home = spot;
      m.x = m.startX = spot.x;
      m.y = m.startY = spot.y;
      m.facing = spot.face || m.facing;
      this.masons.push(m);
    }
  }

  _sendHome(world, sim, m, nowMs) {
    advanceMason(m, nowMs);
    const spot = pickStandbySpot(world, sim, this.masons, m);
    m.home = spot;
    m.jobId = null;
    m.state = "return";
    const eta = routeMason(world, m, spot.x, spot.y, nowMs, 7, 10, 2.8);
    if (eta === 0) {
      m.state = "idle";
      m.facing = spot.face || m.facing;
    }
    m.nextStroll = nowMs + eta + 14000 + m.id * 3500;
  }

  /**
   * Inspect world halls after a build; call BEFORE TileDrawer.refresh() so `snapshot(box)` can capture the old room pixels.
   * Skips initial cold load so the first frame opens settled with builders already waiting in their room.
   */
  sync(world, sim, nowMs, reducedMotion, snapshot = null) {
    this._ensureMasons(world, sim, nowMs);
    if (this.version === world.version) return;
    this.version = world.version;

    // Re-validate any currently walking masons against the updated walkable grid
    for (const m of this.masons) {
      advanceMason(m, nowMs);
      if (m.path.length && m.path.some(p => !world.isWalkable(p.x, p.y))) {
        const goal = m.path[m.path.length - 1];
        routeMason(world, m, goal.x, goal.y, nowMs, 7.5, 11, 2.4);
      }
    }

    const openSlots = new Set();
    for (const hall of world.halls.values()) {
      const slot = `${hall.bounds.x},${hall.rowIdx ?? hall.bounds.y}`;
      openSlots.add(slot);
      const prev = this.slots.get(slot);
      const cur = { id: hall.id, seed: hall.seed, planSig: hall.planSig, y: hall.bounds.y };
      this.slots.set(slot, cur);
      const existing = this.active.get(hall.id);
      if (prev && prev.id === cur.id && prev.y !== cur.y && existing) {
        const dy = cur.y - prev.y;
        existing.bounds.y += dy;
        for (const w of existing.workers) { w.sy += dy; w.ty += dy; }
        for (const m of this.masons) {
          if (m.jobId !== hall.id) continue;
          m.y += dy; m.startY += dy;
          const st = existing.workers[m.stationIdx];
          if (st && m.path.length) routeMason(world, m, st.tx, st.ty, nowMs, 8.5, 12, 2.3);
        }
      }
      if (!this.ready || reducedMotion || sim?.mode === "replay") continue;
      if (!prev || prev.id !== cur.id || prev.seed !== cur.seed) {
        // Preserve existing oldImg if hall changed again while builders are still sprinting in
        const keepOld = existing && (nowMs - existing.since) < (existing.travel || 0) ? existing.oldImg : null;
        const oldImg = keepOld || (typeof snapshot === "function" ? snapshot(hall) : null);
        this.spawn(hall, "full", nowMs, sim, oldImg, world);
      } else if (prev.planSig !== cur.planSig) {
        const keepOld = existing && (nowMs - existing.since) < (existing.travel || 0) ? existing.oldImg : null;
        const oldImg = keepOld || (typeof snapshot === "function" ? snapshot(hall) : null);
        this.spawn(hall, "upgrade", nowMs, sim, oldImg, world);
      }
    }
    for (const slot of this.slots.keys()) if (!openSlots.has(slot)) this.slots.delete(slot);
    if (world.halls.size > 0) this.ready = true;
  }

  spawn(hall, kind, nowMs, sim, oldImg = null, world = null) {
    const b = hall.bounds, door = hall.doorPos, left = hall.side === "left";
    const entry = { x: door.x + (left ? -1 : 1), y: door.y };
    const snapInHall = (tx, ty) => {
      if (!world) return { x: tx, y: ty };
      const rx = Math.max(b.x + 1, Math.min(b.x + b.w - 2, Math.round(tx)));
      const ry = Math.max(b.y + 1, Math.min(b.y + b.h - 2, Math.round(ty)));
      if (world.isWalkable(rx, ry)) return { x: rx, y: ry };
      return nearestWalkable(world, rx, ry);
    };
    const rawTargets = kind === "full"
      ? [
          { ...snapInHall(hall.forgeBox.x + 1, b.y + 3), role: "forge" },
          { ...snapInHall(hall.libBox.x + Math.floor(hall.libBox.w / 2), b.y + 3), role: "library" },
          { ...snapInHall(hall.deskBox.x + 1, b.y + 4), role: "desk" },
          { ...snapInHall(hall.stock.x + 1, b.y + 8), role: "lower" },
        ]
      : [
          { ...snapInHall(hall.forgeBox.x + 1, b.y + 3), role: "forge" },
          { ...snapInHall(hall.libBox.x + Math.floor(hall.libBox.w / 2), b.y + 3), role: "library" },
        ];
    const workers = rawTargets.map((t, i) => ({
      sx: entry.x, sy: entry.y, tx: t.x, ty: t.y, role: t.role,
      phase: i * 1.4, hatIdx: i & 1,
    }));

    // Assign persistent masons: prefer idle -> returning -> already assigned to this hall -> spare from another job
    let travel = 0;
    if (world && this.masons.length) {
      const rank = m => (m.jobId === hall.id ? 0 : m.state === "idle" ? 1 : m.state === "return" ? 2 : 3);
      const pool = [...this.masons].sort((a, b) => rank(a) - rank(b) || a.id - b.id);
      const need = Math.min(workers.length, pool.length);
      const etas = [];
      for (let i = 0; i < need; i++) {
        const m = pool[i], st = workers[i];
        advanceMason(m, nowMs);
        m.state = "outbound";
        m.jobId = hall.id;
        m.stationIdx = i;
        m.workFace = st.tx < b.x + b.w / 2 ? -1 : 1;
        const eta = routeMason(world, m, st.tx, st.ty, nowMs, 8.5, 12, 2.3);
        if (eta === 0) m.state = "work";
        etas.push(eta);
      }
      etas.sort((a, b) => a - b);
      // Begin construction waves as soon as the first half of the crew arrives at their stations (capped)
      const leadEta = etas.length ? etas[Math.min(etas.length - 1, Math.floor(etas.length / 2))] : 0;
      travel = Math.min(MAX_TRAVEL_HOLD, leadEta);
    }

    const workDur = kind === "full" ? WORK_FULL_MS : WORK_UPG_MS;
    const dur = travel + workDur;
    this.active.set(hall.id, {
      hallId: hall.id, kind, since: nowMs, travel, workDur, dur, workers,
      bounds: { ...b }, side: hall.side, oldImg, cueAt: 0,
    });
    if (sim?.onCue) sim.onCue("build", { id: `builder:${hall.id}`, x: door.x, y: door.y, parent: null }, kind === "full" ? 0.9 : 0.65);
  }

  /** Whether tileX in hallId has already been revealed by an active construction sweep. */
  revealed(hallId, tileX, nowMs) {
    const job = hallId && this.active.get(hallId);
    if (!job || !job.oldImg) return true;
    const ms = nowMs - job.since;
    if (ms >= job.dur) return true;
    const frac = sweepFrac(job, ms);
    if (frac >= 1) return true;
    const b = job.bounds;
    const edgeTile = job.side === "left" ? b.x + b.w - frac * b.w : b.x + frac * b.w;
    return job.side === "left" ? tileX >= edgeTile : tileX <= edgeTile;
  }

  /** Advance persistent mason positions, release finished jobs (marching builders home), and check standby avoidance. */
  update(world, nowMs, sim, reducedMotion = false) {
    this._ensureMasons(world, sim, nowMs);
    if (reducedMotion || sim?.mode === "replay") {
      if (this.active.size) {
        this.active.clear();
        for (const m of this.masons) {
          m.jobId = null; m.state = "idle"; m.path = [];
          if (m.home) { m.x = m.startX = m.home.x; m.y = m.startY = m.home.y; }
        }
      }
      return [];
    }

    const out = [];
    for (const [id, job] of this.active) {
      if (nowMs - job.since >= job.dur || !world.halls.has(id)) {
        this.active.delete(id);
        for (const m of this.masons) {
          if (m.jobId === id) this._sendHome(world, sim, m, nowMs);
        }
        continue;
      }
      const workMs = nowMs - job.since - (job.travel || 0);
      if (sim?.onCue && workMs > 550 && workMs < job.workDur - 900 && nowMs - job.cueAt >= 900) {
        job.cueAt = nowMs;
        const w = job.workers[Math.floor(workMs / 900) % job.workers.length];
        sim.onCue("build", { id: `builder:${id}`, x: w.tx, y: w.ty, parent: null }, 0.52);
      }
      out.push(job);
    }

    for (const m of this.masons) advanceMason(m, nowMs);

    // 1 Hz standby maintenance: keep idle masons off real agents' tiles & let them casually stroll their lounge
    if (nowMs - this._lastIdleCheck >= 1000) {
      this._lastIdleCheck = nowMs;
      for (const m of this.masons) {
        if (m.state !== "idle" || m.path.length) continue;
        let crowded = !world.isWalkable(Math.round(m.x), Math.round(m.y));
        if (!crowded && sim?.activeUnits) {
          for (const u of sim.activeUnits.values()) {
            if (Math.hypot(u.x - m.x, u.y - m.y) < 0.9) { crowded = true; break; }
          }
        }
        if (crowded || nowMs >= m.nextStroll) {
          const spot = pickStandbySpot(world, sim, this.masons, m, crowded ? null : m.home);
          if (spot && (spot.x !== Math.round(m.x) || spot.y !== Math.round(m.y))) {
            m.home = spot;
            m.state = "return";
            routeMason(world, m, spot.x, spot.y, nowMs, 3.2, 4.5, 1.5);
          }
          m.nextStroll = nowMs + 16000 + ((m.id * 3700 + nowMs) % 9000);
        }
      }
    }
    return out;
  }

  /** Clean up completed builds and return active list (back-compat API). */
  list(world, nowMs, sim) {
    return this.update(world, nowMs, sim, false);
  }

  /** Visible persistent masons for Y-sorted rendering in TileDrawer (hidden during replay or reducedMotion). */
  visibleMasons(world, sim, nowMs, reducedMotion) {
    if (reducedMotion || sim?.mode === "replay") return [];
    this.update(world, nowMs, sim, false);
    return this.masons;
  }
}

/** High-contrast cross-braced timber scaffolding trestle & plank deck visible even at 16px tile size. */
function drawScaffolding(ctx, x, y, w, u, alpha) {
  ctx.save();
  ctx.globalAlpha = alpha;
  const r = (dx, dy, rw, rh, col) => {
    ctx.fillStyle = col;
    ctx.fillRect(Math.round(x + dx * u), Math.round(y + dy * u), Math.max(1, Math.round(rw * u)), Math.max(1, Math.round(rh * u)));
  };
  const pw = Math.round(w * 16);
  r(0, 2, pw, 5, "#140c1c");
  r(1, 3, pw - 2, 3, "#d27d2c");
  r(1, 3, pw - 2, 1, "#fff3b5");
  r(4, 9, pw - 8, 2, "#140c1c");
  r(5, 9, pw - 10, 1, "#a15732");
  for (const lx of [3, pw - 6]) {
    r(lx, 7, 3, 9, "#140c1c");
    r(lx + 1, 7, 1, 8, "#d27d2c");
  }
  ctx.restore();
}

/** Paint the old room snapshot (with its live fires clipped to the unrevealed side) before dwarves/signs. */
export function drawBuildersMask(ctx, r, builders, nowMs) {
  const { world, sim, tile: t, camX, camY, viewW, viewH, reducedMotion } = r;
  if (reducedMotion) return;
  const jobs = builders.update(world, nowMs, sim, reducedMotion);
  if (!jobs.length) return;

  for (const job of jobs) {
    if (!job.oldImg) continue;
    const b = job.bounds;
    const bx = Math.round(b.x * t - camX), by = Math.round(b.y * t - camY), bw = b.w * t, bh = b.h * t;
    if (bx + bw < 0 || by + bh < 0 || bx > viewW || by > viewH) continue;
    const ms = nowMs - job.since;
    const frac = sweepFrac(job, ms);
    if (frac >= 1) continue;
    const iw = job.oldImg.width, ih = job.oldImg.height;
    ctx.save();
    ctx.imageSmoothingEnabled = false;
    let clipX = bx, clipW = bw;
    if (frac <= 0) {
      ctx.drawImage(job.oldImg, 0, 0, iw, ih, bx, by, bw, bh);
    } else if (job.side === "left") {
      const keep = 1 - frac;
      const sw = Math.round(iw * keep), dw = Math.round(bw * keep);
      clipW = dw;
      if (sw > 0 && dw > 0) ctx.drawImage(job.oldImg, 0, 0, sw, ih, bx, by, dw, bh);
    } else {
      const sx = Math.round(iw * frac), dx = Math.round(bw * frac);
      const sw = iw - sx, dw = bw - dx;
      clipX = bx + dx; clipW = dw;
      if (sw > 0 && dw > 0) ctx.drawImage(job.oldImg, sx, 0, sw, ih, bx + dx, by, dw, bh);
    }
    // Keep old room's pixel-art fire alive on the unrevealed portion during hold & sweep
    const oldFires = job.oldImg._fires;
    if (oldFires && oldFires.length && clipW > 0) {
      const u = t / 16;
      const phase = (b.y * 17 + b.x * 3) % 31;
      ctx.beginPath();
      ctx.rect(clipX, by, clipW, bh);
      ctx.clip();
      for (const fire of oldFires) {
        drawFireFlame(ctx, bx + fire.tx * t, by + fire.ty * t, u, fire.style, fire.isHearth, fire.fireState, nowMs, reducedMotion, fire.lit, phase);
      }
    }
    ctx.restore();
  }
}

/** Paint molten construction seam, scaffolding trestles, and hammer impact sparks (masons themselves draw Y-sorted). */
export function drawBuildersGfx(ctx, r, builders, nowMs) {
  const { world, sim, tile: t, camX, camY, viewW, viewH, reducedMotion } = r;
  if (reducedMotion) return;
  const jobs = builders.update(world, nowMs, sim, reducedMotion);
  if (!jobs.length) return;
  const u = t / 16;

  for (const job of jobs) {
    const b = job.bounds;
    const bx = Math.round(b.x * t - camX), by = Math.round(b.y * t - camY), bw = b.w * t, bh = b.h * t;
    if (bx + bw < 0 || by + bh < 0 || bx > viewW || by > viewH) continue;
    const ms = nowMs - job.since;
    const workMs = ms - (job.travel || 0);
    if (workMs <= 0) continue;
    const wp = clamp(workMs / job.workDur);
    const frac = sweepFrac(job, ms);

    // 1. Glowing golden/molten construction seam sweeping slowly across the hall
    if (frac > 0 && frac < 1) {
      const edge = job.side === "left"
        ? Math.round(bx + bw - frac * bw)
        : Math.round(bx + frac * bw);
      const dir = job.side === "left" ? 1 : -1;
      const beatF = job.kind === "full" ? ((workMs - FULL_START) / FULL_BEAT) % 1 : ((workMs - UPG_START) / 700) % 1;
      ctx.save();
      ctx.fillStyle = "#f2944660";
      ctx.fillRect(edge - Math.round(8 * u), by + t, Math.round(16 * u), bh - 2 * t);
      ctx.fillStyle = PAL.orange;
      ctx.fillRect(edge - Math.round(3 * u), by + t, Math.round(6 * u), bh - 2 * t);
      ctx.fillStyle = "#fff6c8";
      ctx.fillRect(edge - Math.round(1.5 * u), by + t, Math.max(2, Math.round(3 * u)), bh - 2 * t);
      if (job.kind === "full" && beatF < 0.14) {
        ctx.fillStyle = `rgba(255,246,200,${((1 - beatF / 0.14) * 0.20).toFixed(3)})`;
        ctx.fillRect(bx + t, by + t, bw - 2 * t, bh - 2 * t);
      }
      // 12 crisp sparks & chips peeling off the reforge edge
      for (let i = 0; i < 12; i++) {
        const age = (beatF + i * 0.31) % 1;
        const sx = edge + dir * Math.round(age * (10 + (i % 12)) * u);
        const sy = by + t + ((i * 73) % Math.max(16, bh - 2 * t)) - Math.round(age * 7 * u);
        ctx.fillStyle = age < 0.35 ? "#fff6c8" : age < 0.65 ? PAL.yellow : PAL.orange;
        const sz = Math.max(2, Math.round((age < 0.5 ? 2.2 : 1.5) * u));
        ctx.fillRect(sx, sy, sz, sz);
      }
      ctx.restore();
    }

    // 2. Temporary timber scaffolding planks in active quadrants while assembling
    const scafAlpha = wp < 0.10 ? wp / 0.10 : wp > 0.84 ? (1 - wp) / 0.16 : 0.92;
    if (scafAlpha > 0.05) {
      for (const w of job.workers) {
        const sx = Math.round((w.tx - 0.9) * t - camX), sy = Math.round((w.ty + 0.15) * t - camY);
        drawScaffolding(ctx, sx, sy, 2.8, u, scafAlpha);
      }
    }

    // 3. Hammer impact dust puffs & flying sparks for masons actively hammering in this hall
    for (const m of builders.masons) {
      if (m.jobId !== job.hallId || m.state !== "work" || m.path.length) continue;
      const beat = ((nowMs / 145) + m.phase) % 4;
      if (beat >= 1.75 && beat < 3.0) {
        const bf = (beat - 1.75) / 1.25;
        const cx = Math.round((m.x + 0.5) * t - camX), cy = Math.round((m.y + 0.25) * t - camY);
        ctx.save();
        ctx.globalAlpha = (1 - bf) * 0.52;
        ctx.fillStyle = "#f2d8a0";
        const puff = Math.max(3, Math.round((4 + bf * 6) * u));
        ctx.fillRect(cx - (puff >> 1), cy - Math.round(bf * 4 * u), puff, Math.max(2, puff >> 1));
        ctx.restore();
        const sz = Math.max(2, Math.round(2 * u));
        for (let j = -2; j <= 2; j++) {
          const dx = Math.round((j * 4.5 + (j % 2 ? 1.5 : -1.5)) * bf * u);
          const dy = Math.round((-7 * bf + 4.5 * bf * bf) * u);
          ctx.fillStyle = j % 2 ? "#fff6c8" : PAL.yellow;
          ctx.fillRect(cx + dx, cy + dy, sz, sz);
        }
      }
    }
  }
}

export function drawBuildersText(ctx, drawer, r, builders, nowMs) {
  const { world, sim, tile: t, camX, camY, reducedMotion } = r;
  if (reducedMotion || sim?.mode === "replay") return;
  const jobs = builders.update(world, nowMs, sim, reducedMotion);
  const drawG = (gl, col, tx, ty, a = 1) => {
    const px = Math.round(tx * t - camX), py = Math.round(ty * t - camY);
    ctx.globalAlpha = a;
    ctx.drawImage(drawer.atlas.get(col) || drawer.atlas.get("yellow"), gl * 8, 0, 8, 8, px, py, t, t);
  };
  for (const job of jobs) {
    const workMs = nowMs - job.since - (job.travel || 0);
    if (workMs > 0 && workMs < job.workDur * 0.85) {
      for (const w of job.workers) drawG(G.SHADE1, "dyellow", w.tx, w.ty + 1, 0.7);
    }
  }
  for (const m of builders.masons) {
    drawG(G.APPRENTICE, m.hatIdx ? "orange" : "yellow", m.x, m.y, m.state === "idle" ? 0.82 : 1);
    if (m.state === "work" && !m.path.length && ((Math.floor(nowMs / 160) + m.id) & 1)) {
      drawG(G.T_UP, "orange", m.x + 0.5, m.y - 0.3, 0.95);
    }
  }
  ctx.globalAlpha = 1;
}
