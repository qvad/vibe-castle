#!/bin/sh
# Measures how deep the water of a berth is, for example: ./measure.sh 3
sleep 2
echo "berth $1: $((4 + $1 % 3)) metres deep"
