#!/usr/bin/env python3
"""Runs the game against a real T3 Code, the released one in the box. Its agents do the fake tasks of sandbox/tasks.py with a local AI, and the user's hand answers them in T3's own page.
The local AI now and then skips what it was told to do; such a task is started again, at most three times.
Start the box first: python3 sandbox/box.py up && python3 sandbox/tasks.py setup. Close a game that is open on the box's data: it keeps the database open.
It takes 2 to 15 minutes, depending on the local AI. To run one part alone: original.py work, or original.py restart"""
import json, os, re, socket, sqlite3, subprocess, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sandbox"))
import box, tasks
from hand import Hand

PATIENCE = 1800   # seconds for one step of a task: a local AI that is busy with other work can need more than ten minutes
T3_WORDS = {"completed": "done", "idle": "done", "failed": "failed", "interrupted": "stopped", "cancelled": "stopped", "queued": "queued",
            "preparing": "working", "starting": "working", "running": "working", "waiting": "working"}
REST = ("done", "failed", "stopped")
# The page is watched from inside, five times a second, so that nothing short is missed.
WATCH = """() => { window.past = {}; window.said = new Set(); setInterval(() => { const d = window.fort.debug(); d.log.forEach(x => said.add(x));
  for (const u of d.units) (past[u.id] ??= new Set()).add([u.name, u.status, u.bubble, u.inst, u.room && u.room.kind, u.room && u.room.project].join("|")); }, 200); }"""
bad = []


def check(ok, name, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail != "" else ""), flush=True)
    if not ok:
        bad.append(name)


def until(test, seconds):
    end = time.time() + seconds
    while not (found := test()) and time.time() < end:
        time.sleep(.5)
    return found


class Game:
    """The game's server on the box's data. As in its service, it cannot write there."""

    def __init__(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        self.base, self.state, self.past, self.said = f"http://127.0.0.1:{port}/", {}, {}, []
        env = {k: v for k, v in os.environ.items() if k not in ("T3_URL", "T3_USERDATA")} | {"T3CODE_HOME": str(box.HOME / ".t3")}
        # with process numbers of its own, so that it ends with the test even after it has started itself anew
        self.process = subprocess.Popen(["bwrap", "--unshare-pid", "--dev-bind", "/", "/", "--proc", "/proc", "--ro-bind", str(box.DATA), str(box.DATA), "--die-with-parent", sys.executable, str(ROOT / "server.py"), "--port", str(port)],
                                        env=env, stdout=subprocess.DEVNULL)
        if not until(self.answers, 10):
            raise SystemExit("the game's server did not start")

    def get(self, path):
        return json.load(urllib.request.urlopen(self.base + path, timeout=5))

    def answers(self):
        try:
            return self.get("api/state")
        except OSError:
            return None

    def open(self, browser):
        self.page, self.errors, self.outside = browser.new_context(viewport={"width": 1500, "height": 950}).new_page(), [], []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.on("request", lambda r: self.outside.append(r.url) if not r.url.startswith((self.base, "data:", "blob:")) else None)
        self.page.goto(self.base)
        self.page.wait_for_function("() => window.fort && window.fort.debug().halls.length")
        self.page.evaluate(WATCH)
        self.look()

    def look(self):
        """What the server and the page show now. False while the server starts itself anew."""
        try:
            self.state = self.get("api/state")
        except OSError:
            return False
        seen = self.page.evaluate("() => ({past: Object.fromEntries(Object.entries(past).map(([k, v]) => [k, [...v]])), said: [...said]})")
        self.past, self.said = {k: [row.split("|") for row in v] for k, v in seen["past"].items()}, seen["said"]
        return True

    def stop(self):
        self.process.kill(); self.process.wait()


class Thread:
    """One fake task as the game's server and page show it."""

    def __init__(self, game, name):
        self.game, self.id = game, tasks.start(name)

    @property
    def unit(self):
        return next((u for u in self.game.state["units"] if u["id"] == self.id), {})

    def is_(self, status):
        return self.unit.get("status") == status

    def stood(self, *want):
        """The page has shown the dwarf like this: status, bubble, instrument, kind of room, project."""
        return any(all(w in row for w in want) for row in self.game.past.get(self.id, ()))

    def told(self, *texts):
        """One announcement has said all this about the dwarf."""
        name = self.game.past[self.id][0][0] if self.id in self.game.past else "nobody"
        return any(name in line and all(text in line for text in texts) for line in self.game.said)

    def refused(self, by):
        return [b for b in self.game.state["refused"] if (b["u"], b["by"]) == (self.id, by)]

    def calls(self):
        return self.game.get("api/console?n=12&id=" + quote(self.id))[self.id]


# Each story is what happens to one task: it names what must happen next and goes on when it has.
def allowed(t, hand):
    yield "T3 asks before the command", lambda: t.unit.get("ask")
    ask = t.unit["ask"]
    check((ask["by"], ask["kind"], ask["cmd"]) == ("t3", "command", "node --test"), "allow: the game says who asks, and for which command", (ask["by"], ask["cmd"]))
    yield "the dwarf waits with a padlock at his hall's door", lambda: t.stood("waiting", "permission", "console", "door", t.unit["project"])
    check(t.told('needs you: T3 asks before'), "allow: the announcements say that T3 asks")
    hand.page.goto(t.unit["link"])
    hand.button("Approve").first.wait_for(timeout=20000)
    hand.button("More approval options").click()
    hand.page.get_by_role("menuitem").first.wait_for(timeout=5000)
    offered = [text.strip() for role in ("button", "menuitem") for text in hand.page.get_by_role(role).all_inner_texts()]
    check(set(ask["options"]) <= set(offered) and len(ask["options"]) == 4, "allow: the game's link opens the thread in T3, and T3 offers the answers that the game names", ask["options"])
    hand.approve(t.id)
    yield "the announcements say that you allowed it", lambda: t.told("may go on in", "you allowed it")
    yield "the run ends", lambda: t.is_("done")
    call = t.calls()[-1]
    check((call["in"], call["s"], t.unit["n"]["command"]) == ("node --test", "ok", 1) and "pass" in call["out"], "allow: the console holds the command and its output", (call["in"], call["s"], call["out"][:30]))


def declined(t, hand):
    yield "T3 asks before the command", lambda: t.unit.get("ask")
    hand.decline(t.id)
    yield "the refusal is yours", lambda: t.refused("user")
    yield "the guard stands before the dwarf", lambda: t.stood("block")
    yield "the run ends", lambda: t.is_("done")
    check((t.unit["blocks"], t.unit["fails"]) == (1, 0) and (t.told("You said no") or t.told("you refused it")), "decline: a refusal is told and is no failure", (t.unit["blocks"], t.unit["fails"]))


def barred(by, what, why):
    def story(t, hand):
        yield f"the call is refused by a {by}", lambda: t.refused(by)
        no = t.refused(by)[0]
        check(no["w"] == what and why in no["r"], f"{by}: the game says what was refused and why", (no["w"], no["r"]))
        yield "the guard stands before the dwarf", lambda: t.stood("block", "console")
        yield "the run ends", lambda: t.is_("done")
        check(t.unit["blocks"] >= 1 and t.calls()[0]["by"] == by, f"{by}: the console says it too")
    return story


def checked(t, hand):
    yield "the agent program asks by itself", lambda: t.unit.get("ask")
    check((t.unit["ask"]["by"], t.unit["mode"]) == ("check", "full"), "own check: the game tells it from a question of T3", (t.unit["ask"]["by"], t.unit["mode"]))
    yield "the announcements say so", lambda: t.told("The agent's own check asks before")
    hand.approve(t.id)
    yield "the announcements say that you allowed it", lambda: t.told("may go on in", "you allowed it")


def asked(t, hand):
    yield "the agent asks a question", lambda: t.unit.get("ask")
    ask = t.unit["ask"]
    check((ask["by"], ask["kind"], ask["options"]) == ("agent", "question", ["Every minute", "Every two minutes"]), "question: the game shows it with its answers", ask["options"])
    yield "the dwarf waits with a question mark at his hall's door", lambda: t.stood("waiting", "question", "door", t.unit["project"])
    hand.answer(t.id, "Every two minutes")
    yield "the answer is announced", lambda: t.told("resumes work in", "after your answer")
    yield "the run ends", lambda: t.is_("done")


def stopped(t, hand):
    yield "a long command runs", lambda: (t.unit.get("job") or {}).get("w") == "sleep"
    yield "the dwarf works at a console in the mine of his hall", lambda: t.stood("working", "console", "mine", t.unit["project"])
    lit = lambda: any(c["project"] == t.unit["project"] and c["state"] == "run" for c in t.game.page.evaluate("window.fort.debug().consoles"))
    check(until(lit, 5), "stop: the console is lit while the command runs")
    hand.stop(t.id)
    yield "the stop arrives", lambda: t.is_("stopped") and t.stood("stopped")
    check(t.unit["fails"] == 0 and not t.unit["job"], "stop: what the user stops is no failure")


def helped(t, hand):
    yield "a subagent arrives", lambda: any(u["parent"] == t.id for u in t.game.state["units"])
    yield "the announcements greet the subagent", lambda: any(x.startswith("Subagent") and t.game.past[t.id][0][0] in x for x in t.game.said)
    yield "the run ends", lambda: t.is_("done")


def insisted(t, hand):
    yield "T3 asks before the command", lambda: t.unit.get("ask")
    first = t.unit["ask"]
    check((first["by"], first["cmd"]) == ("t3", "touch stamp.txt"), "codex: the game shows the command without the shell around it", (first["by"], first["cmd"]))
    hand.approve(t.id)
    # Codex mostly tries the command in its own sandbox first and has to ask again. Now and then the local AI asks to leave the sandbox at once: then one permission is enough.
    asked = lambda: (t.unit.get("ask") or first)["t"] != first["t"]
    yield "Codex asks again, now to run it without its own sandbox, or it is finished", lambda: asked() or t.is_("done")
    times = 1 + asked()
    if times == 2:
        hand.approve(t.id)
    yield "the run ends", lambda: t.is_("done")
    check((t.unit["n"]["command"], t.unit["blocks"]) == (1, 0), f"codex: {times} of at most two permissions, one command", (t.unit["n"]["command"], t.unit["blocks"]))


def followed(t, hand):
    runs = lambda: (t.unit.get("job") or {}).get("k") == "command"
    yield "a long command runs", runs
    box.sh(f"t3 thread send {t.id} 'Then say good evening.'", 60)
    since, seen = time.time(), set()
    yield "T3 keeps a second message until the turn ends", lambda: tasks.rows("select 1 from orchestration_v2_projection_runs where thread_id=? and status='queued'", t.id)
    yield "meanwhile the dwarf goes on with his command", lambda: seen.add((t.unit["status"], runs())) or time.time() - since > 8
    check(seen == {("working", True)}, "queue: a message that waits does not make the thread look queued", seen)
    tasks.finish("long-queue")
    yield "the second message has its turn", lambda: t.unit["n"].get("order") == 2 and t.is_("done")


def kept(t, hand):
    waits = lambda: (t.unit.get("job") or {}).get("k") == "wait"
    yield "the turn ends while a command still runs in the background", waits
    check(t.is_("working") and not t.stood("done") and t3_says()[t.id] == "working", "background: a dwarf who waits for his own work is not at rest, in T3 neither", t.unit["job"]["l"])
    yield "the dwarf sits at a desk of his hall with an hourglass", lambda: t.stood("working", "clock", "desk", t.unit["project"])
    check(t.told("waits for work it left running"), "background: the announcements say what he waits for")
    tasks.finish("own-watch")
    yield "the agent goes on by itself to the end", lambda: t.is_("done")
    check(not t.unit["job"] and t.unit["n"].get("say", 0) >= 2, "background: it spoke again after the wait", t.unit["n"])


def signed(t, hand):
    unknown = lambda: tasks.rows("select 1 from orchestration_v2_projection_turn_items where thread_id=? and payload_json like '%Unknown argument%needsUserAction%'", t.id)
    yield "the agent tells T3 that only you can finish this", lambda: t.unit.get("ask") or unknown()
    if ask := t.unit.get("ask"):
        check((ask["by"], ask["kind"], ask["r"]) == ("agent", "question", "Only you can finish this task."), "sign-in: the game says that it waits for you", ask["cmd"])
        yield "the dwarf waits with a question mark at his hall's door", lambda: t.stood("waiting", "question", "door", t.unit["project"])
        hand.page.goto(t.unit["link"])
        hand.page.get_by_text("Needs you", exact=True).first.wait_for(timeout=20000)
        check(t3_says()[t.id] == "waiting", "sign-in: T3's own list of threads says the same")
    else:
        print("skip  sign-in: an old T3 Code such as 0.1.11 does not know a wait that only you can end", flush=True)
    tasks.finish("sign-in")
    yield "the agent goes on by itself to the end", lambda: t.is_("done")


def entrusted(t, hand):
    yield "the agent asks for a secret", lambda: t.unit.get("ask")
    ask = t.unit["ask"]
    check((ask["kind"], ask["l"], ask["r"]) == ("secret", "Port key", "A made-up word will do."), "secret: the game says what it is for", ask["l"])
    yield "the dwarf waits with a padlock at his hall's door", lambda: t.stood("waiting", "permission", "door", t.unit["project"])
    hand.key(t.id, "kelp-4417")
    yield "the run ends", lambda: t.is_("done")
    check("kelp-4417" not in json.dumps([t.calls(), t.game.state, t.game.said]), "secret: the game never shows it")


def lost(t, hand):
    yield "the run fails", lambda: t.is_("failed")
    yield "the dwarf lies in the hospital", lambda: t.stood("failed", "infirmary")


def toured(name):
    def story(t, hand):
        def ended():
            calls = t.calls() if t.is_("done") else []
            return {"console", "hammer"} <= {c["x"] for c in calls} and {"ok", "fail"} <= {c["s"] for c in calls}
        yield f"{name} ends its run after commands that work, one that fails, and an edit", ended
    return story


STORIES = {"allow-claude": allowed, "refuse-claude": declined, "allow-codex": insisted, "refuse-codex": declined,
           "gate-publish": barred("hook", "npm publish", "publishing is not allowed"), "gate-letter": barred("hook", "cat sealed-letter.txt", "sealed letters stay closed"), "gate-push": barred("rule", "git push", "denied"),
           "gate-release": checked, "ask-fog": asked, "port-key": entrusted, "sign-in": signed, "own-watch": kept, "long-queue": followed, "long-watch": stopped,
           "helper": helped, "lost-model": lost, "tour-codex": toured("codex"), "tour-opencode": toured("opencode")}


def t3_says():
    """The status of every thread of the last hours in T3's own words, turned into the game's."""
    out = box.sh("for p in ~/projects/*; do t3 thread list --project $p --json 2>/dev/null; echo; done", 60)
    yours = {tid for tid, in tasks.rows("select thread_id from orchestration_v2_projection_provider_threads p, json_each(p.payload_json,'$.pendingBackgroundTasks') where json_extract(value,'$.needsUserAction')")}
    pending = {tid for tid, in tasks.rows("select thread_id from orchestration_v2_projection_runtime_requests where status='pending' and kind!='auth_refresh'")}
    decoder, at, found = json.JSONDecoder(), 0, {}
    while m := re.compile(r"\s*(?=[\[{])").match(out, at):
        page, at = decoder.raw_decode(out, m.end())
        for row in page if isinstance(page, list) else page["threads"]:
            # T3's list says "waiting" for two things: a wait for the user, and one for the agent's own work. Old versions such as 0.1.11 do not say which
            asks = row.get("waitingForInput", row["threadId"] in pending) or row["status"] == "waiting" and row["threadId"] in yours
            if asks or time.time() - datetime.fromisoformat(row["updatedAt"]).timestamp() < 11 * 3600:   # the game leaves out who rests for 12 hours
                found[row["threadId"]] = "waiting" if asks else T3_WORDS.get(row["status"], row["status"])
    return found


def differ(wanted, shown):
    """The threads that the game shows otherwise than wanted. It leaves out who has rested longest when more than 60 rest."""
    return [(st, shown.get(tid)) for tid, st in wanted.items() if shown.get(tid) != st and not (tid not in shown and st in REST and len(shown) >= 60)]


def statuses(game):
    return {u["id"]: u["status"] for u in game.get("api/state")["units"]}


def agree(game):
    """Threads whose status differs between T3 and the game. Agents go on between the two looks, so it takes a few tries."""
    def off():
        real = t3_says()
        wrong[:], count[:] = differ(real, statuses(game)), [len(real)]
        return real and not wrong
    wrong, count = [], []
    check(until(off, 20), "every thread has the status that T3 gives it", f"{count[0] - len(wrong)} of {count[0]} {wrong[:4]}")


def measured(game):
    """The size of every context is the one that T3 has counted. It leaves out who still works, because the number grows between the two looks."""
    kept = {tid: used for tid, used in tasks.rows("select thread_id, json_extract(payload_json,'$.tokenUsage.usedTokens') from orchestration_v2_projection_provider_turns order by rowid") if used}
    shown = {u["id"]: (u["ctx"] or [None])[0] for u in game.get("api/state")["units"] if u["status"] != "working"}
    off = [(tid, kept.get(tid), size) for tid, size in shown.items() if size != kept.get(tid)]
    check(shown and not off and sum(map(bool, shown.values())) > len(shown) / 2, "every dwarf's context has the size that T3 counted", off[:4] or sorted(filter(None, shown.values()))[-4:])


def work(browser):
    game = Game()
    try:
        game.open(browser)
        hand = Hand(browser)
        box.sh("for p in ~/projects/*; do git -C $p reset -q --hard; git -C $p clean -qfd; done", 30)
        with ThreadPoolExecutor(4) as pool:
            threads = dict(zip(STORIES, pool.map(lambda name: Thread(game, name), STORIES)))
        stories = {name: STORIES[name](t, hand) for name, t in threads.items()}
        steps, since, tries = {name: next(s) for name, s in stories.items()}, dict.fromkeys(stories, time.time()), dict.fromkeys(stories, 1)
        while steps:
            game.look()
            for name, (what, test) in list(steps.items()):
                late = time.time() - since[name]
                try:
                    if test():
                        print(f"ok    {name}: {what}  [{late:.0f} s]", flush=True)
                        steps[name], since[name] = next(stories[name]), time.time()
                    elif late > 5 and threads[name].is_("done") and tries[name] < 4:
                        print(f"again {name}: the agent ended without this: {what}", flush=True)
                        threads[name], tries[name], since[name] = Thread(game, name), tries[name] + 1, time.time()
                        stories[name] = STORIES[name](threads[name], hand)
                        steps[name] = next(stories[name])
                    elif late > PATIENCE:
                        check(False, f"{name}: {what}", threads[name].unit.get("status")); del steps[name]
                except StopIteration:
                    del steps[name]
                except Exception as e:   # one broken story must not end the others
                    check(False, f"{name}: {what}", f"{type(e).__name__}: {e}"); steps.pop(name, None)
            time.sleep(.4)
        agree(game)
        measured(game)
        ids, past = {t.id for t in threads.values()}, game.get("api/history?day=" + time.strftime("%Y-%m-%d"))
        game.page.keyboard.press("b"); time.sleep(1)
        book = game.page.inner_text("body").lower().partition("refused lately")[2]
        five = [f"{game.past[b['u']][0][0]} {b['w']}" for b in game.get("api/state")["refused"] if b["u"] in ids]
        check(len(five) == 5 and all(line.lower() in " ".join(book.split()) for line in five), "the page of permissions lists the five refusals", five)
        told = sorted((past["units"][e[1]]["title"], e[5]) for e in past["events"] if e[3] == "block" and past["units"][e[1]]["id"] in ids)
        now = sorted((b["title"], b["by"]) for b in game.get("api/state")["refused"] if b["u"] in ids)
        check(told == now and len({by for _, by in now}) == 3, "the replay of the day holds the same refusals", told)
        check(ids <= {u["id"] for u in past["units"]}, "the replay holds every thread")
        check(not game.errors and not game.outside, "no script errors, no outside requests", (game.errors + game.outside)[:3])
    finally:
        game.stop()


def soon(game, name, test, seconds=60):
    """Look at the game until the test holds."""
    since = time.time()
    check(until(lambda: game.look() and test(), seconds), name, f"{time.time() - since:.0f} s")


def begun(game, wanted):
    """Start fake tasks and wait until each agent is where it is wanted. The local AI skips a step now and then: then the task is started again."""
    threads, end = {name: Thread(game, name) for name in wanted}, time.time() + PATIENCE
    while time.time() < end and not all(t.unit and wanted[name](t) for name, t in threads.items()):
        time.sleep(.5)
        for name, t in list(threads.items()) if game.look() else ():
            if t.is_("done"):
                print(f"again {name}: the agent ended too early", flush=True)
                threads[name] = Thread(game, name)
    return threads.values()


def restart(browser):
    """T3 stops in the middle of work and starts again under the game. Then the game starts while T3 is closed, and T3 starts after it."""
    game = Game()
    try:
        game.open(browser)
        waits, runs = lambda t: t.is_("waiting"), lambda t: (t.unit["job"] or {}).get("w") == "sleep"
        asks, held, busy = begun(game, {"wait-question": waits, "wait-allow": waits, "long-watch": runs})
        soon(game, "a question and a permission wait, and a long command runs", lambda: waits(asks) and waits(held) and runs(busy), 5)
        box.down()
        soon(game, "T3 stops: the permission and the command end, the question stays open", lambda: [t.unit["status"] for t in (asks, held, busy)] == ["waiting", "stopped", "stopped"])
        check(not busy.unit["job"] and asks.unit["ask"]["options"] == ["Heron", "Curlew"], "nobody works any more, and the question is still there with its answers")
        box.up()
        agree(game)
        hand = Hand(browser)
        hand.answer(asks.id, "Heron")
        soon(game, "T3 runs again: the old question is answered, and the agent goes on to the end", lambda: asks.told("resumes work in", "after your answer") and asks.is_("done"), PATIENCE)
        agree(game)
        check(not game.errors, "no script errors while T3 was away", game.errors[:3])
        soon(game, "the agent whose command was cut off gets a new turn from T3 by itself", lambda: runs(busy) or busy.is_("done"), PATIENCE)
        if runs(busy):   # he has begun the long command again
            hand.stop(busy.id)
        soon(game, "nobody works any more", lambda: not any(u["status"] in ("working", "queued") for u in game.state["units"]))
        last, database = statuses(game), f"{box.USERDATA}/statev2.sqlite"
    finally:
        game.stop()
    for how in ("its log left behind", "its log folded in"):   # T3 folds its write-ahead log into the database, unless a reader such as the game has it open
        reader = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
        if how == "its log left behind":
            reader.execute("SELECT count(*) FROM sqlite_master").fetchone()
        box.down()
        reader.close()
        check(Path(database + "-wal").exists() == (how == "its log left behind"), f"T3 is closed, {how}")
        game = Game()
        try:
            game.open(browser)
            wrong = differ(last, statuses(game))
            check(not wrong, "the game starts and shows every thread as before", f"{len(last) - len(wrong)} of {len(last)} {wrong[:4]}")
            box.up()
            new = Thread(game, "plan-opencode")
            soon(game, "T3 starts under it: a new thread arrives in the game and in the open page", lambda: new.unit and new.id in game.past)
            soon(game, "and works to its end", lambda: new.is_("done"), PATIENCE)
            agree(game)
            broken = [e for e in game.errors if "ERR_CONNECTION" not in e]   # the server starts itself anew when T3 comes back
            check(not broken, "no script errors", broken[:3])
        finally:
            game.stop()


if __name__ == "__main__":
    if not box.answers():
        sys.exit(__doc__)
    with sync_playwright() as p:
        for part in (work, restart):
            if sys.argv[1:] in ([], [part.__name__]):
                t0 = time.time()
                part(p.chromium.launch())
                print(f"== {part.__name__}, {time.time() - t0:.0f} s", flush=True)
    print("FAILED: " + ", ".join(bad) if bad else "PASS")
    sys.exit(bool(bad))
