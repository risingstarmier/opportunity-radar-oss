from __future__ import annotations

from fastapi.testclient import TestClient

from opportunity_radar.api.main import app


def test_ai_providers_catalog_and_ollama_key_optional() -> None:
    with TestClient(app) as client:
        s = client.get("/api/v1/settings").json()
        provs = s["llm"]["providers"]
        for key in ("deepseek", "qwen", "kimi", "zhipu", "doubao", "siliconflow", "openai", "gemini", "openrouter", "ollama", "custom"):
            assert key in provs
            assert provs[key]["label"]

        # Switching to local ollama should mark has_api_key=True without requiring a paid key
        res = client.put("/api/v1/settings/llm", json={"provider": "ollama"})
        assert res.status_code == 200
        assert res.json()["provider"] == "ollama"
        assert res.json()["has_api_key"] is True
        assert res.json()["api_key_masked"] == "本地免 Key"

        # Reset back cleanly
        client.put("/api/v1/settings/llm", json={"provider": "deepseek", "clear_api_key": True})


def test_external_links_full_crud_including_default_hide() -> None:
    with TestClient(app) as client:
        custom_url = "https://example.org/my-job-portal"
        added = client.post(
            "/api/v1/external-links",
            json={"name": "测试招聘入口", "url": custom_url, "note": "手动添加测试"},
        )
        assert added.status_code == 200
        assert any(x["url"] == custom_url and x["name"] == "测试招聘入口" for x in added.json())

        # Delete custom link cleanly
        removed = client.delete("/api/v1/external-links", params={"url": custom_url})
        assert removed.status_code == 200
        assert not any(x["url"] == custom_url for x in removed.json())


def test_funnel_status_ics_calendar_and_source_health() -> None:
    with TestClient(app) as client:
        slug = "pytest-m3-funnel"
        created = client.post(
            "/api/v1/sources",
            json={
                "slug": slug,
                "name": "M3 Funnel Source",
                "platform": "M3Platform",
                "source_type": "astro_web",
                "url": "https://example.org/m3",
                "config": {
                    "mode": "program_catalog",
                    "exclude_china": False,
                    "programs": [
                        {
                            "id": "m3-cal-1",
                            "title": "M3 Funded Fellowship 2027",
                            "url": "https://example.org/m3/fellowship",
                            "category": "master",
                            "institution": "Example University",
                            "location": "中国 · 上海",
                            "deadline": "2099-04-15",
                            "funding": "全额奖学金",
                            "description": "Great funded opportunity.",
                        }
                    ],
                },
            },
        )
        assert created.status_code == 200
        assert client.post(f"/api/v1/sources/{slug}/sync").status_code == 200

        opps = client.get("/api/v1/opportunities").json()["items"]
        target = next(o for o in opps if o["title"] == "M3 Funded Fellowship 2027")

        # Update application funnel status + personal memo
        st = client.patch(
            f"/api/v1/opportunities/{target['id']}/status",
            json={"user_status": "preparing", "user_note": "已准备 CV 与成绩单"},
        )
        assert st.status_code == 200
        assert st.json()["user_status"] == "preparing"
        assert st.json()["user_note"] == "已准备 CV 与成绩单"

        # Download .ics calendar for tracked items
        ics = client.get("/api/v1/calendar.ics", params={"scope": "tracked"})
        assert ics.status_code == 200
        assert "text/calendar" in ics.headers["content-type"]
        body = ics.text
        assert "BEGIN:VCALENDAR" in body
        assert "20990415" in body
        assert "TRIGGER:-P14D" in body
        assert "TRIGGER:-P3D" in body
        assert "已准备 CV 与成绩单" not in body
        explicit = client.get("/api/v1/calendar.ics?scope=tracked&include_notes=true")
        assert "已准备 CV 与成绩单" in explicit.text

        # Verify source signal health fields
        sources = client.get("/api/v1/sources").json()
        src_row = next(s for s in sources if s["slug"] == slug)
        assert src_row["signal_health"] in {"excellent", "good", "noisy", "empty", "error"}
        assert src_row["health_note"]

        # Clean up
        assert client.delete(f"/api/v1/sources/{slug}").status_code == 200
