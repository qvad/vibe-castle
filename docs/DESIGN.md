# Vibe Castle: design

Vibe Castle shows coding agents at work in the style of Dwarf Fortress. The player can watch, follow a dwarf, inspect a call or replay a day. Give permissions and answer questions in T3 Code. Where the feed gives a link, the game opens the thread there.

The game starts in **graphics**. Press `g` to switch between pictures and **text**, the CP437 look. The page remembers the choice.

## What stands for what

| Real thing | In the castle |
|---|---|
| Project | A hall with its name on the top wall and its own mine below. |
| Agent thread | A dwarf `☻`. Agents arriving during play enter through the gate. A subagent `☺` is smaller in graphics. The dwarf and its work bubble share the provider colour. OpenAI (Codex) is white, Gemini blue, Claude orange, Grok magenta, local AI green and others grey. |
| `command` | A console lights up in the mine. Chips fly as the dwarf works. A success turns the screen green for up to 2.2 s. A failure turns it red for up to 3.5 s and brings down rocks. A free console can be taken again at once. |
| `edit` | The dwarf works at the forge. Sparks fly. |
| `read`, `search` | The library shelves for files, the globe for the web. |
| `think` | A writing desk. A dwarf between calls also goes here. |
| `tool` | The machine with gears and levers. |
| `say` | The dwarf stays in place. |
| `recruit` | The dwarf rings the bell to start a subagent. |
| `sleep` | The dwarf goes to bed while the agent shortens its context. |
| `store` | A checkpoint. The dwarf goes to the stockpile. A successful save adds a block, up to nine. |
| `wait` | An hourglass at the desk. The turn is over and the agent waits for work it left running. |
| `waiting` | The agent needs the player. A question shows a yellow `?`. Other requests show a padlock (`!` in text). For these the guard and bars appear when the dwarf stops at the door. |
| `block` | In graphics a guard raises a shield. A red X strikes out the instrument for 6 s in live play. The log gives the reason. |
| `done`, `queued` | Rest by a fire or a table in the Great Hall. After more than 2 h in that state, sleep in the dormitory. |
| `failed`, `stopped` | A failed dwarf lies in the hospital. A white X on a red square marks the bed in graphics, a red `X` in text. A stopped dwarf waits by the hall door or rests in the Great Hall if another project takes its place. It looks dim in graphics. |
| AI limits | Up to four barrel racks in the Great Hall. Each provider contributes the limit with the least left. The four lowest get racks. Ten barrels stand for 100%, rounded to the nearest barrel. From 16 px per tile the name and percentage go below. Below 25% the barrels are yellow, below 10% red. Open red barrels were used ahead of pace: at an even pace they would still be full. Less than 5% does not count, and a limit needs a known length and reset time. |
| Computer | The mill shows processor load, the cistern RAM and the smelters the graphics cards. Click a building for Health. |
| Scheduled task | The next task is a caravan on the western road. It moves towards the depot during the last two minutes before it is due. |

## Instruments

The job kind decides where the dwarf goes. The instrument (`x` in [the feed](../API.md)) gives the picture. The short tool name (`w`) says what the agent uses, such as `git status`.

A working or waiting agent takes the lowest free number from 1 upwards. It keeps that number until it leaves those states. Switching between live play and replay clears the list. The same number identifies the agent in the menu, in its bubble and at its consoles.

An ordinary work bubble appears when the dwarf stops. It shows the number and instrument. White dots stand for thinking. With no open job, the dots turn yellow after 10 minutes without activity. Requests and refusals have a 32 px icon even while the dwarf walks. Ordinary icons are 16 px at small sizes and 32 px from a tile size of 32 px.

When the provider reports context, a bar shows how full it is. `ctx` gives `[used, limit, room]` in tokens. The bar compares tokens in use with the point where the agent shortens its context. That point can be below the model's capacity (`room`). The rounded percentage turns the bar from green to yellow at 70% and red at 90%. If T3 Code does not know the capacity, there is a number without a bar. Without a count there is neither.

From 16 px per tile the bubble can show the number of tokens in use. From 32 px it can also name the tool. In a crowd the words go first, then the count. The bar stays.

At 16 px per tile or more, the scroll on a hall's wall gives the sum of known counts for agents at work or waiting, including work still being acted out. Its colour follows the fullest context. The wall also gives the number who need the player, or else the number at work, when the words fit.

The 14 instrument symbols in text are `console` `>` · `hammer` `T` · `book` `≡` · `lens` `φ` · `orb` `Ω` · `portal` `∩` · `memory` `♦` · `letter` `■` · `horn` `♪` · `clock` `§` · `list` `¶` · `key` `♀` · `levers` `☼` · `quill` `ƒ`.

## World

One level, seen from above, 84 tiles wide. A river crosses the surface. The road leads through the gate to the Great Hall. The dormitory is on its left, the builders' room and behind it the hospital on its right. Including walls, the Great Hall is 42 × 11 tiles, the dormitory 20 × 11, the builders' room 9 × 11 and the hospital 12 × 11. The dormitory has 64 bunks and the hospital 12 beds. The four builders wait in their room at the bench, the fire and the table until a hall changes, run there, rebuild it and come back. A green cross marks the hospital rug. When occupied, the dormitory and hospital show head counts on the wall. The hospital sign is a green cross, in text a green `+`.

Project halls start on the south wall of the Great Hall. They stand four to a row, two on either side of a four-tile corridor. The outer ones lie below the dormitory and the right wing, share a wall with the inner ones and are reached through them. Each measures 19 × 11 tiles including walls. Rows start 16 tiles apart, and three more for each further gallery of the deepest mine in the row.

The castle opens another row when a project needs a hall and all the halls are busy or were so in the last 15 minutes. The two at the corridor come first, then the outer ones. A hall stays lit while agents work, wait for the player or run commands in the background. A project keeps its hall for 15 minutes after its work there has ended, so that a short break does not take the room away. After that, the hall that has been dark for longest is given away first. When fewer rows suffice, projects in the last row can move into dark halls nearer the gate. The name on the wall, the stockpile and the mine belong to the project. When the name on a hall changes, a smith's hammer strikes the sign three times and forges the new name. With reduced motion turned on, the name changes at once.

The two sides are mirror images, and each hall arranges its workshops from its lead thread and branch name using a feng-shui layout solver (`web/fengshui.js`). The solver picks one of five elemental wall themes, keeps the desk deep with a side aisle, separates fire from paper, keeps beds and ponds out from under the forge, and leaves the runner and stairwell clear. Growing context expands the library from one to three bookcases (2, 4 or 6 tiles of rug); pull request or edit size scales the forge from cold coals to embers, a lit forge or a 4-tile hearth and adds crates to the store rack. When a hall opens, changes project or switches workspace, four mason builders scaffold and hammer the new layout into place alongside a molten sweep that wipes from the previous room pixels into the new layout while occupants step into the runner to watch (a two-builder crew handles library or forge upgrades; with reduced motion turned on, the layout changes at once). Dwarves at work sit behind desks with moving quills, swing hammers with anvil sparks, read in brass-armed chairs with turning pages, carry crates overhead to the stockpile on checkpoints, or gaze at the web globe; high-context or high-output veterans wear a gold cap trim, and resting dwarves in the Great Hall warm hands by the fires, clink tankards at the tables and stroll between seats. Doorway beacons reflect linked pull request CI, review and merge states; the desk aisle lantern reflects prompt-cache warmth; desk-ledge crystals track active plan steps; guild sashes, hover lineage threads, summon beams and handoff lanterns show subagent families and provider transfers; sharp context drops trigger a library scroll-binding ritual that sends a bound tome to the stockpile. Active mines roll a courier ore cart along the rails, light green or red status lanterns at the stairhead and pulse deep bedrock crystals with computer load. The surface shifts with local or replay time from dawn mist to sunset and starry night with sconce halos, fireflies, smelter chimney smoke, waterwheel spray, a gate raven and rain during failures. Great Hall keg racks drip when a provider limit burns down quickly, a portal arch at the Great Hall entrance displays one crystal per linked environment, and arriving caravans unload a crate and march new arrivals across the bridge. Furniture and floors identify the workshops without words. A workshop's floor gets a bright edge when someone works there or the pointer is over it. Hold the pointer over a room for 220 ms to read its card. Click or tap to keep the card open, then press `Esc` or tap the same place to close it.

**Mines.** The stairs lead to a gallery with lanterns, rails and a cart. Lifetime work sets the garden and the starting length of the mine. A mine starts with six consoles below 8,000 items, nine at 8,000 to 79,999 and twelve at 80,000 or more. Each console takes 2 × 2 tiles. Each running command of a working agent gets its own console while space lasts. When the agent waits for the player, only commands marked as background keep their consoles. The mine extends when a command cannot find a free place. Ladders lead down to five further galleries of six consoles, which are dug in halves. If a mine needs more depth than its row of halls has, the rows below move down and everybody in them moves along. The limit is **36 consoles per project**.

Click the screen or desk of a busy console to view its agent. At 16 px per tile or more, the agent's number stands below the console when the agent has a number and is elsewhere. A background command can keep its console after the agent finishes and gives up its number. Point at the console for the command and its time or result.

**The works** stand to the right of the gate when the feed includes machine data. The mill wheel sits in the river. Its speed follows processor load, one turn in 3 s at full load. Water in the cistern rises with RAM use. Each furnace glows with the load of a graphics card. Magma alongside or below it shows the share of memory in use. The hall fits 19 cards. With more it shows 17 and a count of the rest. A sleeping card shows `z` and an unknown load shows `?`. The board shows individual loads for up to three cards, then their average. The lower board gives combined VRAM use when known.

**First view.** The page chooses the largest starting tile that fits the map width, with a minimum of 16 px. The choices are 16, 24, 32, 40 and 48 px. The camera shows as many rows of halls and mines as fit. If it misses everyone busy, the camera tries each busy dwarf in turn as the centre and takes the view that shows the most of them.

**Walking and short jobs.** Dwarves take paths over walkable tiles and prefer free places. Walking speed is at least nine tiles a second. A longer path raises the speed to its length divided by 1.35 s.

The dwarf acts out short jobs for up to 1.4 s at the workshop, less any time already spent there. With more jobs waiting the timer runs 1.6 times as fast. At most four acts fit, including the one under way. Reads, searches, tools and checkpoints give way first, then the bell and bed, then commands and edits. `ToolSearch` gets no extra time. An acted refusal takes precedence and lasts 2.6 s. A dwarf held for permission can show it at the door.

## Screen

The status line shows the castle's name, clock, counts of agents, refusals and the state of the feed. The map stands on the left, the menu on the right and announcements below. Under 900 px wide the menu moves below the map. Drag to pan, pinch to zoom and tap a dwarf to view it.

The wide live status line gives CPU and RAM use, up to four separate GPU loads or their average, and combined VRAM use. When space runs short the date goes first, then separate loads give way to the average. Combined VRAM counts cards with their own memory where readings are available. Otherwise it counts shared RAM once. RAM turns yellow at 90% and red at 97%. VRAM turns yellow at 98%. Click the figures for Health.

**Now** lists waiting agents first, then working agents, each group in number order. The first line gives number, dwarf, name, project and time. The second gives the action or request and context size. The third gives the thread title in grey. When space runs short the titles go first. A button leads to the full list if rows have to go too. **Finished lately** uses spare room for up to eight done, failed or stopped agents.

The overview map shows the castle at two pixels per tile before scaling. A white frame marks the view. Working dwarves have their provider colours, waiting dwarves flash yellow and orange, and failed dwarves are red. Click or drag to move it. The menu shows the next caravan and the limits. For more than eight limits it picks the seven with least left. The narrow layout takes up to three.

| Key | Action |
|---|---|
| Arrows, `w`, `s`, `d`, Shift+`A` | Pan three tiles, eight with Shift. Lower-case `a` opens announcements. |
| `+`, `-`, wheel | Zoom by steps, from 8 to 48 px for a tile in steps of 8. A notch of a mouse wheel is one step. The small moves of a trackpad are added up. |
| `h` | Fit the castle down to 8 px per tile. Press again to return. |
| `1`–`9`, `Tab` | Select by number or move to the next dwarf, waiting agents first. Replay uses `1`–`3` for speed. |
| `Enter`, `f`, `o` | View the selection, follow it or open its T3 link from the unit or single console view. |
| `u`, `c`, `t`, `b`, `e`, `v` | Units, Consoles, Tools, Permissions, Health, Environments. |
| `a`, `l`, `?` | Announcements, Legends, Help. |
| `z`, `m`, `g`, `Space`, `Esc` | Calm view, sound, graphics or text, pause or resume, back. |

- **Units** lists agents with status, instrument, context and permission mode where known. Use Up, Down and Enter. A dwarf's first name comes from its id and the surname from its model family.
- **View dwarf** gives the model and effort, title, hall, status, job, permission details and an eight-block context bar. Live details include what was asked and said, the last two calls and up to eight recent jobs. Up to eight skills show ranks by job count, from Dabbling through Expert at 290 to Legendary at 5,000.
- **Consoles** takes the 12 most recently active working or waiting agents. Within that set waiting agents come first, then the latest status changes first. If all are idle it shows up to six recent finishes. Each terminal shows up to six calls. Arrows select one. Click or press Enter for up to twelve calls, with input, output, coloured changes and reasons for refusals. Scrolling up stops the view following the end. From a dwarf's panel `c` opens that console directly. Live consoles refresh every 2 s while running.
- **Tools** shows up to 60 tools from the last 24 h with uses, failures, refusals and holders. Tools in use come first.
- **Permissions** gives outstanding requests, choices and links, up to twelve recent refusals and the agents grouped by permission mode.
- **Health** gives CPU, RAM, swap, graphics cards and AI limits. Bars have 20 blocks. A GB here is 1024³ bytes. The page gives temperatures, power and reset times where known.
- **Help** is a picture legend. `web/legend.js` builds a small castle off screen with invented agents and machine readings. The same painters draw its rooms, bubbles and buildings in the chosen look. Help also gives the controls and credits.
- **Legends** lists days and run counts. Select a day to replay it. Click the time bar to seek. Speeds are 60×, 300× (the default) and 1200×. A gap over 10 minutes advances to 2 s before the next event. Resting agents drop out after an hour of inactivity. The replay has its own announcements and job counts. The live screens for consoles, tools, permissions and health give a notice instead. Leave the replay with `Esc`.
- **Pause** holds the simulation. During pause or replay the game queues up to 300 live events, keeping the latest. It applies them when live play resumes.

**Announcements** run from oldest to latest. Each log keeps up to 180 lines. The first live line begins `Strike the earth!`. The opening also reports failed agents, outstanding requests and the next scheduled task when present. Arrivals, requests, answers, failures, refusals, starts and finishes name the agents. The log also reports compaction, recruitment, background waits, low limits and skill gains from Expert up. In a hall called Workshop the log might read as follows.

- `Strike the earth! 12 agents inhabit the castle (3 at work).`
- `Subagent Zon McSonnet has arrived in Workshop to help Kogan McOpus.`
- `Kogan McOpus rings the bell in Workshop to start a subagent.`
- `Kogan McOpus shortens its context at the bed in Workshop.`
- `Kogan McOpus may go on in Workshop: you allowed it.`
- `Kogan McOpus cancels a command in Workshop: it failed (Run unit tests).`
- `A hook refuses Kogan McOpus "git push": pushing to main needs review.`
- `Kogan McOpus has finished "Run the tests" in Workshop.`

## Calm view and sound

**Calm view** (`z`) fills the window with the map. A hint stays for 5 s. The bottom line then shows who needs the player or the latest announcement, which fades after 10 s. It also says when play is paused or a replay is over.

The camera holds still when the active halls fit on screen together. The bottom line can switch between requests without moving the map. When the halls do not fit, the camera visits waiting dwarves and busy halls for 14 s at a time, favouring those it has shown least recently. With nobody busy it can visit the Great Hall, the works if readings are available, and the gate for 20 s each. New work or a request interrupts a rest. Reduced motion cuts out the glide.

Sound, look, pause and zoom keys work in calm view. Press `z` or `Esc` to restore the previous view. A drag leaves calm view where the camera stands.

**TV** (`/?tv`) enlarges the page as far as its window allows. The layout keeps at least 960 by 440 pixels, so a window of 1920 by 1080 shows everything twice as large. The view starts in calm view when the first projects arrive and returns there after 3 minutes without input. Arrows pan in calm view and hold the tour for 60 s. Channel up and down zoom. Play or Pause toggles pause. OK opens the menu at the same place. In the menu, arrows move the highlight and OK chooses. Back steps out of a panel, returns to calm view from the main menu or asks the window to close from calm view.

On a TV with the webOS `PalmServiceBridge` the page asks the screen saver to wait while the game is visible, connected and unpaused. It lets the screen saver run otherwise.

**Sound** (`m`) switches between sounds and silence. With MP3 files in `web/music/` it cycles through music with sounds, sounds only and silence. Sound defaults to off on every device. A saved choice takes precedence. `/?tv&quiet` keeps sound off. A gesture can start sound when the browser blocks it. A hidden page falls silent.

The page makes the sound effects in `web/sound.js`. Work out of view sounds farther away. A request for the player carries even at a distance. Repeated sounds are spaced out. A command or edit gives at most ten strokes. Replay sounds are softer. Pieces of music play in turn, in the order of their file names, with 75 s between them.

## Look

The panels use `web/fort.ttf` on a dark background. The ordinary page uses 16 px type, or 32 px from a window width of 1800 px. The text map uses CP437 tiles from `web/tiles.js` and the 16 colours of `web/palette.js`.

Graphics use a 16 px grid. `tools/make_sprites.py` packs 482 named sprites into `web/gfx/sprites.png`. `web/sprites.js` gives their positions, frame counts and sizes. Joined walls surround the rooms. Ore and gems lie in the rough rock around the mines. Lamps, fires and consoles light the rooms. Dwarves face the way they walk. The console has four states, dark, running, green and red.

**Hidden guest.** The castle includes DawnLike's Platino. The game gives no hint of its hiding place.

## Technical rules

- The page uses JavaScript modules without a build step. Feed text goes into text nodes. Still parts of the map are cached off screen.
- The main loop targets 30 ms between draws on desktop, or 15 ms while the camera or something in view moves. TV mode targets 15 frames per second during motion and one frame every 240 ms in quiet scenes. Pressing a remote key requests a frame immediately. Hidden tabs are skipped. Reduced motion holds the walking frames and mill wheel still.
- On a lost connection the status line reports the loss, and so does the line of the calm view. When the server answers but cannot read T3 Code's data, they say that instead. Machine readings drop out. The feed client asks for a full state on recovery.
- `window.fort.debug()` returns the following object. A question mark in a value below means the value can be null.

```
{
  mode: "live"|"replay", paused, time, frameMs, selected: id?,
  camera: {x, y, tile}, halls: [project id], blocked, log: [text],
  gfx, sound: "off"|"all"|"work", health, calm, screen: name?,
  stop: {kind: "wait"|"hall"|"rest", x, y}?,
  numbers: {unit id: number},
  units: [{id, name, num: number?, status, kind: job kind?, shown: job kind?,
           project, cmds: [j], x, y, inst: instrument?, bubble: kind?,
           room: {project: id?, kind}?, walking}],
  consoles: [{project, x, y, n, key: string?, unit: id?, state: "off"|"run"|"ok"|"fail"}],
  card: {visible: true, pinned, title, lines: [text], rect: {left, top, right, bottom}}?,
  bubbles: [{id, num: number?, kind, label, size, x, y, w, h, ax, ay}]
}
```

`time` is simulation time in milliseconds. `frameMs` measures work in the last drawn frame. Camera offsets and tile size are pixels. `halls` gives project ids in map order. `blocked` counts units whose rounded tile is not walkable. `screen` names the open screen or panel, null for the main list. `health` contains the display values `cpu`, `ram`, `swap`, `gpus` and `vram`. It is null when a reading is unavailable and undefined in replay or without machine data.

Unit coordinates are rounded tiles. `kind` is the current job and `shown` the job being acted out or the current job. `cmds` lists command numbers. `bubble` is an instrument, `think`, `block`, `permission`, `question` or null. `bubbles` gives the last drawn boxes and anchor points in pixels. `label` and `size` are the tool and token text that fit. Console `n` counts from zero within its mine. `key` identifies the command and `unit` its agent while the console is taken.

Room kinds are `surface corridor great dormitory infirmary lodge hall door levers forge library desk stockpile garden bed bell mine`. The code calls the hospital `infirmary` and the builders' room `lodge`. The globe belongs to the library.
