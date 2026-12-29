from __future__ import annotations

import threading
from datetime import UTC, datetime
from typing import Any

_LOCK = threading.Lock()
_STATE: dict[str, dict[str, Any]] = {
    "sync": {
        "running": False,
        "done": 0,
        "total": 0,
        "label": "",
        "percent": 0,
        "updated_at": "",
    },
    "enrich": {
        "running": False,
        "done": 0,
        "total": 0,
        "label": "",
        "percent": 0,
        "updated_at": "",
    },
}


def start_progress(task: str, *, total: int, label: str = "") -> None:
    with _LOCK:
        _STATE[task] = {
            "running": True,
            "done": 0,
            "total": max(0, int(total)),
            "label": label[:120],
            "percent": 0,
            "updated_at": datetime.now(UTC).isoformat(),
        }


def update_progress(task: str, *, done: int, total: int | None = None, label: str = "") -> None:
    with _LOCK:
        cur = _STATE.get(task) or {"running": True, "done": 0, "total": 0, "label": ""}
        eff_total = max(0, int(total)) if total is not None else int(cur.get("total") or 0)
        eff_done = max(0, int(done))
        pct = min(99, int((eff_done / eff_total) * 100)) if eff_total > 0 else 0
        _STATE[task] = {
            "running": True,
            "done": eff_done,
            "total": eff_total,
            "label": label[:120] if label else str(cur.get("label") or ""),
            "percent": pct,
            "updated_at": datetime.now(UTC).isoformat(),
        }


def finish_progress(task: str, *, label: str = "") -> None:
    with _LOCK:
        cur = _STATE.get(task) or {"done": 0, "total": 0}
        tot = int(cur.get("total") or 0)
        _STATE[task] = {
            "running": False,
            "done": tot,
            "total": tot,
            "label": label[:120],
            "percent": 100 if tot > 0 else 0,
            "updated_at": datetime.now(UTC).isoformat(),
        }


def get_all_progress() -> dict[str, dict[str, Any]]:
    with _LOCK:
        return {k: dict(v) for k, v in _STATE.items()}
