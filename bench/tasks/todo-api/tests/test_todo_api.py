import re
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from harness import Server

TODAY = datetime.now(timezone.utc).date()


@pytest.fixture(scope="module")
def srv():
    shutil.rmtree("/app/data", ignore_errors=True)
    s = Server().start()
    yield s
    s.stop()


def create(srv, **body):
    r = srv.request("POST", "/todos", body)
    assert r.status == 201, r.body
    return r.json()


def test_create_defaults(srv):
    t = create(srv, title="Buy milk")
    assert t["id"] == 1
    assert t["title"] == "Buy milk"
    assert t["notes"] == "" and t["due"] is None and t["priority"] == "normal"
    assert t["tags"] == [] and t["done"] is False
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z", t["created_at"])


def test_create_full_and_get(srv):
    t = create(srv, title="Report", notes="quarterly numbers", due="2030-01-31", priority="high", tags=["work"])
    r = srv.request("GET", f"/todos/{t['id']}")
    assert r.status == 200 and r.json() == t
    assert t["id"] == 2


@pytest.mark.parametrize("body", [
    {}, {"title": ""}, {"title": "   "}, {"title": "x" * 201}, {"title": 5},
    {"title": "a", "due": "2030-02-30"}, {"title": "a", "due": "tomorrow"},
    {"title": "a", "priority": "urgent"}, {"title": "a", "tags": "work"}, {"title": "a", "tags": [""]},
    {"title": "a", "done": "yes"}, {"title": "a", "colour": "red"}, {"title": "a", "id": 99},
    [], "text",
])
def test_create_validation(srv, body):
    r = srv.request("POST", "/todos", body)
    assert r.status == 400
    assert "error" in r.json()


def test_invalid_json(srv):
    assert srv.request("POST", "/todos", raw=b"{not json").status == 400


def test_title_200_chars_ok(srv):
    t = create(srv, title="y" * 200)
    srv.request("DELETE", f"/todos/{t['id']}")


def test_unknown_id(srv):
    assert srv.request("GET", "/todos/9999").status == 404
    assert srv.request("PATCH", "/todos/9999", {"title": "x"}).status == 404
    assert srv.request("DELETE", "/todos/9999").status == 404
    assert srv.request("POST", "/todos/9999/complete").status == 404


def test_patch(srv):
    t = create(srv, title="Draft")
    r = srv.request("PATCH", f"/todos/{t['id']}", {"title": "Final", "tags": ["a", "b"], "due": None})
    assert r.status == 200
    u = r.json()
    assert u["title"] == "Final" and u["tags"] == ["a", "b"] and u["notes"] == "" and u["id"] == t["id"]
    assert srv.request("PATCH", f"/todos/{t['id']}", {"priority": "nope"}).status == 400
    assert srv.request("PATCH", f"/todos/{t['id']}", {"created_at": "x"}).status == 400
    assert srv.request("GET", f"/todos/{t['id']}").json()["title"] == "Final"


def test_complete(srv):
    t = create(srv, title="Call mum")
    r = srv.request("POST", f"/todos/{t['id']}/complete")
    assert r.status == 200 and r.json()["done"] is True


def test_delete_and_ids_not_reused(srv):
    t = create(srv, title="Temp")
    r = srv.request("DELETE", f"/todos/{t['id']}")
    assert r.status == 204 and not r.body
    assert srv.request("GET", f"/todos/{t['id']}").status == 404
    t2 = create(srv, title="Next")
    assert t2["id"] > t["id"]
    srv.request("DELETE", f"/todos/{t2['id']}")


def test_list_and_filters(srv):
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    a = create(srv, title="Alpha task", tags=["home"], priority="low", due=yesterday)
    b = create(srv, title="Beta", notes="contains ALPHA in notes", tags=["work"], priority="high", due="2031-06-01")
    c = create(srv, title="Gamma", tags=["home", "work"])
    srv.request("POST", f"/todos/{c['id']}/complete")
    everything = srv.request("GET", "/todos").json()
    ids = [t["id"] for t in everything]
    assert ids == sorted(ids)
    mine = {a["id"], b["id"], c["id"]}

    def q(query):
        r = srv.request("GET", "/todos?" + query)
        assert r.status == 200
        return {t["id"] for t in r.json()} & mine

    assert q("tag=home") == {a["id"], c["id"]}
    assert q("tag=work&done=false") == {b["id"]}
    assert q("done=true") == {c["id"]}
    assert q("priority=high") == {b["id"]}
    assert q("due_before=2031-01-01") == {a["id"]}
    assert q("q=alpha") == {a["id"], b["id"]}
    assert q("q=alpha&tag=work") == {b["id"]}


def test_stats(srv):
    todos = srv.request("GET", "/todos").json()
    today = TODAY.isoformat()
    expected = {
        "total": len(todos),
        "done": sum(t["done"] for t in todos),
        "open": sum(not t["done"] for t in todos),
        "overdue": sum(1 for t in todos if not t["done"] and t["due"] and t["due"] < today),
    }
    r = srv.request("GET", "/stats")
    assert r.status == 200 and r.json() == expected
    assert expected["overdue"] >= 1


def test_survives_restart(srv):
    before = srv.request("GET", "/todos").json()
    srv.stop()
    srv.start()
    assert srv.request("GET", "/todos").json() == before
    t = create(srv, title="After restart")
    assert t["id"] > max(x["id"] for x in before)
