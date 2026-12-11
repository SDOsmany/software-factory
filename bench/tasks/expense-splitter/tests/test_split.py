import json
import os
import tempfile

import pytest

from harness import cli

BIN = "/app/split"


@pytest.fixture
def ws():
    d = tempfile.mkdtemp()

    def run(*args, ok=True):
        res = cli(BIN, *args, cwd=d)
        if ok:
            assert res.returncode == 0, f"{args}: {res.returncode} {res.stderr}"
        return res

    run.dir = d
    return run


def jsonout(res):
    return json.loads(res.stdout)


def setup_trip(ws, currency=None):
    args = ["group", "create", "trip", "--members", "alice,bob,carol"]
    if currency:
        args += ["--currency", currency]
    ws(*args)


def balances(ws, group="trip"):
    return jsonout(ws("balances", group, "--json"))


def test_executable_and_data_file(ws):
    assert os.access(BIN, os.X_OK)
    setup_trip(ws)
    assert os.path.exists(os.path.join(ws.dir, "split.json"))


def test_split_data_env_var(tmp_path):
    path = tmp_path / "custom.json"
    res = cli("env", f"SPLIT_DATA={path}", BIN, "group", "create", "g", "--members", "a,b", cwd=str(tmp_path))
    assert res.returncode == 0 and path.exists()


def test_simple_equal_split_and_balances(ws):
    setup_trip(ws)
    res = ws("expense", "add", "trip", "--payer", "alice", "--amount", "30.00", "--desc", "Dinner")
    assert res.stdout.strip() == "1"
    assert balances(ws) == {"alice": 2000, "bob": -1000, "carol": -1000}
    text = ws("balances", "trip").stdout.strip().splitlines()
    assert text == ["alice +20.00", "bob -10.00", "carol -10.00"]


def test_rounding_equal_alphabetical(ws):
    ws("group", "create", "flat", "--members", "carol,alice,bob")
    ws("expense", "add", "flat", "--payer", "carol", "--amount", "10", "--desc", "x")
    e = jsonout(ws("expense", "list", "flat", "--json"))[0]
    assert e["shares"] == {"alice": 334, "bob": 333, "carol": 333}
    assert e["amount_cents"] == 1000 and e["currency"] == "USD" and e["payer"] == "carol" and e["desc"] == "x"


def test_equal_among_subset(ws):
    setup_trip(ws)
    ws("expense", "add", "trip", "--payer", "bob", "--amount", "9.99", "--desc", "Taxi", "--among", "bob,carol")
    assert balances(ws) == {"alice": 0, "bob": 499, "carol": -499}


def test_exact_split(ws):
    setup_trip(ws)
    ws("expense", "add", "trip", "--payer", "alice", "--amount", "50", "--desc", "Groceries",
       "--split", "exact", "--parts", "alice=10.50,bob=20,carol=19.50")
    e = jsonout(ws("expense", "list", "trip", "--json"))[0]
    assert e["shares"] == {"alice": 1050, "bob": 2000, "carol": 1950}
    bad = ws("expense", "add", "trip", "--payer", "alice", "--amount", "50", "--desc", "x",
             "--split", "exact", "--parts", "alice=10,bob=20", ok=False)
    assert bad.returncode == 2 and bad.stderr.strip()


def test_percent_split_largest_remainder(ws):
    setup_trip(ws)
    ws("expense", "add", "trip", "--payer", "carol", "--amount", "10.00", "--desc", "Fuel",
       "--split", "percent", "--parts", "alice=33.33,bob=33.33,carol=33.34")
    e = jsonout(ws("expense", "list", "trip", "--json"))[0]
    assert e["shares"] == {"alice": 333, "bob": 333, "carol": 334}
    assert ws("expense", "add", "trip", "--payer", "carol", "--amount", "10", "--desc", "x",
              "--split", "percent", "--parts", "alice=50,bob=49", ok=False).returncode == 2


def test_shares_split(ws):
    setup_trip(ws)
    ws("expense", "add", "trip", "--payer", "alice", "--amount", "100", "--desc", "Cabin",
       "--split", "shares", "--parts", "alice=1,bob=1,carol=1")
    ws("expense", "add", "trip", "--payer", "alice", "--amount", "10", "--desc", "Wine",
       "--split", "shares", "--parts", "bob=2,carol=1")
    es = jsonout(ws("expense", "list", "trip", "--json"))
    assert es[0]["shares"] == {"alice": 3334, "bob": 3333, "carol": 3333}
    assert es[1]["shares"] == {"bob": 667, "carol": 333}
    assert ws("expense", "add", "trip", "--payer", "alice", "--amount", "10", "--desc", "x",
              "--split", "shares", "--parts", "bob=0,carol=1", ok=False).returncode == 2


def test_foreign_currency(ws):
    setup_trip(ws)
    assert ws("expense", "add", "trip", "--payer", "alice", "--amount", "10", "--desc", "x",
              "--currency", "EUR", ok=False).returncode == 2  # no rate yet
    ws("rate", "set", "trip", "EUR", "1.10")
    ws("expense", "add", "trip", "--payer", "alice", "--amount", "10.00", "--desc", "Museum", "--currency", "EUR")
    ws("rate", "set", "trip", "JPY", "0.0067")
    ws("expense", "add", "trip", "--payer", "bob", "--amount", "1234", "--desc", "Ramen", "--currency", "JPY",
       "--among", "alice,bob")
    es = jsonout(ws("expense", "list", "trip", "--json"))
    assert es[0]["amount_cents"] == 1100 and es[0]["currency"] == "EUR"
    assert es[0]["shares"] == {"alice": 367, "bob": 367, "carol": 366}
    assert es[1]["amount_cents"] == 827  # 1234 * 0.0067 = 8.2678 -> 8.27
    assert es[1]["shares"] == {"alice": 414, "bob": 413}


def test_payments_and_settle(ws):
    setup_trip(ws)
    ws("expense", "add", "trip", "--payer", "alice", "--amount", "30.00", "--desc", "Dinner")
    ws("payment", "add", "trip", "--from", "bob", "--to", "alice", "--amount", "4")
    assert balances(ws) == {"alice": 1600, "bob": -600, "carol": -1000}
    tr = jsonout(ws("settle", "trip", "--json"))
    assert len(tr) == 2 and all(t["to"] == "alice" and t["amount_cents"] > 0 for t in tr)
    assert {t["from"]: t["amount_cents"] for t in tr} == {"bob": 600, "carol": 1000}
    lines = sorted(ws("settle", "trip").stdout.strip().splitlines())
    assert lines == ["bob -> alice 6.00", "carol -> alice 10.00"]


def check_settlement(bal, transfers):
    b = dict(bal)
    payers, receivers = set(), set()
    for t in transfers:
        assert t["amount_cents"] > 0
        b[t["from"]] += t["amount_cents"]
        b[t["to"]] -= t["amount_cents"]
        payers.add(t["from"])
        receivers.add(t["to"])
    assert all(v == 0 for v in b.values()), b
    assert not payers & receivers
    nonzero = sum(1 for v in bal.values() if v)
    assert len(transfers) <= max(nonzero - 1, 0)


def test_settle_complex_group(ws):
    ws("group", "create", "big", "--members", "a,b,c,d,e,f")
    plan = [("a", "60.00", "equal", None), ("b", "13.37", "equal", "b,c,d"), ("c", "100", "shares", "a=3,d=2,f=1"),
            ("f", "7.01", "percent", "a=10,b=20,e=70"), ("e", "45", "exact", "e=5,f=40")]
    for payer, amt, how, parts in plan:
        args = ["expense", "add", "big", "--payer", payer, "--amount", amt, "--desc", "x", "--split", how]
        if how == "equal" and parts:
            args += ["--among", parts]
        elif parts:
            args += ["--parts", parts]
        ws(*args)
    ws("payment", "add", "big", "--from", "d", "--to", "a", "--amount", "3.33")
    bal = balances(ws, "big")
    assert sum(bal.values()) == 0
    check_settlement(bal, jsonout(ws("settle", "big", "--json")))


def test_nothing_to_settle(ws):
    setup_trip(ws)
    assert ws("settle", "trip").stdout.strip() == ""
    assert jsonout(ws("settle", "trip", "--json")) == []


def test_member_add_and_delete_expense(ws):
    setup_trip(ws)
    ws("member", "add", "trip", "dave")
    ws("expense", "add", "trip", "--payer", "dave", "--amount", "40", "--desc", "x")
    assert balances(ws)["dave"] == 3000
    ws("expense", "add", "trip", "--payer", "alice", "--amount", "8", "--desc", "y")
    ws("expense", "delete", "trip", "1")
    es = jsonout(ws("expense", "list", "trip", "--json"))
    assert [e["id"] for e in es] == [2]
    assert balances(ws) == {"alice": 600, "bob": -200, "carol": -200, "dave": -200}
    assert ws("expense", "delete", "trip", "1", ok=False).returncode == 2


def test_dates(ws):
    setup_trip(ws)
    ws("expense", "add", "trip", "--payer", "alice", "--amount", "1", "--desc", "x", "--date", "2026-03-04")
    assert jsonout(ws("expense", "list", "trip", "--json"))[0]["date"] == "2026-03-04"
    assert ws("expense", "add", "trip", "--payer", "alice", "--amount", "1", "--desc", "x",
              "--date", "2026-02-30", ok=False).returncode == 2


@pytest.mark.parametrize("args", [
    ["group", "create", "trip", "--members", "x,y"],                       # exists
    ["group", "create", "bad name", "--members", "x,y"],
    ["group", "create", "g2", "--members", "x,y", "--currency", "euro"],
    ["member", "add", "trip", "alice"],                                    # duplicate
    ["member", "add", "nope", "zed"],
    ["expense", "add", "trip", "--payer", "zed", "--amount", "1", "--desc", "x"],
    ["expense", "add", "trip", "--payer", "alice", "--amount", "0", "--desc", "x"],
    ["expense", "add", "trip", "--payer", "alice", "--amount", "-5", "--desc", "x"],
    ["expense", "add", "trip", "--payer", "alice", "--amount", "1.234", "--desc", "x"],
    ["expense", "add", "trip", "--payer", "alice", "--amount", "abc", "--desc", "x"],
    ["expense", "add", "trip", "--payer", "alice", "--amount", "5", "--desc", "x", "--among", "alice,zed"],
    ["payment", "add", "trip", "--from", "bob", "--to", "bob", "--amount", "1"],
    ["rate", "set", "trip", "EUR", "-1"],
    ["balances", "nope"],
    ["frobnicate", "trip"],
])
def test_errors(ws, args):
    setup_trip(ws)
    res = ws(*args, ok=False)
    assert res.returncode == 2, args
    assert res.stderr.strip()
