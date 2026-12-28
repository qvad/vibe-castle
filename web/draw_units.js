// The dwarves in the graphics look, the guard and the bars beside one who waits, and the bubbles over their heads.
import { PAL } from "./palette.js";
import { drawBubbles, makeBubbleItem } from "./bubbles.js";

const PROVIDERS = ["claude", "codex", "gemini", "local"];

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

export function drawDwarf(ctx, drawer, r, u, nowMs) {
  const { world, sim, tile: t, camX, camY, reducedMotion } = r;
  const anim = reducedMotion ? 0 : Math.floor(nowMs / 380), blinkOn = reducedMotion || Math.floor(nowMs / 420) % 2 === 0;
  const px = Math.round(u.x * t - camX), py = Math.round(u.y * t - camY);
  const prov = PROVIDERS.includes(u.provider) ? u.provider : "other", bed = bedOf(world, u);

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
    const frame = u.path.length && !reducedMotion ? Math.floor(nowMs / 240) : anim;
    drawer._spr(ctx, `${u.parent ? "app" : "dwarf"}_${prov}`, frame, px, py, t, u.facing < 0, u.status === "stopped" ? 0.55 : 1);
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
