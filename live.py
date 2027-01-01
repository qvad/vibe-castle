"""The feed of the real agents, from the database of T3 Code (github.com/pingdotgg/t3code). It opens the database read-only and never writes to it."""
import json, os, re, sqlite3, sys, threading, time, traceback
from collections import Counter, OrderedDict, deque
from contextlib import closing
from pathlib import Path
from urllib.parse import quote

from feed import ALLOW, CALLS, Feed, bare, clean, cut, iso, midnights, ms, now, program
from instruments import instrument, mask, reason, refusal, shown, tool_word

T3_HOME = Path(os.environ.get("T3_USERDATA") or (os.environ.get("T3CODE_HOME") or "~/.t3") + "/userdata").expanduser()   # T3 itself knows T3CODE_HOME
IDLE_HOURS, MAX_IDLE = 12, 60
LATE = 12 * 3600000   # T3 writes a call down when it begins and changes the same row when it ends. Longer calls than this can be missing in the sums of the start and in a past day
LOCAL = ["ollama", "lm-?studio", r"llama\.?cpp", "local"]   # an AI on your own computer; local.py can add names
GIVEN = ("command", "CommandLine", "cmd", "file_path", "notebook_path", "path")   # what a tool works on: its command, or else its file
PREPARE = "Preparing workspace"   # T3 records its own first step as if the agent had run a command

KIND = {"command_execution": "command", "file_change": "edit", "file_search": "read", "web_search": "search",
        "dynamic_tool": "tool", "reasoning": "think", "todo_list": "think", "assistant_message": "say",
        "user_message": "order", "subagent": "recruit", "compaction": "sleep", "checkpoint": "store",
        "error": "error"}
CARDS = {"secret_request", "link_request"}         # a card asks as long as its item is open and T3 still shows it
REQUESTS = {"approval_request", "user_input_request"}   # these ask as long as their request row says: T3 can leave the item open for ever
REST = 10 * 60000   # when nothing happens for so long after a subagent's answer, or before its next order, it has rested
OPEN = ("pending", "running", "waiting")
BROKEN = ("failed", "cancelled", "interrupted")
ACTIVE = ("preparing", "starting", "running", "waiting")
RUN = {"running": "working", "starting": "working", "preparing": "working", "waiting": "working",   # waiting: for T3's own checkpoint, not for the user
       "pending": "working", "queued": "queued", "completed": "done", "failed": "failed"}
RESULT = {"completed": "ok", "failed": "fail"}
CODEX_ASKS = re.compile(r"(.*?)(?:(?:^|\n)cwd /[^\n]*)?(?:(?:^|\n)(network [^\n]*))?", re.S)   # its prompt: the command, its folder and the network access it wants, each on lines of their own
MODES = {"full-access": "full", "auto-accept-edits": "edits", "auto": "auto", "approval-required": "ask"}
PR_CHECKS = {"passing": "pass", "success": "pass", "failing": "fail", "failure": "fail", "error": "fail",
             "pending": "pending", "in_progress": "pending", "running": "pending"}
PR_REVIEW = {"approved": "approved", "changes-requested": "changes", "changes_requested": "changes",
             "review-required": "pending", "review_required": "pending"}
PR_MERGE = {"mergeable": "clean", "conflicting": "conflict"}


def parse_branch(branch, worktree):
    """Short branch or worktree folder label without leaking filesystem paths."""
    raw = str(branch or "").strip()
    if not raw and worktree:
        raw = str(worktree).rstrip("/\\").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    return told(raw, 40) if raw else None


def parse_pr(raw):
    """Sanitized numeric/enum summary of the thread's most relevant pull request (no titles or URLs)."""
    if not raw:
        return None
    try:
        items = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        return None
    if not isinstance(items, list):
        return None
    best = None
    for pr in items:
        if not isinstance(pr, dict):
            continue
        snap = pr.get("snapshot") if isinstance(pr.get("snapshot"), dict) else {}
        state = str(snap.get("state") or "open").lower()
        num = pr.get("number")
        if num is None and not snap:
            continue
        rank = (state == "open", str(snap.get("updatedAt") or pr.get("linkedAt") or ""))
        if not best or rank > best[0]:
            def num_of(v):
                try:
                    return max(0, int(v or 0))
                except (ValueError, TypeError):
                    return 0
            checks = PR_CHECKS.get(str(snap.get("checksState") or "").lower())
            review = PR_REVIEW.get(str(snap.get("reviewDecision") or "").lower())
            merge = PR_MERGE.get(str(snap.get("mergeability") or "").lower())
            best = (rank, {"n": num_of(num), "state": state, "draft": bool(snap.get("isDraft")),
                           "add": num_of(snap.get("additions")), "del": num_of(snap.get("deletions")),
                           "files": num_of(snap.get("changedFiles")), "checks": checks, "review": review, "merge": merge})
    return best[1] if best else None


def parse_stamp(val):
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str) and val:
        try:
            return ms(val)
        except (ValueError, TypeError, OverflowError, OSError):
            return None
    return None


def told(text, n=90):
    """Somebody's words in one line, without secrets. Every text of the database goes through here, through mask() or through shown()."""
    return clean(mask(text), n)


def ran(cmd):
    """The program of a command, as a word to show. The name of its file can hold a key."""
    return cut(mask(program(cmd)), 40)


def run_events(runs, a, b):
    """When a unit started and ended work between a and b, from its runs (start, end or None, end status). An end counts only when no other run is open."""
    out = []
    for i, (s, e, status) in enumerate(runs):
        out.append((max(s, a), "working"))
        if e and e < b and not any(s2 <= e and (e2 is None or e2 > e) for j, (s2, e2, _) in enumerate(runs) if j != i):
            out.append((e, status))
    return sorted(out, key=lambda x: x[0])   # by time alone: of two steps at the same moment, the end of a run stays the last


def timeline(steps, waits, a, b, before="done"):
    """A unit's status between a and b: the steps of its runs, and over them the times it waited for the user (start, end or None, who asks).
    A wait can outlive its run: its end shows what has become of the run, or the status from before a."""
    out = [[t, status] for t, status in steps if not any(s <= t and (e is None or t < e) for s, e, _ in waits)]
    for s, e, by in waits:
        if s < b and (e is None or e > a):
            out.append([max(s, a), "waiting", by])
            if e is not None and e < b and all(t != e for t, _ in steps):
                out.append([e, next((status for t, status in reversed(steps) if t < e), before)])
    return out


def outcome(status, nonexec, head):
    """(result, by, why) of an ended item. A call that was refused never ran: it is no failure."""
    found = refusal(nonexec, head) if status == "failed" or nonexec in ("declined", "refused") else None   # T3 can also mark a declined call as cancelled or interrupted
    if found == "stop":
        return "stop", "", ""
    return ("block", *found) if found else (RESULT.get(status, "stop"), "", "")


def asker(override):
    """Who holds a call back. T3 marks a request that comes up although the thread's mode asks nothing: then the agent program asks, for one of its rules or by a check of its own."""
    return {"ask_rule": "rule", "provider_check": "check"}.get(override, "t3")


def inner(what):
    """The command or path of a prompt that is JSON."""
    try:
        body = json.loads(what)
    except ValueError:
        return what
    if isinstance(body, dict):
        call = body["request"] if isinstance(body.get("request"), dict) else body
        return str(call.get("command") or call.get("file_path") or call.get("path") or what)
    return what


def subject(d):
    """The command or path that an approval is about, in full, and the reason that the agent program gives."""
    what, why = str(d.get("prompt") or ""), str(d.get("reason") or "")
    if why == "This command requires approval":   # Claude Code's words when it has no reason
        why = ""
    if d.get("requestKind") == "command" and (d.get("nativeItemRef") or {}).get("driver") == "codex":
        command, network = CODEX_ASKS.fullmatch(what).groups()
        what, why = command or network or what, " · ".join(filter(None, (why, command and network)))
    return inner(what), why


def ask_of(ty, d, t):
    """What a unit waits for, from the payload of the turn item that asks."""
    by, kind, what, why, short, options = "agent", "other", "", str(d.get("reason") or ""), "", []
    if ty == "approval_request":
        kind = {"command": "command", "file-change": "edit", "file_change": "edit", "file-read": "read", "file_read": "read"}.get(d.get("requestKind"), "other")
        (what, why), options = subject(d), [o["label"] for o in reversed(d.get("options") or [])] or ALLOW
        what, by = bare(what), asker(d.get("fullAccessOverride"))
        short = d.get("summary") or (what.strip().rsplit("/", 1)[-1] if kind != "command" else what if len(what) <= 40 and "\n" not in what else ran(what))
    elif ty == "user_input_request":
        kind, asked = "question", [q for q in d.get("questions") or [] if isinstance(q, dict)]
        what = "\n".join(str(q.get("question") or "") for q in asked)
        short = asked and (asked[0].get("header") or " ".join(str(asked[0].get("question") or "").split()[:8]))
        options = [o.get("label", "") if isinstance(o, dict) else o for o in (asked[0].get("options") or [] if asked else [])]
    else:
        kind = "secret" if ty == "secret_request" else "other"
        short = d.get("title") or d.get("label")
        what = str(d.get("label") or d.get("title") or d.get("url") or "")
    return {"by": by, "kind": kind, "l": told(short or ty.replace("_", " ")), "cmd": cut(mask(what), 600), "r": reason(why),
            "t": t, "options": [told(o) for o in options]}


def answer(kind, status, decision):
    """How a wait ended, from the request's status and decision."""
    if status != "resolved":
        return ""
    if decision in ("decline", "cancel"):
        return "refused"
    return "answered" if kind == "user_input" else "allowed" if decision in ("accept", "acceptForSession", "acceptAlways") else ""


def as_text(value):
    """The text of a tool's input or output, whatever its shape."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(as_text(v.get("text") or v.get("preview") or v.get("url") or v) if isinstance(v, dict) else as_text(v) for v in value)
    if isinstance(value, dict):
        for key in ("content", "text"):
            if value.get(key):
                return as_text(value[key])
        if value.get("fileName"):
            return f"{value['fileName']}:{value.get('line', '')} {value.get('preview', '')}"
    return json.dumps(value, ensure_ascii=False)


def tool_kind(name):
    return instrument("dynamic_tool", name)[1]


def web_address(home):
    """Where T3's own pages are: T3_URL, or else what the T3 server wrote down when it started."""
    try:
        found = os.environ.get("T3_URL") or json.loads((home / "server-runtime.json").read_text())["origin"]
    except (OSError, ValueError, KeyError):
        found = "http://localhost:3773"
    return found.rstrip("/")


def cached_limits(home):
    """The account limits as T3 Code keeps them: in one file per provider, written after each check. T3 gives two accounts of one maker the same name: then the file's name tells them apart."""
    found = {}
    for file in sorted((home.parent / "caches").glob("*.json")):
        try:
            d = json.loads(file.read_text())
            seen = d["usageLimits"]
            at = ms(seen["checkedAt"])
            if at is None:
                continue
            windows = []
            found[file.stem] = (d.get("displayName") or d["driver"]).split("@")[0], windows
            for w in seen["windows"]:
                try:
                    windows.append({"name": w["label"], "left": 100 - w["usedPercent"], "resets": ms(w.get("resetsAt")), "at": at, "span": (w.get("windowDurationMins") or 0) * 60000 or None})
                except (ValueError, KeyError, TypeError, AttributeError, OverflowError, OSError):
                    continue
        except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):   # a provider without limits
            continue
    names = Counter(name for name, windows in found.values() if windows)
    return [{**w, "name": f"{name} ({key}) · {w['name']}" if names[name] > 1 else f"{name} · {w['name']}"} for key, (name, windows) in found.items() for w in windows]


def provider(instance, model):
    s = f"{instance} {model}".lower()
    for word, name in (("claude-", "claude"), ("gpt", "codex"), ("codex", "codex"), ("gemini", "gemini"), ("grok", "grok"), (":cloud", "other")):
        if word in s:
            return name
    return "claude" if "claude" in s else "local" if re.search("|".join(LOCAL), s, re.I) else "other"


class LiveFeed(Feed):
    ITEMS = "orchestration_v2_projection_turn_items i"
    P = "orchestration_v2_projection_"

    def __init__(self, path):
        super().__init__(False)
        self.path, self.home, self.cache = path, Path(path).parent, OrderedDict()
        self.web, self.waiting, self.asked, self.synthetic = "", {}, {}, {}
        self.db = self.connect()
        try:
            self.load()
        except BaseException:
            self.db.close()
            raise

    def load(self):
        self.inode = os.stat(self.path).st_ino
        self.db.execute("BEGIN")   # one picture of the database until the end of the start: a call that ends meanwhile is neither missed nor counted twice
        self.row = self.top = self.db.execute(f"SELECT max(rowid) FROM {self.ITEMS}").fetchone()[0] or 0
        self.seen = iso(now() - IDLE_HOURS * 3600000)
        self.slow = 0
        self.tables = {r[0] for r in self.q("SELECT name FROM sqlite_master WHERE type='table'")}
        self.has_tasks = "payload_json" in {r[1] for r in self.q("PRAGMA table_xinfo({P}provider_threads)")}
        self.has_pt_provider = "provider_instance_id" in {r[1] for r in self.q("PRAGMA table_xinfo({P}provider_threads)")}
        self.has_turn_times = {"started_at", "payload_json"} <= {r[1] for r in self.q("PRAGMA table_xinfo({P}provider_turns)")}
        self.has_subagent_rows = {"subagent_id", "thread_id", "child_thread_id", "status", "started_at", "completed_at", "updated_at", "payload_json"} <= {r[1] for r in self.q("PRAGMA table_xinfo({P}subagents)")}
        self.has_plans = f"{self.P}plans" in self.tables and {"thread_id", "status", "payload_json"} <= {r[1] for r in self.q("PRAGMA table_xinfo({P}plans)")}
        self.has_transfers = f"{self.P}context_transfers" in self.tables and {"source_thread_id", "target_thread_id", "type", "source_provider", "target_provider", "updated_at"} <= {r[1] for r in self.q("PRAGMA table_xinfo({P}context_transfers)")}
        self.active_provider = "t.active_provider_thread_id" if "active_provider_thread_id" in {r[1] for r in self.q("PRAGMA table_xinfo({P}threads)")} else "json_extract(t.payload_json,'$.activeProviderThreadId')"
        self.handoff_row = (self.q("SELECT max(rowid) FROM {P}context_transfers")[0][0] or 0) if self.has_transfers else 0
        self.merged_prs = set()
        self.limit_samples = {}
        self.refresh_slow()
        self.refresh_threads(first=True)
        for uid, u in self.units.items():
            if u.get("pr") and u["pr"].get("state") == "merged":
                self.merged_prs.add((uid, u["pr"]["n"]))
        projects = dict(self.q("SELECT thread_id,project_id FROM {P}threads"))   # the sums count the work of every thread, also of those without a dwarf
        for tid, ty, st, at, tool, cmd, nonexec, head in self.db.execute(
                f"SELECT thread_id,type,status,updated_at,CASE type WHEN 'dynamic_tool' THEN json_extract(payload_json,'$.toolName') END,"
                f"CASE type WHEN 'command_execution' THEN substr(json_extract(payload_json,'$.input'),1,200) WHEN 'dynamic_tool' THEN {self.COMMAND} END,{self.FAILED} "
                f"FROM {self.ITEMS} WHERE rowid>? AND rowid<=? AND updated_at>=? ORDER BY updated_at", (self.seek(now() - 86400000 - LATE), self.top, iso(now() - 86400000))):
            if ty in KIND and st not in OPEN and tid in projects and cmd != PREPARE:
                x, kind, w = self.tool(ty, tool, cmd)
                result = outcome(st, nonexec, head)[0]
                self.count(ms(at), kind, result, projects[tid], x, w)
        self.row = max(0, self.row - 250)   # a short backlog, so the log is not empty at the start
        self.read = deque(self.q("SELECT turn_item_id FROM {P}turn_items WHERE rowid<=? ORDER BY rowid DESC LIMIT 2000", self.row)[::-1], 2000)   # the last rows that were read
        self.forgotten = len(self.read) == 2000   # whether there were others before them
        busy = [i for i, u in self.units.items() if u["status"] in ("working", "waiting", "queued")]
        self.resume(busy, self.row)
        self.items(start=True)
        self.refresh_commands()
        self.db.execute("COMMIT")
        self.last_read, self.trouble = time.monotonic(), ""

    def check_read(self):
        if time.monotonic() - self.last_read > 12:
            raise sqlite3.OperationalError(self.trouble or "no fresh reading for 12 seconds")

    def state(self):
        self.check_read()
        return super().state()

    def events(self, after):
        self.check_read()
        return super().events(after)

    def connect(self):
        """Read-only. While T3 is closed, a service that sees the home folder read-only cannot open the database this way: then it is read as a still picture."""
        for still in ("", "&immutable=1"):
            db = sqlite3.connect(f"file:{quote(str(self.path))}?mode=ro{still}", uri=True, timeout=5, check_same_thread=False)
            try:
                db.execute("PRAGMA temp_store=MEMORY")   # a day with many calls is sorted without a file: a service may write nowhere, not even to /tmp
                db.execute("SELECT 1 FROM sqlite_master").fetchone()
                return db
            except sqlite3.Error as e:
                db.close()
                if not isinstance(e, sqlite3.OperationalError) or still or "locked" in str(e).lower() or os.path.exists(f"{self.path}-wal"):
                    raise

    def replaced(self):
        """Another file lies in the place of the database."""
        try:
            return os.stat(self.path).st_ino != self.inode
        except OSError:
            return False   # gone for the moment

    def q(self, sql, *args):
        return self.db.execute(sql.replace("{P}", self.P), args).fetchall()

    def seek(self, t, db=None):
        """A row that T3 wrote shortly before a time. T3 writes row after row, but each has the time of its last change, and an imported message has its old time and no run: the middle one of 15 rows of runs decides."""
        db, want = db or self.db, iso(t)
        lo, hi = 1, (db.execute(f"SELECT max(rowid) FROM {self.ITEMS}").fetchone()[0] or 0) + 1
        while lo < hi:
            mid = (lo + hi) // 2
            near = db.execute(f"SELECT updated_at,rowid FROM {self.ITEMS} WHERE rowid>=? AND run_id IS NOT NULL ORDER BY rowid LIMIT 15", (mid,)).fetchall()
            if near and sorted(near)[len(near) // 2][0] < want:
                lo = near[0][1] + 1
            else:
                hi = mid
        return lo - 1

    def unit_row(self, r):
        tid, pid, title, born, parent, relation, model, options, instance, mode, branch, worktree, prs = r
        effort = next((o.get("value") for o in json.loads(options or "[]") if o.get("id") in ("effort", "reasoningEffort", "thinking")), None)
        pr = parse_pr(prs)
        return {"id": tid, "parent": parent if relation == "subagent" else None, "project": pid, "title": told(title, 120),
                "provider": provider(instance, model), "model": (model or instance or "?").rsplit("/", 1)[-1], "effort": effort,
                "status": "done", "since": ms(born), "born": ms(born), "last": ms(born), "n": {}, "fails": 0, "blocks": 0, "ctx": None,
                "cache": None, "plan": None, "pr": pr, "branch": parse_branch(branch, worktree),
                "lines": (pr["add"] + pr["del"]) if pr else 0,
                "mode": MODES.get(mode), "ask": None, "link": self.link(tid)}

    def link(self, tid):
        """The thread's page in T3, whose address begins with an id that T3 writes down when it starts."""
        return f"{self.web}/{quote(tid, safe='')}" if self.web else None

    THREAD = """SELECT thread_id,project_id,title,created_at,json_extract(payload_json,'$.lineage.parentThreadId'),
        json_extract(payload_json,'$.lineage.relationshipToParent'),json_extract(payload_json,'$.modelSelection.model'),
        json_extract(payload_json,'$.modelSelection.options'),provider_instance_id,runtime_mode,
        json_extract(payload_json,'$.branch'),json_extract(payload_json,'$.worktreePath'),
        json_extract(payload_json,'$.pullRequests') FROM {P}threads """

    def add(self, r, quiet=False, upto=None):
        """A new unit with the jobs it has ended up to a row. The later ones, and those still open, are counted when they end."""
        unit, upto = self.unit_row(r), self.row if upto is None else upto
        self.units[r[0]] = unit
        for ty, st, n in self.q("SELECT type,status,count(*) FROM {P}turn_items WHERE thread_id=? AND rowid<=? GROUP BY 1,2", r[0], upto):   # from the index alone: opening every payload is slow
            if ty in KIND and ty != "dynamic_tool" and st not in OPEN:
                unit["n"][KIND[ty]] = unit["n"].get(KIND[ty], 0) + n
        for name, n in self.q("SELECT json_extract(payload_json,'$.toolName'),count(*) FROM {P}turn_items "
                              f"WHERE thread_id=? AND rowid<=? AND type='dynamic_tool' AND status NOT IN {OPEN} GROUP BY 1", r[0], upto):
            kind = tool_kind(name)
            unit["n"][kind] = unit["n"].get(kind, 0) + n
        own = self.q("SELECT count(*) FROM (SELECT rowid AS row,type,status,payload_json FROM {P}turn_items WHERE thread_id=? ORDER BY ordinal LIMIT 4) "
                     f"WHERE type='command_execution' AND row<=? AND status NOT IN {OPEN} AND json_extract(payload_json,'$.input')=?", r[0], upto, PREPARE)
        if own[0][0]:
            unit["n"]["command"] -= own[0][0]
        for ty, st, nonexec, head in self.q(f"SELECT type,status,{self.FAILED} FROM {{P}}turn_items i WHERE thread_id=? AND rowid<=? AND status IN {BROKEN}", r[0], upto):
            if ty in KIND:
                result = outcome(st, nonexec, head)[0]
                unit["fails"] += result == "fail"
                unit["blocks"] += result == "block"
        last = self.q("SELECT updated_at FROM {P}turn_items WHERE thread_id=? ORDER BY ordinal DESC LIMIT 1", r[0])
        unit["last"] = ms(last[0][0]) if last else unit["born"]
        if not quiet:
            unit["ctx"] = self.context(r[0])
            self.emit(now(), r[0], "arrive", "arrive", l=unit["title"], unit=unit)
            self.resume([r[0]], upto)
        return unit

    # The run that tells how a thread stands. T3 leaves out a follow-up that it still holds back, and one that went into the run before it.
    DECIDES = f"""SELECT status,coalesce(json_extract(payload_json,'$.startedAt'),requested_at),completed_at FROM {{P}}runs r WHERE thread_id=?
        AND NOT (status='queued' AND json_extract(payload_json,'$.queueHeld') IS 1)
        AND NOT (status='cancelled' AND json_extract(payload_json,'$.startedAt') IS NULL AND completed_at IS NOT NULL AND EXISTS (SELECT 1 FROM {{P}}runs e
            WHERE e.thread_id=r.thread_id AND e.ordinal<r.ordinal AND e.status!='queued' AND (e.completed_at IS NULL OR e.completed_at>=r.completed_at)))
        ORDER BY status IN {ACTIVE} DESC,ordinal DESC LIMIT 1"""
    # A card for a key waits for the user while its run goes on. A card with a link waits until the user writes again or a later run is completed.
    CARD = f"""SELECT key,type,payload_json,at FROM (SELECT turn_item_id AS key,type,payload_json,thread_id,run_id,updated_at,coalesce(json_extract(payload_json,'$.startedAt'),updated_at) AS at
            FROM {{P}}turn_items WHERE thread_id=? AND type IN ('secret_request','link_request') AND status='waiting') i
        WHERE CASE type WHEN 'secret_request' THEN EXISTS (SELECT 1 FROM {{P}}runs r WHERE r.run_id=i.run_id AND r.status IN {ACTIVE})
            ELSE NOT EXISTS (SELECT 1 FROM {{P}}runs r WHERE r.thread_id=i.thread_id AND r.status='completed' AND r.requested_at>i.at)
             AND NOT EXISTS (SELECT 1 FROM {{P}}messages m WHERE m.thread_id=i.thread_id AND m.role='user' AND m.updated_at>i.at
                AND json_extract(m.payload_json,'$.createdBy')='user' AND json_extract(m.payload_json,'$.scheduledTaskId') IS NULL) END
        ORDER BY updated_at DESC LIMIT 1"""
    # Which calls T3 keeps open because they go on after their run.
    STAYS = f"""type IN ('subagent','dynamic_tool') AND status IN {OPEN} AND json_extract(payload_json,'$.input.persistent') IS NOT 1
            AND NOT EXISTS (SELECT 1 FROM {{P}}runs r WHERE r.run_id=i.run_id AND r.status='rolled_back')"""
    # Which open calls go on: those whose run does, those of a subagent that the agent program started itself, which have no run, and those of STAYS. T3 leaves the others open for ever.
    UNBORN = "(status='queued' OR status='cancelled' AND json_extract(payload_json,'$.startedAt') IS NULL)"   # a run that waits in line, or was taken back before its turn came
    GOES_ON = f"(run_id IS NULL OR EXISTS (SELECT 1 FROM {{P}}runs r WHERE r.run_id=i.run_id AND r.status IN {('queued', *ACTIVE)}) OR {STAYS})"
    # Those of one thread. An item that T3 also lists as a task has the task's id.
    LEFT = f"""SELECT coalesce(CASE WHEN type='subagent' AND json_extract(payload_json,'$.origin')='app_owned' THEN json_extract(payload_json,'$.subagentId') END,
            nullif(json_extract(payload_json,'$.nativeItemRef.nativeId'),''),turn_item_id),
            coalesce(nullif(trim(json_extract(payload_json,'$.title')),''),json_extract(payload_json,'$.toolName'),json_extract(payload_json,'$.prompt'))
        FROM {{P}}turn_items i WHERE thread_id=? AND {STAYS}"""

    def listed(self, ids):
        """Only the provider thread in use counts. Some versions of T3 do not keep a task list."""
        if not ids or not self.has_tasks:
            return
        for uid, tasks in self.q(f"""SELECT p.thread_id,json_extract(p.payload_json,'$.pendingBackgroundTasks')
                FROM {{P}}provider_threads p JOIN {{P}}threads t USING(thread_id)
                WHERE p.thread_id IN ({','.join('?' * len(ids))}) AND
                    ({self.active_provider} IS NULL OR {self.active_provider}=p.provider_thread_id)""", *ids):
            for task in json.loads(tasks or "[]"):
                yield uid, task

    def refresh_commands(self):
        """Keep a number and start time for as long as a background command is listed."""
        jobs = {}
        for uid, task in self.listed(self.units):
            cmd, kind = task.get("command"), task.get("kind")
            if kind != "command" and (kind or not cmd):
                continue
            item = task.get("itemId")
            key = uid, task.get("taskId") or item or task.get("nativeItemId")
            if key in jobs:
                continue
            old = self.background_jobs.get(key) or {}
            start = self.q("SELECT json_extract(payload_json,'$.startedAt') FROM {P}turn_items WHERE turn_item_id=?", item) if item else []
            t = ms(start[0][0]) if start else None
            call = self.open.get(item) or {}
            if call.get("k") != "command":
                call = {}
            name = task.get("description")
            if name and cmd and name in (cmd, bare(cmd)):
                name = None
            label = self.label("command_execution", name, cmd)[1]
            jobs[key] = {"item": item, "j": call.get("j") or old.get("j") or next(self.numbers),
                         "l": label, "w": ran(cmd) if cmd else "shell", "t": t or call.get("t") or old.get("t") or now()}
        self.background_jobs = jobs

    def background(self, uid):
        """What an agent left running when its turn ended, as T3 lists it: (what, the agent waits for it, only the user can finish it, since when).
        T3 cannot tell a build from a dev server: a command counts only when the agent said that it waits for it."""
        (links,), = self.q("SELECT json_extract(payload_json,'$.pullRequests') FROM {P}threads WHERE thread_id=?", uid)
        tasks = {}
        for _, x in self.listed([uid]):
            tasks.setdefault(x.get("taskId"), (x.get("description") or ran(x.get("command")), x.get("awaited") or x.get("kind") in ("subagent", "background_task"),
                                               x.get("needsUserAction"), ms(x.get("needsUserActionAt"))))
        for key, name in self.q(self.LEFT, uid):
            tasks.setdefault(key, (name or "a background job", True, False, None))
        for x in json.loads(links or "[]"):
            if (watch := x.get("watch")) and x.get("source") != "stack-dismissed":   # with all checks finished a person moves the pull request next
                over = watch.get("checksPending") is False and watch.get("until") != "merged" and (x.get("snapshot") or {}).get("state") != "merged"
                tasks["watch", x.get("url")] = (f"pull request #{x.get('number')}", not over, False, None)
        return list(tasks.values())

    def look(self, uid, quiet=False):
        """Work out one unit's status by the rules of T3's own list of threads.
        What waits for the user comes first, whatever became of the run: a question outlives a restart of T3. Then comes the run that decides, or the subagent row of a unit without runs.
        A unit whose turn has ended is still at work as long as it waits for something that it left running."""
        unit, hold, held = self.units[uid], f"wait:{uid}", []
        status, t, label, ask, asks = "done", unit["since"], "", None, None
        runs = self.q(self.DECIDES, uid)
        row = runs or self.q("SELECT status,started_at,completed_at FROM {P}subagents WHERE child_thread_id=? ORDER BY started_at DESC LIMIT 1", uid)
        if row:
            status, t = RUN.get(row[0][0], "stopped"), ms(row[0][2] or row[0][1]) or t
        pending = self.q("SELECT runtime_request_id,kind,created_at,provider_turn_id,json_extract(payload_json,'$.nativeRequestRef.nativeId') FROM {P}runtime_requests "
                         "WHERE thread_id=? AND status='pending' AND kind!='auth_refresh' ORDER BY kind='user_input',created_at", uid)
        self.asked.pop(uid, None)
        if pending:
            found = [self.ask(uid, request, kind, ms(at)) for request, kind, at, *_ in pending]
            self.asked[uid] = [({(turn, x) for x in (native, call) if x}, (turn, text), ms(at)) for (_, _, at, turn, native), (_, call, text) in zip(pending, found)]
            request, kind, at, *_ = pending[0]
            asks, t, label, ask = (request, None), ms(at), f"approval: {kind}", found[0][0]
        elif card := self.q(self.CARD, uid):
            (item, ty, payload, at), = card
            asks, t, ask = (None, item), ms(at), ask_of(ty, json.loads(payload), ms(at))
            label = ask["l"]
        elif runs and runs[0][0] not in ("preparing", "starting", "running", "queued"):
            left = self.background(uid)
            if yours := next((x for x in left if x[2]), None):
                asks, t, label = (None, None), yours[3] or t, "a task that only you can finish"
                ask = {"by": "agent", "kind": "question", "l": "needs you", "cmd": cut(mask(str(yours[0])), 600), "r": "Only you can finish this task.", "t": t, "options": []}
            elif status != "failed":
                held = [told(x[0]) for x in left if x[1]]
        if asks:
            status, self.waiting[uid] = "waiting", asks
        elif uid in self.waiting:
            label = self.answered(*self.waiting.pop(uid)) if status == "working" else ""
        if held:
            status, t, ended = "working", ms(runs[0][1]), t
        elif hold in self.open:
            self.end(hold, now(), "ok")
            t = t if asks else now()   # the run ended long ago, but the work it left running ended only now
        if quiet:
            unit.update(status=status, since=t, ask=ask)
        else:
            self.status(uid, status, now() if t < unit["since"] else t, label, ask)   # after an answer the run goes on, it does not begin again
        if held:
            what = held[0] + (f" and {len(held) - 1} more" if held[1:] else "")
            if hold in self.open:
                self.relabel(hold, what)
            else:
                self.start(hold, uid, "wait", ended, what, "clock")
        unit["ctx"], unit["cache"] = self.context_and_cache(uid)
        unit["plan"] = self.plan_of(uid)
        if not unit.get("pr"):
            unit["lines"] = unit["n"].get("edit", 0) * 18

    def context_and_cache(self, uid):
        """([used, limit, room] or None, [cacheHitRatio, expiresAtMs] or None) from the active provider thread's latest turns."""
        alone, cache = None, None
        for used, room, limit, inp, cached, exp, ttl, at in self.q(f"""SELECT json_extract(payload_json,'$.tokenUsage.usedTokens'),
                json_extract(payload_json,'$.tokenUsage.maxTokens'),json_extract(payload_json,'$.tokenUsage.autoCompactThreshold'),
                json_extract(payload_json,'$.tokenUsage.inputTokens'),json_extract(payload_json,'$.tokenUsage.cachedInputTokens'),
                json_extract(payload_json,'$.tokenUsage.promptCacheExpiresAt'),json_extract(payload_json,'$.tokenUsage.promptCacheTtlMs'),
                json_extract(payload_json,'$.tokenUsage.updatedAt')
                FROM {{P}}provider_turns WHERE thread_id=?1 AND provider_thread_id IS coalesce(
                    (SELECT {self.active_provider} FROM {{P}}threads t WHERE t.thread_id=?1),
                    (SELECT provider_thread_id FROM {{P}}provider_turns WHERE thread_id=?1 ORDER BY rowid DESC LIMIT 1))
                ORDER BY rowid DESC LIMIT 5""", uid):
            if cache is None and cached and inp:
                ratio = round(min(1.0, max(0.0, cached / inp)), 2)
                exp_ms = parse_stamp(exp)
                if exp_ms is None:
                    at_ms = parse_stamp(at)
                    try:
                        ttl_ms = int(ttl) if ttl else 300000
                    except (ValueError, TypeError):
                        ttl_ms = 300000
                    exp_ms = at_ms + ttl_ms if at_ms else None
                cache = [ratio, exp_ms]
            if used and room:
                return [used, min(limit or room, room), room], cache
            if used and not alone:
                alone = [used, None, None]
        return alone, cache

    def context(self, uid):
        """[tokens in use, tokens at which the agent shortens its context, tokens that the model takes], or None if its provider does not tell."""
        return self.context_and_cache(uid)[0]

    def plan_of(self, uid):
        """[done, active, total] step counts of the thread's latest plan, without private step text."""
        if not self.has_plans:
            return None
        rows = self.q("SELECT status,json_extract(payload_json,'$.steps') FROM {P}plans WHERE thread_id=? ORDER BY rowid DESC LIMIT 1", uid)
        if not rows:
            return None
        try:
            steps = json.loads(rows[0][1] or "[]")
        except (ValueError, TypeError):
            return None
        if not isinstance(steps, list) or not steps:
            return None
        done = sum(1 for s in steps if isinstance(s, dict) and s.get("status") == "completed")
        active = sum(1 for s in steps if isinstance(s, dict) and s.get("status") in ("running", "in_progress"))
        return [done, active, len(steps)]

    def answered(self, request, item):
        """How the wait of a unit that works again has ended."""
        if request:
            found = self.q("SELECT kind,status,json_extract(payload_json,'$.decision') FROM {P}runtime_requests WHERE runtime_request_id=?", request)
            return answer(*found[0]) if found else ""
        found = self.q("SELECT status FROM {P}turn_items WHERE turn_item_id=?", item)
        return "answered" if found and found[0][0] == "completed" else ""

    def ask(self, uid, request, kind, t):
        """The ASK of a request, the id of its call and the text of its command. The item with all three can arrive after the request: then only the kind is known."""
        for ty, payload in self.q("SELECT type,payload_json FROM {P}turn_items WHERE thread_id=? AND type IN ('approval_request','user_input_request') "
                                  "AND json_extract(payload_json,'$.requestId')=? ORDER BY ordinal DESC LIMIT 1", uid, request):
            d = json.loads(payload)
            return ask_of(ty, d, t), (d.get("nativeItemRef") or {}).get("nativeId"), subject(d)[0] if kind == "command" else ""
        ty = "user_input_request" if kind == "user_input" else "approval_request"
        return {**ask_of(ty, {"requestKind": kind}, t), "l": f"approval: {kind}" if ty == "approval_request" else "a question"}, None, ""

    ALIVE = "deleted_at IS NULL AND archived_at IS NULL"

    def begun(self, uid):
        """T3 makes an empty thread for a new project. Nobody is at work in it before the first message."""
        return self.q("SELECT 1 FROM {P}runs WHERE thread_id=?1 UNION ALL SELECT 1 FROM {P}subagents WHERE child_thread_id=?1 UNION ALL SELECT 1 FROM {P}turn_items WHERE thread_id=?1 LIMIT 1", uid)

    def refresh_threads(self, first=False):
        limit = " LIMIT 200" if first else ""
        rows = self.q(f"{self.THREAD}WHERE {self.ALIVE} AND updated_at>? ORDER BY updated_at DESC{limit}", self.seen)
        if first:   # a thread that waits or works is shown, however long ago it began
            tasks = "UNION SELECT thread_id FROM {P}provider_threads WHERE json_array_length(payload_json,'$.pendingBackgroundTasks')>0 " if self.has_tasks else ""
            rows += self.q(f"{self.THREAD}WHERE {self.ALIVE} AND thread_id IN (SELECT thread_id FROM {{P}}runtime_requests WHERE status='pending' AND kind!='auth_refresh' "
                           f"UNION SELECT thread_id FROM {{P}}runs WHERE status IN {('queued', *ACTIVE)} UNION SELECT child_thread_id FROM {{P}}subagents WHERE status IN {OPEN} "
                           "UNION SELECT thread_id FROM {P}turn_items WHERE type='link_request' AND status='waiting' "
                           f"{tasks}"
                           "UNION SELECT thread_id FROM {P}threads t,json_each(t.payload_json,'$.pullRequests') x WHERE json_extract(x.value,'$.watch') IS NOT NULL "
                           f"UNION SELECT thread_id FROM {{P}}turn_items i WHERE thread_id IN (SELECT thread_id FROM {{P}}threads WHERE {self.ALIVE}) AND {self.STAYS})")
        self.seen = iso(now() - 5000)
        for r in rows:
            if r[0] in self.units:
                fresh = self.unit_row(r)
                old_pr = self.units[r[0]].get("pr")
                self.units[r[0]].update({k: fresh[k] for k in ("title", "mode", "model", "provider", "effort", "parent", "project", "branch", "pr")})
                if fresh["pr"]:
                    self.units[r[0]]["lines"] = fresh["lines"]
                    if not first and fresh["pr"]["state"] == "merged" and (r[0], fresh["pr"]["n"]) not in self.merged_prs and (not old_pr or old_pr.get("state") != "merged"):
                        self.merged_prs.add((r[0], fresh["pr"]["n"]))
                        self.emit(now(), r[0], "merge", "merge", "ok", f"PR #{fresh['pr']['n']}")
            elif self.begun(r[0]):
                self.add(r, first)
            else:
                continue
            self.look(r[0], first)
        thread_ids = [i for i in self.units if i not in self.synthetic]
        alive = {tid for tid, in self.q(f"SELECT thread_id FROM {{P}}threads WHERE {self.ALIVE} AND thread_id IN ({','.join('?' * len(thread_ids))})", *thread_ids)} if thread_ids else set()
        idle = sorted((u for i, u in self.units.items() if i not in self.synthetic and u["status"] not in ("working", "waiting", "queued")), key=lambda u: -u["since"])
        old = {u["id"] for n, u in enumerate(idle) if n >= MAX_IDLE or u["since"] < now() - IDLE_HOURS * 3600000}
        for uid in [i for i in thread_ids if i in old or i not in alive]:   # a thread that was put away leaves at once
            self.asked.pop(uid, None)
            self.waiting.pop(uid, None)
            self.emit(now(), uid, "leave", "leave", l=self.units.pop(uid)["title"])
        self.refresh_subagents(first)
        refused = {b["u"] for b in self.recent}
        kept = {tid for tid, in self.q(f"SELECT thread_id FROM {{P}}threads WHERE deleted_at IS NULL AND thread_id IN ({','.join('?' * len(refused))})", *refused)}
        self.recent = [b for b in self.recent if b["u"] in kept]   # what you delete in T3 leaves this list too

    def sync_synthetic_unit(self, uid, row, meta=None, job=None, first=False):
        """Create or update a synthetic subagent apprentice unit and reconcile its live job."""
        self.synthetic[uid] = meta or {}
        if uid not in self.units:
            self.units[uid] = row
            if not first:
                self.emit(now(), uid, "arrive", "arrive", l=row["title"], unit=dict(row))
        else:
            u = self.units[uid]
            for k in ("parent", "project", "title", "provider", "model", "effort", "branch", "link", "mode"):
                if k in row:
                    u[k] = row[k]
            if row.get("n"):
                u["n"] = dict(row["n"])
            u["last"] = max(u.get("last") or 0, row.get("last") or 0)
            if first:
                u.update(status=row["status"], since=row["since"], ask=row.get("ask"))
            else:
                self.status(uid, row["status"], row["since"], ask=row.get("ask"))
        cur_keys = [k for k, j in list(self.open.items()) if j["u"] == uid]
        want_key = job[0] if (job and self.units[uid]["status"] == "working") else None
        for k in cur_keys:
            if k != want_key:
                self.end(k, now(), "ok")
        if want_key:
            _, kind, t0, label, x, w = job
            if want_key in self.open:
                self.relabel(want_key, label, w)
            else:
                self.start(want_key, uid, kind, t0 or now(), label, x, w)

    def prune_synthetic(self, keep, prefix=""):
        """Remove synthetic units with the given prefix that are no longer in keep."""
        for uid in [i for i in list(self.synthetic) if i.startswith(prefix) and i not in keep]:
            for k in [k for k, j in list(self.open.items()) if j["u"] == uid]:
                self.end(k, now(), "gone")
            self.synthetic.pop(uid, None)
            if uid in self.units:
                self.emit(now(), uid, "leave", "leave", l=self.units.pop(uid)["title"])

    def refresh_subagents(self, first=False):
        """Show local subagent rows that T3 tracks without creating a child thread row."""
        if not self.has_subagent_rows:
            return
        t_now = now()
        cutoff = iso(t_now - IDLE_HOURS * 3600000)
        keep = set()
        rows = self.q(f"""SELECT s.subagent_id, s.thread_id, s.status, s.started_at, s.completed_at, s.updated_at, s.payload_json
            FROM {{P}}subagents s
            WHERE s.child_thread_id IS NULL
              AND (s.status IN {OPEN} OR s.updated_at>=?)
              AND (CASE WHEN json_valid(s.payload_json) THEN json_extract(s.payload_json,'$.remoteChild') IS NULL ELSE 1 END)
            ORDER BY s.updated_at DESC LIMIT 40""", cutoff)
        for sid, parent_tid, st, started, completed, updated, raw in rows:
            parent = self.units.get(parent_tid)
            if not parent:
                continue
            try:
                d = json.loads(raw or "{}")
            except ValueError:
                d = {}
            uid = f"sub:{sid}"
            status = RUN.get(st, "stopped")
            if status not in ("working", "waiting", "queued") and (ms(completed or updated or started) or 0) < t_now - IDLE_HOURS * 3600000:
                continue
            keep.add(uid)
            model = str(d.get("executedModel") or d.get("model") or (d.get("modelSelection") or {}).get("model") or parent.get("model") or "?")
            inst = str(d.get("providerInstanceId") or d.get("driver") or "")
            born = ms(started) or ms(updated) or t_now
            since = ms(completed or updated or started) or born
            title = told(d.get("title") or d.get("prompt") or "Subagent", 120)
            row = {"id": uid, "parent": parent_tid, "project": parent["project"], "title": title,
                   "provider": provider(inst, model) if (inst or model != "?") else parent["provider"],
                   "model": model.rsplit("/", 1)[-1], "effort": None, "status": status,
                   "since": since, "born": born, "last": ms(updated) or since, "n": {}, "fails": 0, "blocks": 0,
                   "ctx": None, "cache": None, "plan": None, "pr": None, "branch": parent.get("branch"),
                   "lines": 0, "mode": parent.get("mode"), "ask": None, "link": parent.get("link")}
            meta = {"asked": told(d.get("prompt") or title, 400), "said": told(d.get("result") or "", 500), "calls": []}
            job = (f"subjob:{sid}", "think", born, title, "quill", "") if status == "working" else None
            self.sync_synthetic_unit(uid, row, meta, job, first)
        self.prune_synthetic(keep, prefix="sub:")

    def synthetic_unit(self, uid):
        meta = self.synthetic.get(uid) or {}
        u = self.units.get(uid) or {}
        return {"asked": meta.get("asked") or u.get("title") or "", "said": meta.get("said") or "", "recent": list(meta.get("recent") or [])[:24]}

    def synthetic_console(self, uid, n=6):
        meta = self.synthetic.get(uid) or {}
        return list(meta.get("calls") or [])[-n:]

    def latest_limits(self):
        """Every limit once, in the order to show them in."""
        return sorted(cached_limits(self.home), key=lambda x: next((n for n, start in enumerate(("Claude", "Codex", "Gemini", "Grok")) if x["name"].startswith(start)), 9))

    def refresh_slow(self):
        self.slow = time.time()
        env = self.home / "environment-id"
        web = f"{web_address(self.home)}/{env.read_text().strip()}" if env.exists() else ""
        if web != self.web:
            self.web = web
            for unit in self.units.values():
                unit["link"] = self.link(unit["id"])
        for pid, name in self.q("SELECT project_id,title FROM projection_projects WHERE deleted_at IS NULL"):
            self.projects.setdefault(pid, {"work": 0})["name"] = mask(name)
        for pid, n in self.q("SELECT t.project_id,sum(c.item_count) FROM {P}thread_item_counts c JOIN {P}threads t USING(thread_id) GROUP BY 1"):
            if pid in self.projects:
                self.projects[pid]["work"] = n
        t = now()
        self.limits = self.with_burn([x for x in self.latest_limits() if x["at"] > t - 7200000], t)
        self.tokens = self.tokens_24h(t)
        self.caravans = [{"name": told(n, 60), "next": ms(d)} for n, d in self.q(
            "SELECT title,next_run_at FROM scheduled_tasks WHERE enabled=1 AND next_run_at>? ORDER BY next_run_at LIMIT 6", iso(t))]

    def seek_turns(self, t):
        """A provider_turns rowid shortly before time t, found by binary search so 24h sums stay fast on large DBs."""
        want = iso(t)
        lo, hi = 1, (self.q("SELECT max(rowid) FROM {P}provider_turns")[0][0] or 0) + 1
        while lo < hi:
            mid = (lo + hi) // 2
            near = self.q("SELECT started_at,rowid FROM {P}provider_turns WHERE rowid>=? AND started_at IS NOT NULL ORDER BY rowid LIMIT 15", mid)
            if near and sorted(near)[len(near) // 2][0] < want:
                lo = near[0][1] + 1
            else:
                hi = mid
        return max(0, lo - 250)

    def tokens_24h(self, t=None):
        """Burned tokens over the last 24 h per provider from provider_turns.turnTokenUsage."""
        if not self.has_turn_times:
            return []
        t = t or now()
        since = iso(t - 86400000)
        start = self.seek_turns(t - 86400000)
        if self.has_pt_provider:
            sql = """SELECT p.provider_instance_id, t.provider_instance_id,
                            json_extract(t.payload_json,'$.modelSelection.model'),
                            json_extract(pt.payload_json,'$.turnTokenUsage')
                     FROM {P}provider_turns pt
                     JOIN {P}threads t ON t.thread_id=pt.thread_id
                     LEFT JOIN {P}provider_threads p ON p.provider_thread_id=pt.provider_thread_id
                     WHERE pt.rowid>? AND pt.started_at>=?
                       AND json_extract(pt.payload_json,'$.turnTokenUsage') IS NOT NULL"""
        else:
            sql = """SELECT NULL, t.provider_instance_id,
                            json_extract(t.payload_json,'$.modelSelection.model'),
                            json_extract(pt.payload_json,'$.turnTokenUsage')
                     FROM {P}provider_turns pt
                     JOIN {P}threads t ON t.thread_id=pt.thread_id
                     WHERE pt.rowid>? AND pt.started_at>=?
                       AND json_extract(pt.payload_json,'$.turnTokenUsage') IS NOT NULL"""
        totals = {}
        for pt_prov, t_prov, model, raw in self.q(sql, start, since):
            try:
                d = json.loads(raw) if isinstance(raw, str) else raw
            except (ValueError, TypeError):
                continue
            if not isinstance(d, dict):
                continue
            inp = int(d.get("inputTokens") or d.get("input_tokens") or 0)
            cached = int(d.get("cachedInputTokens") or d.get("cached_input_tokens") or d.get("cacheReadInputTokens") or 0)
            out = int(d.get("outputTokens") or d.get("output_tokens") or 0)
            total = int(d.get("totalTokens") or d.get("total_tokens") or (inp + out))
            if total <= 0:
                continue
            tu_models = d.get("models")
            turn_model = tu_models[0] if isinstance(tu_models, list) and tu_models and isinstance(tu_models[0], str) else ""
            inst = pt_prov or t_prov or ""
            use_model = turn_model or ("" if (pt_prov and t_prov and pt_prov != t_prov) else (model or ""))
            who = provider(inst, use_model)
            rec = totals.setdefault(who, {"provider": who, "total": 0, "input": 0, "cached": 0, "output": 0, "turns": 0})
            rec["total"] += total
            rec["input"] += inp
            rec["cached"] += min(cached, inp) if inp else cached
            rec["output"] += out
            rec["turns"] += 1
        return sorted(totals.values(), key=lambda x: (-x["total"], x["provider"]))

    def with_burn(self, limits, t):
        """Attach burn rate (%/hour) and estimated time to empty (ms) from recent limit samples in memory."""
        cutoff = t - 7200000
        for lim in limits:
            at, left = lim.get("at") or t, float(lim.get("left") or 0)
            pts = [p for p in self.limit_samples.get(lim["name"], ()) if p[0] >= cutoff]
            if not pts or pts[-1][0] != at or pts[-1][1] != left:
                pts.append((at, left))
            self.limit_samples[lim["name"]] = pts[-120:]
            if len(pts) < 2:
                continue
            t0, p0 = pts[0]
            t1, p1 = pts[-1]
            dt_hr = (t1 - t0) / 3600000
            if dt_hr >= 0.12 and p0 - p1 > 0.5:
                rate = min(200.0, round((p0 - p1) / dt_hr, 1))
                lim["burn"] = rate
                if left > 0:
                    eta = int((left / rate) * 3600000)
                    if not lim.get("resets") or t + eta < lim["resets"]:
                        lim["eta"] = eta
        return limits

    def refresh_handoffs(self):
        """Emit live provider_handoff events when a thread switches providers or transfers context."""
        if not self.has_transfers:
            return
        rows = self.q("SELECT rowid,source_thread_id,target_thread_id,source_provider,target_provider,updated_at "
                      "FROM {P}context_transfers WHERE rowid>? AND type='provider_handoff' ORDER BY rowid LIMIT 50", self.handoff_row)
        for rid, src, dst, sp, tp, at in rows:
            self.handoff_row = max(self.handoff_row, rid)
            if dst in self.units:
                self.emit(parse_stamp(at) or now(), dst, "handoff", "handoff", provider(tp or "", ""), provider(sp or "", ""), src=src)

    TARGET = "coalesce(" + ",".join(f"json_extract(payload_json,'$.input.{k}')" for k in GIVEN) + ")"
    COMMAND = f"substr({TARGET},1,400)"
    # Your answer to a request counts for its call: the request names the call by its id, or the item that asks does. T3 writes the answer first and closes the call a moment later, and not every version tells there why
    REFUSED = f"""(SELECT 'refused' FROM {P}runtime_requests q WHERE q.provider_turn_id IS i.provider_turn_id AND q.thread_id=i.thread_id AND json_extract(q.payload_json,'$.decision') IN ('decline','cancel')
        AND json_extract(i.payload_json,'$.nativeItemRef.nativeId') IN (json_extract(q.payload_json,'$.nativeRequestRef.nativeId'), (SELECT json_extract(c.payload_json,'$.nativeItemRef.nativeId')
            FROM {P}turn_items c WHERE c.thread_id=q.thread_id AND c.type='approval_request' AND json_extract(c.payload_json,'$.requestId')=q.runtime_request_id)) LIMIT 1)"""
    FAILED = (f"CASE WHEN status IN {(*BROKEN, *OPEN)} THEN coalesce({REFUSED},json_extract(payload_json,'$.toolNonExecutionKind')) END,"
              f"CASE WHEN status IN {BROKEN} THEN substr(json_extract(payload_json,'$.output'),1,700) END")
    FIELDS = f"""turn_item_id,thread_id,type,status,json_extract(payload_json,'$.startedAt'),coalesce(json_extract(payload_json,'$.completedAt'),updated_at),
        CASE type WHEN 'command_execution' THEN json_extract(payload_json,'$.description') WHEN 'dynamic_tool' THEN json_extract(payload_json,'$.toolName')
        WHEN 'file_change' THEN json_extract(payload_json,'$.fileName') WHEN 'web_search' THEN json_extract(payload_json,'$.patterns[0]')
        WHEN 'assistant_message' THEN substr(json_extract(payload_json,'$.text'),1,300) WHEN 'reasoning' THEN ''
        ELSE coalesce(json_extract(payload_json,'$.title'),json_extract(payload_json,'$.message')) END,
        CASE type WHEN 'command_execution' THEN substr(json_extract(payload_json,'$.input'),1,400) WHEN 'dynamic_tool' THEN {COMMAND}
        END,{FAILED}"""

    def tool(self, ty, name, cmd=None):
        """(instrument, kind, word) of an item; a command's word is its program."""
        x, kind, w = instrument(ty, name)
        if x == "console":
            w = ran(cmd) if cmd else "shell"
        return x, kind, w

    def label(self, ty, a, cmd):
        if ty == "command_execution":
            return ("command", told(a) if a else ran(cmd))
        if ty == "dynamic_tool":
            kind, file = tool_kind(a), str(cmd or "").rstrip("/").rsplit("/", 1)[-1]
            if kind in ("read", "edit") and file.strip(". "):
                return kind, cut(mask(file), 60)
            return kind, clean(tool_word(a).replace("_", " "), 60)
        if ty == "file_change":
            return "edit", cut(mask(a or "a file").rsplit("/", 1)[-1], 60)
        if ty in CARDS:
            return "ask", told(a or ty.replace("_", " "))
        return KIND[ty], told(a)

    def purpose(self, ty, name, cmd):
        """What a refused call was for: its description, or else the start of its command, or its file."""
        what = "" if ty == "command_execution" and name else cut(" ".join(mask(bare(cmd or "")).split()), 120)
        return what or self.label(ty, name, cmd)[1]

    OPEN_FIELDS = FIELDS + f""",provider_turn_id,json_extract(payload_json,'$.nativeItemRef.nativeId'),
        CASE WHEN status IN {OPEN} THEN CASE type WHEN 'command_execution' THEN json_extract(payload_json,'$.input') WHEN 'dynamic_tool' THEN {TARGET} END END"""

    def open_call(self, key, tid, ty, name, cmd, refused, t, turn, native, text):
        """A call that T3 has open, seen for the first time or again. Returns whether you have refused it since the last look: T3 closes such a call a moment later, and it counts then."""
        x, kind, w = self.tool(ty, name, cmd)
        label = self.label(ty, name, cmd)[1]
        if key in self.open:
            self.relabel(key, label, w if cmd else "")
        else:
            self.start(key, tid, kind, t, label, x, w)
        job = self.open[key]
        job.update(native=(turn, native), text=(turn, str(text)) if text and kind == "command" else None)   # both count within their turn
        if not refused or job.get("refused"):
            return False
        job["refused"] = True
        return True

    def held(self):
        """A request names its call by the call's id, or the item that asks does. Some agent programs give their requests ids of their own: then the whole text tells which command of the same turn waits."""
        out = set()
        for uid, asked in self.asked.items():
            calls = [c for c in self.open.values() if c["u"] == uid and not c.get("refused")]
            out |= {c["j"] for ids, _, _ in asked for c in calls if c.get("native") in ids}
            for ids, text, t in asked:
                if not any(c.get("native") in ids for c in calls):
                    same = [c for c in calls if c["j"] not in out and c["t"] <= t and c.get("text") == text]
                    out |= {c["j"] for c in sorted(same, key=lambda c: c["t"])[-1:]}
        return out

    def resume(self, busy, upto):
        """Calls from before the backlog, or from before a thread came back."""
        for key, tid, ty, _, a, b, name, cmd, refused, _, *names in self.q(
                f"SELECT {self.OPEN_FIELDS} FROM {{P}}turn_items i WHERE rowid<=? AND thread_id IN ({','.join('?' * len(busy))}) AND status IN {OPEN} AND {self.GOES_ON} ORDER BY rowid", upto, *busy):
            if key not in self.open and (ty in KIND or ty in CARDS) and cmd != PREPARE:
                self.open_call(key, tid, ty, name, cmd, refused, ms(a) or ms(b), *names)

    def items(self, start=False):
        """The new rows, and what has become of the open jobs. At the start the rows were counted already: they are only told."""
        self.go_back()
        touched, refused, on = set(), set(), f"CASE WHEN status IN {OPEN} THEN type='link_request' OR {self.GOES_ON} END"   # a card with a link outlives its run
        keys = [k for k in self.open if not k.startswith("wait:")]
        rows = self.q(f"SELECT rowid,{on},{self.OPEN_FIELDS} FROM {{P}}turn_items i WHERE rowid>? ORDER BY rowid LIMIT 1500", self.row)
        for rid, goes_on, key, tid, ty, st, a, b, name, cmd, nonexec, head, *names in rows:
            if rid > self.row:
                self.row = rid
                self.forgotten |= len(self.read) == 2000
                self.read.append((key,))
            if ty not in KIND and ty not in CARDS | REQUESTS or cmd == PREPARE:
                continue
            if tid not in self.units:   # the backlog of the start also holds calls of agents that are not shown: they are left out
                r = not start and self.q(f"{self.THREAD}WHERE {self.ALIVE} AND thread_id=?", tid)
                if not r:
                    continue
                self.add(r[0], upto=rid - 1)
                self.look(tid)
            touched.add(tid)
            if ty in REQUESTS:
                continue
            t0, t1 = ms(a) or ms(b), ms(b)
            if st in OPEN:
                if goes_on and self.open_call(key, tid, ty, name, cmd, nonexec, t0, *names):
                    refused.add(tid)
                continue
            label = self.label(ty, name, cmd)[1]
            x, kind, w = self.tool(ty, name, cmd)
            result, by, why = outcome(st, nonexec, head)
            if result == "block":
                label = self.purpose(ty, name, cmd)
            if not start:
                self.start(key, tid, kind, t0, label, x, w)
                self.end(key, t1, result, by, why)
            else:
                j = next(self.numbers)
                self.emit(t0, tid, kind, "start", j=j, l=label, x=x, w=w)
                self.emit(t1, tid, kind, "end", result, label, j=j, d=max(0, t1 - t0), x=x, w=w, **({"by": by, "r": why} if by else {}))
        for i in range(0, len(keys), 400):
            part = keys[i:i + 400]
            found = {r[1]: r for r in self.q(f"SELECT {on},{self.OPEN_FIELDS} FROM {{P}}turn_items i WHERE turn_item_id IN ({','.join('?' * len(part))})", *part)}
            for key in part:
                if key not in found:   # T3 has deleted it
                    self.end(key, now(), "gone")
                    continue
                goes_on, _, tid, ty, st, a, b, name, cmd, nonexec, head, *names = found[key]
                if st in OPEN and goes_on:
                    if self.open_call(key, tid, ty, name, cmd, nonexec, ms(a) or ms(b), *names):
                        refused.add(tid)
                elif st in OPEN:   # T3 has left it open
                    self.end(key, now(), "gone")
                else:
                    self.open[key]["w"] = self.tool(ty, name, cmd)[2]
                    result = outcome(st, nonexec, head)
                    self.open[key]["l"] = (self.purpose(ty, name, cmd) if result[0] == "block" else self.label(ty, name, cmd)[1]) or self.open[key]["l"]
                    self.end(key, ms(b), *result)
                    touched.add(tid)
        for tid in () if start else refused:   # you were quick: nobody saw the wait
            if self.units[tid]["status"] == "working":
                self.tell(tid, self.units[tid]["since"], "refused")
        return touched | refused

    def go_back(self):
        """T3 deletes the rows of a thread that you delete, and SQLite gives the numbers of the last rows again, to new ones: read on after the last row that is still there, or from the beginning when none is left.
        When there were others before the ones that the server remembers, nothing tells it which rows are new: then it starts anew."""
        here = None
        while self.read and not (here := self.db.execute(f"SELECT rowid FROM {self.ITEMS} WHERE turn_item_id=?", self.read[-1]).fetchone()):
            self.read.pop()
        if not here and self.forgotten:
            self.anew()
        self.row = here[0] if here else 0

    def anew(self):
        """Start the whole program again. The pages notice it and begin again too."""
        LiveFeed(self.path).db.close()   # T3 may still be building the replacement. Retry here until a full start succeeds.
        os.execv(sys.executable, getattr(sys, "orig_argv", [sys.executable, *sys.argv]))   # Python 3.9 does not keep it

    def scan_blocks(self, chunk=20000, pause=.05):
        """The refused calls of the last 14 days, newest first, in slices and without the lock."""
        db = self.connect()
        try:
            since = now() - 14 * 86400000
            low, high, found, threads = self.seek(since - LATE, db), self.top, 0, {}
            while high > low and found < 40:
                rows = db.execute(f"SELECT {self.FIELDS} FROM {self.ITEMS} WHERE rowid>? AND rowid<=? AND +status IN {BROKEN} ORDER BY rowid DESC",
                                  (max(low, high - chunk), high)).fetchall()
                for key, tid, ty, st, a, b, name, cmd, nonexec, head in rows:
                    result, by, why = outcome(st, nonexec, head)
                    if ty not in KIND or result != "block" or ms(b) < since or found >= 40:
                        continue
                    if tid not in threads:
                        threads[tid] = db.execute(f"SELECT project_id,title FROM {self.P}threads WHERE thread_id=?", (tid,)).fetchone() or (None, "")
                    x, _, w = self.tool(ty, name, cmd)
                    found += 1
                    with self.lock:
                        self.add_block({"t": ms(b), "u": tid, "title": told(threads[tid][1], 120), "project": threads[tid][0],
                                        "x": x, "w": w, "l": self.purpose(ty, name, cmd), "by": by, "r": why})
                high -= chunk
                time.sleep(pause)
        except sqlite3.Error as e:
            print(f"database: {e}; refused calls of the past are missing", file=sys.stderr, flush=True)
        finally:
            db.close()

    def run(self):
        threading.Thread(target=self.scan_blocks, daemon=True).start()
        self.db.close()
        tick, reported = 0, set()
        while True:
            try:
                if self.replaced():
                    self.anew()
                self.round(tick % 3 == 0)
            except Exception as e:
                self.trouble = str(e) or type(e).__name__
                key = type(e), self.trouble
                if key not in reported:
                    reported.add(key)
                    if isinstance(e, sqlite3.Error):
                        print(f"database: {e}; retrying", file=sys.stderr, flush=True)
                    else:
                        traceback.print_exc()
                time.sleep(3)
                continue
            tick += 1
            time.sleep(1)

    def round(self, threads=True):
        """What has changed since the last one. Each opens the database anew, because T3 can only clean it up while no other program has it open."""
        with closing(self.connect()) as self.db, self.lock:
            self.db.execute("BEGIN")   # one picture for the whole round: a call that ends just before its turn is not taken for one that T3 has left open
            touched = self.items()
            if threads:
                self.refresh_threads()
                touched |= {i for i, u in self.units.items() if i not in self.synthetic and u["status"] in ("working", "waiting", "queued")}
            else:
                self.refresh_subagents(False)
            for uid in (touched & self.units.keys()) - self.synthetic.keys():
                self.look(uid)
            self.drop()
            if threads:
                self.refresh_commands()
                self.refresh_handoffs()
            if time.time() - self.slow > 60:
                self.refresh_slow()
            self.last_read, self.trouble = time.monotonic(), ""

    def drop(self):
        """Put away the jobs that T3 leaves open: those of a unit that is gone or has ended, and cards that no longer ask."""
        for key, job in list(self.open.items()):
            status = self.units[job["u"]]["status"] if job["u"] in self.units else ""
            if status not in ("working", "waiting", "queued") or job["k"] == "ask" and status != "waiting":
                self.end(key, now(), "gone")

    def going(self):
        """A function that tells of an open row whether its call goes on or T3 has left it open, by what the server knows now. Ask for it before you read the rows: a call can end meanwhile."""
        with self.lock:
            held, row = self.held(), self.row
            known = {key: "held" if c["j"] in held else "open" for key, c in self.open.items()}
        return lambda rid, key: known.get(key, "open" if rid > row else "gone")

    def unit(self, uid):
        with self.lock:
            if uid in self.synthetic:
                return self.synthetic_unit(uid)
        going, db = self.going(), self.connect()
        try:
            one = lambda ty, order: (db.execute(f"SELECT json_extract(payload_json,'$.text') FROM {self.ITEMS} WHERE thread_id=? AND type=? ORDER BY ordinal {order} LIMIT 1", (uid, ty)).fetchone() or [""])[0]
            recent = []
            for rid, key, _, ty, st, a, b, name, cmd, nonexec, head in db.execute(f"SELECT rowid,{self.FIELDS} FROM {self.ITEMS} WHERE thread_id=? ORDER BY ordinal DESC LIMIT 40", (uid,)):
                if ty in KIND and ty != "user_message" and cmd != PREPARE:
                    x, k, w = self.tool(ty, name, cmd)
                    t0, t1 = ms(a) or ms(b), ms(b)
                    result, by, why = self.call_result(going(rid, key), st, nonexec, head)
                    recent.append({"t": t0, "k": k, "l": self.label(ty, name, cmd)[1], "s": result, "d": t1 - t0, "x": x, "w": w, **({"by": by, "r": why} if by else {})})
            return {"asked": told(one("user_message", "ASC"), 400), "said": told(one("assistant_message", "DESC"), 500), "recent": recent[:24]}
        finally:
            db.close()

    def call_result(self, still, st, nonexec, head):
        if st not in OPEN:
            return outcome(st, nonexec, head)
        return ("block", "user", "") if nonexec else (still, "", "")

    def call(self, still, ty, st, d, updated, nonexec, head):
        """One console entry from the payload of a call. While T3 has it open, `still` says what has become of it."""
        name, given = d.get("toolName"), d.get("input")
        if ty == "dynamic_tool":
            cmd = isinstance(given, dict) and next((given[k] for k in GIVEN if given.get(k)), None)
        else:
            cmd = given if ty == "command_execution" else None
        a = {"command_execution": d.get("description"), "dynamic_tool": name, "file_change": d.get("fileName"),
             "web_search": (d.get("patterns") or [""])[0]}.get(ty, d.get("title"))
        x, _, w = self.tool(ty, name, cmd and str(cmd))
        if ty == "file_change":
            given, out = d.get("fileName"), d.get("diffStr") or d.get("newStr")
        elif ty == "file_search":
            given, out = d.get("pattern"), d.get("results")
        elif ty == "web_search":
            given, out = d.get("patterns"), d.get("results")
        elif ty == "subagent":
            given, out = d.get("prompt"), d.get("result")
        else:
            out = d.get("output")
        if isinstance(given, dict):
            given = "\n".join(f"{k}: {as_text(v)}" for k, v in given.items() if v not in (None, "", [], {}))
        elif x == "console" and cmd:
            given = bare(str(cmd))
        t0 = ms(d.get("startedAt")) or ms(updated)
        result, by, why = self.call_result(still, st, nonexec, head)
        t1 = ms(d.get("completedAt")) or (now() if result in ("open", "held") else ms(updated))
        given, cut_in = shown(as_text(given), 800)
        given += "…" * cut_in
        out, cut_out = shown("" if st in OPEN else as_text(out), 4000, x == "console")
        return {"t": t0, "d": max(0, t1 - t0), "x": x, "w": w, "l": self.label(ty, a, cmd and str(cmd))[1], "s": result, "in": given, "out": out,
                "cut": cut_in or cut_out, "code": d.get("exitCode"), **({"by": by, "r": why} if by else {})}

    def console(self, ids, n=6):
        with self.lock:
            ids, n = self.asked_ids(ids, n)
            synth = {uid: self.synthetic_console(uid, n) for uid in ids if uid in self.synthetic}
        going, db, out = self.going(), self.connect(), dict(synth)
        try:
            for uid in ids:
                if uid in synth:
                    continue
                rows = db.execute(f"SELECT rowid,turn_item_id,type,status,payload_json,updated_at,{self.FAILED} FROM {self.ITEMS} WHERE thread_id=? AND +type IN ({','.join('?' * len(CALLS))}) "
                                  "ORDER BY ordinal DESC LIMIT ?", (uid, *CALLS, n)).fetchall()
                calls = [(going(rid, key), ty, st, json.loads(d), at, nonexec, head) for rid, key, ty, st, d, at, nonexec, head in reversed(rows)]
                out[uid] = [self.call(*c) for c in calls if c[3].get("input") != PREPARE]
        finally:
            db.close()
        return out

    def days(self):
        db = self.connect()
        try:
            return [{"day": d, "runs": n} for d, n in db.execute(f"SELECT date(requested_at,'localtime') d,count(*) FROM {self.P}runs GROUP BY d ORDER BY d DESC LIMIT 30")]
        finally:
            db.close()

    def history(self, day):
        read, out = self.cache.get(day, (0, None))
        if now() - read < 540000:   # kept for nine minutes only, because what you delete in T3 leaves the replays too. The page keeps its copy for another minute
            return out
        a, end = midnights(day)
        b, over = min(now(), end), end < now() - 60000   # set before the reading, which can last past midnight
        db, units, order, events = self.connect(), {}, [], []
        try:
            def index(tid):
                if tid not in units:
                    r = db.execute(self.THREAD.replace("{P}", self.P) + "WHERE thread_id=? AND deleted_at IS NULL", (tid,)).fetchone()
                    units[tid] = len(order) if r else None
                    if r:
                        order.append(self.unit_row(r))
                return units[tid]
            lo, more, in_day = self.seek(a - LATE, db), True, "updated_at>=? AND updated_at<?"
            asked, known, loose = {}, {}, {}
            unborn = {run for run, in db.execute(f"SELECT run_id FROM {self.P}runs WHERE {self.UNBORN}")}
            while more:   # block by block, up to one that T3 wrote after the day: there every row of a run has a later time. After it only the rows without a run are read, because T3 can import a conversation of that day much later
                hi, earliest = db.execute("SELECT max(row),min(CASE WHEN run_id IS NOT NULL THEN updated_at END) FROM "
                                          f"(SELECT rowid AS row,run_id,updated_at FROM {self.ITEMS} WHERE rowid>? ORDER BY rowid LIMIT 8000)", (lo,)).fetchone()
                more = hi and not (earliest and earliest >= iso(b))
                where, upto = (f"rowid<=? AND ({in_day} OR type='approval_request')", (hi,)) if more else (f"run_id IS NULL AND {in_day}", ())
                for tid, run, ty, st, at, tool, nonexec, head, ask, cmd in db.execute(
                        f"SELECT thread_id,run_id,type,status,updated_at,CASE type WHEN 'dynamic_tool' THEN json_extract(payload_json,'$.toolName') END,{self.FAILED},"
                        "CASE type WHEN 'approval_request' THEN json_array(json_extract(payload_json,'$.requestId'),json_extract(payload_json,'$.fullAccessOverride')) END,"
                        "CASE WHEN type='command_execution' AND ordinal<1000009 THEN json_extract(payload_json,'$.input') END "   # T3 counts a thread's items from 1000001
                        f"FROM {self.ITEMS} WHERE rowid>? AND {where} ORDER BY rowid", (lo, *upto, iso(a), iso(b))):
                    if ask:
                        request, override = json.loads(ask)
                        asked[request] = asker(override)
                    t = ms(at)
                    if ty in KIND and st not in OPEN and cmd != PREPARE and run not in unborn and a <= t < b and (n := index(tid)) is not None:
                        if (ty, tool) not in known:
                            known[ty, tool] = instrument(ty, tool)[:2]
                        x, kind = known[ty, tool]
                        result, *no = outcome(st, nonexec, head)
                        events.append([t, n, kind, result, x] + (no if result == "block" else []))
                        if run is None:
                            loose.setdefault(tid, []).append((t, kind))
                lo = hi
            runs, day_span = {}, (iso(b), iso(a))
            for sql in (f"SELECT thread_id,coalesce(json_extract(payload_json,'$.startedAt'),requested_at),completed_at,status FROM {self.P}runs WHERE requested_at<? AND (completed_at>=? OR completed_at IS NULL) "
                        f"AND NOT {self.UNBORN}",
                        f"SELECT child_thread_id,started_at,completed_at,status FROM {self.P}subagents WHERE started_at<? AND (completed_at>=? OR completed_at IS NULL) "
                        f"AND child_thread_id NOT IN (SELECT thread_id FROM {self.P}runs)"):   # one with runs of its own is described by those
                for tid, s, e, st in db.execute(sql, day_span):
                    if ms(s) < b:
                        runs.setdefault(tid, []).append((ms(s), ms(e), RUN.get(st, "stopped")))
            for tid, did in loose.items():   # T3 can forget the earlier calls of a subagent that the agent program started itself, and an imported conversation has no times of work at all. What was done tells it instead
                first, spans = min((s for s, *_ in runs.get(tid, ())), default=b), []
                did = [*sorted((x for x in did if x[0] < first), key=lambda x: x[0]), (first, "order")]
                for (t, kind), (after, then) in zip(did, did[1:]):
                    if not spans or spans[-1][1] < t:
                        spans.append([t, t, "done"])
                    if after - t < REST or kind != "say" and then != "order":
                        spans[-1][1] = after
                runs[tid] = spans + runs.get(tid, [])
            waits = {}
            for request, tid, kind, created, ended, st in db.execute(   # a thread that was put away waits no longer
                    f"SELECT q.runtime_request_id,q.thread_id,q.kind,q.created_at,coalesce(q.resolved_at,t.archived_at),q.status FROM {self.P}runtime_requests q JOIN {self.P}threads t USING(thread_id) "
                    "WHERE q.created_at<? AND q.kind!='auth_refresh' AND (coalesce(q.resolved_at,t.archived_at)>=? OR q.status='pending' AND t.archived_at IS NULL) ORDER BY q.created_at", day_span):
                t0, t1, spans = ms(created), ms(ended), waits.setdefault(tid, [])
                if spans and (spans[-1][1] is None or t0 <= spans[-1][1]):
                    spans[-1][1] = None if t1 is None or spans[-1][1] is None else max(t1, spans[-1][1])
                else:
                    spans.append([t0, t1, "agent" if kind == "user_input" else asked.get(request, "t3")])
            for tid in {**runs, **waits}:
                spans, before = runs.get(tid, []), "done"
                if tid in waits:
                    last = db.execute(f"SELECT status FROM {self.P}runs WHERE thread_id=? AND completed_at<? ORDER BY ordinal DESC LIMIT 1", (tid, iso(a))).fetchone()
                    before = RUN.get(last[0], "stopped") if last else before
                if (n := index(tid)) is not None:
                    events += [[t, n, "status", *what] for t, *what in timeline(run_events(spans, a, b), waits.get(tid, ()), a, b, before)]
        finally:
            db.close()
        events.sort(key=lambda e: e[0])
        out = {"day": day, "from": a, "to": b, "units": order, "events": events}
        if over:
            self.cache[day] = now(), out
            while len(self.cache) > 2:
                self.cache.popitem(last=False)
        return out
