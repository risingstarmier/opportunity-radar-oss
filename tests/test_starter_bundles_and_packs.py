from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from opportunity_radar.api.main import app
from opportunity_radar.collectors.astro_web import AstroWebCollector
from opportunity_radar.collectors.inspire import InspireConferencesCollector, InspireJobsCollector
from opportunity_radar.db import Base, get_db
from opportunity_radar.ingestion.packs import (
    BUILTIN_PACK_NAMES,
    REGIONAL_BUNDLES,
    TRACK_DEFS,
    list_source_packs,
)
from opportunity_radar.ingestion.sync import _passes_pipeline_gate
from opportunity_radar.models import Source
from opportunity_radar.normalization import RawOpportunity
from opportunity_radar.subfields import classify_subfield


@pytest.fixture()
def bundles_env(tmp_path: Path):
    db_file = tmp_path / "bundles_test.db"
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


def test_all_builtin_packs_unique_slugs_and_catalogs():
    packs = list_source_packs()
    by_name = {p["name"]: p for p in packs}
    assert len(BUILTIN_PACK_NAMES) == 15

    seen_slugs: dict[str, str] = {}
    for pname in BUILTIN_PACK_NAMES:
        assert pname in by_name, f"Missing built-in pack: {pname}"
        pack = by_name[pname]
        assert pack["builtin"] is True
        assert pack["sources_count"] >= (5 if pname == "cn-academic-careers" else 6)
        for src in pack["sources"]:
            slug = str(src["slug"]).strip()
            assert slug not in seen_slugs, f"Duplicate slug {slug} in {pname} and {seen_slugs[slug]}"
            seen_slugs[slug] = pname
            assert str(src["url"]).startswith("http")

    # Verify program catalogs across all regions (including HK/MO/TW, Europe 4-zones, RU/SG, UK/IE/ANZ, Americas/MENA)
    collector = AstroWebCollector()
    now = datetime.now(UTC)
    catalog_checks = [
        ("physics-global-research", "global-physics-flagship-programs", 8, False),
        ("china-astro-physics-research", "cn-astro-physics-flagship-catalog", 10, True),
        ("china-ai-tech-careers", "cn-ai-labs-hiring-catalog", 10, False),
        ("ai-tech-opportunities", "cs-ai-flagship-research-programs", 7, False),
        ("hk-mo-tw-research-careers", "hk-mo-tw-flagship-catalog", 8, True),
        ("russia-sg-eastasia-pack", "ru-sg-jp-kr-flagship-catalog", 8, True),
        ("uk-ireland-anz-pack", "uk-ie-anz-flagship-catalog", 6, True),
        ("europe-four-regions-pack", "europe-four-regions-flagship-catalog", 6, True),
        ("americas-mena-expand-pack", "americas-mena-flagship-catalog", 6, True),
    ]
    for pname, slug, min_count, allow_astro_tag in catalog_checks:
        entry = next(s for s in by_name[pname]["sources"] if s["slug"] == slug)
        fake_src = Source(
            slug=entry["slug"],
            name=entry["name"],
            platform=entry["platform"],
            source_type="astro_web",
            url=entry["url"],
            topic_tags=entry["topic_tags"],
            config=entry["config"],
        )
        items = collector.collect(fake_src, since=now)
        programs = fake_src.config["programs"]
        assert len(programs) >= min_count
        today = datetime.now(UTC).date().isoformat()
        expected = {
            "program-" + row["id"] for row in programs
            if not row.get("disabled")
            and not (len(str(row.get("deadline"))) == 10 and str(row["deadline"])[4:5] == "-"
                     and str(row["deadline"]) < today)
        }
        assert {item.external_id for item in items} == expected
        if not allow_astro_tag:
            assert all("astronomy" not in (it.tags or []) for it in items), (
                f"{slug} should not hardcode astronomy tag"
            )


def test_physics_arxiv_subfields_and_cs_pipeline_isolation():
    assert classify_subfield(title="PhD in Quantum Computing, Qubits and Cold Atoms")[0] == "quant-ph"
    assert classify_subfield(title="Condensed Matter Physics: Superconductivity and Topological Materials")[0] == "cond-mat"
    assert classify_subfield(title="CERN Particle Physics, LHC Collider and Quantum Field Theory Fellowship")[0] == "hep-ph"
    assert classify_subfield(title="Computational Physics and Tokamak Plasma Fusion Research")[0] == "physics.comp"
    assert classify_subfield(title="Department of Physics Graduate Admissions", prefer_domain="physics")[0] == "physics.GEN"

    ai_src = Source(
        slug="cn-deepseek-careers-watch",
        name="DeepSeek",
        source_type="page_watch",
        url="https://www.deepseek.com/",
        topic_tags=["ai", "llm", "china"],
        pack_name="china-ai-tech-careers",
        config={},
    )
    mixed_profile = {"focus_topic": "天文与人工智能交叉机会"}
    ai_item = RawOpportunity(
        external_id="ai-1",
        url="https://www.deepseek.com/jobs",
        title="AI Infrastructure & Systems Research Intern",
        summary="Build large-scale distributed LLM training and inference systems.",
    )
    assert _passes_pipeline_gate(ai_item, ai_src, mixed_profile) is True


def test_inspire_collectors_only_china_and_only_hk_mo_tw_modes():
    jobs_payload = {
        "hits": {
            "hits": [
                {
                    "id": "101",
                    "metadata": {
                        "position": "PhD Position in Astrophysics",
                        "ranks": ["PHD"],
                        "institutions": [{"value": "Tsinghua University, Beijing"}],
                        "regions": ["Asia"],
                        "description": "Fully funded PhD in Beijing, China.",
                    },
                },
                {
                    "id": "102",
                    "metadata": {
                        "position": "PhD Position in Cosmology",
                        "ranks": ["PHD"],
                        "institutions": [{"value": "University of Oxford"}],
                        "regions": ["Europe"],
                        "description": "Fully funded DPhil in Oxford, UK.",
                    },
                },
                {
                    "id": "103",
                    "metadata": {
                        "position": "PhD Position in Exoplanets",
                        "ranks": ["PHD"],
                        "institutions": [{"value": "HKU, Hong Kong"}],
                        "regions": ["Asia"],
                        "description": "HKPFS fully funded PhD in Hong Kong.",
                    },
                },
            ]
        }
    }
    confs_payload = {
        "hits": {
            "hits": [
                {
                    "id": "201",
                    "metadata": {
                        "titles": [{"title": "Shanghai International Cosmology Workshop"}],
                        "opening_date": "2028-06-10",
                        "closing_date": "2028-06-15",
                        "addresses": [{"country_code": "CN", "cities": ["Shanghai"]}],
                    },
                },
                {
                    "id": "202",
                    "metadata": {
                        "titles": [{"title": "Geneva Particle Physics Symposium"}],
                        "opening_date": "2028-07-01",
                        "closing_date": "2028-07-05",
                        "addresses": [{"country_code": "CH", "cities": ["Geneva"]}],
                    },
                },
            ]
        }
    }

    job_src = Source(
        slug="cn-inspire-jobs",
        name="INSPIRE CN Jobs",
        platform="INSPIRE",
        source_type="inspire_jobs",
        url="https://inspirehep.net/api/jobs",
        topic_tags=["china", "physics"],
        config={"only_china": True, "exclude_china": False},
    )
    hk_src = Source(
        slug="hk-inspire-jobs",
        name="INSPIRE HK Jobs",
        platform="INSPIRE",
        source_type="inspire_jobs",
        url="https://inspirehep.net/api/jobs",
        topic_tags=["hk-mo-tw", "astronomy"],
        config={"only_hk_mo_tw": True, "exclude_china": False},
    )
    conf_src = Source(
        slug="cn-inspire-conf",
        name="INSPIRE CN Conf",
        platform="INSPIRE",
        source_type="inspire_conf",
        url="https://inspirehep.net/api/conferences",
        topic_tags=["china", "physics"],
        config={"only_china": True, "exclude_china": False},
    )

    with patch(
        "opportunity_radar.collectors.inspire.fetch_url",
        return_value=httpx.Response(200, text=json.dumps(jobs_payload)),
    ):
        jobs_cn = InspireJobsCollector().collect(job_src, since=datetime.now(UTC))
        jobs_hk = InspireJobsCollector().collect(hk_src, since=datetime.now(UTC))
    assert len(jobs_cn) == 2
    assert len(jobs_hk) == 1
    assert "HKU" in jobs_hk[0].institution

    with patch(
        "opportunity_radar.collectors.inspire.fetch_url",
        return_value=httpx.Response(200, text=json.dumps(confs_payload)),
    ):
        confs = InspireConferencesCollector().collect(conf_src, since=datetime.now(UTC))
    assert len(confs) == 1
    assert "Shanghai" in confs[0].title


def test_twelve_regional_bundles_five_tracks_composer_and_external_links(bundles_env):
    client, TestSession = bundles_env

    # 1. GET /api/v1/starter-bundles returns all 12 global regional bundles
    r_list = client.get("/api/v1/starter-bundles")
    assert r_list.status_code == 200
    bundles = r_list.json()
    assert len(bundles) == len(REGIONAL_BUNDLES) == 12
    expected_ids = [
        "cn-mainland",
        "hk-mo-tw",
        "ru-jp-kr-sg",
        "uk-ie",
        "au-nz",
        "eu-north",
        "eu-west",
        "eu-central",
        "eu-south",
        "north-america",
        "south-america",
        "middle-east",
    ]
    assert [b["id"] for b in bundles] == expected_ids
    assert all(b["total_sources_count"] >= 5 for b in bundles)

    # 2. GET /api/v1/starter-bundles/matrix returns 12 regions x 5 tracks
    m = client.get("/api/v1/starter-bundles/matrix").json()
    assert len(m["regions"]) == 12
    assert [t["id"] for t in m["tracks"]] == [t["id"] for t in TRACK_DEFS] == [
        "astronomy",
        "physics",
        "cs",
        "ai",
        "career",
    ]
    assert m["total_curated_sources"] >= 120

    # 3. Compose dry-run & apply: 港澳台 (hk-mo-tw) + 北欧 (eu-north) x 天文 + 物理 + 就业
    r_prev = client.post(
        "/api/v1/starter-bundles/compose",
        json={
            "regions": ["hk-mo-tw", "eu-north"],
            "tracks": ["astronomy", "physics", "career"],
            "include_global_hubs": False,
            "dry_run": True,
        },
    )
    assert r_prev.status_code == 200
    prev = r_prev.json()
    assert prev["dry_run"] is True
    assert prev["region_mode"] == "global"
    assert prev["matched_count"] >= 10

    r_apply = client.post(
        "/api/v1/starter-bundles/compose",
        json={
            "regions": ["hk-mo-tw", "eu-north"],
            "tracks": ["astronomy", "physics", "career"],
            "include_global_hubs": False,
            "apply_profile": True,
            "replace_existing": True,
        },
    )
    assert r_apply.status_code == 200
    applied = r_apply.json()
    assert applied["ok"] is True
    assert applied["created"] == prev["matched_count"]

    # Verify multi-region European catalog was cleanly sliced to ONLY eu-north programs!
    with TestSession() as s:
        eu_cat = s.query(Source).filter(Source.slug == "europe-four-regions-flagship-catalog").one()
        eu_prog_ids = [p["id"] for p in eu_cat.config["programs"]]
        assert all(pid.startswith("eu-north-") for pid in eu_prog_ids)

    # Verify HK/MO/TW & European external links automatically surface
    ext_names = " ".join(x["name"] for x in client.get("/api/v1/external-links").json())
    assert "JobsDB Hong Kong" in ext_names
    assert "104人力银行" in ext_names
    assert "EURAXESS" in ext_names

    # 4. Apply single regional bundle: cn-mainland -> china_only + domestic employment portals
    r_cn = client.post(
        "/api/v1/starter-bundles/cn-mainland/apply",
        json={"tracks": ["ai", "cs", "career"], "apply_profile": True, "replace_existing": True},
    )
    assert r_cn.status_code == 200
    assert r_cn.json()["region_mode"] == "china_only"
    ext_cn = " ".join(x["name"] for x in client.get("/api/v1/external-links").json())
    assert "Boss直聘" in ext_cn
    assert "牛客网" in ext_cn

    # 5. Backward-compatible legacy bundle ID still works
    r_leg = client.post(
        "/api/v1/starter-bundles/overseas-astro-physics/apply",
        json={"apply_profile": True, "replace_existing": True},
    )
    assert r_leg.status_code == 200
    assert r_leg.json()["region_mode"] == "overseas_only"

    # 6. Unknown bundle -> 404
    assert client.post("/api/v1/starter-bundles/nonexistent-region/apply", json={}).status_code == 404


def test_security_headers_and_notify_crlf_telegram_validation(bundles_env):
    client, _TestSession = bundles_env

    # 1. Every API response includes hardening security headers
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.headers.get("x-content-type-options") == "nosniff"
    assert h.headers.get("x-frame-options") == "DENY"
    assert h.headers.get("referrer-policy") == "no-referrer"

    # 2. SMTP CRLF header injection / malformed email rejected with 422
    r_bad_email = client.put(
        "/api/v1/settings/notify",
        json={"channel": "email", "email_to": "victim@example.com\r\nBcc: evil@attacker.com"},
    )
    assert r_bad_email.status_code == 422

    # 3. Malformed Telegram Bot Token with path traversal rejected with 422
    r_bad_tg = client.put(
        "/api/v1/settings/notify",
        json={"channel": "telegram", "telegram_bot_token": "../../evil?x=1", "telegram_chat_id": "12345"},
    )
    assert r_bad_tg.status_code == 422
