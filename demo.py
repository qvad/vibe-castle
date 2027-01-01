"""Invented agents, so the game can be tested or shown without real data."""
import math, random, time
from collections import deque
from datetime import datetime, timedelta

from feed import ALLOW, CALLS, Feed, midnights, now, program
from instruments import instrument, shown
from machine import gpu

# Demo material. Commands are (label, command); tools are (name, label, input).
SHELLS = [("Run unit tests", "python3 -m unittest discover -s tests -p 'test_*.py'"), ("Run the test suite", "npm test -- --run"), ("Show the working tree", "git status --short"),
          ("Show recent commits", "git log --oneline -12"), ("Show the change", "git diff --stat HEAD~1"), ("Build the web app", "npm run build"), ("Check service logs", "journalctl --user -u harbor-api -n 40 --no-pager"),
          ("List running containers", "docker ps --format '{{.Names}} {{.Status}}'"), ("Build the image", "docker build -t harbor-api:dev ."), ("Check the other machine", "ssh buildbox uptime"),
          ("Search the sources", "rg -n 'retry_after' src/"), ("Check the health endpoint", "curl -s http://127.0.0.1:8080/health"), ("Type check", "npx tsc --noEmit"), ("Compile the release", "cargo build --release"),
          ("Run the migration", "python3 tools/migrate.py --dry-run"), ("Count lines", "wc -l src/router.ts src/store.ts"), ("Stage the fix", "git add -p src/auth.py"), ("Publish the branch", "git push origin fix/login-redirect")]
TOOLS = [(34, "command_execution", None, "", ""), (10, "dynamic_tool", "Read", "src/router.ts", "file_path: /srv/harbor-api/src/router.ts"), (3, "dynamic_tool", "read_file", "docs/schema.sql", "path: docs/schema.sql"),
         (11, "file_change", None, "router.ts", "src/router.ts"), (3, "file_change", None, "settings.py", "app/settings.py"), (2, "dynamic_tool", "Write", "CHANGELOG.md", "file_path: CHANGELOG.md"),
         (4, "file_search", None, "retry_after", "retry_after"), (3, "dynamic_tool", "Grep", "def handle_", "pattern: def handle_\npath: src"), (2, "dynamic_tool", "ToolSearch", "browser click", "query: browser click"),
         (1, "dynamic_tool", "Glob", "**/*.sql", "pattern: **/*.sql"), (3, "web_search", None, "webgl tile map performance", "webgl tile map performance"), (1, "dynamic_tool", "wikipedia", "Lighthouse", "query: Lighthouse"),
         (2, "dynamic_tool", "WebFetch", "docs.python.org/3/library/sqlite3", "url: https://docs.python.org/3/library/sqlite3.html"), (3, "dynamic_tool", "mcp__browser__browser_click", "Save button", "selector: button#save"),
         (1, "dynamic_tool", "mcp__browser__browser_screenshot", "the settings page", ""), (1, "dynamic_tool", "mcp__t3-code__preview_snapshot", "the preview", ""),
         (3, "dynamic_tool", "mcp__memory__search_nodes", "upload timeouts", "query: upload timeouts"), (1, "dynamic_tool", "mcp__memory__add_observations", "a lesson", "contents: Retry uploads only on 429 and 503."),
         (1, "dynamic_tool", "mcp__memory__open_nodes", "deploy notes", "names: deploy notes"), (1, "dynamic_tool", "SendMessage", "Tests are green", "to: lead\nmessage: Tests are green."),
         (1, "dynamic_tool", "mcp__t3-code__t3_thread_send", "status for the lead", "message: The fix is ready for review."), (1, "dynamic_tool", "Agent", "Check the result", "prompt: Check the result of the upload fix."),
         (1, "dynamic_tool", "TaskStop", "the watcher", "task_id: b7"), (2, "dynamic_tool", "mcp__t3-code__t3_background_wait", "the build", "taskIds: b7"), (1, "dynamic_tool", "Monitor", "the deploy log", "command: tail -f deploy.log"),
         (2, "todo_list", None, "Plan: 3 of 5 done", ""), (1, "dynamic_tool", "Skill", "verification-before-completion", "skill: verification-before-completion"),
         (1, "dynamic_tool", "mcp__t3-code__request_secret", "the staging login", "label: Staging login"), (2, "dynamic_tool", "mcp__t3-code__link_pull_request", "the upload fix", "url: https://example.org/harbor-api/pull/41"),
         (18, "reasoning", None, "", ""), (8, "assistant_message", None, "The tests pass; next I will check the upload path.", ""), (1, "compaction", None, "Context compacted", ""), (1, "checkpoint", None, "Checkpoint", "")]
OUTPUTS = {
    "git log": "4f2c9a1 (HEAD -> fix/login-redirect) Keep the query string after login\n9be01d7 Retry uploads on 429 and 503\n1a7c3e5 Add dark mode to settings\nc80f2b4 Überprüfe die Übersetzung — 日本語 ✓\n07d4aa9 Drop the old migration table\n",
    "git diff": "diff --git a/src/router.ts b/src/router.ts\n@@ -41,7 +41,9 @@ export function redirect(req) {\n-  return to(\"/\");\n+  const next = req.query.next ?? \"/\";\n+  return to(safePath(next));\n }\n 3 files changed, 24 insertions(+), 7 deletions(-)\n",
    "npm test": "> harbor-api@2.4.0 test\n> vitest --run\n\n ✓ src/router.test.ts (14 tests) 212ms\n ✓ src/store.test.ts (9 tests) 88ms\n ✓ src/upload.test.ts (6 tests) 1.4s\n\n Test Files  3 passed (3)\n      Tests  29 passed (29)\n",
    "python3": "..........................\n----------------------------------------------------------------------\nRan 26 tests in 0.214s\n\nOK\n",
    "git status": " M src/router.ts\n M app/settings.py\n?? tests/test_redirect.py\n",
    "docker": "harbor-api Up 3 hours (healthy)\nharbor-db Up 2 days\ntidepool-cache Up 2 days\n",
}
FAILURE = ("> harbor-api@2.4.0 build\n> tsc -p . && vite build\n\nsrc/store.ts:88:17 - error TS2339: Property 'retryAfter' does not exist on type 'Response'.\n\n"
           "88     const wait = res.retryAfter ?? 5;\n                   ~~~~~~~~~~\n\nFound 1 error in src/store.ts:88\nerror Command failed with exit code 2.\n")
# Commands that never get through: (who refuses, why, label, command).
REFUSED = [("hook", "Pushing to the main branch needs a review first", "Publish the branch", "git push origin main"), ("hook", "Recursive delete outside the project folder", "Delete the old cache", "rm -rf ~/.cache/harbor"),
           ("rule", "Reading credential files is not allowed", "Look up the deploy settings", "cat deploy/production.env"), ("check", 'Dangerous rm operation on possibly-empty variable path: "$OLD"/worktree', "Remove the old worktree", 'rm -r "$OLD"/worktree'),
           ("rule", "it gives no reason", "Restart the service", "sudo systemctl restart harbor-api"), ("user", "you said no", "Publish the package", "npm publish --access public")]
PERMITS = [("console", "command", "rm -rf build/ dist/ .cache/", "Delete the old build folder"), ("console", "command", "git push --force-with-lease origin fix/login-redirect", "A forced push rewrites the branch"),
           ("console", "command", "sudo systemctl restart harbor-api.service", "Restarting a system service"), ("console", "command", "docker volume prune -f", "Removes data of stopped containers"),
           ("hammer", "edit", "/etc/caddy/Caddyfile", "Writes outside the project folder")]
QUESTIONS = [("Database", "Which database should the new service use?", ["SQLite", "PostgreSQL", "Keep the current one"]), ("Release", "Ship this today or wait for the review?", ["Ship today", "Wait for review"]),
             ("Theme", "Should dark mode follow the system setting?", ["Follow the system", "Always a switch", "Both"])]


class DemoFeed(Feed):
    """Invented agents. step(t) moves the made-up world to time t, so it can also fill a past day."""
    HALLS = [("harbor-api", 310000), ("lighthouse-web", 142000), ("tidepool", 61000), ("kelp-search", 27000), ("barnacle-ci", 9100), ("driftwood", 2600), ("new-reef", 240),
             ("anchor-docs", 42000), ("sandbar", 26000), ("coral-bench", 15000), ("plankton", 12500), ("gull-notes", 9000), ("mooring", 6400), ("jetsam", 3900)]
    TASKS = ["Fix the login redirect", "Speed up image upload", "Write release notes", "Add dark mode to settings", "Find the memory leak", "Review the billing change",
             "Port the map to WebGL", "Clean up old migrations", "Translate the onboarding", "Test the backup restore", "Compare three search engines", "Plan the winter release"]
    MODELS = [("claude", "claude-opus-5-6", "high"), ("claude", "claude-sonnet-5-6", "low"), ("codex", "gpt-5.6-luna", "xhigh"), ("gemini", "gemini-4-neon-high", None), ("grok", "grok-4.5", "high"), ("local", "qwen3-coder", None)]
    CONTEXT = {"claude": (217000, 1000000), "codex": (258400, 258400), "grok": (256000, 256000), "local": (262144, 262144)}   # at how many tokens the context is shortened, and how many the model takes; Gemini does not report them

    def __init__(self, seed=437, t=None):
        super().__init__(True)
        self.rng, self.count_units, self.jobs = random.Random(seed), 0, 0
        self.parallel = random.Random(seed)
        self.calls = {}   # the last calls of each unit, by its id
        for i, (name, work) in enumerate(self.HALLS):
            self.projects[f"p{i}"] = {"name": name, "work": work}
        t = t or now()
        for i in range(20):
            self.spawn(t - self.rng.randrange(1, 9) * 3600000, quiet=True)
        for i, u in enumerate(self.units.values()):
            u.update(status=["working", "done", "working", "done", "failed", "done", "stopped", "done"][i % 8], since=t - self.rng.randrange(60, 9000) * 1000,
                     mode=["full", "edits", "auto", "ask", "full", "auto"][i % 6])
        asleep = self.spawn(t - 5400000, quiet=True)
        asleep.update(title="Count the lighthouse keepers", last=t - 720000)
        self.asleep = asleep["id"]
        for when in sorted(t - self.rng.randrange(100000, 86000000) for _ in range(900)):
            self.past(when)
        for uid, u in self.units.items():
            when = t - 400000
            for _ in range(8):
                job = self.pick(calls=True)
                when += self.rng.randrange(8000, 30000)
                self.begin(uid, when, job)
                self.finish(self.busy(uid), when + self.rng.randrange(200, 6000), quiet=uid != "demo-1")
            u["last"] = t - 720000 if uid == self.asleep else min(u["last"], t)
        for n in range(9):
            uid = self.rng.choice(list(self.units))
            unit, (by, why, label, command) = self.units[uid], self.rng.choice(REFUSED)
            self.add_block({"t": t - (n * n * 3 + 1) * 1700000, "u": uid, "title": unit["title"], "project": unit["project"], "x": "console", "w": program(command), "l": label, "by": by, "r": why})
        self.units["demo-1"]["mode"] = "ask"
        self.wait("demo-1", t - 8000, permission=True)
        week = 7 * 86400000
        self.limits = [{"name": "Claude · Weekly", "left": 58.0, "resets": t + 4 * 86400000, "span": week, "at": t, "burn": 3.8},
                       {"name": "Codex · Weekly", "left": 91.0, "resets": t + 6 * 86400000, "span": week, "at": t},
                       {"name": "Gemini · 5-hour", "left": 12.0, "resets": t + 7200000, "span": 5 * 3600000, "at": t, "burn": 16.5, "eta": 2618000},
                       {"name": "Grok · Weekly", "left": 34.0, "resets": t + 4 * 86400000, "span": week, "at": t}]
        self.tokens = [{"provider": "codex",  "total": 148200000, "input": 147100000, "cached": 141200000, "output": 1100000, "turns": 64},
                       {"provider": "local",  "total":  62400000, "input":  59800000, "cached":  52100000, "output": 2600000, "turns": 41},
                       {"provider": "gemini", "total":  34900000, "input":  34400000, "cached":  31800000, "output":  500000, "turns": 18},
                       {"provider": "claude", "total":  19500000, "input":  19100000, "cached":  17600000, "output":  400000, "turns": 12},
                       {"provider": "grok",   "total":   8200000, "input":   8000000, "cached":   6900000, "output":  200000, "turns": 7}]
        self.caravans = [{"name": "Nightly report", "next": t + 90000}, {"name": "Weekly upkeep", "next": t + 5 * 3600000}]
        self._seed_telemetry(t)

    def _seed_telemetry(self, t):
        """Attach realistic sample PRs, plans, branches and cache warmth so --demo showcases every hall cue."""
        sample_prs = {
            "p0": {"n": 41, "state": "open", "draft": False, "add": 910, "del": 140, "files": 14, "checks": "pass", "review": "approved", "merge": "clean"},
            "p1": {"n": 18, "state": "open", "draft": False, "add": 240, "del": 65, "files": 6, "checks": "pending", "review": "pending", "merge": "clean"},
            "p2": {"n": 9, "state": "open", "draft": False, "add": 410, "del": 88, "files": 9, "checks": "fail", "review": "changes", "merge": "conflict"},
            "p3": {"n": 5, "state": "open", "draft": True, "add": 72, "del": 14, "files": 3, "checks": None, "review": None, "merge": "clean"},
        }
        branches = ["fix/login-redirect", "feat/upload-stream", "refactor/tile-cache", "chore/winter-notes", "feat/dark-mode"]
        plans = [[3, 1, 5], [2, 1, 4], [4, 1, 6], [1, 1, 3]]
        for idx, u in enumerate(self.units.values()):
            u["branch"] = branches[idx % len(branches)]
            if u["project"] in sample_prs and not u["parent"]:
                u["pr"] = dict(sample_prs[u["project"]])
                u["lines"] = u["pr"]["add"] + u["pr"]["del"]
            else:
                u["pr"] = None
                u["lines"] = (idx % 6) * 140
            u["cache"] = [round(0.55 + (idx % 4) * 0.12, 2), t + (180000 if idx % 3 else 45000)] if u["provider"] in ("claude", "codex") else None
            u["plan"] = list(plans[idx % len(plans)]) if u["status"] == "working" and not u["parent"] else None

    def spawn(self, t, parent=None, quiet=False):
        self.count_units += 1
        r, uid = self.rng, f"demo-{self.count_units}"
        prov, model, effort = r.choice(self.MODELS)
        size = self.CONTEXT.get(prov)
        self.units[uid] = u = {"id": uid, "parent": parent and parent["id"], "title": r.choice(self.TASKS) if not parent else "Check: " + r.choice(self.TASKS).lower(),
                               "project": parent["project"] if parent else f"p{min(13, int(r.expovariate(0.35)))}", "provider": prov, "model": model, "effort": effort, "status": "working",
                               "since": t, "born": t, "last": t, "n": {k: r.randrange(1, 6) ** 5 for k in ("command", "think", "edit", "read", "say", "tool", "search", "sleep")},
                               "fails": r.randrange(9), "blocks": r.randrange(3), "ctx": self.filled(size, .06 + .85 * r.random()), "link": None,
                               "cache": [round(0.6 + 0.35 * r.random(), 2), t + 240000] if prov in ("claude", "codex") else None,
                               "plan": [1, 1, 4] if not parent and r.random() < 0.5 else None, "pr": None,
                               "branch": parent.get("branch") if parent else r.choice(["fix/login-redirect", "feat/upload-stream", "refactor/tile-cache"]),
                               "lines": r.randrange(0, 950),
                               "mode": parent["mode"] if parent else r.choices(["full", "edits", "auto", "ask"], [5, 2, 2, 1])[0], "ask": None}
        if not quiet:
            self.emit(t, uid, "arrive", "arrive", l=u["title"], unit=dict(u))
        return u

    def filled(self, size, share):
        return size and [round(size[0] * share), *size]

    def pick(self, calls=False):
        r = self.rng
        if r.random() < .025:
            by, why, label, command = r.choice(REFUSED)
            return {"ty": "command_execution", "x": "console", "kind": "command", "w": program(command), "l": label, "in": command, "no": (by, why)}
        pool = [e for e in TOOLS if e[1] in CALLS] if calls else TOOLS
        _, ty, name, label, given = r.choices(pool, [e[0] for e in pool])[0]
        if ty == "command_execution":
            label, given = r.choice(SHELLS)
        x, kind, w = instrument(ty, name)
        if x == "console":
            w = program(given)
        return {"ty": ty, "x": x, "kind": "recruit" if name == "Agent" else kind, "w": w, "l": label, "in": given}

    def past(self, t):
        job = self.pick()
        u = self.rng.choice(list(self.units.values()))
        result = "block" if "no" in job else "fail" if job["x"] != "quill" and self.rng.random() < .05 else "ok"
        self.count(t, job["kind"], result, u["project"], job["x"], job["w"])

    def busy(self, uid):
        return next((k for k, j in self.open.items() if j["u"] == uid), None)

    def begin(self, uid, t, job):
        self.jobs += 1
        key = f"j{self.jobs}"
        self.start(key, uid, job["kind"], t, job["l"], job["x"], job["w"])
        self.open[key].update(until=t + int(self.rng.lognormvariate(8, .8)), no=job.get("no"))
        if job["ty"] in CALLS or job["kind"] == "ask":
            state = "held" if job["kind"] == "ask" else "open"
            call = self.open[key]["call"] = {"t": t, "d": 0, "x": job["x"], "w": job["w"], "l": job["l"], "s": state, "in": job["in"], "seed": self.jobs}
            self.calls.setdefault(uid, deque(maxlen=12)).append(call)

    def finish(self, key, t, result=None, quiet=False):
        job, unit = self.open[key], self.units.get(self.open[key]["u"])
        if job["k"] == "sleep" and unit and unit["ctx"]:
            unit["ctx"] = self.filled(unit["ctx"][1:], .13)
        x = self.rng.random()
        if result is None:
            result = "block" if job["no"] else "fail" if x < .05 and job["x"] not in ("quill", "key", "clock") else "ok"
        by, why = job["no"] if result == "block" else ("", "")
        if call := job.get("call"):
            call.update(s=result, d=max(0, t - call["t"]), **({"by": by, "r": why} if by else {}))
        if quiet:
            del self.open[key]
        else:
            self.end(key, t, result, by, why)

    def wait(self, uid, t, permission=None):
        r = self.rng
        if permission if permission is not None else r.random() < 2 / 3:
            x, kind, what, why = r.choice(PERMITS)
            by = "t3" if self.units[uid]["mode"] in ("ask", "edits", "auto") else r.choice(["rule", "check"])
            ask = {"by": by, "kind": kind, "l": program(what) if x == "console" else what.rsplit("/", 1)[-1], "cmd": what, "r": why, "t": t, "options": ALLOW}
            job = {"ty": "approval_request", "x": x, "kind": "ask", "w": program(what) if x == "console" else "Edit", "l": ask["l"], "in": what}
        else:
            head, question, options = r.choice(QUESTIONS)
            ask = {"by": "agent", "kind": "question", "l": head, "cmd": question, "r": "", "t": t, "options": options}
            job = {"ty": "user_input_request", "x": "levers", "kind": "ask", "w": "question", "l": head, "in": question}
        key = self.busy(uid)
        if key:
            self.finish(key, t, "stop")
        self.begin(uid, t, job)
        self.open[self.busy(uid)]["until"] = t + r.randrange(20000, 60000)
        self.status(uid, "waiting", t, f"approval: {ask['kind']}" if permission or ask["kind"] != "question" else ask["l"], ask)

    def together(self, uid, t):
        r = self.parallel
        n = r.choices([0, 1, 2, 3], [81, 15, 2, 2])[0]
        for label, cmd in r.sample(SHELLS, n):
            self.begin(uid, t, {"ty": "command_execution", "x": "console", "kind": "command", "w": program(cmd), "l": label, "in": cmd})
        if r.random() < .035:
            label, word = r.choice([("Start the preview server", "npm start"), ("Watch the build", "make watch")])
            j = next(self.numbers)
            self.background_jobs[uid, j] = {"j": j, "l": label, "w": word, "t": t, "until": t + r.randint(60000, 240000)}

    def step(self, t):
        r, busy = self.rng, {}
        for key, job in self.open.items():
            busy.setdefault(job["u"], []).append(key)
        for key, job in list(self.background_jobs.items()):
            if job["until"] <= t or key[0] not in self.units:
                del self.background_jobs[key]
        for uid, u in list(self.units.items()):
            if uid == self.asleep:
                continue
            if u["status"] == "waiting":
                key = busy[uid][0]
                if t >= self.open[key]["until"]:
                    question = u["ask"]["kind"] == "question"
                    outcome = "answered" if question else "allowed" if r.random() < .8 else "refused"
                    if outcome == "refused":
                        self.open[key]["no"] = ("user", "User declined tool execution.")
                    self.finish(key, t, "block" if outcome == "refused" else "ok")
                    self.status(uid, "working", t, outcome)
            elif u["status"] != "working":
                if not u["parent"] and r.random() < .0015:
                    self.start(f"o{t}{uid}", uid, "order", t, "Please continue", "quill"); self.end(f"o{t}{uid}", t, "ok")
                    self.status(uid, "working", t)
                elif u["parent"] and t - u["since"] > 90000:
                    del self.units[uid]; self.calls.pop(uid, None); self.emit(t, uid, "leave", "leave", l=u["title"])
            elif uid in busy:
                for key in busy[uid]:
                    if t >= self.open[key]["until"]:
                        self.finish(key, t)
            elif (x := r.random()) < .012:
                self.status(uid, "failed" if r.random() < .15 else "done", t)
            elif x < .018 and u["mode"] != "full":
                self.wait(uid, t)
            elif x < .02 and not u["parent"]:
                self.begin(uid, t, {"ty": "wait", "x": "clock", "kind": "wait", "w": "", "l": r.choice(["Build the image", "Run the test suite and 1 more"])})
                self.open[self.busy(uid)]["until"] = t + r.randrange(20000, 60000)
            elif x < .028 and not u["parent"] and len(self.units) < 45:
                self.start(f"r{t}{uid}", uid, "recruit", t, "Check the result", "horn", "Agent"); self.end(f"r{t}{uid}", t, "ok"); self.spawn(t, u)
            elif x < .031 and not u["parent"]:
                # Demo provider handoff or plan progress / PR merge so live visual rituals appear in --demo
                if u.get("plan") and u["plan"][0] < u["plan"][2]:
                    u["plan"][0] += 1
                    u["plan"][1] = 1 if u["plan"][0] < u["plan"][2] else 0
                elif u.get("pr") and u["pr"]["state"] == "open" and u["pr"].get("checks") == "pass" and r.random() < 0.25:
                    u["pr"]["state"] = "merged"
                    self.emit(t, uid, "merge", "merge", "ok", f"PR #{u['pr']['n']}")
                else:
                    old_p = u["provider"]
                    prov, model, effort = r.choice([m for m in self.MODELS if m[0] != old_p])
                    size = self.CONTEXT.get(prov)
                    share = (u["ctx"][0] / u["ctx"][1]) if u.get("ctx") and u["ctx"][1] else 0.35
                    u.update(provider=prov, model=model, effort=effort, ctx=self.filled(size, min(0.85, max(0.1, share))),
                             cache=[round(0.65 + 0.3 * r.random(), 2), t + 240000] if prov in ("claude", "codex") else None)
                    self.emit(t, uid, "handoff", "handoff", prov, old_p, src=uid)
            elif x < .7:
                job = self.pick()
                if u["ctx"]:
                    used, limit, room = u["ctx"]
                    u["ctx"] = [min(limit, used + 300 + self.jobs * 37 % 1900), limit, room]
                    if used > .96 * limit:
                        job = {"ty": "compaction", "x": "quill", "kind": "sleep", "w": "", "l": "Context compacted", "in": ""}
                if u.get("cache") is not None:
                    u["cache"] = [u["cache"][0], t + 240000]
                if job["kind"] == "edit":
                    u["lines"] = (u.get("lines") or 0) + r.randrange(15, 90)
                self.begin(uid, t, job)
                if self.parallel and job["kind"] == "command" and "no" not in job:
                    self.together(uid, t)

    def run(self):
        while True:
            with self.lock:
                self.step(now())
            time.sleep(.5)

    def output(self, call):
        """Invented output of one finished call."""
        r, x, given = random.Random(call["seed"]), call["x"], call["in"]
        if call["s"] in ("held", "open", "block"):
            return "", None
        if x == "console":
            if call["s"] == "fail":
                return FAILURE, 2
            for word, text in OUTPUTS.items():
                if word in given:
                    return text, 0
            if "build" in given:
                return "".join(f"   Compiling module {i:3d}/140  src/part_{i}.rs\n" for i in range(1, 141)) + "    Finished release in 41.2s\n", 0
            return r.choice(['{"status":"ok","queue":0,"version":"2.4.0","note":"' + "all systems nominal; " * 12 + '"}\n', "src/store.ts:88:    const wait = res.retryAfter ?? 5;\nsrc/upload.ts:31:  // honour retry_after\n",
                             "Jul 21 10:14:02 harbor-api[812]: request POST /upload 201 184ms\nJul 21 10:14:07 harbor-api[812]: retrying after 429 — backing off 5s\nJul 21 10:14:12 harbor-api[812]: request POST /upload 201 171ms\n"]), 0
        if call["s"] == "fail":
            return f"Error: {call['w']} failed: not found", None
        if x == "hammer":
            path = given.rsplit(": ", 1)[-1]
            return f"--- a/{path}\n+++ b/{path}\n@@ -12,6 +12,8 @@\n def handle(request):\n-    return redirect('/')\n+    target = request.args.get('next', '/')\n+    return redirect(safe_path(target))\n \n", None
        if x == "book":
            return "".join(f"{i:4d}  {line}\n" for i, line in enumerate(["import { safePath } from './path';", "", "export function redirect(req) {", "  const next = req.query.next ?? '/';", "  return to(safePath(next));", "}"], 1)), None
        if x in ("lens", "orb"):
            return "src/store.ts\nsrc/upload.ts\nsrc/router.ts\n3 matches", None
        return f"{call['w']}: done, {r.randrange(1, 9)} results", None

    def console(self, ids, n=6):
        with self.lock:
            ids, n = self.asked_ids(ids, n)
            out = {}
            for uid in ids:
                out[uid] = rows = []
                for c in list(self.calls.get(uid, ()))[-n:]:
                    text, code = self.output(c)
                    given, cut_in = shown(c["in"], 800)
                    text, cut_out = shown(text, 4000, c["x"] == "console")
                    rows.append({**{k: v for k, v in c.items() if k != "seed"}, "d": c["d"] or max(0, now() - c["t"]) * (c["s"] in ("held", "open")),
                                 "in": given, "out": text, "cut": cut_in or cut_out, "code": code})
            return out

    def unit(self, uid):
        with self.lock:
            done = [e for e in self.log if e["u"] == uid and e["p"] == "end"][-24:]
            recent = [{"t": e["t"] - e["d"], "k": e["k"], "l": e["l"], "s": e["s"], "d": e["d"], **{k: e[k] for k in ("x", "w", "by", "r") if k in e}} for e in reversed(done)]
            for job in self.open.values():
                if job["u"] == uid and (call := job.get("call")):
                    recent.insert(0, {**self.shown(job), "s": call["s"], "d": max(0, now() - job["t"])})
        return {"asked": self.units.get(uid, {}).get("title", ""), "said": "The tests pass; next I will check the upload path.",
                "recent": recent[:24]}

    def days(self):
        today = datetime.now().date()
        return [{"day": str(today - timedelta(days=i)), "runs": 40 + i * 37 % 300} for i in range(1, 8)]

    def history(self, day):
        a, b = midnights(day)
        sim = DemoFeed(seed=int(day.replace("-", "")), t=a)
        sim.parallel = None   # past days tell one job at a time
        sim.log = deque()
        first = {u["id"]: {**u, "status": "working" if u["status"] == "waiting" else u["status"], "ask": None} for u in sim.units.values()}
        for t in range(a, b, 4000):
            sim.step(t)
        first.update({e["u"]: e["unit"] for e in sim.log if e["p"] == "arrive"})
        order = {uid: n for n, uid in enumerate(first)}
        events = [[a, order[u], "status", "working"] for u in first if first[u]["status"] == "working" and first[u]["born"] <= a]
        for e in sim.log:
            if e["p"] == "end" and e["k"] != "wait":
                events.append([e["t"], order[e["u"]], e["k"], e["s"], e["x"]] + ([e["by"], e["r"]] if e["s"] == "block" else []))
            elif e["p"] == "status":
                events.append([e["t"], order[e["u"]], "status", e["s"]] + ([e["ask"]["by"]] if "ask" in e else []))
        return {"day": day, "from": a, "to": b, "units": list(first.values()), "events": sorted(events, key=lambda x: x[0])}


class DemoMachine:
    """An invented computer with cards of every maker for the PC. Its numbers rise and fall with the time, so at the same time they are the same."""
    #        maker     name                 MiB    load (from, to, seconds from peak to peak)   what else is true of it
    CARDS = [("nvidia", "GeForce RTX 4090", 24564, (52, 98, 23), {}), ("nvidia", "GeForce RTX 4090", 24564, (4, 71, 31), {}), ("amd", "Radeon RX 7900 XTX", 24560, (18, 88, 41), {}),
             ("intel", "Arc B580", 12216, (0, 46, 29), {"part": True}), ("nvidia", "T400 4GB", 4096, None, {"asleep": True}), ("amd", "Radeon 780M", 47640, (2, 24, 19), {"shared": True})]

    def shown(self, t=None):
        t, GiB = time.time() if t is None else t, 1024 ** 3

        def wave(low, high, every, late=0):
            return low + (high - low) * (1 - math.cos(2 * math.pi * (t / every - late))) / 2
        cards = []
        for n, (maker, name, size, load, more) in enumerate(self.CARDS):
            card = gpu(f"0000:{n + 1:02x}:00.0", maker, name, **more)
            if load:
                busy = wave(*load, n / 7)
                card.update(load=round(busy), used=round((0.12 + 0.8 * wave(0.2, 1, 67, n / 5)) * size * 1024 ** 2), total=size * 1024 ** 2, temp=round(36 + 0.44 * busy))
                if maker != "intel" and not card["shared"]:
                    card["watts"] = round(24 + 3.6 * busy, 1)
            cards.append(card)
        return {"t": round(t * 1000), "cpu": {"name": "Ryzen 9 9950X", "threads": 32, "load": round(wave(9, 74, 37)), "temp": round(wave(48, 79, 37))},
                "ram": {"used": round(wave(31, 58, 90) * GiB), "total": 96 * GiB}, "swap": {"used": round(wave(1, 3, 120) * GiB), "total": 32 * GiB}, "gpus": cards}
