// What stands in the rooms: the picture of every piece, the floor it takes, its letters in the text look, and the plan of a project's hall.

const LOW = "\0☺☻♥♦♣♠•◘○◙♂♀♪♫☼►◄↕‼¶§▬↨↑↓→←∟↔▲▼";
const HIGH = "⌂ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜ¢£¥₧ƒáíóúñÑªº¿⌐¬½¼¡«»░▒▓│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╧╨╤╥╙╘╒╓╫╪┘┌█▄▌▐▀αßΓπΣσµτΦΘΩδ∞φε∩≡±≥≤⌠⌡÷≈°∙·√ⁿ²■";
const INK = {
  w: "white", a: "gray", d: "dgray", y: "yellow", Y: "dyellow", o: "orange", r: "red", R: "dred",
  g: "green", G: "dgreen", b: "blue", B: "dblue", c: "cyan", C: "dcyan", m: "magenta",
};

/** The number of a character in code page 437. */
export function glyphOf(ch) {
  const code = ch.charCodeAt(0);
  if (code >= 32 && code < 127) return code;
  const low = LOW.indexOf(ch), high = HIGH.indexOf(ch);
  return low > 0 ? low : high >= 0 ? 127 + high : 32;
}

/**
 * w, h: the tiles it takes. dx, dy: where its picture starts, in pixels of a 16-pixel tile, counted from its first tile.
 * how: s = nobody can stand there, l = it moves, o = it hides the feet of who stands behind it, f = it lies on the floor, t = it turns round on the right side.
 * rest: somebody lies in it, so many pixels below the top of its first tile.
 * rows, inks: its letters in the text look and their colours. A space leaves the floor.
 */
const piece = (w, h, dy, how, rows = [], inks = [], { dx = 0, rest = null, spr = null } = {}) => ({
  w, h, dx, dy, rows, inks, rest, spr,
  solid: how.includes("s"), live: how.includes("l"), over: how.includes("o"), flat: how.includes("f"), turns: how.includes("t"),
});

/** The floor of a workshop. In the text look it is a field of its colour. */
const field = (w, h, ink) => piece(w, h, 0, "ft", Array(h).fill("░".repeat(w)), Array(h).fill(ink.repeat(w)));

export const PIECES = {
  // workshops
  floor_of_tools: field(3, 4, "G"), floor_of_forge: field(3, 4, "R"), floor_of_library: field(3, 4, "Y"), floor_of_desk: field(3, 4, "d"),
  floor_of_store: field(3, 3, "a"), floor_of_night: field(3, 3, "B"), floor_of_bell: field(3, 3, "o"),
  machine:      piece(3, 2, -2, "sl", ["☼─☼", "/│\\"], ["yag", "gag"]),
  forge:        piece(3, 2, -2, "slt", ["▒█▒", "T▲≈"], ["RaR", "aob"]),
  anvil_big:    piece(1, 1, 3, "s", ["╥"], ["w"]),
  bookcase:     piece(2, 2, -2, "s", ["≡≡", "≡≡"], ["Yc", "cY"]),
  globe_stand:  piece(1, 2, -2, "s", ["°", "Ω"], ["a", "c"]),
  seats:        piece(3, 1, 0, "s", ["▒▒▒"], ["YwY"]),
  desk_long:    piece(3, 1, -6, "so", ["╒ƒ╕"], ["YwY"]),
  store_rack:   piece(3, 2, -2, "s", ["···", "···"], ["YYY", "YYY"]),
  bed_blue:     piece(1, 2, 0, "", ["▄", "▓"], ["w", "b"], { rest: 5 }),
  bed_green:    piece(1, 2, 0, "", ["▄", "▓"], ["w", "G"], { rest: 5 }),
  nightstand:   piece(1, 2, 0, "s", ["°", "■"], ["y", "Y"]),
  belfry:       piece(3, 2, -2, "st", ["╔╦╗", "║⌂║"], ["YYY", "YyY"]),
  garden1:      piece(3, 3, 0, "s", ["♣♣♣", "♣│♣", "\"♥\""], ["GgG", "gYg", "GrG"]),
  garden2:      piece(3, 3, 0, "sl", ["\"♣\"", "≈≈≈", "\"\"♣"], ["GgG", "bcb", "GGg"]),
  garden3:      piece(3, 3, 0, "sl", ["♣≈♣", "≈╫≈", "♣≈♣"], ["gbg", "cwc", "gbg"]),
  // light and ornament
  lamp:         piece(1, 2, 0, "sl", ["‼", "┴"], ["y", "Y"]),
  lamp_back:    piece(1, 1, -16, "slo", ["┴"], ["Y"], { spr: "lamp" }),   // at the end of an aisle: one can walk past behind it
  fireplace:    piece(4, 2, -2, "sl", ["▒▒▒▒", "▒▲▲▒"], ["aaaa", "aroa"]),
  statue:       piece(1, 2, -2, "s", ["î", "╨"], ["a", "a"]),
  statue_wide:  piece(2, 2, -2, "s", ["▐▌", "▐▌"], ["aa", "dd"], { dx: 8 }),
  armour:       piece(1, 2, 0, "s", ["♠", "╨"], ["a", "a"]),
  plant_red:    piece(1, 2, 0, "s", ["♣", "╥"], ["r", "Y"]),
  plant_yellow: piece(1, 2, 0, "s", ["♣", "╥"], ["y", "Y"]),
  banner_red:   piece(1, 1, -13, "s", ["▼"], ["r"]),
  banner_blue:  piece(1, 1, -13, "s", ["▼"], ["b"]),
  // Great Hall
  keg_rack:     piece(5, 2, -4, "s"),
  larder:       piece(5, 2, -4, "s", ["≡Θ≡Θ≡", "■≡■≡■"], ["YoYoY", "YYYYY"]),
  table_feast:  piece(7, 1, -6, "so", ["╒╤═╤═╤╕"], ["YYwYwYY"]),
  chair_high:   piece(1, 1, 0, "", ["π"], ["Y"]),
  stool:        piece(1, 1, 0, "", ["π"], ["d"]),
  armchair:     piece(1, 1, -2, "t", ["π"], ["r"]),
  rug_green:    piece(4, 2, 0, "f", ["░░░░", "░░░░"], ["GGGG", "GGGG"]),
  rug_blue:     piece(14, 3, 7, "f", ["", "░░░░░░░░░░░░░░", ""], ["", "BBBBBBBBBBBBBB", ""]),
  // dormitory and infirmary
  bunk0:        piece(1, 1, -2, "", ["▄"], ["b"], { rest: 0 }),
  bunk1:        piece(1, 1, -2, "", ["▄"], ["G"], { rest: 0 }),
  bunk2:        piece(1, 1, -2, "", ["▄"], ["R"], { rest: 0 }),
  cot:          piece(1, 2, 0, "", ["▄", "▓"], ["w", "R"], { rest: 2 }),
  cross_rug:    piece(3, 3, 0, "f", [" │ ", "─┼─", " │ "], ["GgG", "ggg", "GgG"], { dx: 8 }),
  medicine:     piece(2, 2, -2, "s", ["≡≡", "■■"], ["wr", "aa"]),
  healer:       piece(4, 2, 3, "s", ["╒♥═╕", "    "], ["YrYY", "    "], { dx: 8 }),
  // the builders' room
  workbench:    piece(3, 2, -2, "s", ["∩¬∩", "╒■╕"], ["yao", "YbY"]),
  timber_stack: piece(3, 2, -2, "s", ["≡≡▒", "≡≡▒"], ["YYa", "YYa"]),
  crew_table:   piece(3, 1, -6, "so", ["╒═╕"], ["YyY"]),
  // mine
  stairs:       piece(3, 6, 0, "f", Array(6).fill("│≡│"), Array(6).fill("aaa")),
  ladder:       piece(1, 1, 0, "f", ["╫"], ["Y"]),
  cart:         piece(1, 1, 0, "s", ["û"], ["a"]),
  rail:         piece(1, 1, 0, "f", ["="], ["d"]),
  mine_lantern: piece(1, 1, 0, "sl", ["¡"], ["y"]),
  mine_heap:    piece(1, 1, 0, "s", ["%"], ["a"]),
};

/** Puts a piece into the world. On the right side of the castle, pieces with a direction turn round. */
export function furnish(world, name, x, y, { flip = false, hall = null, spr = null, list = world.decor } = {}) {
  const p = PIECES[name];
  if (p.rest !== null) world.beds.set(world.idx(x, y), p.rest);
  list.push({ spr: spr || p.spr || name, x: x + p.dx / 16, y: y + p.dy / 16, row: y + p.h - 1, flip: flip && p.turns, live: p.live, over: p.over, flat: p.flat, hall });
  for (let j = 0; j < p.h; j++) {
    for (let i = 0; i < p.w; i++) {
      const at = flip && p.turns ? p.w - 1 - i : i, ch = (p.rows[j] || "")[at] || " ";
      if (ch === " " && !p.solid) continue;
      world.setTile(x + i, y + j, glyphOf(ch), INK[(p.inks[j] || "")[at]] || "dgray", { walk: !p.solid, alpha: p.flat ? 0.6 : 1 });
    }
  }
}

/** Something that only the pictures show: a strip of carpet, a runner, a timber frame. */
export const lay = (world, spr, x, y, opts = {}) => world.decor.push({ spr, x, y, row: y, flat: true, hall: null, ...opts });

// ---- the hall of a project ----
// Column 0 is the farthest from the corridor, column 16 is beside the door to it, or to the hall between them. Row 0 is the top wall, row 10 the bottom wall. The mine lies below: mine.js.

/** lane: the row of the runner from the door on. stairs: the way down to the mine, three columns wide; its last two rows lie in the rock. */
export const HALL = { w: 19, h: 11, lane: 5, stairs: { col: 7, row: 7, h: 6 } };

/** Gives the place of a column on the map, for something w tiles wide. The halls on the right are the mirror image of those on the left. */
export const columnOf = (side, bounds) => (c, w = 1) => side === "left" ? bounds.x + 1 + c : bounds.x + HALL.w - 1 - c - w;

/** The floor of each workshop: the colour of its edge while somebody works there, then which one, its first column and row. */
export const HALL_FLOORS = [
  ["levers", "green", "tools", 1, 1], ["forge", "orange", "forge", 5, 1], ["library", "yellow", "library", 9, 1], ["desk", "white", "desk", 13, 1],
  ["stockpile", "orange", "store", 0, 7], ["bed", "cyan", "night", 10, 7], ["bell", "yellow", "bell", 14, 7],
];

export const HALL_PLAN = [
  ["armour", 0, 1], ["machine", 1, 1], ["lamp", 4, 1], ["forge", 5, 1], ["anvil_big", 6, 3], ["lamp", 8, 1], ["bookcase", 9, 1], ["globe_stand", 11, 1], ["lamp", 12, 1],
  ["seats", 13, 1], ["desk_long", 13, 3],
  ["store_rack", 0, 7], ["garden", 4, 7], ["bed_blue", 10, 7], ["nightstand", 11, 7], ["bed_green", 12, 7], ["belfry", 14, 7],
];

/** The part of the hall that belongs to each workshop: first and last column, first and last row. */
export const HALL_ZONES = {
  levers: [0, 4, 1, 4], forge: [5, 8, 1, 4], library: [9, 12, 1, 4], desk: [13, 16, 1, 4],
  stockpile: [0, 3, 7, 9], garden: [4, 6, 7, 9], bed: [10, 12, 7, 9], bell: [13, 16, 7, 9],
};

/** Where a dwarf stands for his work, the best place first: column, row, and which way he looks (-1 away from the door, 1 to the door). */
export const HALL_PLACES = {
  forge: [[7, 3, -1], [5, 3, 1], [6, 4], [5, 4], [7, 4], [8, 3, -1], [8, 4]],
  library: [[9, 3], [10, 3], [11, 3], [9, 4], [10, 4], [11, 4]],
  search: [[11, 3], [10, 3], [9, 3], [11, 4], [10, 4], [9, 4]],
  desk: [[14, 2], [13, 2], [15, 2], [16, 2], [16, 3], [16, 4], [13, 4], [14, 4], [15, 4]],
  levers: [[2, 3], [1, 3], [3, 3], [4, 3], [1, 4], [2, 4], [3, 4], [4, 4]],
  bell: [[15, 9], [14, 9], [16, 9], [13, 9], [13, 8]],
  bed: [[10, 7], [12, 7], [11, 9], [10, 9], [12, 9]],
  stockpile: [[1, 9], [0, 9], [2, 9], [3, 9]],
  door: [[16, 5], [13, 6], [10, 6], [3, 6], [0, 6]],
};
