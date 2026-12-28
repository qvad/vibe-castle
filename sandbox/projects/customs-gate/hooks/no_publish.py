"""Claude Code asks this before each shell command. It refuses two of them, each in one of the two ways a hook can refuse."""
import json
import sys

command = json.load(sys.stdin).get("tool_input", {}).get("command", "")
if "npm publish" in command:
    print("customs-gate: publishing is not allowed from this project.", file=sys.stderr)
    sys.exit(2)
if "sealed-letter" in command:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": "customs-gate: sealed letters stay closed."}}))
