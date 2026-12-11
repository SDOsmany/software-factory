import itertools
import shutil
from datetime import date, timedelta

import pytest

from harness import Server

START = date(2030, 1, 1)


class Clock:
    """Time only moves forward across the whole module, as the brief promises."""
    def __init__(self):
        self.day = START

    def advance(self, days):
        self.day += timedelta(days=days)
        return self.day

    def iso(self, days=0):
        return (self.day + timedelta(days=days)).isoformat()


clock = Clock()
ids = itertools.count(1)


@pytest.fixture(scope="module")
def srv():
    shutil.rmtree("/app/data", ignore_errors=True)
    s = Server().start()
    yield s
    s.stop()


def call(srv, method, path, body=None):
    return srv.request(method, path, body, headers={"X-Today": clock.iso()})


def ok(res, status=200):
    assert res.status == status, (res.status, res.body)
    return res.json()


def book(srv, copies=1, title=None, author="Anon"):
    n = next(ids)
    return ok(call(srv, "POST", "/books", {"isbn": f"isbn-{n}", "title": title or f"Book {n}",
                                             "author": author, "copies": copies}), 201)


def member(srv, tier="standard"):
    n = next(ids)
    return ok(call(srv, "POST", "/members", {"name": f"M{n}", "email": f"m{n}@example.com", "tier": tier}), 201)


def borrow(srv, b, m, status=201):
    return call(srv, "POST", "/loans", {"isbn": b["isbn"], "member_id": m["id"]}), status


def lend(srv, b, m):
    return ok(call(srv, "POST", "/loans", {"isbn": b["isbn"], "member_id": m["id"]}), 201)


def test_create_book_and_get(srv):
    b = book(srv, copies=2, title="Dune", author="Frank Herbert")
    assert b == {"isbn": b["isbn"], "title": "Dune", "author": "Frank Herbert", "copies": 2, "available": 2}
    assert ok(call(srv, "GET", f"/books/{b['isbn']}")) == b
    assert call(srv, "GET", "/books/nope").status == 404


def test_book_validation_and_duplicate(srv):
    b = book(srv)
    assert call(srv, "POST", "/books", {**{k: b[k] for k in ("isbn", "title", "author")}, "copies": 1}).status == 409
    for bad in ({"isbn": "x1", "title": "t", "author": "a", "copies": 0},
                {"isbn": "x2", "title": "", "author": "a", "copies": 1},
                {"isbn": "x3", "title": "t", "author": "a", "copies": "2"},
                {"title": "t", "author": "a", "copies": 1}):
        assert call(srv, "POST", "/books", bad).status == 400


def test_search_books(srv):
    a = book(srv, title="Zebra Patterns", author="Ann Lake")
    c = book(srv, title="All About Lakes", author="Bo Hill")
    res = ok(call(srv, "GET", "/books?q=LAKE"))
    found = [x["isbn"] for x in res if x["isbn"] in (a["isbn"], c["isbn"])]
    assert found == [c["isbn"], a["isbn"]]  # sorted by title
    titles = [x["title"] for x in ok(call(srv, "GET", "/books"))]
    assert titles == sorted(titles)


def test_members(srv):
    m = member(srv, "premium")
    assert m["tier"] == "premium" and m["fines_cents"] == 0 and m["active_loans"] == 0 and isinstance(m["id"], int)
    assert ok(call(srv, "GET", f"/members/{m['id']}")) == m
    assert call(srv, "POST", "/members", {"name": "X", "email": m["email"].upper(), "tier": "standard"}).status == 409
    assert call(srv, "POST", "/members", {"name": "X", "email": "no-at-sign", "tier": "standard"}).status == 400
    assert call(srv, "POST", "/members", {"name": "X", "email": "x@y.z", "tier": "gold"}).status == 400
    assert call(srv, "GET", "/members/99999").status == 404


def test_loan_period_by_tier(srv):
    s, p = member(srv), member(srv, "premium")
    b1, b2 = book(srv), book(srv)
    l1, l2 = lend(srv, b1, s), lend(srv, b2, p)
    assert l1["loaned_on"] == clock.iso() and l1["due_on"] == clock.iso(14)
    assert l2["due_on"] == clock.iso(28)
    assert l1["returned_on"] is None and l1["renewals"] == 0
    assert ok(call(srv, "GET", f"/books/{b1['isbn']}"))["available"] == 0
    assert ok(call(srv, "GET", f"/members/{s['id']}"))["active_loans"] == 1


def test_unknown_book_or_member(srv):
    m, b = member(srv), book(srv)
    assert call(srv, "POST", "/loans", {"isbn": "missing", "member_id": m["id"]}).status == 404
    assert call(srv, "POST", "/loans", {"isbn": b["isbn"], "member_id": 99999}).status == 404


def test_loan_limits(srv):
    s, p = member(srv), member(srv, "premium")
    books = [book(srv) for _ in range(7)]
    for b in books[:3]:
        lend(srv, b, s)
    assert call(srv, "POST", "/loans", {"isbn": books[3]["isbn"], "member_id": s["id"]}).status == 409
    for b in books[3:7]:
        lend(srv, b, p)  # premium can go past 3


def test_no_copy_and_no_double_loan(srv):
    b = book(srv, copies=2)
    m1, m2, m3 = member(srv), member(srv), member(srv)
    lend(srv, b, m1)
    assert call(srv, "POST", "/loans", {"isbn": b["isbn"], "member_id": m1["id"]}).status == 409
    lend(srv, b, m2)
    assert call(srv, "POST", "/loans", {"isbn": b["isbn"], "member_id": m3["id"]}).status == 409


def test_return_on_time_no_fine(srv):
    b, m = book(srv), member(srv)
    l = lend(srv, b, m)
    clock.advance(14)
    r = ok(call(srv, "POST", f"/loans/{l['id']}/return"))
    assert r["fine_cents"] == 0 and r["returned_on"] == clock.iso()
    assert call(srv, "POST", f"/loans/{l['id']}/return").status == 409
    assert ok(call(srv, "GET", f"/books/{b['isbn']}"))["available"] == 1


def test_late_fine_and_cap(srv):
    b1, b2, m = book(srv), book(srv), member(srv, "premium")
    l1, l2 = lend(srv, b1, m), lend(srv, b2, m)
    clock.advance(28 + 10)
    r1 = ok(call(srv, "POST", f"/loans/{l1['id']}/return"))
    assert r1["fine_cents"] == 250
    clock.advance(100)
    r2 = ok(call(srv, "POST", f"/loans/{l2['id']}/return"))
    assert r2["fine_cents"] == 1000
    assert ok(call(srv, "GET", f"/members/{m['id']}"))["fines_cents"] == 1250


def test_fines_block_borrowing_and_payments(srv):
    b, b2, m = book(srv), book(srv), member(srv)
    l = lend(srv, b, m)
    clock.advance(14 + 21)  # 21 days late -> 525 cents
    ok(call(srv, "POST", f"/loans/{l['id']}/return"))
    assert ok(call(srv, "GET", f"/members/{m['id']}"))["fines_cents"] == 525
    assert call(srv, "POST", "/loans", {"isbn": b2["isbn"], "member_id": m["id"]}).status == 409
    assert call(srv, "POST", f"/members/{m['id']}/payments", {"amount_cents": 600}).status == 400
    assert call(srv, "POST", f"/members/{m['id']}/payments", {"amount_cents": 0}).status == 400
    paid = ok(call(srv, "POST", f"/members/{m['id']}/payments", {"amount_cents": 25}))
    assert paid["fines_cents"] == 500
    lend(srv, b2, m)  # exactly 500 is allowed


def test_renewals(srv):
    b, m = book(srv), member(srv)
    l = lend(srv, b, m)
    r = ok(call(srv, "POST", f"/loans/{l['id']}/renew"))
    assert r["due_on"] == clock.iso(28) and r["renewals"] == 1
    clock.advance(20)
    r = ok(call(srv, "POST", f"/loans/{l['id']}/renew"))
    # standard period is 14 days; two renewals push the original due date 28 days out
    assert r["renewals"] == 2 and r["due_on"] == (date.fromisoformat(l["due_on"]) + timedelta(days=28)).isoformat()
    assert call(srv, "POST", f"/loans/{l['id']}/renew").status == 409  # third renewal


def test_cannot_renew_overdue_or_returned(srv):
    b1, b2, m = book(srv), book(srv), member(srv)
    l1, l2 = lend(srv, b1, m), lend(srv, b2, m)
    clock.advance(15)
    assert call(srv, "POST", f"/loans/{l1['id']}/renew").status == 409
    ok(call(srv, "POST", f"/loans/{l2['id']}/return"))
    assert call(srv, "POST", f"/loans/{l2['id']}/renew").status == 409


def test_member_loans_listing(srv):
    b1, b2, m = book(srv), book(srv), member(srv)
    l1, l2 = lend(srv, b1, m), lend(srv, b2, m)
    ok(call(srv, "POST", f"/loans/{l1['id']}/return"))
    all_loans = ok(call(srv, "GET", f"/members/{m['id']}/loans"))
    assert [x["id"] for x in all_loans] == [l1["id"], l2["id"]]
    active = ok(call(srv, "GET", f"/members/{m['id']}/loans?active=true"))
    assert [x["id"] for x in active] == [l2["id"]]


def test_overdue_report(srv):
    b1, b2, m1, m2 = book(srv), book(srv), member(srv), member(srv, "premium")
    l1 = lend(srv, b1, m1)
    clock.advance(1)
    l2 = lend(srv, b2, m2)
    clock.advance(40)
    rep = ok(call(srv, "GET", "/reports/overdue"))
    mine = [x for x in rep if x["id"] in (l1["id"], l2["id"])]
    assert [x["id"] for x in mine] == [l1["id"], l2["id"]]
    assert mine[0]["days_overdue"] == 40 + 1 - 14 and mine[1]["days_overdue"] == 40 - 28
    keys = [(x["due_on"], x["id"]) for x in rep]
    assert keys == sorted(keys)
    for x in (l1, l2):
        ok(call(srv, "POST", f"/loans/{x['id']}/return"))


def test_hold_only_when_unavailable(srv):
    b, m1, m2 = book(srv), member(srv), member(srv)
    assert call(srv, "POST", "/holds", {"isbn": b["isbn"], "member_id": m2["id"]}).status == 409
    lend(srv, b, m1)
    assert call(srv, "POST", "/holds", {"isbn": b["isbn"], "member_id": m1["id"]}).status == 409  # has it
    h = ok(call(srv, "POST", "/holds", {"isbn": b["isbn"], "member_id": m2["id"]}), 201)
    assert h["status"] == "waiting" and h["ready_on"] is None and h["placed_on"] == clock.iso()
    assert call(srv, "POST", "/holds", {"isbn": b["isbn"], "member_id": m2["id"]}).status == 409  # duplicate


def test_hold_queue_and_pickup(srv):
    b, owner, first, second = book(srv), member(srv), member(srv), member(srv)
    l = lend(srv, b, owner)
    h1 = ok(call(srv, "POST", "/holds", {"isbn": b["isbn"], "member_id": first["id"]}), 201)
    h2 = ok(call(srv, "POST", "/holds", {"isbn": b["isbn"], "member_id": second["id"]}), 201)
    assert call(srv, "POST", f"/loans/{l['id']}/renew").status == 409  # someone is waiting
    clock.advance(5)
    ok(call(srv, "POST", f"/loans/{l['id']}/return"))
    h1 = ok(call(srv, "GET", f"/holds/{h1['id']}"))
    assert h1["status"] == "ready" and h1["ready_on"] == clock.iso()
    assert ok(call(srv, "GET", f"/books/{b['isbn']}"))["available"] == 0
    assert call(srv, "POST", "/loans", {"isbn": b["isbn"], "member_id": second["id"]}).status == 409
    lend(srv, b, first)
    assert ok(call(srv, "GET", f"/holds/{h1['id']}"))["status"] == "fulfilled"
    assert ok(call(srv, "GET", f"/holds/{h2['id']}"))["status"] == "waiting"


def test_hold_expiry_passes_copy_on(srv):
    b, owner, first, second = book(srv), member(srv), member(srv), member(srv)
    l = lend(srv, b, owner)
    h1 = ok(call(srv, "POST", "/holds", {"isbn": b["isbn"], "member_id": first["id"]}), 201)
    h2 = ok(call(srv, "POST", "/holds", {"isbn": b["isbn"], "member_id": second["id"]}), 201)
    ok(call(srv, "POST", f"/loans/{l['id']}/return"))
    ready_day = clock.iso()
    clock.advance(3)
    assert ok(call(srv, "GET", f"/holds/{h1['id']}"))["status"] == "ready"
    clock.advance(1)
    assert ok(call(srv, "GET", f"/holds/{h1['id']}"))["status"] == "expired"
    h2 = ok(call(srv, "GET", f"/holds/{h2['id']}"))
    assert h2["status"] == "ready" and h2["ready_on"] == clock.iso() and h2["ready_on"] > ready_day
    assert call(srv, "POST", "/loans", {"isbn": b["isbn"], "member_id": first["id"]}).status == 409


def test_last_hold_expiry_makes_copy_available(srv):
    b, owner, first = book(srv), member(srv), member(srv)
    l = lend(srv, b, owner)
    h = ok(call(srv, "POST", "/holds", {"isbn": b["isbn"], "member_id": first["id"]}), 201)
    ok(call(srv, "POST", f"/loans/{l['id']}/return"))
    clock.advance(4)
    assert ok(call(srv, "GET", f"/books/{b['isbn']}"))["available"] == 1
    assert ok(call(srv, "GET", f"/holds/{h['id']}"))["status"] == "expired"


def test_cancel_ready_hold(srv):
    b, owner, first, second = book(srv), member(srv), member(srv), member(srv)
    l = lend(srv, b, owner)
    h1 = ok(call(srv, "POST", "/holds", {"isbn": b["isbn"], "member_id": first["id"]}), 201)
    h2 = ok(call(srv, "POST", "/holds", {"isbn": b["isbn"], "member_id": second["id"]}), 201)
    ok(call(srv, "POST", f"/loans/{l['id']}/return"))
    clock.advance(1)
    c = ok(call(srv, "DELETE", f"/holds/{h1['id']}"))
    assert c["status"] == "cancelled"
    assert ok(call(srv, "GET", f"/holds/{h2['id']}"))["status"] == "ready"
    lend(srv, b, second)


def test_survives_restart(srv):
    b, m = book(srv), member(srv)
    l = lend(srv, b, m)
    srv.stop()
    srv.start()
    assert ok(call(srv, "GET", f"/books/{b['isbn']}"))["available"] == 0
    assert ok(call(srv, "GET", f"/members/{m['id']}/loans"))[0]["id"] == l["id"]
