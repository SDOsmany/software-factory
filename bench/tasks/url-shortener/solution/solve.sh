#!/bin/bash
# Reference solution, used only to check that the hidden tests are passable.
set -e
cat > /app/server.py <<'PY'
import json, os, re, secrets, string, threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

DB = "/app/data/links.json"
LOCK = threading.Lock()
ALPH = string.ascii_letters + string.digits

def now(): return datetime.now(timezone.utc)
def iso(dt): return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def load():
    if os.path.exists(DB):
        with open(DB) as f: return json.load(f)
    return {"links": []}

def save(db):
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    with open(DB + ".tmp", "w") as f: json.dump(db, f)
    os.replace(DB + ".tmp", DB)

def parse_time(v):
    if not isinstance(v, str): return None
    try: dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError: return None
    if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
    return dt

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj=None, headers=None):
        data = b"" if obj is None else json.dumps(obj).encode()
        self.send_response(code)
        for k, v in (headers or {}).items(): self.send_header(k, v)
        if obj is not None: self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def parts(self): return [p for p in urlparse(self.path).path.split("/") if p]
    def find(self, db, code): return next((l for l in db["links"] if l["code"] == code), None)

    def do_POST(self):
        if self.parts() != ["api", "links"]: return self.send(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length") or 0)
        try: b = json.loads(self.rfile.read(n) or b"null")
        except ValueError: return self.send(400, {"error": "invalid json"})
        if not isinstance(b, dict): return self.send(400, {"error": "body must be an object"})
        url = b.get("url")
        if not isinstance(url, str): return self.send(400, {"error": "url required"})
        u = urlparse(url)
        if u.scheme not in ("http", "https") or not u.netloc: return self.send(400, {"error": "invalid url"})
        exp = None
        if b.get("expires_at") is not None:
            exp = parse_time(b["expires_at"])
            if exp is None: return self.send(400, {"error": "invalid expires_at"})
        with LOCK:
            db = load()
            alias = b.get("alias")
            if alias is not None:
                if not isinstance(alias, str) or not re.fullmatch(r"[A-Za-z0-9_-]{3,32}", alias) or alias.lower() == "api":
                    return self.send(400, {"error": "invalid alias"})
                if self.find(db, alias): return self.send(409, {"error": "alias taken"})
                code = alias
            else:
                while True:
                    code = "".join(secrets.choice(ALPH) for _ in range(6))
                    if not self.find(db, code): break
            link = {"code": code, "url": url, "short_url": f"http://localhost:8000/{code}",
                    "created_at": iso(now()), "expires_at": iso(exp) if exp else None,
                    "clicks": 0, "last_clicked_at": None, "_seq": len(db["links"]) and max(l["_seq"] for l in db["links"]) + 1}
            db["links"].append(link); save(db)
        return self.send(201, {k: v for k, v in link.items() if not k.startswith("_")})

    def do_GET(self):
        p = self.parts()
        with LOCK:
            db = load()
            if p == ["api", "links"]:
                out = sorted(db["links"], key=lambda l: -l["_seq"])
                return self.send(200, [{k: v for k, v in l.items() if not k.startswith("_")} for l in out])
            if len(p) == 3 and p[:2] == ["api", "links"]:
                l = self.find(db, p[2])
                return self.send(200, {k: v for k, v in l.items() if not k.startswith("_")}) if l else self.send(404, {"error": "not found"})
            if len(p) == 1:
                l = self.find(db, p[0])
                if not l: return self.send(404, {"error": "not found"})
                if l["expires_at"] and parse_time(l["expires_at"]) < now(): return self.send(410, {"error": "expired"})
                l["clicks"] += 1; l["last_clicked_at"] = iso(now()); save(db)
                return self.send(302, None, {"Location": l["url"]})
        self.send(404, {"error": "not found"})

    def do_DELETE(self):
        p = self.parts()
        if len(p) != 3 or p[:2] != ["api", "links"]: return self.send(404, {"error": "not found"})
        with LOCK:
            db = load(); l = self.find(db, p[2])
            if not l: return self.send(404, {"error": "not found"})
            db["links"].remove(l); save(db)
        self.send(204)

ThreadingHTTPServer(("0.0.0.0", 8000), H).serve_forever()
PY
printf '#!/bin/bash\ncd /app && exec python3 server.py\n' > /app/start.sh
chmod +x /app/start.sh
cd /app && git add -A && git commit -qm "short links" || true
