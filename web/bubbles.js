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
function tailCoords(it, bx, by, bw) {
  const x = clamp(Math.round(it.ax), bx + 6, bx + bw - 6), mid = it.ay + it.tile / 2;
  if (by + it.h <= it.top) return [x, by + it.h, it.ax, it.top];
  if (by >= it.ay + it.tile) return [x, by, it.ax, it.ay + it.tile];
  return bx > it.ax ? [bx, mid, it.ax + it.tile / 2, mid] : [bx + bw, mid, it.ax - it.tile / 2, mid];
}

const overlap = (ax, ay, aw, ah, bx, by, bw, bh) => {
  const ox = Math.min(ax + aw, bx + bw) - Math.max(ax, bx);
  if (ox <= 0) return 0;
  const oy = Math.min(ay + ah, by + bh) - Math.max(ay, by);
  return oy > 0 ? ox * oy : 0;
};

/** Gives every bubble the cheapest of its places. What lies under it costs most, then a long tail, then a move. */
export function placeBubbles(items, viewW, viewH, dwarfBoxes, signBoxes = []) {
  const placed = [], taken = [...dwarfBoxes, ...signBoxes];
  const order = [...items].sort((a, b) => a.prio - b.prio || Math.floor(a.ay / 120) - Math.floor(b.ay / 120) || a.ax - b.ax);
  const gapOf = h => (h >= 32 ? 8 : 5);
  for (const it of order) {
    const h = it.h, maxW = it.forms[0].w, gap = gapOf(h), topBase = it.top - gap - h, botBase = it.ay + it.tile + gap;
    const reachX = Math.max(maxW * 1.35, it.tile + gap + maxW) + 8;
    const reachTop = topBase - 2 * (h + 6) - 8, reachBot = botBase + 2 * (h + 6) + h + 8;
    const near = [];
    for (let i = 0; i < taken.length; i++) {
      const b = taken[i];
      if (Math.abs(b.x + b.w / 2 - it.ax) < b.w / 2 + maxW * 1.5 && Math.abs(b.y - it.ay) < h * 4 + it.tile) near.push(b);
    }
    const nearPlaced = [];
    for (let i = 0; i < placed.length; i++) {
      const p = placed[i];
      const sameRow = Math.abs(p.ay - it.ay) < it.tile;
      if (sameRow || (p.x + p.w >= it.ax - reachX && p.x <= it.ax + reachX && p.y + p.h >= reachTop && p.y <= reachBot)
          || (p.lx + p.lw >= it.ax - reachX && p.lx <= it.ax + reachX && p.ly + p.lh >= reachTop && p.ly <= reachBot)) {
        nearPlaced.push(p);
      }
    }
    let bestCost = Infinity, bestX = 0, bestY = 0, bestW = 0, bestSpot = 0, bestTail = null, bestForm = 0;
    const evalSpot = (sx, sy, w, less, spot) => {
      const x = Math.round(clamp(sx, 3, viewW - w - 3)), y = Math.round(clamp(sy, 3, viewH - h - 3));
      const tx1 = clamp(Math.round(it.ax), x + 6, x + w - 6);
      let ty1, tx2, ty2, lx1 = tx1;
      if (y + h <= it.top) { ty1 = y + h; tx2 = it.ax; ty2 = it.top; }
      else if (y >= it.ay + it.tile) { ty1 = y; tx2 = it.ax; ty2 = it.ay + it.tile; }
      else {
        const mid = it.ay + it.tile / 2;
        ty1 = ty2 = mid;
        if (x > it.ax) { lx1 = x; tx2 = it.ax + it.tile / 2; }
        else { lx1 = x + w; tx2 = it.ax - it.tile / 2; }
      }
      const lx = Math.min(lx1, tx2) - 2, ly = Math.min(ty1, ty2), lw = Math.abs(tx2 - lx1) + 4, lh = Math.abs(ty2 - ty1);
      let cost = lw + lh + 24 * less - (it.u.bubbleSpot === spot ? 10 : 0);
      if (cost >= bestCost) return;
      for (let i = 0; i < near.length; i++) {
        const b = near[i];
        const ov = overlap(x, y, w, h, b.x, b.y, b.w, b.h);
        if (ov) { cost += ov * 2; if (cost >= bestCost) return; }
      }
      const cx = x + w / 2;
      for (let i = 0; i < nearPlaced.length; i++) {
        const p = nearPlaced[i];
        const ov = overlap(x - 3, y - 3, w + 6, h + 6, p.x, p.y, p.w, p.h);
        if (ov) cost += ov * 4;
        if (overlap(lx, ly, lw, lh, p.x, p.y, p.w, p.h) || overlap(x, y, w, h, p.lx, p.ly, p.lw, p.lh)) cost += 90;
        if (Math.abs(p.ay - it.ay) < it.tile && (p.ax < it.ax) !== (p.cx < cx)) cost += 90;
        if (cost >= bestCost) return;
      }
      bestCost = cost; bestX = x; bestY = y; bestW = w; bestSpot = spot;
      bestTail = [lx1, ty1, tx2, ty2]; bestForm = less;
    };
    for (let less = 0; less < it.forms.length; less++) {
      if (24 * less - 10 >= bestCost) break;
      const form = it.forms[less], w = form.w;
      let n = 0;
      for (let s = 0; s < SHIFTS.length; s++) evalSpot(it.ax - w / 2 + SHIFTS[s] * w, topBase, w, less, n++);
      const sideY0 = it.ay + (it.tile - h) / 2, sideL = it.ax - it.tile / 2 - gap - w, sideR = it.ax + it.tile / 2 + gap;
      evalSpot(sideL, sideY0, w, less, n++);
      evalSpot(sideR, sideY0, w, less, n++);
      evalSpot(sideL, it.ay, w, less, n++);
      evalSpot(sideR, it.ay, w, less, n++);
      for (let s = 0; s < SHIFTS.length; s++) evalSpot(it.ax - w / 2 + SHIFTS[s] * w, botBase, w, less, n++);
      for (let storey = 1; storey <= 2; storey++) {
        const sy = topBase - storey * (h + 6);
        for (let s = 0; s < SHIFTS.length; s++) evalSpot(it.ax - w / 2 + SHIFTS[s] * w, sy, w, less, n++);
      }
      for (let storey = 1; storey <= 2; storey++) {
        const sy = botBase + storey * (h + 6);
        for (let s = 0; s < SHIFTS.length; s++) evalSpot(it.ax - w / 2 + SHIFTS[s] * w, sy, w, less, n++);
      }
    }
    const [tx1, ty1, tx2, ty2] = bestTail || tailCoords(it, bestX, bestY, bestW);
    it.u.bubbleSpot = bestSpot;
    placed.push(Object.assign(it, {
      cost: bestCost, x: bestX, y: bestY, w: bestW, cx: bestX + bestW / 2, spot: bestSpot,
      tail: [tx1, ty1, tx2, ty2],
      lx: Math.min(tx1, tx2) - 2, ly: Math.min(ty1, ty2), lw: Math.abs(tx2 - tx1) + 4, lh: Math.abs(ty2 - ty1),
      form: bestForm, label: it.forms[bestForm].label, size: it.forms[bestForm].size,
    }));
  }
  return placed;
}

const inputs = { old: [], now: [], placed: [] };

/** The places of the bubbles. While nobody moves and nothing new is said, they stay where they were in the last frame. */
function places(r, items, bodies, signs) {
  const { old, now } = inputs;
  now.length = 0;
  now.push(r.world, r.viewW, r.viewH, items.length);
  for (const it of items) {
    now.push(it.u.id, it.u.bubbleSpot, it.ax, it.ay, it.top, it.tile, it.prio, it.h);
    for (const f of it.forms) now.push(f.w);
  }
  for (const b of bodies) now.push(b.x, b.y, b.w, b.h);
  for (const b of signs) now.push(b.x, b.y, b.w, b.h);
  const same = old.length === now.length && now.every((v, i) => v === old[i]);
  inputs.old = now; inputs.now = old;
  if (!same) return inputs.placed = placeBubbles(items, r.viewW, r.viewH, bodies, signs);
  const fresh = new Map(items.map(it => [it.u.id, it]));
  return inputs.placed = inputs.placed.map(b => {
    const it = fresh.get(b.u.id), form = it.forms[b.form];
    return Object.assign(it, { cost: b.cost, x: b.x, y: b.y, w: b.w, cx: b.cx, spot: b.spot, form: b.form, tail: b.tail, lx: b.lx, ly: b.ly, lw: b.lw, lh: b.lh, label: form.label, size: form.size });
  });
}

/** Places and draws the bubbles. Leaves a list of them in r.lastBubbles. */
export function drawBubbles(ctx, drawer, r, nowMs, { items, bodies }, text) {
  const plates = platesOf(r), placed = places(r, items, bodies, [...collectSignBoxes(r), ...plates]);
  r.lastBubbles = placed.map(({ u, num, kind, label, size, x, y, w, h, ax, ay }) => ({ id: u.id, num, kind, label, size, x, y, w, h, ax, ay }));
  const lit = r.reducedMotion || Math.floor(nowMs / 480) % 2 === 0;
  ctx.globalAlpha = 1;
  ctx.font = "16px Fort, monospace";
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
  const bake = !text && (!document.fonts || document.fonts.status === "loaded") ? drawer.bake : null;
  for (const { num, x, y, w, h } of plates) {
    const key = `plate|${num}`, paint = g => {
      fontOf(g);
      frame(g, 0, 0, w, h, 1, PAL.gray, INK);
      letters(g, String(num), 3, h / 2 + 1, PAL.yellow);
    };
    stamp(ctx, bake, key, x, y, -1, -1, w + 2, h + 2, paint);
  }
  for (const b of placed) {
    b.needsYou = b.kind === "permission" || b.kind === "question";
    b.color = b.kind === "block" ? PAL.red : b.needsYou ? PAL.yellow : PAL[PROVIDER_COLOR[b.u.provider] || "gray"];
    drawTail(ctx, b);
  }
  for (const b of placed) {
    const light = b.needsYou && lit, { fill } = b, e = b.icon / 16;
    let quiet = false, dots = 0;
    if (b.kind === "think") {
      quiet = !b.u.job && r.sim.simTime - (b.u.last || b.u.since) >= 600000;
      dots = r.reducedMotion ? 3 : 1 + Math.floor(nowMs / 650) % 3;
    }
    const bar = fill && fill.pct != null ? Math.max(e, Math.round((b.w - 4 * e) * fill.share)) : -1;
    const key = `bubble|${b.w}|${b.h}|${b.kind}|${b.inst || ""}|${b.num ?? ""}|${b.label}|${b.size}|${b.color}|${light ? 1 : 0}|${bar}|${fill ? fill.color : ""}|${quiet ? 1 : 0}${dots}`;
    stamp(ctx, bake, key, b.x, b.y, -e, -e, b.w + 2 * e, b.h + 2 * e, g => { fontOf(g); drawBubble(g, drawer, b, light, bar, quiet, dots, text); });
  }
}

function fontOf(ctx) {
  ctx.font = "16px Fort, monospace";
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
}

function stamp(ctx, bake, key, x, y, ox, oy, w, h, paint) {
  if (bake) {
    if (!bake.put(ctx, key, x, y)) bake.make(ctx, key, x, y, ox, oy, w, h, paint);
    return;
  }
  ctx.translate(x, y);
  paint(ctx);
  ctx.translate(-x, -y);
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
  ctx.fillStyle = color;
  ctx.fillText(words, x, middle);
}

function drawBubble(ctx, drawer, b, lit, bar, quiet, dots, text) {
  const { w, h, kind, inst, num, label, size, fill, icon, color } = b, pad = icon / 8, e = pad / 2, middle = pad + icon / 2;
  frame(ctx, 0, 0, w, h, e, color, lit ? PAL.yellow : kind === "block" ? "#442434" : INK);

  let left = pad;
  if (num != null) {
    letters(ctx, String(num), left, middle + 1, lit ? INK : PAL.yellow);
    left += String(num).length * 8 + pad / 2;
  }
  if (label || size) {
    const right = left + icon + pad, rows = label && size ? icon / 4 : 0;
    if (label) letters(ctx, label, right, middle + 1 - rows, lit ? INK : PAL.white);
    if (size) letters(ctx, size, right, middle + 1 + rows, lit ? INK : PAL[fill.color]);
  }
  if (bar >= 0) {
    const low = h - 2 * pad + e;
    ctx.fillStyle = lit ? "#854c30" : PAL.dgray;
    ctx.fillRect(pad, low, w - 2 * pad, pad);
    ctx.fillStyle = PAL[fill.color === "white" ? "green" : fill.color];
    ctx.fillRect(pad, low, bar, pad);
  }
  if (kind === "think") {
    ctx.fillStyle = quiet ? PAL.yellow : PAL.white;
    for (let d = 0; d < dots; d++) ctx.fillRect(left + (2 + 5 * d) * e, middle - e, 3 * e, 3 * e);
    return;
  }
  const info = INSTRUMENTS[kind === "block" ? inst || "console" : kind] || INSTRUMENTS.levers, top = pad;
  if (text) {
    const glyph = { permission: G.EXCL, question: G.QUEST }[kind] ?? info.glyph, ink = lit ? "black" : b.needsYou ? "yellow" : info.color;
    ctx.drawImage(drawer.atlas.get(ink) || drawer.atlas.get("white"), glyph * 8, 0, 8, 8, left, top, icon, icon);
    if (kind === "block") ctx.drawImage(drawer.atlas.get("red"), G.X_UP * 8, 0, 8, 8, left, top, icon, icon);
  } else {
    drawer._spr(ctx, { permission: "padlock", question: "quest_mark" }[kind] || info.sprite, 0, left, top, icon);
    if (kind === "block") drawer._spr(ctx, "refused_x", 0, left, top, icon);
  }
}
