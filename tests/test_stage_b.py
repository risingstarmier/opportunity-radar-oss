from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from opportunity_radar.api.main import app
from opportunity_radar.collectors.ats import AshbyCollector, GreenhouseCollector, LeverCollector
from opportunity_radar.collectors.pi_watch import (
    PIWatchCollector,
    compute_added_lines,
    extract_pi_page_signals,
)
from opportunity_radar.db import Base, get_db
from opportunity_radar.heat import compute_opportunity_heat
from opportunity_radar.ingestion.probe import probe_source_url
from opportunity_radar.models import Opportunity, Source


@pytest.fixture()
def stage_b_env(tmp_path: Path):
    db_file = tmp_path / "stage_b.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False}, future=True)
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


def test_greenhouse_lever_ashby_collectors_and_probe():
    gh_payload = {
        "jobs": [
            {
                "id": 101,
                "title": "Research Intern, Alignment",
                "absolute_url": "https://boards.greenhouse.io/anthropic/jobs/101",
                "location": {"name": "San Francisco, CA"},
                "departments": [{"name": "Research"}],
                "content": "<p>Funded summer research internship for ML students.</p>",
            },
            {
                "id": 102,
                "title": "Enterprise Sales Director",
                "absolute_url": "https://boards.greenhouse.io/anthropic/jobs/102",
                "location": {"name": "New York, NY"},
                "departments": [{"name": "Sales"}],
                "content": "<p>Quota carrying enterprise sales.</p>",
            },
        ]
    }
    gh_resp = httpx.Response(200, text=json.dumps(gh_payload), request=httpx.Request("GET", "https://boards-api.greenhouse.io/v1/boards/anthropic/jobs"))
    src_gh = Source(
        slug="ats-anth",
        name="Anthropic",
        platform="Anthropic",
        source_type="greenhouse",
        url="https://boards.greenhouse.io/anthropic",
        topic_tags=["ai"],
        config={"include_keywords": ["intern", "research"]},
    )
    with patch("opportunity_radar.collectors.ats.fetch_url", return_value=gh_resp):
        items = GreenhouseCollector().collect(src_gh, since=datetime.now(UTC))
    assert len(items) == 1
    assert items[0].category == "summer_intern"
    assert "Alignment" in items[0].title

    ashby_payload = {
        "jobs": [
            {
                "id": "a1",
                "title": "ML Research Scientist",
                "jobUrl": "https://jobs.ashbyhq.com/openai/a1",
                "location": "Remote",
                "department": "Research",
                "descriptionPlain": "Build frontier agents.",
            }
        ]
    }
    ashby_resp = httpx.Response(200, text=json.dumps(ashby_payload), request=httpx.Request("GET", "https://api.ashbyhq.com/posting-api/job-board/openai"))
    src_ash = Source(
        slug="ats-oai",
        name="OpenAI",
        platform="OpenAI",
        source_type="ashby",
        url="https://jobs.ashbyhq.com/openai",
        topic_tags=["ai"],
        config={},
    )
    with patch("opportunity_radar.collectors.ats.fetch_url", return_value=ashby_resp):
        aitems = AshbyCollector().collect(src_ash, since=datetime.now(UTC))
    assert len(aitems) == 1
    assert aitems[0].institution == "OpenAI"

    lever_payload = [
        {
            "id": "l1",
            "text": "Summer AI Intern",
            "hostedUrl": "https://jobs.lever.co/demo/l1",
            "categories": {"location": "London", "team": "AI"},
            "descriptionPlain": "Paid internship.",
        }
    ]
    lever_resp = httpx.Response(200, text=json.dumps(lever_payload), request=httpx.Request("GET", "https://api.lever.co/v0/postings/demo"))
    src_lv = Source(
        slug="ats-lv",
        name="Demo",
        platform="Demo",
        source_type="lever",
        url="https://jobs.lever.co/demo",
        topic_tags=["ai"],
        config={},
    )
    with patch("opportunity_radar.collectors.ats.fetch_url", return_value=lever_resp):
        litems = LeverCollector().collect(src_lv, since=datetime.now(UTC))
    assert len(litems) == 1
    assert litems[0].category == "summer_intern"

    with patch("opportunity_radar.ingestion.probe._fetch", return_value=gh_resp):
        pr = probe_source_url("https://boards.greenhouse.io/anthropic")
    assert pr.ok is True
    assert pr.source_type == "greenhouse"
    assert pr.route_tier == "L1_protocol"


def test_pi_watch_semantic_diff_and_escalation():
    html_v1 = "<html><title>Prof. Ada Lab</title><body><main><h1>Ada Lab</h1><p>Currently full and not accepting new students for 2026.</p></main></body></html>"
    html_v2 = "<html><title>Prof. Ada Lab</title><body><main><h1>Ada Lab</h1><p>We are recruiting 2 fully funded PhD students for Fall 2027 in Cosmology! Deadline 2027-01-15.</p></main></body></html>"

    sig1 = extract_pi_page_signals(html_v1, "https://ada.edu/openings")
    assert sig1["recruit_state"] == "closed"

    sig2 = extract_pi_page_signals(html_v2, "https://ada.edu/openings")
    assert sig2["recruit_state"] == "open"
    added = compute_added_lines(sig1["text"], sig2["text"])
    assert any("recruiting" in ln.lower() for ln in added)

    src = Source(
        slug="pi-ada",
        name="Prof. Ada Lab",
        platform="Ada Lab",
        source_type="pi_watch",
        url="https://ada.edu/openings",
        topic_tags=["astronomy"],
        config={"last_page_hash": sig1["page_hash"], "last_snapshot_text": sig1["text"]},
    )
    resp2 = httpx.Response(200, text=html_v2, request=httpx.Request("GET", "https://ada.edu/openings"))
    with patch("opportunity_radar.collectors.pi_watch.fetch_url", return_value=resp2):
        items = PIWatchCollector().collect(src, since=datetime.now(UTC))
    assert len(items) == 1
    assert "page_updated" in items[0].tags
    assert "pi_openings" in items[0].tags
    assert "大PI主页新放出招人变动" in items[0].summary
    assert items[0].deadline == "2027-01-15"


def test_heat_escalation_tiers_and_recompute_api(stage_b_env):
    client, TestSession = stage_b_env
    soon_dl = (datetime.now(UTC) + timedelta(days=10)).date().isoformat()
    with TestSession() as s:
        src = Source(slug="h-src", name="H", platform="INSPIRE", source_type="rss", url="https://example.org/h")
        s.add(src)
        s.flush()
        o_hot = Opportunity(
            source_id=src.id,
            external_id="hot-1",
            url="https://example.org/hot",
            canonical_url="https://example.org/hot",
            apply_url="https://example.org/hot",
            title="Hot PI Fellowship",
            funding="全额资助",
            funding_tier="full",
            deadline=soon_dl,
            also_platforms=["AJO", "ESO"],
            tags=["page_updated", "pi_openings"],
            user_status="saved",
            fit_label="high",
            fit_score=9.2,
            active=True,
        )
        o_cold = Opportunity(
            source_id=src.id,
            external_id="cold-1",
            url="https://example.org/cold",
            canonical_url="https://example.org/cold",
            apply_url="https://example.org/cold",
            title="Regular Seminar Notice",
            fit_label="low",
            fit_score=5.0,
            active=True,
        )
        s.add_all([o_hot, o_cold])
        s.commit()

        hs, ht, sc, hr = compute_opportunity_heat(o_hot, match_score=92)
        assert ht == "L3_hot"
        assert hs >= 85
        assert sc == 3
        assert "3 个平台发布" in hr

    res = client.post("/api/v1/opportunities/heat/recompute", json={"auto_deep_crawl_hot": False})
    assert res.status_code == 200
    body = res.json()
    assert body["hot_count"] == 1
    assert body["cold_count"] == 1

    br = client.get("/api/v1/briefing").json()
    assert br["heat_summary"]["hot"] == 1
    assert br["opportunities"][0]["heat_tier"] == "L3_hot"

    # New built-in ATS pack is listed
    packs = client.get("/api/v1/source-packs").json()
    assert any(p["name"] == "top-ai-companies-ats" and p["builtin"] is True for p in packs)

    # RSSHub base URL persists cleanly
    rp = client.put("/api/v1/settings/profile", json={"rsshub_base_url": "https://rsshub.app/"})
    assert rp.status_code == 200
    assert rp.json()["rsshub_base_url"] == "https://rsshub.app"
