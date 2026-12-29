from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from opportunity_radar.collectors.ajo import AJOCollector
from opportunity_radar.collectors.astro_web import _program_catalog
from opportunity_radar.collectors.inspire import InspireConferencesCollector
from opportunity_radar.ingestion.packs import list_source_packs
from opportunity_radar.models import Source
from opportunity_radar.normalization import is_china_location, normalize_deadline

AJO_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns="http://purl.org/rss/1.0/"
         xmlns:ads="https://academicjobsonline.org/ajo/ads.rss">
  <channel rdf:about="https://academicjobsonline.org/ajo"><title>Jobs</title></channel>
  <item rdf:about="https://academicjobsonline.org/ajo/MIT/1001?rss">
    <title>Postdoctoral Researcher in Exoplanets</title>
    <link>https://academicjobsonline.org/ajo/MIT/1001?rss</link>
    <description>Study exoplanet atmospheres.</description>
    <ads:id>1001</ads:id><ads:univ>MIT</ads:univ><ads:dept>Physics</ads:dept>
    <ads:disciplines>Astrophysics</ads:disciplines><ads:country>US</ads:country>
    <ads:city>Cambridge</ads:city><ads:state>MA</ads:state><ads:type>Postdoc</ads:type>
    <ads:deadline>Sun, 31 Jan 2027 23:59:59 EST</ads:deadline>
    <ads:postdate>Mon, 28 Dec 2026 12:00:00 EST</ads:postdate>
  </item>
  <item rdf:about="https://academicjobsonline.org/ajo/CN/1002?rss">
    <title>Astronomy Postdoc</title><link>https://academicjobsonline.org/ajo/CN/1002?rss</link>
    <ads:disciplines>Astrophysics</ads:disciplines><ads:country>CN</ads:country>
  </item>
  <item rdf:about="https://academicjobsonline.org/ajo/Yale/1003?rss">
    <title>Professor of Astronomy</title><link>https://academicjobsonline.org/ajo/Yale/1003?rss</link>
    <ads:disciplines>Astronomy</ads:disciplines><ads:country>US</ads:country>
    <ads:type>Tenured/Tenure-track faculty</ads:type>
  </item>
</rdf:RDF>
"""


def test_ajo_collector_filters_and_normalizes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "opportunity_radar.collectors.ajo.fetch_url",
        lambda url, **kwargs: SimpleNamespace(text=AJO_RSS),
    )
    source = Source(
        slug="test-ajo",
        name="AJO",
        platform="AcademicJobsOnline",
        source_type="ajo_rss",
        url="https://academicjobsonline.org/ajo?joblst--------rss",
        topic_tags=["astronomy"],
        config={"exclude_china": True, "exclude_senior": True},
    )
    items = AJOCollector().collect(source, since=datetime(2026, 1, 1, tzinfo=UTC))
    assert len(items) == 1
    item = items[0]
    assert item.external_id == "ajo-1001"
    assert item.category == "job"
    assert item.deadline == "2027-01-31"
    assert item.location == "Cambridge, MA, US"
    assert "MIT" in item.institution
    assert item.funding == "详见官网"


def test_program_catalog_collector() -> None:
    source = Source(
        slug="test-cfa",
        name="CfA",
        platform="CfA",
        source_type="astro_web",
        url="https://example.org/cfa",
        topic_tags=["astronomy"],
        config={
            "mode": "program_catalog",
            "exclude_china": True,
            "programs": [
                {
                    "id": "summer",
                    "title": "Astronomy Summer Program",
                    "url": "https://example.org/summer",
                    "category": "summer_intern",
                    "institution": "CfA",
                    "location": "美国 · 剑桥",
                    "deadline": "2027-02-01",
                    "description": "Summer research.",
                }
            ],
        },
    )
    items = _program_catalog(source, source.config, datetime(2027, 2, 1, tzinfo=UTC))
    assert len(items) == 1
    assert items[0].category == "summer_intern"
    assert items[0].deadline == "2027-02-01"
    assert "预置目录" in items[0].summary
    assert not _program_catalog(source, source.config, datetime(2027, 2, 2, tzinfo=UTC))


def test_inspire_conference_uses_end_date_for_past_filter(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "hits": {
            "hits": [
                {
                    "id": "past-conf",
                    "metadata": {
                        "titles": [{"title": "Past Conference"}],
                        "opening_date": "2026-01-01",
                        "closing_date": "2026-01-05",
                        "addresses": [{"country_code": "DE", "cities": ["Garching"]}],
                    },
                },
                {
                    "id": "ongoing-conf",
                    "metadata": {
                        "titles": [{"title": "Future Conference"}],
                        "opening_date": "2026-01-01",
                        "closing_date": "2099-01-05",
                        "addresses": [{"country_code": "DE", "cities": ["Garching"]}],
                    },
                },
            ]
        }
    }
    monkeypatch.setattr(
        "opportunity_radar.collectors.inspire.fetch_url",
        lambda url, **kwargs: SimpleNamespace(text=json.dumps(payload)),
    )
    source = Source(
        slug="test-inspire-conf",
        name="INSPIRE Conf",
        platform="INSPIRE-HEP",
        source_type="inspire_conf",
        url="https://inspirehep.net/api/conferences",
        topic_tags=["astronomy"],
        config={"exclude_china": True},
    )
    items = InspireConferencesCollector().collect(source, since=datetime(2026, 1, 1, tzinfo=UTC))
    assert [i.external_id for i in items] == ["inspire-conf-ongoing-conf"]
    assert items[0].deadline is None
    assert "2099-01-05" in items[0].summary


def test_pack_has_explicit_platforms_and_helpers() -> None:
    pack = next(p for p in list_source_packs() if p["name"] == "astronomy-opportunities")
    assert len(pack["sources"]) >= 10
    assert all(src.get("platform") for src in pack["sources"])
    assert is_china_location(text_blob="Department of Astronomy, Beijing")
    assert not is_china_location(text_blob="MIT, Cambridge, US", country_code="US")
    assert normalize_deadline("Sun, 31 Jan 2027 23:59:59 EST") == "2027-01-31"
