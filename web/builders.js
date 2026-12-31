// Hall builders: a rapid crew of mason dwarves that scaffolds, hammers and sets up a newly opened or reforged hall.
import { PAL } from "./palette.js";
import { G } from "./palette.js";

const FULL_MS = 2300, UPGRADE_MS = 1350;
const clamp = v => Math.max(0, Math.min(1, v));
const ease = t => t * t * (3 - 2 * t);
const lerp = (a, b, t) => a + (b - a) * t;

/** Tracks hall-slot identities across world rebuilds and spawns builder crews when a hall is newly created, reassigned, reforged or upgraded. */
export class Builders {
  constructor() {
    this.slots = new Map();   // slotIdx -> { id, seed, planSig }
    this.active = new Map();  // hallId -> job
    this.version = -1;
    this.ready = false;
  }

  /** Inspect world halls after a build; skips initial cold load so the first frame opens settled. */
  sync(world, sim, nowMs, reducedMotion) {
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
        this.spawn(hall, "full", nowMs, sim);
      } else if (prev.planSig !== cur.planSig) {
        this.spawn(hall, "upgrade", nowMs, sim);
      }
    }
    for (const slot of this.slots.keys()) if (!openSlots.has(slot)) this.slots.delete(slot);
    this.ready = true;
  }

  spawn(hall, kind, nowMs, sim) {
    const b = hall.bounds, door = hall.doorPos, left = hall.side === "left";
    const entry = { x: door.x + (left ? 0.5 : -0.5), y: door.y };
    const mid = box => ({ x: box.x + Math.floor((box.w || 3) / 2), y: box.y + 2.2 });
    const targets = kind === "full"
      ? [
          { x: hall.forgeBox.x + 1, y: b.y + 3.1, role: "forge" },
          { x: hall.libBox.x + Math.floor(hall.libBox.w / 2), y: b.y + 3.1, role: "library" },
          { x: hall.deskBox.x + 1, y: b.y + 3.6, role: "desk" },
          { x: hall.stock.x + 1, y: b.y + 8.1, role: "lower" },
        ]
      : [
          mid(hall.forgeBox),
          mid(hall.libBox),
        ];
    const workers = targets.map((t, i) => ({
      sx: entry.x, sy: entry.y, tx: t.x, ty: t.y, role: t.role,
      delay: i * 55, phase: i * 3,
      hat: i % 2 ? PAL.yellow : PAL.orange,
    }));
    const dur = kind === "full" ? FULL_MS : UPGRADE_MS;
    this.active.set(hall.id, { hallId: hall.id, kind, since: nowMs, dur, workers, bounds: { ...b }, side: hall.side, cueAt: 0 });
    if (sim?.onCue) sim.onCue("build", { id: `builder:${hall.id}`, x: door.x, y: door.y, parent: null }, kind === "full" ? 0.9 : 0.65);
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
      if (sim?.onCue && ms > 360 && ms < job.dur - 450 && nowMs - job.cueAt >= 360) {
        job.cueAt = nowMs;
        const w = job.workers[Math.floor(ms / 360) % job.workers.length];
        sim.onCue("build", { id: `builder:${id}`, x: w.tx, y: w.ty, parent: null }, 0.55);
      }
      out.push(job);
    }
    return out;
  }
}

/** Crisp 16x16 mason builder dwarf with golden hardhat, leather apron and swinging iron hammer. */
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
  r(2, 14, 12, 2, "#09070d88");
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
  // Mason hardhat
  r(3, 1 + bob, 10, 4, "#140c1c");
  r(4, 2 + bob, 8, 2, hat);
  r(3, 4 + bob, 10, 1, PAL.yellow);
  r(6, 2 + bob, 3, 1, "#fff3b5");
  // Swinging hammer
  ctx.save();
  ctx.translate(Math.round(12 * u), Math.round((9 + bob) * u));
  ctx.rotate(swing);
  r(-1, -7, 2, 9, "#854c30");
  r(-3, -9, 6, 3, "#140c1c");
  r(-2, -8, 4, 2, "#8595a1");
  r(-2, -8, 4, 1, PAL.white);
  ctx.restore();
  ctx.restore();
}

/** Timber scaffolding sawhorse and plank overlay during hall construction. */
function drawScaffolding(ctx, x, y, w, u, alpha) {
  ctx.save();
  ctx.globalAlpha = alpha;
  const r = (dx, dy, rw, rh, col) => { ctx.fillStyle = col; ctx.fillRect(Math.round(x + dx * u), Math.round(y + dy * u), Math.max(1, Math.round(rw * u)), Math.max(1, Math.round(rh * u))); };
  const pw = w * 16;
  // Plank deck
  r(0, 3, pw, 4, "#140c1c");
  r(1, 4, pw - 2, 2, "#d27d2c");
  r(1, 4, pw - 2, 1, "#f2d8a0");
  // Trestle legs at both ends
  for (const lx of [3, pw - 6]) {
    r(lx, 7, 3, 8, "#140c1c");
    r(lx + 1, 7, 1, 7, "#854c30");
  }
  ctx.restore();
}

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

    // 1. Molten reforge sweep across the room in 3 beats for full hall builds
    if (job.kind === "full" && ms >= 220 && ms < 1420) {
      const beat = (ms - 220) / 380;
      const hit = Math.min(2, Math.floor(beat)), f = beat - hit;
      const frac = (hit + 1 - (1 - f) ** 2) / 3;
      const edge = job.side === "left"
        ? Math.round(bx + bw - frac * bw)
        : Math.round(bx + frac * bw);
      const dir = job.side === "left" ? 1 : -1;
      // Faint dark blueprint veil over the un-forged portion
      ctx.save();
      ctx.fillStyle = "#120d1a88";
      if (job.side === "left") ctx.fillRect(bx + t, by + t, Math.max(0, edge - (bx + t)), bh - 2 * t);
      else ctx.fillRect(edge, by + t, Math.max(0, bx + bw - t - edge), bh - 2 * t);
      // Glowing molten seam
      ctx.fillStyle = "#f2944650";
      ctx.fillRect(edge - 5 * u, by + t, 10 * u, bh - 2 * t);
      ctx.fillStyle = PAL.orange;
      ctx.fillRect(edge - 2 * u, by + t, 4 * u, bh - 2 * t);
      ctx.fillStyle = "#fff3b5";
      ctx.fillRect(edge - u, by + t, 2 * u, bh - 2 * t);
      // Sparks peeling off the reforge edge
      for (let i = 0; i < 18; i++) {
        const age = (f + i * 0.29) % 1;
        const sx = edge + dir * Math.round(age * (6 + (i % 9)) * u);
        const sy = by + t + ((i * 53) % Math.max(16, bh - 2 * t)) - Math.round(age * 4 * u);
        ctx.fillStyle = age < 0.45 ? PAL.yellow : PAL.orange;
        ctx.fillRect(sx, sy, Math.max(2, Math.round(u * 1.5)), Math.max(2, Math.round(u * 1.5)));
      }
      ctx.restore();
    }

    // 2. Temporary timber scaffolding planks in active quadrants while assembling
    const scafAlpha = p < 0.14 ? p / 0.14 : p > 0.78 ? (1 - p) / 0.22 : 0.92;
    if (scafAlpha > 0.05) {
      for (const w of job.workers) {
        const sx = Math.round((w.tx - 0.8) * t - camX), sy = Math.round((w.ty + 0.2) * t - camY);
        drawScaffolding(ctx, sx, sy, 2.4, u, scafAlpha * 0.85);
      }
    }

    // 3. Mason dwarves rushing in, hammering furniture into place, and sprinting back out
    const enterEnd = job.kind === "full" ? 0.22 : 0.25;
    const leaveStart = job.kind === "full" ? 0.76 : 0.74;
    for (const w of job.workers) {
      const wp = clamp((ms - w.delay) / (job.dur - w.delay));
      let wx = w.tx, wy = w.ty, facing = w.tx >= w.sx ? 1 : -1, swing = -0.3, walking = false, alpha = 1;
      if (wp < enterEnd) {
        const k = ease(wp / enterEnd);
        wx = lerp(w.sx, w.tx, k);
        wy = lerp(w.sy, w.ty, k);
        walking = true;
        swing = -0.45 + Math.sin(ms / 60 + w.phase) * 0.15;
      } else if (wp > leaveStart) {
        const k = ease((wp - leaveStart) / (1 - leaveStart));
        wx = lerp(w.tx, w.sx, k);
        wy = lerp(w.ty, w.sy, k);
        facing = w.sx >= w.tx ? 1 : -1;
        walking = true;
        alpha = 1 - Math.max(0, (k - 0.65) / 0.35);
      } else {
        const beat = ((ms / 95) + w.phase) % 4;
        swing = beat < 1.3 ? -0.9 + beat * 1.15 : 0.6 - (beat - 1.3) * 0.55;
        // Sparks & sawdust burst at hammer impact
        if (beat >= 1.0 && beat < 1.9) {
          const bf = beat - 1.0;
          const cx = Math.round((wx + 0.5) * t - camX), cy = Math.round((wy + 0.35) * t - camY);
          for (let j = -2; j <= 2; j++) {
            const dx = Math.round((j * 3.5 + (j % 2 ? 1 : -1)) * bf * u);
            const dy = Math.round((-5 * bf + 3 * bf * bf) * u);
            ctx.fillStyle = j % 2 ? PAL.yellow : "#f2d8a0";
            ctx.fillRect(cx + dx, cy + dy, Math.max(2, Math.round(u * 1.5)), Math.max(2, Math.round(u * 1.5)));
          }
        }
      }
      ctx.save();
      ctx.globalAlpha = alpha;
      drawMason(ctx, Math.round(wx * t - camX), Math.round(wy * t - camY), u, facing, swing, walking && ((Math.floor(ms / 110) + w.phase) & 1), w.hat);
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
      const enterEnd = 0.24, leaveStart = 0.76;
      const wx = p < enterEnd ? lerp(w.sx, w.tx, p / enterEnd) : p > leaveStart ? lerp(w.tx, w.sx, (p - leaveStart) / (1 - leaveStart)) : w.tx;
      const wy = p < enterEnd ? lerp(w.sy, w.ty, p / enterEnd) : p > leaveStart ? lerp(w.ty, w.sy, (p - leaveStart) / (1 - leaveStart)) : w.ty;
      if (p >= enterEnd && p <= leaveStart) drawG(G.SHADE1, "dyellow", w.tx, w.ty + 1, 0.7);
      drawG(G.APPRENTICE, "yellow", wx, wy, 1);
      if (p >= enterEnd && p <= leaveStart && ((Math.floor(ms / 140) + w.phase) & 1)) drawG(G.T_UP, "orange", wx + 0.6, wy - 0.3, 0.95);
    }
  }
  ctx.globalAlpha = 1;
}
