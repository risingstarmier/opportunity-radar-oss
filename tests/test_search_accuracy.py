import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from opportunity_radar.db import Base
from opportunity_radar.models import Opportunity, Source
from opportunity_radar.search_engine import hybrid_search_opportunities, smart_search_opportunities

DATA = json.loads(Path(__file__).with_name("search_cases.json").read_text(encoding="utf8"))
QUERY = DATA["cases"][0][0]


@pytest.fixture()
def db():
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
        yield session


@pytest.mark.parametrize("query,expected", DATA["cases"])
def test_search(db, query, expected):
    result = hybrid_search_opportunities(db, query=query)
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
