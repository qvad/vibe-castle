"""Pure helpers: which instrument a tool is, why a call was refused, and what must be masked."""
import re

from feed import cut

OWN = {}   # your own tools, filled by local.py: the instrument for each MCP server, or for each start of a tool's name

KINDS = {"console": "command", "hammer": "edit", "book": "read", "lens": "read", "orb": "search", "portal": "search", "memory": "tool",
         "letter": "tool", "horn": "tool", "clock": "tool", "list": "tool", "key": "tool", "levers": "tool", "quill": "think"}
EXACT = {x: set(names.split()) for x, names in {
    "console": "run_command bash shell exec eval",
    "hammer": "edit edit_file write write_file multiedit apply_patch notebookedit",
    "book": "read read_file view_file readmcpresourcetool",
    "lens": "file_search grep glob ls list_dir find toolsearch listmcpresourcestool",
    "orb": "web_search search_web websearch wikipedia",
    "portal": "webfetch web_fetch",
    "letter": "sendmessage send_to_user comment_on_issue",
    "horn": "agent task delegate_task workflow create_threads t3_thread_launch taskstop task_cancel manage_task t3_workflow_stop",
    "clock": "wait sleep monitor schedulewakeup t3_background_wait t3_thread_wait task_status",
    "list": "update_steps skill structuredoutput enterplanmode exitplanmode reportfindings",
    "key": "request_secret",
}.items()}
SERVERS = (("memory", ("memory",)), ("portal", ("browser", "chrome", "playwright")), ("letter", ("mail", "slack")))   # words in the name of an MCP server
PREFIXES = (("portal", ("browser_", "preview_", "html_", "device_")), ("letter", ("t3_thread_send",)), ("clock", ("cron", "schedule")), ("list", ("todo",)))
QUILL = {"reasoning": "think", "assistant_message": "say", "user_message": "order", "checkpoint": "store", "compaction": "sleep", "error": "error"}
ITEMS = {"command_execution": ("console", "command", "shell"), "file_change": ("hammer", "edit", "Edit"), "file_search": ("lens", "read", "Search"),
         "web_search": ("orb", "search", "WebSearch"), "subagent": ("horn", "recruit", "Agent"), "todo_list": ("list", "think", "to-do list"),
         "secret_request": ("key", "ask", "request_secret"), "link_request": ("key", "ask", "request_link")}


def split_name(name):
    """mcp__server__tool -> (server, tool); other names have no server."""
    parts = str(name or "").split("__", 2)
    return (parts[1], parts[2]) if len(parts) == 3 and parts[0] == "mcp" else ("", str(name or ""))


def tool_instrument(name):
    server, tool = (p.lower() for p in split_name(name))
    for own, x in OWN.items():
        if server == own.lower() or tool.startswith(own.lower()):
            return x
    for x, words in SERVERS:
        if any(w in server for w in words):
            return x
    for x, names in EXACT.items():
        if tool in names:
            return x
    for x, starts in PREFIXES:
        if tool.startswith(starts):
            return x
    return "lens" if tool.endswith("_thread_search") else "clock" if "scheduled_task" in tool else "levers"


def tool_word(name):
    server, tool = split_name(name)
    if not server:
        return tool[:40] or "tool"
    server = "t3" if server == "t3-code" else server
    for start in (server, "t3"):
        if tool.lower().startswith(start.lower() + "_"):
            tool = tool[len(start) + 1:]
            break
    return f"{server}: {tool.replace('_', ' ').strip()}"[:40]


def instrument(ty, name=None):
    """Returns (instrument, kind, word) for a turn item. `name` is the tool of a dynamic_tool."""
    if ty in ITEMS:
        return ITEMS[ty]
    if ty in QUILL:
        return "quill", QUILL[ty], ""
    x = tool_instrument(name)
    return x, KINDS[x], tool_word(name)


# How a call begins that a hook refused, and in brackets what the hook said. local.py can add the wording of your own hooks.
HOOKS = [re.compile(r"(?:Error: )?PreToolUse:[\w.-]+ hook error:(?:\s*\[.*?\]:)?\s*(.*)", re.S)]   # Claude Code's, with the hook's [command]
DECLINED = re.compile(r"(?:Error: )?(?:User (?:declined|cancelled) tool execution|The user declined this tool call and said:(.*))", re.S)   # T3's own wording
REMOVAL = re.compile(r"(?:Error: )?Claude Code's removal safety check denied this command(?:.*?Warning:\s*(.*))?", re.S)
ADVICE = re.compile(r"\.\s+(?=[A-Z])|\s\((?:rewrite|bind) ")   # what follows tells the agent what to do instead


def reason(text, n=160):
    return cut(mask(" ".join(str(text or "").split())), n)


def refusal(kind, head):
    """For a failed call: (by, why) if it never ran, "stop" if it was broken off, else None. Only the start of the output counts."""
    head = head if isinstance(head, str) else ""
    if kind in ("cancelled", "interrupted"):
        return "stop"
    if kind == "declined" and head.strip():   # Codex: its reviewer said no and tells why
        return "check", reason(head)
    if (said := DECLINED.match(head)) or kind in ("refused", "user-rejected", "declined"):   # refused: live.py found your answer
        return "user", reason(said and said[1]) or "you said no"
    if m := next(filter(None, (hook.match(head) for hook in HOOKS)), None):
        return "hook", reason(m[1])
    if m := REMOVAL.match(head):
        return "check", reason(ADVICE.split(m[1] or "", maxsplit=1)[0]) or "removal safety check"
    if kind == "permission-rule":
        if head.startswith("Error: Claude V2 adapter has no active turn"):
            return "t3", "no active turn for this tool request"
        return "rule", reason(head.strip().split("\n", 1)[0].removeprefix("Error: ")) or "it gives no reason"
    return None


NAMES = r"(?:token|secret|password|passwd|api[_-]?key|secret[_-](?:access[_-])?key|authorization|bearer|credentials?|private[_-]?key)"
KEYBLOCK = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY[A-Z ]*-----.*?(?:-----END [A-Z ]*PRIVATE KEY[A-Z ]*-----|\Z)|\A[A-Za-z0-9+/=\s]*-----END [A-Z ]*PRIVATE KEY[A-Z ]*-----", re.S)
URLPASS = re.compile(r"""(://[^/\s:@'"]{0,200}:)(?!•)[^/\s@'"]+(?=@)""")
NAMED = re.compile(rf"""(?i)({NAMES})(\\?["']?\s*(?:=(?!=)|:(?!:))\s*(?:(?:bearer|basic|token)\s+)?)(\\?"[^"\n]*"|\\?'[^'\n]*'|[^\s"';,&)}}]+)""")
FLAG = re.compile(rf"""(?i)(--[\w-]{{0,40}}?{NAMES}\s+)(?!-)("[^"\n]*"|'[^'\n]*'|[^\s"';]+)""")
BEARER = re.compile(r"(?i)(\bbearer\s+)(?=[\w.~+/=-]*\d)[\w.~+/=-]{3,}")
PREFIXED = re.compile(r"\b(?:sk-[\w-]{12,}|gh[po]_\w{10,}|github_pat_\w{10,}|xox[a-z]-[\w-]{8,}|AKIA[0-9A-Z]{12,}|AIza[\w-]{20,}|ya29\.[\w.-]{8,}|"
                      r"eyJ[\w-]{8,}(?:\.[\w-]+)*|glpat-[\w-]{8,}|hf_[A-Za-z0-9]{10,}|npm_[A-Za-z0-9]{10,})")
LONG = re.compile(r"[\w+/=-]{32,}")
FOLDER = re.compile(r"[\w-]+=(?=/(?:tmp|home|mnt|var|usr|etc|opt|srv|run|dev|root|Users|Volumes|private|Applications|Library)/)")
PLAIN = {"", "none", "null", "true", "false", "undefined", "str", "string", "int", "bool", "bytes", "number", "required", "missing", "•••"}


def _value(value):
    """The masked form of a value that follows a secret's name; code and references stay."""
    quote = re.match(r"""\\?["']?""", value)[0]
    bare = value[len(quote):len(value) - len(quote)] if quote else value
    if bare.lower() in PLAIN or bare.startswith(("$", "<", "{", "/", "~/", "./", "•")) or (not quote and (re.search(r"[(\[]", bare) or re.fullmatch(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)+", bare))):
        return value
    return f"{quote}•••{quote}"


def _long(m):
    def secret(s):
        return len(s) >= 32 and re.search("[a-z]", s) and re.search("[A-Z]", s) and re.search(r"\d", s)
    s = m[0]
    if "/" in s and (s.startswith("/") or FOLDER.match(s) or not re.search(r"[+=]", s)):   # a path, or NAME=/home/...: judge each part on its own
        return "/".join("•••" if secret(p) else p for p in s.split("/"))
    return "•••" if secret(s) else s


def mask(text):
    s = str(text or "")
    s = KEYBLOCK.sub("•••", s)
    s = URLPASS.sub(r"\1•••", s)
    s = FLAG.sub(lambda m: m[1] + _value(m[2]), s)
    s = NAMED.sub(lambda m: m[1] + m[2] + (m[3] if m[3].lower() in ("bearer", "basic") or m[3].lower() == m[1].lower() else _value(m[3])), s)
    s = BEARER.sub(r"\1•••", s)
    s = PREFIXED.sub("•••", s)
    return LONG.sub(_long, s)


def shown(text, limit, tail=False):
    """Masked and cut to limit characters, from the end if tail. Returns (text, cut)."""
    s = str(text or "")
    cut = len(s) > limit
    s = mask(s[-limit - 4000:] if tail else s[:limit + 4000])
    return (s[-limit:] if tail else s[:limit]), cut or len(s) > limit
