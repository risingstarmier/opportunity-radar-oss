import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from opportunity_radar.db import Base
from opportunity_radar.models import Opportunity, Source
from opportunity_radar.search_engine import hybrid_search_opportunities, smart_search_opportunities
from opportunity_radar.search_index import initialize

DATA = json.loads(Path(__file__).with_name("search_cases.json").read_text(encoding="utf8"))
QUERY = DATA["cases"][0][0]


@pytest.fixture(params=["scan", "sqlite_fts5"])
def db(request):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            Source(
                id=1,
                slug="sample",
                name="Example",
                source_type="rss",
                platform="test",
                url="https://example.org",
                enabled=True,
                lifecycle_status="ACTIVE",
            )
        )
        for i, (title, location, funding, deadline, category, tier, *work) in enumerate(
            DATA["items"], 1
        ):
            url = f"https://example.org/{i}"
            session.add(
                Opportunity(
                    id=i,
                    source_id=1,
                    external_id=str(i),
                    url=url,
                    canonical_url=url,
                    apply_url=url,
                    title=title,
                    institution="Test",
                    location=location,
                    funding=funding,
                    deadline=deadline or None,
                    category=category,
                    funding_tier=tier,
                    active=True,
                    employment_meta={"work_mode": work[0]} if work else {},
                )
            )
        session.commit()
        session.info["engine"] = request.param
        if request.param == "sqlite_fts5":
            assert initialize(engine)
        yield session


@pytest.mark.parametrize("query,expected", DATA["cases"])
def test_search(db, query, expected):
    result = hybrid_search_opportunities(db, query=query)
    assert result["engine"] == db.info["engine"]
    assert sorted(x["opp"].id for x in result["results"]) == expected


def test_model_cannot_restore_ineligible_items(db):
    calls = []

    def chat(messages, **kwargs):
        calls.append(messages[-1]["content"])
        return SimpleNamespace(content='{"matched_ids":[5,6,3,4,2,1,1,999]}')

    result = smart_search_opportunities(db, query=QUERY, client_override=SimpleNamespace(chat=chat))
    assert result["mode"] == "ai_semantic"
    assert result["matched_ids"] == [1]
    assert "id=5 |" not in calls[0]
    assert "id=2 |" not in calls[0]


@pytest.mark.parametrize(
    "query, expected",
    [
        ("上海 AI 实习", [7, 10]),
        ("远程", [7, 11]),
        ("上海 实习 不要远程", [10]),
        ("部分资助博士", [2]),
        ("博士后", [4]),
    ],
)
def test_model_cannot_bypass_filters(db, query, expected):
    def chat(*args, **kwargs):
        return SimpleNamespace(content=json.dumps({"matched_ids": list(range(1, 14))}))

    result = smart_search_opportunities(db, query=query, client_override=SimpleNamespace(chat=chat))
    assert result["mode"] == "ai_semantic"
    assert result["matched_ids"] == expected


def test_missing_evidence_never_becomes_full_funding(db):
    for funding in [
        "Stipend",
        "Tuition waiver",
        "Full-time",
        "Partial scholarship",
        "Not fully funded",
        "无奖学金",
        "",
    ]:
        db.get(Opportunity, 1).funding = funding
        assert hybrid_search_opportunities(db, query=QUERY)["results"] == []


def test_semantic_recheck_at_response_time(db):
    def chat(*args, **kwargs):
        db.get(Opportunity, 1).deadline = "2020-01-01"
        return SimpleNamespace(content='{"matched_ids":[1]}')

    result = smart_search_opportunities(db, query=QUERY, client_override=SimpleNamespace(chat=chat))
    assert result["mode"] == "ai_semantic"
    assert result["matched_ids"] == []


def test_incremental_changes_and_rollback(db):
    def ids(q):
        return {x["opp"].id for x in hybrid_search_opportunities(db, query=q)["results"]}

    assert ids("星云") == set()
    db.get(Opportunity, 7).user_note = "星云"
    db.get(Opportunity, 7).location = "杭州"
    assert ids("星云") == {7}
    assert ids("上海远程实习") == set()
    db.rollback()
    assert ids("星云") == set()
    assert ids("上海远程实习") == {7}
    db.get(Opportunity, 7).employment_meta = {"work_mode": "Hybrid", "salary": "月薪面议"}
    db.commit()
    assert ids("上海混合办公") == {7}
    assert ids("月薪面议") == {7}
    db.get(Opportunity, 7).user_status = "hidden"
    db.commit()
    assert not ids("月薪面议")
    db.get(Opportunity, 7).user_status = "new"
    db.get(Source, 1).enabled = False
    db.commit()
    assert not ids("月薪面议")
    db.get(Source, 1).enabled = True
    db.commit()
    assert ids("月薪面议") == {7}
    db.delete(db.get(Opportunity, 7))
    db.commit()
    assert not ids("月薪面议")
    if db.info["engine"] == "sqlite_fts5":
        sql = db.connection().exec_driver_sql
        for table, key in [("fts", "rowid"), ("facets", "id"), ("dates", "id")]:
            assert sql(f"SELECT count(*) FROM radar_{table} WHERE {key}=7").scalar() == 0


def test_index_queue(db):
    assert initialize(db.get_bind())
    sql = db.connection().exec_driver_sql
    db.get(Opportunity, 1).heat_score = 42
    db.flush()
    assert sql("SELECT count(*) FROM radar_dirty").scalar() == 0
    db.add(
        Opportunity(
            source_id=1,
            title="星云研究",
            url="https://example.org/new",
            canonical_url="https://example.org/new",
            apply_url="https://example.org/new",
            category="job",
            location="北京",
        )
    )
    db.flush()
    new_id = len(DATA["items"]) + 1
    db.get(Opportunity, new_id).title = "星云观测"
    db.commit()
    assert db.connection().exec_driver_sql("SELECT id FROM radar_dirty").scalars().all() == [new_id]
    found = hybrid_search_opportunities(db, query="星云")
    assert found["candidate_count"] == 1 and found["results"][0]["opp"].id == new_id
    db.commit()
    assert db.connection().exec_driver_sql("SELECT count(*) FROM radar_dirty").scalar() == 0
    db.get(Source, 1).slug = "moonbeam"
    db.commit()
    assert len(hybrid_search_opportunities(db, query="moonbeam")["results"]) == new_id


def test_bm25_and_pool_scope(db):
    assert initialize(db.get_bind())
    db.get(Opportunity, 1).summary = "星云 星云 星云 星云"
    db.get(Opportunity, 2).summary = "星云 星空 星空 星空"
    db.commit()
    from opportunity_radar.search_engine import normalize_spoken_query
    from opportunity_radar.search_index import candidates

    weights = candidates(db, normalize_spoken_query("星云"), {})
    assert weights[1] > weights[2] > 0
    result = hybrid_search_opportunities(db, query="星云", pool_ids=[2])
    assert [r["opp"].id for r in result["results"]] == [2]
    assert hybrid_search_opportunities(db, query="星云", pool_ids=[])["results"] == []
    partial = hybrid_search_opportunities(db, query="上海 星云")
    assert not partial["exact_mode"] and {x["opp"].id for x in partial["results"]} == {7, 10}


def test_unavailable_fts_falls_back(db):
    assert initialize(db.get_bind())
    db.connection().exec_driver_sql("DROP TABLE radar_fts")
    result = hybrid_search_opportunities(db, query="AI")
    assert result["engine"] == "scan" and result["results"]
    db.commit()
    db.get(Opportunity, 1).user_note = "星云"
    db.commit()
    assert [r["opp"].id for r in hybrid_search_opportunities(db, query="星云")["results"]] == [1]
    db.commit()
    assert initialize(db.get_bind())
    result = hybrid_search_opportunities(db, query="星云")
    assert result["engine"] == "sqlite_fts5" and result["results"][0]["opp"].id == 1


def test_broad_query_expands_until_full_and_never_caps_board(db, monkeypatch):
    from opportunity_radar import search_index

    # The initial batches contain no eligible record. Lower-ranked IDs still qualify.
    monkeypatch.setattr(
        search_index, "candidates", lambda *a, **kw: {i: 1.0 for i in range(1, 2200)}
    )
    top = hybrid_search_opportunities(db, query="AI", limit=2, respect_region_policy=False)
    assert top["shortlist"] and len(top["results"]) == 2
    board = hybrid_search_opportunities(db, query="AI", pool_ids=[7, 10], limit=2)
    assert not board["shortlist"] and {r["opp"].id for r in board["results"]} == {7, 10}


def test_model_respects_board_even_for_valid_results(db):
    calls = []

    def chat(messages, **kwargs):
        calls.append(messages[-1]["content"])
        return SimpleNamespace(content='{"matched_ids":[7,10]}')

    for allowed, excluded in [(7, 10), (10, 7)]:
        result = smart_search_opportunities(
            db, query="上海 AI 实习", pool_ids=[allowed], client_override=SimpleNamespace(chat=chat)
        )
        assert result["matched_ids"] == [allowed]
        assert f"id={excluded} |" not in calls[-1]
        assert f"id={allowed} |" in calls[-1]
