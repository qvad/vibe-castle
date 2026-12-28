#!/bin/sh
# Waits until the harbor master reports something, for example: ./wait-for.sh noon-bell
until test -e ~/reports/"$1"; do sleep 1; done
echo "reported: $1"
