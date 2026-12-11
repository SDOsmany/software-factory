#!/bin/bash
# Reference solution, used only to check that the hidden tests are passable.
set -e
cat > /app/wordfreq <<'PY'
#!/usr/bin/env python3
import argparse, json, re, sys
from collections import Counter

class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"wordfreq: {message}", file=sys.stderr)
        sys.exit(2)

def nonneg(v):
    if not re.fullmatch(r"\d+", v):
        raise argparse.ArgumentTypeError(f"not a whole number >= 0: {v}")
    return int(v)

p = Parser(prog="wordfreq")
p.add_argument("--top", type=nonneg, default=10)
p.add_argument("--min-length", type=nonneg, default=1)
p.add_argument("--stopwords")
p.add_argument("--json", action="store_true")
p.add_argument("files", nargs="*")
a = p.parse_args()

def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError as e:
        print(f"wordfreq: {path}: {e.strerror}", file=sys.stderr)
        sys.exit(2)

stop = set()
if a.stopwords:
    for line in read(a.stopwords).splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            stop.add(line.lower())
texts = [read(f) for f in a.files] if a.files else [sys.stdin.read()]
c = Counter()
for t in texts:
    for w in re.findall(r"[A-Za-z]+", t):
        w = w.lower()
        if len(w) >= a.min_length and w not in stop:
            c[w] += 1
items = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))
if a.top:
    items = items[: a.top]
if a.json:
    print(json.dumps([{"word": w, "count": n} for w, n in items]))
else:
    for w, n in items:
        print(f"{n}\t{w}")
PY
chmod +x /app/wordfreq
cd /app && git add -A && git commit -qm "wordfreq" || true
