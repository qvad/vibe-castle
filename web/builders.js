// Hall builders: mason dwarves that scaffold, hammer and visibly reforge a hall from its old layout into the new one.
import { G, PAL } from "./palette.js";

const FULL_MS = 5200, UPGRADE_MS = 3400;
const FULL_START = 650, FULL_BEAT = 1000;     // 3 construction waves: 650 -> 1650 -> 2650 -> 3650 ms (synced with sign hammer)
const UPG_START = 650, UPG_SWEEP = 1850;      // 650 -> 2500 ms sweep for library/forge upgrades
const clamp = v => Math.max(0, Math.min(1, v));
const ease = t => t * t * (3 - 2 * t);
const lerp = (a, b, t) => a + (b - a) * t;

/** Fraction [0..1] of a hall's construction sweep that has revealed the new layout at elapsed ms. */
function sweepFrac(job, ms) {
  if (job.kind === "full") {
    if (ms <= FULL_START) return 0;
    const beat = (ms - FULL_START) / FULL_BEAT;
    if (beat >= 3) return 1;
    const hit = Math.floor(beat), f = beat - hit;
    return (hit + 1 - (1 - f) ** 2.2) / 3;
  }
  if (ms <= UPG_START) return 0;
  return ease(clamp((ms - UPG_START) / UPG_SWEEP));
}

/** Tracks hall-slot identities across world rebuilds and spawns builder crews with an old-room pixel snapshot. */
export class Builders {
  constructor() {
    this.slots = new Map();   // slotIdx -> { id, seed, planSig }
    this.active = new Map();  // hallId -> job
    this.version = -1;
    this.ready = false;
  }

  /**
   * Inspect world halls after a build; call BEFORE TileDrawer.refresh() so `snapshot(box)` can capture the old room pixels.
   * Skips initial cold load so the first frame opens settled.
   */
  sync(world, sim, nowMs, reducedMotion, snapshot = null) {
    if (this.version === world.version) return;
    this.version = world.version;
    const openSlots = new Set();
    for (const hall of world.halls.values()) {
      const slot = world.idx(hall.bounds.x, hall.bounds.y);
      openSlots.add(slot);
      const prev = this.slots.get(slot);
      const cur = { id: hall.id, seed: hall.seed, planSig: hall.planSig };
      this.slots.set(slot, cur);
      if (!this.ready || reducedMotion || sim.mode === "replay") continue;
      if (!prev || prev.id !== cur.id || prev.seed !== cur.seed) {
        const oldImg = typeof snapshot === "function" ? snapshot(hall.bounds) : null;
        this.spawn(hall, "full", nowMs, sim, oldImg);
      } else if (prev.planSig !== cur.planSig) {
        const oldImg = typeof snapshot === "function" ? snapshot(hall.bounds) : null;
        this.spawn(hall, "upgrade", nowMs, sim, oldImg);
      }
    }
    for (const slot of this.slots.keys()) if (!openSlots.has(slot)) this.slots.delete(slot);
    if (world.halls.size > 0) this.ready = true;
  }

  spawn(hall, kind, nowMs, sim, oldImg = null) {
    const b = hall.bounds, door = hall.doorPos, left = hall.side === "left";
    const entry = { x: door.x + (left ? 0.5 : -0.5), y: door.y };
    const mid = box => ({ x: box.x + Math.floor((box.w || 3) / 2), y: box.y + 2.3 });
    const targets = kind === "full"
      ? [
          { x: hall.forgeBox.x + 1, y: b.y + 3.1, role: "forge" },
          { x: hall.libBox.x + Math.floor(hall.libBox.w / 2), y: b.y + 3.1, role: "library" },
          { x: hall.deskBox.x + 1, y: b.y + 3.7, role: "desk" },
          { x: hall.stock.x + 1, y: b.y + 8.1, role: "lower" },
        ]
      : [
          mid(hall.forgeBox),
          mid(hall.libBox),
        ];
    const workers = targets.map((t, i) => ({
      sx: entry.x, sy: entry.y, tx: t.x, ty: t.y, role: t.role,
      delay: i * 95, phase: i * 2.5,
      hat: i % 2 ? PAL.yellow : PAL.orange,
    }));
    const dur = kind === "full" ? FULL_MS : UPGRADE_MS;
    this.active.set(hall.id, { hallId: hall.id, kind, since: nowMs, dur, workers, bounds: { ...b }, side: hall.side, oldImg, cueAt: 0 });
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

  /** Clean up completed builds and return active list. */
  list(world, nowMs, sim) {
    const out = [];
    for (const [id, job] of this.active) {
      if (nowMs - job.since >= job.dur || !world.halls.has(id)) {
        this.active.delete(id);
        continue;
      }
      const ms = nowMs - job.since;
      if (sim?.onCue && ms > 550 && ms < job.dur - 700 && nowMs - job.cueAt >= 680) {
        job.cueAt = nowMs;
        const w = job.workers[Math.floor(ms / 680) % job.workers.length];
        sim.onCue("build", { id: `builder:${id}`, x: w.tx, y: w.ty, parent: null }, 0.55);
      }
      out.push(job);
    }
    return out;
  }
}

/** Crisp 16x16 mason builder dwarf with bright golden hardhat, leather apron and swinging iron hammer. */
function drawMason(ctx, px, py, u, facing, swing, walkStep, hat) {
  ctx.save();
  ctx.translate(px, py);
  if (facing < 0) {
    ctx.translate(16 * u, 0);
    ctx.scale(-1, 1);
  }
  const r = (x, y, w, h, col) => { ctx.fillStyle = col; ctx.fillRect(Math.round(x * u), Math.round(y * u), Math.max(1, Math.round(w * u)), Math.max(1, Math.round(h * u))); };
  const bob = walkStep ? -1 : 0;
  // Shadow
  r(1, 14, 14, 2, "#09070daa");
  // Boots
  r(4, 12 + (walkStep ? 0 : 1), 3, 3, "#261728");
  r(9, 12 + (walkStep ? 1 : 0), 3, 3, "#261728");
  // Apron & tunic
  r(3, 7 + bob, 10, 6, "#140c1c");
  r(4, 8 + bob, 8, 5, "#854c30");
  r(5, 8 + bob, 6, 4, "#d27d2c");
  r(5, 10 + bob, 6, 1, "#4e4a4e"); // toolbelt
  r(7, 10 + bob, 2, 1, PAL.yellow); // brass buckle
  // Face & beard
  r(4, 4 + bob, 8, 4, "#d2aa99");
  r(5, 6 + bob, 6, 3, "#854c30");
  r(6, 5 + bob, 1, 1, "#140c1c");
  r(9, 5 + bob, 1, 1, "#140c1c");
  // High-contrast mason hardhat
  r(2, 0 + bob, 12, 5, "#140c1c");
  r(3, 1 + bob, 10, 3, hat);
  r(2, 4 + bob, 12, 1, "#fff3b5");
  r(5, 1 + bob, 4, 1, "#fff6c8");
  // Swinging iron hammer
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

/** High-contrast cross-braced timber scaffolding trestle & plank deck visible even at 16px tile size. */
function drawScaffolding(ctx, x, y, w, u, alpha) {
  ctx.save();
  ctx.globalAlpha = alpha;
  const r = (dx, dy, rw, rh, col) => { ctx.fillStyle = col; ctx.fillRect(Math.round(x + dx * u), Math.round(y + dy * u), Math.max(1, Math.round(rw * u)), Math.max(1, Math.round(rh * u))); };
  const pw = Math.round(w * 16);
  // Top plank deck
  r(0, 2, pw, 5, "#140c1c");
  r(1, 3, pw - 2, 3, "#d27d2c");
  r(1, 3, pw - 2, 1, "#fff3b5");
  // Mid crossbar
  r(4, 9, pw - 8, 2, "#140c1c");
  r(5, 9, pw - 10, 1, "#a15732");
  // Trestle legs at both ends
  for (const lx of [3, pw - 6]) {
    r(lx, 7, 3, 9, "#140c1c");
    r(lx + 1, 7, 1, 8, "#d27d2c");
  }
  ctx.restore();
}

/** Paint the old room snapshot over the un-built side of any hall currently under construction (before dwarves/signs). */
export function drawBuildersMask(ctx, r, builders, nowMs) {
  const { world, sim, tile: t, camX, camY, viewW, viewH, reducedMotion } = r;
  if (reducedMotion) return;
  const jobs = builders.list(world, nowMs, sim);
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
    if (frac <= 0) {
      // Keep the entire old room intact while builders rush in and raise scaffolding!
      ctx.drawImage(job.oldImg, 0, 0, iw, ih, bx, by, bw, bh);
    } else if (job.side === "left") {
      // Right (door) -> left reveal: un-built portion is on the left [0 .. 1-frac]
      const keep = 1 - frac;
      const sw = Math.round(iw * keep), dw = Math.round(bw * keep);
      if (sw > 0 && dw > 0) ctx.drawImage(job.oldImg, 0, 0, sw, ih, bx, by, dw, bh);
    } else {
      // Left (door) -> right reveal: un-built portion is on the right [frac .. 1]
      const sx = Math.round(iw * frac), dx = Math.round(bw * frac);
      const sw = iw - sx, dw = bw - dx;
      if (sw > 0 && dw > 0) ctx.drawImage(job.oldImg, sx, 0, sw, ih, bx + dx, by, dw, bh);
    }
    ctx.restore();
  }
}

/** Paint molten construction seam, scaffolding, dust puffs and animated mason dwarves on top of the room. */
export function drawBuildersGfx(ctx, r, builders, nowMs) {
  const { world, sim, tile: t, camX, camY, viewW, viewH, reducedMotion } = r;
  if (reducedMotion) return;
  const jobs = builders.list(world, nowMs, sim);
  if (!jobs.length) return;
  const u = t / 16;

  for (const job of jobs) {
    const b = job.bounds;
    const bx = Math.round(b.x * t - camX), by = Math.round(b.y * t - camY), bw = b.w * t, bh = b.h * t;
    if (bx + bw < 0 || by + bh < 0 || bx > viewW || by > viewH) continue;
    const ms = nowMs - job.since, p = clamp(ms / job.dur);
    const frac = sweepFrac(job, ms);

    // 1. Glowing golden/molten construction seam sweeping across the hall while revealing the new layout
    if (frac > 0 && frac < 1) {
      const edge = job.side === "left"
        ? Math.round(bx + bw - frac * bw)
        : Math.round(bx + frac * bw);
      const dir = job.side === "left" ? 1 : -1;
      const beatF = job.kind === "full" ? ((ms - FULL_START) / FULL_BEAT) % 1 : ((ms - UPG_START) / 600) % 1;
      ctx.save();
      // Subtle warm glow halo on both sides of the seam
      ctx.fillStyle = "#f2944666";
      ctx.fillRect(edge - Math.round(9 * u), by + t, Math.round(18 * u), bh - 2 * t);
      ctx.fillStyle = PAL.orange;
      ctx.fillRect(edge - Math.round(3 * u), by + t, Math.round(6 * u), bh - 2 * t);
      ctx.fillStyle = "#fff6c8";
      ctx.fillRect(edge - Math.round(1.5 * u), by + t, Math.max(2, Math.round(3 * u)), bh - 2 * t);
      // Brief golden hammer-impact flash at the start of each wave
      if (job.kind === "full" && beatF < 0.16) {
        ctx.fillStyle = `rgba(255,246,200,${((1 - beatF / 0.16) * 0.24).toFixed(3)})`;
        ctx.fillRect(bx + t, by + t, bw - 2 * t, bh - 2 * t);
      }
      // Dense sparks & wood chips peeling off the reforge edge
      for (let i = 0; i < 30; i++) {
        const age = (beatF + i * 0.23) % 1;
        const sx = edge + dir * Math.round(age * (10 + (i % 14)) * u);
        const sy = by + t + ((i * 47) % Math.max(16, bh - 2 * t)) - Math.round(age * 7 * u);
        ctx.fillStyle = age < 0.35 ? "#fff6c8" : age < 0.65 ? PAL.yellow : PAL.orange;
        const sz = Math.max(2, Math.round((age < 0.5 ? 2.2 : 1.5) * u));
        ctx.fillRect(sx, sy, sz, sz);
      }
      ctx.restore();
    }

    // 2. Temporary timber scaffolding planks in active quadrants while assembling
    const scafAlpha = p < 0.12 ? p / 0.12 : p > 0.80 ? (1 - p) / 0.20 : 0.95;
    if (scafAlpha > 0.05) {
      for (const w of job.workers) {
        const sx = Math.round((w.tx - 0.9) * t - camX), sy = Math.round((w.ty + 0.15) * t - camY);
        drawScaffolding(ctx, sx, sy, 2.8, u, scafAlpha);
      }
    }

    // 3. Mason dwarves rushing in, hammering furniture into place, and marching back out
    const enterEnd = job.kind === "full" ? 0.15 : 0.19;
    const leaveStart = job.kind === "full" ? 0.82 : 0.78;
    for (const w of job.workers) {
      const wp = clamp((ms - w.delay) / (job.dur - w.delay));
      let wx = w.tx, wy = w.ty, facing = w.tx >= w.sx ? 1 : -1, swing = -0.3, walking = false, alpha = 1;
      if (wp < enterEnd) {
        const k = ease(wp / enterEnd);
        wx = lerp(w.sx, w.tx, k);
        wy = lerp(w.sy, w.ty, k);
        walking = true;
        swing = -0.45 + Math.sin(ms / 65 + w.phase) * 0.2;
      } else if (wp > leaveStart) {
        const k = ease((wp - leaveStart) / (1 - leaveStart));
        wx = lerp(w.tx, w.sx, k);
        wy = lerp(w.ty, w.sy, k);
        facing = w.sx >= w.tx ? 1 : -1;
        walking = true;
        alpha = 1 - Math.max(0, (k - 0.7) / 0.3);
      } else {
        const beat = ((ms / 130) + w.phase) % 4;
        swing = beat < 1.3 ? -1.05 + beat * 1.3 : 0.65 - (beat - 1.3) * 0.63;
        const hop = beat >= 0.85 && beat < 1.35 ? -0.14 : 0;
        wy += hop;
        // Bold sparks & dust puff burst at hammer impact
        if (beat >= 0.95 && beat < 2.2) {
          const bf = (beat - 0.95) / 1.25;
          const cx = Math.round((wx + 0.5) * t - camX), cy = Math.round((wy + 0.25) * t - camY);
          // Warm dust cloud puff
          ctx.save();
          ctx.globalAlpha = (1 - bf) * 0.55;
          ctx.fillStyle = "#f2d8a0";
          const puff = Math.max(3, Math.round((4 + bf * 7) * u));
          ctx.fillRect(cx - (puff >> 1), cy - Math.round(bf * 4 * u), puff, Math.max(2, puff >> 1));
          ctx.restore();
          // Bright flying sparks
          for (let j = -3; j <= 3; j++) {
            const dx = Math.round((j * 4.5 + (j % 2 ? 1.5 : -1.5)) * bf * u);
            const dy = Math.round((-8 * bf + 5 * bf * bf) * u);
            ctx.fillStyle = j % 2 ? "#fff6c8" : PAL.yellow;
            const sz = Math.max(2, Math.round(2 * u));
            ctx.fillRect(cx + dx, cy + dy, sz, sz);
          }
        }
      }
      ctx.save();
      ctx.globalAlpha = alpha;
      drawMason(ctx, Math.round(wx * t - camX), Math.round(wy * t - camY), u, facing, swing, walking && ((Math.floor(ms / 120) + w.phase) & 1), w.hat);
      ctx.restore();
    }
  }
}

export function drawBuildersText(ctx, drawer, r, builders, nowMs) {
  const { world, sim, tile: t, camX, camY, reducedMotion } = r;
  if (reducedMotion) return;
  const jobs = builders.list(world, nowMs, sim);
  if (!jobs.length) return;
  const drawG = (gl, col, tx, ty, a = 1) => {
    const px = Math.round(tx * t - camX), py = Math.round(ty * t - camY);
    ctx.globalAlpha = a;
    ctx.drawImage(drawer.atlas.get(col) || drawer.atlas.get("yellow"), gl * 8, 0, 8, 8, px, py, t, t);
  };
  for (const job of jobs) {
    const ms = nowMs - job.since, p = clamp(ms / job.dur);
    for (const w of job.workers) {
      const enterEnd = 0.16, leaveStart = 0.82;
      const wx = p < enterEnd ? lerp(w.sx, w.tx, p / enterEnd) : p > leaveStart ? lerp(w.tx, w.sx, (p - leaveStart) / (1 - leaveStart)) : w.tx;
      const wy = p < enterEnd ? lerp(w.sy, w.ty, p / enterEnd) : p > leaveStart ? lerp(w.ty, w.sy, (p - leaveStart) / (1 - leaveStart)) : w.ty;
      if (p >= enterEnd && p <= leaveStart) drawG(G.SHADE1, "dyellow", w.tx, w.ty + 1, 0.7);
      drawG(G.APPRENTICE, "yellow", wx, wy, 1);
      if (p >= enterEnd && p <= leaveStart && ((Math.floor(ms / 150) + w.phase) & 1)) drawG(G.T_UP, "orange", wx + 0.6, wy - 0.3, 0.95);
    }
  }
  ctx.globalAlpha = 1;
}
