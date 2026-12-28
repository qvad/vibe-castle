#!/bin/sh
# Start the game server if it is not running, wait until it answers, then open the game.
systemctl --user start vibe-castle &&
curl -sf -o /dev/null --retry 40 --retry-delay 1 --retry-connrefused http://127.0.0.1:8437/ &&
exec xdg-open http://127.0.0.1:8437/
