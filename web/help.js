// The help: what every place on the map looks like and what happens there, what is over the heads, and the keys.
import { INSTRUMENTS, PROVIDER_COLOR } from "./palette.js";
import { ROOMS, ROOM_TEXT, WORKS, WORKSHOPS, buildKeyGroups } from "./explain.js";
import { pictureOf } from "./legend.js";
import { tv } from "./tv.js";

const PROVIDER_LABEL = {
  claude: "Claude",
  codex: "OpenAI (Codex)",
  gemini: "Gemini",
  grok: "Grok",
  local: "Local AI",
  other: "Other",
};

export function renderHelpScreen(root, headFn, helpers, ui) {
  const { el, instIcon, spriteIcon } = helpers;
  const gfx = ui.renderer.gfx;

  root.append(headFn("HOW TO READ THE CASTLE"));
  const body = el("div", "scr-body");
  const cols = el("div", "help-cols");
  const left = el("div", "help-col");
  const right = el("div", "help-col");

  // 1. A dwarf is an agent
  left.append(el("div", "sec-title", "A DWARF IS AN AGENT"));
  left.append(el("div", "row-wrap c-gray", "Every dwarf is one coding agent. Colour shows its AI provider."));
  left.append(el("div", "row-wrap c-gray", tv ? "Select the castle name to switch environments."
    : "Press V or select the castle name to switch environments."));
  const provRow = el("div", "row-wrap help-provs");
  for (const [p, label] of Object.entries(PROVIDER_LABEL)) {
    const col = PROVIDER_COLOR[p];
    const sp = el("span", `chip c-${col}`);
    sp.append(spriteIcon(`dwarf_${p}`, "☻", col, gfx), document.createTextNode(" " + label));
    provRow.append(sp);
  }
  left.append(provRow);
  const appLine = el("div", "help-row");
  appLine.append(
    spriteIcon("app_claude", "☺", PROVIDER_COLOR.claude, gfx),
    el("span", "row-wrap", ""),
  );
  appLine.lastChild.append(el("span", "c-white", "Small dwarves are subagents. "), el("span", "c-gray", "They enter through the gate and work in their master's hall."));
  left.append(appLine);
  /** A picture of a place as on the map, and beside it what happens there. */
  const card = (kind, title, ...texts) => {
    const box = el("div", "help-card"), txt = el("div", "row-wrap");
    txt.append(el("div", "c-white", title), ...texts.map(text => el("div", "c-gray", text)));
    box.append(pictureOf(kind, ui.renderer), txt);
    return box;
  };
  const cards = kinds => {
    const grid = el("div", "help-cards");
    grid.append(...kinds.map(kind => card(kind, ROOM_TEXT[kind].title, ROOM_TEXT[kind].body)));
    return grid;
  };

  // 2. Where it stands is what it does
  left.append(el("div", "sec-title", "WHERE IT STANDS IS WHAT IT DOES"), cards(WORKSHOPS));

  // 3. What is over its head
  left.append(el("div", "sec-title", "WHAT IS OVER ITS HEAD"));
  left.append(card("bubble", "3 = its number in the list", tv ? "The picture is its tool. 147K are the tokens in its context, and the line shows how full it is." : "Press 3 to find it. The picture is its tool. 147K are the tokens in its context, and the line shows how full it is."));
  left.append(card("asks", "Yellow = it needs you", "A padlock needs your permission, a password or a sign-in, and the bars at the door stay down until then. A question mark is a question, or a task that only you can finish."));
  const signs = [[[["guard", "☻"], ["refused_x", "X"]], "red", "Guard and cross", "A call was refused and never ran."],
    [[["sign_scroll", "="]], "white", "Context", "Its size, also in the list and on the wall of a hall. It is left out when the provider does not tell it."]];
  for (const [pictures, col, title, desc] of signs) {
    const row = el("div", "help-row");
    row.append(...pictures.map(([sprite, glyph]) => spriteIcon(sprite, glyph, col, gfx)));
    const txt = el("span", "row-wrap");
    txt.append(el("span", `c-${col}`, `${title}: `), el("span", "c-gray", desc));
    row.append(txt);
    left.append(row);
  }
  const instList = el("div", "help-inst-grid");
  for (const [key, info] of Object.entries(INSTRUMENTS)) {
    const row = el("div", "help-row");
    row.append(instIcon(key, gfx));
    const txt = el("span", "row-wrap");
    txt.append(el("span", `c-${info.color}`, `${info.name}: `), el("span", "c-gray", info.desc));
    row.append(txt);
    instList.append(row);
  }
  left.append(instList);

  // 4. The rooms
  right.append(el("div", "sec-title", "A HALL IS A PROJECT"), card("hall", "Its wall tells its name, who is at work, and the size of all their contexts.", "A floor shines while somebody works there. When a hall goes dark, another project can move in. Its name appears on the wall and the lamps come on."));
  right.append(el("div", "sec-title", "THE OTHER PLACES"), cards(ROOMS));

  // 5. The buildings of the computer
  right.append(el("div", "sec-title", "THE BUILDINGS OF THE COMPUTER"), cards(WORKS));

  // 6. The keys (same 4 named groups)
  right.append(el("div", "sec-title", tv ? "CONTROLS" : "THE KEYS"));
  const groups = buildKeyGroups(ui);
  for (const grp of groups) {
    const line = el("div", "row-wrap help-key-grp");
    line.append(el("span", "c-cyan", `${grp.name}: `));
    grp.items.forEach((it, idx) => {
      if (idx > 0) line.append(document.createTextNode(" · "));
      if (!tv) line.append(el("span", "k", it.k), document.createTextNode(" "));
      line.append(el("span", "c-white", it.label));
    });
    right.append(line);
  }
  right.append(el("div", "row-wrap c-gray", tv
    ? "Remote: Arrows move focus or pan in calm view. OK selects. Back closes or toggles calm view. CH +/- zooms. Play/Pause stops time."
    : "Pan with arrows, W, S, D or Shift+A (hold Shift for faster). Wheel or +/- zooms. Tab cycles agents. 1-9 jumps to an active agent. Click or Enter views one. Esc goes back."));

  // 7. Credits
  right.append(el("div", "sec-title", "CREDITS"));
  right.append(el("div", "row-wrap c-gray", "Graphics tiles from DawnLike 16x16 Universal Rogue-like tileset by DragonDePlatino (CC-BY 4.0) using DawnBringer's 16-colour palette."));
  right.append(el("div", "row-wrap c-gray", ui.sound.music.length ? "The music comes from the files in web/music. All other sounds are made by the game itself." : "All sounds are made by the game itself."));

  cols.append(left, right);
  body.append(cols);
  root.append(body);
}
