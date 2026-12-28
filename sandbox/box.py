#!/usr/bin/env python3
"""T3 Code in a sealed box on Linux, with fake projects and a local AI as its only way out.

  box.py up         download T3 Code once, start the box, print its address
  box.py down       stop it (the threads stay)
  box.py sh CMD     run a shell command inside the box, for example: box.py sh 't3 thread list harbor-api'
  box.py wipe       throw away its threads and projects
  box.py serve      the same as up, but in this terminal and without systemd; Ctrl+C stops it

The box has its own home folder, no network, no view of the real ~/.t3 or of any sign-in.
BOX_AI=HOST:PORT names the AI server, BOX_MODEL its model; relay.py tells what the server must speak.
"""
import functools, hashlib, http.client, json, os, platform, shutil, signal, socket, subprocess, sys, tarfile, time, urllib.request
from pathlib import Path

import relay

HERE = Path(__file__).resolve().parent
DATA, UNIT = HERE / "data", "castle-box"
VERSION, PORT = os.environ.get("T3_VERSION", "0.1.18"), int(os.environ.get("BOX_PORT", 13773))
HOME, RUN, APP = DATA / "home", DATA / "run", DATA / f"t3-{VERSION}"
USERDATA = HOME / ".t3/userdata"
RELEASE = f"https://github.com/pingdotgg/t3code/releases/download/v{VERSION}"
AI_URL = "http://127.0.0.1:8000"   # inside the box

INSIDE = f"""
socat -t 900 TCP-LISTEN:8000,bind=127.0.0.1,fork,reuseaddr UNIX-CONNECT:/run/box/ai.sock &
socat UNIX-LISTEN:/run/box/t3.sock,fork,unlink-early TCP:127.0.0.1:{PORT} &
socat -t 3600 UNIX-LISTEN:/run/box/sh.sock,fork,unlink-early EXEC:/bin/bash,stderr &
echo $$ > /run/box/t3.pid
exec /opt/t3/t3 serve --host 127.0.0.1 --port {PORT}
"""
CODEX = f"""model = "local-ai"
model_provider = "box"
model_reasoning_effort = "low"
web_search = "disabled"
[model_providers.box]
name = "Local AI"
base_url = "{AI_URL}/v1"
wire_api = "responses"
"""
OPENCODE = {"$schema": "https://opencode.ai/config.json", "autoupdate": False, "share": "disabled", "model": "box/local-ai", "small_model": "box/local-ai",
            "provider": {"box": {"npm": "@ai-sdk/openai-compatible", "name": "Local AI", "options": {"baseURL": AI_URL + "/v1", "apiKey": "none"},
                                 "models": {"local-ai": {"name": "Local AI", "limit": {"context": 200000, "output": 16000}}}}}}
CLAUDE = {"ANTHROPIC_BASE_URL": AI_URL, "ANTHROPIC_AUTH_TOKEN": "none", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1",
          "CLAUDE_CODE_ENABLE_TASKS": "0", "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1",   # one to-do list tool, the one T3 Code shows
          **{f"ANTHROPIC_DEFAULT_{m}_MODEL": "local-ai" for m in ("OPUS", "SONNET", "HAIKU")}}
SETTINGS = {"telemetryTier": "off", "providerInstances": {
    "claudeAgent": {"driver": "claudeAgent", "enabled": True, "usageAccess": "denied", "config": {"customModels": ["local-ai"]},
                    "environment": [{"name": k, "value": v} for k, v in CLAUDE.items()]},
    "codex": {"driver": "codex", "enabled": True, "usageAccess": "denied", "config": {"customModels": ["local-ai"]}},
    "opencode": {"driver": "opencode", "enabled": True, "usageAccess": "denied", "config": {}}}}


def check():
    """Stop with a clear word if this computer lacks something the box needs."""
    missing = [name for name in ("bwrap", "socat", "claude", "codex", "opencode") if not shutil.which(name)]
    if missing:
        sys.exit(f"The box needs these programs on this computer: {', '.join(missing)}")
    try:
        return relay.model()
    except (OSError, ValueError, LookupError, http.client.HTTPException):
        sys.exit(f"No AI server answers at {relay.AI}. Start one, or name yours: BOX_AI=HOST:PORT")


def program(name):
    """The program itself, one file. A package from npm holds only a script of that name in front and the program deeper inside."""
    found = Path(shutil.which(name)).resolve()
    for file in (found, *found.parents[1].rglob(name)):
        if file.is_file() and file.open("rb").read(4) == b"\x7fELF":
            return file
    sys.exit(f"The box cannot use {found}: it finds no Linux program in there")


def fetch():
    """The released program, checked against the release's own checksums."""
    if (APP / "t3").exists():
        return
    name = f"t3-{VERSION}-linux-{'arm64' if platform.machine() == 'aarch64' else 'x64'}.tar.gz"
    DATA.mkdir(exist_ok=True)
    print(f"downloading T3 Code {VERSION} …", flush=True)
    sums = urllib.request.urlopen(f"{RELEASE}/SHA256SUMS", timeout=30).read().decode()
    want = next(line.split()[0] for line in sums.splitlines() if line.split()[-1].lstrip("*") == name)
    archive, digest = DATA / name, hashlib.sha256()
    with urllib.request.urlopen(f"{RELEASE}/{name}", timeout=60) as src, open(archive, "wb") as out:
        while part := src.read(1 << 20):
            digest.update(part)
            out.write(part)
    if digest.hexdigest() != want:
        sys.exit(f"{name}: wrong checksum")
    fresh = APP.with_suffix(".new")
    shutil.rmtree(fresh, ignore_errors=True)
    with tarfile.open(archive) as tar:
        tar.extractall(fresh, filter="data")
    next(p for p in fresh.iterdir() if (p / "t3").exists()).rename(APP)
    fresh.rmdir()
    archive.unlink()


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text, indent=1) + "\n")


def prepare():
    RUN.mkdir(parents=True, exist_ok=True)
    write(RUN / "inside.sh", INSIDE)
    write(DATA / "etc/passwd", "worker:x:1000:1000::/home/worker:/bin/bash\n")
    write(DATA / "etc/group", "worker:x:1000:\n")
    write(HOME / ".codex/config.toml", CODEX)
    write(HOME / ".config/opencode/opencode.json", OPENCODE)
    write(HOME / ".claude.json", {"hasCompletedOnboarding": True}) if not (HOME / ".claude.json").exists() else None
    write(HOME / ".gitconfig", "[user]\n\tname = Box\n\temail = box@example.invalid\n[init]\n\tdefaultBranch = main\n")
    if not (USERDATA / "settings.json").exists():
        write(USERDATA / "settings.json", SETTINGS)


def wall():
    """The bubblewrap command line, which says what the box can see."""
    links = [name for name in ("/bin", "/sbin", "/lib", "/lib64") if os.path.islink(name)]
    see = [(name, name) for name in ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc/ssl", "/etc/ca-certificates", "/etc/alternatives", "/etc/ld.so.cache", "/etc/localtime")
           if name not in links and os.path.exists(name)]
    see += [(DATA / "etc/passwd", "/etc/passwd"), (DATA / "etc/group", "/etc/group"), (APP, "/opt/t3"), *((program(name), f"/opt/bin/{name}") for name in ("claude", "codex", "opencode"))]
    env = {"HOME": "/home/worker", "USER": "worker", "PATH": "/opt/bin:/opt/t3:/usr/bin", "LANG": "C.UTF-8", "SHELL": "/bin/bash", "TERM": "xterm-256color"}
    return ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--hostname", "box", "--clearenv", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/run",
            *(x for name in links for x in ("--symlink", os.readlink(name), name)),
            *(str(x) for a, b in see for x in ("--ro-bind", a, b)), "--bind", str(HOME), "/home/worker", "--bind", str(RUN), "/run/box",
            *(x for k, v in env.items() for x in ("--setenv", k, v)), "--chdir", "/home/worker", "/bin/sh", "/run/box/inside.sh"]


@functools.lru_cache
def near(name):
    """A short name for a socket of RUN, because a socket's path may have no more than 107 letters and this folder can lie deeper."""
    return f"/proc/self/fd/{os.open(RUN, os.O_PATH)}/{name}"


def serve():
    """The box itself, in the foreground."""
    check()
    fetch()
    prepare()
    for name in ("t3.sock", "sh.sock"):
        (RUN / name).unlink(missing_ok=True)
    relay.start(near("ai.sock"), open(DATA / "ai.log", "a"))
    door = subprocess.Popen(["socat", f"TCP-LISTEN:{PORT},bind=127.0.0.1,fork,reuseaddr", "UNIX-CONNECT:t3.sock"], cwd=RUN)
    box = subprocess.Popen(wall(), stdin=subprocess.DEVNULL, stdout=open(DATA / "t3.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)   # Ctrl+C is for us alone

    def close(*_):
        """T3 itself is asked to stop, so that it ends its runs in order. The box ends with it."""
        try:
            sh("kill $(cat /run/box/t3.pid)", 5)
        except OSError:
            box.terminate()

    signal.signal(signal.SIGTERM, close)
    signal.signal(signal.SIGINT, close)
    try:
        sys.exit(box.wait())
    finally:
        door.terminate()


def sh(command, timeout=120):
    """Run a command inside the box and return what it printed."""
    end = os.urandom(12).hex().encode()   # the shell prints it last, because socat does not always notice that the shell has ended
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(timeout)
        s.connect(near("sh.sock"))
        s.sendall(b"{ " + command.encode() + b"\n} < /dev/null; printf " + end + b"\n")
        s.shutdown(socket.SHUT_WR)
        out = b""
        while not out.endswith(end) and (part := s.recv(65536)):
            out += part
    return out.removesuffix(end).decode(errors="replace")


def answers():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def up():
    model = check()
    fetch()
    if not answers():
        if not shutil.which("systemd-run"):
            sys.exit("This computer has no systemd. Run box.py serve in a terminal of its own instead.")
        subprocess.run(["systemd-run", "--user", "--collect", "--quiet", f"--unit={UNIT}", "-p", "KillMode=mixed", "-p", "TimeoutStopSec=20", "-p", "MemoryMax=8G", "-p", "CPUQuota=600%", "-p", "TasksMax=800",
                        *(f"--setenv={k}={os.environ[k]}" for k in ("T3_VERSION", "BOX_PORT", "BOX_AI", "BOX_MODEL", "BOX_PLACES", "PATH") if k in os.environ),
                        sys.executable, str(HERE / "box.py"), "serve"], check=True)
        end = time.time() + 40
        while not answers():
            if subprocess.run(["systemctl", "--user", "is-active", "--quiet", UNIT]).returncode:
                sys.exit(f"The box ended right after its start. The reason: journalctl --user -u {UNIT} -n 20")
            if time.time() > end:
                sys.exit(f"T3 Code does not answer after 40 s, see {DATA}/t3.log")
            time.sleep(.5)
    print(f"T3 Code {VERSION} runs in the box: http://127.0.0.1:{PORT}/\nits AI: {model} at {relay.AI}\nits data: {USERDATA}")


def down():
    subprocess.run(["systemctl", "--user", "stop", UNIT], stderr=subprocess.DEVNULL)


def wipe():
    down()
    shutil.rmtree(HOME, ignore_errors=True)


if __name__ == "__main__":
    what, *rest = sys.argv[1:] or ["help"]
    if what == "sh":
        print(sh(" ".join(rest)), end="")
    elif what in ("up", "down", "serve", "wipe"):
        {"up": up, "down": down, "serve": serve, "wipe": wipe}[what]()
    else:
        print(__doc__)
