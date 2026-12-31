// The remote is optional. Mouse, touch and keyboard still work on a wall display.
const query = new URLSearchParams(location.search);
export const tv = query.has("tv");
export let scale = 1;
export const quiet = tv && query.has("quiet");

/** The TV view is as large as the window has room for: its layout needs 960 pixels across and 440 down. One of them always covers whole pixels of the screen. */
function fit() {
  const dots = window.devicePixelRatio || 1;
  scale = Math.max(1, Math.floor(Math.min(innerWidth / 960, innerHeight / 440) * dots + .01) / dots);
  document.documentElement.style.setProperty("--tv-scale", scale);
}

if (tv) {
  fit();
  addEventListener("resize", fit);
  const css = document.createElement("link");
  css.rel = "stylesheet";
  css.href = "./tv.css";
  await new Promise(done => { css.onload = css.onerror = done; document.head.append(css); });   // it enlarges the page, and the first zoom depends on the size
  document.title = "Vibe Castle";
}

const arrows = { 37: [-1, 0], 38: [0, -1], 39: [1, 0], 40: [0, 1] };
const controls = "button:enabled, a[href], [role=button], .term-box, .seek-track, #log-bar, canvas";
const area = "#menu-body, .scr-body";
const group = "#menu-keys, #menu-body, #menu-head, #overview-wrap, #status-bar, #replay-bar, .scr-head, .scr-body";
const center = (r, axis) => axis ? r.top + r.height / 2 : r.left + r.width / 2;

// Compare the gap between facing edges, favouring a shared row or column.
// The centre alone makes a wide row harder to reach than a diagonal button.
function distance(a, b, dx, dy) {
  const vertical = dy !== 0, sign = dy || dx;
  const along = sign * (center(b, vertical) - center(a, vertical));
  const gap = along - (vertical ? a.height + b.height : a.width + b.width) / 2;
  if (along <= 1 || gap < -2) return Infinity;
  const across = Math.abs(center(a, !vertical) - center(b, !vertical));
  const miss = Math.max(0, across - (vertical ? a.width + b.width : a.height + b.height) / 2);
  return gap + 3 * miss + across * 0.15;
}

function remoteFocus(actions, screens, ui) {
  let current, region, index, view, previous;
  const root = () => screens.active ? screens.root : document;
  const panel = () => root().querySelector(screens.active ? ".scr-body" : "#menu-body");
  function targets() {
    const list = Array.from(root().querySelectorAll(controls)).filter(e => e.offsetWidth && e.offsetHeight);
    const box = panel();
    if (box && box.scrollHeight > box.clientHeight && (box === current || !list.some(e => box.contains(e)))) list.push(box);
    return list;
  }

  function mark(el) {
    current?.classList.remove("tv-focus");
    current = el;
    if (!el) return;
    region = el.closest(group);
    index = region ? Array.from(region.querySelectorAll(controls)).indexOf(el) : -1;
    el.classList.add("tv-focus");
    const box = el.parentElement.closest(area);
    if (!box) return;
    const r = el.getBoundingClientRect(), bound = box.getBoundingClientRect();
    if (r.top < bound.top + 4) box.scrollTop -= (bound.top + 4 - r.top) / scale;
    else if (r.bottom > bound.bottom - 4) box.scrollTop += (r.bottom - bound.bottom + 4) / scale;
  }

  // Panels replace their buttons while live events arrive. Keep the same place
  // in the same region, even when a button's text changes every second.
  function restore() {
    if (document.body.classList.contains("calm")) { mark(null); view = null; return; }
    const next = [screens.active, screens.consoleUnitId, ui.panel, ui.sim.mode].join("|");
    if (next === view && current?.isConnected && current.offsetWidth) return;
    const list = targets(), box = panel();
    let el;
    if (next === view && region) {
      const section = region.id ? document.getElementById(region.id) :
        root().querySelector(region.matches(".scr-head") ? ".scr-head" : ".scr-body");
      el = index < 0 ? section : section?.querySelectorAll(controls)[index];
    }
    if (next !== view && previous?.view === next) {
      el = previous.id ? document.getElementById(previous.id) : list[previous.index];
      if (previous.label) el = list.find(e => e.textContent === previous.label && e.closest("#menu-keys"));
    }
    if (!list.includes(el)) {
      el = screens.active || ui.panel !== "now" ? list.find(e => box?.contains(e)) :
        list.find(e => e.closest("#menu-keys"));
    }
    view = next;
    mark(el || list[0]);
  }

  function move(dx, dy) {
    restore();
    if (!current) return;
    const box = current.closest(area);
    if (box && dy) {
      const pos = box.scrollTop, r = current.getBoundingClientRect(), b = box.getBoundingClientRect();
      if (box === current || (dy > 0 ? r.bottom > b.bottom : r.top < b.top)) {
        box.scrollTop += dy * Math.floor(box.clientHeight * 0.75);
        if (pos !== box.scrollTop) return;
      }
    }
    const a = current.getBoundingClientRect();
    let best, score = Infinity;
    for (const el of targets()) {
      if (el === current) continue;
      const r = el.getBoundingClientRect(), scroll = el.parentElement.closest(area);
      if (scroll) {
        const b = scroll.getBoundingClientRect();
        // Only enter a scrolled list through visible rows. Within the list
        // the next row may be just outside the clipping edge.
        if (r.bottom <= b.top || r.top >= b.bottom) {
          if (scroll !== box || !dy) continue;
          if (dy > 0 ? r.top >= b.bottom : r.bottom <= b.top) {
            if (Math.abs(center(r, false) - center(a, false)) < a.width / 2) {
              const d = distance(a, r, dx, dy);
              if (d < score) { score = d; best = el; }
            }
          }
          continue;
        }
      }
      const d = distance(a, r, dx, dy);
      if (d < score) { best = el; score = d; }
    }
    // Unit details can extend well below their last button. Let Down page
    // through the remaining text before crossing to the next region.
    if (box && dy && !box.contains(best || null)) {
      const before = box.scrollTop;
      box.scrollTop += dy * Math.floor(box.clientHeight * 0.75);
      if (box.scrollTop !== before) { mark(box); return; }
      if (box === current) {
        const item = box.querySelector(controls);
        if (item && dy < 0) { mark(item); return; }
      }
    }
    if (best) mark(best);
    else if (dy && panel()) panel().scrollTop += dy * Math.floor(panel().clientHeight * 0.7);
  }

  function press() {
    restore();
    if (!current || current.matches(area)) return;
    previous = { view, index: targets().indexOf(current), id: current.id,
      label: current.closest("#menu-keys") && current.textContent };
    if (current.id === "fort-canvas") actions.viewSelected();
    else if (current.id === "overview") actions.toggleWhole();
    else if (current.matches(".seek-track")) actions.seekReplay(0.5);
    else current.click();
    restore();
  }

  new MutationObserver(restore).observe(document.getElementById("app"), { childList: true, subtree: true });
  return { move, press, restore };
}

// The lines to the TV stay open as long as somebody holds them.
let ear, mouth;

/** An LG TV asks before its screen saver starts and waits three seconds for a no. It takes the no only from the page that wanted to be asked. */
function keepAwake(alive) {
  if (!window.PalmServiceBridge) return;   // any other screen
  const clientName = `vibe-castle-${Date.now().toString(36)}`;
  const call = (method, message, heard) => {
    const line = new window.PalmServiceBridge();
    line.onservicecallback = heard;
    line.call(`luna://com.webos.service.tvpower/power/${method}`, JSON.stringify({ clientName, ...message }));
    return line;
  };
  ear = call("registerScreenSaverRequest", { subscribe: true }, text => {
    let asked = {};
    try { asked = JSON.parse(text); } catch { /* not a question */ }
    if (asked.timestamp) mouth = call("responseScreenSaverRequest", { ack: !alive(), timestamp: asked.timestamp }, () => {});
  });
  const drop = () => {
    try { ear?.cancel?.(); } catch {}
    try { mouth?.cancel?.(); } catch {}
  };
  addEventListener("pagehide", drop);
  addEventListener("beforeunload", drop);
}

export function installTV(actions, calm, renderer, screens, ui, sound) {
  renderer.maxDpr = 1; // webOS reports a device pixel ratio of two even at 1920x1080.
  if (!quiet) sound.wake(); // A gesture retries if the platform blocks autoplay.
  const focus = remoteFocus(actions, screens, ui);
  calm.hintText = "Arrows: move    CH +/-: zoom    OK: menu    Play: pause    Back: exit";
  calm.pauseText = "Paused. Press Play to continue.";
  // A picture that stands still can burn into the screen, so the screen saver may come then.
  keepAwake(() => !document.hidden && ui.sim.connected && !ui.sim.paused);
  let timer;
  function activity() {
    clearTimeout(timer);
    timer = setTimeout(() => { if (!calm.on) actions.toggleCalm(); }, 180000);
  }
  activity();
  for (const event of ["pointerdown", "pointermove", "wheel", "click"]) addEventListener(event, activity, true);
  addEventListener("keydown", e => {
    activity();
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const code = e.keyCode, back = code === 461 || e.key === "GoBack" || e.key === "BrowserBack";
    // Zero is free on the TV remote. Keep the normal launcher on the live castle.
    if (calm.on && (code === 48 || e.key === "0") && !e.repeat) {
      e.preventDefault();
      e.stopImmediatePropagation();
      const env = query.has("env") ? "&env=" + encodeURIComponent(query.get("env")) : "";
      location.replace("/fengshui.html?tv" + (quiet ? "&quiet" : "") + env);
      return;
    }
    if (!back && !arrows[code] && ![13, 19, 33, 34, 415, 179].includes(code) && e.key !== "Escape") return;
    e.preventDefault();
    e.stopImmediatePropagation();
    if (!arrows[code] && e.repeat) return;
    if (calm.manualUntil && calm.manualUntil > performance.now()) calm.manualUntil = performance.now() + 60000;
    if (back && calm.on) { window.close(); return; }
    sound.wake();
    if (code === 415 || code === 19 || code === 179) {
      calm.hint = 0;
      actions.togglePause();
    } else if (back || e.key === "Escape") {
      if (calm.on) actions.leaveCalm(true);
      else if (screens.active || ui.panel !== "now" || ui.sim.mode === "replay") actions.back();
      else actions.toggleCalm();
    } else if (code === 13) {
      if (calm.on) actions.leaveCalm(true);
      else focus.press();
    } else if (code === 33 || code === 34) {
      renderer.zoom(code === 33 ? 1 : -1);
    } else if (calm.on) {
      const [x, y] = arrows[code];
      renderer.pan(x * renderer.tile * 3, y * renderer.tile * 3);
      calm.manualUntil = performance.now() + 60000;
      calm.glide = calm.stop = null;
    } else focus.move(...arrows[code]);
    focus.restore();
  }, true);
}
