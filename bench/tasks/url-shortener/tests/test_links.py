import re
import shutil
import time
from datetime import datetime, timedelta, timezone

import pytest

from harness import Server

TS = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z"


@pytest.fixture(scope="module")
def srv():
    shutil.rmtree("/app/data", ignore_errors=True)
    s = Server().start()
    yield s
    s.stop()


def shorten(srv, **body):
    r = srv.request("POST", "/api/links", body)
    assert r.status == 201, r.body
    return r.json()


def test_shorten_generated_code(srv):
    l = shorten(srv, url="https://example.com/a/very/long/path?x=1")
    assert re.fullmatch(r"[A-Za-z0-9]{6}", l["code"])
    assert l["url"] == "https://example.com/a/very/long/path?x=1"
    assert l["short_url"] == f"http://localhost:8000/{l['code']}"
    assert l["clicks"] == 0 and l["last_clicked_at"] is None and l["expires_at"] is None
    assert re.fullmatch(TS, l["created_at"])


def test_same_url_twice_gives_new_code(srv):
    a = shorten(srv, url="https://example.com/same")
    b = shorten(srv, url="https://example.com/same")
    assert a["code"] != b["code"]


def test_redirect_counts_click(srv):
    l = shorten(srv, url="https://example.org/landing")
    r = srv.request("GET", f"/{l['code']}")
    assert r.status == 302
    assert r.headers["location"] == "https://example.org/landing"
    srv.request("GET", f"/{l['code']}")
    info = srv.request("GET", f"/api/links/{l['code']}").json()
    assert info["clicks"] == 2
    assert re.fullmatch(TS, info["last_clicked_at"])


def test_unknown_code(srv):
    assert srv.request("GET", "/zzzzzz").status == 404
    assert srv.request("GET", "/api/links/zzzzzz").status == 404
    assert srv.request("DELETE", "/api/links/zzzzzz").status == 404


def test_alias(srv):
    l = shorten(srv, url="http://example.com/sale", alias="Summer_Sale-26")
    assert l["code"] == "Summer_Sale-26"
    assert srv.request("GET", "/Summer_Sale-26").status == 302
    assert srv.request("GET", "/summer_sale-26").status == 404  # case-sensitive


def test_alias_taken(srv):
    shorten(srv, url="http://example.com/1", alias="taken1")
    r = srv.request("POST", "/api/links", {"url": "http://example.com/2", "alias": "taken1"})
    assert r.status == 409 and "error" in r.json()


@pytest.mark.parametrize("body", [
    {}, {"url": "example.com"}, {"url": "ftp://example.com/x"}, {"url": "https://"}, {"url": 42},
    {"url": "https://example.com", "alias": "ab"}, {"url": "https://example.com", "alias": "x" * 33},
    {"url": "https://example.com", "alias": "has space"}, {"url": "https://example.com", "alias": "API"},
    {"url": "https://example.com", "expires_at": "next week"}, [],
])
def test_validation(srv, body):
    r = srv.request("POST", "/api/links", body)
    assert r.status == 400
    assert "error" in r.json()


def test_invalid_json(srv):
    assert srv.request("POST", "/api/links", raw=b"{oops").status == 400


def test_expired_link(srv):
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    l = shorten(srv, url="https://example.com/old", expires_at=past)
    assert srv.request("GET", f"/{l['code']}").status == 410
    assert srv.request("GET", f"/api/links/{l['code']}").json()["clicks"] == 0


def test_future_expiry_with_offset(srv):
    future = (datetime.now(timezone.utc) + timedelta(hours=2)).astimezone(timezone(timedelta(hours=2)))
    l = shorten(srv, url="https://example.com/soon", expires_at=future.isoformat(timespec="seconds"))
    assert srv.request("GET", f"/{l['code']}").status == 302
    got = datetime.fromisoformat(l["expires_at"].replace("Z", "+00:00"))
    assert abs((got - future).total_seconds()) < 2
    # an offset that puts the time in the past
    past_local = (datetime.now(timezone.utc) - timedelta(minutes=30)).astimezone(timezone(timedelta(hours=-5)))
    l2 = shorten(srv, url="https://example.com/gone", expires_at=past_local.isoformat(timespec="seconds"))
    assert srv.request("GET", f"/{l2['code']}").status == 410


def test_list_newest_first(srv):
    a = shorten(srv, url="https://example.com/first")
    time.sleep(1.1)
    b = shorten(srv, url="https://example.com/second")
    r = srv.request("GET", "/api/links")
    assert r.status == 200
    codes = [l["code"] for l in r.json()]
    assert codes.index(b["code"]) < codes.index(a["code"])
    assert codes[0] == b["code"]


def test_delete_frees_alias(srv):
    shorten(srv, url="https://example.com/x", alias="reuse-me")
    assert srv.request("DELETE", "/api/links/reuse-me").status == 204
    assert srv.request("GET", "/reuse-me").status == 404
    l = shorten(srv, url="https://example.com/y", alias="reuse-me")
    assert srv.request("GET", "/reuse-me").headers["location"] == "https://example.com/y"


def test_survives_restart(srv):
    l = shorten(srv, url="https://example.com/persist", alias="persist")
    srv.request("GET", "/persist")
    srv.stop()
    srv.start()
    info = srv.request("GET", "/api/links/persist")
    assert info.status == 200 and info.json()["clicks"] == 1
    assert srv.request("GET", "/persist").status == 302
