from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from opportunity_radar.api.main import app
from opportunity_radar.collectors.web_generic import is_junk_opportunity_entry
from opportunity_radar.db import SessionLocal
from opportunity_radar.employment import (
    build_employment_view,
    infer_employment_kind,
    normalize_employment_meta,
)
from opportunity_radar.models import Source


def test_v2ex_urls_are_not_mistaken_for_x_com() -> None:
    assert is_junk_opportunity_entry(
        "招聘：后端工程师", "https://www.v2ex.com/t/1268850#reply2", "AI 后端岗位"
    ) is False
    assert is_junk_opportunity_entry(
        "Follow us", "https://x.com/some_company/status/123", ""
    ) is True
    assert is_junk_opportunity_entry(
        "Share", "https://www.linkedin.com/shareArticle?url=x", ""
    ) is True


def test_employment_meta_normalization_and_kind_inference() -> None:
    meta = normalize_employment_meta(
        {
            "kind": "internship",
            "salary": "  月薪 8k–12k  ",
            "benefits": "原文未说明",
            "work_mode": "混合办公",
            "duration": "3个月",
            "unknown_key": "ignored",
        }
    )
    assert meta == {
        "kind": "internship",
        "salary": "月薪 8k–12k",
        "work_mode": "混合办公",
        "duration": "3个月",
    }
    assert infer_employment_kind(category="job", title="AI Engineer", summary="实习生优先") == "recruitment"
    assert infer_employment_kind(category="summer_intern", title="Research Intern", summary="") == "internship"
    assert infer_employment_kind(category="job", title="Startup Founder Program", summary="") == "venture"
    assert infer_employment_kind(category="competition", title="Kaggle Challenge", summary="") == "project"
    assert infer_employment_kind(category="job", title="Engineer", summary="", config_kind="venture") == "venture"

    class _Opp:
        category = "summer_intern"
        title = "AI Research Intern"
        summary = "每周 5 天，实习 3 个月，提供转正与导师指导。"
        funding = "月薪 10k–15k，五险一金"
        eligibility = "本科及以上"
        detail_text = ""

        def __init__(self) -> None:
            self.tags = ["ai"]
            self.employment_meta = {"kind": "internship", "salary": "月薪 10k–15k"}

    view = build_employment_view(_Opp())
    assert view["kind"] == "internship"
    assert view["kind_label"] == "实习机会"
    assert view["salary"] == "月薪 10k–15k"
    assert "五险一金" in view["benefits"]
    assert "3" in view["duration"] and "个月" in view["duration"]


def test_bulk_sources_pause_enable_uninstall_scoped() -> None:
    suffix = uuid.uuid4().hex[:8]
    ai_slug = f"pytest-bulk-ai-{suffix}"
    physics_slug = f"pytest-bulk-physics-{suffix}"
    with TestClient(app) as client:
        with SessionLocal() as db:
            db.add_all(
                [
                    Source(
                        slug=ai_slug,
                        name="Pytest AI Source",
                        platform="Pytest",
                        source_type="page_watch",
                        url="https://example.org/ai",
                        topic_tags=["ai", "job"],
                        lifecycle_status="ACTIVE",
                        enabled=True,
                        pack_name="pytest-pack",
                    ),
                    Source(
                        slug=physics_slug,
                        name="Pytest Physics Source",
                        platform="Pytest",
                        source_type="page_watch",
                        url="https://example.org/physics",
                        topic_tags=["physics"],
                        lifecycle_status="ACTIVE",
                        enabled=True,
                        pack_name="pytest-pack",
                    ),
                ]
            )
            db.commit()

        res = client.post(
            "/api/v1/sources/bulk",
            json={"action": "pause", "tracks": ["ai"], "slugs": [ai_slug, physics_slug]},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["affected"] == 1
        with SessionLocal() as db:
            ai_src = db.execute(select(Source).where(Source.slug == ai_slug)).scalar_one()
            ph_src = db.execute(select(Source).where(Source.slug == physics_slug)).scalar_one()
            assert ai_src.enabled is False and ai_src.lifecycle_status == "PAUSED"
            assert ph_src.enabled is True and ph_src.lifecycle_status == "ACTIVE"

        res = client.post("/api/v1/sources/bulk", json={"action": "enable", "slugs": [ai_slug]})
        assert res.status_code == 200 and res.json()["affected"] == 1
        with SessionLocal() as db:
            ai_src = db.execute(select(Source).where(Source.slug == ai_slug)).scalar_one()
            assert ai_src.enabled is True and ai_src.lifecycle_status == "ACTIVE"

        res = client.post(
            "/api/v1/sources/bulk", json={"action": "uninstall", "slugs": [ai_slug, physics_slug]}
        )
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True and set(body["deleted"]) == {ai_slug, physics_slug}
        assert body["affected"] == 2 and body["backup"]
        with SessionLocal() as db:
            left = db.execute(
                select(Source).where(Source.slug.in_([ai_slug, physics_slug]))
            ).scalars().all()
            assert left == []
