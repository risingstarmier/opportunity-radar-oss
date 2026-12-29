from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from opportunity_radar.api.main import app
from opportunity_radar.config import PROJECT_ROOT
from opportunity_radar.db import Base, get_db
from opportunity_radar.mcp_server import handle_mcp_request
from opportunity_radar.notify import _markdown_to_apple_email_html


@pytest.fixture()
def eco_env(tmp_path: Path):
    db_file = tmp_path / "eco.db"
    eng = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=eng)
    TestSession = sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)

    def _override_db():
        s = TestSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app, raise_server_exceptions=False)
    try:
        yield client, TestSession
    finally:
        app.dependency_overrides.clear()
        eng.dispose()


def test_universal_10_channels_autopilot_and_email_html(eco_env):
    client, _ = eco_env
    client.post("/api/v1/demo/seed")

    # 1. Email SMTP settings + autopilot persistence + zero leak in recipe export
    r_em = client.put(
        "/api/v1/settings/notify",
        json={
            "channel": "email",
            "smtp_host": "smtp.gmail.com",
            "smtp_port": 465,
            "smtp_user": "alice@example.com",
            "smtp_password": "app-secret-password-9999",
            "email_to": "alice@example.com",
            "autopilot_enabled": True,
            "autopilot_time": "08:30",
        },
    )
    assert r_em.status_code == 200
    body = r_em.json()
    assert body["configured"] is True
    assert body["autopilot_enabled"] is True
    assert body["autopilot_time"] == "08:30"
    assert "app-secret" not in body["smtp_password_masked"]
    assert len(body["channels"]) >= 10

    rec_yaml = client.get("/api/v1/recipe/export").json()["yaml"]
    assert "app-secret-password-9999" not in rec_yaml

    html = _markdown_to_apple_email_html("今日情报", "## 精选\n- **OIST** — [官网](https://oist.jp)")
    assert "OPPORTUNITY RADAR" in html and "<strong>OIST</strong>" in html and "https://oist.jp" in html

    # 2. Discord / Slack / ntfy / Bark / WeCom dispatch formatting
    captured: list[dict] = []

    class FakeHttp:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, json=None, content=None, headers=None, **kw):
            captured.append({"url": url, "json": json, "content": content, "headers": headers})
            return httpx.Response(200, text="ok", request=httpx.Request("POST", url))

    with (
        patch("opportunity_radar.notify.validate_public_url", return_value=None),
        patch("opportunity_radar.notify.httpx.Client", FakeHttp),
    ):
        for ch, url in [
            ("ntfy", "https://ntfy.sh/test-radar-topic-123"),
            ("bark", "https://api.day.app/fakekey123456"),
            ("discord", "https://discord.com/api/webhooks/123/abc"),
            ("slack", "https://hooks.slack.com/services/T/B/X"),
            ("wecom", "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=abc"),
        ]:
            rt = client.post("/api/v1/notify/test", json={"channel": ch, "webhook_url": url})
            assert rt.status_code == 200, f"Channel {ch} failed: {rt.text}"
            assert rt.json()["ok"] is True

    assert len(captured) == 5
    assert captured[0]["headers"]["Markdown"] == "yes"  # ntfy
    assert captured[1]["json"]["group"] == "OpportunityRadar"  # bark
    assert "embeds" in captured[2]["json"]  # discord
    assert "blocks" in captured[3]["json"]  # slack
    assert captured[4]["json"]["msg_type"] == "markdown"  # wecom


def test_daily_report_outbound_rss_and_integrations_api(eco_env):
    client, _ = eco_env
    client.put(
        "/api/v1/settings/profile",
        json={"radar_name": "全球天文雷达", "focus_topic": "海外天体物理全奖博士", "region_mode": "global"},
    )
    client.post("/api/v1/demo/seed")

    # Generate daily report (heuristic mode when no API key)
    rep = client.post("/api/v1/reports/daily/generate", json={"use_llm": False, "push": False}).json()
    assert rep["id"].startswith("daily-")
    assert rep["stats"]["total"] == 6
    assert len(rep["top_picks"]) == 5
    assert rep["source_audit"]["total_active"] >= 1
    assert len(rep["recommended_sources"]) >= 2

    hist = client.get("/api/v1/reports/daily").json()
    assert hist["latest"]["id"] == rep["id"]

    # Outbound RSS 2.0 feeds (opportunities & daily reports)
    r_feed = client.get("/feed.xml?limit=10")
    assert r_feed.status_code == 200
    assert "application/rss+xml" in r_feed.headers["content-type"]
    root = ET.fromstring(r_feed.text)
    items = root.findall("./channel/item")
    assert len(items) == 6

    r_rep_rss = client.get("/reports/daily.xml")
    assert r_rep_rss.status_code == 200
    r_root = ET.fromstring(r_rep_rss.text)
    assert len(r_root.findall("./channel/item")) == 1

    # Integrations discovery endpoint + Agent Skill & INSTALL_FOR_AI.md exist
    info = client.get("/api/v1/integrations/info").json()
    assert info["rss"]["opportunities_url"].endswith("/feed.xml")
    assert "opportunity-radar" in info["mcp"]["config_json"]["mcpServers"]
    assert len(info["mcp"]["tools"]) == 9
    assert (PROJECT_ROOT / "skills" / "opportunity-radar" / "SKILL.md").exists()
    assert (PROJECT_ROOT / "INSTALL_FOR_AI.md").exists()


def test_native_mcp_jsonrpc_server(eco_env):
    client, TestSession = eco_env
    client.post("/api/v1/demo/seed")

    with TestSession() as db:
        init_r = handle_mcp_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, db)
        assert init_r is not None
        assert init_r["result"]["serverInfo"]["name"] == "opportunity-radar"

        tools_r = handle_mcp_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, db)
        tool_names = [t["name"] for t in tools_r["result"]["tools"]]
        assert "search_opportunities" in tool_names
        assert "get_daily_report" in tool_names
        assert "get_system_health" in tool_names
        assert len(tool_names) == 9

        search_r = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "search_opportunities", "arguments": {"query": "OIST", "limit": 5}},
            },
            db,
        )
        assert search_r["result"]["isError"] is False
        payload = json.loads(search_r["result"]["content"][0]["text"])
        assert payload["total_matched"] >= 1
        oid = payload["items"][0]["id"]

        detail_r = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "get_opportunity_detail", "arguments": {"id": oid}},
            },
            db,
        )
        assert detail_r["result"]["isError"] is False
        assert "OIST" in detail_r["result"]["content"][0]["text"]

        res_list = handle_mcp_request({"jsonrpc": "2.0", "id": 5, "method": "resources/list"}, db)
        assert len(res_list["result"]["resources"]) == 2

        res_read = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "resources/read",
                "params": {"uri": "radar://reports/daily/latest"},
            },
            db,
        )
        assert "机会雷达" in res_read["result"]["contents"][0]["text"]
