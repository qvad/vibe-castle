// Three blows of a smith's hammer stamp a new name into the board.
import { PAL } from "./palette.js";

const DEFAULT_FIRST = 420, DEFAULT_BEAT = 760;
const clamp = n => Math.min(1, Math.max(0, n));

export function forgeName(ctx, r, sign, parts, old, letter, ms, text, opts = null) {
  const FIRST = opts?.first ?? DEFAULT_FIRST, BEAT = opts?.beat ?? DEFAULT_BEAT;
  const [[name, ink], news] = parts, n = Math.max(old.length, name.length);
  const center = s => s.padStart(s.length + Math.floor((n - s.length) / 2)).padEnd(n);
  const before = center(old), after = center(name);
  // Open the frame for a longer name, then draw it in again if the new name was shorter.
  const extra = Math.abs(old.length - name.length);
  const closeAt = FIRST + BEAT * 2.75;
  const closed = old.length < name.length ? clamp(1 - ms / FIRST) : clamp((ms - closeAt) / Math.max(280, BEAT * 0.6));
  const trim = Math.min(extra, 2 * Math.round(extra * closed / 2));   // take a space from both ends together
  const spread = BEAT * 0.55;
  parts.length = 0;
  for (let i = Math.floor(trim / 2); i < n - Math.ceil(trim / 2); i++) {
    const pos = (i + .5) * 3 / n, hit = Math.floor(pos);
    const age = ms - FIRST - hit * BEAT - Math.abs(pos - hit - .5) * spread;
    const colour = age < 0 ? "gray" : age < 140 ? "white" : age < 340 ? "yellow" : age < 620 ? "orange" : ink;
    const ch = age < 0 ? before[i] : after[i];
    const last = parts.at(-1);
    if (last && last[1] === colour) last[0] += ch;
    else parts.push([ch, colour]);
  }
  parts.push(news);

  const u = letter / 8, t = r.tile, x = sign.cx * t - r.camX - news[0].length * letter / 2;
  const y = sign.y * t - r.camY + (text ? 0 : (t - 2 * letter) / 2);
  const strike = i => Math.round(x + (i - 1) * n * letter / 3);
  const block = (col, dx, dy, w, h) => {
    ctx.fillStyle = PAL[col];
    ctx.fillRect(Math.round(dx) * u, Math.round(dy) * u, w * u, h * u);
  };
  ctx.save();
  ctx.translate(0, y);
  const beat = (ms - FIRST) / BEAT, i = Math.floor(beat), f = beat - i;
  if (i >= 0 && i < 3) {
    const at = strike(i) / u;
    // The flash breaks into a fan of square embers that fall back behind the board.
    if (f < .28) {
      block("orange", at - 12, -3, 24, 3);
      block("yellow", at - 9, -4, 18, 4);
      block("white", at - 6, -5, 12, 5);
    }
    for (let j = -6; j <= 6; j++) {
      const rise = 38 + (j * j * 7 + i * 3 + j) % 23;
      const dx = at + j * f * 6.5, dy = f * (60 * f - rise);
      if (dy >= 0) continue;
      if (j % 3 === 0 && f > .15 && f < .62) {
        block("orange", dx - 1, dy, 3, 1);
        block("yellow", dx, dy - 2, 1, 5);
      }
      block(f < .5 ? "white" : f < .72 ? "yellow" : "orange", dx, dy, 1, 1);
    }
  }

  if (beat < 2.75) {
    const lift = beat < 0 ? clamp((ms / FIRST)) * 0.65 : 4 * f * (1 - f);
    const travel = beat < 0 ? 0 : clamp((f - .12) / .76);
    const at = strike(Math.max(0, Math.min(2, (beat < 0 ? 0 : i) + travel * travel * (3 - 2 * travel))));
    ctx.translate(at, -Math.round(13 * lift) * u);
    ctx.globalAlpha = Math.min(clamp(ms / 180), clamp((2.75 - beat) * 3));
    ctx.rotate(lift * .85);
    // Iron head with polished edges, a brass pin and a leather grip.
    block("black", 2, -8, 14, 5);
    block("dred", 3, -7, 12, 3);
    block("orange", 5, -7, 9, 1);
    for (const grip of [6, 13]) block("yellow", grip, -7, 1, 3);
    block("black", -4, -11, 9, 11);
    block("dgray", -3, -10, 7, 9);
    block("gray", -3, -10, 6, 7);
    block("white", -3, -10, 6, 1);
    block("white", -3, -9, 1, 5);
    block("dyellow", -1, -7, 3, 3);
    block("yellow", -1, -7, 2, 2);
    block("gray", -3, -2, 7, 1);
  }
  ctx.restore();
}
