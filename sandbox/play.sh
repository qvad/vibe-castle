#!/bin/sh
# The fake work in one go: T3 Code in its box, the projects, the game on their data, and all tasks or those named.
# Ctrl+C ends the game and the box; the threads stay.
cd "$(dirname "$0")/.." || exit
[ $# -gt 0 ] || set -- all
python3 sandbox/box.py up && python3 sandbox/tasks.py setup || exit
env -u T3_URL -u T3_USERDATA T3CODE_HOME="$PWD/sandbox/data/home/.t3" python3 server.py --port 18470 & game=$!
trap 'kill $game; python3 sandbox/box.py down' EXIT
trap exit INT TERM
curl -sf -o /dev/null --retry 40 --retry-delay 1 --retry-connrefused http://127.0.0.1:18470/ || exit
# This page signs the browser in to the T3 in the box: there you answer the agents.
xdg-open "$(python3 sandbox/box.py sh "t3 auth pairing create --ttl 5m --json --base-url http://127.0.0.1:${BOX_PORT:-13773}" | python3 -c 'import json, sys; print(json.load(sys.stdin)["pairUrl"])')"
xdg-open http://127.0.0.1:18470/
python3 sandbox/tasks.py start "$@" && echo "The agents work. In the game, o on a dwarf opens his thread in T3. Ctrl+C ends all."
wait $game
