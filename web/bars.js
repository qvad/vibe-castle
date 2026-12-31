import { el, keyBtn } from "./screens.js";
import { fmtClock, fmtTimeShort } from "./names.js";
import { healthLine, healthView } from "./health.js";
import { tv } from "./tv.js";

/** Builds one status-line health button using only healthLine words and colours. */
export function buildHealthBtn(view, each, onClick) {
  const btn = el("button", "status-health");
  btn.type = "button";
  btn.addEventListener("click", onClick);
  const items = view === null ? [{ name: "CPU", text: "?", color: "white" }] : healthLine(view, each);
  for (const item of items) {
    const grp = el("span", "h-item");
    grp.append(el("span", "c-gray", item.name), document.createTextNode(" "));
    const parts = item.text.split(" ");
    if (parts.every(p => p.endsWith("%") || p === "?")) {
      parts.forEach((p, idx) => {
        if (idx > 0) grp.append(document.createTextNode(" "));
        grp.append(el("span", `c-${item.color} h-pct`, p));
      });
    } else {
      grp.append(el("span", `c-${item.color}`, item.text));
    }
    btn.append(grp);
  }
  return btn;
}

/** The status line, the announcements and the replay's time bar. Each is rebuilt only when it has something new to say. */
export class Bars {
  constructor(sim, actions) {
    this.sim = sim;
    this.actions = actions;
    this.statusBar = document.getElementById("status-bar");
    this.logBar = document.getElementById("log-bar");
    this.replayBar = document.getElementById("replay-bar");
    this.last = {};
    this.logBar.addEventListener("click", () => actions.openPanel("log"));
  }

  _changed(bar, ...values) {
    const sig = values.join("|");
    if (this.last[bar] === sig) return false;
    this.last[bar] = sig;
    return true;
  }

  render(loading, pressed) {
    if (!pressed) this._renderStatus(loading);   // a press on its numbers needs the same button until the end
    this._renderReplay();
    this._renderLog();
  }

  _renderStatus(loading) {
    const sim = this.sim, rp = sim.mode === "replay" ? sim.replay : null;
    const units = [...sim.activeUnits.values()];
    const working = units.filter(u => u.status === "working").length;
    const waiting = units.filter(u => u.status === "waiting").length;
    const resting = units.length - working - waiting;
    const refused = rp ? rp.blocks || 0 : sim.blocksToday || 0;
    const clock = fmtClock(sim.simTime);
    const view = healthView(sim.health);
    const wide = window.innerWidth >= 900;
    const hSig = view === undefined ? "u" : view === null ? "n"
      : healthLine(view, 4).map(x => `${x.name}:${x.text}:${x.color}`).join(",");
    const barW = this.statusBar.clientWidth;
    if (!this._changed("status", clock, working, waiting, resting, refused, sim.connected, sim.unread, loading, sim.paused,
      rp && rp.day, rp && rp.speed, hSig, wide, barW, sim.environment?.name, sim.environment?.status)) return;

    const left = el("div", "status-left");
    const clockEl = el("span", "c-gray hide-phone", clock);
    const switcher = el("button", "environment-switch c-yellow");
    switcher.type = "button";
    switcher.title = tv ? "Environments" : "Environments (V)";
    switcher.setAttribute("aria-label", "Environments");
    switcher.append(el("span", "trunc", sim.environment?.name || document.title.toUpperCase()), " ▼");
    switcher.onclick = () => this.actions.openScreen("environments");
    left.append(switcher, clockEl);

    const mid = el("div", "status-mid");
    const restEl = el("span", "c-gray hide-phone", `${resting} resting`);
    const workingEl = el("span", "c-green", `${working} working`);
    const waitingEl = el("span", waiting ? "bg-wait" : "c-gray", `${waiting} ${waiting === 1 ? "needs" : "need"} you`);
    mid.append(workingEl);
    if (!sim.environment) mid.append(waitingEl);
    mid.append(restEl);
    if (refused) mid.append(el("span", "c-red hide-phone", `${refused} refused`));

    const right = el("div", "status-right");
    const trouble = sim.unread ? ["NO T3 CODE DATA", "CANNOT READ T3 CODE - trying again"] : ["CONNECTION LOST", "CONNECTION LOST - reconnecting"];
    if (!sim.connected) right.append(el("span", "bg-err", trouble[+wide]));
    if (loading) right.append(el("span", "bg-pause", `OPENING ${wide ? loading : loading.slice(5)}`));
    if (sim.paused) right.append(el("span", "bg-pause", "PAUSED"));
    if (rp) right.append(el("span", "bg-replay", wide ? `REPLAY ${rp.day} ${rp.speed}x` : `REPLAY ${rp.day.slice(5)}`));
    else if (sim.connected && sim.environment) {
      const linked = sim.environment.status === "linked";
      right.append(el("span", linked ? "bg-live" : "bg-pause", linked ? "DELEGATED" : "CHECK LINK"));
    } else if (sim.connected) right.append(el("span", "bg-live", "LIVE"));

    const showHealth = wide && !rp && view !== undefined;
    let healthEl = showHealth ? buildHealthBtn(view, 4, () => this.actions.openScreen("health")) : null;

    this.statusBar.classList.remove("status-tight");
    this.statusBar.replaceChildren(...(healthEl ? [left, mid, healthEl, right] : [left, mid, right]));

    const overflows = () => this.statusBar.scrollWidth > this.statusBar.clientWidth + 1;
    if (!wide) {
      if (overflows()) this.statusBar.classList.add("status-tight");
    } else {   // Degrade cleanly so nothing is ever cut off or wraps down to 900 px. The load of each card says more than the date.
      if (overflows()) clockEl.textContent = fmtTimeShort(sim.simTime);
      if (overflows() && healthEl && view && view.gpus.length > 1) {
        const compact = buildHealthBtn(view, 1, () => this.actions.openScreen("health"));
        healthEl.replaceWith(compact);
        healthEl = compact;
      }
      if (overflows()) this.statusBar.classList.add("status-tight");
      if (overflows()) restEl.classList.add("hidden");
      if (overflows()) clockEl.classList.add("hidden");
    }
    if (overflows()) left.classList.add("compact");
    // Keep a pending question visible, otherwise give the working count priority.
    if (overflows()) (waiting ? workingEl : waitingEl).classList.add("hidden");
    if (overflows()) mid.classList.add("hidden");
    while (overflows() && right.children.length > 1) right.lastChild.remove();   // the first of them says the most
  }

  _renderReplay() {
    const rp = this.sim.mode === "replay" ? this.sim.replay : null;
    this.replayBar.classList.toggle("hidden", !rp);
    if (!rp) return;
    if (this._changed("replay", rp.day, rp.speed, this.sim.paused)) {
      this.clock = el("span", "c-cyan");
      this.fill = el("div", "seek-fill");
      this.head = el("div", "seek-head");
      const track = el("div", "seek-track");
      track.append(this.fill, this.head);
      track.addEventListener("click", (e) => {
        const r = track.getBoundingClientRect();
        this.actions.seekReplay((e.clientX - r.left) / Math.max(1, r.width));
      });
      const speeds = [["1:", 60], ["2:", 300], ["3:", 1200]].map(([k, n]) => keyBtn(tv ? "" : k, `${n}x`, () => this.actions.setReplaySpeed(n), rp.speed === n));
      this.replayBar.replaceChildren(this.clock, ...speeds, keyBtn(tv ? "" : "Space ", this.sim.paused ? "Play" : "Pause", () => this.actions.togglePause()),
        track, keyBtn(tv ? "" : "Esc ", "Live", () => this.actions.exitReplay()));
    }
    const done = `${(100 * Math.max(0, Math.min(1, (rp.time - rp.from) / Math.max(1, rp.to - rp.from)))).toFixed(2)}%`;
    this.clock.textContent = fmtTimeShort(rp.time);
    this.fill.style.width = done;
    this.head.style.left = `calc(${done} - 2px)`;
  }

  _renderLog() {
    const lines = this.sim.log.slice(-Math.max(1, Math.floor((this.logBar.clientHeight - 8) / parseFloat(getComputedStyle(this.logBar).lineHeight))));
    if (!this._changed("log", ...lines.map(x => x.text))) return;
    this.logBar.replaceChildren(...lines.map(x => el("div", `log-line c-${x.color || "gray"}`, x.text)));
  }
}
