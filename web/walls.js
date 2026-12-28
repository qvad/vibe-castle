// How the walls of the rooms join, and what is seen of the floors beside them.
import { SURFACE_ROWS } from "./draw_surface.js";
import { G } from "./palette.js";
import { SPRITES } from "./sprites.js";

const LINES = { ew: G.H2, ns: G.V2, se: G.TL2, sw: G.TR2, ne: G.BL2, nw: G.BR2, sew: G.T2, new: G.B2, nse: G.L2, nsw: 185, nsew: G.X2, n: G.V2, s: G.V2, e: G.H2, w: G.H2 };

/**
 * Finds the shape of every wall from its neighbours. The arms to the left and right get a capital letter
 * where the wall looks into a room below it: there we also see its face.
 */
export function joinWalls(world) {
  const { width: w, height: h } = world;
  const wall = (x, y) => world.inBounds(x, y) && world.ring[y * w + x] > 0;
  const open = (x, y) => world.inBounds(x, y) && !wall(x, y) && !world.isRock[y * w + x];
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      if (!wall(x, y)) continue;
      const i = y * w + x, n = wall(x, y - 1), s = wall(x, y + 1), e = wall(x + 1, y), we = wall(x - 1, y);
      const below = open(x, y + 1);
      const arms = (n ? "n" : "") + (s ? "s" : "") + (e ? (below || open(x + 1, y + 1) ? "E" : "e") : "") + (we ? (below || open(x - 1, y + 1) ? "W" : "w") : "");
      world.wall[i] = arms;
      world.glyph[i] = LINES[arms.toLowerCase()] || G.X2;
    }
  }
}

/** Draws the wall of a tile. floor(x, y) draws the floor of a neighbour where the wall leaves it free. */
export function drawWall(ctx, drawer, world, x, y, t, floor) {
  const i = world.idx(x, y), px = x * t, py = y * t, u = t / 16;
  const arms = world.wall[i], seen = (dx, dy, x0, y0, w, h) => {
    if (y + dy < SURFACE_ROWS || !world.isFloor(x + dx, y + dy)) return false;
    ctx.save();
    ctx.beginPath();
    ctx.rect(px + x0 * u, py + y0 * u, w * u, h * u);
    ctx.clip();
    floor(x + dx, y + dy, px, py);
    ctx.restore();
    return true;
  };
  seen(-1, 0, 0, 0, 3, 16) || seen(-1, -1, 0, 0, 3, 5) || seen(0, -1, 0, 0, 3, 5);
  seen(1, 0, 13, 0, 3, 16) || seen(1, -1, 13, 0, 3, 5) || seen(0, -1, 13, 0, 3, 5);
  seen(0, -1, 3, 0, 10, 5);
  const name = `wall_${world.wset[i]}_${arms}`;
  drawer._spr(ctx, SPRITES[name] ? name : `wall_${world.wset[i]}_${arms.toLowerCase()}`, 0, px, py, t);
}

/** The lower part of a wall's face stands over the floor below it, also in the corners beside a wall that runs down. */
export function drawAprons(ctx, drawer, world, t, box) {
  const u = t / 16, strip = (x, y, x0, w) => drawer.part(ctx, "wall_apron", x0, 0, w, 10, x * t + x0 * u, y * t, u);
  for (let y = Math.max(SURFACE_ROWS, box.y - 1); y < Math.min(world.height, box.y + box.h) - 1; y++) {
    for (let x = box.x; x < box.x + box.w; x++) {
      const arms = world.wall[world.idx(x, y)];
      if (!arms) continue;
      const east = arms.includes("E"), west = arms.includes("W");
      if (!east && !west) continue;
      if (world.isFloor(x, y + 1)) strip(x, y + 1, east ? (west ? 0 : 3) : 0, east && west ? 16 : 13);
      else {
        if (east) strip(x, y + 1, 13, 3);
        if (west) strip(x, y + 1, 0, 3);
      }
    }
  }
}
