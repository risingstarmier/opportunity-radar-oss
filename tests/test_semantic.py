import json

import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from opportunity_radar import semantic
from opportunity_radar.db import Base
from opportunity_radar.models import Opportunity, Source
from opportunity_radar.search_engine import hybrid_search_opportunities
from opportunity_radar.search_index import initialize


@pytest.fixture
def corpus(monkeypatch):
    monkeypatch.delenv("SILICONFLOW_API_KEY", raising=False)
    monkeypatch.delenv("OPPORTUNITY_RADAR_SEMANTIC_DIR", raising=False)
    monkeypatch.setattr(semantic, "_state", {})
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    initialize(eng)
    semantic.initialize(eng)
    factory = sessionmaker(eng)
    with factory() as db:
        url = "https://example.org"
        db.add(
            Source(
                id=1, slug="fixture", name="fixture", source_type="rss", url=url, platform="test"
            )
        )
        db.flush()
        for i in range(1, 11):
            db.add(
                Opportunity(
                    id=i,
                    title="Campus Internship " + str(i),
                    source_id=1,
                    external_id=str(i),
                    location="北京" if i == 1 else "上海",
                    category="summer_intern",
                    url=url,
                    apply_url=url,
                    canonical_url=url,
                    user_note="private note",
                    summary="private summary",
                    deadline="2020-01-01" if i == 2 else "2099-01-01",
                )
            )
        db.commit()
    yield factory
    eng.dispose()


def test_cloud_opt_in_and_incremental_refresh(corpus, monkeypatch):
    calls = []

    def post(url, **kw):
        assert url == "https://api.siliconflow.cn/v1/embeddings" and not kw["follow_redirects"]
        assert kw["headers"]["Authorization"] == "Bearer sample"
        payload = kw["json"]
        assert payload["model"] == "BAAI/bge-m3" and "private" not in json.dumps(payload)
        calls.append(payload["input"])
        rows = [
            {"index": i, "embedding": [1, 0] + [0] * 1022} for i in range(len(payload["input"]))
        ]
        return httpx.Response(200, request=httpx.Request("POST", url), json={"data": rows[::-1]})

    monkeypatch.setattr(httpx, "post", post)
    assert semantic.refresh(corpus) == 0 and not calls
    with corpus() as db:
        with pytest.raises(ValueError):
            semantic.update(db, "cloud")
        public = semantic.update(db, "cloud", "sample")
        assert public["has_key"] and "sample" not in json.dumps(public)
    assert semantic.refresh(corpus) == 10
    assert semantic.refresh(corpus) == 0
    with corpus() as db:
        db.get(Opportunity, 2).title = "Updated"
        db.delete(db.get(Opportunity, 3))
        db.get(Opportunity, 4).user_note = "other"
        db.commit()
        assert db.scalar(text("SELECT COUNT(*) FROM radar_vectors")) == 8
    assert semantic.refresh(corpus) == 1 and calls[-1] == ["Updated"]
    with corpus() as db:
        assert not hybrid_search_opportunities(db, query="上海实习")["semantic"]
        assert len(calls) == 2
        assert hybrid_search_opportunities(db, query="校园工作")["semantic"]
        semantic.update(db, "cloud", clear=False)
        assert not semantic.update(db, "off", clear=True)["has_key"]
        assert not hybrid_search_opportunities(db, query="校园工作")["semantic"]
    assert len(calls) == 3


def test_vector_filters_and_fallback(corpus, monkeypatch):
    with corpus() as db:
        semantic.update(db, "cloud", "example")
        db.get(Opportunity, 4).user_status = "hidden"
        db.commit()

    def fake(mode, key, texts, query=False):
        from array import array

        return [array("f", [1, 0] if query or t.endswith(" 3") else [0, 1]) for t in texts]

    monkeypatch.setattr(semantic, "encode", fake)
    assert semantic.refresh(corpus) == 9
    with corpus() as db:

        def search(q, ids=None):
            return hybrid_search_opportunities(db, query=q, pool_ids=ids)

        assert search("完全不同的表达")["semantic_ids"] == [3]
        assert search("完全不同的表达", [1, 2, 4, 5, 6, 7, 8, 9, 10])["semantic_ids"] == []
        assert not search("北京 其他机遇")["semantic_ids"]

        def fail(*args, **kwargs):
            raise TimeoutError()

        monkeypatch.setattr(semantic, "encode", fail)
        r = search("Campus 未截止 上海实习")
        assert not r["semantic"] and {x["opp"].id for x in r["results"]} == {3, 5, 6, 7, 8, 9, 10}


@pytest.mark.parametrize(
    "title,category,kind,expected",
    [
        ("AI Engineer", "summer_intern", "internship", ""),
        ("Research Fellow", "phd", "other", ""),
        ("Summer Intern, Machine Learning Engineer", "summer_intern", "internship", "实习"),
        ("Postdoctoral Fellow", "phd", "other", "博士后"),
    ],
)
def test_imported_stage_conflicts(title, category, kind, expected):
    from opportunity_radar.search_policy import stage_kind

    assert stage_kind(title, category, kind) == expected


def test_key_check_does_not_enable_cloud(corpus, monkeypatch):
    from fastapi import HTTPException

    from opportunity_radar.api.main import SemanticSettings, semantic_test

    def success(mode, key, texts, *, query):
        assert (mode, key, texts, query) == ("cloud", "trial", ["Opportunity Radar"], True)
        return [[1]]

    monkeypatch.setattr(semantic, "encode", success)
    with corpus() as db:
        payload = SemanticSettings(mode="cloud", api_key="trial")
        assert semantic_test(payload, db) == {"ok": True}
        assert semantic.config(db) == ("off", "")

        def fail(*args, **kwargs):
            raise ValueError("trial")

        monkeypatch.setattr(semantic, "encode", fail)
        with pytest.raises(HTTPException) as exc:
            semantic_test(payload, db)
        assert "trial" not in exc.value.detail
        assert semantic.config(db) == ("off", "")
