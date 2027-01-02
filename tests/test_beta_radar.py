from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from starlette.testclient import TestClient

from opportunity_radar import events
from opportunity_radar.db import Base
from opportunity_radar.models import Opportunity, Source
from opportunity_radar.native_host import WindowGate
from opportunity_radar.radar_scope import classify


def fixture_item(n=1, **changes):
    values = {
        "title": "Orion release v2.1",
        "institution": "University Lab",
        "category": "job",
        "location": "Oslo",
        "deadline": "2028-01-01",
        "first_seen_at": datetime(2027, 1, 1, tzinfo=UTC),
        "user_status": "saved",
    }
    url = f"https://example.org/{n}"
    source = Source(
        id=n,
        name="Example",
        platform="Example",
        slug=f"example-{n}",
        source_type="web_list",
        url=url,
    )
    return Opportunity(
        id=n,
        source=source,
        source_id=n,
        canonical_url=url,
        apply_url=url,
        url=url,
        **(values | changes),
    )


@pytest.mark.parametrize(
    "title,org,category,expected",
    [
        ("Summer Internship Program", "Nordita 理论物理研究所", "summer_intern", "research"),
        (
            "Flatiron Institute CCA · 计算天体物理 Pre-Doc / 暑研与研究员",
            "CCA",
            "summer_intern",
            "research",
        ),
        ("Postdoctoral researcher", "Research group", "job", "research"),
        ("开源实习", "University Lab", "summer_intern", "employment"),
        ("Platform Engineer", "Example", "job", "employment"),
        ("Join us", "Example", "job", "pending"),
        ("2027 positions", "Example", "summer_intern", "pending"),
    ],
)
def test_mutually_exclusive_scope(title, org, category, expected):
    x = fixture_item(title=title, institution=org, category=category)
    assert classify(x)[0] == expected
    assert classify(x, {1: (x.canonical_url, "employment")})[0] == "employment"
    assert classify(x, {1: ("https://elsewhere.net", "employment")})[0] == expected


def test_event_links_are_stable_and_do_not_modify_applications():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        rows = [
            fixture_item(),
            fixture_item(2, title="News: Orion release v2.1"),
            fixture_item(3, title="Orion release v2.2"),
            fixture_item(4, title="Orion review v2.1"),
        ]
        db.add_all(rows)
        db.commit()
        ids = [1, 2, 3, 4]
        first = events.project(db, ids)
        assert sorted(len(g["members"]) for g in first) == [1, 1, 2]
        assert {g["id"] for g in first} == {g["id"] for g in events.project(db, ids)}
        assert len(events.project(db, ids, split=1)) == 4
        assert len(events.project(db, ids)) == 4
        assert all(x.user_status == "saved" for x in rows)
        assert len(events.project(db, [2, 3])) == 2


@pytest.mark.parametrize(
    "change",
    [
        {"institution": "Different Lab"},
        {"location": "Boston"},
        {"category": "conference"},
        {"title": "Orion release v2.0"},
        {"title": "Orion review v2.1"},
        {"first_seen_at": datetime(2027, 2, 1, tzinfo=UTC)},
        {"deadline": "2028-02-01"},
    ],
)
def test_semantic_similarity_cannot_override_event_boundaries(change):
    assert not events.compatible(fixture_item(), fixture_item(2, **change), True)


def test_cross_source_evidence_keeps_real_changes():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        x = fixture_item()
        db.add(x)
        db.commit()
        item = SimpleNamespace(url=x.url, title=x.title, deadline=x.deadline, funding="stipend")
        for days in [0, 0, 3]:
            item.deadline = str((datetime(2028, 1, 1, tzinfo=UTC) + timedelta(days=days)).date())
            events.observe(db, x.canonical_url, x.source, item)
            db.commit()
        h = events.project(db, [1])[0]["members"][0]["history"]
        assert [s["deadline"] for s in h] == ["2028-01-04", "2028-01-01"]


def test_native_gate_ticket_and_origin(tmp_path):
    from starlette.responses import PlainTextResponse

    async def core(scope, receive, send):
        await PlainTextResponse("ok")(scope, receive, send)

    gate = WindowGate(core, 18999, tmp_path)
    client = TestClient(gate, base_url="http://127.0.0.1:18999")
    assert client.get("/api/v1/briefing").status_code == 403
    path = "/_open/" + gate.ticket
    assert client.get(path).text == "ok"
    assert (
        client.post("/api/v1/sync", headers={"Origin": "http://localhost:9999"}).status_code == 403
    )
    assert client.get("/", headers={"host": "example.org"}).status_code == 403
    assert client.post("/api/v1/sync").text == "ok"
    client.cookies.clear()
    assert client.get(path).status_code == 403


def test_conference_start_is_not_a_future_news_date():
    x = fixture_item(published_at=datetime(2028, 1, 1, tzinfo=UTC))
    assert events.observed_date(x) == x.first_seen_at


def test_comment_and_directory_are_not_single_remote_internships():
    from opportunity_radar.card_facts import facts

    x = fixture_item(summary="Applications closed | Engineer | Remote")
    x.source.slug = "media-hn-whoishiring-rss"
    assert classify(x)[0] == "pending"
    x.summary = "Example | Software Engineer | ONSITE | Full-time"
    assert facts(x, "employment", {}, {"headline": "job"})["place"] == "现场办公"
    x.source.slug = "huggingface-careers-watch"
    x.url = "https://apply.workable.com/huggingface/"
    assert facts(x, "employment", {}, {"headline": "job"})["directory"]


def test_retry_selects_only_failed_enabled_sources(monkeypatch):
    from opportunity_radar.ingestion import sync

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for i, (error, enabled, state) in enumerate(
            [
                ("offline", True, "ACTIVE"),
                (None, True, "ACTIVE"),
                ("timeout", False, "ACTIVE"),
                ("timeout", True, "PAUSED"),
                ("", True, "ACTIVE"),
                ("timeout", True, "PROBATION"),
            ],
            1,
        ):
            s = fixture_item(i).source
            s.last_error, s.enabled, s.lifecycle_status = error, enabled, state
            db.add(s)
        db.commit()

        def mock_sync(session, source, dry_run):
            return sync.SourceSyncResult(slug=source.slug, status="succeeded")

        monkeypatch.setattr(sync, "_sync_source", mock_sync)
        result = sync.run_sync(db, failed_only=True, dry_run=True)
        assert [x.slug for x in result.results] == ["example-1", "example-6"]


def test_source_toggle_keeps_status_consistent_and_preserves_saved_records(tmp_path, monkeypatch):
    from sqlalchemy.orm import sessionmaker

    from opportunity_radar.api.main import app
    from opportunity_radar.db import get_db

    engine = create_engine(f"sqlite:///{tmp_path / 'toggle.db'}")
    Base.metadata.create_all(engine)
    local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with local() as db:
        db.add(fixture_item(1, title="Astrophysics PhD Fellowship", institution="ESO"))
        db.commit()

    def override_db():
        with local() as s:
            yield s

    monkeypatch.setitem(app.dependency_overrides, get_db, override_db)
    client = TestClient(app)

    # Disabling via `enabled=False` must also move lifecycle_status to PAUSED.
    res = client.patch("/api/v1/sources/example-1", json={"enabled": False})
    assert res.status_code == 200
    body = res.json()
    assert body["enabled"] is False
    assert body["lifecycle_status"] == "PAUSED"

    # Disabled source's cards are hidden from briefing, but saved records stay intact in DB & applications.
    brief = client.get("/api/v1/briefing").json()
    assert brief["opportunities"] == []
    apps = client.get("/api/v1/applications").json()["items"]
    assert len(apps) == 1 and apps[0]["id"] == 1 and apps[0]["paused"] is True

    # Re-enabling via `enabled=True` restores ACTIVE status and visibility.
    res2 = client.patch("/api/v1/sources/example-1", json={"enabled": True})
    assert res2.status_code == 200
    assert res2.json()["enabled"] is True
    assert res2.json()["lifecycle_status"] == "ACTIVE"
    assert len(client.get("/api/v1/briefing").json()["opportunities"]) == 1
    engine.dispose()
