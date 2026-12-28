"""The box's only way out: a small HTTP relay to one AI server. It passes on the calls that generate text or count its tokens, with another model's name and without
the agent's headers, and the list of models. Everything else is refused."""
import functools, http.client, json, os, re, socketserver, threading, time
from collections import Counter
from http.server import BaseHTTPRequestHandler

AI = os.environ.get("BOX_AI", "127.0.0.1:11434")   # Ollama's port, or any server that speaks the three protocols below
CALLS = {"/v1/messages", "/v1/messages/count_tokens", "/v1/responses", "/v1/chat/completions"}
PLACES = threading.BoundedSemaphore(int(os.environ.get("BOX_PLACES", 3)))   # the other jobs of the local AI keep the rest


@functools.lru_cache
def model():
    """The model that does the work, whatever name an agent asks for: BOX_MODEL, or the first one the server offers."""
    if os.environ.get("BOX_MODEL"):
        return os.environ["BOX_MODEL"]
    ai = http.client.HTTPConnection(AI, timeout=10)
    try:
        ai.request("GET", "/v1/models")
        return json.loads(ai.getresponse().read())["data"][0]["id"]
    finally:
        ai.close()


class Relay(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    log, seen = None, Counter()

    def log_message(self, *_):
        pass

    def note(self, path, status, t0, written=0):
        self.seen.update({f"{path} {status}": 1, "tokens written": written})
        if self.log:
            print(f"{time.strftime('%H:%M:%S')} {path} {status} {time.time() - t0:.1f}s {written} tokens", file=self.log, flush=True)

    def refuse(self, status, text):
        body = json.dumps({"error": {"message": text}}).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] != "/v1/models":
            self.note(self.path[:60], 403, time.time())
            return self.refuse(403, "the box lets only text generation through")
        self.forward(None)

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        if self.path.split("?")[0] not in CALLS:
            self.note(self.path[:60], 403, time.time())
            return self.refuse(403, "the box lets only text generation through")
        try:
            call = json.loads(body)
            call["model"] = model()
        except (ValueError, TypeError):
            return self.refuse(400, "not JSON")
        with PLACES:
            self.forward(json.dumps(call).encode())

    def forward(self, body):
        t0, path, status, tail = time.time(), self.path.split("?")[0], 502, b""
        ai = http.client.HTTPConnection(AI, timeout=900)
        try:
            ai.request("GET" if body is None else "POST", path, body, {"content-type": "application/json", "anthropic-version": "2023-06-01"})
            answer = ai.getresponse()
            status = answer.status
            self.send_response(status)
            self.send_header("content-type", answer.getheader("content-type") or "application/json")
            self.send_header("connection", "close")
            self.end_headers()
            while part := answer.read1(65536):
                self.wfile.write(part)
                self.wfile.flush()
                tail = (tail + part)[-65536:]
        except OSError as e:
            if status == 502:
                self.refuse(502, f"the local AI does not answer: {type(e).__name__}")
        finally:
            self.close_connection = True
            ai.close()
            counts = re.findall(rb'"(?:output_tokens|completion_tokens)":\s*(\d+)', tail)
            self.note(path, status, t0, int(counts[-1]) if counts else 0)
            if status >= 400 and self.log:
                print("   ", tail[:600].decode(errors="replace"), file=self.log, flush=True)


def start(path, log):
    if os.path.exists(path):
        os.unlink(path)
    Handler.log = log
    server = Relay(path, Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
