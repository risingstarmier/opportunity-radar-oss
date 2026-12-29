from __future__ import annotations

import base64
import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from opportunity_radar.advisor import compute_profile_match
from opportunity_radar.api.main import app
from opportunity_radar.assistant import chat_with_assistant, generate_voice_briefing_script
from opportunity_radar.db import Base, get_db
from opportunity_radar.deep_crawl import deep_enrich_single_opportunity, extract_detail_text
from opportunity_radar.llm import LLMClient, LLMResponse
from opportunity_radar.models import Opportunity, Source


@pytest.fixture()
def stage_a_env(tmp_path: Path):
    db_file = tmp_path / "stage_a.db"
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


class FakeLLM(LLMClient):
    def __init__(self, reply_text: str) -> None:
        self.reply_text = reply_text

    def chat(self, messages, *, json_mode=False, temperature=0.15, max_tokens=4096):
        return LLMResponse(content=self.reply_text, model="fake-2026", latency_ms=12)


def test_live_models_endpoint_filters_and_prevents_key_leak(stage_a_env):
    client, _ = stage_a_env
    client.put("/api/v1/settings/llm", json={"provider": "deepseek", "api_key": "sk-LIVE-DS-9999"})

    class FakeModelClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, **kw):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"id": "deepseek-chat"},
                        {"id": "deepseek-reasoner"},
                        {"id": "BAAI/bge-m3-embedding"},
                        {"id": "FunAudioLLM/CosyVoice2-0.5B"},
                    ]
                },
                request=httpx.Request("GET", url),
            )

    # 1. Official host succeeds and filters out embedding/TTS models
    with patch("opportunity_radar.llm.httpx.Client", FakeModelClient):
        r = client.post("/api/v1/settings/llm/models", json={"provider": "deepseek"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert "deepseek-chat" in body["models"]
    assert "deepseek-reasoner" in body["models"]
    assert not any("embedding" in m or "CosyVoice" in m for m in body["models"])

    # 2. Arbitrary base_url refuses to reuse DeepSeek key
    r_bad = client.post(
        "/api/v1/settings/llm/models",
        json={"base_url": "https://attacker.example/v1"},
    )
    assert r_bad.status_code == 200
    assert r_bad.json()["ok"] is False


def test_voice_settings_tts_and_asr(stage_a_env):
    client, _ = stage_a_env
    # Without key, TTS returns clean 422
    r0 = client.post("/api/v1/voice/tts", json={"text": "测试播报"})
    assert r0.status_code == 422

    # Save SiliconFlow voice key
    r_upd = client.put(
        "/api/v1/settings/voice",
        json={
            "provider": "siliconflow",
            "api_key": "sk-SF-VOICE-8888",
            "tts_voice": "FunAudioLLM/CosyVoice2-0.5B:claire",
            "speed": 1.1,
        },
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["has_cloud_voice"] is True
    assert "••••8888" in r_upd.json()["api_key_masked"]

    class FakeVoiceHttp:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, **kw):
            if url.endswith("/audio/speech"):
                return httpx.Response(
                    200,
                    content=b"ID3FAKE_MP3_BYTES",
                    headers={"content-type": "audio/mpeg"},
                    request=httpx.Request("POST", url),
                )
            return httpx.Response(
                200,
                json={"text": "帮我找欧洲全奖博士"},
                request=httpx.Request("POST", url),
            )

    with patch("opportunity_radar.voice.httpx.Client", FakeVoiceHttp):
        r_tts = client.post("/api/v1/voice/tts", json={"text": "你好机会雷达"})
        assert r_tts.status_code == 200
        assert r_tts.content == b"ID3FAKE_MP3_BYTES"

        b64 = base64.b64encode(b"FAKE_WEBM_AUDIO_BYTES_123456").decode()
        r_asr = client.post("/api/v1/voice/asr", json={"audio_base64": b64})
        assert r_asr.status_code == 200
        assert r_asr.json()["text"] == "帮我找欧洲全奖博士"


def test_two_stage_deep_crawl_and_re_enrich(stage_a_env):
    _client, TestSession = stage_a_env
    html = """
    <html><body>
      <nav>Home About Contact</nav>
      <main>
        <h1>Edinburgh Astrophysics PhD Studentship</h1>
        <p>Welcome to our department website overview with general background information.</p>
        <p>Funding: Full tuition waiver plus annual stipend of £21,000 for 3.5 years, open to international applicants.</p>
        <p>Application deadline: 2027-01-20. Minimum GPA 3.0/4.0, gap year graduates welcome.</p>
      </main>
    </body></html>
    """
    extracted = extract_detail_text(html)
    assert "£21,000" in extracted
    assert "2027-01-20" in extracted

    with TestSession() as s:
        src = Source(slug="ed-src", name="Ed", source_type="rss", url="https://ed.ac.uk/rss")
        s.add(src)
        s.flush()
        opp = Opportunity(
            source_id=src.id,
            external_id="ed-1",
            url="https://ed.ac.uk/phd",
            canonical_url="https://ed.ac.uk/phd",
            apply_url="https://ed.ac.uk/phd",
            title="Edinburgh PhD",
            summary="Short listing snippet",
            active=True,
        )
        s.add(opp)
        s.commit()
        oid = opp.id

        fake_resp = httpx.Response(
            200,
            text=html,
            headers={"content-type": "text/html; charset=utf-8"},
            request=httpx.Request("GET", "https://ed.ac.uk/phd"),
        )
        fake_llm = FakeLLM(
            json.dumps(
                {
                    "items": [
                        {
                            "id": oid,
                            "region_excluded": False,
                            "category": "phd",
                            "zh_title": "爱丁堡大学 · 天体物理全奖博士",
                            "zh_oneliner": "免学费+每年2.1万英镑生活费，国际生与Gap友好",
                            "institution": "爱丁堡大学",
                            "location": "英国 · 爱丁堡",
                            "deadline": "2027-01-20",
                            "funding_tier": "full",
                            "funding": "全额学费免除 + 年津贴 £21,000（3.5年）",
                            "eligibility": "GPA≥3.0，国际生及Gap毕业生可申",
                            "stage_tags": ["gap_bachelor", "master"],
                            "red_flags": [],
                            "fit_label": "high",
                            "fit_score": 9.4,
                            "fit_reason": "全奖且明确欢迎Gap年国际生",
                            "evidence_quote": "Full tuition waiver plus annual stipend of £21,000",
                            "action_checklist": ["准备成绩单与两封推荐信"],
                        }
                    ]
                },
                ensure_ascii=False,
            )
        )
        with patch("opportunity_radar.deep_crawl.fetch_url", return_value=fake_resp):
            res = deep_enrich_single_opportunity(s, oid, force=True, client_override=fake_llm)
        assert res["ok"] is True
        assert res["detail_fetched"] is True
        assert res["enriched"] == 1
        refreshed = s.get(Opportunity, oid)
        assert refreshed.funding_tier == "full"
        assert "£21,000" in refreshed.detail_text
        assert "£21,000" in refreshed.evidence_quote


def test_memory_learning_forgetting_and_assistant_chat(stage_a_env):
    client, TestSession = stage_a_env
    with TestSession() as s:
        src = Source(slug="mem-src", name="Mem", platform="INSPIRE", source_type="rss", url="https://example.org/r")
        s.add(src)
        s.flush()
        o_saved = Opportunity(
            source_id=src.id,
            external_id="m1",
            url="https://example.org/m1",
            canonical_url="https://example.org/m1",
            apply_url="https://example.org/m1",
            title="Cosmology PhD Fellowship",
            zh_title="海德堡大学 · 宇宙学全奖博士",
            institution="海德堡大学",
            location="德国 · 海德堡",
            funding="全额奖学金",
            funding_tier="full",
            deadline="2027-02-15",
            user_status="saved",
            tags=["cosmology", "full"],
            active=True,
        )
        o_expired = Opportunity(
            source_id=src.id,
            external_id="m2",
            url="https://example.org/m2",
            canonical_url="https://example.org/m2",
            apply_url="https://example.org/m2",
            title="Old 2025 Summer School",
            deadline="2025-01-10",
            user_status="new",
            active=True,
        )
        s.add_all([o_saved, o_expired])
        s.commit()
        saved_id = o_saved.id

    # Rebuild memory learns preferences & detects 1 expired item
    mem = client.post("/api/v1/memory/rebuild").json()
    assert mem["tracked_count"] == 1
    assert mem["expired_count"] == 1
    assert "德国" in mem["preferred_regions"]

    # Manual note persists
    mem2 = client.put("/api/v1/memory", json={"add_note": "雅思 6.5，优先免 GRE"}).json()
    assert "雅思 6.5，优先免 GRE" in mem2["assistant_notes"]

    # Score boost from memory
    with TestSession() as s:
        opp = s.get(Opportunity, saved_id)
        sc_plain, _ = compute_profile_match(opp, {"user_stage": "any", "target_funding": "any"})
        sc_mem, _ = compute_profile_match(opp, {"user_stage": "any", "target_funding": "any"}, memory=mem2)
        assert sc_mem >= sc_plain

    # Archive expired archives ONLY expired untracked item, preserves saved item
    arch = client.post("/api/v1/memory/archive-expired").json()
    assert arch["archived"] == 1

    # Assistant local fallback + AI grounded mode + voice briefing script
    r_fb = client.post("/api/v1/assistant/chat", json={"message": "德国有哪些全奖？"})
    assert r_fb.status_code == 200
    assert r_fb.json()["mode"] == "local_fallback"
    assert len(r_fb.json()["citations"]) == 1

    with TestSession() as s:
        fake_chat = FakeLLM(
            json.dumps(
                {
                    "reply": f"优先看 [#{saved_id}] 海德堡大学宇宙学全奖博士，全额资助且截止日充裕。",
                    "cited_ids": [saved_id],
                    "voice_script": "优先推荐海德堡大学宇宙学全奖博士，待遇明确，建议这周准备材料。",
                    "memory_suggestion": "偏爱德国全奖宇宙学",
                },
                ensure_ascii=False,
            )
        )
        ai_res = chat_with_assistant(s, message="帮我挑最合适的", client_override=fake_chat)
        assert ai_res["mode"] == "ai"
        assert ai_res["citations"][0]["id"] == saved_id
        assert ai_res["memory_suggestion"] == "偏爱德国全奖宇宙学"

        brief = generate_voice_briefing_script(s, client_override=FakeLLM("早上好，今天为你挑出一条德国海德堡宇宙学全奖博士，全额资助且截止时间充裕，建议本周优先联系导师。"))
        assert brief["mode"] == "ai"
        assert "海德堡" in brief["script"]

    hist = client.get("/api/v1/assistant/history").json()["messages"]
    assert len(hist) >= 4
    client.delete("/api/v1/assistant/history")
    assert client.get("/api/v1/assistant/history").json()["messages"] == []
