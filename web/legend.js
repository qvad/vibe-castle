// The pictures of the help: pieces of a small castle that nobody else sees, with somebody at every place.
// They are drawn as the map is, in both looks, so that a place in the help looks like the same place on the map.
import { TextDrawer } from "./draw_text.js";
import { TileDrawer } from "./draw_tiles.js";
import { Simulation } from "./sim.js";
import { World } from "./world.js";

// Left, top, width and height of fixed commons/surface pictures, in tiles
const FIXED = {
  hall: [21, 23, 20, 16], mine: [24, 34, 4, 4], door: [38, 27, 4, 3],
  great: [29, 14, 4, 4], racks: [34, 13, 5, 4], dormitory: [3, 14, 4, 3], lodge: [63, 13, 4, 4], infirmary: [70, 13, 4, 4], gate: [38, 9, 8, 5], depot: [22, 5, 12, 5],
  mill: [46, 1, 8, 5], cistern: [55, 4, 8, 6], smelter: [71, 4, 5, 6],
  asks: [35, 25, 7, 4],
};
const SPEAKS = { bubble: "a", asks: "j" };   // whose bubble is shown
const NOW = 1e10, HOUR = 3.6e6;

function rectOf(kind, world) {
  if (FIXED[kind]) return FIXED[kind];
  const hall = world.halls.get("p");
  if (kind === "garden" && hall) return [hall.gardenBox.x, hall.gardenBox.y, 3, 3];
  if (kind === "bubble" && hall) return [Math.max(21, hall.forgeBox.x - 1), hall.forgeBox.y, 7, 4];
  const f = world.floors.find(a => a.hall === "p" && a.kind === kind);
  return f ? [f.x, f.y, f.w, f.h] : FIXED.hall;
}

const agent = (id, provider, k, more) => ({
  id, project: "p", provider, status: "working", since: NOW - 60000, last: NOW, ctx: [147000, 217000, 1000000], job: { k, l: "", w: "", t: NOW - 1000 }, ...more,
});
const rests = (id, provider, status, hours) => agent(id, provider, "", { status, since: NOW - hours * HOUR, job: null });
const STATE = {
  now: NOW, projects: [{ id: "p", name: "Your project", today: 24, lines: 320 }], caravans: [{ name: "", next: NOW + 24000 }],
  limits: [{ name: "Claude", left: 60, span: 10 * HOUR, resets: NOW + 8 * HOUR }, { name: "Codex", left: 50 }],
  units: [
    agent("a", "claude", "edit"), agent("b", "codex", "read"), agent("c", "gemini", "think"), agent("d", "local", "tool"), agent("e", "claude", "command"), agent("f", "codex", "command"),
    agent("g", "claude", "sleep"), agent("h", "codex", "recruit"), agent("i", "gemini", "store"), agent("j", "claude", "", { status: "waiting", ask: { kind: "command" }, job: null }),
    ...["claude", "codex", "gemini", "grok", "local"].map((who, n) => rests(`k${n}`, who, "done", 1)),
    ...["claude", "local", "codex"].map((who, n) => rests(`l${n}`, who, "done", 9)), rests("m", "claude", "failed", 1),
  ],
};
const MACHINE = { cpu: { load: 60 }, ram: { used: 6, total: 10 }, gpus: [{ id: "0", name: "", load: 80, used: 45, total: 100 }] };

let castle = null;

/** A picture of a place, as a canvas in the page. */
export function pictureOf(kind, { gfx, dpr, tileDrawer }) {
  if (!castle) {
    const world = new World(), sim = new Simulation(world);
    world.clock = () => NOW;
    Object.assign(sim, { machine: MACHINE, connected: true });
    sim.applyState(STATE, true);
    for (const [n, state] of [[4, "ok"], [5, "fail"]]) world.terminals.all[n].state = state;
    castle = { world, sim, tiles: new TileDrawer(tileDrawer.img), text: new TextDrawer() };
  }
  castle.sim.unitBubble = u => u.id === SPEAKS[kind] ? Simulation.prototype.unitBubble.call(castle.sim, u) : null;
  const [x, y, w, h] = rectOf(kind, castle.world).map(n => n * 16), canvas = document.createElement("canvas"), ctx = canvas.getContext("2d");
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  Object.assign(canvas.style, { width: `${w}px`, height: `${h}px` });
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.imageSmoothingEnabled = false;
  castle[gfx && tileDrawer.ready ? "tiles" : "text"].draw(ctx, { ...castle, tile: 16, camX: x, camY: y, viewW: w, viewH: h, dpr, reducedMotion: true, numbers: { of: () => 3 } }, 0);
  return canvas;
}
