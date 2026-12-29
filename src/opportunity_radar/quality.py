"""Compare collector values before model enrichment, keeping one change per tracked item."""

from datetime import date, datetime
from typing import Any


def deadline_days(value: str | None, *, today: date | None = None) -> int | None:
    raw = (value or "").strip()
    if len(raw) != 10 or raw[4] != "-" or raw[7] != "-" or not raw.replace("-", "").isdigit():
        return None
    try:
        return (date.fromisoformat(raw) - (today or date.today())).days
    except ValueError:
        return None


def capture_source(
    raw: dict[str, Any],
    previous: dict[str, Any] | None,
    *,
    deadline: str | None,
    funding: str,
    status: str,
    checked: datetime,
) -> dict[str, Any]:
    snapshot = {"deadline": (deadline or "").strip(), "funding": funding.strip()}
    result = {**raw, "_radar_snapshot": snapshot}
    result.pop("_radar_change", None)
    before = (previous or {}).get("_radar_snapshot")
    if status not in {"saved", "preparing", "applied"} or not isinstance(before, dict):
        return result
    changes = []
    for key, label in (("deadline", "截止日期"), ("funding", "资助")):
        old, new = before.get(key), snapshot[key]
        if isinstance(old, str) and old != new:
            changes.append(f"{label}　{old or '未注明'} → {new or '未注明'}")
    if changes:
        result["_radar_change"] = {"at": checked.isoformat(), "lines": changes}
    elif previous and "_radar_change" in previous:
        result["_radar_change"] = previous["_radar_change"]
    return result
