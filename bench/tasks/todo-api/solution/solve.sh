#!/bin/bash
# Reference solution, used only to check that the hidden tests are passable.
set -e
mkdir -p /app/data
cat > /app/server.py <<'PY'
import json, os, re, threading
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

DB = "/app/data/todos.json"
LOCK = threading.Lock()
FIELDS = {"title", "notes", "due", "priority", "tags", "done"}

def load():
    if os.path.exists(DB):
        with open(DB) as f: return json.load(f)
    return {"next_id": 1, "todos": []}

def save(db):
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    tmp = DB + ".tmp"
    with open(tmp, "w") as f: json.dump(db, f)
    os.replace(tmp, DB)

def valid_date(v):
    if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v): return False
    try: date.fromisoformat(v); return True
    except ValueError: return False

def check(body, partial):
    if not isinstance(body, dict): return "body must be an object"
    extra = set(body) - FIELDS
    if extra: return f"unknown fields: {sorted(extra)}"
    if not partial and "title" not in body: return "title is required"
    if "title" in body:
        t = body["title"]
        if not isinstance(t, str) or not t.strip() or len(t) > 200: return "invalid title"
    if "notes" in body and not isinstance(body["notes"], str): return "invalid notes"
    if "due" in body and body["due"] is not None and not valid_date(body["due"]): return "invalid due"
    if "priority" in body and body["priority"] not in ("low", "normal", "high"): return "invalid priority"
    if "tags" in body:
        tg = body["tags"]
        if not isinstance(tg, list) or not all(isinstance(x, str) and x for x in tg): return "invalid tags"
    if "done" in body and not isinstance(body["done"], bool): return "invalid done"
    return None

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj=None):
        data = b"" if obj is None else json.dumps(obj).encode()
        self.send_response(code)
        if obj is not None: self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers(); self.wfile.write(data)
    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try: return json.loads(self.rfile.read(n) or b"null")
        except ValueError: return None
    def route(self):
        u = urlparse(self.path); parts = [p for p in u.path.split("/") if p]
        return u, parts
    def find(self, db, sid):
        if not sid.isdigit(): return None
        return next((t for t in db["todos"] if t["id"] == int(sid)), None)

    def do_GET(self):
        u, parts = self.route()
        with LOCK:
            db = load()
            if parts == ["todos"]:
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                out = db["todos"]
                if "done" in q: out = [t for t in out if t["done"] == (q["done"] == "true")]
                if "tag" in q: out = [t for t in out if q["tag"] in t["tags"]]
                if "priority" in q: out = [t for t in out if t["priority"] == q["priority"]]
                if "due_before" in q: out = [t for t in out if t["due"] and t["due"] < q["due_before"]]
                if "q" in q:
                    s = q["q"].lower(); out = [t for t in out if s in t["title"].lower() or s in t["notes"].lower()]
                return self.send(200, sorted(out, key=lambda t: t["id"]))
            if len(parts) == 2 and parts[0] == "todos":
                t = self.find(db, parts[1])
                return self.send(200, t) if t else self.send(404, {"error": "not found"})
            if parts == ["stats"]:
                today = datetime.now(timezone.utc).date().isoformat()
                ts = db["todos"]; done = sum(t["done"] for t in ts)
                overdue = sum(1 for t in ts if not t["done"] and t["due"] and t["due"] < today)
                return self.send(200, {"total": len(ts), "done": done, "open": len(ts) - done, "overdue": overdue})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        u, parts = self.route()
        with LOCK:
            db = load()
            if parts == ["todos"]:
                b = self.body(); err = check(b, False)
                if err: return self.send(400, {"error": err})
                t = {"id": db["next_id"], "title": b["title"], "notes": b.get("notes", ""),
                     "due": b.get("due"), "priority": b.get("priority", "normal"), "tags": b.get("tags", []),
                     "done": b.get("done", False),
                     "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
                db["next_id"] += 1; db["todos"].append(t); save(db)
                return self.send(201, t)
            if len(parts) == 3 and parts[0] == "todos" and parts[2] == "complete":
                t = self.find(db, parts[1])
                if not t: return self.send(404, {"error": "not found"})
                t["done"] = True; save(db); return self.send(200, t)
        self.send(404, {"error": "not found"})

    def do_PATCH(self):
        u, parts = self.route()
        with LOCK:
            db = load()
            if len(parts) == 2 and parts[0] == "todos":
                t = self.find(db, parts[1])
                if not t: return self.send(404, {"error": "not found"})
                b = self.body(); err = check(b, True)
                if err: return self.send(400, {"error": err})
                t.update(b); save(db); return self.send(200, t)
        self.send(404, {"error": "not found"})

    def do_DELETE(self):
        u, parts = self.route()
        with LOCK:
            db = load()
            if len(parts) == 2 and parts[0] == "todos":
                t = self.find(db, parts[1])
                if not t: return self.send(404, {"error": "not found"})
                db["todos"].remove(t); save(db); return self.send(204)
        self.send(404, {"error": "not found"})

ThreadingHTTPServer(("0.0.0.0", 8000), H).serve_forever()
PY
printf '#!/bin/bash\ncd /app && exec python3 server.py\n' > /app/start.sh
chmod +x /app/start.sh
cd /app && git add -A && git commit -qm "todo api" || true
