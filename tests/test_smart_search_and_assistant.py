from __future__ import annotations

from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from opportunity_radar.api.main import app
from opportunity_radar.assistant import chat_with_assistant
from opportunity_radar.db import Base, get_db
from opportunity_radar.llm import LLMClient, LLMResponse
from opportunity_radar.models import Opportunity, Source
from opportunity_radar.search_engine import (
    hybrid_search_opportunities,
    normalize_spoken_query,
    smart_search_opportunities,
)
from opportunity_radar.settings import LLM_PROVIDERS, update_llm_settings, update_profile


class RecordingFakeLLM:
    def __init__(self, reply_text: str) -> None:
        self.reply_text = reply_text
        self.calls: list[list[dict[str, str]]] = []

    def chat(self, messages, **_kwargs):
        self.calls.append(messages)
        return LLMResponse(content=self.reply_text, model="deepseek-chat", latency_ms=25)


@pytest.fixture()
def rich_env():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with TestingSession() as db:
        src = Source(
            slug="global-src",
            name="Global Official Feed",
            platform="Official",
            source_type="rss",
            url="https://example.org/feed.xml",
            enabled=True,
            lifecycle_status="ACTIVE",
        )
        db.add(src)
        db.flush()

        seed_items = [
            # 5 diverse French items (mirroring the user's real database!)
            Opportunity(
                source_id=src.id,
                external_id="fr-1",
                url="https://example.org/fr1",
                canonical_url="https://example.org/fr1",
                apply_url="https://example.org/fr1",
                title="PhD Fellowship in Multi-Messenger Astrophysics at IAP Paris",
                zh_title="巴黎天体物理研究所 · 多信使天体物理全奖博士",
                institution="IAP / Sorbonne University",
                location="法国 · 巴黎",
                category="phd",
                subfield="astro-ph.HE",
                subfield_label="高能天体物理",
                funding="全额奖学金 + 每月 2100 欧元津贴",
                funding_tier="full",
                deadline="2099-05-20",
                active=True,
            ),
            Opportunity(
                source_id=src.id,
                external_id="fr-2",
                url="https://example.org/fr2",
                canonical_url="https://example.org/fr2",
                apply_url="https://example.org/fr2",
                title="CNRS Postdoctoral Position in Cosmology",
                zh_title="法国国家科学研究中心 · 宇宙学博士后",
                institution="CNRS",
                location="France · Saclay",
                category="job",
                subfield="astro-ph.CO",
                subfield_label="宇宙学与非星系天体物理",
                funding="带薪年薪 45000 欧元",
                funding_tier="salary",
                deadline="2099-06-15",
                active=True,
            ),
            Opportunity(
                source_id=src.id,
                external_id="fr-3",
                url="https://example.org/fr3",
                canonical_url="https://example.org/fr3",
                apply_url="https://example.org/fr3",
                title="Inria Summer Research Internship in Machine Learning",
                zh_title="Inria 法国国家信息与自动化研究所 · 机器学习暑研",
                institution="Inria",
                location="Grenoble, France",
                category="summer_intern",
                subfield="cs.LG",
                subfield_label="机器学习",
                funding="每月实习津贴 + 差旅补助",
                funding_tier="salary",
                deadline="2099-04-10",
                active=True,
            ),
            Opportunity(
                source_id=src.id,
                external_id="fr-4",
                url="https://example.org/fr4",
                canonical_url="https://example.org/fr4",
                apply_url="https://example.org/fr4",
                title=" Marseilles Exoplanet Summer Workshop 2099",
                zh_title="马赛系外行星国际暑期研讨会",
                institution="LAM Marseille",
                location="法国 · 马赛",
                category="conference",
                subfield="astro-ph.EP",
                subfield_label="地球与行星天体物理",
                funding="提供学生差旅资助",
                funding_tier="travel",
                deadline="2099-03-30",
                active=True,
            ),
            Opportunity(
                source_id=src.id,
                external_id="fr-5",
                url="https://example.org/fr5",
                canonical_url="https://example.org/fr5",
                apply_url="https://example.org/fr5",
                title="PSL University Master Fellowship in Physics",
                zh_title="巴黎文理研究大学 · 物理学全奖硕士",
                institution="PSL University",
                location="Paris",
                category="master",
                subfield="quant-ph",
                subfield_label="量子物理",
                funding="免学费 + 每年 12000 欧元生活奖学金",
                funding_tier="full",
                deadline="2099-03-15",
                active=True,
            ),
            # Other countries & edge cases
            Opportunity(
                source_id=src.id,
                external_id="de-1",
                url="https://example.org/de1",
                canonical_url="https://example.org/de1",
                apply_url="https://example.org/de1",
                title="IMPRS PhD Positions in Astronomy at Max Planck Garching",
                zh_title="马普天体物理所 · IMPRS 全奖博士",
                institution="Max Planck Institute for Astrophysics",
                location="德国 · 加兴",
                category="phd",
                subfield="astro-ph.GA",
                subfield_label="星系天体物理",
                funding="全额资助工作合同",
                funding_tier="full",
                deadline="2099-11-01",
                active=True,
            ),
            Opportunity(
                source_id=src.id,
                external_id="uk-1",
                url="https://example.org/uk1",
                canonical_url="https://example.org/uk1",
                apply_url="https://example.org/uk1",
                title="Oxford DPhil Studentship in Astrophysics",
                zh_title="牛津大学 · 天体物理全奖博士",
                institution="University of Oxford",
                location="英国 · 牛津",
                category="phd",
                subfield="astro-ph.CO",
                subfield_label="宇宙学与非星系天体物理",
                funding="全奖免学费 + UKRI 生活费",
                funding_tier="full",
                deadline="2099-01-20",
                active=True,
            ),
            Opportunity(
                source_id=src.id,
                external_id="jp-1",
                url="https://example.org/jp1",
                canonical_url="https://example.org/jp1",
                apply_url="https://example.org/jp1",
                title="OIST Research Internship Program in Okinawa (English working language)",
                zh_title="冲绳科学技术大学院大学 OIST · 全英文带薪暑研",
                institution="OIST",
                location="日本 · 冲绳",
                category="summer_intern",
                subfield="astro-ph.IM",
                subfield_label="天文仪器与方法",
                funding="包往返机票 + 免费住宿 + 每日津贴",
                funding_tier="full",
                eligibility="本科及硕士在读，全英文环境，无需日语成绩",
                deadline="2099-04-15",
                active=True,
            ),
            Opportunity(
                source_id=src.id,
                external_id="jp-tsukuba",
                url="https://example.org/tsukuba",
                canonical_url="https://example.org/tsukuba",
                apply_url="https://example.org/tsukuba",
                title="Tsukuba Self-Funded Summer School in Material Mail Detail",
                zh_title="筑波大学 · 自费暑期课程",
                institution="University of Tsukuba",
                location="Japan · Tsukuba",
                category="summer_intern",
                funding="自费项目，无奖学金资助",
                funding_tier="self_funded",
                deadline="2020-01-01",  # Expired!
                active=True,
            ),
            # Inactive & irrelevant rows (must NEVER appear in search or mobile snapshots!)
            Opportunity(
                source_id=src.id,
                external_id="dup-inactive",
                url="https://example.org/fr-dup",
                canonical_url="https://example.org/fr-dup",
                apply_url="https://example.org/fr-dup",
                title="Inactive Duplicate France Item",
                location="法国 · 巴黎",
                active=False,
            ),
            Opportunity(
                source_id=src.id,
                external_id="junk-irrel",
                url="https://example.org/junk",
                canonical_url="https://example.org/junk",
                apply_url="https://example.org/junk",
                title="Campus Shuttle Bus Schedule France",
                location="法国 · 巴黎",
                fit_label="irrelevant",
                active=True,
            ),
        ]
        db.add_all(seed_items)
        db.commit()

    def _override_db():
        with TestingSession() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    try:
        with TestClient(app) as client:
            yield client, TestingSession
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_spoken_french_voice_query_never_slices_cjk_and_recalls_all_five(rich_env):
    """Exact regression test for the user's real voice failure: '呃，帮我找一下法国的项目'."""
    client, TestingSession = rich_env

    parsed = normalize_spoken_query("呃，帮我找一下法国的项目。")
    assert parsed["cleaned"] == "法国"
    assert [c["label"] for c in parsed["clauses"]] == ["法国"]

    with TestingSession() as db:
        hybrid = hybrid_search_opportunities(db, query="呃，帮我找一下法国的项目")
        matched_ext_ids = {r["opp"].external_id for r in hybrid["results"]}
        assert matched_ext_ids == {"fr-1", "fr-2", "fr-3", "fr-4", "fr-5"}

        # Assistant must see all 5 French opportunities as DIRECT_HIT=YES in <top_opportunities>
        fake_llm = RecordingFakeLLM(
            "为你找到库里全部 5 条法国机会：[#1] 巴黎天体物理博士、[#2] CNRS 博后、[#3] Inria 暑研、[#4] 马赛研讨会、[#5] PSL 硕士。\n"
            "[[VOICE: 我在库里为你找到了五条法国项目，涵盖巴黎全奖硕博、CNRS博后和Inria带薪暑研。]]"
        )
        res = chat_with_assistant(db, message="呃，帮我找一下法国的项目", client_override=fake_llm)
        prompt_sent = fake_llm.calls[-1][-1]["content"]
        assert "直接命中 5 条" in prompt_sent
        assert prompt_sent.count("DIRECT_HIT=YES") == 5
        assert "[[VOICE:" not in res["reply"]
        assert "五条法国项目" in res["voice_script"]
        assert len(res["citations"]) == 5
        assert any(a["type"] == "filter_board" for a in res["actions"])

    # API /api/v1/search/smart in local hybrid mode (without API key)
    api_res = client.post("/api/v1/search/smart", json={"query": "呃，帮我找一下法国的项目"}).json()
    assert api_res["ok"] is True
    assert api_res["cleaned_query"] == "法国"
    assert len(api_res["matched_ids"]) == 5


def test_bilingual_geo_hierarchy_exclusions_word_boundaries_and_open_only(rich_env):
    _client, TestingSession = rich_env

    with TestingSession() as db:
        # 1. "欧洲 全奖 博士" -> matches France (fr-1), Germany (de-1), UK (uk-1) PhDs; excludes postdoc/intern/master
        eu_phd = hybrid_search_opportunities(db, query="欧洲 全奖 博士")
        assert {r["opp"].external_id for r in eu_phd["results"]} == {"fr-1", "de-1", "uk-1"}

        # 2. Negative exclusion: "欧洲全奖博士 不含英国" -> drops uk-1, keeps fr-1 and de-1
        no_uk = hybrid_search_opportunities(db, query="欧洲全奖博士 不含英国")
        assert {r["opp"].external_id for r in no_uk["results"]} == {"fr-1", "de-1"}

        # 3. Guard against false-positive negation: "不需要日语的日本暑研" MUST NOT exclude Japan!
        jp_res = hybrid_search_opportunities(db, query="不需要日语的日本暑研 不要自费 未截止")
        assert {r["opp"].external_id for r in jp_res["results"]} == {"jp-1"}

        # 4. Short ASCII word-boundary guard: "UK" must NOT match "Tsukuba", "AI" must NOT match "mail"/"detail"
        uk_only = hybrid_search_opportunities(db, query="UK")
        assert {r["opp"].external_id for r in uk_only["results"]} == {"uk-1"}
        ai_only = hybrid_search_opportunities(db, query="AI")
        assert "jp-tsukuba" not in {r["opp"].external_id for r in ai_only["results"]}


def test_ai_semantic_search_reranking_and_cache(rich_env):
    _client, TestingSession = rich_env
    with TestingSession() as db:
        first = db.query(Opportunity).filter_by(external_id="jp-1").one()
        fake_json = (
            '{"interpreted_tags": ["日本", "免日语", "包机票暑研"], '
            f'"matched_ids": [{first.id}], '
            f'"reasons": {{"{first.id}": "全英文免日语且包往返机票"}}, '
            '"summary": "为你筛出 1 条全英文免日语且包往返机票的日本冲绳 OIST 暑研。", '
            '"discover_goal": "日本 全英文 本科暑研"}'
        )
        fake_llm = RecordingFakeLLM(fake_json)
        out = smart_search_opportunities(
            db,
            query="有没有不需要日语还包机票的日本暑研",
            client_override=fake_llm,
        )
        assert out["mode"] == "ai_semantic"
        assert out["matched_ids"] == [first.id]
        assert out["reasons_by_id"][str(first.id)] == "全英文免日语且包往返机票"
        assert out["suggest_discover_goal"] == "日本 全英文 本科暑研"


def test_multi_turn_continuity_preserves_history_without_leaking_private_notes(rich_env):
    _client, TestingSession = rich_env
    with TestingSession() as db:
        fr1 = db.query(Opportunity).filter_by(external_id="fr-1").one()
        fr1.user_note = "绝密私人导师套磁备忘录"
        db.commit()
        update_profile(db, {"background_brief": "绝密GPA2.9背景", "share_personal_context": False})

        # Turn 1 (share_personal_context=False): ask about France
        llm1 = RecordingFakeLLM(f"首选推荐 [#{fr1.id}] 巴黎天体物理全奖博士。")
        chat_with_assistant(db, message="帮我找法国的博士项目", client_override=llm1)

        # Turn 2 (share_personal_context=False): follow-up question "第一个项目给多少钱？"
        # MUST receive Turn 1 in messages history AND keep fr1 pinned, while leaking ZERO private notes!
        llm2 = RecordingFakeLLM(f"[#{fr1.id}] 提供全额奖学金及每月 2100 欧元津贴。")
        chat_with_assistant(db, message="第一个项目给多少钱？", client_override=llm2)

        sent_msgs_2 = llm2.calls[-1]
        roles_2 = [m["role"] for m in sent_msgs_2]
        assert roles_2 == ["system", "user", "assistant", "user"]
        assert "帮我找法国的博士项目" in sent_msgs_2[1]["content"]
        full_dump_2 = str(sent_msgs_2)
        assert "绝密私人导师套磁备忘录" not in full_dump_2
        assert "绝密GPA2.9背景" not in full_dump_2

        # Turn 3: Temporarily enable share_personal_context=True, then turn it OFF in Turn 4
        update_profile(db, {"share_personal_context": True})
        llm3 = RecordingFakeLLM("看到你的备注是：绝密私人导师套磁备忘录")
        chat_with_assistant(db, message="看看我的备注", client_override=llm3)
        assert "绝密私人导师套磁备忘录" in str(llm3.calls[-1])

        update_profile(db, {"share_personal_context": False})
        llm4 = RecordingFakeLLM("好的")
        chat_with_assistant(db, message="继续看瑞士项目", client_override=llm4)
        # Turn 3 (recorded while share=True) MUST be withheld when share is turned back to False!
        assert "绝密私人导师套磁备忘录" not in str(llm4.calls[-1])
        assert "绝密GPA2.9背景" not in str(llm4.calls[-1])


def test_ollama_loopback_bypasses_system_proxy_and_deepseek_default_model():
    assert LLM_PROVIDERS["deepseek"]["default_model"] == "deepseek-chat"

    with patch("opportunity_radar.llm.httpx.Client") as mock_http:
        post = mock_http.return_value.__enter__.return_value.post
        post.return_value = httpx.Response(
            200,
            json={"choices": [{"message": {"content": "pong"}}]},
            request=httpx.Request("POST", "http://127.0.0.1:11434/v1/chat/completions"),
        )
        local_client = LLMClient(base_url="http://127.0.0.1:11434/v1", api_key="ollama", model="qwen3:8b")
        local_client.chat([{"role": "user", "content": "ping"}])
        assert mock_http.call_args.kwargs["trust_env"] is False

    with patch("opportunity_radar.llm.httpx.Client") as mock_cloud:
        post = mock_cloud.return_value.__enter__.return_value.post
        post.return_value = httpx.Response(
            200,
            json={"choices": [{"message": {"content": "pong"}}]},
            request=httpx.Request("POST", "https://api.deepseek.com/v1/chat/completions"),
        )
        cloud_client = LLMClient(base_url="https://api.deepseek.com/v1", api_key="sk-test", model="deepseek-chat")
        cloud_client.chat([{"role": "user", "content": "ping"}])
        assert mock_cloud.call_args.kwargs["trust_env"] is True


def test_mobile_snapshot_excludes_inactive_and_irrelevant_and_adversarial_queries_safe(rich_env):
    client, TestingSession = rich_env

    snap = client.get("/api/v1/mobile/snapshot.json").json()
    titles = [it["title"] for it in snap["items"]]
    assert not any("Inactive Duplicate" in t for t in titles)
    assert not any("Shuttle Bus" in t for t in titles)
    assert len(snap["items"]) == 9

    # Adversarial / malformed / XSS / SQLi / emoji queries never crash search or CLI/MCP
    nasty_queries = [
        "   ",
        "呃，嗯，啊？？？",
        "' OR 1=1 -- <script>alert(1)</script>",
        "🚀🌌 法国 + 瑞士 / (astro-ph.CO) [全奖] -自费",
        "a" * 380,
    ]
    with TestingSession() as db:
        update_llm_settings(db, {"clear_api_key": True})
    for q in nasty_queries:
        if q.strip():
            r = client.post("/api/v1/search/smart", json={"query": q})
            assert r.status_code == 200
            assert r.json()["ok"] is True
