// 16 named colours (softened classic VGA; all UI text colours >= 4.5:1 on black)
export const PAL = {
  black:   "#07080a",
  dgray:   "#424852",
  gray:    "#9aa2ac",
  white:   "#ebe6dc",
  dred:    "#9b3a34",
  red:     "#f06056",
  dgreen:  "#347a46",
  green:   "#74d47c",
  dyellow: "#9e7736",
  yellow:  "#f5d55c",
  orange:  "#f29446",
  dblue:   "#2e5585",
  blue:    "#60a2e8",
  dcyan:   "#347c85",
  cyan:    "#6ce0e8",
  magenta: "#e488e0",
};

export const PROVIDER_COLOR = {
  claude:  "orange",
  codex:   "white",
  gemini:  "blue",
  grok:    "magenta",
  local:   "green",
  other:   "gray",
};

export const PROVIDER_NAME = {
  claude: "Claude",
  codex:  "Codex",
  gemini: "Gemini",
  grok:   "Grok",
  local:  "Local",
  other:  "Other",
};

// CP437 glyph indices used on the text-mode map
export const G = {
  SPACE: 32, APPRENTICE: 1, DWARF: 2, DIAMOND: 4, CLUB: 5, SPADE: 6, BULLET: 7, RING: 9,
  NOTE: 13, GEAR: 15, TORCH: 19, PARA: 20, SECT: 21, TREE_PINE: 24, BELL_TRI: 30,
  EXCL: 33, QUOTE: 34, HASH: 35, STAR: 42, PLUS: 43, COMMA: 44, DASH: 45, DOT: 46,
  SLASH: 47, COLON: 58, SEMI: 59, GT: 62, QUEST: 63, T_UP: 84, X_UP: 88, BSLASH: 92,
  TICK: 96, BELL: 127, CARAVAN: 157, F_HOOK: 159, SHADE1: 176, SHADE2: 177, SHADE3: 178,
  V1: 179, R1: 180, V2: 186, TR2: 187, BR2: 188, TR1: 191, BL1: 192, B1: 193, T1: 194,
  L1: 195, H1: 196, X1: 197, BL2: 200, TL2: 201, B2: 202, T2: 203, L2: 204, H2: 205,
  X2: 206, TABLE: 209, ANVIL: 210, BR1: 217, TL1: 218, BLOCK: 219, LOWER: 220,
  CHAIR: 227, BARREL: 233, GLOBE: 234, PHI: 237, DOOR: 239, SHELF: 240, WATER: 247,
  DEG: 248, MIDDOT: 249, FDOT: 250, CRATE: 254, FEMALE: 12,
};

// All 14 instruments: one icon, one colour, one CP437 glyph everywhere
export const INSTRUMENTS = {
  console: { name: "Console", color: "green",   bg: "dgreen", sprite: "inst_console", glyph: G.GT,      char: ">", desc: "Runs shell commands at a console." },
  hammer:  { name: "Hammer",  color: "orange",  bg: "dred",   sprite: "inst_hammer",  glyph: G.T_UP,    char: "T", desc: "Edits, writes, or patches files at the forge." },
  book:    { name: "Book",    color: "yellow",  bg: "dyellow",sprite: "inst_book",    glyph: G.SHELF,   char: "≡", desc: "Reads files from the library shelves." },
  lens:    { name: "Lens",    color: "cyan",    bg: "dcyan",  sprite: "inst_lens",    glyph: G.PHI,     char: "φ", desc: "Searches files and tools with grep, glob, or find." },
  orb:     { name: "Orb",     color: "blue",    bg: "dblue",  sprite: "inst_orb",     glyph: G.GLOBE,   char: "Ω", desc: "Searches the web at the library globe." },
  portal:  { name: "Portal",  color: "cyan",    bg: "dblue",  sprite: "inst_portal",  glyph: G.DOOR,    char: "∩", desc: "Opens web pages, browsers, previews, or remote devices." },
  memory:  { name: "Memory",  color: "magenta", bg: "dblue",  sprite: "inst_memory",  glyph: G.DIAMOND, char: "♦", desc: "Reads or stores memories across sessions." },
  letter:  { name: "Letter",  color: "white",   bg: "dgray",  sprite: "inst_letter",  glyph: G.CRATE,   char: "■", desc: "Sends messages to other agents or people." },
  horn:    { name: "Horn",    color: "yellow",  bg: "dyellow",sprite: "inst_horn",    glyph: G.NOTE,    char: "♪", desc: "Starts, coordinates, or stops other agents." },
  clock:   { name: "Clock",   color: "orange",  bg: "dyellow",sprite: "inst_clock",   glyph: G.SECT,    char: "§", desc: "Waits on timers, schedules, or background monitors." },
  list:    { name: "List",    color: "white",   bg: "dcyan",  sprite: "inst_list",    glyph: G.PARA,    char: "¶", desc: "Tracks plans, steps, to-do lists, or skills." },
  key:     { name: "Key",     color: "yellow",  bg: "dred",   sprite: "inst_key",     glyph: G.FEMALE,  char: "♀", desc: "Handles secrets, credentials, or sign-in prompts." },
  levers:  { name: "Levers",  color: "green",   bg: "dgray",  sprite: "inst_levers",  glyph: G.GEAR,    char: "☼", desc: "Uses any other tool at the machine." },
  quill:   { name: "Quill",   color: "gray",    bg: "dgray",  sprite: "inst_quill",   glyph: G.F_HOOK,  char: "ƒ", desc: "Thinks, writes, saves a checkpoint, or shortens its context." },
};

export function inferInstrument(kind) {
  const map = {
    command: "console", edit: "hammer", read: "book", search: "orb",
    tool: "levers", recruit: "horn", ask: "key",
    think: "quill", say: "quill", store: "quill", sleep: "quill", order: "quill", error: "quill", wait: "clock",
  };
  return map[kind] || "quill";
}

export const BY_LABEL = {
  hook:      "A hook",
  check:     "The agent's own check",
  t3:        "T3",
  rule:      "A permission rule",
  user:      "You",
  agent:     "The agent",
};

export const MODE_LABEL = {
  full:  "Full access (T3 asks nothing)",
  edits: "Edits free (asks before commands)",
  auto:  "Automatic (agent chooses when to ask)",
  ask:   "Ask always (asks before commands and edits)",
};

export const JOB_ROOM = {
  command: "mine", edit: "forge", read: "library", search: "library",
  think: "desk", tool: "levers", recruit: "bell", sleep: "bed",
  store: "stockpile", ask: "door", wait: "desk",
};

export const JOB_VERB = {
  command: "Mining", edit: "Forging", read: "Reading", search: "Searching",
  think: "Thinking", tool: "Tinkering", say: "Speaking", order: "Receiving order",
  recruit: "Ringing bell", sleep: "Sleeping", store: "Hauling",
  ask: "Awaiting word", error: "Recovering", wait: "Waiting for",
};

export const SKILL_NAME = {
  command: "Miner", edit: "Metalsmith", read: "Scholar", search: "Astronomer",
  think: "Scribe", tool: "Mechanic", say: "Speaker", recruit: "Recruiter",
  sleep: "Meditator", store: "Hauler",
};

export const SKILL_TIERS = [
  [0, "Dabbling"], [3, "Novice"], [8, "Adequate"], [18, "Competent"],
  [35, "Skilled"], [65, "Proficient"], [110, "Talented"], [180, "Adept"],
  [290, "Expert"], [460, "Professional"], [720, "Accomplished"], [1100, "Great"],
  [1650, "Master"], [2450, "High Master"], [3550, "Grand Master"], [5000, "Legendary"],
];
