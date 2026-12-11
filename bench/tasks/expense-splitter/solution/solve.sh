#!/bin/bash
# Reference solution, used only to check that the hidden tests are passable.
set -e
cat > /app/split <<'PY'
#!/usr/bin/env python3
import argparse, json, os, re, sys
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, ROUND_FLOOR

def die(msg):
    print(f"split: {msg}", file=sys.stderr); sys.exit(2)

class P(argparse.ArgumentParser):
    def error(self, message): die(message)

PATH = os.environ.get("SPLIT_DATA") or "split.json"
NAME = re.compile(r"[A-Za-z0-9_-]+")

def load():
    if os.path.exists(PATH):
        with open(PATH) as f: return json.load(f)
    return {"groups": {}}

def save(db):
    with open(PATH, "w") as f: json.dump(db, f, indent=1)

def money(s):
    if not re.fullmatch(r"\d+(\.\d{1,2})?", s or ""): die(f"bad amount: {s}")
    c = int(Decimal(s) * 100)
    if c <= 0: die("amount must be positive")
    return Decimal(s)

def group(db, g):
    if g not in db["groups"]: die(f"no group {g}")
    return db["groups"][g]

def mem(grp, n):
    if n not in grp["members"]: die(f"no member {n}")
    return n

def fmt(c, sign=False):
    s = f"{abs(c) // 100}.{abs(c) % 100:02d}"
    if c < 0: return "-" + s
    return ("+" + s) if (sign and c > 0) else s

def allocate(total, weights):
    W = sum(weights.values())
    out, fr = {}, []
    for n, w in weights.items():
        exact = Decimal(total) * Decimal(w) / Decimal(W)
        base = int(exact.to_integral_value(rounding=ROUND_FLOOR))
        out[n] = base; fr.append((-(exact - base), n))
    left = total - sum(out.values())
    for _, n in sorted(fr)[:left]: out[n] += 1
    return out

def parse_parts(s, grp):
    if not s: die("--parts required")
    out = {}
    for item in s.split(","):
        if "=" not in item: die(f"bad part {item}")
        n, v = item.split("=", 1)
        mem(grp, n)
        if n in out: die(f"duplicate {n}")
        out[n] = v
    return out

def balances(grp):
    b = {m: 0 for m in grp["members"]}
    for e in grp["expenses"]:
        b[e["payer"]] += e["amount_cents"]
        for n, c in e["shares"].items(): b[n] -= c
    for p in grp["payments"]:
        b[p["from"]] += p["amount_cents"]; b[p["to"]] -= p["amount_cents"]
    return b

def main():
    a = sys.argv[1:]
    if len(a) < 2: die("usage: split <group|member|rate|expense|payment|balances|settle> ...")
    db = load()
    cmd = a[0]
    if cmd in ("balances", "settle"):
        p = P(prog=f"split {cmd}"); p.add_argument("group"); p.add_argument("--json", action="store_true")
        o = p.parse_args(a[1:]); grp = group(db, o.group); b = balances(grp)
        if cmd == "balances":
            if o.json: print(json.dumps(b))
            else:
                for m in grp["members"]: print(f"{m} {fmt(b[m], True)}")
            return
        debt = sorted([[-v, n] for n, v in b.items() if v < 0], key=lambda x: (-x[0], x[1]))
        cred = sorted([[v, n] for n, v in b.items() if v > 0], key=lambda x: (-x[0], x[1]))
        tr = []; i = j = 0
        while i < len(debt) and j < len(cred):
            x = min(debt[i][0], cred[j][0])
            tr.append({"from": debt[i][1], "to": cred[j][1], "amount_cents": x})
            debt[i][0] -= x; cred[j][0] -= x
            if debt[i][0] == 0: i += 1
            if cred[j][0] == 0: j += 1
        if o.json: print(json.dumps(tr))
        else:
            for t in tr: print(f"{t['from']} -> {t['to']} {fmt(t['amount_cents'])}")
        return
    sub = a[1]; rest = a[2:]
    if cmd == "group" and sub == "create":
        p = P(); p.add_argument("group"); p.add_argument("--members", required=True); p.add_argument("--currency", default="USD")
        o = p.parse_args(rest)
        if not NAME.fullmatch(o.group): die("bad group name")
        if o.group in db["groups"]: die("group exists")
        ms = o.members.split(",")
        if not all(NAME.fullmatch(m) for m in ms) or len(set(ms)) != len(ms): die("bad members")
        if not re.fullmatch(r"[A-Z]{3}", o.currency): die("bad currency")
        db["groups"][o.group] = {"members": ms, "currency": o.currency, "rates": {}, "expenses": [], "payments": [], "next_id": 1}
    elif cmd == "member" and sub == "add":
        if len(rest) != 2: die("usage: split member add GROUP NAME")
        grp = group(db, rest[0])
        if not NAME.fullmatch(rest[1]) or rest[1] in grp["members"]: die("bad or duplicate member")
        grp["members"].append(rest[1])
    elif cmd == "rate" and sub == "set":
        if len(rest) != 3: die("usage: split rate set GROUP CUR RATE")
        grp = group(db, rest[0])
        if not re.fullmatch(r"[A-Z]{3}", rest[1]): die("bad currency")
        if not re.fullmatch(r"\d+(\.\d+)?", rest[2]) or Decimal(rest[2]) <= 0: die("bad rate")
        grp["rates"][rest[1]] = rest[2]
    elif cmd == "expense" and sub == "add":
        p = P(); p.add_argument("group"); p.add_argument("--payer", required=True); p.add_argument("--amount", required=True)
        p.add_argument("--desc", required=True); p.add_argument("--currency"); p.add_argument("--date")
        p.add_argument("--split", default="equal", choices=["equal", "exact", "percent", "shares"])
        p.add_argument("--among"); p.add_argument("--parts")
        o = p.parse_args(rest); grp = group(db, o.group); mem(grp, o.payer)
        amt = money(o.amount)
        cur = o.currency or grp["currency"]
        if cur == grp["currency"]: rate = Decimal(1)
        elif cur in grp["rates"]: rate = Decimal(grp["rates"][cur])
        else: die(f"no rate for {cur}")
        total = int((amt * rate * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        if total <= 0: die("amount too small")
        if o.date:
            try: datetime.strptime(o.date, "%Y-%m-%d")
            except ValueError: die("bad date")
        if o.split == "equal":
            if o.parts: die("--parts not used with equal")
            names = o.among.split(",") if o.among else list(grp["members"])
            for n in names: mem(grp, n)
            if len(set(names)) != len(names): die("duplicate participant")
            weights = {n: 1 for n in names}
        else:
            if o.among: die("--among only with equal")
            parts = parse_parts(o.parts, grp)
            if o.split == "exact":
                weights = {n: int(money(v) * 100) for n, v in parts.items()}
                if sum(weights.values()) != int(amt * 100): die("parts must add up to the amount")
            elif o.split == "percent":
                weights = {}
                for n, v in parts.items():
                    if not re.fullmatch(r"\d+(\.\d{1,2})?", v) or Decimal(v) <= 0: die("bad percent")
                    weights[n] = Decimal(v)
                if sum(weights.values()) != 100: die("percentages must add up to 100")
            else:
                weights = {}
                for n, v in parts.items():
                    if not re.fullmatch(r"\d+", v) or int(v) < 1: die("bad shares")
                    weights[n] = int(v)
        e = {"id": grp["next_id"], "payer": o.payer, "amount_cents": total, "currency": cur, "desc": o.desc,
             "date": o.date or datetime.now(timezone.utc).date().isoformat(), "shares": allocate(total, weights)}
        grp["next_id"] += 1; grp["expenses"].append(e); save(db); print(e["id"]); return
    elif cmd == "expense" and sub == "list":
        p = P(); p.add_argument("group"); p.add_argument("--json", action="store_true")
        o = p.parse_args(rest); grp = group(db, o.group)
        es = sorted(grp["expenses"], key=lambda e: e["id"])
        if o.json: print(json.dumps(es))
        else:
            for e in es: print(f"{e['id']} {e['date']} {e['payer']} {fmt(e['amount_cents'])} {e['desc']}")
        return
    elif cmd == "expense" and sub == "delete":
        if len(rest) != 2: die("usage: split expense delete GROUP ID")
        grp = group(db, rest[0])
        e = next((e for e in grp["expenses"] if str(e["id"]) == rest[1]), None)
        if not e: die("no such expense")
        grp["expenses"].remove(e)
    elif cmd == "payment" and sub == "add":
        p = P(); p.add_argument("group"); p.add_argument("--from", dest="frm", required=True); p.add_argument("--to", required=True)
        p.add_argument("--amount", required=True)
        o = p.parse_args(rest); grp = group(db, o.group); mem(grp, o.frm); mem(grp, o.to)
        if o.frm == o.to: die("from and to must differ")
        grp["payments"].append({"from": o.frm, "to": o.to, "amount_cents": int(money(o.amount) * 100)})
    else:
        die("unknown command")
    save(db)

main()
PY
chmod +x /app/split
cd /app && git add -A && git commit -qm "split" || true
