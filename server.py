#!/usr/bin/env python3
"""Vibe Castle server: the static game in web/ plus a feed of what the agents are doing.

live.py reads the T3 Code database, read-only. machine.py reads how busy this computer is.
--demo invents both instead (demo.py), so the game can be tested or shown without real data.
The JSON contract is in API.md.
"""
import argparse, gzip, json, os, signal, sqlite3, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qs, unquote, urlparse

from demo import DemoFeed, DemoMachine
from environments import snapshot
from live import T3_HOME, LiveFeed
from machine import Machine

WEB = Path(__file__).resolve().parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".ttf": "font/ttf", ".png": "image/png", ".svg": "image/svg+xml", ".mp3": "audio/mpeg"}
PACKED = {"image/png", "audio/mpeg"}   # these do not get smaller


def page_file(name):
    """The file of the page with this name, or None. Nothing outside of web/ is sent."""
    file = (WEB / name).resolve()
    return file if file.is_relative_to(WEB) and file.is_file() and file.suffix.lower() in TYPES else None


def music():
    """The MP3 files that you have put into web/music. The game comes without any."""
    return sorted(f.name for f in (WEB / "music").glob("[!.]*") if f.suffix.lower() == ".mp3" and page_file(f"music/{f.name}"))


class Handler(BaseHTTPRequestHandler):
    feed = machine = None
    run = str(time.time_ns())   # tells one start of the server from the next: each counts its events from the beginning
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except ConnectionError:
            self.close_connection = True  # the browser left

    def reply(self, code, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode(errors="replace")   # half an emoji cannot be sent
        self.send_response(code)
        if len(body) > 2000 and kind not in PACKED and "gzip" in self.headers.get("Accept-Encoding", ""):
            body = gzip.compress(body, 3)
            self.send_header("Content-Encoding", "gzip")
        for k, v in {"Content-Type": kind, "Content-Length": len(body), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                     "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:"}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(body)

    def common(self):
        return {"run": self.run, "machine": self.machine.shown()}

    def do_GET(self):
        # Only this computer's own names are answered, so a web page cannot reach the feed through a renamed host.
        if urlparse(f"//{self.headers.get('Host', '')}").hostname not in ALLOWED:
            return self.reply(403, {"error": "host not allowed"})
        url = urlparse(self.path)
        query = parse_qs(url.query, keep_blank_values=True)
        arg = {k: v[0] for k, v in query.items()}
        try:
            if url.path == "/api/state":
                selected = arg.get("env")
                state = snapshot(self.feed, selected)
                if selected is None:
                    state.update(self.common(), music=music())
                else:
                    state.update(run=self.run, music=[])
                return self.reply(200, state)
            if "env" in query and url.path.startswith("/api/"):
                # Linked tasks are snapshots. Never look up a remote ID in the local database.
                return self.reply(404, {"error": "not found"})
            if url.path == "/api/events":
                return self.reply(200, {**self.feed.events(int(arg.get("after", 0))), **self.common()})
            if url.path == "/api/unit":
                return self.reply(200, self.feed.unit(arg["id"]))
            if url.path == "/api/console":
                return self.reply(200, self.feed.console(query.get("id", []), int(arg.get("n", 6))))
            if url.path == "/api/days":
                return self.reply(200, self.feed.days())
            if url.path == "/api/history":
                return self.reply(200, self.feed.history(arg["day"]))
            if file := page_file(unquote(url.path).lstrip("/") or "index.html"):
                return self.reply(200, file.read_bytes(), TYPES[file.suffix.lower()])
        except (KeyError, ValueError):
            return self.reply(400, {"error": "bad request"})
        except sqlite3.Error as e:
            return self.reply(503, {"error": f"database: {e}"})
        self.reply(404, {"error": "not found"})


class Server(ThreadingHTTPServer):
    server_bind = TCPServer.server_bind   # a web server's own one asks the name service who 127.0.0.1 is, which can take half a minute


ALLOWED = {"127.0.0.1", "localhost", "::1", *filter(None, os.environ.get("FORT_HOSTS", "").split(","))}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8437)
    ap.add_argument("--db", default=str(T3_HOME / "statev2.sqlite"))
    ap.add_argument("--demo", action="store_true", help="invent agents instead of reading the database")
    args = ap.parse_args()
    if (WEB.parent / "local.py").exists():
        import local   # your own additions, see the README
    try:
        Handler.feed, Handler.machine = (DemoFeed(), DemoMachine()) if args.demo else (LiveFeed(args.db), Machine())
    except (OSError, sqlite3.Error) as e:
        sys.exit(f"No T3 Code data to read in {args.db} ({e}).\nThe game needs T3 Code 0.1.11 or newer, started at least once.\n"
                 "If its data is in another folder: T3CODE_HOME=/path/to/folder python3 server.py\nWithout T3 Code: python3 server.py --demo")
    for end in (signal.SIGINT, signal.SIGTERM):   # in order, so that a command under way is ended too
        signal.signal(end, lambda *_: sys.exit())
    try:
        web = Server(("127.0.0.1", args.port), Handler)
    except OSError as e:
        sys.exit(f"Port {args.port} cannot be used ({e.strerror}).\nIf the game runs already, open http://localhost:{args.port}/\n"
                 f"To take another port: python3 server.py --port {args.port + 1}")
    threading.Thread(target=Handler.feed.run, daemon=True).start()
    print(f"Vibe Castle{' (demo)' if args.demo else ''}: http://localhost:{web.server_address[1]}/", flush=True)
    web.serve_forever()
