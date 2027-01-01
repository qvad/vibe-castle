// One source of truth for plain-word job lines, "What is this?" cards, key groups, and Help.
import { BY_LABEL } from "./palette.js";
import { aheadOf, contextOf, fmtElapsed, fmtQuiet, fmtTokens, leftOf, providerOf } from "./names.js";
import { healthView } from "./health.js";

const CLEAN = s => String(s || "").trim();

export function hallColor(world, projectId) {
  const hall = world && world.halls.get(projectId);
  const acc = hall && hall.theme && hall.theme.accent;
  if (!acc) return "gray";
  return acc === "dyellow" ? "yellow" : acc;
}

/** Plain-English description of what an agent is doing right now, with its real object. */
export function describeJob(sim, u) {
  if (!u) return { text: "", cls: "c-gray", time: "" };
  if (u.status === "waiting") {
    const since = (u.ask && u.ask.t) || u.since || sim.simTime;
    const time = fmtElapsed(sim.simTime - since);
    if (u.ask) {
      const a = u.ask;
      const parts = a.by === "agent"
        ? [a.l, a.cmd].filter((x, i, all) => CLEAN(x) && x !== all[i - 1])
        : [a.l || a.cmd, a.r].filter((x, i, all) => CLEAN(x) && x !== all[i - 1]);
      const head = a.by === "agent" ? "Asks you" : `Needs OK (${BY_LABEL[a.by] || a.by})`;
      return { text: `${head}: ${parts.join(": ") || "your input"}`, cls: "bg-wait", time };
    }
    return { text: `Asks you: ${u.waitReason || "your input"}`, cls: "bg-wait", time };
  }
  if (u.status === "done") return { text: "Finished, resting", cls: "c-green", time: fmtElapsed(sim.simTime - (u.since || sim.simTime)) };
  if (u.status === "failed") return { text: "Failed, in the hospital", cls: "c-red", time: fmtElapsed(sim.simTime - (u.since || sim.simTime)) };
  if (u.status === "stopped") return { text: "Stopped", cls: "c-gray", time: fmtElapsed(sim.simTime - (u.since || sim.simTime)) };
  if (sim.environment) return { text: sim.environment.name, cls: "c-cyan", time: fmtElapsed(sim.simTime - u.since) };

  const job = sim.jobOf(u);
  if (job && sim.mode === "replay") {
    const ago = Math.max(0, sim.simTime - (job.t || sim.simTime));
    if (ago >= 600000) return { text: `Quiet for ${fmtQuiet(ago)}`, cls: "c-gray", time: "" };
    const plain = jobPhrase(job);
    return { text: plain.text, cls: plain.cls, time: `${fmtElapsed(ago)} ago` };
  }
  if (job) {
    const plain = jobPhrase(job);
    return { ...plain, time: fmtElapsed(sim.simTime - (job.t || u.since || sim.simTime)) };
  }
  const quietMs = Math.max(0, sim.simTime - (u.last || u.since || sim.simTime));
  if (quietMs >= 600000) return { text: `Quiet for ${fmtQuiet(quietMs)}`, cls: "c-yellow", time: "" };
  return { text: "Thinks", cls: "c-cyan", time: fmtElapsed(quietMs) };
}

/** Names of tools that say no more than that a command runs. */
const ANY_COMMAND = /^(run|exec|execute)?[ _]?(shell|bash|terminal)?[ _]?(command)?$/i;
const waitsFor = what => /^wait(s|ing)?\b/i.test(what) ? what.replace(/^wait(s|ing)?\b/i, "Waits") : `Waits for ${what}`;

function jobPhrase(job) {
  const k = job.k || "", x = job.x || "", w = CLEAN(job.w), l = CLEAN(job.l);
  const toolClean = w.replace(/:\s+/g, " ");
  const same = l && l.replaceAll("_", " ").toLowerCase() === w.replaceAll("_", " ").toLowerCase();
  const obj = same || ANY_COMMAND.test(l) ? "" : l;

  if (job.s === "block") return { text: `Refused: ${w || obj || "call"}`, cls: "c-red" };
  if (k === "command" || x === "console") {
    const prog = ANY_COMMAND.test(w) ? "" : w;
    const body = prog && obj ? `${prog} (${obj})` : (prog || obj || "a command");
    return { text: `Runs ${body}`, cls: "c-white" };
  }
  if (k === "edit" || x === "hammer") {
    const verb = /^write/i.test(w) ? "Writes" : "Edits";
    return { text: obj ? `${verb} ${obj}` : `${verb} a file`, cls: "c-white" };
  }
  if (x === "book") return { text: obj ? `Reads ${obj}` : "Reads a file", cls: "c-white" };
  if (x === "lens") {
    if (/toolsearch/i.test(w)) return { text: obj ? `Finds tool "${obj}"` : "Finds a tool", cls: "c-white" };
    return { text: obj ? `Searches for "${obj}"` : "Searches files", cls: "c-white" };
  }
  if (x === "orb") return { text: obj ? `Searches web for "${obj}"` : "Searches the web", cls: "c-white" };
  if (x === "portal") {
    if (/webfetch|web_fetch/i.test(w)) return { text: obj ? `Opens ${obj}` : "Opens a web page", cls: "c-white" };
    return { text: toolClean ? `Uses ${toolClean}${obj ? `: ${obj}` : ""}` : (obj ? `Opens ${obj}` : "Uses browser"), cls: "c-white" };
  }
  if (k === "recruit") return { text: obj ? `Starts a subagent: ${obj}` : "Starts a subagent", cls: "c-yellow" };
  if (k === "wait") return { text: obj ? waitsFor(obj) : "Waits for background work", cls: "c-cyan" };
  if (k === "sleep") return { text: "Shortens its context", cls: "c-blue" };
  if (k === "store") return { text: "Saves a checkpoint", cls: "c-gray" };
  if (k === "say") return { text: "Writes an answer", cls: "c-white" };
  if (k === "think") return { text: obj ? `Updates plan: ${obj}` : "Thinks", cls: "c-cyan" };
  if (k === "order") return { text: "Reads your message", cls: "c-white" };
  if (k === "error") return { text: "Recovers from error", cls: "c-red" };
  if (x === "letter") return { text: obj ? `Sends message: ${obj}` : "Sends a message", cls: "c-white" };
  if (x === "memory") return { text: toolClean ? `Uses ${toolClean}${obj ? `: ${obj}` : ""}` : "Uses memory", cls: "c-white" };
  if (x === "clock") return { text: obj ? waitsFor(obj) : `Uses ${toolClean || "timer"}`, cls: "c-cyan" };
  if (x === "list") return { text: obj ? `${obj}` : `Uses ${toolClean || "plan"}`, cls: "c-white" };
  if (x === "key") return { text: obj ? `Needs secret: ${obj}` : "Uses credentials", cls: "c-yellow" };
  if (x === "horn") return { text: toolClean ? `Uses ${toolClean}${obj ? `: ${obj}` : ""}` : "Coordinates agents", cls: "c-yellow" };
  if (toolClean) return { text: `Uses ${toolClean}${obj ? `: ${obj}` : ""}`, cls: "c-white" };
  return { text: obj || "Works", cls: "c-white" };
}

/** Short literal tool name (<= 10 chars) shown beside the icon in bubbles at >= 32px. */
export function shortToolLabel(sim, u, kind) {
  if (!u || kind === "permission" || kind === "question" || kind === "think") return "";
  const job = kind === "block" ? u.blockEffect : sim.jobOf(u);
  if (!job) return "";
  let raw = CLEAN(job.w);
  if (!raw) {
    if (job.k === "command") raw = "Bash";
    else if (job.k === "edit") raw = "Edit";
    else if (job.k === "read") raw = "Read";
    else if (job.k === "search") raw = "WebSearch";
    else if (job.k === "recruit") raw = "Agent";
    else if (job.k === "wait") raw = "Wait";
    else if (job.k === "say") raw = "Answer";
    else if (job.k === "store") raw = "Save";
    else return "";
  }
  // Drop "server: " prefix only when the full string exceeds 10 chars so MCP tool name fits
  if (raw.includes(": ") && raw.length > 10) raw = raw.split(": ").slice(1).join(" ");
  if (raw.toLowerCase() === "shell") raw = "Bash";
  return raw.length > 10 ? raw.slice(0, 9).trimEnd() + "…" : raw;
}

// ---- Exact shared texts for "What is this?" cards and Help ----
export const ROOM_TEXT = {
  forge:     { title: "THE FORGE",  body: "Agents edit files here." },
  library:   { title: "THE LIBRARY", body: "Agents read files and search here. At the globe they use the web." },
  desk:      { title: "THE WRITING DESK", body: "An agent sits here while its model thinks." },
  levers:    { title: "THE MACHINE", body: "All other tools are used here, such as those of MCP servers." },
  bell:      { title: "THE BELL",   body: "An agent rings it to start a subagent, which comes in as a small dwarf." },
  bed:       { title: "THE BED",    body: "An agent lies down here while it shortens its context." },
  stockpile: { title: "THE STORE",  body: "Every block on the rack is a saved checkpoint, up to nine." },
  mine:      { title: "THE MINE",   body: "Every command that runs has a console of its own here. Green: it worked. Red: it failed. The mine is dug further when more are needed." },
  door:      { title: "DOOR",       body: "An agent waits here when it needs you." },
  garden:    { title: "GARDEN",     body: "Nobody has to work here." },
  great:     { title: "GREAT HALL", body: "Agents that have finished rest here for two hours." },
  racks:     { title: "LIMITS LEFT", body: "Ten barrels are a full limit. What a provider has used up is empty. Open red barrels were used ahead of pace: at an even pace they would still be full." },
  dormitory: { title: "DORMITORY",  body: "Agents that finished more than two hours ago sleep here. After twelve hours they leave." },
  infirmary: { title: "HOSPITAL",   body: "Agents whose last run failed lie here, with a red mark." },
  lodge:     { title: "BUILDERS' ROOM", body: "The builders wait here. When a hall gets a new owner or a new plan, they run there and rebuild it." },
  corridor:  { title: "CORRIDOR",   body: "The way from the gate to all halls." },
  gate:      { title: "GATE",       body: "New agents come in here." },
  bridge:    { title: "BRIDGE",     body: "Crosses the brook to the gate." },
  brook:     { title: "BROOK",      body: "Water flowing across the surface." },
  wall:      { title: "CASTLE WALL", body: "Stone wall above the gate." },
  depot:     { title: "SCHEDULE",   body: "A cart brings every scheduled task." },
  mill:      { title: "MILL = PROCESSOR",         body: "The wheel turns faster the more this computer has to do." },
  cistern:   { title: "CISTERN = RAM",            body: "The water rises with the memory in use." },
  smelter:   { title: "SMELTERS = GRAPHICS CARDS", body: "Each furnace is a card and glows with its load. The gauge beside it shows its memory." },
};

/** The places in the order of the help. */
export const WORKSHOPS = ["forge", "library", "desk", "levers", "mine", "bell", "bed", "stockpile"], ROOMS = ["door", "garden", "great", "racks", "dormitory", "infirmary", "lodge", "gate", "depot"], WORKS = ["mill", "cistern", "smelter"];

const inRect = (x, y, r) => x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h;

/** Finds what is under tile (tx, ty) for the "What is this?" card. */
export function pickHoverTarget(world, sim, tx, ty, dwarf = null) {
  if (dwarf) return { type: "dwarf", unit: dwarf, room: world.getRoom(tx, ty) };
  if (!world.inBounds(tx, ty)) return null;

  // 1. Places that the world names itself (plus Great Hall linked-environment portal when links exist)
  if ((sim.environments || []).length && tx >= 40 && tx <= 43 && ty >= 13 && ty <= 15) {
    return { type: "portal", kind: "portal", room: { kind: "great" } };
  }
  for (const p of (world.places || [])) {
    if (inRect(tx, ty, p)) return { type: "place", kind: p.id, room: world.getRoom(tx, ty) };
  }

  // 2. Consoles, workshops, rooms and halls
  const con = world.terminals.pointed(tx, ty, sim.activeUnits);
  if (con) return { type: "room", kind: "mine", project: con.project, terminal: con, room: { project: con.project, kind: "mine" } };
  const room = world.getRoom(tx, ty);
  if (room && room.kind && room.kind !== "surface") {
    return { type: room.kind === "hall" ? "hall" : "room", kind: room.kind, project: room.project, room };
  }
  // Hall walls & name boards count as that hall
  for (const hall of world.halls.values()) {
    if (hall.bounds && inRect(tx, ty, hall.bounds)) {
      return { type: "hall", kind: "hall", project: hall.id, room: { project: hall.id, kind: "hall" } };
    }
  }
  return null;
}

export function prSummary(pr) {
  if (!pr) return null;
  const head = pr.draft ? `Draft PR #${pr.n}` : `PR #${pr.n}`;
  const diff = (pr.add || pr.del) ? ` +${pr.add} -${pr.del}` : "";
  const state = pr.state === "merged" ? "merged"
    : pr.merge === "conflict" ? "conflict"
    : pr.checks === "fail" ? "CI failing"
    : pr.checks === "pass" ? (pr.review === "approved" ? "CI passing · Approved" : "CI passing")
    : pr.checks === "pending" ? "CI running" : pr.state;
  const color = pr.state === "merged" ? "magenta" : (pr.checks === "fail" || pr.merge === "conflict") ? "red" : pr.checks === "pass" ? "green" : "yellow";
  return { text: `${head}${diff}${state ? ` · ${state}` : ""}`, color };
}

export function cacheSummary(cache, simTime) {
  if (!cache) return null;
  const left = cache[1] ? cache[1] - simTime : null;
  const warm = cache[0] >= 0.25 && (left == null || left > 0);
  const state = !warm ? "cooled" : left == null ? "warm" : left < 60000 ? `cooling (${fmtElapsed(left)} left)` : `warm (${fmtElapsed(left)} left)`;
  return { text: `Cache: ${state}`, color: !warm ? "gray" : left != null && left < 60000 ? "cyan" : "yellow" };
}

/** Builds { title, titleColor, lines: [{ text, color }] } with live numbers for a hover target. */
export function describeTarget(world, sim, target, numbers = null) {
  if (!target) return null;
  const units = [...sim.activeUnits.values()];

  if (target.type === "portal") {
    const envs = sim.environments || [];
    const statusLabel = { linked: "Linked", error: "Last connection failed", expired: "Link expired" };
    const lines = envs.slice(0, 6).map(e => ({
      text: `${e.name}: ${statusLabel[e.status] || e.status}${e.status === "linked" ? ` · ${e.working} working` : ""}`,
      color: e.status === "error" ? "red" : e.status === "expired" ? "gray" : e.working > 0 ? "cyan" : "green",
    }));
    lines.push({ text: "Press V or select the castle name to switch.", color: "gray" });
    return { title: "LINKED ENVIRONMENTS", titleColor: "cyan", lines };
  }

  if (target.type === "dwarf") {
    const u = target.unit;
    const num = numbers ? numbers.of(u.id) : null;
    const job = describeJob(sim, u);
    const proj = sim.projectName(u.project);
    const title = u.title || "(untitled)";
    const lines = [
      { text: `${proj}: ${title}`, color: "white" },
      { text: job.time ? `${job.text} (${job.time})` : job.text, color: job.cls === "bg-wait" ? "yellow" : "cyan" },
    ];
    if (u.model) {
      lines.push({ text: u.effort ? `${u.model}, ${u.effort}` : u.model, color: "gray" });
    }
    const fill = contextOf(u.ctx);
    if (fill) lines.push({ text: `Context: ${fill.long}`, color: fill.color });
    const cacheLine = cacheSummary(u.cache, sim.simTime);
    if (cacheLine) lines.push(cacheLine);
    if (u.plan && u.plan[2] > 0) lines.push({ text: `Plan: ${u.plan[0]}/${u.plan[2]} steps done`, color: u.plan[0] >= u.plan[2] ? "green" : "cyan" });
    const prLine = prSummary(u.pr);
    if (prLine) lines.push(prLine);
    if (u.branch) lines.push({ text: `Workspace: ${u.branch}`, color: "gray" });
    return { title: num ? `#${num} ${u.name}` : u.name, titleColor: "yellow", lines };
  }

  if (target.type === "hall") {
    const name = sim.projectName(target.project).toUpperCase();
    const hall = world.halls.get(target.project);
    const here = units.filter(u => u.project === target.project && (u.status === "working" || u.status === "waiting")), busy = here.length;
    const live = busy === 0 ? "No agents at work." : busy === 1 ? "1 agent at work." : `${busy} agents at work.`;
    const lines = [{ text: `A hall is a project. ${live}`, color: "white" }];
    const fills = here.map(u => ({ name: u.name, ...contextOf(u.ctx) })).filter(f => f.used).sort((a, b) => b.share - a.share);
    if (fills.length === 1) lines.push({ text: `Context: ${fills[0].long}`, color: fills[0].color });
    else if (fills.length) lines.push({ text: `Context: ${fmtTokens(fills.reduce((sum, f) => sum + f.used, 0))} tokens in ${fills.length} agents.${fills[0].pct == null ? "" : ` Fullest: ${fills[0].name}, ${fills[0].pct}%`}`, color: fills[0].color });
    const prLine = prSummary(here.find(u => u.pr)?.pr || hall?.pr);
    if (prLine) lines.push(prLine);
    return { title: name, titleColor: hallColor(world, target.project), lines };
  }

  const kind = target.kind;
  const base = ROOM_TEXT[kind];
  if (!base) return null;
  const lines = [];

  if (kind === "mine") {
    const con = target.terminal && world.terminals.at(target.terminal.x, target.terminal.y);
    if (con && con.state !== "off" && con.job) return describeConsole(sim, con, numbers);
    const n = (world.terminals.mines.get(target.project) || []).filter(c => c.state === "run").length;
    lines.push({ text: base.body, color: "white" }, { text: n === 1 ? "1 command runs now." : `${n || "No"} commands run now.`, color: "cyan" });
  } else if (kind === "forge") {
    const n = units.filter(u => {
      const r = world.getRoom(Math.round(u.x), Math.round(u.y));
      return r && r.kind === "forge" && (!target.project || r.project === target.project) && (u.status === "working" || u.status === "waiting");
    }).length;
    lines.push({ text: `${base.body} Now: ${n}`, color: "white" });
  } else if (kind === "great" || kind === "dormitory" || kind === "infirmary") {
    const n = units.filter(u => {
      const r = world.getRoom(Math.round(u.x), Math.round(u.y));
      return r && r.kind === kind;
    }).length;
    lines.push({ text: `${base.body} Now: ${n}`, color: "white" });
  } else if (kind === "racks") {
    lines.push({ text: base.body, color: "white" });
    const racks = world.hideLimits ? [] : world.racks;
    if (racks.length) {
      const parts = racks.map(lim => {
        const { pct } = leftOf(lim), ahead = aheadOf(lim, sim.simTime);
        const burn = lim.burn ? `, -${lim.burn}%/h${lim.eta ? ` (~${fmtElapsed(lim.eta)} left)` : ""}` : "";
        const rst = lim.resets > sim.simTime ? `, resets in ${fmtElapsed(lim.resets - sim.simTime)}` : "";
        return `${providerOf(lim).toUpperCase()} ${pct}% left${ahead ? `, ${ahead}% ahead of pace` : ""}${burn}${rst}`;
      });
      lines.push({ text: parts.join(" · "), color: "yellow" });
    }
  } else if (kind === "depot") {
    const car = sim.caravanPosition();
    const next = car ? (car.dt <= 0 ? ` Now at depot: ${car.name}` : ` Next: ${car.name} in ${fmtElapsed(car.dt)}`) : "";
    lines.push({ text: `${base.body}${next}`, color: "white" });
  } else if (kind === "mill") {
    const view = healthView(sim.health);
    const live = view && view.cpu ? ` Now ${view.cpu.text}` : view === null ? " Now ?" : "";
    lines.push({ text: `${base.body}${live}`, color: "white" });
  } else if (kind === "cistern") {
    const view = healthView(sim.health);
    const live = view && view.ram ? ` Now ${view.ram.text}: ${view.ram.amount.replace(" / ", " of ")}` : view === null ? " Now ?" : "";
    lines.push({ text: `${base.body}${live}`, color: "white" });
  } else if (kind === "smelter") {
    lines.push({ text: base.body, color: "white" });
    const view = healthView(sim.health);
    if (view && view.gpus && view.gpus.length) {
      const shown = view.gpus.slice(0, 3).map(g => {
        if (g.asleep) return `${g.model}: asleep`;
        const mem = g.vram ? ` (${g.vram.text})` : "";
        return `${g.model}: ${g.text}${mem}`;
      });
      if (view.gpus.length > 3) shown.push(`+${view.gpus.length - 3} more`);
      lines.push({ text: shown.join(" · "), color: "cyan" });
    } else if (view === null) {
      lines.push({ text: "Now ?", color: "gray" });
    }
  } else {
    lines.push({ text: base.body, color: "white" });
  }
  return { title: base.title, titleColor: "yellow", lines };
}

/** A lit console: its command, for how long it runs or how it ended, and whose it is. */
function describeConsole(sim, con, numbers) {
  const { l, w, t } = con.job, u = sim.activeUnits.get(con.unitId), num = u && numbers ? numbers.of(u.id) : null;
  const text = jobPhrase({ k: "command", l, w }).text, what = text.replace(/^Runs /, "");
  const line = con.key === null ? (con.state === "ok" ? { text: `It worked: ${what}`, color: "green" } : { text: `It failed: ${what}`, color: "red" })
    : { text: `${text} (${fmtElapsed(sim.simTime - (t || con.since))})`, color: "cyan" };
  const lines = [line];
  if (u) lines.push({ text: `${num ? `#${num} ` : ""}${u.name}`, color: "yellow" });
  lines.push({ text: sim.projectName(con.project), color: "gray" });
  return { title: "CONSOLE", titleColor: "yellow", lines };
}

/** Four named control groups shared by #menu-keys and Help. */
export function buildKeyGroups(ui) {
  const sndLabel = { all: ui.sound.music.length ? "Music" : "Sounds", work: "Sounds only", off: "Silence" }[ui.sound.then];
  const gfxLabel = ui.renderer.gfx ? "Text" : "Graphics";
  const pauseLabel = ui.sim.paused ? "Play" : "Pause";
  return [
    {
      name: "SHOW",
      items: [
        { k: "u", label: "Agents",      run: () => ui.actions.openPanel("units") },
        ...(ui.sim.environment ? [] : [
          { k: "c", label: "Consoles",    run: () => ui.actions.openScreen("consoles") },
          { k: "t", label: "Tools",       run: () => ui.actions.openScreen("tools") },
          { k: "b", label: "Permissions", run: () => ui.actions.openScreen("permissions") },
          { k: "e", label: "Health",      run: () => ui.actions.openScreen("health") },
        ]),
        { k: "a", label: "Log",         run: () => ui.actions.openPanel("log") },
        ui.sim.environment ? { k: "v", label: "Environments", run: () => ui.actions.openScreen("environments") }
          : { k: "l", label: "Past days", run: () => ui.actions.openPanel("legends") },
      ],
    },
    {
      name: "MOVE",
      items: [
        { k: "h", label: "Whole castle", run: () => ui.actions.toggleWhole() },
        { k: "f", label: "Follow",       run: () => ui.actions.toggleFollow(), active: ui.renderer.follow },
        { k: "o", label: "Open thread",  run: () => ui.actions.openSelectedThread() },
      ],
    },
    {
      name: "LOOK",
      items: [
        { k: "+/-", label: "Size",      run: () => ui.actions.cycleZoom() },
        { k: "g",   label: gfxLabel,    run: () => ui.actions.toggleGfx() },
        { k: "z",   label: "Calm view", run: () => ui.actions.toggleCalm() },
      ],
    },
    {
      name: "TIME & SOUND",
      items: [
        { k: "Space", label: pauseLabel, run: () => ui.actions.togglePause(), active: ui.sim.paused },
        { k: "m",     label: sndLabel,   run: () => ui.actions.nextSound() },
        { k: "?",     label: "Help",     run: () => ui.actions.openScreen("help") },
      ],
    },
  ];
}
