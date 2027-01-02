from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from .collectors.web_generic import is_junk_opportunity_entry
from .config import DESKTOP_PROTECTED
from .db import engine
from .heat import recompute_heat_tiers
from .ingestion.packs import list_source_packs
from .ingestion.probe import probe_source_url
from .ingestion.sync import _ASTRO_OFFTOPIC_RE, _sync_source, dedupe_existing_opportunities
from .memory import archive_expired_opportunities, rebuild_preference_memory
from .models import AppSetting, Opportunity, Source, SyncRun
from .settings import add_custom_external_link, get_profile
from .subfields import classify_subfield

_BACKUP_NAME_RE = re.compile(r"^radar-\d{8}-\d{6}-[a-z0-9_-]{1,32}\.db$")
_LEGACY_MIXED_AI_SLUGS = frozenset({"pi-mit-csail-jobs", "pi-stanford-hai-watch"})


def _sqlite_db_path() -> Path | None:
    url = engine.url
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        return None
    return Path(url.database).resolve()


def _backups_dir() -> Path | None:
    dbp = _sqlite_db_path()
    if dbp is None:
        return None
    d = dbp.parent / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def create_db_backup(tag: str = "manual", *, db: Session | None = None) -> dict[str, Any]:
    """Create a crash-safe hot SQLite snapshot via sqlite3.backup() (safe during live WAL)."""
    if db is not None:
        url = db.get_bind().url
        name = url.database if url.get_backend_name() == "sqlite" else None
        dbp = Path(name).resolve() if name and name != ":memory:" else None
    else:
        dbp = _sqlite_db_path()
    if dbp is None or not dbp.is_file():
        return {"ok": False, "filename": "", "message": "当前非本地文件 SQLite 数据库，跳过文件快照"}

    bdir = dbp.parent / "backups"
    bdir.mkdir(exist_ok=True)
    safe_tag = re.sub(r"[^a-z0-9_-]+", "-", (tag or "manual").lower()).strip("-")[:28] or "manual"
    ts = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    fname = f"radar-{ts}-{safe_tag[:24]}-{datetime.now(UTC).microsecond:06d}.db"
    dest = bdir / fname

    src_conn = sqlite3.connect(str(dbp), timeout=15)
    dst_conn = sqlite3.connect(str(dest), timeout=15)
    try:
        src_conn.backup(dst_conn)
        if dst_conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("备份未通过检查，操作已停止。")
    finally:
        dst_conn.close()
        src_conn.close()

    # Keep latest 12 rolling backups to bound disk usage
    all_snaps = sorted(bdir.glob("radar-*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in all_snaps[12:]:
        try:
            old.unlink()
        except OSError:
            pass

    size_kb = round(dest.stat().st_size / 1024.0, 1)
    return {
        "ok": True,
        "filename": fname,
        "size_kb": size_kb,
        "created_at": datetime.now(UTC).isoformat(),
        "message": f"已创建安全快照 {fname}（{size_kb} KB）",
    }


def _require_backup(tag: str, db: Session | None = None) -> dict[str, Any]:
    try:
        backup = create_db_backup(tag, db=db)
    except (OSError, sqlite3.Error) as exc:
        raise ValueError("备份失败，未执行操作。请检查数据目录权限和剩余空间。") from exc
    if not backup.get("ok") or not backup.get("filename"):
        raise ValueError("未能创建本地备份，操作已停止。")
    return backup


def backup_before_removing_sources(db: Session, sources: list[Source]) -> None:
    """A source deletion cascades to application records."""
    if any(_protected(opp) for source in sources for opp in source.opportunities):
        _require_backup("pre-source-removal", db)


def _protected(opp: Opportunity) -> bool:
    return opp.user_status != "new" or bool(opp.user_note)


def list_db_backups() -> list[dict[str, Any]]:
    bdir = _backups_dir()
    if bdir is None or not bdir.exists():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(bdir.glob("radar-*.db"), key=lambda x: x.stat().st_mtime, reverse=True):
        if not _BACKUP_NAME_RE.match(p.name):
            continue
        st = p.stat()
        out.append(
            {
                "filename": p.name,
                "size_kb": round(st.st_size / 1024.0, 1),
                "created_at": datetime.fromtimestamp(st.st_mtime, tz=UTC).isoformat(),
            }
        )
    return out[:12]


def restore_db_backup(filename: str) -> dict[str, Any]:
    """Safely restore a verified backup snapshot using sqlite3.backup() after taking a pre-restore safety copy."""
    clean = (filename or "").strip()
    if not _BACKUP_NAME_RE.match(clean):
        raise ValueError("非法的快照文件名")
    dbp = _sqlite_db_path()
    bdir = _backups_dir()
    if dbp is None or bdir is None:
        raise ValueError("当前数据库不支持本地快照回滚")
    src_snap = (bdir / clean).resolve()
    if src_snap.parent != bdir.resolve() or not src_snap.exists():
        raise ValueError(f"未找到快照文件：{clean}")

    # Verify snapshot integrity BEFORE overwriting live DB
    chk = sqlite3.connect(str(src_snap), timeout=10)
    try:
        res = chk.execute("PRAGMA integrity_check(1)").fetchone()
        if not res or str(res[0]).lower() != "ok":
            raise ValueError(f"快照文件完整性校验未通过：{res}")
    finally:
        chk.close()

    if DESKTOP_PROTECTED:
        from .desktop_secrets import protect_existing

        try:
            protect_existing(src_snap)
        except Exception as exc:
            raise ValueError("快照内的设置无法由当前用户账户解密。") from exc
    engine.dispose()

    snap_conn = sqlite3.connect(str(src_snap), timeout=15)
    live_conn = sqlite3.connect(str(dbp), timeout=15)
    try:
        safety = _require_backup("pre-restore")
        snap_conn.backup(live_conn)
    finally:
        live_conn.close()
        snap_conn.close()

    from .search_index import initialize

    initialize(engine)
    return {
        "ok": True,
        "restored": clean,
        "safety_backup": safety.get("filename", ""),
        "message": f"已安全回滚至快照 {clean}（回滚前已自动备份为 {safety.get('filename', '无')}）",
    }


def _is_astro_profile(profile: dict[str, Any]) -> bool:
    focus = f"{profile.get('radar_name', '')} {profile.get('focus_topic', '')}".lower()
    return any(k in focus for k in ("天文", "天体", "astro", "cosmos"))


def _is_offtopic_or_junk(opp: Opportunity, *, is_astro: bool) -> bool:
    title = f"{opp.title or ''} {opp.zh_title or ''}"
    url = opp.apply_url or opp.url or ""
    if is_junk_opportunity_entry(title, url, opp.summary or ""):
        return True
    if is_astro and _ASTRO_OFFTOPIC_RE.search(f"{title} {(opp.summary or '')[:260]}"):
        return True
    # Catch obvious university nav/menu pages slipped into earlier web_list runs
    return bool(
        re.search(
            r"(?:/eng/sub0[12]_|/prog/thesis/|/selectBoardList|/jobs/conditions|/eiroforum\.org/jobs)",
            url,
            re.IGNORECASE,
        )
    )


def get_system_health(db: Session) -> dict[str, Any]:
    """Comprehensive database integrity, source health, data quality & backup diagnostics."""
    integrity = "ok"
    try:
        row = db.execute(text("PRAGMA quick_check(1)")).fetchone()
        integrity = str(row[0]) if row else "ok"
    except Exception as exc:  # noqa: BLE001
        integrity = f"error: {exc}"

    profile = get_profile(db)
    is_astro = _is_astro_profile(profile)

    sources = db.execute(select(Source).order_by(Source.slug)).scalars().all()
    errored_sources = [
        {
            "slug": s.slug,
            "name": s.name,
            "url": s.url,
            "source_type": s.source_type,
            "last_error": s.last_error,
            "consecutive_errors": int((s.config or {}).get("consecutive_errors") or 1),
        }
        for s in sources
        if s.enabled and s.last_error
    ]
    offtopic_sources = [
        {"slug": s.slug, "name": s.name, "pack_name": s.pack_name}
        for s in sources
        if is_astro and s.slug in _LEGACY_MIXED_AI_SLUGS and s.pack_name == "ai-astro-pi-labs-watch"
    ]

    all_opps = db.execute(select(Opportunity)).scalars().all()
    poisoned_region = 0
    junk_noise = 0
    unclassified_sf = 0
    active_visible = 0
    for o in all_opps:
        if o.fit_label == "irrelevant" and "地域策略" in (o.fit_reason or ""):
            poisoned_region += 1
        if o.active and o.user_status != "hidden" and o.fit_label != "irrelevant":
            active_visible += 1
            if _is_offtopic_or_junk(o, is_astro=is_astro):
                junk_noise += 1
            if not o.subfield:
                unclassified_sf += 1

    recs: list[str] = []
    if integrity.lower() != "ok":
        recs.append("检测到数据库完整性异常，请立刻点击下方「快照回滚」恢复最近健康快照。")
    if poisoned_region > 0:
        recs.append(f"发现 {poisoned_region} 条被旧版地域策略误隐藏的海外机会（如 CfA / STScI / AJO），点「一键自检修复」可立即无损恢复。")
    if junk_noise > 0 or offtopic_sources:
        recs.append(
            f"检测到 {junk_noise} 条非机会导航/跑题杂讯"
            + (f"及 {len(offtopic_sources)} 个混入的非天文信源" if offtopic_sources else "")
            + "，点「一键自检修复」可自动清理净化。"
        )
    if errored_sources:
        recs.append(f"有 {len(errored_sources)} 个信源上次抓取报错，可在此自动修复或在「来源」页面逐个检查。")
    if unclassified_sf > 0:
        recs.append(f"有 {unclassified_sf} 条机会尚未归入 arXiv 细分研究方向，点「一键自检修复」可 0 Token 瞬间补齐。")

    status = "healthy"
    if integrity.lower() != "ok":
        status = "critical"
    elif errored_sources or poisoned_region > 0 or junk_noise > 0 or offtopic_sources or unclassified_sf > 0:
        status = "attention"

    dbp = _sqlite_db_path()
    db_size_kb = round(dbp.stat().st_size / 1024.0, 1) if dbp and dbp.exists() else 0.0

    return {
        "status": status,
        "db_integrity": integrity,
        "db_size_kb": db_size_kb,
        "total_sources": len(sources),
        "active_sources": sum(1 for s in sources if s.enabled and s.lifecycle_status in {"ACTIVE", "PROBATION"}),
        "errored_sources_count": len(errored_sources),
        "errored_sources": errored_sources,
        "offtopic_sources": offtopic_sources,
        "total_opportunities": len(all_opps),
        "resettable_count": sum(not _protected(o) for o in all_opps),
        "active_visible": active_visible,
        "poisoned_region_count": poisoned_region,
        "junk_noise_count": junk_noise,
        "unclassified_subfield_count": unclassified_sf,
        "recommendations": recs or ["系统各项指标健康，数据库完整，信源管道运行正常。"],
        "backups": list_db_backups(),
        "checked_at": datetime.now(UTC).isoformat(),
    }


def _pack_source_catalog() -> dict[str, tuple[str, dict[str, Any]]]:
    mapping: dict[str, tuple[str, dict[str, Any]]] = {}
    for p in list_source_packs():
        for entry in p.get("sources") or []:
            sl = str(entry.get("slug") or "").strip()
            if sl:
                mapping[sl] = (str(p["name"]), entry)
    return mapping


def repair_single_source(
    db: Session,
    slug: str,
    *,
    fallback_to_external: bool = False,
) -> dict[str, Any]:
    """Diagnose and auto-repair a single source: sync pack defaults, re-probe URL, clean junk, or gracefully degrade to external link."""
    src = db.execute(select(Source).where(Source.slug == slug)).scalar_one_or_none()
    if src is None:
        raise ValueError(f"Source not found: {slug}")

    _require_backup("pre-source-repair", db)
    if fallback_to_external:
        add_custom_external_link(
            db,
            {
                "name": src.name[:120],
                "platform": src.platform or src.name,
                "url": src.url,
                "note": f"原自动信源因防爬或抓取受限已安全降级为快捷外链（{src.last_error or '手动打开后可剪藏'}）",
                "badge": "降级外链",
            },
        )
        src.enabled = False
        src.lifecycle_status = "PAUSED"
        src.last_error = None
        db.commit()
        return {
            "ok": True,
            "slug": slug,
            "action": "degraded_to_external",
            "can_fallback_external": False,
            "message": f"已将「{src.name}」安全暂停并移入看板「快捷外链墙」，不再产生报错",
        }

    notes: list[str] = []
    # 1. If this source comes from a built-in pack, refresh its config/type/url to the latest hardened YAML
    pack_map = _pack_source_catalog()
    if slug in pack_map:
        pname, entry = pack_map[slug]
        old_type, old_url = src.source_type, src.url
        src.source_type = str(entry["source_type"])
        src.url = str(entry["url"])
        src.topic_tags = list(entry.get("topic_tags") or src.topic_tags or [])
        src.config = dict(entry.get("config") or {})
        src.pack_name = pname
        src.enabled = True
        src.lifecycle_status = "ACTIVE"
        if old_type != src.source_type or old_url != src.url:
            notes.append(f"已同步官方净化配置（{old_type} → {src.source_type}）")
        else:
            notes.append("已重置为官方健康配置")
        db.commit()

    # 2. If it's a web/RSS/watch source with an error, live-probe first to detect redirect/403/404
    if src.source_type in {"rss", "web_list", "page_watch", "pi_watch"} and src.last_error:
        pr = probe_source_url(src.url, prefer_mode="pi_watch" if src.source_type == "pi_watch" else "auto")
        if pr.route_tier == "L4_blocked":
            return {
                "ok": False,
                "slug": slug,
                "action": "blocked_needs_external",
                "can_fallback_external": True,
                "diagnosis": f"目标网站返回 HTTP {pr.http_status}（防爬或需登录），无法自动抓取",
                "message": f"诊断完成：「{src.name}」触发网站防爬/登录墙（HTTP {pr.http_status}），建议点击「降级为快捷外链」",
            }
        if pr.ok and pr.resolved_url and pr.resolved_url != src.url:
            src.url = pr.resolved_url
            notes.append("已自动修正重定向后的新官网地址")
            db.commit()

    # 3. Clean stale junk items under this source before re-syncing
    is_astro = _is_astro_profile(get_profile(db))
    purged = 0
    for opp in db.execute(select(Opportunity).where(Opportunity.source_id == src.id)).scalars().all():
        if _protected(opp):
            continue
        if _is_offtopic_or_junk(opp, is_astro=is_astro):
            db.delete(opp)
            purged += 1
        elif src.source_type == "page_watch" and opp.external_id and not opp.external_id.startswith("watch-"):
            # Clear legacy multi-link web_list leftovers when source was upgraded to clean page_watch
            db.delete(opp)
            purged += 1
    if purged:
        db.commit()
        notes.append(f"已清理 {purged} 条旧杂讯条目")

    # 4. Run live single-source sync with our hardened resilient HTTP client
    res = _sync_source(db, src)
    if res.status == "succeeded":
        return {
            "ok": True,
            "slug": slug,
            "action": "repaired_and_synced",
            "can_fallback_external": False,
            "fetched": res.fetched,
            "inserted": res.inserted,
            "updated": res.updated,
            "purged_junk": purged,
            "message": f"「{src.name}」修复成功！{'，'.join(notes) + '；' if notes else ''}实测拉取 {res.fetched} 条、新增 {res.inserted} 条",
        }

    return {
        "ok": False,
        "slug": slug,
        "action": "sync_still_failed",
        "can_fallback_external": True,
        "diagnosis": res.error or "网络超时或远端拒绝连接",
        "message": f"自动重试仍失败（{(res.error or '')[:90]}），可点击「降级为快捷外链」或暂停隔离",
    }


def run_system_self_heal(
    db: Session,
    *,
    remove_offtopic_sources: bool = True,
    resync_errored: bool = True,
) -> dict[str, Any]:
    """One-click comprehensive self-healing: hot backup -> restore mis-hidden items -> purge junk -> update pack configs -> reclassify arXiv subfields -> heal errored sources."""
    backup = _require_backup("pre-heal", db)
    profile = get_profile(db)
    is_astro = _is_astro_profile(profile)
    pack_map = _pack_source_catalog()

    # 1. Remove legacy mixed pure-CS sources from astronomy radar & sync built-in packs to hardened YAML
    removed_sources = 0
    upgraded_sources = 0
    for src in db.execute(select(Source)).scalars().all():
        if remove_offtopic_sources and is_astro and src.slug in _LEGACY_MIXED_AI_SLUGS and src.pack_name == "ai-astro-pi-labs-watch":
            if any(_protected(o) for o in db.scalars(select(Opportunity).where(Opportunity.source_id == src.id))):
                continue
            db.delete(src)
            removed_sources += 1
            continue
        if src.slug in pack_map:
            pname, entry = pack_map[src.slug]
            old_type = src.source_type
            src.source_type = str(entry["source_type"])
            src.url = str(entry["url"])
            src.topic_tags = list(entry.get("topic_tags") or src.topic_tags or [])
            src.config = dict(entry.get("config") or {})
            src.pack_name = pname
            if old_type != src.source_type:
                # Purge legacy web_list scraps when upgraded to clean page_watch
                for old_opp in db.execute(select(Opportunity).where(Opportunity.source_id == src.id)).scalars().all():
                    if not _protected(old_opp):
                        db.delete(old_opp)
            upgraded_sources += 1
    db.commit()

    # 2. Restore falsely region-poisoned opportunities + purge real junk/off-topic + classify arXiv subfields
    restored_region = 0
    purged_junk = 0
    reclassified = 0
    prefer_dom = "astronomy" if is_astro else ""

    for opp in db.execute(select(Opportunity)).scalars().all():
        if opp.fit_label == "irrelevant" and "地域策略" in (opp.fit_reason or ""):
            opp.active = True
            opp.fit_label = ""
            opp.fit_reason = ""
            opp.enriched_hash = ""
            restored_region += 1

        if not _protected(opp) and _is_offtopic_or_junk(opp, is_astro=is_astro):
            db.delete(opp)
            purged_junk += 1
            continue

        sf_k, sf_l = classify_subfield(
            title=opp.title or "",
            zh_title=opp.zh_title or "",
            summary=opp.summary or "",
            institution=opp.institution or "",
            tags=list(opp.tags or []),
            detail_text=opp.detail_text or "",
            prefer_domain=prefer_dom,
        )
        if opp.subfield != sf_k or opp.subfield_label != sf_l:
            opp.subfield = sf_k
            opp.subfield_label = sf_l
            reclassified += 1

    db.commit()

    # 3. Repair errored or newly upgraded empty sources
    healed_sources = 0
    still_errored = 0
    if resync_errored:
        candidates = (
            db.execute(
                select(Source).where(
                    Source.enabled.is_(True),
                    Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
                    Source.source_type != "manual_clip",
                )
            )
            .scalars()
            .all()
        )
        for src in candidates:
            active_cnt = (
                db.execute(
                    select(Opportunity.id).where(
                        Opportunity.source_id == src.id,
                        Opportunity.active.is_(True),
                    ).limit(1)
                ).scalar_one_or_none()
            )
            if src.last_error or active_cnt is None:
                r = repair_single_source(db, src.slug, fallback_to_external=False)
                if r.get("ok"):
                    healed_sources += 1
                else:
                    still_errored += 1

    merged = dedupe_existing_opportunities(db)
    recompute_heat_tiers(db, auto_deep_crawl_hot=False)
    rebuild_preference_memory(db)

    return {
        "ok": True,
        "backup": backup.get("filename", ""),
        "removed_offtopic_sources": removed_sources,
        "upgraded_sources": upgraded_sources,
        "restored_region_items": restored_region,
        "purged_junk_items": purged_junk,
        "reclassified_subfields": reclassified,
        "healed_sources": healed_sources,
        "still_errored_sources": still_errored,
        "deduped": merged,
        "message": (
            f"系统自检修复完成：恢复误隐藏机会 {restored_region} 条、清理杂讯 {purged_junk} 条、"
            f"移除跑题源 {removed_sources} 个、修复异常/空源 {healed_sources} 个、"
            f"补齐 arXiv 细分方向 {reclassified} 条"
        ),
    }


def safe_system_reset(
    db: Session,
    *,
    scope: str,
    preserve_secrets: bool = True,
) -> dict[str, Any]:
    """Granular, backup-protected safe reset that preserves API keys & webhooks by default."""
    if scope not in {"clean_noise", "reset_opportunities", "factory_reset"}:
        raise ValueError("scope 必须为 clean_noise / reset_opportunities / factory_reset")


    if scope == "clean_noise":
        heal = run_system_self_heal(db, remove_offtopic_sources=True, resync_errored=False)
        backup = {"filename": heal["backup"]}
        arch = archive_expired_opportunities(db)
        return {
            "ok": True,
            "scope": scope,
            "backup": backup.get("filename", ""),
            "message": f"已完成安全净化：清理杂讯 {heal['purged_junk_items']} 条、归档过期 {arch['archived']} 条、补齐研究方向 {heal['reclassified_subfields']} 条（保留全部收藏与密钥）",
        }

    backup = _require_backup(f"pre-reset-{scope}", db)
    if scope == "reset_opportunities":
        db.execute(delete(Opportunity).where(
            Opportunity.user_status == "new", Opportunity.user_note == ""
        ))
        db.execute(delete(SyncRun))
        for s in db.execute(select(Source)).scalars().all():
            s.last_error = None
            s.last_fetched = 0
            s.last_inserted = 0
        db.commit()
        return {
            "ok": True,
            "scope": scope,
            "backup": backup.get("filename", ""),
            "message": f"已清除未跟进且无备注的机会，保留申请记录和来源。备份文件为 {backup.get('filename', '')}。",
        }

    # factory_reset: preserve llm / voice / notify secrets by default!
    db.execute(delete(Opportunity))
    db.execute(delete(Source))
    db.execute(delete(SyncRun))
    keep_keys = {"llm", "voice", "notify", "semantic"} if preserve_secrets else set()
    for setting in db.execute(select(AppSetting)).scalars().all():
        if setting.key not in keep_keys:
            db.delete(setting)
    db.commit()
    return {
        "ok": True,
        "scope": scope,
        "backup": backup.get("filename", ""),
        "preserved_secrets": preserve_secrets,
        "message": (
            "已安全恢复出厂初始状态"
            + ("（已保留你的 API Key、语音与推送密钥）" if preserve_secrets else "（含密钥全部清空）")
            + f"，并自动创建回滚快照 {backup.get('filename', '')}"
        ),
    }
