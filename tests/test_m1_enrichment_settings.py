from __future__ import annotations

import json

from fastapi.testclient import TestClient
from sqlalchemy import select

from opportunity_radar.api.main import app
from opportunity_radar.db import SessionLocal
from opportunity_radar.enrichment import enrich_opportunities
from opportunity_radar.ingestion.sync import dedupe_existing_opportunities, run_sync
from opportunity_radar.llm import LLMResponse
from opportunity_radar.models import Opportunity, Source
from opportunity_radar.normalization import dedupe_title_key, matches_region_policy


class FakeLLMClient:
    def __init__(self) -> None:
        self.calls = 0

    def chat(self, messages, *, json_mode=False, temperature=0.15, max_tokens=4096):
        self.calls += 1
        user_msg = messages[-1]["content"]
        # Extract ids from `- id=<n>`
        ids = []
        for line in user_msg.splitlines():
            if line.startswith("- id="):
                ids.append(int(line.split("|", 1)[0].replace("- id=", "").strip()))
        items = []
        for oid in ids:
            items.append(
                {
                    "id": oid,
                    "region_excluded": False,
                    "category": "phd",
                    "zh_title": f"测试机构 · 全奖天体物理博士 #{oid}",
                    "zh_oneliner": "全额覆盖学费与生活津贴，国际生可直接申请。",
                    "institution": "Test Observatory",
                    "location": "德国 · 慕尼黑",
                    "deadline": "2027-03-15",
                    "funding_tier": "full",
                    "funding": "全额合同工资 + 医保",
                    "eligibility": "物理或天文硕士毕业生，英语流利",
                    "stage_tags": ["master", "phd"],
                    "red_flags": ["需硕士学历"],
                    "fit_label": "high",
                    "fit_score": 9.2,
                    "fit_reason": "资助明确且高度契合目标方向",
                    "evidence_quote": "Full TV-L E13 salary with health insurance included.",
                    "action_checklist": ["准备英文 CV 与成绩单", "提前联系意向导师"],
                }
            )
        return LLMResponse(
            content=json.dumps({"items": items}, ensure_ascii=False),
            model="fake-model",
            latency_ms=12,
        )


def test_settings_profile_and_masked_llm_key() -> None:
    with TestClient(app) as client:
        r = client.put(
            "/api/v1/settings/profile",
            json={
                "radar_name": "我的国内AI实习雷达",
                "focus_topic": "中国大陆 AI Agent 暑期实习",
                "region_mode": "china_only",
                "user_stage": "undergrad",
                "preferences_note": "优先带转正机会",
            },
        )
        assert r.status_code == 200
        assert r.json()["radar_name"] == "我的国内AI实习雷达"
        assert r.json()["region_mode"] == "china_only"

        # Save API key -> returned masked, never plaintext
        k = client.put(
            "/api/v1/settings/llm",
            json={
                "provider": "deepseek",
                "api_key": "sk-secret-test-key-9876",
                "daily_enrich_limit": 25,
            },
        )
        assert k.status_code == 200
        body = k.json()
        assert body["has_api_key"] is True
        assert "secret-test" not in body["api_key_masked"]
        assert body["api_key_masked"].endswith("9876")
        assert body["daily_enrich_limit"] == 25

        # Clear API key cleanly and reset profile to global for other tests
        k2 = client.put("/api/v1/settings/llm", json={"clear_api_key": True})
        assert k2.status_code == 200
        assert k2.json()["has_api_key"] is False
        client.put(
            "/api/v1/settings/profile",
            json={"radar_name": "机会雷达", "region_mode": "global", "user_stage": "any"},
        )


def test_universal_region_policy_domestic_and_overseas() -> None:
    assert matches_region_policy(text_blob="清华大学 AI 算法暑期实习 · 北京", region_mode="global") is True
    assert matches_region_policy(text_blob="清华大学 AI 算法暑期实习 · 北京", region_mode="china_only") is True
    assert matches_region_policy(text_blob="清华大学 AI 算法暑期实习 · 北京", region_mode="overseas_only") is False
    assert matches_region_policy(text_blob="ESO Summer Research Garching Germany", region_mode="overseas_only") is True
    assert matches_region_policy(text_blob="ESO Summer Research Garching Germany", region_mode="china_only") is False
    assert matches_region_policy(text_blob="Academia Sinica Taipei Postdoc", region_mode="overseas_only") is False


def test_cross_source_dedupe_and_incremental_ai_enrichment() -> None:
    assert dedupe_title_key("AstroAI Intern — Harvard CfA", "Harvard CfA") == dedupe_title_key(
        "AstroAI Summer Internship", "Harvard CfA"
    )
    with TestClient(app) as client:
        client.put("/api/v1/settings/profile", json={"region_mode": "global"})
        s1 = {
            "slug": "pytest-m1-src-a",
            "name": "Portal A",
            "platform": "PortalA",
            "source_type": "astro_web",
            "url": "https://example.org/a",
            "config": {
                "mode": "program_catalog",
                "exclude_china": False,
                "programs": [
                    {
                        "id": "dup-1",
                        "title": "AstroAI Summer Internship",
                        "url": "https://example.org/astroai",
                        "category": "job",
                        "institution": "Harvard CfA",
                        "location": "USA",
                        "deadline": "2027-02-01",
                        "description": "Full TV-L E13 salary with health insurance included.",
                    }
                ],
            },
        }
        s2 = {
            "slug": "pytest-m1-src-b",
            "name": "Portal B",
            "platform": "PortalB",
            "source_type": "astro_web",
            "url": "https://example.org/b",
            "config": {
                "mode": "program_catalog",
                "exclude_china": False,
                "programs": [
                    {
                        "id": "dup-2",
                        "title": "AstroAI Intern — Harvard CfA",
                        "url": "https://example.org/astroai-mirror",
                        "category": "job",
                        "institution": "Harvard CfA",
                        "location": "USA",
                        "deadline": "2027-02-01",
                        "description": "Mirror listing.",
                    }
                ],
            },
        }
        assert client.post("/api/v1/sources", json=s1).status_code == 200
        assert client.post("/api/v1/sources", json=s2).status_code == 200

        with SessionLocal() as db:
            run_sync(db, source_slug="pytest-m1-src-a")
            run_sync(db, source_slug="pytest-m1-src-b")
            dedupe_existing_opportunities(db)
            active_rows = (
                db.execute(
                    select(Opportunity)
                    .join(Source, Source.id == Opportunity.source_id)
                    .where(
                        Opportunity.active.is_(True),
                        Source.slug.in_(["pytest-m1-src-a", "pytest-m1-src-b"]),
                    )
                )
                .scalars()
                .all()
            )
            assert len(active_rows) == 1
            assert "PortalB" in active_rows[0].also_platforms

            # Run mocked incremental AI enrichment
            fake = FakeLLMClient()
            res1 = enrich_opportunities(db, limit=10, client_override=fake)
            assert res1["enriched"] >= 1
            assert fake.calls == 1

            # Second run must hit content_hash cache (0 LLM calls!)
            res2 = enrich_opportunities(db, limit=10, client_override=fake)
            assert res2["enriched"] == 0
            assert res2["status"] == "up_to_date"
            assert fake.calls == 1

            db.refresh(active_rows[0])
            assert active_rows[0].category == "phd"
            assert active_rows[0].funding_tier == "full"
            assert "需硕士学历" in active_rows[0].red_flags
            assert "TV-L E13" in active_rows[0].evidence_quote

        assert client.delete("/api/v1/sources/pytest-m1-src-a").status_code == 200
        assert client.delete("/api/v1/sources/pytest-m1-src-b").status_code == 200
