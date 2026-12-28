#!/usr/bin/env python3
"""record.py FILE [TASK …]    write down everything the game's page gets while agents do the fake tasks in the box: a new take, FILE is a .jsonl.gz
It starts from an empty box: the box's threads are thrown away. Everything takes about eight minutes. With names only those tasks run, one after the other."""
import gzip, json, os, subprocess, sys, threading, time, urllib.parse, urllib.request
from pathlib import Path

BOX = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BOX))
import tasks

BASE, T0, REST = "http://127.0.0.1:18470/", time.time(), ("done", "failed", "stopped")
HANDS = {"allow-claude": ("approve",), "ask-fog": ("answer", "Every two minutes")}
SLOW = "Do these steps one at a time. Before each step write a paragraph of about 70 words: what you know now, what you will do next, and why. "
tasks.TASKS["berth-claude"]["prompt"] = tasks.TASKS["berth-claude"]["prompt"].replace("Do these steps one at a time. ", SLOW)
tasks.TASKS["crew"] = tasks.task("harbor-api", "claudeAgent", "Check the harbor papers",
    "Use the Agent tool two times in one message, both with subagent_type general-purpose and run_in_background false. "
    "The first one: description 'Count the fee lines', prompt '" + SLOW + "1. Read fees.py with the Read tool. 2. Use the Bash tool to run `wc -l fees.py`, with nothing after the file name. 3. Reply with the number.' "
    "The second one: description 'Tidy the read-me file', prompt '" + SLOW + "1. Read README.md with the Read tool. 2. Use the Edit tool on README.md: change the word harbor to port in one place. 3. Reply done.' "
    "After both have answered, reply with one line that says what they did.")
mine, stop = {}, threading.Event()


def say(*words):
    print(f"{time.time() - T0:6.1f}", *words, flush=True)


def get(path):
    return json.load(urllib.request.urlopen(BASE + path, timeout=6))


def record(out):
    def put(kind, data, **more):
        data.pop("machine", None)   # the films show an invented computer, not yours
        out.write(json.dumps({"at": int(time.time() * 1000), "kind": kind, **more, "data": data}, separators=(",", ":"), ensure_ascii=False) + "\n")
    s, n = get("api/state"), 0
    put("state", s)
    cursor, shown = s["cursor"], None
    while not stop.wait(.2):
        n += 1
        try:
            e = get(f"api/events?after={cursor}")
            besides = e.get("cmds"), e.get("ctx")   # the running commands and the sizes of the contexts change without an event too
            if e.get("events") or besides != shown:
                put("events", e)
            shown = besides
            cursor = e.get("cursor", cursor)
            if n % 15 == 0:
                s = get("api/state")
                put("state", s)
            if n % 6 == 0:
                busy = [u["id"] for u in s["units"] if u["status"] in ("working", "waiting") or u["id"] in mine.values()][:12]
                if busy:
                    put("console", get("api/console?" + urllib.parse.urlencode([("id", b) for b in busy] + [("n", 6)])))
            if n % 15 == 7:
                for uid in list(mine.values())[-6:]:
                    put("unit", get("api/unit?id=" + urllib.parse.quote(uid)), id=uid)
        except OSError as e:
            say("recorder:", e)


def start(name):
    mine[name] = tasks.start(name)
    say("start", name)


def until(want, *names, limit=150):
    end, left = time.time() + limit, set(names)
    while left and time.time() < end:
        time.sleep(1)
        now = {u["id"]: u["status"] for u in get("api/state")["units"]}
        for n in [n for n in left if now.get(mine[n]) in want]:
            left.discard(n)
            say(n, now[mine[n]])
    if left:
        say("NOT", want, left)


def scene(name, rest=7):
    start(name)
    if name in HANDS:
        until(("waiting",), name)
        time.sleep(8)
        what, *more = HANDS[name]
        done = subprocess.run([sys.executable, str(BOX / "hand.py"), what, mine[name], *more], capture_output=True, text=True, timeout=90)
        say(what, name, "ok" if done.returncode == 0 else done.stderr[-300:])
    until(REST, name)
    time.sleep(rest)


def play(names):
    if names:
        return [scene(n) for n in names]
    scene("berth-claude", 14)
    scene("crew", 10)
    scene("measure-berths")
    for n in ("allow-claude", "ask-fog", "gate-push", "lost-model"):
        scene(n)
    start("own-watch")
    time.sleep(34)
    tasks.finish("own-watch")
    until(REST, "own-watch", limit=60)
    time.sleep(5)
    for n in ("long-watch", "tour-codex", "wait-allow", "measure-berths", "crew", "wait-question", "gate-publish", "berth-claude", "tour-opencode", "sign-in", "edit-lamp"):   # all at once
        start(n)
    time.sleep(80)


def box(script, *what):
    subprocess.run([sys.executable, str(BOX / script), *what], check=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        get("api/state")
        sys.exit("A game already runs on the box's data: end sandbox/play.sh first.")
    except OSError:
        pass
    box("box.py", "wipe")
    box("box.py", "up")
    box("tasks.py", "setup")
    env = {k: v for k, v in os.environ.items() if k not in ("T3_URL", "T3_USERDATA")} | {"T3CODE_HOME": str(BOX / "data/home/.t3")}
    game = subprocess.Popen([sys.executable, "server.py", "--port", "18470"], cwd=BOX.parent, env=env)
    try:
        for _ in range(40):
            try:
                get("api/state")
                break
            except OSError:
                time.sleep(1)
        if not sys.argv[2:]:   # a little history first, so that the Great Hall is not empty
            for n in ("tour-opencode", "gate-letter", "plan-codex", "night-round", "tour-claude", "gate-publish"):
                start(n)
            until(REST, *mine, limit=200)
            mine.clear()
        with gzip.open(sys.argv[1], "wt") as out:
            recorder = threading.Thread(target=record, args=(out,))
            recorder.start()
            say("recording")
            try:
                time.sleep(4)
                play(sys.argv[2:])
            finally:
                stop.set()
                recorder.join()
        say("end", sys.argv[1])
    finally:
        game.terminate()
        game.wait()
        box("box.py", "down")
