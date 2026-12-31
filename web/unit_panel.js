// Single-agent detail panel inside #menu-body.
import { MODE_LABEL, PROVIDER_COLOR, SKILL_NAME } from "./palette.js";
import { contextOf, fmtElapsed, fmtTook, labelOf, skillRank } from "./names.js";
import { askLines, dwarfIcon, el, instIcon, keyBtn, renderCalls, spriteIcon } from "./screens.js";
import { cacheSummary, describeJob, prSummary } from "./explain.js";
import { tv } from "./tv.js";

export function renderUnitPanel(ui) {
  const { sim, renderer, screens, actions, numbers, menuBody, unitDetail } = ui;
  const gfx = renderer.gfx;
  const u = sim.activeUnits.get(renderer.selectedId);
  if (!u) { menuBody.append(el("div", "c-gray", "No agent selected. Press Tab or click one.")); return; }

  const pcol = PROVIDER_COLOR[u.provider] || "gray";
  const num = numbers.of(u.id);
  const head = el("div", "row");
  const hl = el("div", "row-left");
  if (num != null) hl.append(el("span", u.status === "waiting" ? "num-badge wait" : "num-badge", String(num)));
  hl.append(dwarfIcon(u, gfx), el("span", `c-${pcol} trunc`, u.name));
  head.append(hl, el("span", u.status === "waiting" ? "bg-wait" : u.status === "failed" ? "bg-err" : "c-green", u.status.toUpperCase()));
  menuBody.append(head);

  const meta = el("div", "row");
  meta.append(el("span", "trunc c-white", `${u.model || "unknown"}${u.effort ? " (" + u.effort + ")" : ""}`), el("span", "c-gray", fmtElapsed(sim.simTime - u.since)));
  menuBody.append(meta);
  menuBody.append(el("div", "row-wrap c-yellow", u.title || "(untitled thread)"));
  menuBody.append(el("div", "row-wrap c-gray", `Hall: ${sim.projectName(u.project)}`));
  const fill = contextOf(u.ctx), full = fill && Math.max(1, Math.round(fill.share * 8)), bar = fill && fill.pct != null ? `${"█".repeat(full)}${"░".repeat(8 - full)} ` : "";
  if (fill) {
    const line = el("div", "row-left");
    line.append(spriteIcon("sign_scroll", "=", "white", gfx), el("span", `c-${fill.color}`, `Context ${bar}${fill.long}`));
    menuBody.append(line);
  }
  if (u.branch) menuBody.append(el("div", "row-wrap c-gray", `Workspace: ${u.branch}`));
  const prLine = prSummary(u.pr);
  if (prLine) menuBody.append(el("div", `row-wrap c-${prLine.color}`, prLine.text));
  if (u.plan && u.plan[2] > 0) {
    const done = Math.min(u.plan[2], u.plan[0]), total = u.plan[2];
    const pFill = Math.round((done / total) * 8);
    const pBar = `${"█".repeat(pFill)}${"░".repeat(8 - pFill)}`;
    menuBody.append(el("div", `row-wrap c-${done >= total ? "green" : "cyan"}`, `Plan ${pBar} ${done}/${total} steps`));
  }
  const cacheLine = cacheSummary(u.cache, sim.simTime);
  if (cacheLine) menuBody.append(el("div", `row-wrap c-${cacheLine.color}`, cacheLine.text));
  if (u.mode && MODE_LABEL[u.mode]) menuBody.append(el("div", "row-wrap c-white", `Permissions: ${MODE_LABEL[u.mode]}`));
  if (u.blocks > 0) menuBody.append(el("div", "c-red", `Refused calls: ${u.blocks}`));

  if (u.status === "working" || u.status === "waiting") {
    const asks = u.status === "waiting" && u.ask, jl = describeJob(sim, u);
    const nowRow = el("div", "row-left row-wrap");
    const inst = sim.unitInstrument(u);
    if (inst) nowRow.append(instIcon(inst, gfx));
    nowRow.append(el("span", asks ? "bg-wait" : jl.cls, `${asks ? "Waits for you" : jl.text}${jl.time ? " (" + jl.time + ")" : ""}`));
    menuBody.append(nowRow);
    if (asks) menuBody.append(...askLines(u));
  }

  const actRow = el("div", "row-left");
  actRow.append(keyBtn(tv ? "" : "f ", renderer.follow ? "Unfollow" : "Follow", () => actions.toggleFollow(), renderer.follow));
  const past = sim.mode === "replay";
  if (!past && !sim.environment) actRow.append(keyBtn(tv ? "" : "c ", "Console", () => actions.openSingleConsole(u.id)));
  if (u.link) actRow.append(keyBtn(tv ? "" : "o ", u.status === "waiting" && !past ? "Open in T3 to answer" : "Open in T3", () => window.open(u.link, "_blank", "noopener")));
  menuBody.append(actRow);
  if (sim.environment) {
    menuBody.append(el("div", "row-wrap c-cyan", sim.environment.name),
      el("div", "row-wrap c-gray", "This node tracks the task. The other machine keeps its console and messages."));
    return;
  }

  const calls = (screens.consoleData[u.id] || []).slice(-2);
  if (calls.length && !past) {
    menuBody.append(el("div", "sec-title", "CONSOLE (LAST 2 CALLS)"));
    const mini = el("div", "mini-term");
    renderCalls(mini, calls, sim.simTime, gfx, 3);
    menuBody.append(mini);
  }

  const det = unitDetail && unitDetail.id === u.id ? unitDetail : null;
  menuBody.append(el("div", "sec-title", "ASKED / SAID"));
  if (!det || det.loading) menuBody.append(el("div", "c-gray", "Loading scroll..."));
  else {
    if (det.asked) menuBody.append(el("div", "row-wrap c-white", `Asked: ${det.asked}`));
    if (det.said) menuBody.append(el("div", "row-wrap c-gray", `Said: ${det.said}`));
  }

  if (det && det.recent && det.recent.length) {
    menuBody.append(el("div", "sec-title", "RECENT JOBS"));
    for (const j of det.recent.slice(0, 8)) {
      const r = el("div", "row");
      const rl = el("div", "row-left");
      if (j.x) rl.append(instIcon(j.x, gfx));
      rl.append(el("span", "trunc c-white", `${j.w || j.k}${labelOf(j)}`));
      const col = { ok: "green", fail: "red", block: "red", open: "yellow", held: "yellow" }[j.s] || "gray";
      const end = { fail: "failed", block: "refused", stop: "stopped", gone: "left open", held: "waits for you" }[j.s] || j.s;
      r.append(rl, el("span", `c-${col}`, ["open", "held", "gone"].includes(j.s) ? end : `${end} ${fmtTook(j.d)}`));
      menuBody.append(r);
    }
  }

  const skills = Object.entries(u.n || {}).filter(([k, v]) => v > 0 && SKILL_NAME[k]).sort((a, b) => b[1] - a[1]);
  menuBody.append(el("div", "sec-title", "SKILLS"));
  if (!skills.length) menuBody.append(el("div", "c-gray", "No skills recorded yet."));
  else {
    for (const [k, cnt] of skills.slice(0, 8)) {
      const rk = skillRank(cnt);
      const r = el("div", "row");
      r.append(el("span", rk.index >= 8 ? "c-cyan" : "c-white", `${rk.name} ${SKILL_NAME[k]}`), el("span", "c-gray", String(cnt)));
      menuBody.append(r);
    }
  }
}
