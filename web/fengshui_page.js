// A self-contained example. Nothing here reads the agent feed or saves a thread name.
import { ELEMENTS, limits, sizes } from "./fengshui.js";
import { build, paint, shield, show } from "./fengshui_draw.js";
import { PAL } from "./palette.js";

const samples = [
  { name: "Map the night sky", context: 140000, lines: 480, readers: 2, workers: 3, sleepers: 1 },
  { name: "Chart the tides", context: 310000, lines: 1900, readers: 3, workers: 3, sleepers: 0 },
  { name: "Map the mines", context: 30000, lines: 0, readers: 1, workers: 0, sleepers: 2 },
  { name: "Ring the bell", context: 50000, lines: 80, readers: 0, workers: 2, sleepers: 1 },
  { name: "Sort the scrolls", context: 220000, lines: 750, readers: 2, workers: 1, sleepers: 2 },
];
const byId = id => document.getElementById(id);
const ctx = byId("hall").getContext("2d"), name = byId("name"), paths = byId("paths");
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const heat = { cold: "Cold forge", embers: "Embers", forge: "Lit forge", hearth: "Hearth" };
let active, change, paused = reduced.matches, frame, lastPaint = 0;

function draw(now = performance.now()) {
  if (change && (paused || now - change.since >= 1500)) change = null;
  show(ctx, active.room, paused ? 0 : now, change, paths.checked);
  lastPaint = now;
}

function animate(now) {
  if (change || now - lastPaint >= 120) draw(now);
  frame = requestAnimationFrame(animate);
}

function motion(stop) {
  paused = stop;
  byId("motion").textContent = stop ? "Play animation" : "Pause animation";
  cancelAnimationFrame(frame);
  draw();
  if (!paused) frame = requestAnimationFrame(animate);
}

function action() {
  const edited = name.value.trim() !== active.state.name;
  byId("action").textContent = edited ? "Reforge hall" : "Next thread";
  byId("forge").disabled = !name.value.trim();
}

function refresh(sample) {
  sample.room = build(sample.state);
  sample.label.textContent = sample.state.name;
  const picture = paint(sample.room, 0);
  sample.thumb.width = picture.width;
  sample.thumb.height = picture.height;
  sample.thumb.getContext("2d").drawImage(picture, 0, 0);
}

const roles = [
  ["readers", "Reading", "reader"],
  ["workers", "Working", "worker"],
  ["sleepers", "Resting", "sleeper"],
];

function changeCount(key, value) {
  active.state[key] = value;
  refresh(active);
  readings();
  draw();
}

const counters = roles.map(([key, label, person], index) => {
  const group = document.createElement("div"), title = document.createElement("span");
  title.textContent = label;
  const count = document.createElement("output");
  count.setAttribute("aria-label", label);
  const button = (symbol, verb, delta) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = symbol;
    b.setAttribute("aria-label", verb + " a " + person);
    b.onclick = () => changeCount(key, active.state[key] + delta);
    return b;
  };
  const less = button("−", "Remove", -1), more = button("+", "Add", 1);
  const shortcut = document.createElement("kbd");
  shortcut.textContent = index + 1;
  title.prepend(shortcut);
  group.append(title, less, count, more);
  byId("crew").append(group);
  return { key, less, more, count };
});

function readings() {
  const { context, lines } = active.state;
  const { cases, fire, crates } = active.room.plan.size;
  for (const [key, value, id, unit] of [["context", context, "tokens", "tokens"], ["lines", lines, "changes", "lines"]]) {
    const input = byId(key), text = value.toLocaleString("en-US") + " " + unit;
    input.value = value;
    input.style.setProperty("--fill", 100 * value / input.max + "%");
    input.setAttribute("aria-valuetext", text);
    byId(id).textContent = text;
  }
  for (const { key, less, more, count } of counters) {
    const n = active.state[key];
    count.value = n;
    less.disabled = n === 0;
    more.disabled = n === limits[key];
  }
  const books = cases === 1 ? "1 bookcase" : cases + " bookcases";
  const stock = heat[fire] + " · " + crates + (crates === 1 ? " crate" : " crates");
  byId("books").textContent = books;
  byId("heat").textContent = stock;
  ctx.canvas.setAttribute("aria-label", [active.state.name, byId("element").textContent, books, stock, ...roles.map(([key, label]) => label + " " + active.state[key])].join(", "));
}

function select(sample, state) {
  const prior = active?.room;
  if (state) {
    sample.state = state;
    sample.draft = state.name;
    refresh(sample);
  }
  active = sample;
  for (const item of threads) item.button.setAttribute("aria-pressed", String(item === sample));
  const { plan } = sample.room;
  if (prior && prior.name !== sample.room.name && !paused) {
    change = { name: prior.name, old: prior.picture, since: performance.now() };
  } else change = null;
  name.value = sample.draft;
  const title = byId("element");
  title.textContent = plan.element[0].toUpperCase() + plan.element.slice(1) + " hall";
  title.style.color = PAL[ELEMENTS[plan.element].ink];
  shield(byId("crest").getContext("2d"), plan);
  readings();
  action();
  draw();
}

const threads = samples.map(start => {
  const button = document.createElement("button"), thumb = document.createElement("canvas"), label = document.createElement("span");
  const sample = { button, thumb, label, start, draft: start.name, state: { ...start } };
  thumb.setAttribute("aria-hidden", "true");
  label.dir = "auto";
  button.append(thumb, label);
  button.onclick = () => select(sample);
  byId("samples").append(button);
  refresh(sample);
  return sample;
});

document.querySelector("form").onsubmit = event => {
  event.preventDefault();
  const value = name.value.trim();
  if (!value) return;
  if (value === active.state.name) select(threads[(threads.indexOf(active) + 1) % threads.length]);
  else select(active, { ...active.state, name: value });
};
name.oninput = () => { active.draft = name.value; action(); };
byId("reset").onclick = () => select(active, { ...active.start });
for (const key of ["context", "lines"]) {
  byId(key).oninput = event => {
    active.state[key] = Number(event.target.value);
    const size = sizes(active.state), old = active.room.plan.size;
    if (size.cases !== old.cases || size.fire !== old.fire || size.crates !== old.crates) refresh(active);
    readings();
    draw();
  };
}
paths.onchange = () => draw();
byId("motion").onclick = () => motion(!paused);
reduced.onchange = event => motion(event.matches);
select(threads[0]);
motion(paused);

// The TV presents the examples until someone takes the remote.
const query = new URLSearchParams(location.search);
if (query.has("tv")) {
  document.documentElement.classList.add("workshop-tv");
  const step = delta => select(threads[(threads.indexOf(active) + delta + threads.length) % threads.length]);
  // Show two moments of work in the same hall before the next name arrives.
  // Restore the sample after it leaves. Taking control keeps the current scene.
  let study, forge;
  const present = () => {
    study = setTimeout(() => {
      if (paused || document.hidden) return;
      const s = active.state;
      s.context = s.context >= 200000 ? 90000 : s.context >= 60000 ? 250000 : 80000;
      s.readers = s.readers === 3 ? 2 : s.readers + 1;
      if (s.sleepers) s.sleepers--;
      refresh(active);
      readings();
    }, 4000);
    forge = setTimeout(() => {
      if (paused || document.hidden) return;
      const s = active.state;
      const done = s.lines >= 800;
      s.lines = done ? 0 : s.lines >= 150 ? 1320 : 420;
      s.workers = done ? 1 : 3;
      s.sleepers = done ? 2 : 0;
      refresh(active);
      readings();
    }, 8000);
  };
  present();
  const tour = setInterval(() => {
    if (!paused && !document.hidden) {
      const previous = active;
      step(1);
      previous.state = { ...previous.start };
      refresh(previous);
    }
    present();
  }, 12000);
  const manual = () => {
    clearInterval(tour);
    clearTimeout(study);
    clearTimeout(forge);
  };
  addEventListener("pointerdown", manual, { once: true });
  addEventListener("input", manual, { once: true });
  addEventListener("click", manual, { once: true });
  addEventListener("keydown", e => {
    manual();
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const code = e.keyCode;
    if (code === 461 || ["GoBack", "BrowserBack", "Escape"].includes(e.key)) {
      e.preventDefault();
      if (document.activeElement === name) name.blur();
      else {
        const env = query.has("env") ? "&env=" + encodeURIComponent(query.get("env")) : "";
        location.replace("/?tv" + (query.has("quiet") ? "&quiet" : "") + env);
      }
      return;
    }
    if (e.target === name || e.target.type === "range") return;
    if (code >= 49 && code <= 51) {
      const [key] = roles[code - 49];
      if (!e.repeat) changeCount(key, (active.state[key] + 1) % (limits[key] + 1));
    } else if (code === 37 || code === 39) step(code === 37 ? -1 : 1);
    else if (code === 13 && e.target === document.body) step(1);
    else if (code === 38 || code === 40) paths.click();
    else if ([19, 415, 179].includes(code)) motion(!paused);
    else return;
    e.preventDefault();
  });
}
