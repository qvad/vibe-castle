// The boards of the castle: the halls with who is at work, the heads in a room, and what is left of the limits.
// No place is named: its furniture and its floor say what it is, and the floor gets a bright edge while somebody works there.
import { PAL, PROVIDER_COLOR } from "./palette.js";
import { contextOf, fmtTokens, leftOf } from "./names.js";
import { textBoard } from "./surface.js";
import { drawBoard } from "./works_draw.js";
import { forgeName } from "./forge_name.js";

/** Who is where: agents at work and waiting in each hall with their context, the workshops in use, and the heads in each kind of room. */
export function census(world, sim) {
  const halls = new Map(), shops = new Set(), heads = {};
  for (const u of sim.activeUnits.values()) {
    const room = world.getRoom(Math.round(u.x), Math.round(u.y));
    if (room) heads[room.kind] = (heads[room.kind] || 0) + 1;
    const waits = u.status === "waiting";
    if (!sim.needsHall(u)) continue;
    const here = halls.get(u.project) || { work: 0, wait: 0, tokens: 0, fullest: null }, fill = contextOf(u.ctx);
    halls.set(u.project, here);
    if (!waits && !sim.stillWorks(u)) continue;
    here[waits ? "wait" : "work"]++;
    if (fill) here.tokens += fill.used;
    if (fill && !(here.fullest && here.fullest.share >= fill.share)) here.fullest = { ...fill, unit: u };
    if (room && room.project === u.project && !u.path.length) shops.add(`${u.project}|${room.kind}`);
  }
  return { halls, shops, heads };
}

const cut = (text, most) => text.length <= most ? text : text.slice(0, Math.max(1, most - 1)).trimEnd() + "…";

/** What stands on a sign with room for so many letters: [text, colour] for each part, and [glyph, colour, picture] for a picture. */
export function wording(sign, { world, hover }, crowd, letters) {
  if (sign.limit) {
    const { pct, color } = leftOf(sign.limit), left = ` ${pct}%`;
    return [[cut(sign.who.toUpperCase(), letters - left.length), PROVIDER_COLOR[sign.who.toLowerCase()] || "white"], [left, color]];
  }
  if (sign.heads) {
    const count = crowd.heads[sign.heads];
    return count ? [[sign.glyph, sign.ink, sign.picture], [` ${count}`, "white"]] : [];
  }
  if (sign.context) {
    const { tokens, fullest } = crowd.halls.get(sign.hall) || {};
    return tokens ? [["=", "white", "sign_scroll"], [fmtTokens(tokens), fullest.color]] : [];
  }
  const room = hover && hover.room, pointed = room && room.project === sign.hall;
  const { work, wait } = crowd.halls.get(sign.hall) || { work: 0, wait: 0 }, { label } = world.halls.get(sign.hall);
  const [news, ink] = wait ? [`  ${wait} NEED${wait > 1 ? "" : "S"} YOU`, "yellow"] : work ? [`  ${work} AT WORK`, "green"] : ["", "gray"];
  const space = letters - news.length, told = wait ? space > 5 : label.length <= space;   // cut the name rather than leave out that someone waits
  return [[cut(label, told ? space : letters), wait && !told ? ink : crowd.halls.has(sign.hall) || pointed ? "white" : "gray"], [told ? news : "", ink]];
}

/** The bright edge of every floor where somebody works, and of the one that is pointed at. */
export function drawEdges(ctx, drawer, { world, hover, tile: t, camX, camY, viewW, viewH }, crowd, text = false) {
  const at = hover && hover.room && `${hover.room.project}|${hover.room.kind}`;
  for (const a of world.floors) {
    const key = `${a.hall}|${a.kind}`, px = Math.round(a.x * t - camX), py = Math.round(a.y * t - camY);
    if ((key !== at && !crowd.shops.has(key)) || px > viewW || py > viewH || px + a.w * t < 0 || py + a.h * t < 0) continue;
    if (!text) {
      if (a.w === 3) { drawer.big(ctx, a.edge, 0, px, py, t / 16); continue; }
      const u = t / 16, sh = a.h * 16;
      for (let i = 0; i < a.w; i++) {
        const part = !i ? 0 : i === a.w - 1 ? 2 : 1;
        drawer.part(ctx, a.edge, part * 16, 0, 16, sh, px + i * t, py, u);
      }
      continue;
    }
    ctx.globalAlpha = 1;
    ctx.strokeStyle = PAL[a.ink];
    ctx.lineWidth = Math.max(1, t >> 3);
    ctx.strokeRect(px + ctx.lineWidth / 2, py + ctx.lineWidth / 2, a.w * t - ctx.lineWidth, a.h * t - ctx.lineWidth);
  }
}

// A rebuild replaces the signs. Remember the full label at each position, before fitting it to the wall.
function changeAt(r, sign, nowMs) {
  const { bounds, label, rowIdx } = r.world.halls.get(sign.hall), slot = `${bounds.x},${rowIdx ?? bounds.y}`;
  r.signNames ??= new Map();   // shared by both looks
  if (r.signVersion !== r.world.version) {   // a row that was closed has no old name when it opens again
    r.signVersion = r.world.version;
    const open = new Set([...r.world.halls.values()].map(h => `${h.bounds.x},${h.rowIdx ?? h.bounds.y}`));
    for (const key of r.signNames.keys()) if (!open.has(key)) r.signNames.delete(key);
  }
  let entry = r.signNames.get(slot);
  if (entry?.label !== label) {
    entry = { label, old: entry?.label, since: nowMs };
    r.signNames.set(slot, entry);
  }
  if (entry.old && (r.reducedMotion || nowMs - entry.since >= 4100)) entry.old = null;
  return entry.old ? entry : null;
}

const SIGN_TIMING = { first: 650, beat: 1000 };

/** Draws every sign in sight. At the smallest size there is room for the names of the halls and the heads only. */
export function drawSigns(ctx, drawer, r, crowd, nowMs, text = false) {
  const { world, tile: t, camX, camY, viewW, viewH } = r;
  const letter = text ? Math.max(8, Math.floor(t / 16) * 8) : t >= 32 ? 16 : 8, frame = text ? 0 : 12 * Math.floor(t / 16);
  for (const signs of [world.signs, world.rackSigns]) {
    for (const sign of signs) {
      if (t < 16 && !sign.name && !sign.heads) continue;
      const change = sign.name && changeAt(r, sign, nowMs);
      if ((sign.y + 2) * t < camY || (sign.y - 1) * t > camY + viewH || (sign.x + sign.w) * t < camX || sign.x * t > camX + viewW) continue;
      const letters = Math.floor((sign.w * t - frame) / letter), parts = wording(sign, r, crowd, letters);
      if (change) {
        const old = cut(change.old, letters - parts[1][0].length);
        forgeName(ctx, r, sign, parts, old, letter, nowMs - change.since, text, SIGN_TIMING);
      }
      if (parts.length) (text ? textBoard : drawBoard)(ctx, drawer, r, sign.cx, sign.y, sign.w, parts);
    }
  }
  ctx.globalAlpha = 1;
}
