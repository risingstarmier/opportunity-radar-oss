from __future__ import annotations

import copy
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

_SYNC_LOCK = threading.Lock()
_STATUS_PRIORITY = {"applied": 4, "preparing": 3, "saved": 2, "new": 1, "hidden": 0}


class SyncInProgressError(RuntimeError):
    """Raised when a sync is already running."""

from ..collectors.base import build_collector
from ..collectors.web_generic import is_junk_opportunity_entry
from ..employment import infer_employment_kind
from ..models import Opportunity, Source, SyncRun
from ..normalization import (
    RawOpportunity,
    canonicalize_url,
    compute_content_hash,
    dedupe_title_key,
    infer_funding_tier,
    matches_region_policy,
    normalize_category,
)
from ..progress import finish_progress, start_progress, update_progress
from ..quality import capture_source
from ..settings import get_effective_categories, get_profile
from ..subfields import classify_subfield

_ASTRO_OFFTOPIC_RE = re.compile(
    r"(?:mechanical engineering|electrical engineering|civil engineering|chemical engineering|"
    r"bioengineering|biomedical|business administration|marketing|human resources|accounting|"
    r"legal counsel|travel assistant|science presenter|administrative assistant|sales director|"
    r"机械工程|电气工程|土木工程|生物医学|差旅助理|科学讲解员|行政助理|人力资源|市场营销)",
    re.IGNORECASE,
)


def _passes_pipeline_gate(item: RawOpportunity, source: Source, profile: dict) -> bool:
    """Universal quality & domain-relevance gate before an item enters the database."""
    url = item.apply_url or item.url
    if is_junk_opportunity_entry(item.title, url, item.summary):
        return False

    cfg = source.config or {}
    blob = f"{item.title} {item.institution} {item.location} {(item.summary or '')[:500]} {url}".lower()

    inc = [str(k).strip().lower() for k in (cfg.get("include_keywords") or []) if str(k).strip()]
    if inc and not any(k in blob for k in inc):
        return False
    exc = [str(k).strip().lower() for k in (cfg.get("exclude_keywords") or []) if str(k).strip()]
    if exc and any(k in blob for k in exc):
        return False

    # Domain focus purity check: protect astronomy/physics radar from unrelated dept/admin leakage
    # while never interfering with explicitly installed CS/AI engineering sources
    src_tags = {str(t).lower() for t in (source.topic_tags or [])}
    pack_str = str(source.pack_name or "")
    is_cs_ai_src = bool(src_tags & {"ai", "cs", "engineering", "opensource", "llm", "agent"}) or pack_str in {
        "ai-tech-opportunities",
        "top-ai-companies-ats",
        "china-ai-tech-careers",
    }
    is_astro_ctx = (not is_cs_ai_src) and (
        "astronomy" in src_tags
        or pack_str.startswith(("astro", "china-astro"))
        or any(k in str(profile.get("focus_topic") or "").lower() for k in ("天文", "天体", "astro"))
    )
    return not (is_astro_ctx and _ASTRO_OFFTOPIC_RE.search(f"{item.title} {item.summary[:240]}"))


@dataclass(slots=True)
class SourceSyncResult:
    slug: str
    status: str
    fetched: int = 0
    inserted: int = 0
    updated: int = 0
    deduped: int = 0
    duration_ms: int = 0
    error: str | None = None


@dataclass(slots=True)
class SyncSummary:
    results: list[SourceSyncResult] = field(default_factory=list)

    @property
    def fetched(self) -> int:
        return sum(r.fetched for r in self.results)

    @property
    def inserted(self) -> int:
        return sum(r.inserted for r in self.results)

    @property
    def updated(self) -> int:
        return sum(r.updated for r in self.results)

    @property
    def deduped(self) -> int:
        return sum(r.deduped for r in self.results)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if r.status == "failed")


def _merge_platform_into(target: Opportunity, other_platform: str) -> None:
    other = (other_platform or "").strip()
    if not other or other == target.platform:
        return
    existing = list(target.also_platforms or [])
    if other not in existing:
        existing.append(other)
        target.also_platforms = existing


def _merge_user_state(keeper: Opportunity, dup: Opportunity) -> None:
    """Preserve user bookmarks/preparing/applied status & personal notes across merges."""
    ks = keeper.user_status or "new"
    ds = dup.user_status or "new"
    if _STATUS_PRIORITY.get(ds, 1) > _STATUS_PRIORITY.get(ks, 1):
        keeper.user_status = ds
    elif ks == "new" and ds == "hidden":
        keeper.user_status = "hidden"
        keeper.active = False

    kn = (keeper.user_note or "").strip()
    dn = (dup.user_note or "").strip()
    if dn and dn not in kn:
        keeper.user_note = f"{kn}\n{dn}".strip() if kn else dn


def dedupe_existing_opportunities(session: Session) -> int:
    """Merge cross-source & same-source duplicate active opportunities while preserving richer records & user state."""
    rows = (
        session.execute(
            select(Opportunity)
            .where(Opportunity.active.is_(True))
            .order_by(Opportunity.enriched_at.desc().nullslast(), Opportunity.id.asc())
        )
        .scalars()
        .all()
    )
    by_url: dict[str, Opportunity] = {}
    by_fp: dict[str, Opportunity] = {}
    merged = 0
    for opp in rows:
        match = by_url.get(opp.canonical_url)
        fp = dedupe_title_key(opp.title, opp.institution)
        if match is None and fp:
            match = by_fp.get(fp)
        if match is not None and match.id != opp.id:
            # Prefer user-engaged record, then AI-enriched record, then richer description
            opp_prio = _STATUS_PRIORITY.get(opp.user_status or "new", 1)
            match_prio = _STATUS_PRIORITY.get(match.user_status or "new", 1)
            prefer_opp = (
                opp_prio > match_prio
                or (
                    opp_prio == match_prio
                    and len(opp.summary or "") > len(match.summary or "") + 80
                    and not match.zh_title
                )
            )
            keeper, dup = (opp, match) if prefer_opp else (match, opp)
            _merge_user_state(keeper, dup)
            _merge_platform_into(keeper, dup.platform)
            for p in dup.also_platforms or []:
                _merge_platform_into(keeper, p)
            keeper.signal_count = max(int(keeper.signal_count or 1), 1 + len(keeper.also_platforms or []))
            keeper.tags = list(dict.fromkeys([*(keeper.tags or []), *(dup.tags or [])]))[:8]
            if (not keeper.deadline or keeper.deadline == "见官网") and dup.deadline and dup.deadline != "见官网":
                keeper.deadline = dup.deadline
            dup.active = False
            by_url[keeper.canonical_url] = keeper
            if fp:
                by_fp[fp] = keeper
            merged += 1
        else:
            by_url[opp.canonical_url] = opp
            if fp:
                by_fp[fp] = opp
    if merged:
        session.commit()
    return merged


@dataclass(slots=True)
class _SourceSnapshot:
    """Thread-safe read-only view of a Source for parallel collector fetches."""

    slug: str
    name: str
    platform: str
    source_type: str
    url: str
    topic_tags: list[str]
    config: dict


@dataclass(slots=True)
class _PrefetchedSource:
    started: datetime
    t0: float
    items: list[RawOpportunity] | None = None
    config: dict | None = None
    error: Exception | None = None


def _sync_workers() -> int:
    try:
        n = int(os.getenv("OPPORTUNITY_RADAR_SYNC_WORKERS", "8"))
    except ValueError:
        n = 8
    return max(1, min(16, n))


def _make_source_snapshot(source: Source) -> _SourceSnapshot:
    return _SourceSnapshot(
        slug=source.slug,
        name=source.name,
        platform=source.platform or "",
        source_type=source.source_type,
        url=source.url,
        topic_tags=list(source.topic_tags or []),
        config=copy.deepcopy(dict(source.config or {})),
    )


def _prefetch_snapshot(snapshot: _SourceSnapshot) -> _PrefetchedSource:
    """Network/parse phase only: runs in a worker thread, never touches the DB session."""
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    try:
        collector = build_collector(snapshot.source_type)
        items = collector.collect(snapshot, since=started)
        return _PrefetchedSource(started=started, t0=t0, items=list(items), config=snapshot.config)
    except Exception as exc:  # noqa: BLE001
        return _PrefetchedSource(started=started, t0=t0, error=exc)


def _sync_source(
    session: Session,
    source: Source,
    *,
    dry_run: bool = False,
    prefetched: _PrefetchedSource | None = None,
) -> SourceSyncResult:
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    try:
        if prefetched is not None:
            started = prefetched.started
            t0 = prefetched.t0
            if prefetched.error is not None:
                raise prefetched.error
            items = prefetched.items or []
            # Collectors may rewrite source.config (e.g. pi_watch/web_generic); persist on main thread.
            if prefetched.config is not None and prefetched.config != (source.config or {}):
                source.config = prefetched.config
        else:
            collector = build_collector(source.source_type)
            items = collector.collect(source, since=started)
        profile = get_profile(session)
        valid_cat_keys = {c["key"] for c in get_effective_categories(session)}
        region_mode = str(profile.get("region_mode") or "global")
        exclude_regions = list(profile.get("exclude_regions") or [])

        # Preload active opportunities from OTHER sources for fast cross-source dedupe
        other_opps = (
            session.execute(
                select(Opportunity).where(
                    Opportunity.active.is_(True),
                    Opportunity.source_id != source.id,
                )
            )
            .scalars()
            .all()
        )
        cross_by_url = {o.canonical_url: o for o in other_opps}
        cross_by_fp = {}
        for o in other_opps:
            fp = dedupe_title_key(o.title, o.institution)
            if fp:
                cross_by_fp[fp] = o

        inserted = updated = deduped = 0
        seen_ext: dict[str, Opportunity] = {}
        seen_url: dict[str, Opportunity] = {}
        platform_label = source.platform or source.name

        for item in items:
            url = item.apply_url or item.url
            if not url.startswith(("http://", "https://")):
                continue
            if not _passes_pipeline_gate(item, source, profile):
                continue
            blob = f"{item.title} {item.institution} {item.location} {(item.summary or '')[:400]}"
            if not matches_region_policy(
                text_blob=blob,
                region_mode=region_mode,
                exclude_regions=exclude_regions,
            ):
                continue

            can = canonicalize_url(url)
            if item.external_id:
                existing = seen_ext.get(item.external_id)
                if existing is None:
                    existing = session.execute(
                        select(Opportunity).where(
                            Opportunity.source_id == source.id,
                            Opportunity.external_id == item.external_id,
                        )
                    ).scalar_one_or_none()
            else:
                existing = seen_url.get(can)
                if existing is None:
                    existing = session.execute(
                        select(Opportunity)
                        .where(
                            Opportunity.source_id == source.id,
                            Opportunity.canonical_url == can,
                        )
                        .limit(1)
                    ).scalar_one_or_none()

            if dry_run:
                continue

            from ..events import observe

            # Cross-source dedupe check when this item is new for this source
            fp = dedupe_title_key(item.title, item.institution)
            if existing is None:
                cross_match = cross_by_url.get(can) or (cross_by_fp.get(fp) if fp else None)
                if cross_match is not None:
                    observe(session, cross_match.canonical_url, source, item)
                    _merge_platform_into(cross_match, platform_label)
                    cross_match.tags = list(
                        dict.fromkeys([*(cross_match.tags or []), *(item.tags or [])])
                    )[:8]
                    if (
                        (not cross_match.deadline or cross_match.deadline == "见官网")
                        and item.deadline
                        and item.deadline != "见官网"
                    ):
                        cross_match.deadline = item.deadline
                    cross_match.last_seen_at = datetime.now(UTC)
                    deduped += 1
                    continue

            observe(session, existing.canonical_url if existing else can, source, item)
            category = normalize_category(item.category, valid_keys=valid_cat_keys)
            src_tags_l = {str(t).lower() for t in (source.topic_tags or [])}
            pname_l = str(source.pack_name or "").lower()
            if (
                src_tags_l & {"ai", "cs", "opensource", "llm", "agent"}
                or pname_l in {"ai-tech-opportunities", "top-ai-companies-ats", "china-ai-tech-careers"}
            ):
                prefer_dom = "ai"
            elif (
                ("physics" in src_tags_l and "astronomy" not in src_tags_l)
                or pname_l.startswith("physics")
            ):
                prefer_dom = "physics"
            elif (
                "astronomy" in src_tags_l
                or pname_l.startswith(("astro", "china-astro"))
                or any(k in str(profile.get("focus_topic") or "").lower() for k in ("天文", "天体", "astro"))
            ):
                prefer_dom = "astronomy"
            else:
                prefer_dom = ""
            sf_key, sf_label = classify_subfield(
                title=item.title,
                summary=item.summary or "",
                institution=item.institution or "",
                tags=list(item.tags or source.topic_tags or []),
                prefer_domain=prefer_dom,
            )
            ch = compute_content_hash(
                title=item.title[:1000],
                summary=item.summary or None,
                institution=(item.institution or "")[:500],
                location=(item.location or "待确认")[:256],
                deadline=item.deadline,
                funding=(item.funding or "详见官网")[:500],
            )
            fields = {
                "source_id": source.id,
                "external_id": (item.external_id or None),
                "url": item.url,
                "title": item.title[:1000],
                "summary": item.summary or None,
                "category": category,
                "subfield": sf_key,
                "subfield_label": sf_label,
                "employment_meta": {
                    "kind": infer_employment_kind(
                        category=category,
                        title=item.title or "",
                        summary=item.summary or "",
                        tags=list(item.tags or source.topic_tags or []),
                        config_kind=str((source.config or {}).get("employment_kind") or ""),
                    )
                },
                "platform": platform_label,
                "institution": (item.institution or "")[:500],
                "location": (item.location or "待确认")[:256],
                "funding": (item.funding or "详见官网")[:500],
                "funding_tier": infer_funding_tier(item.funding),
                "deadline": item.deadline,
                "apply_url": url,
                "eligibility": (item.eligibility or "")[:500],
                "tags": list(dict.fromkeys(item.tags or source.topic_tags or [])),
                "raw": capture_source(
                    item.raw or {},
                    existing.raw if existing else None,
                    deadline=item.deadline,
                    funding=(item.funding or "详见官网")[:500],
                    status=existing.user_status if existing else "new",
                    checked=started,
                ),
                "fit_score": float(item.fit_score or 7.5),
                "published_at": item.published_at,
                "last_seen_at": datetime.now(UTC),
                "content_hash": ch,
                "active": True,
            }
            if existing is None:
                opp = Opportunity(canonical_url=can, first_seen_at=datetime.now(UTC), **fields)
                session.add(opp)
                if item.external_id:
                    seen_ext[item.external_id] = opp
                seen_url[can] = opp
                inserted += 1
            else:
                # Never resurrect an opportunity the user explicitly hid!
                is_hidden = existing.user_status == "hidden"
                # Preserve AI-enriched fields when content_hash hasn't changed!
                keep_ai = bool(existing.zh_title and existing.enriched_hash == ch)
                for key, value in fields.items():
                    if key == "active" and is_hidden:
                        continue
                    if key == "employment_meta" and (existing.employment_meta or keep_ai):
                        continue
                    if keep_ai and key in {
                        "category",
                        "subfield",
                        "subfield_label",
                        "location",
                        "funding",
                        "funding_tier",
                        "deadline",
                        "eligibility",
                        "fit_score",
                    }:
                        continue
                    setattr(existing, key, value)
                if is_hidden:
                    existing.active = False
                if item.external_id:
                    seen_ext[item.external_id] = existing
                seen_url[can] = existing
                updated += 1

        duration_ms = int((time.perf_counter() - t0) * 1000)
        if not dry_run:
            source.last_checked_at = started
            source.last_error = None
            source.last_fetched = len(items)
            source.last_inserted = inserted
            if (source.config or {}).get("consecutive_errors"):
                cfg_copy = dict(source.config or {})
                cfg_copy["consecutive_errors"] = 0
                source.config = cfg_copy
            session.commit()
        return SourceSyncResult(
            slug=source.slug,
            status="succeeded",
            fetched=len(items),
            inserted=inserted,
            updated=updated,
            deduped=deduped,
            duration_ms=duration_ms,
        )
    except Exception as exc:  # noqa: BLE001
        duration_ms = int((time.perf_counter() - t0) * 1000)
        if not dry_run:
            session.rollback()
            source.last_checked_at = started
            source.last_error = str(exc)[:500]
            cfg_copy = dict(source.config or {})
            cfg_copy["consecutive_errors"] = int(cfg_copy.get("consecutive_errors") or 0) + 1
            source.config = cfg_copy
            session.commit()
        return SourceSyncResult(
            slug=source.slug,
            status="failed",
            duration_ms=duration_ms,
            error=str(exc),
        )


def run_sync(
    session: Session,
    *,
    source_slug: str | None = None,
    dry_run: bool = False,
    failed_only: bool = False,
) -> SyncSummary:
    if not _SYNC_LOCK.acquire(blocking=False):
        raise SyncInProgressError("信源同步正在进行中，请稍候片刻再试")
    try:
        return _run_sync_impl(session, source_slug=source_slug, dry_run=dry_run, failed_only=failed_only)
    finally:
        _SYNC_LOCK.release()


def _run_sync_impl(
    session: Session,
    *,
    source_slug: str | None = None,
    dry_run: bool = False,
    failed_only: bool = False,
) -> SyncSummary:
    started_at = datetime.now(UTC)
    if source_slug:
        stmt = select(Source).where(Source.slug == source_slug)
    else:
        stmt = (
            select(Source)
            .where(
                Source.enabled.is_(True),
                Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
            )
            .order_by(Source.id.asc())
        )
    if failed_only:
        stmt=stmt.where(Source.last_error.is_not(None),Source.last_error!="")
    sources = session.execute(stmt).scalars().all()
    if source_slug and not sources:
        raise ValueError(f"Source not found: {source_slug}")
    summary = SyncSummary()
    if not dry_run:
        start_progress("sync", total=len(sources), label=f"准备同步 {len(sources)} 个启用信源…")
    try:
        workers = _sync_workers()
        use_parallel = not dry_run and source_slug is None and len(sources) > 1 and workers > 1
        if use_parallel:
            if not dry_run:
                update_progress(
                    "sync",
                    done=0,
                    total=len(sources),
                    label=f"正在并行同步 {len(sources)} 个启用信源…",
                )
            snapshots = [_make_source_snapshot(src) for src in sources]
            results_by_idx: dict[int, SourceSyncResult] = {}
            completed = 0
            with ThreadPoolExecutor(
                max_workers=min(workers, len(sources)),
                thread_name_prefix="or-sync",
            ) as pool:
                futures = {pool.submit(_prefetch_snapshot, snap): idx for idx, snap in enumerate(snapshots)}
                for fut in as_completed(futures):
                    idx = futures[fut]
                    try:
                        prefetched = fut.result()
                    except Exception as exc:  # noqa: BLE001 - defensive, _prefetch_snapshot catches
                        prefetched = _PrefetchedSource(
                            started=datetime.now(UTC),
                            t0=time.perf_counter(),
                            error=exc,
                        )
                    res = _sync_source(session, sources[idx], dry_run=False, prefetched=prefetched)
                    results_by_idx[idx] = res
                    completed += 1
                    update_progress(
                        "sync",
                        done=completed,
                        total=len(sources),
                        label=f"已同步 {completed} / {len(sources)} 个信源（{sources[idx].name[:28]}）",
                    )
            summary.results.extend(results_by_idx[i] for i in range(len(sources)))
        else:
            for idx, source in enumerate(sources):
                if not dry_run:
                    update_progress(
                        "sync",
                        done=idx,
                        total=len(sources),
                        label=f"正在同步 ({idx + 1}/{len(sources)})：{source.name[:36]}",
                    )
                summary.results.append(_sync_source(session, source, dry_run=dry_run))
                if not dry_run:
                    update_progress(
                        "sync",
                        done=idx + 1,
                        total=len(sources),
                        label=f"已同步 {idx + 1} / {len(sources)} 个信源",
                    )
        if not dry_run:
            update_progress("sync", done=len(sources), total=len(sources), label="正在跨源去重与重算热度…")
            dedupe_existing_opportunities(session)
            from ..heat import recompute_heat_tiers

            recompute_heat_tiers(session, auto_deep_crawl_hot=False)
            session.add(
                SyncRun(
                    started_at=started_at,
                    status=("succeeded" if not summary.failed else
                            "failed" if summary.failed == len(sources) else "partial"),
                    fetched=summary.fetched,
                    inserted=summary.inserted,
                    updated=summary.updated,
                    failed_sources=summary.failed,
                    errors=[
                        {"slug": r.slug, "error": r.error}
                        for r in summary.results
                        if r.status == "failed"
                    ],
                    finished_at=max(started_at, datetime.now(UTC)),
                )
            )
            session.commit()
    finally:
        if not dry_run:
            finish_progress("sync", label=f"新增 {summary.inserted} 条 · 更新 {summary.updated} 条 · 失败 {summary.failed} 个来源")
    return summary
