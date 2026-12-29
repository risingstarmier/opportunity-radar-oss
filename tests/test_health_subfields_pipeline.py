from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from opportunity_radar.api.main import app
from opportunity_radar.collectors.web_generic import is_junk_opportunity_entry
from opportunity_radar.db import Base, get_db
from opportunity_radar.ingestion.sync import _passes_pipeline_gate
from opportunity_radar.models import Opportunity, Source
from opportunity_radar.normalization import RawOpportunity
from opportunity_radar.subfields import classify_subfield


@pytest.fixture()
def health_env(tmp_path: Path):
    db_file = tmp_path / "health_test.db"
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


def test_arxiv_subfield_classification():
    assert classify_subfield(title="PhD in Dark Matter Cosmology and CMB")[0] == "astro-ph.CO"
    assert classify_subfield(title="Galaxy Evolution, AGN Feedback and Interstellar Medium (ISM)")[0] == "astro-ph.GA"
    assert classify_subfield(title="Multi-Messenger Gravitational Wave and Black Hole Astrophysics")[0] == "astro-ph.HE"
    assert classify_subfield(title="Stellar Evolution, White Dwarfs and Solar Physics PhD")[0] == "astro-ph.SR"
    assert classify_subfield(title="Exoplanet Atmospheres and Protoplanetary Disks Fellowship")[0] == "astro-ph.EP"
    assert classify_subfield(title="SKA Radio Interferometry Instrumentation & AstroAI Pipeline")[0] == "astro-ph.IM"
    assert classify_subfield(title="Anthropic LLM Alignment and Agent Research Intern")[0] == "cs.AI"
    assert classify_subfield(title="Department of Astronomy Graduate Program", prefer_domain="astronomy")[0] == "astro-ph.GEN"


def test_pipeline_gate_blocks_junk_and_offtopic_majors():
    assert is_junk_opportunity_entry("Stromlo Bus Service", "https://rsaa.anu.edu.au/study/stromlo-bus-service") is True
    assert is_junk_opportunity_entry("Student Profiles", "https://rsaa.anu.edu.au/study/student-profiles") is True
    assert is_junk_opportunity_entry("ESO Employment Conditions", "http://www.eso.org/public/jobs/conditions/") is True
    assert is_junk_opportunity_entry("PhD in Cosmology", "https://rsaa.anu.edu.au/study/phd") is False

    astro_src = Source(
        slug="nyuad-grad",
        name="NYUAD",
        source_type="web_list",
        url="https://nyuad.nyu.edu/en/academics/graduate.html",
        topic_tags=["astronomy", "phd"],
        pack_name="astronomy-apac-mena-south",
        config={},
    )
    astro_profile = {"focus_topic": "海外天体物理全奖博士"}

    mech = RawOpportunity(
        external_id="m1",
        url="https://nyuad.nyu.edu/mech",
        title="PhD in Mechanical Engineering",
        summary="Graduate degree in Mechanical Engineering",
    )
    travel = RawOpportunity(
        external_id="t1",
        url="https://recruitment.eso.org/jobs/1",
        title="Travel Assistant (Santiago)",
        summary="Administrative travel bookings for ESO staff",
    )
    astro = RawOpportunity(
        external_id="a1",
        url="https://nyuad.nyu.edu/astro",
        title="Global PhD Fellowship in Astrophysics & Space Science",
        summary="Fully funded PhD in astrophysics and cosmology",
    )
    assert _passes_pipeline_gate(mech, astro_src, astro_profile) is False
    assert _passes_pipeline_gate(travel, astro_src, astro_profile) is False
    assert _passes_pipeline_gate(astro, astro_src, astro_profile) is True


def test_system_health_self_heal_source_repair_and_safe_reset(health_env):
    client, TestSession = health_env

    # Configure profile (astronomy) + save an API key to verify safe reset preserves secrets
    client.put(
        "/api/v1/settings/profile",
        json={"radar_name": "海外天文雷达", "focus_topic": "海外天文与天体物理全奖硕博", "region_mode": "overseas_only"},
    )
    client.put("/api/v1/settings/llm", json={"provider": "deepseek", "api_key": "sk-KEEP-SAFE-4321"})

    with TestSession() as s:
        s_cfa = Source(slug="cfa-astro-programs", name="CfA", platform="CfA", source_type="astro_web", url="https://www.cfa.harvard.edu/", pack_name="astronomy-opportunities", topic_tags=["astronomy"])
        s_err = Source(slug="broken-src", name="Broken Site", platform="Broken", source_type="page_watch", url="https://broken.example.org/jobs", last_error="HTTP 403 Forbidden", topic_tags=["astronomy"])
        s_cs = Source(slug="pi-mit-csail-jobs", name="MIT CSAIL", platform="MIT", source_type="web_list", url="https://www.csail.mit.edu/about/jobs", pack_name="ai-astro-pi-labs-watch", topic_tags=["ai"])
        s.add_all([s_cfa, s_err, s_cs])
        s.flush()

        # 1. Poisoned region-hidden US astro opportunity (old bug!)
        o_poisoned = Opportunity(
            source_id=s_cfa.id,
            external_id="cfa-1",
            url="https://www.cfa.harvard.edu/spark",
            canonical_url="https://www.cfa.harvard.edu/spark",
            apply_url="https://www.cfa.harvard.edu/spark",
            title="SPARK Astrophysics Post-Baccalaureate Research Program",
            location="美国 · 剑桥",
            active=True,
            fit_label="irrelevant",
            fit_reason="不符合当前地域策略，已自动隐藏",
        )
        # 2. Nav junk item (bus schedule!)
        o_junk = Opportunity(
            source_id=s_cfa.id,
            external_id="bus-1",
            url="https://rsaa.anu.edu.au/study/stromlo-bus-service",
            canonical_url="https://rsaa.anu.edu.au/study/stromlo-bus-service",
            apply_url="https://rsaa.anu.edu.au/study/stromlo-bus-service",
            title="Stromlo Bus Service",
            active=True,
        )
        # 3. Valid galaxy/ISM PhD missing subfield
        o_gal = Opportunity(
            source_id=s_cfa.id,
            external_id="gal-1",
            url="https://www.cfa.harvard.edu/gal",
            canonical_url="https://www.cfa.harvard.edu/gal",
            apply_url="https://www.cfa.harvard.edu/gal",
            title="PhD in Galaxy Formation and Interstellar Medium (ISM)",
            location="美国 · 剑桥",
            active=True,
        )
        s.add_all([o_poisoned, o_junk, o_gal])
        s.commit()

    # 1. Diagnostics catches all 4 issues accurately
    h = client.get("/api/v1/system/health").json()
    assert h["status"] == "attention"
    assert h["db_integrity"] == "ok"
    assert h["errored_sources_count"] == 1
    assert h["poisoned_region_count"] == 1
    assert h["junk_noise_count"] == 1
    assert len(h["offtopic_sources"]) == 1

    # 2. 1-Click Self-Heal fixes poisoned items, removes junk + off-topic CS source, and classifies subfields
    heal = client.post("/api/v1/system/repair", json={"remove_offtopic_sources": True, "resync_errored": False}).json()
    assert heal["ok"] is True
    assert heal["restored_region_items"] == 1
    assert heal["purged_junk_items"] == 1
    assert heal["removed_offtopic_sources"] == 1
    assert heal["reclassified_subfields"] >= 2

    # Verify briefing now exposes restored CfA + arXiv subfield astro-ph.GA and zero bus schedules!
    br = client.get("/api/v1/briefing").json()
    titles = [o["title"] for o in br["opportunities"]]
    assert any("SPARK" in t for t in titles)
    assert not any("Bus Service" in t for t in titles)
    gal_item = next(o for o in br["opportunities"] if "Interstellar Medium" in o["title"])
    assert gal_item["subfield"] == "astro-ph.GA"
    assert gal_item["subfield_label"] == "星系与星际介质"

    # 3. Single-source repair fallback to external link pauses errored source & adds external link
    rep = client.post("/api/v1/sources/broken-src/repair", json={"fallback_to_external": True}).json()
    assert rep["ok"] is True
    assert rep["action"] == "degraded_to_external"
    ext_urls = [e["url"] for e in client.get("/api/v1/external-links").json()]
    assert "https://broken.example.org/jobs" in ext_urls

    # 4. Path-traversal snapshot filename rejected cleanly with 422
    bad_restore = client.post("/api/v1/system/restore", json={"filename": "../../etc/passwd"})
    assert bad_restore.status_code == 422

    # 5. Factory reset with preserve_secrets=True clears sources/opps while KEEPING DeepSeek API key!
    rst = client.post("/api/v1/system/reset", json={"scope": "factory_reset", "preserve_secrets": True}).json()
    assert rst["ok"] is True
    assert client.get("/api/v1/sources").json() == []
    llm_after = client.get("/api/v1/settings").json()["llm"]
    assert llm_after["has_api_key"] is True
    assert "4321" in llm_after["api_key_masked"]

    # 6. Live task progress endpoint returns valid sync & enrich channels
    prog = client.get("/api/v1/tasks/progress")
    assert prog.status_code == 200
    pbody = prog.json()
    assert "sync" in pbody and "enrich" in pbody
    assert pbody["sync"]["running"] is False and pbody["enrich"]["running"] is False
