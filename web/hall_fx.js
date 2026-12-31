// Pictorial storytelling layers for halls, swarms, handoffs, cache warmth, plan candles and burn-rate kegs.
import { ELEMENTS } from "./fengshui.js";
import { G, PAL, PROVIDER_COLOR } from "./palette.js";
import { HALL } from "./plans.js";
import { shineOf } from "./light.js";

const SWARM_COLORS = [PAL.cyan, PAL.magenta, PAL.yellow, PAL.green, PAL.orange, PAL.blue];

/** Deterministic 7x7 mirrored crest stitch used on hall carpets and doorway shields. */
export function stitchCrest(ctx, seed, cx, top, color, u = 1) {
  ctx.fillStyle = color;
  for (let row = 0; row < 7; row++) {
    const bits = (seed >>> (row * 4)) & 15;
    for (let dx = -3; dx <= 3; dx++) {
      if ((bits || 1) & (1 << Math.abs(dx))) {
        ctx.fillRect(Math.round(cx + dx * u), Math.round(top + row * u), Math.max(1, Math.round(u)), Math.max(1, Math.round(u)));
      }
    }
  }
}

/** Bake each hall's woven carpet crests and miniature doorway heraldic shield into the static map canvas. */
export function paintHallHeraldry(ctx, world, t) {
  const u = t / 16;
  for (const hall of world.halls.values()) {
    if (!hall.plan) continue;
    const { bounds: b, side, plan } = hall, left = side === "left";
    const laneY = (b.y + HALL.lane) * t;
    const col = c => (left ? 22 + c : 61 - c);
    // Woven runner medallions (3 along the carpet)
    for (const c of [2, 8, 14]) {
      const cx = col(c) * t + 7.5 * u, cy = laneY + 4 * u;
      ctx.fillStyle = "#251724";
      ctx.fillRect(Math.round(cx - 4 * u), Math.round(cy - u), Math.round(9 * u), Math.round(9 * u));
      stitchCrest(ctx, plan.seed, cx, cy, "#ffdb88", u);
    }
    // Small heraldic shield mounted beside the hall door on the corridor wall
    const sx = (left ? b.x + b.w - 1 : b.x) * t + 3 * u;
    const sy = (b.y + HALL.lane - 1) * t + 2 * u;
    const ink = PAL[ELEMENTS[plan.element]?.ink || "white"];
    const fill = (dx, dy, rw, rh, col) => { ctx.fillStyle = col; ctx.fillRect(Math.round(sx + dx * u), Math.round(sy + dy * u), Math.max(1, Math.round(rw * u)), Math.max(1, Math.round(rh * u))); };
    fill(0, 0, 10, 11, "#140c1c");
    fill(1, 1, 8, 9, "#f3bd67");
    fill(2, 2, 6, 7, ink);
    fill(3, 10, 4, 2, "#140c1c");
    fill(4, 10, 2, 1, "#f3bd67");
    // Tiny 3px inner crest pip
    fill(4, 4, 2, 3, "#241827");
  }
}

/** Guild sash color shared between a master dwarf and its subagents. */
export function swarmColor(unit, units) {
  if (unit.parent) return SWARM_COLORS[Math.abs(hashSimple(unit.parent)) % SWARM_COLORS.length];
  for (const other of units) if (other.parent === unit.id) return SWARM_COLORS[Math.abs(hashSimple(unit.id)) % SWARM_COLORS.length];
  return null;
}

function hashSimple(s) {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = ((h << 5) - h + s.charCodeAt(i)) | 0;
  return h;
}

/** Per-hall live telemetry cues: PR heraldry & CI beacon, prompt-cache warmth aura, plan milestone candles, garden fireflies. */
export function drawHallSignals(ctx, r, crowd, nowMs) {
  const { world, sim, tile: t, camX, camY, viewW, viewH, reducedMotion } = r;
  const u = t / 16, tick = reducedMotion ? 0 : Math.floor(nowMs / 160);
  const inSight = (x, y, w = 2, h = 2) => (x + w) * t > camX && (y + h) * t > camY && x * t < camX + viewW && y * t < camY + viewH;

  // Aggregate active hall telemetry once per frame (O(units), tiny)
  const hallCache = new Map(), hallPlan = new Map(), hallSleep = new Map(), hallPr = new Map();
  for (const unit of sim.activeUnits.values()) {
    const pid = unit.project;
    if (!world.halls.has(pid)) continue;
    const active = unit.status === "working" || unit.status === "waiting";
    if (unit.pr && (active || !hallPr.has(pid))) hallPr.set(pid, unit.pr);
    if (active && unit.cache) {
      const cur = hallCache.get(pid);
      if (!cur || (unit.cache[1] || 0) > (cur[1] || 0)) hallCache.set(pid, unit.cache);
    }
    if (active && unit.plan && unit.plan[2] > 0) {
      const cur = hallPlan.get(pid);
      if (!cur || unit.plan[2] > cur[2]) hallPlan.set(pid, unit.plan);
    }
    if (unit.status === "done" || (sim.jobOf(unit)?.k === "sleep")) {
      hallSleep.set(pid, (hallSleep.get(pid) || 0) + 1);
    }
  }

  for (const hall of world.halls.values()) {
    const { id, bounds: b, side } = hall, left = side === "left";
    if (!inSight(b.x, b.y, b.w, b.h)) continue;
    const lit = crowd.halls.has(id);

    // 1. PR Heraldry Banner & CI Crystal mounted on the corridor-side inner pillar beside the door
    const pr = hallPr.get(id) || hall.pr;
    if (pr && (pr.state === "open" || pr.state === "merged")) {
      const px = Math.round((left ? b.x + b.w - 1 : b.x) * t - camX) + Math.round(2 * u);
      const py = Math.round((b.y + HALL.lane + 1) * t - camY) + Math.round(1 * u);
      drawPrBeacon(ctx, px, py, u, pr, nowMs, reducedMotion);
      // Dark forge smoke wisps when CI fails or PR has merge conflicts
      if (lit && (pr.checks === "fail" || pr.merge === "conflict") && !reducedMotion) {
        const fx = Math.round((hall.forgeBox.x + hall.forgeBox.w / 2) * t - camX);
        const fy = Math.round((hall.forgeBox.y + 0.5) * t - camY);
        for (let i = 0; i < 4; i++) {
          const age = ((nowMs / 1600) + i * 0.25) % 1;
          ctx.fillStyle = age < 0.5 ? "#4e4a4eaa" : "#26172866";
          const sw = Math.max(2, Math.round((3 + age * 4) * u));
          ctx.fillRect(fx + Math.round(Math.sin(age * 5 + i) * 3 * u) - (sw >> 1), fy - Math.round(age * 14 * u), sw, sw);
        }
      }
    }

    // 2. Prompt-Cache Warmth Brazier Aura on the hall's desk-aisle lantern
    const cache = hallCache.get(id);
    if (lit && cache && hall.aislePos) {
      const [ratio, exp] = cache;
      const leftMs = exp ? exp - sim.simTime : 180000;
      const warm = ratio >= 0.25 && leftMs > 0;
      const cooling = warm && leftMs < 60000;
      const ax = (hall.aislePos.x + 0.5) * t - camX, ay = (hall.aislePos.y + 0.55) * t - camY;
      const pulse = reducedMotion ? 1 : 0.85 + 0.15 * Math.sin(nowMs / 260);
      const glowCol = !warm ? PAL.dgray : cooling ? PAL.cyan : PAL.yellow;
      const halo = Math.round(2.4 * t);
      ctx.save();
      ctx.globalAlpha = (warm ? (cooling ? 0.28 : 0.38) : 0.16) * pulse;
      ctx.drawImage(shineOf(glowCol), Math.round(ax - halo / 2), Math.round(ay - halo / 2), halo, halo);
      // Colored flame tip right on top of the aisle lantern
      ctx.globalAlpha = 0.95;
      ctx.fillStyle = !warm ? "#6b7380" : cooling ? PAL.cyan : "#fff3b5";
      ctx.fillRect(Math.round(ax - 2 * u), Math.round(ay - 4 * u), Math.max(2, Math.round(4 * u)), Math.max(2, Math.round(3 * u)));
      ctx.restore();
    }

    // 3. Plan Milestone Candles along the front desk ledge (never touches wall signs)
    const plan = hallPlan.get(id);
    if (lit && plan && hall.deskBox) {
      const [done, active, total] = plan;
      const shown = Math.min(8, total);
      const doneShown = total <= 8 ? done : Math.round((done / total) * shown);
      const actShown = active > 0 && doneShown < shown ? 1 : 0;
      const span = shown * 5 * u;
      const startX = Math.round((hall.deskBox.x + 1.5) * t - camX - span / 2);
      const py = Math.round((b.y + 3.45) * t - camY);
      ctx.fillStyle = "#140c1c";
      ctx.fillRect(startX - Math.round(2 * u), py - Math.round(u), Math.round(span + 3 * u), Math.max(3, Math.round(5 * u)));
      for (let i = 0; i < shown; i++) {
        const cx = startX + Math.round(i * 5 * u);
        if (i < doneShown) {
          ctx.fillStyle = PAL.green;
          ctx.fillRect(cx, py, Math.max(2, Math.round(3 * u)), Math.max(2, Math.round(3 * u)));
        } else if (i < doneShown + actShown) {
          const fl = (tick + i) & 1;
          ctx.fillStyle = fl ? PAL.yellow : PAL.orange;
          ctx.fillRect(cx, py - (fl ? Math.round(u) : 0), Math.max(2, Math.round(3 * u)), Math.max(2, Math.round((fl ? 4 : 3) * u)));
        } else {
          ctx.fillStyle = PAL.dgray;
          ctx.fillRect(cx, py + Math.round(u), Math.max(2, Math.round(3 * u)), Math.max(1, Math.round(2 * u)));
        }
      }
    }

    // 4. Gentle Fireflies in the Hall Garden when sleeping or quiet at night
    const hour = new Date(sim.simTime).getHours();
    const sleepy = hallSleep.get(id) || (hour >= 20 || hour < 6 ? 1 : 0);
    if (sleepy && !reducedMotion && hall.gardenBox) {
      const gx = hall.gardenBox.x * t - camX, gy = hall.gardenBox.y * t - camY;
      const count = Math.min(6, sleepy * 2 + 2);
      for (let j = 0; j < count; j++) {
        const a = nowMs * 0.0012 + j * 2.3 + hall.plan.seed % 7;
        const fx = gx + (24 + 17 * Math.cos(a)) * u;
        const fy = gy + (22 + 14 * Math.sin(a * 1.6)) * u;
        ctx.fillStyle = "#ffdf5538";
        ctx.fillRect(Math.round(fx - u), Math.round(fy - u), Math.max(2, Math.round(4 * u)), Math.max(2, Math.round(4 * u)));
        ctx.fillStyle = ((tick + j) % 5 < 3) ? "#ffef9b" : PAL.orange;
        ctx.fillRect(Math.round(fx), Math.round(fy), Math.max(1, Math.round(2 * u)), Math.max(1, Math.round(2 * u)));
      }
    }
  }
}

function drawPrBeacon(ctx, px, py, u, pr, nowMs, reducedMotion) {
  const f = (dx, dy, w, h, col) => { ctx.fillStyle = col; ctx.fillRect(Math.round(px + dx * u), Math.round(py + dy * u), Math.max(1, Math.round(w * u)), Math.max(1, Math.round(h * u))); };
  const pulse = reducedMotion ? 1 : 0.65 + 0.35 * Math.sin(nowMs / 240);
  // Pole & pedestal
  f(5, 0, 2, 13, "#140c1c");
  f(5, 1, 1, 11, "#8595a1");
  // Heraldic pennant cloth
  const cloth = pr.state === "merged" ? "#b46be8"
    : pr.draft ? "#9aa2ac"
    : pr.checks === "fail" || pr.merge === "conflict" ? PAL.red
    : pr.checks === "pass" ? PAL.green
    : PAL.orange;
  f(1, 2, 10, 8, "#140c1c");
  f(2, 3, 8, 6, cloth);
  f(3, 9, 6, 2, cloth);
  f(5, 11, 2, 1, "#140c1c");
  // CI Crystal core
  const core = pr.state === "merged" ? "#fff3b5"
    : pr.draft ? "#ebe6dc"
    : pr.checks === "fail" || pr.merge === "conflict" ? "#ff9b8c"
    : pr.checks === "pass" ? "#deeed6"
    : PAL.yellow;
  ctx.save();
  ctx.globalAlpha = pr.checks === "pending" ? pulse : 0.95;
  f(4, 4, 4, 4, core);
  ctx.restore();
  // Golden approval crown pip above pennant
  if (pr.review === "approved" || pr.state === "merged") {
    f(3, 0, 6, 2, PAL.yellow);
    f(4, -1, 1, 1, "#fff3b5");
    f(7, -1, 1, 1, "#fff3b5");
  } else if (pr.checks === "fail" || pr.merge === "conflict") {
    // Cracked red cross
    f(4, 5, 4, 1, "#140c1c");
    f(5, 4, 2, 4, "#140c1c");
  }
}

/** Master-subagent pixel lineage threads, recruit summon beams, context handoff lanterns and PR merge fireworks. */
export function drawSwarmAndRituals(ctx, r, units, nowMs) {
  const { sim, tile: t, camX, camY, reducedMotion } = r, u = t / 16;

  // 1. Highlight master <-> subagent lineage threads when either is hovered or selected
  const focusId = r.selectedId || r.hover?.unit?.id;
  if (focusId) {
    const focus = sim.activeUnits.get(focusId);
    const rootId = focus?.parent || focus?.id;
    const root = rootId && sim.activeUnits.get(rootId);
    if (root) {
      const children = [...sim.activeUnits.values()].filter(c => c.parent === root.id);
      if (children.length) {
        const col = swarmColor(root, sim.activeUnits.values()) || PAL.yellow;
        const rx = Math.round((root.x + 0.5) * t - camX), ry = Math.round((root.y + 0.5) * t - camY);
        ctx.save();
        ctx.strokeStyle = col;
        ctx.lineWidth = Math.max(2, Math.round(u * 2));
        ctx.setLineDash([Math.max(4, Math.round(4 * u)), Math.max(3, Math.round(3 * u))]);
        ctx.lineDashOffset = reducedMotion ? 0 : -(nowMs / 45);
        ctx.globalAlpha = 0.85;
        for (const ch of children) {
          const cx = Math.round((ch.x + 0.5) * t - camX), cy = Math.round((ch.y + 0.5) * t - camY);
          ctx.beginPath();
          ctx.moveTo(rx, ry);
          ctx.lineTo(cx, cy);
          ctx.stroke();
        }
        ctx.restore();
      }
    }
  }

  if (reducedMotion) return;

  // 2. Recruit summon beams (from hall belfry toward the gate)
  for (const beam of sim.beams || []) {
    const k = Math.max(0, Math.min(1, 1 - beam.ttl / beam.maxTtl));
    const sx = (beam.fx + 0.5) * t - camX, sy = (beam.fy + 0.5) * t - camY;
    const ex = (beam.tx + 0.5) * t - camX, ey = (beam.ty + 0.5) * t - camY;
    const px = sx + (ex - sx) * k, py = sy + (ey - sy) * k;
    ctx.save();
    ctx.globalAlpha = Math.max(0, 1 - k * 0.7);
    ctx.strokeStyle = PAL.yellow;
    ctx.lineWidth = Math.max(2, Math.round(u * 2));
    ctx.beginPath();
    ctx.moveTo(sx + (ex - sx) * Math.max(0, k - 0.22), sy + (ey - sy) * Math.max(0, k - 0.22));
    ctx.lineTo(px, py);
    ctx.stroke();
    ctx.fillStyle = "#fff3b5";
    ctx.fillRect(Math.round(px - 2 * u), Math.round(py - 2 * u), Math.max(3, Math.round(4 * u)), Math.max(3, Math.round(4 * u)));
    ctx.restore();
  }

  // 3. Context handoff lanterns arcing between source and receiver
  for (const h of sim.handoffs || []) {
    const k = Math.max(0, Math.min(1, 1 - h.ttl / h.maxTtl));
    const dst = sim.activeUnits.get(h.toId);
    const tx = dst ? dst.x : h.tx, ty = dst ? dst.y : h.ty;
    const bx = h.fx + (tx - h.fx) * k;
    const by = h.fy + (ty - h.fy) * k - Math.sin(k * Math.PI) * 1.4;
    const px = Math.round((bx + 0.5) * t - camX), py = Math.round((by + 0.3) * t - camY);
    const fromCol = PAL[PROVIDER_COLOR[h.fromProv] || "yellow"];
    const toCol = PAL[PROVIDER_COLOR[h.toProv] || "cyan"];
    const halo = Math.round(2.2 * t);
    ctx.save();
    ctx.globalAlpha = 0.55 * (1 - k * 0.3);
    ctx.drawImage(shineOf(k < 0.5 ? fromCol : toCol), px - (halo >> 1), py - (halo >> 1), halo, halo);
    ctx.globalAlpha = 1;
    // Pixel lantern orb + trailing spark
    ctx.fillStyle = "#140c1c";
    ctx.fillRect(px - Math.round(3 * u), py - Math.round(3 * u), Math.round(6 * u), Math.round(6 * u));
    ctx.fillStyle = k < 0.5 ? fromCol : toCol;
    ctx.fillRect(px - Math.round(2 * u), py - Math.round(2 * u), Math.round(4 * u), Math.round(4 * u));
    ctx.fillStyle = "#fff3b5";
    ctx.fillRect(px - Math.round(u), py - Math.round(u), Math.round(2 * u), Math.round(2 * u));
    ctx.restore();
  }

  // 4. PR Merge celebrations (rising emerald/gold gem + confetti)
  for (const m of sim.merges || []) {
    const k = Math.max(0, Math.min(1, 1 - m.ttl / m.maxTtl));
    const cx = Math.round((m.x + 0.5) * t - camX), cy = Math.round((m.y - k * 1.8) * t - camY);
    ctx.save();
    ctx.globalAlpha = Math.max(0, 1 - Math.max(0, (k - 0.6) / 0.4));
    ctx.fillStyle = "#140c1c";
    ctx.fillRect(cx - Math.round(4 * u), cy - Math.round(4 * u), Math.round(8 * u), Math.round(8 * u));
    ctx.fillStyle = PAL.green;
    ctx.fillRect(cx - Math.round(3 * u), cy - Math.round(3 * u), Math.round(6 * u), Math.round(6 * u));
    ctx.fillStyle = PAL.yellow;
    ctx.fillRect(cx - Math.round(u), cy - Math.round(2 * u), Math.round(2 * u), Math.round(4 * u));
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * Math.PI * 2 + k * 2.5, rad = (4 + k * 18) * u;
      ctx.fillStyle = i % 2 ? PAL.yellow : PAL.green;
      ctx.fillRect(Math.round(cx + Math.cos(a) * rad), Math.round(cy + Math.sin(a) * rad), Math.max(2, Math.round(2 * u)), Math.max(2, Math.round(2 * u)));
    }
    ctx.restore();
  }
}

/** Dripping/bubbling keg spigots in the Great Hall when a provider limit is burning rapidly. */
export function drawKegDrips(ctx, r, nowMs) {
  const { world, tile: t, camX, camY, viewW, viewH, reducedMotion } = r;
  if (world.hideLimits || !world.rackSigns.length) return;
  const u = t / 16;
  for (const sign of world.rackSigns) {
    const lim = sign.limit;
    if (!lim || !(lim.burn >= 5)) continue;
    const px = Math.round(sign.cx * t - camX), py = Math.round(15.6 * t - camY);
    if (px < -t || px > viewW + t || py < -t || py > viewH + t) continue;
    const hot = lim.left < 25 || lim.burn >= 15;
    const col = hot ? PAL.red : PAL.yellow;
    const period = Math.max(420, Math.round(2200 / Math.min(4, lim.burn / 5)));
    const phase = reducedMotion ? 0.5 : ((nowMs + Math.round(sign.cx * 97)) % period) / period;
    ctx.save();
    // Tiny puddle on the stone below the keg rack
    ctx.fillStyle = col;
    ctx.globalAlpha = 0.35;
    ctx.fillRect(px - Math.round(4 * u), py + Math.round(9 * u), Math.round(8 * u), Math.max(1, Math.round(2 * u)));
    // Falling droplet
    ctx.globalAlpha = 0.95;
    ctx.fillRect(px - Math.round(u), Math.round(py + phase * 9 * u), Math.max(2, Math.round(2 * u)), Math.max(2, Math.round(3 * u)));
    ctx.restore();
  }
}
