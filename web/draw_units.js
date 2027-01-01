// The dwarves in the graphics look, living workshop animations, social life, reforge choreography, guard/bars, and bubbles.
import { PAL } from "./palette.js";
import { drawBubbles, makeBubbleItem } from "./bubbles.js";
import { swarmColor } from "./hall_fx.js";

const PROVIDERS = ["claude", "codex", "gemini", "local"];
const CRATE_COLORS = ["#d27d2c", "#597dce", "#6daa2c", "#dad45e", "#d2aa99"];
const ease = t => t * t * (3 - 2 * t);
const clamp01 = v => Math.max(0, Math.min(1, v));

function isVeteran(u) {
  return !u.parent && ((u.ctx && u.ctx[0] >= 100000) || (u.lines || 0) >= 500 || (u.n?.edit || 0) >= 25);
}

/** Visual-only runner step-aside offset when a dwarf's hall is mid-full-reforge so occupants watch the masons. */
function reforgeDrawPos(r, u, nowMs) {
  if (r.reducedMotion || u.path.length || u.status === "waiting" || !r.builders) return { x: u.x, y: u.y, watching: false };
  const job = r.builders.active.get(u.project);
  if (!job || job.kind !== "full") return { x: u.x, y: u.y, watching: false };
  const b = job.bounds;
  if (u.x <= b.x || u.x >= b.x + b.w - 1 || u.y <= b.y || u.y >= b.y + b.h - 1) return { x: u.x, y: u.y, watching: false };
  const runnerY = b.y + 5.08;
  if (Math.abs(u.y - runnerY) < 0.7) return { x: u.x, y: u.y, watching: true };
  const workMs = nowMs - job.since - (job.travel || 0);
  if (workMs <= -400) return { x: u.x, y: u.y, watching: false };
  const workDur = job.workDur || job.dur;
  const p = clamp01((workMs + 400) / (workDur + 400));
  const k = p < 0.14 ? ease(p / 0.14) : p > 0.84 ? ease((1 - p) / 0.16) : 1;
  return { x: u.x, y: u.y + (runnerY - u.y) * k, watching: k > 0.35 };
}

function drawVeteranTrim(ctx, px, py, u) {
  const h1 = Math.max(1, Math.round(u));
  ctx.fillStyle = "#140c1c";
  ctx.fillRect(Math.round(px + 5 * u), py, Math.round(6 * u), Math.round(2 * u));
  ctx.fillStyle = PAL.yellow;
  ctx.fillRect(Math.round(px + 6 * u), py, Math.round(4 * u), h1);
  ctx.fillStyle = "#fff6c8";
  ctx.fillRect(Math.round(px + 7 * u), py, Math.round(2 * u), h1);
}

function drawCarriedCrate(ctx, px, py, u, salt, bob) {
  const col = CRATE_COLORS[salt % CRATE_COLORS.length];
  ctx.save();
  ctx.translate(px, py + Math.round((-5 + bob) * u));
  ctx.scale(u, u);
  ctx.fillStyle = "#140c1c";
  ctx.fillRect(3, 0, 10, 7);
  ctx.fillStyle = col;
  ctx.fillRect(4, 1, 8, 5);
  ctx.fillStyle = "#f2d8a0";
  ctx.fillRect(4, 1, 8, 1);
  ctx.fillStyle = "#854c30";
  ctx.fillRect(4, 3, 8, 1);
  ctx.fillRect(7, 1, 2, 5);
  ctx.restore();
}

function drawTankard(ctx, px, py, u, facing, raised, clink) {
  const hx = facing < 0 ? 1 : 12;
  const hy = raised ? 6 : 9;
  ctx.save();
  ctx.translate(px, py);
  ctx.scale(u, u);
  ctx.fillStyle = "#140c1c";
  ctx.fillRect(hx - 1, hy - 1, 5, 6);
  ctx.fillStyle = "#d27d2c";
  ctx.fillRect(hx, hy, 3, 4);
  ctx.fillStyle = "#fff6c8";
  ctx.fillRect(hx, hy - 1, 3, 1); // foam head
  ctx.fillStyle = PAL.yellow;
  ctx.fillRect(hx, hy + 2, 3, 1); // brass band
  if (clink) {
    const cx = facing < 0 ? 0 : 15;
    ctx.fillStyle = "#fff6c8";
    ctx.fillRect(cx, hy - 3, 2, 2);
    ctx.fillStyle = PAL.yellow;
    ctx.fillRect(cx - 1, hy - 2, 1, 1);
    ctx.fillRect(cx + 2, hy - 2, 1, 1);
  }
  ctx.restore();
}

function drawHearthWarm(ctx, px, py, u, tick) {
  ctx.save();
  ctx.translate(px, py);
  ctx.scale(u, u);
  const glow = (tick & 3) < 2;
  ctx.fillStyle = glow ? "#f2944666" : "#ffdf5555";
  ctx.fillRect(4, 7, 8, 4);
  ctx.fillStyle = glow ? PAL.yellow : PAL.orange;
  ctx.fillRect(6 + (tick & 1), 8, 2, 1);
  ctx.fillRect(9 - (tick & 1), 9, 2, 1);
  ctx.restore();
}

export function unitsInSight({ sim, tile: t, camX, camY, viewW, viewH }) {
  return [...sim.activeUnits.values()].filter(u => {
    const px = u.x * t - camX, py = u.y * t - camY;
    return px + t > -48 && py + t > -48 && px < viewW + 48 && py < viewH + 48;
  });
}

/** Whether he lies in a bed, and how many of its 16 pixels lower than his tile. Undefined if he stands. */
export function bedOf(world, u) {
  return u.path.length ? undefined : world.beds.get(world.idx(Math.round(u.x), Math.round(u.y)));
}

/** Which way the hall's door is from a dwarf who waits before it. The bars come down there, and the guard stands behind them. */
export const doorSide = (world, u) => { const hall = world.halls.get(u.project); return hall && hall.side === "right" ? -1 : 1; };

function drawReadingArms(ctx, px, py, u) {
  ctx.save();
  ctx.translate(px, py);
  ctx.scale(u, u);
  for (const dx of [-2, 15]) {
    ctx.fillStyle = "#241420";
    ctx.fillRect(dx, 1, 3, 12);
    ctx.fillStyle = "#a15732";
    ctx.fillRect(dx + 1, 2, 1, 10);
    ctx.fillStyle = "#ffd582";
    ctx.fillRect(dx, 2, 2, 2);
    ctx.fillRect(dx, 10, 3, 1);
  }
  ctx.restore();
}

function drawLectern(ctx, px, py, u, phase) {
  ctx.save();
  ctx.translate(px, py);
  ctx.scale(u, u);
  ctx.fillStyle = "#160f1b";
  ctx.fillRect(-1, 11, 18, 7);
  ctx.fillStyle = "#854c30";
  ctx.fillRect(0, 12, 16, 5);
  ctx.fillStyle = "#d39958";
  ctx.fillRect(0, 12, 16, 1);
  ctx.fillStyle = "#f2d8a0";
  ctx.fillRect(1, 11, 6, 4);
  ctx.fillRect(9, 11, 6, 4);
  ctx.fillStyle = "#694238";
  for (const x of [2, 10]) ctx.fillRect(x, 12, 4, 1);
  if (phase < 6) {
    ctx.fillStyle = "#fff6c8";
    ctx.fillRect(12 - phase * 2, 10 - Math.min(phase, 5 - phase), 2, 5);
  }
  ctx.restore();
}

function drawForgeHammer(ctx, px, py, u, dir, phase, lit) {
  ctx.save();
  ctx.translate(px + (dir < 0 ? 3 : 13) * u, py + 9 * u);
  ctx.scale(dir < 0 ? -u : u, u);
  ctx.rotate(phase < 3 ? 0.92 - phase * 0.65 : -0.38 + (phase - 2) * 0.19);
  ctx.fillStyle = "#261728";
  ctx.fillRect(-2, -12, 4, 15);
  ctx.fillRect(-5, -13, 10, 6);
  ctx.fillStyle = "#d18a42";
  ctx.fillRect(-1, -9, 2, 11);
  ctx.fillStyle = "#8595a1";
  ctx.fillRect(-4, -12, 8, 4);
  ctx.fillStyle = PAL.white;
  ctx.fillRect(-4, -12, 8, 1);
  ctx.restore();
  if (lit && phase < 3) {
    ctx.save();
    ctx.translate(px + (dir < 0 ? -4 : 18) * u, py + 6 * u);
    ctx.scale(u, u);
    for (let i = -2; i <= 2; i++) {
      ctx.fillStyle = phase ? PAL.orange : PAL.yellow;
      ctx.fillRect(i * (phase + 1), -(4 - Math.abs(i)) * phase, 2, 2);
    }
    ctx.restore();
  }
}

function drawDeskQuill(ctx, px, py, u, tick, waiting) {
  ctx.save();
  ctx.translate(px, py);
  ctx.scale(u, u);
  if (waiting) {
    // Miniature golden hourglass beside the dwarf
    ctx.fillStyle = "#140c1c";
    ctx.fillRect(11, 7, 5, 7);
    ctx.fillStyle = "#d39958";
    ctx.fillRect(12, 7, 3, 1);
    ctx.fillRect(12, 13, 3, 1);
    ctx.fillStyle = PAL.yellow;
    ctx.fillRect(12, 8 + (tick & 1), 3, 2);
    ctx.fillRect(13, 10, 1, 2);
    ctx.fillRect(12, 12, 3, 1);
  } else {
    // Animated cream feather quill writing across parchment
    const pen = 3 + (tick % 7);
    ctx.fillStyle = "#fff1c9";
    for (let i = 0; i < 4; i++) ctx.fillRect(pen + i, 13 - i, i === 2 ? 2 : 1, 1);
    ctx.fillStyle = PAL.yellow;
    ctx.fillRect(pen, 14, 1, 1);
  }
  ctx.restore();
}

export function drawDwarf(ctx, drawer, r, u, nowMs, allUnits = null, parentIds = null) {
  const { world, sim, tile: t, camX, camY, reducedMotion } = r, sc = t / 16;
  const anim = reducedMotion ? 0 : Math.floor(nowMs / 380), blinkOn = reducedMotion || Math.floor(nowMs / 420) % 2 === 0;
  const tick = reducedMotion ? 0 : Math.floor(nowMs / 120);
  const pos = reforgeDrawPos(r, u, nowMs);
  const px = Math.round(pos.x * t - camX), py = Math.round(pos.y * t - camY);
  const prov = PROVIDERS.includes(u.provider) ? u.provider : "other", bed = pos.watching ? undefined : bedOf(world, u);

  if (u.status === "waiting" && !u.path.length && sim.isPermissionWait(u)) {
    const dir = doorSide(world, u);
    drawer._spr(ctx, "guard", anim, px + 2 * dir * t, py, t, dir > 0);
    drawer._spr(ctx, "bars_gold", 0, px + dir * t, py, t);
  } else if (u.blockEffect && u.blockEffect.until > sim.simTime) {
    drawer._spr(ctx, "guard", anim, px + t, py, t, true);
    drawer._spr(ctx, "shield", 0, px + Math.floor(t * 0.65), py, t);
  }

  if (bed !== undefined) {
    drawer._spr(ctx, u.status === "failed" ? `fail_${prov}` : `sleep_${prov}`, 0, px, py + Math.round(bed * t / 16), t);
  } else {
    const workingHere = !pos.watching && !u.path.length && sim.stillWorks(u) && u.status !== "waiting" && !(u.blockEffect && u.blockEffect.until > sim.simTime);
    const room = !u.path.length ? world.getRoom(Math.round(u.x), Math.round(u.y)) : null;
    const job = sim.jobOf(u);
    const reading = workingHere && room?.kind === "library" && (!job || job.k === "read");
    const searching = workingHere && room?.kind === "library" && job?.k === "search";
    const salt = u.id.charCodeAt(u.id.length - 1) || 0;

    if (u.status === "waiting") {
      ctx.globalAlpha = blinkOn ? 0.35 : 0.16;
      ctx.fillStyle = PAL.yellow;
      ctx.fillRect(px - 4, py - 4, t + 8, t + 8);
    }
    // A shadow under his feet, so that he stands out on every floor
    const thick = Math.max(2, Math.floor(t * 0.2));
    ctx.globalAlpha = 0.5;
    ctx.fillStyle = "#09070d";
    ctx.fillRect(px + 1, py + t - thick, t - 2, thick);
    ctx.globalAlpha = 1;
    if (reading) drawReadingArms(ctx, px, py, sc);
    const frame = u.path.length && !reducedMotion ? Math.floor(nowMs / 240) : anim;
    drawer._spr(ctx, `${u.parent ? "app" : "dwarf"}_${prov}`, frame, px, py, t, u.facing < 0, u.status === "stopped" ? 0.55 : 1);

    // Veteran gold cap trim for deep-context or high-output dwarves
    if (isVeteran(u)) drawVeteranTrim(ctx, px, py, sc);

    // Checkpoint crate carried overhead while delivering to stockpile
    if (job?.k === "store" && u.status !== "waiting") {
      drawCarriedCrate(ctx, px, py, sc, salt, u.path.length && !reducedMotion ? (frame & 1) : 0);
    }

    // Master/subagent guild sash badge
    const sash = (parentIds || allUnits) ? swarmColor(u, allUnits, parentIds) : null;
    if (sash) {
      ctx.globalAlpha = 1;
      ctx.fillStyle = "#140c1c";
      ctx.fillRect(Math.round(px + 1 * sc), Math.round(py + 6 * sc), Math.max(3, Math.round(4 * sc)), Math.max(3, Math.round(4 * sc)));
      ctx.fillStyle = sash;
      ctx.fillRect(Math.round(px + 2 * sc), Math.round(py + 7 * sc), Math.max(2, Math.round(2 * sc)), Math.max(2, Math.round(2 * sc)));
    }

    // Great Hall social life (warming hands by the hearth or clinking tankards at feast tables)
    if (!pos.watching && !workingHere && !u.path.length && u.status === "done" && room?.kind === "great") {
      const ry = Math.round(u.y);
      if (ry <= 17) {
        drawHearthWarm(ctx, px, py, sc, tick + salt);
      } else if (ry === 19 || ry === 21) {
        const buddy = allUnits && allUnits.find(o => o.id !== u.id && o.status === "done" && !o.path.length && Math.round(o.y) === ry && Math.abs(o.x - u.x) <= 1.6);
        const phase = reducedMotion ? 0 : Math.floor((nowMs + (buddy ? Math.min(salt, buddy.id.charCodeAt(buddy.id.length - 1) || 0) : salt) * 410) / 480) % 10;
        const raised = !reducedMotion && (phase === 1 || phase === 2);
        const dir = buddy ? (buddy.x >= u.x ? 1 : -1) : u.facing;
        drawTankard(ctx, px, py, sc, dir, raised, raised && Boolean(buddy) && phase === 1);
      }
    }

    // Living crew workshop props
    if (workingHere && room) {
      if (reading) {
        drawLectern(ctx, px, py, sc, reducedMotion ? 10 : (tick + salt * 3) % 23);
      } else if (searching) {
        // Astral cyan/blue glint while gazing at the web globe
        ctx.save();
        ctx.translate(px, py);
        ctx.scale(sc, sc);
        ctx.fillStyle = PAL.blue;
        ctx.fillRect(11, 5, 4, 4);
        ctx.fillStyle = ((tick + salt) & 1) ? PAL.cyan : "#fff6c8";
        ctx.fillRect(12, 4, 2, 6);
        ctx.fillRect(10, 6, 6, 2);
        ctx.restore();
      } else if (room.kind === "forge" && job?.k === "edit") {
        const hall = world.halls.get(u.project);
        drawForgeHammer(ctx, px, py, sc, u.facing, reducedMotion ? 3 : (tick + salt) % 9, hall?.fire !== "cold");
      } else if (room.kind === "desk" && (!job || job.k === "think" || job.k === "wait")) {
        drawDeskQuill(ctx, px, py, sc, tick + salt, job?.k === "wait");
      } else if (room.kind === "levers" && job?.k === "tool") {
        drawer.big(ctx, "inst_levers", 0, Math.round(px + 10 * sc), Math.round(py + (4 + ((tick >> 1) & 1)) * sc), sc * 0.65);
      }
    }
  }
  ctx.globalAlpha = 1;
}

/** The bubbles of the dwarves in sight, and what no bubble may cover: the dwarves, the bars and the guard. */
export function bubblesOf(r, units) {
  const { world, sim, tile: t, camX, camY, viewW, viewH } = r, items = [], bodies = [];
  for (const u of units) {
    const x = Math.round(u.x * t - camX), y = Math.round(u.y * t - camY), kind = sim.unitBubble(u);
    bodies.push({ x, y, w: t, h: t });
    if (u.status === "waiting" && !u.path.length && sim.isPermissionWait(u)) bodies.push({ x: doorSide(world, u) > 0 ? x + t : x - 2 * t, y, w: 2 * t, h: t });
    else if (u.blockEffect && u.blockEffect.until > sim.simTime) bodies.push({ x: x + t, y, w: t, h: t });
    const asleep = kind === "quill" && bedOf(world, u) !== undefined && u.status !== "failed";
    const seen = x + t / 2 > 0 && y + t / 2 > 0 && x + t / 2 < viewW && y + t / 2 < viewH;
    if (kind && seen && !asleep) items.push(makeBubbleItem(r, u, kind, x, y, r.numbers ? r.numbers.of(u.id) : null));
  }
  return { items, bodies };
}

/** The frame around the chosen dwarf, the z over sleepers, the red cross over those who failed, and the bubbles. */
export function drawOverheads(ctx, drawer, r, units, nowMs) {
  const { world, tile: t, camX, camY } = r;
  const rank = u => (u.id === r.selectedId ? 3 : u.status === "waiting" ? 2 : u.status === "working" ? 1 : 0);
  const inOrder = [...units].sort((a, b) => rank(a) - rank(b));
  for (const u of inOrder) {
    const px = Math.round(u.x * t - camX), py = Math.round(u.y * t - camY), bed = bedOf(world, u);
    const asleep = bed !== undefined && u.status !== "failed";
    if (asleep && world.getRoom(Math.round(u.x), Math.round(u.y)).kind !== "dormitory") {
      drawer._spr(ctx, "bubble_z", 0, px + Math.floor(t * 0.4), py - Math.floor(t * 0.6), Math.max(16, t), false, 0.9);
    }
    if (bed !== undefined && u.status === "failed") drawer._spr(ctx, "fail_mark", 0, px, py - Math.floor(t * 0.7), t);
    if (u.id === r.selectedId) {
      ctx.globalAlpha = 1;
      ctx.strokeStyle = PAL.white;
      ctx.lineWidth = Math.max(2, Math.floor(t / 8));
      ctx.strokeRect(px - 2, py - 2, t + 4, t + 4);
    }
  }
  drawBubbles(ctx, drawer, r, nowMs, bubblesOf(r, inOrder), false);
}
