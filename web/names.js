import { BY_LABEL, INSTRUMENTS, SKILL_TIERS } from "./palette.js";

const FIRST_NAMES = [
  "Urist", "Kogan", "Rimtar", "Doren", "Bembul", "Zon", "Minkot", "Olon",
  "Stukos", "Kadol", "Lorbam", "Tulon", "Domas", "Fikod", "Iden", "Mebzuth",
  "Nomal", "Rigoth", "Sodel", "Thob", "Vucar", "Zefon", "Aban", "Catten",
  "Etur", "Geshud", "Ineth", "Kivish", "Logem", "Meng", "Nish", "Oddom",
  "Ral", "Sibrek", "Tekkud", "Unib", "Vabok", "Zulban", "Asmel", "Bim",
  "Cerol", "Dakost", "Erush", "Fath", "Goden", "Ilral", "Kogsak", "Likot",
  "Morul", "Nis", "Onul", "Rakust", "Sarvesh", "Taron", "Ubbul", "Vesh",
];

export function hashStr(str) {
  let h = 2166136261 >>> 0;
  const s = String(str || "");
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return h;
}

/** A number from 0 to 1 that belongs to a tile or a pixel. k: another one for every use. */
export function hashTile(x, y, k) {
  let h = Math.imul(x, 0x27d4eb2d) ^ Math.imul(y, 0x165667b1) ^ Math.imul(k, 0x9e3779b1);
  h = Math.imul(h ^ (h >>> 15), 0x85ebca6b);
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

export function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function modelFamily(model) {
  const s = String(model || "").toLowerCase();
  const known = [
    ["opus", "Opus"], ["sonnet", "Sonnet"], ["haiku", "Haiku"],
    ["neon", "Neon"], ["flash", "Flash"], ["pro", "Pro"], ["gemini", "Gemini"], ["grok", "Grok"],
    ["luna", "Luna"], ["codex", "Codex"], ["gpt", "Codex"],
    ["nemo", "Nemo"], ["qwen", "Qwen"], ["llama", "Llama"],
    ["mistral", "Mistral"], ["deepseek", "Deep"], ["claude", "Claude"],
  ];
  for (const [needle, fam] of known) {
    if (s.includes(needle)) return fam;
  }
  const clean = s.replace(/[^a-z]+/g, " ").trim().split(" ").find(w => w.length >= 3);
  return clean ? clean[0].toUpperCase() + clean.slice(1, 7) : "Stone";
}

const nameCache = new Map();

export function dwarfName(id, model) {
  const key = `${id}|${model || ""}`;
  let cached = nameCache.get(key);
  if (!cached) {
    const first = FIRST_NAMES[hashStr(id) % FIRST_NAMES.length];
    cached = `${first} Mc${modelFamily(model)}`;
    nameCache.set(key, cached);
  }
  return cached;
}

export function skillRank(count) {
  const n = count || 0;
  let idx = 0;
  for (let i = 0; i < SKILL_TIERS.length; i++) {
    if (n >= SKILL_TIERS[i][0]) idx = i;
  }
  return { index: idx, name: SKILL_TIERS[idx][1], count: n };
}

/** Tokens in a few letters: 147K, 1.1M, 1.2B. */
export const fmtTokens = n => n < 999500 ? `${Math.max(1, Math.round(n / 1000))}K`
  : n < 999500000 ? `${(n / 1e6).toFixed(1).replace(".0", "")}M`
  : `${(n / 1e9).toFixed(1).replace(".0", "")}B`;

/** How full an agent's context is, from [tokens in use, tokens at which it is shortened, tokens that the model takes]. Without the last two it is the number alone, and null if its provider does not tell. */
export function contextOf(ctx) {
  if (!ctx || !(ctx[0] > 0)) return null;
  const used = ctx[0], short = fmtTokens(used);
  if (!(ctx[1] > 0)) return { used, share: 0, pct: null, short, long: `${short} tokens`, color: "white" };
  const share = Math.min(1, used / ctx[1]), pct = Math.round(share * 100);
  return {
    used, share, pct, short, long: `${short} of ${fmtTokens(ctx[1])} tokens (${pct}%)`,
    color: pct >= 90 ? "red" : pct >= 70 ? "yellow" : "white",
  };
}

export function fmtElapsed(ms) {
  const s = Math.max(0, Math.floor((ms || 0) / 1000));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m${s % 60 ? String(s % 60).padStart(2, "0") + "s" : ""}`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h${String(m % 60).padStart(2, "0")}m`;
  return `${Math.floor(h / 24)}d${h % 24}h`;
}

export function fmtQuiet(ms) {
  const m = Math.max(1, Math.floor((ms || 0) / 60000));
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  const rm = m % 60;
  return rm ? `${h}h${rm}m` : `${h}h`;
}

export function fmtClock(ts) {
  const d = new Date(ts);
  const pad = n => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

/** The length of one call: most take less than a second. */
export function fmtTook(ms) {
  return ms < 10000 ? `${(ms / 1000).toFixed(1)}s` : fmtElapsed(ms);
}

/** The time of day, with the date when it was not today. */
export function fmtWhen(ts, now) {
  return fmtClock(ts).slice(0, 10) === fmtClock(now).slice(0, 10) ? fmtTimeShort(ts) : fmtClock(ts).slice(5, 16);
}

export function fmtTimeShort(ts) {
  const d = new Date(ts);
  const pad = n => String(n).padStart(2, "0");
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

/** The n limits with the least left, in the order in which they were told. */
export function lowest(limits, n) {
  const least = new Set([...limits].sort((a, b) => a.left - b.left).slice(0, n));
  return limits.filter(l => least.has(l));
}

/** What is left of a limit: whole percent, and the colour that says how bad it is. */
export function leftOf(lim) {
  const pct = Math.max(0, Math.min(100, Math.round(lim.left ?? 0)));
  return { pct, color: pct < 10 ? "red" : pct < 25 ? "yellow" : "green" };
}

/** How many percent of a limit were used ahead of pace. At an even pace as much is left of a limit as of its time. Less than 5% does not count, nor does a limit that does not tell its time. */
export function aheadOf(lim, now) {
  if (!(lim.span > 0) || !(lim.resets > now)) return 0;
  const over = Math.round(Math.min(100, (lim.resets - now) * 100 / lim.span) - Math.max(0, lim.left ?? 0));
  return over < 5 ? 0 : over;
}

/** The provider of a limit is the first word of its name: "Claude · Weekly". */
export const providerOf = lim => String(lim.name || "Limit").split(/[·\s]/)[0];

/** The announcement of a refused call. `name` is the dwarf, if he is known. */
export function refusalText(ev, name = "") {
  const what = ev.w || ev.l, tool = INSTRUMENTS[ev.x], call = what ? `"${what}"` : tool ? `the ${tool.name.toLowerCase()}` : "a call";
  if (ev.by === "user") return `You said no to ${name ? name + ": " : ""}${call}.`;
  return `${BY_LABEL[ev.by] || ev.by || "Somebody"} refuses ${name ? name + " " : ""}${call}${ev.r ? ": " + ev.r.replace(/[.\s]+$/, "") : ""}.`;
}

/** ": what the job is about", or nothing when the label only repeats the name of the tool. */
export function labelOf(job) {
  const plain = text => (text || "").replaceAll("_", " ");
  return job.l && plain(job.l) !== plain(job.w) ? `: ${job.l}` : "";
}
