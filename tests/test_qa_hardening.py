from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

from opportunity_radar.api.main import app
from opportunity_radar.db import Base, get_db
from opportunity_radar.http import fetch_url, validate_url_syntax_and_host
from opportunity_radar.ingestion.packs import (
    apply_source_pack,
    create_custom_source_pack,
    delete_custom_source_pack,
    list_source_packs,
)
from opportunity_radar.ingestion.sync import dedupe_existing_opportunities, run_sync
from opportunity_radar.models import Opportunity, Source
from opportunity_radar.normalization import RawOpportunity


@pytest.fixture()
def qa_env(tmp_path: Path):
    db_file = tmp_path / "qa_hardening.db"
    eng = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 15},
        future=True,
    )

    @event.listens_for(eng, "connect")
    def _pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        try:
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=15000")
            cur.execute("PRAGMA foreign_keys=ON")
        finally:
            cur.close()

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
        yield client, TestSession, eng, tmp_path
    finally:
        app.dependency_overrides.clear()
        eng.dispose()


def test_sqlite_pragmas_enabled(qa_env):
    _client, _Session, eng, _tmp = qa_env
    with eng.connect() as conn:
        assert conn.execute(text("PRAGMA journal_mode")).scalar().lower() == "wal"
        assert int(conn.execute(text("PRAGMA busy_timeout")).scalar()) >= 15000
        assert int(conn.execute(text("PRAGMA foreign_keys")).scalar()) == 1


def test_cors_blocks_evil_origin_allows_localhost(qa_env):
    client, *_ = qa_env
    evil = client.options(
        "/api/v1/settings/llm/test",
        headers={"Origin": "https://evil-attacker.example", "Access-Control-Request-Method": "POST"},
    )
    assert evil.headers.get("access-control-allow-origin") != "*"
    assert evil.headers.get("access-control-allow-origin") is None

    local = client.options(
        "/api/v1/settings/llm/test",
        headers={"Origin": "http://127.0.0.1:8010", "Access-Control-Request-Method": "POST"},
    )
    assert local.headers.get("access-control-allow-origin") == "http://127.0.0.1:8010"


def test_llm_key_never_leaks_across_hosts_or_providers(qa_env):
    client, *_ = qa_env
    client.put("/api/v1/settings/llm", json={"provider": "deepseek", "api_key": "sk-SECRET-DS-123456"})

    called = {"count": 0, "url": "", "headers": {}}

    class FakeHttp:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, **kw):
            called["count"] += 1
            called["url"] = url
            called["headers"] = kw.get("headers") or {}
            raise RuntimeError("intercepted")

    # 1. Arbitrary base_url MUST NOT receive saved DeepSeek key
    with patch("opportunity_radar.llm.httpx.Client", FakeHttp):
        r = client.post(
            "/api/v1/settings/llm/test",
            json={"base_url": "https://evil-attacker.example/v1", "model": "x"},
        )
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert called["count"] == 0

    # 2. Switching provider to OpenAI without new key MUST NOT leak DeepSeek key
    r_sw = client.put("/api/v1/settings/llm", json={"provider": "openai"})
    assert r_sw.status_code == 200
    assert r_sw.json()["has_api_key"] is False
    with patch("opportunity_radar.llm.httpx.Client", FakeHttp):
        r2 = client.post("/api/v1/settings/llm/test", json={})
    assert r2.json()["ok"] is False
    assert called["count"] == 0

    # 3. Switching back to DeepSeek restores its saved key cleanly
    r_back = client.put("/api/v1/settings/llm", json={"provider": "deepseek"})
    assert r_back.json()["has_api_key"] is True
    assert "••••3456" in r_back.json()["api_key_masked"]


def test_ssrf_and_xss_urls_blocked_across_all_endpoints(qa_env):
    client, *_ = qa_env
    bad_urls = [
        "http://127.0.0.1:8010/api/v1/settings",
        "http://[::1]:8010/",
        "http://169.254.169.254/latest/meta-data/",
        "http://2130706433/",
        "javascript:alert(1)",
        "file:///etc/passwd",
    ]
    for bad in bad_urls:
        with pytest.raises(ValueError):
            validate_url_syntax_and_host(bad)
        r1 = client.post("/api/v1/sources", json={"slug": "s1", "name": "S", "source_type": "rss", "url": bad})
        assert r1.status_code == 422
        r2 = client.post(
            "/api/v1/sources/batch",
            json={"items": [{"slug": "s2", "name": "S", "source_type": "rss", "url": bad}]},
        )
        assert r2.status_code == 422
        r3 = client.post("/api/v1/external-links", json={"name": "X", "url": bad})
        assert r3.status_code == 422


def test_fetch_url_blocks_oversized_response():
    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"A" * 2048, headers={"Content-Length": "2048"})

    transport = httpx.MockTransport(handler)
    with (
        httpx.Client(transport=transport) as mock_client,
        patch("opportunity_radar.http.validate_public_url", return_value="https://example.org/big"),
        pytest.raises(ValueError, match="安全上限"),
    ):
        fetch_url("https://example.org/big", max_bytes=512, client=mock_client, max_retries=1)


def test_invalid_date_and_ics_crlf_safe(qa_env):
    client, TestSession, *_ = qa_env
    with TestSession() as s:
        src = Source(slug="safe-src", name="Safe", source_type="rss", url="https://example.org/rss")
        s.add(src)
        s.flush()
        s.add(
            Opportunity(
                source_id=src.id,
                external_id="bad-1",
                url="https://example.org/1",
                canonical_url="https://example.org/1",
                apply_url="https://example.org/1",
                title="Invalid Feb 30",
                deadline="2026-02-30",
                user_status="saved",
                active=True,
            )
        )
        opp2 = Opportunity(
            source_id=src.id,
            external_id="crlf-1",
            url="https://example.org/2",
            canonical_url="https://example.org/2",
            apply_url="https://example.org/2\r\nBEGIN:VEVENT\r\nSUMMARY:INJECTED",
            title="Valid Date Program",
            deadline="2099-06-15",
            user_status="saved",
            active=True,
        )
        s.add(opp2)
        s.commit()
        oid2 = opp2.id

    for ep in ["/api/v1/briefing", "/api/v1/opportunities", "/api/v1/opportunities/advisor"]:
        assert client.get(ep).status_code == 200

    ics = client.get("/api/v1/calendar.ics?scope=all")
    assert ics.status_code == 200
    assert "SUMMARY:INJECTED" not in ics.text
    assert ics.headers.get("x-exported-events") == "1"

    single = client.get(f"/api/v1/calendar.ics?opportunity_id={oid2}")
    assert single.status_code == 200
    assert single.headers.get("x-exported-events") == "1"


def test_recipe_malformed_yaml_422_and_safe_import_export(qa_env):
    client, *_ = qa_env
    bad = client.post("/api/v1/recipe/import", json={"yaml_text": "foo: [unclosed\n  bar: : :"})
    assert bad.status_code == 422

    evil = client.post(
        "/api/v1/recipe/import",
        json={
            "yaml_text": (
                "sources:\n"
                "  - slug: 'bad slug/../../x'\n"
                "    name: Bad\n"
                "    source_type: rss\n"
                "    url: https://example.org/ok\n"
                "  - slug: ssrf-one\n"
                "    name: Loopback\n"
                "    source_type: rss\n"
                "    url: http://127.0.0.1:8000/secret\n"
                "  - slug: good-one\n"
                "    name: Good\n"
                "    source_type: rss\n"
                "    url: https://example.org/feed.xml\n"
            )
        },
    )
    assert evil.status_code == 200
    data = evil.json()
    assert data["sources_created"] == 1
    assert data["sources_skipped"] == 2

    client.put(
        "/api/v1/settings/profile",
        json={"target_funding": "full_only", "must_keywords": ["Python"], "background_brief": "Gap"},
    )
    client.put("/api/v1/settings/llm", json={"provider": "deepseek", "api_key": "sk-NEVER-EXPORT-9999"})
    exp = client.get("/api/v1/recipe/export").json()["yaml"]
    assert "full_only" in exp
    assert "Python" in exp
    assert "sk-NEVER-EXPORT" not in exp


def test_hidden_not_resurrected_and_live_region_and_dedupe_preserves_notes(qa_env):
    client, TestSession, *_ = qa_env
    with TestSession() as s:
        s1 = Source(slug="s-a", name="A", platform="PlatA", source_type="rss", url="https://a.example/rss")
        s.add(s1)
        s.flush()
        o_cn = Opportunity(
            source_id=s1.id,
            external_id="cn-1",
            url="https://example.cn/ospp",
            canonical_url="https://example.cn/ospp",
            apply_url="https://example.cn/ospp",
            title="2026 开源之夏 清华大学",
            institution="清华大学",
            location="中国 · 北京",
            active=True,
        )
        o_us1 = Opportunity(
            source_id=s1.id,
            external_id="us-1",
            url="https://mit.edu/phd-a",
            canonical_url="https://mit.edu/phd-a",
            apply_url="https://mit.edu/phd-a",
            title="PhD Fellowship in Astrophysics",
            institution="MIT",
            location="美国 · 波士顿",
            user_status="new",
            active=True,
        )
        o_us2 = Opportunity(
            source_id=s1.id,
            external_id="us-2",
            url="https://mit.edu/phd-b",
            canonical_url="https://mit.edu/phd-b",
            apply_url="https://mit.edu/phd-b",
            title="PhD Fellowship in Astrophysics",
            institution="MIT",
            location="美国 · 波士顿",
            user_status="preparing",
            user_note="已联系导师",
            active=True,
        )
        o_irrel = Opportunity(
            source_id=s1.id,
            external_id="irr-1",
            url="https://example.org/spam",
            canonical_url="https://example.org/spam",
            apply_url="https://example.org/spam",
            title="Unrelated Ad",
            fit_label="irrelevant",
            active=True,
        )
        s.add_all([o_cn, o_us1, o_us2, o_irrel])
        s.commit()

        # Dedupe same-source duplicate AND preserve user_status + user_note
        merged = dedupe_existing_opportunities(s)
        assert merged == 1
        kept = s.query(Opportunity).filter(Opportunity.institution == "MIT", Opportunity.active.is_(True)).one()
        assert kept.user_status == "preparing"
        assert kept.user_note == "已联系导师"

    # Live region switching works immediately & irrelevant is excluded
    client.put("/api/v1/settings/profile", json={"region_mode": "overseas_only"})
    ov = client.get("/api/v1/briefing").json()
    titles_ov = [x["title"] for x in ov["opportunities"]]
    assert "Unrelated Ad" not in titles_ov
    assert not any("清华" in t for t in titles_ov)
    assert any("Astrophysics" in t for t in titles_ov)

    client.put("/api/v1/settings/profile", json={"region_mode": "china_only"})
    cn = client.get("/api/v1/briefing").json()
    titles_cn = [x["title"] for x in cn["opportunities"]]
    assert any("清华" in t for t in titles_cn)
    assert not any("Astrophysics" in t for t in titles_cn)

    # Hidden item stays hidden on re-sync & does not inflate pending_enrichment
    client.put("/api/v1/settings/profile", json={"region_mode": "global"})
    cn_id = cn["opportunities"][0]["id"]
    client.patch(f"/api/v1/opportunities/{cn_id}/status", json={"user_status": "hidden"})

    class DummyCol:
        def collect(self, source, *, since):
            return [
                RawOpportunity(
                    external_id="cn-1",
                    url="https://example.cn/ospp",
                    title="2026 开源之夏 清华大学",
                    apply_url="https://example.cn/ospp",
                )
            ]

    with (
        patch("opportunity_radar.ingestion.sync.build_collector", return_value=DummyCol()),
        TestSession() as s,
    ):
        run_sync(s, source_slug="s-a")
        refreshed = s.get(Opportunity, cn_id)
        assert refreshed.active is False
        assert refreshed.user_status == "hidden"


def test_pack_chinese_auto_slug_reenable_and_delete_custom(qa_env):
    _client, TestSession, _eng, tmp_path = qa_env
    packs_dir = tmp_path / "packs"
    p1 = create_custom_source_pack(name="", title="生物信息全奖包一", packs_dir=packs_dir)
    p2 = create_custom_source_pack(name="", title="生物信息全奖包二", packs_dir=packs_dir)
    assert p1["name"] != p2["name"]

    # Re-enables PAUSED source on apply
    (packs_dir / "demo.yaml").write_text(
        "name: demo\ntitle: Demo\nsources:\n  - slug: p-src\n    name: P\n    source_type: rss\n    url: https://example.org/p.xml\n",
        encoding="utf-8",
    )
    with TestSession() as s:
        apply_source_pack(s, "demo", lifecycle_status="ACTIVE", packs_dir=packs_dir)
        after = s.query(Source).filter_by(slug="p-src").one()
        assert after.enabled is True
        assert after.lifecycle_status == "ACTIVE"

        packs = list_source_packs(packs_dir, session=s)
        demo_meta = next(p for p in packs if p["name"] == "demo")
        assert demo_meta["builtin"] is False

        del_res = delete_custom_source_pack(s, "demo", packs_dir=packs_dir)
        assert del_res["deleted_pack"] == "demo"
        assert not (packs_dir / "demo.yaml").exists()


def test_clip_url_only_failure_returns_422(qa_env):
    client, *_ = qa_env
    r = client.post("/api/v1/opportunities/clip", json={"url": "http://127.0.0.1:8010/x", "raw_text": ""})
    assert r.status_code == 422


def _seed_review(session):
    src = Source(slug="review", name="Review", source_type="rss", url="https://example.org/rss")
    session.add(src)
    session.flush()
    rows = []
    for i, (state, date, note) in enumerate([
        ("new", "2099-05-01", ""), ("new", "2099-05-01", "private"),
        ("saved", "2000-01-01", ""), ("preparing", "滚动", ""),
        ("applied", None, ""), ("hidden", None, ""),
    ]):
        url = f"https://example.org/{i}"
        rows.append(Opportunity(source_id=src.id, title=str(i), url=url, canonical_url=url, apply_url=url,
                                external_id=str(i), user_status=state, deadline=date, user_note=note))
    session.add_all(rows)
    session.commit()
    return rows


def test_calendar_never_expands_scope(qa_env):
    client, session, *_ = qa_env
    with session() as db:
        rows = _seed_review(db)
        for query, n in [("scope=tracked", 0), ("scope=all", 2),
                         (f"opportunity_id={rows[2].id}", 0)]:
            res = client.get("/api/v1/calendar.ics?" + query)
            assert res.headers["x-exported-events"] == str(n)
            assert res.text.count("BEGIN:VEVENT") == n
            assert "private" not in res.text
        rows[2].user_status = rows[3].user_status = "new"
        db.commit()
        assert client.get("/api/v1/calendar.ics").headers["x-exported-events"] == "0"


def test_reset_requires_backup_and_preserves_progress(qa_env, monkeypatch):
    from opportunity_radar import system_health

    client, session, engine, tmp = qa_env
    monkeypatch.setattr(system_health, "engine", engine)
    with session() as db:
        _seed_review(db)
    with patch.object(system_health, "create_db_backup", return_value={"ok": False}):
        for scope in ("reset_opportunities", "factory_reset", "clean_noise"):
            assert client.post("/api/v1/system/reset", json={"scope": scope}).status_code == 422
        assert client.delete("/api/v1/sources/review").status_code == 422
    with session() as db:
        assert db.query(Opportunity).count() == 6
    result = client.post("/api/v1/system/reset", json={"scope": "reset_opportunities"}).json()
    assert (tmp / "backups" / result["backup"]).is_file()
    with session() as db:
        assert {x.title for x in db.query(Opportunity)} == {"1", "2", "3", "4", "5"}
        assert db.query(Opportunity).filter_by(title="1").one().user_note == "private"
    system_health.restore_db_backup(result["backup"])
    with session() as db:
        assert db.query(Opportunity).count() == 6


def test_recipe_cannot_enable_private_context(qa_env):
    from opportunity_radar.settings import get_profile, model_profile, update_profile

    client, session, *_ = qa_env
    with session() as db:
        update_profile(db, {"preferences_note": "PRIVATE", "background_brief": "PRIVATE"})
        assert not model_profile(db)["background_brief"]
    assert "PRIVATE" not in client.get("/api/v1/recipe/export").json()["yaml"]
    data = {"yaml_text": "profile: {share_personal_context: true, background_brief: imported}"}
    assert client.post("/api/v1/recipe/import", json=data).status_code == 200
    with session() as db:
        assert not get_profile(db)["share_personal_context"]
        assert get_profile(db)["background_brief"] == "PRIVATE"


def test_sync_records_elapsed_time_and_total_failure(qa_env):
    from opportunity_radar.ingestion.sync import SourceSyncResult
    from opportunity_radar.models import SyncRun

    _, session, *_ = qa_env
    with session() as db:
        _seed_review(db)
        with patch("opportunity_radar.ingestion.sync._sync_source",
                   return_value=SourceSyncResult(slug="review", status="failed")):
            run_sync(db)
        row = db.query(SyncRun).one()
        assert row.started_at <= row.finished_at
        assert row.status == "failed"


def test_failed_delivery_is_not_success(qa_env):
    from opportunity_radar.notify import _read_notify, _write_notify
    from opportunity_radar.scheduler import run_autopilot_cycle

    _, session, *_ = qa_env
    with session() as db:
        _write_notify(db, {"autopilot_sync": False, "autopilot_enrich": False})
        result = {"mode": "rules", "id": "test", "push_result": {"ok": False, "message": "retry"}}
        with patch("opportunity_radar.scheduler.generate_daily_report", return_value=result):
            assert not run_autopilot_cycle(db, force_push=True)["ok"]
        cfg = _read_notify(db)
        assert cfg["last_attempt_date"]
        assert not cfg["last_autopilot_date"]


def test_demo_records_never_appear_in_calendar(qa_env):
    client, *_ = qa_env
    assert client.post("/api/v1/demo/seed").json()["inserted"] > 0
    assert client.get("/api/v1/calendar.ics?scope=all").headers["x-exported-events"] == "0"
