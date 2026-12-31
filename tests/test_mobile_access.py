from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from opportunity_radar.api.main import app
from opportunity_radar.db import Base, get_db
from opportunity_radar.demo import seed_demo_opportunities
from opportunity_radar.mobile_access import (
    _FAILED_ATTEMPTS,
    export_mobile_static_site,
    generate_qr_svg,
)
from opportunity_radar.models import Opportunity
from opportunity_radar.notify import update_notify_settings
from opportunity_radar.settings import update_llm_settings, update_profile


@pytest.fixture()
def mobile_env():
    _FAILED_ATTEMPTS.clear()
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with TestingSession() as db:
        seed_demo_opportunities(db)
        update_llm_settings(db, {"provider": "deepseek", "api_key": "sk-super-secret-deepseek-999"})
        update_notify_settings(
            db,
            {
                "channel": "email",
                "smtp_host": "smtp.qq.com",
                "smtp_user": "owner@qq.com",
                "smtp_password": "secret-qq-auth-code-888",
                "email_to": "owner@qq.com",
            },
        )
        update_profile(
            db,
            {
                "radar_name": "测试雷达",
                "background_brief": "GPA 3.9 绝密个人背景备注",
                "preferences_note": "绝密个人偏好笔记",
            },
        )
        first = db.query(Opportunity).first()
        assert first is not None
        first.user_note = "绝密私人导师套磁记录"
        first.user_status = "saved"
        opp_id = first.id
        db.commit()

    def _override_db():
        with TestingSession() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    try:
        with TestClient(app) as client:
            yield client, TestingSession, opp_id
    finally:
        app.dependency_overrides.pop(get_db, None)
        _FAILED_ATTEMPTS.clear()
        engine.dispose()


def test_local_console_keeps_full_zero_friction_access(mobile_env):
    client, _, opp_id = mobile_env
    sess = client.get("/api/v1/mobile/session").json()
    assert sess["is_remote"] is False
    assert sess["authenticated"] is True

    # Localhost sees private notes and settings without any PIN
    b = client.get("/api/v1/briefing").json()
    assert b["profile"]["background_brief"] == "GPA 3.9 绝密个人背景备注"
    assert any(it["user_note"] == "绝密私人导师套磁记录" for it in b["opportunities"])
    assert client.get("/api/v1/settings").status_code == 200
    assert client.patch(f"/api/v1/opportunities/{opp_id}/status", json={"user_status": "preparing"}).status_code == 200


def test_remote_readonly_sanitizes_private_data_and_blocks_writes(mobile_env):
    client, _, opp_id = mobile_env
    lan_headers = {"Host": "192.168.0.102:8010"}

    sess = client.get("/api/v1/mobile/session", headers=lan_headers).json()
    assert sess["is_remote"] is True
    assert sess["authenticated"] is False
    assert sess["remote_mode"] == "readonly"

    # Briefing succeeds in readonly mode, but strips all private notes and key presence
    r_brief = client.get("/api/v1/briefing", headers=lan_headers)
    assert r_brief.status_code == 200
    b = r_brief.json()
    assert b["profile"]["background_brief"] == ""
    assert b["profile"]["preferences_note"] == ""
    assert b["llm"]["has_api_key"] is False
    assert all(it["user_note"] == "" and it["opportunity"]["user_note"] == "" for it in b["opportunities"])

    assert b["advisor"] is None and b["voice"] is None and b["external_links"] == []
    for private_path in ("recipe/export", "sources", "memory", "calendar.ics", "reports", "sync-runs"):
        assert client.get(f"/api/v1/{private_path}", headers=lan_headers).status_code == 403

    # Assistant history is hidden for unauthenticated visitors
    assert client.get("/api/v1/assistant/history", headers=lan_headers).json() == {"messages": []}

    # Sensitive settings & network endpoints and mutations are 403 blocked
    assert client.get("/api/v1/settings", headers=lan_headers).status_code == 403
    assert client.get("/api/v1/mobile/network", headers=lan_headers).status_code == 403
    assert (
        client.patch(
            f"/api/v1/opportunities/{opp_id}/status",
            headers=lan_headers,
            json={"user_status": "applied"},
        ).status_code
        == 403
    )


def test_pin_required_ticket_pairing_and_bruteforce_limit(mobile_env, monkeypatch):
    monkeypatch.setattr("opportunity_radar.mobile_access._collect_local_ipv4s",
                        lambda: (["192.168.1.20"], []))
    client, _, opp_id = mobile_env
    tunnel_headers = {"Host": "my-pc.tailnet.ts.net", "X-Forwarded-For": "100.88.1.9"}

    # Local owner enables pin_required mode with PIN
    r_cfg = client.put("/api/v1/mobile/settings", json={"remote_mode": "pin_required", "pin": "246810"})
    assert r_cfg.status_code == 200
    assert r_cfg.json()["settings"]["has_pin"] is True

    # Locked remote client can load HTML shell & mobile session, but data endpoints return 401
    assert client.get("/", headers=tunnel_headers).status_code == 200
    assert client.get("/api/v1/mobile/session", headers=tunnel_headers).status_code == 200
    assert client.get("/api/v1/briefing", headers=tunnel_headers).status_code == 401
    assert client.get("/api/v1/mobile/snapshot.json", headers=tunnel_headers).status_code == 401

    # Brute-force protection kicks in after 6 bad PIN attempts from an IP
    attacker_headers = {"Host": "my-pc.tailnet.ts.net", "X-Forwarded-For": "203.0.113.77"}
    for _ in range(6):
        assert client.post("/api/v1/mobile/unlock", headers=attacker_headers, json={"pin": "000000"}).status_code == 401
    assert client.post("/api/v1/mobile/unlock", headers=attacker_headers, json={"pin": "246810"}).status_code == 429

    # Valid QR pairing ticket issued on desktop unlocks the phone immediately
    net_pair = client.get("/api/v1/mobile/network?pair=true").json()
    assert net_pair["paired_ticket_active"] is True
    scan_url = net_pair["option_a_lan"]["scan_url"]
    ticket = scan_url.split("pair=", 1)[1]

    r_unlock = client.post("/api/v1/mobile/unlock", headers=tunnel_headers, json={"ticket": ticket})
    assert r_unlock.status_code == 200
    assert r_unlock.json()["authenticated"] is True

    # Unlocked phone can now read briefing & update opportunity tracking status,
    # while destructive admin routes remain 403 when allow_remote_admin is False!
    assert client.get("/api/v1/briefing", headers=tunnel_headers).status_code == 200
    assert (
        client.patch(
            f"/api/v1/opportunities/{opp_id}/status",
            headers=tunnel_headers,
            json={"user_status": "applied"},
        ).status_code
        == 200
    )
    assert client.get("/api/v1/settings", headers=tunnel_headers).status_code == 403
    assert client.post("/api/v1/system/reset", headers=tunnel_headers, json={"scope": "opportunities"}).status_code == 403


def test_option_c_snapshot_and_standalone_reader_leak_zero_secrets(mobile_env, tmp_path: Path):
    client, TestingSession, _ = mobile_env

    snap_res = client.get("/api/v1/mobile/snapshot.json")
    assert snap_res.status_code == 200
    raw_json_text = snap_res.text

    reader_res = client.get("/api/v1/mobile/reader.html?download=1")
    assert reader_res.status_code == 200
    assert "attachment" in reader_res.headers.get("content-disposition", "")
    raw_html_text = reader_res.text

    for secret in (
        "sk-super-secret-deepseek-999",
        "secret-qq-auth-code-888",
        "绝密个人背景备注",
        "绝密个人偏好笔记",
        "绝密私人导师套磁记录",
        "owner@qq.com",
    ):
        assert secret not in raw_json_text
        assert secret not in raw_html_text

    with TestingSession() as db:
        exported = export_mobile_static_site(db, out_dir=tmp_path / "mobile-site")
    assert Path(exported["index_html"]).is_file()
    assert Path(exported["snapshot_json"]).is_file()
    assert exported["count"] == 6

    # Verify QR SVG and built PWA manifest/icons
    qr = generate_qr_svg("https://radar.example.ts.net/?view=simple")
    assert qr.startswith("<svg") and "</svg>" in qr
    assert client.get("/manifest.webmanifest").status_code == 200
    assert client.get("/apple-touch-icon.png").status_code == 200
    assert client.get("/icon-192.png").status_code == 200


def test_applications_keep_paused_items_private(mobile_env):
    client, factory, opp_id = mobile_env
    with factory() as db:
        item = db.get(Opportunity, opp_id)
        item.source.enabled = False
        db.commit()
    endpoint = "/api/v1/applications"
    assert client.get(endpoint, headers={"Host": "192.168.0.102:8010"}).status_code == 403
    assert opp_id not in {a["id"] for a in client.get("/api/v1/briefing").json()["opportunities"]}
    row = next(a for a in client.get(endpoint).json()["items"] if a["id"] == opp_id)
    assert row["paused"] and row["user_status"] == "saved"
    assert row["user_note"]
    client.patch(f"/api/v1/opportunities/{opp_id}/status", json={"user_status": "new"})
    assert opp_id not in {a["id"] for a in client.get(endpoint).json()["items"]}


def test_remote_guests_cannot_read_or_replace_bundle_workspace(mobile_env):
    client, _, _ = mobile_env
    headers = {"Host": "192.168.0.102:8010"}
    prefix = "/api/v1/starter-bundles"
    assert client.get(prefix + "/matrix", headers=headers).status_code == 403
    for path in ("/regions", "/apply-selection", "/customizations/reset"):
        assert client.post(prefix + path, headers=headers, json={}).status_code == 403
