#!/bin/bash
# Reference solution, used only to check that the hidden tests are passable.
set -e
cat > /app/server.py <<'PY'
import json, os, re, threading
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

DB = "/app/data/library.json"
LOCK = threading.Lock()
PERIOD = {"standard": 14, "premium": 28}
MAXLOANS = {"standard": 3, "premium": 6}

class Err(Exception):
    def __init__(self, code, msg): self.code, self.msg = code, msg

def load():
    if os.path.exists(DB):
        with open(DB) as f: return json.load(f)
    return {"books": {}, "members": [], "loans": [], "holds": []}

def save(db):
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    with open(DB + ".tmp", "w") as f: json.dump(db, f)
    os.replace(DB + ".tmp", DB)

def d(s): return date.fromisoformat(s)

def active_loans(db, isbn=None, member=None):
    return [l for l in db["loans"] if l["returned_on"] is None
            and (isbn is None or l["isbn"] == isbn) and (member is None or l["member_id"] == member)]

def holds(db, isbn, status):
    return [h for h in db["holds"] if h["isbn"] == isbn and h["status"] in status]

def free(db, isbn):
    return db["books"][isbn]["copies"] - len(active_loans(db, isbn)) - len(holds(db, isbn, ("ready",)))

def reassign(db, isbn, today):
    while free(db, isbn) > 0:
        waiting = sorted(holds(db, isbn, ("waiting",)), key=lambda h: h["id"])
        if not waiting: break
        waiting[0]["status"] = "ready"; waiting[0]["ready_on"] = today

def tick(db, today):
    t = d(today)
    touched = set()
    for h in db["holds"]:
        if h["status"] == "ready" and t > d(h["ready_on"]) + timedelta(days=3):
            h["status"] = "expired"; touched.add(h["isbn"])
    for isbn in touched: reassign(db, isbn, today)

def book_out(db, isbn):
    b = db["books"][isbn]
    return {"isbn": isbn, "title": b["title"], "author": b["author"], "copies": b["copies"], "available": free(db, isbn)}

def member(db, mid):
    try: mid = int(mid)
    except (TypeError, ValueError): raise Err(404, "no such member")
    m = next((m for m in db["members"] if m["id"] == mid), None)
    if not m: raise Err(404, "no such member")
    return m

def member_out(db, m): return {**m, "active_loans": len(active_loans(db, member=m["id"]))}

def find(db, kind, oid):
    try: oid = int(oid)
    except ValueError: raise Err(404, "not found")
    o = next((x for x in db[kind] if x["id"] == oid), None)
    if not o: raise Err(404, "not found")
    return o

def nonempty(b, k):
    v = b.get(k)
    if not isinstance(v, str) or not v.strip(): raise Err(400, f"invalid {k}")
    return v

def handle(method, path, query, body, today):
    p = [x for x in path.split("/") if x]
    db = load(); tick(db, today)
    res = route(db, method, p, query, body, today)
    save(db)
    return res

def route(db, method, p, query, b, today):
    if method == "POST" and p == ["books"]:
        isbn, title, author = nonempty(b, "isbn"), nonempty(b, "title"), nonempty(b, "author")
        c = b.get("copies")
        if not isinstance(c, int) or isinstance(c, bool) or c < 1: raise Err(400, "invalid copies")
        if isbn in db["books"]: raise Err(409, "duplicate isbn")
        db["books"][isbn] = {"title": title, "author": author, "copies": c}
        return 201, book_out(db, isbn)
    if method == "GET" and p == ["books"]:
        q = query.get("q", "").lower()
        out = [book_out(db, i) for i, bk in db["books"].items() if q in bk["title"].lower() or q in bk["author"].lower()]
        return 200, sorted(out, key=lambda x: x["title"])
    if method == "GET" and len(p) == 2 and p[0] == "books":
        if p[1] not in db["books"]: raise Err(404, "no such book")
        return 200, book_out(db, p[1])
    if method == "POST" and p == ["members"]:
        name, email = nonempty(b, "name"), nonempty(b, "email")
        if "@" not in email: raise Err(400, "invalid email")
        if b.get("tier") not in PERIOD: raise Err(400, "invalid tier")
        if any(m["email"].lower() == email.lower() for m in db["members"]): raise Err(409, "duplicate email")
        m = {"id": len(db["members"]) + 1, "name": name, "email": email, "tier": b["tier"], "fines_cents": 0}
        db["members"].append(m); return 201, member_out(db, m)
    if method == "GET" and len(p) == 2 and p[0] == "members":
        return 200, member_out(db, member(db, p[1]))
    if method == "POST" and len(p) == 3 and p[0] == "members" and p[2] == "payments":
        m = member(db, p[1]); a = b.get("amount_cents")
        if not isinstance(a, int) or isinstance(a, bool) or a <= 0 or a > m["fines_cents"]: raise Err(400, "invalid amount")
        m["fines_cents"] -= a; return 200, member_out(db, m)
    if method == "GET" and len(p) == 3 and p[0] == "members" and p[2] == "loans":
        m = member(db, p[1])
        out = [l for l in db["loans"] if l["member_id"] == m["id"]]
        if query.get("active") == "true": out = [l for l in out if l["returned_on"] is None]
        return 200, sorted(out, key=lambda l: l["id"])
    if method == "POST" and p == ["loans"]:
        if not isinstance(b.get("isbn"), str): raise Err(400, "invalid isbn")
        if b["isbn"] not in db["books"]: raise Err(404, "no such book")
        m = member(db, b.get("member_id")); isbn = b["isbn"]
        if len(active_loans(db, member=m["id"])) >= MAXLOANS[m["tier"]]: raise Err(409, "loan limit reached")
        if m["fines_cents"] > 500: raise Err(409, "fines too high")
        if active_loans(db, isbn, m["id"]): raise Err(409, "already borrowed")
        mine = [h for h in holds(db, isbn, ("ready",)) if h["member_id"] == m["id"]]
        if not mine and free(db, isbn) <= 0: raise Err(409, "no copy available")
        for h in mine: h["status"] = "fulfilled"
        for h in holds(db, isbn, ("waiting",)):
            if h["member_id"] == m["id"]: h["status"] = "fulfilled"
        due = (d(today) + timedelta(days=PERIOD[m["tier"]])).isoformat()
        l = {"id": len(db["loans"]) + 1, "isbn": isbn, "member_id": m["id"], "loaned_on": today,
             "due_on": due, "returned_on": None, "renewals": 0}
        db["loans"].append(l); return 201, l
    if method == "POST" and len(p) == 3 and p[0] == "loans" and p[2] == "return":
        l = find(db, "loans", p[1])
        if l["returned_on"]: raise Err(409, "already returned")
        late = (d(today) - d(l["due_on"])).days
        fine = min(max(late, 0) * 25, 1000)
        l["returned_on"] = today
        member(db, l["member_id"])["fines_cents"] += fine
        reassign(db, l["isbn"], today)
        return 200, {**l, "fine_cents": fine}
    if method == "POST" and len(p) == 3 and p[0] == "loans" and p[2] == "renew":
        l = find(db, "loans", p[1])
        if l["returned_on"] or l["renewals"] >= 2 or d(today) > d(l["due_on"]) or holds(db, l["isbn"], ("waiting", "ready")):
            raise Err(409, "cannot renew")
        m = member(db, l["member_id"])
        l["due_on"] = (d(l["due_on"]) + timedelta(days=PERIOD[m["tier"]])).isoformat(); l["renewals"] += 1
        return 200, l
    if method == "GET" and p == ["reports", "overdue"]:
        out = [{**l, "days_overdue": (d(today) - d(l["due_on"])).days} for l in active_loans(db) if l["due_on"] < today]
        return 200, sorted(out, key=lambda l: (l["due_on"], l["id"]))
    if method == "POST" and p == ["holds"]:
        if not isinstance(b.get("isbn"), str): raise Err(400, "invalid isbn")
        if b["isbn"] not in db["books"]: raise Err(404, "no such book")
        m = member(db, b.get("member_id")); isbn = b["isbn"]
        if free(db, isbn) > 0: raise Err(409, "a copy is available")
        if active_loans(db, isbn, m["id"]): raise Err(409, "already borrowed")
        if any(h["member_id"] == m["id"] for h in holds(db, isbn, ("waiting", "ready"))): raise Err(409, "already holding")
        h = {"id": len(db["holds"]) + 1, "isbn": isbn, "member_id": m["id"], "placed_on": today, "status": "waiting", "ready_on": None}
        db["holds"].append(h); return 201, h
    if method == "GET" and len(p) == 2 and p[0] == "holds":
        return 200, find(db, "holds", p[1])
    if method == "DELETE" and len(p) == 2 and p[0] == "holds":
        h = find(db, "holds", p[1])
        if h["status"] in ("waiting", "ready"):
            h["status"] = "cancelled"; reassign(db, h["isbn"], today)
        return 200, h
    raise Err(404, "no such endpoint")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def go(self, method):
        u = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(u.query).items()}
        today = self.headers.get("X-Today") or datetime.now(timezone.utc).date().isoformat()
        body = {}
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", today): raise Err(400, "bad X-Today")
            d(today)
            if method == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                try: body = json.loads(self.rfile.read(n) or b"{}")
                except ValueError: raise Err(400, "invalid json")
                if not isinstance(body, dict): raise Err(400, "body must be an object")
            with LOCK: code, obj = handle(method, u.path, query, body, today)
        except Err as e: code, obj = e.code, {"error": e.msg}
        except ValueError: code, obj = 400, {"error": "bad date"}
        data = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self): self.go("GET")
    def do_POST(self): self.go("POST")
    def do_DELETE(self): self.go("DELETE")

ThreadingHTTPServer(("0.0.0.0", 8000), H).serve_forever()
PY
printf '#!/bin/bash\ncd /app && exec python3 server.py\n' > /app/start.sh
chmod +x /app/start.sh
cd /app && git add -A && git commit -qm "library loans" || true
