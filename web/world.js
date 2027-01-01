import { G } from "./palette.js";
import { hashStr, hashTile, lowest, mulberry32, providerOf } from "./names.js";
import { sizes } from "./fengshui.js";
import { buildSurface } from "./surface.js";
import { GREAT, buildCommons, drawLimits } from "./commons.js";
import { buildWorks } from "./works.js";
import { HALLS_Y, HALL_STEP, IN_ROW, addStockpileBlock, buildHall } from "./halls.js";
import { LEVEL_ROWS, digsOf, growMine, levelsOf } from "./mine.js";
import { furnish, lay } from "./plans.js";
import { Terminals } from "./terminals.js";
import { joinWalls } from "./walls.js";
import { differences, photo, together } from "./changes.js";

const REST = 15 * 60 * 1000;   // how long a hall is kept for its project after the work there has ended, ms

export class World {
  constructor() {
    this.width = 84;
    this.height = 74;
    this.projectOrder = [];
    this.projectInfo = new Map();
    this.halls = new Map();
    this.rows = [];           // of the halls: { y, h }
    this.clock = () => Date.now();   // the time of the player, also while a past day runs by
    this.needed = new Map();  // when each project last needed its hall, Infinity while it does
    this.crowded = false;     // a mine needs more depth than its row has
    this.torches = [];  // flames of the text look: { x, y, hall }
    this.lights = [];   // what lights the rooms: { x, y, r, box, hall }
    this.beds = new Map();   // the tiles where somebody lies down: how many pixels lower he lies
    this.decor = [];    // furniture for the pictures: { spr, x, y, row, flip, live, over, flat, hall }
    this.kegs = [];     // the same for the racks of the limits, which change
    this.signs = [];    // the boards of the rooms: middle, tiles they cover, and what they say
    this.floors = [];   // the floors of the workshops, with the colour of their edge
    this.rackSigns = [];
    this.brook = [];
    this.road = [];
    this.depotSpots = [];
    this.greatSpots = [];
    this.dormSpots = [];
    this.infirmarySpots = [];
    this.lodgeSpots = [];
    this.terminals = new Terminals(pid => growMine(this, pid));
    this.changes = [];   // the last boxes of tiles that changed: { x, y, w, h }
    this.gone = 0;       // so many boxes before them are forgotten
    this.gateSpot = { x: 41, y: 12 };
    // Hidden DawnLike guest (Platino) rests in a tiny sealed pocket in the far south-eastern bedrock
    this.platinoPos = { x: 80, y: 70 };
    this.places = [];   // what the pointer can ask about where the kind of room does not tell it: { id, x, y, w, h }
    this.limits = [];
    this.hideLimits = false;
    this.works = false;   // the server tells of the computer: the works stand beside the brook
    this.worksSpot = null;
    this.version = 0;
    this._alloc(this.width, this.height);
  }

  _alloc(w, h) {
    this.width = w;
    this.height = h;
    const n = w * h;
    this.glyph = new Uint8Array(n);
    this.fg = new Array(n).fill("dgray");
    this.alpha = new Float32Array(n).fill(1);
    this.walkable = new Uint8Array(n);
    this.roomKind = new Array(n).fill(null);
    this.roomProj = new Array(n).fill(null);
    this.torchLight = new Float32Array(n);
    this.isRock = new Uint8Array(n);
    this.earth = new Uint8Array(n);   // the ground of the mines
    this.furn = new Array(n).fill(null);
    this.wset = new Array(n).fill(null);
    this.ring = new Int8Array(n);    // 1 for the walls of the rooms, which join, -1 for the rough rock around the mines
    this.wall = new Array(n).fill(null);   // the arms of a wall: walls.js
  }

  idx(x, y) { return y * this.width + x; }
  inBounds(x, y) { return x >= 0 && y >= 0 && x < this.width && y < this.height; }
  isWalkable(x, y) { return this.inBounds(x, y) && this.walkable[this.idx(x, y)] === 1; }
  /** Open floor, also under furniture. */
  isFloor(x, y) { return this.inBounds(x, y) && !this.isRock[this.idx(x, y)] && !this.wset[this.idx(x, y)]; }

  getRoom(x, y) {
    if (!this.inBounds(x, y)) return null;
    const i = this.idx(x, y);
    return this.roomKind[i] ? { project: this.roomProj[i], kind: this.roomKind[i] } : null;
  }

  setTile(x, y, glyph, fg, opts = {}) {
    if (!this.inBounds(x, y)) return;
    const i = this.idx(x, y);
    this.glyph[i] = glyph;
    this.fg[i] = fg;
    this.alpha[i] = opts.alpha ?? 1;
    this.walkable[i] = opts.walk ? 1 : 0;
    this.isRock[i] = opts.rock ? 1 : 0;
    this.furn[i] = opts.furn !== undefined ? opts.furn : null;
    this.wset[i] = opts.wset !== undefined ? opts.wset : null;
    this.ring[i] = this.wset[i] ? 1 : 0;
    if (opts.kind !== undefined) this.roomKind[i] = opts.kind;
    if (opts.proj !== undefined) this.roomProj[i] = opts.proj;
  }

  /** These tiles look different now. */
  touch(x, y, w = 1, h = 1) {
    const left = Math.max(0, x), top = Math.max(0, y);
    this._changed([{ x: left, y: top, w: Math.min(this.width, x + w) - left, h: Math.min(this.height, y + h) - top }]);
  }

  _changed(boxes) {
    this.changes.push(...boxes);
    if (this.changes.length > 600) this.gone += this.changes.splice(0, 300).length;
  }

  /** So many changes there were up to now. */
  get turn() { return this.gone + this.changes.length; }

  /** What a painter has to paint again: the whole map the first time, else the boxes that changed since he asked last. The map can have become higher or lower since then. */
  news(painter) {
    const whole = !(painter.version >= 0) || painter.seen < this.gone;
    const boxes = whole ? [{ x: 0, y: 0, w: this.width, h: this.height }] : together(this.changes.slice(painter.seen - this.gone), this.height);
    painter.version = this.version;
    painter.seen = this.turn;
    return { whole, boxes };
  }

  setReplayMode(isReplay) {
    if (this.hideLimits === isReplay) return;
    this.hideLimits = isReplay;
    drawLimits(this);
  }

  /** Keep the whole catalogue for names, mine depth and stock, even for projects without a hall. */
  syncProjects(projects, limits, works = false, needed = new Set(projects.map(p => p.id)), hallMetrics = null) {
    let changed = works !== this.works;
    this.works = works;
    for (const p of projects) {
      const info = this.projectInfo.get(p.id);
      if (!info || info.pending) {
        const stockCount = Math.min(9, Math.floor((p.today || 0) / 4) + (hashStr(p.id) % 3) + 1);
        const seed = p.seed || p.id, context = p.ctx || 0, lines = p.lines || 0;
        const sz = sizes({ context, lines });
        this.projectInfo.set(p.id, { ...p, stockCount, digs: info?.digs, seed, context, lines, pr: p.pr || null, _sig: `${seed}|${sz.cases}|${sz.fire}` });
        if (this.halls.has(p.id)) changed = true;
      } else {
        Object.assign(info, { name: p.name, today: p.today, active: p.active });
        if (p.lines !== undefined) info.lines = p.lines;
        if (p.pr !== undefined) info.pr = p.pr;
        if (p.seed || p.ctx !== undefined) {
          const seed = p.seed || info.seed || p.id, context = p.ctx ?? info.context ?? 0, lines = info.lines || 0;
          const sz = sizes({ context, lines }), sig = `${seed}|${sz.cases}|${sz.fire}`;
          if (this.halls.has(p.id) && info._sig && info._sig !== sig) changed = true;
          info.seed = seed; info.context = context; info._sig = sig;
        }
        const hall = this.halls.get(p.id);
        if (hall) {
          if (hall.name !== p.name) {
            hall.name = p.name;
            hall.label = String(p.name || p.id).toUpperCase();
          }
          if (p.pr !== undefined) hall.pr = p.pr;
        }
      }
    }
    if (hallMetrics && this._applyHallMetrics(hallMetrics)) changed = true;
    const prevLim = JSON.stringify(this.limits.map(l => [l.name, Math.round(l.left || 0), l.burn || 0]));
    this.limits = (limits || []).map(l => ({ ...l }));
    const nextLim = JSON.stringify(this.limits.map(l => [l.name, Math.round(l.left || 0), l.burn || 0]));
    if (!this.assignHalls(needed, changed) && prevLim !== nextLim) drawLimits(this);
  }

  /** Apply live thread seed, context size and PR diff size to hall plans; keeps last layout while a hall goes idle. */
  _applyHallMetrics(hallMetrics) {
    let rebuild = false;
    for (const [pid, m] of hallMetrics) {
      const info = this.projectInfo.get(pid);
      if (!info) continue;
      if (m.pr !== undefined) {
        info.pr = m.pr;
        const hall = this.halls.get(pid);
        if (hall) hall.pr = m.pr;
      }
      if (m.active === false) continue;   // don't reforge a hall just because its last dwarf finished and went to rest
      const seed = m.seed || info.seed || pid;
      const context = m.context || 0;
      const lines = m.lines ?? info.lines ?? 0;
      const sz = sizes({ context, lines });
      const sig = `${seed}|${sz.cases}|${sz.fire}`;
      if (this.halls.has(pid) && info._sig && info._sig !== sig) rebuild = true;
      info.seed = seed;
      info.context = context;
      info.lines = lines;
      info._sig = sig;
    }
    return rebuild;
  }

  /** Live-update hall layouts if workspace seed, bookcase count or forge tier crossed a threshold. */
  syncHallMetrics(hallMetrics) {
    if (!hallMetrics || !hallMetrics.size) return false;
    if (!this._applyHallMetrics(hallMetrics)) return false;
    this.build();
    return true;
  }

  /** Give every project a hall that needs one now or did so in the last minutes: a short break takes no room away.
   *  Keep occupied places in the rows we need. Reuse the halls that are dark for longest before opening another row.
   *  A row that is open is full, as long as there are projects for it. */
  assignHalls(needed, force = false, hallMetrics = null) {
    const now = this.clock(), last = id => this.needed.get(id) ?? 0;
    for (const [id, t] of this.needed) if (t === Infinity && !needed.has(id)) this.needed.set(id, now);
    for (const id of needed) {
      this.needed.set(id, Infinity);
      // An arrival or a replay can precede the first catalogue entry for this project.
      if (!this.projectInfo.has(id)) this.projectInfo.set(id, { id, name: id, pending: true });
    }
    const kept = new Set([...this.projectInfo.keys()].filter(id => now - last(id) < REST));
    const count = Math.min(this.projectInfo.size, Math.max(1, Math.ceil(kept.size / IN_ROW)) * IN_ROW);
    const order = this.projectOrder.slice(0, count);
    const dark = order.filter(id => !kept.has(id)).sort((a, b) => last(a) - last(b));
    for (const id of kept) {
      if (order.includes(id)) continue;
      if (dark.length) order[order.indexOf(dark.shift())] = id;
      else order.push(id);
    }
    for (const id of this.projectInfo.keys()) {
      if (order.length >= count) break;
      if (!order.includes(id)) order.push(id);
    }
    if (hallMetrics && this._applyHallMetrics(hallMetrics)) force = true;
    return this.setHalls(order, force);
  }

  setHalls(order, force = false) {
    if (!force && this.version && order.length === this.projectOrder.length && order.every((id, i) => this.projectOrder[i] === id)) return false;
    this.projectOrder = order;
    this.build();
    return true;
  }

  get hallRows() { return this.rows.length; }
  /** The row below the first n rows of halls. */
  endOf(n) { const last = this.rows[Math.min(n, this.rows.length) - 1]; return last ? last.y + last.h : HALLS_Y; }
  /** How many rows of halls, from the first on, fit in so many tiles. At least one. */
  rowsIn(high) {
    let n = 1;
    while (n < this.rows.length && this.endOf(n + 1) - HALLS_Y <= high) n++;
    return n;
  }

  _layRows() {
    this.rows = [];
    for (let i = 0; i < Math.max(1, this.projectOrder.length); i += IN_ROW) {
      const digs = this.projectOrder.slice(i, i + IN_ROW).map(id => digsOf(this.projectInfo.get(id)));
      this.rows.push({ y: this.endOf(this.rows.length), h: HALL_STEP + LEVEL_ROWS * levelsOf(Math.max(0, ...digs)) });
    }
  }

  /** Makes room for a mine that has none left. Gives a function that tells where a row of the map has moved to, or null when nothing had to be done. */
  deepen() {
    if (!this.crowded) return null;
    const before = this.rows;
    this.build();
    return y => { const n = before.findLastIndex(r => y >= r.y); return n < 0 ? y : y + this.rows[n].y - before[n].y; };
  }

  build() {
    const before = this.version ? photo(this) : null, { turn } = this;
    this._layRows();
    this.crowded = false;
    const rows = this.hallRows;
    const h = this.endOf(rows) + 2;
    this._alloc(84, h);
    this.halls.clear();
    this.torches = [];
    this.lights = [];
    this.beds.clear();
    this.decor = [];
    this.signs = [];
    this.floors = [];
    this.brook = [];
    this.road = [];
    this.depotSpots = [];
    this.greatSpots = [];
    this.dormSpots = [];
    this.infirmarySpots = [];
    this.lodgeSpots = [];
    this.places = [];

    const rng = mulberry32(43701);
    for (let y = 11; y < this.height; y++) {
      for (let x = 0; x < this.width; x++) {
        this.setTile(x, y, G.SHADE2, "dgray", { walk: false, rock: true });
      }
    }

    buildSurface(this, rng);
    this.worksSpot = null;
    this.builtWorks = this.works;
    if (this.works) buildWorks(this);
    buildCommons(this);
    this._buildCorridor(rows);
    this.terminals.rebuild(() => this.projectOrder.forEach((pid, i) => buildHall(this, this.projectInfo.get(pid), i)));

    // Hidden Platino nook in the far south-eastern deep rock (never connected to any hall)
    this.platinoPos = { x: this.width - 3, y: this.height - 3 };

    joinWalls(this);
    this.shadeRock();
    this._shine();
    drawLimits(this);
    this._sanitizeSpots();
    this.changes.length = turn - this.gone;   // what the rooms told while they were built is part of the difference
    const boxes = before && differences(before, this);
    if (boxes) this._changed(boxes);
    else { this.gone += this.changes.length + 1; this.changes = []; }   // everybody has to paint the whole map
    this.version++;
  }

  /** From the gate through the Great Hall down between the halls: a runner in the middle, lamps beside the doors. */
  _buildCorridor(rows) {
    const from = GREAT.y + GREAT.h, end = this.endOf(rows) - 2, wall = (x, y) => this.setTile(x, y, G.V2, "gray", { wset: "corridor", kind: null, proj: null });
    for (let x = 40; x <= 43; x++) this.setTile(x, 12, G.FDOT, "dgray", { walk: true, kind: "corridor", proj: null });
    for (let y = from; y <= end; y++) {
      for (let x = 40; x <= 43; x++) this.setTile(x, y, x === 41 || x === 42 ? G.SHADE1 : G.FDOT, x === 41 || x === 42 ? "dred" : "dgray", { walk: true, kind: "corridor", proj: null, alpha: x === 41 || x === 42 ? 0.6 : 1 });
      if (y < end - 1) lay(this, `carpet_slim_${y === from ? "top" : y === end - 2 ? "end" : "mid"}`, 41, y);
      wall(39, y);
      wall(44, y);
    }
    for (let x = 39; x <= 44; x++) wall(x, end + 1);
    const box = { x: 39, y: from, w: 6, h: end - from + 2 };
    for (let row = 0; row < rows; row++) {
      const y0 = this.rows[row].y;
      for (const x of [40, 43]) {
        for (const y of [y0 + 2, y0 + 7]) {
          furnish(this, "lamp", x, y);
          this.addLight(x + 0.5, y + 0.4, 5, box);
          this.torches.push({ x, y });
        }
        if (row < rows - 1) furnish(this, row % 2 ? "plant_yellow" : "armour", x, y0 + 12);
      }
    }
    furnish(this, "statue_wide", 41, end - 1, { spr: "statue" });
    for (const x of [40, 43]) furnish(this, "plant_red", x, end - 1);
  }

  /** One rack for each provider, for its limit that is nearest to its end. There is room for the four with the least left. */
  get racks() {
    const nearest = new Map();
    for (const lim of this.limits) {
      const who = providerOf(lim);
      if (!nearest.has(who) || lim.left < nearest.get(who).left) nearest.set(who, lim);
    }
    return lowest([...nearest.values()], 4);
  }

  addStockpileBlock(projectId) { addStockpileBlock(this, projectId); }

  /** A room with its walls. The walls are named after their colour in tools/art_walls.py. */
  room({ x: x0, y: y0, w, h }, kind, proj, set, ink) {
    for (let y = y0; y < y0 + h; y++) {
      for (let x = x0; x < x0 + w; x++) {
        if (y === y0 || y === y0 + h - 1 || x === x0 || x === x0 + w - 1) this.setTile(x, y, G.H2, ink, { wset: set, kind: null, proj: null });
        else this.setTile(x, y, G.FDOT, "dgray", { walk: true, kind, proj });
      }
    }
  }

  /** A light reaches r tiles far, but not out of its room. */
  addLight(x, y, r, box, hall = null) { this.lights.push({ x, y, r, box, hall }); }

  /** The letters of the rock: rough beside the open ground, fading into the mountain. Runs again when a mine is dug further. */
  shadeRock() {
    const w = this.width, h = this.height, total = w * h;
    const dist = new Int16Array(total).fill(99);
    const q = new Int32Array(total);
    let head = 0, tail = 0;
    for (let i = 0; i < total; i++) {
      if (!this.isRock[i]) { dist[i] = 0; q[tail++] = i; }
    }
    const dirs = [-1, 1, -w, w];
    while (head < tail) {
      const cur = q[head++];
      const nd = dist[cur] + 1;
      if (nd > 8) continue;
      const cx = cur % w;
      for (let d = 0; d < 4; d++) {
        const nxt = cur + dirs[d];
        if (nxt < 0 || nxt >= total || (d === 0 && cx === 0) || (d === 1 && cx === w - 1)) continue;
        if (dist[nxt] <= nd) continue;
        dist[nxt] = nd;
        q[tail++] = nxt;
      }
    }

    for (let y = 11; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const i = this.idx(x, y);
        if (!this.isRock[i]) continue;
        const d = dist[i];
        if (d === 1 && this._besideFloor(x, y)) { this.wset[i] = "w_cave"; this.ring[i] = -1; }
        if (this.furn[i] === "gem" || this.furn[i] === "ore") {
          this.alpha[i] = d <= 2 ? 0.95 : 0.6;
          continue;
        }
        const strata = ((y + Math.floor(Math.sin(x * 0.25) * 2)) % 9 === 0);
        if (d <= 1) { this.glyph[i] = G.SHADE3; this.fg[i] = strata ? "dyellow" : "gray"; this.alpha[i] = 0.72; }
        else if (d === 2) { this.glyph[i] = G.SHADE2; this.fg[i] = strata ? "dyellow" : "dgray"; this.alpha[i] = 0.78; }
        else if (d <= 4) { this.glyph[i] = G.SHADE1; this.fg[i] = "dgray"; this.alpha[i] = 0.52; }
        else {
          const deepR = hashTile(x, y, 71), other = hashTile(x, y, 72);
          if (deepR < 0.015) { this.glyph[i] = G.DIAMOND; this.fg[i] = other < 0.5 ? "dcyan" : "dblue"; this.alpha[i] = 0.45; }
          else if (strata && deepR < 0.25) { this.glyph[i] = G.SHADE1; this.fg[i] = "dyellow"; this.alpha[i] = 0.30; }
          else { this.glyph[i] = other < 0.35 ? G.SHADE1 : G.FDOT; this.fg[i] = "dgray"; this.alpha[i] = 0.28; }
        }
      }
    }
  }

  /** How much light falls on each tile, for the letters. */
  _shine() {
    const { width: w, height: h } = this;
    this.torchLight.fill(0);
    const glow = this.lights.concat(this.torches.filter(p => p.y < GREAT.y).map(p => ({ x: p.x + 0.5, y: p.y + 0.5, r: 5, box: { x: 0, y: 0, w, h } })));
    for (const l of glow) {
      for (let y = Math.max(l.box.y, Math.floor(l.y - l.r)); y <= Math.min(l.box.y + l.box.h - 1, l.y + l.r); y++) {
        for (let x = Math.max(l.box.x, Math.floor(l.x - l.r)); x <= Math.min(l.box.x + l.box.w - 1, l.x + l.r); x++) {
          const i = this.idx(x, y);
          this.torchLight[i] = Math.max(this.torchLight[i], 1 - Math.hypot(x + 0.5 - l.x, y + 0.5 - l.y) / l.r);
        }
      }
    }
  }

  /** Rough rock is drawn only where it borders on open floor, not behind a room's own wall. */
  _besideFloor(x, y) {
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) if (this.isWalkable(x + dx, y + dy) || (this.inBounds(x + dx, y + dy) && this.earth[this.idx(x + dx, y + dy)])) return true;
    return false;
  }

  _sanitizeSpots() {
    const ok = p => this.isWalkable(p.x, p.y);
    this.depotSpots = this.depotSpots.filter(ok);
    this.greatSpots = this.greatSpots.filter(ok);
    this.dormSpots = this.dormSpots.filter(ok);
    this.infirmarySpots = this.infirmarySpots.filter(ok);
    this.lodgeSpots = this.lodgeSpots.filter(ok);
    for (const hall of this.halls.values()) {
      for (const k of Object.keys(hall.rooms)) {
        if (Array.isArray(hall.rooms[k])) hall.rooms[k] = hall.rooms[k].filter(ok);
      }
    }
  }

  getRoomSpots(projectId, kind) {
    if (kind === "great") return this.greatSpots;
    if (kind === "dormitory") return this.dormSpots;
    if (kind === "infirmary") return this.infirmarySpots;
    if (kind === "surface") return this.depotSpots;
    const hall = this.halls.get(projectId);
    if (!hall) return this.greatSpots;
    return hall.rooms[kind] || hall.rooms.hall || this.greatSpots;
  }
}
