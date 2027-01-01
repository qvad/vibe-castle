"""What every feed shares: the agents, their open jobs, the numbered events and the sums of the last day."""
import heapq, itertools, re, shlex, threading, time
from collections import Counter, deque
from copy import deepcopy
from datetime import datetime, timedelta, timezone

CALLS = ("command_execution", "file_change", "file_search", "web_search", "dynamic_tool", "subagent")
ALLOW = ["Approve", "Always allow this session", "Decline", "Cancel"]   # T3's own words
SECRET = re.compile(r"(?=[\w+/=-]*\d)[\w+/=-]{24,}")
SHELL = re.compile(r"""^\s*(\S*/)?(ba|z|fi)?sh\s+-l?i?c\s+['"]?""")
PREFIX = re.compile(r"""^\s*(#[^\n]*\n|\d?[<>]{1,2}\s*[^\s;]+\s*;?|;|(cd|export|source|set|pushd|shopt)\s[^;&|\n]*(&&|;|\|\||\n)|\w+=("[^"]*"|'[^']*'|\$\([^)]*\)|[^\s;]*)(\s+|;)|(sudo|time|nohup|env|exec|command)\s+|timeout\s+(-[ks]\s+\S+\s+|-\S+\s+)*\S+\s+)\s*""")
FILE = re.compile(r"[\w./~@+-]*?([\w@+-][\w.@+-]*\.(py|sh|m?js|tsx?|jsonl?|md|html|css|swift|rs|go|c|h|cpp|sql|toml|ya?ml|txt|csv|log|service))")
SHELL_WORDS = {"for", "while", "until", "do", "then", "else", "if", "case", "cd", "set", "export", "{", "(", "[", "[[", "fn", "function"}


def now():
    return int(time.time() * 1000)


def ms(iso):
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000) if iso else None


def iso(t):
    return datetime.fromtimestamp(t / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{t % 1000:03d}Z"


def midnights(day):
    """When a day began and when it ended, in local time: it can have 23 or 25 hours."""
    start = datetime.strptime(day, "%Y-%m-%d")
    return [int(t.timestamp() * 1000) for t in (start, start + timedelta(days=1))]


def cut(text, n):
    """At most n characters; the sign at the end tells the reader that there was more."""
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def clean(text, n=90):
    return cut(SECRET.sub("…", " ".join(str(text or "").split())), n)


def bare(cmd):
    """The command itself, without the shell that Codex puts around each one."""
    if not (wrap := SHELL.match(cmd)):
        return cmd
    try:
        words = shlex.split(cmd)
    except ValueError:   # the text was cut off inside its quotes
        return cmd[wrap.end():]
    return words[2] if len(words) == 3 else cmd


def program(cmd):
    """Name only the program of a raw command, with its subcommand or file name: other arguments may hold secrets."""
    s = SHELL.sub("", str(cmd or ""))
    while (m := PREFIX.match(s)):
        s = s[m.end():]
    words = re.split(r"[;|&\n]", s, maxsplit=1)[0].split()[:14]
    if not words:
        return "a command"
    if words[0] in SHELL_WORDS:
        return "waiting loop" if re.search(r"\bsleep\b", s) else "shell script"
    if re.search(r"\w[(=]", words[0]):
        return "script"
    name = re.sub(r"[^\w.+-].*$", "", words[0].strip("'\"(){}").rsplit("/", 1)[-1]) or "script"
    rest = [w.strip("'\"") for w in words[1:]]
    file = next((m[1] for w in rest if (m := FILE.fullmatch(w))), "")
    return f"{name} {rest[0] if rest and re.fullmatch(r'[a-z][a-z-]{1,14}', rest[0]) else file}".strip()


class Feed:
    """Units (agents), their open jobs, and a numbered log of events."""

    def __init__(self, demo):
        self.demo, self.lock = demo, threading.RLock()
        self.log, self.seq = deque(maxlen=6000), 0
        self.units, self.open, self.projects = {}, {}, {}
        self.numbers = itertools.count(1)
        self.background_jobs = {}   # (unit, task): command left running
        self.limits, self.caravans, self.tokens = [], [], []
        self.day, self.turn = [], itertools.count()   # the finished jobs of the last 24 h, a heap with the oldest in front; the turn only orders jobs of the same time
        self.kinds, self.today, self.tools = Counter(), Counter(), {}
        self.recent = []   # refused calls, newest first

    def emit(self, t, u, k, p, s="", l="", **more):
        self.seq += 1
        if p in ("arrive", "status"):
            more = deepcopy(more)
        self.log.append({"i": self.seq, "t": t, "u": u, "k": k, "p": p, "s": s, "l": l, **more})

    def relabel(self, key, label, w=""):
        """The description of a job, and the command it runs, can arrive after its start."""
        job = self.open[key]
        new = {"l": label or job["l"], "w": w or job["w"]}
        if new != {"l": job["l"], "w": job["w"]}:
            job.update(new)
            self.emit(now(), job["u"], job["k"], "label", j=job["j"], **new)

    def start(self, key, uid, kind, t, label, x="levers", w=""):
        listed = kind == "command" and next((c for (i, _), c in self.background_jobs.items() if i == uid and c.get("item") == key), None)
        j = listed["j"] if listed else next(self.numbers)
        self.open[key] = {"j": j, "u": uid, "k": kind, "t": t, "l": label, "x": x, "w": w}
        self.units[uid]["last"] = max(self.units[uid]["last"], t)
        self.emit(t, uid, kind, "start", j=j, l=label, x=x, w=w)

    def end(self, key, t, result, by="", r=""):
        """A job has ended. The event says which other job its unit still has open. All are told, but three are in no sum: a wait, which is no work,
        a card that asks, because T3 also writes down the call that shows it, and a call that is gone: T3 has deleted it or left it open, so a server that starts later does not know it."""
        job = self.open.pop(key, None)
        if not job:
            return
        left = self.newest().get(job["u"])
        more = {"job": self.shown(left)} if left else {}
        more["j"] = job["j"]
        if job["k"] in ("wait", "ask") or result == "gone":
            if result == "block":
                more.update(by=by, r=r)
            return self.emit(t, job["u"], job["k"], "end", result, job["l"], d=max(0, t - job["t"]), x=job["x"], w=job["w"], **more)
        unit = self.units.get(job["u"])
        if unit:
            unit["n"][job["k"]] = unit["n"].get(job["k"], 0) + 1
            unit["fails"] += result == "fail"
            unit["blocks"] += result == "block"
            unit["last"] = max(unit["last"], t)
        project = self.projects.get(unit and unit["project"])
        if project:
            project["work"] += 1
        self.count(t, job["k"], result, unit and unit["project"], job["x"], job["w"])
        why = {"by": by, "r": r} if result == "block" else {}
        if why:
            self.add_block({"t": t, "u": job["u"], "title": unit["title"] if unit else "", "project": unit and unit["project"],
                            "x": job["x"], "w": job["w"], "l": job["l"], **why})
        self.emit(t, job["u"], job["k"], "end", result, job["l"], d=max(0, t - job["t"]), x=job["x"], w=job["w"], **why, **more)

    def count(self, t, kind, result, project, x, w):
        """One finished job in the 24 h sums."""
        w = w.split(" ", 1)[0] if x == "console" else w
        heapq.heappush(self.day, (t, next(self.turn), kind, result, project, x, w))   # a message that T3 imports keeps its old time
        self.tally(t, kind, result, project, x, w, 1)

    def tally(self, t, kind, result, project, x, w, step):
        self.kinds[kind] += step
        self.kinds["fails"] += step * (result == "fail")
        self.kinds["blocks"] += step * (result == "block")
        self.today[project] += step
        if not w:
            return
        tool = self.tools.setdefault((x, w), {"x": x, "w": w, "n": 0, "fails": 0, "blocks": 0, "last": t})
        tool["n"] += step
        tool["fails"] += step * (result == "fail")
        tool["blocks"] += step * (result == "block")
        tool["last"] = max(tool["last"], t)
        if not tool["n"]:
            del self.tools[x, w]

    def add_block(self, block):
        if not any(all(b[k] == block[k] for k in ("t", "u", "w", "l")) for b in self.recent):
            self.recent.append(block)
            self.recent.sort(key=lambda b: -b["t"])
            del self.recent[40:]

    def shown(self, job):
        """What a page gets to know about an open job."""
        return {k: job[k] for k in ("j", "k", "l", "t", "x", "w")}

    def newest(self):
        """The newest open job of each unit, without a call that you refused."""
        out = {}
        for job in self.open.values():
            if job["k"] != "order" and not job.get("refused") and job["t"] >= out.get(job["u"], job)["t"]:
                out[job["u"]] = job
        return out

    def held(self):
        """The numbers of the calls that wait for an answer. The demo ends a call before it asks."""
        return set()

    def commands(self):
        """Every running command, oldest first. The same call may also be listed as a background task."""
        out, held = {}, self.held()
        listed = {c["j"] for c in self.background_jobs.values()}
        for job in self.open.values():
            uid = job["u"]
            if job["k"] == "command" and uid in self.units and job["j"] not in held and not job.get("refused"):
                command = {k: job[k] for k in ("j", "l", "w", "t")}
                if job["j"] in listed:
                    command["bg"] = 1
                out.setdefault(uid, []).append(command)
        for (uid, _), job in self.background_jobs.items():
            if uid in self.units and self.open.get(job.get("item"), {}).get("k") != "command":
                out.setdefault(uid, []).append({**{k: job[k] for k in ("j", "l", "w", "t")}, "bg": 1})
        for calls in out.values():
            calls.sort(key=lambda c: (c["t"], c["j"]))
        return out

    def status(self, uid, status, t, label="", ask=None):
        unit = self.units[uid]
        ask = ask if status == "waiting" else None
        if status != unit["status"] or (ask and ask != unit["ask"]):
            if status != unit["status"]:
                unit.update(status=status, since=t)
            unit["ask"] = ask
            self.tell(uid, t, label)

    def tell(self, uid, t, label=""):
        """The status of a unit as it is now, with the question that it waits for or the job that it goes on with."""
        unit, more = self.units[uid], {}
        if unit["status"] == "working":
            job = self.newest().get(uid)
            more["job"] = job and self.shown(job)
        elif unit["ask"]:
            more["ask"] = unit["ask"]
        self.emit(t, uid, "status", "status", unit["status"], label, **more)

    def state(self):
        with self.lock:
            t = now()
            while self.day and self.day[0][0] < t - 86400000:
                then, _, *job = heapq.heappop(self.day)
                self.tally(then, *job, -1)
            jobs = self.newest()
            units = [{**u, "job": self.shown(jobs[i]) if i in jobs else None} for i, u in self.units.items()]
            commands = self.commands()
            for u in units:
                if u["id"] in commands:
                    u["cmds"] = commands[u["id"]]
            busy = Counter(u["project"] for u in units if u["status"] == "working")
            proj_lines, proj_pr, proj_ctx, proj_lead = {}, {}, {}, {}
            for u in units:
                pid = u["project"]
                pr = u.get("pr")
                u_lines = (pr["add"] + pr["del"]) if pr else (u.get("lines") or u.get("n", {}).get("edit", 0) * 18)
                active = u["status"] in ("working", "waiting")
                if active or pid not in proj_lines:
                    proj_lines[pid] = max(proj_lines.get(pid, 0), u_lines)
                if active and u.get("ctx") and u["ctx"][0]:
                    proj_ctx[pid] = proj_ctx.get(pid, 0) + u["ctx"][0]
                if active:
                    lrank = (bool(u.get("parent")), u.get("born") or 0, u["id"])
                    if pid not in proj_lead or lrank < proj_lead[pid][0]:
                        seed = f"{u.get('title') or pid}::{u['branch']}" if u.get("branch") else (u.get("title") or pid)
                        proj_lead[pid] = (lrank, seed)
                if pr:
                    cur = proj_pr.get(pid)
                    rank = (pr.get("state") == "open", active, u.get("last") or 0)
                    if not cur or rank > cur[0]:
                        proj_pr[pid] = (rank, pr)
            recent = [b for b in self.recent if b["t"] > t - 14 * 86400000]
            used = {u["project"] for u in units} | {b["project"] for b in recent}
            projects = sorted(({"id": i, "name": p["name"], "work": p["work"], "today": self.today[i], "active": busy[i],
                                **({"lines": proj_lines[i]} if proj_lines.get(i) else {}),
                                **({"ctx": proj_ctx[i]} if proj_ctx.get(i) else {}),
                                **({"seed": proj_lead[i][1]} if i in proj_lead else {}),
                                **({"pr": proj_pr[i][1]} if i in proj_pr else {})}
                               for i, p in self.projects.items()), key=lambda p: (not p["today"], -p["work"]))
            return {"now": t, "cursor": self.seq, "demo": self.demo,
                    "projects": [p for n, p in enumerate(projects) if n < 14 or p["id"] in used],
                    "units": units, "limits": self.limits, "caravans": self.caravans, "tokens": self.tokens,
                    "totals": {**{k: n for k, n in self.kinds.items() if n}, "fails": self.kinds["fails"], "blocks": self.kinds["blocks"]},
                    "tools": sorted(self.tools.values(), key=lambda x: (-x["n"], x["w"]))[:60],
                    "refused": recent}

    def asked_ids(self, ids, n):
        """The known units among the first 12 ids, and how many calls of each."""
        return [i for i in ids[:12] if i in self.units], max(1, min(12, n))

    def unit_meta(self):
        out = {}
        for i, u in self.units.items():
            if u["status"] not in ("working", "waiting"):
                continue
            m = {k: u[k] for k in ("pr", "cache", "plan", "branch", "lines") if u.get(k) is not None}
            if m:
                out[i] = m
        return out

    def events(self, after):
        with self.lock:
            first = self.log[0]["i"] if self.log else self.seq + 1
            if after > self.seq or after < first - 1:
                return {"cursor": self.seq, "reset": True, "events": [], "cmds": self.commands()}
            meta = self.unit_meta()
            return {"cursor": self.seq, "reset": False, "events": [e for e in self.log if e["i"] > after],
                    "cmds": self.commands(), "ctx": {i: u["ctx"] for i, u in self.units.items() if u["ctx"] and u["status"] in ("working", "waiting")},
                    **({"meta": meta} if meta else {})}
