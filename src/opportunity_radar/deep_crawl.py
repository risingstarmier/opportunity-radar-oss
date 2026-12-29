from __future__ import annotations

import concurrent.futures
import logging
import re
from datetime import UTC, datetime
from typing import Any

from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.orm import Session

from .advisor import compute_profile_match
from .enrichment import enrich_opportunities
from .http import fetch_url
from .llm import LLMClient
from .models import Opportunity, Source
from .normalization import compute_content_hash, matches_region_policy, strip_html
from .settings import get_profile

logger = logging.getLogger(__name__)

_PRIORITY_PARA_RE = re.compile(
    r"(?:deadline|closing date|apply by|due date|stipend|salary|funding|scholarship|fellowship|"
    r"tuition|grant|award|travel|eligibility|requirement|qualification|gpa|visa|citizen|"
    r"international|undergraduate|master|phd|doctoral|postdoc|duration|location|"
    r"截止|资助|奖学金|薪资|津贴|全奖|要求|门槛|学历|本科|硕士|博士|国际|签证|待遇)",
    re.IGNORECASE,
)


def extract_detail_text(html: str, *, max_chars: int = 3800) -> str:
    """Extract clean, high-signal body text prioritizing funding/eligibility/deadline paragraphs."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "nav", "footer", "header", "aside"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup

    priority_blocks: list[str] = []
    regular_blocks: list[str] = []
    seen: set[str] = set()

    for el in main.find_all(["h1", "h2", "h3", "p", "li", "tr", "dd"]):
        txt = strip_html(el.get_text(" ", strip=True), max_chars=520)
        if len(txt) < 18:
            continue
        key = txt[:80].lower()
        if key in seen:
            continue
        seen.add(key)
        if _PRIORITY_PARA_RE.search(txt):
            priority_blocks.append(txt)
        else:
            regular_blocks.append(txt)

    if not priority_blocks and not regular_blocks:
        return strip_html(main.get_text(" ", strip=True), max_chars=max_chars)

    # Lead with high-signal paragraphs (funding/deadline/eligibility), then fill remaining context
    assembled: list[str] = []
    total = 0
    for block in [*priority_blocks, *regular_blocks]:
        if total + len(block) + 1 > max_chars:
            remain = max_chars - total
            if remain > 60:
                assembled.append(block[:remain])
            break
        assembled.append(block)
        total += len(block) + 1
    return "\n".join(assembled).strip()


def _fetch_one_detail(url: str) -> tuple[bool, str, str]:
    try:
        resp = fetch_url(
            url,
            timeout=14.0,
            max_retries=1,
            max_bytes=3 * 1024 * 1024,
            raise_for_status=True,
        )
        ct = (resp.headers.get("content-type") or "").lower()
        if "pdf" in ct or "octet-stream" in ct or "image/" in ct:
            return False, "", f"非网页格式（{ct.split(';')[0]}）"
        text = extract_detail_text(resp.text)
        if len(text) < 40:
            return False, "", "未能提取到有效详情正文（可能是纯前端动态页）"
        return True, text, ""
    except Exception as exc:  # noqa: BLE001
        return False, "", str(exc)[:180]


def deep_enrich_single_opportunity(
    db: Session,
    oid: int,
    *,
    force: bool = True,
    client_override: LLMClient | None = None,
) -> dict[str, Any]:
    """Fetch official detail page for 1 opportunity, persist detail_text, and run deep AI extraction."""
    opp = db.get(Opportunity, oid)
    if opp is None:
        raise ValueError(f"Opportunity not found: {oid}")

    target_url = (opp.apply_url or opp.url or "").strip()
    fetched_ok = False
    fetch_err = ""
    if force or not (opp.detail_text and len(opp.detail_text) >= 80):
        fetched_ok, text, fetch_err = _fetch_one_detail(target_url)
        if fetched_ok:
            opp.detail_text = text
            opp.detail_fetched_at = datetime.now(UTC)
            opp.content_hash = compute_content_hash(
                title=opp.title,
                summary=f"{opp.summary or ''}\n{text[:1000]}",
                institution=opp.institution,
                location=opp.location,
                deadline=opp.deadline,
                funding=opp.funding,
            )
            opp.enriched_hash = ""  # force fresh AI pass with deep detail text
            db.commit()
    else:
        fetched_ok = True

    enrich_res = enrich_opportunities(
        db,
        limit=1,
        force=True,
        target_ids=[oid],
        client_override=client_override,
    )
    db.refresh(opp)
    return {
        "ok": fetched_ok or enrich_res.get("enriched", 0) > 0,
        "id": opp.id,
        "detail_fetched": fetched_ok,
        "detail_chars": len(opp.detail_text or ""),
        "fetch_error": fetch_err,
        "enriched": enrich_res.get("enriched", 0),
        "enrich_status": enrich_res.get("status"),
        "message": (
            f"已深抓官网正文（{len(opp.detail_text or '')} 字）"
            + ("并完成精准 AI 重提炼" if enrich_res.get("enriched", 0) > 0 else f"（{enrich_res.get('message', '')}）")
            if fetched_ok
            else f"官网详情页抓取受限（{fetch_err}），"
            + ("已基于现有信息完成 AI 重提炼" if enrich_res.get("enriched", 0) > 0 else "请手动查看官网或粘贴剪藏")
        ),
    }


def deep_enrich_top_opportunities(
    db: Session,
    *,
    limit: int = 6,
    force: bool = False,
    client_override: LLMClient | None = None,
) -> dict[str, Any]:
    """Two-stage crawl: take top profile-matched candidates, concurrently fetch detail pages, then AI-enrich."""
    profile = get_profile(db)
    region_mode = str(profile.get("region_mode") or "global")
    exclude_regions = list(profile.get("exclude_regions") or [])

    rows = (
        db.execute(
            select(Opportunity)
            .join(Source, Source.id == Opportunity.source_id)
            .where(
                Opportunity.active.is_(True),
                Opportunity.user_status != "hidden",
                Opportunity.fit_label != "irrelevant",
                Source.enabled.is_(True),
                Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
            )
        )
        .scalars()
        .all()
    )

    ranked: list[tuple[Opportunity, int]] = []
    for o in rows:
        blob = f"{o.zh_title or ''} {o.title or ''} {o.institution or ''} {o.location or ''} {(o.summary or '')[:300]}"
        if not matches_region_policy(text_blob=blob, region_mode=region_mode, exclude_regions=exclude_regions):
            continue
        if not force and o.detail_fetched_at is not None and len(o.detail_text or "") >= 80:
            continue
        ms, _ = compute_profile_match(o, profile)
        ranked.append((o, ms))

    ranked.sort(key=lambda pair: (pair[1], float(pair[0].fit_score or 0.0)), reverse=True)
    targets = [o for o, _ in ranked[: max(1, min(limit, 12))]]
    if not targets:
        return {
            "ok": True,
            "crawled": 0,
            "failed": 0,
            "enriched": 0,
            "message": "Top 机会均已完成官网详情页深抓，无需重复抓取",
        }

    def _job(item: tuple[int, str]) -> tuple[int, bool, str, str]:
        oid, url = item
        ok, txt, err = _fetch_one_detail(url)
        return oid, ok, txt, err

    by_id = {o.id: o for o in targets}
    crawled_ids: list[int] = []
    failed = 0
    now = datetime.now(UTC)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for oid, ok, txt, _err in pool.map(_job, [(o.id, (o.apply_url or o.url or "").strip()) for o in targets]):
            opp = by_id[oid]
            if ok:
                opp.detail_text = txt
                opp.detail_fetched_at = now
                opp.content_hash = compute_content_hash(
                    title=opp.title,
                    summary=f"{opp.summary or ''}\n{txt[:1000]}",
                    institution=opp.institution,
                    location=opp.location,
                    deadline=opp.deadline,
                    funding=opp.funding,
                )
                opp.enriched_hash = ""
                crawled_ids.append(oid)
            else:
                failed += 1
    if crawled_ids:
        db.commit()

    enrich_res: dict[str, Any] = {"enriched": 0, "status": "skipped"}
    if crawled_ids:
        enrich_res = enrich_opportunities(
            db,
            limit=len(crawled_ids),
            force=True,
            target_ids=crawled_ids,
            client_override=client_override,
        )

    return {
        "ok": True,
        "crawled": len(crawled_ids),
        "failed": failed,
        "enriched": int(enrich_res.get("enriched") or 0),
        "message": (
            f"两阶段深抓完成：成功钻取 {len(crawled_ids)} 个官网详情页"
            + (f"（{failed} 个受限跳过）" if failed else "")
            + (f"，AI 精准重提炼 {enrich_res.get('enriched', 0)} 条" if enrich_res.get("enriched") else "")
        ),
    }
