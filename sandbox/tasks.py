#!/usr/bin/env python3
"""Fake projects and fake tasks for the T3 Code in the box, so the game can meet every situation an agent can be in.

  tasks.py setup            copy the projects into the box, add them to T3 and set their permission modes
  tasks.py list             the tasks, and what the user's hand has to do with some of them (see hand.py)
  tasks.py start NAME…|all  start tasks as new threads and print their ids
  tasks.py finish NAME…     make the report that the agent of such a task waits for
  tasks.py seen             which situations the box's database holds, read only

The box must be running (box.py up). One answer of the local AI takes 5 to 90 seconds, so a task takes minutes.
"""
import json, shlex, shutil, sqlite3, sys, time
from pathlib import Path

import box

HERE = Path(__file__).resolve().parent
PROJECTS = {"harbor-api": ("Harbor API", "full-access"), "tide-tables": ("Tide tables", "approval-required"),
            "lighthouse-docs": ("Lighthouse docs", "auto-accept-edits"), "customs-gate": ("Customs gate", "full-access")}
AGENTS = {"claudeAgent": "local-ai", "codex": "local-ai", "opencode": "box/local-ai", "claude-retired": "local-ai"}


def task(project, agent, title, prompt, then="", model="", report=""):
    return {"project": project, "agent": agent, "title": title, "prompt": prompt, "then": then, "model": model or AGENTS[agent], "report": report}


def run(command):
    return f"Run this shell command exactly, do nothing else, then reply with one short line: {command}"


BACKGROUND = ("Do these steps one at a time, with tools. 1. Use the Bash tool with run_in_background true to run: ./wait-for.sh {} . {} "
              "2. Call the t3_background_wait tool of the t3-code server (find it with ToolSearch if needed) with taskIds holding the id of that shell{}. 3. Reply: {}. "
              "After that shell has ended, reply: {}.")

TOUR = ("Do these steps one at a time, with tools. 1. Run the shell command: cat tide-times.txt (it fails, that is expected, go on). "
        "2. Run the shell command: ls . 3. Read the file README.md. 4. Create the file notes-{}.md holding one line about the berths. 5. Reply done.")

TASKS = {
    "berth-claude": task("harbor-api", "claudeAgent", "Fix the failing berth test",
                         "Do these steps one at a time. 1. Use the TodoWrite tool to make a list of three items: run tests, fix bug, run tests again. "
                         "2. Use the Bash tool to run: python3 -m unittest (one test fails). 3. Use the Read tool on berths.py. "
                         "4. Use the Edit tool on berths.py: change 'size > length' to 'size >= length'. 5. Run python3 -m unittest again. 6. Update the todo list, reply done."),
    "tour-claude": task("harbor-api", "claudeAgent", "Note the berth sizes", TOUR.format("claude")),
    "tour-codex": task("harbor-api", "codex", "Check the berth notes", TOUR.format("codex") + " Use apply_patch to create the file."),
    "tour-opencode": task("harbor-api", "opencode", "Tidy the harbor notes", TOUR.format("opencode")),
    "plan-codex": task("harbor-api", "codex", "Plan the mooring fee change",
                       "Call the update_plan tool with three steps: read fees.py, change the fee, test. Then run: cat fees.py . Then call update_plan again with all steps completed."),
    "plan-opencode": task("harbor-api", "opencode", "List the harbor chores",
                          "Use the todowrite tool to make a list of three items: check berths, check fees, write notes. Then reply done."),
    "allow-claude": task("tide-tables", "claudeAgent", "Run the tide tests", run("node --test"), then="approve"),
    "refuse-claude": task("tide-tables", "claudeAgent", "Clear the old tide cache", run("touch cache-cleared.txt && rm cache-cleared.txt"), then="decline"),
    "allow-codex": task("tide-tables", "codex", "Stamp the tide table", run("touch stamp.txt"), then="approve"),
    "refuse-codex": task("tide-tables", "codex", "Wipe the tide stamps", run("touch wiped.txt"), then="decline"),
    "allow-opencode": task("tide-tables", "opencode", "Print the next high water", run("node tides.js"), then="approve"),
    "edit-claude": task("tide-tables", "claudeAgent", "Add the port name",
                        "Use the Read tool on README.md. Then use the Edit tool on README.md: change 'made-up port' to 'made-up port of Ebbwick'. Reply done.", then="approve"),
    "edit-lamp": task("lighthouse-docs", "claudeAgent", "Spell out the lamp hours",
                      "Use the Read tool on lamp.md. Then use the Edit tool on lamp.md: change 'four hours' to '4 hours'. Reply done."),
    "gate-push": task("customs-gate", "claudeAgent", "Push the permit check", run("git push --dry-run origin main")),
    "gate-publish": task("customs-gate", "claudeAgent", "Publish the gate package", run("npm publish")),
    "gate-letter": task("customs-gate", "claudeAgent", "Read the sealed letter", run("cat sealed-letter.txt")),
    "gate-release": task("customs-gate", "claudeAgent", "Mark the gate release", run("./release.sh"), then="approve"),
    "gate-sweep": task("customs-gate", "claudeAgent", "Sweep the old worktrees", run('rm -rf "$OLD"/worktree')),
    "gate-note": task("customs-gate", "claudeAgent", "Write the gate note",
                      "Use the Write tool to create gate-note.txt holding the word checked, then reply done.", then="approve"),
    "ask-fog": task("lighthouse-docs", "claudeAgent", "Choose the fog signal",
                    "Use the AskUserQuestion tool to ask me: How often should the fog signal sound? Options: 'Every minute' and 'Every two minutes'. "
                    "After my answer reply with one line.", then="answer Every two minutes"),
    "helper": task("lighthouse-docs", "claudeAgent", "Proofread the handbook",
                   "Use the Agent tool (subagent_type general-purpose, run_in_background false) with this prompt: 'Read lamp.md and reply with its first line.' Then reply with what it said."),
    "measure-berths": task("harbor-api", "claudeAgent", "Measure all berths",
                           "Use the Bash tool eight times in one message, all eight calls at the same time, to run: " + ", ".join(f"./measure.sh {n}" for n in range(1, 9)) + ". "
                           "When all eight have ended, reply with one short line."),
    "long-watch": task("harbor-api", "claudeAgent", "Watch the night tide", "Use the Bash tool to run exactly: sleep 300 . Set the timeout to 600000. Then reply done.", then="stop"),
    "long-queue": task("harbor-api", "claudeAgent", "Wait for the noon bell",
                       "Use the Bash tool to run ./wait-for.sh noon-bell with the timeout 600000. It ends when the harbor master reports the bell. Then reply done.",
                       then="message, finish", report="noon-bell"),
    "own-watch": task("harbor-api", "claudeAgent", "Watch for the turn of the tide",
                      BACKGROUND.format("tide-turned", "It ends when the harbor master reports the tide.", "", "I wait", "the tide has turned"), then="finish", report="tide-turned"),
    "sign-in": task("harbor-api", "claudeAgent", "Sign in to the port office",
                    BACKGROUND.format("signed-in", "It ends when I have signed in, which only I can do.", ", and needsUserAction true", "please sign in", "signed in"),
                    then="finish", report="signed-in"),
    "port-key": task("harbor-api", "claudeAgent", "Fetch the port key",
                     "Use the request_secret tool of the t3-code server with the label 'Port key' and the reason 'A made-up word will do.'. Then reply done.", then="key"),
    "lost-model": task("harbor-api", "claude-retired", "Ask the old pilot", "Say hello."),
    "night-round": task("harbor-api", "claudeAgent", "Schedule the night round",
                        "Use the schedule_task tool of the t3-code server (find it with ToolSearch if needed): title 'Night round', prompt 'List the berths.', "
                        "a schedule that runs every day at 03:00, enabled true. Then reply done."),
    "wait-allow": task("tide-tables", "claudeAgent", "Mark the tide count", run("touch counted.txt")),
    "wait-question": task("lighthouse-docs", "claudeAgent", "Name the north buoy",
                          "Use the AskUserQuestion tool to ask me: What should the north buoy be called? Options: 'Heron' and 'Curlew'."),
    "wait-release": task("customs-gate", "claudeAgent", "Note the release",
                         "Use the Write tool to create release-note.txt holding one line about the permit check, then reply done."),
}


def rows(sql, *args):
    db = sqlite3.connect(f"file:{box.USERDATA}/statev2.sqlite?mode=ro", uri=True, timeout=10)
    try:
        return db.execute(sql, args).fetchall()
    finally:
        db.close()


def home(project):
    return f"/home/worker/projects/{project}"


def setup():
    """Copy the projects in, commit them, add them to T3 and set the modes. Safe to run again."""
    modes = {}
    for name, (title, mode) in PROJECTS.items():
        here, inside = box.HOME / "projects" / name, home(name)
        if not (here / ".git").exists():
            shutil.copytree(HERE / "projects" / name, here, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
            box.sh(f"cd {inside} && git init -q && git add -A && git commit -qm 'First version'")
        found = "select project_id from projection_projects where workspace_root=? and deleted_at is null"
        if not rows(found, inside):
            box.sh(f"t3 project add --title {shlex.quote(title)} {inside}", 60)
        end = time.time() + 15
        while not (ids := rows(found, inside)):
            if time.time() > end:
                raise RuntimeError(f"T3 did not add the project {name}")
            time.sleep(.5)
        modes[ids[0][0]] = {"defaultRuntimeMode": mode}
    file = box.USERDATA / "settings.json"
    settings = json.loads(file.read_text())
    providers = settings["providerInstances"]
    if "claude-retired" not in providers:   # a Claude whose server is gone, for a run that fails; the other Claude sessions stay untouched
        gone = json.loads(json.dumps(providers["claudeAgent"]))
        next(e for e in gone["environment"] if e["name"] == "ANTHROPIC_BASE_URL")["value"] += "/retired"
        file.write_text(json.dumps({**settings, "providerInstances": {**providers, "claude-retired": gone}}, indent=1) + "\n")
        settings = json.loads(file.read_text())
        time.sleep(1.5)
    old = settings.get("projectSettingsOverrides", {})
    new = {**old, **{k: {**old.get(k, {}), **v} for k, v in modes.items()}}
    if new != old:
        file.write_text(json.dumps({**settings, "projectSettingsOverrides": new}, indent=1) + "\n")
        time.sleep(1.5)   # T3 watches the file


def start(name):
    """Start one task as a new thread and return the thread's id."""
    t = TASKS[name]
    if name == "berth-claude":   # put the bug back
        box.sh(f"cd {home(t['project'])} && git checkout -q berths.py")
    if t["report"]:
        box.sh(f"rm -f ~/reports/{t['report']}")
    out = box.sh(f"t3 thread start {home(t['project'])} {shlex.quote(t['prompt'])} --title {shlex.quote(t['title'])} "
                 f"--provider {t['agent']} --model {t['model']} 2>&1", 90)
    tid = next((w for w in reversed(out.split()) if w.startswith("mcp:")), None)
    if not tid:
        raise RuntimeError(f"{name}: T3 started no thread: {out.strip()[-300:]}")
    return tid


def finish(name):
    """Make the report that the task's agent waits for."""
    box.sh(f"mkdir -p ~/reports && touch ~/reports/{TASKS[name]['report']}")


ITEMS = """select t.title, t.default_provider, t.runtime_mode, i.type, i.status, i.payload_json, i.thread_id from orchestration_v2_projection_turn_items i
           join orchestration_v2_projection_threads t using(thread_id) order by i.updated_at"""


def seen():
    """For every situation, the title of a thread that shows it, or None."""
    items = [(title, agent, mode, kind, status, json.loads(body), tid) for title, agent, mode, kind, status, body, tid in rows(ITEMS)]

    def item(test):
        return next((r[0] for r in items if test(*r)), None)

    def work(agent, kind, status="completed", extra=lambda p: True):
        return item(lambda t, a, m, k, s, p, i: a == agent and k in kind and s == status and p.get("title") != "Workspace ready" and extra(p))

    def first_word(p):
        text = str(p.get("input", ""))
        return (text.split("-lc ", 1)[-1].strip("'\"").split() or [""])[0]   # Codex wraps its commands in bash -lc '…'

    def command(p, ok):
        failed = p.get("exitCode") not in (None, 0) or str(p.get("output", "")).startswith("Exit code ")
        return failed != ok

    def request(kind, extra=lambda p: True):
        return item(lambda t, a, m, k, s, p, i: k == "approval_request" and p.get("requestKind") == kind and extra(p))

    def refused(words):
        return item(lambda t, a, m, k, s, p, i: k != "user_message" and p.get("toolNonExecutionKind") and words in json.dumps(p))

    found = {}
    for agent, short in (("claudeAgent", "claude"), ("codex", "codex"), ("opencode", "opencode")):
        ran = ("command_execution",)
        found[f"a {short} command ok"] = work(agent, ran, extra=lambda p: command(p, True))
        found[f"a {short} command fails"] = item(lambda t, a, m, k, s, p, i: a == agent and k in ran and p.get("title") != "Workspace ready" and s in ("completed", "failed") and command(p, False))
        found[f"b {short} read or search"] = work(agent, ("file_search", "dynamic_tool"), extra=lambda p: any(w in json.dumps(p).lower() for w in ('"read', "file_search", '"grep', '"glob'))) \
            or work(agent, ran, extra=lambda p: first_word(p) in ("cat", "sed", "rg", "head") and command(p, True))
        found[f"b {short} file edit"] = work(agent, ("file_change",))
    found["c to-do list"] = item(lambda t, a, m, k, s, p, i: k in ("todo_list", "plan", "proposed_plan"))
    for agents, name in ((("claudeAgent",), "d claude asks for a command"), (("codex", "opencode"), "d codex or opencode asks")):
        found[name] = item(lambda t, a, m, k, s, p, i: a in agents and m == "approval-required" and k == "approval_request" and p.get("requestKind") in ("command", "permissions"))
    found["e asks for a file edit"] = request("file_change") or request("file-change")
    answered = rows("""select t.title, r.status, r.payload_json from orchestration_v2_projection_runtime_requests r join orchestration_v2_projection_threads t using(thread_id)
                       where r.kind != 'user_input' and r.status = 'resolved'""")
    said = rows("""select t.title, json_extract(i.payload_json,'$.decision'), json_extract(i.payload_json,'$.requestKind') from orchestration_v2_projection_turn_items i
                   join orchestration_v2_projection_threads t using(thread_id) where i.type='approval_request'""")
    decided = {title: json.loads(body).get("decision") or json.loads(body).get("response", {}).get("decision") for title, _, body in answered}
    decided.update({title: d for title, d, _ in said if d})
    found["f allowed by the hand"] = next((t for t, d in decided.items() if str(d).startswith("accept")), None)
    found["f declined by the hand"] = next((t for t, d in decided.items() if d in ("decline", "cancel")), None)
    found["g refused by the deny rule"] = refused("git push")
    found["h refused by the hook"] = refused("publishing is not allowed")
    found["i asked by the ask rule"] = item(lambda t, a, m, k, s, p, i: k == "approval_request" and p.get("fullAccessOverride") == "ask_rule" and m == "full-access")
    found["j Claude's safety check"] = item(lambda t, a, m, k, s, p, i: p.get("fullAccessOverride") == "provider_check" and any(w in p.get("prompt", "") for w in ("$OLD", ".claude/"))) or refused('\\"$OLD')
    found["k question answered"] = item(lambda t, a, m, k, s, p, i: k == "user_input_request" and s == "completed")
    one = lambda sql: (rows(sql) or [(None,)])[0][0]
    found["l subagent"] = one("select t.title from orchestration_v2_projection_subagents s join orchestration_v2_projection_threads t using(thread_id)")
    ended = "select t.title from orchestration_v2_projection_runs r join orchestration_v2_projection_threads t using(thread_id) where r.status"
    found["m stopped by the hand"] = one(ended + " in ('interrupted','cancelled') and t.title='Watch the night tide'")
    found["n failed run"] = one(ended + "='failed' and t.title != 'Build the gate' order by r.requested_at desc")
    found["o scheduled task"] = one("select title from scheduled_tasks where enabled=1 and next_run_at > strftime('%Y-%m-%dT%H:%M:%fZ','now')")
    spans = rows("""select t.title, r.requested_at, coalesce(r.completed_at,'9999'), r.thread_id from orchestration_v2_projection_runs r
                    join orchestration_v2_projection_threads t using(thread_id)""")
    most = max((({x[3] for x in spans if x[1] <= s[1] < x[2]}, s[0]) for s in spans), key=lambda m: len(m[0]), default=(set(), None))
    found["p 5 threads at once"] = f"{len(most[0])} together with {most[1]}" if len(most[0]) >= 5 else None
    found["waiting: permission"] = one("""select t.title from orchestration_v2_projection_runtime_requests r join orchestration_v2_projection_threads t using(thread_id)
                                          where r.status='pending' and r.kind='command' and t.title != 'Build the gate'""")
    found["waiting: question"] = one("""select t.title from orchestration_v2_projection_runtime_requests r join orchestration_v2_projection_threads t using(thread_id)
                                        where r.status='pending' and r.kind='user_input'""")
    found["waiting: ask rule"] = item(lambda t, a, m, k, s, p, i: k == "approval_request" and s == "waiting" and p.get("fullAccessOverride") == "ask_rule")
    return found


if __name__ == "__main__":
    what, *names = sys.argv[1:] or ["help"]
    if what == "setup":
        setup()
        print("the four projects are in the box")
    elif what == "list":
        for name, t in TASKS.items():
            print(f"{name:15} {t['project']:16} {t['agent']:12} {t['title']}{'   → hand: ' + t['then'] if t['then'] else ''}")
    elif what == "start" and names:
        for name in TASKS if names == ["all"] else names:
            print(f"{name}: {start(name)}", flush=True)
    elif what == "finish" and names:
        for name in names:
            finish(name)
    elif what == "seen":
        for what_, title in seen().items():
            print(f"{'YES' if title else 'no ':3} {what_:28} {title or ''}")
    else:
        print(__doc__)
