import { BY_LABEL, INSTRUMENTS, MODE_LABEL, PROVIDER_COLOR, PROVIDER_NAME } from "./palette.js";
import { SHEET, SPRITES } from "./sprites.js";
import { aheadOf, contextOf, fmtElapsed, fmtTokens, fmtTook, fmtWhen, leftOf } from "./names.js";
import { healthView } from "./health.js";
import { renderHelpScreen } from "./help.js";
import { scale, tv } from "./tv.js";

/** A bar for what is left of a limit. What was used ahead of pace is red. */
export function limitBar(pct, color, ahead, cells, cls) {
  const full = Math.round(pct * cells / 100), early = Math.min(cells - full, Math.round(ahead * cells / 100));
  const bar = el("span", `${cls} c-${color}`, "█".repeat(full));
  if (early) bar.append(el("span", "c-red", "▒".repeat(early)));
  bar.append("░".repeat(cells - full - early));
  return bar;
}

export function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

export function keyBtn(key, label, onClick, active = false) {
  const b = el("button", "key-btn" + (active ? " c-white" : ""));
  b.type = "button";
  if (key) b.append(el("span", "k", key), document.createTextNode(label));
  else b.append(document.createTextNode(String(label).trim()));
  b.addEventListener("click", onClick);
  return b;
}

export function spriteIcon(spriteName, fallbackChar, color, gfx) {
  const meta = SPRITES[spriteName];
  if (gfx && meta) {
    const s = el("span", "spr");
    s.style.setProperty("--sx", `${-meta[0]}px`);
    s.style.setProperty("--sy", `${-meta[1]}px`);
    s.style.setProperty("--sheet-w", `${SHEET.w}px`);
    s.style.setProperty("--sheet-h", `${SHEET.h}px`);
    return s;
  }
  return el("span", `c-${color || "white"}`, fallbackChar || "?");
}

export function instIcon(instKey, gfx) {
  const info = INSTRUMENTS[instKey] || INSTRUMENTS.levers;
  return spriteIcon(info.sprite, info.char, info.color, gfx);
}

export function dwarfIcon(u, gfx) {
  const prov = PROVIDER_COLOR[u.provider] ? u.provider : "other";
  const spr = u.parent ? `app_${prov}` : `dwarf_${prov}`;
  const col = u.status === "waiting" ? "yellow" : u.status === "failed" ? "red" : (PROVIDER_COLOR[u.provider] || "gray");
  return spriteIcon(spr, u.parent ? "☺" : "☻", col, gfx);
}

/** The size of an agent's context behind a scroll, as on the board of its hall. Nothing if its provider does not tell. */
export function contextTag(u, gfx) {
  const fill = contextOf(u.ctx);
  if (!fill) return "";
  const tag = el("span", `row-left now-time c-${fill.color}`);
  tag.title = `Context: ${fill.long}`;
  tag.append(spriteIcon("sign_scroll", "=", "white", gfx), fill.short);
  return tag;
}

/** What a dwarf waits for: who asks for what, why, and the possible answers. They are given in T3. */
export function askLines(u) {
  const a = u.ask;
  if (!a) return [el("div", "row-wrap c-white", u.waitReason || "Needs your input")];
  const lines = [el("div", "row-wrap c-white", `${BY_LABEL[a.by] || a.by}: ${a.cmd || a.l}`)];
  if (a.r) lines.push(el("div", "row-wrap c-gray", `Reason: ${a.r}`));
  if (a.options && a.options.length) lines.push(el("div", "row-wrap c-cyan", `Answers: ${a.options.join(" | ")}`));
  return lines;
}

/** One call as a console shows it: one line for the command, or all of it (whole), then the end of the output. */
function renderCallEntry(call, simTime, gfx, maxOutLines, whole) {
  const box = el("div", "term-call");
  const head = el("div", "row");
  const left = el("div", "row-left");
  const info = INSTRUMENTS[call.x] || INSTRUMENTS.console, shell = call.x === "console";
  left.append(instIcon(call.x || "console", gfx));
  if (!shell) left.append(el("span", `c-${info.color}`, call.w || info.name));
  else if (!whole) left.append(el("span", "c-green", "$"));
  left.append(whole ? el("span", "trunc c-gray", call.l || "") : el("span", "trunc c-white", call.in || call.l || (shell ? call.w : "")));
  const held = call.s === "held", open = held || call.s === "open";
  const dur = open ? fmtElapsed(simTime - (call.t || simTime)) : call.s === "gone" ? "left open" : fmtTook(call.d || 0);
  const stCol = call.s === "fail" || call.s === "block" ? "red" : open ? "yellow" : "gray";
  head.append(left, el("span", `c-${stCol}`, dur));
  box.append(head);
  if (whole && call.in) {
    const given = el("div", "term-out c-white");
    if (shell) given.append(el("span", "c-green prompt", "$ "));
    given.append(call.in);
    box.append(given);
  }

  if (open) {
    const run = el("div", "row-left");
    run.append(el("span", "cursor-blk", " "), el("span", held ? "c-yellow" : "c-green", `${held ? "waits for you" : "running"} ${dur}`));
    box.append(run);
  } else if (call.s === "block") {
    const who = BY_LABEL[call.by] || call.by || "Somebody";
    box.append(el("div", "row-wrap c-red", `REFUSED (${who})${call.r ? `: ${call.r}` : ""}`));
  } else {
    if (call.out) {
      const rawLines = String(call.out).replace(/\r/g, "").split("\n");
      while (rawLines.length && rawLines[rawLines.length - 1] === "") rawLines.pop();
      const tail = rawLines.slice(-maxOutLines);
      if (call.cut || rawLines.length > maxOutLines) box.append(el("div", "c-gray", "..."));
      if (call.x === "hammer") {
        for (const ln of tail) {
          const cls = ln.startsWith("+") ? "c-green" : ln.startsWith("-") ? "c-red" : "c-gray";
          box.append(el("div", `term-out ${cls}`, ln));
        }
      } else {
        box.append(el("pre", "term-out", tail.join("\n")));
      }
    }
    if (call.s === "fail" || (call.code !== null && call.code !== undefined && call.code !== 0)) {
      box.append(el("div", "c-red", call.code ? `exit ${call.code}` : "failed"));
    }
  }
  return box;
}

/** The calls of one dwarf. */
export function renderCalls(parent, calls, simTime, gfx, maxOutLines, whole = false) {
  for (const c of calls) parent.append(renderCallEntry(c, simTime, gfx, maxOutLines, whole));
}

/** A console of the wall shows its last lines. Where only a part of a line fits in at the top, the edge comes down over it. */
function wholeLines(scr) {
  const edge = scr.getBoundingClientRect().top, line = parseFloat(getComputedStyle(scr).lineHeight) * scale;
  const first = [...scr.querySelectorAll(".term-call > *")].map(part => part.getBoundingClientRect()).find(r => r.bottom > edge + .5);
  if (first?.top < edge) scr.style.borderTopWidth = `${(Math.min(first.bottom, first.top + Math.ceil((edge - first.top) / line - .01) * line) - edge) / scale}px`;
}

export class Screens {
  constructor(sim, renderer, actions) {
    this.sim = sim;
    this.renderer = renderer;
    this.actions = actions;
    this.root = document.getElementById("screen-overlay");
    this.active = null; // null | "consoles" | "tools" | "permissions" | "health" | "help" | "environments"
    this.envIndex = 0;
    this.consoleUnitId = null; // when zoomed to one console full-size
    this.wallId = null; // the marked console of the wall
    this.consoleData = {}; // unitId -> [call]
    this.ui = null;
  }

  get screenName() {
    return this.active;
  }

  setConsoleData(map) {
    this.consoleData = { ...this.consoleData, ...(map || {}) };
  }

  consoleUnits() {
    const all = [...this.sim.activeUnits.values()], at = u => Math.max(u.last || 0, u.since || 0);
    const latest = (...states) => all.filter(u => states.includes(u.status)).sort((a, b) => at(b) - at(a));
    const busy = latest("working", "waiting").slice(0, 12);
    // Who waits for the user comes first; the others keep their place while they work.
    busy.sort((a, b) => (b.status === "waiting") - (a.status === "waiting") || b.since - a.since || (a.id < b.id ? -1 : 1));
    return busy.length ? { units: busy, idleFallback: false } : { units: latest("done", "failed", "stopped").slice(0, 6), idleFallback: true };
  }

  _marked(units) { return Math.max(0, units.findIndex(u => u.id === this.wallId)); }

  moveSelection(delta) {
    const { units } = this.consoleUnits();
    if (this.sim.mode === "replay" || this.consoleUnitId || !units.length) return;
    this.wallId = units[(this._marked(units) + delta + units.length) % units.length].id;
    this.render();
    this.root.querySelector(".term-box.active").scrollIntoView({ block: "nearest" });
  }

  activateSelection() {
    const { units } = this.consoleUnits();
    if (this.sim.mode === "replay" || this.consoleUnitId || !units.length) return;
    this.actions.openSingleConsole(units[this._marked(units)].id);
  }

  render() {
    if (!this.active) {
      this.root.classList.add("hidden");
      return;
    }
    this.root.classList.remove("hidden");
    const view = `${this.active}|${this.consoleUnitId}`, old = view === this.view ? this.root.querySelector(".scr-body") : null;
    const top = old ? old.scrollTop : 0, atEnd = !old || old.scrollHeight - old.clientHeight - top < 40;
    this.view = view;
    this.root.replaceChildren();
    if (this.active === "help") renderHelpScreen(this.root, (t, b) => this._head(t, b), { el, instIcon, spriteIcon }, this.ui);
    else if (this.active === "environments") this._renderEnvironments();
    else if (this.sim.mode === "replay") this._renderPast();
    else if (this.active === "consoles") this._renderConsoles();
    else if (this.active === "tools") this._renderTools();
    else if (this.active === "permissions") this._renderPermissions();
    else if (this.active === "health") this._renderHealth();
    // The page stays where it was read; a single console follows its newest line like a terminal.
    const body = this.root.querySelector(".scr-body");
    body.scrollTop = this.consoleUnitId && atEnd ? body.scrollHeight : top;
  }

  _renderEnvironments() {
    const { environment, environments } = this.sim;
    const body = el("div", "scr-body"), list = el("div", "env-list");
    this.root.append(this._head("ENVIRONMENTS"), body);
    body.append(list);
    list.append(el("div", "sec-title", this.sim.demo ? "SAMPLE NODE" : "T3 CODE NODE"));
    const row = (peer, index, detail) => {
      const here = peer ? environment?.id === peer.id : !environment;
      const button = el("button", "item-btn" + (!tv && this.envIndex === index ? " active" : ""));
      if (here) button.setAttribute("aria-current", "page");
      const line = el("span", "row");
      const name = el("span", "row-left");
      name.append(instIcon(peer ? "portal" : "levers", this.renderer.gfx),
        el("span", "trunc c-white", peer ? peer.name : "This node"));
      line.append(name);
      if (here) line.append(el("span", "c-yellow", "Viewing"));
      else if (peer?.status === "linked") line.append(el("span", "c-cyan", peer.working + " working"));
      button.append(line, el("div", "env-status", detail));
      button.onclick = () => {
        if (here) return this.actions.back();
        const url = new URL(location.href);
        if (peer) url.searchParams.set("env", peer.id);
        else url.searchParams.delete("env");
        location.assign(url);
      };
      list.append(button);
    };
    row(null, 0, "Local threads, consoles and machine health");
    list.append(el("div", "sec-title", "LINKED ENVIRONMENTS"));
    list.append(el("div", "row-wrap c-gray", environments.length
      ? "Each castle shows tasks this node sent to that machine. Other threads stay on the machine that runs them."
      : "No links recorded. In T3 Code, turn on Linked environments under Settings → Labs on both machines. On this node, choose Link under Settings → Environments → Linked environments."));
    const status = { linked: "Linked", error: "Last connection failed", expired: "Link expired" };
    environments.forEach((peer, i) => {
      const last = peer.lastReached ? " · Last contact " + fmtWhen(peer.lastReached, Date.now()) : "";
      row(peer, i + 1, status[peer.status] + last);
    });
  }

  _renderPast() {
    this.root.append(this._head({ consoles: "CONSOLES", tools: "TOOLS & STOCKS", permissions: "PERMISSIONS & REFUSALS", health: "HEALTH" }[this.active]));
    const body = el("div", "scr-body");
    body.append(el("div", "row-wrap c-white", `This screen shows the present, and you are watching a replay of ${this.sim.replay.day}. The legends keep which instrument was used and what was refused, but no output.`));
    body.append(el("div", "row-wrap c-gray", "Esc closes this screen. Esc once more ends the replay."));
    this.root.append(body);
  }

  _head(title, extraBtns = []) {
    const h = el("div", "scr-head");
    h.append(el("span", "c-yellow trunc", title));
    const right = el("div", "row");
    for (const b of extraBtns) right.append(b);
    right.append(keyBtn(tv ? "" : "g ", this.renderer.gfx ? "Text" : "Graphics", () => this.actions.toggleGfx()));
    right.append(keyBtn(tv ? "" : "Esc ", "Back", () => this.actions.back()));
    h.append(right);
    return h;
  }

  _renderConsoles() {
    const gfx = this.renderer.gfx;
    if (this.consoleUnitId) {
      const u = this.sim.activeUnits.get(this.consoleUnitId);
      const btns = [];
      if (u && u.link) btns.push(keyBtn(tv ? "" : "o ", "Open in T3", () => window.open(u.link, "_blank", "noopener")));
      btns.push(keyBtn(tv ? "" : "c ", "Wall", () => { this.consoleUnitId = null; this.render(); }));
      this.root.append(this._head(u ? `CONSOLE: ${u.name} (${this.sim.projectName(u.project)})` : "CONSOLE", btns));
      const body = el("div", "scr-body");
      if (!u) { body.append(el("div", "c-gray", "This dwarf is no longer in the castle.")); this.root.append(body); return; }

      const full = el("div", "term-full");
      const top = el("div", "row");
      const tl = el("div", "row-left");
      const inst = this.sim.unitInstrument(u) || "console";
      tl.append(dwarfIcon(u, gfx), instIcon(inst, gfx), el("span", `c-${PROVIDER_COLOR[u.provider] || "gray"}`, u.name), el("span", "c-white trunc", u.title || "(untitled)"));
      top.append(tl, el("span", u.status === "waiting" ? "bg-wait" : u.status === "failed" ? "bg-err" : "c-green", u.status.toUpperCase()));
      full.append(top);

      const calls = this.consoleData[u.id] || [];
      if (!calls.length) full.append(el("div", "c-gray", "No terminal calls recorded yet."));
      renderCalls(full, calls, this.sim.simTime, gfx, 18, true);
      body.append(full);
      this.root.append(body);
      return;
    }

    const { units, idleFallback } = this.consoleUnits();
    this.root.append(this._head(idleFallback ? "CONSOLES WALL (NO AGENTS WORKING)" : `CONSOLES WALL (${units.length} ACTIVE)`));
    const body = el("div", "scr-body");
    if (idleFallback) {
      body.append(el("div", "c-yellow", "Nobody is at work right now. Showing the last dwarves that finished:"));
    }
    if (!units.length) {
      body.append(el("div", "c-gray", "No terminals to display."));
      this.root.append(body);
      return;
    }

    const grid = el("div", "term-grid");
    const marked = this._marked(units);
    units.forEach((u, i) => {
      const cls = "term-box" + (i === marked ? " active" : "") + (u.status === "waiting" ? " waiting" : u.status === "failed" ? " failed" : "");
      const box = el("div", cls);
      const head = el("div", "term-head");
      const r1 = el("div", "row");
      const rl = el("div", "row-left");
      const inst = this.sim.unitInstrument(u) || "console";
      rl.append(dwarfIcon(u, gfx), instIcon(inst, gfx), el("span", `trunc c-${PROVIDER_COLOR[u.provider] || "gray"}`, u.name));
      r1.append(rl, el("span", "c-gray", this.sim.projectName(u.project)));
      head.append(r1, el("div", "trunc c-white", u.title || "(untitled)"));

      const scr = el("div", "term-screen");
      const calls = this.consoleData[u.id] || [];
      if (u.status === "waiting" && u.ask) {
        head.append(el("div", "bg-wait term-ask", `WAITING (${BY_LABEL[u.ask.by] || u.ask.by}): ${u.ask.cmd || u.ask.l}`));
        if (u.ask.r) head.append(el("div", "c-yellow trunc", u.ask.r));
      }
      if (!calls.length) {
        scr.append(el("div", "c-gray", u.job ? `$ ${u.job.w || u.job.l || u.job.k}` : "Idle terminal"));
      } else {
        renderCalls(scr, calls, this.sim.simTime, gfx, 8);
      }

      box.append(head, scr);
      box.addEventListener("click", () => this.actions.openSingleConsole(u.id));
      grid.append(box);
    });
    body.append(grid);
    this.root.append(body);
    grid.querySelectorAll(".term-screen").forEach(wholeLines);
  }

  _renderTools() {
    const gfx = this.renderer.gfx;
    this.root.append(this._head("TOOLS & STOCKS (LAST 24 HOURS)"));
    const body = el("div", "scr-body");

    // Find who holds each tool right now
    const holders = new Map();
    for (const u of this.sim.activeUnits.values()) {
      if (u.status !== "working" || !u.job) continue;
      const w = (u.job.w || "").split(/\s+/)[0] || u.job.x || u.job.k;
      const key = `${u.job.x || ""}|${w.toLowerCase()}`;
      if (!holders.has(key)) holders.set(key, []);
      holders.get(key).push(u);
    }

    const list = (this.sim.tools || []).map(t => {
      const k1 = `${t.x || ""}|${String(t.w || "").split(/\s+/)[0].toLowerCase()}`;
      const inHand = holders.get(k1) || [];
      return { ...t, inHand };
    }).sort((a, b) => (b.inHand.length ? 1 : 0) - (a.inHand.length ? 1 : 0) || (b.n || 0) - (a.n || 0));

    if (!list.length) {
      body.append(el("div", "c-gray", "No tool stock counts reported by the server yet."));
      this.root.append(body);
      return;
    }

    const hdr = el("div", "tools-row c-cyan");
    hdr.append(el("span", "", ""), el("span", "trunc", "TOOL"), el("span", "trunc", "INSTRUMENT"), el("span", "trunc", "USES"), el("span", "trunc", "FAILED"), el("span", "trunc", "REFUSED"), el("span", "tools-holder trunc", "IN HAND NOW"));
    body.append(hdr);

    for (const t of list) {
      const info = INSTRUMENTS[t.x] || INSTRUMENTS.levers;
      const row = el("div", "tools-row");
      const hSpan = el("span", "tools-holder trunc");
      if (t.inHand.length) {
        t.inHand.forEach((u, idx) => {
          if (idx > 0) hSpan.append(document.createTextNode(", "));
          hSpan.append(el("span", `c-${PROVIDER_COLOR[u.provider] || "white"}`, u.name));
        });
      } else {
        hSpan.append(el("span", "c-gray", "-"));
      }
      row.append(
        instIcon(t.x || "levers", gfx),
        el("span", "trunc c-white", t.w || info.name),
        el("span", `trunc c-${info.color}`, info.name),
        el("span", "c-white", String(t.n || 0)),
        el("span", t.fails ? "c-red" : "c-gray", String(t.fails || 0)),
        el("span", t.blocks ? "c-red" : "c-gray", String(t.blocks || 0)),
        hSpan,
      );
      body.append(row);
    }
    this.root.append(body);
  }

  _renderPermissions() {
    const gfx = this.renderer.gfx;
    this.root.append(this._head("PERMISSIONS & REFUSALS"));
    const body = el("div", "scr-body");
    const grid = el("div", "perm-grid");

    // 1. Waits for you
    const s1 = el("div", "perm-sec");
    s1.append(el("div", "sec-title", "WAITS FOR YOU"));
    const waiting = [...this.sim.activeUnits.values()].filter(u => u.status === "waiting");
    if (!waiting.length) {
      s1.append(el("div", "c-gray", "No dwarf is waiting for your approval or answer."));
    } else {
      for (const u of waiting) {
        const box = el("div", "term-call");
        const r = el("div", "row");
        const rl = el("div", "row-left");
        rl.append(dwarfIcon(u, gfx), el("span", "c-yellow", u.name), el("span", "c-gray", this.sim.projectName(u.project)));
        r.append(rl, el("span", "c-yellow", fmtElapsed(this.sim.simTime - u.since)));
        box.append(r);
        box.append(...askLines(u));
        if (u.link) box.append(keyBtn(tv ? "" : "o ", "Open in T3 to answer", () => window.open(u.link, "_blank", "noopener")));
        s1.append(box);
      }
    }

    // 2. Refused lately
    const s2 = el("div", "perm-sec");
    s2.append(el("div", "sec-title", "REFUSED LATELY"));
    const recent = this.sim.refused;
    if (!recent.length) {
      s2.append(el("div", "c-gray", "No refused calls recorded in the last 14 days."));
    } else {
      for (const b of recent.slice(0, 12)) {
        const box = el("div", "term-call");
        const r = el("div", "row");
        const rl = el("div", "row-left");
        const u = b.u ? this.sim.activeUnits.get(b.u) : null;
        rl.append(instIcon(b.x || "console", gfx), el("span", "c-red trunc", u ? u.name : (b.title || "Somebody")), el("span", "c-white trunc", b.w || ""));
        r.append(rl, el("span", "c-gray", fmtWhen(b.t, this.sim.simTime)));
        box.append(r);
        if (b.l && b.l !== b.w) box.append(el("div", "row-wrap c-white", b.l));
        box.append(el("div", "row-wrap c-gray", `${BY_LABEL[b.by] || b.by || "Somebody"}: ${b.r || "refused"}`));
        s2.append(box);
      }
    }

    // 3. Permissions by mode
    const s3 = el("div", "perm-sec");
    s3.append(el("div", "sec-title", "PERMISSIONS"));
    const byMode = { full: [], edits: [], auto: [], ask: [], other: [] };
    for (const u of this.sim.activeUnits.values()) {
      (byMode[u.mode] ? byMode[u.mode] : byMode.other).push(u);
    }
    for (const m of ["ask", "edits", "auto", "full"]) {
      const arr = byMode[m];
      const r = el("div", "row");
      r.append(el("span", "row-wrap c-white", MODE_LABEL[m]), el("span", m === "ask" ? "c-yellow" : "c-cyan", String(arr.length)));
      s3.append(r);
      if (m === "ask" && arr.length) {
        s3.append(el("div", "row-wrap c-yellow", "  " + arr.map(u => u.name).join(", ")));
      }
    }

    grid.append(s1, s2, s3);
    body.append(grid);
    this.root.append(body);
  }

  _renderHealth() {
    this.root.append(this._head("HEALTH"));
    const body = el("div", "scr-body");
    const view = healthView(this.sim.health);
    const bar = (part) => {
      if (part == null) return "░".repeat(20);
      const n = Math.max(0, Math.min(20, Math.round(part * 20)));
      return "█".repeat(n) + "░".repeat(20 - n);
    };
    const metricRow = (name, nameCls, part, barCls, pct, pctCls, detail, extra, asleep = false) => {
      const r = el("div", "h-row");
      r.append(el("span", `h-name ${nameCls}`, name));
      if (asleep) {
        r.append(el("span", "h-asleep c-gray", "asleep"));
      } else {
        r.append(el("span", `h-bar ${barCls}`, part === false ? "" : bar(part)));
        r.append(el("span", `h-val ${pctCls}`, pct));
      }
      const det = el("span", "h-detail c-gray");
      if (detail) det.append(el("span", "h-model c-white", detail));
      if (extra) det.append(el("span", "h-extra c-gray", extra));
      r.append(det);
      return r;
    };

    body.append(el("div", "sec-title", "THIS COMPUTER"));
    if (view === undefined) {
      body.append(el("div", "row-wrap c-gray", "This server does not tell how busy the computer is."));
    } else if (view === null) {
      body.append(el("div", "row-wrap c-gray", "The computer cannot be read right now."));
    } else {
      const { cpu, ram, swap, gpus } = view;
      body.append(metricRow(cpu.name, "c-white", cpu.load, cpu.load == null ? "c-gray" : "c-white", cpu.text, cpu.load == null ? "c-gray" : "c-white", cpu.model, cpu.extra));
      if (ram) {
        const hasPart = ram.part != null;
        body.append(metricRow(ram.name, "c-white", hasPart ? ram.part : false, `c-${ram.color}`, hasPart ? ram.text : "", `c-${ram.color}`, ram.amount, ""));
      }
      if (swap) {
        const hasPart = swap.part != null;
        body.append(metricRow(swap.name, "c-gray", hasPart ? swap.part : false, `c-${swap.color}`, hasPart ? swap.text : "", `c-${swap.color}`, swap.amount, ""));
      }
      body.append(el("div", "h-gap"));
      if (!gpus.length) {
        body.append(el("div", "c-gray", "No graphics card found."));
      } else {
        for (const g of gpus) {
          const unknown = g.load == null;
          body.append(metricRow(g.name, g.asleep ? "c-gray" : "c-white", g.load, unknown ? "c-gray" : "c-white", g.text, unknown ? "c-gray" : "c-white", g.model, g.extra, g.asleep));
          if (g.vram) {
            const hasPart = g.vram.part != null;
            body.append(metricRow("  VRAM", "c-gray", hasPart ? g.vram.part : false, `c-${g.vram.color}`, hasPart ? g.vram.text : "", `c-${g.vram.color}`, g.vram.amount, ""));
          }
          if (g.note) body.append(el("div", "h-note c-gray", g.note));
        }
      }
      body.append(el("div", "h-foot c-gray", "1 GB is 1024³ bytes, as nvidia-smi and free -h count."));
    }

    body.append(el("div", "sec-title h-sec-ai", "AI PROVIDERS"));
    if (!this.sim.limits.length) {
      body.append(el("div", "c-gray", "None reported"));
    } else {
      for (const lim of this.sim.limits) {
        const { pct, color } = leftOf(lim), ahead = aheadOf(lim, this.sim.simTime);
        const r = el("div", "h-lim-row");
        const meta = ahead ? [`${ahead}% ahead of pace`] : [];
        if (lim.burn) meta.push(`-${lim.burn}%/h${lim.eta ? ` (empty in ${fmtElapsed(lim.eta)})` : ""}`);
        if (lim.resets > this.sim.simTime) meta.push(`resets in ${fmtElapsed(lim.resets - this.sim.simTime)}`);
        r.append(
          el("span", "h-lim-name c-white", lim.name),
          limitBar(pct, color, ahead, 20, "h-bar"),
          el("span", `h-lim-pct c-${color}`, `${pct}% left`),
          el("span", "h-lim-reset c-gray", meta.join(" · ")),
        );
        body.append(r);
      }
    }

    body.append(el("div", "sec-title h-sec-ai", "TOKENS BURNED (24H)"));
    if (!this.sim.tokens.length) {
      body.append(el("div", "c-gray", "None recorded"));
    } else {
      const maxTotal = Math.max(1, ...this.sim.tokens.map(t => t.total || 0));
      for (const tok of this.sim.tokens) {
        const col = PROVIDER_COLOR[tok.provider] || "gray";
        const name = PROVIDER_NAME[tok.provider] || tok.provider || "Other";
        const total = tok.total || 0;
        const cachePct = tok.input > 0 ? Math.min(100, Math.round((tok.cached || 0) * 100 / tok.input)) : null;
        const outTxt = tok.output > 0 ? `${tok.output < 1000 ? tok.output : fmtTokens(tok.output)} out` : "";
        const meta = [outTxt, cachePct != null ? `${cachePct}% cached` : "", tok.turns ? `${tok.turns} ${tok.turns === 1 ? "turn" : "turns"}` : ""].filter(Boolean);
        const r = el("div", "h-tok-row");
        r.append(
          el("span", `h-lim-name c-${col}`, name),
          el("span", `h-bar c-${col}`, bar(total / maxTotal)),
          el("span", "h-lim-pct c-white", total < 1000 ? String(total) : fmtTokens(total)),
          el("span", "h-tok-meta c-gray", meta.join(" · ")),
        );
        body.append(r);
      }
    }
    this.root.append(body);
  }
}
