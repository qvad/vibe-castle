"""Shows a recorded take in the game's own page, frame by frame, and films it. film.js runs first in the page: a clock that only this script moves on,
and answers from the take instead of a server. So every showing is the same, and walking and animations have their normal speed.
A shot is a list of beats: dict(t: from this time of the take on, s: seconds, a, b: the two lines of text, cam: at a tile or behind ids, with the tile size, or down an open screen, keys: pressed first,
unseen: so many seconds go by after the keys before it is filmed).
Beside the picture it writes down what would be heard and when; ../../sound/mix.py makes the sound track from that."""
import base64, gzip, json, mimetypes, subprocess, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from demo import DemoMachine

WEB, FPS = HERE.parents[1] / "web", 30
STYLE = """
#film-cap { position: fixed; left: 0; right: 0; bottom: 0; height: %(h)dpx; background: #07080a; border-top: %(b)dpx solid #424852; font: %(f)dpx/%(l)dpx Fort, monospace;
  padding: %(p)dpx %(q)dpx; box-sizing: border-box; z-index: 99; white-space: pre; overflow: hidden }
#cap1 { color: #f5d55c } #cap2 { color: #ebe6dc }
#app { height: calc(100%% - %(h)dpx) !important }
.cursor-blk { animation: none !important }
"""
TAGS = "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"   # without them browsers show the browns too red
PICTURE = f"scale=%d:%d:flags=neighbor,format=gbrp,scale=out_color_matrix=bt709:out_range=tv:flags=bilinear+accurate_rnd+full_chroma_inp,format=yuv420p,{TAGS}"
CLOSE = "#status-bar, #menu-pane, #log-bar { display: none !important }"   # a close-up shows the map only
VIEWS = {"wide": (1920, 1080, 1), "close": (960, 540, 2), "square": (540, 540, 2), "page": (1500, 950, 1)}   # the page's size, and how many times larger the picture is. "page" has no text below it


# The box has no limits and tells nothing of the computer: what the film shows of both is invented, and its text says so.
LIMITS = [("Claude · Weekly", 58, 96), ("Claude · 5-hour", 83, 3.2), ("Codex · Weekly", 91, 130), ("Codex · 5-hour", 64, 1.4), ("Gemini · Weekly", 72, 50), ("Gemini · 5-hour", 31, 2)]   # percent left, hours until it is reset


def load(path):
    rec = {"states": [], "events": [], "besides": [], "consoles": [], "units": {}}
    for r in map(json.loads, gzip.open(path, "rt")):
        if r["kind"] == "state":
            rec["states"].append([r["at"], r["data"]])
        elif r["kind"] == "events":
            rec["events"] += [[r["at"], e] for e in r["data"]["events"]]
            rec["besides"].append([r["at"], {k: r["data"][k] for k in ("cmds", "ctx") if k in r["data"]}])
        elif r["kind"] == "console":
            rec["consoles"].append([r["at"], r["data"]])
        elif r["kind"] == "unit":
            rec["units"].setdefault(r["id"], []).append([r["at"], r["data"]])
    for _, s in rec["states"]:
        s["projects"] = rec["states"][-1][1]["projects"]   # the halls stand in the same order in every scene
    return limited(rec, LIMITS[::2])


def limited(rec, limits):
    """The same take with these limits of the AI providers."""
    first = rec["states"][0][0]
    told = [{"name": name, "left": left, "resets": first + hours * 3600000, "at": first} for name, left, hours in limits]
    return {**rec, "states": [[t, {**s, "limits": told}] for t, s in rec["states"]]}


def sized(rec, sizes):
    """The same take with these sizes of the agents' contexts: {agent: [tokens in use, tokens at which it shortens its context, tokens that its model takes]}."""
    states = [[t, {**s, "units": [{**u, "ctx": sizes.get(u["id"], u.get("ctx"))} for u in s["units"]]}] for t, s in rec["states"]]
    return {**rec, "states": states, "besides": [[t, {**b, "ctx": {u: sizes.get(u, c) for u, c in b.get("ctx", {}).items()}}] for t, b in rec["besides"]]}


def paused(rec, stops):
    """The same take with longer pauses: stops = [(time of the take, more ms)]."""
    def f(x):
        if isinstance(x, dict):
            return {k: f(v) for k, v in x.items()}
        if isinstance(x, list):
            return [f(v) for v in x]
        return x + sum(more for at, more in stops if x > at) if isinstance(x, (int, float)) and x > 1.7e12 else x
    return f(rec)


class Page:
    def __init__(self, pw, rec, start, view="close"):
        w, h, times = VIEWS[view]
        wide, k = view in ("wide", "page"), 2 // times
        self.browser = pw.chromium.launch()
        ctx = self.browser.new_context(viewport={"width": w, "height": h}, bypass_csp=True)
        self.page = page = ctx.new_page()
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.route("**/*", self.serve)
        before = [s for s in rec["states"] if s[0] <= start][-1:] or rec["states"][:1]
        part = {"start": start, "states": before + [s for s in rec["states"] if s[0] > start], "events": [e for e in rec["events"] if e[1]["i"] > before[0][1]["cursor"]],
                "besides": [b for b in rec["besides"] if b[0] <= start][-1:] + [b for b in rec["besides"] if b[0] > start],
                "consoles": [c for c in rec["consoles"] if c[0] > start - 8000], "units": rec["units"],
                "machines": [[t, DemoMachine().shown(t / 1000)] for t in range(int(start), int(start) + 120000, 2000)]}
        page.add_init_script("window.__REC = " + json.dumps(part) + ";\n" + (HERE / "film.js").read_text())
        page.goto("http://fort.test/")
        page.add_style_tag(content=STYLE % {"h": 84 * k, "b": 2 * k, "f": 32 * k, "l": 36 * k, "p": 4 * k, "q": 14 * k} + ("" if wide else CLOSE) if view != "page" else "#film-cap { display: none }")
        page.evaluate("""w => { const d = document.createElement('div'); d.id = 'film-cap'; for (const i of ['cap1', 'cap2']) { const e = document.createElement('div'); e.id = i; d.append(e); }
          document.body.append(d); window.__cam.wide = w; return document.fonts.load('32px Fort') }""", wide)
        self.now = start
        self.tick(1, 34)
        page.wait_for_timeout(400)
        self.tick(3, 34)
        self.cdp = ctx.new_cdp_session(page)

    def serve(self, route):
        name = route.request.url.split("/", 3)[3].split("?")[0] or "index.html"
        if not (WEB / name).is_file():
            return route.fulfill(status=404, body="")
        body = (WEB / name).read_bytes()
        if name == "main.js":
            body += b"\nwindow.__game = { renderer, sim, sound };\n"   # film.js needs them
        route.fulfill(body=body, content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")

    def tick(self, n, dt):
        if n:
            self.now = self.page.evaluate("async ([n, dt]) => { let t; for (let i = 0; i < n; i++) t = await window.__tick(dt); return t }", [n, dt])

    def shot(self):
        return base64.b64decode(self.cdp.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True})["data"])


def film(rec, beats, out, view="close", lead=3000):
    """Films a shot. Beside the picture goes a json with its length and its sounds, at seconds of the shot."""
    w, h, times = VIEWS[view]
    with sync_playwright() as pw:
        p, n, cues = Page(pw, rec, beats[0]["t"] - lead, view), 0, []
        ff = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "image2pipe", "-c:v", "png", "-r", str(FPS), "-i", "-", "-vf", PICTURE % (w * times, h * times),
                               "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-r", str(FPS), "-video_track_timescale", "15360", str(out)], stdin=subprocess.PIPE)
        for b in beats:
            if cam := b.get("cam"):
                p.page.evaluate("c => Object.assign(window.__cam, { at: null, ids: [] }, c)", cam)
            if (skip := b.get("t", 0) - p.now) > 0:
                p.tick(round(skip / 34), 34)
            for key in b.get("keys", []):
                p.page.keyboard.press(key)
            p.tick(round(b.get("unseen", 0) * 1000 / 34), 34)
            p.page.evaluate("([a, b]) => { window.__cap(a, b); window.__cues() }", [b["a"], b["b"]])
            from_, at = p.now, n / FPS
            for _ in range(round(b["s"] * FPS)):
                p.tick(1, 1000 / FPS)
                ff.stdin.write(p.shot())
                n += 1
            cues += [dict(c, at=round(at + (c["at"] - from_) / 1000, 3)) for c in p.page.evaluate("window.__cues()")]
        ff.stdin.close()
        p.browser.close()
        if ff.wait() or p.errors:
            raise SystemExit(f"{out}: ffmpeg {ff.returncode}, page errors {p.errors[:3]}")
        Path(out).with_suffix(".json").write_text(json.dumps({"s": n / FPS, "cues": cues}))
        print(f"{Path(out).stem}: {n / FPS:.1f} s, {len(cues)} sounds", flush=True)


def still(rec, t, out, view="close", cam=None, a="", b="", lead=3000, keys=()):
    """One picture of the take at the time t."""
    with sync_playwright() as pw:
        p = Page(pw, rec, t - lead, view)
        p.page.evaluate("__game.sound.mode = 'off'")   # as at the first visit
        p.page.evaluate("([c, a, b]) => { Object.assign(window.__cam, c || {}); window.__cap(a, b) }", [cam, a, b])
        p.tick(max(1, round((t - p.now) / 34)), 34)
        for key in keys:
            p.page.keyboard.press(key)
            p.tick(10, 34)
        Path(out).write_bytes(p.shot())
        p.browser.close()


def trace(rec, beats, ids, lead=3000):
    """When each text comes, and when the game shows these agents at which work: for the times of the beats."""
    t = zero = beats[0]["t"]
    for b in beats:
        t = max(t, b.get("t", 0))
        print(f"{(t - zero) / 1000:7.2f} TEXT {b['a']} / {b['b']}")
        t += b["s"] * 1000
    with sync_playwright() as pw:
        p, last = Page(pw, rec, zero - lead), {}
        while p.now < t:
            p.tick(3, 34)
            for u in p.page.evaluate("window.fort.debug().units"):
                seen = (u["status"], "walks to" if u["walking"] else "at", u["shown"], (u["room"] or {}).get("kind"), u["bubble"])
                if u["id"] in ids and last.get(u["id"]) != seen:
                    last[u["id"]] = seen
                    print(f"{(p.now - zero) / 1000:7.2f}  agent {ids.index(u['id'])} ({u['x']}, {u['y']})", *seen)
        p.browser.close()
