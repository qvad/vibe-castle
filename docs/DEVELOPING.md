# Working on Vibe Castle

The server uses Python's standard library. The page uses plain JavaScript. Run the commands below from the top of the checkout. For invented agents and computer readings, run `python3 server.py --demo --port 8461` and open [the demo](http://localhost:8461/). Reload after a change to the page. Restart the server after a change to its Python code.

| Path | What it is |
| --- | --- |
| `README.md`, `LICENSE` | How to run the game and the licence |
| `API.md`, `docs/DESIGN.md` | The feed, the castle, its screens and controls |
| `server.py` | The web server and JSON routes |
| `live.py`, `demo.py` | T3 Code data read from SQLite, or invented agents and machine readings |
| `environments.py` | Linked environment snapshots read from T3 Code's database, or sample links for `--demo` |
| `feed.py` | Jobs, running commands, numbered events and counts shared by both feeds |
| `instruments.py` | Tool names, instruments, refusals and masking |
| `machine.py` | Processor, RAM, swap and graphics card readings |
| `vibe-castle.service`, `play.sh` | The systemd user service and the script that starts it and opens the page |
| `tests/` | Server, machine and browser checks |
| `sandbox/` | A separate T3 Code with invented projects and tasks |
| `sandbox/film/`, `sound/mix.py` | Recording, filming and sound |
| `tools/` | Builders for the pictures and fonts |

The following files are in `web/`.

| Files | What they do |
| --- | --- |
| `index.html`, `style.css`, `icon.png` | Page, layout and browser icon |
| `main.js`, `feed.js`, `cadence.js` | Start the game, poll the feed, connect the simulation to the page and pace animation beats. `main.js` also exposes `window.fort.debug()`. |
| `sim.js`, `path.js`, `replay.js` | Act out jobs, write announcements, find paths and replay a day |
| `names.js`, `numbers.js`, `palette.js` | Names, context and time, agent numbers, colours, glyphs, instruments and skills |
| `world.js`, `plans.js`, `commons.js`, `halls.js`, `fengshui.js` | Map, furniture, shared rooms, project halls and the hall layout solver |
| `builders.js`, `room_variety.js`, `hall_fx.js`, `forge_name.js` | Hall builders, deterministic room variety, live telemetry effects and hammered hall signs |
| `mine.js`, `terminals.js`, `stones.js` | Dig galleries, assign a console to a command and drop stones when it fails |
| `surface.js`, `draw_surface.js` | Place and draw the river, road, depot and gate |
| `health.js`, `works.js`, `works_draw.js` | Format readings, place the works and draw them in both looks |
| `render.js`, `still.js`, `draw_tiles.js`, `draw_text.js` | Camera, overview, cached scenery, graphics and text |
| `changes.js` | Find the tiles that a new map changes, so that only those are painted again |
| `ledger.js`, `bake.js` | Repaint only what differs, and keep small pictures that are put together once. While the camera glides, `draw_tiles.js` keeps its pictures larger than the screen and only copies them from another place |
| `walls.js`, `rock.js`, `light.js` | Join walls, paint the rock and light the rooms |
| `draw_units.js`, `bubbles.js`, `signs.js` | Dwarves, guards, bubbles, wall signs and workshop edges |
| `ui.js`, `bars.js`, `unit_panel.js`, `screens.js` | Menu, status, log, replay controls, unit details and full screens |
| `card.js`, `explain.js` | What the pointer or tap finds, the card it opens and the words for jobs, places and controls |
| `help.js`, `legend.js` | Help and the little castle that supplies its pictures |
| `input.js`, `calm.js`, `tv.js`, `tv.css` | Keyboard, mouse, touch, camera tour and TV controls and layout |
| `sound.js` | Sound effects, and the music you put into `web/music/` |
| `fengshui.html`, `fengshui.css`, `fengshui_page.js`, `fengshui_draw.js`, `fengshui_crew.js` | Standalone hall layout workshop with sample data |
| `gfx/sprites.png`, `sprites.js`, `gfx/fires.png`, `fires.js`, `tiles.js`, `fort.ttf` | Generated pictures, fire atlas, sprite indices, text tiles and panel font |

## Tests

```sh
python3 -m unittest discover -s tests -p 'test_*.py'
node tests/fengshui.mjs
python3 tests/check.py
```

`tests/test_server.py`, `tests/test_machine.py` and `tests/test_environments.py` use Python's standard library. `tests/fengshui.mjs` tests the hall layout solver in Node.js. `tests/check.py` runs the page in Chromium with demo feeds. It needs Playwright and ffmpeg. To run just two parts, use `python3 tests/check.py replay calm`.

For the browser checks, install Playwright and Chromium with `python3 -m pip install playwright` and `python3 -m playwright install chromium`.

`tests/original.py` runs against T3 Code in the box described below. Close any game that has the box's database open first. The test resets the sample projects, removes untracked files in them and can restart the box.

```sh
python3 sandbox/box.py up && python3 sandbox/tasks.py setup && python3 tests/original.py
python3 sandbox/box.py down
```

## T3 Code in a sealed box

`sandbox/box.py` runs T3 Code on Linux with a separate home and network namespace. It mounts system files and the three agent programs read-only. `sandbox/tasks.py` copies four sample projects from `sandbox/projects/` and starts tasks in them. `sandbox/hand.py` uses Playwright to answer the agents in T3 Code's own page.

`sandbox/relay.py` passes requests to one AI server. It accepts the model list, chat completions, responses, messages and message token counts. It supplies its own headers and sets the model on generation and token-count requests. The rest of the request body reaches the server. Choose one you trust and use only invented data.

![The game showing agents at work on the sample projects](fake-tasks.png)

Install bubblewrap, socat and the Linux programs `claude`, `codex` and `opencode`. The box puts `/usr/bin` on its path for programs such as Git, Python and Node. The launcher uses systemd user services, `curl` and `xdg-open`. The first start downloads T3 Code 0.1.18 unless `T3_VERSION` specifies another release. The script checks the archive against the release checksums.

The relay defaults to `127.0.0.1:11434` and the first model listed. Set `BOX_AI=HOST:PORT` and `BOX_MODEL=NAME` to choose another server and model. Use a model that can call tools. The server needs to understand OpenAI chat completions and responses and Anthropic messages.

Run one of these commands to start the box, set up the projects, open both pages and start all tasks or just the named ones.

```sh
sandbox/play.sh
sandbox/play.sh ask-fog gate-push
```

Ctrl+C ends the game and stops the box. Its threads stay. To run the steps separately, start with the following commands.

```sh
python3 sandbox/box.py up
python3 sandbox/tasks.py setup
python3 sandbox/tasks.py list
python3 sandbox/tasks.py start all
env -u T3_URL -u T3_USERDATA T3CODE_HOME="$PWD/sandbox/data/home/.t3" python3 server.py --port 18470
```

Use another terminal to answer a request. Replace `THREAD` with the id printed by `start`. The last command below supplies the report for the `sign-in` task.

```sh
python3 sandbox/hand.py approve THREAD
python3 sandbox/tasks.py finish sign-in
```

The hand also knows `decline`, `answer`, `key` and `stop`. Use only made-up words with `key`. Stop the game with Ctrl+C and the box with `python3 sandbox/box.py down`. **`python3 sandbox/box.py wipe` deletes the box's home, including its threads and projects.** Without systemd, use `python3 sandbox/box.py serve` in its own terminal in place of `up` and stop it there with Ctrl+C.

## The films

`sandbox/film/film.py` and `sandbox/film/film.js` play the recorded feed in `sandbox/film/take.jsonl.gz` through the game's page, frame by frame. Run `python3 sandbox/film/scenes.py` with Playwright, Chromium and ffmpeg to make `docs/how-it-works.mp4`, `docs/clip.mp4`, `docs/look.gif` and `docs/fake-tasks.png`. The two films and their music, `web/music/one.mp3`, are not in the repository, and git ignores them. Without that file the films have only the game's own sounds. The `picture` argument makes just the screenshot. The `look` argument cuts the GIF from the short film, so make the films first.

**`python3 sandbox/film/record.py FILE` wipes the box before recording.** Stop the game on the box's data first. Give the recording a file name ending in `.jsonl.gz`.

## Sounds, pictures and letters

- `python3 sound/mix.py` renders the game's sound effects in sequence and reports their levels. It needs Playwright with Chromium and ffmpeg. The films use the same mixer.
- `python3 sound/mix.py piece FILE NAME` trims a recording, sets its level to suit the sounds and saves it as `web/music/NAME.mp3` for the game to play. It also uses ffprobe. Git ignores the folder.
- `python3 tools/make_sprites.py` needs Pillow. It packs 482 named sprites into `web/gfx/sprites.png` and writes `web/sprites.js` and `web/icon.png`. The index gives each sprite's position and frame count. It adds width and height for sizes other than 16 × 16 px.
- `python3 tools/make_fires.py` needs Pillow. It builds the animated fire atlas `web/gfx/fires.png` and its index `web/fires.js`.
- `tools/sprite_kit.py` holds the DB16 palette and helpers for source tiles, pixel maps and colour changes. `tools/pixels.py` draws on a canvas of any size. See [the tile sources](../tools/dawnlike/SOURCE.md).
- The pictures come from `tools/art_ui.py`, `tools/art_surface.py`, `tools/art_walls.py`, `tools/art_rooms.py`, `tools/art_floors.py`, `tools/art_furniture.py`, `tools/art_commons.py` and `tools/art_mine.py`.
- `python3 tools/make_font.py` needs fontTools. It builds the 256 CP437 tiles in `web/tiles.js` and the panel font `web/fort.ttf` from `tools/unscii/unscii-8.hex`, `tools/unscii/unscii-16.hex` and the builder's own glyphs. See [the font sources](../tools/unscii/SOURCE.md).
