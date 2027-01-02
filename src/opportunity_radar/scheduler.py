from __future__ import annotations

import logging
import threading
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from .daily_report import generate_daily_report
from .db import SessionLocal
from .enrichment import enrich_opportunities
from .ingestion.sync import SyncInProgressError, run_sync
from .mobile_access import export_mobile_static_site, get_mobile_settings_public
from .notify import _read_notify, _write_notify, get_notify_public

logger = logging.getLogger(__name__)
_STOP_EVENT = threading.Event()
_THREAD: threading.Thread | None = None
_RUN_LOCK = threading.Lock()


def run_autopilot_cycle(db: Session, *, force_push: bool | None = None) -> dict[str, Any]:
    """Execute the full daily autopilot chain: Sync -> AI Enrich -> Daily Report & Source Audit -> Push."""
    if not _RUN_LOCK.acquire(blocking=False):
        return {"ok": False, "message": "自动驾驶任务正在运行中，请稍候"}
    try:
        cfg = _read_notify(db)
        pub = get_notify_public(db)
        steps: list[str] = []
        complete = True

        if cfg.get("autopilot_sync", True):
            try:
                s_res = run_sync(db)
                steps.append(f"同步拉取 {s_res.fetched} 条（新增 {s_res.inserted}）")
                if s_res.failed:
                    steps.append(f"{s_res.failed} 个来源更新失败")
                    complete = False
            except SyncInProgressError:
                complete = False
                steps.append("同步跳过（已有同步进行中）")

        if cfg.get("autopilot_enrich", True):
            e_res = enrich_opportunities(db, limit=25)
            if e_res.get("enriched"):
                steps.append(f"AI 提炼 {e_res['enriched']} 条")

        should_push = (
            force_push
            if force_push is not None
            else bool(cfg.get("autopilot_push", True) and pub.get("configured"))
        )
        rep = generate_daily_report(db, use_llm=True, push=should_push)
        steps.append(f"生成{(' AI ' if rep['mode'] == 'ai' else '规则')}日报")
        if rep.get("push_result"):
            pr = rep["push_result"]
            complete = complete and bool(pr.get("ok"))
            steps.append(pr["message"] if pr.get("ok") else f"推送失败：{pr.get('message')}")

        try:
            if get_mobile_settings_public(db).get("auto_export_snapshot", True):
                exp = export_mobile_static_site(db)
                steps.append(f"刷新手机离线快照 ({exp['count']} 条)")
        except Exception as exc:  # noqa: BLE001
            logger.debug("mobile snapshot auto-export skipped: %s", exc)

        summary = " → ".join(steps)
        cfg = _read_notify(db)
        cfg["last_attempt_date"] = datetime.now().date().isoformat()
        if complete:
            cfg["last_autopilot_date"] = cfg["last_attempt_date"]
        cfg["last_autopilot_summary"] = summary[:280]
        _write_notify(db, cfg)
        return {
            "ok": complete,
            "summary": summary,
            "report_id": rep["id"],
            "pushed": bool(rep.get("push_result") and rep["push_result"].get("ok")),
            "message": ("简报完成。 " if complete else "简报部分失败。 ") + summary,
        }
    finally:
        _RUN_LOCK.release()


def paused() -> bool:
    from pathlib import Path

    from .config import DESKTOP_HOME

    return bool(DESKTOP_HOME and (Path(DESKTOP_HOME) / "paused").exists())


def _loop() -> None:
    while not _STOP_EVENT.wait(timeout=45.0):
        try:
            if paused():
                continue
            now_local = datetime.now()
            today = now_local.date().isoformat()
            hhmm = now_local.strftime("%H:%M")
            with SessionLocal() as db:
                cfg = _read_notify(db)
                if not cfg.get("autopilot_enabled"):
                    continue
                target_time = str(cfg.get("autopilot_time") or "08:00")
                if today in {cfg.get("last_attempt_date"), cfg.get("last_autopilot_date")} or hhmm < target_time:
                    continue
                logger.info("Autopilot triggered at local %s (target %s)", hhmm, target_time)
                run_autopilot_cycle(db)
        except Exception as exc:  # noqa: BLE001
            logger.debug("autopilot tick skipped: %s", exc)


def start_autopilot_scheduler() -> None:
    global _THREAD
    if _THREAD is not None and _THREAD.is_alive():
        return
    _STOP_EVENT.clear()
    _THREAD = threading.Thread(target=_loop, name="opportunity-radar-autopilot", daemon=True)
    _THREAD.start()


def stop_autopilot_scheduler() -> None:
    _STOP_EVENT.set()
