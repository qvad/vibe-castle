import { tv, quiet, installTV } from "./tv.js";
import { World } from "./world.js";
import { Simulation } from "./sim.js";
import { Renderer } from "./render.js";
import { sightOf } from "./draw_tiles.js";
import { FeedClient } from "./feed.js";
import { Screens } from "./screens.js";
import { Sound } from "./sound.js";
import { Calm } from "./calm.js";
import { UI } from "./ui.js";
import { UnitNumbers } from "./numbers.js";
import { InfoCard } from "./card.js";
import { installInput } from "./input.js";
import { healthView } from "./health.js";

const mapPane = document.getElementById("map-pane");
const canvas = document.getElementById("fort-canvas");
const overview = document.getElementById("overview");
const firstHintEl = document.getElementById("first-hint");
const world = new World();
const sim = new Simulation(world);
const numbers = new UnitNumbers();
const renderer = new Renderer(canvas, world, sim);
renderer.numbers = numbers;
const sound = new Sound(renderer, sim, tv ? "all" : "off", quiet);
const calm = new Calm(world, sim, renderer);
sim.onCue = (...what) => sound.cue(...what);

let hasInitialFit = false;
let lastFrameMs = 0;
let lastDrawTs = 0;
let lastCam = {};   // where the camera stood in the last picture
let lastOvTs = 0;
let lastUpdateTs = performance.now();
let consolePollTimer = null;
let opening = 0;

// First-visit one-line hint (once per browser, hidden on TV and in calm view)
const HINT_KEY = "castle-seen-hint";
function dismissFirstHint() {
  if (!firstHintEl || firstHintEl.classList.contains("hidden")) return;
  firstHintEl.classList.add("hidden");
  try { localStorage.setItem(HINT_KEY, "1"); } catch {}
}
if (firstHintEl && !tv) {
  let seen = false;
  try { seen = Boolean(localStorage.getItem(HINT_KEY)); } catch {}
  if (!seen) {
    const isTouch = matchMedia("(pointer: coarse)").matches || "ontouchstart" in window;
    firstHintEl.textContent = isTouch
      ? "Each dwarf is an agent. Tap anything to see what it is."
      : "Each dwarf is an agent. Point at anything to see what it is.";
    firstHintEl.classList.remove("hidden");
    window.addEventListener("pointerdown", dismissFirstHint, { once: true, capture: true });
    window.addEventListener("keydown", dismissFirstHint, { once: true, capture: true });
    setTimeout(dismissFirstHint, 12000);
  }
}

function pickUnitAt(clientX, clientY) {
  const { x, y } = renderer.screenToTile(clientX, clientY), con = world.terminals.pointed(x, y, sim.activeUnits);
  if (con && sim.activeUnits.has(con.unitId)) return sim.activeUnits.get(con.unitId);   // the console of a command stands for its agent
  let best = null, bestD = 2.2;
  for (const u of sim.activeUnits.values()) {
    const d = Math.hypot(u.x - x, u.y - y);
    if (d < bestD) { bestD = d; best = u; }
  }
  return best;
}

const card = new InfoCard(mapPane, canvas, world, sim, renderer, numbers, pickUnitAt);

const feed = new FeedClient({
  onState(data, initial) {
    sim.applyState(data, initial);
    sound.setMusic(data.music);
    numbers.sync(sim);
    if (!hasInitialFit && world.projectOrder.length > 0) {
      hasInitialFit = true;
      if (!calm.on) renderer.startView();
      if (tv && !calm.on) actions.toggleCalm();
    }
    if (!calm.on) ui.render(true);
  },
  onEvents(events, sizes, meta) {
    sim.applyEvents(events, sizes, meta);
    if (events.some(e => e.p === "arrive" && e.unit && !sim.liveProjects.some(p => p.id === e.unit.project))) feed.refresh();
    numbers.sync(sim);
    if (!calm.on) ui.render(false);
  },
  onCommands(map) { sim.applyCommands(map); },
  onContext(sizes) { sim.applyContext(sizes); },
  onMeta(map) { sim.applyMeta(map); },
  onMachine(reading) { sim.machine = reading; },
  onConnection(ok, unread) {
    sim.connected = ok; sim.unread = unread;
    if (!calm.on) ui.render(true);
  },
  held: () => sim.held,
});

async function refreshConsoles(opened = false) {
  if (sim.environment || sim.mode !== "live" || (sim.paused && !opened)) return;
  let ids = [], n = 6;
  if (screens.active === "consoles") {
    if (screens.consoleUnitId) { ids = [screens.consoleUnitId]; n = 12; }
    else { ids = screens.consoleUnits().units.map(u => u.id); n = 6; }
  } else if (ui.panel === "unit" && renderer.selectedId) {
    ids = [renderer.selectedId]; n = 2;
  } else {
    return;
  }
  if (!ids.length) return;
  const data = await feed.fetchConsole(ids, n);
  screens.setConsoleData(data);
  ui.render(true);
}

function syncConsolePolling() {
  clearInterval(consolePollTimer);
  consolePollTimer = null;
  if (calm.on) return;
  if (screens.active === "consoles" || ui.panel === "unit") {
    refreshConsoles(true);
    consolePollTimer = setInterval(() => refreshConsoles(), 2000);
  }
}

function stopOpening() {
  opening++;
  ui.loading = null;
}

const actions = {
  toggleWhole() { renderer.toggleWhole(); },
  cycleZoom() { renderer.cycleZoom(); },
  toggleGfx() { renderer.toggleGfx(); ui.render(true); },
  nextSound() { sound.next(); ui.render(true); },
  toggleCalm() {
    if (calm.on) { actions.leaveCalm(); return; }
    dismissFirstHint();
    card.hide();
    stopOpening();
    screens.active = null;
    screens.consoleUnitId = null;
    screens.wallId = null;
    calm.enter();
    syncConsolePolling();
  },
  leaveCalm(keep = false) {
    if (!calm.on) return;
    calm.leave(keep);
    syncConsolePolling();
    ui.render(true);
  },
  selectNumber(n) {
    numbers.sync(sim);
    const u = numbers.unitFor(sim, n);
    if (!u) return;
    card.hide();
    renderer.selectedId = u.id;
    renderer.centerOn(u.x, u.y);
    if (ui.panel === "unit") actions.viewUnit(u.id);
    else ui.render(true);
  },
  nextUnit() {
    const list = ui.sortedUnits();
    if (!list.length) return;
    const idx = list.findIndex(u => u.id === renderer.selectedId);
    const next = list[(idx + 1) % list.length];
    renderer.selectedId = next.id;
    renderer.centerOn(next.x, next.y);
    if (ui.panel === "unit") actions.viewUnit(next.id);
    else ui.render(true);
  },
  viewSelected() {
    if (!renderer.selectedId) {
      const first = ui.sortedUnits()[0];
      if (!first) return;
      renderer.selectedId = first.id;
    }
    actions.viewUnit(renderer.selectedId);
  },
  openSelectedThread() {
    const id = screens.consoleUnitId || renderer.selectedId;
    const u = id ? sim.activeUnits.get(id) : null;
    if (u && u.link) window.open(u.link, "_blank", "noopener");
  },
  async viewUnit(id) {
    card.hide();
    stopOpening();
    screens.active = null;
    screens.consoleUnitId = null;
    renderer.selectedId = id;
    const u = sim.activeUnits.get(id);
    if (u) renderer.centerOn(u.x, u.y);
    ui.setPanel("unit");
    ui.setUnitDetail(id, { loading: true });
    syncConsolePolling();
    if (sim.mode === "live") {
      try {
        const det = await feed.fetchUnit(id);
        ui.setUnitDetail(id, { loading: false, ...det });
      } catch {
        ui.setUnitDetail(id, { loading: false, asked: u ? u.title : "", said: "", recent: [] });
      }
    } else {
      ui.setUnitDetail(id, { loading: false, asked: u ? u.title : "", said: "(replay archive)", recent: [] });
    }
  },
  toggleFollow() {
    if (!renderer.selectedId) {
      const first = ui.sortedUnits()[0];
      if (first) renderer.selectedId = first.id;
    }
    renderer.follow = !renderer.follow;
    ui.render(true);
  },
  openScreen(name) {
    if (sim.environment && !["help", "environments"].includes(name)) return;
    card.hide();
    stopOpening();
    if (screens.active === name && !screens.consoleUnitId) {
      screens.active = null;
      syncConsolePolling();
      ui.render(true);
      return;
    }
    screens.active = name;
    if (name === "environments") screens.envIndex = Math.max(0, sim.environments.indexOf(sim.environment) + 1);
    screens.consoleUnitId = null;
    screens.wallId = null;
    if (name !== "consoles" && name !== "help" && !sim.held) feed.refresh();
    syncConsolePolling();
    ui.render(true);
  },
  openSingleConsole(id) {
    if (sim.environment) return;
    card.hide();
    stopOpening();
    screens.active = "consoles";
    screens.consoleUnitId = id;
    syncConsolePolling();
    ui.render(true);
  },
  async openPanel(panel) {
    if (sim.environment && panel === "legends") return;
    if (panel === "help") { actions.openScreen("help"); return; }
    card.hide();
    stopOpening();
    screens.active = null;
    screens.consoleUnitId = null;
    if (ui.panel === panel && panel !== "now") {
      ui.setPanel("now");
      syncConsolePolling();
      return;
    }
    ui.setPanel(panel);
    syncConsolePolling();
    if (panel === "legends") {
      try {
        const days = await feed.fetchDays();
        ui.setDays(days);
        if (days.length) pastDay(days[0].day);
      } catch { ui.setDays([]); }
    }
  },
  async startReplay(day) {
    card.hide();
    const mine = ++opening;
    ui.loading = day;
    ui.render(true);
    try {
      const events = await pastDay(day);
      if (mine !== opening) return;
      sim.startReplay(events);
      numbers.sync(sim);
      ui.setPanel("now");
    } catch {
      if (mine === opening) sim.addLog(`Could not load past day archive for ${day}.`, "red");
    } finally {
      if (mine === opening) {
        ui.loading = null;
        syncConsolePolling();
        ui.render(true);
      }
    }
  },
  exitReplay() {
    card.hide();
    stopOpening();
    sim.exitReplay();
    numbers.sync(sim);
    feed.refresh();
    ui.setPanel("now");
    syncConsolePolling();
  },
  setReplaySpeed(spd) { sim.setReplaySpeed(spd); ui.render(true); },
  seekReplay(frac) { sim.seekReplayFraction(frac); ui.render(true); },
  togglePause() {
    sim.setPaused(!sim.paused);
    if (!sim.held) feed.refresh();
    ui.render(true);
  },
  back() {
    stopOpening();
    if (card.pinned) {
      card.hide();
    } else if (screens.active === "consoles" && screens.consoleUnitId) {
      screens.consoleUnitId = null;
      syncConsolePolling();
      ui.render(true);
    } else if (screens.active) {
      screens.active = null;
      syncConsolePolling();
      ui.render(true);
    } else if (ui.panel !== "now") {
      ui.setPanel("now");
      syncConsolePolling();
    } else if (sim.mode === "replay") {
      actions.exitReplay();
    } else {
      renderer.selectedId = null;
      renderer.follow = false;
      ui.render(true);
    }
  },
};

const screens = new Screens(sim, renderer, actions);
const ui = new UI(sim, renderer, screens, actions, sound, numbers);
screens.ui = ui;
if (tv) installTV(actions, calm, renderer, screens, ui, sound);
installInput({ canvas, overview, world, sim, renderer, screens, ui, calm, card, actions, pickUnitAt });

let copy = null;
function pastDay(day) {
  if (copy?.day !== day || Date.now() - copy.at > 60000) {
    const mine = copy = { day, at: Date.now(), events: feed.fetchHistory(day) };
    mine.events.catch(() => { if (copy === mine) copy = null; });
  }
  return copy.events;
}

window.addEventListener("resize", () => { renderer.resize(); if (!calm.on) ui.render(true); });

/** Something runs or flies about, so the picture has to change as often as it can. */
function lively() {
  if (calm.glide || renderer.builders?.active.size || sim.particles.length || sim.flashes.length
      || sim.handoffs?.length || sim.merges?.length || sim.compactions?.length || sim.beams?.length) return true;
  for (const u of sim.activeUnits.values()) if (u.path.length) return true;
  const inSight = sightOf(renderer);
  if (renderer.builders?.masons.some(m => m.path.length && inSight(m.x, m.y))) return true;
  for (const c of world.terminals.all) if (c.state === "run") return tv;
  return false;
}

/** So many ms lie between two pictures. Where the camera or a dwarf moves, a desk gets all that its screen can show. */
function stepMs() {
  if (tv) return lively() ? 48 : 80;
  const { camX, camY, tile } = renderer, moved = camX !== lastCam.camX || camY !== lastCam.camY || tile !== lastCam.tile;
  return moved || lively() ? 15 : 30;
}

/** The next frame. A television is asked for one only when it is due, so it can rest in between. */
function nextFrame(wait) {
  if (wait > 20) setTimeout(requestAnimationFrame, wait - 10, loop);
  else requestAnimationFrame(loop);
}

function loop(ts) {
  const step = stepMs(), due = step - (ts - lastDrawTs);
  if (document.hidden || due > 0) {
    if (document.hidden) lastUpdateTs = ts;
    return nextFrame(tv ? due : 0);
  }
  nextFrame(tv ? step : 0);
  const dtSec = Math.min(0.12, Math.max(0, (ts - lastUpdateTs) / 1000));
  lastUpdateTs = ts; lastDrawTs = ts;
  lastCam = { camX: renderer.camX, camY: renderer.camY, tile: renderer.tile };

  const t0 = performance.now();
  const prevVer = world.version;
  sim.update(dtSec);
  numbers.sync(sim);
  calm.update(dtSec);
  if (!screens.active) {
    renderer.render(ts);
    if (!calm.on) {
      if (!lastOvTs || (world.version === prevVer && ts - lastOvTs >= 250)) {
        lastOvTs = ts;
        renderer.renderOverview(overview, ts);
      }
      card.refresh(ts);
    }
  }
  if (!calm.on) ui.render(false);
  lastFrameMs = +(performance.now() - t0).toFixed(2);
}

window.fort = {
  debug() {
    let blocked = 0;
    const units = [];
    for (const u of sim.activeUnits.values()) {
      const rx = Math.round(u.x), ry = Math.round(u.y);
      if (!world.isWalkable(rx, ry)) blocked++;
      units.push({
        id: u.id, name: u.name, num: numbers.of(u.id), status: u.status, kind: u.job ? u.job.k : null, shown: (sim.jobOf(u) || {}).k || null, project: u.project,
        cmds: u.cmds.map(c => c.j), x: rx, y: ry, inst: sim.unitInstrument(u),
        bubble: sim.unitBubble(u), room: world.getRoom(rx, ry), walking: u.path.length > 0,
      });
    }
    return {
      mode: sim.mode, paused: sim.paused, time: Math.round(sim.simTime), frameMs: lastFrameMs,
      selected: renderer.selectedId, camera: { x: renderer.camX, y: renderer.camY, tile: renderer.tile },
      halls: [...world.projectOrder], units, blocked, log: sim.log.map(x => x.text),
      gfx: renderer.gfx, sound: sound.mode, health: healthView(sim.health),
      calm: calm.on, stop: calm.on && calm.stop ? { kind: calm.stop.kind, x: calm.stop.x, y: calm.stop.y } : null,
      screen: screens.active ? (screens.consoleUnitId ? "console" : screens.active) : (ui.panel !== "now" ? ui.panel : null),
      consoles: world.terminals.all.map(c => ({ project: c.project, x: c.x, y: c.y, n: c.n, key: c.key, unit: c.unitId, state: c.state })),
      numbers: numbers.snapshot(),
      card: card.debugState(),
      bubbles: renderer.lastBubbles,
    };
  },
};

feed.start();
feed.fetchDays().then(d => ui.setDays(d)).catch(() => {});
requestAnimationFrame(loop);
