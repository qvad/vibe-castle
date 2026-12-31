// Occupied workstations. Positions are in the hall's original 16-pixel tiles.
import { PAL } from "./palette.js";

const readers = ["gemini", "local", "codex"];

function read(ctx, phase) {
  // A walnut lectern, two open pages and a leaf turning across the spine.
  ctx.fillStyle = "#160f1b";
  ctx.fillRect(-2, 10, 20, 9);
  ctx.fillStyle = "#854c30";
  ctx.fillRect(-1, 11, 18, 6);
  ctx.fillStyle = "#d39958";
  ctx.fillRect(-1, 11, 18, 1);
  ctx.fillStyle = "#f2d8a0";
  ctx.fillRect(1, 10, 6, 5);
  ctx.fillRect(8, 10, 6, 5);
  ctx.fillStyle = "#694238";
  for (const x of [2, 9]) for (const y of [11, 13]) ctx.fillRect(x, y, 4, 1);
  if (phase < 6) {
    ctx.fillStyle = "#fff6c8";
    ctx.fillRect(12 - phase * 2, 9 - Math.min(phase, 5 - phase), 2, 6);
  }
}

// The hammer turns about the smith's hand. Sparks fly from the anvil at contact.
function strike(ctx, phase, lit) {
  ctx.save();
  ctx.translate(13, 10);
  ctx.rotate(phase < 3 ? 0.92 - phase * 0.65 : -0.38 + (phase - 2) * 0.19);
  ctx.fillStyle = "#261728";
  ctx.fillRect(-2, -14, 4, 17);
  ctx.fillRect(-6, -15, 12, 7);
  ctx.fillStyle = "#d18a42";
  ctx.fillRect(-1, -11, 2, 13);
  ctx.fillStyle = "#8595a1";
  ctx.fillRect(-5, -14, 10, 5);
  ctx.fillStyle = PAL.white;
  ctx.fillRect(-5, -14, 10, 1);
  ctx.restore();
  if (lit && phase < 3) {
    for (let i = -2; i <= 2; i++) {
      ctx.fillStyle = phase ? PAL.orange : PAL.yellow;
      ctx.fillRect(23 + i * (phase + 1), 3 - (5 - Math.abs(i)) * phase, 2, 2);
    }
  }
}

export function drawCrew(ctx, drawer, plan, now, scale) {
  const { at, crew, desk, size } = plan;
  const here = (column, row, paint) => {
    ctx.save();
    ctx.translate(Math.round(16 * column) * scale, Math.round(16 * row) * scale);
    ctx.scale(scale, scale);
    paint();
    ctx.restore();
  };
  const dwarf = (kind, phase) => drawer.big(ctx, "dwarf_" + kind, phase & 1, 0, 0, 1);
  const tick = Math.floor(now / 120);
  if (crew.workers) here(desk + 1, 2, () => {
    dwarf("claude", tick >> 2);
    drawer.big(ctx, "desk_long", 0, -16, 10, 1);
    ctx.fillStyle = PAL.yellow;
    ctx.fillRect(-1, 10 - (tick & 1), 1, 2);
    // Write across the middle sheet, then return to the margin.
    ctx.fillStyle = "#fff1c9";
    const pen = 5 + (tick % 7);
    for (let i = 0; i < 5; i++) ctx.fillRect(pen + i, 16 - i, i === 2 ? 3 : 1, 1);
  });
  if (crew.workers >= 2) here(at.forge, 3, () => {
    dwarf("codex", tick >> 2);
    strike(ctx, tick % 9, size.fire !== "cold");
  });
  if (crew.workers >= 3) here(at.levers + 1, 3, () => {
    dwarf("local", tick >> 2);
    drawer.big(ctx, "inst_levers", 0, 9, 4 + (tick >> 1 & 1), 1);
  });
  let reader = 0;
  for (const [name, c, r] of plan.pieces) {
    if (name !== "armchair") continue;
    here(c + 0.5, r + 0.25, () => {
      // Brass finials and curved walnut arms frame the reader above the book.
      for (const dx of [-2, 15]) {
        ctx.fillStyle = "#241420";
        ctx.fillRect(dx, -1, 3, 12);
        ctx.fillStyle = "#a15732";
        ctx.fillRect(dx + 1, 0, 1, 11);
        ctx.fillStyle = "#ffd582";
        ctx.fillRect(dx, 0, 2, 2);
        ctx.fillRect(dx, 8, 3, 1);
      }
      dwarf(readers[reader], (tick + reader * 5) >> 2);
      read(ctx, (tick + reader * 8) % 23);
    });
    reader++;
  }
  // Fireflies gather in the garden as the hall settles for the night.
  if (crew.sleepers) here(at.garden, 7, () => {
    for (let j = 0; j < crew.sleepers * 4; j++) {
      const t = tick * 0.15 + j * 2.7, x = Math.round(24 + 18 * Math.cos(t)), y = Math.round(22 + 17 * Math.sin(t * 1.7));
      ctx.fillStyle = "#ffdf5538";
      ctx.fillRect(x - 1, y - 1, 4, 4);
      ctx.fillStyle = (tick + j) % 7 < 3 ? "#ffef9b" : "#ec9f48";
      ctx.fillRect(x, y, 2, 2);
    }
  });
  for (let i = 0; i < crew.sleepers; i++) here(at.bed + 2 * i, 7, () => {
    const lift = (tick + i * 4) % 12;
    drawer.big(ctx, i ? "sleep_local" : "sleep_gemini", 0, 0, 5 + (lift < 6 ? 1 : 0), 1);
    ctx.fillStyle = PAL.cyan;
    ctx.translate(9, 2 - Math.floor(lift / 2));
    ctx.fillRect(0, 0, 5, 1);
    ctx.fillRect(0, 4, 5, 1);
    for (let j = 1; j <= 3; j++) ctx.fillRect(j, 4 - j, 1, 1);
  });
}
