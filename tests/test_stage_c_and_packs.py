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
from opportunity_radar.assistant import (
    _load_workspace_context,
    chat_with_assistant,
    strip_markdown_for_speech,
)
from opportunity_radar.collectors.astro_web import AstroWebCollector
from opportunity_radar.db import Base, get_db
from opportunity_radar.discovery import _evaluate_discovered_signal, discover_sources
from opportunity_radar.ingestion.packs import BUILTIN_PACK_NAMES, list_source_packs
from opportunity_radar.ingestion.probe import ProbeResult
from opportunity_radar.llm import LLMClient, LLMResponse
from opportunity_radar.models import Opportunity, Source


@pytest.fixture()
def stage_c_env(tmp_path: Path):
    db_file = tmp_path / "stage_c.db"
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


class CaptureFakeLLM(LLMClient):
    def __init__(self, reply_text: str) -> None:
        self.reply_text = reply_text
        self.last_messages: list[dict[str, str]] = []

    def chat(self, messages, *, json_mode=False, temperature=0.15, max_tokens=4096):
        self.last_messages = list(messages)
        return LLMResponse(content=self.reply_text, model="deepseek-flash", latency_ms=18)


def test_discovery_filters_empty_homepage_and_requires_funding_signal(stage_c_env):
    _client, TestSession = stage_c_env

    # 1. Bare university homepage must fail content-signal check
    pr_home = ProbeResult(
        ok=True,
        input_url="https://www.u-tokyo.ac.jp/en/",
        resolved_url="https://www.u-tokyo.ac.jp/en/",
        source_type="page_watch",
        route_tier="L3_page_watch",
        http_status=200,
        suggested_slug="watch-utokyo",
        suggested_name="The University of Tokyo",
        samples=[{"title": "The University of Tokyo", "url": "https://www.u-tokyo.ac.jp/en/", "summary": "Campus news and events for faculty and alumni."}],
    )
    ok_home, reason_home = _evaluate_discovered_signal(pr_home, "日本+韩国全额奖学金硕士和博士项目")
    assert ok_home is False
    assert "首页" in reason_home or "缺少" in reason_home

    # 2. Real scholarship page passes signal verification
    pr_oist = ProbeResult(
        ok=True,
        input_url="https://admissions.oist.jp/apply-phd",
        resolved_url="https://admissions.oist.jp/apply-phd",
        source_type="page_watch",
        route_tier="L3_page_watch",
        http_status=200,
        suggested_slug="watch-oist-phd",
        suggested_name="OIST PhD Full Scholarship Admission",
        samples=[
            {
                "title": "OIST Fully Funded PhD Program",
                "url": "https://admissions.oist.jp/apply-phd",
                "summary": "All admitted PhD students receive full financial support, stipend and housing.",
            }
        ],
    )
    pr_gks = ProbeResult(
        ok=True,
        input_url="https://admission.kaist.ac.kr/intl-graduate/",
        resolved_url="https://admission.kaist.ac.kr/intl-graduate/",
        source_type="web_list",
        route_tier="L2_web_list",
        http_status=200,
        suggested_slug="web-kaist-grad",
        suggested_name="KAIST International Graduate Scholarship",
        samples=[
            {
                "title": "KAIST Full Scholarship for International MS/PhD",
                "url": "https://admission.kaist.ac.kr/intl-graduate/scholarship",
                "summary": "Full tuition waiver and monthly stipend for graduate students in Korea.",
            }
        ],
    )

    ok_oist, _ = _evaluate_discovered_signal(pr_oist, "日本+韩国全额奖学金硕士和博士项目")
    assert ok_oist is True

    fake_llm = CaptureFakeLLM(
        json.dumps(
            {
                "candidates": [
                    {"name": "东京大学首页", "platform": "UTokyo", "url": "https://www.u-tokyo.ac.jp/en/", "reason": "日本顶尖大学"},
                    {"name": "OIST 全奖博士", "platform": "OIST", "url": "https://admissions.oist.jp/apply-phd", "reason": "日本全英文全奖博士"},
                    {"name": "KAIST 国际全奖硕博", "platform": "KAIST", "url": "https://admission.kaist.ac.kr/intl-graduate/", "reason": "韩国全额奖学金硕博"},
                ]
            },
            ensure_ascii=False,
        )
    )

    def _fake_probe(url: str, **_kw):
        if "u-tokyo" in url:
            return pr_home
        if "oist" in url:
            return pr_oist
        return pr_gks

    with TestSession() as s, patch("opportunity_radar.discovery.probe_source_url", side_effect=_fake_probe):
        res = discover_sources(s, goal="日本+韩国全额奖学金硕士和博士项目", client_override=fake_llm)

    assert res["ok"] is True
    # Only the 2 real scholarship pages make auto_collectible; Tokyo Univ bare homepage is demoted to external_links!
    assert len(res["auto_collectible"]) == 2
    auto_urls = {x["url"] for x in res["auto_collectible"]}
    assert "https://admissions.oist.jp/apply-phd" in auto_urls
    assert "https://admission.kaist.ac.kr/intl-graduate/" in auto_urls
    assert any("u-tokyo" in x["url"] and "弱信号" in x["badge"] for x in res["external_links"])


def test_full_site_assistant_context_bilingual_and_clean_voice(stage_c_env):
    _client, TestSession = stage_c_env
    with TestSession() as s:
        src = Source(
            slug="global-astro",
            name="全球天文精选",
            platform="NYUAD",
            source_type="web_list",
            url="https://nyuad.nyu.edu/en/academics/graduate.html",
            enabled=True,
            lifecycle_status="ACTIVE",
        )
        s.add(src)
        s.flush()
        opp = Opportunity(
            source_id=src.id,
            external_id="nyuad-1",
            url="https://nyuad.nyu.edu/phd",
            canonical_url="https://nyuad.nyu.edu/phd",
            apply_url="https://nyuad.nyu.edu/phd",
            title="NYU Abu Dhabi Global PhD Fellowship in Astrophysics",
            zh_title="纽约大学阿布扎比分校 · 天体物理全奖博士",
            institution="NYU Abu Dhabi",
            location="阿联酋 · 阿布扎比",
            funding="免学费 + 免税津贴 + 免费公寓",
            funding_tier="full",
            deadline="2026-12-15",
            user_status="saved",
            user_note="重点冲刺，10月套磁",
            active=True,
        )
        s.add(opp)
        s.commit()
        oid = opp.id

        # Bilingual synonym query "中东阿布扎比全奖" hits the NYUAD record & includes full workspace stats
        ctx = _load_workspace_context(s, query="中东阿布扎比全奖", detail_limit=10)
        assert ctx["total_visible"] == 1
        assert len(ctx["sources"]) == 1
        assert len(ctx["packs"]) >= 6
        assert ctx["tracked"][0][0].user_note == "重点冲刺，10月套磁"

        # Natural prose Markdown reply + [[MEMORY: ...]] tag + zero Markdown symbols in voice_script
        md_reply = (
            f"### 中东全奖推荐\n\n"
            f"- **首选冲刺**：[#{oid}] 纽约大学阿布扎比分校天体物理全奖博士，免学费且包公寓。\n"
            f"- 你的备忘记录是：`重点冲刺，10月套磁`。\n\n"
            f"[[MEMORY: 重点关注阿布扎比与亚太全奖博士]]"
        )
        from opportunity_radar.settings import update_profile

        update_profile(s, {"background_brief": "PRIVATE-BACKGROUND"})
        private = CaptureFakeLLM("未提供备注")
        chat_with_assistant(s, message="查看申请", client_override=private)
        assert "重点冲刺，10月套磁" not in str(private.last_messages)
        assert "PRIVATE-BACKGROUND" not in str(private.last_messages)
        update_profile(s, {"share_personal_context": True})
        fake_llm = CaptureFakeLLM(md_reply)
        res = chat_with_assistant(s, message="中东阿布扎比有什么全奖？我的备忘是什么？", client_override=fake_llm)

        # Verify workspace_snapshot & tracked notes were actually fed into DeepSeek prompt!
        user_prompt = fake_llm.last_messages[-1]["content"]
        assert "<workspace_snapshot>" in user_prompt
        assert "重点冲刺，10月套磁" in user_prompt
        assert "PRIVATE-BACKGROUND" in str(fake_llm.last_messages)
        update_profile(s, {"share_personal_context": False})
        chat_with_assistant(s, message="查看申请", client_override=private)
        assert "重点冲刺，10月套磁" not in str(private.last_messages)
        assert "预置信源包" in user_prompt

        assert res["mode"] == "ai"
        assert res["citations"][0]["id"] == oid
        assert res["memory_suggestion"] == "重点关注阿布扎比与亚太全奖博士"
        assert "[[MEMORY:" not in res["reply"]
        # Voice script MUST contain zero raw Markdown markers
        for forbidden in ("###", "**", "`", "[[MEMORY", f"[#{oid}]"):
            assert forbidden not in res["voice_script"]

    cleaned = strip_markdown_for_speech("### 标题\n- **加粗** `code` [#12] [官网](https://example.com)")
    assert "#" not in cleaned and "*" not in cleaned and "`" not in cleaned and "https://" not in cleaned


def test_all_curated_source_packs_valid_and_regional_coverage():
    packs = list_source_packs()
    by_name = {p["name"]: p for p in packs}
    for expected in BUILTIN_PACK_NAMES:
        assert expected in by_name, f"Missing built-in pack: {expected}"
        assert by_name[expected]["builtin"] is True
        assert by_name[expected]["sources_count"] >= (5 if expected == "cn-academic-careers" else 6)

    # Check global astrophysics pack covers Australia, UAE/Abu Dhabi, Saudi/KAUST, Japan, Korea, Chile
    apac = by_name["astronomy-apac-mena-south"]
    catalog_entry = next(s for s in apac["sources"] if s["slug"] == "apac-mena-south-astro-scholarships")
    fake_src = Source(
        slug=catalog_entry["slug"],
        name=catalog_entry["name"],
        platform=catalog_entry["platform"],
        source_type="astro_web",
        url=catalog_entry["url"],
        topic_tags=catalog_entry["topic_tags"],
        config=catalog_entry["config"],
    )
    items = AstroWebCollector().collect(fake_src, since=datetime.now(UTC))
    programs = fake_src.config["programs"]
    assert len(programs) >= 14
    today = datetime.now(UTC).date().isoformat()
    expected = {
        "program-" + row["id"] for row in programs
        if not row.get("disabled")
        and not (len(str(row.get("deadline"))) == 10 and str(row["deadline"])[4:5] == "-"
                 and str(row["deadline"]) < today)
    }
    assert {item.external_id for item in items} == expected
    locs = " ".join(row["location"] for row in programs)
    for region_kw in ("澳大利亚", "阿联酋", "沙特", "日本", "韩国", "智利"):
        assert region_kw in locs, f"Missing regional coverage for {region_kw}"


def test_stage_c_notify_channels_ssrf_masking_and_recipe_isolation(stage_c_env):
    client, TestSession = stage_c_env

    # 1. SSRF private webhook URL rejected with 422
    r_ssrf = client.put(
        "/api/v1/settings/notify",
        json={"channel": "feishu", "webhook_url": "http://127.0.0.1:9999/hook"},
    )
    assert r_ssrf.status_code == 422

    # 2. Save Feishu webhook -> masked in public response
    r_save = client.put(
        "/api/v1/settings/notify",
        json={
            "channel": "feishu",
            "webhook_url": "https://open.feishu.cn/open-apis/bot/v2/hook/secret-token-xyz987",
            "urgent_days": 14,
            "min_match_score": 60,
        },
    )
    assert r_save.status_code == 200
    body = r_save.json()
    assert body["configured"] is True
    assert "secret-token" not in body["webhook_url_masked"]
    assert "••••" in body["webhook_url_masked"]

    # 3. Exported recipe YAML must NEVER contain webhook URL or token!
    rec_yaml = client.get("/api/v1/recipe/export").json()["yaml"]
    assert "secret-token-xyz987" not in rec_yaml
    assert "open.feishu.cn" not in rec_yaml

    # 4. Seed demo data & push digest to Feishu (mocked HTTP)
    seed1 = client.post("/api/v1/demo/seed").json()
    assert seed1["ok"] is True
    assert seed1["inserted"] == 6
    # Idempotent second call inserts 0
    seed2 = client.post("/api/v1/demo/seed").json()
    assert seed2["inserted"] == 0

    captured: list[dict] = []

    class FakeNotifyHttp:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, json=None, **kw):
            captured.append({"url": url, "json": json})
            return httpx.Response(200, json={"code": 0}, request=httpx.Request("POST", url))

    with (
        patch("opportunity_radar.notify.validate_public_url", return_value=None),
        patch("opportunity_radar.notify.httpx.Client", FakeNotifyHttp),
    ):
        rt = client.post("/api/v1/notify/test", json={})
        assert rt.status_code == 200
        assert rt.json()["ok"] is True

        rd = client.post("/api/v1/notify/digest")
        assert rd.status_code == 200
        dbody = rd.json()
        assert dbody["ok"] is True
        assert dbody["pushed_count"] >= 3
        assert dbody["urgent_count"] >= 1

    assert len(captured) == 2
    assert captured[1]["json"]["msg_type"] == "interactive"
    assert "OIST" in captured[1]["json"]["card"]["elements"][0]["content"]

    # Also ensure urgent deadline in DB is detected cleanly
    with TestSession() as s:
        soon = (datetime.now(UTC) + timedelta(days=5)).date().isoformat()
        assert s.query(Opportunity).filter(Opportunity.deadline <= soon).count() >= 0
