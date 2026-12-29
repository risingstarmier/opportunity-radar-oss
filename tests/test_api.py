from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from opportunity_radar.api.main import app
from opportunity_radar.db import SessionLocal
from opportunity_radar.ingestion.packs import apply_source_pack
from opportunity_radar.ingestion.probe import probe_source_url
from opportunity_radar.models import Opportunity, Source


def _program_source(slug: str, programs: list[dict], name: str = "Pytest Local Catalog") -> dict:
    return {
        "slug": slug,
        "name": name,
        "platform": "PytestPlatform",
        "source_type": "astro_web",
        "url": "https://example.org/catalog",
        "config": {"mode": "program_catalog", "programs": programs},
    }


def _program(pid: str, title: str, category: str = "summer_intern") -> dict:
    return {
        "id": pid,
        "title": title,
        "url": f"https://example.org/programs/{pid}",
        "category": category,
        "institution": "Example Observatory",
        "location": "美国 · 波士顿",
        "deadline": "2027-02-01",
        "description": "Local test program.",
    }


def test_health_meta_and_packs() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/health").json()["status"] == "ok"
        meta = client.get("/api/v1/meta").json()
        assert any(c["key"] == "job" for c in meta["categories"])
        assert len(meta["external_links"]) >= 1
        packs = client.get("/api/v1/source-packs").json()
        assert any(p["name"] == "astronomy-opportunities" for p in packs)


def test_source_crud_and_delete_cascades() -> None:
    slug = "pytest-standalone-source"
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/sources",
            json={
                "slug": slug,
                "name": "Pytest Source",
                "platform": "PytestPlatform",
                "source_type": "rss",
                "url": "https://example.org/feed.xml",
            },
        )
        assert created.status_code == 200
        sources = client.get("/api/v1/sources").json()
        assert any(s["slug"] == slug and s["platform"] == "PytestPlatform" for s in sources)
        with SessionLocal() as db:
            src = db.execute(select(Source).where(Source.slug == slug)).scalar_one()
            db.add(
                Opportunity(
                    source_id=src.id,
                    external_id="pytest-opportunity-1",
                    url="https://example.org/jobs/1",
                    canonical_url="https://example.org/jobs/1",
                    apply_url="https://example.org/jobs/1",
                    title="Pytest Astronomy Job",
                    platform="PytestPlatform",
                )
            )
            db.commit()
        patched = client.patch(f"/api/v1/sources/{slug}", json={"lifecycle_status": "PAUSED"})
        assert patched.json()["enabled"] is False
        deleted = client.delete(f"/api/v1/sources/{slug}")
        assert deleted.json()["deleted"] == slug
        assert not any(s["slug"] == slug for s in client.get("/api/v1/sources").json())
        with SessionLocal() as db:
            remaining = db.execute(
                select(Opportunity).where(Opportunity.external_id == "pytest-opportunity-1")
            ).scalar_one_or_none()
            assert remaining is None


def test_sync_endpoints_visibility_and_events() -> None:
    slug = "pytest-local-sync"
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/sources",
            json=_program_source(slug, [_program("p1", "Pytest Summer Program 2027")]),
        )
        assert created.status_code == 200, created.text

        synced = client.post(f"/api/v1/sources/{slug}/sync")
        assert synced.status_code == 200, synced.text
        body = synced.json()
        assert body["status"] == "succeeded"
        assert body["fetched"] == 1 and body["inserted"] == 1

        sync_all = client.post("/api/v1/sync")
        assert sync_all.status_code == 200, sync_all.text
        assert isinstance(sync_all.json()["results"], list)
        assert sync_all.json()["failed"] == 0

        refreshed = client.post("/api/v1/opportunities/refresh")
        assert refreshed.status_code == 200, refreshed.text
        payload = refreshed.json()
        assert payload["fetched"] == 1
        assert payload["enriched"] == 0
        assert payload["enrich_status"] == "skipped_no_key"

        briefing = client.get("/api/v1/briefing").json()
        match = next(o for o in briefing["opportunities"] if o["title"] == "Pytest Summer Program 2027")
        assert match["opportunity"]["platform"] == "PytestPlatform"

        event = client.post(
            "/api/v1/events",
            json={"event_type": "pin_evergreen", "target_type": "document", "target_id": match["id"]},
        )
        assert event.json()["ok"] is True
        with SessionLocal() as db:
            opp = db.get(Opportunity, match["id"])
            assert opp is not None and "pinned" in (opp.tags or [])

        paused = client.patch(f"/api/v1/sources/{slug}", json={"lifecycle_status": "PAUSED"})
        assert paused.status_code == 200
        assert not any(
            o["title"] == "Pytest Summer Program 2027"
            for o in client.get("/api/v1/opportunities").json()["items"]
        )
        resumed = client.patch(f"/api/v1/sources/{slug}", json={"lifecycle_status": "ACTIVE"})
        assert resumed.status_code == 200
        assert any(
            o["title"] == "Pytest Summer Program 2027"
            for o in client.get("/api/v1/opportunities").json()["items"]
        )

        noise = client.post(
            "/api/v1/events",
            json={"event_type": "noise", "target_type": "document", "target_id": match["id"]},
        )
        assert noise.json()["ok"] is True
        assert not any(
            o["title"] == "Pytest Summer Program 2027"
            for o in client.get("/api/v1/opportunities").json()["items"]
        )

        assert client.delete(f"/api/v1/sources/{slug}").status_code == 200


def test_sync_dedupes_duplicate_items_in_same_batch() -> None:
    slug = "pytest-duplicate-batch"
    programs = [
        _program("dup", "First Title"),
        {**_program("dup", "Updated Title"), "url": "https://example.org/programs/dup-v2"},
    ]
    with TestClient(app) as client:
        assert client.post("/api/v1/sources", json=_program_source(slug, programs)).status_code == 200
        synced = client.post(f"/api/v1/sources/{slug}/sync")
        assert synced.status_code == 200, synced.text
        body = synced.json()
        assert body["status"] == "succeeded"
        assert body["fetched"] == 2
        assert body["inserted"] == 1
        assert body["updated"] == 1
        titles = [o["title"] for o in client.get("/api/v1/opportunities").json()["items"]]
        assert "Updated Title" in titles and "First Title" not in titles
        assert client.delete(f"/api/v1/sources/{slug}").status_code == 200


def test_slug_validation_and_conflict() -> None:
    with TestClient(app) as client:
        bad = client.post(
            "/api/v1/sources",
            json={
                "slug": "Bad Slug/with slash",
                "name": "Bad",
                "source_type": "rss",
                "url": "https://example.org/feed.xml",
            },
        )
        assert bad.status_code == 422
        assert client.post(
            "/api/v1/sources",
            json={
                "slug": "pytest-slug-conflict",
                "name": "Good",
                "source_type": "rss",
                "url": "https://example.org/feed.xml",
            },
        ).status_code == 200
        conflict = client.post(
            "/api/v1/sources",
            json={
                "slug": "  pytest-slug-conflict  ",
                "name": "Good",
                "source_type": "rss",
                "url": "https://example.org/feed.xml",
            },
        )
        assert conflict.status_code == 409
        empty_patch = client.patch("/api/v1/sources/pytest-slug-conflict", json={"name": "  "})
        assert empty_patch.status_code == 422
        assert client.delete("/api/v1/sources/pytest-slug-conflict").status_code == 200


def test_pack_reapply_preserves_lifecycle(tmp_path) -> None:
    pack_file = tmp_path / "sample.yaml"
    pack_file.write_text(
        """
name: pytest-pack
title: Pytest Pack
description: Test pack
sources:
  - slug: pytest-pack-source
    name: Pack Source
    platform: PackPlatform
    source_type: rss
    url: https://example.org/feed.xml
    topic_tags: [astronomy]
    config: {category_hint: job}
""",
        encoding="utf-8",
    )
    with SessionLocal() as db:
        first = apply_source_pack(db, "pytest-pack", packs_dir=tmp_path)
        assert first == {"created": 1, "updated": 0, "total": 1}
        src = db.execute(select(Source).where(Source.slug == "pytest-pack-source")).scalar_one()
        src.lifecycle_status = "PAUSED"
        src.enabled = False
        db.commit()
        second = apply_source_pack(db, "pytest-pack", packs_dir=tmp_path)
        assert second == {"created": 0, "updated": 1, "total": 1}
        db.refresh(src)
        assert src.lifecycle_status == "PAUSED"
        assert src.enabled is False
        assert src.platform == "PackPlatform"
        db.delete(src)
        db.commit()


def test_probe_rejects_non_public_addresses() -> None:
    for url in (
        "http://127.0.0.2:9/",
        "http://169.254.169.254/latest/meta-data",
        "http://0.0.0.0/",
        "http://localhost/",
    ):
        result = probe_source_url(url)
        assert result.ok is False
        assert result.error


def test_probe_rejects_redirect_to_localhost(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    from opportunity_radar import http as http_mod
    from opportunity_radar.ingestion import probe

    def fake_read(_http, url, **kwargs):
        return httpx.Response(
            302,
            headers={"location": "http://127.0.0.1/secret"},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(http_mod, "_read_bounded_response", fake_read)
    result = probe.probe_source_url("https://8.8.8.8/feed")
    assert result.ok is False
    assert "localhost" in (result.error or "").lower() or "非公网" in (result.error or "")
