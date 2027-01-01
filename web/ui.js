import { JOB_VERB, PROVIDER_COLOR, PROVIDER_NAME } from "./palette.js";
import { Bars, buildHealthBtn } from "./bars.js";
import { healthView } from "./health.js";
import { fmtElapsed, fmtTimeShort, fmtTokens, leftOf, lowest } from "./names.js";
import { contextTag, dwarfIcon, el, instIcon, keyBtn, spriteIcon } from "./screens.js";
import { buildKeyGroups, describeJob, hallColor } from "./explain.js";
import { renderUnitPanel } from "./unit_panel.js";
import { tv } from "./tv.js";

const MINI_BAR = pct => {
  const n = Math.max(0, Math.min(5, Math.round(pct / 20)));
  return "█".repeat(n) + "░".repeat(5 - n);
};

export class UI {
  constructor(sim, renderer, screens, actions, sound, numbers) {
    this.sim = sim;
    this.renderer = renderer;
    this.screens = screens;
    this.actions = actions;
    this.sound = sound;
    this.numbers = numbers;

    this.bars = new Bars(sim, actions);
    this.menuPane = document.getElementById("menu-pane");
    this.menuHead = document.getElementById("menu-head");
    this.menuBody = document.getElementById("menu-body");
    this.menuKeys = document.getElementById("menu-keys");
    this.overviewWrap = document.getElementById("overview-wrap");
    this.mapBox = document.getElementById("map-box");
    this.sideList = document.getElementById("side-list");

    this.panel = "now"; // now | unit | units | log | legends
    this.listIdx = 0;
    this.unitDetail = null;
    this.days = [];
    this.daysLoaded = false;
    this.sheetExpanded = false;
    this.loading = null;
    this._lastSig = "";

    // A press has to end on the button it began on: the lists hold still until then.
    this.pressed = false;
    let end = 0;
    addEventListener("pointerdown", (e) => { clearTimeout(end); this.pressed = Boolean(e.target.closest("button, .term-box")); }, true);
    addEventListener("click", () => { this.pressed = false; }, true);
    for (const gone of ["pointerup", "pointercancel"]) addEventListener(gone, () => { clearTimeout(end); end = setTimeout(() => { this.pressed = false; }, 300); }, true);
  }

  setPanel(panel) {
    this.panel = panel;
    this.listIdx = 0;
    this._lastSig = "";
    this.render(true);
  }

  setUnitDetail(id, detail) {
    this.unitDetail = { id, ...detail };
    this._lastSig = "";
    this.render(true);
  }

  setDays(days) {
    this.days = days || [];
    this.daysLoaded = true;
    this._lastSig = "";
    this.render(true);
  }

  sortedUnits() {
    this.numbers.sync(this.sim);
    const order = { waiting: 0, working: 1, failed: 2, queued: 3, done: 4, stopped: 5 };
    return [...this.sim.activeUnits.values()].sort((a, b) => {
      const oa = order[a.status] ?? 9, ob = order[b.status] ?? 9;
      if (oa !== ob) return oa - ob;
      if (oa <= 1) return (this.numbers.of(a.id) ?? 9999) - (this.numbers.of(b.id) ?? 9999);
      return (b.since || 0) - (a.since || 0);
    });
  }

  moveList(delta) {
    const max = this.panel === "units" ? this.sortedUnits().length : this.panel === "legends" ? this.days.length : 0;
    if (max <= 0) return;
    this.listIdx = (this.listIdx + delta + max) % max;
    this._lastSig = "";
    this.render(true);
    this.menuBody.querySelector(".item-btn.active")?.scrollIntoView({ block: "nearest" });
  }

  activateList() {
    if (this.panel === "units") {
      const u = this.sortedUnits()[this.listIdx];
      if (u) this.actions.viewUnit(u.id);
    } else if (this.panel === "legends") {
      const d = this.days[this.listIdx];
      if (d) this.actions.startReplay(d.day);
    }
  }

  render(force = false) {
    this.bars.render(this.loading, this.pressed);
    if (this.pressed) return;

    const units = this.sortedUnits();
    const sel = this.renderer.selectedId;
    const replay = this.sim.mode === "replay";
    const still = !this.screens.active && this.panel === "legends";
    const second = Math.floor((replay && !this.sim.paused ? performance.now() : this.sim.simTime) / 1000);
    const often = replay || this.screens.active || this.panel === "now" || this.panel === "unit";
    const conCount = sel && this.screens.consoleData[sel] ? this.screens.consoleData[sel].length : 0;
    const machineSig = this.sim.machine === undefined ? "u" : this.sim.machine ? this.sim.machine.t : "n";
    const narrow = window.innerWidth <= 899;
    const bodyH = this.menuBody.clientHeight;
    const sig = [
      this.panel, this.screens.active, this.screens.consoleUnitId, this.screens.wallId,
      this.renderer.gfx, this.sim.mode, this.sim.paused, this.sim.connected,
      sel, this.listIdx, this.renderer.follow, this.sheetExpanded, this.loading,
      this.days.length, this.unitDetail && this.unitDetail.id,
      this.unitDetail && (this.unitDetail.recent ? this.unitDetail.recent.length : 0),
      conCount, this.sound.then, narrow, bodyH,
      replay || still ? "" : [this.sim.log.length, units.length, this.sim.blocksToday],
      this.screens.active === "health" || (narrow && this.panel === "now") ? machineSig : "",
      still ? "" : often ? second : Math.floor(second / 3),
    ].join("|");

    if (!force && sig === this._lastSig) return;
    const view = [this.panel, this.screens.active, this.screens.consoleUnitId, this.panel === "unit" && sel].join("|"), marked = getSelection();
    if (view === this._view && !marked.isCollapsed && [this.menuBody, this.screens.root].some(x => x.contains(marked.anchorNode))) return;
    if (view !== this._view) this.menuBody.scrollTop = 0;
    this._view = view;
    this._lastSig = sig;

    if (this.screens.active) {
      this.screens.render();
      return;
    }
    this.screens.render();

    this.narrow = narrow;
    this.menuPane.classList.toggle("expanded", this.sheetExpanded);
    if (this.overviewWrap) {
      const showOverview = this.panel === "now" || (!narrow && this.panel === "unit");
      this.overviewWrap.classList.toggle("hidden-panel", !showOverview);
      if (this.mapBox) this.mapBox.classList.toggle("hidden", narrow);
    }
    this._renderMenuHead(units);
    this._renderSide(this.sideList);
    this._renderMenuKeys();
    this._renderMenuBody(units);
  }

  _renderMenuHead(units) {
    const waiting = units.filter(u => u.status === "waiting").length;
    const working = units.filter(u => u.status === "working").length;
    if (this.panel === "now" && !this.narrow) {
      this.menuHead.classList.add("hidden");
      this.menuHead.replaceChildren();
      return;
    }
    this.menuHead.classList.remove("hidden");
    this.menuHead.replaceChildren();
    let titleEl;
    if (this.panel === "now") {
      titleEl = waiting > 0
        ? el("span", "c-yellow trunc", `WAITING FOR YOU ${waiting}`)
        : el("span", "c-cyan trunc", `AT WORK ${working}`);
    } else {
      const titles = { unit: "VIEW AGENT", units: "AGENTS", log: "ANNOUNCEMENTS", legends: "PAST DAYS (REPLAY)" };
      titleEl = el("span", "c-yellow trunc", titles[this.panel] || "CASTLE");
    }
    const ctrl = el("div", "row");
    if (this.narrow) {
      ctrl.append(keyBtn(this.sheetExpanded ? "v" : "^", " Sheet", () => { this.sheetExpanded = !this.sheetExpanded; this._lastSig = ""; this.render(true); }));
    }
    if (this.panel !== "now") ctrl.append(keyBtn(tv ? "" : "Esc ", "Back", () => this.actions.back()));
    this.menuHead.append(titleEl, ctrl);
  }

  _renderMenuBody(units) {
    this.menuBody.replaceChildren();
    this.menuBody.classList.remove("no-title", "tight", "now-list");
    if (this.panel === "now") this._renderNow(units);
    else if (this.panel === "unit") renderUnitPanel(this);
    else if (this.panel === "units") this._renderUnits(units);
    else if (this.panel === "log") this._renderFullLog();
    else if (this.panel === "legends") this._renderLegends();
  }

  _makeNowRow(u, gfx) {
    const btn = el("button", "item-btn now-row" + (u.id === this.renderer.selectedId ? " active" : ""));
    btn.type = "button";
    const num = this.numbers.of(u.id);
    const waiting = u.status === "waiting";
    const jl = describeJob(this.sim, u);
    const pcol = waiting ? "yellow" : (PROVIDER_COLOR[u.provider] || "gray");
    const hcol = hallColor(this.renderer.world, u.project);

    // Line 1: [badge] [dwarf] Name  project (in hall colour)     time
    const r1 = el("div", "row now-l1");
    const r1l = el("div", "row-left");
    if (num != null) r1l.append(el("span", waiting ? "num-badge wait" : "num-badge", String(num)));
    r1l.append(
      dwarfIcon(u, gfx),
      el("span", `now-agent c-${pcol}`, u.name),
      el("span", `trunc c-${hcol}`, this.sim.projectName(u.project)),
    );
    r1.append(r1l, el("span", "c-gray now-time", jl.time));

    // Line 2: [tool icon] plain-English action with real object     size of its context
    const r2 = el("div", "row now-l2"), r2l = el("div", "row-left");
    const inst = this.sim.unitInstrument(u);
    if (waiting) r2l.append(this.sim.isPermissionWait(u) ? spriteIcon("padlock", "!", "yellow", gfx) : spriteIcon("quest_mark", "?", "yellow", gfx));
    else if (inst) r2l.append(instIcon(inst, gfx));
    r2l.append(el("span", `trunc ${jl.cls}`, jl.text));
    r2.append(r2l, contextTag(u, gfx));

    // Line 3: thread title in grey (dropped first when space is tight)
    const r3 = el("div", "trunc c-gray now-l3", u.title || "(untitled)");

    btn.append(r1, r2, r3);
    btn.addEventListener("click", () => this.actions.viewUnit(u.id));
    return btn;
  }

  _renderNow(units) {
    const gfx = this.renderer.gfx;
    this.menuBody.classList.add("now-list");
    const waiting = units.filter(u => u.status === "waiting");
    const working = units.filter(u => u.status === "working");
    const overflows = () => this.menuBody.clientHeight > 0 && this.menuBody.scrollHeight > this.menuBody.clientHeight + 1;

    const rowRefs = []; // { btn, secTitle }
    if (waiting.length > 0) {
      let wHead = null;
      if (!this.narrow) {
        wHead = el("div", "sec-title sec-wait", `WAITING FOR YOU ${waiting.length}`);
        this.menuBody.append(wHead);
      }
      for (const u of waiting) {
        const btn = this._makeNowRow(u, gfx);
        this.menuBody.append(btn);
        rowRefs.push({ btn, sec: "wait", head: wHead });
      }
    }

    let workHead = null;
    if (working.length > 0 || waiting.length === 0) {
      if (!this.narrow || waiting.length > 0) {
        workHead = el("div", "sec-title", `AT WORK ${working.length}`);
        this.menuBody.append(workHead);
      }
      if (working.length === 0 && waiting.length === 0) {
        const empty = this.sim.environment && !units.length;
        this.menuBody.append(el("div", "row-wrap c-gray", empty
          ? "No delegated tasks to show. Select Environments to return to this node."
          : "All agents are resting."));
      } else {
        for (const u of working) {
          const btn = this._makeNowRow(u, gfx);
          this.menuBody.append(btn);
          rowRefs.push({ btn, sec: "work", head: workHead });
        }
      }
    }

    // Progressive tightening so Name + Project are never omitted and no row is cut in half
    if (overflows()) this.menuBody.classList.add("no-title");
    if (overflows()) this.menuBody.classList.add("tight");

    let hiddenCount = 0;
    if (overflows() && rowRefs.length > 0) {
      const moreBtn = el("button", "item-btn c-cyan more-btn", "");
      moreBtn.type = "button";
      moreBtn.addEventListener("click", () => this.actions.openPanel("units"));
      this.menuBody.append(moreBtn);
      while (overflows() && rowRefs.length > 0) {
        const last = rowRefs.pop();
        last.btn.remove();
        hiddenCount++;
        if (workHead && !rowRefs.some(r => r.sec === "work")) { workHead.remove(); workHead = null; }
        moreBtn.textContent = `+${hiddenCount} more`;
        if (rowRefs.length === 1 && !overflows()) break;
      }
      if (hiddenCount === 0) moreBtn.remove();
    }

    // Finished lately: only as many whole rows as fit cleanly without clipping
    if (hiddenCount === 0 && !overflows()) {
      const finished = units
        .filter(u => u.status === "done" || u.status === "failed" || u.status === "stopped")
        .sort((a, b) => Math.max(b.since || 0, b.last || 0) - Math.max(a.since || 0, a.last || 0))
        .slice(0, 8);
      if (finished.length > 0) {
        const title = el("div", "sec-title", "FINISHED LATELY");
        this.menuBody.append(title);
        let added = 0;
        for (const u of finished) {
          const btn = el("button", "item-btn fin-row" + (u.id === this.renderer.selectedId ? " active" : ""));
          btn.type = "button";
          const r = el("div", "row");
          const rl = el("div", "row-left");
          const mark = u.status === "failed" ? "×" : u.status === "stopped" ? "-" : "✓";
          const mCls = u.status === "failed" ? "c-red" : u.status === "stopped" ? "c-gray" : "c-green";
          const hcol = hallColor(this.renderer.world, u.project);
          rl.append(
            el("span", mCls, mark),
            el("span", "now-agent c-white", u.name),
            el("span", `trunc c-${hcol}`, this.sim.projectName(u.project)),
          );
          r.append(rl, el("span", "c-gray now-time", fmtElapsed(this.sim.simTime - (u.since || u.last || this.sim.simTime))));
          btn.append(r);
          btn.addEventListener("click", () => this.actions.viewUnit(u.id));
          this.menuBody.append(btn);
          if (overflows()) { btn.remove(); break; }
          added++;
        }
        if (added === 0) title.remove();
      }
    }
  }

  _renderSide(box) {
    box.replaceChildren();
    const row = (name, value, c1, c2) => {
      const r = el("div", "row");
      r.append(el("span", `trunc ${c1}`, name), el("span", c2, value));
      box.append(r);
    };
    const rp = this.sim.mode === "replay" && this.sim.replay;
    if (rp) {
      box.append(el("div", "sec-title", "JOBS SO FAR"));
      const top = Object.entries(rp.counts || {}).sort((a, b) => b[1] - a[1]).slice(0, 5);
      for (const [k, n] of top) row(JOB_VERB[k] || k, n, "c-white", "c-cyan");
      row("Failures", rp.fails || 0, "c-white", rp.fails ? "c-red" : "c-gray");
      if (rp.blocks) row("Refused", rp.blocks, "c-white", "c-red");
      return;
    }

    if (this.sim.environment) {
      const peer = this.sim.environment;
      box.append(el("div", "sec-title trunc", peer.name));
      if (peer.lastReached) row("Last contact", fmtElapsed(Date.now() - peer.lastReached) + " ago", "c-gray", "c-cyan");
      box.append(keyBtn(tv ? "" : "v ", "Environments", () => this.actions.openScreen("environments")));
      return;
    }
    const all = this.sim.limits;
    const maxLim = this.narrow ? 3 : 7;
    const some = all.length > (this.narrow ? 3 : 8) ? lowest(all, maxLim) : all;
    if (all.length || !this.narrow) {
      box.append(el("div", "sec-title", "LIMITS LEFT"));
      if (!all.length) box.append(el("div", "c-gray", "None reported"));
      for (const lim of some) {
        const { pct, color } = leftOf(lim);
        const r = el("div", "row lim-mini");
        const label = lim.name.replace(" · Weekly", " week").replace(" · 5-hour", " 5 h");
        const right = el("span", "row-left lim-right");
        right.append(el("span", `c-${color} lim-bar`, MINI_BAR(pct)), el("span", `c-${color} lim-pct`, `${pct}%`));
        r.append(el("span", "trunc c-white", label), right);
        box.append(r);
      }
      if (some.length < all.length) box.append(keyBtn(tv ? "" : "e ", `${all.length - some.length} more`, () => this.actions.openScreen("health")));
    }

    if (!this.narrow && this.sim.tokens.length) {
      const sum = this.sim.tokens.reduce((a, t) => a + (t.total || 0), 0);
      const local = this.sim.tokens.find(t => t.provider === "local");
      const pick = local || this.sim.tokens[0];
      const col = PROVIDER_COLOR[pick.provider] || "gray";
      const label = PROVIDER_NAME[pick.provider] || pick.provider || "Other";
      const fmt = n => n < 1000 ? String(n) : fmtTokens(n);
      const btn = el("button", "item-btn row tok-line");
      btn.type = "button";
      btn.title = "Open Health (e) for full 24h burned tokens by provider";
      btn.append(
        el("span", `trunc c-${col}`, `${label} ${fmt(pick.total || 0)}`),
        el("span", "c-gray", `24h ${fmt(sum)}`),
      );
      btn.addEventListener("click", () => this.actions.openScreen("health"));
      box.append(btn);
    }

    const car = this.sim.caravanPosition();
    if (car) {
      box.append(el("div", "sec-title", "NEXT TASK"));
      row(car.name, car.dt <= 0 ? "at depot" : `in ${fmtElapsed(car.dt)}`, "c-yellow", "c-gray");
    }

    if (this.narrow) {
      const view = healthView(this.sim.health);
      if (view !== undefined) {
        box.append(el("div", "sec-title", "THIS COMPUTER"));
        const btn = buildHealthBtn(view, 1, () => this.actions.openScreen("health"));
        btn.classList.add("side-health");
        box.append(btn);
      }
    }
  }

  _renderUnits(units) {
    const gfx = this.renderer.gfx;
    this.menuBody.append(el("div", "sec-title", `ALL AGENTS (${units.length})`));
    units.forEach((u, i) => {
      const btn = el("button", "item-btn" + (i === this.listIdx ? " active" : ""));
      btn.type = "button";
      const r1 = el("div", "row");
      const rl = el("div", "row-left");
      const num = this.numbers.of(u.id);
      const col = u.status === "waiting" ? "yellow" : u.status === "failed" ? "red" : (PROVIDER_COLOR[u.provider] || "gray");
      if (num != null) rl.append(el("span", u.status === "waiting" ? "num-badge wait" : "num-badge", String(num)));
      rl.append(dwarfIcon(u, gfx));
      const inst = this.sim.unitInstrument(u);
      if (inst) rl.append(instIcon(inst, gfx));
      rl.append(el("span", `trunc c-${col}`, u.name));
      const modeTag = u.mode ? ` · ${u.mode}` : "";
      const rr = el("div", "row-left now-time");
      rr.append(contextTag(u, gfx), el("span", "c-gray", `${u.status}${modeTag}`));
      r1.append(rl, rr);
      const r2 = el("div", "row");
      const hcol = hallColor(this.renderer.world, u.project);
      r2.append(el("span", "trunc c-white", `  ${u.title || "(untitled)"}`), el("span", `c-${hcol}`, this.sim.projectName(u.project)));
      btn.append(r1, r2);
      btn.addEventListener("click", () => this.actions.viewUnit(u.id));
      this.menuBody.append(btn);
    });
  }

  _renderFullLog() {
    this.menuBody.append(el("div", "sec-title", "CASTLE CHRONICLE"));
    for (const item of [...this.sim.log].reverse()) {
      this.menuBody.append(el("div", `row-wrap c-${item.color || "gray"}`, `[${fmtTimeShort(item.t)}] ${item.text}`));
    }
  }

  _renderLegends() {
    this.menuBody.append(el("div", "sec-title", "CHOOSE A DAY TO REPLAY"));
    if (!this.daysLoaded) { this.menuBody.append(el("div", "c-gray", "Consulting the archives...")); return; }
    if (!this.days.length) { this.menuBody.append(el("div", "c-gray", "No past days recorded.")); return; }
    this.days.forEach((d, i) => {
      const btn = el("button", "item-btn" + (i === this.listIdx ? " active" : ""));
      btn.type = "button";
      const r = el("div", "row");
      r.append(el("span", "c-white", d.day), el("span", "c-cyan", `${d.runs} runs`));
      btn.append(r);
      btn.addEventListener("click", () => this.actions.startReplay(d.day));
      this.menuBody.append(btn);
    });
  }

  _renderMenuKeys() {
    this.menuKeys.replaceChildren();
    const groups = buildKeyGroups(this);
    const grid = el("div", "key-groups");
    for (const grp of groups) {
      const row = el("div", "key-grp");
      row.append(el("span", "key-grp-name c-cyan", grp.name));
      const btns = el("div", "key-grp-btns");
      for (const it of grp.items) {
        btns.append(keyBtn(tv ? "" : `${it.k} `, it.label, it.run, Boolean(it.active)));
      }
      row.append(btns);
      grid.append(row);
    }
    this.menuKeys.append(grid);
    if (tv) {
      this.menuKeys.append(el("div", "tv-remote-hint c-gray", "Arrows: move  OK: open  CH +/-: zoom"));
    }
  }
}
