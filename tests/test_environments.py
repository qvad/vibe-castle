import json
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import feed
from environments import read_links

P = "orchestration_v2_projection_"


class Environments(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.t = feed.now()

    def schema(self):
        self.db.executescript(f"""
        CREATE TABLE {P}threads(thread_id,project_id,title,created_at,updated_at,archived_at,deleted_at,payload_json,
            provider_instance_id,runtime_mode DEFAULT 'approval-required',
            active_provider_thread_id AS (json_extract(payload_json,'$.activeProviderThreadId')));
        CREATE TABLE {P}subagents(child_thread_id,status,started_at,completed_at,subagent_id,thread_id,updated_at,payload_json);
        CREATE TABLE projection_projects(project_id,title,deleted_at);
        CREATE TABLE peer_environment_links(environment_id,secret_name,label,urls_json,access,linked_at,expires_at,
            last_reached_at,last_error,fenced);
        """)

    def link(self, env, label="Environment", expires=None, reached=None, error=None):
        expires = self.t + 10000 if expires is None else expires
        self.db.execute("INSERT INTO peer_environment_links VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (env, "secret-name-value", label, '["https://secret-url"]', "full", feed.iso(self.t - 10000),
                         feed.iso(expires), feed.iso(reached) if reached is not None else None, error, 1))

    def task(self, sid, parent, env, remote, when, title="Remote", archived=None, deleted=None):
        payload = {"remoteChild": {"environmentId": env, "threadId": remote, "title": title, "label": title},
                   "model": "model-x", "prompt": "prompt-secret"}
        self.db.execute(f"INSERT INTO {P}threads(thread_id,project_id,title,created_at,updated_at,archived_at,deleted_at,payload_json) "
                        "VALUES (?,?,?,?,?,?,?,?)", (parent, "p", parent, feed.iso(when), feed.iso(when),
                        feed.iso(archived) if archived is not None else None,
                        feed.iso(deleted) if deleted is not None else None, "{}"))
        self.db.execute(f"INSERT INTO {P}subagents(subagent_id,thread_id,updated_at,payload_json,child_thread_id,status,started_at,completed_at) "
                        "VALUES (?,?,?,?,NULL,'running',?,NULL)", (sid, parent, feed.iso(when), json.dumps(payload), feed.iso(when - 1000)))

    def test_absent_schema(self):
        self.assertEqual(read_links(self.db, self.t), [])

    def test_link_states_and_private_fields(self):
        self.schema()
        self.link("live", label="token=abcdefghijklmnopqrstuvwxyz123456", reached=self.t - 2000)
        self.link("expired", expires=self.t - 1, reached=self.t - 3000)
        self.link("error", error="private-error")
        rows = read_links(self.db, self.t)
        by_id = {row["id"]: row for row in rows}
        self.assertEqual({key: row["status"] for key, row in by_id.items()},
                         {"live": "linked", "expired": "expired", "error": "error"})
        self.assertEqual(by_id["live"]["name"], "token=•••")
        self.assertEqual(by_id["live"]["lastReached"], self.t - 2000)
        for row in rows:
            self.assertEqual(set(row), {"id", "name", "status", "lastReached", "units", "projects"})
            self.assertEqual((row["units"], row["projects"]), ([], []))
        text = json.dumps(rows)
        for private in ("secret-name-value", "secret-url", "private-error", "abcdefghijklmnopqrstuvwxyz123456"):
            self.assertNotIn(private, text)

    def test_remote_tasks_are_grouped_deduplicated_and_filtered(self):
        self.schema()
        self.db.execute("INSERT INTO projection_projects VALUES ('p','Project',NULL)")
        self.link("a")
        self.link("b")
        self.task("old", "parent-old", "a", "r1", self.t - 5000, title="Old")
        self.task("new", "parent-new", "a", "r1", self.t - 1000, title="New")
        self.task("second", "parent-second", "a", "r2", self.t - 2000, title="Second")
        self.task("other", "parent-other", "b", "r1", self.t - 1000, title="Other")
        self.task("archived", "parent-archived", "a", "r4", self.t - 1000, archived=self.t)
        self.task("deleted", "parent-deleted", "a", "r5", self.t - 1000, deleted=self.t)
        rows = read_links(self.db, self.t)
        by_id = {row["id"]: row for row in rows}
        self.assertEqual(len(by_id["a"]["units"]), 2)
        self.assertEqual(len(by_id["b"]["units"]), 1)
        titles = {unit["title"] for unit in by_id["a"]["units"]}
        self.assertEqual(titles, {"New", "Second"})
        for row in rows:
            self.assertTrue(row["projects"])
            for unit in row["units"]:
                self.assertTrue({"id", "title", "project", "status", "model"} <= set(unit))
                self.assertEqual((unit["project"], unit["model"]), ("p", "model-x"))
        self.assertNotIn("prompt-secret", json.dumps(rows))

    def test_remote_status_and_open_in_t3_follow_the_recorded_task(self):
        self.schema()
        self.db.execute("INSERT INTO projection_projects VALUES ('p','Project',NULL)")
        self.link("north")
        self.task("task", "origin", "north", "check/one", self.t)
        peer = lambda: read_links(self.db, self.t, "http://localhost:3773")[0]
        self.assertEqual(peer()["units"][0]["link"], "http://localhost:3773/north/check%2Fone")
        self.assertEqual(peer()["projects"][0]["active"], 1)
        self.db.execute(f"UPDATE {P}subagents SET status='completed',completed_at=?", (feed.iso(self.t),))
        self.assertEqual(peer()["units"][0]["status"], "done")
        self.assertEqual(peer()["projects"][0]["active"], 0)
        self.db.execute("UPDATE peer_environment_links SET fenced=0")
        self.assertEqual((peer()["status"], peer()["units"]), ("expired", []))
        self.db.execute("DELETE FROM peer_environment_links")
        self.assertEqual(read_links(self.db, self.t), [])


if __name__ == "__main__":
    unittest.main()
