// How busy the computer is, in words and numbers: the same on the map, in the status line and on its own screen.
// `machine` in API.md tells what is measured. What nobody knows is null there and "?" here.
const GB = 1024 ** 3;   // as nvidia-smi and free count
const MAKER = { nvidia: "NVIDIA", amd: "AMD", intel: "Intel", apple: "Apple" };

const percent = x => (x == null ? "?" : `${Math.round(x)}%`);
const size = n => (n < 99.95 * GB ? (n / GB).toFixed(1) : String(Math.round(n / GB)));
const listed = (...parts) => parts.filter(Boolean).join(", ");
const heat = x => (x.temp == null ? "" : `${Math.round(x.temp)} °C`);

/** A full memory stops programs, so it is coloured from `yellow` and `red` percent on. A high load is only work. */
function memory(name, m, yellow, red) {
  if (!m || m.used == null) return null;
  if (!m.total) return { name, part: null, text: `${size(m.used)} GB`, amount: `${size(m.used)} GB`, color: "white" };
  const pct = Math.min(100, 100 * m.used / m.total);
  return { name, part: pct / 100, text: percent(pct), amount: `${size(m.used)} / ${size(m.total)} GB`, color: pct >= red ? "red" : pct >= yellow ? "yellow" : "white" };
}

function card(g, n, many) {
  const load = g.asleep ? 0 : g.load, maker = MAKER[g.maker] || "";
  return {
    name: many ? `GPU ${n + 1}` : "GPU",
    model: maker && !g.name.toLowerCase().includes(maker.toLowerCase()) ? `${maker} ${g.name}` : g.name,
    load: load == null ? null : load / 100, text: percent(load), asleep: g.asleep,
    vram: g.asleep ? null : memory("VRAM", g, 98, 101),
    extra: listed(heat(g), g.watts != null && `${Math.round(g.watts)} W`),
    note: (g.asleep ? ["Asleep. It is not asked, because that would wake it."]
      : [g.load == null && "It does not tell how busy it is.", g.shared && "It uses the computer's RAM.", g.part && "Only your own programs are counted."]).filter(Boolean).join(" "),
  };
}

/** The memory of all cards as one. Cards that use the computer's RAM count only when none has memory of its own, and then that RAM counts once. */
function together(gpus) {
  const told = gpus.filter(g => !g.asleep && g.used != null && g.total), own = told.filter(g => !g.shared), some = own.length ? own : told;
  const sum = key => some.reduce((n, g) => n + g[key], 0);
  return some.length ? memory("VRAM", { used: sum("used"), total: own.length ? sum("total") : Math.max(...some.map(g => g.total)) }, 98, 101) : null;
}

let last, lastView;   // the map asks in every frame, a new reading comes every few seconds

/** All that the page says about the computer. Null when it cannot be read now, undefined when nobody tells of one. */
export function healthView(h) {
  if (h === last) return lastView;
  last = h;
  return lastView = h && viewOf(h);
}

function viewOf({ cpu, ram, swap, gpus }) {
  const many = gpus.length > 1;
  return {
    cpu: { name: "CPU", model: listed(cpu.name, cpu.threads && `${cpu.threads} threads`), load: cpu.load == null ? null : cpu.load / 100, text: percent(cpu.load), extra: heat(cpu) },
    ram: memory("RAM", ram, 90, 97), swap: memory("Swap", swap, 101, 101),
    gpus: gpus.map((g, n) => card(g, n, many)), vram: together(gpus),
  };
}

/** The few words for the status line: up to `each` cards one by one, more of them as their average. */
export function healthLine(view, each = 4) {
  if (!view) return [];
  const { cpu, ram, gpus, vram } = view, known = gpus.filter(g => g.load != null), white = text => ({ text, color: "white" });
  const mean = known.length ? 100 * known.reduce((n, g) => n + g.load, 0) / known.length : null;
  return [
    { name: "CPU", ...white(cpu.text) }, ram,
    gpus.length > each ? { name: `${gpus.length} GPUs`, ...white(percent(mean)) } : gpus.length ? { name: "GPU", ...white(gpus.map(g => g.text).join(" ")) } : null,
    vram,
  ].filter(Boolean).map(({ name, text, color }) => ({ name, text, color }));
}
