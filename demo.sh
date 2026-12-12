#!/usr/bin/env bash
# keyforge demo: tests, layout comparison on both corpora, one forge run.
set -euo pipefail
cd "$(dirname "$0")"

echo "== tests =="
python3 -m unittest discover -s tests 2>&1 | tail -3

echo
echo "== named layouts on the prose corpus =="
python3 -m keyforge compare

echo
echo "== named layouts on the code corpus =="
python3 -m keyforge compare --corpus data/code.txt

echo
echo "== forge a layout for prose (seed 7, zxcv pinned) =="
python3 -m keyforge optimize --seed 7 --pin zxcv

echo
echo "== web UI =="
echo "python3 server.py   # then open http://127.0.0.1:8765"
