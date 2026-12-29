from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from opportunity_radar.api.main import app
from opportunity_radar.collectors.web_generic import (
    extract_page_watch_snapshot,
    extract_web_list_candidates,
)
from opportunity_radar.db import SessionLocal
from opportunity_radar.discovery import clip_opportunity, discover_sources
from opportunity_radar.ingestion import probe as probe_mod
from opportunity_radar.llm import LLMResponse


class FakeClipLLM:
    def chat(self, messages, *, json_mode=False, temperature=0.15, max_tokens=2048):
        return LLMResponse(
            content=json.dumps(
                {
                    "category": "summer_intern",
                    "zh_title": "中科院软件所 · 开源之夏带薪实习",
                    "zh_oneliner": "面向全球高校学生，结项奖金最高 12000 元，支持远程参与。",
                    "institution": "中国科学院软件研究所",
                    "location": "中国大陆 · 远程",
                    "deadline": "2027-06-04",
                    "funding_tier": "salary",
                    "funding": "结项奖金 ¥8,000–¥12,000",
                    "eligibility": "年满 18 岁高校在读学生",
                    "stage_tags": ["undergrad", "master"],
                    "red_flags": [],
                    "fit_label": "high",
                    "fit_score": 9.3,
                    "fit_reason": "不卡高 GPA，重实际代码贡献",
                    "evidence_quote": "结项后基础项目 8000 元，进阶项目 12000 元。",
                    "action_checklist": ["在官网挑选感兴趣社区项目", "联系社区导师提交方案书"],
                },
                ensure_ascii=False,
            ),
            model="fake-clip",
            latency_ms=8,
        )


def test_web_list_and_page_watch_extractors() -> None:
    list_html = """
    <html><head><title>Summer Research Opportunities</title></head><body>
      <nav><a href="/about">About</a><a href="/login">Login</a></nav>
      <main>
        <ul>
          <li><a href="/programs/astro-summer-2027">Astro Summer Research Fellowship 2027</a> Deadline: 2027-01-31</li>
          <li><a href="/programs/ai-intern-2027">AI Agent Summer Internship Program</a> Deadline: 2027-02-15</li>
          <li><a href="/programs/phd-fellowship-2027">Fully Funded PhD Fellowship in Physics</a> Deadline: 2027-03-01</li>
        </ul>
      </main>
    </body></html>
    """
    title, items, inferred = extract_web_list_candidates(list_html, "https://uni.example.edu/openings")
    assert title == "Summer Research Opportunities"
    assert len(items) == 3
    assert items[0]["deadline"] in {"2027-01-31", "2027-02-15", "2027-03-01"}
    assert "programs" in inferred

    watch_html_v1 = "<html><head><title>SPARK Program</title></head><body><main><p>Applications closed for 2026.</p></main></body></html>"
    watch_html_v2 = "<html><head><title>SPARK Program</title></head><body><main><p>2027 Applications Open! Deadline: 2027-04-30.</p></main></body></html>"
    s1 = extract_page_watch_snapshot(watch_html_v1, "https://cfa.example.edu/spark")
    s2 = extract_page_watch_snapshot(watch_html_v2, "https://cfa.example.edu/spark")
    assert s1["page_hash"] != s2["page_hash"]
    assert s2["deadline"] == "2027-04-30"


def test_four_tier_probe_routes_l2_l3_l4(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_fetch(url: str, timeout: float = 15.0, *, max_redirects: int = 5):
        if "blocked" in url:
            return httpx.Response(403, text="Forbidden", request=httpx.Request("GET", url))
        if "list" in url:
            html = """<html><head><title>Open Fellowships</title></head><body><main>
              <a href="/jobs/1">Summer Internship in AI Systems 2027-03-01</a>
              <a href="/jobs/2">Fully Funded Master Scholarship 2027-04-01</a>
              <a href="/jobs/3">PhD Research Fellowship Position 2027-05-01</a>
            </main></body></html>"""
            return httpx.Response(200, text=html, request=httpx.Request("GET", url))
        html = "<html><head><title>Single Scholarship Page</title></head><body><main><p>Apply by 2027-05-15 for full tuition and stipend support.</p></main></body></html>"
        return httpx.Response(200, text=html, request=httpx.Request("GET", url))

    monkeypatch.setattr(probe_mod, "_fetch", fake_fetch)

    r_l2 = probe_mod.probe_source_url("https://example.org/list")
    assert r_l2.ok is True
    assert r_l2.route_tier == "L2_web_list"
    assert r_l2.source_type == "web_list"
    assert len(r_l2.samples) == 3

    r_l3 = probe_mod.probe_source_url("https://example.org/single-program")
    assert r_l3.ok is True
    assert r_l3.route_tier == "L3_page_watch"
    assert r_l3.source_type == "page_watch"

    r_l4 = probe_mod.probe_source_url("https://example.org/blocked")
    assert r_l4.ok is False
    assert r_l4.route_tier == "L4_blocked"
    assert r_l4.http_status == 403


def test_clip_opportunity_and_discover_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    with TestClient(app) as client:
        # Rule-based clip (works even with ZERO API Key!)
        r_rule = client.post(
            "/api/v1/opportunities/clip",
            json={
                "raw_text": "开源之夏 2027 招募通知\n2027年06月04日截止，结项奖金 12000 元，欢迎国内外本科与硕士生报名。",
                "category_hint": "summer_intern",
            },
        )
        assert r_rule.status_code == 200
        assert r_rule.json()["ok"] is True

        # AI-powered clip via mocked LLM
        with SessionLocal() as db:
            res = clip_opportunity(
                db,
                url="https://summer-ospp.ac.cn/",
                raw_text="开源之夏：结项后基础项目 8000 元，进阶项目 12000 元。",
                client_override=FakeClipLLM(),
            )
            assert res["ok"] is True
            assert res["ai_extracted"] is True
            assert "开源之夏" in res["zh_title"]

        # AI source discovery with concurrent verification
        class FakeDiscoverLLM:
            def chat(self, messages, *, json_mode=False, temperature=0.2, max_tokens=2048):
                return LLMResponse(
                    content=json.dumps(
                        {
                            "candidates": [
                                {"name": "开源之夏", "platform": "OSPP", "url": "https://ok.example.org/single", "reason": "国内带薪开源实习"},
                                {"name": "防爬站", "platform": "Blocked", "url": "https://blocked.example.org/jobs", "reason": "需登录"},
                                {"name": "死链", "platform": "Dead", "url": "https://dead.example.org/404", "reason": "404"},
                            ]
                        }
                    ),
                    model="fake-discover",
                    latency_ms=10,
                )

        def fake_probe(url: str, *, prefer_mode: str = "auto"):
            if "ok.example.org" in url:
                return probe_mod.ProbeResult(
                    ok=True,
                    input_url=url,
                    resolved_url=url,
                    source_type="page_watch",
                    route_tier="L3_page_watch",
                    suggested_slug="watch-ospp",
                    suggested_name="开源之夏",
                    suggested_platform="OSPP",
                    samples=[{"title": "OSPP 2027", "url": url}],
                )
            if "blocked.example.org" in url:
                return probe_mod.ProbeResult(
                    ok=False,
                    input_url=url,
                    resolved_url=url,
                    source_type="external_link",
                    route_tier="L4_blocked",
                    http_status=403,
                    suggested_slug="ext-blocked",
                    suggested_name="Blocked",
                )
            return probe_mod.ProbeResult(ok=False, input_url=url, route_tier="error", error="404")

        monkeypatch.setattr("opportunity_radar.discovery.probe_source_url", fake_probe)
        with SessionLocal() as db:
            disc = discover_sources(db, goal="国内开源实习", client_override=FakeDiscoverLLM())
            assert disc["ok"] is True
            assert len(disc["auto_collectible"]) == 1
            assert len(disc["external_links"]) == 1
            assert disc["discarded_count"] == 1


def test_recipe_export_import_strips_secrets() -> None:
    with TestClient(app) as client:
        client.put("/api/v1/settings/llm", json={"api_key": "sk-super-secret-never-export"})
        client.post(
            "/api/v1/sources",
            json={
                "slug": "pytest-recipe-src",
                "name": "Recipe Watch Source",
                "platform": "RecipePlatform",
                "source_type": "page_watch",
                "url": "https://example.org/program",
            },
        )
        exp = client.get("/api/v1/recipe/export")
        assert exp.status_code == 200
        yml = exp.json()["yaml"]
        assert "sk-super-secret" not in yml
        assert "pytest-recipe-src" in yml

        # Re-import cleanly
        imp = client.post(
            "/api/v1/recipe/import",
            json={"yaml_text": yml, "apply_profile": False, "replace_sources": False},
        )
        assert imp.status_code == 200
        assert imp.json()["ok"] is True
        assert imp.json()["sources_updated"] >= 1

        # Clean up
        client.put("/api/v1/settings/llm", json={"clear_api_key": True})
        client.delete("/api/v1/sources/pytest-recipe-src")
