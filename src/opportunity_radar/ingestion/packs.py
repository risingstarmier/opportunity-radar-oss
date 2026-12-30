from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import SOURCE_PACKS_DIR
from ..http import validate_url_syntax_and_host
from ..models import Opportunity, Source

_PACK_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,127}$")
BUILTIN_PACK_NAMES = frozenset(
    {
        "astronomy-opportunities",
        "astronomy-apac-mena-south",
        "ai-astro-pi-labs-watch",
        "physics-global-research",
        "cn-academic-careers",
        "china-astro-physics-research",
        "ai-tech-opportunities",
        "top-ai-companies-ats",
        "china-ai-tech-careers",
        "tech-science-social-media",
        "hk-mo-tw-research-careers",
        "russia-sg-eastasia-pack",
        "uk-ireland-anz-pack",
        "europe-four-regions-pack",
        "americas-mena-expand-pack",
    }
)

TRACK_DEFS: list[dict[str, str]] = [
    {"id": "astronomy", "emoji": "🔭", "label": "天文", "desc": "天体物理、宇宙学、星系、系外行星与望远镜观测"},
    {"id": "physics", "emoji": "⚛️", "label": "物理", "desc": "量子信息、凝聚态、高能粒子、理论与计算物理"},
    {"id": "cs", "emoji": "💻", "label": "计算机", "desc": "系统架构、开源生态、算法、芯片与软件工程"},
    {"id": "ai", "emoji": "🤖", "label": "人工智能", "desc": "大模型 LLM、Agent、视觉多模态、具身智能与顶会"},
    {"id": "career", "emoji": "💼", "label": "就业 / 实习", "desc": "校招、暑期/日常实习、科技大厂直招、科研助理 RA 与求职平台"},
]
VALID_TRACK_IDS = frozenset(t["id"] for t in TRACK_DEFS)

REGIONAL_BUNDLES: list[dict[str, Any]] = [
    {
        "id": "cn-mainland",
        "emoji": "🇨🇳",
        "title": "中国大陆",
        "group": "大中华区",
        "countries": "北京 / 上海 / 杭州 / 深圳 / 合肥 / 南京等",
        "subtitle": "中科院院所与清北科南/西湖/李政道所夏令营硕博 + 开源之夏/智源/DeepSeek/上海AI实验室/字节/阿里与国内招聘平台",
        "badge": "大陆科研与就业",
        "region_mode": "china_only",
        "radar_name": "中国大陆机会雷达",
        "focus_topic": "中国大陆天文、物理、计算机与人工智能升学、夏令营、实验室实习与全职就业",
    },
    {
        "id": "hk-mo-tw",
        "emoji": "🇭🇰",
        "title": "港澳台",
        "group": "大中华区",
        "countries": "中国香港 / 中国澳门 / 中国台湾",
        "subtitle": "香港 HKPFS 顶配政府全奖、港大/港科大/港中文/城大理大、澳门大学、台湾中研院 ASIAA & TIGP，及香港科学园/半导体与 AI 就业",
        "badge": "港澳台全奖与就业",
        "region_mode": "global",
        "radar_name": "港澳台科研与就业雷达",
        "focus_topic": "港澳台地区天文、物理、计算机与人工智能全奖硕博、暑研实习及高薪科技就业",
    },
    {
        "id": "ru-jp-kr-sg",
        "emoji": "🌏",
        "title": "俄罗斯 · 日 · 韩 · 新加坡",
        "group": "欧亚太前沿",
        "countries": "新加坡 / 日本 / 韩国 / 俄罗斯",
        "subtitle": "新加坡 NUS/NTU/A*STAR SINGA/Sea AI Lab、日本 OIST/东大 IPMU/NAOJ/RIKEN/MEXT、韩国 KAIST/KASI/IBS/GKS、俄罗斯 Skoltech/MIPT/Open Doors",
        "badge": "亚太俄全奖高地",
        "region_mode": "overseas_only",
        "radar_name": "俄日韩新加坡机会雷达",
        "focus_topic": "俄罗斯、日本、韩国与新加坡天文、物理、计算机、AI 全奖硕博及亚太科技就业",
    },
    {
        "id": "uk-ie",
        "emoji": "🇬🇧",
        "title": "英国 · 爱尔兰",
        "group": "英联邦与英语区",
        "countries": "英国 / 爱尔兰",
        "subtitle": "剑桥 Gates/IoA、牛津 Clarendon/Physics、帝国理工/爱丁堡/图灵所、DeepMind 伦敦，及爱尔兰 DIAS/TCD 与都柏林欧美科技欧洲总部就业",
        "badge": "英爱名校与伦敦都柏林就业",
        "region_mode": "overseas_only",
        "radar_name": "英国与爱尔兰机会雷达",
        "focus_topic": "英国与爱尔兰天文、物理、计算机、人工智能全奖硕博及伦敦/都柏林科技就业",
    },
    {
        "id": "au-nz",
        "emoji": "🇦🇺",
        "title": "澳大利亚 · 新西兰",
        "group": "英联邦与英语区",
        "countries": "澳大利亚 / 新西兰",
        "subtitle": "澳洲 ANU/CSIRO/Swinburne/ICRAR/八大全奖与 Atlassian/Canva 科技就业 + 新西兰奥克兰/坎特伯雷博士享本土超低学费与全奖",
        "badge": "澳新全奖与友好工签",
        "region_mode": "overseas_only",
        "radar_name": "澳大利亚与新西兰机会雷达",
        "focus_topic": "澳大利亚与新西兰天文、物理、计算机、AI 全奖硕博及科技就业机会",
    },
    {
        "id": "eu-north",
        "emoji": "❄️",
        "title": "北欧",
        "group": "欧洲大陆四区",
        "countries": "瑞典 / 丹麦 / 挪威 / 芬兰 / 冰岛",
        "subtitle": "北欧高薪雇佣制博士天花板：瑞典 Nordita/KTH、丹麦哥本哈根 NBI & DAWN、芬兰阿尔托 Aalto AI/量子、挪威奥斯陆 ITA 与北欧科技就业",
        "badge": "北欧高薪雇佣制",
        "region_mode": "overseas_only",
        "radar_name": "北欧科研与就业雷达",
        "focus_topic": "北欧（瑞典/丹麦/挪威/芬兰）天文、物理、计算机与 AI 雇佣制全奖博士及就业",
    },
    {
        "id": "eu-west",
        "emoji": "🌷",
        "title": "西欧",
        "group": "欧洲大陆四区",
        "countries": "荷兰 / 法国 / 比利时 / 卢森堡",
        "subtitle": "荷兰莱顿天文台/TU Delft QuTech 量子/ASML、法国 Inria/CNRS/巴黎高师/Mistral AI 巴黎生态、比利时 KU Leuven 免税高薪全奖博士",
        "badge": "西欧科研与巴黎AI中心",
        "region_mode": "overseas_only",
        "radar_name": "西欧科研与就业雷达",
        "focus_topic": "西欧（荷兰/法国/比利时）天文、物理、量子、计算机与 AI 全奖博士及科技就业",
    },
    {
        "id": "eu-central",
        "emoji": "🏔️",
        "title": "中欧",
        "group": "欧洲大陆四区",
        "countries": "德国 / 瑞士 / 奥地利 / 波兰 / 捷克",
        "subtitle": "瑞士 ETH/EPFL/CERN、奥地利 ISTA 全员全奖英文博士、德国马普学会 IMPRS/ESO/DESY/波茨坦 AIP 及德瑞高薪 AI 与科研就业",
        "badge": "德瑞奥顶配科研走廊",
        "region_mode": "overseas_only",
        "radar_name": "中欧（德瑞奥）机会雷达",
        "focus_topic": "中欧（德国/瑞士/奥地利）天文、物理、计算机与 AI 全奖硕博、暑研及高薪就业",
    },
    {
        "id": "eu-south",
        "emoji": "☀️",
        "title": "南欧",
        "group": "欧洲大陆四区",
        "countries": "西班牙 / 意大利 / 葡萄牙 / 希腊",
        "subtitle": "西班牙 IAC 加那利天文所/ICFO 巴塞罗那光子量子/BSC 欧洲超算中心、意大利 ICTP 的里雅斯特/SISSA/INAF、葡萄牙 IA 天文与欧盟 MSCA 全奖",
        "badge": "南欧观测台与超算全奖",
        "region_mode": "overseas_only",
        "radar_name": "南欧科研与就业雷达",
        "focus_topic": "南欧（西班牙/意大利/葡萄牙/希腊）天文、物理、超算与 AI 全奖科研及就业",
    },
    {
        "id": "north-america",
        "emoji": "🗽",
        "title": "北美（美国 + 加拿大）",
        "group": "美洲与中东",
        "countries": "美国 / 加拿大",
        "subtitle": "CfA/STScI/Flatiron/Caltech/MIT/Stanford/Fermilab/NASA JPL、加拿大 Perimeter/Mila/Vector/Dunlap + OpenAI/Anthropic 等 10 厂官方直招",
        "badge": "北美顶校与硅谷直招",
        "region_mode": "overseas_only",
        "radar_name": "北美（美加）机会雷达",
        "focus_topic": "美国与加拿大天文、物理、计算机、人工智能全奖硕博、暑研与顶级科技公司直招",
    },
    {
        "id": "south-america",
        "emoji": "🌎",
        "title": "南美",
        "group": "美洲与中东",
        "countries": "智利 / 巴西 / 阿根廷",
        "subtitle": "智利 ALMA/NOIRLab/ESO 智利/PUC & 智利大学（10% 专属大望远镜时间！）+ 巴西 ICTP-SAIFR 南美理论物理中心与圣保罗 FAPESP 全奖",
        "badge": "全球顶级观测基地与南美全奖",
        "region_mode": "overseas_only",
        "radar_name": "南美科研机会雷达",
        "focus_topic": "南美（智利/巴西/阿根廷）天文观测、物理、计算与 AI 全奖硕博及国际访学",
    },
    {
        "id": "middle-east",
        "emoji": "🏜️",
        "title": "中东",
        "group": "美洲与中东",
        "countries": "阿联酋阿布扎比 / 沙特 / 以色列 / 卡塔尔",
        "subtitle": "阿布扎比 NYUAD 天体物理 & MBZUAI 纯 AI 顶配全奖、沙特 KAUST 全员全奖与 VSRP、阿联酋 TII/G42 免税高薪 AI 就业 + 以色列魏茨曼研究所全奖",
        "badge": "中东顶配免税全奖与AI高薪",
        "region_mode": "overseas_only",
        "radar_name": "中东全奖与高薪雷达",
        "focus_topic": "中东（阿联酋/沙特/以色列/卡塔尔）天文、物理、计算机与 AI 顶配全奖及免税研发就业",
    },
]
VALID_REGION_IDS = frozenset(r["id"] for r in REGIONAL_BUNDLES)

# Backward-compatible macro starter bundle aliases (for older CLI / API callers)
STARTER_BUNDLES: list[dict[str, Any]] = [
    {
        "id": "overseas-astro-physics",
        "emoji": "🔭",
        "title": "海外天文与物理科研全奖大礼包",
        "subtitle": "覆盖欧美 + 澳洲/中东阿布扎比/日韩/智利全奖硕博、暑研、顶级大PI与 CERN/Perimeter/ICTP/马普所",
        "badge": "海外科研 · 4 包合一",
        "audience": "适合申请海外天文、天体物理、量子/凝聚态/高能物理全奖硕博与暑研的同学",
        "region_mode": "overseas_only",
        "radar_name": "海外天文与物理科研雷达",
        "focus_topic": "海外天文、天体物理与物理学全奖硕博、暑研实习、顶级实验室及国际会议",
        "pack_names": [
            "astronomy-opportunities",
            "astronomy-apac-mena-south",
            "ai-astro-pi-labs-watch",
            "physics-global-research",
        ],
    },
    {
        "id": "china-astro-physics",
        "emoji": "🇨🇳",
        "title": "国内天文与物理升学/科研就业大礼包",
        "subtitle": "中科院国家天文台/上海台/紫金山/物理所/高能所/理论所、清北中科大南大/西湖大学/李政道所 + 科学网人才",
        "badge": "国内科研 · 升学就业",
        "audience": "适合国内天文/物理优秀大学生夏令营、保研直博、Gap 年 RA 与科研院所求职者",
        "region_mode": "china_only",
        "radar_name": "国内天文与物理科研雷达",
        "focus_topic": "中国国内天文与物理高校/中科院夏令营、联培硕博、科研助理 RA、博士后与事业编岗位",
        "pack_names": ["china-astro-physics-research"],
    },
    {
        "id": "global-china-ai-cs",
        "emoji": "🤖",
        "title": "全球 + 国内 AI / 计算机科研与实习大礼包",
        "subtitle": "六大顶会 + GSoC/LFX + OpenAI/Anthropic 等 10 厂直招 + 国内智源/DeepSeek/上海AI实验室/开源之夏 + 社媒期刊",
        "badge": "AI / CS 全能 · 4 包合一",
        "audience": "适合同时盯紧国内外大模型实验室、顶会资助、开源实习与一线 AI 公司直招的 CS/AI 学生",
        "region_mode": "global",
        "radar_name": "全球 AI 与计算机机会雷达",
        "focus_topic": "国内外人工智能、大模型、Agent 与计算机科研实习、开源资助、顶会与一线科技公司直招",
        "pack_names": [
            "ai-tech-opportunities",
            "top-ai-companies-ats",
            "china-ai-tech-careers",
            "tech-science-social-media",
        ],
    },
    {
        "id": "china-ai-careers",
        "emoji": "⚡",
        "title": "国内 AI / 互联网实习、校招与就业大礼包",
        "subtitle": "开源之夏 OSPP + 智源/DeepSeek/字节Seed/阿里通义/上海AI实验室/Kimi/智谱/MiniMax/宇树 + V2EX/奇绩创坛 + 中科院/清华/北大科研目录",
        "badge": "国内就业 · 轻快开箱",
        "audience": "适合专注国内 AI 算法/研发实习、秋招春招、科研院所与 Boss直聘/牛客/实习僧协同求职的同学",
        "region_mode": "china_only",
        "radar_name": "国内 AI 与研发求职雷达",
        "focus_topic": "中国国内大模型独角兽、AI 国家实验室、互联网大厂实习校招、开源之夏与高校 AI 科研岗",
        "pack_names": ["china-ai-tech-careers"],
    },
]


def _classify_source_regions_and_tracks(entry: dict[str, Any], pack_name: str) -> tuple[set[str], set[str]]:
    """Deterministically tag any built-in source with its exact 12-region codes + 5 tracks."""
    tags = {str(t).strip().lower() for t in (entry.get("topic_tags") or []) if str(t).strip()}
    slug = str(entry.get("slug") or "").lower()
    cfg = entry.get("config") or {}
    loc = f"{cfg.get('location', '')} {entry.get('name', '')} {slug}".lower()

    regions: set[str] = set()
    for rid in VALID_REGION_IDS:
        if rid in tags:
            regions.add(rid)

    if pack_name in {"china-astro-physics-research", "china-ai-tech-careers", "cn-academic-careers"}:
        regions.add("cn-mainland")
    elif pack_name == "hk-mo-tw-research-careers":
        regions.add("hk-mo-tw")
    elif pack_name == "russia-sg-eastasia-pack":
        regions.add("ru-jp-kr-sg")
    elif pack_name == "top-ai-companies-ats":
        regions.update({"north-america", "global"})
    else:
        if tags & {"japan", "korea", "singapore", "russia"} or any(k in loc for k in ("japan", "korea", "oist", "utokyo", "kasi", "ibs", "kaist", "singapore", "russia", "skoltech", "riken")):
            regions.add("ru-jp-kr-sg")
        if tags & {"uk", "ireland"} or any(k in loc for k in ("cambridge", "oxford", "uk", "ireland", "dublin", "iop", "physicsworld")):
            regions.add("uk-ie")
        if tags & {"australia", "nz"} or any(k in loc for k in ("anu", "australia", "swinburne", "csiro", "icrar", "auckland", "zealand")):
            regions.add("au-nz")
        if tags & {"sweden", "denmark", "norway", "finland"} or any(k in loc for k in ("nordita", "aalto", "oslo", "copenhagen", "stockholm")):
            regions.add("eu-north")
        if tags & {"netherlands", "france", "belgium"} or any(k in loc for k in ("leiden", "delft", "qutech", "inria", "leuven", "france", "netherlands")):
            regions.add("eu-west")
        if tags & {"germany", "switzerland", "austria", "eso"} or any(k in loc for k in ("eso", "cern", "epfl", "eth", "ista", "aip", "imprs", "desy", "germany", "switzerland")):
            regions.add("eu-central")
        if tags & {"spain", "italy", "portugal", "greece"} or any(k in loc for k in ("iac", "icfo", "spain", "italy", "ictp", "sissa", "barcelona")):
            regions.add("eu-south")
        if tags & {"usa", "canada"} or any(k in loc for k in ("cfa", "stsci", "flatiron", "caltech", "perimeter", "aps", "mit", "stanford", "bair", "allenai")):
            regions.add("north-america")
        if tags & {"chile", "brazil", "argentina"} or any(k in loc for k in ("chile", "noirlab", "puc", "alma", "saifr", "brazil")):
            regions.add("south-america")
        if tags & {"middle_east", "uae", "saudi", "israel"} or any(k in loc for k in ("kaust", "nyuad", "abu dhabi", "weizmann", "tii", "mbzuai")):
            regions.add("middle-east")
        if slug == "apac-mena-south-astro-scholarships":
            regions.update({"au-nz", "middle-east", "ru-jp-kr-sg", "south-america"})
        if slug == "global-physics-flagship-programs":
            regions.update({"eu-central", "north-america", "eu-south"})
        if slug == "cs-ai-flagship-research-programs":
            regions.update({"north-america", "uk-ie", "eu-central", "global"})
        if not regions:
            regions.add("global")

    tracks: set[str] = set()
    if tags & {"astronomy", "eso", "astro"} or pack_name in {"astronomy-opportunities", "astronomy-apac-mena-south", "ai-astro-pi-labs-watch"}:
        tracks.add("astronomy")
    if tags & {"physics"} or ("science" in tags and pack_name != "tech-science-social-media") or pack_name == "physics-global-research":
        tracks.add("physics")
    if tags & {"cs", "opensource", "engineering", "hackathon", "competition"} or pack_name in {"ai-tech-opportunities", "top-ai-companies-ats"}:
        tracks.add("cs")
    if tags & {"ai", "llm", "agent", "cv", "ml"} or pack_name in {"ai-tech-opportunities", "top-ai-companies-ats", "china-ai-tech-careers"}:
        tracks.add("ai")
    if (
        tags & {"career", "job", "intern", "summer_intern", "remote"}
        or str(cfg.get("category_hint") or "") in {"job", "summer_intern"}
        or pack_name in {"top-ai-companies-ats", "china-ai-tech-careers"}
        or any(k in slug for k in ("job", "career", "hiring", "recruit", "intern", "vacanc", "ats-"))
    ):
        tracks.add("career")
    if not tracks:
        tracks.add("astronomy" if "astro" in pack_name else "ai")

    return regions, tracks


def source_tracks_for(src: Any, pack_name: str | None = None) -> list[str]:
    """Expose deterministic track ids (astronomy/physics/cs/ai/career) for a DB Source."""
    entry = {
        "slug": str(getattr(src, "slug", "") or ""),
        "name": str(getattr(src, "name", "") or ""),
        "topic_tags": list(getattr(src, "topic_tags", None) or []),
        "config": dict(getattr(src, "config", None) or {}),
    }
    effective_pack = str(pack_name if pack_name is not None else (getattr(src, "pack_name", "") or ""))
    _regions, tracks = _classify_source_regions_and_tracks(entry, effective_pack)
    return [str(t["id"]) for t in TRACK_DEFS if str(t["id"]) in tracks]


def _collect_all_builtin_entries(packs_dir: Path | None = None) -> list[tuple[str, dict[str, Any], set[str], set[str]]]:
    entries: list[tuple[str, dict[str, Any], set[str], set[str]]] = []
    for p in list_source_packs(packs_dir):
        if not p.get("builtin"):
            continue
        pname = str(p["name"])
        for src in p.get("sources") or []:
            regs, trks = _classify_source_regions_and_tracks(src, pname)
            entries.append((pname, src, regs, trks))
    return entries


def _compute_region_mode(selected_regions: list[str]) -> str:
    rset = set(selected_regions)
    if rset == {"cn-mainland"}:
        return "china_only"
    if not (rset & {"cn-mainland", "hk-mo-tw"}):
        return "overseas_only"
    return "global"


def _pack_path(pack_name: str, packs_dir: Path | None = None) -> Path:
    clean = pack_name.strip().lower()
    if not _PACK_NAME_RE.match(clean):
        raise ValueError("信源包标识仅允许小写字母、数字、- 和 _（长度 2–64）")
    folder = packs_dir or SOURCE_PACKS_DIR
    resolved = (folder / f"{clean}.yaml").resolve()
    if resolved.parent != folder.resolve():
        raise ValueError("非法的信源包路径")
    return resolved


def _auto_pack_name(title: str, packs_dir: Path | None = None) -> str:
    ascii_part = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")[:32]
    folder = packs_dir or SOURCE_PACKS_DIR
    if ascii_part and len(ascii_part) >= 2 and not (folder / f"{ascii_part}.yaml").exists():
        return ascii_part
    base = ascii_part if len(ascii_part) >= 2 else "custom-pack"
    suffix = hashlib.sha256((title or "pack").encode("utf-8")).hexdigest()[:6]
    candidate = f"{base}-{suffix}"
    n = 2
    while (folder / f"{candidate}.yaml").exists():
        candidate = f"{base}-{suffix}-{n}"
        n += 1
    return candidate


def list_source_packs(
    packs_dir: Path | None = None,
    *,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    folder = packs_dir or SOURCE_PACKS_DIR
    installed_slugs: set[str] = set()
    tracked_by_slug: dict[str, int] = {}
    if session is not None:
        installed_slugs = set(session.execute(select(Source.slug)).scalars().all())
        tracked_rows = session.execute(
            select(Source.slug, func.count(Opportunity.id))
            .join(Opportunity, Opportunity.source_id == Source.id)
            .where(
                Opportunity.active.is_(True),
                Opportunity.user_status.in_(["saved", "preparing", "applied"]),
            )
            .group_by(Source.slug)
        ).all()
        tracked_by_slug = {str(sl): int(cnt) for sl, cnt in tracked_rows}

    out: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not raw.get("name"):
            continue
        pname = str(raw["name"])
        sources = [s for s in (raw.get("sources") or []) if isinstance(s, dict) and s.get("slug")]
        pack_slugs = [str(s["slug"]).strip() for s in sources]
        matched = [sl for sl in pack_slugs if sl in installed_slugs]
        tracked_count = sum(tracked_by_slug.get(sl, 0) for sl in matched)
        out.append(
            {
                "name": pname,
                "title": str(raw.get("title") or pname),
                "description": str(raw.get("description") or ""),
                "builtin": pname in BUILTIN_PACK_NAMES,
                "sources_count": len(sources),
                "installed_count": len(matched),
                "is_installed": len(matched) > 0,
                "installed_slugs": matched,
                "tracked_opp_count": tracked_count,
                "sources": sources,
            }
        )
    return out


def apply_source_pack(
    session: Session,
    pack_name: str,
    *,
    lifecycle_status: str = "ACTIVE",
    packs_dir: Path | None = None,
) -> dict[str, int]:
    pack = next((p for p in list_source_packs(packs_dir) if p["name"] == pack_name), None)
    if pack is None:
        raise ValueError(f"Source pack not found: {pack_name}")
    status = lifecycle_status.upper()
    if status not in {"ACTIVE", "PROBATION"}:
        raise ValueError("lifecycle_status must be ACTIVE or PROBATION")
    created = 0
    updated = 0
    for entry in pack["sources"]:
        slug = str(entry["slug"]).strip()
        existing = session.execute(select(Source).where(Source.slug == slug)).scalar_one_or_none()
        fields = {
            "name": str(entry["name"]).strip(),
            "platform": str(entry.get("platform") or entry["name"]).strip(),
            "source_type": str(entry["source_type"]).strip(),
            "url": str(entry["url"]).strip(),
            "topic_tags": list(entry.get("topic_tags", [])),
            "reliability_tier": str(entry.get("reliability_tier", "tier2_curated")),
            "difficulty_tier": str(entry.get("difficulty_tier", "foundation")),
            "config": dict(entry.get("config", {})),
            "pack_name": pack_name,
        }
        if existing is not None:
            for key, value in fields.items():
                setattr(existing, key, value)
            updated += 1
        else:
            session.add(Source(slug=slug, lifecycle_status=status, enabled=True, **fields))
            created += 1
    session.commit()
    return {"created": created, "updated": updated, "total": len(pack["sources"])}


def uninstall_source_pack(
    session: Session,
    pack_name: str,
    *,
    packs_dir: Path | None = None,
) -> dict[str, Any]:
    """One-click uninstall: removes all sources belonging to this pack (cascading their opportunities)."""
    pack = next((p for p in list_source_packs(packs_dir) if p["name"] == pack_name), None)
    pack_slugs = {str(s["slug"]).strip() for s in (pack["sources"] if pack else [])}
    rows = session.execute(select(Source)).scalars().all()
    from ..system_health import backup_before_removing_sources

    backup_before_removing_sources(session, [
        s for s in rows if s.pack_name == pack_name or s.slug in pack_slugs
    ])
    removed = 0
    for src in rows:
        if src.pack_name == pack_name or src.slug in pack_slugs:
            session.delete(src)
            removed += 1
    session.commit()
    return {"pack_name": pack_name, "removed_sources": removed}


def create_custom_source_pack(
    *,
    name: str = "",
    title: str,
    description: str = "",
    sources: list[dict[str, Any]] | None = None,
    packs_dir: Path | None = None,
) -> dict[str, Any]:
    effective_name = name.strip().lower() if name and name.strip() else _auto_pack_name(title, packs_dir)
    path = _pack_path(effective_name, packs_dir)
    if path.exists():
        raise FileExistsError(f"信源包已存在：{effective_name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    clean_name = path.stem
    doc = {
        "name": clean_name,
        "title": title.strip() or clean_name,
        "description": description.strip() or "自定义信源包",
        "sources": sources or [],
    }
    path.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return doc


def delete_custom_source_pack(
    session: Session,
    pack_name: str,
    *,
    packs_dir: Path | None = None,
) -> dict[str, Any]:
    """Delete a user-created custom source pack YAML and uninstall its DB sources."""
    clean = pack_name.strip().lower()
    if clean in BUILTIN_PACK_NAMES:
        raise ValueError("内置官方信源包不支持删除（可使用「一键卸载」）")
    path = _pack_path(clean, packs_dir)
    if not path.exists():
        raise ValueError(f"Source pack not found: {pack_name}")
    uninstall_res = uninstall_source_pack(session, clean, packs_dir=packs_dir)
    path.unlink()
    return {"deleted_pack": clean, "removed_sources": uninstall_res["removed_sources"]}


def add_source_to_pack(
    pack_name: str,
    entry: dict[str, Any],
    *,
    session: Session | None = None,
    packs_dir: Path | None = None,
) -> dict[str, Any]:
    path = _pack_path(pack_name, packs_dir)
    if not path.exists():
        raise ValueError(f"Source pack not found: {pack_name}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    sources: list[dict[str, Any]] = [
        s for s in (raw.get("sources") or []) if isinstance(s, dict) and s.get("slug")
    ]
    slug = str(entry.get("slug") or "").strip().lower()
    if not _SLUG_RE.match(slug):
        raise ValueError("需要合法的 slug（仅小写字母、数字、- 和 _）")
    url = validate_url_syntax_and_host(str(entry.get("url") or ""))

    item = {
        "slug": slug,
        "name": str(entry.get("name") or slug).strip(),
        "platform": str(entry.get("platform") or entry.get("name") or slug).strip(),
        "source_type": str(entry.get("source_type") or "web_list").strip(),
        "url": url,
        "topic_tags": list(entry.get("topic_tags") or []),
        "reliability_tier": str(entry.get("reliability_tier") or "tier2_curated"),
        "difficulty_tier": str(entry.get("difficulty_tier") or "foundation"),
        "config": dict(entry.get("config") or {}),
    }
    sources = [s for s in sources if str(s.get("slug")).strip().lower() != slug]
    sources.append(item)
    raw["sources"] = sources
    path.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")

    synced_db = False
    if session is not None:
        has_pack_installed = (
            session.execute(select(Source).where(Source.pack_name == pack_name).limit(1)).scalar_one_or_none()
            is not None
        )
        if has_pack_installed:
            existing = session.execute(select(Source).where(Source.slug == slug)).scalar_one_or_none()
            if existing is None:
                session.add(
                    Source(
                        slug=slug,
                        name=item["name"],
                        platform=item["platform"],
                        source_type=item["source_type"],
                        url=item["url"],
                        topic_tags=item["topic_tags"],
                        config=item["config"],
                        pack_name=pack_name,
                        lifecycle_status="ACTIVE",
                        enabled=True,
                    )
                )
            else:
                existing.name = item["name"]
                existing.platform = item["platform"]
                existing.source_type = item["source_type"]
                existing.url = item["url"]
                existing.config = item["config"]
                existing.pack_name = pack_name
                existing.lifecycle_status = "ACTIVE"
                existing.enabled = True
            session.commit()
            synced_db = True

    return {"pack_name": pack_name, "slug": slug, "sources_count": len(sources), "synced_db": synced_db}


def remove_source_from_pack(
    pack_name: str,
    slug: str,
    *,
    session: Session | None = None,
    packs_dir: Path | None = None,
) -> dict[str, Any]:
    path = _pack_path(pack_name, packs_dir)
    if not path.exists():
        raise ValueError(f"Source pack not found: {pack_name}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    target = slug.strip().lower()
    old_sources = [s for s in (raw.get("sources") or []) if isinstance(s, dict)]
    new_sources = [s for s in old_sources if str(s.get("slug") or "").strip().lower() != target]
    if len(new_sources) == len(old_sources):
        raise ValueError(f"Source {slug} not in pack {pack_name}")
    raw["sources"] = new_sources
    path.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")

    if session is not None:
        src = session.execute(
            select(Source).where(Source.slug == target, Source.pack_name == pack_name)
        ).scalar_one_or_none()
        if src is not None:
            from ..system_health import backup_before_removing_sources

            backup_before_removing_sources(session, [src])
            session.delete(src)
            session.commit()

    return {"pack_name": pack_name, "removed_slug": target, "sources_count": len(new_sources)}


def list_starter_bundles(
    *,
    session: Session | None = None,
    packs_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Return all 12 regional beginner starter bundles with live source & track counts."""
    installed_slugs: set[str] = set()
    if session is not None:
        installed_slugs = set(session.execute(select(Source.slug)).scalars().all())
    all_entries = _collect_all_builtin_entries(packs_dir)

    out: list[dict[str, Any]] = []
    for rb in REGIONAL_BUNDLES:
        rid = rb["id"]
        matched = [(pn, src, trks) for pn, src, regs, trks in all_entries if rid in regs]
        matched_slugs = [str(s["slug"]) for _, s, _ in matched]
        inst_cnt = sum(1 for sl in matched_slugs if sl in installed_slugs)
        by_track = {
            t["id"]: sum(1 for _, _, trks in matched if t["id"] in trks)
            for t in TRACK_DEFS
        }
        pack_names = list(dict.fromkeys(pn for pn, _, _ in matched))
        out.append(
            {
                **rb,
                "pack_names": pack_names,
                "packs_count": len(pack_names),
                "total_sources_count": len(matched),
                "installed_sources_count": inst_cnt,
                "is_installed": len(matched) > 0 and inst_cnt >= len(matched),
                "track_counts": by_track,
                "sample_sources": [str(s["name"]) for _, s, _ in matched[:5]],
            }
        )
    return out


def get_bundle_matrix(
    *,
    session: Session | None = None,
    packs_dir: Path | None = None,
) -> dict[str, Any]:
    """Return the complete 12-Region x 5-Track catalog for the interactive Starter Bundle Composer."""
    all_entries = _collect_all_builtin_entries(packs_dir)
    global_hub_count = sum(1 for _, _, regs, _ in all_entries if "global" in regs)
    return {
        "regions": list_starter_bundles(session=session, packs_dir=packs_dir),
        "tracks": TRACK_DEFS,
        "total_curated_sources": len(all_entries),
        "global_hub_sources": global_hub_count,
    }


def _slice_catalog_config(src: dict[str, Any], selected_regions: set[str], src_regions: set[str]) -> dict[str, Any]:
    """For multi-region flagship program_catalog sources, keep only programs matching selected regions when tagged."""
    cfg = dict(src.get("config") or {})
    if cfg.get("mode") != "program_catalog" or len(src_regions - {"global"}) <= 1:
        return cfg
    programs = cfg.get("programs") or []
    filtered = []
    for p in programs:
        if not isinstance(p, dict):
            continue
        ptags = {str(t).strip().lower() for t in (p.get("tags") or []) if str(t).strip()}
        p_reg_tags = ptags & VALID_REGION_IDS
        if not p_reg_tags or (p_reg_tags & selected_regions):
            filtered.append(p)
    if filtered:
        cfg["programs"] = filtered
    return cfg


def compose_starter_bundle(
    session: Session,
    *,
    regions: list[str],
    tracks: list[str] | None = None,
    selected_slugs: list[str] | None = None,
    include_global_hubs: bool = True,
    apply_profile: bool = True,
    replace_existing: bool = False,
    dry_run: bool = False,
    packs_dir: Path | None = None,
) -> dict[str, Any]:
    """Compose and install a bespoke regional x 5-track starter bundle cleanly."""
    from ..settings import update_profile

    sel_regions = [r.strip().lower() for r in (regions or []) if r.strip().lower() in VALID_REGION_IDS]
    if not sel_regions:
        raise ValueError("请至少选择一个地区。")
    sel_tracks = [t.strip().lower() for t in (tracks or []) if t.strip().lower() in VALID_TRACK_IDS]
    if not sel_tracks:
        sel_tracks = [t["id"] for t in TRACK_DEFS]

    rset = set(sel_regions)
    tset = set(sel_tracks)
    all_entries = _collect_all_builtin_entries(packs_dir)
    allow_global = include_global_hubs and (rset != {"cn-mainland"})

    matched: list[tuple[str, dict[str, Any], set[str], set[str]]] = []
    seen_slugs: set[str] = set()
    for pname, src, s_regs, s_trks in all_entries:
        slug = str(src["slug"]).strip()
        if slug in seen_slugs:
            continue
        region_hit = bool(s_regs & rset) or (allow_global and "global" in s_regs)
        if not region_hit:
            continue
        if not (s_trks & tset):
            continue
        seen_slugs.add(slug)
        matched.append((pname, src, s_regs, s_trks))

    if selected_slugs is not None:
        requested = set(selected_slugs)
        if not requested or not requested <= seen_slugs:
            raise ValueError("请选择至少一个有效来源。名单有变化时，请刷新后重试。")
        matched = [entry for entry in matched if str(entry[1]["slug"]).strip() in requested]
    if not matched and not dry_run:
        raise ValueError("没有匹配的来源，请调整地区和方向。")

    region_labels = [next(r["title"] for r in REGIONAL_BUNDLES if r["id"] == rid) for rid in sel_regions]
    track_labels = [next(t["label"] for t in TRACK_DEFS if t["id"] == tid) for tid in sel_tracks]
    region_mode = _compute_region_mode(sel_regions)
    reg_short = " · ".join(region_labels[:3]) + (f" 等{len(region_labels)}区" if len(region_labels) > 3 else "")
    trk_short = "/".join(track_labels)
    radar_name = f"{reg_short} · {trk_short}雷达"[:44]
    focus_topic = f"{'、'.join(region_labels)}地区的{'、'.join(track_labels)}升学全奖、科研与就业机会"

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "regions": sel_regions,
            "tracks": sel_tracks,
            "region_mode": region_mode,
            "radar_name": radar_name,
            "focus_topic": focus_topic,
            "matched_count": len(matched),
            "sample_sources": [
                {
                    "slug": str(s["slug"]),
                    "name": str(s["name"]),
                    "platform": str(s.get("platform") or s["name"]),
                    "pack_name": pn,
                }
                for pn, s, _, _ in matched
            ],
        }

    removed_other = 0
    if replace_existing:
        from ..system_health import backup_before_removing_sources

        backup_before_removing_sources(session, list(session.scalars(select(Source))))
        keep_slugs = {str(s["slug"]).strip() for _, s, _, _ in matched}
        for src_row in session.execute(select(Source)).scalars().all():
            if src_row.source_type == "manual_clip":
                continue
            if src_row.slug not in keep_slugs:
                session.delete(src_row)
                removed_other += 1
        if removed_other:
            session.commit()

    created = updated = 0
    for pname, entry, s_regs, _ in matched:
        slug = str(entry["slug"]).strip()
        cfg = _slice_catalog_config(entry, rset, s_regs)
        existing = session.execute(select(Source).where(Source.slug == slug)).scalar_one_or_none()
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
        if existing is not None:
            for key, value in fields.items():
                setattr(existing, key, value)
            existing.enabled = True
            existing.lifecycle_status = "ACTIVE"
            updated += 1
        else:
            session.add(Source(slug=slug, lifecycle_status="ACTIVE", enabled=True, **fields))
            created += 1
    session.commit()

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
        "tracks": sel_tracks,
        "region_mode": region_mode,
        "radar_name": radar_name,
        "focus_topic": focus_topic,
        "created": created,
        "updated": updated,
        "removed_other": removed_other,
        "total_sources": created + updated,
        "profile": profile_updated,
        "message": (
            f"已添加 {reg_short} · {trk_short}。新增 {created} 个来源，更新 {updated} 个来源"
            + (f"（替换旧域 {removed_other} 源）" if removed_other else "")
        ),
    }


def apply_starter_bundle(
    session: Session,
    bundle_id: str,
    *,
    tracks: list[str] | None = None,
    include_global_hubs: bool = False,
    apply_profile: bool = True,
    replace_existing: bool = False,
    packs_dir: Path | None = None,
) -> dict[str, Any]:
    """Install a regional starter bundle (12 global regions) or legacy macro starter bundle."""
    from ..settings import update_profile

    clean_id = (bundle_id or "").strip().lower()
    if clean_id in VALID_REGION_IDS:
        rb = next(r for r in REGIONAL_BUNDLES if r["id"] == clean_id)
        res = compose_starter_bundle(
            session,
            regions=[clean_id],
            tracks=tracks,
            include_global_hubs=include_global_hubs,
            apply_profile=apply_profile,
            replace_existing=replace_existing,
            packs_dir=packs_dir,
        )
        return {**res, "bundle_id": clean_id, "title": rb["title"]}

    bundle = next((b for b in STARTER_BUNDLES if b["id"] == clean_id), None)
    if bundle is None:
        raise ValueError(f"未找到新手信源大礼包：{bundle_id}")

    removed_other = 0
    if replace_existing:
        from ..system_health import backup_before_removing_sources

        backup_before_removing_sources(session, list(session.scalars(select(Source))))
        target_packs = set(bundle["pack_names"])
        for src in session.execute(select(Source)).scalars().all():
            if src.source_type == "manual_clip":
                continue
            if src.pack_name not in target_packs:
                session.delete(src)
                removed_other += 1
        if removed_other:
            session.commit()

    created_total = 0
    updated_total = 0
    packs_applied: list[dict[str, Any]] = []
    for pname in bundle["pack_names"]:
        res = apply_source_pack(session, pname, lifecycle_status="ACTIVE", packs_dir=packs_dir)
        created_total += res["created"]
        updated_total += res["updated"]
        packs_applied.append({"pack": pname, **res})

    profile_updated = None
    if apply_profile:
        profile_updated = update_profile(
            session,
            {
                "radar_name": bundle["radar_name"],
                "focus_topic": bundle["focus_topic"],
                "region_mode": bundle["region_mode"],
                "wizard_completed": True,
            },
        )

    return {
        "ok": True,
        "bundle_id": bundle["id"],
        "title": bundle["title"],
        "region_mode": bundle["region_mode"],
        "packs_applied": packs_applied,
        "created": created_total,
        "updated": updated_total,
        "removed_other": removed_other,
        "total_sources": created_total + updated_total,
        "profile": profile_updated,
        "message": (
            f"已一键装载「{bundle['title']}」：{len(packs_applied)} 个精选包、"
            f"新增 {created_total} 个信源、更新 {updated_total} 个信源"
            + (f"（已清理旧域 {removed_other} 源）" if removed_other else "")
        ),
    }
