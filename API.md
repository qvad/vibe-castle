# Feed contract

Times are Unix milliseconds. Durations are milliseconds. The server answers GET requests with JSON. It checks the Host header and sends no CORS header. A question mark after a field means it may be absent.

`kind` describes a job. `command` runs a shell command, `edit` changes a file, `read` reads or searches files, `search` uses the web and `tool` covers other tools. `think` covers reasoning and plans. `say` is a message to the user and `order` a message from the user. `recruit` starts a subagent, `sleep` shortens context and `store` saves a checkpoint. `ask` needs the user, `wait` waits for work left running and `error` records an error.

A unit's `status` is `working`, `waiting` (needs the user), `queued`, `done`, `failed` or `stopped`. A job's `result` is `ok`, `fail`, `stop`, `block` or `gone`. A blocked call was refused before it ran. A call is gone when T3 has deleted it or left it open after its work ended. `gone` can appear in events, unit details and consoles. History omits it.

**Instruments.** The kind says where a job is done. The instrument `x` says what the agent uses. `w` gives a short name such as `git status`, `Read` or `memory: search nodes`. It is empty for `quill`.

| `x` | Used for | Kind |
|---|---|---|
| `console` | shell commands | `command` |
| `hammer` | file edits, writes, patches | `edit` |
| `book` | reading files | `read` |
| `lens` | searching files and tools (grep, glob, find, ToolSearch) | `read` |
| `orb` | web search | `search` |
| `portal` | opening web pages, browsers, previews, devices | `search` |
| `memory` | memories of the agents | `tool` |
| `letter` | messages to other agents or people, mail | `tool` |
| `horn` | managing agents | `recruit` for a subagent item, `tool` for a tool call |
| `clock` | waits, schedules, monitors | `tool`, `wait` |
| `list` | plans, steps, to-do lists, skills, structured answers | `tool`, to-do lists `think` |
| `key` | secrets and sign-ins | `ask`, `tool` |
| `levers` | other tools and demo questions | `tool`, `ask` |
| `quill` | thinking, speaking, checkpoints, compaction | `think` `say` `store` `sleep` `order` `error` |

`by` identifies who asks or refuses. `hook` means a hook, `check` a check by the agent program, `t3` T3 Code, `rule` a permission rule, `user` the person who declined and `agent` the agent asking for input.

In the demo an approval can also pair `ask` with `console` or `hammer`, and the `Agent` tool gives `recruit`.

If the live reader has had no successful reading for more than 12 seconds, `/api/state` and `/api/events` answer HTTP 503 with `{"error":"database: …"}`. The reader retries. Both return to HTTP 200 after the next successful reading.

**`/api/state`** gives the whole picture. The live page asks at the start, every 30 s while running, and after a reset or a lost connection.

```
{now, cursor, run, demo, music: [file name],
 projects: [{id, name, work, today, active, lines?, ctx?, seed?, pr?}],
 units: [UNIT with job: JOB|null, cmds?: [COMMAND]],
 limits: [{name, left, resets: time|null, at, span?, burn?, eta?}], caravans: [{name, next}],
 tokens: [{provider, total, input, cached, output, turns}],
 totals: {kind: count, fails, blocks},
 tools: [{x, w, n, fails, blocks, last}],
 refused: [BLOCK], machine: MACHINE|null}

UNIT    = {id, parent: unit id|null, project, title, provider: claude|codex|gemini|grok|local|other,
           model, effort: value|null, status, since, born, last, n: {kind: count}, fails, blocks,
           ctx: [used, limit|null, room|null]|null, cache?: [ratio, expiresAt|null]|null,
           plan?: [done, active, total]|null, pr?: PR|null, branch?: text|null, lines?: count,
           link: URL|null, mode: full|edits|auto|ask|null, ask: ASK|null}
PR      = {n, state: open|merged|closed, draft, add, del, files, checks: pass|fail|pending|null,
           review: approved|changes|pending|null, merge: clean|conflict|null}
JOB     = {j, k: kind, l: label, t: start, x, w}
COMMAND = {j, l, w, t, bg?: 1}
ASK     = {by, kind: command|edit|read|question|secret|other, l, cmd, r, t, options: [text]}
BLOCK   = {t, u: unit id, title, project, x, w, l, by, r}
MACHINE = {t, cpu: {name, threads, load, temp}, ram: {used, total}|null, swap: {used, total}|null,
           gpus: [{id, maker: nvidia|amd|intel|apple|other, name, load, used, total, shared, part, temp, watts, asleep}]}
```

- `now` gives server time. `run` identifies this start of the server. `cursor` is the last event number. `demo` is true for invented agents. `music` lists the MP3 files in `web/music/` in order of their names. The page plays them from `/music/NAME`.
- `work` counts project items over its lifetime. `today` counts jobs in the last 24 h. `active` counts units with status `working`. Projects with work in the last 24 h come first, then the rest. Each group is sorted by decreasing `work`. The feed keeps the first 14 and any others named by a unit or a recent refusal.
- `born` is the thread's creation time, `since` the start of its status and `last` the last recorded activity. `n` counts jobs by kind. `blocks` counts refusals separately from `fails`. The 24 h sums in `totals` and `tools` omit `ask`, `wait` and `gone`. Tools are grouped by `x` and `w`, using only the first word of a console command. The feed returns up to 60 tools with non-empty names, most used first. `last` is the last use.
- `job` is the most recent open job other than `order`. A working unit without one is shown thinking. `wait` means the turn has ended and the agent is waiting for work it left running. A background command can also outlive a turn without keeping the unit at work.
- `j` is a job number assigned by the server. Use it to match a job to its events and console. `cmds` lists running commands, oldest first, including any listed in the background (`bg: 1`). Each entry gives the number `j`, label `l`, program `w` and start time `t`. A matching open call and background task share a number and count once. A command known only from the background list can appear or disappear without a start or end event. The feed leaves every command held for approval out of `cmds` even if it is the unit's `job`. Only the first pending request appears as `ask`. Approving one command lets it appear in `cmds` while the others wait. Once refused, a command stays out of both `cmds` and `job` until its call closes. The feed omits `cmds` on units with none.
- `ctx` gives three token counts. `used` is the context in use. `room` is the model's capacity. `limit` is the threshold for automatic compaction, capped at `room` and set to `room` if the threshold is missing. The page divides `used` by `limit` and caps the result at 100%. If T3 Code does not know the capacity, `limit` and `room` are null and the page shows `used` alone. The live feed checks the last five turns on the active provider thread, latest first. If no thread is active, it uses the provider thread of the last turn. It takes the first turn it finds with both `used` and `room` above zero, or else the first with `used` above zero. Without one, `ctx` is null. The demo gives no count for Gemini. For Claude it reports a limit of 217,000 and a capacity of 1,000,000.
- `ask.l` is a short description. `cmd` gives the request or question (up to 600 characters live), `r` the reason, `t` the time it began and `options` the choices for the first question or the permission. An empty list can mean a free answer or a task only the user can finish. `mode` describes T3's rules. With `full` the agent program can still ask. `edits` allows edits and asks before commands, `auto` leaves the decision to the agent and `ask` asks before commands and edits.
- `refused` lists up to 40 refusals from the last 14 days, latest first. `l` describes the call and `r` gives the reason. `limits` gives the percentage left, the reset time if known, the window length `span` in milliseconds when known, and the check time `at`. The live feed takes checks less than 2 h old. `tokens` sums tokens used per provider over the last 24 h (`total`, `input`, `cached`, `output` and `turns`). Live `caravans` lists up to six scheduled tasks in order of next run.

**Linked environments.** The state also includes `environments`, a list of outgoing T3 Code links. Each entry has `id`, `name`, `status` (`linked`, `error` or `expired`), `lastReached` (milliseconds or null) and `working` (the number of remote threads whose latest task is running or waiting). Status reflects the node's records at the last reading.

`/api/state?env=ID` returns the selected ID in `environment` and a snapshot of tasks this node delegated there. The page requests a new snapshot every three seconds. Each thread appears once under the project that sent the task. Missing and expired links return empty lists of projects and agents. The snapshot omits `machine`. Only the state endpoint accepts `env`. Other API endpoints return 404 with that parameter.

**`/api/events?after=CURSOR`** gives changes. The page polls once a second.

```
{cursor, run, reset, machine: MACHINE|null, cmds: {unit id: [COMMAND]},
 ctx?: {unit id: [used, limit, room]}, meta?: {unit id: {pr?, cache?, plan?, branch?, lines?}},
 events: [{i, t, u, k, p, s, l, ...}]}
```

Use `cursor` for the next poll. `cmds` is a complete list grouped by unit, even when `events` is empty. Drop commands missing from it. `ctx` gives known counts for working and waiting units only. Both maps use unit ids as keys. If `reset` is true or `run` changes, fetch `/api/state` and take its cursor. The server keeps 6,000 events. A cursor ahead of the server or too far behind gives `reset: true`, an empty event list and no `ctx`.

Read events in order of `i`, the event number. `t` is the time of the event and can go backwards. `u` identifies the unit. `p` gives the phase. For jobs `k` gives the kind. Fast jobs can send both `start` and `end` in one poll. For `status`, `arrive` and `leave` it repeats the phase. `s` and `l` default to empty strings.

| `p` | Further fields | Meaning |
|---|---|---|
| `start` | `j, x, w` | Job `j` of kind `k` began with label `l`. |
| `label` | `j, w` | Replace the label `l` and tool name `w` of job `j`. Keep its start time. |
| `end` | `j, x, w, d, by?, r?, job?` | `s` is the result, `d` the duration and `l` the final label. A refusal adds `by` and `r`. `job` can give the remaining open job in JOB form. |
| `status` | `ask?, job?` | `s` is the status and `l` can give the reason. A wait for the user carries `ask`. On return to work `l` can say `allowed`, `refused` or `answered`. With `working`, `job` gives the newest open job in JOB form, leaving out refused calls, or null if none remains. |
| `arrive` | `unit` | Add the UNIT without the state fields `job` and `cmds`. `l` gives its title. |
| `leave` | | Remove the unit. Live threads leave when archived or deleted. Of idle units the feed keeps at most 60, for up to 12 h. |
| `handoff` | `src?` | A provider handoff or context transfer moved work from provider `l` to provider `s` (from thread `src` when known). |
| `merge` | | Pull request `l` linked to unit `u` merged (`s` is `ok`). |

**`machine`** describes the computer running the server. Live readings come every 2 s while requested. A reading expires after 10 s. Until one is available the field is null. `load` is a percentage, `temp` is in °C, `watts` in W, `used` and `total` in bytes. Unknown readings are null.

- A card with `shared: true` uses system RAM. Its memory can also appear in `ram`. With `part: true` only part of the use is visible, for example the programs of the user running the server. `asleep: true` marks a powered-down card.
- Linux reads processor and memory data from the system, including CPU temperature where available. RAM use is total less `MemAvailable`.
- On macOS, RAM use counts anonymous pages less purgeable pages, plus wired and compressed pages.
- External commands have a 10 s timeout and a 30 s pause after failure. A slow reading can keep its previous values for up to 10 s.

| Reading | System | Source |
|---|---|---|
| CPU load, RAM and swap | Linux | `/proc/stat` and `/proc/meminfo` |
| CPU load, RAM and swap | macOS | `host_statistics`, `vm_stat` and `sysctl` |
| NVIDIA | Linux and Windows | `nvidia-smi` |
| AMD | Linux | `amdgpu` counters and sensors in sysfs |
| Intel | Linux | `i915` or `xe` counters, driver queries and process file descriptors |
| Other graphics drivers | Linux | Sensors and `/proc/PID/fdinfo` where available |
| Graphics cards | macOS | `ioreg` |

**`/api/unit?id=ID`** returns `{asked, said, recent: [{t, k, l, s, d, x, w, by?, r?}]}`. URL-encode the id. Live `asked` and `said` are the first user message and last assistant message, shortened to 400 and 500 characters. Up to 24 recent jobs come latest first. `t` is the start, `d` the duration and `s` the state of the call.

In both `recent` and the console, `s` is `open` for a running call, `held` for one waiting for the user, or the result for a finished call. A refused call that T3 still has open gives `s: "block"`, `by: "user"` and `r: ""`. It counts once, when T3 closes it.

**`/api/console?id=ID&id=ID…&n=N`** returns `{ID: [{t, d, x, w, l, s, in, out, cut, code, by?, r?}]}`. Only known units among the first 12 ids count. Each gets its last N calls, oldest first (default 6, range 1–12). `in` is the input, `out` the output and `code` the exit code or null. Live file changes show a diff or the replacement text. Input is cut at 800 characters and output at 4,000, keeping the tail for commands. `cut` flags shortened text. Recognised secrets are masked with `•••`.

**`/api/days`** returns `[{day: "YYYY-MM-DD", runs}]`, latest first. Live data covers up to 30 dates with runs. The demo offers the past seven days.

**`/api/history?day=DAY`** returns `{day, from, to, units: [UNIT], events: [...]}`. Use the unit's index in `units` and take its status from the events in time order.

- `[time, index, kind, result, x]` records a finished job. A `block` adds `by, r`.
- `[time, index, "status", status]` records a status. A wait for the user can add `by`.

The day runs from local midnight to the next local midnight, or up to the time of the live query for today. A run already in progress starts at `from`. A checkpoint can follow a finish. History omits job numbers, labels, open calls and waits for background work. A call begun more than 12 h before the day may be missing.
