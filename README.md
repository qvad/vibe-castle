# Vibe Castle

Vibe Castle shows your coding agents as dwarves in a castle, live and in the style of Dwarf Fortress. Every dwarf is an agent in [T3 Code](https://github.com/pingdotgg/t3code), and every hall is a project. When an agent runs a command, its dwarf works at a console in the mine. When it edits a file, the dwarf hammers at the forge.

![Dwarves work in a hall. One runs the tests at a console and the screen turns red. The dwarf hammers at the forge, runs the tests again, and the screen turns green.](docs/look.gif)

This project is unofficial. It is not affiliated with, endorsed by or maintained by T3 Tools, Inc., which makes T3 Code, or Bay 12 Games, which makes Dwarf Fortress.

The game only watches. It opens T3 Code's database read-only and cannot start, stop, answer or change an agent. It runs on your own computer, answers only that computer, and makes no connection to anything else.

## Start

You need Python 3.9 or newer and, for your own agents, [T3 Code](https://t3.codes/download) 0.1.11 or newer, started at least once on this computer. There is nothing to build or install. On a Mac without Python and git, `xcode-select --install` brings both.

```
git clone https://github.com/qvad/vibe-castle.git
cd vibe-castle
python3 server.py
```

Without T3 Code, start it with invented agents instead:

```
python3 server.py --demo
```

Then open http://localhost:8437/ in a browser. `?` explains every symbol and key. Ctrl+C in the terminal ends the game. On Windows, the command is `python` instead of `python3`.

The game was tested on Linux with agents at work in T3 Code 0.1.11, 0.1.14, 0.1.17, 0.1.18 and the nightly build of 2026-12-27. On a Mac it was tested with invented agents, and with T3 Code's data before the first thread. It has not been tried on a real Windows computer. Under Wine, Python for Windows started the game, and it read the data of T3 Code.

## Privacy

The page shows the titles of your threads, the commands of your agents and their output. Passwords and keys in them are masked where the game recognises them. The page has no password of its own, so on a computer that you share, other users who are logged in can open it too. For a video or a screenshot, show invented agents instead: `python3 server.py --demo`.

## Connect it to T3 Code

If T3 Code runs on this computer, there is nothing to set up. The desktop app, the `t3` command and its background service all keep their data in `~/.t3`, where the game reads it. Start a thread in T3 Code, and a dwarf comes in through the gate. Threads that worked in the last 12 hours are there from the beginning, at most 60 of those that have finished. Agents that you start outside T3 Code, such as Claude Code in a terminal, do not appear.

| Your T3 Code | What to do |
| --- | --- |
| Keeps its data in another folder | Name that folder: `T3CODE_HOME=/path/to/folder python3 server.py` |
| Runs on another computer | Start the game on that computer and open a tunnel to it, as shown below |
| Runs in WSL | Start the game in the same Linux distribution. This has not been tried |

The tunnel to another computer starts on the one in front of you:

```
ssh -L 8437:127.0.0.1:8437 -L 3773:127.0.0.1:3773 HOST
```

Then open http://localhost:8437/. Port 3773 is T3 Code's own, and the key `o` described below needs it. If T3 Code runs on the computer in front of you too, that port is taken there. Then write `-L 3774:127.0.0.1:3773`, and start the game on the other computer with `T3_URL=http://localhost:3774 python3 server.py`.

### Switch between linked environments

Press `v` or select the castle name at the top left. Choose a machine to see the tasks this T3 Code node sent there. Choose **This node** to return. Try `python3 server.py --demo` to see two sample links.

Vibe Castle reads outgoing links from the node's database. If your T3 Code build lists **Linked environments** under **Settings → Labs**, enable it on both machines. On the sending node, open **Settings → Environments → Linked environments** and choose **Link**. The node needs its own link even if your desktop app connects to both machines.

Each linked castle groups tasks by the project that sent them. A follow-up in the same remote thread updates the same dwarf. The game checks the local records every three seconds while you watch. Last contact shows when T3 Code last reached the machine. The game never contacts it.

Threads started independently on the other machine, console output and machine health stay there. To see that machine's local threads, consoles and health, run Vibe Castle there and use the tunnel above.

### Open a thread from the game

Click a dwarf and press `o`. Its thread opens in T3 Code's web page. T3 Code has to know the browser. If it asks for a pairing token, run `t3 pair` on the computer with T3 Code and enter the token it prints. Then press `o` again. If T3 Code keeps its data in another folder, the command is `t3 pair --base-dir /path/to/folder`.

The desktop app sets up the `t3` command itself. You find it in the settings under **About**, as **t3 command**. `npx t3@latest pair` does the same without it, but needs Node.js.

### See the game beside your threads

In T3 Code, open the right panel of a thread, choose **Browser** and go to `http://localhost:8437`. If you use T3 Code as a web page and not as the desktop app, it downloads a browser of about 120 MB for this panel the first time. On Ubuntu 23.10 or newer, and on a Linux with few packages, run `sudo t3 browser setup` once on the computer with T3 Code. In the mobile app, tap **Open on this device** in that tab.

## What the dwarves do

| The agent | Its dwarf |
| --- | --- |
| Thinks | Sits at a writing desk |
| Runs a command | Works at a console in the mine under the hall. The screen turns green, or red if the command fails |
| Reads or searches files | Stands at the bookshelves |
| Edits a file | Hammers at the forge |
| Uses the web | Stands at the globe |
| Uses another tool | Pulls the levers |
| Starts a subagent | Rings the bell of the hall, and a small apprentice comes in through the gate |
| Waits for something it left running | Sits under an hourglass |
| Shortens its context | Lies down on the bed of the hall |
| Has finished | Rests in the Great Hall. After two hours it goes to the dormitory, after twelve it leaves |
| Has failed | Lies in the hospital with a red mark over the bed |

Each active project gets a hall near the gate. When a project finishes, its hall goes dark. The next project can use that hall, and the name on the wall changes. A hall stays lit while an agent waits for you or a command runs in the background.

Each hall arranges its workshops from the lead thread and branch name, with a matching wall colour, runner crest and doorway shield. Growing context adds bookcases (1 to 3), and pull request or edit size grows the forge from cold coals to a hearth and stacks crates on the store rack. When a hall changes occupant, a smith's hammer strikes the sign three times. When a hall opens, changes occupant or switches workspace, mason builders run over from their room beside the Great Hall, then scaffold and assemble the new layout. With reduced motion turned on, both changes happen at once.

![A hammer strikes a hall's sign three times, and the name ASH HAVEN turns into SKY FORGE.](docs/hall-sign.gif)

Other live cues appear as T3 Code reports them: a doorway pennant and crystal for a pull request's CI and review state, warm or cooling light at the desk lantern for prompt cache, step crystals along the desk ledge for active plans, guild sashes and summon beams linking masters to subagents, arcing lanterns on provider handoffs, swirling parchment scrolls that bind into a tome when context compacts, crates carried to the stockpile rack on checkpoints, dripping keg spigots when a provider limit burns down quickly, an arch of crystals in the Great Hall for linked environments, rolling ore carts and stairhead status lanterns in active mines, resting dwarves clinking tankards or warming hands in the Great Hall, and a day-and-night sky over the surface with smelter chimney smoke and rain during failures. The agent detail panel shows workspace branch, pull request status, plan progress and prompt-cache state alongside the context bar.

You can also try hall layouts on their own at `http://localhost:8437/fengshui.html` (sample data only).

Every running command has a console of its own, even if one agent runs ten at the same time. If its dwarf stands somewhere else, a number under the console says whose command it is. When all consoles of a hall are in use, the mine is dug further, up to 36 of them.

The bubble over a dwarf shows its number, the instrument it is using, and the size of its context, such as `147K` tokens. The line under it fills up until the agent has to shorten its context: green, yellow from 70% on, red from 90% on. The wall of each hall shows the size of all contexts at work there. If T3 Code does not know how much the model takes, there is a number without a line. For Gemini it knows no size at all, so none is shown.

You can tell the agents apart by their caps and the borders of their work bubbles. White means OpenAI (Codex), blue means Gemini, orange means Claude, magenta means Grok and green means local AI. Other dwarves wear grey.

Three signs mean that something is held up:

| Sign | Meaning |
| --- | --- |
| A yellow bubble with a padlock | The agent needs your permission, a password or a sign-in. The bars at the door of its hall are down until then |
| A yellow bubble with `?` | The agent has a question, or a task that only you can finish |
| A guard with a raised shield | A call was refused. The log at the bottom says why |

The answer is given in T3 Code. Click the dwarf and press `o` to open its thread there.

![The whole page. The castle with its halls and mines fills most of it. The list of the agents is on the right, and the log is at the bottom.](docs/fake-tasks.png)

Both pictures on this page were recorded with T3 Code 0.1.18 and made-up tasks. The figures of the computer are invented.

## Keys

| Key | Shows |
| --- | --- |
| `c` | Consoles: the commands of the working agents and their output, for up to 12 agents |
| `t` | Tools: the 60 tools used most in the last 24 hours, with uses, failures and refusals |
| `b` | Permissions: what waits for you, and the last 12 refused calls of 14 days with the reason |
| `e` | Health: the processor, the RAM, every graphics card, what is left of your AI limits and 24-hour token totals |
| `v` | Linked environments: switch between this node and linked machines |
| `u` `a` `l` | All agents, the last 180 announcements, and up to 30 past days to replay |
| `z` | Calm view fills the window with the map. The camera stays still when all the active halls fit on screen. |
| `m` | Switches the sound on and off |
| `g` | Switches between graphics and text |
| `h` | The whole castle, and then your place again |
| `1` to `9` | The agent with this number |
| `?` | What every symbol means, and the other keys |

`z` and `m` together are meant for a second screen. On a computer that is connected to a TV, open http://localhost:8437/?tv instead: the page is enlarged for a big screen, the calm view is on from the start, and the arrow keys, Enter and Esc reach everything.

The hammer, the console, a book, the bell and the other instruments each have a soft sound of their own. Work out of view is hardly heard, but an agent that needs you is heard from everywhere. Sound is off by default on every device. Press `m` to turn it on. The game remembers your choice and falls silent while its tab is hidden. With `/?tv&quiet` it is always silent.

The game comes without music, but it can play yours. Make a folder `web/music` and copy MP3 files into it. No restart is needed, and Git ignores the folder. The pieces play one after the other, with a break of 75 seconds in between. `m` then goes from music and sounds to sounds only, and from there to silence. Music in C major, G major or A minor goes well with the sounds.

## How busy the computer is

The top line shows the load of the processor, the RAM in use, the load of each graphics card, and the graphics memory in use (VRAM). For more than four cards, and in a narrow window, it shows their average load. Three buildings beside the gate show the same: the wheel of the mill turns in the river with the processor, the water in the cistern rises with the RAM, and in the smelters a furnace for each graphics card glows with its load. The smelters hold 19 furnaces. With more cards there are 17, and a number for the rest. The health screen (`e`) lists every card.

On Linux the game reads the processor, the RAM, and any number of NVIDIA, AMD and Intel cards. On macOS it reads the processor, the RAM, Apple's own graphics, and AMD, Intel and NVIDIA cards. On Windows it reads NVIDIA cards only.

This was tried on two real computers, a Linux PC with one NVIDIA card and a Mac with an Apple chip. AMD cards, Intel cards, Macs with an Intel processor and several cards at once were tested with sample data only, and Windows not at all.

NVIDIA cards are read with `nvidia-smi`, which comes with the driver. Nothing is installed or changed. [API.md](API.md) lists where each number comes from.

## When something does not work

| What you see | What to do |
| --- | --- |
| `No T3 Code data to read` | Start T3 Code once. If its data is in another folder, set `T3CODE_HOME`. If T3 Code is older than 0.1.11, update it |
| `Port 8437 cannot be used` | The game is already running, or another program uses the port: `python3 server.py --port 8438` |
| A castle without dwarves | No agent has worked in the last 12 hours. Start a thread in T3 Code |
| `o` opens a page that asks for a pairing token | Run `t3 pair` and enter the token it prints. It is valid for five minutes |
| A past day with fewer calls than there were | T3 Code has deleted the others. It does that when you delete a thread, or when **Delete old tool calls** is on in its settings under **Labs**. A call that ran for more than 12 hours can be missing too |
| `host not allowed` | Open the game as `localhost`, or allow the name you use: `FORT_HOSTS=my-host python3 server.py` |

## Settings

| Variable | Meaning | Default |
| --- | --- | --- |
| `T3CODE_HOME` | T3 Code's data folder. T3 Code uses the same variable | `~/.t3` |
| `T3_USERDATA` | The folder with `statev2.sqlite` | `userdata` in T3 Code's data folder |
| `T3_URL` | The address at which your browser reaches T3 Code, for `o` | The address that T3 Code wrote down when it started |
| `FORT_HOSTS` | Host names the game answers to besides `localhost`, separated by commas | None |

`python3 server.py --help` lists the options.

### Your own tools

The game shows a tool that it does not know as a lever. To choose another picture for your own tools, write a file `local.py` beside `server.py`. Git ignores it.

```python
import instruments, live

instruments.OWN["notes"] = "memory"   # the MCP server "notes", and tools whose names begin with "notes"
live.LOCAL.append("my-model")         # a model on your own computer, for the colour of its dwarves
```

[API.md](API.md) lists the names of the pictures under "Instruments".

### Keep it running on Linux

With systemd the game can run in the background and start when you log in:

```
mkdir -p ~/.config/systemd/user
sed "s|%h/vibe-castle|$PWD|" vibe-castle.service > ~/.config/systemd/user/vibe-castle.service
systemctl --user daemon-reload
systemctl --user enable --now vibe-castle
```

`./play.sh` then opens the game, and `systemctl --user disable --now vibe-castle` ends it for good.

## Work on it

[docs/DEVELOPING.md](docs/DEVELOPING.md) describes the files, the tests, and a sealed box in which T3 Code works on made-up tasks with an AI on your own computer. [docs/DESIGN.md](docs/DESIGN.md) says what everything in the castle means, and [API.md](API.md) what the server sends.

## Licence

Copyright (c) 2026 Vibe Castle contributors

The code and the pictures drawn for this game are under the [MIT licence](LICENSE). All sounds are made by the game itself.

The work of others keeps its own licence:

- The tiles come from [DawnLike](https://opengameart.org/content/dawnlike-16x16-universal-rogue-like-tileset-v181) by DragonDePlatino, with DawnBringer's palette, [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/). They were adapted, and tiles that DawnLike lacks were drawn for this game. [tools/dawnlike/SOURCE.md](tools/dawnlike/SOURCE.md) has the details.
- The letters come from [Unscii](http://viznut.fi/unscii/) by Viznut, which is in the public domain. Characters that Unscii lacks were drawn for this game. [tools/unscii/SOURCE.md](tools/unscii/SOURCE.md) lists them.
