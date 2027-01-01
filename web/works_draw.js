// Live drawing of the works beside the brook in both graphics and text looks.
import { whenLost } from "./bake.js";
import { G, PAL } from "./palette.js";
import { healthLine, healthView } from "./health.js";
import { nextTask, textBoard } from "./surface.js";
import { CHIMNEYS, MILL_WHEEL, SMELTER, createWorksAnim, smelterSlots, stepWorksAnim } from "./works.js";

const WHEEL_FRAMES = 48;
const animState = createWorksAnim();
let wheelStrip = null;
whenLost(() => { wheelStrip = null; });

// Pre-bake crisp 48x48 DB16 water-wheel frames once so per-frame cost is one drawImage.
function getWheelStrip() {
  if (wheelStrip) return wheelStrip;
  const c = document.createElement("canvas");
  c.width = 48 * WHEEL_FRAMES;
  c.height = 48;
  const ctx = c.getContext("2d");
  const img = ctx.createImageData(c.width, 48);
  const d = img.data;
  const rgb = {
    k: [0x14, 0x0c, 0x1c], n: [0x85, 0x4c, 0x30], o: [0xd2, 0x7d, 0x2c],
    y: [0xda, 0xd4, 0x5e], d: [0x4e, 0x4a, 0x4e], s: [0x85, 0x95, 0xa1],
  };
  const put = (fx, x, y, col) => {
    if (x < 0 || x >= 48 || y < 0 || y >= 48) return;
    const i = (y * c.width + fx * 48 + x) * 4, v = rgb[col];
    d[i] = v[0]; d[i + 1] = v[1]; d[i + 2] = v[2]; d[i + 3] = 255;
    // The lower third is seen through the same water as the passing ripples.
    if (y >= 32) {
      const shade = col === "k" ? [20, 12, 28] : col === "n" ? [48, 52, 109] : [89, 125, 206];
      for (let j = 0; j < 3; j++) d[i + j] = (v[j] + 2 * shade[j]) / 3;
      d[i + 3] = 200;
    }
  };
  for (let f = 0; f < WHEEL_FRAMES; f++) {
    const a0 = (f / WHEEL_FRAMES) * Math.PI * 2;
    const mask = new Uint8Array(48 * 48); // 0 empty, 1 wood-dark, 2 wood-lit, 3 iron, 4 brass, 5 iron rim
    const set = (x, y, v) => {
      if (x >= 1 && x < 47 && y >= 1 && y < 47) mask[y * 48 + x] = v;
    };
    // Circular rim + 8 spokes + protruding paddles
    for (let y = 1; y < 47; y++) {
      for (let x = 1; x < 47; x++) {
        const dx = x - 23.5, dy = y - 23.5, r = Math.hypot(dx, dy);
        if (r >= 15.2 && r <= 19.6) {
          set(x, y, r > 18.4 ? 5 : dx + dy < 0 ? 2 : 1);
        } else if (r <= 4.8) {
          set(x, y, r <= 2.2 ? 3 : r > 3.5 ? 5 : 4);
        }
      }
    }
    for (let s = 0; s < 8; s++) {
      const a = a0 + (s * Math.PI) / 4, ca = Math.cos(a), sa = Math.sin(a);
      const px = -sa, py = ca;
      // Opposite iron bands make the turn legible even while one is submerged.
      for (let t = 4.5; t <= 16.5; t += 0.6) {
        for (let w = -1; w <= 1; w++) {
          const x = Math.round(23.5 + ca * t + px * w), y = Math.round(23.5 + sa * t + py * w);
          set(x, y, s % 4 === 0 && t > 8 && t < 13 ? 3 : (w < 0 ? 2 : 1));
        }
      }
      // Paddle bucket outside the rim
      for (let t = 18.5; t <= 22.5; t += 0.6) {
        for (let w = -3; w <= 3; w++) {
          const x = Math.round(23.5 + ca * t + px * w), y = Math.round(23.5 + sa * t + py * w);
          set(x, y, t > 21 ? 2 : 1);
        }
      }
      const boltX = Math.round(23 + ca * 17), boltY = Math.round(23 + sa * 17);
      for (const dx of [0, 1]) for (const dy of [0, 1]) set(boltX + dx, boltY + dy, 4);
    }
    // 1 px DB16 dark outline around every non-empty pixel
    for (let y = 0; y < 48; y++) {
      for (let x = 0; x < 48; x++) {
        if (mask[y * 48 + x]) continue;
        if (mask[(y - 1) * 48 + x] || mask[(y + 1) * 48 + x] || mask[y * 48 + x - 1] || mask[y * 48 + x + 1]) {
          put(f, x, y, "k");
        }
      }
    }
    const map = [null, "n", "o", "s", "y", "d"];
    for (let y = 0; y < 48; y++) {
      for (let x = 0; x < 48; x++) {
        const v = mask[y * 48 + x];
        if (v) put(f, x, y, map[v]);
      }
    }
  }
  ctx.putImageData(img, 0, 0);
  wheelStrip = c;
  return c;
}

// Smooth forge glow RGB stops: dark embers -> deep red -> orange -> yellow -> white-hot.
const GLOW_STOPS = [
  [0x1a, 0x10, 0x1e], [0x9b, 0x3a, 0x34], [0xd0, 0x46, 0x48],
  [0xd2, 0x7d, 0x2c], [0xda, 0xd4, 0x5e], [0xde, 0xee, 0xd6],
];

function lerpGlow(u) {
  const s = Math.max(0, Math.min(1, u)) * (GLOW_STOPS.length - 1);
  const i = Math.min(GLOW_STOPS.length - 2, Math.floor(s)), f = s - i;
  const a = GLOW_STOPS[i], b = GLOW_STOPS[i + 1];
  const r = Math.round(a[0] + (b[0] - a[0]) * f);
  const g = Math.round(a[1] + (b[1] - a[1]) * f);
  const bl = Math.round(a[2] + (b[2] - a[2]) * f);
  return `rgb(${r},${g},${bl})`;
}

function worksBanners(view, t) {
  if (view === undefined) return [];
  const boards = [[t < 16 ? 53.1 : 51.1, 2, 5, [["CPU ", "gray"], [view?.cpu.text ?? "?", "white"]]]];
  if (view?.ram) boards.push([58, 5, 6, [["RAM ", "gray"], [view.ram.text, view.ram.color]]]);
  const gpu = healthLine(view, 3).find(item => item.name.includes("GPU"));
  if (gpu && view.gpus.length <= 3) gpu.text = view.gpus.map(g => g.asleep ? "z" : g.text).join(" ");
  if (gpu) boards.push([73.5, 4, 18, [[gpu.name + " ", "gray"], [gpu.text, gpu.color]]]);
  if (view?.vram) boards.push([73.5, 9, 14, [["VRAM ", "gray"], [view.vram.text, view.vram.color]]]);
  return boards;
}

function visible({ tile, camX, camY, viewW }) {
  return 83 * tile > camX && 45 * tile < camX + viewW && 10 * tile > camY;
}

const BOARD_WIDTHS = new Map();

/** What fits on a board of so many pixels, and how wide that is. */
function fitBoard(ctx, parts, fs, max) {
  ctx.font = fs + "px Fort, monospace";
  const width = (s, picture) => picture ? fs : ctx.measureText(s).width;
  let text = parts.map(([s]) => s).join("");
  if (width(text) > max && !parts.some(p => p[2])) {
    while (text.length && width(text + "…") > max) text = text.slice(0, -1);
    parts = [[text + "…", parts[0][1]]];
  }
  const widths = parts.map(([s, , picture]) => width(s, picture));
  return { parts, widths, tw: Math.round(widths.reduce((sum, w) => sum + w, 0)) };
}

/** A board whose left upper corner is at lx, py. */
function paintBoard(ctx, drawer, { parts, widths, w }, lx, py, u, fs, beam) {
  ctx.font = fs + "px Fort, monospace";
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
  if (beam) {
    ctx.fillStyle = "#140c1c"; ctx.fillRect(lx - 2 * u, py - 2 * u, w + 4 * u, 5 * u);
    ctx.fillStyle = "#854c30"; ctx.fillRect(lx - u, py - u, w + 2 * u, 2 * u);
  }
  ctx.fillStyle = "#140c1c"; ctx.fillRect(lx, py, w, fs);
  ctx.fillStyle = "#854c30";
  for (const sy of [py, py + fs - u]) ctx.fillRect(lx + u, sy, w - 2 * u, u);
  for (const sx of [lx + u, lx + w - 4 * u]) {
    ctx.fillRect(sx, py, 3 * u, fs);
    ctx.fillStyle = "#140c1c"; ctx.fillRect(sx, py - 2 * u, 3 * u, 6 * u);
    ctx.fillStyle = "#8595a1"; ctx.fillRect(sx + u, py - u, u, 4 * u);
    ctx.fillStyle = "#d2aa99"; ctx.fillRect(sx + u, py + fs - 4 * u, u, u);
    ctx.fillStyle = "#854c30";
  }
  let sx = lx + 6 * u;
  parts.forEach(([s, col, picture], i) => {
    ctx.fillStyle = PAL[col];
    if (picture) drawer.big(ctx, picture, 0, sx, py, fs / 16);
    else ctx.fillText(s, sx, py + fs / 2 + fs / 16);
    sx += widths[i];
  });
}

const fontReady = () => typeof document === "undefined" || !document.fonts || document.fonts.status === "loaded";

// Leave room for a hook at either end, including at the smallest zoom.
// A part of a board is [text, colour], or [glyph, colour, sprite] for a picture.
export function drawBoard(ctx, drawer, r, x, y, span, parts) {
  const { tile: t, camX, camY, viewW } = r;
  const u = Math.floor(t / 16), fs = t >= 32 ? 32 : 16;
  const cx = x * t - camX, top = y * t - camY + Math.floor((t - fs) / 2);
  if (cx + span * t / 2 < 0 || cx - span * t / 2 > viewW || top + fs < 0) return;

  const keep = u > 0 && drawer.ready && fontReady(), max = u ? span * t - 12 * u : viewW;   // seen from far away, a board is as wide as its words
  let key = `board|${t}|${span}|${y === 6 ? 1 : 0}`;
  for (const p of parts) key += `|${p[0]}:${p[1]}:${p[2] || ""}`;
  let fit = keep ? BOARD_WIDTHS.get(key) : null;
  if (!fit) {
    ctx.save();
    fit = fitBoard(ctx, parts, fs, max);
    ctx.restore();
    fit.w = fit.tw + 12 * u;
    if (keep) {
      if (BOARD_WIDTHS.size >= 256) BOARD_WIDTHS.clear();
      BOARD_WIDTHS.set(key, fit);
    }
  }
  const { w } = fit, lx = Math.round(cx - w / 2), py = Math.round(top), beam = y === 6 && w > 9 * t;
  if (keep && drawer.bake) {
    if (!drawer.bake.put(ctx, key, lx, py)) drawer.bake.make(ctx, key, lx, py, -2 * u, -2 * u, w + 4 * u, fs + 2 * u, g => {
      g.save();
      paintBoard(g, drawer, fit, 0, 0, u, fs, beam);
      g.restore();
    }, true);
    return;
  }
  ctx.save();
  paintBoard(ctx, drawer, fit, lx, top, u, fs, beam);
  ctx.restore();
}

function magmaCase(ctx, px, py, w, h, u) {
  const pad = u * 3;
  ctx.fillStyle = "#140c1c";
  ctx.fillRect(px, py, w, h);
  ctx.fillStyle = "#4e4a4e";
  ctx.fillRect(px, py, pad, h);
  ctx.fillRect(px + w - pad, py, pad, h);
  ctx.fillRect(px, py, w, pad);
  ctx.fillRect(px, py + h - pad, w, pad);
}

function drawMagmaGfx(ctx, px, py, w, h, magma, u) {
  const pad = u * 3;
  const iw = Math.max(2, w - pad * 2), ih = Math.max(2, h - pad * 2);
  const fillH = Math.round(magma * ih);
  if (fillH <= 0) return;
  const fy = py + pad + ih - fillH;
  ctx.fillStyle = "#9b3a34";
  ctx.fillRect(px + pad, fy, iw, fillH);
  const midH = Math.max(1, Math.round(fillH * 0.65));
  ctx.fillStyle = "#d27d2c";
  ctx.fillRect(px + pad, fy, iw, midH);
  const crestH = Math.max(1, Math.min(fillH, Math.round(u * 2)));
  ctx.fillStyle = "#dad45e";
  ctx.fillRect(px + pad, fy, iw, crestH);
}

function mouthFrame(ctx, px, py, w, h, u) {
  ctx.fillStyle = "#140c1c";
  ctx.fillRect(px, py, w, h);
  const border = 3 * u;
  ctx.fillStyle = "#4e4a4e";
  ctx.fillRect(px, py, w, border);
  ctx.fillRect(px, py, border, h);
  ctx.fillRect(px + w - border, py, border, h);
  for (let j = 0; j < h; j += 8 * u) {
    ctx.fillStyle = "#757161";
    for (const x of [px, px + w - border]) ctx.fillRect(x, py + j, border, 6 * u);
  }
}

const burns = (card, glow) => !card.asleep && card.load != null && glow > 0.01;

/** What lies over the fire: the grate, and the round corners above it. */
function mouthGrate(ctx, px, py, w, h, u, fire) {
  const border = 3 * u, ix = px + border, iy = py + border, iw = Math.max(2, w - border * 2), ih = Math.max(2, h - border * 2);
  // Iron grate bars along the bottom hearth sill when wide enough
  if (fire && iw >= 10) {
    ctx.fillStyle = "#140c1c";
    const barH = Math.max(2, Math.round(ih * 0.22));
    for (let gx = ix + 2 * u; gx < ix + iw - u; gx += 4 * u) {
      ctx.fillRect(gx, iy + ih - barH, Math.max(1, Math.round(u)), barH);
    }
  }
  for (let j = 0; j < 4; j++) {
    const span = Math.min(Math.floor(iw / 4), (4 - j) * u * 2);
    for (const x of [ix, ix + iw - span]) {
      ctx.fillStyle = "#4e4a4e"; ctx.fillRect(x, iy + j * 2 * u, span, 2 * u);
      ctx.fillStyle = "#757161"; ctx.fillRect(x, iy + j * 2 * u, span, u);
    }
  }
}

function drawMouthGfx(ctx, px, py, w, h, card, glow, u, breath) {
  const border = 3 * u, ix = px + border, iy = py + border, iw = Math.max(2, w - border * 2), ih = Math.max(2, h - border * 2);
  if (card.asleep || card.load == null) {
    ctx.fillStyle = "#140c1c";
    ctx.fillRect(ix, iy, iw, ih);
    const fs = iw >= 32 && ih >= 48 ? 32 : 16;
    ctx.font = `${fs}px Fort, monospace`;
    ctx.textBaseline = "middle";
    ctx.textAlign = "center";
    ctx.fillStyle = PAL.gray;
    ctx.fillText(card.asleep ? "z" : "?", ix + iw / 2, iy + ih / 2 + 1);
    ctx.textAlign = "left";
  } else {
    // Dark hearth recess; glow rises smoothly with load. Zero load has dark embers and no fire.
    ctx.fillStyle = glow > 0.01 ? lerpGlow(glow * 0.45) : "#1a101e";
    ctx.fillRect(ix, iy, iw, ih);
    if (glow > 0.01) {
      const g = Math.max(0.02, Math.min(1, glow + breath));
      const m1 = Math.max(1, Math.round(Math.min(iw, ih) * 0.16));
      ctx.fillStyle = lerpGlow(g * 0.78);
      ctx.fillRect(ix + m1, iy + m1, Math.max(1, iw - m1 * 2), Math.max(1, ih - m1 * 2));
      const m2 = Math.max(m1 + 1, Math.round(Math.min(iw, ih) * 0.30));
      if (iw > m2 * 2 && ih > m2 * 2) {
        ctx.fillStyle = lerpGlow(g);
        ctx.fillRect(ix + m2, iy + m2, iw - m2 * 2, ih - m2 * 2);
      }
      // Tongues of fire break up the straight edge of the hot centre.
      for (let j = 0; j < 5; j++) {
        const fx = ix + Math.floor((j + 1) * iw / 6 - u);
        const height = Math.round(ih * (.14 + .12 * Math.sin(j * 7 + 25 * breath)));
        ctx.fillStyle = lerpGlow(g * (j % 2 ? .82 : .94));
        ctx.fillRect(fx, iy + Math.floor(ih * .65) - height, u * 2, height);
      }
    } else {
      // Unlit embers at 0%
      ctx.fillStyle = "#2b1c26";
      ctx.fillRect(ix + Math.round(iw * 0.25), iy + Math.round(ih * 0.65), Math.max(2, Math.round(iw * 0.5)), Math.max(1, Math.round(u * 2)));
    }
  }
}

export function drawWorksTiles(ctx, drawer, r, nowMs, slowMs = nowMs) {
  const { world, sim, tile: t, camX, camY, reducedMotion } = r;
  if (!world.works || !visible(r)) return;
  const view = healthView(sim.health);
  stepWorksAnim(animState, view, nowMs, reducedMotion);
  const u = t / 16;

  const wx = MILL_WHEEL.x * t - camX, wy = MILL_WHEEL.y * t - camY;
  const frame = Math.floor(animState.wheelAngle / (Math.PI * 2) * WHEEL_FRAMES) % WHEEL_FRAMES;
  ctx.drawImage(getWheelStrip(), frame * 48, 0, 48, 48, wx, wy, 3 * t, 3 * t);
  const speed = animState.wheelSpeed;
  const tick = reducedMotion ? 0 : Math.floor(animState.wheelAngle * 180 / (2 * Math.PI));
  ctx.fillStyle = "#6dc2ca";
  for (let i = 0; i < 5; i++) {
    const x = (i * 9 + 45 - tick % 45) % 45;
    ctx.fillRect(wx + x * u, wy + (32 + i % 2) * u, 6 * u, u);
  }
  ctx.fillStyle = "#deeed6";
  for (let i = 0; i < Math.ceil(speed * 14); i++) {
    const age = (tick + i * 7) % 15;
    const h = Math.round(age * (14 - age) * (0.05 + speed * 0.08));
    ctx.fillRect(wx + (7 - age + i % 4) * u, wy + (33 - h + i % 3) * u, 2 * u, u);
  }
  if (view?.gpus.some(g => g.load > .05)) for (const x of CHIMNEYS) {
    for (let i = 0; i < 3; i++) {
      const dy = 1 + ((reducedMotion ? 0 : Math.floor(nowMs / 120)) + x + i * 6) % 18;
      ctx.fillStyle = i % 2 ? "#8595a1" : "#4e4a4e";
      ctx.globalAlpha = .85 - dy * .035;
      ctx.fillRect(x * t - camX + (6 - Math.floor(dy / 3)) * u, 3 * t - camY - dy * u, (4 + i) * u, 3 * u);
    }
    ctx.globalAlpha = 1;
  }

  // 2. Cistern: water rising inside x=56..61, y=6..8 + intake trickle from spout at (61, 5).
  const cx = Math.round(56 * t - camX), cy = Math.round(6 * t - camY), cw = 6 * t, ch = 3 * t;
  const fillH = Math.round(animState.ram * ch);
  if (fillH > 0) {
    const fy = cy + ch - fillH;
    ctx.fillStyle = "#30346d";
    ctx.fillRect(cx, fy, cw, fillH);
    ctx.fillStyle = "#597dce";
    ctx.fillRect(cx, fy, cw, Math.max(1, Math.round(fillH * 0.55)));
    ctx.fillStyle = "#6dc2ca";
    ctx.fillRect(cx, fy, cw, Math.max(1, Math.round(u * 2)));
    const wave = reducedMotion ? 0 : Math.floor(nowMs / 480) % 4;
    ctx.fillStyle = "#deeed6";
    for (let k = 0; k < 3; k++) {
      ctx.fillRect(cx + Math.round((6 + ((k * 30 + wave * 6) % 82)) * u), fy, Math.max(2, Math.round(6 * u)), Math.max(1, Math.round(u)));
    }
  }
  // Subtle depth ticks on the inner left wall (25%, 50%, 75%)
  ctx.fillStyle = "#757161";
  for (const frac of [0.25, 0.5, 0.75]) {
    ctx.fillRect(cx, cy + Math.round(ch * frac), Math.max(2, Math.round(3 * u)), Math.max(1, Math.round(u)));
  }
  // Spout trickle when the computer is reporting RAM
  if (view && view.ram) {
    const sx = Math.round(61 * t - camX + 6 * u), sy = cy;
    const dropH = Math.max(2, ch - fillH + Math.round(2 * u));
    ctx.fillStyle = "#6dc2ca";
    ctx.fillRect(sx, sy, 4 * u, Math.min(ch, dropH));
    ctx.fillStyle = "#deeed6";
    ctx.fillRect(sx + u, sy, u, Math.min(ch, dropH));
  }

  // 3. Smelter hall: furnace mouths and magma gauges inside x=64..82, y=5..8.
  const gpus = view && view.gpus ? view.gpus : [];
  const layout = smelterSlots(gpus.length);
  const hallX = Math.round(SMELTER.x * t - camX), hallY = Math.round(5 * t - camY), { bake } = drawer;
  /** A picture of the whole smelter. paint(g) has its zero point at the upper left corner. */
  const sheet = (key, paint) => {
    if (!bake.put(ctx, key, hallX, hallY)) bake.make(ctx, key, hallX, hallY, 0, 0, SMELTER.w * t, 4 * t, paint);
  };
  if (layout.shown === 0) {
    // Closed dark hall when 0 cards or offline/replay
    sheet("smelter", g => {
      for (let x = 0; x < SMELTER.w; x++) for (let y = 0; y < 4; y++) drawer._spr(g, y === 1 || y === 2 ? "smelter_shutter" : "smelter_pier", 0, x * t, y * t, t);
    });
  } else {
    const places = layout.slots.map(({ x, w }) => ({ x: (x - SMELTER.x) * t, w, mouth: w >= 2 ? (w - 1) * t : t, high: w >= 2 ? 4 * t : 2 * t }));
    const fires = layout.slots.map((_, i) => burns(gpus[i], animState.cards[i]?.glow || 0) ? 1 : 0), cards = gpus.length;
    sheet(`smelter|${cards}`, g => {
      const used = new Set();
      layout.slots.forEach((s) => { for (let x = s.x; x < s.x + s.w; x++) used.add(x - SMELTER.x); });
      for (let x = 0; x < SMELTER.w; x++) if (!used.has(x)) for (let y = 0; y < 4; y++) drawer._spr(g, "smelter_pier", 0, x * t, y * t, t);
      places.forEach(({ x, w, mouth, high }, i) => {
        mouthFrame(g, x, 0, mouth, high, u);
        if (w >= 2) magmaCase(g, x + mouth, 0, t, 4 * t, u);
        else magmaCase(g, x, high, t, 2 * t, u);
        if (i && layout.slots[i - 1].x + layout.slots[i - 1].w === layout.slots[i].x) { g.fillStyle = "#140c1c"; g.fillRect(x - u, 0, 2 * u, 4 * t); }   // no pier fits between them
      });
    });
    places.forEach(({ x, w, mouth, high }, i) => {
      const animC = animState.cards[i] || { glow: 0, magma: 0 }, bx = hallX + x;
      const breath = reducedMotion ? 0 : Math.sin(slowMs / 480 + layout.slots[i].x) * 0.04;
      drawMouthGfx(ctx, bx, hallY, mouth, high, gpus[i], animC.glow, u, breath);
      if (w >= 2) drawMagmaGfx(ctx, bx + mouth, hallY, t, 4 * t, animC.magma, u);
      else drawMagmaGfx(ctx, bx, hallY + high, t, 2 * t, animC.magma, u);
    });
    sheet(`grates|${cards}|${fires.join("")}`, g => places.forEach(({ x, mouth, high }, i) => mouthGrate(g, x, 0, mouth, high, u, fires[i])));
    if (layout.extra > 0) {
      const ex = Math.round(81 * t - camX), ey = Math.round(6 * t - camY);
      ctx.fillStyle = "#140c1c";
      ctx.fillRect(ex + 1, ey, 2 * t - 2, 2 * t);
      ctx.font = `${t >= 32 ? 32 : 16}px Fort, monospace`;
      ctx.textBaseline = "middle";
      ctx.textAlign = "center";
      ctx.fillStyle = PAL.white;
      ctx.fillText(`+${layout.extra}`, ex + t, ey + t);
      ctx.textAlign = "left";
    }
  }

  for (const board of worksBanners(view, t)) drawBoard(ctx, drawer, r, ...board);
}

// ---- Text look (CP437 glyphs) ----
const WHEEL_PHASES = [
  [[G.SLASH, G.V1, G.BSLASH], [G.H1, G.GEAR, G.H1], [G.BSLASH, G.V1, G.SLASH]],
  [[G.H1, G.SLASH, G.V1],     [G.V1, G.GEAR, G.V1], [G.V1, G.SLASH, G.H1]],
  [[G.BSLASH, G.H1, G.SLASH], [G.V1, G.GEAR, G.V1], [G.SLASH, G.H1, G.BSLASH]],
  [[G.V1, G.BSLASH, G.H1],    [G.H1, G.GEAR, G.H1], [G.H1, G.BSLASH, G.V1]],
];

function glowText(card, glow) {
  if (card.asleep) return { bg: "black", fg: "gray", gl: 122 };
  if (card.load == null) return { bg: "black", fg: "gray", gl: G.QUEST };
  if (glow <= 0.01) return { bg: "black", fg: "dgray", gl: G.SHADE1 };
  if (glow <= 0.25) return { bg: "black", fg: "dred", gl: G.SHADE2 };
  if (glow <= 0.50) return { bg: "dred", fg: "red", gl: G.SHADE2 };
  if (glow <= 0.75) return { bg: "dred", fg: "orange", gl: G.SHADE3 };
  if (glow <= 0.92) return { bg: "orange", fg: "yellow", gl: G.SHADE3 };
  return { bg: "yellow", fg: "white", gl: G.BLOCK };
}

export function drawWorksText(ctx, drawer, r, nowMs) {
  const { world, sim, tile: t, camX, camY, viewW, viewH, reducedMotion } = r;
  if (!world.towers || camY >= 13 * t) return;
  const cell = (tx, ty, bg, fg, gl) => {
    const px = Math.round(tx * t - camX), py = Math.round(ty * t - camY);
    if (px + t < 0 || py + t < 0 || px >= viewW || py >= viewH) return;
    if (bg) { ctx.fillStyle = PAL[bg] || bg; ctx.fillRect(px, py, t, t); }
    if (gl && gl !== G.SPACE) ctx.drawImage(drawer.atlas.get(fg) || drawer.atlas.get("white"), gl * 8, 0, 8, 8, px, py, t, t);
  };

  // The text drawer has just painted the current, including the tiles under the deck.
  for (let y = 4; y <= 5; y++) for (let x = 40; x <= 43; x++) {
    cell(x, y, "black", "dyellow", world.glyph[world.idx(x, y)]);
  }
  const car = sim.caravanPosition();
  const board = (...args) => textBoard(ctx, drawer, r, ...args);
  if (car) board(29.5, t === 8 ? 8 : 6, 14, [[nextTask(car), "yellow"]]);
  board(42, 9, 8, [[document.title.toUpperCase(), "yellow"]]);
  if (!world.works || !visible(r)) return;
  const view = healthView(sim.health);
  stepWorksAnim(animState, view, nowMs, reducedMotion);

  if (view?.gpus.some(g => g.load > .05)) for (const x of CHIMNEYS) {
    cell(x, 2, "black", "gray", reducedMotion || Math.floor(nowMs / 480) % 2 ? G.TICK : G.COMMA);
  }

  // 1. Mill wheel (3x3 CP437 rotating spokes) + axle connecting into the house
  const phase = WHEEL_PHASES[Math.floor((animState.wheelAngle / (Math.PI * 2)) * 8) % 4];
  for (let dy = 0; dy < 3; dy++) {
    for (let dx = 0; dx < 3; dx++) {
      const hub = dx === 1 && dy === 1;
      cell(MILL_WHEEL.x + dx, MILL_WHEEL.y + dy, dy === 2 ? "dblue" : "black", hub ? "yellow" : dy === 2 ? "cyan" : "orange", phase[dy][dx]);
    }
  }


  // 2. Cistern water (6x3 interior = 6 half-row steps)
  const steps = Math.round(animState.ram * 6);
  for (let row = 0; row < 3; row++) {
    const ty = 8 - row, fullAt = (row + 1) * 2, halfAt = row * 2 + 1;
    for (let tx = 56; tx <= 61; tx++) {
      if (steps >= fullAt) {
        const top = steps === fullAt;
        cell(tx, ty, "dblue", top ? "cyan" : "blue", G.WATER);
      } else if (steps === halfAt) {
        cell(tx, ty, "black", "blue", G.LOWER);
      } else {
        cell(tx, ty, "black", "dgray", G.FDOT);
      }
    }
  }

  // 3. Smelter hall mouths & magma gauges
  const gpus = view && view.gpus ? view.gpus : [];
  const layout = smelterSlots(gpus.length);
  const drawMagmaCol = (tx, yTop, rows, magma) => {
    const mSteps = Math.round(magma * rows * 2);
    for (let r0 = 0; r0 < rows; r0++) {
      const ty = yTop + rows - 1 - r0, fullAt = (r0 + 1) * 2, halfAt = r0 * 2 + 1;
      if (mSteps >= fullAt) {
        const crest = mSteps === fullAt;
        cell(tx, ty, crest ? "orange" : "dred", crest ? "yellow" : "orange", crest ? G.SHADE2 : G.SHADE3);
      } else if (mSteps === halfAt) {
        cell(tx, ty, "black", "orange", G.LOWER);
      } else {
        cell(tx, ty, "black", "dgray", G.V1);
      }
    }
  };

  if (layout.shown === 0) {
    for (let y = 5; y <= 8; y++) for (let x = SMELTER.x; x < SMELTER.x + SMELTER.w; x++) cell(x, y, "black", "dgray", G.SHADE1);
  } else {
    for (let y = 5; y <= 8; y++) for (let x = SMELTER.x; x < SMELTER.x + SMELTER.w; x++) cell(x, y, "black", "dgray", G.V1);
    layout.slots.forEach((slot, i) => {
      const card = gpus[i], ac = animState.cards[i] || { glow: 0, magma: 0 };
      const st = glowText(card, ac.glow);
      if (slot.w >= 2) {
        const mw = slot.w - 1;
        for (let dx = 0; dx < mw; dx++) {
          cell(slot.x + dx, 5, "black", "gray", dx === 0 ? G.TL1 : dx === mw - 1 ? G.TR1 : G.H1);
          for (let y = 6; y <= 8; y++) {
            const center = dx === Math.floor(mw / 2) && y === 7;
            if (card.asleep || card.load == null) {
              cell(slot.x + dx, y, st.bg, st.fg, center ? st.gl : G.SPACE);
            } else if (mw >= 3 && ac.glow > 0.92 && !center) {
              cell(slot.x + dx, y, "orange", "yellow", G.SHADE3);
            } else {
              cell(slot.x + dx, y, st.bg, st.fg, st.gl);
            }
          }
        }
        drawMagmaCol(slot.x + mw, 5, 4, ac.magma);
      } else {
        cell(slot.x, 5, st.bg, st.fg, st.gl);
        cell(slot.x, 6, st.bg, st.fg, (card.asleep || card.load == null) ? G.SPACE : st.gl);
        drawMagmaCol(slot.x, 7, 2, ac.magma);
      }
    });
    if (layout.extra > 0) {
      const s = `+${layout.extra}`, sx = Math.min(83 - s.length + 1, 81);
      for (let i = 0; i < s.length; i++) cell(sx + i, 6, "black", "white", s.charCodeAt(i));
    }
  }

  for (const b of worksBanners(view, t)) board(...b);
}
