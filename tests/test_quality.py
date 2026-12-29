from datetime import UTC, date, datetime
from unittest.mock import Mock

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from opportunity_radar.advisor import get_or_generate_advisor
from opportunity_radar.api.main import _list_opportunities
from opportunity_radar.db import Base
from opportunity_radar.ingestion.sync import _sync_source
from opportunity_radar.models import Opportunity, Source
from opportunity_radar.normalization import RawOpportunity
from opportunity_radar.quality import capture_source, deadline_days


def test_calendar_dates_are_civil_days():
    today = date(2028, 2, 29)
    assert deadline_days("2028-02-28", today=today) == -1
    assert deadline_days("2028-02-29", today=today) == 0
    assert deadline_days("2028-03-01", today=today) == 1
    for value in [None, "滚动申请", "见官网", "2027-02-29", "2028-02-29 或更早"]:
        assert deadline_days(value, today=today) is None


def test_snapshot_ignores_upstream_fields_and_untracked_items():
    raw = {"_radar_change": {"lines": ["untrusted"]}, "id": 9}
    first = capture_source(
        raw, None, status="saved", deadline=None, funding="A", checked=datetime.now(UTC)
    )
    assert "_radar_change" not in first and first["id"] == 9
    for status in ("hidden", "new"):
        second = capture_source(
            raw, first, status=status, deadline="2030-01-01", funding="B", checked=datetime.now(UTC)
        )
        assert "_radar_change" not in second


def test_sync_changes_and_advice(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    item = RawOpportunity(
        "example",
        "https://example.org/phd",
        "Astronomy PhD research position",
        location="北京",
        funding="A",
        deadline="2099-04-02",
    )
    collector = Mock()
    collector.collect.return_value = [item]
    monkeypatch.setattr("opportunity_radar.ingestion.sync.build_collector", lambda _: collector)
    with Session(engine) as db:
        source = Source(name="Test", slug="test", source_type="rss", url="https://example.org")
        db.add(source)
        db.commit()
        assert _sync_source(db, source).inserted == 1
        row = db.scalar(select(Opportunity))
        row.user_status = "saved"
        row.user_note = "my note"
        row.funding = "other wording from a model"
        db.commit()
        assert _sync_source(db, source).updated == 1
        assert _list_opportunities(db)[0]["opportunity"]["recent_change"] is None
        original = get_or_generate_advisor(db)
        assert len(original["top5_picks"]) == 1
        item.deadline, item.funding = "2099-04-03", "B"
        assert _sync_source(db, source).updated == 1
        info = _list_opportunities(db)[0]["opportunity"]
        assert info["source_checked_at"] and not info["source_failed"]
        change = info["recent_change"]
        assert change["lines"] == ["截止日期　2099-04-02 → 2099-04-03", "资助　A → B"]
        assert get_or_generate_advisor(db)["cache_hash"] != original["cache_hash"]
        assert _sync_source(db, source).updated == 1
        assert _list_opportunities(db)[0]["opportunity"]["recent_change"] == change
        item.deadline = "2001-02-03"
        assert _sync_source(db, source).updated == 1
        assert get_or_generate_advisor(db)["top5_picks"] == []
        collector.collect.side_effect = RuntimeError("private details")
        assert _sync_source(db, source).status == "failed"
        info = _list_opportunities(db)[0]["opportunity"]
        assert info["source_failed"] and "private details" not in str(info)
        assert info["user_note"] == "my note" and info["user_status"] == "saved"
