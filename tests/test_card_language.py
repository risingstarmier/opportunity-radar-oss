from types import SimpleNamespace

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from opportunity_radar import translation
from opportunity_radar.card_language import display
from opportunity_radar.db import Base
from opportunity_radar.employment import build_employment_view
from opportunity_radar.models import Opportunity, Source


def record(**edits):
    values = {
        "title": "Dubbing Specialist (Freelance) — Studio",
        "summary": "公司：Studio | 部门：Engineering\n工作方式：Remote\nEnglish source body",
        "zh_title": "Dubbing Specialist",
        "zh_oneliner": "English source body",
        "category": "job",
        "institution": "Studio",
        "eligibility": "",
        "platform": "",
    }
    return SimpleNamespace(**(values | edits))


def test_local_summary_preserves_original_and_respects_existing_chinese():
    o = record()
    title, intro, kind, _ = display(o, ("误译", "机译摘要"))
    assert title == "配音专员（自由职业）"
    assert "工程" in intro and "远程" in intro and kind == "术语对照"
    assert o.title.endswith("— Studio") and o.summary.endswith("source body")
    assert display(record(zh_title="自定义标题", zh_oneliner="已有摘要"), None)[:2] == (
        "自定义标题",
        "已有摘要",
    )
    assert "全栈工程师" in display(record(title="Senior / Staff Fullstack Engineer"), None)[0]
    assert (
        "顶夸克物理"
        in display(record(title="20th International Workshop on top quark physics"), None)[0]
    )
    assert "产品研发工程师" in display(record(title="Product Engineer"), None)[0]
    assert translation.checked("Deadline 2027", "截止于2029年") == ""
    assert translation.checked("Bilingual event", "未完成未完成未完成") == ""
    assert display(record(title="Other unexplained title"), None)[0] == "Other unexplained title"


def test_offline_cache_is_incremental_and_invalidated(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as db:
        assert translation.cached(db) == {}
        db.add(
            Source(
                id=1, name="Official", slug="official", source_type="rss", url="https://example.org"
            )
        )
        db.add(
            Opportunity(
                id=1,
                source_id=1,
                title="Unusual topic",
                url="https://example.org/1",
                apply_url="https://example.org/1",
                canonical_url="https://example.org/1",
                external_id="1",
                summary="An example sentence for the translator.",
            )
        )
        db.commit()
    translation.initialize(engine)
    monkeypatch.setattr(
        translation,
        "model",
        lambda folder: SimpleNamespace(translate=lambda texts: ["中文结果"] * len(texts)),
    )
    assert translation.refresh(factory, None) == 1
    assert translation.refresh(factory, None) == 0
    with factory() as db:
        assert translation.cached(db)[1] == ("中文结果", "中文结果")
        db.execute(text("UPDATE opportunities SET summary='Changed' WHERE id=1"))
        db.commit()
        assert not translation.cached(db)
    assert translation.refresh(factory, None) == 1
    with factory() as db:
        db.execute(text("DELETE FROM opportunities WHERE id=1"))
        assert not translation.cached(db)


def test_extraction_cache_does_not_freeze_job_fields():
    o = record(summary="Remote")
    a = build_employment_view(o)
    a["work_mode"] = "mutation"
    assert build_employment_view(o)["work_mode"] == "远程"
    o.summary = "No remote work. On-site."
    assert build_employment_view(o)["work_mode"] != "远程"


def test_excerpt_prefers_role_and_preserves_technical_terms():
    sentence = "You will design and build interfaces with React."
    assert translation.excerpt("Our company is changing the world. " + sentence) == sentence
    assert translation.checked(sentence, "你将负责设计和开发界面。") == ""
    assert translation.checked(sentence, "你将使用 React 设计和开发界面。")
    assert translation.excerpt("A long fragment clipped by the source") == ""


def test_incomplete_model_response_does_not_cause_repeat_requests():
    from opportunity_radar.enrichment import enrich_opportunities
    from opportunity_radar.llm import LLMResponse

    calls = []

    def chat(*args, **kwargs):
        calls.append(1)
        return LLMResponse(
            content='{"items":[{"id":1,"category":"job","zh_title":"Product Engineer"}]}',
            model="mock",
            latency_ms=1,
        )

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as db:
        url = "https://example.org/"
        db.add(Source(id=1, name="Official", slug="official", source_type="rss", url=url))
        db.add(
            Opportunity(
                id=1,
                source_id=1,
                title="Product Engineer",
                url=url,
                apply_url=url,
                canonical_url=url,
                external_id="1",
                category="job",
                location="London",
                summary="Product team",
            )
        )
        db.commit()
        client = SimpleNamespace(chat=chat)
        assert enrich_opportunities(db, client_override=client)["enriched"] == 1
        row = db.get(Opportunity, 1)
        assert not row.zh_title and display(row, None)[0] == "产品研发工程师"
        assert enrich_opportunities(db, client_override=client)["skipped_cached"] == 1
        assert len(calls) == 1
        assert enrich_opportunities(db, client_override=client, force=True)["enriched"] == 1
        assert len(calls) == 2
