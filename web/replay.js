// Legends day replay engine (60x / 300x / 1200x, skips >10 min quiet stretches; who rests leaves after 1 h, who works or waits stays)

import { inferInstrument } from "./palette.js";
import { dwarfName, refusalText } from "./names.js";
import { routeUnit, takenSpots } from "./path.js";

const ONE_HOUR = 3600 * 1000;
const SKIP_GAP = 10 * 60 * 1000;

export function createReplay(sim, history) {
  const rawUnits = history.units || [];
  const events = history.events || [];
  const firstT = events.length ? events[0][0] : history.from;
  sim.replayLog = [];
  sim.replay = {
    halls: sim.replay?.halls || sim.world.projectOrder,
    needed: sim.replay?.needed || sim.world.needed,
    terminals: sim.replay?.terminals || sim.world.terminals.save(),
    day: history.day, from: history.from, to: history.to, speed: 300,
    time: firstT, events, evIdx: 0, rawUnits, units: new Map(), counts: {}, fails: 0, blocks: 0,
  };
  sim.mode = "replay";
  sim.paused = false;
  sim.world.setReplayMode(true);
  seekReplay(sim, firstT);
  sim.addLog(`Replay of ${history.day} begins.`, "cyan", firstT);
}

const isBusy = u => u.status === "working" || u.status === "waiting";
const jobOf = (k, res, t, x) => ({ k, l: "", t, x: x || inferInstrument(k), w: "", s: res === "block" ? res : "", over: res === "block" || res === "fail" });   // how it ended is told at once

export function seekReplay(sim, targetT) {
  const rp = sim.replay;
  if (!rp) return;
  rp.units.clear();
  sim.world.terminals.reset();
  rp.counts = {};
  rp.fails = 0;
  rp.blocks = 0;
  rp.time = targetT;
  const stateByIdx = new Map();
  let idx = 0;
  const evs = rp.events;
  while (idx < evs.length && evs[idx][0] <= targetT) {
    const ev = evs[idx++];
    const [t, uIdx, kind, res, extra] = ev;
    let st = stateByIdx.get(uIdx);
    if (!st) stateByIdx.set(uIdx, st = { status: "working", since: t, last: t, job: null, ask: null, n: {}, fails: 0, blocks: 0 });
    st.last = t;
    if (kind === "status") {
      st.status = res;
      st.since = t;
      if (res !== "working") st.job = null;
      st.ask = res === "waiting" && extra ? { by: extra, kind: extra === "agent" ? "question" : "command", l: "", cmd: "", r: "", t, options: [] } : null;
    } else {
      if (isBusy(st)) st.job = jobOf(kind, res, t, extra);
      st.n[kind] = (st.n[kind] || 0) + 1;
      rp.counts[kind] = (rp.counts[kind] || 0) + 1;
      if (res === "fail") { st.fails++; rp.fails++; }
      else if (res === "block") { st.blocks++; rp.blocks++; }
    }
  }
  rp.evIdx = idx;

  const needed = new Set();
  for (const [idx, st] of stateByIdx) {
    if (isBusy(st) && rp.rawUnits[idx]) needed.add(rp.rawUnits[idx].project);
  }
  sim.world.needed = new Map();
  sim.world.assignHalls(needed);
  const taken = new Set();
  for (const [uIdx, st] of stateByIdx) {
    if (!isBusy(st) && targetT - st.last > ONE_HOUR) continue;
    const raw = rp.rawUnits[uIdx];
    if (!raw) continue;
    const merged = { ...raw, status: st.status, since: st.since, last: st.last, job: st.job, ask: st.ask, n: st.n, fails: st.fails, blocks: st.blocks };
    const u = sim._makeUnit(merged, taken, false);
    u.lastActive = st.last;
    rp.units.set(u.id, u);
  }
}

function announce(sim, raw, status, t) {
  if (!raw) return;
  const who = dwarfName(raw.id, raw.model), title = raw.title || "work", hall = sim.projectName(raw.project);
  if (status === "done") sim.addLog(`${who} has finished "${title}" in ${hall}.`, "green", t);
  else if (status === "failed") sim.addLog(`${who} has been struck down: "${title}" failed in ${hall}.`, "red", t);
  else if (status === "waiting") sim.addLog(`${who} needs you at the ${hall} door.`, "yellow", t);
}

export function stepReplay(sim, dtSec) {
  const rp = sim.replay;
  if (!rp) return;
  const evs = rp.events;
  rp.time += dtSec * 1000 * rp.speed;

  if (rp.evIdx < evs.length && evs[rp.evIdx][0] - rp.time > SKIP_GAP) rp.time = evs[rp.evIdx][0] - 2000;
  if (rp.time >= rp.to) { rp.time = rp.to; sim.paused = true; }

  const taken = takenSpots(rp.units);
  const changed = new Map();
  let processed = 0;
  while (rp.evIdx < evs.length && evs[rp.evIdx][0] <= rp.time && processed < 4000) {
    const [t, uIdx, kind, res, extra, by, r] = evs[rp.evIdx++];
    processed++;
    let c = changed.get(uIdx);
    if (!c) changed.set(uIdx, c = { status: null, since: t, last: t, job: null, ask: null, n: {}, fails: 0, blocks: 0, caveIn: false, no: null });
    c.last = t;
    if (kind === "status") {
      c.status = res;
      c.since = t;
      c.job = null;
      c.ask = res === "waiting" && extra ? { by: extra, kind: extra === "agent" ? "question" : "command", l: "", cmd: "", r: "", t, options: [] } : null;
      announce(sim, rp.rawUnits[uIdx], res, t);
      continue;
    }
    c.job = jobOf(kind, res, t, extra);
    c.n[kind] = (c.n[kind] || 0) + 1;
    rp.counts[kind] = (rp.counts[kind] || 0) + 1;
    if (res === "fail") { c.fails++; rp.fails++; if (kind === "command") c.caveIn = true; }
    else if (res === "block") {
      c.blocks++;
      rp.blocks++;
      c.no = { x: c.job.x, w: "", by, r };
      const raw = rp.rawUnits[uIdx];
      if (raw) sim.addLog(refusalText(c.no, dwarfName(raw.id, raw.model)), "red", t);
    }
  }

  for (const [uIdx, c] of changed) {
    const raw = rp.rawUnits[uIdx];
    if (!raw) continue;
    let u = rp.units.get(raw.id);
    const before = u && u.status;
    if (!u) {
      u = sim._makeUnit({ ...raw, status: c.status || "working", since: c.since, last: c.last, job: null, ask: c.ask, n: {}, fails: 0, blocks: 0 }, taken, false);
      rp.units.set(u.id, u);
    } else if (c.status) {
      u.status = c.status; u.since = c.since; u.ask = c.ask;
    }
    u.lastActive = u.last = c.last;
    u.job = !isBusy(u) ? null : c.job || (c.status ? null : u.job);
    for (const [k, n] of Object.entries(c.n)) u.n[k] = (u.n[k] || 0) + n;
    u.fails += c.fails;
    u.blocks = (u.blocks || 0) + c.blocks;
    if (!isBusy(u)) u.blockEffect = null;
    else if (c.no) u.blockEffect = { ...c.no, until: rp.time + 1500 * rp.speed };
    sim._syncUnitConsole(u);
    if (c.caveIn && isBusy(u)) {
      const con = sim.world.terminals.of(`u:${u.id}`);
      sim._spawnCaveIn(con || u);
      sim.onCue("fail", u);
    }
    if (c.no) sim.onCue("block", u);
    else if (before === "waiting" && u.status === "working") sim.onCue("allowed", u);
    if (u.status !== before && u.status !== "working") sim.onCue(u.status, u);
    routeUnit(sim, u);
  }

  if (changed.size) sim.syncHalls();
  for (const [id, u] of rp.units) {
    if (!isBusy(u) && rp.time - u.lastActive > ONE_HOUR) { sim.world.terminals.releaseUnit(id); rp.units.delete(id); }
  }
}
