import os
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request
from starlette.responses import JSONResponse

from opportunity_radar import docker_console as console
from opportunity_radar.api import main
from opportunity_radar.mobile_access import is_local_console_request


@pytest.fixture()
def browser(tmp_path, monkeypatch):
    monkeypatch.setattr(console, "TOKEN", tmp_path / "console.code")

    async def test_app(scope, receive, send):
        result = is_local_console_request(Request(scope, receive))
        await JSONResponse({"admin": result})(scope, receive, send)

    return TestClient(
        console.Console(test_app),
        base_url="http://localhost:8010",
        client=("172.20.0.1", 51782),
        follow_redirects=False,
    )


def test_bridge_requires_code(browser):
    assert browser.get("/api/v1/health").status_code == 200
    assert browser.get("/api/v1/settings").status_code == 401
    assert "docker compose exec" in browser.get("/").text
    first = console.issue_code()
    code = console.issue_code()
    assert browser.post("/console", data={"code": first}).status_code == 401
    response = browser.post("/console", data={"code": code})
    assert response.status_code == 303 and "HttpOnly" in response.headers["set-cookie"]
    assert browser.post("/console", data={"code": code}).status_code == 401
    assert browser.get("/api/v1/settings").json()["admin"]
    assert not browser.get("/api/v1/settings", headers={"X-Forwarded-For": "10.0.0.1"}).json()[
        "admin"
    ]
    assert not browser.get("/api/v1/settings", headers={"host": "phone.lan"}).json()["admin"]
    assert (
        browser.post("/api/v1/demo/seed", headers={"Origin": "http://localhost:8011"}).status_code
        == 403
    )
    browser.post("/api/v1/mobile/logout")
    assert browser.get("/api/v1/settings").status_code == 401


def test_expired_code_and_session(browser, monkeypatch):
    code = console.issue_code()
    os.utime(console.TOKEN, (time.time() - 301,) * 2)
    assert browser.post("/console", data={"code": code}).status_code == 401
    monkeypatch.setattr(console, "TTL", 0)
    assert browser.post("/console", data={"code": console.issue_code()}).status_code == 303
    assert browser.get("/api/v1/settings").status_code == 401


@pytest.mark.parametrize("status", [401, 429, 503, None])
def test_model_outage_is_actionable(monkeypatch, status):
    def offline(*args, **kwargs):
        if status is None:
            raise httpx.ConnectError("private diagnostic")
        raise httpx.HTTPStatusError(
            "private diagnostic",
            request=httpx.Request("POST", "https://example.org"),
            response=httpx.Response(status),
        )

    monkeypatch.setattr(main, "discover_sources", offline)
    client = TestClient(main.app)
    response = client.post("/api/v1/sources/discover", json={"goal": "research"})
    assert response.status_code == (502 if status else 503)
    assert "private diagnostic" not in response.text
    assert "模型" in response.json()["detail"]
