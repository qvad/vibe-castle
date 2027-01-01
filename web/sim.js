import { BY_LABEL, PROVIDER_COLOR, SKILL_NAME, inferInstrument } from "./palette.js";
import { dwarfName, fmtTokens, refusalText, skillRank } from "./names.js";
import { chooseTarget, place, routeUnit, setPath, takenSpots } from "./path.js";
import { commandKey, syncTerminals } from "./terminals.js";
import { createReplay, seekReplay, stepReplay } from "./replay.js";
import { rockfall, settle } from "./stones.js";

const MAX_LOG = 180;
// Most file reads and edits are over in the same second in which they are reported. So that they are seen at all,
// a dwarf acts such a job out: he walks to its place and stands there for this long, then goes on to what he does now.
const ACT_MS = 1400, REFUSED_MS = 2600, MAX_ACTS = 4;
const ACTED = { edit: 2, command: 2, recruit: 1, sleep: 1, read: 0, search: 0, tool: 0, store: 0 };   // when too many wait, the lowest number is left out first

export class Simulation {
  constructor(world) {
    this.world = world;
    this.mode = "live";
    this.paused = false;
    this.now = Date.now();
    this.demo = false;
    this.environments = [];
    this.environment = null;
    this.connected = true;
    this.unread = false;

    this.liveUnits = new Map(); this.liveProjects = []; this.limits = []; this.caravans = []; this.tokens = [];
    this.totals = {}; this.tools = []; this.refused = []; this.blocksToday = 0;
    this.machine = undefined;   // the last reading of the computer; null: it cannot be read now; undefined: nobody told of a computer
    this.liveLog = []; this.replayLog = []; this.particles = []; this.flashes = []; this.stones = [];
    this.beams = []; this.handoffs = []; this.merges = []; this.compactions = [];
    this._lastCaveInAt = 0; this._caravanAnnounced = ""; this._depotArrivalUntil = 0; this._nextSocialAt = 0;
    world.terminals.onDig = (_, list) => {
      for (const c of list) this._spawnChips(c.x + 0.5, c.y + 0.5, "dyellow", 6);
    };
    this.limitAlerts = new Map(); this.skillNotified = new Map();
    this.replay = null; this._lastIdleCheck = 0; this._queuedEvents = [];
    this.onCue = () => {};   // (what happens, to which dwarf, how loud): sound.js makes it heard
  }

  get activeUnits() { return this.mode === "replay" && this.replay ? this.replay.units : this.liveUnits; }
  get simTime() { return this.mode === "replay" && this.replay ? this.replay.time : this.now; }
  get log() { return this.mode === "replay" ? this.replayLog : this.liveLog; }

  /** How busy the computer is now. Null: nobody knows. Undefined: it is not told at all, or this is a past day. */
  get health() {
    if (this.machine === undefined || this.mode === "replay") return undefined;
    return this.connected ? this.machine : null;
  }

  /** Paused, or in a past day: the present waits in a queue. */
  get held() { return this.paused || this.mode === "replay"; }

  addLog(text, color = "gray", t = null) {
    if (!text) return;
    const target = this.mode === "replay" ? this.replayLog : this.liveLog;
    target.push({ t: t ?? this.simTime, text: String(text), color });
    if (target.length > MAX_LOG) target.shift();
  }

  projectName(pid) {
    const info = this.world.projectInfo.get(pid);
    return info ? info.name : String(pid || "castle");
  }

  /** What he is seen doing: a short job that he still acts out, or else his real one. */
  jobOf(u) { return u.acts[0] || u.job; }

  /** True while he works. When he has finished, it stays true until his last short jobs are acted out. */
  stillWorks(u) { return u.status === "working" || (u.status !== "waiting" && u.acts.length > 0); }

  /** Background commands keep their mine even when the dwarf goes to rest. */
  needsHall(u) {
    return u.status === "working" || u.status === "waiting" || u.acts?.length > 0 || !!u.cmds?.some(c => c.bg);
  }

  /** Compute per-project Feng Shui metrics from active units (seed from lead thread/branch, sum of context, max PR/diff lines). */
  hallMetrics(units = this.activeUnits.values()) {
    const byProj = new Map();
    for (const u of units) {
      if (!u.project) continue;
      let rec = byProj.get(u.project);
      if (!rec) { rec = { active: [], pr: undefined, lines: 0 }; byProj.set(u.project, rec); }
      const busy = this.needsHall(u);
      if (busy) rec.active.push(u);
      const uLines = u.pr ? (u.pr.add || 0) + (u.pr.del || 0) : (u.lines || 0);
      if (busy || !rec.lines) rec.lines = Math.max(rec.lines, uLines);
      if (u.pr && (busy || !rec.pr)) rec.pr = u.pr;
    }
    const out = new Map();
    for (const [pid, rec] of byProj) {
      rec.active.sort((a, b) => Number(Boolean(a.parent)) - Number(Boolean(b.parent)) || (a.born || 0) - (b.born || 0) || (a.id < b.id ? -1 : 1));
      const lead = rec.active[0];
      const seed = lead ? (lead.branch ? `${lead.title || pid}::${lead.branch}` : lead.title || null) : null;
      const context = rec.active.reduce((sum, u) => sum + ((u.ctx && u.ctx[0]) || 0), 0);
      out.set(pid, { active: rec.active.length > 0, seed, context, lines: rec.lines, pr: rec.pr });
    }
    return out;
  }

  syncHalls() {
    const needed = new Set();
    for (const u of this.activeUnits.values()) if (this.needsHall(u)) needed.add(u.project);
    const before = this.world.projectOrder;
    if (!this.world.assignHalls(needed, false, this.hallMetrics())) return;
    for (const u of this.activeUnits.values()) {
      this._syncUnitConsole(u);
      this._resettle(u, before);
    }
  }

  /** A reassigned mine can put solid rock under a dwarf or across his old route. */
  _resettle(u, before) {
    const moved = before.indexOf(u.project) !== this.world.projectOrder.indexOf(u.project);
    const room = this.world.getRoom(Math.round(u.x), Math.round(u.y));
    if (!this.world.isWalkable(Math.round(u.x), Math.round(u.y)) || (moved && room?.project && room.project !== u.project)) {
      place(u, chooseTarget(this, u, takenSpots(this.activeUnits, u.id)) || this.world.gateSpot);
    } else if (moved || u.path.some(p => !this.world.isWalkable(Math.round(p.x), p.y))) {
      u.path = [];
      routeUnit(this, u);
    }
  }

  /** A row of halls moves down to make room for a deeper mine. Everybody moves with his row and goes on from there. */
  _makeRoom() {
    const { world } = this, had = new Map([...world.terminals.mines].map(([id, list]) => [id, list.length]));
    let any = false;
    for (let moved; (moved = world.deepen()); any = true) {   // for many commands at once one gallery is not enough
      for (const u of this.activeUnits.values()) {
        const dest = u.path.at(-1);
        u.y = moved(u.y);
        u.path = [];
        this._syncUnitConsole(u);
        if (!world.isWalkable(Math.round(u.x), Math.round(u.y))) place(u, chooseTarget(this, u, takenSpots(this.activeUnits, u.id)) || world.gateSpot);
        else if (dest) setPath(world, u, { ...dest, y: moved(dest.y) });
        if (this.jobOf(u)?.k === "command") routeUnit(this, u);
      }
    }
    if (!any) return;
    this.stones = []; this.flashes = []; this.particles = [];   // they fell where the rows were before
    for (const [id, list] of world.terminals.mines) if (had.has(id)) world.terminals.onDig(id, list.slice(had.get(id)));
  }

  unitInstrument(u) {
    if (!u) return null;
    if (u.blockEffect && u.blockEffect.until > this.simTime) return u.blockEffect.x || "console";
    if (u.status === "waiting") {
      const asked = u.ask && { command: "console", edit: "hammer", read: "book", secret: "key" }[u.ask.kind];
      return asked || (u.job && u.job.x) || null;
    }
    if (this.stillWorks(u)) {
      const job = this.jobOf(u);
      return job ? job.x || inferInstrument(job.k) : "quill";
    }
    return null;
  }

  isPermissionWait(u) {
    if (!u || u.status !== "waiting") return false;
    if (u.ask) return u.ask.kind !== "question";
    const r = String(u.waitReason || "").toLowerCase();
    return r.includes("approval") || r.includes("permission") || r.includes("command");
  }

  unitBubble(u) {
    if (!u) return null;
    if (u.blockEffect && u.blockEffect.until > this.simTime) return "block";
    if (u.status === "waiting") return this.isPermissionWait(u) ? "permission" : "question";
    if (this.stillWorks(u) && u.path.length === 0) {
      const inst = this.unitInstrument(u), job = this.jobOf(u);
      if (!job || (inst === "quill" && job.k === "think")) return "think";
      return inst;
    }
    return null;
  }

  applyState(data, initial) {
    if (this.held && !initial) return;
    this.now = data.now || Date.now();
    this.demo = Boolean(data.demo);
    this.environments = data.environments || [];
    this.environment = data.environment === undefined ? null :
      this.environments.find(e => e.id === data.environment) || { name: "Link removed", status: "missing" };
    this.liveProjects = data.projects || [];
    this.caravans = data.caravans || [];
    this.tokens = Array.isArray(data.tokens) ? data.tokens : [];
    this.totals = data.totals || {};
    this.tools = Array.isArray(data.tools) ? data.tools : [];
    this.refused = data.refused || [];
    this.blocksToday = this.totals.blocks || 0;

    this.limits = data.limits || [];
    for (const lim of this.limits) {   // the log tells once when less than 25% is left and once when less than 10% is, until the limit starts anew
      const pct = Math.round(lim.left ?? 100), told = this.limitAlerts.get(lim.name) ?? 100, bound = pct < 10 ? 10 : pct < 25 ? 25 : 100;
      if (bound < told && !initial) this.addLog(...(bound === 10 ? [`Stores of ${lim.name} have fallen below 10% (${pct}% left)!`, "red"] : [`Stores of ${lim.name} are running low (${pct}% left).`, "yellow"]));
      if (bound < told || pct >= 50) this.limitAlerts.set(lim.name, bound);
    }

    if (this.run !== data.run) {
      this.run = data.run;
      this.world.terminals.reset();
      for (const u of this.liveUnits.values()) u.acts = [];
    }
    const seen = new Set((data.units || []).map(u => u.id));
    for (const id of this.liveUnits.keys()) {
      if (!seen.has(id)) { this.world.terminals.releaseUnit(id); this.liveUnits.delete(id); }
    }
    const needed = new Set();
    for (const raw of data.units || []) {
      if (this.needsHall(raw) || (raw.status === "done" && this.liveUnits.get(raw.id)?.acts.length)) needed.add(raw.project);
    }
    const before = this.world.projectOrder;
    this.world.syncProjects(this.liveProjects, this.limits, this.machine !== undefined, needed, this.hallMetrics(data.units || []));
    const taken = takenSpots(this.liveUnits);

    for (const raw of (data.units || [])) {
      let u = this.liveUnits.get(raw.id);
      if (!u) {
        u = this._makeUnit(raw, taken, !initial);
        this.liveUnits.set(raw.id, u);
        if (!initial) this._announceArrival(u);
      } else {
        const oldSt = u.status, oldJob = u.job, oldProject = u.project;
        if (!initial && raw.ctx) this._checkCompaction(u, raw.ctx);
        Object.assign(u, {
          parent: raw.parent, project: raw.project, title: raw.title, provider: raw.provider,
          model: raw.model, effort: raw.effort, status: raw.status, since: raw.since, born: raw.born,
          last: Math.max(u.last || 0, raw.last || raw.since || 0), n: raw.n || u.n,
          fails: raw.fails ?? u.fails, blocks: raw.blocks ?? u.blocks ?? 0, ctx: raw.ctx,
          cache: raw.cache !== undefined ? raw.cache : u.cache,
          plan: raw.plan !== undefined ? raw.plan : u.plan,
          pr: raw.pr !== undefined ? raw.pr : u.pr,
          branch: raw.branch !== undefined ? raw.branch : u.branch,
          lines: raw.lines !== undefined ? raw.lines : u.lines,
          link: raw.link, mode: raw.mode ?? u.mode ?? null, ask: raw.ask !== undefined ? raw.ask : u.ask,
          name: dwarfName(raw.id, raw.model),
        });
        if (u.status !== "waiting") u.ask = null;
        u.job = raw.job ? { ...raw.job } : null;
        u.cmds = raw.cmds || [];
        if (u.status !== "working" && u.status !== "done") u.acts = [];
        const changed = oldJob?.j !== u.job?.j || oldJob?.k !== u.job?.k || oldJob?.t !== u.job?.t;
        if (changed) u.atWork = 0;
        this._syncUnitConsole(u);
        if (before !== this.world.projectOrder) this._resettle(u, before);
        if (oldSt !== u.status || oldProject !== u.project || changed || this.jobOf(u)?.k === "command") {
          routeUnit(this, u);
        }
      }
    }

    if (initial && this.liveLog.length === 0) {
      const working = [...this.liveUnits.values()].filter(u => u.status === "working").length;
      const failed = [...this.liveUnits.values()].filter(u => u.status === "failed").length;
      this.addLog(`Strike the earth! ${this.liveUnits.size} ${this.liveUnits.size === 1 ? "agent inhabits" : "agents inhabit"} the castle (${working} at work).`, "white");
      for (const u of this.liveUnits.values()) if (u.status === "waiting") this.addLog(this.waitLine(u), "yellow");
      if (failed > 0) this.addLog(`${failed} ${failed === 1 ? "agent failed and lies" : "agents failed and lie"} in the hospital.`, "red");
      const low = this.limits.find(l => (l.left ?? 100) < 25);
      if (low) this.addLog(`Notice: ${low.name} limit is low (${Math.round(low.left)}% left).`, "yellow");
      const car = this.caravanPosition();
      if (car) this.addLog(`Scheduled task "${car.name}" waits on the western road.`, "orange");
    }
    this._makeRoom();
  }

  /** What a waiting dwarf needs from you, in one line. A past day does not know what was asked. */
  waitLine(u) {
    const a = u.ask;
    if (!a || !(a.l || a.cmd)) return `${u.name} needs you at the ${this.projectName(u.project)} door.`;
    if (a.by === "agent") return `${u.name} asks you: ${a.cmd || a.l}`;
    return `${u.name} needs you: ${BY_LABEL[a.by] || a.by} asks before "${a.l || a.cmd}"${a.r ? ": " + a.r.replace(/[.\s]+$/, "") : ""}.`;
  }

  _makeUnit(raw, taken, enterGate = false) {
    const u = {
      id: raw.id, name: dwarfName(raw.id, raw.model), parent: raw.parent || null, project: raw.project,
      title: raw.title || "", provider: raw.provider || "other", model: raw.model || "", effort: raw.effort || null,
      status: raw.status || "done", since: raw.since || this.now, born: raw.born || this.now, last: raw.last || raw.since || this.now,
      cmds: raw.cmds || [], job: raw.job ? { ...raw.job } : null, n: { ...(raw.n || {}) }, fails: raw.fails || 0, blocks: raw.blocks || 0,
      ctx: raw.ctx ?? null, _prevCtx: (raw.ctx && raw.ctx[0]) || 0, cache: raw.cache ?? null, plan: raw.plan ?? null, pr: raw.pr ?? null,
      branch: raw.branch ?? null, lines: raw.lines || 0,
      link: raw.link || null, mode: raw.mode ?? null, ask: raw.ask || null,
      x: this.world.gateSpot.x, y: this.world.gateSpot.y, path: [], speed: 12, facing: 1,
      lastActive: this.simTime, sayTimer: 0, sparkTimer: 0, waitReason: "", blockEffect: null,
      acts: [], atWork: 0,   // short jobs he still acts out; how long he has been seen at his real one, ms
    };
    this._syncUnitConsole(u, taken);
    const spot = chooseTarget(this, u, taken) || this.world.gateSpot;
    if (enterGate) {
      const fromDepot = !u.parent && this.simTime <= this._depotArrivalUntil && this.world.isWalkable(29, 8);
      u.x = fromDepot ? 29 : this.world.gateSpot.x;
      u.y = fromDepot ? 8 : this.world.gateSpot.y;
      u.enterMs = 120;
      setPath(this.world, u, spot);
    } else place(u, spot);
    return u;
  }

  _announceArrival(u) {
    if (u.parent) {
      const m = this.liveUnits.get(u.parent);
      this.addLog(`Subagent ${u.name} has arrived in ${this.projectName(u.project)} to help ${m ? m.name : "its master"}.`, "cyan");
    } else this.addLog(`${u.name} has arrived in ${this.projectName(u.project)}.`, "green");
  }

  _syncUnitConsole(u, taken) {
    syncTerminals(this, u, taken || takenSpots(this.activeUnits, u.id));
  }

  applyCommands(map) {
    if (this.held) return;
    let changed = false;
    for (const u of this.liveUnits.values()) {
      const cmds = Object.hasOwn(map, u.id) ? map[u.id] : [];
      if (!cmds.length && !u.cmds.length) continue;
      const needed = this.needsHall(u);
      u.cmds = cmds;
      if (needed !== this.needsHall(u)) changed = true;
      this._syncUnitConsole(u);
      if (this.jobOf(u)?.k === "command") routeUnit(this, u);
    }
    if (changed) this.syncHalls();
    this._makeRoom();
  }

  setPaused(val) {
    this.paused = Boolean(val);
    this._catchUp();
  }

  _catchUp() {
    if (this.held) return;
    const queued = this._queuedEvents;
    this._queuedEvents = [];
    this.applyEvents(queued);
  }

  /** Detect sharp context drop (compaction) and trigger a library scroll-binding ritual. */
  _checkCompaction(u, nextCtx) {
    const cur = (nextCtx && nextCtx[0]) || 0;
    const prev = u._prevCtx || (u.ctx && u.ctx[0]) || 0;
    if (cur > 0) u._prevCtx = cur;
    if (this.mode !== "live" || prev < 30000 || cur <= 0 || cur > prev * 0.72) return;
    const hall = this.world.halls.get(u.project);
    const sx = hall?.libBox ? hall.libBox.x + hall.libBox.w / 2 - 0.5 : u.x;
    const sy = hall?.libBox ? hall.libBox.y + 1.8 : u.y;
    const tx = hall?.stock ? hall.stock.x + 1 : sx;
    const ty = hall?.stock ? hall.stock.y + 0.5 : sy;
    this.compactions.push({ x: sx, y: sy, tx, ty, color: PROVIDER_COLOR[u.provider] || "cyan", ttl: 4.2, maxTtl: 4.2 });
    this.addLog(`${u.name} binds its scrolls in ${this.projectName(u.project)} (${fmtTokens(prev)} -> ${fmtTokens(cur)}).`, "cyan", this.simTime);
    this.onCue("store", u, 0.7);
  }

  /** The context of the agents at work. It grows with every call. Who works and is missing here has none that is known, as after a change of the model. */
  applyContext(sizes) {
    if (this.held) return;
    this._takeContext(sizes);
    this._reforge();
  }

  _takeContext(sizes) {
    for (const [id, u] of this.liveUnits) {
      if (sizes[id] || u.status === "working" || u.status === "waiting") {
        if (sizes[id]) this._checkCompaction(u, sizes[id]);
        u.ctx = sizes[id] || null;
      }
    }
  }

  /** Halls whose threads have changed enough get another look. */
  _reforge() {
    if (!this.world.syncHallMetrics(this.hallMetrics())) return;
    const before = this.world.projectOrder;
    for (const u of this.activeUnits.values()) { this._syncUnitConsole(u); this._resettle(u, before); }
  }

  /** Live updates to PR status, cache warmth, plan milestones, branch and diff size. */
  applyMeta(map) {
    if (this.held || !map) return;
    if (this._takeMeta(map)) this._reforge();
  }

  _takeMeta(map) {
    let touched = false;
    for (const [id, m] of Object.entries(map)) {
      const u = this.liveUnits.get(id);
      if (!u) continue;
      for (const k of ["pr", "cache", "plan", "branch", "lines"]) {
        if (k in m) u[k] = m[k];
      }
      touched = true;
    }
    return touched;
  }

  /** What came with the events, the sizes of the contexts and the news of the threads, is taken before the halls are built: one build does for all. */
  applyEvents(events, sizes = null, meta = null) {
    if (this.held) { this._queuedEvents = [...this._queuedEvents, ...events].slice(-300); return; }
    for (const ev of events) {
      if (ev.t && ev.t > this.now) this.now = ev.t;
      if (ev.p === "arrive" && ev.unit) {
        if (!this.liveUnits.has(ev.u)) {
          const u = this._makeUnit(ev.unit, takenSpots(this.liveUnits), true);
          this.liveUnits.set(ev.u, u);
          this._announceArrival(u);
          this.onCue("arrive", u);
        }
        continue;
      }
      if (ev.p === "leave") {
        const u = this.liveUnits.get(ev.u);
        if (u && u.parent) this.addLog(`Subagent ${u.name} has left ${this.projectName(u.project)} and the castle.`, "gray", ev.t);
        if (u) this.onCue("leave", u);
        this.world.terminals.releaseUnit(ev.u);
        this.liveUnits.delete(ev.u);
        continue;
      }
      const u = this.liveUnits.get(ev.u);
      if (!u) continue;
      u.lastActive = u.last = Math.max(u.last || 0, ev.t || this.now);

      if (ev.p === "handoff") {
        const src = ev.src ? this.liveUnits.get(ev.src) : null;
        const hall = this.world.halls.get(u.project);
        const from = src && src !== u ? src : (hall ? hall.doorPos : this.world.gateSpot);
        if (ev.s) u.provider = ev.s;
        this.handoffs.push({ fx: from.x, fy: from.y, tx: u.x, ty: u.y, toId: u.id, fromProv: ev.l || "other", toProv: ev.s || u.provider, ttl: 3.4, maxTtl: 3.4 });
        this.addLog(`${u.name} hands context over (${ev.l || "agent"} -> ${ev.s || u.provider}) in ${this.projectName(u.project)}.`, "cyan", ev.t);
        this.onCue("handoff", u);
        continue;
      }
      if (ev.p === "merge") {
        if (u.pr) u.pr = { ...u.pr, state: "merged" };
        const hall = this.world.halls.get(u.project);
        const pos = hall ? { x: hall.bounds.x + hall.bounds.w / 2, y: hall.bounds.y + 4 } : { x: u.x, y: u.y };
        this.merges.push({ x: pos.x, y: pos.y, label: ev.l || "PR", ttl: 5.0, maxTtl: 5.0 });
        this._spawnChips(pos.x, pos.y, "yellow", 10);
        this.addLog(`${ev.l || "Pull request"} merged in ${this.projectName(u.project)}!`, "green", ev.t);
        this.onCue("merge", u);
        continue;
      }
      if (ev.p === "status") {
        const prev = u.status;
        u.status = ev.s;
        u.since = ev.t || this.now;
        if (ev.s !== "working") u.job = null;
        else if ("job" in ev) {   // what it goes on with; an older recording does not tell
          if (u.job?.j !== ev.job?.j) u.atWork = 0;
          u.job = ev.job ? { ...ev.job } : null;
        }
        if (ev.s !== "waiting") u.ask = null;
        if (ev.s !== "working" && ev.s !== "done") u.acts = [];
        this._syncUnitConsole(u);
        const acts = u.acts.length > 0;   // T3 may tell in one breath that he was allowed and has finished: he acts it out first
        if (prev === "waiting" && (ev.s === "working" ? ev.l : acts && u.acts[0].s !== "block")) this.onCue(ev.l || "allowed", u);
        if (ev.s !== "working" && ev.s !== prev && !acts) this.onCue(ev.s, u);
        if (ev.s === "waiting") {
          u.waitReason = ev.l || "";
          u.ask = ev.ask || u.ask || null;
          this.addLog(this.waitLine(u), "yellow", ev.t);
        } else if (ev.s === "working" && prev === "waiting") {
          if (ev.l === "allowed") this.addLog(`${u.name} may go on in ${this.projectName(u.project)}: you allowed it.`, "green", ev.t);
          else if (ev.l === "refused") this.addLog(`${u.name} was held back in ${this.projectName(u.project)}: you refused it.`, "red", ev.t);
          else if (ev.l === "answered") this.addLog(`${u.name} resumes work in ${this.projectName(u.project)} after your answer.`, "green", ev.t);
        } else if (ev.s === "working" && prev !== "working") {
          this.addLog(`${u.name} begins "${u.title || "work"}" in ${this.projectName(u.project)}.`, "white", ev.t);
        } else if (ev.s === "done" && (prev === "working" || prev === "waiting")) {
          this.addLog(`${u.name} has finished "${u.title || "work"}" in ${this.projectName(u.project)}.`, "green", ev.t);
        } else if (ev.s === "failed") {
          this.addLog(`${u.name} has been struck down: "${u.title || "work"}" failed in ${this.projectName(u.project)}.`, "red", ev.t);
        }
        routeUnit(this, u);
      } else if (ev.p === "start") {
        // Only a status event changes the status: a call can begin while another one waits, and the last records follow the finish.
        const job = { j: ev.j, k: ev.k, l: ev.l || "", t: ev.t || this.now, x: ev.x || inferInstrument(ev.k), w: ev.w || "" };
        if (job.k === "command" && job.j != null && !u.cmds.some(c => c.j === job.j)) u.cmds = [...u.cmds, job];
        if (!u.job || job.j == null || job.t >= u.job.t) { u.job = job; u.atWork = 0; }
        if (ev.k === "say") u.sayTimer = 2.6;
        if (ev.k === "sleep") this.addLog(`${u.name} shortens its context at the bed in ${this.projectName(u.project)}.`, "blue", ev.t);
        if (ev.k === "recruit") {
          this.addLog(`${u.name} rings the bell in ${this.projectName(u.project)} to start a subagent.`, "yellow", ev.t);
          const hall = this.world.halls.get(u.project), bell = hall?.bellBox;
          this.beams.push({ fx: bell ? bell.x + 1 : u.x, fy: bell ? bell.y + 1 : u.y, tx: this.world.gateSpot.x, ty: this.world.gateSpot.y, ttl: 2.8, maxTtl: 2.8 });
        }
        if (ev.k === "wait") this.addLog(`${u.name} waits for work it left running in ${this.projectName(u.project)}: ${ev.l}.`, "cyan", ev.t);
        this._syncUnitConsole(u);
        routeUnit(this, u);
      } else if (ev.p === "label") {
        for (const job of [u.job, ...u.cmds]) {
          if (job && (ev.j == null ? job.k === ev.k : job.j === ev.j)) { job.l = ev.l; job.w = ev.w || job.w; }
        }
        if (ev.k === "command") this._syncUnitConsole(u);
      } else if (ev.p === "end") {
        const gone = ev.s === "gone";   // T3 has deleted the call or left it open: it is put away without a sound
        if (ev.k !== "wait" && ev.k !== "ask" && !gone) {
          const prevCount = u.n[ev.k] || 0;
          u.n[ev.k] = prevCount + 1;
          this._checkSkillUp(u, ev.k, prevCount, u.n[ev.k], ev.t);
        }

        if (ev.s === "block") {
          u.blocks = (u.blocks || 0) + 1;
          this.blocksToday++;
          const inst = ev.x || inferInstrument(ev.k);
          u.blockEffect = { k: ev.k, x: inst, w: ev.w || "", by: ev.by || "", r: ev.r || "", until: this.simTime + 6000 };
          this.addLog(refusalText(ev, u.name), "red", ev.t);
          this.onCue("block", u);
          this.refused.unshift({ t: ev.t || this.now, u: u.id, title: u.title, project: u.project, x: inst, w: ev.w || "", l: ev.l || "", by: ev.by || "", r: ev.r || "" });
          if (this.refused.length > 40) this.refused.pop();
        } else if (ev.s === "fail") {
          u.fails = (u.fails || 0) + 1;
          if (ev.k === "command") {
            const lbl = ev.l ? ` (${ev.l})` : "";
            this.addLog(`${u.name} cancels a command in ${this.projectName(u.project)}: it failed${lbl}.`, "red", ev.t);
          }
        } else if (ev.s === "ok" && ev.k === "store") this.world.addStockpileBlock(u.project);
        if (ev.k === "command" && ev.j != null) u.cmds = u.cmds.filter(c => c.j !== ev.j);
        const acted = !gone && this._actOut(u, ev);
        if (!acted && !gone) this._showEnd(u, ev);
        const current = u.job && (ev.j == null ? u.job.k === ev.k : u.job.j === ev.j);
        if (current || ev.job) {
          if (current || u.job?.j !== ev.job.j) u.atWork = 0;
          u.job = ev.job ? { ...ev.job } : null;
        }
        this._syncUnitConsole(u);
        if ((current || acted || ev.job) && u.status === "working") routeUnit(this, u);
      }
    }
    if (sizes) this._takeContext(sizes);   // after the events, which tell who is still at work
    if (meta) this._takeMeta(meta);
    if (events.length) this.syncHalls();
  }

  /** A job that ended before he was seen at it is acted out, in the order in which they began. When too many wait, the least important kind is left out (`ACTED`).
   *  A refusal is seen at once, instead of what waited: at the tool's place, or at the door when it was you who refused. */
  _actOut(u, ev) {
    const no = ev.s === "block", held = u.status === "waiting";
    if (!(ev.k in ACTED) || ev.w === "ToolSearch" || !(held || u.status === "working") || (held && u.ask && u.ask.by === "agent")) return false;
    const shown = ev.j == null || this.jobOf(u)?.j === ev.j;
    const con = ev.k === "command" && this.world.terminals.of(commandKey(u, ev));
    if (!no && !shown && con && this.simTime - con.since >= ACT_MS) return false;
    const act = { j: ev.j, k: ev.k, l: ev.l || "", t: ev.t - (ev.d || 0), x: ev.x || inferInstrument(ev.k), w: ev.w || "", s: ev.s, left: no ? REFUSED_MS : ACT_MS - (shown ? u.atWork : 0), stay: no && held };
    if (act.left <= 0) return false;
    if (no) { u.acts = [act]; return true; }
    const begun = u.acts.length && !u.path.length ? 1 : 0;   // the one he stands at stays first
    const wait = [...u.acts.slice(begun), act].sort((a, b) => a.t - b.t);
    if (begun + wait.length > MAX_ACTS) wait.splice(wait.reduce((low, a, i) => ACTED[a.k] < ACTED[wait[low].k] ? i : low, 0), 1);
    u.acts = [...u.acts.slice(0, begun), ...wait];
    return true;
  }

  _actDone(u) {
    this._showEnd(u, u.acts.shift());
    if (u.status === "done" && !u.acts.length) {
      this.onCue("done", u);
      this.syncHalls();
    }
    this._syncUnitConsole(u);
    routeUnit(this, u);
  }

  /** The console's screen turns green or red, and rocks fall after a failed command (not after a refused one). */
  _showEnd(u, job) {
    if (job.k !== "command") return;
    const key = commandKey(u, job), con = this.world.terminals.of(key);
    if (job.s === "fail") this._spawnCaveIn(con || u);
    if (job.s !== "block") this.onCue(job.s, u);
    this.world.terminals.release(key, job.s === "ok" ? "ok" : "fail", this.simTime + (job.s === "ok" ? 2200 : 3500));
  }

  _checkSkillUp(u, kind, oldN, newN, t) {
    const skName = SKILL_NAME[kind];
    if (!skName) return;
    const prev = skillRank(oldN), next = skillRank(newN);
    if (next.index >= 8 && next.index > prev.index) {
      const key = `${u.id}|${kind}`;
      if ((this.skillNotified.get(key) || 0) < next.index) {
        this.skillNotified.set(key, next.index);
        this.addLog(`${u.name} has become ${/^[AE]/.test(next.name) ? "an" : "a"} ${next.name} ${skName} in ${this.projectName(u.project)}!`, "cyan", t);
      }
    }
  }

  startReplay(history) { createReplay(this, history); }
  exitReplay() {
    const saved = this.replay?.terminals;
    if (this.replay) {
      this.world.needed = this.replay.needed;
      this.world.setHalls(this.replay.halls);
    }
    this.mode = "live"; this.replay = null; this.paused = false;
    this.world.setReplayMode(false);
    this.world.terminals.restore(saved || []);
    for (const u of this.liveUnits.values()) this._syncUnitConsole(u);
    this._catchUp();
  }
  setReplaySpeed(spd) { if (this.replay) this.replay.speed = spd; }
  seekReplayFraction(frac) {
    if (!this.replay) return;
    seekReplay(this, Math.round(this.replay.from + Math.max(0, Math.min(1, frac)) * (this.replay.to - this.replay.from)));
  }

  update(dtSec) {
    if (this.paused) return;
    if (this.mode === "live") {
      this.now += dtSec * 1000;
      if (this.now - this._lastIdleCheck > 15000) {
        this._lastIdleCheck = this.now;
        for (const u of this.liveUnits.values()) {
          if (u.status === "done") routeUnit(this, u);
        }
      }
      if (!this._nextSocialAt) this._nextSocialAt = this.now + 20000;
      if (dtSec < 0.25 && this.now >= this._nextSocialAt && this.world.greatSpots.length > 4) {
        this._nextSocialAt = this.now + 22000 + Math.floor(Math.random() * 12000);
        const idlers = [...this.liveUnits.values()].filter(u =>
          u.status === "done" && !u.path.length && !u.acts.length && !u.cmds.length
          && this.world.getRoom(Math.round(u.x), Math.round(u.y))?.kind === "great");
        if (idlers.length) {
          const u = idlers[Math.floor(Math.random() * idlers.length)];
          const taken = takenSpots(this.liveUnits, u.id);
          const open = this.world.greatSpots.filter(s => !taken.has(`${s.x},${s.y}`) && (s.x !== Math.round(u.x) || s.y !== Math.round(u.y)));
          if (open.length) {
            const spot = open[Math.floor(Math.random() * Math.min(open.length, 16))];
            u.face = spot.face || 0;
            setPath(this.world, u, spot);
          }
        }
      }
    } else if (this.replay) {
      stepReplay(this, dtSec);
    }

    // Expire ok/fail console glow states
    const nowT = this.simTime;
    this.world.terminals.expire(nowT);
    this._makeRoom();

    for (const u of this.activeUnits.values()) {
      if (u.sayTimer > 0) u.sayTimer = Math.max(0, u.sayTimer - dtSec);
      if (u.blockEffect && u.blockEffect.until <= nowT) u.blockEffect = null;
      if (u.path.length > 0) {
        let budget = u.speed * dtSec;
        if (u.enterMs > 0) { u.enterMs = Math.max(0, u.enterMs - dtSec * 1000); if (dtSec < 0.25) budget = Math.min(budget, 0.45); }
        while (budget > 0 && u.path.length > 0) {
          const nxt = u.path[0];
          const dx = nxt.x - u.x, dy = nxt.y - u.y;
          if (Math.abs(dx) > 0.05) u.facing = dx < 0 ? -1 : 1;
          const dist = Math.hypot(dx, dy);
          if (dist <= budget) { u.x = nxt.x; u.y = nxt.y; u.path.shift(); budget -= dist; }
          else { u.x += (dx / dist) * budget; u.y += (dy / dist) * budget; budget = 0; }
        }
        if (!u.path.length) u.facing = u.face || u.facing;
      } else if (this.stillWorks(u) && this.jobOf(u)) {
        const job = this.jobOf(u);
        if (!u.acts.length) u.atWork += dtSec * 1000;
        else if ((u.acts[0].left -= dtSec * (u.acts.length > 1 ? 1600 : 1000)) <= 0) { this._actDone(u); continue; }   // quicker when more wait
        const begun = `${job.k} ${job.j ?? job.t}`, strikes = job.k === "command" || job.k === "edit", over = job.over || job.s === "block";   // its end was heard already
        if (u.heard !== begun) { u.heard = begun; u.strokes = over ? 10 : 0; if (!strikes && !over) this.onCue(job.k, u); }
        u.sparkTimer -= dtSec;
        if (u.sparkTimer <= 0 && strikes && job.s !== "block") {
          u.sparkTimer = 1.1 + Math.random() * 0.5;
          this._spawnChips(u.x, u.y, job.k === "command" ? "gray" : Math.random() < 0.5 ? "orange" : "yellow", 3);
          if (u.strokes < 10) this.onCue(job.k, u, Math.min(1, (10 - u.strokes++) / 6));   // a long job falls silent
        }
      }
    }

    for (let i = this.particles.length - 1; i >= 0; i--) {
      const p = this.particles[i];
      p.ttl -= dtSec;
      if (p.ttl <= 0) { this.particles.splice(i, 1); continue; }
      p.x += p.vx * dtSec; p.y += p.vy * dtSec;
    }
    for (let i = this.flashes.length - 1; i >= 0; i--) {
      const f = this.flashes[i];
      f.ttl -= dtSec;
      if (f.ttl <= 0) this.flashes.splice(i, 1);
    }
    for (const list of [this.beams, this.handoffs, this.merges, this.compactions]) {
      for (let i = list.length - 1; i >= 0; i--) {
        list[i].ttl -= dtSec;
        if (list[i].ttl <= 0) list.splice(i, 1);
      }
    }
    this.stones = settle(this.stones, dtSec);
    // Caravan depot arrival fanfare & march-in window
    const car = this.caravanPosition();
    if (car && car.dt <= 0 && car.dt > -45000) {
      const key = `${car.name}|${Math.floor((this.simTime - car.dt) / 60000)}`;
      if (this._caravanAnnounced !== key) {
        this._caravanAnnounced = key;
        this._depotArrivalUntil = this.simTime + 25000;
        this._spawnChips(29, 8, "yellow", 8);
        this.onCue("caravan", { id: "caravan", x: 29, y: 8, parent: null });
      }
    }
  }

  _spawnChips(x, y, color, n) {
    if (this.particles.length > 60) return;
    for (let i = 0; i < n; i++) {
      const a = Math.random() * Math.PI * 2, sp = 1.6 + Math.random() * 2.4;
      this.particles.push({ x, y, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp, glyph: Math.random() < 0.5 ? 250 : 42, color, ttl: 0.95, maxTtl: 0.95 });
    }
  }
  /** Stones fall over a terminal, or over the dwarf if there is none. */
  _spawnCaveIn({ x, y, w = 1, h = 1 }) {
    this._lastCaveInAt = this.simTime;
    this.flashes.push({ x: x + (w - 1) / 2, y: y + (h - 1) / 2, color: "red", ttl: 1.35, maxTtl: 1.35 });
    this.stones = [...this.stones, ...rockfall({ x, y, w, h })].slice(-120);
  }
  caravanPosition() {
    if (this.mode === "replay" || !this.caravans || !this.caravans.length) return null;
    const soon = this.caravans.reduce((a, b) => (a.next < b.next ? a : b));
    const dt = soon.next - this.simTime;
    const x = dt <= 0 && dt > -45000 ? 29 : dt > 0 && dt < 120000 ? 2 + Math.round((1 - dt / 120000) * 27) : 2;
    return { x, y: 7, name: soon.name, dt };
  }
}
