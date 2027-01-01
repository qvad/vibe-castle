"""A node's view of T3 Code links and the tasks it sent over them. No network access."""
from contextlib import closing
from urllib.parse import quote

from feed import iso, ms, now
from live import IDLE_HOURS, MAX_IDLE, provider, told


def stamp(value):
    try:
        return ms(value)
    except (TypeError, ValueError, AttributeError, OverflowError, OSError):
        return None


def read_links(db, t, web=""):
    """Read only display fields. A saved link says nothing about who is online now."""
    columns = {r[1] for r in db.execute("PRAGMA table_info(peer_environment_links)")}
    if not {"environment_id", "label", "expires_at", "last_reached_at", "last_error"} <= columns:
        return []
    # T3 requires links created before the fence migration to be paired again.
    fence = "fenced" if "fenced" in columns else "1"
    peers = {}
    for eid, label, expires, last, error, valid in db.execute(
            f"SELECT environment_id,label,expires_at,last_reached_at,last_error IS NOT NULL,{fence} "
            "FROM peer_environment_links ORDER BY label COLLATE NOCASE,environment_id"):
        if not eid:
            continue
        status = "expired" if not valid or (stamp(expires) or 0) <= t else "error" if error else "linked"
        peers[eid] = dict(id=eid, name=told(label, 48) or "Unnamed environment", status=status,
                          lastReached=stamp(last), units=[], projects=[])

    task_fields = {"payload_json", "updated_at", "subagent_id", "thread_id", "child_thread_id",
                   "status", "started_at", "completed_at"}
    if not peers or not task_fields <= {r[1] for r in db.execute("PRAGMA table_info(orchestration_v2_projection_subagents)")}:
        return list(peers.values())

    # A follow-up creates a new task for the same remote thread. Keep only its
    # most recent record. Identical thread IDs on two nodes are unrelated.
    rows = db.execute("""
        SELECT json_extract(s.payload_json,'$.remoteChild.environmentId'),
               json_extract(s.payload_json,'$.remoteChild.threadId'),
               coalesce(json_extract(s.payload_json,'$.remoteChild.title'),json_extract(s.payload_json,'$.title')),
               coalesce(json_extract(s.payload_json,'$.executedModel'),json_extract(s.payload_json,'$.model'),
                        json_extract(s.payload_json,'$.modelSelection.model')),
               s.status,s.started_at,s.completed_at,s.updated_at,p.project_id,p.title
        FROM orchestration_v2_projection_subagents s
        JOIN orchestration_v2_projection_threads t ON t.thread_id=s.thread_id
        JOIN projection_projects p ON p.project_id=t.project_id
        WHERE s.child_thread_id IS NULL AND t.deleted_at IS NULL AND t.archived_at IS NULL AND p.deleted_at IS NULL
          AND (s.status IN ('pending','running','waiting') OR s.updated_at>=?)
          AND CASE WHEN json_valid(s.payload_json) THEN json_type(s.payload_json,'$.remoteChild')='object' END
        ORDER BY s.updated_at DESC,s.subagent_id DESC
        """, (iso(t - IDLE_HOURS * 3600000),))
    seen, projects, idle = set(), {}, {}
    for eid, uid, title, model, task, start, end, updated, pid, project in rows:
        peer = peers.get(eid)
        if not peer or peer["status"] == "expired" or not isinstance(uid, str) or not uid or (eid, uid) in seen:
            continue
        seen.add((eid, uid))
        # Waiting on the remote side does not imply a question for this user.
        status = {"running": "working", "waiting": "working", "pending": "queued",
                  "completed": "done", "failed": "failed"}.get(task, "stopped")
        if status not in ("working", "queued"):
            idle[eid] = idle.get(eid, 0) + 1
            if idle[eid] > MAX_IDLE:
                continue
        if (eid, pid) not in projects:
            hall = dict(id=pid, name=told(project), work=0, today=0, active=0)
            projects[eid, pid] = hall
            peer["projects"].append(hall)
        projects[eid, pid]["active"] += status == "working"
        last = stamp(updated) or stamp(start) or t
        born = stamp(start) or last
        link = f"{web}/{quote(eid, safe='')}/{quote(uid, safe='')}" if web else None
        peer["units"].append(dict(id=uid, title=told(title, 120), project=pid, parent=None,
                                  model=told(model), provider=provider("", model), status=status,
                                  since=stamp(end) or born, last=last, born=born, link=link, job=None,
                                  n={}, fails=0, blocks=0, ctx=None, mode=None, ask=None, effort=None))
    return list(peers.values())


def sample_links(feed, t):
    """Two invented links for --demo. Reuse only the demo's task names and models."""
    with feed.lock:
        units = [{**{k: u[k] for k in ("id", "title", "model", "provider", "born", "since", "last")},
                  "project": "studio", "status": "working", "link": None, "job": None, "n": {}}
                 for u in feed.units.values() if u["status"] == "working"][:3]
    hall = dict(id="studio", name="chart-room", work=0, today=0, active=len(units))
    return [dict(id="studio", name="Studio", status="linked", lastReached=t - 60000, units=units, projects=[hall]),
            dict(id="laptop", name="Laptop", status="error", lastReached=t - 3600000, units=[], projects=[])]


def snapshot(feed, selected):
    t = now()
    if feed.demo:
        links = sample_links(feed, t)
    else:
        with closing(feed.connect()) as db:
            db.execute("BEGIN")
            # LiveFeed already resolves the T3 origin and appends this node's ID.
            links = read_links(db, t, feed.web.rpartition("/")[0])
    menu = [{**{k: peer[k] for k in ("id", "name", "status", "lastReached")},
             "working": sum(u["status"] == "working" for u in peer["units"])} for peer in links]
    if selected is None:
        return {**feed.state(), "environments": menu}
    # A stale bookmark or a removed link must never fall back to the local feed.
    peer = next((p for p in links if p["id"] == selected), {})
    return dict(now=t, cursor=0, demo=feed.demo, environments=menu, environment=selected,
                units=peer.get("units", []), projects=peer.get("projects", []),
                tools=[], totals={}, refused=[], limits=[], caravans=[], tokens=[])
