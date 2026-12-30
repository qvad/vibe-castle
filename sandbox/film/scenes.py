#!/usr/bin/env python3
"""Makes the films from take.jsonl.gz, which holds what the game's page got while agents did the fake tasks in the box. It needs Playwright with Chromium, and ffmpeg.
docs/how-it-works.mp4 shows everything. docs/clip.mp4 is the short square one, docs/look.gif holds four pieces of that for the README, and docs/fake-tasks.png is the whole page. Git ignores the films.
  scenes.py               film every scene and join them, two to four minutes
  scenes.py NAME …        film only these again and those that are missing, then join
  scenes.py look          cut only docs/look.gif again, from docs/clip.mp4
  scenes.py picture       take only docs/fake-tasks.png again
  scenes.py trace NAME    when each text comes, and what the game shows at that time
The times come from the events of the take. After a new take (record.py) look at each scene with trace: its agents may be slower or faster."""
import itertools, json, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import film

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sound"))
import mix

OUT, FADE, BAND = ROOT / "out/film", 18 / film.FPS, 164   # one shot melts into the next within FADE s; the text stands in the last BAND lines of the picture
rec = film.load(film.HERE / "take.jsonl.gz")
MANY = [at for at, e in rec["events"] if e["p"] == "arrive"][-1] + 3500   # the last two apprentices have come: more agents are at work than at any other time
EVERYWHERE = MANY + 30300   # agents of one hall stand at the levers, the shelf, the desk and the bell
PROJECTS = {p["name"]: p["id"] for p in rec["states"][-1][1]["projects"]}
ENTRY = {"at": [33, 20.5], "tile": 24}   # the gate, the Great Hall and the first hall in one picture: they run in, the camera stands still
SONG = "/music/one.mp3" if (ROOT / "web/music/one.mp3").exists() else None   # not in the repository. Without it the films have only the game's own sounds
CREDIT = ("Music: ElevenLabs Music (AI)", "All other sounds are made by the game") if SONG else ("All sounds are made by the game", "")


def hall(project, c=9, r=5.1):
    """A place in a hall: columns count from its outer wall to its door, rows from its upper wall. A hall has 19 columns and 11 rows, the dwarves of its mine stand in row 13. Halls move to where they are needed, so film.js looks up where this one is."""
    return {"hall": PROJECTS[project], "c": c, "r": r}


HARBOR = {"at": hall("Harbor API"), "tile": 48}   # the hall alone
BOTH = {"at": hall("Harbor API", 9, 6.45), "tile": 32}   # the hall with its name and its mine


def uid(title):
    return next(e["u"] for _, e in rec["events"] if e["p"] == "arrive" and title in json.dumps(e))


def kids(u):
    return [e["u"] for _, e in rec["events"] if e["p"] == "arrive" and (e.get("unit") or {}).get("parent") == u]


def when(u, p, k=None, s=None, w=None):
    return next(at for at, e in rec["events"] if e["u"] == u and e["p"] == p and k in (None, e.get("k")) and s in (None, e.get("s")) and w in (None, e.get("w")))


def later(stops):
    """Where a time of the take lies when the pauses are longer."""
    return lambda t: t + sum(more for at, more in stops if t > at)


def berth_run():
    """The bug fix, slowed down so that every step can be seen. The pauses between them are longer, and the edit takes almost five seconds."""
    u = uid("Fix the failing berth test")
    plan, bad, read = when(u, "start", "tool", w="TodoWrite"), when(u, "end", "command", "fail"), when(u, "start", "read", w="Read")
    edit, good, done = when(u, "start", "edit"), when(u, "end", "command", "ok"), when(u, "status", s="done")
    split = dict(rec, events=[[at + 1, e] if at == edit and e["u"] == u and e["p"] == "end" and e.get("k") == "edit" else [at, e] for at, e in rec["events"]])
    stops = [(plan + 1300, 2000), (bad + 500, 2600), (read + 1400, 2200), (edit, 3800), (good + 1400, 2000)]
    at = later(stops)
    return u, film.paused(split, stops), when(u, "arrive"), {k: at(v) for k, v in dict(plan=plan, run=when(u, "start", "command"), read=read, edit=edit, done=done).items()}


def intro():
    return rec, [dict(t=MANY, s=4.4, a="Every hall is a project, every dwarf is an agent", b="Real T3 Code, fake tasks, long waits are cut", cam={"at": [42, 29], "tile": 16}),
                 dict(t=EVERYWHERE, s=5.4, a="A dwarf walks when its agent starts the next job", b="Each kind of job has its own place in the hall", cam=BOTH)], []


def berth():
    u, take, arrive, at = berth_run()
    return take, [dict(t=arrive - 700, s=3.5, a="You start an agent", b="A dwarf comes in through the gate", cam=ENTRY),
                  dict(s=3, a="The agent thinks", b="Its dwarf sits at the writing desk", cam=BOTH),
                  dict(t=at["plan"] - 200, s=3.2, a="It writes a to-do list", b="The dwarf pulls a lever: levers are tools"),
                  dict(s=4.4, a="It runs the tests, and one fails", b="Down in the mine its console turns red and rocks fall"),
                  dict(s=4.7, a="It reads a file", b="The dwarf takes a book from the shelf"),
                  dict(s=6.5, a="It changes a file", b="The dwarf hammers at the forge, sparks fly"),
                  dict(s=5, a="It runs the tests again, all pass", b="Its console turns green"),
                  dict(s=4.8, a="It ticks off its list, T3 Code saves a checkpoint", b="The lever again, then a block of stone for the rack"),
                  dict(s=4, a="The agent is finished", b="Its dwarf rests in the Great Hall", cam={"at": [33.5, 20], "tile": 32})], [u]


def crew_run():
    """An agent and its two subagents, with other pauses."""
    u = uid("Check the harbor papers")
    a, b = kids(u)
    ring = when(u, "start", "recruit")
    # The bell and the first apprentice come in the same second. Here the apprentice follows after the bell; the page asks by number, so the events of the apprentice get the higher ones.
    same = sorted((e for t, e in rec["events"] if t == ring), key=lambda e: e["u"] == a)
    same = [[ring + (e["u"] == a), dict(e, i=i)] for e, i in zip(same, sorted(e["i"] for e in same))]
    apart = dict(rec, events=[x for x in rec["events"] if x[0] < ring] + same + [x for x in rec["events"] if x[0] > ring])
    stops = [(ring, 2600), (when(b, "status", s="done"), -1900)]   # the last wait is cut short
    at = later(stops)
    return u, film.paused(apart, stops), ring, at(when(b, "start", "read"))


def crew():
    u, take, ring, read = crew_run()
    return take, [
        dict(t=ring - 900, s=3.3, a="An agent starts two subagents", b="Its dwarf rings the bell of the hall", cam=HARBOR),
        dict(s=4.4, a="An agent starts two subagents", b="Two small apprentices come in through the gate", cam=ENTRY),
        dict(t=read + 300, s=4.7, a="Each subagent reads the file of its own task", b="They share the shelves of the hall", cam=HARBOR),
        dict(s=4.4, a="One changes a file, the other runs a command", b="Forge in the hall, console in the mine", cam=BOTH),
        dict(s=3.2, a="Both are finished", b="They leave, and the agent has their answers"),
        dict(s=4.2, a="Then the agent is finished too", b="All three rest in the Great Hall", cam={"at": [42, 18.5], "tile": 32})], [u, *kids(u)]


def many():
    u = uid("Measure all berths")
    first, last = when(u, "start", "command"), [at for at, e in rec["events"] if e["u"] == u and e["p"] == "end" and e.get("k") == "command"][-1]
    return rec, [dict(t=first - 900, s=6.4, a="An agent starts eight commands at once", b="Each gets its own console, and the mine is dug further", cam={"at": hall("Harbor API", 5, 8.4), "tile": 32}),
                 dict(t=last - 3600, s=4.4, a="One after the other they end", b="Green: it worked. The number says whose command it is")], [u]


def allow():
    u = uid("Run the tide tests")
    return rec, [dict(t=when(u, "status", s="waiting") + 300, s=4.4, a="A command needs your permission", b="Bars come down, and a guard stands at the door", cam={"at": hall("Tide tables", 13, 4.1), "tile": 48}),
                 dict(t=when(u, "end", "command", "ok") - 700, s=5.8, a="You allow it", b="The bars open and the dwarf goes down to its console", cam={"at": hall("Tide tables", 10, 6.45), "tile": 32})], [u]


def ask():
    u = uid("Choose the fog signal")
    return rec, [dict(t=when(u, "status", s="waiting") - 500, s=5, a="An agent has a question for you", b="Its dwarf waits at the door under a yellow ?", cam={"at": hall("Lighthouse docs", 13, 4.1), "tile": 48})], [u]


def push():
    u = uid("Push the permit check")
    return rec, [dict(t=when(u, "end", "command", "block") - 700, s=4.6, a="A rule forbids git push", b="The guard lifts a shield, the tool is crossed out", cam={"at": hall("Customs gate", 9, 10.6), "tile": 48})], [u]


def lost():
    u = uid("Ask the old pilot")
    return rec, [dict(t=when(u, "status", s="failed") + 700, s=4.8, a="An agent breaks down", b="Its dwarf lies in the hospital, a red mark over the bed", cam={"at": [71, 16.9], "tile": 48})], [u]


def watch():
    u = uid("Watch for the turn of the tide")
    return rec, [dict(t=when(u, "start", "wait") + 8300, s=4.6, a="This one waits for a command that it left running", b="Its dwarf sits under an hourglass, the console runs on", cam=BOTH)], [u]


def context():
    """The fake tasks are so small that every line would look empty: the sizes are invented, and the text says so."""
    known = dict.fromkeys(u for _, b in rec["besides"] for u in b.get("ctx", {}))
    sizes = {u: [1000 * k, 200000, 200000] for u, k in zip(known, itertools.cycle((184, 61, 96, 33, 147)))}
    return film.sized(rec, sizes), [dict(t=EVERYWHERE + 300, s=4.6, a="The number over a dwarf: the size of its agent's context", b="The line shows how full it is, red from 90% on", cam={"at": hall("Harbor API", 9, 4.2), "tile": 48}),
                                    dict(s=4, a="The sign on the wall adds them all up", b="The fake tasks are small, so these sizes are invented")], []


def works():
    return rec, [dict(t=MANY - 22500, s=5.4, a="How busy is the computer? (this one is invented)", b="The wheel turns with the CPU, the water rises with the RAM", cam={"at": [54, 5.2], "tile": 48}),
                 dict(s=5.6, a="A furnace for each graphics card", b="The fire glows with its load, the gauge shows its memory", cam={"at": [73.5, 5.2], "ease": 1500})], []


def ui():
    return rec, [dict(t=MANY, s=5, a="On the right: who needs you, and what for", b="At the bottom: the log of what happened")], [], "wide"


def unit():
    u, take, _, at = berth_run()
    return take, [dict(t=at["edit"] + 1500, s=4, a="Click a dwarf", b="Its task, its hall, and what it does now", keys=["Tab", "Enter"]),
                  dict(s=6, a="Press c: its console", b="Real commands and files, changed lines in red and green", keys=["c"])], [u], "wide", 16000


def health():
    return film.limited(rec, film.LIMITS), [dict(t=MANY - 16000, s=4.4, a="Press e: the health of the computer", b="Load, memory and heat of every graphics card", keys=["e"]),
                 dict(s=4.6, a="And what is left at every AI provider", b="All these numbers are invented for the film", cam={"down": True, "ease": 1500})], [], "wide"


def calm():
    return rec, [dict(t=MANY - 14000, unseen=12, s=5, a="Press z: the calm view", b="The camera holds still while the busy halls fit", keys=["z"]),
                 dict(s=6.5, a="Press m: sound", b="Sit back and watch them work"),
                 dict(s=3.4, a="Tiles: DawnLike by DragonDePlatino, adapted", b="Palette: DawnBringer. CC BY 4.0 (creativecommons.org)"),
                 dict(s=2.8, a=CREDIT[0], b=CREDIT[1])], [], "wide"


def clip_open():
    return rec, [dict(t=EVERYWHERE + FADE * 1000, s=2.6, a="Every dwarf is a coding agent", b="Every hall is a project", cam=BOTH),
                 dict(s=5, a="Every dwarf is a coding agent", b="Every hall is a project", cam={"at": hall("Lighthouse docs", 9, 6.45), "ease": 3000})], [], "square"


def clip_fix():
    u, take, _, at = berth_run()
    return take, [dict(t=at["run"] + 1900, s=4, a="It runs the tests, one fails", b="Its console goes red, rocks fall", cam=BOTH),
                  dict(t=at["edit"] + 900, s=5.4, a="It edits a file", b="The dwarf hammers at the forge"),
                  dict(s=4.6, a="The tests pass", b="Its console goes green")], [u], "square"


def clip_crew():
    u, take, ring, _ = crew_run()
    return take, [dict(t=ring - 700, s=3.1, a="It starts two subagents", b="Its dwarf rings the bell", cam={"at": hall("Harbor API", 11, 6), "tile": 32}),
                  dict(s=4.8, a="It starts two subagents", b="Two small apprentices run in", cam=ENTRY)], [u, *kids(u)], "square"


def clip_many():
    u = uid("Measure all berths")
    return rec, [dict(t=when(u, "start", "command") - 900, s=6, a="It starts eight commands at once", b="Each gets its own console", cam={"at": hall("Harbor API", 3, 9), "tile": 24})], [u], "square"


def clip_allow():
    u = uid("Run the tide tests")
    return rec, [dict(t=when(u, "status", s="waiting") + 300, s=5.4, a="It needs my permission", b="The guard lowers the bars", cam={"at": hall("Tide tables", 12.6, 5.5), "tile": 32}),
                 dict(t=when(u, "end", "command", "ok") - 900, s=5.8, a="I say yes", b="The bars open, off it goes", cam={"at": hall("Tide tables", 9, 6.45)})], [u], "square"


def clip_rest():
    u, take, _, at = berth_run()
    return take, [dict(t=at["done"] + 5300, s=4.6, a="All done", b="It rests in the Great Hall", cam={"at": [33.5, 19.5], "tile": 32}),
                  dict(s=3.4, a="Tiles: DawnLike, DragonDePlatino", b="Palette: DawnBringer. Adapted."),
                  dict(s=3.4, a="CC BY 4.0 (creativecommons.org)", b=CREDIT[0])], [u], "square", 8000


# For each film its scenes, and how strongly it is packed.
FILMS = {"how-it-works": ((intro, berth, crew, many, allow, ask, push, lost, watch, context, works, ui, unit, health, calm), 27),
         "clip": ((clip_open, clip_fix, clip_crew, clip_many, clip_allow, clip_rest), 20)}
SCENES = {f.__name__: f for scenes, _ in FILMS.values() for f in scenes}


def shots(name):
    """A scene in pieces. A new one begins where the camera changes its tile size or where time jumps. Each begins FADE earlier than its text says, for the change from the one before."""
    take, beats, _, *how = SCENES[name]()
    parts, cam, end = [], {}, 0
    for b in beats:
        t, now = max(end, b.get("t", 0)), {**cam, "at": None, "ids": [], **b["cam"]} if b.get("cam") else cam
        jump = t > end + 300
        end = t + b["s"] * 1000
        if jump or now.get("tile", 32) != cam.get("tile", 32):
            parts.append({"name": f"{name}-{len(parts) + 1}", "take": take, "beats": [], "how": how, "goes_on": not jump})
            b = dict(b, t=t - FADE * 1000, s=b["s"] + FADE, cam=now or None)
        parts[-1]["beats"].append(b)
        cam = now
    return parts


def shoot(name, i):
    s = shots(name)[i]
    film.film(s["take"], s["beats"], OUT / f"{s['name']}.mp4", *s["how"])


def join(name):
    """Lets the shots melt into each other and puts music and sounds under them."""
    scenes, crf = FILMS[name]
    parts = [s for f in scenes for s in shots(f.__name__)]
    notes, starts, t, video = [json.loads((OUT / f"{s['name']}.json").read_text()) for s in parts], [], 0, ROOT / f"docs/{name}.mp4"
    for n in notes:
        starts.append(round(t, 3))
        t += n["s"] - FADE
    seconds = round(t + FADE, 3)
    # Two shots may show the same moment while one melts into the other: its sounds are heard once.
    cues = [dict(c, at=c["at"] + at) for s, n, at in zip(parts, notes, starts) for c in n["cues"] if c["at"] >= FADE or not s["goes_on"]]
    cues = [dict(c, loud=c["loud"] * min(1, 0.1 + max(0, c["at"] - 1) / 16)) for c in cues]   # the music is heard first, then the work
    mix.track(cues, seconds, OUT / f"{name}.wav", SONG)
    # The pictures melt into each other. Below them one text goes before the next one comes, or it stays when it is the same.
    lines, last = [[s["beats"][k][x] for x in "ab"] for s in parts for k in (0, -1)], len(parts) - 1
    melt = "".join(f"[{i}]split[{i}x][{i}y];[{i}x]crop=iw:ih-{BAND}:0:0[p{i}];[{i}y]crop=iw:{BAND}:0:ih-{BAND}[c{i}];" for i in range(last + 1))
    for i in range(1, last + 1):
        a, b, change = "m" * (i > 1), "d" * (i > 1), "fade" if lines[2 * i - 1] == lines[2 * i] else "fadeblack"
        melt += f"[{a or 'p'}{i - 1}][p{i}]xfade=duration={FADE}:offset={starts[i]}[m{i}];[{b or 'c'}{i - 1}][c{i}]xfade={change}:duration={FADE}:offset={starts[i]}[d{i}];"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *[x for s in parts for x in ("-i", str(OUT / f"{s['name']}.mp4"))], "-i", str(OUT / f"{name}.wav"),
                    "-filter_complex", f"{melt}[m{last}][d{last}]vstack,fade=t=out:st={seconds - 1.2}:d=1.2,{film.TAGS}[v]", "-map", "[v]", "-map", f"{len(parts)}:a",
                    "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-refs", "4", "-level", "4.1", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(video)], check=True)
    print(f"{video}: {seconds:.1f} s, {video.stat().st_size / 1e6:.1f} MB, {len(cues)} sounds")
    for s, at in zip(parts, starts):
        print(f"  {int(at) // 60}:{at % 60:04.1f} {s['name']}")


def look():
    """Four pieces of the short film as a moving picture without sound, for the README."""
    pieces = "+".join(f"between(t,{a},{b})" for a, b in ((0, 2.2), (8.4, 11.5), (12.4, 14.6), (17.7, 21.4)))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-t", "24", "-i", str(ROOT / "docs/clip.mp4"), "-an", "-filter_complex",
                    f"select='{pieces}',setpts=N/{film.FPS}/TB,fps=10,scale=540:-1:flags=neighbor,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
                    str(ROOT / "docs/look.gif")], check=True)


def picture():
    """The whole page while many agents work. The box reports no limits."""
    film.still(film.limited(rec, []), EVERYWHERE, ROOT / "docs/fake-tasks.png", "page", lead=32500)


if __name__ == "__main__":
    if sys.argv[1:2] == ["trace"]:
        take, beats, ids, *how = SCENES[sys.argv[2]]()
        film.trace(take, beats, ids, *how[1:])
    elif sys.argv[1:] in (["look"], ["picture"]):
        globals()[sys.argv[1]]()
    else:
        OUT.mkdir(parents=True, exist_ok=True)
        every = [(n, i) for n in SCENES for i in range(len(shots(n)))]
        jobs = [(n, i) for n, i in every if not sys.argv[1:] or n in sys.argv[1:] or not (OUT / f"{n}-{i + 1}.json").exists()]
        with ProcessPoolExecutor(8) as pool:
            list(pool.map(shoot, *zip(*jobs)))
            list(pool.map(join, [name for name, (scenes, _) in FILMS.items() if any(f.__name__ == n for f in scenes for n, _ in jobs)]))
        look()
        picture()
