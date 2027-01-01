// Keyboard, mouse, touch and overview-map input handlers.
import { scale } from "./tv.js";
import { worksHit } from "./works.js";

const CALM_STAY = new Set([" ", "g", "G", "m", "M", "+", "=", "-", "_"]);
const GAME_KEYS = new Set([
  "c", "C", "t", "T", "b", "B", "e", "E", "u", "U", "a", "A", "l", "L", "?",
  "Enter", "Tab", "o", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown",
  "w", "W", "s", "S", "d", "D", "h", "H", "f", "F", "v", "V",
  "1", "2", "3", "4", "5", "6", "7", "8", "9",
]);

export function installInput({ canvas, overview, world, sim, renderer, screens, ui, calm, card, actions, pickUnitAt }) {
  window.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key !== "Shift") getSelection().removeAllRanges();
    const k = e.key;

    if (k === "z" || k === "Z") { actions.toggleCalm(); return; }
    if (calm.on) {
      if (k === "Escape") { e.preventDefault(); actions.leaveCalm(); return; }
      if (!CALM_STAY.has(k)) {
        if (!GAME_KEYS.has(k)) return;
        actions.leaveCalm();
      }
    }
    const step = renderer.tile * (e.shiftKey ? 8 : 3);

    if (k === "Escape") { e.preventDefault(); actions.back(); return; }
    if (k === " ") { e.preventDefault(); actions.togglePause(); return; }
    if (k === "g" || k === "G") { actions.toggleGfx(); return; }
    if (k === "m" || k === "M") { actions.nextSound(); return; }
    if (k === "v" || k === "V") { actions.openScreen("environments"); return; }
    if (screens.active === "environments") {
      if (k === "Enter") screens.root.querySelector(".env-list .active")?.click();
      else if (k === "ArrowDown" || k === "ArrowUp") {
        const count = sim.environments.length + 1;
        screens.envIndex = (screens.envIndex + (k === "ArrowDown" ? 1 : -1) + count) % count;
        screens.render();
        screens.root.querySelector(".env-list .active")?.scrollIntoView({ block: "nearest" });
      } else return;
      e.preventDefault();
      return;
    }
    if (k === "c" || k === "C") {
      if (ui.panel === "unit" && renderer.selectedId && !screens.active) actions.openSingleConsole(renderer.selectedId);
      else actions.openScreen("consoles");
      return;
    }
    if (k === "t" || k === "T") { actions.openScreen("tools"); return; }
    if (k === "b" || k === "B") { actions.openScreen("permissions"); return; }
    if (k === "e" || k === "E") { actions.openScreen("health"); return; }
    if (k === "u" || k === "U") { actions.openPanel("units"); return; }
    if (k === "a") { actions.openPanel("log"); return; }
    if (k === "l" || k === "L") { actions.openPanel("legends"); return; }
    if (k === "?") { actions.openScreen("help"); return; }

    if (k === "Enter") {
      e.preventDefault();
      if (screens.active === "consoles") screens.activateSelection();
      else if (ui.panel === "units" || ui.panel === "legends") ui.activateList();
      else actions.viewSelected();
      return;
    }

    if (screens.active === "consoles" && !screens.consoleUnitId && (k === "ArrowLeft" || k === "ArrowRight" || k === "ArrowUp" || k === "ArrowDown")) {
      e.preventDefault();
      screens.moveSelection(k === "ArrowLeft" || k === "ArrowUp" ? -1 : 1);
      return;
    }

    if (k === "o" && ((ui.panel === "unit" && renderer.selectedId) || screens.consoleUnitId)) {
      actions.openSelectedThread();
      return;
    }
    if (screens.active) return;

    if (k === "Tab") { e.preventDefault(); actions.nextUnit(); return; }
    if ((ui.panel === "units" || ui.panel === "legends") && (k === "ArrowUp" || k === "ArrowDown")) {
      e.preventDefault();
      ui.moveList(k === "ArrowUp" ? -1 : 1);
      return;
    }

    if (k === "ArrowLeft" || (k === "A" && e.shiftKey)) { e.preventDefault(); renderer.pan(-step, 0); return; }
    if (k === "ArrowRight" || k === "d" || k === "D") { e.preventDefault(); renderer.pan(step, 0); return; }
    if (k === "ArrowUp" || k === "w" || k === "W") { e.preventDefault(); renderer.pan(0, -step); return; }
    if (k === "ArrowDown" || k === "s" || k === "S") { e.preventDefault(); renderer.pan(0, step); return; }

    if (k === "+" || k === "=") { e.preventDefault(); renderer.zoom(1); return; }
    if (k === "-" || k === "_") { e.preventDefault(); renderer.zoom(-1); return; }
    if (k === "h" || k === "H") { actions.toggleWhole(); return; }
    if (k === "f" || k === "F") { actions.toggleFollow(); return; }

    if (k >= "1" && k <= "9") {
      if (sim.mode === "replay" && k <= "3") {
        if (k === "1") actions.setReplaySpeed(60);
        else if (k === "2") actions.setReplaySpeed(300);
        else if (k === "3") actions.setReplaySpeed(1200);
      } else {
        actions.selectNumber(Number(k));
      }
    }
  });

  // Mouse pan / click / hover on canvas
  let drag = null;
  canvas.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "touch") return;
    drag = { x: e.clientX, y: e.clientY, moved: false };
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (e.pointerType === "touch") return;
    if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) > 4 || Math.abs(dy) > 4) drag.moved = true;
      if (drag.moved) {
        card.hide();
        if (calm.on) actions.leaveCalm(true);
        renderer.pan(-dx / scale, -dy / scale); drag.x = e.clientX; drag.y = e.clientY;
      }
      return;
    }
    if (!calm.on && !screens.active) card.onPointerMove(e.clientX, e.clientY, false);
  });
  canvas.addEventListener("pointerleave", () => { card.onPointerLeave(); });
  canvas.addEventListener("pointerup", (e) => {
    if (!drag) return;
    if (!drag.moved) {
      const hit = pickUnitAt(e.clientX, e.clientY);
      const tile = !hit ? renderer.screenToTile(e.clientX, e.clientY) : null;
      const wasCalm = calm.on;
      if (wasCalm) actions.leaveCalm();
      if (hit) actions.viewUnit(hit.id);
      else if (tile && worksHit(world, tile.x, tile.y)) { card.hide(); actions.openScreen("health"); }
      else if (!wasCalm) card.onCanvasClick(e.clientX, e.clientY, false);
    }
    drag = null;
  });
  // A notch of a mouse wheel is one step. A trackpad sends dozens of small moves for one stroke: they are added up, so that it stops at the sizes between.
  let turned = 0, lastWheel = 0, lastStep = 0;
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    card.hide();
    const rect = canvas.getBoundingClientRect();
    const move = e.deltaY * (e.deltaMode ? 40 : e.ctrlKey ? 8 : 1), fresh = e.timeStamp - lastWheel > 250;   // ctrlKey: two fingers that spread or close
    if (!move) return;
    lastWheel = e.timeStamp;
    turned = fresh || turned * move < 0 ? move : turned + move;
    if (!fresh && (Math.abs(turned) < 100 || e.timeStamp - lastStep < 120)) return;
    turned = 0;
    lastStep = e.timeStamp;
    renderer.zoom(move < 0 ? 1 : -1, (e.clientX - rect.left) / scale, (e.clientY - rect.top) / scale);
  }, { passive: false });

  // Touch pan / pinch / tap on canvas
  let touchState = null;
  canvas.addEventListener("touchstart", (e) => {
    if (e.touches.length === 1) touchState = { mode: "pan", x: e.touches[0].clientX, y: e.touches[0].clientY, moved: false };
    else if (e.touches.length === 2) touchState = { mode: "pinch", dist: Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY) };
  }, { passive: true });
  canvas.addEventListener("touchmove", (e) => {
    if (!touchState) return;
    if (touchState.mode === "pan" && e.touches.length === 1) {
      const t = e.touches[0], dx = t.clientX - touchState.x, dy = t.clientY - touchState.y;
      if (Math.abs(dx) > 5 || Math.abs(dy) > 5) touchState.moved = true;
      if (touchState.moved) {
        card.hide();
        if (calm.on) actions.leaveCalm(true);
        renderer.pan(-dx / scale, -dy / scale); touchState.x = t.clientX; touchState.y = t.clientY;
      }
    } else if (touchState.mode === "pinch" && e.touches.length === 2) {
      const d = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
      if (Math.abs(d - touchState.dist) > 36) { card.hide(); renderer.zoom(d > touchState.dist ? 1 : -1); touchState.dist = d; }
    }
  }, { passive: true });
  canvas.addEventListener("touchend", (e) => {
    if (touchState && touchState.mode === "pan" && !touchState.moved && e.changedTouches.length) {
      const pt = e.changedTouches[0];
      const hit = pickUnitAt(pt.clientX, pt.clientY);
      const tile = !hit ? renderer.screenToTile(pt.clientX, pt.clientY) : null;
      const wasCalm = calm.on;
      if (wasCalm) actions.leaveCalm();
      if (hit) actions.viewUnit(hit.id);
      else if (tile && worksHit(world, tile.x, tile.y)) { card.hide(); actions.openScreen("health"); }
      else if (!wasCalm) card.onCanvasClick(pt.clientX, pt.clientY, true);
    }
    if (e.touches.length === 0) touchState = null;
  }, { passive: true });

  // Overview map click & drag
  function panFromOverview(clientX, clientY) {
    if (!overview) return;
    const r = overview.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) return;
    renderer.follow = false;
    renderer.centerOn(Math.max(0, Math.min(1, (clientX - r.left) / r.width)) * world.width, Math.max(0, Math.min(1, (clientY - r.top) / r.height)) * world.height);
  }
  let ovDrag = false;
  if (overview) {
    overview.addEventListener("pointerdown", (e) => { ovDrag = true; overview.setPointerCapture(e.pointerId); panFromOverview(e.clientX, e.clientY); });
    overview.addEventListener("pointermove", (e) => { if (ovDrag) panFromOverview(e.clientX, e.clientY); });
    overview.addEventListener("pointerup", () => { ovDrag = false; });
  }
}
