"""Editable starter-bundle workspace: China sub-region boards, per-topic source lists
and user-created region combos.

Built-in region blocks (12 macro regions, 7 China geographic regions, 10 hot cities,
national/online and global hubs) are materialised from the curated source packs.
Users can rename / re-list / hide built-in blocks and topics, create their own
region + domain + source-list combos, and apply any selection of slugs directly.

All customisations are stored in the local ``app_settings`` table under
``starter_bundle_customizations``.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AppSetting, Source
from .packs import (
    REGIONAL_BUNDLES,
    TRACK_DEFS,
    VALID_REGION_IDS,
    VALID_TRACK_IDS,
    _collect_all_builtin_entries,
    _slice_catalog_config,
    source_tracks_for,
)

CUSTOMIZATION_KEY = "starter_bundle_customizations"

TRACK_LABELS: dict[str, str] = {td["id"]: td["label"] for td in TRACK_DEFS}

CHINA_GEO_BLOCKS: list[dict[str, Any]] = [
    {
        "id": "cn-north",
        "emoji": "🏯",
        "title": "华北",
        "group": "地理大区",
        "board": "cn",
        "countries": "北京 / 天津 / 河北 / 山西 / 内蒙古",
        "subtitle": "京津冀晋蒙：清北、中科院、智源、字节等头部机构与华北高校",
        "keywords": ["北京", "天津", "河北", "山西", "内蒙古", "石家庄", "唐山", "保定", "廊坊", "雄安", "太原", "呼和浩特", "海淀"],
    },
    {
        "id": "cn-northeast",
        "emoji": "🌲",
        "title": "东北",
        "group": "地理大区",
        "board": "cn",
        "countries": "辽宁 / 吉林 / 黑龙江",
        "subtitle": "辽吉黑：哈工大、大连理工、吉林大学、中科院长春应化所等",
        "keywords": ["辽宁", "吉林", "黑龙江", "沈阳", "大连", "长春", "哈尔滨", "鞍山", "哈工大", "大连理工"],
    },
    {
        "id": "cn-east",
        "emoji": "🌊",
        "title": "华东",
        "group": "地理大区",
        "board": "cn",
        "countries": "上海 / 江苏 / 浙江 / 安徽 / 福建 / 江西 / 山东",
        "subtitle": "沪苏浙皖闽赣鲁：上海AI实验室、交大李政道所、中科大、南大、浙大、阿里等",
        "keywords": ["上海", "江苏", "浙江", "安徽", "福建", "江西", "山东", "南京", "苏州", "无锡", "杭州", "宁波", "温州", "合肥", "厦门", "福州", "南昌", "济南", "青岛", "徐汇"],
    },
    {
        "id": "cn-central",
        "emoji": "🏮",
        "title": "华中",
        "group": "地理大区",
        "board": "cn",
        "countries": "河南 / 湖北 / 湖南",
        "subtitle": "豫鄂湘：武汉光谷、华中科大、武大、国防科大与中原高校",
        "keywords": ["河南", "湖北", "湖南", "郑州", "武汉", "长沙", "洛阳", "湘潭"],
    },
    {
        "id": "cn-south",
        "emoji": "🌴",
        "title": "华南",
        "group": "地理大区",
        "board": "cn",
        "countries": "广东 / 广西 / 海南",
        "subtitle": "粤桂琼：深圳/广州科技企业、东莞散裂中子源、中山大学与华南高校",
        "keywords": ["广东", "广西", "海南", "广州", "深圳", "珠海", "佛山", "东莞", "中山", "惠州", "南宁", "桂林", "海口", "三亚"],
    },
    {
        "id": "cn-southwest",
        "emoji": "⛰️",
        "title": "西南",
        "group": "地理大区",
        "board": "cn",
        "countries": "重庆 / 四川 / 贵州 / 云南 / 西藏",
        "subtitle": "渝川贵云藏：电子科大、川大、重庆大学、国家天文台云南天文台等",
        "keywords": ["重庆", "四川", "贵州", "云南", "西藏", "成都", "贵阳", "昆明", "拉萨", "绵阳", "宜宾"],
    },
    {
        "id": "cn-northwest",
        "emoji": "🏜️",
        "title": "西北",
        "group": "地理大区",
        "board": "cn",
        "countries": "陕西 / 甘肃 / 青海 / 宁夏 / 新疆",
        "subtitle": "陕甘青宁新：西安交大、西电、西北工业大学、中科院西安光机所等",
        "keywords": ["陕西", "甘肃", "青海", "宁夏", "新疆", "西安", "兰州", "西宁", "银川", "乌鲁木齐", "咸阳"],
    },
]

CHINA_CITY_BLOCKS: list[dict[str, Any]] = [
    {"id": "city-beijing", "emoji": "🏛️", "title": "北京", "group": "热门城市", "board": "cn", "countries": "北京", "subtitle": "清北、中科院、智源、DeepSeek、字节、智谱等总部与高校", "keywords": ["北京"]},
    {"id": "city-shanghai", "emoji": "🏙️", "title": "上海", "group": "热门城市", "board": "cn", "countries": "上海", "subtitle": "上海AI实验室、交大、复旦、上海天文台、MiniMax 等", "keywords": ["上海"]},
    {"id": "city-guangzhou", "emoji": "🌺", "title": "广州", "group": "热门城市", "board": "cn", "countries": "广州", "subtitle": "中山大学、华南理工与广州科技企业", "keywords": ["广州"]},
    {"id": "city-shenzhen", "emoji": "🚀", "title": "深圳", "group": "热门城市", "board": "cn", "countries": "深圳", "subtitle": "字节 Seed 深圳、腾讯、鹏城实验室等", "keywords": ["深圳"]},
    {"id": "city-hangzhou", "emoji": "🛶", "title": "杭州", "group": "热门城市", "board": "cn", "countries": "杭州", "subtitle": "阿里/通义、DeepSeek、智谱、宇树科技与浙江大学", "keywords": ["杭州"]},
    {"id": "city-nanjing", "emoji": "🎓", "title": "南京", "group": "热门城市", "board": "cn", "countries": "南京", "subtitle": "南京大学天文与空间科学学院、东南大学等", "keywords": ["南京"]},
    {"id": "city-hefei", "emoji": "🔬", "title": "合肥", "group": "热门城市", "board": "cn", "countries": "合肥", "subtitle": "中国科学技术大学、科学岛等离子体所等", "keywords": ["合肥"]},
    {"id": "city-chengdu", "emoji": "🐼", "title": "成都", "group": "热门城市", "board": "cn", "countries": "成都", "subtitle": "电子科技大学、四川大学与成都科技企业", "keywords": ["成都"]},
    {"id": "city-wuhan", "emoji": "🌉", "title": "武汉", "group": "热门城市", "board": "cn", "countries": "武汉", "subtitle": "华中科技大学、武汉大学与武汉光谷", "keywords": ["武汉"]},
    {"id": "city-xian", "emoji": "🗿", "title": "西安", "group": "热门城市", "board": "cn", "countries": "西安", "subtitle": "西安交通大学、西安电子科技大学、西北工业大学", "keywords": ["西安"]},
]

CHINA_ONLINE_BLOCK: dict[str, Any] = {
    "id": "cn-online",
    "emoji": "🌐",
    "title": "全国 / 线上",
    "group": "全国 / 线上",
    "board": "cn",
    "countries": "全国招聘 / 远程 / 全国性目录",
    "subtitle": "不限城市的全国性来源：OSPP 开源之夏、科学网人才、INSPIRE 中国岗位、旗舰目录等",
    "keywords": [],
}

GLOBAL_BLOCK: dict[str, Any] = {
    "id": "global",
    "emoji": "🌍",
    "title": "跨地区 / 全球",
    "group": "跨地区",
    "board": "overseas",
    "countries": "全球 / 远程 / 国际会议 / 海外直招",
    "subtitle": "全球通用来源：顶会、GSoC/LFX、海外 AI 公司直招、国际天文物理岗位与期刊",
    "region_mode": "global",
}

CHINA_GEO_IDS = frozenset(b["id"] for b in CHINA_GEO_BLOCKS + CHINA_CITY_BLOCKS) | {"cn-online"}
OVERSEAS_SECTION_ORDER = ["港澳台", "欧亚太前沿", "英联邦与英语区", "欧洲大陆四区", "美洲与中东", "跨地区", "自定义地区"]


def _normalize_block_def(raw: dict[str, Any]) -> dict[str, Any]:
    out = dict(raw)
    out.setdefault("board", "cn")
    out.setdefault("group", "")
    out.setdefault("countries", "")
    out.setdefault("subtitle", "")
    out.setdefault("region_mode", "china_only" if out["board"] == "cn" else "overseas_only")
    out.setdefault("kind", "region")
    out["builtin"] = True
    return out


def _cn_mainland_block_def() -> dict[str, Any]:
    r = next(x for x in REGIONAL_BUNDLES if x["id"] == "cn-mainland")
    return _normalize_block_def(
        {
            "id": "cn-mainland",
            "emoji": "🧭",
            "title": "中国大陆（全部）",
            "group": "国内总览",
            "board": "cn",
            "countries": r.get("countries", ""),
            "subtitle": r.get("subtitle", ""),
            "kind": "macro",
        }
    )


_SAFE_BLOCK_EMOJI = {"hk-mo-tw": "🌆", "uk-ie": "🎓", "au-nz": "🦘"}
_SAFE_BLOCK_TITLE = {"ru-jp-kr-sg": "俄罗斯 · 日韩新"}


def _overseas_block_def(r: dict[str, Any]) -> dict[str, Any]:
    group = "港澳台" if r["id"] == "hk-mo-tw" else str(r.get("group") or "海外")
    return _normalize_block_def(
        {
            "id": r["id"],
            "emoji": _SAFE_BLOCK_EMOJI.get(r["id"], r["emoji"]),
            "title": _SAFE_BLOCK_TITLE.get(r["id"], r["title"]),
            "group": group,
            "board": "overseas",
            "countries": r.get("countries", ""),
            "subtitle": r.get("subtitle", ""),
            "region_mode": r.get("region_mode", "overseas_only"),
            "kind": "region",
        }
    )


def all_block_defs() -> list[dict[str, Any]]:
    defs: list[dict[str, Any]] = [_cn_mainland_block_def()]
    defs.extend(_normalize_block_def(b) for b in CHINA_GEO_BLOCKS)
    defs.extend(_normalize_block_def(b) for b in CHINA_CITY_BLOCKS)
    defs.append(_normalize_block_def(CHINA_ONLINE_BLOCK))
    defs.extend(_overseas_block_def(r) for r in REGIONAL_BUNDLES if r["id"] != "cn-mainland")
    defs.append(_normalize_block_def(GLOBAL_BLOCK))
    return defs


def _block_def_map() -> dict[str, dict[str, Any]]:
    return {d["id"]: d for d in all_block_defs()}


def _classify_china_geo(entry: dict[str, Any], regions: set[str]) -> set[str]:
    """Return China geographic-region / hot-city / online block ids for a source."""
    if "cn-mainland" not in regions:
        return set()
    cfg = entry.get("config") or {}
    loc = str(cfg.get("location") or "")
    text = f"{loc} {entry.get('name', '')} {entry.get('slug', '')}"
    out: set[str] = set()
    for blk in CHINA_GEO_BLOCKS + CHINA_CITY_BLOCKS:
        if any(k in text for k in blk.get("keywords", [])):
            out.add(blk["id"])
    if not out or any(k in loc for k in ("全国", "远程", "线上")):
        out.add("cn-online")
    return out


def entry_block_ids(entry: dict[str, Any], regions: set[str]) -> set[str]:
    return set(regions) | _classify_china_geo(entry, regions)


def _collect_meta(packs_dir: Path | None = None) -> tuple[dict[str, dict[str, Any]], list[str]]:
    by_slug: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for pname, src, regs, trks in _collect_all_builtin_entries(packs_dir):
        slug = str(src.get("slug") or "").strip()
        if not slug or slug in by_slug:
            continue
        geo = _classify_china_geo(src, set(regs))
        by_slug[slug] = {
            "pack_name": pname,
            "entry": src,
            "regions": set(regs),
            "tracks": set(trks),
            "china_geo": geo,
            "block_ids": set(regs) | geo,
        }
        order.append(slug)
    return by_slug, order


# ---------------------------------------------------------------------------
# Customisation store (app_settings JSON)
# ---------------------------------------------------------------------------


def _empty_customizations() -> dict[str, Any]:
    return {"hidden_regions": [], "region_overrides": {}, "custom_regions": []}


def load_customizations(session: Session | None) -> dict[str, Any]:
    if session is None:
        return _empty_customizations()
    row = session.get(AppSetting, CUSTOMIZATION_KEY)
    raw = row.value if row is not None and isinstance(row.value, dict) else {}
    raw_hidden = raw.get("hidden_regions")
    hidden = (
        [str(x) for x in raw_hidden if isinstance(x, str)]
        if isinstance(raw_hidden, list)
        else []
    )
    raw_ov = raw.get("region_overrides")
    overrides = (
        {str(k): v for k, v in raw_ov.items() if isinstance(v, dict)}
        if isinstance(raw_ov, dict)
        else {}
    )
    raw_custom = raw.get("custom_regions")
    custom = (
        [v for v in raw_custom if isinstance(v, dict) and v.get("id")]
        if isinstance(raw_custom, list)
        else []
    )
    return {"hidden_regions": hidden, "region_overrides": overrides, "custom_regions": custom}


def _save_customizations(session: Session, data: dict[str, Any]) -> None:
    payload = {
        "hidden_regions": list(dict.fromkeys(str(x) for x in data.get("hidden_regions") or [])),
        "region_overrides": dict(data.get("region_overrides") or {}),
        "custom_regions": list(data.get("custom_regions") or []),
    }
    row = session.get(AppSetting, CUSTOMIZATION_KEY)
    now = datetime.now(UTC)
    if row is None:
        session.add(AppSetting(key=CUSTOMIZATION_KEY, value=payload, updated_at=now))
    else:
        row.value = payload
        row.updated_at = now
    session.commit()


def _allowed_slugs(session: Session | None, builtin_slugs: set[str]) -> set[str]:
    allowed = set(builtin_slugs)
    if session is not None:
        for slug, stype in session.execute(select(Source.slug, Source.source_type)).all():
            if stype != "manual_clip":
                allowed.add(str(slug))
    return allowed


def _norm_slug_list(raw: Any, allowed: set[str]) -> list[str]:
    out: list[str] = []
    for item in raw or []:
        s = str(item).strip()
        if s and s in allowed and s not in out:
            out.append(s)
    return out


def _validate_slug_list(raw: Any, allowed: set[str], where: str) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError(f"{where}名单格式不正确")  # noqa: TRY004
    out: list[str] = []
    for item in raw:
        s = str(item).strip()
        if not s:
            continue
        if s not in allowed:
            raise ValueError(f"{where}名单中包含未知来源：{s}")
        if s not in out:
            out.append(s)
    return out


def _extra_topic_entry(raw: dict[str, Any], allowed: set[str], *, fallback_id: str = "") -> dict[str, Any] | None:
    label = str(raw.get("label") or "").strip()
    if not label:
        return None
    tid = str(raw.get("id") or "").strip() or fallback_id
    if not tid:
        tid = f"custom-topic-{uuid.uuid4().hex[:8]}"
    slugs = _norm_slug_list(raw.get("source_slugs"), allowed)
    return {
        "id": tid,
        "emoji": str(raw.get("emoji") or "✨").strip()[:8] or "✨",
        "label": label[:40],
        "desc": str(raw.get("desc") or "").strip()[:200],
        "builtin": False,
        "source_slugs": slugs,
        "source_count": len(slugs),
        "is_custom_list": True,
        "hidden": False,
    }


# ---------------------------------------------------------------------------
# Workspace (matrix additions)
# ---------------------------------------------------------------------------


def build_bundle_workspace(session: Session | None, packs_dir: Path | None = None) -> dict[str, Any]:
    by_slug, order = _collect_meta(packs_dir)
    allowed = _allowed_slugs(session, set(by_slug))
    installed_rows: list[Source] = []
    if session is not None:
        installed_rows = [
            r
            for r in session.execute(select(Source)).scalars().all()
            if r.source_type != "manual_clip"
        ]
    installed_slugs = {str(r.slug) for r in installed_rows}
    custom = load_customizations(session)
    hidden_regions = set(custom["hidden_regions"])
    overrides = custom["region_overrides"]
    defs = all_block_defs()

    blocks: list[dict[str, Any]] = []
    for base in defs:
        bid = base["id"]
        if bid in hidden_regions:
            continue
        ov = overrides.get(bid, {})
        block_slugs = [slug for slug in order if bid in by_slug[slug]["block_ids"]]
        topic_lists = ov.get("topic_lists") if isinstance(ov.get("topic_lists"), dict) else {}
        hidden_topics = {str(x) for x in (ov.get("hidden_topics") or [])}
        topics: list[dict[str, Any]] = []
        for td in TRACK_DEFS:
            tid = td["id"]
            default_slugs = [slug for slug in block_slugs if tid in by_slug[slug]["tracks"]]
            if tid in topic_lists and isinstance(topic_lists[tid], list):
                effective = _norm_slug_list(topic_lists[tid], allowed)
                is_custom_list = True
            else:
                effective = list(default_slugs)
                is_custom_list = False
            topics.append(
                {
                    "id": tid,
                    "emoji": td["emoji"],
                    "label": td["label"],
                    "desc": td.get("desc", ""),
                    "builtin": True,
                    "source_slugs": effective,
                    "default_source_slugs": default_slugs,
                    "source_count": len(effective),
                    "is_custom_list": is_custom_list,
                    "hidden": tid in hidden_topics,
                }
            )
        for raw_et in ov.get("extra_topics") or []:
            if not isinstance(raw_et, dict):
                continue
            fallback = f"custom-topic-{uuid.uuid5(uuid.NAMESPACE_URL, bid + str(raw_et.get('label'))).hex[:8]}"
            ent = _extra_topic_entry(raw_et, allowed, fallback_id=fallback)
            if ent is not None:
                topics.append(ent)
        effective_slugs: list[str] = []
        for t in topics:
            if t.get("hidden"):
                continue
            for s in t["source_slugs"]:
                if s not in effective_slugs:
                    effective_slugs.append(s)
        blocks.append(
            {
                "id": bid,
                "emoji": str(ov.get("emoji") or base["emoji"]),
                "title": str(ov.get("title") or base["title"]),
                "board": base["board"],
                "group": base["group"],
                "kind": base["kind"],
                "countries": str(
                    ov["countries"] if "countries" in ov else base.get("countries", "")
                ),
                "subtitle": str(
                    ov["subtitle"] if "subtitle" in ov else base.get("subtitle", "")
                ),
                "builtin": True,
                "region_mode": base["region_mode"],
                "source_count": len(effective_slugs),
                "installed_count": sum(1 for s in effective_slugs if s in installed_slugs),
                "customized": bool(ov),
                "topics": topics,
            }
        )

    for cr in custom["custom_regions"]:
        bid = str(cr["id"])
        board = cr.get("board") if cr.get("board") in {"cn", "overseas"} else "overseas"
        topics = []
        for idx, raw_t in enumerate(cr.get("topics") or []):
            if not isinstance(raw_t, dict):
                continue
            fallback = f"custom-topic-{uuid.uuid5(uuid.NAMESPACE_URL, bid + str(raw_t.get('label')) + str(idx)).hex[:8]}"
            ent = _extra_topic_entry(raw_t, allowed, fallback_id=fallback)
            if ent is not None:
                topics.append(ent)
        effective_slugs = []
        for t in topics:
            for s in t["source_slugs"]:
                if s not in effective_slugs:
                    effective_slugs.append(s)
        blocks.append(
            {
                "id": bid,
                "emoji": str(cr.get("emoji") or "📍"),
                "title": str(cr.get("title") or "自定义地区"),
                "board": board,
                "group": "自定义地区",
                "kind": "custom",
                "countries": str(cr.get("countries") or ""),
                "subtitle": str(cr.get("subtitle") or ""),
                "builtin": False,
                "region_mode": "china_only" if board == "cn" else "overseas_only",
                "source_count": len(effective_slugs),
                "installed_count": sum(1 for s in effective_slugs if s in installed_slugs),
                "customized": True,
                "topics": topics,
            }
        )

    def _ids(board: str, group: str) -> list[str]:
        return [b["id"] for b in blocks if b["board"] == board and b["group"] == group]

    cn_sections = [
        {"id": "cn-all", "title": "国内总览", "region_ids": _ids("cn", "国内总览")},
        {"id": "cn-geo", "title": "地理大区", "region_ids": _ids("cn", "地理大区")},
        {"id": "cn-cities", "title": "热门城市", "region_ids": _ids("cn", "热门城市")},
        {"id": "cn-online", "title": "全国 / 线上", "region_ids": _ids("cn", "全国 / 线上")},
        {"id": "cn-custom", "title": "自定义地区", "region_ids": _ids("cn", "自定义地区")},
    ]
    overseas_sections = [
        {"id": f"os-{i}", "title": title, "region_ids": _ids("overseas", title)}
        for i, title in enumerate(OVERSEAS_SECTION_ORDER)
    ]
    boards = [
        {
            "id": "cn",
            "emoji": "🏮",
            "title": "国内",
            "sections": [s for s in cn_sections if s["region_ids"]],
        },
        {
            "id": "overseas",
            "emoji": "🌍",
            "title": "海外（含港澳台）",
            "sections": [s for s in overseas_sections if s["region_ids"]],
        },
    ]

    defs_by_id = {d["id"]: d for d in defs}
    deleted_regions = [
        {
            "id": rid,
            "emoji": defs_by_id[rid]["emoji"],
            "title": defs_by_id[rid]["title"],
            "board": defs_by_id[rid]["board"],
        }
        for rid in custom["hidden_regions"]
        if rid in defs_by_id
    ]

    catalog: list[dict[str, Any]] = []
    for slug in order:
        meta = by_slug[slug]
        entry = meta["entry"]
        cfg = entry.get("config") or {}
        catalog.append(
            {
                "slug": slug,
                "name": str(entry.get("name") or slug),
                "platform": str(entry.get("platform") or entry.get("name") or slug),
                "url": str(entry.get("url") or ""),
                "pack_name": meta["pack_name"],
                "location": str(cfg.get("location") or ""),
                "tracks": [td["id"] for td in TRACK_DEFS if td["id"] in meta["tracks"]],
                "regions": sorted(meta["regions"]),
                "china_geo": sorted(meta["china_geo"]),
                "installed": slug in installed_slugs,
                "builtin": True,
            }
        )
    for row in installed_rows:
        if str(row.slug) in by_slug:
            continue
        catalog.append(
            {
                "slug": row.slug,
                "name": row.name,
                "platform": row.platform,
                "url": row.url,
                "pack_name": row.pack_name or "",
                "location": str((row.config or {}).get("location") or ""),
                "tracks": source_tracks_for(row),
                "regions": [],
                "china_geo": [],
                "installed": True,
                "builtin": False,
            }
        )

    return {
        "blocks": blocks,
        "boards": boards,
        "catalog": catalog,
        "deleted_regions": deleted_regions,
        "has_customizations": bool(hidden_regions or overrides or custom["custom_regions"]),
    }


# ---------------------------------------------------------------------------
# Write operations: edit / delete / create presets, reset
# ---------------------------------------------------------------------------


def _validate_region_fields(payload: dict[str, Any], *, require_title: bool = False) -> dict[str, str]:
    out: dict[str, str] = {}
    if payload.get("title") is not None:
        title = str(payload["title"]).strip()
        if not title:
            raise ValueError("地区名称不能为空")
        if len(title) > 40:
            raise ValueError("地区名称不能超过 40 个字")
        out["title"] = title
    elif require_title:
        raise ValueError("地区名称不能为空")
    if payload.get("emoji") is not None:
        out["emoji"] = str(payload["emoji"]).strip()[:8]
    if payload.get("countries") is not None:
        val = str(payload["countries"]).strip()
        if len(val) > 160:
            raise ValueError("地区范围说明不能超过 160 个字")
        out["countries"] = val
    if payload.get("subtitle") is not None:
        val = str(payload["subtitle"]).strip()
        if len(val) > 400:
            raise ValueError("简介不能超过 400 个字")
        out["subtitle"] = val
    return out


def _normalize_topic_write(
    raw: Any, allowed: set[str], existing_ids: set[str], where: str
) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"{where}格式不正确")  # noqa: TRY004
    label = str(raw.get("label") or "").strip()
    if not label:
        raise ValueError("主题名称不能为空")
    if len(label) > 40:
        raise ValueError("主题名称不能超过 40 个字")
    tid = str(raw.get("id") or "").strip()
    if not tid or tid not in existing_ids:
        tid = f"custom-topic-{uuid.uuid4().hex[:8]}"
        while tid in existing_ids:
            tid = f"custom-topic-{uuid.uuid4().hex[:8]}"
    return {
        "id": tid,
        "label": label,
        "emoji": str(raw.get("emoji") or "✨").strip()[:8] or "✨",
        "desc": str(raw.get("desc") or "").strip()[:200],
        "source_slugs": _validate_slug_list(raw.get("source_slugs") or [], allowed, f"主题「{label}」"),
    }


def update_bundle_region(
    session: Session,
    region_id: str,
    payload: dict[str, Any],
    *,
    packs_dir: Path | None = None,
) -> dict[str, Any]:
    rid = (region_id or "").strip()
    if not rid:
        raise ValueError("缺少地区标识")
    by_slug, _ = _collect_meta(packs_dir)
    allowed = _allowed_slugs(session, set(by_slug))
    defs = _block_def_map()
    data = load_customizations(session)
    custom_idx = next(
        (i for i, c in enumerate(data["custom_regions"]) if str(c.get("id")) == rid), None
    )

    if custom_idx is not None:
        cr = dict(data["custom_regions"][custom_idx])
        if payload.get("hidden") is True:
            data["custom_regions"].pop(custom_idx)
            _save_customizations(session, data)
            return {"ok": True, "region_id": rid, "deleted": True, "builtin": False}
        cr.update(_validate_region_fields(payload))
        if payload.get("topics") is not None:
            topics_raw = payload["topics"]
            if not isinstance(topics_raw, list):
                raise ValueError("topics 格式不正确")
            old_ids = {
                str(t.get("id")) for t in (cr.get("topics") or []) if isinstance(t, dict)
            }
            out_topics: list[dict[str, Any]] = []
            seen_ids: set[str] = set()
            for raw_t in topics_raw:
                item = raw_t
                if isinstance(item, dict):
                    tid = str(item.get("id") or "").strip()
                    if tid and tid in seen_ids:
                        item = {**item, "id": ""}
                ent = _normalize_topic_write(item, allowed, set(old_ids) | seen_ids, "领域主题")
                seen_ids.add(ent["id"])
                out_topics.append(ent)
            if not out_topics:
                raise ValueError("自定义地区至少保留一个领域主题")
            cr["topics"] = out_topics
        data["custom_regions"][custom_idx] = cr
        _save_customizations(session, data)
        return {"ok": True, "region_id": rid, "builtin": False}

    if rid not in defs:
        raise ValueError(f"未找到地区：{rid}")

    if payload.get("hidden") is True:
        if rid not in data["hidden_regions"]:
            data["hidden_regions"].append(rid)
        _save_customizations(session, data)
        return {"ok": True, "region_id": rid, "deleted": True, "builtin": True}
    if payload.get("hidden") is False and rid in data["hidden_regions"]:
        data["hidden_regions"] = [x for x in data["hidden_regions"] if x != rid]

    ov = dict(data["region_overrides"].get(rid) or {})
    ov.update(_validate_region_fields(payload))
    if "hidden_topics" in payload and payload["hidden_topics"] is not None:
        ht = payload["hidden_topics"]
        if not isinstance(ht, list):
            raise ValueError("hidden_topics 格式不正确")
        ids = [str(x) for x in ht if str(x) in VALID_TRACK_IDS]
        ov["hidden_topics"] = list(dict.fromkeys(ids))
    if "topic_lists" in payload and payload["topic_lists"] is not None:
        tl = payload["topic_lists"]
        if not isinstance(tl, dict):
            raise ValueError("topic_lists 格式不正确")
        cur = dict(ov.get("topic_lists") or {})
        for tid_raw, slugs_raw in tl.items():
            tid = str(tid_raw)
            if tid not in VALID_TRACK_IDS:
                raise ValueError(f"未知内置主题：{tid}")
            if slugs_raw is None:
                cur.pop(tid, None)
            else:
                cur[tid] = _validate_slug_list(slugs_raw, allowed, f"主题「{TRACK_LABELS.get(tid, tid)}」")
        ov["topic_lists"] = cur
    if "extra_topics" in payload and payload["extra_topics"] is not None:
        ets = payload["extra_topics"]
        if not isinstance(ets, list):
            raise ValueError("extra_topics 格式不正确")
        old_ids = {
            str(t.get("id")) for t in (ov.get("extra_topics") or []) if isinstance(t, dict)
        }
        out_ets: list[dict[str, Any]] = []
        seen_et_ids: set[str] = set()
        for raw_t in ets:
            item = raw_t
            if isinstance(item, dict):
                tid = str(item.get("id") or "").strip()
                if tid and tid in seen_et_ids:
                    item = {**item, "id": ""}
            ent = _normalize_topic_write(item, allowed, set(old_ids) | seen_et_ids, "自定义主题")
            seen_et_ids.add(ent["id"])
            out_ets.append(ent)
        ov["extra_topics"] = out_ets
    base = defs[rid]
    for key in ("title", "emoji", "countries", "subtitle"):
        if key not in ov:
            continue
        val = str(ov.get(key) or "")
        base_val = str(base.get(key) or "")
        if key in ("title", "emoji"):
            if not val or val == base_val:
                ov.pop(key, None)
        elif val == base_val:
            ov.pop(key, None)
    if isinstance(ov.get("hidden_topics"), list) and not ov["hidden_topics"]:
        ov.pop("hidden_topics", None)
    if isinstance(ov.get("topic_lists"), dict):
        cleaned_lists: dict[str, list[str]] = {}
        for tid, slugs in ov["topic_lists"].items():
            if not isinstance(slugs, list):
                continue
            default_slugs = [
                slug
                for slug in by_slug
                if rid in by_slug[slug]["block_ids"] and tid in by_slug[slug]["tracks"]
            ]
            if sorted(slugs) == sorted(default_slugs):
                continue
            cleaned_lists[tid] = slugs
        if cleaned_lists:
            ov["topic_lists"] = cleaned_lists
        else:
            ov.pop("topic_lists", None)
    if isinstance(ov.get("extra_topics"), list) and not ov["extra_topics"]:
        ov.pop("extra_topics", None)
    if ov:
        data["region_overrides"][rid] = ov
    else:
        data["region_overrides"].pop(rid, None)
    _save_customizations(session, data)
    return {"ok": True, "region_id": rid, "builtin": True}


def delete_bundle_region(session: Session, region_id: str) -> dict[str, Any]:
    rid = (region_id or "").strip()
    if not rid:
        raise ValueError("缺少地区标识")
    data = load_customizations(session)
    idx = next(
        (i for i, c in enumerate(data["custom_regions"]) if str(c.get("id")) == rid), None
    )
    if idx is not None:
        data["custom_regions"].pop(idx)
        _save_customizations(session, data)
        return {"ok": True, "region_id": rid, "deleted": True, "builtin": False}
    if rid not in _block_def_map():
        raise ValueError(f"未找到地区：{rid}")
    if rid not in data["hidden_regions"]:
        data["hidden_regions"].append(rid)
    _save_customizations(session, data)
    return {"ok": True, "region_id": rid, "deleted": True, "builtin": True}


def create_bundle_region(
    session: Session, payload: dict[str, Any], *, packs_dir: Path | None = None
) -> dict[str, Any]:
    board = str(payload.get("board") or "cn").strip().lower()
    if board not in {"cn", "overseas"}:
        raise ValueError("板块只能选择国内或海外")
    fields = _validate_region_fields({**payload, "title": payload.get("title") or ""}, require_title=True)
    topics_raw = payload.get("topics")
    if not isinstance(topics_raw, list) or not topics_raw:
        raise ValueError("请至少配置一个领域主题")
    by_slug, _ = _collect_meta(packs_dir)
    allowed = _allowed_slugs(session, set(by_slug))
    data = load_customizations(session)
    existing_ids = set(_block_def_map()) | {str(c.get("id")) for c in data["custom_regions"]}
    rid = f"custom-{uuid.uuid4().hex[:8]}"
    while rid in existing_ids:
        rid = f"custom-{uuid.uuid4().hex[:8]}"
    topics: list[dict[str, Any]] = []
    for raw_t in topics_raw:
        cur_ids = {t["id"] for t in topics}
        topics.append(_normalize_topic_write(raw_t, allowed, cur_ids, "领域主题"))
    entry = {
        "id": rid,
        "board": board,
        "emoji": fields.get("emoji") or "📍",
        "title": fields["title"],
        "countries": fields.get("countries", ""),
        "subtitle": fields.get("subtitle", ""),
        "topics": topics,
    }
    data["custom_regions"].append(entry)
    _save_customizations(session, data)
    return {"ok": True, "region_id": rid, "block": entry}


def reset_bundle_customizations(session: Session) -> dict[str, Any]:
    _save_customizations(session, _empty_customizations())
    return {"ok": True}


# ---------------------------------------------------------------------------
# Apply an explicit selection of source slugs
# ---------------------------------------------------------------------------


def _region_info_lookup(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for d in all_block_defs():
        ov = data["region_overrides"].get(d["id"]) or {}
        out[d["id"]] = {
            "title": str(ov.get("title") or d["title"]),
            "emoji": str(ov.get("emoji") or d["emoji"]),
            "board": d["board"],
        }
    for c in data["custom_regions"]:
        board = c.get("board") if c.get("board") in {"cn", "overseas"} else "overseas"
        out[str(c["id"])] = {
            "title": str(c.get("title") or "自定义地区"),
            "emoji": str(c.get("emoji") or "📍"),
            "board": board,
        }
    return out


def _topic_label_lookup(data: dict[str, Any]) -> dict[str, str]:
    out = dict(TRACK_LABELS)
    for ov in data["region_overrides"].values():
        for et in ov.get("extra_topics") or []:
            if isinstance(et, dict) and et.get("id") and et.get("label"):
                out[str(et["id"])] = str(et["label"])
    for c in data["custom_regions"]:
        for t in c.get("topics") or []:
            if isinstance(t, dict) and t.get("id") and t.get("label"):
                out[str(t["id"])] = str(t["label"])
    return out


def _region_mode_for_selection(regions: list[str], info: dict[str, dict[str, Any]]) -> str:
    boards: set[str] = set()
    for rid in regions:
        meta = info.get(rid)
        if meta is None:
            continue
        if meta["board"] == "cn":
            boards.add("cn")
        elif rid == "hk-mo-tw":
            boards.add("hk")
        else:
            boards.add("os")
    if not boards:
        return "global"
    if boards <= {"cn"}:
        return "china_only"
    if "cn" in boards or "hk" in boards:
        return "global"
    return "overseas_only"


def apply_bundle_selection(
    session: Session,
    *,
    source_slugs: list[str],
    regions: list[str] | None = None,
    topics: list[str] | None = None,
    apply_profile: bool = True,
    replace_existing: bool = False,
    packs_dir: Path | None = None,
) -> dict[str, Any]:
    """Install exactly the given source slugs (honouring user-edited lists)."""
    from ..settings import update_profile

    by_slug, _ = _collect_meta(packs_dir)
    db_rows = {
        str(r.slug): r
        for r in session.execute(select(Source)).scalars().all()
        if r.source_type != "manual_clip"
    }
    requested: list[str] = []
    for raw in source_slugs or []:
        slug = str(raw).strip()
        if not slug or slug in requested:
            continue
        if slug not in by_slug and slug not in db_rows:
            raise ValueError(f"未知来源：{slug}")
        requested.append(slug)
    if not requested:
        raise ValueError("请至少选择一个来源。")

    sel_regions = [str(r).strip() for r in (regions or []) if str(r).strip()]
    sel_topics = [str(t).strip() for t in (topics or []) if str(t).strip()]

    slice_regions = set(sel_regions) & set(VALID_REGION_IDS)
    data = load_customizations(session)
    info = _region_info_lookup(data)
    cn_selected = any(
        r in CHINA_GEO_IDS or r == "cn-mainland" or (info.get(r) or {}).get("board") == "cn"
        for r in sel_regions
    )
    if cn_selected:
        slice_regions.add("cn-mainland")

    removed_other = 0
    if replace_existing:
        from ..system_health import backup_before_removing_sources

        rows_all = list(session.scalars(select(Source)))
        backup_before_removing_sources(session, rows_all)
        for src_row in rows_all:
            if src_row.source_type == "manual_clip":
                continue
            if src_row.slug not in requested:
                session.delete(src_row)
                removed_other += 1
        # Deletions and additions must commit together.
        session.flush()

    created = updated = 0
    for slug in requested:
        if slug in by_slug:
            meta = by_slug[slug]
            pname = meta["pack_name"]
            entry = meta["entry"]
            s_regs = meta["regions"]
            if slice_regions & (s_regs - {"global"}):
                cfg = _slice_catalog_config(entry, slice_regions, s_regs)
            else:
                cfg = dict(entry.get("config") or {})
            fields = {
                "name": str(entry["name"]).strip(),
                "platform": str(entry.get("platform") or entry["name"]).strip(),
                "source_type": str(entry["source_type"]).strip(),
                "url": str(entry["url"]).strip(),
                "topic_tags": list(entry.get("topic_tags", [])),
                "reliability_tier": str(entry.get("reliability_tier", "tier2_curated")),
                "difficulty_tier": str(entry.get("difficulty_tier", "foundation")),
                "config": cfg,
                "pack_name": pname,
            }
            existing = session.execute(select(Source).where(Source.slug == slug)).scalar_one_or_none()
            if existing is not None:
                for key, value in fields.items():
                    setattr(existing, key, value)
                existing.enabled = True
                existing.lifecycle_status = "ACTIVE"
                updated += 1
            else:
                session.add(Source(slug=slug, lifecycle_status="ACTIVE", enabled=True, **fields))
                created += 1
        else:
            row = db_rows.get(slug)
            if row is None:
                continue
            row.enabled = True
            row.lifecycle_status = "ACTIVE"
            updated += 1
    session.commit()

    topic_labels_map = _topic_label_lookup(data)
    region_labels = [info[r]["title"] for r in sel_regions if r in info] or ["自定义"]
    topic_labels: list[str] = []
    for t in sel_topics:
        label = topic_labels_map.get(t) or topic_labels_map.get(t.lower()) or t
        if label and label not in topic_labels:
            topic_labels.append(label)
    if not topic_labels:
        topic_labels = ["精选"]
    region_mode = _region_mode_for_selection(sel_regions, info)
    reg_short = " · ".join(region_labels[:3]) + (
        f" 等{len(region_labels)}区" if len(region_labels) > 3 else ""
    )
    trk_short = "/".join(topic_labels[:3]) + (
        f" 等{len(topic_labels)}域" if len(topic_labels) > 3 else ""
    )
    radar_name = f"{reg_short} · {trk_short}雷达"[:44]
    focus_topic = f"{'、'.join(region_labels)}地区的{'、'.join(topic_labels)}机会"

    profile_updated = None
    if apply_profile:
        profile_updated = update_profile(
            session,
            {
                "radar_name": radar_name,
                "focus_topic": focus_topic,
                "region_mode": region_mode,
                "wizard_completed": True,
            },
        )

    return {
        "ok": True,
        "regions": sel_regions,
        "topics": sel_topics,
        "region_mode": region_mode,
        "radar_name": radar_name,
        "focus_topic": focus_topic,
        "created": created,
        "updated": updated,
        "removed_other": removed_other,
        "total_sources": created + updated,
        "profile": profile_updated,
        "message": (
            f"已添加 {reg_short} · {trk_short}：新增 {created} 个来源，更新 {updated} 个来源"
            + (f"（替换旧域 {removed_other} 源）" if removed_other else "")
        ),
    }
