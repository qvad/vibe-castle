// The bubbles over the dwarves' heads, for both looks. Ordinary work is a small tag: the dwarf's number
// in the list, the tool he uses and the size of his context, with a line below that shows how full it is.
// From 32-pixel tiles on it also names the tool. Whoever needs you, or was refused something, gets a big
// one at every size. Where it is crowded the words go first, then the size; the line stays.
import { G, INSTRUMENTS, PAL, PROVIDER_COLOR } from "./palette.js";
import { shortToolLabel } from "./explain.js";
import { contextOf } from "./names.js";

const LOUD = ["permission", "question", "block"], INK = "#140c1c";
const SHIFTS = [0, -0.25, 0.25, -0.5, 0.5, -0.78, 0.78];

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const shared = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x))
  * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

/** Where the signs hang and the screens are lit, in pixels of the screen. */
export function collectSignBoxes({ world, tile: t, camX, camY, viewW, viewH }) {
  return [...world.signs, ...world.rackSigns, ...world.terminals.all.filter(c => c.state !== "off")]
    .map(s => ({ x: Math.round(s.x * t - camX), y: Math.round(s.y * t - camY), w: s.w * t, h: (s.h || 1) * t }))
    .filter(b => b.x + b.w >= 0 && b.y + b.h >= 0 && b.x <= viewW && b.y <= viewH);
}

/** A command that runs while its agent is elsewhere: his number stands before its terminal. */
function platesOf({ world, sim, numbers, tile: t, camX, camY }) {
  if (t < 16 || !numbers) return [];
  return world.terminals.all.flatMap(({ unitId, standX, standY }) => {
    const u = unitId && sim.activeUnits.get(unitId), num = u ? numbers.of(unitId) : null;
    if (num == null || (u.x === standX && u.y === standY)) return [];
    const w = String(num).length * 8 + 6;
    return [{ num, x: Math.round((standX + 0.5) * t - camX - w / 2), y: Math.round(standY * t - camY), w, h: 15 }];
  });
}

/** A bubble that has no place yet. The dwarf's tile begins at px, py. */
export function makeBubbleItem(r, u, kind, px, py, num) {
  const { sim, world, tile: t } = r, loud = LOUD.includes(kind), icon = loud || t >= 32 ? 32 : 16, pad = icon / 8;
  const label = t >= 32 ? shortToolLabel(sim, u, kind) : "", fill = contextOf(u.ctx), size = fill && t >= 16 ? fill.short : "";
  const bare = icon + 2 * pad + (num == null ? 0 : String(num).length * 8 + pad / 2);
  const words = label && size ? [[label, size], ["", size]] : label || size ? [[label, size]] : [];   // what it may say, from the most on
  const forms = [...words, ["", ""]].map(([label, size]) => ({ label, size, w: bare + (label || size ? Math.max(label.length, size.length) * 8 + pad : 0) }));
  const con = world.terminals.at(Math.floor(u.x), Math.round(u.y) - 1), before = con && con.state !== "off" && u.x === con.standX && u.y === con.standY;
  return { u, kind, inst: sim.unitInstrument(u), num, fill, forms, icon, ax: px + t / 2, ay: py, top: before ? py - (u.y - con.y) * t : py, tile: t, prio: loud ? 0 : 1, h: icon + 2 * pad + (fill && fill.pct != null ? 3 * pad / 2 : 0) };
}

/** The tail: from the edge of the bubble to the dwarf, or to the terminal at which he works (top: its upper edge), straight if he stands under it. */
function tailOf(b) {
  const x = clamp(Math.round(b.ax), b.x + 6, b.x + b.w - 6), mid = b.ay + b.tile / 2;
  if (b.y + b.h <= b.top) return [x, b.y + b.h, b.ax, b.top];
  if (b.y >= b.ay + b.tile) return [x, b.y, b.ax, b.ay + b.tile];
  return b.x > b.ax ? [b.x, mid, b.ax + b.tile / 2, mid] : [b.x + b.w, mid, b.ax - b.tile / 2, mid];
}

const tailBox = ([x, y, x2, y2]) => ({ x: Math.min(x, x2) - 2, y: Math.min(y, y2), w: Math.abs(x2 - x) + 4, h: Math.abs(y2 - y) });

/** The places a bubble may take: over the head, beside the dwarf, under him, or higher up. */
function* spots({ ax, ay, top, h, tile: t }, w) {
  const gap = h >= 32 ? 8 : 5;
  for (const s of SHIFTS) yield [ax - w / 2 + s * w, top - gap - h];
  for (const y of [ay + (t - h) / 2, ay]) {
    yield [ax - t / 2 - gap - w, y];
    yield [ax + t / 2 + gap, y];
  }
  for (const s of SHIFTS) yield [ax - w / 2 + s * w, ay + t + gap];
  for (const storey of [1, 2]) for (const s of SHIFTS) yield [ax - w / 2 + s * w, top - gap - h - storey * (h + 6)];
  for (const storey of [1, 2]) for (const s of SHIFTS) yield [ax - w / 2 + s * w, ay + t + gap + storey * (h + 6)];
}

/** Gives every bubble the cheapest of its places. What lies under it costs most, then a long tail, then a move. */
export function placeBubbles(items, viewW, viewH, dwarfBoxes, signBoxes = []) {
  const placed = [], taken = [...dwarfBoxes, ...signBoxes];
  const order = [...items].sort((a, b) => a.prio - b.prio || Math.floor(a.ay / 120) - Math.floor(b.ay / 120) || a.ax - b.ax);
  for (const it of order) {
    const near = taken.filter(b => Math.abs(b.x + b.w / 2 - it.ax) < b.w / 2 + it.forms[0].w * 1.5 && Math.abs(b.y - it.ay) < it.h * 4 + it.tile);
    let best = null;
    for (const [less, form] of it.forms.entries()) {
      const { w } = form;
      let n = 0;
      for (const [sx, sy] of spots(it, w)) {
        const x = Math.round(clamp(sx, 3, viewW - w - 3)), y = Math.round(clamp(sy, 3, viewH - it.h - 3)), spot = n++;
        const box = { x, y, w, h: it.h }, wide = { x: x - 3, y: y - 3, w: w + 6, h: it.h + 6 };
        const tail = tailOf({ ...it, ...box }), line = tailBox(tail);
        let cost = line.w + line.h + 24 * less - (it.u.bubbleSpot === spot ? 10 : 0);
        for (const b of near) cost += shared(box, b) * 2;
        for (const p of placed) {
          cost += shared(wide, p) * 4;
          if (shared(line, p) || shared(box, p.line)) cost += 90;
          if (Math.abs(p.ay - it.ay) < it.tile && (p.ax < it.ax) !== (p.x + p.w / 2 < x + w / 2)) cost += 90;
        }
        if (!best || cost < best.cost) best = { cost, x, y, w, spot, tail, line, label: form.label, size: form.size };
      }
    }
    it.u.bubbleSpot = best.spot;
    placed.push(Object.assign(it, best));
  }
  return placed;
}

/** Places and draws the bubbles. Leaves a list of them in r.lastBubbles. */
export function drawBubbles(ctx, drawer, r, nowMs, { items, bodies }, text) {
  const plates = platesOf(r), placed = placeBubbles(items, r.viewW, r.viewH, bodies, [...collectSignBoxes(r), ...plates]);
  r.lastBubbles = placed.map(({ u, num, kind, label, size, x, y, w, h, ax, ay }) => ({ id: u.id, num, kind, label, size, x, y, w, h, ax, ay }));
  const lit = r.reducedMotion || Math.floor(nowMs / 420) % 2 === 0;
  ctx.globalAlpha = 1;
  for (const { num, x, y, w, h } of plates) {
    frame(ctx, x, y, w, h, 1, PAL.gray, INK);
    letters(ctx, String(num), x + 3, y + h / 2 + 1, PAL.yellow);
  }
  for (const b of placed) {
    b.needsYou = b.kind === "permission" || b.kind === "question";
    b.color = b.kind === "block" ? PAL.red : b.needsYou ? PAL.yellow : PAL[PROVIDER_COLOR[b.u.provider] || "gray"];
    drawTail(ctx, b);
  }
  for (const b of placed) drawBubble(ctx, drawer, r, nowMs, b, b.needsYou && lit, text);
}

function drawTail(ctx, { tail: [x, y, x2, y2], h, color }) {
  const e = h >= 32 ? 2 : 1;
  ctx.fillStyle = color;
  if (y === y2) { ctx.fillRect(Math.min(x, x2), y - e, Math.abs(x2 - x), 2 * e); return; }
  const down = Math.sign(y2 - y);
  if (Math.abs(y2 - y) > 5 * e) {
    ctx.strokeStyle = color;
    ctx.lineWidth = 2 * e;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x2, y2 - down * e);
    ctx.stroke();
  }
  for (let row = 0; row < 3; row++) ctx.fillRect(x - (3 - row) * e, down > 0 ? y + row * e : y - (row + 1) * e, (6 - 2 * row) * e, e);
}

/** A box with a dark outline, a line of colour e wide, and its paper. */
function frame(ctx, x, y, w, h, e, color, paper) {
  ctx.fillStyle = INK;
  ctx.fillRect(x - e, y, w + 2 * e, h);
  ctx.fillRect(x, y - e, w, h + 2 * e);
  ctx.fillStyle = color;
  ctx.fillRect(x + e, y, w - 2 * e, h);
  ctx.fillRect(x, y + e, w, h - 2 * e);
  ctx.fillStyle = paper;
  ctx.fillRect(x + e, y + e, w - 2 * e, h - 2 * e);
}

function letters(ctx, words, x, middle, color) {
  ctx.font = "16px Fort, monospace";
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
  ctx.fillStyle = color;
  ctx.fillText(words, x, middle);
}

function drawBubble(ctx, drawer, r, nowMs, b, lit, text) {
  const { x, y, w, h, kind, inst, u, num, label, size, fill, icon, color } = b, pad = icon / 8, e = pad / 2, middle = y + pad + icon / 2;
  frame(ctx, x, y, w, h, e, color, lit ? PAL.yellow : kind === "block" ? "#442434" : INK);

  let left = x + pad;
  if (num != null) {
    letters(ctx, String(num), left, middle + 1, lit ? INK : PAL.yellow);
    left += String(num).length * 8 + pad / 2;
  }
  if (label || size) {
    const right = left + icon + pad, rows = label && size ? icon / 4 : 0;
    if (label) letters(ctx, label, right, middle + 1 - rows, lit ? INK : PAL.white);
    if (size) letters(ctx, size, right, middle + 1 + rows, lit ? INK : PAL[fill.color]);
  }
  if (fill && fill.pct != null) {
    const long = w - 2 * pad, low = y + h - 2 * pad + e;
    ctx.fillStyle = lit ? "#854c30" : PAL.dgray;
    ctx.fillRect(x + pad, low, long, pad);
    ctx.fillStyle = PAL[fill.color === "white" ? "green" : fill.color];
    ctx.fillRect(x + pad, low, Math.max(e, Math.round(long * fill.share)), pad);
  }
  if (kind === "think") {
    const quiet = !u.job && r.sim.simTime - (u.last || u.since) >= 600000, dots = r.reducedMotion ? 3 : 1 + Math.floor(nowMs / 650) % 3;
    ctx.fillStyle = quiet ? PAL.yellow : PAL.white;
    for (let d = 0; d < dots; d++) ctx.fillRect(left + (2 + 5 * d) * e, middle - e, 3 * e, 3 * e);
    return;
  }
  const info = INSTRUMENTS[kind === "block" ? inst || "console" : kind] || INSTRUMENTS.levers, top = y + pad;
  if (text) {
    const glyph = { permission: G.EXCL, question: G.QUEST }[kind] ?? info.glyph, ink = lit ? "black" : b.needsYou ? "yellow" : info.color;
    ctx.drawImage(drawer.atlas.get(ink) || drawer.atlas.get("white"), glyph * 8, 0, 8, 8, left, top, icon, icon);
    if (kind === "block") ctx.drawImage(drawer.atlas.get("red"), G.X_UP * 8, 0, 8, 8, left, top, icon, icon);
  } else {
    drawer._spr(ctx, { permission: "padlock", question: "quest_mark" }[kind] || info.sprite, 0, left, top, icon);
    if (kind === "block") drawer._spr(ctx, "refused_x", 0, left, top, icon);
  }
}
