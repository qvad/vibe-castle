#!/usr/bin/env python3
"""Acceptance check of the game in a real browser against the demo server. Screenshots go to out/.
The parts run side by side, each with its own server and browser. Only some of them: check.py replay calm
Parts in STAGED get a demo world that stands still and moves only when the check moves it."""
import collections, functools, io, itertools, json, os, re, socket, sqlite3, subprocess, sys, threading, time, types, urllib.request, wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
sys.path.insert(0, str(ROOT))
import demo, server
from machine import gpu
from feed import now, program
from instruments import instrument
ROOMS = {"command": {"mine"}, "edit": {"forge"}, "read": {"library"}, "search": {"library"}, "think": {"desk"}, "tool": {"levers"},
         "recruit": {"bell"}, "sleep": {"bed"}, "store": {"stockpile"}}
bad = []


def check(ok, name, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail != "" else ""), flush=True)
    if not ok:
        bad.append(name)


class Game:
    """One demo server and the pages opened on it."""

    def __init__(self, browser, staged=False):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); self.port = s.getsockname()[1]
        self.browser, self.base, self.errors, self.outside = browser, f"http://127.0.0.1:{self.port}/", [], []
        self.stage() if staged else self.serve()

    def stage(self):
        self.feed, server.Handler.machine = demo.DemoFeed(), demo.DemoMachine()
        server.Handler.feed = self.feed
        self.web = server.Server(("127.0.0.1", self.port), server.Handler)
        threading.Thread(target=self.web.serve_forever, daemon=True).start()

    def computer(self, reading):
        """From now on the server tells this of the computer."""
        server.Handler.machine = types.SimpleNamespace(shown=lambda: reading)

    def working(self):
        return [u["id"] for u in self.state()["units"] if u["status"] == "working" and u["title"] != "Count the lighthouse keepers"]

    def begin(self, uid, tool, given=None, label=None):
        """An agent of the stage begins a call; the returned function ends it."""
        ty, name, text, cmd = tool
        cmd = given or cmd
        x, kind, w = instrument(ty, name)
        with self.feed.lock:
            self.feed.begin(uid, now(), {"ty": ty, "x": x, "kind": "recruit" if name == "Agent" else kind, "w": program(cmd) if x == "console" else w, "l": label or text, "in": cmd})
            key = self.feed.busy(uid)

        def end(result="ok", by="", why=""):
            with self.feed.lock:
                call = self.feed.open[key].get("call", {})
                call.update(s=result, d=now() - self.feed.open[key]["t"], **({"by": by, "r": why} if by else {}))
                self.feed.end(key, now(), result, by, why)
        return end

    def serve(self):
        self.server = subprocess.Popen([sys.executable, str(ROOT / "server.py"), "--demo", "--port", str(self.port)], stdout=subprocess.DEVNULL)
        for _ in range(50):
            try:
                return self.state()
            except OSError:
                time.sleep(.1)
        raise SystemExit("server did not start")

    def stop(self):
        if hasattr(self, "web"):
            return self.web.shutdown()
        self.server.kill(); self.server.wait()

    def state(self):
        return json.load(urllib.request.urlopen(self.base + "api/state", timeout=3))

    def page(self, w=2048, h=1536, init=None, query="", **kw):
        context = self.browser.new_context(viewport={"width": w, "height": h}, **kw)
        if init:
            context.add_init_script(init)
        page = context.new_page()
        page.set_default_timeout(10000)   # a wrong name fails soon
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" and not re.search("ERR_CONNECTION|status of 503", m.text) else None)
        page.on("request", lambda r: self.outside.append(r.url) if not r.url.startswith((self.base, "data:", "blob:")) else None)
        states = []
        page.on("response", lambda r: states.append(r) if r.url.endswith("/api/state") else None)
        page.goto(self.base + query)
        page.wait_for_function("() => window.fort && window.fort.debug().units.length > 5", timeout=15000)
        self.first_state = states[0].json()  # what this page started from; the demo moves on
        return page


dbg = lambda page: page.evaluate("window.fort.debug()")
unit = lambda page, uid: next((u for u in dbg(page)["units"] if u["id"] == uid), {})
flat = lambda s: re.sub(r"\s+", " ", s).lower()
SHELL = ("command_execution", None, "Run unit tests", "python3 -m unittest discover -s tests -p 'test_*.py'")
text = lambda page: page.evaluate("document.body.innerText").lower()
texts = lambda page, css: page.evaluate("css => [...document.querySelectorAll(css)].map(e => e.innerText)", css)   # all at once: a screen is drawn anew every second


def until(test, seconds=5):
    """Wait until the test holds, and say whether it did."""
    end = time.time() + seconds
    while not (ok := test()) and time.time() < end:
        time.sleep(.1)
    return ok


def frame_ms(page, most):
    """How long the page works on one frame, taken as the middle one of 12 measurements. A busy computer makes every page slow for a moment, so a slow answer is measured again, for up to 15 s; a slow page stays slow."""
    end, ms = time.time() + 15, most
    while ms >= most and time.time() < end:
        ms = sorted((time.sleep(.15), dbg(page)["frameMs"])[1] for _ in range(12))[6]
    return ms


shown = lambda units, page: sum(u["title"].lower() in text(page) for u in units)
PHONE = {"has_touch": True, "is_mobile": True, "device_scale_factor": 2}
CUT = """ids => ids.map(id => document.getElementById(id)).filter(b => { const w = b.getBoundingClientRect();   // what of these bars is outside of them, or of the window
    return w.right > innerWidth || w.bottom > innerHeight || [...b.querySelectorAll('*')].some(e => { const r = e.getBoundingClientRect(); return r.width && (r.left < w.left || r.right > w.right || r.top < w.top || r.bottom > w.bottom); }); }).map(b => b.innerText)"""


def places(g):
    """Every dwarf stands where its agent's real work is."""
    page = g.page()
    right = total = blocked = same = 0
    wrong, seen = {}, set()
    for n in range(24):
        time.sleep(.7)
        real_units, d, t = {u["id"]: u for u in g.state()["units"]}, dbg(page), time.time() * 1000
        blocked = max(blocked, d["blocked"])
        for u in d["units"]:
            real, want = real_units.get(u["id"]), None
            if not real or real["status"] != u["status"]:
                continue
            if t - real["since"] > 4000:
                want = {"waiting": {"door"}, "failed": {"infirmary"}}.get(real["status"])
            if real["status"] == "working" and real["job"] and t - real["job"]["t"] > 3500:
                want = ROOMS.get(real["job"]["k"])
            elif real["status"] == "working" and not real["job"] and t - max(real["last"], real["since"]) > 4000:
                want = {"desk"}
            if want:
                hit = u["room"] and u["room"]["kind"] in want and (real["status"] == "failed" or u["room"]["project"] == real["project"])
                total, right, seen = total + 1, right + bool(hit), seen | want
                same += u["inst"] == (real["job"]["x"] if real["job"] else u["inst"])
                if not hit:
                    key = f"{real['status']}/{(real['job'] or {}).get('k')} at {(u['room'] or {}).get('kind')}"; wrong[key] = wrong.get(key, 0) + 1
        if n == 12:
            page.screenshot(path=OUT / "main.png")
    check(total > 25 and right / total >= .9, "dwarves are where their work is", f"{right}/{total}, places seen {len(seen)}, wrong {wrong}")
    check(same / total >= .9, "every dwarf holds the instrument of his agent's call", f"{same}/{total}")
    check(blocked == 0, "no dwarf stands in rock", blocked)
    check((ms := frame_ms(page, 8)) < 8, "frame work under 8 ms", ms)
    live, drawn = {u["id"] for u in g.state()["units"]}, {u["id"] for u in dbg(page)["units"]}
    check(len(live ^ drawn) <= 2, "every agent is on the map", f"{len(live)} real, {len(drawn)} shown")


def screens(g):
    """What the player reads, on a large screen, a laptop and a phone."""
    page = g.page()
    s = g.first_state
    small, phone = g.page(1280, 720), g.page(390, 844, **PHONE)
    d, box = dbg(phone), phone.locator("#fort-canvas").bounding_box(); cam = d["camera"]
    near = [u for u in d["units"] if u["status"] in ("working", "waiting") and 0 < (u["x"] + .5) * cam["tile"] - cam["x"] < box["width"] and 0 < (u["y"] + .5) * cam["tile"] - cam["y"] < box["height"]]
    check(near, "a phone shows somebody at work in its first view", len(near))
    check(page.evaluate("document.fonts.check('16px Fort') && [...document.fonts].some(f => /Fort/.test(f.family) && f.status === 'loaded')"), "pixel text font is loaded")
    d = dbg(page)
    active = {u["project"] for u in d["units"] if u["status"] in ("working", "waiting")}
    check(active <= set(d["halls"]) and len(d["halls"]) < len(s["projects"]), "busy projects share a compact set of halls", d["halls"])
    for name, p in (("2048", page), ("1280", small), ("390", phone)):
        check(dbg(p)["camera"]["tile"] >= 16, f"tiles are at least 16 px at the start at {name}", dbg(p)["camera"])
        check(p.evaluate("document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight + 1"), f"page itself does not scroll at {name}")
    time.sleep(3)
    busy, done = ([u for u in g.state()["units"] if u["status"] == st] for st in ("working", "done"))
    check(shown(busy, page) >= len(busy) - 1, "the Now list shows real thread titles", f"{shown(busy, page)} of {len(busy)}")
    check(shown(done, page) >= min(4, len(done)), "finished work is listed with its title", f"{shown(done, page)} of {len(done)}")
    check(all(re.search(r"limits left.*claude week\s+[█░]+\s+\d+%", p.locator("#side-list").inner_text().lower(), re.S) for p in (page, small)), "limits are in sight without scrolling")
    check(page.evaluate("(b => b.scrollHeight <= b.clientHeight)(document.getElementById('menu-body'))"), "the list of dwarves is not cut")
    check(re.search(r"quiet for 1\dm", text(page)), "a silent agent is marked as quiet")
    check(until(lambda: "thinks" in text(page), 8) and "preparing work" not in text(page), "an agent between jobs thinks")
    check(len(d["log"]) > 0 and not any(x in " ".join(dbg(page)["log"]) for x in ("undefined", "null", "NaN")), "announcements read well", d["log"][-2:])
    check("undefined" not in text(page) and "nan" not in re.findall(r"\w+", text(page)), "no broken text on screen")
    small.screenshot(path=OUT / "small.png"); phone.screenshot(path=OUT / "phone.png")
    for _ in range(3): page.keyboard.press("+")   # the compact castle can fit entirely on a large screen
    box = page.locator("#overview").bounding_box() if page.locator("#overview").count() else None
    if box:
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] * .1); time.sleep(.3)
    cam = dbg(page)["camera"]
    if box:
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] * .9); time.sleep(.3)
    check(box and dbg(page)["camera"]["y"] > cam["y"] + 100, "a click on the overview map moves the view", f"{cam['y']} to {dbg(page)['camera']['y']}")


def keys(g):
    """The keyboard works as the help says."""
    page = g.page(); time.sleep(1)
    page.keyboard.press("Space"); time.sleep(.3)
    spots = lambda d: [(u["id"], u["x"], u["y"]) for u in d["units"]]
    a = dbg(page); time.sleep(1.2); b = dbg(page)
    check(a["paused"] and spots(a) == spots(b), "Space pauses")
    page.keyboard.press("Space"); time.sleep(.3); check(not dbg(page)["paused"], "Space resumes")
    cam = dbg(page)["camera"]; page.keyboard.press("+"); time.sleep(.3); check(dbg(page)["camera"]["tile"] > cam["tile"], "+ zooms in", dbg(page)["camera"])
    cam = dbg(page)["camera"]; page.keyboard.press("ArrowRight"); time.sleep(.3); check(dbg(page)["camera"]["x"] != cam["x"], "arrows pan")
    before = dbg(page)["camera"]; page.keyboard.press("h"); time.sleep(.3); whole = dbg(page)["camera"]; page.keyboard.press("h"); time.sleep(.3)
    check(whole["tile"] < before["tile"] and dbg(page)["camera"] == before, "h shows the whole castle and h again goes back", f"{whole['tile']} px, then {dbg(page)['camera']}")
    page.keyboard.press("Tab"); page.keyboard.press("Enter"); time.sleep(.8)
    unit = next((u for u in g.state()["units"] if u["id"] == dbg(page)["selected"]), None)
    check(unit and unit["title"].lower() in text(page) and unit["model"].lower() in text(page), "Tab and Enter view a dwarf with its real title and model", unit and unit["title"])
    page.screenshot(path=OUT / "unit.png"); page.keyboard.press("Escape")
    page.keyboard.press("u"); time.sleep(.4); check(shown(g.state()["units"], page) >= 8, "u lists the units"); page.screenshot(path=OUT / "units.png"); page.keyboard.press("Escape")
    page.keyboard.press("?"); time.sleep(.4); check("mine" in text(page) and "command" in text(page), "? explains the symbols"); page.screenshot(path=OUT / "help.png"); page.keyboard.press("Escape")


def replay(g):
    """A past day runs by itself and shows nothing of today."""
    page = g.page(); time.sleep(1); before = dbg(page)["log"]
    page.keyboard.press("l"); time.sleep(.6); page.keyboard.press("Enter")
    page.wait_for_function("() => window.fort.debug().mode === 'replay'", timeout=15000); t0 = dbg(page)["time"]; time.sleep(2.2); ms = frame_ms(page, 12); d = dbg(page)
    check(not any(re.search("strike the earth|caravan|barrel", x.lower()) for x in d["log"]), "replay starts with an empty log", d["log"][:2])
    check(not re.search(r"\bweek|5-hour|5 h\b|caravan|limits", text(page)), "replay hides today's limits and caravans")
    check(any("has finished" in x for x in d["log"]) and not any("command failed" in x for x in d["log"]), "replay log tells what was finished", d["log"][-1:])
    check(page.locator("#side-list").inner_text().lower().startswith("jobs so far"), "replay counts the day's jobs")
    check(d["time"] - t0 > 600000, "replay runs a past day", f"{(d['time'] - t0) / 60000:.0f} min, {len(d['units'])} dwarves")
    check(d["blocked"] == 0, "no dwarf in rock during replay", d["blocked"]); check(ms < 12, "replay frame work under 12 ms", ms)
    page.screenshot(path=OUT / "replay.png"); page.keyboard.press("Space"); time.sleep(.3); d, then = dbg(page), {}
    past = json.load(urllib.request.urlopen(g.base + "api/history?day=" + re.search(r"replay (\d{4}-\d\d-\d\d)", text(page))[1], timeout=20))
    for t, i, kind, status, *_ in past["events"]:
        if t <= d["time"] and kind == "status":
            then[past["units"][i]["id"]] = status
    off = [(u["status"], then.get(u["id"])) for u in d["units"] if u["status"] != then.get(u["id"], "working")]
    check(d["paused"] and not off, "replayed agents have the status they had then", f"{len(d['units']) - len(off)} of {len(d['units'])}, wrong {off[:4]}")
    no, told = sum(e[3] == "block" and e[0] <= d["time"] for e in past["events"]), [x for x in d["log"] if re.search(" refuses |You said no", x)]
    check(no and len(told) == no, "the replay tells each refusal and who refused", (no, told[-1:]))
    page.keyboard.press("Space"); page.keyboard.press("Escape"); time.sleep(1.5); d = dbg(page)
    check(d["mode"] == "live" and d["log"][:len(before)] == before, "Esc returns to live with the live log")
    for w, h in ((390, 844), (360, 640), (600, 900)):
        p = g.page(w, h, **PHONE); p.locator("#menu-keys button", has_text="Past days").tap(); p.locator("#menu-body .item-btn").first.tap()
        p.wait_for_function("() => window.fort.debug().mode === 'replay'", timeout=15000); time.sleep(.3); cut = p.evaluate(CUT, ["status-bar", "replay-bar"])
        check(not cut and "replay" in p.locator("#status-bar").inner_text().lower(), f"a window of {w} px shows all of the bars of a replay", cut or p.locator("#status-bar").inner_text())
        p.screenshot(path=OUT / f"replay_{w}.png"); t = dbg(p)["time"]; p.locator(".seek-track").tap(); moved = dbg(p)["time"] - t; p.locator("#replay-bar button", has_text="Live").tap()
        check(moved > 3600000 and dbg(p)["mode"] == "live", "there a tap on the time bar and one on Live work", moved // 60000)


def loss(g):
    """The game says when the server is gone and recovers without a reload."""
    page = g.page(1280, 720)
    check(until(lambda: re.search(r"cpu \d", text(page))), "the status line tells how busy the computer is", page.locator("#status-bar").inner_text())
    phone, still = g.page(390, 844, **PHONE), g.page(1280, 720); still.keyboard.press("z"); time.sleep(5)
    line = lambda: still.locator("#calm-line").inner_text()
    g.stop(); time.sleep(3); check("connection" in text(page), "lost connection is shown")
    check(line() == "Connection lost. Trying again." and "faded" not in still.locator("#calm-line").get_attribute("class"), "the calm view says it too", line())
    check(all("connection lost" in (said := p.locator("#status-bar").inner_text().lower()) and "live" not in said for p in (page, phone)) and not phone.evaluate(CUT, ["status-bar"]), "also on a phone, and nothing says LIVE", phone.locator("#status-bar").inner_text())
    check(re.search(r"cpu \?", text(page)) and "ram" not in flat(page.locator("#status-bar").inner_text()), "and nothing old is told of the computer", page.locator("#status-bar").inner_text())
    g.serve(); time.sleep(5); check(re.search(r"cpu \d", text(page)), "the numbers come back"); check("connection lost" not in text(page) and len(dbg(page)["units"]) > 5, "recovers by itself")
    check(until(lambda: "Connection" not in line(), 3), "and the calm view tells of the dwarves again", line())


def unread(g):
    """The server answers but cannot read the data of T3 Code. The page says that instead of LIVE, and goes on by itself."""
    f = g.feed
    def broken(*_):
        raise sqlite3.OperationalError("database is locked")
    page, small, phone, wall = g.page(1280, 720), g.page(900, 700), g.page(390, 844, **PHONE), g.page(960, 540, query="?tv&quiet")
    bar, line = lambda p: flat(p.locator("#status-bar").inner_text()), lambda: wall.locator("#calm-line").inner_text()
    every = (page, small, phone)
    check(all("live" in bar(p) for p in every), "LIVE while the data comes", [bar(p) for p in every])
    f.state = f.events = broken
    check(until(lambda: "cannot read t3 code - trying again" in bar(page) and "cannot read t3 code - trying again" in bar(small) and "no t3 code data" in bar(phone), 5), "data that cannot be read is told, also in a small window and on a phone", [bar(p) for p in every])
    check(not any(re.search("live|connection", bar(p)) for p in every), "and nothing says LIVE or that the server is gone", [bar(p) for p in every])
    check(not any(p.evaluate(CUT, ["status-bar"]) for p in every), "it fits into the line", [p.evaluate(CUT, ["status-bar"]) for p in every])
    check(until(lambda: line() == "T3 Code's data cannot be read. Trying again.", 6), "a TV says it under the castle", line())
    check(wall.evaluate("(({ scrollWidth: a, clientWidth: b, scrollHeight: c, clientHeight: d }) => a <= b && c <= d)(document.getElementById('calm-line'))"), "where it can be read whole")
    page.screenshot(path=OUT / "unread.png"); phone.screenshot(path=OUT / "unread_phone.png"); wall.screenshot(path=OUT / "unread_tv.png")
    page.route("**/api/**", lambda r: r.abort("connectionrefused"))
    check(until(lambda: "connection lost" in bar(page) and "cannot read" not in bar(page), 4), "when the server goes too, that is told", bar(page))
    page.unroute("**/api/**")
    check(until(lambda: "cannot read t3 code" in bar(page) and "connection" not in bar(page), 4), "and when it is back, the data again", bar(page))
    first = g.browser.new_context(viewport={"width": 1280, "height": 720}).new_page(); first.goto(g.base)
    check(until(lambda: "cannot read t3 code" in bar(first), 5), "a page opened meanwhile says it too", bar(first))
    del f.state, f.events
    check(until(lambda: all("live" in bar(p) and "t3 code" not in bar(p) for p in (*every, first)), 5) and len(dbg(first)["units"]) > 5, "all of them go on when the data can be read again", [bar(p) for p in (*every, first)])
    check(until(lambda: "T3 Code" not in line(), 3), "the TV too", line())


def instruments(g):
    """Every tool is shown as its instrument, at the right place, with its literal name."""
    page, ids = g.page(), g.working()
    kinds = {}
    for _, ty, name, label, given in demo.TOOLS:
        kinds.setdefault(instrument(ty, name)[0], (ty, name, label, given))
    kinds["console"] = SHELL; kinds.pop("quill")
    todo, wrong, rooms = list(kinds.items()), [], []
    while todo:
        now_on, todo = list(zip(ids, todo)), todo[len(ids):]
        ends = [g.begin(uid, tool) for uid, (_, tool) in now_on]
        time.sleep(4.5)
        real, side = {u["id"]: u for u in g.state()["units"]}, flat(page.locator("#menu-body").inner_text())
        for uid, (x, tool) in now_on:
            u, job = unit(page, uid), real[uid]["job"]
            shown_plain = (job["l"] and flat(job["l"]) in side) or flat(job["w"]).replace(": ", " ") in side or flat(job["w"]) in side
            if (u.get("inst"), u.get("bubble")) != (x, x) or not shown_plain:
                wrong.append((x, u.get("inst"), u.get("bubble"), job["w"], job["l"], shown_plain))
            if x != "key" and (u["room"] or {}).get("kind") not in ROOMS[job["k"]] or (u["room"] or {}).get("project") != real[uid]["project"]:
                rooms.append((x, u["room"]))
        page.screenshot(path=OUT / f"instruments{len(todo) and 1}.png")
        for end in ends:
            end()
        time.sleep(1.2)
    check(not wrong, f"{len(kinds)} instruments are shown as themselves", wrong[:4])
    check(not rooms, "every instrument is used at its place", rooms[:4])
    check(until(lambda: unit(page, ids[0]).get("bubble") == "think"), "an agent between calls thinks", unit(page, ids[0]).get("bubble"))


def quick(g):
    """Calls that are over before the page hears of them are still seen, and a new dwarf comes in through the gate."""
    page, f, (a, b, c, d) = g.page(), g.feed, g.working()[:4]
    tools = {instrument(ty, name)[0]: (ty, name, label, given) for _, ty, name, label, given in demo.TOOLS}
    page.evaluate("""() => { window.seen = {}; setInterval(() => { for (const u of fort.debug().units) {
      const now = u.walking ? "walks" : `${(u.room || {}).kind} ${u.bubble || ""}`.trim(), s = window.seen[u.id] ??= { y: u.y, was: [] };
      if ((s.was.at(-1) || [])[0] !== now) s.was.push([now, performance.now()]); } }, 60) }""")
    was = lambda uid: [w for w, _ in page.evaluate("uid => (seen[uid] || { was: [] }).was", uid) if w != "walks"]
    rests = lambda uid: until(lambda: was(uid)[-1:] == ["great"], 15)
    gate = min(u["y"] for u in dbg(page)["units"])
    with f.lock:
        for uid in (b, d):   # as in T3: the call is open while it waits for the user
            f.start("held " + uid, uid, "command", now(), "Run the tide tests", "console", "node")
            f.status(uid, "waiting", now(), "", {"by": "t3", "kind": "command", "l": "node", "cmd": "node --test", "r": "", "t": now(), "options": demo.ALLOW})
    until(lambda: was(b)[-1:] == was(d)[-1:] == ["door permission"])
    for tool, result in ((tools["book"], "ok"), (tools["hammer"], "ok"), (SHELL, "fail"), (tools["lens"], "ok")):
        g.begin(a, tool)(result)
    g.begin(c, ("command_execution", None, "Push the branch", "git push origin main"))("block", "hook", "not from here")
    with f.lock:
        f.end("held " + b, now(), "ok"); f.end("held " + d, now(), "block", "you", "")
        for uid in (a, b, c, d):
            f.status(uid, "done", now())
        new = f.spawn(now())["id"]
    check(rests(a) and was(a)[-5:] == ["library book", "forge hammer", "mine console", "library lens", "great"], "four calls that took no time are acted out in their order, then he rests", was(a))
    check(rests(b) and was(b)[-3:] == ["door permission", "mine console", "great"], "a call you allow is seen, even when it takes no time", was(b))
    check(rests(c) and "mine block" in was(c), "a refused call is seen at the tool's place, even when the run ends at once", was(c))
    check(rests(d) and "door block" in was(d), "a call you refuse is seen at the door", was(d))
    first = page.evaluate(f"seen['{new}']")
    check(first["y"] < gate and first["was"][0][0] == "walks", "a new dwarf comes in through the gate", [gate, first["y"], first["was"][0]])
    before = [was(uid) for uid in (a, b, c, d)]
    page.keyboard.press("t"); page.keyboard.press("Escape"); time.sleep(3)
    check([was(uid) for uid in (a, b, c, d)] == before, "a whole state does not bring the events a second time", [was(uid) for uid in (a, b, c, d)])


def commands(g):
    """One dwarf can run several commands, each at its own terminal, even after he goes to rest."""
    f, uid = g.feed, g.working()[0]
    page = g.page()
    with f.lock:
        for key in ("a", "b", "c"):
            f.start(key, uid, "command", now(), key, "console", "make")
        ids = [f.open[k]["j"] for k in "abc"]
    lit = lambda p=page: {c["key"]: c["n"] for c in dbg(p)["consoles"] if c["unit"] == uid and c["state"] == "run"}
    check(until(lambda: unit(page, uid)["cmds"] == ids and len(lit()) == 3), "three calls light three screens for one dwarf", lit())
    page.reload()
    page.wait_for_function("() => window.fort && fort.debug().units.length > 5")
    check(unit(page, uid)["cmds"] == ids and set(lit()) == {f"c{i}" for i in ids}, "a reload finds the same three calls", lit())
    who = unit(page, uid)["name"]
    page.locator("#menu-body .item-btn", has_text=who).first.click(); time.sleep(.4); page.keyboard.press("Escape"); time.sleep(.3)
    con = next(c for c in dbg(page)["consoles"] if c["unit"] == uid and c["state"] == "run")
    def point(c):
        m, b = dbg(page)["camera"], page.locator("#fort-canvas").bounding_box()
        return b["x"] + (c["x"] + 1) * m["tile"] - m["x"], b["y"] + (c["y"] + .8) * m["tile"] - m["y"]
    page.mouse.move(*point(con))
    card = until(lambda: (c := dbg(page)["card"]) and c["visible"] and c["title"] == "CONSOLE" and c)
    check(card and card["lines"][0].startswith("Runs make (") and who in card["lines"][1], "the card of a lit console tells its command and its agent", card or dbg(page)["card"])
    page.mouse.click(*point(con)); time.sleep(.3)
    check(dbg(page)["selected"] == uid, "a click on a lit console selects its agent", dbg(page)["selected"])
    page.keyboard.press("Escape")
    other = until(lambda: next((c for c in dbg(page)["consoles"] if c["unit"] == uid and c["state"] == "run" and abs(unit(page, uid)["x"] - c["x"]) > 2), None))
    number = {"x": other["x"], "y": other["y"] + 1.7}   # it stands on the tile below the console
    page.mouse.move(*point(number)); time.sleep(.3)
    check(until(lambda: (c := dbg(page)["card"]) and c["visible"] and c["title"] == "CONSOLE"), "the number under a console explains the console", dbg(page)["card"])
    for _ in range(4):
        if dbg(page)["selected"]:
            page.keyboard.press("Escape"); time.sleep(.1)
    before = dbg(page)["selected"]; page.mouse.click(*point(number)); time.sleep(.3)
    check(before is None and dbg(page)["selected"] == uid, "a click on the number under a console selects its agent", (before, dbg(page)["selected"]))
    page.keyboard.press("Escape")
    with f.lock:
        for key in "abc":
            f.end(key, now(), "gone")
        f.start("held", uid, "command", now(), "Build", "console", "make")
        held = f.open["held"]["j"]
        f.held = lambda: {held}
        f.status(uid, "waiting", now(), "", {"kind": "command", "l": "Build", "by": "t3", "t": now()})
    check(until(lambda: unit(page, uid)["status"] == "waiting" and not lit()), "a command waiting for permission has no terminal")
    with f.lock:
        f.held = lambda: set()
        f.status(uid, "working", now(), "allowed")
    check(until(lambda: set(lit()) == {f"c{held}"}), "the command you allowed lights its own screen")
    with f.lock:
        f.end("held", now(), "gone")
        f.start("asked", uid, "command", now(), "Publish", "console", "npm")
        asked = f.open["asked"]
        f.held = lambda: {asked["j"]}
        f.status(uid, "waiting", now(), "", {"kind": "command", "l": "Publish", "by": "t3", "t": now()})
    late = g.page()   # it learns from the state alone that the command waits
    both, waits = (page, late), until(lambda: all(unit(p, uid)["status"] == "waiting" for p in (page, late)))
    with f.lock:
        asked["refused"], f.held = True, lambda: set()   # T3 can keep the call open for a while
        f.status(uid, "working", now(), "refused")
    back = until(lambda: all(unit(p, uid)["status"] == "working" for p in both)); time.sleep(1.5)
    check(waits and back and not any(lit(p) or unit(p, uid)["cmds"] for p in both), "a command you refused runs on no page, also not on one opened while it waited", [lit(p) for p in both])
    late.context.close()
    with f.lock:
        f.end("asked", now(), "gone")
        f.status(uid, "done", now())
        j = next(f.numbers)
        f.background_jobs[uid, j] = {"j": j, "t": now(), "w": "make", "l": "Watch the build"}
    check(until(lambda: set(lit()) == {f"c{j}"} and (unit(page, uid)["room"] or {}).get("kind") == "great"), "a background command runs while its dwarf rests")
    with f.lock:
        del f.background_jobs[uid, j]
    check(until(lambda: not lit() and not unit(page, uid)["cmds"]), "the background terminal goes dark without an event")

    results = page.evaluate("""async () => {
      const { Simulation } = await import('/sim.js'), { World } = await import('/world.js'), { lift } = await import('/stones.js');
      const world = new World(), sim = new Simulation(world), terms = world.terminals, checks = {};
      const project = {id:'p', name:'Pier', work:300000, today:50};
      const raw = {id:'a', project:'p', status:'working'}, job = j => ({j, k:'command', w:'make', t:1000+j, l:'job '+j});
      const state = {now:1100, projects:[project], units:[{...raw, job:job(3), cmds:[1,2,3].map(job)}]};
      sim.applyState(state, true);
      const u = sim.liveUnits.get('a'), at = c => !u.path.length && u.x === c.standX && u.y === c.standY;
      const [a,b,c] = [1,2,3].map(j => terms.of('c'+j));
      const end = (j,s,left) => sim.applyEvents([{...job(j),u:'a',p:'end',s,t:sim.now,d:sim.now-job(j).t,job:left && job(left)}]);
      checks['he stands at the newest of his commands'] = at(c) && new Set([a,b,c]).size === 3;
      sim.update(1.6);
      end(1,'fail',3);
      checks['only the failed terminal turns red and drops rocks while he works elsewhere'] =
        a.state === 'fail' && a.until === sim.now + 3500 && sim.flashes.length === 1 && sim.flashes[0].x === a.x + .5 && sim.flashes[0].y === a.y + .5 && at(c) && !u.acts.length;
      const stones = sim.stones, high = stones.filter(s => s.age > -1 && s.high > 1).length;
      end(3,'ok',2);
      checks['his own screen turns green and he walks to the other one'] = c.state === 'ok' && c.until === sim.now+2200 && u.path.length > 0;
      sim.update(2);
      checks['the stones lie on the floor of the mine, in front of the console and behind the dwarves'] = stones.length === 8 && high === 8
        && sim.stones.length === 8 && sim.stones.every(s => lift(s) === 0 && s.floor > a.y + 1 && s.floor < a.standY && s.x > a.x - 1 && s.x < a.x + 2);
      sim.update(1.6);
      checks['they are gone when the screen goes dark'] = !sim.stones.length;
      checks['he reached the second command and both earlier colours went out'] = at(b) && a.state === 'off' && c.state === 'off';
      end(2,'fail');
      checks['the last command fails at its own screen'] = b.state === 'fail' && sim.flashes.length === 1;
      const start = j => sim.applyEvents([{...job(j),t:sim.now,u:'a',p:'start'}]);
      start(4); end(4,'ok');
      const quick = terms.of('c4');
      sim.update(.25);
      checks['a brief command is acted out where he already stands'] = quick === b && at(b) && b.state === 'run' && u.acts[0]?.j === 4;
      sim.update(1.5);
      checks['the brief command ends once'] = !u.acts.length && b.state === 'ok' && !sim.flashes.length;
      const pair = [5,6].map(j => ({...raw,id:'d'+j,job:job(j),cmds:[job(j)]}));
      const next = {now:sim.now,projects:[project],units:pair};
      sim.applyState(next,false); sim.update(2);
      const spots = () => [...sim.liveUnits.values()].map(d => [d.x,d.y,terms.of('c'+d.job.j).n].join());
      const before = spots();
      sim.applyState({...next,projects:[project,{id:'q',name:'Bridge'}]},false);
      checks['two dwarves keep separate places and terminals when another hall arrives'] =
        new Set([...sim.liveUnits.values()].map(d => [Math.round(d.x),d.y].join())).size === 2 && spots().join() === before.join();
      sim.startReplay({from:0,to:5000,units:[raw],events:[[1,0,'command','ok','console']]});
      checks['a past day has one terminal per dwarf'] = !!terms.of('u:a') && !terms.of('c5');
      sim.exitReplay();
      checks['live commands return to their places'] = spots().join() === before.join() && !terms.of('u:a');

      let mine = terms.mines.get('p'); const size = mine.length;
      const many = n => { const cmds = Array.from({length:n}, (_,i) => job(i+10)); return {...next,units:[{...raw,id:'many',job:cmds.at(-1),cmds}]}; };
      sim.applyState(many(size+1),false);
      const worker = sim.liveUnits.get('many'), last = terms.of('c'+(size+10)); mine = terms.mines.get('p');
      checks['a full mine grows and the dwarf takes a last half step'] = mine.length > size && mine.indexOf(last) >= size
        && sim.particles.some(p => p.x === last.x + .5 && p.y === last.y + .5)
        && worker.path.at(-1)?.x === last.standX && Math.abs(worker.path.at(-2)?.x - last.standX) === .5;
      sim.update(2);
      checks['he stands between the two tiles'] = worker.x === last.standX && worker.y === last.standY && !worker.path.length;
      sim.applyState(many(60),false);
      sim.update(2);
      mine = terms.mines.get('p');
      const run = mine.filter(c => c.state === 'run'), places = new Set(mine.map(c => [c.x,c.y].join()));
      checks['a mine has room for 36 commands at once, each at a terminal of its own'] = run.length === 36 && mine.length === 36 && places.size === 36;
      checks['after the last rock he still works in the mine'] = !terms.of('c69') && !worker.path.length &&
        world.getRoom(Math.round(worker.x),worker.y)?.kind === 'mine';

      const projects = [project,{id:'q',name:'Bridge'}], show = (...units) => { sim.applyState({now:sim.now,projects,units:units.map(u => ({...raw,...u}))},false); sim.update(9); };
      const room = id => { const d = sim.liveUnits.get(id), r = world.getRoom(Math.round(d.x),d.y); return r && r.project + ' ' + r.kind; };
      const runs = {id:'mover',job:job(70),cmds:[job(70)]}, writes = {id:'writer',job:{...job(71),k:'edit'},cmds:[]};
      show(runs, writes);
      const old = terms.of('c70'), was = [old.project, room('mover'), room('writer')].join();
      show({...runs,project:'q'}, {...writes,project:'q'});
      checks['who moves to another project takes the command and the work along'] = was === 'p,p mine,p forge' && old.state === 'off' && !old.key && terms.of('c70').project === 'q'
        && terms.ofUnit('mover').length === 1 && room('mover') === 'q mine' && room('writer') === 'q forge';
      const asks = {id:'asker',status:'waiting',ask:{by:'t3',kind:'command',l:'npm publish',cmd:'npm publish'},job:job(72)};
      const answer = (l, more) => { show(asks); sim.applyEvents([{u:'asker',k:'status',p:'status',s:'working',l,t:sim.now,...more}]); return [sim.liveUnits.get('asker').job?.j, terms.ofUnit('asker').map(c => c.key).join()].join(' '); };
      checks['a command you refuse does not run, also on a page that was opened while it waited'] = answer('refused', {job:null}).trim() === '' && answer('refused', {job:job(73)}) === '73 c73' && answer('allowed') === '72 c72';
      return checks;
    }""")
    for name, ok in results.items():
        check(ok, name)

    with f.lock:
        for n in range(60 - len(f.units)):
            worker = f.spawn(now(), quiet=True)
            worker["project"] = f"p{n % len(f.projects)}"
            f.start(f"build{n}", worker["id"], "command", now(), "Build", "console", "make")
    page.reload()
    page.wait_for_function("() => window.fort && fort.debug().units.length === 60")
    check((ms := frame_ms(page, 8)) < 8, "frame work under 8 ms with 60 dwarves", ms)


def consoles(g):
    """The consoles in the mines run, finish and fail with the commands."""
    page, ids = g.page(), g.working()
    d = dbg(page)
    per = {p: sum(c["project"] == p for c in d["consoles"]) for p in d["halls"]}
    check(all(sorted(c["n"] for c in d["consoles"] if c["project"] == p) == list(range(n)) for p, n in per.items())
          and all(c["state"] == "off" and c["key"] is None for c in d["consoles"]), "each mine numbers its idle terminals from zero", per)
    home = lambda uid: next(u["project"] for u in d["units"] if u["id"] == uid)
    state = lambda uid, st: any(c["project"] == home(uid) and c["state"] == st for c in dbg(page)["consoles"])
    ends = {uid: g.begin(uid, SHELL) for uid in ids[:3]}
    check(until(lambda: all(state(uid, "run") for uid in ends)), "a running command lights a console in its hall")
    time.sleep(2.5); page.screenshot(path=OUT / "consoles_map.png")
    a, b, c = ids[:3]
    ends[a](); check(until(lambda: state(a, "ok"), 3), "a finished command shows green for a moment")
    ends[b]("fail"); check(until(lambda: state(b, "fail"), 3), "a failed command shows red")
    check(until(lambda: any("cancels a command" in x for x in dbg(page)["log"]), 2), "a failed command is announced", dbg(page)["log"][-1:])
    ends[c](); check(until(lambda: not any(x["state"] == "run" for x in dbg(page)["consoles"])), "an idle console is off")


def permits(g):
    """Refused calls, permission requests and questions can be seen, and why."""
    page, f = g.page(), g.feed
    a, b, c, e = g.working()[:4]
    push, why = ("command_execution", None, "Publish the branch", "git push origin main"), "Pushing to the main branch needs a review first"
    end = g.begin(a, push); time.sleep(3); end("block", "hook", why)
    hit = until(lambda: unit(page, a)["bubble"] == "block", 3); t = time.time()
    page.screenshot(path=OUT / "block.png")
    check(hit, "a refused call shows the guard before the dwarf", unit(page, a)["bubble"])
    said = [x for x in dbg(page)["log"] if "refuse" in x.lower()][-1:]
    check(said and "a hook" in said[0].lower() and "git push" in said[0] and "needs a review" in said[0], "the log tells who refused what, and why", said)
    with f.lock:
        f.units[b]["mode"] = "ask"
        f.wait(b, now(), permission=True); f.wait(c, now(), permission=False); held = [f.busy(x) for x in (b, c)]
    g.begin(b, SHELL)   # what waits is one call; another one can run
    with f.lock:   # and a second one can wait
        f.begin(b, now(), {"ty": "approval_request", "x": "console", "kind": "ask", "w": "git", "l": "Push the tags", "in": "git push --tags"}); second = next(reversed(f.open))
    asks = {u["id"]: u["ask"] for u in g.state()["units"] if u["ask"]}
    check(until(lambda: unit(page, b)["bubble"] == "permission" and unit(page, c)["bubble"] == "question"), "a permission request and a question look different", [unit(page, x)["bubble"] for x in (b, c)])
    time.sleep(max(0, 4 - (time.time() - t))); check(unit(page, a)["bubble"] == "block", "the refusal stays in sight for 6 s")
    time.sleep(3.5); check(unit(page, a)["bubble"] != "block", "then the dwarf goes on", unit(page, a)["bubble"])
    check(all((unit(page, x)["room"] or {}).get("kind") == "door" for x in (b, c)), "who waits for the user stands at the hall door", [unit(page, x)["room"] for x in (b, c)])
    page.screenshot(path=OUT / "waiting.png")
    side = flat(page.locator("#menu-body").inner_text())
    check(all(flat(asks[x]["l"]) in side for x in (b, c)), "the Now list says what they wait for", [asks[x]["l"] for x in (b, c)])
    check(any("needs you: T3 asks before" in x for x in dbg(page)["log"]), "the log says that T3 asks", dbg(page)["log"][-2:])
    page.keyboard.press("b"); time.sleep(.6); book = flat(text(page)); page.screenshot(path=OUT / "permissions.png")
    check(all(flat(asks[x]["cmd"]) in book for x in asks) and flat(asks[b]["r"]) in book, "b shows the whole command or question and the reason", [x for x in asks if flat(asks[x]["cmd"]) not in book])
    check(flat(why) in book and "git push" in book, "b lists the refused call with its reason")
    parts = [flat(x) for x in texts(page, ".perm-sec .sec-title")]
    check(parts == ["waits for you", "refused lately", "permissions"], "b has its three parts", parts)
    page.keyboard.press("Escape"); page.keyboard.press("c")
    box = page.locator(".term-box", has_text=unit(page, b)["name"])
    lines = lambda: [flat(x) for x in box.locator(".term-call").all_inner_texts()]
    told = lambda state: [cmd for cmd in (asks[b]["cmd"], "git push --tags", SHELL[3]) if any(flat(cmd) in x and state in x for x in lines())]
    check(until(lambda: told("waits for you") == [asks[b]["cmd"], "git push --tags"] and told("running") == [SHELL[3]]), "a console tells the calls that wait for you from one that runs", lines()[-3:])
    page.screenshot(path=OUT / "held.png"); page.keyboard.press("Escape")
    with f.lock:
        f.finish(second, now(), "ok")
        for key, x, how in zip(held, (b, c), ("allowed", "answered")):
            f.finish(key, now(), "ok"); f.status(x, "working", now(), how)
    check(until(lambda: any("may go on" in x for x in dbg(page)["log"]), 3), "the answer is announced", dbg(page)["log"][-2:])
    check(until(lambda: (unit(page, b)["bubble"], (unit(page, b)["room"] or {}).get("kind")) == ("console", "mine")), "the bars go up again and the open call goes on", (unit(page, b)["bubble"], unit(page, b)["room"]))
    with f.lock:
        f.status(e, "done", now()); f.start("late", e, "store", now(), "", "quill"); f.end("late", now(), "ok")   # T3 writes its last checkpoint after the finish
    time.sleep(2.5); check(unit(page, e)["status"] == "done", "who has finished stays finished", unit(page, e)["status"])
    g.begin(a, push)("block", "hook", why); g.begin(a, ("web_search", None, "Look up the rules", "branch rules"))
    page.keyboard.press(str(dbg(page)["numbers"][a])); time.sleep(.3)
    while dbg(page)["camera"]["tile"] < 32:
        page.keyboard.press("+"); time.sleep(.3)
    names, end = [], time.time() + 5
    while time.time() < end:
        names += [x["label"] for x in dbg(page)["bubbles"] if x["id"] == a and x["kind"] == "block"]; time.sleep(.2)
    check(len(names) > 10 and set(names) == {"git push"}, "the guard names the refused tool, also when the next call has begun", (len(names), set(names)))


TORN = """() => [...document.querySelectorAll('.term-screen')].flatMap(scr => {   // lines of text that the upper edge of a console cuts through
    const edge = scr.getBoundingClientRect().top + parseFloat(getComputedStyle(scr).borderTopWidth), walk = document.createTreeWalker(scr, NodeFilter.SHOW_TEXT), torn = [];
    while (walk.nextNode()) { const part = document.createRange(); part.selectNodeContents(walk.currentNode); if ([...part.getClientRects()].some(r => r.width && r.top < edge - 1 && r.bottom > edge + 1)) torn.push(walk.currentNode.data.trim().slice(0, 30)) }
    return torn })"""


def panels(g):
    """Consoles and tools as the player reads them, on three widths."""
    ids = g.working()
    log = ("command_execution", None, "Show recent commits", "git log --oneline -12")
    g.begin(ids[0], log)(); g.begin(ids[1], ("command_execution", None, "Build the web app", "npm run build"))("fail")
    g.begin(ids[2], SHELL)("block", "check", "removal safety check"); g.begin(ids[3], ("file_change", None, "router.ts", "src/router.ts"))()
    g.begin(ids[4], SHELL)
    f, left = g.feed, {"t": now() - 9000, "x": "console", "w": "make", "l": "Build the pier", "s": "gone", "d": 4000}
    console, one = f.console, f.unit   # everybody's last call is one that T3 has left open
    f.console = lambda who, n=6: {uid: [*calls, {**left, "in": "make pier", "out": "", "cut": False, "code": None}] for uid, calls in console(who, n).items()}
    f.unit = lambda uid: {**(told := one(uid)), "recent": [{**left, "k": "command"}, *told["recent"]]}
    page = g.page(); page.keyboard.press("c"); time.sleep(1.2); wall = flat(text(page)); page.screenshot(path=OUT / "consoles.png")
    check(dbg(page)["screen"], "c opens the consoles", dbg(page)["screen"])
    for what, part in (("commands", "git log --oneline -12"), ("output", "9be01d7 retry uploads on 429 and 503"), ("other scripts", "日本語"), ("errors", "error ts2339"), ("reasons", "removal safety check"), ("diffs", "+ return redirect(safe_path(target))"),
                       ("running commands", flat(SHELL[3]))):
        check(part in wall, f"the consoles show {what}")
    check(re.search(r"exit\D{0,8}2\b", wall), "a failed command shows its exit code")
    check("$ make pier left open" in wall, "a call that T3 has left open says so", wall[-200:])
    small, torn = g.page(1024, 664), {}; small.keyboard.press("c")
    for size in ((1024, 664), (1440, 900), (1280, 720), (700, 620)):
        small.set_viewport_size({"width": size[0], "height": size[1]}); time.sleep(1.3); torn[size] = small.evaluate(TORN)
    check(not any(torn.values()), "a console on the wall begins with a whole line", torn)
    page.keyboard.press("Enter"); time.sleep(.9); check(until(lambda: len(text(page)) > 200 and dbg(page)["screen"]), "Enter opens one console"); page.screenshot(path=OUT / "console.png")
    page.keyboard.press("Escape"); page.keyboard.press("Escape"); time.sleep(.3); check(not dbg(page)["screen"], "Esc closes it", dbg(page)["screen"])
    page.keyboard.press("Tab"); page.keyboard.press("Enter"); check(until(lambda: re.search(r"make: build the pier left open (?!\d)", flat(text(page).split("recent jobs")[-1]))), "also among the last jobs of a dwarf", flat(text(page).split("recent jobs")[-1])[:200])
    page.keyboard.press("Escape")
    page.keyboard.press("t"); time.sleep(.6); stock, tools = flat(text(page)), g.state()["tools"]; page.screenshot(path=OUT / "tools.png")
    seen = [x["w"] for x in tools[:15] if flat(x["w"]) in stock and re.search(rf"\b{x['n']}\b", stock)]
    check(len(seen) >= 14, "t lists the tools with their uses", f"{len(seen)} of 15")
    page.keyboard.press("Escape")
    said = page.evaluate("""async () => { const { Simulation } = await import('/sim.js'), { World } = await import('/world.js'), sim = new Simulation(new World());
      return [58, 24, 20, 9, 7, 30, 96, 24, 3].map((left, i) => { const n = sim.log.length; sim.applyState({ limits: [{ name: 'Claude', left }] }, !i); return sim.log.slice(n).map(x => x.text).join() }) }""")
    check(["low" if "low (" in x else "end" if "below 10%" in x else x for x in said[1:]] == ["low", "", "end", "", "", "", "low", "end"], "the log tells once when a limit runs low and once when it is nearly used up, and again after it has started anew", said)
    for w, h in ((800, 900), (560, 800)):
        slim = g.page(w, h)
        wide = "(b => [b.width, b.height])([...document.querySelectorAll('canvas')].map(c => c.getBoundingClientRect()).sort((a, b) => b.width * b.height - a.width * a.height)[0])"
        check(slim.evaluate(wide)[0] >= w - 20 and slim.evaluate(wide)[1] >= h * .4, f"the map has the whole width at {w} px", slim.evaluate(wide))
        slim.screenshot(path=OUT / f"slim{w}.png")
        for key in "ctbeu?":
            slim.keyboard.press(key); time.sleep(.4)
            check(slim.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('body *')].every(e => e.scrollWidth <= e.clientWidth + 2 || getComputedStyle(e).overflowX !== 'visible' || !e.clientWidth || getComputedStyle(e).display === 'inline')"),
                  f"screen {key} fits {w} px")
            slim.screenshot(path=OUT / f"slim{w}_{'help' if key == '?' else key}.png"); slim.keyboard.press("Escape")


def looks(g):
    """Graphics is the default; g switches to text and back without moving anything."""
    page = g.page(); ids = g.working()
    for uid, (_, ty, name, label, given) in zip(ids, demo.TOOLS[1:]):
        g.begin(uid, (ty, name, label, given))
    time.sleep(4); d = dbg(page)
    check(d["gfx"] is True, "graphics is the default look")
    check(page.evaluate("performance.getEntriesByType('resource').some(r => /sprites\\.png/.test(r.name) && r.decodedBodySize > 1000)"), "the sprite sheet is loaded")
    colours, missing = page.evaluate("""async () => {
      const { PAL, PROVIDER_COLOR } = await import('/palette.js'), { SPRITES } = await import('/sprites.js');
      const img = new Image(), ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
      img.src = '/gfx/sprites.png'; await img.decode();
      ctx.canvas.width = img.width; ctx.canvas.height = img.height; ctx.drawImage(img, 0, 0);
      const missing = [];
      for (const [provider, colour] of Object.entries(PROVIDER_COLOR)) for (const pose of ['dwarf', 'app', 'sleep', 'fail']) {
        const name = pose + '_' + provider, [x, y, frames] = SPRITES[name], rgb = parseInt(PAL[colour].slice(1), 16);
        for (let i = 0; i < frames; i++) {
          const pixels = new DataView(ctx.getImageData(x + i * 16, y, 16, 16).data.buffer);
          let count = 0;
          for (let p = 0; p < pixels.byteLength; p += 4) if ((pixels.getUint32(p) >>> 8) === rgb) count++;
          if (count < 8) missing.push([name, i, count]);
        }
      }
      return [PROVIDER_COLOR, missing];
    }""")
    check(colours == {"codex": "white", "gemini": "blue", "grok": "magenta", "claude": "orange", "local": "green", "other": "gray"} and not missing,
          "every dwarf and apprentice frame wears its provider colour", missing or colours)
    check((ms := frame_ms(page, 8)) < 8, "frame work under 8 ms in graphics", ms)
    page.screenshot(path=OUT / "graphics.png")
    box = page.locator("#overview").bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] * .5); time.sleep(.3)
    page.keyboard.press("Space"); time.sleep(.3)
    high = page.evaluate("Math.max(...[...document.querySelectorAll('canvas')].map(c => c.getBoundingClientRect().height))")
    middle = lambda d: (d["camera"]["y"] + high / 2) / d["camera"]["tile"]
    spots = lambda d: [(u["id"], u["x"], u["y"]) for u in d["units"]]
    a = dbg(page); page.keyboard.press("g"); time.sleep(.5); b = dbg(page)
    check(b["gfx"] is False and spots(a) == spots(b) and a["consoles"] == b["consoles"], "g switches to text and moves nobody")
    check(abs(middle(a) - middle(b)) < 2.5, "the middle of the view stays", f"row {middle(a):.1f}, then {middle(b):.1f}")
    page.screenshot(path=OUT / "text.png"); page.keyboard.press("Space")
    check((ms := frame_ms(page, 8)) < 8, "frame work under 8 ms in text", ms)
    names = page.evaluate("""async names => { const { World } = await import('/world.js'), { wording } = await import('/signs.js'), w = new World();
      w.syncProjects(names.map(name => ({ id: name, name, work: 1 })), [], false);
      return names.map(n => w.signs.find(s => s.name && s.hall === n)).map(s => wording(s, { world: w }, { halls: new Map(), shops: new Set(), heads: {} }, s.w * 2 - 2)[0][0]) }""", ["Lighthouse docs", "a-project-with-a-very-long-name-that-does-not-fit-any-wall"])
    check(names[0] == "LIGHTHOUSE DOCS" and names[1] == "A-PROJECT-WITH-A-VERY-LO…", "in graphics a hall has its whole name, as far as its wall goes", names)
    odd_signs = page.evaluate("""async () => {
      const { World } = await import('/world.js'), { Renderer } = await import('/render.js'), { drawSigns } = await import('/signs.js');
      const odd = [];
      for (const text of [false, true]) {
        const world = new World(), canvas = document.createElement('canvas'), r = new Renderer(canvas, world);
        const drawer = text ? r.textDrawer : r.tileDrawer, crowd = { halls: new Map(), heads: {} };
        const set = (id, name) => world.needed.clear() || world.syncProjects([{id, name}, {id:'b', name:'Pier'}], [], false, new Set([id, 'b']));
        set('a', 'Iron Keep');
        const sign = world.signs.find(s => s.name);
        const paint = (ms, counter = false) => {
          const t = r.tile;
          canvas.width = r.viewW = 14*t; canvas.height = r.viewH = 3*t;
          r.camX = Math.round(sign.cx*t) - 7*t; r.camY = (sign.y - 2)*t;
          drawSigns(r.ctx, drawer, r, crowd, ms, text);
          if (!counter) return canvas.toDataURL();
          const cell = text ? t/2 : Math.min(t/2, 16);
          return r.ctx.getImageData(7*t, 2*t, 11*cell, t).data.join();
        };
        for (const tile of [16, 32, 48]) {
          r.tile = tile; r.reducedMotion = false;
          const id = 'c' + tile, name = tile === 32 ? 'Blue Lake' : 'Gold Mine';
          const first = paint(0), same = paint(200);
          set(id, name);
          crowd.halls.set(id, {work:2});
          const start = paint(300), struck = paint(1200), working = paint(1200, true);
          crowd.halls.set(id, {wait:1});
          const waiting = paint(1800, true), done = paint(4600);
          set(id, 'Starforge Harbour');
          paint(4700);
          const rename = paint(5600), end = paint(9200);
          r.reducedMotion = true;
          set(id, name);
          if (first !== same || start === struck || struck === done || rename === end || done !== paint(9300) ||
              waiting === working || waiting !== paint(9400, true)) odd.push([text, tile]);
          crowd.halls.clear();
        }
      }
      return odd;
    }""")
    check(not odd_signs, "hall signs change on a new occupant or a rename, keep live counts and respect reduced motion at every zoom", odd_signs)
    # Every dig, every block on the rack, every new limit and every new or changed hall repaints only its surroundings. The picture must be the same
    # as after painting everything, also where the camera looks only later, and on a TV, which paints new mines in slices over several frames.
    odd_tiles = page.evaluate("""async () => {
      const { World } = await import('/world.js'), { TileDrawer } = await import('/draw_tiles.js'), { TextDrawer } = await import('/draw_text.js');
      const w = new World(), limits = left => ['Claude week', 'Codex week', 'Gemini week'].map((name, i) => ({ name, left: left + i * 11 })), t = 16;
      const list = Array.from({ length: 5 }, (_, i) => ({ id: 'p' + i, name: 'Project ' + i, work: 30 + i * 60, today: 4 }));
      w.syncProjects(list, limits(60), false);   // the works beside the brook come later
      const after = new TileDrawer(), text = new TextDrawer(), slow = new TileDrawer(), far = new TileDrawer();
      let slices = 0, unseen = 0;
      slow.rockMs = 0;
      while (!after.ready || !slow.ready || !far.ready) await new Promise(go => setTimeout(go, 20));
      const paint = (tiles, letters) => { tiles.refresh(w, t); letters.still.update(w, t, (ctx, box) => letters._paint(ctx, w, t, box)); };
      let turn = 0;
      const look = () => ({ x: turn * 7 % 60, y: turn++ * 11 % w.height, w: 24, h: 14 });   // the camera jumps about
      const step = () => {
        paint(after, text);
        for (const d of [slow, far]) d.refresh(w, t, look());
        slices += slow._rock.waits(); unseen += far.busy;
      };
      step();
      const before = w.terminals.all.length;
      for (let n = 0; n < 40; n++) for (const { id } of list) {
        while (!w.terminals.claim(id, id + '-' + n, id) && w.deepen());
        if (n % 9 === 0) w.addStockpileBlock(id);
        if (n % 7 === 0) step();
      }
      const dug = w.terminals.all.length - before;
      w.syncProjects(list, limits(20), true); step();
      for (const more of [1, 2, 1]) {
        for (let n = 0; n < more; n++) list.push({ id: 'p' + list.length, name: 'Project ' + list.length, work: 90, today: 4 });
        w.syncProjects(list.map(p => ({ ...p })), limits(20), true); step();
      }
      list[1] = { ...list[1], name: 'Another name', seed: 'other', ctx: 400000, lines: 9000 };
      w.syncProjects(list.map(p => ({ ...p })), limits(20), true); step();
      for (const d of [slow, far]) do d.refresh(w, t, look()); while (d.busy);
      const whole = new TileDrawer(), whole_text = new TextDrawer();
      while (!whole.ready) await new Promise(go => setTimeout(go, 20));
      paint(whole, whole_text);
      const odd = [[after, whole], [text, whole_text], [slow, whole], [far, whole]].map(([a, b]) => {
        const [p, q] = [a, b].map(d => new Uint32Array(d.still.ctx.getImageData(0, 0, w.width * t, w.height * t).data.buffer)), tiles = new Set();
        for (let i = 0; i < p.length; i++) if (p[i] !== q[i]) tiles.add([Math.floor(i % (w.width * t) / t), Math.floor(i / (w.width * t) / t)].join());
        return [...tiles].slice(0, 9);
      });
      return { dug, slices, unseen, graphics: odd[0], text: odd[1], slow: odd[2], far: odd[3] }; }""")
    check(odd_tiles["dug"] > 100 and odd_tiles["slices"] and odd_tiles["unseen"] and not any(odd_tiles[x] for x in ("graphics", "text", "slow", "far")), "digging and building repaint a few tiles, and the picture is the same as after painting everything", odd_tiles)
    page.reload(); page.wait_for_function("() => window.fort && window.fort.debug().units.length > 5"); check(dbg(page)["gfx"] is False, "the look is remembered")
    page.keyboard.press("g"); time.sleep(.3); check(dbg(page)["gfx"] is True, "g again brings the graphics back")


def press(page, spot, across=.5):
    """A press as a hand does it. The game redraws its panels at least once while the button is down."""
    box = until(lambda: spot.count() and spot.bounding_box())   # between two redraws there is no button for a moment
    page.mouse.move(box["x"] + box["width"] * across, box["y"] + box["height"] / 2)
    page.mouse.down(); time.sleep(1.2); page.mouse.up(); time.sleep(.3)


def hands(g):
    """Slow presses, scrolling and marked text work while the game goes on."""
    page, ids = g.page(1280, 720), g.working()
    press(page, page.locator("#menu-keys button", has_text="Agents")); check(dbg(page)["screen"] == "units", "a slow press on a key button works", dbg(page)["screen"])
    press(page, page.locator("#menu-body .item-btn").nth(2)); check(dbg(page)["screen"] == "unit", "a slow press on a dwarf in a list works", dbg(page)["screen"])
    page.keyboard.press("Escape")
    page.locator("#menu-keys button", has_text="Tools").click(); page.keyboard.press("Escape"); press(page, page.locator("#menu-keys button", has_text="Consoles"))
    check(dbg(page)["screen"] == "consoles", "a slow press works right after another click", dbg(page)["screen"]); page.keyboard.press("Escape")
    names = lambda: texts(page, ".term-head .row-left")
    for key, name in (("c", "consoles"), ("b", "permissions"), ("t", "tools")):
        page.set_viewport_size({"width": 1280, "height": 420}); page.keyboard.press(key); time.sleep(.5)
        page.locator(".scr-body").evaluate("e => { e.scrollTop = 90 }"); order = names(); g.begin(ids[-1], SHELL)(); time.sleep(2.6)
        check(page.locator(".scr-body").evaluate("e => e.scrollTop") == 90, f"{name}: the page stays where it was scrolled to")
        check(names() == order, f"{name}: nothing changes its place", (order, names()))
        page.keyboard.press("Escape")
    page.set_viewport_size({"width": 1280, "height": 720})
    page.keyboard.press("c"); time.sleep(.5); page.keyboard.press("Enter"); time.sleep(.8)
    check(page.locator(".scr-body").evaluate("e => e.scrollHeight - e.clientHeight - e.scrollTop") < 30, "one console shows its newest lines")
    for x in (40, 12, 60, 80):   # the first place that holds a word and not a gap
        page.locator(".term-out.c-white").last.dblclick(position={"x": x, "y": 8})
        if (word := page.evaluate("getSelection().toString()")).strip():
            break
    time.sleep(2.6)
    check(word.strip() and page.evaluate("getSelection().toString()") == word, "marked text in a console stays marked", word)


def past(g):
    """Today stays out of a replay and out of a pause, and nothing of it is lost."""
    page, f, ids = g.page(1280, 720), g.feed, g.working()
    page.keyboard.press("l"); time.sleep(.6); page.keyboard.press("Enter")
    page.wait_for_function("() => window.fort.debug().mode === 'replay'", timeout=15000); time.sleep(.5)
    press(page, page.locator("#replay-bar button", has_text="60x").first); check(" 60x" in page.locator(".status-right").inner_text(), "a slow press on the speed works", page.locator(".status-right").inner_text())
    t = dbg(page)["time"]; press(page, page.locator(".seek-track"), .8); check(dbg(page)["time"] - t > 3600000, "a slow press on the time bar works", (dbg(page)["time"] - t) // 60000)
    push = ("command_execution", None, "Publish the branch", "git push origin main")
    g.begin(ids[0], push)("block", "hook", "Pushing needs a review first")
    with f.lock:
        f.wait(ids[1], now(), permission=True)
    g.begin(ids[2], SHELL); time.sleep(2.6)
    today = [x for x in dbg(page)["log"] if re.search("git push|needs you:|begins \"", x)]
    check(not today, "what happens today stays out of the replay", today)
    for key in "ctbe":
        page.keyboard.press(key); time.sleep(.4)
        check("replay" in page.locator("#screen-overlay").inner_text().lower() and page.locator("#screen-overlay :is(.term-call, .tools-row, .h-row, .h-lim-row)").count() == 0, f"{key} in a replay says that it shows only today"); page.keyboard.press("Escape")
    press(page, page.locator("#replay-bar button", has_text="Live")); d = dbg(page)
    check(d["mode"] == "live" and any("A hook refuses" in x for x in d["log"]), "back in live, the log tells what happened meanwhile", d["log"][-3:])
    check(until(lambda: unit(page, ids[1]).get("bubble") == "permission" and unit(page, ids[2]).get("inst") == "console"), "and the dwarves do what their agents do now")
    page.keyboard.press("Space"); t = dbg(page)["time"]; g.begin(ids[3], SHELL); time.sleep(1.5)
    page.keyboard.press("t"); time.sleep(1); page.keyboard.press("Escape"); check(dbg(page)["time"] == t and unit(page, ids[3])["inst"] != "console", "pause stands still")
    page.keyboard.press("Space"); check(until(lambda: unit(page, ids[3])["inst"] == "console", 3), "after the pause the game catches up")
    a, hour, one = now() - 90000000, 3600000, g.state()["units"][0]
    steps = [[a, 0, "status", "working"], [a + 60000, 0, "command", "ok", "console"], [a + 120000, 0, "status", "waiting", "t3"], [a + 4 * hour, 0, "status", "working"], [a + 4 * hour + 60000, 0, "status", "done"]]
    f.history = lambda day: {"day": day, "from": a, "to": a + 24 * hour, "units": [one], "events": steps}
    page = g.page(1280, 720, init="window.later = 0; Date.now = (now => () => now() + later)(Date.now)")   # a new page: the old one keeps the day it has read for a minute
    page.keyboard.press("l"); time.sleep(.6); page.keyboard.press("Enter"); page.wait_for_function("() => window.fort.debug().mode === 'replay'", timeout=15000); page.keyboard.press("Space")
    press(page, page.locator(".seek-track"), 3 / 24); check(unit(page, one["id"]).get("bubble") == "permission", "who waits for hours stays in the replay")
    press(page, page.locator(".seek-track"), 6 / 24); check(not dbg(page)["units"], "who has finished leaves the replay after an hour")
    steps[-1:] = [[a + 7 * hour, 0, "status", "done"]]; page.keyboard.press("Escape"); page.evaluate("later = 61000"); page.keyboard.press("l"); time.sleep(.6); page.keyboard.press("Enter")   # the day went on
    page.wait_for_function("() => window.fort.debug().mode === 'replay'", timeout=15000); page.keyboard.press("Space"); press(page, page.locator(".seek-track"), 6 / 24)
    check(unit(page, one["id"]).get("status") == "working", "a day that went on is read anew after a minute", unit(page, one["id"]))


def opening(g):
    """A day that comes too late is not opened, a phone shows all of the bars meanwhile, and a replay at full speed leaves the panels alone."""
    a, held = now() - 90000000, []
    many = [{**u, "id": f"past-{i}"} for i, u in enumerate(g.state()["units"] * 2)][:14]
    steps = [[a + i, i, "status", "working"] for i in range(len(many))] + [[a + t * 60000, t % len(many), "command", "ok", "console"] for t in range(1, 1400)]
    g.feed.history = lambda day: {"day": day, "from": a, "to": a + 86400000, "units": many, "events": steps}
    bar = lambda p: p.locator("#status-bar").inner_text().lower() if p.locator("#status-bar").is_visible() else ""
    def choose(p, n):
        """Take a day of the list, whose answer is held back."""
        if dbg(p)["screen"] != "legends":
            p.locator("#menu-keys button", has_text="Past days").click()
        entry = p.locator("#menu-body .item-btn").nth(n); day = entry.inner_text().split()[0]; entry.click()
        until(lambda: "opening" in bar(p) and any(r.request.url.endswith(day) for r in held))
        return day
    def come(p, day):
        """Now the answer comes."""
        for route in [r for r in held if r.request.url.endswith(day)]:
            held.remove(route); route.continue_()
        p.wait_for_timeout(700)
    hold = lambda route: held.append(route)
    page = g.page(1280, 720); page.route("**/api/history*", hold)
    for n, (key, screen) in enumerate((("Escape", None), ("e", "health"), ("u", "units"), ("z", "legends")), 1):
        day = choose(page, n); told = bar(page); page.keyboard.press(key); come(page, day); d = dbg(page)
        check("opening " + day in told and d["mode"] == "live" and d["screen"] == screen and d["calm"] == (key == "z") and "opening" not in bar(page), f"{key} while a day is on its way: the day stays closed", (told[-30:], d["mode"], d["screen"]))
        page.keyboard.press("Escape")
    first, second = choose(page, 1), choose(page, 2); come(page, first)
    check(dbg(page)["mode"] == "live" and "opening " + second in bar(page), "of two days only the one chosen last is awaited", bar(page)[-30:])
    come(page, second); check(dbg(page)["mode"] == "replay" and "replay " + second in bar(page), "and opened", bar(page)[-30:])
    third = choose(page, 3); page.locator("#replay-bar button", has_text="Live").click(); come(page, third)
    check(dbg(page)["mode"] == "live", "Live in a replay also gives up the next day", dbg(page)["mode"])
    come(page, choose(page, 4)); page.keyboard.press("3")
    page.evaluate("() => { window.drawn = 0; new MutationObserver(() => drawn++).observe(document.getElementById('menu-body'), { childList: true }) }")
    for key, most in (("l", 0), ("u", 4)):
        page.keyboard.press(key); time.sleep(.5); n, t = page.evaluate("drawn"), dbg(page)["time"]; time.sleep(2.5); n = page.evaluate("drawn") - n
        check(n <= most and dbg(page)["time"] - t > 1200000, f"{dbg(page)['screen']} in a replay at 1200x is drawn anew {most} times in 2.5 s at the most", n)
    for w, h in ((390, 844), (360, 640)):
        p = g.page(w, h, **PHONE); p.route("**/api/history*", hold); day = choose(p, 1); cut = p.evaluate(CUT, ["status-bar"])
        check(not cut and f"opening {day[5:]}" in bar(p), f"a window of {w} px tells which day is on its way", cut or bar(p))
        come(p, day); p.locator("#replay-bar button", has_text="Pause").tap(); time.sleep(.3); cut = p.evaluate(CUT, ["status-bar", "replay-bar"])
        check(not cut and all(x in bar(p) for x in ("14 working", "paused", "replay " + day[5:])), "and has room for a replay that stands still with 14 dwarves at work", cut or bar(p)); p.screenshot(path=OUT / f"opening_{w}.png")
        day = choose(p, 2); cut = p.evaluate(CUT, ["status-bar", "replay-bar"])
        check(not cut and f"opening {day[5:]}" in bar(p), "also while the next day is on its way", cut or bar(p))
    for w, h in ((900, 720), (960, 720), (1800, 1080)):   # where the bars have the least room for their letters
        p = g.page(w, h); p.route("**/api/history*", hold); p.keyboard.press("Space"); day = choose(p, 1); cut = p.evaluate(CUT, ["status-bar"])
        check(not cut and f"opening {day}" in bar(p), f"also a window of {w} px that stands still", cut or bar(p)); p.screenshot(path=OUT / f"opening_{w}.png")
    for route in held:   # days that were read ahead, and nobody took
        route.continue_()
    page.wait_for_timeout(500)


def odd(g):
    """Strange data breaks nothing and is shown as plain text."""
    f, ids = g.feed, g.working()
    evil = "<img src=x onerror=document.title='broken'> & <b>bold</b>"
    with f.lock:
        f.units[ids[0]].update(title=evil, model="", effort=None, ctx=None, mode=None, project="unknown")
        f.status(ids[1], "waiting", now(), "", None)
        f.units[ids[2]]["title"] = "An endless title " * 7 + "x" * 120
        f.projects["p3"]["name"] = "a-project-with-a-very-long-name-that-does-not-fit-any-wall"
    page = g.page(1280, 720)
    g.begin(ids[2], ("dynamic_tool", "mcp__somebody-elses-server__a_tool_with_a_very_long_name_that_goes_on_and_on", evil, "{" + "x" * 3000))
    with f.lock:
        f.start("future", ids[3], "juggle", now(), "", "banana", "juggling")   # a kind and an instrument the game does not know
        f.start("nameless", ids[0], "command", now(), "", "console", "rm"); f.end("nameless", now(), "block", "", "Recursive delete outside the project folder")
        f.emit(now(), "nobody", "command", "end", "ok", "ghost", d=1, x="console", w="ls")
        f.wait(ids[4], now(), permission=True); f.units[ids[4]]["ask"].update(cmd="echo " + "long " * 118, r="")
    time.sleep(3.5)
    check(any(x.startswith("Somebody refuses") and "Recursive delete" in x for x in dbg(page)["log"]), "a refusal by nobody known is announced", dbg(page)["log"][-3:])
    for key in ["c", "t", "b", "e", "u", "a", "?"]:
        page.keyboard.press(key); time.sleep(.5)
        check(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"screen {key} does not overflow")
        check(not re.search(r"undefined|\bnan\b|\bnull\b|\[object", text(page)), f"screen {key} has no broken text", re.findall(r".{20}(?:undefined|\bnan\b|\bnull\b|\[object).{10}", text(page))[:3])
        page.screenshot(path=OUT / f"odd_{'help' if key == '?' else key}.png"); page.keyboard.press("Escape")
    check(page.title() != "broken" and page.locator("img[src=x]").count() == 0 and "<b>bold</b>" in text(page), "titles are plain text")
    check(len({u["id"] for u in dbg(page)["units"]} & set(ids)) == len(ids), "odd agents are still on the map")


def sound(g):
    """The game is silent until it is asked, and then calm."""
    mix = subprocess.Popen([sys.executable, str(ROOT / "sound" / "mix.py"), str(OUT / "sounds.mp3")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    a, b, c, d, e = five = g.working()[:5]
    with g.feed.lock:   # all in one small hall: the walks are short
        for uid in five:
            g.feed.units[uid]["project"] = "p6"
    g.feed.history = functools.cache(g.feed.history)   # the past day is made up meanwhile, not while the check waits for it
    threading.Thread(target=g.feed.history, args=(g.feed.days()[0]["day"],), daemon=True).start()
    pieces, fetched, quiet = [], [], io.BytesIO()
    server.music = lambda: [*pieces]   # not what lies in web/music on this computer
    with wave.open(quiet, "wb") as w:
        w.setparams((1, 2, 8000, 0, "NONE", "")); w.writeframes(bytes(8000))
    page = g.page(1280, 720, init="window.made = []; window.AudioContext = class extends AudioContext { constructor(...a) { super(...a); made.push(this) } }")
    page.route("**/music/*", lambda r: (fetched.append(r.request.url.split("/music/")[1]), r.fulfill(body=quiet.getvalue(), content_type="audio/mpeg")))
    made = lambda: page.evaluate("made.length")
    label = lambda: " ".join(page.locator("#menu-keys button").filter(has_text=re.compile(r"^\s*m\b")).inner_text().split()[1:])
    now_ = lambda: (dbg(page)["sound"], label())
    asked_for = lambda: (page.evaluate("0"), list(fetched))[1]   # Playwright tells of a request only while one of its calls is under way
    press = lambda n: [(page.keyboard.press("m"), time.sleep(.2), now_())[2] for _ in range(n)]
    ready = lambda: page.wait_for_function("() => window.fort && window.fort.debug().units.length > 5")
    page.keyboard.press("ArrowRight"); time.sleep(.3)
    check((dbg(page)["sound"], made()) == ("off", 0), "no sound and no audio context before it is asked for", (dbg(page)["sound"], made()))
    seen = [now_(), *press(3)]
    check(seen == [("off", "Sounds"), ("all", "Silence")] * 2 and not asked_for(), "without music m switches the sounds on and off, and the key row says Sounds or Silence", (seen, fetched))
    pieces += ["My piece #1.mp3", "two.mp3"]; server.Handler.run = "again"   # the page asks for the whole state anew, as it does every 30 s
    check(until(lambda: asked_for() == ["My%20piece%20%231.mp3"], 5), "a piece of music that is put into its folder is played without a reload", fetched)
    seen = [now_(), *press(4)]
    check(seen == [("all", "Sounds only"), ("work", "Silence"), ("off", "Music"), ("all", "Sounds only"), ("work", "Silence")], "with music m goes sounds only, off, all, and the key row says Sounds only, Silence, Music", seen)
    page.reload(); ready(); time.sleep(.5)
    kept = (page.evaluate("localStorage.getItem('vibe-castle-sound')"), dbg(page)["sound"], made())
    check(kept == ("work", "work", 0), "the mode is remembered, and a reloaded page stays silent until touched", kept)
    check(label() == "Sounds only", "until then the key row says what m starts", label())
    canvas = page.locator("#fort-canvas")
    for who, touch in (("any key", lambda: page.keyboard.press("Shift")), ("m", lambda: page.keyboard.press("m")), ("the end of a drag", lambda: canvas.dispatch_event("pointerup"))):
        if made():
            page.reload(); ready()
        touch(); check(until(lambda: made() == 1 and label() == "Silence", 2) and dbg(page)["sound"] == "work", f"{who} starts the remembered sound, and then m is Silence", (made(), dbg(page)["sound"], label()))
    state = lambda: page.evaluate("made.length ? made.at(-1).state : ''")
    hide = "v => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => v }); document.dispatchEvent(new Event('visibilitychange')) }"
    until(lambda: state() == "running", 3)
    page.evaluate(hide, True); check(until(lambda: state() == "suspended", 2.5), "a page that is not seen is not heard", state())
    page.evaluate(hide, False); check(until(lambda: state() == "running", 2), "a page that is seen again is heard again", state())
    page.evaluate("""async () => { const { Band, Sound, SOUNDS } = await import('/sound.js'), play = Band.prototype.play, cue = Sound.prototype.cue; window.SOUNDS = SOUNDS; window.heard = []; window.asked = [];
      Sound.prototype.cue = function (name, u, loud) { window.snd = this; asked.push({ who: u.id, name, t: performance.now() }); return cue.call(this, name, u, loud) };
      Band.prototype.play = function (c) { heard.push({ name: c.name, t: performance.now() }); return play.call(this, c) } }""")
    of = lambda uid: [h for h in page.evaluate("asked") if h["who"] == uid]   # what happens to one dwarf, before the limits
    names = lambda uid: [h["name"] for h in of(uid)]
    clock = lambda: page.evaluate("performance.now()")
    told = lambda uid: [n for n, _ in itertools.groupby(names(uid))]
    edit = ("file_change", None, "router.ts", "src/router.ts")
    read = ("dynamic_tool", "Read", "src/router.ts", "file_path: src/router.ts")
    ends, ended = {a: g.begin(a, SHELL), b: g.begin(b, SHELL), e: g.begin(e, SHELL)}, {}
    g.begin(c, edit); g.begin(d, read)
    until(lambda: all("command" in names(x) for x in ends) and "edit" in names(c) and "read" in names(d), 20)
    check("ok" not in names(a) and "fail" not in names(b), "a running command is heard, its end is not yet", (names(a), names(b)))
    for uid, result in ((a, "ok"), (b, "fail"), (e, "block")):
        ended[uid] = clock(); ends[uid](result, *(("hook", "not from here") if result == "block" else ()))
    until(lambda: "ok" in names(a) and "fail" in names(b) and "block" in names(e), 6)
    time.sleep(1)
    for uid, last in ((a, "ok"), (b, "fail")):
        got = [h for h in of(uid) if h["name"] in ("ok", "fail")]
        check(names(uid)[:1] == ["command"] and [h["name"] for h in got] == [last] and 0 <= got[0]["t"] - ended[uid] < 4000, f"a command gives command and then {last}, once, when it ends", names(uid))
    check(names(c) and set(names(c)) == {"edit"}, "an edit gives edit", names(c))
    check(names(d) == ["read"], "a read gives read, once", names(d))
    check(told(e) == ["command", "block"], "a refused call gives block and no ok or fail", told(e))
    for n, uid in enumerate(g.working()):   # everybody at once: hammers and keys
        g.begin(uid, edit if n % 2 else SHELL)
    time.sleep(3)
    page.keyboard.press("l"); time.sleep(.6); page.keyboard.press("Enter")
    page.wait_for_function("() => window.fort.debug().mode === 'replay'", timeout=15000)
    live, before = page.evaluate("[heard.length, asked.length]"); time.sleep(5)
    told_then = collections.Counter(h["name"] for h in page.evaluate("asked")[before:])
    check(told_then["done"] + told_then["waiting"] and told_then["block"] + told_then["fail"], "a replay tells how things ended too", dict(told_then))
    heard, gaps = page.evaluate("heard"), page.evaluate("Object.fromEntries(Object.entries(SOUNDS).map(([n, s]) => [n, s[0]]))")
    last, early = {}, []
    for h in heard:
        if h["t"] - last.get(h["name"], -1e9) < gaps[h["name"]] - 2:
            early.append((h["name"], round(h["t"] - last[h["name"]])))
        last[h["name"]] = h["t"]
    most = max((sum(0 <= x["t"] - h["t"] < 1000 for x in heard) for h in heard), default=0)
    check(live > 8 and len(heard) > live and not early, "on a busy day, live or replayed, no sound comes twice within its gap", (live, len(heard) - live, early[:4]))
    check(0 < most < 8, "all sounds together stay under 8 in a second", most)
    burst = page.evaluate("""() => { const n = heard.length, all = Object.keys(SOUNDS).filter(k => k !== 'waiting'); snd.busy = 0; snd.last = {};
      for (const k of [...all, 'waiting']) snd.cue(k, { id: 'x', x: 30, y: 30 }); return heard.slice(n).map(h => h.name) }""")
    check(len(burst) == 5 and burst[-1] == "waiting", "of everything at once four are heard, and always the one that asks for you", burst)
    fetched.clear(); page.evaluate("() => { snd.mode = 'all'; for (let i = 0; i < 3; i++) { snd.playing = false; snd._level(); } }")
    check(until(lambda: asked_for() == ["My%20piece%20%231.mp3", "two.mp3", "My%20piece%20%231.mp3"], 5), "the pieces are played in turn", fetched)
    said = mix.communicate(timeout=20)[0]
    peaks = {n: float(v) for n, v in re.findall(r"(\w+)\s+peak\s+(-?[\d.]+) dB", said)}
    count = page.evaluate("new Set(Object.values(SOUNDS)).size")
    off = {n: v for n, v in peaks.items() if not -40 <= v <= -12}
    check(mix.returncode == 0 and len(peaks) == count and not off, "every sound peaks between -40 and -12 dB", (f"{len(peaks)} of {count}", off or (min(peaks.values(), default=0), max(peaks.values(), default=0)), said[-200:] if mix.returncode else ""))


def calm(g):
    """The calm view wanders by itself and gives everything back."""
    f = g.feed
    busy = g.working()[:4]
    workers = busy + [u for u in f.units if u not in busy and u not in ("demo-1", f.asleep)][:4]
    with f.lock:   # one worker in each of eight halls, to find two halls far apart
        f.units["demo-1"]["project"] = "p3"   # start one row below the pair that remains after work ends
        for n, uid in enumerate(workers):
            f.units[uid].update(project=f"p{n}", parent=None, status="working")
        for uid in f.units:
            if uid not in workers and uid != "demo-1":
                f.units[uid]["status"] = "done"
    page = g.page(1280, 720)
    wide, still = g.page(1280, 480), g.page(1280, 480, reduced_motion="reduce")   # too low for both rows of halls at once
    follows = lambda: "Unfollow" in page.locator("#menu-body").inner_text()
    view = lambda p: (lambda d: (d["camera"], d["selected"]))(dbg(p))
    centre = lambda p: (lambda c, s: ((c["x"] + s["width"] / 2) / c["tile"], (c["y"] + s["height"] / 2) / c["tile"]))(dbg(p)["camera"], p.locator("#fort-canvas").bounding_box())
    on_screen = lambda p, u: (lambda c: ((u["x"] + .5) * c["tile"] - c["x"], (u["y"] + .5) * c["tile"] - c["y"]))(dbg(p)["camera"])
    seen = lambda p, at: 0 < at[0] < p.viewport_size["width"] and 0 < at[1] < p.viewport_size["height"]
    time.sleep(1.5)
    for p in (wide, still):
        p.keyboard.press("z")
    d = dbg(wide); w = unit(wide, "demo-1")
    check(d["stop"] and d["stop"]["kind"] == "wait" and abs(d["stop"]["x"] - w["x"]) < 2 and seen(wide, on_screen(wide, w)), "a waiting dwarf is the first stop and in view", (d["stop"], w.get("x"), w.get("y")))
    page.keyboard.press("Tab"); page.keyboard.press("Enter"); page.keyboard.press("f"); time.sleep(.8)
    for key in ("z", "Escape"):
        before, followed = view(page), follows()
        page.keyboard.press("z"); time.sleep(.2); page.keyboard.press("-"); time.sleep(.2)
        inside = page.evaluate("""() => { const c = document.getElementById('fort-canvas').getBoundingClientRect();
          return { fills: c.x === 0 && c.y === 0 && c.width === innerWidth && c.height === innerHeight, calm: fort.debug().calm,
            shown: ['#status-bar', '#menu-pane', '#log-bar', '#replay-bar', '#screen-overlay'].filter(s => document.querySelector(s).getClientRects().length) } }""")
        changed = view(page) != before
        page.keyboard.press(key); time.sleep(.3)
        check(followed and changed and not dbg(page)["calm"] and view(page) == before and follows(), f"{key} gives back camera, tile size, selection and following", (before, view(page), followed, follows()))
    check(inside["calm"] and inside["fills"] and not inside["shown"], "bars and panels are hidden and the map fills the window", inside)
    units = {u["id"]: u for u in dbg(wide)["units"]}
    off = lambda a, b: abs(units[a]["x"] - units[b]["x"]) + abs(units[a]["y"] - units[b]["y"])
    far_one = max(workers, key=lambda uid: off("demo-1", uid))   # a long way from the first stop, and then a long way on
    next_one = max(workers, key=lambda uid: off(far_one, uid))
    for p in (wide, still):
        p.evaluate("""() => { window.path = []; const look = t => { const d = fort.debug(), c = d.camera; if (!d.calm) return;
          path.push([t, (c.x + innerWidth / 2) / c.tile, (c.y + innerHeight / 2) / c.tile, innerWidth / c.tile]); requestAnimationFrame(look) }; requestAnimationFrame(look) }""")
    def at_work(*ids):
        with f.lock:
            for uid in ["demo-1", *workers]:
                f.status(uid, "working" if uid in ids else "done", now())
    at_work(far_one); time.sleep(10); at_work(next_one); time.sleep(2)
    path, cuts = wide.evaluate("path"), still.evaluate("path")
    far = lambda p, a, b: ((p[b][1] - p[a][1]) ** 2 + (p[b][2] - p[a][2]) ** 2) ** .5
    speeds = [far(path, i - 6, i) / (path[i][0] - path[i - 6][0]) * 1000 for i in range(6, len(path))]   # over six frames: the camera moves in whole pixels
    across = path[-1][3]; limit, top = across / 5 + 3, max(speeds, default=0)
    check(across / 12 < top <= limit * 1.15, "the camera glides, never faster than a fifth of the window a second plus 3 tiles", f"{top:.1f} tiles/s, limit {limit:.1f}, {len(path)} frames")
    moves = [far(cuts, i - 1, i) for i in range(1, len(cuts)) if far(cuts, i - 1, i) > .01]
    check(len(cuts) > 100 and 1 <= len(moves) <= 4 and max(moves) > 5, "with reduced motion it cuts and stands still in between", (len(cuts), [round(m, 1) for m in moves]))
    with f.lock:
        for uid in f.units:
            f.status(uid, "done", now())
    t = time.time()
    check(until(lambda: (dbg(wide)["stop"] or {}).get("kind") == "rest" and (dbg(still)["stop"] or {}).get("kind") == "rest", 4), "when nobody works or waits the stops are places of rest", (dbg(wide)["stop"], dbg(still)["stop"]))
    for key, has in (("m", "sound"), ("g", "gfx"), ("Space", "paused")):
        page.keyboard.press("z") if not dbg(page)["calm"] else None
        was = dbg(page)[has]; page.keyboard.press(key); time.sleep(.2)
        check(dbg(page)["calm"] and dbg(page)[has] != was, f"{key} works and stays in the calm view", (was, dbg(page)[has]))
        page.keyboard.press(key) if key != "m" else None
    page.keyboard.press("u"); time.sleep(.2)
    check(not dbg(page)["calm"] and dbg(page)["screen"] == "units", "u leaves the calm view and lists the units", dbg(page)["screen"])
    page.keyboard.press("Escape"); home = view(page)[0]
    page.keyboard.press("z"); time.sleep(.3); a, tile = centre(page), dbg(page)["camera"]["tile"]
    page.mouse.move(700, 400); page.mouse.down(); page.mouse.move(400, 280, steps=6); page.mouse.up(); time.sleep(.5)
    b = centre(page)
    check(not dbg(page)["calm"] and dbg(page)["camera"] != home and abs(b[0] - a[0] - 300 / tile) < 3 and abs(b[1] - a[1] - 120 / tile) < 3, "a drag leaves the calm view and keeps the dragged place", (a, b, tile))
    page.keyboard.press("z"); time.sleep(1)
    target = next((u for u in dbg(page)["units"] if seen(page, on_screen(page, u))), None)
    if target:
        page.mouse.click(*on_screen(page, target)); time.sleep(.3)
    d = dbg(page)
    check(target and not d["calm"] and d["screen"] == "unit" and d["selected"] == target["id"], "a click on a dwarf leaves the calm view and opens him", (target and target["id"], d["selected"], d["screen"]))
    faded = until(lambda: "faded" in (wide.locator("#calm-line").get_attribute("class") or ""), max(1, 14 - (time.time() - t)))
    took = time.time() - t
    check(faded and 9 <= took <= 14, "the line fades about 10 s after the last news", f"{took:.1f} s")


def order(g):
    """What is played for one dwarf and in which order, live and in a replay, and where his bars come down."""
    f, who = g.feed, g.working()[0]
    with f.lock:   # the others rest; he works in the smallest hall, where the walks are short
        for uid, u in f.units.items():
            u["status"] = "working" if uid == who else "done"
        f.units[who]["project"] = "p6"
    one, a, minute = next(u for u in g.state()["units"] if u["id"] == who), now() - 90000000, 60000
    steps = [[0, "status", "working"], [2, "command", "fail", "console"], [6, "command", "ok", "console"], [10, "command", "block", "console", "hook", "not from here"], [14, "read", "ok", "book"], [18, "status", "done"]]
    f.history = lambda day: {"day": day, "from": a, "to": a + 1440 * minute, "units": [one], "events": [[a + t * minute, 0, *what] for t, *what in steps]}
    page, old = g.page(1280, 720), g.page(1280, 720)
    for p in (page, old):
        p.keyboard.press("m")
        p.evaluate("""async id => { const { Band, Sound } = await import('/sound.js'), { TileDrawer } = await import('/draw_tiles.js'), play = Band.prototype.play, spr = TileDrawer.prototype._spr, cue = Sound.prototype.cue;
          window.heard = []; window.bars = []; Band.prototype.play = function (c) { if (c.who === id) heard.push(c.name); return play.call(this, c) };
          Sound.prototype.cue = function (...x) { window.snd = this; return cue.apply(this, x) };
          TileDrawer.prototype._spr = function (ctx, name, ...x) { if (name === 'bars_gold') bars.push(fort.debug().units.find(u => u.id === id).walking); return spr.call(this, ctx, name, ...x) } }""", who)
    def heard(p, n=0):
        return [k for k, _ in itertools.groupby(p.evaluate("heard")[n:])]
    def told(*moves):
        """T3 tells all this in one breath; the returned function says what has been played since."""
        n = page.evaluate("() => { if (window.snd) snd.last = {}; return heard.length }")   # the least time between two of a kind is not the matter here
        with f.lock:
            for move, *args in moves:
                move(*args)
        return lambda: heard(page, n)
    old.keyboard.press("l"); until(lambda: dbg(old)["screen"], 3); time.sleep(.4); old.keyboard.press("Enter")
    old.wait_for_function("() => window.fort.debug().mode === 'replay'", timeout=15000); old.locator("#replay-bar button", has_text="60x").first.click()
    ask = {"by": "t3", "kind": "command", "l": "node", "cmd": "node --test", "r": "", "t": now(), "options": demo.ALLOW}
    for answer, end, want in (("allow", ("ok",), ["waiting", "allowed", "command", "ok", "done"]), ("refuse", ("block", "you", ""), ["waiting", "block", "done"])):
        page.evaluate("bars.length = 0")
        got = told((f.status, who, "working", now()), (f.start, answer, who, "command", now(), "Run the tide tests", "console", "node"), (f.status, who, "waiting", now(), "", ask))
        until(lambda: False in page.evaluate("bars"), 8); drawn = page.evaluate("bars")
        check(False in drawn and True not in drawn, "his bars come down when he has come to the door, not on his way", collections.Counter(drawn))
        told((f.end, answer, now(), *end), (f.status, who, "done", now()))
        until(lambda: got()[-1:] == ["done"], 12); check(got() == want, f"you {answer} it, and only what belongs to it is heard, the finish last", got())
    got = told((f.status, who, "working", now()), (f.start, "r", who, "read", now(), "deploy.env", "book", "Read"), (f.end, "r", now(), "block", "rule", "a secret file"))
    time.sleep(3.5); check(got() == ["block"], "a refused look into a book gives the shield, and no book", got())
    got = told((f.start, "s", who, "store", now(), "", "quill"), (f.end, "s", now(), "ok"), (f.status, who, "done", now()))
    until(lambda: got()[-1:] == ["done"], 12); check(got() == ["store", "done"], "a checkpoint that took no time is put down before he rests", got())
    got = told((f.start, "late", who, "store", now(), "", "quill"), (f.end, "late", now(), "ok"))
    time.sleep(2.5); check(got() == [] and unit(page, who)["status"] == "done", "one that comes after the finish is silent", got())
    n = page.evaluate("id => ({ ...snd.sim.liveUnits.get(id).n })", who); told((f.status, who, "working", now()), (f.start, "gone", who, "command", now(), "Count the gulls", "console", "node"))
    until(lambda: unit(page, who)["kind"] == "command"); said = dbg(page)["log"]; got = told((f.end, "gone", now(), "gone"), (f.start, "gone too", who, "read", now(), "tide.md", "book", "Read"), (f.end, "gone too", now(), "gone"))
    until(lambda: unit(page, who)["kind"] is None); left = [unit(page, who)["shown"], *{c["state"] for c in dbg(page)["consoles"]} - {"off"}]
    time.sleep(2); check(left == [None] and got() == [] and page.evaluate("id => ({ ...snd.sim.liveUnits.get(id).n })", who) == n and dbg(page)["log"] == said, "a call that T3 has deleted is put away in silence and not counted", (left, got(), n))
    told((f.status, who, "done", now())); time.sleep(1)
    got = told()   # his next stroke is due in the very moment in which the command ends
    page.evaluate("id => { const u = snd.sim.liveUnits.get(id); u.path = []; u.sparkTimer = 0; u.acts = [{ k: 'command', t: 1, s: 'ok', left: 1 }] }", who)
    until(lambda: "done" in got(), 3); time.sleep(.3); check(got() == ["ok", "done"], "nobody strikes after the end", got())
    until(lambda: heard(old)[-1:] == ["done"], 20); check(heard(old) == ["fail", "command", "block", "read", "done"], "a replay tells a failure or a refusal when it happens, and no work after it", heard(old))


def quiet(g):
    """The calm view in odd moments: another window, a pause, the end of a replay, two dwarves of one name, a request while it rests."""
    f, ids, pairs, a = g.feed, [], {}, now() - 90000000
    first = lambda uid: functools.reduce(lambda h, c: (h ^ ord(c)) * 16777619 & 0xffffffff, uid, 2166136261) % 56   # names.js: which first name an id gets
    while len(ids) < 2:
        uid = f"twin-{len(pairs)}"; ids = [pairs.setdefault(first(uid), uid), uid] if first(uid) in pairs else pairs.update({first(uid): uid}) or ids
    with f.lock:
        for uid, u in f.units.items():
            u["status"] = "done"
        rest = [uid for uid in f.units if uid not in ("demo-1", f.asleep)][:2]
        for new, uid, hall in zip(ids, rest, ("p0", "p13")):
            f.units[new] = {**f.units.pop(uid), "id": new, "model": "claude-opus-5-6", "project": hall, "parent": None}
        for n, (uid, cmd) in enumerate(zip(ids, ("git push origin main", "npm publish"))):
            f.status(uid, "waiting", now() + n, "", {"by": "t3", "kind": "command", "l": cmd, "cmd": cmd, "r": "", "t": now() + n, "options": demo.ALLOW})
    one = next(u for u in g.state()["units"] if u["id"] == "demo-1")
    f.history = lambda day: {"day": day, "from": a, "to": a + 86400000, "units": [one], "events": [[a, 0, "status", "working"], [a + 86000000, 0, "status", "done"]]}
    page, small, old = g.page(1280, 720), g.page(700, 600), g.page(1280, 720)
    line = lambda p: p.locator("#calm-line").inner_text()
    centre = lambda p: (lambda c, s: ((c["x"] + s["width"] / 2) / c["tile"], (c["y"] + s["height"] / 2) / c["tile"]))(dbg(p)["camera"], p.locator("#fort-canvas").bounding_box())
    near = lambda p, uid: (lambda s, u: s and s["kind"] == "wait" and abs(s["x"] - u["x"]) < 2 and abs(s["y"] - u["y"]) < 2)(dbg(p)["stop"], unit(p, uid))
    twins = [unit(page, uid) for uid in ids]
    check(twins[0]["name"] == twins[1]["name"] and twins[0]["y"] == twins[1]["y"] and {"p0", "p13"} <= set(dbg(page)["halls"]) and len(dbg(page)["halls"]) == 4,
          "both requests share the first row even when their projects are far apart in the feed", twins)
    old.keyboard.press("l"); until(lambda: dbg(old)["screen"], 3); time.sleep(.4); old.keyboard.press("Enter")
    old.wait_for_function("() => window.fort.debug().mode === 'replay'", timeout=15000); press(old, old.locator(".seek-track"), .996); old.keyboard.press("z")
    for key, axis in (("ArrowRight", "x"), ("ArrowDown", "y")):   # to the last corner of the map
        before = None
        while (here := dbg(page)["camera"][axis]) != before:
            before = here; page.keyboard.press(key)
    page.keyboard.press("z"); small.keyboard.press("z")
    shared = dbg(page)["camera"]
    check(until(lambda: '"git push origin main"' in line(page), 8) and near(page, ids[0]), "the line tells what the dwarf in the picture asks for", line(page))
    check(until(lambda: near(page, ids[1]) and '"npm publish"' in line(page), 14), "and what the other one of that name asks for, when it goes on to him", (line(page), dbg(page)["stop"]))
    check(dbg(page)["camera"] == shared, "the message changes without scrolling between visible requests", shared)
    until(lambda: near(small, ids[1]), 3)   # it is on its way
    while dbg(small)["camera"]["tile"] < 48:
        small.keyboard.press("+")
    small.evaluate("""() => { window.path = []; const look = t => { const c = fort.debug().camera; path.push([t, (c.x + innerWidth / 2) / c.tile, (c.y + innerHeight / 2) / c.tile]); requestAnimationFrame(look) }; requestAnimationFrame(look) }""")
    check(until(lambda: line(old) == "The replay is over. z or Escape: back.", 6), "at the end of a replay the line says so", line(old))
    time.sleep(7); way = small.evaluate("path")
    speeds = [((way[i][1] - way[i - 12][1]) ** 2 + (way[i][2] - way[i - 12][2]) ** 2) ** .5 / (way[i][0] - way[i - 12][0]) * 1000 for i in range(12, len(way))]
    across = 700 / 48; top = max(speeds, default=0) / across
    check(.1 < top <= .23, "larger tiles during a glide do not make it faster than a fifth of the window a second", f"{top:.2f}, {len(way)} frames")
    with f.lock:
        for uid in ids:
            f.status(uid, "done", now())
    check(until(lambda: (dbg(page)["stop"] or {}).get("kind") == "rest", 4), "nobody waits any more: a place of rest", dbg(page)["stop"])
    time.sleep(1)
    with f.lock:
        f.units["demo-1"]["project"] = "p4"; f.status("demo-1", "waiting", now(), "", {"by": "t3", "kind": "command", "l": "docker", "cmd": "docker volume prune", "r": "", "t": now(), "options": demo.ALLOW})
    check(until(lambda: (dbg(page)["stop"] or {}).get("kind") == "wait", 2.5), "who needs you is shown at once, also during a rest", dbg(page)["stop"])
    time.sleep(6); page.keyboard.press("Space"); check(until(lambda: line(page) == "Paused. Space: go on.", 2), "a pause is told", line(page))
    before = centre(page); page.set_viewport_size({"width": 1500, "height": 840}); time.sleep(.5); after = centre(page)
    check(abs(before[0] - after[0]) < .2 and abs(before[1] - after[1]) < .2 and dbg(page)["calm"], "another window size keeps the middle of the picture, also in a pause", (before, after))
    page.keyboard.press("z"); time.sleep(.3); home = dbg(page)["camera"]; page.keyboard.press("ArrowRight"); page.keyboard.press("ArrowDown"); time.sleep(.2)
    check(home == dbg(page)["camera"] and not dbg(page)["calm"], "the view that comes back stays inside the map", (home, dbg(page)["camera"]))


GiB = 1024 ** 3
MAKERS = [("nvidia", "GeForce RTX 4090", "NVIDIA GeForce RTX 4090", 24), ("amd", "Radeon RX 7900 XTX", "AMD Radeon RX 7900 XTX", 24), ("intel", "Arc B580", "Intel Arc B580", 12)]


def cards(n, load=None):
    """n graphics cards of all makers, each with numbers of its own."""
    return [gpu(f"card{i}", maker, name, load=5 + 4 * i if load is None else load, used=(i % 11 + 1) * size * GiB // 12, total=size * GiB, temp=40 + i, watts=100.4 + i)
            for i in range(n) for maker, name, _, size in [MAKERS[i % 3]]]


def reading(gpus, cpu=42, ram=.6):
    return {"t": now(), "cpu": {"name": "Ryzen 9 9950X", "threads": 32, "load": cpu, "temp": 71}, "ram": {"used": round(ram * 96 * GiB), "total": 96 * GiB}, "swap": {"used": 2 * GiB, "total": 32 * GiB}, "gpus": gpus}


# While window.older, the answers are those of a server from before it told of the computer and of its own start.
OLDER = r"""window.older = true; const real = window.fetch; window.fetch = async (...a) => { const r = await real(...a); if (!/api\/(state|events)/.test(r.url)) return r;
  const told = await r.json(); if (window.older) { delete told.machine; delete told.run }
  return new Response(JSON.stringify(told), { status: r.status, headers: { 'Content-Type': 'application/json' } }) }"""


def health(g):
    """The computer and the AI limits in words: any number of cards, providers and things nobody knows, on five widths and a phone."""
    g.computer(reading(cards(1)))
    sizes = ((2048, 1536), (1600, 900), (1280, 720), (1000, 800), (900, 700))
    pages, phone = [g.page(*size) for size in sizes], g.page(390, 844, **PHONE)
    page, line = pages[0], lambda p: flat(p.locator(".status-health").inner_text())
    told = lambda p, n: until(lambda: len((dbg(p)["health"] or {}).get("gpus", [])) == n, 4)
    whole = """() => { const bar = document.getElementById('status-bar'), b = bar.getBoundingClientRect(), all = [...bar.querySelectorAll('*')].filter(e => e.getClientRects().length).map(e => e.getBoundingClientRect());
      return bar.scrollWidth <= bar.clientWidth + 1 && all.every(r => r.left >= b.left - 1 && r.right <= b.right + 1 && r.height < 2 * parseFloat(getComputedStyle(bar).lineHeight)) }"""
    less = "() => document.querySelectorAll('#status-bar.status-tight, #status-bar .hidden').length"
    wrong, cut, early, forms = [], [], [], {}
    for n in (0, 1, 2, 4, 5, 8, 20):
        some = cards(n); g.computer(reading(some, 100 if n == 4 else 42, .97 if n == 4 else .6))
        vram = f" vram {int(100 * sum(c['used'] for c in some) / sum(c['total'] for c in some) + .5)}%" if n else ""
        first = f"cpu {100 if n == 4 else 42}% ram {97 if n == 4 else 60}%"
        single, mean = " gpu " + " ".join(f"{c['load']}%" for c in some), f" {n} gpus {int(sum(c['load'] for c in some) / max(1, n) + .5)}%"
        for p, (w, _) in zip(pages, sizes):
            may = {first + part + vram for part in ([""] if not n else [single] if n == 1 else [mean] if n > 4 else [single, mean])}
            if not told(p, n) or not until(lambda: line(p) in may, 1):
                wrong.append((w, n, line(p), may))
            if not p.evaluate(whole):
                cut.append((w, n, flat(p.locator("#status-bar").inner_text())))
            if n in (2, 4):
                forms[w, n] = single in line(p)
                if single in line(p) and p.evaluate(less):
                    early.append((w, n, flat(p.locator("#status-bar").inner_text())))
        if n == 20:
            page.keyboard.press("e"); until(lambda: page.locator(".h-row").count() == 43, 4)
            rows = [flat(x) for x in texts(page, ".h-row")]
            want = [[f"gpu {i + 1} ", f" {c['load']}% ", MAKERS[i % 3][2].lower(), f"{c['temp']} °c, {c['watts']:.0f} w"] for i, c in enumerate(some)]
            lost = [w for i, w in enumerate(want) if not all(x in rows[3 + 2 * i] for x in w) or f"{some[i]['used'] / GiB:.1f} / {some[i]['total'] // GiB}.0 gb" not in rows[4 + 2 * i]]
            check(len(rows) == 43 and not lost, "e lists CPU, RAM, swap and each of 20 cards with its own load, model, heat, watts and memory", (len(rows), lost[:2], rows[3:5]))
            page.screenshot(path=OUT / "health.png"); page.keyboard.press("Escape")
    check(not wrong, "the status line tells CPU, RAM, the load of the cards and their memory for 0 to 20 cards", wrong[:3])
    check(not cut, "the status line stays on one row and nothing is cut off", cut[:3])
    check(not early and all(forms[w, 2] for w in (2048, 1600, 1280)) and forms[1600, 4] and not forms[900, 4], "where it is too narrow, only the date goes before the cards become their average", (early[:3], forms))
    spots = lambda p: p.evaluate("[...document.querySelectorAll('.h-item')].map(e => Math.round(e.getBoundingClientRect().left))")
    was = []
    for cpu in (5, 55, 100):
        g.computer(reading(cards(1), cpu)); until(lambda: line(page).startswith(f"cpu {cpu}%"), 3); was.append(spots(page))
    check(len(was[0]) == 4 and was[0] == was[1] == was[2], "the words stay in their places when a number grows", was)
    strange = [gpu("a", "nvidia", "T400 4GB", asleep=True), gpu("b", "amd", "Radeon 780M", load=12, used=3 * GiB, total=46 * GiB, shared=True), gpu("c", "intel", "Arc B580", used=2 * GiB, total=12 * GiB, part=True),
               gpu("d", "", "Some card"), gpu("e", "nvidia", "Tesla K80", load=0, used=5 * GiB)]
    g.computer({**reading(strange), "cpu": {"name": "", "threads": None, "load": None, "temp": None}, "swap": None}); told(page, 5); page.keyboard.press("e"); time.sleep(.4)
    said = flat(page.locator("#screen-overlay").inner_text())
    parts = {"asleep": "asleep. it is not asked, because that would wake it.", "memory of the computer": "it uses the computer's ram.", "own programs": "only your own programs are counted.", "an unknown load": "it does not tell how busy it is.",
             "a size without an end": "5.0 gb", "an unknown CPU": "cpu ░░░░░░░░░░░░░░░░░░░░ ?"}
    check(all(x in said for x in parts.values()), "the screen says what is not known of a card, and why", [k for k, x in parts.items() if x not in said])
    check(line(page) == "cpu ? ram 60% 5 gpus 4% vram 17%", "cards that tell nothing and memory that is only shared are left out of the sums", line(page))
    check(not re.search(r"undefined|\bnan\b|\bnull\b|infinity|\[object", text(page)), "and nothing is broken text", re.findall(r".{20}(?:undefined|\bnan\b|\bnull\b|infinity).{10}", text(page))[:3])
    page.keyboard.press("Escape")
    g.computer(reading([gpu(who, who, name, load=30, used=used * GiB, total=48 * GiB, shared=True) for who, name, used in (("amd", "Radeon 780M", 6), ("intel", "UHD Graphics 770", 3))]))
    check(until(lambda: line(page) == "cpu 42% ram 60% gpu 30% 30% vram 19%", 3), "the RAM that two cards share counts once", line(page))
    names = [f"{who} · {span}" for who in ("Claude", "Codex", "Gemini", "Mistral", "A provider with a long name") for span in ("Weekly", "5-hour")] + ["Claude · Opus Weekly", "Local"]
    with g.feed.lock:
        g.feed.limits = [{"name": name, "left": 95.0 - 7 * n, "resets": now() + (n - 1) * 3600000, "at": now()} for n, name in enumerate(names)]
    page.keyboard.press("e"); rows = until(lambda: (r := [flat(x) for x in texts(page, ".h-lim-row")])[11:] and r, 4) or []
    check(len(rows) == 12 and all(name.lower() in row and f"{95 - 7 * n}% left" in row for n, (name, row) in enumerate(zip(names, rows))), "e lists the limits of all AI providers", rows[:3])
    tok_rows = [flat(x) for x in texts(page, ".h-tok-row")]
    check(any("local" in r and "62.4m" in r for r in tok_rows) and any("codex" in r and "148.2m" in r for r in tok_rows), "e lists 24h burned tokens including local", tok_rows[:4])
    check(["resets in" in row for row in rows] == [False, False] + [True] * 10, "a limit that has been reset meanwhile says no time", rows[:3])
    g.computer(reading([gpu("a", "nvidia", "RTX PRO 6000 Blackwell Max-Q Workstation Edition", load=100, used=90 * GiB, total=96 * GiB, temp=101, watts=300)])); cut = []
    for p, w in [*zip(pages, [w for w, _ in sizes]), (phone, 390)]:
        p.keyboard.press("e") if p is not page else None
        if not until(lambda: "workstation edition" in text(p) and p.locator(".h-lim-row").count() == 12, 4):
            cut.append((w, "the names did not come"))
        cut += [(w, x) for x in p.evaluate("[...document.querySelectorAll('.h-name, .h-model, .h-extra, .h-lim-row > *')].filter(e => e.scrollWidth > e.clientWidth + 1 || e.getBoundingClientRect().right > innerWidth + 1 || !e.getClientRects().length && e.textContent).map(e => e.textContent)")]
        p.screenshot(path=OUT / f"health_{w}.png"); p.keyboard.press("Escape") if p is not page else None
    check(not cut, "long names of cards and providers can be read whole", cut[:4])
    page.keyboard.press("Escape"); side = page.locator("#side-list").inner_text().lower().split("\n")
    check(sum(re.search(r"\d+%", x) is not None for x in side) == 7 and any("e 5 more" in x for x in side) and "local" in side and "claude week" not in side, "the list beside the map shows the seven with the least left", side)
    page.locator("#side-list button", has_text="5 more").click(); check(until(lambda: dbg(page)["screen"] == "health", 2), "e 5 more opens the screen with all of them", dbg(page)["screen"]); page.keyboard.press("Escape")
    racks = page.evaluate("""async limits => { const { World } = await import('/world.js'); const w = new World(); w.syncProjects([{ id: 'p', name: 'p', today: 1 }], limits, false); return w.racks.map(l => [l.name, l.left]) }""", g.feed.limits)
    check(racks == [["Claude · Opus Weekly", 25], ["Mistral · 5-hour", 46], ["A provider with a long name · 5-hour", 32], ["Local", 18]], "the Great Hall has one rack for each provider, for the four with the least left", racks)
    pace = page.evaluate("""async () => {
      const { World } = await import('/world.js'), { aheadOf } = await import('/names.js'), H = 3600000, w = new World(), at = { now: 1e10 };
      w.clock = () => at.now;
      const lim = (name, left, more) => ({ name, left, span: 10 * H, resets: 1e10 + 6 * H, ...more }), list = [lim('Early', 30), lim('Even', 60), lim('Near', 57), lim('Timeless', 30, { span: null })];
      const show = () => { w.syncProjects([{ id: 'p', name: 'p', today: 1 }], list, false); const all = w.kegs.filter(k => k.spr.startsWith('keg_') && k.spr !== 'keg_rack').map(k => k.spr.slice(4)); return [0, 1, 2, 3].map(n => all.slice(n * 10, n * 10 + 10).filter(s => s === 'early').length) };
      const first = show(); at.now += 2 * H; const later = show(); at.now += 5 * H;
      return [first, later, show(), list.map(l => aheadOf(l, 1e10)), aheadOf(lim('Over', 0, { resets: 1e10 + 99 * H }), 1e10)];
    }""")
    check(pace == [[3, 0, 0, 0], [1, 0, 0, 0], [0, 0, 0, 0], [30, 0, 0, 0], 100], "the barrels used ahead of pace are red, fewer as time goes by, and none without a known time", pace)
    page.keyboard.press("Space"); g.computer(reading(cards(1), 77)); check(until(lambda: line(page).startswith("cpu 77%"), 3) and dbg(page)["paused"], "the numbers go on in a pause", line(page)); page.keyboard.press("Space")
    press(page, page.locator(".status-health")); check(dbg(page)["screen"] == "health", "a slow press on the numbers opens the screen", dbg(page)["screen"]); page.keyboard.press("Escape")
    g.computer(reading(cards(8))); below = lambda: flat(phone.locator("#menu-pane").inner_text())
    check(until(lambda: re.search(r"this computer.*cpu 42% ram 60% 8 gpus 19%", below()), 4), "a phone tells it below the map", below()[-160:])
    phone.locator(".side-health").click(); time.sleep(.4)
    check(dbg(phone)["screen"] == "health" and phone.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('#screen-overlay *')].every(e => e.getBoundingClientRect().right <= innerWidth + 1)"), "and its screen fits", dbg(phone)["screen"])
    phone.screenshot(path=OUT / "health_phone.png")
    g.computer(None); check(until(lambda: line(page) == "cpu ?", 3), "a computer that cannot be read is told as cpu ?", line(page))
    page.keyboard.press("e"); time.sleep(.3); check("the computer cannot be read right now" in text(page), "and the screen says so"); page.keyboard.press("Escape")
    g.computer(reading(cards(2))); page.keyboard.press("l"); time.sleep(.6); page.keyboard.press("Enter"); page.wait_for_function("() => window.fort.debug().mode === 'replay'", timeout=15000); time.sleep(.3)
    bar = page.locator("#status-bar").inner_text(); check("CPU" not in bar and not dbg(page).get("health"), "a replay does not show today's computer", bar); page.keyboard.press("Escape")
    check(until(lambda: line(page).startswith("cpu 42%"), 3), "back in live, the numbers are there again")
    before = g.page(1280, 720, init=OLDER)
    check(before.locator(".status-health").count() == 0 and "CPU" not in before.locator("#status-bar").inner_text(), "with an older server the status line is as before", before.locator("#status-bar").inner_text())
    before.keyboard.press("e"); time.sleep(.3); check("this server does not tell how busy the computer is" in text(before) and before.locator(".h-lim-row").count() == 12, "and the screen says why, with the limits below"); before.keyboard.press("Escape")
    before.evaluate("window.older = false"); check(until(lambda: line(before).startswith("cpu 42%") if before.locator(".status-health").count() else False, 3), "a newer server takes over: the numbers come")
    before.evaluate("window.older = true"); check(until(lambda: before.locator(".status-health").count() == 0 and dbg(before).get("health") is None, 3), "an older one again: they go, no old reading stays", flat(before.locator("#status-bar").inner_text()))


# The very first question fails. Later hold = { state: [before it is asked, before its answer is heard] } holds one up, for so many ms, and most tells how
# many were on their way at once. The page has no clock of its own for whole states.
LATE = r"""const real = window.fetch, every = window.setInterval, rest = ms => new Promise(go => setTimeout(go, ms)); let first = true, open = 0; window.hold = {}; window.most = 0;
  window.setInterval = (f, ms, ...x) => ms === 30000 ? 0 : every(f, ms, ...x);
  window.fetch = async (...a) => { const name = /state|events/.exec(a[0])?.[0]; if (!name) return real(...a);
    const [before, after] = hold[name] || [0, 0]; delete hold[name]; window.most = Math.max(most, ++open);
    try { if (before) await rest(before); const r = await real(...a); if (first) { first = false; await r.arrayBuffer(); return new Response('{}', { status: 503 }) }
      if (after) await rest(after); return r } finally { open-- } }"""


def late(g):
    """An answer that comes late, or from a server that was started again meanwhile, brings nothing old back and nothing twice."""
    f, (who, other) = g.feed, g.working()[:2]
    def quietly(uid, status):   # what a restart finds: something has changed, and no event tells it
        with f.lock:
            f.units[uid].update(status=status, since=now())
    g.computer(reading(cards(1), 5)); page = g.page(1280, 720, init=LATE); log = dbg(page)["log"]
    check(any("Strike the earth" in x for x in log) and not any("has arrived" in x for x in log), "when the first question fails, the dwarves do not all arrive anew", log[:3])
    page.evaluate("""async () => { const { Simulation } = await import('/sim.js'), S = Simulation.prototype, state = S.applyState, events = S.applyEvents; let has = 0; window.cpu = []; window.told = []; window.twice = [];
      S.applyState = function (d, ...x) { has = d.cursor; return state.call(this, d, ...x) };
      S.applyEvents = function (e) { told.push(...e.map(x => x.i)); twice.push(...e.filter(x => x.i <= has)); return events.call(this, e) };
      const look = () => { const h = fort.debug().health, is = h ? h.cpu.text : null; if (is !== cpu.at(-1)) cpu.push(is); requestAnimationFrame(look) }; look() }""")
    for held, waits, key, case in (("{ state: [0, 1500] }", "", "t", "a late state"), ("{ events: [1500, 0], state: [0, 1650] }", "events", "b", "a state asked for later and sampled earlier")):
        g.computer(reading(cards(1), 5)); until(lambda: page.evaluate("cpu.at(-1)") == "5%", 3); page.evaluate(f"cpu.splice(0, cpu.length - 1); window.hold = {held}")
        page.wait_for_function(f"() => !hold['{waits}']"); page.keyboard.press(key); time.sleep(.4); g.computer(reading(cards(1), 55)); time.sleep(3.5)
        check(page.evaluate("cpu") == ["5%", "55%"], f"{case} does not bring back the old numbers of the computer", page.evaluate("cpu"))
    with f.lock:
        f.limits = [{**f.limits[0], "left": 3.0}, *f.limits[1:]]   # no event tells it
    page.evaluate("window.hold = { state: [0, 1500] }"); page.keyboard.press("e"); time.sleep(.4)
    with f.lock:
        f.status(who, "failed", now())
    time.sleep(2.5); check("3%" in texts(page, ".h-lim-row")[0].split() and unit(page, who)["status"] == "failed", "a late state is not thrown away when events happen meanwhile", texts(page, ".h-lim-row")[:1])
    with f.lock:
        f.status(who, "done", now())
    page.evaluate("window.hold = { events: [0, 1500] }"); page.wait_for_function("() => !hold.events"); page.keyboard.press("b"); time.sleep(2.5)
    check(page.evaluate("twice.length") == 0 and unit(page, who)["status"] == "done", "events that a whole state already holds are not told again", page.evaluate("twice"))
    check(page.evaluate("most") == 1, "there is one question at a time", page.evaluate("most"))
    with f.lock:
        f.status(who, "working", now())
    check(until(lambda: f.seq in page.evaluate("told"), 3), "the next events come as ever", page.evaluate("told"))
    quietly(other, "failed"); server.Handler.run = "second"
    check(until(lambda: unit(page, other)["status"] == "failed", 3), "a restart is noticed when the new server has counted as far as the old one", unit(page, other))
    page.keyboard.press("Escape"); page.keyboard.press("Space"); quietly(other, "done"); server.Handler.run = "third"; time.sleep(2.5)
    check(unit(page, other)["status"] == "failed", "a pause stands still, also when the server is started again", unit(page, other))
    page.keyboard.press("Space"); check(until(lambda: unit(page, other)["status"] == "done", 2), "and after it the page is up to date", unit(page, other))
    with f.lock:
        f.log.clear(); f.seq = 3
    quietly(other, "failed"); server.Handler.run = "fourth"
    check(until(lambda: unit(page, other)["status"] == "failed", 3), "a restart is noticed when the new server has counted less", unit(page, other))
    with f.lock:
        f.status(other, "working", now())
    check(until(lambda: unit(page, other)["status"] == "working", 3), "and its events come", unit(page, other))


def works(g):
    """The mill, the cistern and the smelters show what is true, in both looks, and open the screen with the numbers."""
    def tell(load, ram, vram):
        g.computer(reading([{**c, "used": round(vram * c["total"])} for c in cards(3, load)], load, ram))
    with g.feed.lock:   # nobody works or waits: the calm view goes from one place of rest to the next
        for u in g.feed.units.values():
            u["status"] = "done"
    tell(0, .1, .1)
    page, still, letters, before = pages = [g.page(1280, 720, **kw) for kw in ({}, {"reduced_motion": "reduce"}, {"init": "localStorage.setItem('vibe-castle-gfx', '0')"}, {"init": OLDER})]
    for p in pages:
        for _ in range(24):
            p.keyboard.press("ArrowRight"); p.keyboard.press("ArrowUp")
        p.evaluate("""async () => { const c = document.getElementById('fort-canvas'), ctx = c.getContext('2d'), wait = () => new Promise(requestAnimationFrame);
          const look = (x, y, w, h) => { const m = fort.debug().camera, t = m.tile, d = ctx.getImageData(x * t - m.x, y * t - m.y, w * t, h * t).data; let light = 0, sum = 0;
            for (let i = 0; i < d.length; i += 4) { light += d[i] + d[i + 1] + d[i + 2]; sum = (Math.imul(sum, 31) + d[i] + 256 * d[i + 1] + 65536 * d[i + 2]) | 0 } return [light / d.length, sum] };
          window.light = (...at) => look(...at)[0];
          window.pictures = async (...at) => { const seen = new Set(); for (const end = performance.now() + 1200; performance.now() < end; await wait()) seen.add(look(...at)[1]); return seen.size };
          const { Calm } = await import('/calm.js'), update = Calm.prototype.update; Calm.prototype.update = function (dt) { return update.call(this, 8 * dt) } }""")
    seen, turns = {p: [] for p in pages[:3]}, {p: [] for p in pages[:3]}
    for step in ((0, .1, .1), (0, .5, .5), (0, .9, .9), (50, .9, .1), (100, .9, .1), None):
        tell(*step) if step else g.computer(None)
        for p in seen:
            until(lambda: [(h := dbg(p)["health"]) and h[k]["text"] for k in ("cpu", "ram")] == ([f"{step[0]}%", f"{step[1]:.0%}"] if step else [None, None]), 3)
        time.sleep(1.4)
        for p in seen:
            seen[p].append([p.evaluate(f"light({at})") for at in ("56, 6, 6, 3", "64, 5, 19, 4")])
            p.evaluate("() => { window.wheel = pictures(46, 2, 3, 1.5) }")   # dry upper half, clear of spray
        for p in seen:
            turns[p].append(p.evaluate("() => window.wheel"))
        page.screenshot(path=OUT / f"works{'' if step else '_unread'}.png")
    rises = lambda *x: all(b > a + 1 for a, b in zip(x, x[1:]))
    for p, look in ((page, "graphics"), (still, "reduced motion"), (letters, "text")):
        water, fire = zip(*seen[p])
        check(rises(*water[:3]), f"{look}: the water rises with the RAM", [round(x, 1) for x in water])
        check(rises(*fire[:3]), f"{look}: the magma rises with the VRAM", [round(x, 1) for x in fire[:3]])
        check(rises(fire[0], *fire[3:5]), f"{look}: the glow rises with the load of the cards", [round(x, 1) for x in (fire[0], *fire[3:5])])
        check(water[5] <= water[0] and fire[5] < fire[3], f"{look}: works of a computer that cannot be read are empty and dark", [round(x, 1) for x in (water[5], fire[5])])
    check(turns[page][:3] == turns[letters][:3] == [1, 1, 1], "the wheel stands still while the CPU rests", (turns[page], turns[letters]))
    check(turns[page][4] > turns[page][3] > 1 and turns[letters][4] > 1, "it turns when the CPU works, and faster the more it has to do", (turns[page], turns[letters]))
    check(set(turns[still]) == {1}, "with reduced motion it never turns", turns[still])
    tell(100, .9, .9)
    def click(p, x, y):
        m, box = dbg(p)["camera"], p.locator("#fort-canvas").bounding_box()
        p.mouse.click(box["x"] + (x + .5) * m["tile"] - m["x"], box["y"] + (y + .5) * m["tile"] - m["y"]); time.sleep(.3)
        d = dbg(p); p.keyboard.press("Escape"); return d["screen"], d["calm"]
    spots = {"mill": (47, 3), "cistern": (58, 7), "smelters": (73, 6)}
    opened = {name: click(page, *at)[0] for name, at in spots.items()}
    check(set(opened.values()) == {"health"}, "a click on a building opens the numbers", opened)
    check({click(before, *at)[0] for at in spots.values()} == {None}, "with an older server there are no works")
    g.computer(reading(cards(8, 50), 100, .9))
    until(lambda: len((dbg(page)["health"] or {"gpus": []})["gpus"]) == 8, 3); time.sleep(.3)
    seams = page.evaluate("""async () => { const { smelterSlots } = await import('/works.js'), { slots } = smelterSlots(8), m = fort.debug().camera, t = m.tile, ctx = document.getElementById('fort-canvas').getContext('2d');
      return slots.slice(1).filter((s, i) => slots[i].x + slots[i].w === s.x).map(s => [5.5, 6.5, 7.5, 8.5].map(y => [...ctx.getImageData(s.x * t - m.x, y * t - m.y, 1, 1).data.slice(0, 3)].join()).every(ink => ink === '20,12,28')) }""")
    check(len(seams) == 7 and all(seams), "a dark line parts furnaces that stand side by side", seams)
    for p, look in ((page, "graphics"), (letters, "text")):
        p.keyboard.press("h"); time.sleep(.6)
        far = p.evaluate("""async () => { const P = CanvasRenderingContext2D.prototype, { fillText, drawImage } = P, { width } = document.getElementById('fort-canvas'), m = fort.debug().camera, boards = []; let next = null;   // also on the kept picture, which is at least as large
          const add = (words, x, y, end) => { const at = boards.at(-1); if (at && next === x + ',' + y) at[0] += words; else boards.push([words, (x + m.x) / m.tile]); next = end + ',' + y };
          P.fillText = function (s, x, y) { if (this.canvas.width >= width) add(s, x, y, x + this.measureText(s).width); fillText.apply(this, arguments) };
          P.drawImage = function (img, sx, sy, sw, sh, x, y, w) { if (this.canvas.width >= width && sw === 8 && sh === 8 && w === 8) add(String.fromCharCode(sx / 8), x, y, x + w); drawImage.apply(this, arguments) };
          await new Promise(done => setTimeout(done, 150)); Object.assign(P, { fillText, drawImage });
          return [m.tile, boards.filter(([s]) => /^(CPU|RAM|NEXT|VIBE)/.test(s))] }""")
        words = {re.sub(r"(?<=TASK ).*", "", s): x for s, x in far[1]}
        check(far[0] == 8 and {"CPU 100%", "RAM 90%", "NEXT TASK ", "VIBE CASTLE"} <= set(words), f"{look}: from far away the boards still have all their words", far)
        check(words.get("CPU 100%", 0) >= 49, f"{look}: and the one of the mill hangs beside its wheel", words)
        p.keyboard.press("h"); time.sleep(.4)
    stops = {page: [], before: []}
    for p in stops:
        p.keyboard.press("z")
    end = time.time() + 14
    while time.time() < end and any(len(x) < 3 for x in stops.values()):
        for p, x in stops.items():
            if (at := dbg(p)["stop"]) and at not in x[-1:]:
                x.append(at)
                if at["x"] == 64:
                    time.sleep(1.2); p.screenshot(path=OUT / "calm_works.png"); inside = click(p, *spots["mill"]); p.keyboard.press("z")
        time.sleep(.1)
    at = {p: [round(s["x"]) for s in x] for p, x in stops.items()}
    check(64 in at[page] and 64 not in at[before] and len(at[before]) > 2, "the calm view rests at the works too, if there are any", (at[page], at[before]))
    check(inside == ("health", False), "a click there leaves the calm view and opens the numbers", inside)
    for older, want in ((False, "health"), (True, None)):
        before.evaluate("x => { window.older = x }", older); before.keyboard.press("Escape"); got = []
        there = until(lambda: got.append([click(before, *at)[0] for at in spots.values()]) or set(got[-1]) == {want}, 5)
        check(there and dbg(before)["blocked"] == 0, "the works go when the server tells no more of the computer" if older else "the works are built when a newer server takes over", got)


def land(g):
    """The brook, bridge, works and castle agree with the paths in the world."""
    page = g.page()
    cases = page.evaluate("""async () => {
      const { World } = await import('/world.js'), { setPath } = await import('/path.js');
      const { MILL_WHEEL: wheel, worksHit } = await import('/works.js');
      return [true, false].map(works => {
        const w = new World(); w.syncProjects([{ id: 'p', name: 'p', work: 1 }], [], works);
        const at = (x,y) => w.furn[w.idx(x,y)], range = n => Array.from({length:n}, (_,i) => i);
        const has = (id,x,y) => w.places.some(p => p.id === id && x >= p.x && x < p.x+p.w && y >= p.y && y < p.y+p.h);
        const water = new Set(w.brook.map(b => w.idx(b.x,b.y))), wet = (x,y) => water.has(w.idx(x,y));
        const reached = new Set(), q = [[83,1]];
        for (const [x,y] of q) {
          const i = w.idx(x,y);
          if (!w.inBounds(x,y) || !water.has(i) || reached.has(i)) continue;
          reached.add(i); q.push([x-1,y],[x+1,y],[x,y-1],[x,y+1]);
        }
        const u = {x:41,y:0}; setPath(w,u,{x:41,y:13});
        const towers = w.towers.map(a => [a.x,a.y,a.w,a.h]).sort((a,b) => a[0]-b[0]);
        const trees = w.furn.flatMap((f,i) => f?.startsWith('tree') ? [[i%84,Math.floor(i/84)]] : []);
        return {
          "one connected brook reaches both edges": reached.has(w.idx(0,3)) && reached.size === water.size &&
            water.size === w.brook.length && w.brook.every(b => has('brook',b.x,b.y)) &&
            range(84).every(x => w.brook.filter(b => b.x === x).length >= 2),
          "only the lowest third of the wheel is in the brook": wheel.x === 46 && wheel.y === 2 && wheel.w === 3 && wheel.h === 3 &&
            range(3).every(i => range(3).every(j => wet(wheel.x+i,wheel.y+j) === (j === 2) &&
              (!works || has('mill',wheel.x+i,wheel.y+j)))),
          "the inlet joins the brook": wet(61,2) && (!works || (at(61,3) === 'sluice_v' && at(61,4) === 'sluice_v' && at(61,5) === 'sluice_in')),
          "all four lanes cross the water on planks": range(4).every(i => [3,4,5,6].every(y =>
            at(40+i,y) === 'bridge' && w.isWalkable(40+i,y) && has('bridge',40+i,y) && wet(40+i,y) === (y === 4 || y === 5))),
          "six symmetric towers flank the gate": towers.length === 6 && towers.every(([x,y,b,h],i) =>
            x === [0,21,37,44,60,81][i] && b === 3 && y === (x === 37 || x === 44 ? 8 : 9) && h === 13-y &&
            range(b).every(j => range(h).every(k => ['tower','sconce'].includes(at(x+j,y+k)) && at(x+j,y+k) === at(83-x-j,y+k)))),
          "trees stand clear of the roads, buildings and water": trees.length > 20 && trees.every(([x,y]) =>
            !wet(x,y) && (x < 40 || x > 43) && !(x < 40 && (y === 7 || y === 8)) &&
            !w.places.some(p => has(p.id,x,y))),
          "the road through the gate is walkable": u.y === 0 && u.path.length === 13 && u.path.every((p,i) =>
            p.x === 41 && p.y === i+1 && w.isWalkable(p.x,p.y)) && w.gateSpot.x === 41 && w.gateSpot.y === 12 &&
            range(4).every(i => [10,11,12].every(y => w.getRoom(40+i,y)?.kind === 'corridor' && has('gate',40+i,y))),
          "the carts and unloading spaces are clear": w.depotSpots.length === 9 && w.depotSpots.every(p =>
            p.y === 8 && at(p.x,8) === 'platform' && has('depot',p.x,8)) && range(30).every(x => w.isWalkable(x,7)),
          "only present works take clicks": [[45,0],[48,4],[61,3],[59,7],[73,3],[82,8]].every(([x,y]) =>
            worksHit(w,x,y) === works) && !worksHit(w,47,5) && !worksHit(w,53,2)
        };
      });
    }""")
    for state, results in zip(("with works", "without works"), cases):
        for name, ok in results.items():
            check(ok, f"{state}: {name}")


def environments(g):
    """An environment changes the whole view, including the source of every request."""
    page = g.page(1280, 780)
    page.keyboard.press("v")
    check(page.locator(".env-list button").count() == 3, "the demo has a node and two links")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.wait_for_url(g.base + "?env=studio")
    page.wait_for_selector(".bg-live:text('DELEGATED')")
    check(dbg(page)["halls"] == ["studio"] and len(dbg(page)["units"]) == 3, "the linked castle has only delegated tasks")
    page.locator(".now-row").first.click()
    check("other machine" in text(page) and "Console" not in page.locator("#menu-body").inner_text(),
          "the unit panel explains why command output stays on the remote machine")
    page.keyboard.press("c")
    check(dbg(page)["screen"] == "unit", "the local console shortcut cannot look up a remote ID")
    page.keyboard.press("Escape")
    page.locator(".environment-switch").click()
    page.locator(".env-list button").first.click()
    page.wait_for_url(g.base)
    page.wait_for_selector(".bg-live:text('LIVE')")
    check(page.url == g.base, "This node restores the original feed")

    phone = g.page(320, 650, **PHONE)
    phone.locator(".environment-switch").tap()
    phone.locator(".env-list button").nth(2).tap()
    phone.wait_for_selector(".bg-pause:text('CHECK LINK')")
    check(not dbg(phone)["units"] and not phone.evaluate(CUT, ["status-bar"]), "a failed link is distinct from a local castle on a phone")
    phone.goto(g.base + "?env=removed")
    phone.wait_for_selector(".bg-pause:text('CHECK LINK')")
    check(not dbg(phone)["units"] and "Link removed" in phone.inner_text("#status-bar"), "a missing link keeps the local agents private")

    requests = []
    page.on("request", lambda r: requests.append(r.url) if "/api/" in r.url else None)
    page.goto(g.base + "?tv&quiet&env=studio")
    page.wait_for_selector("body.calm")
    page.keyboard.press("0")
    page.locator("#samples button").nth(4).wait_for()
    page.keyboard.press("Escape")
    page.wait_for_selector("body.calm")
    page.wait_for_timeout(3300)
    check(len(requests) >= 3 and set(requests) == {g.base + "api/state?env=studio"},
          "TV returns to the selected link and refreshes only its snapshots", requests)
    check(dbg(page)["sound"] == "off", "switching environments preserves quiet mode")


def zoom(g):
    """The steps between far and near can be reached, by keys, a mouse wheel and a trackpad, and the picture stays whole at each."""
    page = g.page(1280, 720, device_scale_factor=2)
    tile = lambda: dbg(page)["camera"]["tile"]
    for _ in range(6): page.keyboard.press("-")
    steps = [tile()]
    for _ in range(7): page.keyboard.press("+"); steps.append(tile())
    check(steps == [8, 16, 24, 32, 40, 48, 48, 48], "the zoom has six steps", steps)
    wheel = lambda moves, gap: page.evaluate("""async ([moves, gap]) => { const c = document.getElementById('fort-canvas');
      for (const deltaY of moves) { c.dispatchEvent(new WheelEvent('wheel', { deltaY, clientX: 400, clientY: 300, cancelable: true })); await new Promise(go => setTimeout(go, gap)); } }""", [moves, gap])
    wheel([100], 300); one = tile(); wheel([100], 300)
    check((one, tile()) == (40, 32), "each notch of a mouse wheel is one step", (one, tile()))
    wheel([2] * 25, 10); time.sleep(.3)
    check(tile() == 24, "a short stroke on a trackpad is one step, not one for each of its moves", tile())
    page.screenshot(path=OUT / "zoom_between.png")


def repaint(g):
    """The kept pictures are painted again only where something differs, and then they look as if all of it had been painted."""
    watch = r"""async () => { const { Ledger } = await import('/ledger.js'), P = Ledger.prototype, close = P.close, seen = window.seen = { parts: 0, bad: [] }; let n = 0;
      const pencil = () => document.createElement('canvas').getContext('2d', { willReadFrequently: true }), want = pencil(), got = pencil();
      P.close = function (whole, clear) { const painted = close.call(this, whole, clear), { canvas } = this.ctx, { wide: width, high: height } = this;
        if (whole || !this.places.length || ++n % 2) return painted;
        for (const c of [want, got]) Object.assign(c.canvas, { width, height });   // this also empties them
        const { gAlpha, gSmooth, gFill, dot } = this;
        want.setTransform(dot, 0, 0, dot, 0, 0); want.imageSmoothingEnabled = false; Object.assign(this, { gAlpha: 1, gSmooth: false, gFill: null });
        for (let i = 0; i < this.n; i++) this._paint(want, this.now[i]);
        Object.assign(this, { gAlpha, gSmooth, gFill });
        got.drawImage(canvas, 0, 0);
        const a = want.getImageData(0, 0, width, height).data, b = got.getImageData(0, 0, width, height).data; let off = 0;
        for (let i = 0; i < a.length; i += 4) if (Math.max(Math.abs(a[i + 3] - b[i + 3]), Math.abs(a[i] * a[i + 3] - b[i] * b[i + 3]) / 255, Math.abs(a[i + 2] * a[i + 3] - b[i + 2] * b[i + 3]) / 255) > 24) off++;
        seen.parts++; if (off > 60) seen.bad.push(off);   // the soft edges of a turned hammer or a slanted line may differ a little
        return painted; } }"""
    # Each third picture is painted twice: as the glide paints it, and without any kept picture
    sweep = r"""async ([dx, dy, ms]) => { const { TileDrawer } = await import('/draw_tiles.js'), { Renderer } = await import('/render.js'), P = TileDrawer.prototype, R = Renderer.prototype, { draw, _aim } = P, { render } = R;
      const seen = { glides: 0, areas: new Set(), bad: [] }, pencil = () => document.createElement('canvas').getContext('2d', { willReadFrequently: true }), want = pencil(), got = pencil(); let n = 0, x, y;
      R.render = function (...a) { x ??= this.camX; y ??= this.camY; this.follow = false; n++; this.camX = x + Math.round(dx * Math.sin(n / 25)); this.camY = y + Math.round(dy * Math.sin(n / 25)); return render.apply(this, a); };
      P.draw = function (ctx, r, now) { const check = n % 3 === 0; if (check) for (const kept of [this._scene, this._front]) if (kept?.then > 0) kept.then = now - 1e6;
        const drawn = draw.call(this, ctx, r, now), { area } = this._camera || {}; if (!check || !area || area.viewW === r.viewW) return drawn;
        seen.glides++; seen.areas.add(area); const { width, height } = ctx.canvas;
        for (const c of [want, got]) Object.assign(c.canvas, { width, height });
        got.drawImage(ctx.canvas, 0, 0); want.scale(r.dpr, r.dpr); want.imageSmoothingEnabled = false;
        P._aim = () => null; draw.call(this, want, r, now); P._aim = _aim;
        const a = want.getImageData(0, 0, width, height).data, b = got.getImageData(0, 0, width, height).data; let off = 0;
        for (let i = 0; i < a.length; i += 4) if (Math.max(Math.abs(a[i] - b[i]), Math.abs(a[i + 1] - b[i + 1]), Math.abs(a[i + 2] - b[i + 2])) > 40) off++;
        if (off > 60) seen.bad.push([off, r.camX, r.camY]); return drawn; };
      for (const from = performance.now(); performance.now() - from < ms || (n < 100 && performance.now() - from < 5 * ms);) await new Promise(go => setTimeout(go, 100));   // a busy computer needs longer to go there and back
      P.draw = draw; R.render = render; return { ...seen, areas: seen.areas.size }; }"""
    page = g.page(1000, 700, query="?quiet")
    kept = page.evaluate("""async () => {
      const { Bakery } = await import('/bake.js'), { roomFor } = await import('/still.js'), { shineOf } = await import('/light.js');
      const bake = new Bakery(), ctx = document.createElement('canvas').getContext('2d'), wide = n => bake.put(ctx, 'wide' + n, 0, 0) || bake.make(ctx, 'wide' + n, 0, 0, 0, 0, 1824, 192, g => g.fillRect(0, 0, 9, 9)) || false;
      const frames = (n, f) => Array.from({ length: n }, () => { bake.begin(48, 1); const got = f(); bake.flush(); return got; }).pop();
      const large = frames(3, () => wide(0)), many = frames(3, () => Array.from({ length: 30 }, (_, n) => wide(n)).filter(Boolean).length);
      frames(130, () => {}); const next = frames(3, () => wide('next'));
      const shine = shineOf('#ffffff'); document.getElementById('fort-canvas').dispatchEvent(new Event('contextrestored'));
      return { large, many, next, phone: roomFor(41, 48, 4032) * 4032 <= 16e6 && roomFor(41, 16, 1344) > 41 * 16 && roomFor(200, 48, 4032) === 9600, forgotten: shineOf('#ffffff') !== shine }; }""")
    check(kept == {"large": True, "many": 12, "next": True, "phone": True, "forgotten": True}, "large pictures are kept too, no canvas is too large for a phone, and a lost graphics card empties what was kept", kept)
    page.context.close()
    for query, size in (("?tv&quiet", (1920, 1080)), ("?quiet", (1000, 700))):
        page = g.page(*size, query=query)
        page.evaluate(watch)
        for i in range(5):
            if "tv" not in query:
                spot = page.evaluate("""i => { const d = fort.debug(), u = d.units[i * 3 % d.units.length], { x, y, tile } = d.camera, b = document.getElementById('fort-canvas').getBoundingClientRect();
                  return [b.x + (u.x + .5) * tile - x, b.y + (u.y + .5) * tile - y, b.right, b.bottom] }""", i)
                if 0 < spot[0] < spot[2] and 0 < spot[1] < spot[3]: page.mouse.click(spot[0], spot[1])
                page.keyboard.press("+" if i == 2 else "-" if i == 3 else "Shift")
            time.sleep(2)
        seen = page.evaluate("seen")
        check(seen["parts"] > 20 and not seen["bad"], f"what is painted in places equals the whole picture ({query[1:]})", (seen["parts"], seen["bad"][:6]))
        while "tv" not in query and dbg(page)["camera"]["tile"] % 16: page.keyboard.press("+"); time.sleep(.3)
        for way in ((240, 0), (-90, 200)):
            seen = page.evaluate(sweep, [*way, 4000])
            # A cart that turns or water that rises between the two paintings may differ in a picture or two
            check(seen["glides"] > 8 and 1 < seen["areas"] < seen["glides"] and len(seen["bad"]) <= seen["glides"] // 10, f"a camera that glides shows what a fresh picture shows ({query[1:]}, {way})", seen)
        page.context.close()


def tv(g):
    """Wall display, remote keys, persistent focus and pointer coordinates."""
    fresh = g.page(960, 540, query="?tv")
    check(dbg(fresh)["sound"] == "off", "TV sound defaults to off")
    fresh.keyboard.press("m")
    check(dbg(fresh)["sound"] == "all", "TV sound can be turned on")
    # Drive a quiet tour with the browser clock. The simulation must keep up even
    # when the interval between frames exceeds the limit on one simulation step.
    fresh.clock.install(time=1700000000)
    fresh.clock.pause_at(1700000003)
    fresh.reload()
    until(lambda: fresh.evaluate("Boolean(window.fort && fort.debug().units.length)"), 10)
    fresh.evaluate("""async () => {
      const { Simulation } = await import('/sim.js'), { Renderer } = await import('/render.js');
      const { Calm } = await import('/calm.js'), { TileDrawer } = await import('/draw_tiles.js');
      const { FeedClient } = await import('/feed.js');
      FeedClient.prototype.poll = function () { window.client = this };
      window.elapsed = window.draws = 0;
      window.walking = window.panning = false;
      Simulation.prototype.update = function (dt) { if (!this.paused) elapsed += dt };
      const startWalk = () => { elapsed = 0; walking = true };
      Simulation.prototype.applyEvents = events => { if (events.length) startWalk() };
      Simulation.prototype.applyState = Simulation.prototype.applyCommands = startWalk;
      Calm.prototype.update = function () { this.glide = null; if (panning) this.renderer.camX++ };
      TileDrawer.prototype.hurry = () => walking;
      Renderer.prototype.render = function () { draws++; window.camera = this };
    }""")
    fresh.clock.run_for(600)
    fresh.evaluate("elapsed = draws = 0")
    fresh.clock.run_for(2400)
    frames, elapsed = fresh.evaluate("[draws, elapsed]")
    check(frames == 10 and abs(elapsed - 2.4) < .03, "a quiet TV draws ten times in 2.4 seconds without losing time", (frames, elapsed))
    fresh.keyboard.press("ArrowDown")
    fresh.clock.run_for(20)
    check(fresh.evaluate("draws") == frames + 1, "a remote key wakes a quiet TV on the next frame")
    for source, update in (("event", "client._events({run: client.run, events: [{p: 'move'}]})"),
                           ("command", "client._events({run: client.run, cmds: {}})"),
                           ("state", "client._state({run: client.run})")):
        fresh.evaluate("walking = false")
        fresh.clock.run_for(240)
        fresh.evaluate("draws = 0; " + update)
        fresh.clock.run_for(20)
        frames, elapsed = fresh.evaluate("[draws, elapsed]")
        check(frames == 1 and 0 <= elapsed <= .02, f"a new walk starts at the {source} update and wakes the TV", (frames, elapsed))
    fresh.evaluate("walking = false")
    fresh.keyboard.press("Space")
    fresh.clock.run_for(120)
    fresh.evaluate("elapsed = 0")
    fresh.keyboard.press("Space")
    fresh.clock.run_for(20)
    check(fresh.evaluate("elapsed <= .02"), "resuming does not charge paused time to the next step")
    fresh.evaluate("draws = 0; camera.camX++; dispatchEvent(new PointerEvent('pointermove', {buttons: 1}))")
    fresh.clock.run_for(85)
    check(fresh.evaluate("draws") == 1, "a short drag redraws at motion speed even when the button stays down")
    fresh.evaluate("walking = false; panning = true; draws = 0; dispatchEvent(new PointerEvent('pointerup'))")
    fresh.clock.run_for(20)
    check(fresh.evaluate("draws") == 1, "releasing the pointer redraws the TV on the next frame")
    fresh.clock.run_for(1000)
    frames = fresh.evaluate("draws")
    check(12 <= frames <= 17, "camera motion alone keeps the TV drawing at motion speed", frames)
    poses = fresh.evaluate("""async () => {
      const { drawMachineVariety } = await import('/room_variety.js');
      return [0, 240, 480].map(ms => {
        const c = document.createElement('canvas'), ctx = c.getContext('2d');
        const machine = { kind: 'tesla', metal: '#bbb', hi: '#fff', frame: '#333', glow: '#f80' };
        drawMachineVariety(ctx, 0, 0, 1, machine, true, ms, false);
        return c.toDataURL();
      });
    }""")
    check(poses[0] != poses[1] and poses[0] == poses[2], "a two-pose machine alternates on quiet TV frames")
    wheel, train = fresh.evaluate("""async () => {
      const { createWorksAnim, stepWorksAnim } = await import('/works.js');
      const { rollTrain } = await import('/hall_fx.js');
      const st = createWorksAnim();
      for (const ms of [240, 480]) {
        stepWorksAnim(st, {cpu: {load: 1}}, ms, false);
        rollTrain("tv-test", 10, 0, 50, 2, ms);
      }
      const x = rollTrain("tv-test", 10, 0, 50, 2, 720).x;
      const dx = rollTrain("tv-test", 10, 0, 50, 2, 960).x - x;
      return [st.wheelAngle * 180 / Math.PI, dx];
    }""")
    check(0 < wheel < 22.5, "the wheel turns less than half a spoke per quiet frame at full load", wheel)
    check(abs(train - .48) < .001, "a train covers a full quiet interval while its hall lights up", train)
    fresh.context.close()
    p = g.page(1920, 1080, device_scale_factor=2, query="?tv&quiet")
    state = dbg(p)
    check(state["calm"] and state["sound"] == "off" and "OK" in text(p).upper(), "starts calm with the remote hint")
    size = p.evaluate("""() => {
        const c = document.querySelector('#fort-canvas'), r = c.getBoundingClientRect();
        return [c.width, c.height, r.width, r.height, parseFloat(getComputedStyle(document.body).fontSize)*r.width/c.width];
    }""")
    check(size == [960, 540, 1920, 1080, 32], "small canvas, double-size letters", size)
    late = g.browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=2)
    late.route("**/tv.css", lambda route: (time.sleep(1.5), route.continue_()))
    slow = late.new_page(); slow.goto(g.base + "?tv&quiet"); until(lambda: slow.evaluate("Boolean(window.fort && fort.debug().units.length)"), 15)
    check((dbg(slow)["camera"]["tile"], slow.evaluate("innerWidth / document.querySelector('#fort-canvas').width")) == (state["camera"]["tile"], 2), "a style sheet that comes late changes nothing", dbg(slow)["camera"])
    late.close()
    wall, seen = g.page(960, 540, device_scale_factor=2, query="?tv&quiet"), []
    wall.keyboard.press("Enter")
    for w, h in ((960, 540), (1440, 900), (1920, 1080), (1366, 768)):
        wall.set_viewport_size({"width": w, "height": h}); time.sleep(.6)
        seen.append([wall.evaluate("[innerWidth / document.body.clientWidth, document.getElementById('status-bar').innerText.includes('LIVE')]"), wall.evaluate(CUT, ["status-bar", "menu-keys"])])
    check(seen == [[[n, True], []] for n in (1, 1.5, 2, 1)], "the page is as large as its window has room for, and nothing is cut in a small one", seen)
    key = p.keyboard.press
    remote = lambda code: p.evaluate("code => dispatchEvent(new KeyboardEvent('keydown', {keyCode: code}))", code)
    remote(33)
    check(dbg(p)["camera"]["tile"] == 24, "channel up zooms")
    remote(34)
    key("ArrowDown")
    y = dbg(p)["camera"]["y"]
    time.sleep(.4)
    check(y > state["camera"]["y"] and dbg(p)["camera"]["y"] == y, "the tour waits after a pan")
    remote(19)
    check(dbg(p)["paused"], "Pause stops time")
    remote(415)
    key("Enter")
    focus = lambda: p.evaluate("""() => {
        const el = document.querySelector('.tv-focus');
        if (!el || getComputedStyle(el).outlineStyle !== 'solid') return '';
        const r = el.getBoundingClientRect();
        return el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)) ? el.innerText : '';
    }""")
    first = focus()
    key("ArrowRight")
    second = focus()
    time.sleep(1.2)
    check(first and second and first != second and focus() == second and not dbg(p)["calm"], "frame moves and survives panel updates", (first, second))
    check("Consoles" in focus(), "Right reaches Consoles", focus())
    key("Enter")
    check(dbg(p)["screen"] == "consoles", "OK opens the framed control", dbg(p)["screen"])
    remote(461)
    check(not dbg(p)["screen"] and not dbg(p)["calm"], "Back closes the screen")
    key("ArrowDown")
    check(focus() and focus() != second, "Down moves to the next row of controls", focus())
    remote(461)
    check(dbg(p)["calm"] and not dbg(p)["paused"] and dbg(p)["sound"] == "off", "Back returns to the silent tour")
    state = dbg(p)
    cam = state["camera"]
    for u in state["units"]:
        x, y = [(u[k] + .5) * cam["tile"] - cam[k] for k in ("x", "y")]
        if 4 < x < 955 and 4 < y < 510:
            p.mouse.click(x * 2, y * 2)
            break
    check(dbg(p)["screen"] == "unit", "pointer selects a dwarf on the enlarged canvas")
    p.clock.install()
    key("ArrowRight")
    p.clock.fast_forward(180100)
    check(dbg(p)["calm"], "three idle minutes restore the tour")
    key("ArrowDown")
    p.clock.fast_forward(59000)
    check(not dbg(p)["stop"], "manual control lasts a minute")
    p.clock.fast_forward(2000)
    until(lambda: dbg(p)["stop"])   # the next frame
    check(dbg(p)["calm"], "the tour resumes automatically")
    p.keyboard.press("m")
    check(dbg(p)["sound"] == "off", "quiet stays silent even on the sound key")
    key("0")
    p.locator("#samples button").nth(4).wait_for()
    selected = lambda: p.locator("#samples [aria-pressed=true]").inner_text()
    crew = lambda: p.locator("#crew output").all_text_contents()
    first = selected()
    check(p.url.endswith("/fengshui.html?tv&quiet") and p.evaluate("document.documentElement.scrollHeight <= innerHeight"), "Zero opens the workshop and the samples fit on TV")
    p.clock.fast_forward(4100)
    check(selected() == first and crew() == ["3", "3", "0"] and p.inner_text("#books") == "3 bookcases",
          "the library expands and a third reader sits down in the same hall")
    p.clock.fast_forward(4000)
    check(selected() == first and p.inner_text("#heat") == "Hearth · 9 crates", "the forge grows before the thread changes")
    p.clock.fast_forward(4000)
    check(selected() != first, "the workshop automatically changes threads")
    key("ArrowLeft")
    check(crew() == ["2", "3", "1"] and p.input_value("#lines") == "480", "the sample regains its starting values")
    for number in "123":
        key(number)
    p.clock.fast_forward(12100)
    check(selected() == first and crew() == ["3", "0", "2"] and p.input_value("#context") == "140000",
          "the remote adjusts each activity and stops automatic changes")
    key("ArrowRight")
    key("ArrowUp")
    check(selected() != first and p.locator("#paths").is_checked(), "the remote switches halls and shows the paths")
    remote(461)
    p.wait_for_url(g.base + "?tv&quiet")
    p.wait_for_function("() => window.fort && window.fort.debug().calm")
    check(dbg(p)["sound"] == "off", "Back from the workshop restores the silent castle")
    # The screen saver of an LG TV asks first. A stand-in for the TV asks here.
    p = g.page(960, 540, query="?tv&quiet", init="""window.said = [];
        window.PalmServiceBridge = class { call(to, text) { said.push([to.split("/").pop(), JSON.parse(text)]); if (to.includes("register")) window.ask = n => this.onservicecallback(JSON.stringify({ timestamp: n, state: "Active" })); } };""")
    asked = p.evaluate("said")
    check([m for m, _ in asked] == ["registerScreenSaverRequest"] and asked[0][1]["subscribe"], "the page asks to be told before the screen saver starts", asked)
    answer = lambda n: p.evaluate("n => { ask(n); return said.at(-1) }", str(n))
    said = answer(1)
    check(said[0] == "responseScreenSaverRequest" and said[1]["ack"] is False and said[1]["timestamp"] == "1" and said[1]["clientName"] == asked[0][1]["clientName"], "no screen saver while the castle is shown", said)
    p.evaluate("dispatchEvent(new KeyboardEvent('keydown', {keyCode: 19}))")
    check(answer(2)[1]["ack"] is True, "a paused picture lets it come")
    p.evaluate("dispatchEvent(new KeyboardEvent('keydown', {keyCode: 415}))")
    check(answer(3)[1]["ack"] is False, "Play holds it off again")
    p.route("**/api/**", lambda r: r.abort("connectionrefused"))
    check(until(lambda: answer(4)[1]["ack"] is True, 9), "a silent computer lets it come")


def sizes(g):
    """The size of every context is over the dwarf, in the lists, on the wall of his hall and in the cards, and it follows the feed."""
    f = g.feed
    with f.lock:
        ids = [uid for uid, u in f.units.items() if u["status"] == "working" and u["parent"] is None and u["title"] != "Count the lighthouse keepers"][:3]
        for u in f.units.values():
            u["project"] = "p1" if u["status"] in ("working", "waiting") and u["project"] == "p0" else u["project"]
        for uid, ctx in zip(ids, ([147000, 217000, 1000000], [250000, 258400, 258400], None)):
            f.units[uid].update(project="p0", ctx=ctx)
    page = g.page(1024, 664, device_scale_factor=2)
    a, b, c = ids
    size = lambda uid: next((x["size"] for x in dbg(page)["bubbles"] if x["id"] == uid), None)
    check(until(lambda: [size(uid) for uid in ids] == ["147K", "250K", ""], 9), "every bubble tells the size of the context, or nothing where the provider does not", [size(uid) for uid in ids])
    rows = """() => Object.fromEntries([...document.querySelectorAll('#menu-body .item-btn')].map(row => {
      const tag = row.querySelector('[title^="Context"]');
      return [row.querySelector('.num-badge')?.innerText.trim(), tag && [tag.lastChild.data, tag.className.match(/c-(\\w+)/)[1]]];
    }))"""
    numbers, told = dbg(page)["numbers"], page.evaluate(rows)
    mine = [told.get(str(numbers[uid])) for uid in ids]
    check(mine[0] and mine[0][0] == "147K" and mine[1] == ["250K", "red"] and mine[2] is None, "the list tells it too, and in red when it is nearly full", mine)
    walls = page.evaluate("""async () => {
      const { World } = await import('/world.js'), { Simulation } = await import('/sim.js'), { census, wording } = await import('/signs.js');
      const world = new World(), sim = new Simulation(world);
      sim.applyState(await (await fetch('/api/state')).json(), true);
      const crowd = census(world, sim);
      return world.signs.filter(s => s.hall === 'p0').map(s => wording(s, { world }, crowd, 25).map(([words, ink]) => [words.trim(), ink]));
    }""")
    check(walls == [[["HARBOR-API", "white"], ["3 AT WORK", "green"]], [["=", "white"], ["397K", "red"]]], "the wall of the hall tells the sum, in the colour of the fullest", walls)

    long = page.evaluate("""async () => { const { World } = await import('/world.js'), { wording } = await import('/signs.js'), w = new World(), id = 'a-project-with-a-very-long-name';
      w.syncProjects([{ id, name: id, work: 1 }], [], false);
      const sign = w.signs.find(s => s.hall === id && s.name), crowd = { halls: new Map([[id, { work: 2, wait: 1 }]]), shops: new Set(), heads: {} };
      return [60, 25, 14].map(letters => wording(sign, { world: w }, crowd, letters)) }""")
    check(long == [[["A-PROJECT-WITH-A-VERY-LONG-NAME", "white"], ["  1 NEEDS YOU", "yellow"]], [["A-PROJECT-W…", "white"], ["  1 NEEDS YOU", "yellow"]], [["A-PROJECT-WIT…", "yellow"], ["", "yellow"]]],
          "a long name makes room for who needs you, and is yellow where there is none", long)

    def card(x, y):
        cam, box = dbg(page)["camera"], page.locator("#fort-canvas").bounding_box()
        page.mouse.move(box["x"] + (x + .5) * cam["tile"] - cam["x"], box["y"] + (y + .5) * cam["tile"] - cam["y"])
        until(lambda: (dbg(page)["card"] or {}).get("visible"), 3)
        return " ".join((dbg(page)["card"] or {}).get("lines", []))
    at = unit(page, a)
    check("Context: 147K of 217K tokens (68%)" in (words := card(at["x"], at["y"])), "the card of a dwarf tells how full his context is", words)
    check(re.search(r"Context: 397K tokens in 2 agents\. Fullest: .+, 97%", words := card(30, 28)), "the card of the hall names the fullest", words)
    page.mouse.move(5, 5)

    with f.lock:
        f.units[a]["ctx"], f.units[b]["ctx"] = [171000, 217000, 1000000], [16179, None, None]
    check(until(lambda: size(b) == "16K", 6), "a size without a maximum is a number alone", size(b))
    at = unit(page, b)
    check("Context: 16K tokens" in (words := card(at["x"], at["y"])) and "%" not in words, "the card tells it without a percentage", words)
    page.mouse.move(5, 5)
    with f.lock:
        f.units[b]["ctx"] = [250000, 258400, 258400]
    check(until(lambda: size(a) == "171K", 6), "a context that grows is told without anything else happening", size(a))
    with f.lock:
        f.units[c]["ctx"] = [9000, 200000, 200000]
    check(until(lambda: size(c) == "9K", 6), "so is one that becomes known", size(c))
    with f.lock:
        f.units[c]["ctx"] = None   # as when the agent goes on with another model
    check(until(lambda: size(c) == "", 6), "and one that is not known any more goes", size(c))
    with f.lock:
        f.units[c]["ctx"] = [9000, 200000, 200000]
    until(lambda: size(c) == "9K", 6)
    with f.lock:
        f.status(c, "done", now())
    until(lambda: unit(page, c)["status"] == "done", 4); time.sleep(2.2)
    page.keyboard.press("u")   # he has no number any more, so his row is found by its title
    last = lambda: page.evaluate("title => [...document.querySelectorAll('.item-btn')].find(r => r.innerText.includes(title))?.querySelector('[title^=\"Context\"]')?.lastChild.data", f.units[c]["title"])
    check(until(lambda: last() == "9K", 3), "who has finished keeps his last one", last())
    page.keyboard.press("Escape")
    page.keyboard.press("Space"); time.sleep(.3)
    with f.lock:
        f.units[a]["ctx"] = [30000, 217000, 1000000]
    time.sleep(2.5)
    check(size(a) == "171K", "a pause holds the sizes too", size(a))
    page.keyboard.press("Space")
    check(until(lambda: size(a) == "30K", 6), "and the end of the pause brings the new one", size(a))
    page.keyboard.press(str(numbers[a])); page.keyboard.press("Enter")
    check(until(lambda: re.search(r"context █░{7} 30k of 217k tokens \(14%\)", flat(page.locator("#menu-body").inner_text())), 4), "the sheet of an agent has it in words", flat(page.locator("#menu-body").inner_text())[:200])
    page.keyboard.press("Escape"); page.keyboard.press("u")
    check(until(lambda: (page.evaluate(rows).get(str(numbers[a])) or [""])[0] == "30K", 4), "the list of all agents has it", page.evaluate(rows))
    page.keyboard.press("Escape")
    cut = page.evaluate("""async () => { const { World } = await import('/world.js'), w = new World();
      w.syncProjects(['a', 'b'].map(name => ({ id: name, name, work: 1 })), [], false);
      const wide = (s, letters, icon) => [s.cx - (letters / 4 + icon / 2 + .25), s.cx + (letters / 4 + icon / 2 + .25)];
      return ['a', 'b'].flatMap(h => { const of = k => w.signs.find(s => s.hall === h && s[k]), size = wide(of('context'), 4, 1), name = wide(of('name'), 25, 0);
        return [size[0] >= 22 && size[1] <= 62, size[1] <= name[0] + .15 || name[1] <= size[0] + .15] }) }""")
    check(all(cut), "both boards of a hall hang inside the picture and do not touch", cut)
    page.keyboard.press("g"); time.sleep(.5)
    check(size(a) == "30K", "so has the text look", size(a))
    page.screenshot(path=OUT / "sizes_text.png")


def rooms(g):
    """Halls have lawful feng-shui layouts seeded by name/workspace, on floors of their own; builders assemble new or reforged halls; nothing on the map is named, and the help shows a picture of every kind of place."""
    page = g.page(1024, 664, device_scale_factor=2)
    check(page.locator("#first-hint").is_visible(), "the first visit begins with a hint")
    before = dbg(page)
    for name, ok in page.evaluate("""async () => {
      const { World } = await import('/world.js'), { Simulation } = await import('/sim.js'), { census, wording } = await import('/signs.js');
      const w = new World(), sim = new Simulation(w), checks = {};
      const projects = Array.from({length:14}, (_, i) => ({id:'p'+i, name:'Project '+i}));
      const a = {id:'a', project:'p13', status:'working', job:{k:'command', j:77}},
            b = {id:'b', project:'p7', status:'waiting'}, c = {id:'c', project:'p9', status:'done'};
      const state = units => ({projects, units, now:1000});
      const lit = p => census(w, sim).halls.has(p);
      const sign = p => wording(w.signs.find(s => s.name && s.hall === p), {world:w}, census(w, sim), 25)[0][0];
      const terminal = () => { const t = w.terminals.of('c77'); return [t.project, t.x, t.y, t.n].join() };
      sim.applyState(state([a,b,c]), true);
      const anchor = terminal(), door = w.halls.get('p7').doorPos;
      checks['a busy project at the end of the feed shares the first row with a waiting one'] =
        w.projectOrder.length === 4 && w.projectOrder.slice(0, 2).join() === 'p7,p13' && lit('p7') && lit('p13');
      sim.applyEvents([{p:'status',u:'b',s:'done'}]);
      checks['the hall goes dark when the request ends'] = !lit('p7') && lit('p13');
      sim.applyEvents([{p:'status',u:'c',s:'working'}]); sim.update(3);
      checks['the next project lights a hall that was dark for longer and takes none from those who took a break'] =
        lit('p9') && sign('p9') === 'PROJECT 9' && w.hallRows === 1 && w.halls.get('p7').doorPos.x === door.x &&
        w.halls.get('p7').doorPos.y === door.y && terminal() === anchor;
      const version = w.version;
      projects[9].name = 'Vibe Castle';
      sim.applyState(state([a,{...b,status:'done'},{...c,status:'working'}]), false);
      checks['renaming a project updates its board without rebuilding the map'] = w.version === version && sign('p9') === 'VIBE CASTLE';
      sim.applyCommands({b:[{j:81, bg:1}]});
      checks['a background command lights a dark hall of the same row and its mine'] =
        w.hallRows === 1 && lit('p7') && w.terminals.of('c81')?.project === 'p7';
      sim.applyCommands({});
      checks['the hall goes dark when the background command ends'] =
        w.hallRows === 1 && !lit('p7') && !w.terminals.of('c81') && terminal() === anchor;
      const more = ['p1','p2','p3'].map(p => ({id:p, project:p, status:'working', job:{k:'edit', j:90}}));
      sim.applyState(state([a,{...c,status:'working'},...more]), false);
      checks['the fifth busy project opens another row, which is full'] = w.hallRows === 2 && w.halls.size === 8 && ['p1','p2','p3'].every(lit) && terminal() === anchor;
      sim.applyState(state([a,{...c,status:'working'}]), false);
      const version5 = w.version;
      checks['the spare row stays while its work takes a break'] = w.hallRows === 2 && w.halls.size === 8;
      sim.applyState(state([a,{...c,status:'working'},...more]), false);
      checks['work that goes on after a break finds its hall where it was'] = w.version === version5 && ['p1','p2','p3'].every(lit);
      sim.applyState(state([a,{...c,status:'working'}]), false);
      w.clock = () => Date.now() + 16 * 60000;
      sim.applyState(state([a,{...c,status:'working'}]), false);
      checks['the spare row closes some minutes after its work has ended'] = w.hallRows === 1 && w.halls.size === 4 && terminal() === anchor;
      const { TileDrawer } = await import('/draw_tiles.js'), painter = new TileDrawer(), seen = [];
      const paper = { set globalAlpha(v) { seen.push(v); }, fillRect() {} }, r = { world:w, tile:8, camX:0, camY:0, reducedMotion:false }, all = new Set(w.halls.keys());
      for (let f = 0; f < 900; f++) painter._drawDusk(paper, r, { halls: f < 5 ? all : f < 450 ? new Set() : all }, 1000 + f * 16);
      checks['the light of a hall goes and comes slowly and is never darker than night'] =
        seen.every(v => v === 1 || v >= 0 && v <= .5) && seen.some(v => v > .2 && v < .3) && Math.max(...seen.filter(v => v < 1)) === .5 && [...painter._dusk.values()].every(v => v === 0);
      const own = w.projectOrder.join();
      sim.startReplay({ from:1, to:5000, units:[{id:'past',project:'p3'}], events:[[1,0,'command','ok','console']] });
      const replay = w.terminals.of('u:past')?.project === 'p3';
      sim.exitReplay();
      checks['replay borrows the halls and returns the live projects and consoles'] =
        replay && w.projectOrder.join() === own &&  terminal() === anchor && !w.terminals.of('u:past');
      const late = {id:'late', project:'new', status:'working', job:{k:'command', j:82}};
      sim.applyEvents([{p:'arrive', u:'late', unit:late}]);
      projects.push({id:'new', name:'Pier', work:90000});
      sim.applyState(state([a,late]), false);
      checks['the first project details replace a provisional name and set the size of the mine'] =
        sign('new') === 'PIER' && w.terminals.mines.get('new').length === 12 && w.terminals.of('c82')?.project === 'new';
      const { Calm } = await import('/calm.js');
      const view = { renderer:{viewW:1600, viewH:900, tile:16}, world:{width:84, hallRows:1, halls:new Map()}, sim:{activeUnits:new Map()} };
      checks['a rest at the gate is not pulled to the halls that fit the window'] =
        Calm.prototype._frame.call(view, {x:41, y:8, ids:[]}).y < 20;
      return Object.entries(checks);
    }"""):
        check(ok, name)
    for name, ok in page.evaluate("""async () => {
      const [{ World }, { Simulation }, { setPath, findPath }, { census, wording }, { ROOMS, WORKSHOPS, describeTarget, pickHoverTarget }, { SPRITES }, { Builders }, { cartStyleFor, rollTrain, TOOL_CART_CACHE }, rv] =
        await Promise.all(['world', 'sim', 'path', 'signs', 'explain', 'sprites', 'builders', 'hall_fx', 'room_variety'].map(m => import(`/${m}.js`)));
      const world = new World(), sim = new Simulation(world), state = await (await fetch('/api/state')).json();
      state.units.forEach((u, n) => { if (u.status === 'done' && n % 2) Object.assign(u, { status: 'working', job: null }); });
      sim.applyState(state, true);
      const builders = new Builders();
      builders.sync(world, sim, 1000, false);
      const initialBuilds = builders.active.size;
      const idleHomeOk = builders.masons.length === 4
        && builders.masons.every(m => m.state === 'idle' && world.getRoom(Math.round(m.x), Math.round(m.y))?.kind === 'lodge');
      const posts = builders.masons.map(m => `${m.x},${m.y}`);
      const waitApart = new Set(posts).size === 4 && builders.masons.every(m => m.y < 17 || m.y > 19);   // not in the way to the hospital
      const toBeds = world.infirmarySpots.length === 12 && [...world.infirmarySpots, ...world.lodgeSpots].every(p => findPath(world, 41, 17, p.x, p.y).length > 0);
      const unitsBefore = sim.activeUnits.size;
      const firstId = world.projectOrder[0], firstInfo = world.projectInfo.get(firstId);
      world.syncHallMetrics(new Map([[firstId, { seed: (firstInfo.seed || firstId) + '::reforged-workspace', context: 240000, lines: 1100 }]]));
      builders.sync(world, sim, 2000, false);
      const job = builders.active.get(firstId);
      const walkStepsOk = builders.masons.every(m => m.state === 'outbound' && m.path.length > 5 && m.path.every(p => world.isWalkable(p.x, p.y)));
      builders.update(world, 2000 + job.dur + 100, sim, false);
      const returnStarted = builders.active.size === 0 && builders.masons.every(m => m.state === 'return' && m.path.length > 5 && m.path.every(p => world.isWalkable(p.x, p.y)));
      builders.update(world, 2000 + job.dur + 12000, sim, false);
      const returnedHome = builders.masons.every(m => m.state === 'idle' && world.getRoom(Math.round(m.x), Math.round(m.y))?.kind === 'lodge');
      const reforgeBuilds = Boolean(job) && job.workers.length === 4 && job.workDur >= 7500 && idleHomeOk && walkStepsOk && returnStarted && returnedHome && sim.activeUnits.size === unitsBefore;
      const compUnit = [...sim.liveUnits.values()].find(u => u.status === 'working' && u.ctx && u.ctx[0] >= 30000);
      if (compUnit) sim.applyContext({ [compUnit.id]: [Math.floor(compUnit.ctx[0] * 0.4), compUnit.ctx[1], compUnit.ctx[2]] });
      const compacted = Boolean(compUnit) && sim.compactions.length === 1 && sim.liveLog.some(l => l.text.includes('binds its scrolls'));
      const portalTarget = pickHoverTarget(world, sim, 41, 14);
      const portalCard = describeTarget(world, sim, portalTarget);
      const portalOk = portalTarget?.type === 'portal' && portalCard?.title === 'LINKED ENVIRONMENTS' && portalCard.lines.some(l => l.text.includes('Studio'));
      const noStaticCart = !world.decor.some(d => d.spr === 'cart');
      const tools = ['git', 'npm', 'pytest', 'rg', 'curl', 'python3'];
      const styles = tools.map(t => cartStyleFor(t));
      // Step train smoothly at 33 ms intervals across speed/range changes and idle stop (must brake in place, never teleport)
      let prevX = rollTrain('test-train', 30, 22, 36, 2.65, 1000).x, maxJump = 0, stoppedX = null;
      for (let step = 1; step <= 60; step++) {
        const hi = step < 20 ? 36 : 34, lo = 22;
        const spd = step < 15 ? 2.65 : step < 30 ? 3.75 : 0;
        const st = rollTrain('test-train', 30, lo, hi, spd, 1000 + step * 33);
        maxJump = Math.max(maxJump, Math.abs(st.x - prevX));
        prevX = st.x;
        if (step === 60) stoppedX = st.x;
      }
      const stayedParked = stoppedX !== null && Math.abs(stoppedX - 30) > 0.5 && rollTrain('test-train', 30, 22, 34, 0, 1000 + 70 * 33).x === stoppedX;
      const cartCacheOk = noStaticCart && maxJump < 0.16 && stayedParked
        && styles.every((s, i) => cartStyleFor(tools[i]) === s && TOOL_CART_CACHE.has(s.tool))
        && new Set(styles.map(s => s.kind)).size === 6 && new Set(styles.map(s => s.cargo)).size >= 4;
      const catalogs = [rv.TREE_STYLES, rv.GLOBE_STYLES, rv.BOOK_STYLES, rv.ACCENT_STYLES, rv.BED_STYLES, rv.DESK_STYLES, rv.BELL_STYLES, rv.FIRE_STYLES, rv.MACHINE_STYLES, rv.LAMP_STYLES, rv.WALL_ART_STYLES, rv.RACK_STYLES, rv.ANVIL_STYLES];
      const catalogSizesOk = catalogs.every(arr => arr.length >= 12 && arr.length <= 20 && new Set(arr.map(x => x.id)).size === arr.length);
      await rv.fireSheetReady();
      const sampled = Array.from({ length: 240 }, (_, i) => rv.roomStyleFor(`thread-${i}@branch-${i % 13}`));
      // Verify every single variant renders a visually distinct pixel pattern (not just unique IDs)
      const hashPx = (w, h, drawFn) => {
        const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
        const c = cv.getContext('2d'); drawFn(c);
        const d = c.getImageData(0, 0, w, h).data;
        let hval = 2166136261 >>> 0;
        for (let i = 0; i < d.length; i += 4) hval = Math.imul(hval ^ ((d[i] << 16) | (d[i + 1] << 8) | d[i + 2] ^ (d[i + 3] << 24)), 16777619) >>> 0;
        return hval;
      };
      const distinctRender = [
        [rv.TREE_STYLES, (c, s) => rv.drawGardenVariety(c, 0, 0, 1, s, 2, 0, true, 1), 48, 48],
        [rv.GLOBE_STYLES, (c, s) => rv.drawGlobeVariety(c, 0, 0, 1, s, 0, true, true), 16, 34],
        [rv.BOOK_STYLES, (c, s) => rv.drawBookcaseVariety(c, 0, 0, 1, s, 0, true, true, 1), 32, 34],
        [rv.ACCENT_STYLES, (c, s) => rv.drawAccentVariety(c, 0, 0, 1, s, 0, true, true), 16, 32],
        [rv.BED_STYLES, (c, s) => rv.drawBedVariety(c, 0, 0, 1, s, 0, true, true), 48, 32],
        [rv.DESK_STYLES, (c, s) => rv.drawDeskCurio(c, 0, 0, 1, s, 0, true, true), 16, 16],
        [rv.BELL_STYLES, (c, s) => rv.drawBellVariety(c, 0, 0, 1, s, 0, true), 48, 34],
        [rv.FIRE_STYLES, (c, s) => rv.drawFireVariety(c, 0, 0, 1, s, true, 'hearth', 0, true, true), 64, 34],
        [rv.MACHINE_STYLES, (c, s) => rv.drawMachineVariety(c, 0, 0, 1, s, true, 0, true, true), 48, 34],
        [rv.LAMP_STYLES, (c, s) => rv.drawLampVariety(c, 0, 0, 1, s, 0, true, true), 16, 32],
        [rv.WALL_ART_STYLES, (c, s) => rv.drawWallArtVariety(c, 0, 0, 1, s, 0, true, true), 48, 32],
        [rv.RACK_STYLES, (c, s) => rv.drawRackVariety(c, 0, 0, 1, s, 4, 0, true, true), 48, 34],
        [rv.ANVIL_STYLES, (c, s) => rv.drawAnvilVariety(c, 0, 0, 1, s, 0, true, true), 16, 16],
      ].every(([arr, fn, w, h]) => new Set(arr.map(s => hashPx(w, h, c => fn(c, s)))).size === arr.length);
      const varietyOk = catalogSizesOk && distinctRender
        && sampled.every((s, i) => rv.roomStyleFor(`thread-${i}@branch-${i % 13}`) === s && rv.ROOM_VARIETY_CACHE.has(`thread-${i}@branch-${i % 13}`))
        && ['tree', 'globe', 'books', 'accent', 'bed', 'desk', 'bell', 'fire', 'machine', 'lamp', 'wallArt', 'rack', 'anvil'].every(k => new Set(sampled.map(s => s[k].id)).size >= 11);
      builders.sync(world, sim, 29000, false);
      builders.active.clear();
      let halls = [...world.halls.values()]; const floors = id => world.floors.filter(a => a.hall === id), indoors = WORKSHOPS.filter(k => k !== 'mine');
      for (const h of halls) for (let n = 0; n < 40; n++) while (!world.terminals.claim(h.id, `${h.id}-${n}`, h.id) && world.deepen());   // every mine is dug as far as it goes
      builders.sync(world, sim, 30000, false);
      const deepenNoFalseReforge = builders.active.size === 0;
      halls = [...world.halls.values()];   // the rows were built anew to make room
      const plan = h => floors(h.id).map(a => [a.kind, h.side === 'left' ? a.x - h.bounds.x : h.bounds.x + h.bounds.w - a.x - a.w, a.y - h.bounds.y, a.w, a.h, a.edge, a.ink].join()).join('|');
      const kinds = [...new Set(world.floors.map(a => a.kind))], looks = kinds.map(k => world.floors.find(a => a.kind === k).edge);
      const spots = halls.flatMap(h => WORKSHOPS.flatMap(kind => (kind === 'mine' ? (world.terminals.mines.get(h.id) || []).map(c => ({ x: c.standX, y: c.standY })) : world.getRoomSpots(h.id, kind)).map((p, n) => ({ h, kind, p, n }))));
      const lost = spots.filter(({ h, p }) => { const u = { x: h.doorPos.x, y: h.doorPos.y }; setPath(world, u, p); const end = u.path?.at(-1); return !end || end.x !== p.x || end.y !== p.y; });
      const below = spots.filter(s => s.kind === 'mine'), first = spots.filter(s => s.kind !== 'mine' && s.n < 3), inside = first.filter(({ h, kind, p }) => floors(h.id).some(a => a.kind === kind && p.x >= a.x && p.x < a.x + a.w && p.y >= a.y && p.y < a.y + a.h));
      const crowd = census(world, sim), names = halls.map(h => h.label).concat(sim.limits.map(l => l.name.toUpperCase()));
      const words = [...world.signs, ...world.rackSigns].flatMap(s => wording(s, { world }, crowd, 60).filter(p => !p[2]).map(p => p[0].trim())).filter(t => t && !names.some(n => n.startsWith(t) || t.startsWith(n)));
      const known = new Set([...WORKSHOPS, ...ROOMS, 'hall', 'corridor', 'surface', undefined, null, '']);
      return Object.entries({
        "builders wait apart in a room of their own, and the way to the hospital stays free": waitApart && toBeds,
        "halls get distinct lawful feng-shui layouts and builders reforge on workspace change": halls.length > 3 && new Set(halls.map(plan)).size > 1 && initialBuilds === 0 && reforgeBuilds && deepenNoFalseReforge,
        "context compaction triggers scroll-binding ritual and Great Hall portal describes linked machines": compacted && portalOk,
        "mine rail has no duplicate static cart and tool cart styles are unique and cached": cartCacheOk,
        "room elements have 12-16 deterministic cached options across all 13 hall elements": varietyOk,
        "every workshop has a floor and a bright edge of its own": kinds.length === indoors.length && indoors.every(k => kinds.includes(k)) && new Set(looks).size === kinds.length && looks.every(l => SPRITES[l]),
        "every place at work can be reached from the door, also in a mine dug to its end": spots.length > halls.length * 50 && !lost.length,
        "the first three at work stand on the floor of their workshop": first.length > halls.length * 14 && inside.length === first.length,
        "the consoles stand in the mine of their hall": below.length === halls.length * 36 && below.every(({ h, p }) => { const r = world.getRoom(Math.round(p.x), p.y); return r?.kind === 'mine' && r.project === h.id; }),
        "no sign names a place": words.length > 3 && words.every(t => /^([\\d.]+[KM%]?|\\d+ AT WORK|\\d+ NEEDS? YOU)$/.test(t)),
        "the help knows every kind of place": world.roomKind.every(k => known.has(k)),
      });
    }"""):
        check(ok, name)

    PAINTED = """() => [...document.querySelectorAll('.help-card')].map(card => {
      const c = card.querySelector('canvas'), px = new Uint32Array(c.getContext('2d').getImageData(0, 0, c.width, c.height).data.buffer);
      return [card.querySelector('.c-white').innerText, new Set(px).size, c.getBoundingClientRect().width * devicePixelRatio === c.width];
    })"""
    page.keyboard.press("?"); time.sleep(.6)
    seen, rows = [], []
    for look in ("graphics", "text"):
        cards = page.evaluate(PAINTED); seen.append(cards)
        rows.append(page.evaluate("() => [...document.querySelectorAll('.help-row')].map(row => row.children.length)"))
        check(len(cards) == 23 and all(ink > 3 and sharp for _, ink, sharp in cards), f"the help shows a sharp picture of every place: {look}", [c for c in cards if c[1] <= 3 or not c[2]] or len(cards))
        page.screenshot(path=OUT / f"help_{look}.png")
        narrow = page.evaluate("""() => { const ch = document.createElement('span'); ch.textContent = '0'.repeat(14); document.querySelector('.help-card > .row-wrap').append(ch); const least = ch.getBoundingClientRect().width; ch.remove();
          return [...document.querySelectorAll('.help-card > .row-wrap')].filter(e => e.getBoundingClientRect().width < least - 1).map(e => e.innerText.slice(0, 20)) }""")
        check(not narrow, f"no text of the help is squeezed beside its picture: {look}", narrow)
        page.keyboard.press("g"); time.sleep(.6)
    check([c[0] for c in seen[0]] == [c[0] for c in seen[1]] and seen[0] != seen[1], "both looks explain the same places")
    check(len(rows[0]) > 10 and rows[0] == rows[1], "and the same signs", rows)
    page.keyboard.press("Escape")
    after = dbg(page)
    check({u["id"] for u in before["units"]} == {u["id"] for u in after["units"]} and before["halls"] == after["halls"], "the pictures of the help leave the castle alone")
    other = g.page(1024, 664, device_scale_factor=2)
    check(until(lambda: not other.locator("#first-hint").is_visible(), 15), "the hint goes away by itself")
    other.reload(); time.sleep(1)
    check(not other.locator("#first-hint").is_visible(), "and does not come back")


def understand(g):
    """Numbers, keys 1-9, hover cards, no cut rows/lines at any size, bubble separation and edge cases."""
    f = g.feed
    page = g.page(1024, 664, device_scale_factor=2)
    time.sleep(1.5)
    # 1. First-visit hint shows once, disappears on key/click, stays gone on reload
    hint_before = page.locator("#first-hint").is_visible()
    page.keyboard.press("Shift"); time.sleep(.2)
    hint_after = page.locator("#first-hint").is_visible()
    check(hint_before and not hint_after, "first-visit hint appears once and disappears on first key", (hint_before, hint_after))

    said = page.evaluate("""async jobs => { const { describeJob } = await import('/explain.js');
      return jobs.map(([k, x, w, l]) => describeJob({ simTime: 9, jobOf: () => ({ k, x, w, l, t: 5 }) }, { status: 'working' }).text) }""",
      [["command", "console", "run_command", "run_command"], ["command", "console", "", "run command"], ["command", "console", "shell", "npm test"], ["command", "console", "git push", "Send it"], ["read", "book", "read_file", "read_file"], ["edit", "hammer", "write_file", "a.py"],
       ["wait", "", "", "Wait for the tests"], ["wait", "", "", "the tests"], ["wait", "", "", ""], ["tool", "clock", "Monitor", "waiting until noon"]])
    check(said == ["Runs a command", "Runs a command", "Runs npm test", "Runs git push (Send it)", "Reads a file", "Writes a.py", "Waits for the tests", "Waits for the tests", "Waits for background work", "Waits until noon"], "a job is told once and in plain words", said)

    # 2. Numbers match between list, debug() and map bubbles, and stay stable when others start/finish
    page.keyboard.press("+"); time.sleep(.8)   # zoom to 32px to also check short tool labels
    d = dbg(page)
    nums = d["numbers"]
    list_badges = page.evaluate("[...document.querySelectorAll('#menu-body .now-row .num-badge')].map(e => Number(e.textContent.trim()))")
    active_ids = [u["id"] for u in d["units"] if u["status"] in ("working", "waiting")]
    check(set(nums) == set(active_ids) and all(n in nums.values() for n in list_badges), "every agent at work has a number in the list", (nums, list_badges))
    bad_bbl = [b for b in d["bubbles"] if b["num"] != nums.get(b["id"])]
    check(not bad_bbl, "every map bubble shows the same number as the list", bad_bbl[:3])

    # Stability: finish agent with number 2, keep #1 and #3 unchanged, then start a new agent; it gets #2
    by_num = {n: uid for uid, n in nums.items()}
    u1, u2, u3 = by_num.get(1), by_num.get(2), by_num.get(3)
    with f.lock:
        f.status(u2, "done", now())
    until(lambda: u2 not in dbg(page)["numbers"], 4)
    mid = dbg(page)["numbers"]
    check(mid.get(u1) == 1 and mid.get(u3) == 3 and 2 not in mid.values(), "finishing #2 leaves #1 and #3 unchanged", mid)
    with f.lock:
        new_u = f.spawn(now())["id"]
    until(lambda: new_u in dbg(page)["numbers"], 4)
    after = dbg(page)["numbers"]
    check(after.get(new_u) == 2 and after.get(u1) == 1 and after.get(u3) == 3, "a new agent takes the lowest free number", after)

    # 3. Keys 1-9 select that dwarf and move the camera to it
    page.keyboard.press("3"); time.sleep(.4)
    d3 = dbg(page)
    t3 = next(u for u in d3["units"] if u["id"] == u3)
    box = page.locator("#fort-canvas").bounding_box()
    cx = (t3["x"] + .5) * d3["camera"]["tile"] - d3["camera"]["x"]
    cy = (t3["y"] + .5) * d3["camera"]["tile"] - d3["camera"]["y"]
    check(d3["selected"] == u3 and 0 < cx < box["width"] and 0 < cy < box["height"], "key 3 selects #3 and moves camera to it", (d3["selected"], u3, round(cx), round(cy)))
    page.screenshot(path=OUT / "understand_32px.png")

    # 4. Hover card appears for workshop, room, hall, mill, and dwarf, and stays inside #map-pane
    page.keyboard.press("-"); time.sleep(.3)   # back to 16px
    # Click top of overview map so surface (mill), Great Hall, and top hall (harbor-api) are all on screen
    ov = page.locator("#overview").bounding_box()
    page.mouse.click(ov["x"] + ov["width"] * 0.5, ov["y"] + ov["height"] * 0.12); time.sleep(.3)
    def hover_tile(tx, ty, label):
        m = dbg(page)["camera"]
        cb = page.locator("#fort-canvas").bounding_box()
        px, py = cb["x"] + (tx + .5) * m["tile"] - m["x"], cb["y"] + (ty + .5) * m["tile"] - m["y"]
        page.mouse.move(px, py)
        ok = until(lambda: (c := dbg(page)["card"]) and c["visible"], 2)
        c = dbg(page)["card"]
        mp = page.locator("#map-pane").bounding_box()
        inside = bool(c and c["rect"]["left"] >= mp["x"] - 1 and c["rect"]["top"] >= mp["y"] - 1
                      and c["rect"]["right"] <= mp["x"] + mp["width"] + 1 and c["rect"]["bottom"] <= mp["y"] + mp["height"] + 1)
        not_under = bool(c and not (c["rect"]["left"] <= px <= c["rect"]["right"] and c["rect"]["top"] <= py <= c["rect"]["bottom"]))
        return ok, c, inside, not_under

    targets = page.evaluate("""async () => {
      const { units, camera } = fort.debug();
      const cb = document.getElementById('fort-canvas').getBoundingClientRect();
      const vis = u => { const x = (u.x + .5) * camera.tile - camera.x, y = (u.y + .5) * camera.tile - camera.y; return x > 24 && y > 24 && x < cb.width - 24 && y < cb.height - 24; };
      const u = units.find(x => x.status === 'working' && vis(x)) || units.find(vis);
      return { dwarf: u ? [u.x, u.y, u.name] : null, great: [35, 18], mill: [47, 3] };
    }""")
    forge_ok = room_ok = hall_ok = mill_ok = dwarf_ok = False
    ok, c, ins, nu = hover_tile(*targets["mill"], "mill")
    mill_ok = ok and ins and nu and "MILL = PROCESSOR" in c["title"]
    ok, c, ins, nu = hover_tile(*targets["great"], "great")
    room_ok = ok and ins and nu and "GREAT HALL" in c["title"] and any("Now:" in l for l in c["lines"])
    page.screenshot(path=OUT / "understand_card_great.png")
    if targets["dwarf"]:
        ok, c, ins, nu = hover_tile(targets["dwarf"][0], targets["dwarf"][1], "dwarf")
        dwarf_ok = ok and ins and nu and targets["dwarf"][2] in c["title"]
    h0_spots = page.evaluate("""async projects => {
      const { World } = await import('/world.js'), w = new World();
      w.syncProjects(projects, [], true);
      const h = w.halls.get('p0');
      const busy = fort.debug().units.map(u => [u.x, u.y]);
      const free = list => list.find(p => busy.every(([bx, by]) => Math.hypot(bx - p.x, by - p.y) > 1.5)) || list[0];
      return { forge: free(h.rooms.forge), hall: free(h.rooms.hall), part: h.doorPos.y / w.height };
    }""", g.state()["projects"])
    page.mouse.click(ov["x"] + ov["width"] * 0.45, ov["y"] + ov["height"] * h0_spots["part"]); time.sleep(.3)   # on the small map: the hall of p0 comes into the picture
    ok, c, ins, nu = hover_tile(h0_spots["forge"]["x"], h0_spots["forge"]["y"], "forge")
    forge_ok = ok and ins and nu and "THE FORGE" in c["title"]
    if forge_ok:
        cam_before = dbg(page)["camera"]
        cb = page.locator("#fort-canvas").bounding_box()
        fx = cb["x"] + (h0_spots["forge"]["x"] + .5) * cam_before["tile"] - cam_before["x"]
        fy = cb["y"] + (h0_spots["forge"]["y"] + .5) * cam_before["tile"] - cam_before["y"]
        page.mouse.click(fx, fy); time.sleep(.2)
        c_pin = dbg(page)["card"]
        check(c_pin and c_pin["pinned"] and dbg(page)["camera"] == cam_before, "click on workshop keeps card and moves nothing", (c_pin, cam_before))
        page.screenshot(path=OUT / "understand_card_forge.png")
        page.keyboard.press("Escape"); time.sleep(.1)
    ok, c, ins, nu = hover_tile(h0_spots["hall"]["x"], h0_spots["hall"]["y"], "hall")
    hall_ok = ok and ins and nu and "HARBOR-API" in c["title"] and any("A hall is a project" in l for l in c["lines"])
    check(mill_ok and room_ok and dwarf_ok and forge_ok and hall_ok, "card appears for workshop, room, hall, mill and dwarf inside map",
          {"mill": mill_ok, "great": room_ok, "dwarf": dwarf_ok, "forge": forge_ok, "hall": hall_ok})

    # 5. No row of #menu-body and no line of #log-bar is cut at ALL sizes including tv
    NO_CUT = """() => {
      const clipped = [];
      for (const [id, sel] of [['menu-body', '.item-btn'], ['log-bar', '.log-line']]) {
        const box = document.getElementById(id);
        if (!box || !box.offsetHeight) continue;
        const br = box.getBoundingClientRect();
        for (const row of box.querySelectorAll(sel)) {
          const r = row.getBoundingClientRect();
          if (!r.height) continue;
          if (r.top < br.top - 1 || r.bottom > br.bottom + 1) clipped.push([id, row.innerText.slice(0, 30), Math.round(r.bottom - br.bottom)]);
        }
      }
      return clipped;
    }"""
    size_bad = []
    for name, w, h, kw in (
        ("real", 1024, 664, {"device_scale_factor": 2}),
        ("ipad", 2048, 1536, {}),
        ("laptop", 1280, 720, {}),
        ("phone", 390, 844, PHONE),
        ("panel", 760, 900, {}),
        ("tv", 1920, 1080, {"device_scale_factor": 2, "query": "?tv&quiet"}),
    ):
        p = g.page(w, h, **kw)
        if name == "tv":
            p.keyboard.press("Enter"); time.sleep(.4)
        time.sleep(.6)
        cut = p.evaluate(NO_CUT)
        if cut:
            size_bad.append((name, cut))
        if name == "tv":
            has_k = p.locator("#menu-keys .k").count()
            check(has_k == 0 and "Arrows: move" in p.locator("#menu-keys").inner_text(), "TV has no keyboard letters and shows remote hint", has_k)
        p.context.close()
    check(not size_bad, "no row of the list and no line of the log is cut at all sizes incl. tv", size_bad[:3])

    # 6. Bubbles do not overlap signs, dwarves, or each other, even with several agents at one workshop
    ws_ids = [uid for uid in f.units if uid != "demo-1"][:4]
    with f.lock:
        for uid in ws_ids:
            f.units[uid].update(project="p0", status="working", parent=None)
    ends = [g.begin(uid, ("file_change", None, f"file{i}.js", f"src/file{i}.js")) for i, uid in enumerate(ws_ids)]
    time.sleep(3.5)
    p32 = g.page(1280, 720)
    p32.keyboard.press("+"); time.sleep(.4)
    p32.keyboard.press("1"); time.sleep(.6)
    overlap = p32.evaluate("""() => {
      const d = fort.debug(), bbls = d.bubbles, cam = d.camera, t = cam.tile;
      const hits = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
      const bad = [];
      for (let i = 0; i < bbls.length; i++) {
        for (let j = i + 1; j < bbls.length; j++) if (hits(bbls[i], bbls[j])) bad.push(['bbl-bbl', bbls[i].num, bbls[j].num]);
        for (const u of d.units) {
          const ux = Math.round(u.x * t - cam.x), uy = Math.round(u.y * t - cam.y);
          if (hits(bbls[i], { x: ux, y: uy, w: t, h: t })) bad.push(['bbl-dwarf', bbls[i].num, u.name]);
        }
      }
      const labeled = bbls.filter(b => b.label).map(b => b.label);
      return { count: bbls.length, bad, labeled };
    }""")
    check(overlap["count"] >= 2 and not overlap["bad"], "bubbles do not overlap dwarves or each other", overlap)
    check(all(len(lbl) <= 10 for lbl in overlap["labeled"]), "bubble tool labels stay at most 10 letters", overlap["labeled"])
    p32.screenshot(path=OUT / "understand_labels_32px.png")
    sign_ok = p32.evaluate("""async () => {
      const { placeBubbles } = await import('/bubbles.js');
      const signs = [{ x: 100, y: 80, w: 120, h: 16 }];
      const dwarves = [{ x: 140, y: 112, w: 32, h: 32 }, { x: 176, y: 112, w: 32, h: 32 }];
      const items = [
        { u: { id: 'a' }, kind: 'hammer', inst: 'hammer', num: 1, forms: [{ label: 'Edit', size: '', w: 84 }, { label: '', size: '', w: 44 }], ax: 156, ay: 112, h: 40, tile: 32, prio: 1 },
        { u: { id: 'b' }, kind: 'book', inst: 'book', num: 2, forms: [{ label: 'Read', size: '', w: 84 }, { label: '', size: '', w: 44 }], ax: 192, ay: 112, h: 40, tile: 32, prio: 1 },
      ];
      const out = placeBubbles(items, 800, 600, dwarves, signs);
      const hits = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
      const hitSign = out.some(b => signs.some(s => hits(b, s)));
      const hitDwarf = out.some(b => dwarves.some(d => hits(b, d)));
      const hitSelf = hits(out[0], out[1]);
      const ordered = out[0].x + out[0].w / 2 <= out[1].x + out[1].w / 2;
      return !hitSign && !hitDwarf && !hitSelf && ordered;
    }""")
    check(sign_ok, "bubbles avoid world.signs, dwarves, each other, and keep x-order")
    for end in ends:
        end()
    p32.context.close()

    # 7. Stress edge cases: 12 active agents, 60 resting agents, long names, no limits, no health
    with f.lock:
        f.limits = []
        for i in range(14):
            f.projects[f"p{i}"]["name"] = f"very-long-project-name-number-{i:02d}-enterprise"
        while len(f.units) < 72:
            u = f.spawn(now() - 1000000, quiet=True)
            u["status"] = "done"
        ids_all = list(f.units.keys())
        for i, uid in enumerate(ids_all):
            f.units[uid]["status"] = "working" if i < 12 else "done"
        f.units[ids_all[0]].update(title="", model="", effort=None)
    g.computer(None)
    stress = g.page(1024, 664, device_scale_factor=2)
    time.sleep(1.2)
    cut_stress = stress.evaluate(NO_CUT)
    has_more = "more" in stress.locator("#menu-body").inner_text().lower()
    check(not cut_stress and has_more, "with 12 active and 60 resting agents, no row is cut and +N more is shown", (cut_stress, has_more))
    check(not re.search(r"undefined|\bnan\b|\bnull\b", text(stress)), "no broken text with missing title/model/limits/health")
    stress.screenshot(path=OUT / "understand_stress.png")
    stress.context.close()


PARTS = {f.__name__: f for f in (commands, order, health, quiet, works, land, understand, rooms, environments, tv, zoom, repaint, sizes, instruments, calm, sound, late, places, quick, hands, permits, past, opening, looks, panels, replay, loss, unread, odd, consoles, keys, screens)}   # the longest first
STAGED = {"environments", "commands", "unread", "sizes", "rooms", "instruments", "health", "works", "understand", "late", "order", "quiet", "calm", "sound", "quick", "consoles", "permits", "panels", "looks", "hands", "past", "opening", "odd"}
OUT.mkdir(exist_ok=True)
some = sys.argv[1:] or list(PARTS)
if len(some) == 1:
    with sync_playwright() as pw:
        game = Game(pw.chromium.launch(), some[0] in STAGED)
        try:
            PARTS[some[0]](game)
            check(not game.errors, "no script errors", game.errors[:3]); check(not game.outside, "no outside requests", game.outside[:3])
        finally:
            game.stop()
    sys.exit(bool(bad))


def alone(name):
    t = time.time()
    return subprocess.run([sys.executable, __file__, name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=150), time.time() - t


with ThreadPoolExecutor(int(os.environ.get("JOBS", 8))) as pool:   # not all at once: the frame times are measured too
    runs = list(pool.map(alone, some))
failed = []
for name, (run, took) in zip(some, runs):
    print(f"== {name}, {took:.0f} s: {PARTS[name].__doc__}\n{run.stdout}")
    failed += [name] * bool(run.returncode)
print(f"PASS, {len(some)} parts" if not failed else "FAILED: " + ", ".join(failed))
sys.exit(bool(failed))
