from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from opportunity_radar.api.main import app
from opportunity_radar.db import Base, get_db
from opportunity_radar.ingestion.bundle_workspace import CHINA_GEO_IDS
from opportunity_radar.models import Source


@pytest.fixture()
def ws_env(tmp_path: Path):
    db_file = tmp_path / "workspace_test.db"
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


def _blocks_by_id(matrix: dict) -> dict[str, dict]:
    return {b["id"]: b for b in matrix["blocks"]}


def _topic_slugs(block: dict, topic_id: str) -> list[str]:
    return next(t for t in block["topics"] if t["id"] == topic_id)["source_slugs"]


def test_matrix_domestic_board_geo_cities_and_online(ws_env):
    client, _ = ws_env
    matrix = client.get("/api/v1/starter-bundles/matrix").json()

    # Backward compatibility: the legacy 12 macro regions stay intact.
    assert len(matrix["regions"]) == 12
    assert matrix["total_curated_sources"] >= 120

    blocks = _blocks_by_id(matrix)
    for rid in ("cn-north", "cn-northeast", "cn-east", "cn-central", "cn-south", "cn-southwest", "cn-northwest"):
        assert rid in blocks
    for cid in ("city-beijing", "city-shanghai", "city-guangzhou", "city-shenzhen", "city-hangzhou", "city-nanjing", "city-hefei", "city-chengdu", "city-wuhan", "city-xian"):
        assert cid in blocks
    assert "cn-online" in blocks and "cn-mainland" in blocks and "global" in blocks
    assert CHINA_GEO_IDS <= set(blocks)

    boards = {b["id"]: b for b in matrix["boards"]}
    cn_titles = [s["title"] for s in boards["cn"]["sections"]]
    assert cn_titles == ["国内总览", "地理大区", "热门城市", "全国 / 线上"]
    overseas_titles = [s["title"] for s in boards["overseas"]["sections"]]
    assert "港澳台" in overseas_titles and "跨地区" in overseas_titles

    # Location-based geo classification
    assert "cn-tsinghua-astro-watch" in _topic_slugs(blocks["city-beijing"], "astronomy")
    assert "cn-ustc-astro-watch" in _topic_slugs(blocks["city-hefei"], "astronomy")
    assert "cn-nju-astro-watch" in _topic_slugs(blocks["city-nanjing"], "astronomy")
    assert "cn-ustc-astro-watch" in _topic_slugs(blocks["cn-east"], "astronomy")
    assert "cn-shao-cas-recruit" in _topic_slugs(blocks["cn-east"], "astronomy")
    assert "cn-bytedance-seed-watch" in _topic_slugs(blocks["cn-south"], "ai")
    assert "cn-ihep-cas-recruit" in _topic_slugs(blocks["cn-south"], "astronomy")  # 东莞
    assert "cn-deepseek-careers-watch" in _topic_slugs(blocks["city-hangzhou"], "ai")
    assert "ospp-china-summer" in _topic_slugs(blocks["cn-online"], "career")
    assert "cn-sciencenet-astro-phys" in _topic_slugs(blocks["cn-online"], "astronomy")
    for region in CHINA_GEO_IDS:
        assert blocks[region]["source_count"] > 0, region
    assert "cn-sysu-careers" in _topic_slugs(blocks["city-guangzhou"], "career")
    assert "cn-apm-careers" in _topic_slugs(blocks["city-wuhan"], "physics")
    assert "cn-apm-careers" not in _topic_slugs(blocks["city-guangzhou"], "physics")
    assert "cn-sysu-careers" not in _topic_slugs(blocks["cn-online"], "career")

    # Catalog lists all builtin sources plus region/track metadata.
    catalog = {c["slug"]: c for c in matrix["catalog"]}
    assert len(catalog) >= 149
    seed = catalog["cn-bytedance-seed-watch"]
    assert seed["builtin"] is True and seed["installed"] is False
    assert "cn-south" in seed["china_geo"] and "city-shenzhen" in seed["china_geo"]
    assert "ai" in seed["tracks"] and "career" in seed["tracks"]

    # hk-mo-tw sources must not leak into domestic blocks
    assert "hk-mo-tw" in blocks
    cn_slugs = {s for blk in blocks.values() if blk["board"] == "cn" for t in blk["topics"] for s in t["source_slugs"]}
    assert cn_slugs
    assert all("cn-mainland" in catalog[s]["regions"] for s in cn_slugs)


def test_edit_topic_list_custom_topic_and_restore(ws_env):
    client, _ = ws_env
    base = _blocks_by_id(client.get("/api/v1/starter-bundles/matrix").json())
    south = base["cn-south"]
    default_ai = _topic_slugs(south, "ai")
    assert default_ai  # sanity

    # 1. Override the AI list of 华南 with a custom list
    r = client.put(
        "/api/v1/starter-bundles/regions/cn-south",
        json={"topic_lists": {"ai": ["cn-bytedance-seed-watch", "cn-tsinghua-astro-watch"]}},
    )
    assert r.status_code == 200
    south2 = _blocks_by_id(client.get("/api/v1/starter-bundles/matrix").json())["cn-south"]
    ai_topic = next(t for t in south2["topics"] if t["id"] == "ai")
    assert ai_topic["source_slugs"] == ["cn-bytedance-seed-watch", "cn-tsinghua-astro-watch"]
    assert ai_topic["is_custom_list"] is True
    assert ai_topic["default_source_slugs"] == default_ai

    # 2. Unknown slug rejected
    r_bad = client.put(
        "/api/v1/starter-bundles/regions/cn-south",
        json={"topic_lists": {"ai": ["not-a-real-slug"]}},
    )
    assert r_bad.status_code == 422

    # 3. Unknown builtin topic id rejected
    r_bad_topic = client.put(
        "/api/v1/starter-bundles/regions/cn-south",
        json={"topic_lists": {"robotics": ["cn-bytedance-seed-watch"]}},
    )
    assert r_bad_topic.status_code == 422

    # 4. Restore default list with null
    r_restore = client.put(
        "/api/v1/starter-bundles/regions/cn-south",
        json={"topic_lists": {"ai": None}},
    )
    assert r_restore.status_code == 200
    matrix3 = client.get("/api/v1/starter-bundles/matrix").json()
    south3 = _blocks_by_id(matrix3)["cn-south"]
    assert _topic_slugs(south3, "ai") == default_ai
    # Restoring the default list leaves no lingering override
    assert next(t for t in south3["topics"] if t["id"] == "ai")["is_custom_list"] is False
    assert south3["customized"] is False
    assert matrix3["has_customizations"] is False

    # 5. Hide a builtin topic, add a custom domain topic, rename region
    r_edit = client.put(
        "/api/v1/starter-bundles/regions/cn-south",
        json={
            "title": "华南地区",
            "hidden_topics": ["physics"],
            "extra_topics": [
                {"label": "机器人", "emoji": "🤖", "source_slugs": ["cn-unitree-careers-watch"]},
            ],
        },
    )
    assert r_edit.status_code == 200
    south4 = _blocks_by_id(client.get("/api/v1/starter-bundles/matrix").json())["cn-south"]
    assert south4["title"] == "华南地区"
    phys = next(t for t in south4["topics"] if t["id"] == "physics")
    assert phys["hidden"] is True
    robot = next(t for t in south4["topics"] if t["label"] == "机器人")
    assert robot["builtin"] is False and robot["source_slugs"] == ["cn-unitree-careers-watch"]
    assert robot["id"].startswith("custom-topic-")
    # Editing the custom topic by its persisted id keeps the id
    r_edit_robot = client.put(
        "/api/v1/starter-bundles/regions/cn-south",
        json={
            "extra_topics": [
                {"id": robot["id"], "label": "具身智能", "emoji": "🤖", "source_slugs": ["cn-unitree-careers-watch", "cn-shlab-careers-watch"]},
            ],
        },
    )
    assert r_edit_robot.status_code == 200
    south5 = _blocks_by_id(client.get("/api/v1/starter-bundles/matrix").json())["cn-south"]
    robot2 = next(t for t in south5["topics"] if t["id"] == robot["id"])
    assert robot2["label"] == "具身智能" and robot2["source_count"] == 2
    # Reverting every override clears the customized flag
    r_revert = client.put(
        "/api/v1/starter-bundles/regions/cn-south",
        json={"title": south["title"], "hidden_topics": [], "extra_topics": []},
    )
    assert r_revert.status_code == 200
    matrix6 = client.get("/api/v1/starter-bundles/matrix").json()
    south6 = _blocks_by_id(matrix6)["cn-south"]
    assert south6["customized"] is False
    assert south6["title"] == south["title"]
    assert all(not t.get("hidden") for t in south6["topics"] if t["builtin"])
    assert matrix6["has_customizations"] is False


def test_delete_region_create_custom_region_and_reset(ws_env):
    client, _ = ws_env
    # Delete a builtin region
    r_del = client.delete("/api/v1/starter-bundles/regions/cn-north")
    assert r_del.status_code == 200
    matrix = client.get("/api/v1/starter-bundles/matrix").json()
    blocks = _blocks_by_id(matrix)
    assert "cn-north" not in blocks
    assert any(d["id"] == "cn-north" for d in matrix["deleted_regions"])
    assert matrix["has_customizations"] is True

    # Restore it
    r_unhide = client.put("/api/v1/starter-bundles/regions/cn-north", json={"hidden": False})
    assert r_unhide.status_code == 200
    assert "cn-north" in _blocks_by_id(client.get("/api/v1/starter-bundles/matrix").json())

    # Create a custom region with two topics (different lists in the same block)
    r_new = client.post(
        "/api/v1/starter-bundles/regions",
        json={
            "board": "cn",
            "title": "江浙沪 AI",
            "emoji": "🌉",
            "countries": "上海 / 杭州",
            "topics": [
                {"label": "具身智能", "emoji": "🤖", "source_slugs": ["cn-unitree-careers-watch", "cn-shlab-careers-watch"]},
                {"label": "开源实习", "emoji": "🧩", "source_slugs": ["ospp-china-summer"]},
            ],
        },
    )
    assert r_new.status_code == 200
    rid = r_new.json()["region_id"]
    matrix2 = client.get("/api/v1/starter-bundles/matrix").json()
    block = _blocks_by_id(matrix2)[rid]
    assert block["builtin"] is False and block["board"] == "cn" and block["title"] == "江浙沪 AI"
    assert block["source_count"] == 3
    assert [t["label"] for t in block["topics"]] == ["具身智能", "开源实习"]
    assert block["topics"][1]["source_slugs"] == ["ospp-china-summer"]
    cn_board = next(b for b in matrix2["boards"] if b["id"] == "cn")
    assert any(rid in s["region_ids"] for s in cn_board["sections"])

    # Update custom region topics (drop one topic, add one)
    r_put = client.put(
        f"/api/v1/starter-bundles/regions/{rid}",
        json={
            "title": "江浙沪 AI 实验室",
            "topics": [
                {"id": block["topics"][0]["id"], "label": "具身智能", "emoji": "🤖", "source_slugs": ["cn-unitree-careers-watch"]},
                {"label": "大模型", "emoji": "🧠", "source_slugs": ["cn-shlab-careers-watch"]},
            ],
        },
    )
    assert r_put.status_code == 200
    block2 = _blocks_by_id(client.get("/api/v1/starter-bundles/matrix").json())[rid]
    assert block2["title"] == "江浙沪 AI 实验室"
    assert len(block2["topics"]) == 2
    assert block2["topics"][0]["id"] == block["topics"][0]["id"]
    assert block2["source_count"] == 2

    # Empty topics rejected
    r_empty = client.put(f"/api/v1/starter-bundles/regions/{rid}", json={"topics": []})
    assert r_empty.status_code == 422

    # Delete the custom region
    r_del2 = client.delete(f"/api/v1/starter-bundles/regions/{rid}")
    assert r_del2.status_code == 200
    assert rid not in _blocks_by_id(client.get("/api/v1/starter-bundles/matrix").json())

    # Reset clears everything
    client.put("/api/v1/starter-bundles/regions/cn-south", json={"title": "改名"})
    r_reset = client.post("/api/v1/starter-bundles/customizations/reset")
    assert r_reset.status_code == 200
    matrix3 = client.get("/api/v1/starter-bundles/matrix").json()
    assert matrix3["has_customizations"] is False
    assert _blocks_by_id(matrix3)["cn-south"]["title"] == "华南"


def test_apply_selection_installs_exact_slugs_and_profile(ws_env):
    client, TestSession = ws_env
    r = client.post(
        "/api/v1/starter-bundles/apply-selection",
        json={
            "source_slugs": ["cn-tsinghua-astro-watch", "cn-ustc-astro-watch", "ospp-china-summer"],
            "regions": ["cn-south", "city-beijing"],
            "topics": ["ai", "自定义领域"],
            "apply_profile": True,
            "replace_existing": False,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and body["created"] == 3 and body["total_sources"] == 3
    assert body["region_mode"] == "china_only"
    assert "华南" in body["radar_name"] and "北京" in body["radar_name"]
    assert "自定义领域" in body["focus_topic"]
    with TestSession() as s:
        assert s.query(Source).filter(Source.slug == "cn-tsinghua-astro-watch").one().enabled is True
        assert len(s.query(Source).all()) == 3

    # Custom (non-builtin) source already in DB can be part of a selection
    with TestSession() as s:
        s.add(
            Source(
                slug="my-custom-source",
                name="我的自定义来源",
                platform="MySite",
                source_type="page_watch",
                url="https://example.com/jobs",
                topic_tags=[],
                config={},
                enabled=False,
                lifecycle_status="PAUSED",
                pack_name=None,
            )
        )
        s.commit()

    r2 = client.post(
        "/api/v1/starter-bundles/apply-selection",
        json={
            "source_slugs": ["my-custom-source"],
            "regions": ["custom-region-1"],
            "topics": ["机器人"],
            "apply_profile": False,
        },
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["updated"] == 1
    assert r2.json()["region_mode"] == "global"
    with TestSession() as s:
        row = s.query(Source).filter(Source.slug == "my-custom-source").one()
        assert row.enabled is True and row.lifecycle_status == "ACTIVE"

    # Unknown slug rejected
    r_bad = client.post(
        "/api/v1/starter-bundles/apply-selection",
        json={"source_slugs": ["does-not-exist"], "regions": ["cn-south"], "topics": ["ai"]},
    )
    assert r_bad.status_code == 422

    # Empty selection rejected
    r_empty = client.post(
        "/api/v1/starter-bundles/apply-selection",
        json={"source_slugs": [], "regions": ["cn-south"], "topics": ["ai"]},
    )
    assert r_empty.status_code == 422

    # replace_existing swaps out the previous selection
    r3 = client.post(
        "/api/v1/starter-bundles/apply-selection",
        json={
            "source_slugs": ["cn-nju-astro-watch"],
            "regions": ["cn-east"],
            "topics": ["astronomy"],
            "replace_existing": True,
            "apply_profile": False,
        },
    )
    assert r3.status_code == 200, r3.text
    assert r3.json()["removed_other"] == 4
    with TestSession() as s:
        slugs = sorted(x.slug for x in s.query(Source).all())
        assert slugs == ["cn-nju-astro-watch"]


def test_apply_selection_slices_multi_region_catalog(ws_env):
    client, TestSession = ws_env
    r = client.post(
        "/api/v1/starter-bundles/apply-selection",
        json={
            "source_slugs": ["europe-four-regions-flagship-catalog"],
            "regions": ["eu-north"],
            "topics": ["astronomy"],
            "apply_profile": False,
        },
    )
    assert r.status_code == 200, r.text
    with TestSession() as s:
        row = s.query(Source).filter(Source.slug == "europe-four-regions-flagship-catalog").one()
        prog_ids = [p["id"] for p in row.config.get("programs", [])]
        assert prog_ids and all(pid.startswith("eu-north-") for pid in prog_ids)

    # No builtin region recognised (e.g. custom region) -> catalog config left intact
    r2 = client.post(
        "/api/v1/starter-bundles/apply-selection",
        json={
            "source_slugs": ["europe-four-regions-flagship-catalog"],
            "regions": ["custom-none"],
            "topics": ["天文"],
            "apply_profile": False,
        },
    )
    assert r2.status_code == 200, r2.text
    with TestSession() as s:
        row = s.query(Source).filter(Source.slug == "europe-four-regions-flagship-catalog").one()
        prog_ids = [p["id"] for p in row.config.get("programs", [])]
        assert len({pid.split("-")[0] + "-" + pid.split("-")[1] for pid in prog_ids}) >= 2


def test_override_edge_cases_and_custom_cn_region_apply(ws_env):
    client, TestSession = ws_env
    matrix = client.get("/api/v1/starter-bundles/matrix").json()
    south = _blocks_by_id(matrix)["cn-south"]
    orig_sub = south["subtitle"]
    assert orig_sub
    # Clearing subtitle really clears it and counts as an override
    r = client.put("/api/v1/starter-bundles/regions/cn-south", json={"subtitle": ""})
    assert r.status_code == 200
    south2 = _blocks_by_id(client.get("/api/v1/starter-bundles/matrix").json())["cn-south"]
    assert south2["subtitle"] == "" and south2["customized"] is True
    # Restoring the original value prunes the override again
    r = client.put(
        "/api/v1/starter-bundles/regions/cn-south", json={"subtitle": orig_sub}
    )
    assert r.status_code == 200
    south3 = _blocks_by_id(client.get("/api/v1/starter-bundles/matrix").json())["cn-south"]
    assert south3["subtitle"] == orig_sub and south3["customized"] is False

    # Custom domestic region: duplicate topic ids in a payload are de-duplicated
    r_create = client.post(
        "/api/v1/starter-bundles/regions",
        json={
            "board": "cn",
            "title": "自定义国内区",
            "topics": [{"label": "机器人", "source_slugs": ["cn-unitree-careers-watch"]}],
        },
    )
    assert r_create.status_code == 200, r_create.text
    rid = r_create.json()["region_id"]
    cr = next(b for b in client.get("/api/v1/starter-bundles/matrix").json()["blocks"] if b["id"] == rid)
    old_tid = cr["topics"][0]["id"]
    r_dup = client.put(
        f"/api/v1/starter-bundles/regions/{rid}",
        json={
            "topics": [
                {"id": old_tid, "label": "A", "source_slugs": ["cn-unitree-careers-watch"]},
                {"id": old_tid, "label": "B", "source_slugs": ["cn-nju-astro-watch"]},
            ]
        },
    )
    assert r_dup.status_code == 200, r_dup.text
    cr2 = next(b for b in client.get("/api/v1/starter-bundles/matrix").json()["blocks"] if b["id"] == rid)
    ids = [t["id"] for t in cr2["topics"]]
    assert len(ids) == 2 and len(set(ids)) == 2 and old_tid in ids

    # Applying a custom cn-board region yields china_only mode
    r_apply = client.post(
        "/api/v1/starter-bundles/apply-selection",
        json={
            "source_slugs": ["cn-nju-astro-watch"],
            "regions": [rid],
            "topics": ["A", "B"],
            "apply_profile": False,
        },
    )
    assert r_apply.status_code == 200, r_apply.text
    assert r_apply.json()["region_mode"] == "china_only"

    # Corrupted customization payload (null lists) must not crash the matrix
    from opportunity_radar.models import AppSetting

    with TestSession() as s:
        row = s.get(AppSetting, "starter_bundle_customizations")
        assert row is not None
        val = dict(row.value)
        val["hidden_regions"] = None
        val["region_overrides"] = None
        row.value = val
        s.commit()
    r_matrix = client.get("/api/v1/starter-bundles/matrix")
    assert r_matrix.status_code == 200
