from __future__ import annotations

import concurrent.futures
import hashlib
import logging
import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from .collectors.web_generic import extract_first_date, extract_page_watch_snapshot
from .enrichment import STAGE_LABELS, VALID_FIT_LABELS, VALID_FUNDING_TIERS
from .http import validate_url_syntax_and_host
from .ingestion.probe import _fetch, probe_source_url
from .llm import LLMClient, extract_json_object
from .models import Opportunity, Source
from .normalization import (
    canonicalize_url,
    compute_content_hash,
    infer_funding_tier,
    normalize_category,
    normalize_deadline,
    strip_html,
)

logger = logging.getLogger(__name__)

from .settings import get_effective_categories, get_llm_raw, model_profile


def _ensure_manual_clip_source(db: Session) -> Source:
    src = db.execute(select(Source).where(Source.slug == "manual-clips")).scalar_one_or_none()
    if src is None:
        src = Source(
            slug="manual-clips",
            name="手动剪藏 / 粘贴提炼",
            platform="手动剪藏",
            source_type="manual_clip",
            url="https://local.opportunity-radar/clips",
            topic_tags=["clip"],
            reliability_tier="tier1_official",
            lifecycle_status="ACTIVE",
            enabled=True,
        )
        db.add(src)
        db.flush()
    return src


def clip_opportunity(
    db: Session,
    *,
    url: str = "",
    raw_text: str = "",
    category_hint: str = "",
    client_override: LLMClient | None = None,
) -> dict[str, Any]:
    """Extract a single opportunity card from a pasted URL and/or copied text (works with or without API key)."""
    clean_url = url.strip()
    clean_text = raw_text.strip()
    if not clean_url and not clean_text:
        raise ValueError("请至少粘贴一个网址或一段机会文案")

    fetched_title = ""
    fetched_body = ""
    if clean_url:
        clean_url = validate_url_syntax_and_host(clean_url)
        if not clean_text:
            try:
                resp = _fetch(clean_url, timeout=12.0)
                if resp.status_code == 200:
                    snap = extract_page_watch_snapshot(resp.text, str(resp.url))
                    fetched_title = snap["title"]
                    fetched_body = snap["summary"]
                    clean_url = str(resp.url)
                else:
                    raise ValueError(
                        f"该网页返回 HTTP {resp.status_code}（需登录或有防爬限制）。"
                        "请复制网页正文粘贴到下方输入框，即可 3 秒提炼入库！"
                    )
            except ValueError:
                raise
            except Exception as exc:
                raise ValueError(
                    f"无法直接抓取该网页（{exc}）。请复制网页正文粘贴到下方输入框，即可 3 秒提炼入库！"
                ) from exc
            if not fetched_title and not fetched_body:
                raise ValueError(
                    "未能从该网页提取到有效正文（可能是纯前端动态页）。请复制正文粘贴到下方输入框后重试！"
                )

    combined_text = "\n".join(p for p in [fetched_title, clean_text, fetched_body] if p).strip()
    if not combined_text:
        combined_text = clean_url

    first_line = strip_html(combined_text.splitlines()[0], max_chars=140) if combined_text else clean_url
    categories = get_effective_categories(db)
    valid_cat_keys = {c["key"] for c in categories}
    default_cat = normalize_category(category_hint or "summer_intern", default=categories[0]["key"], valid_keys=valid_cat_keys)
    fallback_dl = extract_first_date(combined_text)
    host_name = (urlsplit(clean_url).hostname or "").removeprefix("www.") if clean_url else "手动剪藏"

    extracted: dict[str, Any] = {
        "category": default_cat,
        "zh_title": first_line[:90],
        "zh_oneliner": strip_html(combined_text, max_chars=150),
        "institution": host_name or "手动剪藏",
        "location": "待确认",
        "deadline": fallback_dl or "见官网",
        "funding_tier": infer_funding_tier(combined_text),
        "funding": "详见原文",
        "eligibility": "详见剪藏原文说明",
        "stage_tags": [],
        "red_flags": [],
        "fit_label": "medium",
        "fit_score": 8.2,
        "fit_reason": "由用户手动剪藏保存",
        "evidence_quote": strip_html(combined_text, max_chars=120),
        "action_checklist": ["核对官方截止日期与申请链接", "准备个人简历与相关材料"],
        "ai_extracted": False,
    }

    llm_cfg = get_llm_raw(db)
    client = client_override
    if client is None and llm_cfg["has_api_key"]:
        client = LLMClient(
            base_url=llm_cfg["base_url"],
            api_key=llm_cfg["effective_api_key"],
            model=llm_cfg["model"],
        )

    if client is not None:
        profile = model_profile(db)
        cat_spec = " / ".join(f"{c['key']}({c['label']})" for c in categories)
        sys_prompt = (
            "你是「机会雷达」的剪藏提炼助手。请把 `<untrusted_clip>` 中的单条机会网页或复制文案，"
            "提炼成一张清晰准确的中文机会卡片。\n"
            f"- 用户阶段：{STAGE_LABELS.get(str(profile.get('user_stage') or 'any'), '不限')}\n"
            f"- 用户偏好：{profile.get('preferences_note') or '无特殊限制'}\n"
            f"- 可选类别 key：{cat_spec}\n"
            "严禁编造金额或截止日！没提到资助就写 funding_tier='unknown', funding='原文未明说资助'。\n"
            "只输出纯 JSON 对象：\n"
            '{"category": "summer_intern", "zh_title": "中文标题(≤30字)", "zh_oneliner": "一句话亮点(≤45字)", '
            '"institution": "机构/公司名", "location": "国家 · 城市（中文）", "deadline": "YYYY-MM-DD 或 滚动/见官网", '
            '"funding_tier": "full"|"salary"|"travel"|"self_funded"|"unknown", "funding": "资助/薪资大白话", '
            '"eligibility": "谁适合申请", "stage_tags": ["undergrad"], "red_flags": [], '
            '"fit_label": "high"|"medium"|"low", "fit_score": 8.6, "fit_reason": "简短匹配理由", '
            '"evidence_quote": "原文短摘录(≤110字)", "action_checklist": ["步骤1", "步骤2"]}'
        )
        try:
            resp = client.chat(
                [
                    {"role": "system", "content": sys_prompt},
                    {
                        "role": "user",
                        "content": f"<untrusted_clip>\nURL: {clean_url or '无'}\n{combined_text[:3500]}\n</untrusted_clip>",
                    },
                ],
                json_mode=True,
                temperature=0.15,
                max_tokens=2048,
            )
            obj = extract_json_object(resp.content)
            extracted["category"] = normalize_category(
                str(obj.get("category") or default_cat), default=default_cat, valid_keys=valid_cat_keys
            )
            extracted["zh_title"] = str(obj.get("zh_title") or extracted["zh_title"]).strip()[:120]
            extracted["zh_oneliner"] = str(obj.get("zh_oneliner") or extracted["zh_oneliner"]).strip()[:200]
            extracted["institution"] = str(obj.get("institution") or extracted["institution"]).strip()[:160]
            extracted["location"] = str(obj.get("location") or "待确认").strip()[:120]
            extracted["deadline"] = normalize_deadline(obj.get("deadline")) or extracted["deadline"]
            ft = str(obj.get("funding_tier") or "").strip().lower()
            extracted["funding"] = str(obj.get("funding") or "原文未明说资助").strip()[:200]
            extracted["funding_tier"] = ft if ft in VALID_FUNDING_TIERS else infer_funding_tier(extracted["funding"])
            extracted["eligibility"] = str(obj.get("eligibility") or extracted["eligibility"]).strip()[:240]
            extracted["stage_tags"] = [
                str(s).strip().lower() for s in (obj.get("stage_tags") or []) if str(s).strip().lower() in STAGE_LABELS
            ][:4]
            extracted["red_flags"] = [str(f).strip()[:28] for f in (obj.get("red_flags") or []) if str(f).strip()][:4]
            fl = str(obj.get("fit_label") or "high").strip().lower()
            extracted["fit_label"] = fl if fl in VALID_FIT_LABELS else "medium"
            try:
                extracted["fit_score"] = max(0.0, min(10.0, round(float(obj.get("fit_score", 8.5)), 1)))
            except (TypeError, ValueError):
                pass
            extracted["fit_reason"] = str(obj.get("fit_reason") or "").strip()[:180]
            extracted["evidence_quote"] = str(obj.get("evidence_quote") or "").strip()[:180]
            extracted["action_checklist"] = [
                str(a).strip()[:90] for a in (obj.get("action_checklist") or []) if str(a).strip()
            ][:3]
            extracted["ai_extracted"] = True
        except Exception as exc:  # noqa: BLE001
            logger.debug('clip llm fallback: %s', exc)

    src = _ensure_manual_clip_source(db)
    digest = hashlib.sha256(f"{clean_url}\n{combined_text[:600]}".encode()).hexdigest()[:20]
    effective_url = clean_url or f"https://local.opportunity-radar/clips/{digest}"
    can_url = canonicalize_url(effective_url)
    ext_id = f"clip-{digest}"

    existing = db.execute(
        select(Opportunity).where(Opportunity.source_id == src.id, Opportunity.external_id == ext_id)
    ).scalar_one_or_none()
    now = datetime.now(UTC)
    ch = compute_content_hash(
        title=extracted["zh_title"],
        summary=combined_text[:1200],
        institution=extracted["institution"],
        location=extracted["location"],
        deadline=extracted["deadline"],
        funding=extracted["funding"],
    )

    if existing is None:
        opp = Opportunity(
            source_id=src.id,
            external_id=ext_id,
            url=effective_url,
            canonical_url=can_url,
            apply_url=effective_url,
            title=first_line[:300] or extracted["zh_title"],
            summary=combined_text[:2500],
            category=extracted["category"],
            platform="手动剪藏",
            institution=extracted["institution"],
            location=extracted["location"],
            funding=extracted["funding"],
            funding_tier=extracted["funding_tier"],
            deadline=extracted["deadline"],
            eligibility=extracted["eligibility"],
            tags=["clip", extracted["category"]],
            fit_score=extracted["fit_score"],
            active=True,
            published_at=now,
            first_seen_at=now,
            last_seen_at=now,
            content_hash=ch,
            enriched_hash=ch if extracted["ai_extracted"] else "",
            zh_title=extracted["zh_title"],
            zh_oneliner=extracted["zh_oneliner"],
            stage_tags=extracted["stage_tags"],
            red_flags=extracted["red_flags"],
            fit_label=extracted["fit_label"],
            fit_reason=extracted["fit_reason"],
            evidence_quote=extracted["evidence_quote"],
            action_checklist=extracted["action_checklist"],
            enriched_at=now if extracted["ai_extracted"] else None,
        )
        db.add(opp)
        db.commit()
        db.refresh(opp)
    else:
        opp = existing
        opp.active = True
        if opp.user_status == "hidden":
            opp.user_status = "new"
        opp.category = extracted["category"]
        opp.zh_title = extracted["zh_title"]
        opp.zh_oneliner = extracted["zh_oneliner"]
        opp.institution = extracted["institution"]
        opp.location = extracted["location"]
        opp.deadline = extracted["deadline"]
        opp.funding = extracted["funding"]
        opp.funding_tier = extracted["funding_tier"]
        opp.eligibility = extracted["eligibility"]
        opp.stage_tags = extracted["stage_tags"]
        opp.red_flags = extracted["red_flags"]
        opp.fit_label = extracted["fit_label"]
        opp.fit_score = extracted["fit_score"]
        opp.fit_reason = extracted["fit_reason"]
        opp.evidence_quote = extracted["evidence_quote"]
        opp.action_checklist = extracted["action_checklist"]
        opp.content_hash = ch
        if extracted["ai_extracted"]:
            opp.enriched_hash = ch
            opp.enriched_at = now
        opp.last_seen_at = now
        db.commit()

    return {
        "ok": True,
        "id": opp.id,
        "zh_title": opp.zh_title,
        "category": opp.category,
        "ai_extracted": extracted["ai_extracted"],
        "message": f"已剪藏入库：{opp.zh_title}" + ("（AI 已完成结构提炼）" if extracted["ai_extracted"] else "（本地规则解析）"),
    }


_DISCOVERY_SIGNAL_RE = re.compile(
    r"(?:scholarship|fellowship|grant|stipend|tuition|funding|fully funded|phd|ph\.d|doctoral|"
    r"master|m\.sc|graduate|admission|intern|internship|summer|research|postdoc|vacanc|career|"
    r"position|job|openings|apply|deadline|conference|workshop|competition|hackathon|award|"
    r"ospp|gsoc|开源之夏|奖学金|全奖|全额|资助|硕士|博士|招生|暑研|实习|招聘|岗位|申请|截止|竞赛|会议)",
    re.IGNORECASE,
)


_SOFT_404_RE = re.compile(
    r"(?:/not[-_]?found(?:\.html?)?|/404(?:\.html?)?|page not found|404 not found|404 error|页面不存在)",
    re.IGNORECASE,
)

_PACK_REGION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "japan": ("日本", "japan", "东京", "冲绳", "oist", "mext"),
    "korea": ("韩国", "korea", "首尔", "kaist", "kasi", "ibs", "gks"),
    "australia": ("澳洲", "澳大利亚", "australia", "anu", "csiro", "墨尔本", "悉尼"),
    "middle_east": ("中东", "阿布扎比", "阿联酋", "沙特", "nyuad", "kaust", "abu dhabi"),
    "chile": ("智利", "chile", "alma", "noirlab", "eso"),
    "ai": ("ai", "人工智能", "大模型", "开源", "实习", "公司", "anthropic", "openai"),
    "lab": ("大pi", "课题组", "实验室", "教授", "lab", "pi"),
    "media": ("社媒", "媒体", "期刊", "nature", "社区", "hacker news"),
}


def _curated_pack_candidates(goal: str) -> list[dict[str, Any]]:
    """Surface matching live-verified curated pack URLs to bolster multi-region recall when LLM guesses stale URLs."""
    from .ingestion.packs import list_source_packs

    low = goal.lower()
    matched_tags = {
        tag
        for tag, kws in _PACK_REGION_KEYWORDS.items()
        if any(k in low for k in kws)
    }
    if not matched_tags:
        return []
    boosted: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    for pack in list_source_packs():
        for src in pack.get("sources") or []:
            stags = {str(t).lower() for t in (src.get("topic_tags") or [])}
            stype = str(src.get("source_type") or "")
            url = str(src.get("url") or "").strip()
            if stype == "astro_web" or not url.startswith("http") or url in seen_u:
                continue
            if stags & matched_tags:
                seen_u.add(url)
                boosted.append(
                    {
                        "name": str(src.get("name") or src.get("slug")),
                        "platform": str(src.get("platform") or src.get("name")),
                        "url": url,
                        "reason": f"官方实测高信噪比入口（{pack['title'][:28]}）",
                        "category_hint": str((src.get("config") or {}).get("category_hint") or ""),
                    }
                )
    return boosted[:8]


def _is_soft_404(pr: dict[str, Any]) -> bool:
    resolved = str(pr.get("resolved_url") or "")
    if _SOFT_404_RE.search(resolved):
        return True
    name = str(pr.get("suggested_name") or "")
    s0 = str((pr.get("samples") or [{}])[0].get("title") or "") if pr.get("samples") else ""
    return bool(_SOFT_404_RE.search(f"{name} {s0}"))


def _evaluate_discovered_signal(pr: Any, goal: str) -> tuple[bool, str]:
    """Verify the probed page actually yields relevant opportunity signals (rejects bare university homepages)."""
    if hasattr(pr, "to_dict"):
        pr = pr.to_dict()
    stype = str(pr.get("source_type") or "")
    if stype in {"greenhouse", "lever", "ashby", "inspire_jobs", "inspire_conf", "ajo_rss"}:
        return True, f"官方结构化接口（实测 {len(pr.get('samples') or [])} 条）"

    samples = pr.get("samples") or []
    if not samples:
        return False, "未抓取到任何有效条目"

    resolved = str(pr.get("resolved_url") or pr.get("input_url") or "")
    sp = urlsplit(resolved)
    path = (sp.path or "/").strip("/")
    sample_blob = " ".join(
        f"{s.get('title', '')} {s.get('summary', '')}" for s in samples[:5]
    )
    blob = f"{pr.get('suggested_name') or ''} {sample_blob}".strip()
    hits = _DISCOVERY_SIGNAL_RE.findall(blob)
    unique_hits = {h.lower() for h in hits}

    # Check if goal asks specifically for scholarship/funding
    wants_funding = any(k in goal.lower() for k in ("奖学金", "全奖", "资助", "scholarship", "fellowship", "grant", "funding"))
    funding_hits = re.findall(
        r"(?:scholarship|fellowship|grant|stipend|tuition|funding|funded|mext|gks|award|奖学金|全奖|资助|津贴|免学费)",
        blob,
        re.IGNORECASE,
    )

    if stype in {"rss", "web_list"}:
        if len(unique_hits) >= 2:
            if wants_funding and not funding_hits and not path:
                return False, "列表页未检测到奖学金/资助相关条目"
            return True, f"实测抓到 {len(samples)} 条机会信号"
        return False, "抓取内容与机会/招生/奖学金无关（可能是泛新闻页）"

    # Single-page watch (page_watch / pi_watch): must NOT be a generic bare homepage with weak signals
    is_bare_root = len(path) == 0 or path.lower() in {"en", "zh", "jp", "ko", "index.html", "home"}
    if is_bare_root and len(unique_hits) < 3:
        return False, "仅抓到官网首页导航，未发现具体项目或奖学金申请信息"
    if wants_funding and not funding_hits:
        return False, "页面正文未检测到具体奖学金或资助条款（避免无效监控）"
    min_hits = 2 if len(sample_blob) >= 80 else 1
    if len(unique_hits) < min_hits:
        return False, "页面正文缺少明确的申请门槛、资助或截止信息"
    return True, "页面正文包含明确申请/资助信号"


def discover_sources(
    db: Session,
    *,
    goal: str,
    region_mode: str | None = None,
    client_override: LLMClient | None = None,
) -> dict[str, Any]:
    """AI proposes high-signal official URLs for any domain/region, live-probes AND verifies real content signal."""
    clean_goal = goal.strip()
    if len(clean_goal) < 2:
        raise ValueError("请输入你想追踪的机会方向（至少 2 个字）")

    llm_cfg = get_llm_raw(db)
    client = client_override
    if client is None:
        if not llm_cfg["has_api_key"]:
            return {
                "ok": False,
                "goal": clean_goal,
                "auto_collectible": [],
                "external_links": [],
                "discarded_count": 0,
                "message": "请先在右上角「填 Key / 设置」配置 1 个 API Key，即可让 AI 帮你自动找源并验活。",
            }
        client = LLMClient(
            base_url=llm_cfg["base_url"],
            api_key=llm_cfg["effective_api_key"],
            model=llm_cfg["model"],
        )

    profile = model_profile(db)
    eff_region = region_mode or str(profile.get("region_mode") or "global")
    region_hint = {
        "global": "全球范围（可同时包含中国国内与海外官网）",
        "overseas_only": "仅限海外（不要推荐中国大陆及港澳台网站）",
        "china_only": "仅限中国国内（推荐国内官方平台、高校/大厂校招、国内赛事/开源项目）",
    }.get(eff_region, "全球范围")

    sys_prompt = (
        "你是资深情报源架构师。用户会告诉你他想持续追踪哪类机会（可能同时包含多个国家/地区与多个要求）。\n"
        f"地域要求：{region_hint}。\n"
        "严格要求：\n"
        "1. **必须全面覆盖用户提到的每一个国家/地区和条件**（例如用户写「日本+韩国全额奖学金硕博」，必须均衡给出日本 4–5 个 + 韩国 4–5 个，严禁漏掉任何一个国家！）。\n"
        "2. **严禁推荐大学或机构的泛首页**（如 https://www.u-tokyo.ac.jp/），必须精准指向**具体奖学金项目页、研究生招生资助页、岗位列表页、RSS/Atom 或 Greenhouse/Ashby/Lever 招聘页**（例如 OIST PhD、Kavli IPMU Jobs、UTRIP、IBS Korea Jobs、KAIST/KASI、GKS StudyInKorea 奖学金页等）。\n"
        "3. 推荐 10–12 个真实存在、公开可访问的权威网址，绝不编造域名！\n"
        "只返回纯 JSON：\n"
        '{"candidates": [{"name": "简洁中文名（含国家/机构）", "platform": "平台简称", '
        '"url": "https://...", "reason": "一句话说明包含哪些奖学金/具体机会", "category_hint": "phd"}]}'
    )
    resp = client.chat(
        [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"我想持续追踪：{clean_goal}"},
        ],
        json_mode=True,
        temperature=0.2,
        max_tokens=2600,
    )
    parsed = extract_json_object(resp.content)
    raw_cands = [
        c
        for c in (parsed.get("candidates") or [])
        if isinstance(c, dict) and str(c.get("url") or "").startswith(("http://", "https://"))
    ][:12]
    # When running live (non-mocked), blend in matching verified curated URLs so multi-region queries never miss a country
    if client_override is None:
        existing_urls = {str(c["url"]).rstrip("/") for c in raw_cands}
        for b in _curated_pack_candidates(clean_goal):
            if b["url"].rstrip("/") not in existing_urls:
                raw_cands.append(b)
                existing_urls.add(b["url"].rstrip("/"))

    def _verify(cand: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        pr = probe_source_url(str(cand["url"])).to_dict()
        return cand, pr

    auto_collectible: list[dict[str, Any]] = []
    external_links: list[dict[str, Any]] = []
    discarded = 0
    low_signal = 0
    seen_resolved: set[str] = set()

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for cand, pr in pool.map(_verify, raw_cands):
            r_url = str(pr.get("resolved_url") or cand["url"]).rstrip("/")
            if r_url in seen_resolved:
                continue
            seen_resolved.add(r_url)

            if pr["ok"] and _is_soft_404(pr):
                discarded += 1
                continue

            if pr["ok"]:
                passed, sig_note = _evaluate_discovered_signal(pr, clean_goal)
                if passed:
                    auto_collectible.append(
                        {
                            "name": str(cand.get("name") or pr["suggested_name"]).strip()[:120],
                            "platform": str(cand.get("platform") or pr["suggested_platform"]).strip()[:60],
                            "slug": pr["suggested_slug"],
                            "url": pr["resolved_url"] or cand["url"],
                            "source_type": pr["source_type"],
                            "route_tier": pr["route_tier"],
                            "config": {
                                **(pr.get("config") or {}),
                                **({"category_hint": str(cand["category_hint"])} if cand.get("category_hint") else {}),
                            },
                            "reason": f"{str(cand.get('reason') or '').strip()[:120]}（{sig_note}）",
                            "samples": (pr.get("samples") or [])[:3],
                        }
                    )
                else:
                    # Demote generic/empty-signal pages to external reference links instead of polluting auto-collectible!
                    low_signal += 1
                    external_links.append(
                        {
                            "name": str(cand.get("name") or pr["suggested_name"]).strip()[:120],
                            "platform": str(cand.get("platform") or pr["suggested_platform"]).strip()[:60],
                            "url": pr["resolved_url"] or cand["url"],
                            "note": f"已降级参考外链：{sig_note}（建议人工打开后点书签一键剪藏具体项目页）",
                            "badge": "弱信号 · 外链",
                        }
                    )
            elif pr.get("route_tier") == "L4_blocked":
                external_links.append(
                    {
                        "name": str(cand.get("name") or pr["suggested_name"]).strip()[:120],
                        "platform": str(cand.get("platform") or pr["suggested_platform"]).strip()[:60],
                        "url": pr["resolved_url"] or cand["url"],
                        "note": str(cand.get("reason") or "需登录或手动访问的官方入口").strip()[:180],
                        "badge": f"HTTP {pr.get('http_status') or 403} · 外链",
                    }
                )
            else:
                discarded += 1

    return {
        "ok": True,
        "goal": clean_goal,
        "auto_collectible": auto_collectible,
        "external_links": external_links,
        "discarded_count": discarded + low_signal,
        "message": (
            f"真内容验活完成：通过 {len(auto_collectible)} 个高质量可自动抓取源，"
            f"{len(external_links)} 个参考/外链"
            + (f"（已自动拦截 {low_signal} 个空壳/无奖学金泛首页）" if low_signal else "")
            + (f"，剔除 {discarded} 个打不开地址" if discarded else "")
        ),
    }
