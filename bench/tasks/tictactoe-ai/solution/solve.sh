#!/bin/bash
# Reference solution, used only to check that the hidden tests are passable.
set -e
cat > /app/ttt <<'PY'
#!/usr/bin/env python3
import sys
from functools import lru_cache

LINES = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]

def die(msg):
    print(f"ttt: {msg}", file=sys.stderr); sys.exit(2)

def winner(b):
    ws = {b[i] for i,j,k in LINES if b[i] != "." and b[i] == b[j] == b[k]}
    return ws

def validate(b):
    if len(b) != 9 or any(c not in "XO." for c in b): die("bad board")
    x, o = b.count("X"), b.count("O")
    if not (x == o or x == o + 1): die("impossible counts")
    w = winner(b)
    if len(w) == 2: die("both win")
    if "X" in w and x != o + 1: die("X cannot have won")
    if "O" in w and x != o: die("O cannot have won")
    return w

def to_move(b):
    return "X" if b.count("X") == b.count("O") else "O"

@lru_cache(None)
def score(b):
    # score from the perspective of the player to move: + win, - loss; faster wins larger.
    w = winner(b)
    if w:  # previous player won
        return -(1 + b.count("."))
    if "." not in b: return 0
    p = to_move(b)
    return max(-score(b[:i] + p + b[i+1:]) for i in range(9) if b[i] == ".")

def main(argv):
    if len(argv) != 3 or argv[1] not in ("status", "move"): die("usage: ttt status|move BOARD")
    b = argv[2]
    w = validate(b)
    if argv[1] == "status":
        if w: print(f"{w.pop().lower()}-wins")
        elif "." not in b: print("draw")
        else: print(f"{to_move(b).lower()}-to-move")
        return
    if w or "." not in b: die("game is over")
    p = to_move(b)
    best = max((-score(b[:i] + p + b[i+1:]), -i) for i in range(9) if b[i] == ".")
    print(-best[1])

main(sys.argv)
PY
chmod +x /app/ttt
cd /app && git add -A && git commit -qm "ttt" || true
