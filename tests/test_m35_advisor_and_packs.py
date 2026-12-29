from __future__ import annotations

import json

from fastapi.testclient import TestClient

from opportunity_radar.advisor import get_or_generate_advisor
from opportunity_radar.api.main import app
from opportunity_radar.db import SessionLocal
from opportunity_radar.ingestion.packs import (
    add_source_to_pack,
    apply_source_pack,
    create_custom_source_pack,
    list_source_packs,
    remove_source_from_pack,
    uninstall_source_pack,
)
from opportunity_radar.llm import LLMResponse


def test_pack_install_uninstall_and_manual_curation(tmp_path) -> None:
    create_custom_source_pack(
        name="custom-demo-pack",
        title="自定义测试包",
        description="用于测试装卸与增删",
        sources=[],
        packs_dir=tmp_path,
    )
    add_source_to_pack(
        "custom-demo-pack",
        {
            "slug": "custom-demo-src-1",
            "name": "Demo Feed 1",
            "platform": "Demo",
            "source_type": "rss",
            "url": "https://example.org/demo1.xml",
        },
        packs_dir=tmp_path,
    )
    add_source_to_pack(
        "custom-demo-pack",
        {
            "slug": "custom-demo-src-2",
            "name": "Demo Feed 2",
            "platform": "Demo",
            "source_type": "page_watch",
            "url": "https://example.org/demo2",
        },
        packs_dir=tmp_path,
    )

    with SessionLocal() as db:
        packs_before = list_source_packs(tmp_path, session=db)
        assert packs_before[0]["sources_count"] == 2
        assert packs_before[0]["is_installed"] is False

        # One-click install
        res_in = apply_source_pack(db, "custom-demo-pack", packs_dir=tmp_path)
        assert res_in["created"] == 2
        packs_after = list_source_packs(tmp_path, session=db)
        assert packs_after[0]["is_installed"] is True
        assert packs_after[0]["installed_count"] == 2

        # Remove one source from pack (syncs with DB!)
        remove_source_from_pack("custom-demo-pack", "custom-demo-src-2", session=db, packs_dir=tmp_path)
        packs_mid = list_source_packs(tmp_path, session=db)
        assert packs_mid[0]["sources_count"] == 1
        assert packs_mid[0]["installed_count"] == 1

        # One-click uninstall
        res_out = uninstall_source_pack(db, "custom-demo-pack", packs_dir=tmp_path)
        assert res_out["removed_sources"] == 1
        packs_done = list_source_packs(tmp_path, session=db)
        assert packs_done[0]["is_installed"] is False


def test_profile_ranking_and_ai_advisor_top5() -> None:
    with TestClient(app) as client:
        client.put(
            "/api/v1/settings/profile",
            json={
                "focus_topic": "AI 暑期实习",
                "user_stage": "undergrad",
                "target_funding": "funded_only",
                "must_keywords": ["Python", "远程"],
                "exclude_keywords": ["无薪"],
                "background_brief": "大三本科、Python 项目经验",
            },
        )
        slug = "pytest-advisor-src"
        client.post(
            "/api/v1/sources",
            json={
                "slug": slug,
                "name": "Advisor Test Source",
                "platform": "AdvisorTest",
                "source_type": "astro_web",
                "url": "https://example.org/adv",
                "config": {
                    "mode": "program_catalog",
                    "exclude_china": False,
                    "programs": [
                        {
                            "id": "adv-1",
                            "title": "Python 远程带薪暑期实习",
                            "url": "https://example.org/adv/1",
                            "category": "summer_intern",
                            "institution": "Open Lab",
                            "location": "中国 · 远程",
                            "deadline": "2099-01-15",
                            "funding": "带薪津贴 ¥12,000",
                            "description": "Python 远程开源暑期项目",
                        },
                        {
                            "id": "adv-2",
                            "title": "无薪体验营",
                            "url": "https://example.org/adv/2",
                            "category": "summer_intern",
                            "institution": "Other",
                            "location": "海外",
                            "deadline": "2099-08-01",
                            "funding": "自费无薪",
                            "description": "无薪自费项目",
                        },
                    ],
                },
            },
        )
        client.post(f"/api/v1/sources/{slug}/sync")

        brief = client.get("/api/v1/briefing").json()
        assert brief["advisor"]["headline"]
        assert len(brief["advisor"]["top5_picks"]) >= 1
        # Ranked: Python paid remote must score higher than unpaid camp!
        by_title = {o["title"]: o for o in brief["opportunities"]}
        assert by_title["Python 远程带薪暑期实习"]["match_score"] > by_title["无薪体验营"]["match_score"]

        # Test AI advisor path with mocked LLM
        top_id = by_title["Python 远程带薪暑期实习"]["id"]

        class FakeAdvLLM:
            def chat(self, messages, *, json_mode=False, temperature=0.2, max_tokens=2048):
                return LLMResponse(
                    content=json.dumps(
                        {
                            "headline": "Python 远程带薪实习为本期头号主力",
                            "summary": "结合你的大三 Python 背景，优先锁死带薪远程项目。",
                            "top5_picks": [
                                {
                                    "id": top_id,
                                    "tier_tag": "最稳主力",
                                    "why_for_you": "命中 Python 与远程带薪要求",
                                    "next_action": "本周投递 GitHub 作品集",
                                }
                            ],
                            "strategy_tips": ["先投 Top 1", "准备简历", "导日历"],
                            "watchouts": ["避开无薪自费项目"],
                        },
                        ensure_ascii=False,
                    ),
                    model="fake-adv",
                    latency_ms=10,
                )

        with SessionLocal() as db:
            ai_adv = get_or_generate_advisor(db, force=True, allow_llm=True, client_override=FakeAdvLLM())
            assert ai_adv["mode"] == "ai"
            assert ai_adv["top5_picks"][0]["id"] == top_id
            assert ai_adv["top5_picks"][0]["tier_tag"] == "最稳主力"

        client.delete(f"/api/v1/sources/{slug}")
