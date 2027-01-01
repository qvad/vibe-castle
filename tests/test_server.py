"""Run with: python3 -m unittest discover -s tests -p 'test_*.py'"""
import gzip, io, itertools, json, os, re, shutil, signal, socket, sqlite3, subprocess, sys, tempfile, threading, time, unittest, urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import instruments as ins
import server
from demo import DemoFeed, DemoMachine
from feed import ALLOW, bare, clean, iso, midnights, ms, now, program
from machine import gpu
from live import PREPARE, LiveFeed, answer, ask_of, outcome, provider, run_events, timeline, tool_kind

P = "orchestration_v2_projection_"
SCHEMA = f"""
CREATE TABLE {P}threads(thread_id,project_id,title,created_at,updated_at,archived_at,deleted_at,payload_json,provider_instance_id,runtime_mode DEFAULT 'approval-required',
    active_provider_thread_id AS (json_extract(payload_json,'$.activeProviderThreadId')));   -- a computed column has no place in VALUES
CREATE TABLE {P}runs(run_id,thread_id,ordinal,status,requested_at,completed_at,payload_json);
CREATE TABLE {P}subagents(child_thread_id,status,started_at,completed_at);
CREATE TABLE {P}runtime_requests(runtime_request_id,thread_id,kind,status,created_at,resolved_at,payload_json,provider_turn_id AS (json_extract(payload_json,'$.providerTurnId')));
CREATE TABLE {P}provider_turns(thread_id,provider_thread_id,payload_json);
CREATE TABLE {P}provider_threads(provider_thread_id,thread_id,payload_json);
CREATE TABLE {P}messages(thread_id,role,updated_at,payload_json);
CREATE TABLE {P}thread_item_counts(thread_id,item_count);
CREATE TABLE {P}turn_items(turn_item_id TEXT PRIMARY KEY,thread_id,ordinal,type,status,updated_at,payload_json,run_id AS (json_extract(payload_json,'$.runId')),
    provider_turn_id AS (json_extract(payload_json,'$.providerTurnId')));
CREATE TABLE projection_projects(project_id,title,deleted_at);
CREATE TABLE scheduled_tasks(title,enabled,next_run_at);
"""


class Labels(unittest.TestCase):
    def test_a_raw_command_shows_only_its_program(self):
        for cmd, want in {
            "/usr/bin/zsh -lc 'cd /srv && TOKEN=abc123 curl -H \"Authorization: Bearer xyz\" https://x.test'": "curl",
            "git commit -m 'secret plan'": "git commit", "sudo systemctl restart caddy": "systemctl restart",
            "PASSWORD='p w' API_KEY=k python3 run.py --key k": "python3 run.py", "timeout 30 /opt/bin/tool --token=t": "tool", "": "a command", "for f in a b; do cat $f; done": "shell script", "exec node x.js": "node x.js",
        }.items():
            self.assertEqual(program(cmd), want)

    def test_the_shell_around_a_command_is_left_out(self):
        for cmd, want in (("/bin/bash -lc 'touch wiped.txt'", "touch wiped.txt"), ("/usr/bin/zsh -lc \"rg -n 'a b' src\"", "rg -n 'a b' src"), ("bash -c ls", "ls"), ("bash -lc 'cut off in the mid", "cut off in the mid"),
                          ("bash run.sh -c x", "bash run.sh -c x"), ("bash -c 'echo $0' name", "bash -c 'echo $0' name"), ("ls -c", "ls -c"), ("", "")):
            self.assertEqual(bare(cmd), want)

    def test_long_keys_are_cut_out_of_text(self):
        self.assertEqual(clean("Use sk4f8a9b2c7d6e5f4a3b2c1d0e now"), "Use … now")
        self.assertEqual(clean("Internationalization of documentation"), "Internationalization of documentation")

    def test_text_that_is_cut_says_so(self):
        self.assertEqual(clean("Run every test", 14), "Run every test")
        self.assertEqual(clean("Run every test", 11), "Run every…")

    def test_tools_and_providers(self):
        self.assertEqual([tool_kind(x) for x in ("Read", "WebSearch", "mcp__a__recall")], ["read", "search", "tool"])
        self.assertEqual([provider(*x) for x in (("claudeAgent", "claude-opus-5-6"), ("antigravity", "gemini-4-neon-high"), ("antigravity", "claude-opus-5-5-high"), ("codex", "gpt-5.6"),
                                                   ("opencode", "ollama/qwen3-coder"), ("opencode", "llama.cpp/qwen3-coder"), ("ollama", "glm-5.3:cloud"), ("opencode", "opencode/flint-free"), ("claudeAgent", "local-ai"), ("grok", "default"), ("cursor", "grok-4.5"))],
                         ["claude", "gemini", "claude", "codex", "local", "local", "other", "other", "claude", "grok", "grok"])


class Anew(Exception):
    """The program starts again."""


class Live(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        start = mock.patch("live.os.execv", side_effect=Anew)   # the real one would start the tests again
        start.start(); self.addCleanup(start.stop)
        self.home = Path(self.dir.name) / "userdata"
        self.home.mkdir()
        self.path = self.home / "statev2.sqlite"
        self.db = sqlite3.connect(self.path)
        self.db.executescript(SCHEMA)
        t = iso(now() - 60000)
        self.x("INSERT INTO projection_projects VALUES('p','harbor',NULL)")
        for tid, parent in (("a", None), ("b", '"a"')):
            self.x(f"INSERT INTO {P}threads VALUES(?,'p',?,?,?,NULL,NULL,?,'claudeAgent','approval-required')", tid, f"Task {tid}", t, t,
                   '{"modelSelection":{"model":"claude-opus-5-6"},"lineage":{"parentThreadId":%s,"relationshipToParent":"subagent"}}' % (parent or "null"))
        self.run_row("r", "a", 1, "running", t)
        self.x(f"INSERT INTO {P}subagents VALUES('b','running',?,NULL)", t)
        self.item("i0", "a", "completed", "Old job")
        self.start()

    def tearDown(self):
        self.home.chmod(0o755); self.db.close()

    def late(self):
        """A server that starts now."""
        feed = LiveFeed(str(self.path))
        self.addCleanup(lambda: feed.db.close())
        return feed

    def start(self):
        self.feed = self.late()
        self.cursor = self.feed.seq

    def x(self, sql, *a):
        self.db.execute(sql, a); self.db.commit()

    def run_row(self, key, tid, n, status, asked, ended=None, **payload):
        self.x(f"INSERT INTO {P}runs VALUES(?,?,?,?,?,?,?)", key, tid, n, status, asked, ended, json.dumps({"startedAt": asked, **payload}))

    def item(self, key, tid, status, label, ty="command_execution"):
        t = iso(now())
        self.x(f"INSERT INTO {P}turn_items VALUES(?,?,1,?,?,?,json_object('description',?,'title',?,'startedAt',?,'completedAt',?))", key, tid, ty, status, t, label, label, t, None if status == "running" else t)

    def tick(self):
        """One round of the server, and what it tells."""
        self.feed.db.close()
        self.feed.round()
        self.feed.db = self.feed.connect()   # for the steps that a test takes itself
        new = self.feed.events(self.cursor)
        self.cursor = new["cursor"]
        return [(e["u"], e["k"], e["p"], e["s"], e["l"]) for e in new["events"]]

    def unit(self, uid):
        return next(u for u in self.feed.state()["units"] if u["id"] == uid)

    def test_a_job_from_start_to_failure(self):
        self.assertEqual((self.unit("a")["status"], self.unit("b")["status"], self.unit("b")["parent"]), ("working", "working", "a"))
        self.item("i1", "a", "running", "Run tests")
        self.assertEqual(self.tick(), [("a", "command", "start", "", "Run tests")])
        self.assertEqual(self.unit("a")["job"]["l"], "Run tests")
        self.x(f"UPDATE {P}turn_items SET status='failed' WHERE turn_item_id='i1'")
        self.assertEqual(self.tick(), [("a", "command", "end", "fail", "Run tests")])
        self.assertEqual((self.unit("a")["job"], self.unit("a")["fails"], self.unit("a")["n"]["command"]), (None, 1, 2))

    def test_waiting_for_the_user_and_finishing(self):
        self.x(f"INSERT INTO {P}runtime_requests VALUES('q','a','command','pending',?,NULL,'{{}}')", iso(now()))
        self.assertEqual(self.tick(), [("a", "status", "status", "waiting", "approval: command")])
        self.x(f"DELETE FROM {P}runtime_requests")
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.assertEqual(self.tick(), [("a", "status", "status", "done", "")])

    def turn(self, by, **usage):
        self.x(f"INSERT INTO {P}provider_turns VALUES('a',?,?)", by, json.dumps({"tokenUsage": usage} if usage else {}))

    def context(self):
        self.tick()
        return self.unit("a")["ctx"]

    def test_a_thread_switches_model_and_project(self):
        model = {"model": "gpt-5", "options": [{"id": "effort", "value": "high"}]}
        self.x(f"UPDATE {P}threads SET provider_instance_id='codex',project_id='new',updated_at=?,payload_json=? WHERE thread_id='b'",
               iso(now()), json.dumps({"modelSelection": model}))
        self.tick()
        self.assertEqual([self.unit("b")[k] for k in ("model", "provider", "effort", "parent", "project")], ["gpt-5", "codex", "high", None, "new"])

    def test_the_size_of_the_context(self):
        self.assertIsNone(self.context())
        self.turn("one", usedTokens=147000, maxTokens=1000000, autoCompactThreshold=217000)
        self.assertEqual(self.context(), [147000, 217000, 1000000])
        self.assertEqual(self.feed.events(self.feed.seq)["ctx"], {"a": [147000, 217000, 1000000]})
        self.turn("one")   # a new turn has no count yet
        self.assertEqual(self.context(), [147000, 217000, 1000000])
        self.turn("one", usedTokens=30000, maxTokens=200000)
        self.assertEqual(self.context(), [30000, 200000, 200000])
        self.turn("two")   # another provider goes on with the thread, and it does not tell
        self.assertIsNone(self.context())
        self.assertEqual(self.feed.events(self.feed.seq)["ctx"], {})
        self.turn("two", usedTokens=16179, maxTokens=None)   # T3 does not know how much a model of your own takes
        self.assertEqual(self.context(), [16179, None, None])
        self.turn("two", usedTokens=17000, maxTokens=131072)
        self.assertEqual(self.context(), [17000, 131072, 131072])

    def test_the_size_of_the_context_is_told_only_of_agents_at_work(self):
        self.turn("one", usedTokens=5000, maxTokens=200000)
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.tick()
        self.assertEqual((self.unit("a")["status"], self.unit("a")["ctx"]), ("done", [5000, 200000, 200000]))
        self.assertEqual(self.feed.events(self.feed.seq)["ctx"], {})

    def test_a_locked_database_is_not_a_still_picture(self):
        connect = sqlite3.connect
        self.db.execute("BEGIN EXCLUSIVE")
        try:
            with mock.patch("live.sqlite3.connect", lambda *a, **kw: connect(*a, **{**kw, "timeout": 0})):
                with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                    self.feed.connect().close()
        finally:
            self.db.rollback()
        self.tick()

    def test_old_readings_stop_and_come_back(self):
        f, t = self.feed, time.monotonic()
        with mock.patch("live.time.monotonic", return_value=t + 13):
            with self.assertRaises(sqlite3.OperationalError):
                f.state()
            with self.assertRaises(sqlite3.OperationalError):
                f.events(0)
            self.tick()
            self.assertEqual(f.state()["cursor"], f.events(0)["cursor"])

    def test_the_reader_retries_and_reports_each_error_once(self):
        f, pause = self.feed, mock.Mock(side_effect=[None, None, InterruptedError])
        locked = sqlite3.OperationalError("database is locked")
        with mock.patch.object(f, "scan_blocks"), mock.patch.object(f, "round", side_effect=[ValueError("bad date"), locked, locked]), \
                mock.patch("live.time.sleep", pause), mock.patch("sys.stderr", new_callable=io.StringIO) as log, self.assertRaises(InterruptedError):
            f.run()
        self.assertEqual((log.getvalue().count("Traceback"), log.getvalue().count("ValueError: bad date"), log.getvalue().count("database is locked")), (1, 1, 1))
        with mock.patch("live.time.monotonic", return_value=time.monotonic() + 13):
            with self.assertRaisesRegex(sqlite3.OperationalError, "database is locked"):
                f.events(0)

    def test_the_database_cannot_be_written(self):
        with self.assertRaises(sqlite3.OperationalError):
            self.feed.db.execute(f"DELETE FROM {P}runs")

    def test_a_day_with_many_calls_is_sorted_without_writing_a_file(self):
        """The service may write nowhere, not even to /tmp."""
        self.db.executemany(f"INSERT INTO {P}turn_items VALUES(?,'a',1,'command_execution','completed',?,json_object('input',?))", [(f"n{i}", iso(now()), f"echo {i:0180}") for i in range(9000)])
        self.db.commit()
        start = ("import resource, signal, sys; signal.signal(signal.SIGXFSZ, signal.SIG_IGN); resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0)); "
                 "from live import LiveFeed; print(LiveFeed(sys.argv[1]).state()['totals']['command'])")
        done = subprocess.run([sys.executable, "-B", "-c", start, self.path], cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual((done.stdout.strip(), done.stderr), ("9001", ""))

    def test_a_client_that_is_too_far_behind_is_told_to_start_over(self):
        self.assertTrue(self.feed.events(self.feed.seq + 5)["reset"])

    def test_commands_behind_a_preamble(self):
        for cmd, want in (("exec </dev/null; cd /var/x; python3 -I tools/gen.py --key abc123", "python3 gen.py"), ("exec </dev/null; S=abc cd /x && grep -n 'pass word' a/b.ts", "grep b.ts"),
                          ("cd /x\ncat > notes.md <<'E'\nhello", "cat notes.md"), ("SP=/tmp/a; awk '{print}' x | head", "awk"), ("sys.path.insert(0, 'x')", "script"),
                          ("# read it\nsed -n '1,9p' web/ui.js", "sed ui.js"), ("timeout -k 5 90 git log --all", "git log"), ("KEY=hunter2 curl -H 'Auth: hunter2' https://x/y.json", "curl")):
            self.assertEqual(program(cmd), want)

    def test_a_late_description_replaces_the_label(self):
        f = DemoFeed(); uid = next(iter(f.units)); f.start("k", uid, "command", now(), "a command"); f.relabel("k", "Run unit tests"); f.relabel("k", "")
        self.assertEqual((f.log[-1]["p"], f.log[-1]["l"], f.open["k"]["l"]), ("label", "Run unit tests", "Run unit tests"))

    def test_wait_loops_are_named(self):
        self.assertEqual(program("for i in 1 2; do sleep 20; curl -H 'Key: abc' x; done"), "waiting loop")
        self.assertEqual(program("do sleep 5; done"), "waiting loop")
        self.assertEqual(program("if true; then ls; fi"), "shell script")

    def test_runs_of_a_past_day(self):
        self.assertEqual(run_events([(50, 130, "done")], 100, 200), [(100, "working"), (130, "done")])
        self.assertEqual(run_events([(110, 150, "stopped"), (140, 190, "done")], 100, 200), [(110, "working"), (140, "working"), (190, "done")])
        self.assertEqual(run_events([(110, None, "working"), (120, 250, "done")], 100, 200), [(110, "working"), (120, "working")])
        self.assertEqual(run_events([(50, 100, "done")], 100, 200), [(100, "working"), (100, "done")])   # it ended with the day before
        self.assertEqual(run_events([(110, 110, "failed"), (120, 130, "done"), (130, 140, "stopped")], 100, 200),
                         [(110, "working"), (110, "failed"), (120, "working"), (130, "working"), (140, "stopped")])

    def test_waits_over_the_runs_of_a_past_day(self):
        work, stop = [(100, "working"), (150, "done")], [(100, "working"), (130, "stopped"), (170, "working")]
        for steps, waits, want in (
                (work, [[110, 120, "t3"]], [(100, "working"), (110, "waiting", "t3"), (120, "working"), (150, "done")]),
                (work, [[140, 150, "t3"]], [(100, "working"), (140, "waiting", "t3"), (150, "done")]),            # it ended with its run
                (stop, [[120, 160, "agent"]], [(100, "working"), (120, "waiting", "agent"), (160, "stopped"), (170, "working")]),   # it outlived its run
                (work, [[50, 110, "t3"]], [(100, "waiting", "t3"), (110, "working"), (150, "done")]),               # asked the day before
                ([], [[50, 110, "agent"]], [(100, "waiting", "agent"), (110, "failed")]),
                (work, [[140, None, "agent"]], [(100, "working"), (140, "waiting", "agent")]), (work, [[140, 300, "agent"]], [(100, "working"), (140, "waiting", "agent")]),
                (work, [[20, 90, "t3"], [210, None, "t3"]], work)):
            self.assertEqual(sorted((tuple(e) for e in timeline(steps, waits, 100, 200, "failed")), key=lambda e: e[0]), want)

    def put(self, key, ty, status, call=None, **payload):
        """An item. `call` is the id that the agent program gave the call."""
        t = iso(now())
        if call:
            payload["nativeItemRef"] = {"nativeId": call}
        data = {"id": key, "startedAt": t, "completedAt": None if status in ("running", "waiting") else t, **payload}
        n = self.db.execute(f"SELECT count(*)+2 FROM {P}turn_items").fetchone()[0]
        self.x(f"INSERT INTO {P}turn_items VALUES(?,'a',?,?,?,?,?) ON CONFLICT DO UPDATE SET status=excluded.status,updated_at=excluded.updated_at,payload_json=excluded.payload_json",
               key, n, ty, status, t, json.dumps(data))

    def request(self, key="q1", call=None, kind="command", t=None, **payload):
        """A request that waits for your answer. `call` is the id that the agent program gave it."""
        if call:
            payload["nativeRequestRef"] = {"nativeId": call}
        self.x(f"INSERT INTO {P}runtime_requests VALUES(?,'a',?,'pending',?,NULL,?)", key, kind, iso(t or now()), json.dumps(payload))

    def decide(self, decision, key="q1"):
        self.x(f"UPDATE {P}runtime_requests SET status='resolved',resolved_at=?,payload_json=json_set(payload_json,'$.decision',?) WHERE runtime_request_id=?", iso(now()), decision, key)

    def states(self, n):
        """The states of the last calls, as the console, the page of the agent and a server that starts now tell them: they must agree."""
        late = self.late()
        views = [[c["s"] for c in x] for f in (self.feed, late) for x in (f.console(["a"], n)["a"], f.unit("a")["recent"][:n][::-1])]
        self.assertEqual(views, views[:1] * 4)
        self.assertEqual(self.feed.commands().keys(), late.commands().keys())
        self.assertEqual([c["w"] for c in self.feed.commands().get("a", [])], [c["w"] for c in late.commands().get("a", [])])
        return views[0]

    def test_an_ask_from_request_row_to_answer(self):
        self.request()
        self.tick()
        ask = self.unit("a")["ask"]
        self.assertEqual((self.unit("a")["status"], ask["by"], ask["kind"], ask["cmd"], self.unit("a")["mode"]), ("waiting", "t3", "command", "", "ask"))
        self.put("q-item", "approval_request", "waiting", requestId="q1", requestKind="command", reason="Removes files",
                 prompt='{"command": "rm -rf build --token=abc123"}')
        self.tick()
        ask = self.unit("a")["ask"]
        self.assertEqual((ask["by"], ask["l"], ask["cmd"], ask["r"], ask["options"]), ("t3", "rm -rf build --token=•••", "rm -rf build --token=•••", "Removes files", ALLOW))
        self.assertEqual(self.feed.log[-1]["ask"], ask)
        self.x(f"UPDATE {P}runtime_requests SET status='resolved',resolved_at=?,payload_json=?", iso(now()), '{"decision":"decline"}')
        self.put("q-item", "approval_request", "completed", requestId="q1")
        self.assertIn(("a", "status", "status", "working", "refused"), self.tick())
        self.assertIsNone(self.unit("a")["ask"])

    def test_restart_waits_for_a_complete_database(self):
        opened, connect = [], sqlite3.connect
        def track(*args, **kw):
            opened.append(connect(*args, **kw))
            return opened[-1]

        empty = self.home / "empty"
        empty.touch()
        with mock.patch("live.os.execv") as restart, mock.patch("live.sqlite3.connect", track):
            with mock.patch.object(self.feed, "path", str(empty)), self.assertRaises(sqlite3.Error):
                self.feed.anew()
            restart.assert_not_called()
            self.feed.anew()
            restart.assert_called_once()
        self.assertEqual(len(opened), 2)
        for db in opened:
            with self.assertRaises(sqlite3.ProgrammingError):
                db.execute("SELECT 1")

    def test_refused_status_replaces_the_held_job(self):
        self.put("other", "command_execution", "running", "c0", input="make test")
        self.put("held", "command_execution", "running", "c1", input="npm publish")
        self.request(call="c1")
        self.tick()
        self.decide("decline")
        self.tick()
        self.assertEqual(self.feed.log[-1]["job"], self.unit("a")["job"])
        self.assertEqual(self.feed.log[-1]["job"]["w"], "make test")
        self.put("other", "command_execution", "completed", "c0", input="make test")
        self.put("next", "command_execution", "running", "c2", input="make install")
        self.request("q2", "c2")
        self.tick()
        self.decide("cancel", "q2")
        self.tick()
        self.assertIsNone(self.feed.log[-1]["job"])

    def test_native_refusal_between_reads_and_at_start(self):
        for key, decision in (("one", "decline"), ("two", "cancel")):
            self.put(key, "command_execution", "running", input="npm publish", nativeItemRef={"nativeId": key})
            self.x(f"INSERT INTO {P}runtime_requests VALUES(?,'a','command','resolved',?,?,?)", key, iso(now()), iso(now()),
                   json.dumps({"decision": decision, "nativeRequestRef": {"nativeId": key}}))
        self.put("other", "command_execution", "running", input="make", nativeItemRef={"nativeId": "one"})
        self.x(f"UPDATE {P}turn_items SET thread_id='b' WHERE turn_item_id='other'")
        self.tick()
        for f in (self.feed, self.late()):
            self.assertEqual(set(f.commands()), {"b"})
            self.assertNotIn("a", f.newest())
            self.assertEqual(f.state()["totals"]["blocks"], 0)
        self.x(f"UPDATE {P}threads SET archived_at=? WHERE thread_id='a'", iso(now()))
        self.tick()
        self.x(f"UPDATE {P}threads SET archived_at=NULL,updated_at=? WHERE thread_id='a'", iso(now()))
        self.tick()
        self.assertNotIn("a", self.feed.commands())
        self.put("one", "command_execution", "cancelled", input="npm publish", nativeItemRef={"nativeId": "one"})
        self.tick()
        self.tick()
        self.assertEqual((self.unit("a")["blocks"], self.feed.state()["totals"]["blocks"]), (1, 1))

    def test_a_request_that_names_no_call_holds_nothing(self):
        for i, cmd in enumerate(("make test", "npm publish")):
            self.put(cmd, "command_execution", "running", f"c{i}", input=cmd)
        self.put("edit", "file_change", "running", "c2", fileName="a.txt")
        self.request()
        self.request("q2", "elsewhere", "file-change")
        self.tick()
        self.assertEqual((self.unit("a")["status"], self.states(3)), ("waiting", ["open"] * 3))
        self.put("ask", "approval_request", "waiting", requestId="q1", requestKind="command", prompt="npm publish")   # its text can come later
        self.tick()
        self.assertEqual(self.states(3), ["open", "held", "open"])

    def test_a_request_with_an_id_of_its_own(self):
        """OpenCode, Copilot and Pi do not name the call. Then the whole text tells which command waits, and only T3 shows how a refused one ended."""
        long, secret = "echo " + "x" * 500, "TOKEN=one deploy"
        for i, cmd in enumerate(("make", "npm publish", "make", long + "1", long + "2", secret, "TOKEN=two deploy", "sh -c 'npm publish'", "sh -c ''")):   # the same command in a shell is another command
            self.put(f"n{i}", "command_execution", "running", f"c{i}", input=cmd)
        for i, cmd in enumerate(("npm publish", long + "1", "make", secret, "")):   # the last one does not tell its command
            self.request(f"q{i}", f"own{i}")
            self.put(f"ask{i}", "approval_request", "waiting", f"own{i}", requestId=f"q{i}", requestKind="command", prompt=cmd)
        self.tick()
        self.assertEqual(self.states(9), ["open", "held", "held", "held", "open", "held", "open", "open", "open"])
        self.put("n9", "command_execution", "running", "c9", input="make", startedAt=iso(now() + 1000))   # it began after the request
        self.decide("decline", "q0")
        self.put("n1", "command_execution", "failed", "c1", input="npm publish", toolNonExecutionKind="permission-rule", output="Error: No.")
        self.tick()
        self.assertEqual(self.states(10), ["open", "block", "held", "held", "open", "held", "open", "open", "open", "open"])
        self.assertEqual((self.unit("a")["blocks"], [(b["w"], b["by"]) for b in self.feed.recent]), (1, [("npm publish", "rule")]))

    def test_both_views_tell_held_and_refused_calls(self):
        self.put("run", "command_execution", "running", "c", input="git status")
        for i, cmd in enumerate(("make test", "npm publish")):
            self.put(cmd, "command_execution", "running", f"c{i}", input=cmd)
            self.request(f"q{i}", f"c{i}", t=now() + i)
        self.tick()
        self.assertEqual(self.states(4), ["ok", "open", "held", "held"])
        self.decide("decline", "q1")
        self.tick()
        self.assertEqual(self.states(4), ["ok", "open", "held", "block"])
        for call in (self.feed.console(["a"])["a"][-1], self.feed.unit("a")["recent"][0]):
            self.assertEqual((call["by"], call["r"]), ("user", ""))
        self.assertEqual(self.unit("a")["status"], "waiting")
        self.assertEqual(self.unit("a")["blocks"], 0)
        self.x(f"UPDATE {P}threads SET archived_at=? WHERE thread_id='a'", iso(now()))
        self.tick()
        self.assertNotIn("a", self.feed.asked)
        self.assertNotIn("a", self.feed.waiting)
        self.assertNotIn("a", self.feed.commands())

    def test_question_holds_only_the_question_tool(self):
        self.put("ask", "dynamic_tool", "running", "c0", toolName="AskUserQuestion")
        self.put("shell", "command_execution", "running", "c1", input="make test")
        self.request(call="c0", kind="user_input")
        self.tick()
        self.assertEqual(self.states(2), ["held", "open"])
        self.assertEqual([c["w"] for c in self.unit("a")["cmds"]], ["make test"])

    def test_a_request_holds_the_call_that_it_names(self):
        """By its own id or by that of the item that asks: Codex gives its second request for a command an id of its own."""
        for i, (ty, more) in enumerate((("file_change", {"fileName": "a.txt"}), ("file_change", {"fileName": "b.txt"}), ("dynamic_tool", {"toolName": "Read"}), ("dynamic_tool", {"toolName": "Inspect"}),
                                        ("command_execution", {"input": "make"}), ("command_execution", {"input": "make"}))):
            self.put(f"n{i}", ty, "running", f"c{i}", **more)
        self.request("q1", "c0", "file-change")
        self.request("q2", "c3", "unknown")
        self.request("q3", "own")
        self.put("ask", "approval_request", "waiting", "c4", requestId="q3", requestKind="command", prompt="make")
        self.tick()
        self.assertEqual(self.states(6), ["held", "open", "open", "held", "held", "open"])
        for key, decision in (("q1", "decline"), ("q2", "accept"), ("q3", "cancel")):
            self.decide(decision, key)
        self.tick()
        self.assertEqual(self.states(6), ["block", "open", "open", "open", "block", "open"])
        for i, (ty, more) in ((0, ("file_change", {"fileName": "a.txt"})), (4, ("command_execution", {"input": "make"}))):
            self.put(f"n{i}", ty, "cancelled", f"c{i}", **more)
        self.tick()
        self.assertEqual(self.states(6), ["block", "open", "open", "open", "block", "open"])
        self.assertEqual([f.state()["totals"]["blocks"] for f in (self.feed, self.late())], [2, 2])

    def test_answers_and_ends_in_one_reading(self):
        """What has happened to another call since the last reading changes nothing for a call that waits."""
        for i, cmd in enumerate(("make test", "npm publish")):
            self.put(f"n{i}", "command_execution", "running", f"c{i}", input=cmd)
            self.request(f"q{i}", f"c{i}", t=now() + i)
        self.tick()
        self.decide("decline", "q1")
        self.put("n1", "command_execution", "cancelled", "c1", input="npm publish")
        self.tick()
        self.assertEqual((self.unit("a")["status"], self.states(2)), ("waiting", ["held", "block"]))
        self.decide("accept", "q0")
        self.tick()
        self.assertEqual((self.states(2), [c["w"] for c in self.unit("a")["cmds"]], self.unit("a")["job"]["w"]), (["open", "block"], ["make test"], "make test"))
        self.put("n2", "command_execution", "running", "c2", input="npm publish")
        self.request("q2", "c2")
        self.tick()
        self.decide("decline", "q2")
        self.put("n0", "command_execution", "completed", "c0", input="make test")
        self.tick()
        self.assertEqual((self.states(3), self.unit("a")["job"], self.feed.log[-1]["job"]), (["ok", "block", "block"], None, None))
        self.assertEqual((self.unit("a")["status"], self.unit("a")["blocks"]), ("working", 1))

    def test_a_refusal_between_two_readings(self):
        """The commands were shown already, and nobody has seen that two of them waited."""
        for i, cmd in enumerate(("make test", "npm publish", "make install")):
            self.put(f"n{i}", "command_execution", "running", f"c{i}", input=cmd)
        self.tick()
        for i in (1, 2):
            self.request(f"q{i}", f"c{i}")
            self.decide("decline", f"q{i}")
        self.assertEqual(self.tick(), [("a", "status", "status", "working", "refused")])
        self.assertEqual((self.feed.log[-1]["job"]["w"], [c["w"] for c in self.unit("a")["cmds"]], self.states(3)), ("make test", ["make test"], ["open", "block", "block"]))
        self.assertEqual(self.tick(), [])

    def test_a_request_counts_for_its_own_turn(self):
        for i in range(3):   # a program can count its calls anew in each turn
            self.put(f"n{i}", "command_execution", "running", "c0", input="make", providerTurnId=f"t{i}")
        self.request(call="c0", providerTurnId="t0")
        for i in (1, 3):   # these do not name the call, and in the last turn no such command runs
            self.request(f"q{i + 1}", f"own{i}", providerTurnId=f"t{i}")
            self.put(f"ask{i}", "approval_request", "waiting", f"own{i}", requestId=f"q{i + 1}", requestKind="command", prompt="make", providerTurnId=f"t{i}")
        self.tick()
        self.assertEqual(self.states(3), ["held", "held", "open"])
        self.decide("decline")
        self.tick()
        self.assertEqual(self.states(3), ["block", "held", "open"])

    def test_what_counts_as_your_refusal(self):
        """With "cancel" T3 also stops the turn, and it can store the call as interrupted. A call that was only stopped is no refusal, and one that has run was not refused: Codex can ask for more rights when a command has failed."""
        for i in range(4):
            self.put(f"n{i}", "command_execution", "running", f"c{i}", input="npm publish")
        self.request(call="c0")
        self.tick()
        self.decide("cancel")
        self.put("n0", "command_execution", "interrupted", "c0", input="npm publish")
        self.put("n1", "command_execution", "interrupted", "c1", input="npm publish", toolNonExecutionKind="user-rejected")
        self.put("n2", "command_execution", "interrupted", "c2", input="npm publish")
        self.request("q2", "c3")
        self.decide("decline", "q2")
        self.put("n3", "command_execution", "completed", "c3", input="npm publish")
        self.tick()
        self.assertEqual((self.states(4), self.unit("a")["blocks"], self.unit("a")["fails"]), (["block", "stop", "stop", "ok"], 1, 0))
        self.assertEqual([(b["w"], b["by"]) for b in self.feed.recent], [("npm publish", "user")])

    def test_active_provider_before_its_first_turn(self):
        self.turn("old", usedTokens=100, maxTokens=200)
        self.assertEqual(self.context(), [100, 200, 200])
        self.x(f"UPDATE {P}threads SET payload_json=json_set(payload_json,'$.activeProviderThreadId','new') WHERE thread_id='a'")
        self.assertIsNone(self.context())
        self.turn("new", usedTokens=300)
        self.turn("old", usedTokens=500, maxTokens=600)
        self.assertEqual(self.context(), [300, None, None])

    def test_a_refused_command_does_not_start_again(self):
        self.put("other", "command_execution", "running", "c0", input="make test")
        self.put("held", "command_execution", "running", "c1", input="npm publish")
        self.request(call="c1")
        self.tick()
        self.decide("decline")
        self.assertEqual(self.tick(), [("a", "status", "status", "working", "refused")])
        self.assertEqual(self.tick(), [])
        self.assertEqual([c["w"] for c in self.unit("a")["cmds"]], ["make test"])
        self.assertEqual(self.unit("a")["job"]["w"], "make test")
        self.put("held", "command_execution", "cancelled", "c1", input="npm publish", toolNonExecutionKind="declined")
        self.assertEqual(self.tick(), [("a", "command", "end", "block", "npm publish")])

    def test_declining_an_edit_leaves_a_command_alone(self):
        self.put("other", "command_execution", "running", input="make test")
        self.x(f"INSERT INTO {P}runtime_requests VALUES('q1','a','file-change','pending',?,NULL,'{{}}')", iso(now()))
        self.tick()
        self.x(f"UPDATE {P}runtime_requests SET status='resolved',payload_json=?", '{"decision":"decline"}')
        self.assertEqual(self.tick(), [("a", "status", "status", "working", "refused")])
        self.assertEqual(self.unit("a")["cmds"][0]["w"], "make test")

    def test_a_command_goes_on_after_the_answer(self):
        self.put("c1", "command_execution", "running", input="npm run build")   # T3 records the call first, then the request for it
        self.request()
        self.put("q-item", "approval_request", "waiting", requestId="q1", requestKind="command", prompt="npm run build")
        self.tick()
        self.assertEqual(self.unit("a")["status"], "waiting")
        self.x(f"UPDATE {P}runtime_requests SET status='resolved',resolved_at=?,payload_json=?", iso(now()), '{"decision":"accept"}')
        self.put("q-item", "approval_request", "completed", requestId="q1", requestKind="command", prompt="npm run build")
        self.assertEqual(self.tick(), [("a", "status", "status", "working", "allowed")])
        self.assertEqual((self.feed.log[-1]["job"]["w"], self.feed.log[-1]["job"]), ("npm run", self.unit("a")["job"]))

    def test_each_pending_request_holds_its_own_command(self):
        for i, cmd in enumerate(("npm test", "make test", "git push")):
            self.put(f"c{i}", "command_execution", "running", f"c{i}", input=cmd)
            self.request(f"q{i}", f"c{i}", t=now() + i)
            self.put(f"ask{i}", "approval_request", "waiting", requestId=f"q{i}", requestKind="command", prompt=cmd)
        self.tick()
        self.assertNotIn("cmds", self.unit("a"))
        self.assertEqual(self.late().commands(), {})
        self.decide("accept")
        self.tick()
        self.assertEqual((self.unit("a")["status"], self.unit("a")["ask"]["cmd"]), ("waiting", "npm test"))
        self.assertEqual([c["w"] for c in self.unit("a")["cmds"]], ["make test"])
        self.decide("decline", "q2")
        self.tick()
        self.assertEqual([c["w"] for c in self.unit("a")["cmds"]], ["make test"])

    def test_commands_have_numbers_and_only_the_call_in_question_waits(self):
        f = self.feed
        self.assertEqual([e["j"] for e in f.log], [1, 1])   # the backlog
        self.assertEqual(f.events(0)["cmds"], {})
        t = now() - 5000
        for n, cmd in enumerate(["npm run build", "npm run test", "npm run check"]):
            self.put(f"c{n}", "command_execution", "running", input=cmd, startedAt=iso(t + n))
        self.request()
        self.put("q-item", "approval_request", "waiting", requestId="q1", requestKind="command", prompt="npm run test")
        self.tick()
        self.assertEqual([c["j"] for c in self.unit("a")["cmds"]], [2, 4])
        self.assertEqual(self.unit("a")["job"]["j"], 4)
        self.x(f"UPDATE {P}runtime_requests SET status='resolved',payload_json=?", '{"decision":"accept"}')
        self.tick()
        self.assertEqual((f.log[-1]["p"], f.log[-1]["job"]["j"], [c["j"] for c in self.unit("a")["cmds"]]), ("status", 4, [2, 3, 4]))
        self.put("c0", "command_execution", "running", input="npm run build", description="Build")
        self.tick()
        self.assertEqual((f.log[-1]["p"], f.log[-1]["j"]), ("label", 2))
        self.assertEqual(f.events(f.seq)["cmds"]["a"], self.unit("a")["cmds"])
        self.assertEqual(self.unit("a")["cmds"][0], {"j": 2, "l": "Build", "w": "npm run", "t": t})
        self.x(f"UPDATE {P}turn_items SET status='completed'")
        self.tick()
        self.assertEqual([e["j"] for e in f.log if e["p"] == "end"], [1, 2, 3, 4])
        self.assertNotIn("cmds", self.unit("a"))
        self.assertEqual(f.events(f.seq)["cmds"], {})
        self.assertEqual(f.events(f.seq + 1)["cmds"], {})

    def test_who_asks(self):
        ask = lambda **d: ask_of("approval_request", {"requestKind": "command", "prompt": "rm -rf build", **d}, 5)
        for by, d in (("check", {"reason": "This command changes directory before running a script", "fullAccessOverride": "provider_check"}),
                      ("rule", {"reason": "Matched a rule", "fullAccessOverride": "ask_rule"}), ("t3", {"reason": "Path is outside allowed working directories"}), ("t3", {})):
            self.assertEqual(ask(**d)["by"], by, d)
        self.assertEqual([ask(prompt=c, reason="This command requires approval")[k] for c in ("node --test", "node " + "a.js " * 9) for k in ("l", "r")], ["node --test", "", "node a.js", ""])

    def test_what_codex_asks(self):
        ask = lambda prompt, **d: ask_of("approval_request", {"requestKind": "command", "prompt": prompt, "nativeItemRef": {"driver": "codex"}, **d}, 5)
        folder, again = "\ncwd /srv/tide tables", {"reason": "command failed; retry without sandbox?"}
        for prompt, d, want in (("/bin/bash -lc 'touch stamp.txt'" + folder, again, ("touch stamp.txt", "touch stamp.txt", again["reason"])),
                                ("/bin/bash -lc 'curl a.test\ncwd x'" + folder + "\nnetwork https a.test", {}, ("curl", "curl a.test\ncwd x", "network https a.test")),
                                ("cwd /srv\nnetwork https a.test", {}, ("network https a.test", "network https a.test", "")), ("npm test", {}, ("npm test", "npm test", ""))):
            got = ask(prompt, **d)
            self.assertEqual((got["l"], got["cmd"], got["r"]), want)
        self.assertIn("cwd /srv", ask("ls\ncwd /srv", nativeItemRef={"driver": "claudeAgent"})["cmd"])

    def test_a_command_inside_json(self):
        ask = ask_of("approval_request", {"requestKind": "command", "prompt": json.dumps({"directory": "/x", "reason": "r", "request": {"command": "git push origin main"}})}, 5)
        self.assertEqual((ask["l"], ask["cmd"]), ("git push origin main", "git push origin main"))
        self.assertEqual(ask_of("approval_request", {"requestKind": "file-change", "prompt": "/x/router.ts"}, 5)["l"], "router.ts")

    def test_the_answers_are_those_t3_shows(self):
        shown = [{"decision": "decline", "label": "Decline"}, {"decision": "acceptForSession", "label": "Allow node * this session"}, {"decision": "accept", "label": "Approve"}]
        self.assertEqual(ask_of("approval_request", {"requestKind": "command", "prompt": "node x.js", "options": shown}, 5)["options"], ["Approve", "Allow node * this session", "Decline"])
        self.assertEqual(ask_of("approval_request", {"requestKind": "command", "prompt": "node x.js"}, 5)["options"], ALLOW)
        self.assertEqual([answer("command", "resolved", x) for x in ("accept", "acceptForSession", "acceptAlways", "decline", "cancel", None)], ["allowed"] * 3 + ["refused"] * 2 + [""])

    def test_a_question(self):
        ask = ask_of("user_input_request", {"questions": [{"header": "Database", "question": "Which one?", "options": [{"label": "SQLite"}, {"label": "Other"}]}]}, 5)
        self.assertEqual((ask["by"], ask["kind"], ask["l"], ask["cmd"], ask["options"]), ("agent", "question", "Database", "Which one?", ["SQLite", "Other"]))
        self.assertEqual([answer("user_input", "resolved", None), answer("command", "resolved", "accept"), answer("command", "expired", None)], ["answered", "allowed", ""])

    def test_a_refused_call_end_to_end(self):
        self.put("i2", "command_execution", "running", input="git push origin main")
        self.tick()
        self.assertEqual([self.unit("a")["job"][k] for k in ("x", "w")], ["console", "git push"])
        self.put("i2", "command_execution", "failed", input="git push origin main", toolNonExecutionKind="permission-rule",
                 output="Error: PreToolUse:Bash hook error: Pushing to main needs review")
        self.tick()
        end, state = self.feed.log[-1], self.feed.state()
        self.assertEqual((end["s"], end["by"], end["r"], end["x"]), ("block", "hook", "Pushing to main needs review", "console"))
        self.assertEqual((self.unit("a")["blocks"], self.unit("a")["fails"], state["totals"]["blocks"], state["totals"]["fails"]), (1, 0, 1, 0))
        self.assertEqual([(t["w"], t["blocks"]) for t in state["tools"] if t["x"] == "console" and t["blocks"]], [("git", 1)])
        self.assertEqual([(b["u"], b["project"], b["by"]) for b in state["refused"]], [("a", "p", "hook")])
        self.assertEqual(self.feed.unit("a")["recent"][0]["by"], "hook")
        self.feed.recent.clear()
        self.feed.top = 99
        self.feed.scan_blocks(chunk=1, pause=0)
        self.assertEqual([(b["w"], b["r"]) for b in self.feed.recent], [("git push", "Pushing to main needs review")])

    def test_the_command_arrives_after_the_start(self):
        self.put("i3", "command_execution", "running", input="")
        self.tick()
        self.assertEqual(self.unit("a")["job"]["w"], "shell")
        self.put("i3", "command_execution", "running", input="git log --oneline")
        self.tick()
        self.assertEqual((self.feed.log[-1]["p"], self.feed.log[-1]["w"], self.unit("a")["job"]["w"]), ("label", "git log", "git log"))
        self.put("i4", "command_execution", "running", input="")
        self.tick()
        self.put("i4", "command_execution", "completed", input="npm test")
        self.put("i5", "command_execution", "cancelled", input="npm publish", toolNonExecutionKind="declined")
        self.tick()
        self.assertEqual([(e["w"], e["s"]) for e in self.feed.log if e["p"] == "end"][-2:], [("npm publish", "block"), ("npm test", "ok")])
        self.assertEqual({t["w"]: t["n"] for t in self.feed.state()["tools"] if t["x"] == "console"}, {"shell": 1, "npm": 2})   # the one without a command is from setUp
        feed = self.late()
        self.assertEqual(next(u["blocks"] for u in feed.state()["units"] if u["id"] == "a"), 1)

    def test_the_console_knows_an_older_refusal(self):
        self.x(f"INSERT INTO {P}runtime_requests VALUES('q','a','command','resolved',?,?,?)", iso(now()), iso(now()),
               '{"decision":"decline","nativeRequestRef":{"nativeId":"call0"}}')
        self.put("c", "command_execution", "cancelled", input="make", nativeItemRef={"nativeId": "call0"})
        self.tick()
        call = self.feed.console(["a"], 1)["a"][0]
        self.assertEqual((call["s"], call.get("by"), call.get("r")), ("block", "user", "you said no"))

    def test_a_refusal_belongs_to_its_own_thread(self):
        self.x(f"INSERT INTO {P}runtime_requests VALUES('q','b','command','resolved',?,?,?)", iso(now()), iso(now()),
               '{"decision":"decline","nativeRequestRef":{"nativeId":"call0"}}')
        self.put("c", "command_execution", "cancelled", input="make", nativeItemRef={"nativeId": "call0"})
        self.assertEqual(self.tick()[-1][3], "stop")
        self.assertEqual(self.late().units["a"]["blocks"], 0)

    def test_an_older_t3_tells_a_refusal_only_in_the_request(self):
        """T3 Code 0.1.11 marks a declined call of Codex as cancelled, like one that was broken off. Only the request for the call tells them apart."""
        for n, decision in enumerate(("decline", "cancel", "accept", None)):
            self.x(f"INSERT INTO {P}runtime_requests VALUES(?,'a','command','resolved',?,?,?)", f"q{n}", iso(now()), iso(now()),
                   json.dumps({"decision": decision, "nativeRequestRef": {"nativeId": f"call{n}"}}))
            self.put(f"o{n}", "command_execution", "cancelled", input=f"npm run {n}", nativeItemRef={"nativeId": f"call{n}"})
        self.put("o9", "command_execution", "cancelled", input="npm run 9")
        self.tick()
        self.assertEqual([(e["s"], e.get("by"), e.get("r")) for e in self.feed.log if e["p"] == "end"][-5:], [("block", "user", "you said no")] * 2 + [("stop", None, None)] * 3)
        self.assertEqual((self.unit("a")["blocks"], self.unit("a")["fails"]), (2, 0))
        feed = self.late()
        self.assertEqual(next(u["blocks"] for u in feed.state()["units"] if u["id"] == "a"), 2)

    def test_what_a_refused_call_was_for(self):
        raw = "curl -H 'Authorization: Bearer abc123def456' https://example.org"
        no = {"output": "PreToolUse:Bash hook error: No."}
        self.put("n1", "command_execution", "failed", input=raw, **no)
        self.put("n2", "command_execution", "failed", input=raw, description="Ask the server", **no)
        self.put("n3", "command_execution", "running", input="cat notes.md")
        self.put("n4", "command_execution", "failed", input="sh -c ''", **no)
        self.tick()
        self.put("n3", "command_execution", "failed", input="cat notes.md", **no)
        self.tick()
        want = ["cat notes.md", "Ask the server", "curl -H 'Authorization: Bearer •••' https://example.org", "script"]
        self.assertEqual(sorted(b["l"] for b in self.feed.recent), sorted(want))
        self.feed.recent.clear()
        self.feed.top = 99
        self.feed.scan_blocks(pause=0)
        self.assertEqual(sorted(b["l"] for b in self.feed.recent), sorted(want))

    def test_the_file_of_a_read(self):
        """A read or an edit names its file, while it runs and after; other tools and calls without a file name the tool."""
        self.put("f1", "dynamic_tool", "running", toolName="Read", input={"file_path": "/srv/app/notes.md"})
        self.put("f2", "dynamic_tool", "completed", toolName="read", input={"path": "/srv/app/web/"})
        self.put("f3", "dynamic_tool", "completed", toolName="NotebookEdit", input={"notebook_path": "/srv/a.ipynb"})
        self.put("f4", "dynamic_tool", "completed", toolName="read_file", input=None, output="0.1 s")
        self.put("f5", "dynamic_tool", "completed", toolName="grep", input={"pattern": "x", "path": "."})
        self.put("f6", "dynamic_tool", "completed", toolName="mcp__browser__browser_navigate", input={"path": "/a/b.html"})
        self.put("f7", "dynamic_tool", "failed", toolName="Read", input={"file_path": "/srv/app/.env"}, output="Error: PreToolUse:Read hook error: No.")
        self.tick()
        self.put("f1", "dynamic_tool", "completed", toolName="Read", input={"file_path": "/srv/app/notes.md"}, output="text")
        self.tick()
        want = {"notes.md": "Read", "web": "read", "a.ipynb": "NotebookEdit", "read file": "read_file", "grep": "grep", "browser: navigate": "browser: navigate", "/srv/app/.env": "Read"}
        self.assertEqual({e["l"]: e["w"] for e in self.feed.log if e["p"] == "end" and e["x"] != "console"}, want)
        self.assertIn("notes.md", [e["l"] for e in self.feed.log if e["p"] == "start"])
        self.assertIn("notes.md", [j["l"] for j in self.feed.unit("a")["recent"]])

    def test_console_output(self):
        self.put("c1", "command_execution", "failed", input="npm run build", output="x" * 5000 + "\nAPI_KEY=hunter2\nthe end", exitCode=2)
        self.put("c2", "dynamic_tool", "completed", toolName="Read", input={"file_path": "/srv/a.py", "limit": None}, output={"content": "A" + "line\n" * 2000})
        self.put("c3", "reasoning", "completed")
        self.put("c4", "file_change", "running", fileName="a.py", diffStr="-a\n+b")
        self.assertEqual([c["l"] for c in self.feed.console(["a"], 3)["a"]], ["npm run", "a.py", "a.py"])
        out = self.feed.console(["a", "nobody"] + ["a"] * 20, 99)
        self.assertEqual(list(out), ["a"])
        cmd, read, edit = out["a"][-3:]
        self.assertEqual((cmd["x"], cmd["w"], cmd["s"], cmd["code"], cmd["cut"], cmd["in"], len(cmd["out"])), ("console", "npm run", "fail", 2, True, "npm run build", 4000))
        self.assertTrue(cmd["out"].endswith("API_KEY=•••\nthe end"))
        self.assertEqual((read["x"], read["in"], read["out"][:5], read["cut"]), ("book", "file_path: /srv/a.py", "Aline", True))
        self.assertEqual((edit["x"], edit["s"], edit["in"], edit["out"]), ("hammer", "open", "a.py", ""))
        self.assertEqual(len(self.feed.console(["a"], 1)["a"]), 1)

    def test_a_call_that_t3_has_left_open_does_not_go_on(self):
        """Its turn is over, but its row says that it runs. T3 never changes that."""
        told = lambda feed: [{x["l"]: x["s"] for x in calls} for calls in (feed.unit("a")["recent"], feed.console(["a"], 3)["a"])]
        for n, name in enumerate(("gate", "pier")):
            self.put(name, "command_execution", "running", input=f"make {name}", description=name, runId="r", startedAt=iso(now() - 5000))
            if name == "gate":
                self.tick()
        self.assertEqual([{k: x[k] for k in ("gate", "pier")} for x in told(self.feed)], [{"gate": "open", "pier": "open"}] * 2)   # the second one is too new for the server
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.tick()
        time.sleep(.005)
        late = self.late(); late.db.close(); late.round()
        for feed in (self.feed, late):
            self.assertEqual([{k: x[k] for k in ("gate", "pier")} for x in told(feed)], [{"gate": "gone", "pier": "gone"}] * 2)
            self.assertEqual([e[3:5] for e in feed.history(time.strftime("%Y-%m-%d"))["events"] if e[2] == "command"], [["ok", "console"]])   # the one from setUp
        took = [[x["d"] for x in self.feed.console(["a"], 2)["a"]] for _ in range(2) if not time.sleep(.005)]
        self.assertEqual(took[0], took[1])   # and its time does not go on

    def test_a_call_that_t3_has_left_open_does_not_go_on_with_the_next_run(self):
        self.put("gate", "command_execution", "running", input="make gate", description="Build the gate", runId="r")
        self.tick()
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.run_row("r2", "a", 2, "running", iso(now()))   # before the server looks again
        self.assertEqual([e for e in self.tick() if e[2] == "end"], [("a", "command", "end", "gone", "Build the gate")])
        late = self.late(); late.db.close(); late.round()
        for feed in (self.feed, late):
            self.assertEqual((feed.units["a"]["status"], feed.state()["units"][0]["job"], feed.unit("a")["recent"][0]["s"], feed.console(["a"], 1)["a"][0]["s"]), ("working", None, "gone", "gone"))
            self.assertEqual([e for e in feed.events(0)["events"] if e["l"] == "Build the gate" and feed is late], [])   # a server that starts later says nothing of it

    def test_a_message_that_waits_for_its_turn_is_counted_when_it_is_sent(self):
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.run_row("r2", "a", 2, "queued", iso(now()), startedAt=None)
        self.put("next", "user_message", "pending", text="Go on", runId="r2", inputIntent="queued_turn")
        self.tick()
        for n in range(260):   # more than the server tells at its start
            self.put(f"x{n}", "assistant_message", "completed", text="Done", runId="r")
        here = self.feed, self.late()
        self.assertEqual([feed.units["a"]["status"] for feed in here], ["queued"] * 2)
        self.x(f"UPDATE {P}runs SET status='running' WHERE run_id='r2'")
        self.x(f"UPDATE {P}turn_items SET status='completed',updated_at=? WHERE turn_item_id='next'", iso(now()))
        for self.feed in here:
            self.tick()
            self.counted(order=1)

    def test_history_with_a_wait_and_a_block(self):
        day = time.strftime("%Y-%m-%d")
        start = now()
        self.put("h1", "command_execution", "failed", output="PreToolUse:Bash hook error: No.")
        self.x(f"INSERT INTO {P}runtime_requests VALUES('q2','a','command','resolved',?,?,'{{}}')", iso(start), iso(start + 5))
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(start + 5))
        time.sleep(.02)
        h = self.feed.history(day)
        a = next(n for n, u in enumerate(h["units"]) if u["id"] == "a")
        self.assertIn(["block", "console", "hook", "No."], [e[3:] for e in h["events"] if e[1] == a])
        status = [e[3:] for e in h["events"] if e[1] == a and e[2] == "status"]
        self.assertEqual(status, [["working"], ["waiting", "t3"], ["done"]])

    def test_a_question_outlives_its_run(self):
        """T3 cancels the run when it stops, but the question stays open, and T3 still takes the answer."""
        t = now()
        self.x(f"INSERT INTO {P}runtime_requests VALUES('q1','a','user_input','pending',?,NULL,'{{}}')", iso(t))
        self.put("q-item", "user_input_request", "waiting", requestId="q1", questions=[{"header": "Colour", "question": "Which colour?", "options": [{"label": "Red"}]}])
        self.x(f"UPDATE {P}runs SET status='cancelled',completed_at=?", iso(t + 5))
        self.tick()
        self.assertEqual((self.unit("a")["status"], self.unit("a")["ask"]["cmd"], self.unit("a")["ask"]["options"]), ("waiting", "Which colour?", ["Red"]))
        self.x(f"UPDATE {P}threads SET updated_at=? WHERE thread_id='a'", iso(t - 3 * 86400000))
        late = LiveFeed(str(self.path))
        self.addCleanup(late.db.close)
        self.assertEqual({u["id"]: u["status"] for u in late.state()["units"]}, {"a": "waiting", "b": "working"})
        time.sleep(.02)
        units, *_, events = self.feed.history(time.strftime("%Y-%m-%d")).values()
        self.assertEqual([e[3] for e in events if e[1] == 0 and e[2] == "status"], ["working", "waiting"])
        self.x(f"UPDATE {P}runtime_requests SET status='resolved',resolved_at=?", iso(now()))
        self.run_row("r2", "a", 2, "running", iso(now()))
        self.assertIn(("a", "status", "status", "working", "answered"), self.tick())

    def test_a_request_that_expired_holds_nobody(self):
        """T3 can leave the item of an expired request open for ever; a card for a key has no request, there the item counts."""
        self.put("q-item", "approval_request", "waiting", requestId="q1", requestKind="command", prompt="ls")
        self.request()
        self.x(f"UPDATE {P}runtime_requests SET status='expired',resolved_at=?", iso(now()))
        self.tick()
        self.assertEqual((self.unit("a")["status"], self.unit("a")["job"]), ("working", None))
        self.put("card", "secret_request", "waiting", title="Key for the registry", runId="r")
        self.tick()
        self.assertEqual((self.unit("a")["status"], self.unit("a")["ask"]["kind"], self.unit("a")["ask"]["l"]), ("waiting", "secret", "Key for the registry"))
        self.put("card", "secret_request", "completed", title="Key for the registry")
        self.assertIn(("a", "status", "status", "working", "answered"), self.tick())

    def test_only_the_user_can_finish_a_task(self):
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.tasks({"taskId": "1", "description": "Build"}, {"taskId": "2", "description": "Wait for the sign-in", "needsUserAction": True, "needsUserActionAt": iso(now())})
        self.assertIn(("a", "status", "status", "waiting", "a task that only you can finish"), self.tick())
        self.assertEqual([self.unit("a")["ask"][k] for k in ("by", "kind", "cmd")], ["agent", "question", "Wait for the sign-in"])
        self.x(f"UPDATE {P}runs SET status='running',completed_at=NULL")   # the agent works again: T3 asks for nothing now
        self.assertEqual(self.tick(), [("a", "status", "status", "working", "")])
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.tasks()
        self.assertEqual(self.tick(), [("a", "status", "status", "done", "")])

    def tasks(self, *tasks, thread="pt"):
        """What T3 lists as the background tasks of unit a."""
        self.x(f"DELETE FROM {P}provider_threads WHERE provider_thread_id=?", thread)
        self.x(f"INSERT INTO {P}provider_threads VALUES(?,'a',?)", thread, json.dumps({"pendingBackgroundTasks": [{"kind": "command", **x} for x in tasks]}))
        self.x(f"UPDATE {P}threads SET updated_at=? WHERE thread_id='a'", iso(now()))   # as T3 does

    def test_background_commands_keep_their_numbers_while_the_unit_rests(self):
        t = now() - 60000
        self.put("server", "command_execution", "running", input="npm start", startedAt=iso(t), runId="r")
        self.tick()
        j = self.unit("a")["job"]["j"]
        one = {"taskId": "1", "command": "npm start --token secret-value", "description": "Preview password=hunter2", "itemId": "server"}
        other = {"taskId": "2", "command": "make watch --private", "kind": None}
        self.tasks(one, one, other, {"kind": "monitor", "command": "ignore"})
        self.assertEqual(self.tick(), [])
        self.assertEqual(len(self.unit("a")["cmds"]), 2)
        self.assertEqual(self.unit("a")["cmds"][0]["bg"], 1)
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.tick()
        self.assertEqual(self.unit("a")["status"], "done")
        cmds = self.unit("a")["cmds"]
        self.assertEqual(cmds[0], {"j": j, "l": "Preview password=•••", "w": "npm start", "t": t, "bg": 1})
        self.assertEqual((cmds[1]["w"], cmds[1]["l"], cmds[1]["bg"]), ("make watch", "make watch", 1))
        self.assertNotEqual(cmds[1]["j"], j)
        self.assertNotRegex(json.dumps(cmds), "hunter2|secret-value|private")
        self.assertEqual(self.tick(), [])
        self.assertEqual(self.feed.commands()["a"], cmds)
        self.assertEqual(len(self.late().commands()["a"]), 2)
        self.tasks(other)
        self.assertEqual(self.tick(), [])
        self.assertEqual(self.feed.commands()["a"], cmds[1:])
        self.x(f"UPDATE {P}provider_threads SET payload_json='{{}}'")
        self.assertEqual(self.tick(), [])
        self.assertEqual(self.feed.commands(), {})
        self.assertEqual(self.unit("a")["n"]["command"], 1)

    def test_no_provider_task_column(self):
        self.x(f"DROP TABLE {P}provider_threads")
        self.x(f"CREATE TABLE {P}provider_threads(provider_thread_id,thread_id)")
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.start()
        self.tick()
        self.assertEqual((self.feed.commands(), self.unit("a")["status"]), ({}, "done"))

    def test_which_run_decides(self):
        """The rules of T3's ProjectionStore: (status, end in minutes, did it start, payload) of the runs in their order."""
        for want, *runs in (("working", ("running", None, 1), ("queued", None, 0)),                             # a follow-up waits behind the work
                            ("working", ("waiting", None, 1), ("queued", None, 0)),
                            ("queued", ("completed", 5, 1), ("queued", None, 0)),
                            ("done", ("completed", 5, 1), ("queued", None, 0, {"queueHeld": True})),            # T3 holds it back
                            ("done", ("completed", 9, 1), ("cancelled", 6, 0)),                                 # a message that went into the running turn
                            ("working", ("running", None, 1), ("cancelled", 6, 0)),
                            ("stopped", ("completed", 5, 1), ("cancelled", 6, 0)),                              # nothing ran any more: cancelled before it began
                            ("stopped", ("completed", 9, 1), ("cancelled", 6, 1)),
                            ("failed", ("completed", 5, 1), ("failed", 6, 0)), ("stopped", ("interrupted", 5, 1)), ("working", ("completed", 5, 1), ("preparing", None, 0))):
            self.x(f"DELETE FROM {P}runs")
            for n, (status, end, began, *more) in enumerate(runs):
                t = now() - 600000
                self.run_row(f"n{n}", "a", n + 1, status, iso(t + n), end and iso(t + end * 60000), **{"startedAt": iso(t + n) if began else None, **(more[0] if more else {})})
            self.feed.look("a")
            self.assertEqual((self.unit("a")["status"], self.late().units["a"]["status"]), (want, want), runs)

    def test_a_unit_waits_for_what_it_left_running(self):
        """The rules of T3's orchestrationV2PendingBackgroundWork."""
        build, wait = {"taskId": "1", "description": "Build the pier"}, {"awaited": True}
        call = {"title": "Check the pier", "nativeItemRef": {"nativeId": "1"}}
        watch = {"number": 7, "url": "u", "source": "agent", "watch": {"checksPending": True}, "snapshot": {"state": "open"}}
        for want, run, tasks, items, links in (
                ("", "completed", [build], [], []), ("", "completed", [{**build, "kind": "monitor"}], [], []),          # it may be a server that never ends
                ("Build the pier", "completed", [{**build, **wait}], [], []), ("Build the pier", "interrupted", [{**build, **wait}], [], []),
                ("Build the pier and 1 more", "completed", [{**build, **wait}, {**build, **wait, "taskId": "2"}], [], []),
                ("npm run", "waiting", [{"taskId": "1", "command": "/bin/bash -lc 'npm run build --key abc'", **wait}], [], []),
                (None, "failed", [{**build, **wait}], [], []), ("", "running", [{**build, **wait}], [], []),
                ("Check the pier", "completed", [], [("subagent", call)], []), ("mill", "completed", [], [("dynamic_tool", {"toolName": "mill"})], []),
                ("", "completed", [], [("dynamic_tool", {"toolName": "mill", "input": {"persistent": True}}), ("command_execution", {"input": "npm start"})], []),
                ("Build the pier", "completed", [{**build, "kind": "subagent"}], [("subagent", call)], []),              # one job, in both lists
                ("pull request #7", "completed", [], [], [watch]), ("", "completed", [], [], [{**watch, "watch": {"checksPending": False}}]), ("", "completed", [], [], [{**watch, "watch": None}]),
                ("pull request #7", "completed", [], [], [{**watch, "watch": {"checksPending": False, "until": "merged"}}]), ("", "completed", [], [], [{**watch, "source": "stack-dismissed"}])):
            self.x(f"DELETE FROM {P}turn_items")
            self.x(f"UPDATE {P}runs SET status=?,completed_at=?", run, None if run == "running" else iso(now()))
            self.x(f"UPDATE {P}threads SET payload_json=json_set(payload_json,'$.pullRequests',json(?)) WHERE thread_id='a'", json.dumps(links))
            self.tasks(*tasks)
            for n, (ty, data) in enumerate(items):
                self.put(f"n{n}", ty, "running", startedAt=iso(now() - 5000), **data)   # it began during the run
            for feed in (self.feed, self.late()):
                feed.look("a")
                unit = next(u for u in feed.state()["units"] if u["id"] == "a")
                got = (unit["status"], (unit["job"] or {}).get("l", "") if (unit["job"] or {}).get("k") == "wait" else "")
                self.assertEqual(got, ("failed", "") if want is None else ("working" if want or run == "running" else "done", want), (run, tasks, items, links))

    def test_only_the_provider_thread_in_use_counts(self):
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.x(f"UPDATE {P}threads SET payload_json=json_set(payload_json,'$.activeProviderThreadId','pt') WHERE thread_id='a'")
        self.tasks({"taskId": "1", "description": "Old build", "awaited": True, "needsUserAction": True}, thread="old")
        self.assertEqual(self.tick(), [("a", "status", "status", "done", "")])
        self.assertEqual(self.feed.commands(), {})
        self.tasks({"taskId": "1", "description": "New build", "awaited": True})
        self.assertEqual(self.tick(), [("a", "status", "status", "working", ""), ("a", "wait", "start", "", "New build")])

    def test_a_wait_for_its_own_work_from_start_to_end(self):
        t = now() - 30000
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(t))
        self.tasks({"taskId": "1", "description": "the tide tables", "awaited": True})
        self.assertEqual(self.tick(), [("a", "wait", "start", "", "the tide tables")])
        self.assertEqual((self.unit("a")["status"], self.unit("a")["job"]), ("working", {"j": self.feed.log[-1]["j"], "k": "wait", "l": "the tide tables", "t": t, "x": "clock", "w": ""}))
        self.put("cp", "checkpoint", "completed")   # T3 writes it after the end of the run
        self.assertEqual([e[1:4] for e in self.tick()], [("store", "start", ""), ("store", "end", "ok")])
        self.assertEqual(self.feed.log[-1]["job"]["l"], "the tide tables")
        self.tasks({"taskId": "1", "description": "the tide tables of May", "awaited": True})
        self.assertEqual(self.tick(), [("a", "wait", "label", "", "the tide tables of May")])
        self.tasks()
        self.assertEqual(self.tick(), [("a", "wait", "end", "ok", "the tide tables of May"), ("a", "status", "status", "done", "")])
        self.assertGreater(self.unit("a")["since"], t + 29000)   # done now, not when its run ended
        self.assertEqual(({"wait", "tides"} & set(self.unit("a")["n"]), "wait" in self.feed.state()["totals"]), (set(), False))   # to wait is no work

    def test_the_end_of_a_call_tells_what_is_still_open(self):
        self.put("c1", "command_execution", "running", input="npm test")
        time.sleep(.005)
        self.put("c2", "command_execution", "running", input="npm start")
        self.tick()
        self.put("c2", "command_execution", "completed", input="npm start")
        self.tick()
        self.assertEqual((self.feed.log[-1]["w"], self.feed.log[-1]["job"]["w"], self.unit("a")["job"]["w"]), ("npm start", "npm test", "npm test"))
        self.put("c1", "command_execution", "completed", input="npm test")
        self.tick()
        self.assertNotIn("job", self.feed.log[-1])

    def test_a_link_asks_after_its_run_and_a_key_only_during_it(self):
        t = now() - 60000
        self.put("link", "link_request", "waiting", title="Sign in to the harbor", url="https://example.org", runId="r", startedAt=iso(t))
        self.put("key", "secret_request", "waiting", title="Key for the registry", runId="gone")
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(t + 9))
        self.tick(); self.feed.drop()
        self.assertEqual((self.unit("a")["status"], self.unit("a")["ask"]["l"], self.unit("a")["since"]), ("waiting", "Sign in to the harbor", t))
        self.assertEqual({k for k, j in self.feed.open.items() if j["u"] == "a"}, {"link"})
        for done, undo in ((f"INSERT INTO {P}messages VALUES('a','user','{iso(t + 20)}','{{\"createdBy\":\"user\"}}')", f"DELETE FROM {P}messages"),
                           (f"INSERT INTO {P}runs VALUES('r2','a',2,'completed','{iso(t + 20)}','{iso(t + 30)}','{{}}')", f"DELETE FROM {P}runs WHERE run_id='r2'")):
            self.x(done)
            self.feed.look("a"); self.feed.drop()
            self.assertEqual((self.unit("a")["status"], self.unit("a")["job"]), ("done", None), done)
            self.x(undo)
            self.feed.look("a")
            self.assertEqual(self.unit("a")["status"], "waiting")
        for who in ('{"createdBy":"agent"}', '{"createdBy":"user","scheduledTaskId":"s"}'):   # neither is the user's own answer
            self.x(f"INSERT INTO {P}messages VALUES('a','user',?,?)", iso(now()), who)
        self.feed.look("a")
        self.assertEqual((self.unit("a")["status"], self.late().units["a"]["status"]), ("waiting", "waiting"))

    def test_the_time_of_an_answer(self):
        self.request()
        self.tick()
        asked = self.unit("a")["since"]
        time.sleep(.02)
        self.x(f"UPDATE {P}runtime_requests SET status='resolved',resolved_at=?,payload_json=?", iso(now()), '{"decision":"accept"}')
        self.tick()
        self.assertEqual((self.unit("a")["status"], self.feed.log[-1]["l"]), ("working", "allowed"))
        self.assertGreater(self.feed.log[-1]["t"], asked)   # not when the run began

    def test_restored_thread_recovers_open_calls(self):
        self.put("build", "command_execution", "running", input="make", runId="r")
        self.tick()
        self.x(f"UPDATE {P}threads SET archived_at=? WHERE thread_id='a'", iso(now()))
        self.tick()
        self.assertNotIn("a", self.feed.units)
        self.x(f"UPDATE {P}threads SET archived_at=NULL,updated_at=? WHERE thread_id='a'", iso(now()))
        self.tick()
        self.assertEqual([c["w"] for c in self.unit("a").get("cmds", [])], ["make"])
        self.put("build", "command_execution", "completed", input="make", runId="r")
        self.tick()
        self.counted(command=2)

    def test_a_thread_that_was_put_away_leaves(self):
        self.request()
        self.tick()
        self.x(f"UPDATE {P}threads SET archived_at=? WHERE thread_id='a'", iso(now()))
        self.feed.refresh_threads()
        self.assertEqual((set(self.feed.units), [e["p"] for e in self.feed.log if e["u"] == "a"][-1]), ({"b"}, "leave"))
        self.item("late", "a", "completed", "Late")
        self.feed.items(); self.feed.refresh_threads()
        self.assertEqual(set(self.feed.units), {"b"})

    def test_more_than_200_threads_change_in_one_round(self):
        first, later = iso(now() - 1000), iso(now())
        self.x(f"INSERT INTO {P}threads VALUES('wait','p','Waiting',?,?,NULL,NULL,'{{}}','codex','full-access')", first, first)
        self.run_row("rw", "wait", 1, "running", first)
        self.x(f"INSERT INTO {P}runtime_requests VALUES('q','wait','command','pending',?,NULL,'{{}}')", first)
        self.db.executemany(f"INSERT INTO {P}threads VALUES(?,'p','Newer',?,?,NULL,NULL,'{{}}','codex','full-access')", [(f"new{i}", later, later) for i in range(201)])
        self.db.commit()
        self.tick()
        self.assertIn("wait", self.feed.units)
        self.assertEqual(self.unit("wait")["status"], "waiting")

    def test_an_empty_thread_has_no_dwarf_until_its_first_run(self):
        t = iso(now())
        self.x(f"INSERT INTO {P}threads VALUES('new','p','New thread',?,?,NULL,NULL,'{{}}','codex','full-access')", t, t)
        self.feed.refresh_threads()
        self.assertEqual((set(self.feed.units), set(self.late().units)), ({"a", "b"}, {"a", "b"}))
        self.run_row("n1", "new", 1, "running", iso(now()))
        self.feed.refresh_threads()
        self.assertEqual([(e["u"], e["k"], e["s"]) for e in list(self.feed.log)[-2:]], [("new", "arrive", ""), ("new", "status", "working")])

    def test_no_text_leaves_the_server_with_a_secret_in_it(self):
        secrets = "hunter2x", "sk-harbor0123456789ab"
        words = f"Deploy with password={secrets[0]} and {secrets[1]}"
        self.x("UPDATE projection_projects SET title=?", words)
        self.x(f"UPDATE {P}threads SET title=?", words)
        self.x("INSERT INTO scheduled_tasks VALUES(?,1,?)", words, iso(now() + 60000))
        self.put("s1", "user_message", "completed", text=words, title=words)
        self.put("s2", "assistant_message", "completed", text=words)
        for n, (ty, status) in enumerate((ty, status) for ty in ("command_execution", "dynamic_tool", "file_change", "file_search", "web_search", "subagent", "error") for status in ("completed", "running", "failed")):
            self.put(f"t{n}", ty, status, description=words, title=words, message=words, toolName="Read", fileName=f"{words}.py", pattern=words, patterns=[words], prompt=words, result=words, diffStr=words, results=[words],
                     input={"file_path": words, "note": words} if ty == "dynamic_tool" else words, output=f"PreToolUse:Bash hook error: {words}")
        named = f"python3 /srv/tools-of-the-harbor-company/{secrets[1]}.py --all"   # without a description the file's name is shown
        for n, status in enumerate(("completed", "running", "failed")):
            self.put(f"n{n}", "command_execution", status, input=named, output=f"PreToolUse:Bash hook error: {words}")
        self.tasks({"taskId": "1", "description": words, "awaited": True}, {"taskId": "2", "command": named, "awaited": True})
        self.request()
        self.put("early", "approval_request", "waiting", requestId="q1", requestKind="command", prompt=named)
        self.tick(); said = [self.feed.state()]
        self.assertEqual(self.unit("a")["ask"]["l"], "python3 •••.py")
        for ty, more in (("approval_request", {"prompt": words, "reason": words, "summary": words}), ("user_input_request", {"questions": [{"header": words, "question": words, "options": [{"label": words}]}]})):
            self.put(ty, ty, "waiting", requestId="q1", requestKind="command", **more)
            self.tick(); said.append(self.feed.state())
        self.x(f"UPDATE {P}runtime_requests SET status='resolved',resolved_at=?", iso(now()))
        self.put("card", "secret_request", "waiting", title=words, label=words, runId="r")
        self.tick(); said.append(self.feed.state())
        self.x(f"DELETE FROM {P}turn_items WHERE turn_item_id='card'")
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.tick()
        late = self.late()
        late.scan_blocks()
        time.sleep(.02)
        for feed in (self.feed, late):
            said += [feed.state(), list(feed.log), feed.unit("a"), feed.console(["a", "b"], 12), feed.history(time.strftime("%Y-%m-%d"))]
        asks = [u["ask"]["kind"] for s in said[1:4] for u in s["units"] if u["ask"]]
        self.assertEqual((asks, len(self.feed.recent), len(late.recent), late.state()["caravans"][0]["name"], late.state()["projects"][0]["name"]),
                         (["command", "question", "secret"], 8, 8, *["Deploy with password=••• and •••"] * 2))
        for text in map(repr, said):
            for secret in secrets:
                self.assertNotIn(secret, text)

    def test_the_sums_count_the_work_of_threads_without_a_dwarf(self):
        old = iso(now() - 13 * 3600000)
        self.x(f"DELETE FROM {P}turn_items")
        self.x(f"INSERT INTO {P}threads VALUES('old','p','Long done',?,?,NULL,NULL,'{{}}','codex','full-access')", old, old)
        self.x(f"INSERT INTO {P}turn_items VALUES('o1','old',1,'command_execution','failed',?,json_object('input','make gate','startedAt',?))", old, old)
        self.put("n1", "command_execution", "completed", input="make gate")
        state = self.late().state()
        self.assertEqual(({u["id"] for u in state["units"]}, state["totals"]["command"], state["projects"][0]["today"]), ({"a", "b"}, 2, 2))
        self.assertEqual([(x["w"], x["n"], x["fails"]) for x in state["tools"]], [("make", 2, 1)])

    def long_calls(self, start, hours):
        """A row every ten minutes. Every seventh call goes on for five hours, and three of them stand side by side. Returns when each one ended."""
        self.x(f"DELETE FROM {P}turn_items")
        ends = []
        for n in range(hours * 6):
            t = start + n * 600000
            ends.append(t + 5 * 3600000 * (n % 7 == 0 or n % 50 < 3))
            self.db.execute(f"INSERT INTO {P}turn_items VALUES(?,'a',?,'command_execution','completed',?,json_object('input','make','startedAt',?,'runId','r'))", (f"i{n}", n, iso(ends[-1]), iso(t)))
        self.db.commit()
        return ends

    def test_calls_that_go_on_over_midnight_belong_to_the_day_they_end_in(self):
        for day in ("2026-07-03", "2026-07-04", "2026-07-05"):
            a, b = midnights(day)
            ends = self.long_calls(midnights("2026-07-03")[0], 60)
            self.assertEqual([e[0] for e in self.feed.history(day)["events"]], sorted(t for t in ends if a <= t < b), day)

    def test_a_row_that_was_changed_later_does_not_lead_the_search_astray(self):
        start = now() - 90000000
        self.long_calls(start, 20)
        for n in range(1, 120):   # after n rows, whatever became of them later
            self.assertLess(abs(self.feed.seek(start + n * 600000 - 1) - n), 15, n)

    def test_the_sums_hold_every_call_that_ended_in_the_last_day(self):
        ends = self.long_calls(now() - 40 * 3600000 + 5000, 35)
        late = self.late()
        self.assertEqual(late.state()["totals"]["command"], sum(t >= now() - 86400000 for t in ends))
        self.assertEqual([x[0] for x in late.day], sorted(x[0] for x in late.day))   # the oldest leaves first
        with mock.patch("feed.now", lambda: now() + 6 * 3600000):
            self.assertEqual(late.state()["totals"]["command"], sum(t >= now() - 18 * 3600000 for t in ends))

    def test_a_call_from_long_before_the_start_is_known_and_counted(self):
        self.run_row("r0", "a", 0, "completed", iso(now() - 90000), iso(now() - 80000))
        for key, run in (("long", "r"), ("lost", "r0"), ("own", None)):   # own: a subagent of the agent program has no runs
            self.put(key, "command_execution", "running", input=f"{key} --all", runId=run)
        self.x(f"UPDATE {P}turn_items SET thread_id='b' WHERE turn_item_id='own'")
        for n in range(260):
            self.put(f"x{n}", "assistant_message", "completed", text="Done")
        late = self.late()
        self.assertEqual({u["id"]: u["job"]["w"] for u in late.state()["units"]}, {"a": "long", "b": "own"})
        before = late.state()["totals"]["command"]
        self.x(f"UPDATE {P}turn_items SET status='completed' WHERE turn_item_id='long'")
        late.items()
        self.assertEqual((late.state()["totals"]["command"], next(u for u in late.state()["units"] if u["id"] == "a")["job"]), (before + 1, None))

    def test_a_subagent_that_goes_on_after_the_turn(self):
        """T3 ends its row when it is done, which can be long after the turn that called it. A server that starts in between knows of it."""
        self.put("sub", "subagent", "running", title="Measure the tide", runId="r")
        for n in range(260):
            self.put(f"x{n}", "assistant_message", "completed", text="Done", runId="r")
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.start()
        self.assertEqual([self.unit("a")["status"]] + [self.unit("a")["job"][k] for k in "kl"], ["working", "wait", "Measure the tide"])
        self.put("sub", "subagent", "completed", title="Measure the tide", runId="r")
        self.assertEqual(self.tick(), [("a", "recruit", "end", "ok", "Measure the tide"), ("a", "wait", "end", "ok", "Measure the tide"), ("a", "status", "status", "done", "")])
        self.counted(recruit=1)

    def test_what_goes_on_after_the_turn_is_found_in_an_older_thread(self):
        """The server starts with the 200 newest threads, and with every other one where something goes on."""
        old, new = iso(now() - 3600000), iso(now() - 60000)
        self.x(f"DELETE FROM {P}subagents")
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", old)
        self.x(f"UPDATE {P}threads SET updated_at=?", old)
        for n in range(210):
            self.x(f"INSERT INTO {P}threads VALUES(?,'p','Newer',?,?,NULL,NULL,'{{}}','codex','full-access')", f"t{n}", new, new)
            self.run_row(f"r{n}", f"t{n}", 1, "completed", new, new)
        self.assertNotIn("a", self.late().units)
        self.put("mill", "dynamic_tool", "running", toolName="mill", runId="r", startedAt=iso(now() - 3700000))
        self.start()
        self.assertEqual((self.unit("a")["status"], self.unit("a")["job"]["l"]), ("working", "mill"))
        self.put("mill", "dynamic_tool", "completed", toolName="mill", runId="r")
        self.assertEqual([e[1:4] for e in self.tick()], [("tool", "end", "ok"), ("wait", "end", "ok"), ("status", "status", "done")])
        self.assertEqual(self.feed.state()["totals"]["tool"], 1)
        link = {"number": 7, "url": "u", "source": "agent", "watch": {"checksPending": True}, "snapshot": {"state": "open"}}
        self.x(f"UPDATE {P}threads SET payload_json=json_set(payload_json,'$.pullRequests',json(?)) WHERE thread_id='a'", json.dumps([link]))
        self.start()
        self.assertEqual((self.unit("a")["status"], self.unit("a")["job"]["l"]), ("working", "pull request #7"))
        self.x(f"UPDATE {P}threads SET archived_at=? WHERE thread_id='a'", new)
        self.assertNotIn("a", self.late().units)

    def test_a_subagent_that_has_worked_for_longer_than_the_list_of_units_goes_back(self):
        old = iso(now() - 13 * 3600000)
        self.x(f"UPDATE {P}threads SET updated_at=? WHERE thread_id='b'", old)
        self.x(f"UPDATE {P}subagents SET started_at=?", old)
        self.assertEqual(self.late().units["b"]["status"], "working")

    def counted(self, **want):
        """These numbers of jobs are in the sums, for unit a and for all, here and in a server that starts now."""
        fresh = self.late()
        for feed in (self.feed, fresh):
            self.assertEqual([{k: n.get(k, 0) for k in want} for n in (feed.state()["totals"], feed.units["a"]["n"])], [want, want])
        self.assertEqual(*({(x["x"], x["w"]): x["n"] for x in feed.state()["tools"]} for feed in (self.feed, fresh)))

    def test_calls_that_t3_deletes_or_leaves_open_are_in_no_sum(self):
        """A server that starts later does not know them."""
        self.put("c1", "command_execution", "running", input="make gate", description="Build the gate", runId="r")
        self.put("c2", "todo_list", "running", runId="r")
        self.put("card", "secret_request", "waiting", title="Key for the registry", runId="r")
        self.tick()
        self.x(f"DELETE FROM {P}turn_items WHERE turn_item_id='c1'")
        self.put("card", "secret_request", "completed", title="Key for the registry", runId="r")   # T3 also writes down the call that shows the card
        self.assertEqual(sorted(e for e in self.tick() if e[2] == "end"), [("a", "ask", "end", "ok", "Key for the registry"), ("a", "command", "end", "gone", "Build the gate")])
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
        self.assertEqual([e for e in self.tick() if e[2] == "end"], [("a", "think", "end", "gone", "")])
        self.assertEqual(self.feed.open, {})
        self.counted(command=1, think=0, ask=0)   # the command is the one from setUp

    def test_what_ends_during_the_start_is_counted_once(self):
        """T3 goes on writing while the server reads."""
        self.db.execute("PRAGMA journal_mode=WAL")
        for key, step in (("c1", "seek"), ("c2", "count")):   # between the jobs of the units and the sums, and between the sums and the calls that still go on
            self.put(key, "command_execution", "running", input="make", runId="r")
            real, done = getattr(LiveFeed, step), []
            def meanwhile(feed, *a, **k):
                if not done:
                    done.append(self.put(key, "command_execution", "completed", input="make", runId="r"))
                return real(feed, *a, **k)
            with mock.patch.object(LiveFeed, step, meanwhile):
                self.start()
            self.tick()
            self.counted(command=1 + int(key[1]))

    def test_what_ends_during_a_round_is_counted(self):
        self.db.execute("PRAGMA journal_mode=WAL")
        self.put("c", "command_execution", "running", input="make", description="Build", runId="r")
        self.tick()
        items = self.feed.items
        def then_ends():
            touched = items()
            self.put("c", "command_execution", "completed", input="make", description="Build", runId="r")
            self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(now()))
            return touched
        with mock.patch.object(self.feed, "items", then_ends):
            self.assertEqual(self.tick(), [])
        self.assertEqual(self.tick(), [("a", "command", "end", "ok", "Build"), ("a", "status", "status", "done", "")])
        self.counted(command=2)

    def test_the_numbers_of_deleted_rows_are_read_again(self):
        """You delete the newest thread. SQLite gives the numbers of its rows to the next ones."""
        for gone, more in ((3, 0), (3, 1), (300, 0)):   # in the second case another thread has a row among them; 300 is more than the server tells at its start
            for n in range(gone):
                self.put(f"old{n}", "command_execution", "completed", input="make", runId="r")
                if more and n == 1:
                    self.put("other", "command_execution", "completed", input="ls", runId="r")
            self.start()
            top, = self.db.execute(f"SELECT max(rowid) FROM {P}turn_items").fetchone()
            self.x(f"DELETE FROM {P}turn_items WHERE turn_item_id LIKE 'old%'")
            for step in range(2):
                self.put(f"new{step}", "web_search", "completed", patterns=[f"tides {step}"], runId="r")
                self.assertLessEqual(self.db.execute(f"SELECT rowid FROM {P}turn_items WHERE turn_item_id='new0'").fetchone()[0], top)
                self.assertEqual([e[1:4] for e in self.tick()], [("search", "start", ""), ("search", "end", "ok")], (gone, more))
            self.assertEqual((self.feed.state()["totals"]["search"], self.late().state()["totals"]["search"]), (2, 2))
            self.x(f"DELETE FROM {P}turn_items WHERE turn_item_id!='i0'")

    def test_the_server_starts_anew_when_it_remembers_none_of_the_rows(self):
        """You delete a thread with more rows than it remembers. The next row has one of their numbers, and nothing tells it from the old ones."""
        for rounds in (0, 1):
            self.db.executemany(f"INSERT INTO {P}turn_items VALUES(?,'a',1,'command_execution','completed',?,json_object('input','make','runId','r'))", [(f"old{n}", iso(now())) for n in range(2300)])
            self.db.commit()
            self.start()
            for _ in range(rounds):
                self.tick()
            self.x(f"DELETE FROM {P}turn_items WHERE turn_item_id LIKE 'old%'")
            self.put(f"new{rounds}", "web_search", "completed", patterns=["tides"], runId="r")
            self.assertRaises(Anew, self.tick)
            self.start()
            self.assertEqual(self.tick(), [])
            self.counted(command=1, search=1 + rounds)

    def test_the_numbers_of_the_only_rows_are_read_again(self):
        """You delete your only thread, and SQLite counts from 1 again."""
        for told in (1, 300):   # 300: more than the server tells at its start
            self.x(f"DELETE FROM {P}turn_items")
            for n in range(told):
                self.put(f"old{n}", "command_execution", "completed", input="make", runId="r")
            self.x(f"UPDATE {P}turn_items SET rowid=rowid+1000")
            self.start(); self.tick()
            self.x(f"DELETE FROM {P}turn_items")
            self.put(f"new{told}", "web_search", "completed", patterns=["tides"], runId="r")
            self.assertEqual(self.db.execute(f"SELECT rowid FROM {P}turn_items").fetchone(), (1,))
            self.assertEqual([e[1:4] for e in self.tick()], [("search", "start", ""), ("search", "end", "ok")], told)

    def test_rows_that_get_new_numbers_are_told_once(self):
        self.x(f"UPDATE {P}turn_items SET rowid=1000")
        for n in range(5):
            self.put(f"c{n}", "command_execution", "completed", input="make", runId="r")
        self.tick()
        self.x(f"UPDATE {P}turn_items SET rowid=rowid-990")
        self.assertEqual(self.tick(), [])
        self.put("next", "web_search", "completed", patterns=["tides"], runId="r")
        self.assertEqual([e[1:4] for e in self.tick()], [("search", "start", ""), ("search", "end", "ok")])
        self.counted(command=6, search=1)

    def test_t3_can_clean_its_database_up_between_two_rounds(self):
        """For that no other program may have it open."""
        self.db.execute("PRAGMA journal_mode=WAL")
        self.start()
        self.db.close()
        with mock.patch.object(self.feed, "scan_blocks"), mock.patch("live.time.sleep", side_effect=InterruptedError), self.assertRaises(InterruptedError):
            self.feed.run()   # to its first pause
        self.db = sqlite3.connect(self.path, timeout=0)
        self.db.execute("PRAGMA locking_mode=EXCLUSIVE")
        self.db.execute("BEGIN EXCLUSIVE")

    def test_messages_that_t3_imports_are_not_of_today(self):
        """They keep their old times and belong to no run."""
        self.put("m1", "assistant_message", "completed", text="Done", runId="r")
        self.tick()
        old = iso(now() - 3 * 86400000)
        for n in range(3):
            self.x(f"INSERT INTO {P}turn_items VALUES(?,'b',1,'assistant_message','completed',?,json_object('text','Long ago','startedAt',?))", f"old{n}", old, old)
        self.assertEqual(len(self.tick()), 6)
        self.assertEqual([feed.state()["totals"]["say"] for feed in (self.feed, self.late())], [1, 1])
        self.x(f"UPDATE {P}turn_items SET updated_at=?,payload_json='{{}}' WHERE turn_item_id='old0'", iso(now() - 23 * 3600000))
        self.x(f"UPDATE {P}turn_items SET turn_item_id='new',rowid=99 WHERE turn_item_id='old0'")
        self.tick()
        feeds = self.feed, self.late()
        self.assertEqual([feed.state()["totals"]["say"] for feed in feeds], [2, 2])
        with mock.patch("feed.now", lambda: now() + 2 * 3600000):   # it leaves in its turn, though it was counted last
            self.assertEqual([feed.state()["totals"]["say"] for feed in feeds], [1, 1])

    def calls(self, *calls):
        """Commands with the number of their row, their start and their end. One without a start is an imported message."""
        self.x(f"DELETE FROM {P}turn_items")
        self.db.executemany(f"INSERT INTO {P}turn_items(rowid,turn_item_id,thread_id,ordinal,type,status,updated_at,payload_json) VALUES(?1,?1,'a',?1,?2,'completed',?3,?4)",
                            [(n, "command_execution" if t else "assistant_message", iso(end), json.dumps({"startedAt": iso(t), "runId": "r"} if t else {})) for n, t, end in calls])
        self.db.commit()

    def test_a_past_day_holds_every_call_that_ended_in_it(self):
        """T3 deletes rows, changes a row when its call ends, uses the row of a subagent again when it is called again, and imports messages with their old times: neither the numbers nor the times of the rows are in step."""
        (a, b), minute, hour = midnights("2026-07-03"), 60000, 3600000
        noon = a + 12 * hour
        for what, calls in {"few": [(1, a + 1000, a + 2000), (500, b - 2000, b - 1000), (501, b, b + 1000)],
                            "some": [(n, noon + n * minute // 2, noon + n * minute // 2 + (8 * hour if 480 <= n <= 520 else 1000)) for n in range(1, 1001)],
                            "most": [(n, noon + n * minute // 2, noon + n * minute // 2 + (21 * hour if n % 10 else 1000)) for n in range(1, 1001)],
                            "side by side": [(n, a + 22 * hour + n * minute, a + 22 * hour + n * minute + (14 * hour if 16 <= n <= 30 else 1000)) for n in range(1, 32)],
                            "called again": [(n, a + 37 * hour, a + 37 * hour + 1000) if 16 <= n <= 30 else (n, a + 22 * hour + n * minute, a + 22 * hour + n * minute + 1000) for n in range(1, 32)],
                            "one deleted in between": [(1, a + 1000, a + 2000), (20000, b - 2000, b - 1000), (20001, b, b + 1000)],
                            "a lot": [(n, a + n * 6000, a + n * 6000 + 1000) for n in range(1, 20001)],
                            "imported": [(n, 0, a - 30 * 86400000 + n) if 300 < n <= 700 else (n, a + n * minute, a + n * minute + 1000) for n in range(1, 4000)],
                            "without a run, and beside it only the next day": [(1, 0, b - minute), (2, b, b + 1000)],
                            "imported much later": [(n, a + n * 9000, a + n * 9000 + 1000) for n in range(1, 18001)] + [(n, 0, a + n * 1000) for n in range(18001, 18011)]}.items():
            self.calls(*calls)
            for day in ("2026-07-03", "2026-07-04", "2026-07-05"):
                start, end = midnights(day)
                self.assertEqual([e[0] for e in self.feed.history(day)["events"] if e[2] != "status"], sorted(t1 for _, _, t1 in calls if start <= t1 < end), (what, day))
                self.feed.cache.clear()

    def test_the_sums_are_complete_with_imported_messages_in_between(self):
        t = now() - 20 * 3600000
        self.calls(*[(n, 0, t - 30 * 86400000 + n) if 300 < n <= 700 else (n, t + n * 60000, t + n * 60000 + 1000) for n in range(1, 1000)])
        self.assertEqual(self.late().state()["totals"]["command"], 599)

    def test_a_day_that_is_not_over_is_read_anew(self):
        """Also when the reading takes long."""
        noon = midnights("2026-07-03")[0] + 12 * 3600000
        with mock.patch("live.now", side_effect=itertools.count(noon, 90000)):
            for day, kept in (("2026-07-03", False), ("2026-07-02", True)):
                self.assertEqual(self.feed.history(day) is self.feed.history(day), kept, day)

    def test_what_you_delete_leaves_the_replays_too(self):
        day = "2026-07-03"
        start = midnights(day)[0]
        self.calls((1, start + 1000, start + 2000))
        told = lambda: len(self.feed.history(day)["events"])
        self.assertEqual(told(), 1)
        self.x(f"DELETE FROM {P}turn_items")
        self.assertEqual(told(), 1)   # it was read just now
        with mock.patch("live.now", lambda: now() + 9 * 60000 + 1000):   # the page keeps its copy for another minute
            self.assertEqual(told(), 0)

    def test_a_deleted_thread_is_in_no_list(self):
        """T3 deletes its rows too, but not in every version at the same moment."""
        t = now()
        self.put("push", "command_execution", "failed", input="git push", output="PreToolUse:Bash hook error: No.", runId="r")
        self.x(f"INSERT INTO {P}runtime_requests VALUES('q','a','command','pending',?,NULL,'{{}}')", iso(t))
        self.tick()
        told = lambda feed: ([x["title"] for x in feed.state()["refused"]], [u["title"] for u in feed.history(time.strftime("%Y-%m-%d", time.localtime(t / 1000)))["units"]])
        self.assertEqual(told(self.feed), (["Task a"], ["Task a", "Task b"]))
        self.x(f"UPDATE {P}threads SET deleted_at=? WHERE thread_id='a'", iso(now()))
        self.tick()
        self.assertEqual(told(self.feed), ([], ["Task b"]))

    def test_a_past_day_shows_every_run_that_goes_on_in_it(self):
        """This includes a run without a call that ended on that day."""
        (a, b), minute = midnights("2026-07-03"), 60000
        self.x(f"DELETE FROM {P}turn_items"); self.x(f"DELETE FROM {P}runs")
        for n, (start, end, status) in enumerate(((a - minute, a + 2 * minute, "failed"), (a - minute, b + minute, "completed"), (a - 3 * minute, a - minute, "completed"), (b, b + minute, "completed"),
                                                  (a - minute, a, "completed"))):
            self.x(f"INSERT INTO {P}threads VALUES(?,'p',?,?,?,NULL,NULL,'{{}}','codex','full-access')", f"t{n}", f"Run {n}", iso(start), iso(end))
            self.run_row(f"r{n}", f"t{n}", 1, status, iso(start), iso(end))
        self.x(f"DELETE FROM {P}subagents")
        self.x(f"INSERT INTO {P}subagents VALUES('t2','running',?,NULL)", iso(a - 3 * minute))   # it has a run of its own, which tells when it ended
        self.x(f"INSERT INTO {P}threads VALUES('t5','p','Run 5',?,?,NULL,NULL,'{{}}','codex','full-access')", iso(a + minute), iso(a + 3 * minute))
        self.run_row("r5", "t5", 1, "cancelled", iso(a + minute), iso(a + 3 * minute), startedAt=None)   # it never began, though its order is there
        self.x(f"INSERT INTO {P}subagents VALUES('t5','cancelled',?,?)", iso(a + minute), iso(a + 3 * minute))
        self.x(f"INSERT INTO {P}turn_items VALUES('m5','t5',1,'user_message','completed',?,json_object('runId','r5'))", iso(a + minute))
        self.assertEqual(self.steps("2026-07-03"), [("Run 0", a, "working"), ("Run 1", a, "working"), ("Run 4", a, "working"), ("Run 4", a, "done"), ("Run 0", a + 2 * minute, "failed")])
        self.assertNotIn("Run 5", [u["title"] for u in self.feed.history("2026-07-03")["units"]])

    def steps(self, day):
        """Every status in a past day."""
        self.feed.cache.clear()
        past = self.feed.history(day)
        return [(past["units"][n]["title"], t, what[0]) for t, n, kind, *what in past["events"] if kind == "status"]

    def test_a_subagent_that_was_called_again_rests_in_between(self):
        """T3 has one row for a subagent that the agent program starts itself, with the times of its last call."""
        (a, b), minute = midnights("2026-07-03"), 60000
        self.x(f"DELETE FROM {P}runs"); self.x(f"DELETE FROM {P}turn_items")
        at = lambda clock: a + (int(clock[:2]) * 60 + int(clock[3:])) * minute
        did = (("09:00", "user_message"), ("09:01", "command_execution"), ("09:30", "command_execution"), ("09:31", "assistant_message"),   # the second command took long
               ("12:00", "user_message"), ("12:01", "command_execution"),   # stopped in the middle
               ("14:00", "user_message"), ("14:05", "assistant_message"), ("15:00", "command_execution"), ("15:02", "assistant_message"),   # called again without a message
               ("16:00", "user_message"), ("16:20", "assistant_message"), ("16:20", "user_message"), ("17:00", "assistant_message"),   # called again in the moment of its answer
               ("18:00", "user_message"), ("18:01", "assistant_message"))
        for n, (clock, ty) in enumerate(did):
            self.x(f"INSERT INTO {P}turn_items VALUES(?,'b',?,?,'completed',?,'{{}}')", f"b{n}", n, ty, iso(at(clock)))
        self.x(f"UPDATE {P}subagents SET status='completed',started_at=?,completed_at=?", iso(at("18:00") + 100), iso(at("18:01") + 100))
        early = [("Task b", at(clock), status) for clock, status in (("09:00", "working"), ("09:31", "done"), ("12:00", "working"), ("12:01", "done"), ("14:00", "working"), ("14:05", "done"), ("15:00", "working"), ("15:02", "done"), ("16:00", "working"), ("17:00", "done"))]
        self.assertEqual(self.steps("2026-07-03"), early + [("Task b", at("18:00"), "working"), ("Task b", at("18:00") + 100, "working"), ("Task b", at("18:01") + 100, "done")])
        self.x(f"UPDATE {P}subagents SET started_at=?,completed_at=?", iso(b + minute), iso(b + 2 * minute))   # called once more on the next day
        self.assertEqual(self.steps("2026-07-03"), early + [("Task b", at("18:00"), "working"), ("Task b", at("18:01"), "done")])
        self.x(f"DELETE FROM {P}subagents")   # an imported conversation has no such row
        self.x(f"UPDATE {P}turn_items SET updated_at=? WHERE turn_item_id=?", iso(b - minute), f"b{len(did) - 1}")   # the answer took until just before midnight
        self.assertEqual(self.steps("2026-07-03"), early + [("Task b", at("18:00"), "working")])

    def test_a_past_day_ends_at_midnight_also_when_the_clocks_change(self):
        zone = os.environ.get("TZ")
        def back():
            os.environ.pop("TZ") if zone is None else os.environ.update(TZ=zone)
            time.tzset()
        self.addCleanup(back)
        os.environ["TZ"] = "America/Los_Angeles"; time.tzset()
        for day, start, hours in (("2026-03-08", "2026-03-08T08:00:00Z", 23), ("2026-11-01", "2026-11-01T07:00:00Z", 25), ("2026-07-04", "2026-07-04T07:00:00Z", 24)):
            for feed in (self.feed, DemoFeed()):
                with mock.patch.object(DemoFeed, "step", autospec=True) as step:
                    past = feed.history(day)
                self.assertEqual((past["from"], (past["to"] - past["from"]) / 3600000), (ms(start), hours), day)
                self.assertEqual(step.call_count, 0 if feed is self.feed else hours * 900, day)

    def test_a_past_day_without_runs_that_never_began(self):
        t = now() - 1000
        self.x(f"UPDATE {P}runs SET status='completed',completed_at=?", iso(t))
        self.run_row("r2", "a", 2, "queued", iso(t + 5), startedAt=None)
        self.run_row("r3", "a", 3, "cancelled", iso(t - 5), iso(t + 9), startedAt=None)
        for run in ("r2", "r3"):
            self.x(f"INSERT INTO {P}turn_items VALUES(?1,'a',3,'user_message','completed',?2,json_object('runId',?1))", run, iso(t - 5))
        events = self.feed.history(time.strftime("%Y-%m-%d"))["events"]
        self.assertEqual([e[3] for e in events if e[1] == 0 and e[2] == "status"], ["working", "done"])
        self.assertNotIn("order", [e[2] for e in events])

    def test_a_run_that_waits_for_its_checkpoint_is_at_work(self):
        self.x(f"UPDATE {P}runs SET status='waiting'")
        self.assertEqual((self.tick(), self.unit("a")["status"]), ([], "working"))

    def test_limits_skip_bad_times(self):
        files = self.home.parent / "caches"
        files.mkdir()
        good = {"label": "Weekly", "usedPercent": 15}
        for i, at in enumerate((None, 42, iso(now()))):
            windows = [{**good, "resetsAt": 42}, {**good, "resetsAt": "yesterday"}, good]
            (files / f"{i}.json").write_text(json.dumps({"driver": "Codex", "usageLimits": {"checkedAt": at, "windows": windows}}))
        self.assertEqual([(x["name"], x["left"]) for x in self.late().limits], [("Codex · Weekly", 85)])

    def test_the_limits_are_read_from_t3s_files(self):
        files, t = self.home.parent / "caches", now()
        files.mkdir()
        seen = {"checkedAt": iso(t), "windows": [{"id": "5h", "label": "5 hours", "usedPercent": 30, "resetsAt": iso(t + 60000), "windowDurationMins": 300}, {"id": "w", "label": "Weekly", "usedPercent": 95}]}
        for name, body in (("claudeAgent", {"driver": "claudeAgent", "displayName": "Claude", "usageLimits": seen}), ("codex", {"driver": "codex", "usageLimits": {"checkedAt": iso(t), "windows": []}}),
                           ("old", {"driver": "old", "usageLimits": {**seen, "checkedAt": iso(t - 86400000)}}), ("none", {"driver": "none"}), ("list", [])):
            (files / f"{name}.json").write_text(json.dumps(body))
        (files / "half.json").write_text('{"driver": "x", "usage')
        feed = self.late()
        self.assertEqual([(x["name"], x["left"], x["resets"], x["span"]) for x in feed.state()["limits"]], [("Claude · 5 hours", 70, t + 60000, 18000000), ("Claude · Weekly", 5, None, None)])
        (files / "claude-work.json").write_text(json.dumps({"driver": "claudeAgent", "displayName": "Claude", "usageLimits": {**seen, "windows": seen["windows"][1:]}}))   # a second account, for which T3 has the same name
        feed.refresh_slow()
        self.assertEqual([x["name"] for x in feed.state()["limits"]], ["Claude (claude-work) · Weekly", "Claude (claudeAgent) · 5 hours", "Claude (claudeAgent) · Weekly"])

    def test_live_environment_uses_the_sending_nodes_record(self):
        (self.home / "environment-id").write_text("local")
        with mock.patch.dict(os.environ, T3_URL="https://t3.example"):
            self.feed.refresh_slow()
        self.x("CREATE TABLE peer_environment_links(environment_id,label,expires_at,last_reached_at,last_error,fenced)")
        self.x("INSERT INTO peer_environment_links VALUES('other','Workshop',?,NULL,NULL,1)", iso(now() + 60000))
        for col in ("subagent_id", "thread_id", "updated_at", "payload_json"):
            self.x(f"ALTER TABLE {P}subagents ADD COLUMN {col}")
        t = iso(now())
        # A local and remote agent can have the same thread ID.
        record = {"remoteChild": {"environmentId": "other", "threadId": "b", "title": "Job abroad"}}
        self.x(f"INSERT INTO {P}subagents VALUES(NULL,'pending',?,NULL,'task','a',?,?)", t, t, json.dumps(record))
        local = server.snapshot(self.feed, None)
        self.assertEqual(local["environments"][0]["working"], 0)
        self.assertNotIn("Job abroad", json.dumps(local))
        remote = server.snapshot(self.feed, "other")
        self.assertEqual([u["status"] for u in remote["units"]], ["queued"])
        self.assertEqual(remote["units"][0]["link"], "https://t3.example/other/b")
        self.assertEqual(remote["projects"][0]["name"], "harbor")
        self.x(f"UPDATE {P}subagents SET status='waiting' WHERE subagent_id='task'")
        self.assertEqual(server.snapshot(self.feed, "other")["environments"][0]["working"], 1)
        self.x("DELETE FROM peer_environment_links")
        self.assertEqual(server.snapshot(self.feed, "other")["units"], [])
        self.assertEqual(self.unit("b")["title"], "Task b")

    def test_the_link_follows_the_t3_server(self):
        (self.home / "environment-id").write_text("env1\n")
        with mock.patch.dict(os.environ):
            os.environ.pop("T3_URL", None)
            for text, want in (('{"origin": "http://127.0.0.1:13773"}', "http://127.0.0.1:13773"), ('{"origin": "http://127.0.0.1:9/"}', "http://127.0.0.1:9"), ("{", "http://localhost:3773")):
                (self.home / "server-runtime.json").write_text(text)
                self.feed.refresh_slow()
                self.assertEqual(self.unit("a")["link"], f"{want}/env1/a")
            os.environ["T3_URL"] = "https://t3.example"
            self.feed.refresh_slow()
            self.assertEqual(self.unit("a")["link"], "https://t3.example/env1/a")
            (self.home / "environment-id").unlink()   # T3 has written none yet
            self.feed.refresh_slow()
            self.assertIsNone(self.unit("a")["link"])

    def test_what_t3_does_itself_is_no_work_of_the_agent(self):
        self.x(f"DELETE FROM {P}turn_items")
        self.put("own", "command_execution", "completed", input=PREPARE, title="Workspace ready")
        self.put("ask", "user_message", "completed", text="Build the gate")
        self.put("cmd", "command_execution", "completed", input="ls")
        feed = self.late()
        self.assertEqual([(e["k"], e["w"]) for e in feed.log if e["p"] == "end"], [("order", ""), ("command", "ls")])
        self.assertEqual([feed.state()["totals"]["command"], next(u for u in feed.state()["units"] if u["id"] == "a")["n"]["command"]], [1, 1])
        self.assertEqual([c["w"] for c in feed.console(["a"])["a"]], ["ls"])
        self.assertEqual(([c["w"] for c in feed.unit("a")["recent"]], feed.unit("a")["asked"]), (["ls"], "Build the gate"))
        self.assertEqual([e[2] for e in feed.history(time.strftime("%Y-%m-%d"))["events"] if e[2] != "status"], ["order", "command"])

    def test_old_tools_count_like_new_ones(self):
        for tool in ("Read", "Edit", "Bash", "Other"):
            self.put(tool, "dynamic_tool", "completed", toolName=tool)
        self.put("open", "dynamic_tool", "running", toolName="Read")
        self.tick()
        self.counted(command=2, read=1, edit=1, tool=1)

    def test_arrival_keeps_its_original_counts_and_context(self):
        t = iso(now())
        self.x(f"INSERT INTO {P}threads VALUES('c','p','Task c',?,?,NULL,NULL,'{{}}','codex','full-access')", t, t)
        self.run_row("rc", "c", 1, "running", t)
        self.x(f"INSERT INTO {P}provider_turns VALUES('c','pt',?)", '{"tokenUsage":{"usedTokens":1500}}')
        self.item("first", "c", "completed", "First command")
        self.tick()
        arrived = next(e["unit"] for e in self.feed.log if e["p"] == "arrive")
        self.assertEqual((arrived["n"], arrived["ctx"]), ({}, [1500, None, None]))
        self.assertEqual(self.unit("c")["n"], {"command": 1})
        self.x(f"UPDATE {P}threads SET title='Later',updated_at=? WHERE thread_id='c'", iso(now()))
        self.tick()
        self.assertEqual(arrived["title"], "Task c")

    def test_each_job_is_counted_once(self):
        """A new thread arrives together with its first rows, and one of them is still open."""
        t = iso(now())
        self.x(f"INSERT INTO {P}threads VALUES('c','p','Task c',?,?,NULL,NULL,'{{}}','claudeAgent','full-access')", t, t)
        self.run_row("rc", "c", 1, "running", t)
        for key, tid, ty, status, given in (("c1", "c", "command_execution", "completed", PREPARE), ("c2", "c", "user_message", "completed", ""), ("c3", "c", "command_execution", "failed", "ls"),
                                            ("c4", "c", "command_execution", "running", "make"), ("a1", "a", "command_execution", "running", "make")):
            self.x(f"INSERT INTO {P}turn_items VALUES(?,?,?,?,?,?,json_object('input',?,'startedAt',?))", key, tid, int(key[1]), ty, status, t, given, t)
        late = self.late()   # it starts while the two commands run
        self.tick()
        for feed in (self.feed, late):
            self.assertEqual([(feed.units[u]["n"], feed.units[u]["fails"]) for u in "ca"], [({"command": 1, "order": 1}, 1), ({"command": 1}, 0)])
        self.x(f"UPDATE {P}turn_items SET status='completed' WHERE status='running'")
        self.tick(); late.items()
        for feed in (self.feed, late):
            self.assertEqual([feed.units[u]["n"]["command"] for u in "ca"], [2, 2])
            self.assertEqual((feed.state()["totals"]["command"], feed.state()["totals"]["order"]), (4, 1))

    def test_tokens_burned_24h_by_provider_and_handoff(self):
        """24h burned tokens aggregate turnTokenUsage by actual provider turn (even after handoffs) and skip old turns."""
        self.assertEqual(self.feed.state()["tokens"], [])   # legacy fixture without started_at degrades safely
        self.x(f"ALTER TABLE {P}provider_turns ADD COLUMN started_at TEXT")
        self.x(f"ALTER TABLE {P}provider_threads ADD COLUMN provider_instance_id TEXT")
        t_now = now()
        fresh, old = iso(t_now - 3600000), iso(t_now - 30 * 3600000)
        self.x(f"INSERT INTO {P}threads VALUES('loc','p','Local task',?,?,NULL,NULL,?,'ollama','full-access')", fresh, fresh, json.dumps({"modelSelection": {"model": "qwen3-coder"}}))
        self.x(f"INSERT INTO {P}threads VALUES('ho','p','Handed off',?,?,NULL,NULL,?,'gemini','full-access')", fresh, fresh, json.dumps({"modelSelection": {"model": "gemini-4-neon-high"}}))
        self.x(f"INSERT INTO {P}provider_threads(thread_id,provider_thread_id,provider_instance_id) VALUES('loc','pt-loc','ollama')")
        self.x(f"INSERT INTO {P}provider_threads(thread_id,provider_thread_id,provider_instance_id) VALUES('ho','pt-codex','codex')")
        self.x(f"INSERT INTO {P}provider_turns(thread_id,provider_thread_id,payload_json,started_at) VALUES('loc','pt-loc',?,?)",
               json.dumps({"turnTokenUsage": {"inputTokens": 2000000, "cachedInputTokens": 1500000, "outputTokens": 50000}}), fresh)
        self.x(f"INSERT INTO {P}provider_turns(thread_id,provider_thread_id,payload_json,started_at) VALUES('ho','pt-codex',?,?)",
               json.dumps({"turnTokenUsage": {"inputTokens": 5000000, "cachedInputTokens": 4500000, "outputTokens": 100000, "models": ["gpt-5.6-luna"]}}), fresh)
        self.x(f"INSERT INTO {P}provider_turns(thread_id,provider_thread_id,payload_json,started_at) VALUES('loc','pt-loc',?,?)",
               json.dumps({"turnTokenUsage": {"inputTokens": 9999999, "cachedInputTokens": 0, "outputTokens": 1000}}), old)
        feed = self.late()
        self.assertEqual(feed.state()["tokens"], [
            {"provider": "codex", "total": 5100000, "input": 5000000, "cached": 4500000, "output": 100000, "turns": 1},
            {"provider": "local", "total": 2050000, "input": 2000000, "cached": 1500000, "output": 50000, "turns": 1},
        ])

    def test_local_subagents_without_child_thread_appear_as_apprentices(self):
        """A local subagents row with child_thread_id IS NULL appears as a working apprentice and transitions cleanly."""
        self.x(f"ALTER TABLE {P}subagents ADD COLUMN subagent_id TEXT")
        self.x(f"ALTER TABLE {P}subagents ADD COLUMN thread_id TEXT")
        self.x(f"ALTER TABLE {P}subagents ADD COLUMN updated_at TEXT")
        self.x(f"ALTER TABLE {P}subagents ADD COLUMN payload_json TEXT")
        t_now = iso(now())
        self.x(f"INSERT INTO {P}subagents(subagent_id,thread_id,child_thread_id,status,started_at,completed_at,updated_at,payload_json) VALUES('s1','a',NULL,'running',?,NULL,?,?)",
               t_now, t_now, json.dumps({"title": "Inspect gameplay loop", "prompt": "Audit the 5 lanes", "model": "claude-sonnet-5-6", "driver": "claudeAgent"}))
        self.x(f"INSERT INTO {P}subagents(subagent_id,thread_id,child_thread_id,status,started_at,completed_at,updated_at,payload_json) VALUES('s-rem','a',NULL,'running',?,NULL,?,?)",
               t_now, t_now, json.dumps({"title": "Remote task", "remoteChild": {"environmentId": "peer-1", "threadId": "r1"}}))
        feed = self.late()
        units = {u["id"]: u for u in feed.state()["units"]}
        self.assertIn("sub:s1", units)
        self.assertNotIn("sub:s-rem", units)
        sub = units["sub:s1"]
        self.assertEqual((sub["parent"], sub["project"], sub["status"], sub["provider"], sub["title"]), ("a", "p", "working", "claude", "Inspect gameplay loop"))
        self.assertEqual(feed.unit("sub:s1")["asked"], "Audit the 5 lanes")
        self.x(f"UPDATE {P}subagents SET status='completed',completed_at=?,updated_at=?,payload_json=? WHERE subagent_id='s1'",
               t_now, t_now, json.dumps({"title": "Inspect gameplay loop", "prompt": "Audit the 5 lanes", "result": "All 5 lanes clean"}))
        feed.db.close()
        feed.round(True)
        self.assertEqual(feed.units["sub:s1"]["status"], "done")
        self.assertEqual(feed.unit("sub:s1")["said"], "All 5 lanes clean")

    def test_t3_is_closed_and_the_folder_read_only_until_t3_starts(self):
        self.db.execute("PRAGMA journal_mode=WAL")
        self.x("DELETE FROM scheduled_tasks")
        self.feed.db.close()
        self.db.close()
        for left in self.home.glob("statev2.sqlite-*"):   # Apple's SQLite keeps them when it closes
            left.unlink()
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), ["statev2.sqlite"])
        self.home.chmod(0o555)
        self.start()
        self.assertEqual((self.unit("a")["status"], self.tick()), ("working", []))
        self.home.chmod(0o755)
        self.db = sqlite3.connect(self.path)
        self.x(f"UPDATE {P}runs SET status='completed'")
        self.assertEqual((self.tick(), self.feed.replaced()), ([("a", "status", "status", "done", "")], False))
        os.replace(self.path, self.home / "old")
        self.assertFalse(self.feed.replaced())
        self.path.write_bytes(b"")
        self.assertTrue(self.feed.replaced())

    def test_without_t3_the_server_says_what_to_do(self):
        env = {k: v for k, v in os.environ.items() if k != "T3_USERDATA"}
        done = subprocess.run([sys.executable, ROOT / "server.py", "--port", "0"], env={**env, "T3CODE_HOME": self.dir.name + "/none"}, capture_output=True, text=True, timeout=20)
        self.assertEqual(done.returncode, 1)
        self.assertIn(f"No T3 Code data to read in {self.dir.name}/none/userdata/statev2.sqlite", done.stderr)
        self.assertNotIn("Traceback", done.stderr)


class Tools(unittest.TestCase):
    def test_each_instrument(self):
        for x, names in {
            "console": ["Bash", "run_command", "exec"], "hammer": ["Edit", "write_file", "NotebookEdit"], "book": ["Read", "view_file", "ReadMcpResourceTool"],
            "lens": ["Grep", "ToolSearch", "mcp__t3-code__t3_thread_search"], "orb": ["WebSearch", "search_web"],
            "portal": ["WebFetch", "mcp__playwright__browser_click", "mcp__claude-in-chrome__navigate", "mcp__t3-code__preview_open", "mcp__t3-code__device_list"],
            "memory": ["mcp__memory__search_nodes", "mcp__team-memory__save"],
            "letter": ["SendMessage", "mcp__t3-code__t3_thread_send_attachments", "mcp__gmail__get_thread", "mcp__slack__post_message"],
            "horn": ["Agent", "TaskStop", "mcp__t3-code__delegate_task"], "clock": ["Monitor", "CronCreate", "mcp__t3-code__list_scheduled_tasks", "mcp__t3-code__t3_background_wait"],
            "list": ["todo", "Skill", "StructuredOutput"], "key": ["mcp__t3-code__request_secret"], "levers": ["mcp__t3-code__t3_project_list", "mystery"],
        }.items():
            self.assertEqual([ins.instrument("dynamic_tool", n)[0] for n in names], [x] * len(names), x)
        self.assertEqual(ins.instrument("reasoning"), ("quill", "think", ""))
        self.assertEqual([ins.instrument(t)[0] for t in ("command_execution", "file_change", "subagent", "secret_request", "todo_list")], ["console", "hammer", "horn", "key", "list"])
        self.assertEqual([ins.instrument("dynamic_tool", n)[2] for n in ("mcp__memory__search_nodes", "mcp__notes__notes_find", "mcp__t3-code__t3_background_wait", "Read")], ["memory: search nodes", "notes: find", "t3: background wait", "Read"])

    def test_own_additions(self):
        """What a local.py can add: an instrument for your own tools and the wording of your own hooks."""
        gate = re.compile(r"The gate says no: (.*)", re.S)
        with mock.patch.dict(ins.OWN, {"My-Notes": "memory", "lookUp_": "lens"}), mock.patch.object(ins, "HOOKS", [gate, *ins.HOOKS]), mock.patch("live.LOCAL", ["My-Model"]):
            self.assertEqual([ins.instrument("dynamic_tool", n)[0] for n in ("mcp__my-notes__get", "mcp__books__Lookup_word", "mcp__other__get")], ["memory", "lens", "levers"])
            self.assertEqual([provider("opencode", m) for m in ("My-Model-7b", "x/my-model", "another")], ["local", "local", "other"])
            self.assertEqual([ins.refusal(None, x) for x in ("The gate says no: Too late", "Error: PreToolUse:Bash hook error: No")], [("hook", "Too late"), ("hook", "No")])
        self.assertEqual((ins.instrument("dynamic_tool", "mcp__my-notes__get")[0], ins.refusal(None, "The gate says no: Too late")), ("levers", None))

    def test_refusals(self):
        for kind, head, want in (
            (None, "Error: PreToolUse:Write hook error: Not there", ("hook", "Not there")), (None, "PreToolUse:mcp__notes__add hook error: No\nnot today", ("hook", "No not today")),
            (None, 'Error: PreToolUse:Bash hook error: [python3 "$DIR"/hooks/no.py]: gate: not from here.\n', ("hook", "gate: not from here.")), ("permission-rule", "Error: Permission to use Bash with command git push has been denied.", ("rule", "Permission to use Bash with command git push has been denied.")),
            (None, "Error: Claude Code's removal safety check denied this command", ("check", "removal safety check")),
            (None, "Claude Code's removal safety check denied this command; the user did not reject it. The command did not run. Do not bypass it. Warning: Dangerous rm operation on possibly-empty variable path: "
                   "$T/x in `rm -f $T/x` (rewrite it as \"${T:?}\"/x or use a literal path)", ("check", "Dangerous rm operation on possibly-empty variable path: $T/x in `rm -f $T/x`")),
            (None, "Error: Claude Code's removal safety check denied this command; no. Warning: It can't rule out a dangerous removal. Read the command.", ("check", "It can't rule out a dangerous removal")),
            ("permission-rule", "Error: Claude V2 adapter has no active turn for x", ("t3", "no active turn for this tool request")),
            ("permission-rule", "Denied by settings\nmore", ("rule", "Denied by settings")), ("permission-rule", None, ("rule", "it gives no reason")),
            ("user-rejected", "", ("user", "you said no")), ("refused", None, ("user", "you said no")), ("permission-rule", "Error: User declined tool execution.", ("user", "you said no")), ("declined", None, ("user", "you said no")),
            ("permission-rule", "Error: The user declined this tool call and said:\nUse the test server", ("user", "Use the test server")), ("declined", "Too risky here", ("check", "Too risky here")), ("cancelled", "", "stop"), ("interrupted", "", "stop"),
            (None, "grep: the docs say PreToolUse:Bash hook error: x", None), (None, "exit 1\nError: PreToolUse:Bash hook error: x", None)):
            self.assertEqual(ins.refusal(kind, head), want, head)
        self.assertEqual(outcome("failed", None, "see PreToolUse:Bash hook error: x"), ("fail", "", ""))
        self.assertEqual([outcome("cancelled", x, None) for x in ("declined", None)], [("block", "user", "you said no"), ("stop", "", "")])
        self.assertEqual([outcome(x, "refused", None)[0] for x in ("failed", "cancelled", "interrupted")], ["block"] * 3)
        self.assertEqual(outcome("interrupted", "user-rejected", None), ("stop", "", ""))

    def test_masking(self):
        for text, want in (
            ("TOKEN=abc123", "TOKEN=•••"), ("export GITHUB_TOKEN='a b'", "export GITHUB_TOKEN='•••'"), ('{"api_key": "xyz", "n": 1}', '{"api_key": "•••", "n": 1}'),
            ("password: hunter2", "password: •••"), ("tool --client-secret s3cr3t -v", "tool --client-secret ••• -v"), ("Authorization: Bearer abc.def9", "Authorization: Bearer •••"),
            ("https://me:pw@host/x", "https://me:•••@host/x"), ("key ghp_abcdefghij1234 here", "key ••• here"), ("sk-proj-abcdefgh12345678", "•••"),
            ("-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----", "•••"), ("v Zm9vYmFyQmF6UXV4MTIzNDU2Nzg5MGFiY0RFRg v", "v ••• v"),
            ("K=/9j/4AAQSkZJRgABAQAAAQABAAD2wBDAAgGBgcGBQgHBwcJCQgKDBQNDA", "•••"), ("S=/tmp/a/Zm9vYmFyQmF6UXV4MTIzNDU2Nzg5MGFiY0RFRg/b", "S=/tmp/a/•••/b")):
            self.assertEqual(ins.mask(text), want, text)
        for text in ("commit 9be01d7c80f2b407d4aa91a7c3e54f2c9a1b2c3d", "sha256:" + "0a1b2c3d" * 8, "/home/u/Documents/Archive26/Projects/Notes2026/Plan.md", "token = get_token()",
                     "max_tokens: 100 usedTokens=5", "def f(password: str, token=None):", 'curl -H "Authorization: Bearer $TOKEN"', "TOKEN_FILE=/etc/x", "S=/tmp/claude-1000/-home-u/1b9d6bcd-bbfd-4b2d-9b5d-ab8dfbbd4bed/pad; ls $S", "const InternationalizationOfDocumentation = 1"):
            self.assertEqual(ins.mask(text), text)


class Demo(unittest.TestCase):
    def test_demo_approval_is_held_in_both_views(self):
        feed = DemoFeed()
        self.assertEqual(feed.console(["demo-1"])["demo-1"][-1]["s"], "held")
        self.assertEqual(feed.unit("demo-1")["recent"][0]["s"], "held")
        feed.wait("demo-1", now(), permission=False)
        self.assertEqual(feed.console(["demo-1"])["demo-1"][-1]["s"], "held")
        self.assertEqual(feed.unit("demo-1")["recent"][0]["s"], "held")

    def test_the_demo_serves_every_field(self):
        f, t = DemoFeed(t=10**12), 10**12
        for i in range(600):
            f.step(t + i * 1000)
        g = DemoFeed(t=t)
        self.assertTrue(any(u["status"] == "waiting" and u["ask"]["options"] == ALLOW for u in g.units.values()))
        state = f.state()
        self.assertTrue({"tools", "refused"} <= set(state) and {"mode", "ask", "blocks"} <= set(state["units"][0]))
        self.assertEqual({x for x, _ in g.tools} | {"quill"} >= set(ins.KINDS) - {"quill"}, True)
        calls = f.console(list(f.units), 12)
        self.assertEqual(len(calls), 12)
        self.assertTrue(all({"t", "d", "x", "w", "l", "s", "in", "out", "cut", "code"} <= set(c) for rows in calls.values() for c in rows))

    def test_invented_parallel_commands_and_background_servers(self):
        t = 10**12
        f = DemoFeed(t=t)
        seen, ended, running, rest = set(), set(), {}, False
        for i in range(1200):
            when = t + i * 1000
            f.step(when)
            for uid, calls in f.commands().items():
                seen.add(sum(not c.get("bg") for c in calls))
                for c in calls:
                    if c.get("bg"):
                        rest |= f.units[uid]["status"] == "done"
                        self.assertLess(when - c["t"], 240000)
                    else:
                        running[c["j"]] = when
            while f.log:
                e = f.log.popleft()
                if e["p"] == "end":
                    ended.add(e["j"])
        self.assertTrue({1, 2, 3, 4} <= seen and rest)
        self.assertTrue(all(j in ended or last == when for j, last in running.items()))

    def test_the_invented_contexts_grow_and_are_shortened(self):
        f, t, seen = DemoFeed(t=10**12), 10**12, {}
        fell = 0
        for i in range(3000):
            f.step(t + i * 1000)
            for uid, u in f.units.items():
                self.assertEqual(u["ctx"] is None, u["provider"] == "gemini")
                if u["ctx"]:
                    used, limit, room = u["ctx"]
                    self.assertTrue(0 < used <= limit <= room, u["ctx"])
                    fell += used < seen.get(uid, 0) / 2
                    seen[uid] = used
        self.assertGreater(fell, 0)

    def test_the_invented_computer_tells_what_a_real_one_does(self):
        for t in range(0, 400, 7):
            with mock.patch("time.time", lambda: 1.8e9 + t):
                r = DemoMachine().shown()
            self.assertEqual(set(r), {"t", "cpu", "ram", "swap", "gpus"})
            self.assertEqual({g["maker"] for g in r["gpus"]}, {"nvidia", "amd", "intel"})
            for g in r["gpus"]:
                self.assertEqual(set(g), set(gpu("", "", "")))
                self.assertTrue(g["asleep"] and g["load"] is None or 0 <= g["load"] <= 100 and 0 <= g["used"] <= g["total"], g)
            self.assertTrue(0 <= r["cpu"]["load"] <= 100 and 0 <= r["ram"]["used"] <= r["ram"]["total"])


class Web(unittest.TestCase):
    def setUp(self):
        web = self.web = server.Server(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)

    def get(self, name):
        ask = urllib.request.Request(f"http://127.0.0.1:{self.web.server_address[1]}/{name}", headers={"Accept-Encoding": "gzip"})
        with urllib.request.urlopen(ask, timeout=5) as r:
            return r.headers, r.read()

    def told(self, name):
        head, body = self.get(name)
        return json.loads(gzip.decompress(body) if head["Content-Encoding"] == "gzip" else body)

    def test_the_computer_is_told_with_the_state_and_with_the_events(self):
        feed, told = DemoFeed(), []
        class One:
            def shown(self): return told[-1]
        with mock.patch.object(server.Handler, "feed", feed), mock.patch.object(server.Handler, "machine", One()):
            for reading in (None, {"t": 1, "gpus": []}):
                told.append(reading)
                state, events = map(self.told, ("api/state", "api/events?after=0"))
                self.assertEqual((state["machine"], events["machine"]), (reading, reading))
                self.assertEqual((state["run"], events["run"]), (server.Handler.run,) * 2)
                self.assertTrue({"units", "cursor"} <= set(state) and "cursor" in events)

    def test_linked_snapshots_do_not_borrow_local_data(self):
        with mock.patch.object(server.Handler, "feed", DemoFeed()), mock.patch.object(server.Handler, "machine", DemoMachine()):
            local = self.told("api/state")
            peer = self.told("api/state?env=studio")
            self.assertEqual(peer["environment"], "studio")
            self.assertEqual(len(peer["units"]), local["environments"][0]["working"])
            self.assertNotIn("machine", peer)
            self.assertFalse(peer["limits"] or peer["refused"] or peer["music"])
            for gone in ("", "removed"):
                state = self.told("api/state?env=" + gone)
                self.assertEqual((state["units"], state["projects"]), ([], []))
            for route in ("events", "unit", "console", "days", "history"):
                with self.assertRaises(urllib.error.HTTPError) as err:
                    self.get(f"api/{route}?env=studio&id=demo-3")
                self.assertEqual(err.exception.code, 404)
                err.exception.close()

    def test_every_start_of_the_server_has_its_own_mark(self):
        say = [sys.executable, "-c", "import server; print(server.Handler.run)"]
        marks = [subprocess.run(say, cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip() for _ in range(2)]
        self.assertTrue(all(marks) and len(set(marks)) == 2, marks)

    def test_the_start_does_not_wait_for_a_name_service(self):
        with mock.patch.object(socket, "getfqdn") as name, mock.patch.object(socket, "gethostbyaddr") as address:
            server.Server(("127.0.0.1", 0), server.Handler).server_close()
        self.assertEqual((name.call_count, address.call_count), (0, 0))

    def test_it_ends_in_order(self):
        for how in (signal.SIGINT, signal.SIGTERM):
            game = subprocess.Popen([sys.executable, "-B", ROOT / "server.py", "--demo", "--port", "0"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            game.stdout.readline(); game.send_signal(how)
            self.assertEqual((game.communicate(timeout=20)[1], game.returncode), ("", 0))

    def test_a_port_in_use_is_told_in_words(self):
        port = self.web.server_address[1]
        done = subprocess.run([sys.executable, "-B", ROOT / "server.py", "--demo", "--port", str(port)], capture_output=True, text=True, timeout=20)
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn(f"Port {port} cannot be used", done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_own_additions_come_from_a_local_file(self):
        with tempfile.TemporaryDirectory() as d:
            for file in ROOT.glob("*.py"):
                shutil.copy(file, d)
            Path(d, "local.py").write_text("import instruments\nprint('added to', len(instruments.OWN), flush=True)\n")
            game = subprocess.Popen([sys.executable, "-B", Path(d, "server.py"), "--demo", "--port", "0"], stdout=subprocess.PIPE, text=True)
            said = game.stdout.readline(), game.stdout.readline()
            game.terminate(); game.communicate(timeout=20)
        self.assertEqual(said[0], "added to 0\n")
        self.assertIn("Vibe Castle (demo)", said[1])

    def test_code_is_sent_packed(self):
        head, body = self.get("sound.js")
        self.assertEqual(head["Content-Encoding"], "gzip")
        self.assertEqual(gzip.decompress(body), (ROOT / "web/sound.js").read_bytes())

    def test_your_own_music_is_listed_and_sent(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(server.Handler, "feed", DemoFeed()), mock.patch.object(server.Handler, "machine", DemoMachine()):
            web, piece = Path(d).resolve() / "web", bytes(5000)
            folder = web / "music"
            with mock.patch.object(server, "WEB", web):
                self.assertEqual(self.told("api/state")["music"], [])   # the game comes without the folder
                folder.mkdir(parents=True)
                self.assertEqual(self.told("api/state")["music"], [])
                for file in (folder / "My piece #1, Größe 100%.mp3", folder / "B.MP3", folder / "._B.MP3", folder / "notes.txt", web.parent / "outside.mp3"):
                    file.write_bytes(piece)
                (folder / "album.mp3").mkdir()
                (folder / "link.mp3").symlink_to(web.parent / "outside.mp3")
                names = self.told("api/state")["music"]
                self.assertEqual(names, ["B.MP3", "My piece #1, Größe 100%.mp3"])
                for name in names:
                    head, body = self.get("music/" + urllib.parse.quote(name, safe=""))
                    self.assertEqual((head["Content-Type"], head["Content-Encoding"], body), ("audio/mpeg", None, piece))
                for name, code in {"music/link.mp3": 404, "music/album.mp3": 404, "music/notes.txt": 404, "music/none.mp3": 404, "..%2foutside.mp3": 404, "music/..%2F..%2Foutside.mp3": 404,
                                   urllib.parse.quote(str(web.parent / "outside.mp3"), safe=""): 404, "music/%00.mp3": 400}.items():
                    with self.assertRaises(urllib.error.HTTPError) as said:
                        self.get(name)
                    said.exception.close()
                    self.assertEqual(said.exception.code, code, name)

    def test_half_an_emoji_does_not_stop_the_feed(self):
        feed = DemoFeed()
        uid = next(iter(feed.units))
        feed.units[uid]["title"] = "Paint the door \ud83d"
        with mock.patch.object(server.Handler, "feed", feed), mock.patch.object(server.Handler, "machine", DemoMachine()):
            self.assertEqual({u["id"]: u["title"] for u in self.told("api/state")["units"]}[uid], "Paint the door ?")


class Telemetry(Live):
    def test_pr_cache_plan_handoff_merge_and_burn(self):
        t = now()
        self.x(f"CREATE TABLE {P}plans(thread_id,status,payload_json)")
        self.x(f"CREATE TABLE {P}context_transfers(source_thread_id,target_thread_id,type,source_provider,target_provider,updated_at)")
        self.start()
        pr_open = {"number": 42, "url": "https://private.example/pr/42",
                   "snapshot": {"state": "open", "title": "Secret PR title", "isDraft": False, "additions": 320, "deletions": 45,
                                "changedFiles": 7, "checksState": "passing", "reviewDecision": "approved", "mergeability": "mergeable"}}
        self.x(f"UPDATE {P}threads SET updated_at=?,payload_json=? WHERE thread_id='a'",
               iso(t), json.dumps({"modelSelection": {"model": "claude-opus-5-6"}, "branch": "feat/castle-fx", "pullRequests": [pr_open]}))
        self.x(f"INSERT INTO {P}plans VALUES('a','active',?)",
               json.dumps({"steps": [{"status": "completed", "text": "Secret step 1"}, {"status": "running", "text": "Secret step 2"}, {"status": "pending", "text": "Secret step 3"}]}))
        self.turn("one", usedTokens=120000, maxTokens=200000, inputTokens=100000, cachedInputTokens=84000, updatedAt=iso(t))
        self.tick()
        u = self.unit("a")
        self.assertEqual(u["branch"], "feat/castle-fx")
        self.assertEqual(u["plan"], [1, 1, 3])
        self.assertEqual(u["cache"][0], 0.84)
        self.assertEqual((u["pr"]["n"], u["pr"]["checks"], u["pr"]["review"], u["pr"]["add"]), (42, "pass", "approved", 320))
        dumped = json.dumps(self.feed.state())
        self.assertNotIn("Secret PR title", dumped)
        self.assertNotIn("private.example", dumped)
        self.assertNotIn("Secret step", dumped)
        # Merge and provider handoff emit live events
        pr_merged = {**pr_open, "snapshot": {**pr_open["snapshot"], "state": "merged"}}
        self.x(f"UPDATE {P}threads SET updated_at=?,payload_json=? WHERE thread_id='a'",
               iso(t + 1000), json.dumps({"modelSelection": {"model": "claude-opus-5-6"}, "pullRequests": [pr_merged]}))
        self.x(f"INSERT INTO {P}context_transfers VALUES('a','a','provider_handoff','claude','codex',?)", iso(t + 1000))
        evs = self.tick()
        self.assertIn(("a", "merge", "merge", "ok", "PR #42"), evs)
        self.assertIn(("a", "handoff", "handoff", "codex", "claude"), evs)
        # Burn rate calculation from observed limit samples
        self.feed.with_burn([{"name": "Claude · 5-hour", "left": 60.0, "resets": t + 5 * 3600000, "at": t - 1800000}], t - 1800000)
        lims = self.feed.with_burn([{"name": "Claude · 5-hour", "left": 50.0, "resets": t + 5 * 3600000, "at": t}], t)
        self.assertEqual(lims[0]["burn"], 20.0)
        self.assertEqual(lims[0]["eta"], 9000000)


if __name__ == "__main__":
    unittest.main()
