from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .config import category_map
from .search_policy import funding_kind

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
CHINA_RE = re.compile(
    r"(?:\bchina\b|\bchinese\b|\bbeijing\b|\bshanghai\b|\bnanjing\b|\bhefei\b|"
    r"\bningbo\b|\bguangzhou\b|\bshenzhen\b|\bwuhan\b|\bhangzhou\b|\bchengdu\b|"
    r"\bxiamen\b|\bsuzhou\b|\bxi'?an\b|\btsinghua\b|\bpeking\b|\bustc\b|\bfudan\b|"
    r"\bsjtu\b|\bnaoc\b|\bshao\b|\bpmo\b|\bkiaa\b|\btdli\b|\bihep\b|\bucas\b|"
    r"\bshanghaitech\b|\bwestlake\b|\bsustech\b|\bsysu\b|\bzhejiang university\b|"
    r"\bhong kong\b|\bcuhk\b|\bhkust\b|\bcity university of hong kong\b|"
    r"\btaiwan\b|\btaipei\b|\bacademia sinica\b|\basiaa\b|\bsinica\.edu\.tw\b|"
    r"\bmacau\b|\bmacao\b|\bzhuhai\b|\bguilin\b|\bkunming\b|"
    r"(?<!发展)中国|(?<![洲欧美亚非澳南新])大陆|内地|北京|上海|深圳|广州|杭州|南京|合肥|武汉|成都|西安|苏州|香港|台湾|台北|澳门|中研院|中科院|清华|北京大学|(?<![东西南华东])北大|复旦|浙大|上交)",
    re.IGNORECASE,
)
CHINA_CC = frozenset({"CN", "HK", "TW", "MO"})
TRACKING_PARAMS = frozenset(
    {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "ref", "fbclid", "gclid"}
)
_FP_STOP_RE = re.compile(
    r"\b(?:the|a|an|in|of|at|for|on|and|to|with|program|programme|position|positions|opportunity|"
    r"202[4-9]|summer|research|fellowship|internship|scholar|scholars|intern)\b",
    re.IGNORECASE,
)
_NON_WORD_RE = re.compile(r"[^\w\u4e00-\u9fff]+")


@dataclass(slots=True)
class RawOpportunity:
    external_id: str | None
    url: str
    title: str
    summary: str = ""
    category: str = "phd"
    institution: str = ""
    location: str = "待确认"
    funding: str = "详见官网"
    deadline: str | None = None
    apply_url: str = ""
    eligibility: str = ""
    published_at: datetime | None = None
    tags: list[str] = field(default_factory=list)
    fit_score: float = 7.5
    raw: dict[str, Any] = field(default_factory=dict)


def strip_html(raw: str | None, *, max_chars: int = 2000) -> str:
    if not raw:
        return ""
    text = html.unescape(str(raw))
    text = TAG_RE.sub(" ", text)
    text = WS_RE.sub(" ", text).strip()
    return text[: max_chars - 1].rstrip() + "…" if len(text) > max_chars else text


def canonicalize_url(raw: str) -> str:
    url = raw.strip()
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    query = urlencode(
        sorted(
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=False)
            if k.lower() not in TRACKING_PARAMS
        )
    )
    return urlunsplit((scheme, netloc, path, query, ""))


def checksum(canonical_url: str, title: str = "", summary: str = "") -> str:
    return hashlib.sha256(f"{canonical_url}\n{title}\n{summary[:500]}".encode()).hexdigest()


def compute_content_hash(
    *,
    title: str,
    summary: str | None = None,
    institution: str = "",
    location: str = "",
    deadline: str | None = None,
    funding: str = "",
) -> str:
    payload = "|".join(
        [
            (title or "").strip(),
            (summary or "").strip()[:1200],
            (institution or "").strip(),
            (location or "").strip(),
            (deadline or "").strip(),
            (funding or "").strip(),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def dedupe_title_key(title: str, institution: str = "") -> str:
    """Normalized key for cross-source deduplication (merges e.g. AJO + CfA duplicates)."""
    # Strip trailing " — University" suffix before comparing core title
    core = re.split(r"\s+[—–-]\s+", (title or "").strip(), maxsplit=1)[0]
    core = _NON_WORD_RE.sub(" ", core.lower()).strip()
    tokens = [t for t in core.split() if len(t) >= 2 and not _FP_STOP_RE.fullmatch(t)]
    if not tokens:
        tokens = [t for t in core.split() if t]
    title_norm = " ".join(tokens[:8])
    inst_raw = _NON_WORD_RE.sub(" ", (institution or "").lower()).strip()
    inst_tokens = [
        t
        for t in inst_raw.split()
        if t not in {"university", "of", "the", "institute", "center", "centre", "for", "and"}
    ]
    inst_norm = " ".join(inst_tokens[:3])
    if len(title_norm) < 5:
        return ""
    return f"{title_norm}::{inst_norm}"


def is_china_location(*, text_blob: str = "", country_code: str | None = None) -> bool:
    if country_code and country_code.strip().upper() in CHINA_CC:
        return True
    return bool(CHINA_RE.search(text_blob or ""))


def matches_region_policy(
    *,
    text_blob: str,
    region_mode: str = "global",
    exclude_regions: list[str] | None = None,
    country_code: str | None = None,
) -> bool:
    """Return True if an opportunity passes the user's geographic policy."""
    blob = text_blob or ""
    low = blob.lower()
    for term in exclude_regions or []:
        t = term.strip().lower()
        if t and t in low:
            return False
    is_cn = is_china_location(text_blob=blob, country_code=country_code)
    if region_mode == "overseas_only":
        return not is_cn
    if region_mode == "china_only":
        return is_cn
    return True


def infer_funding_tier(funding: str | None) -> str:
    text = str(funding or "").lower()
    kind = funding_kind(text)
    if kind:
        return {"自费": "self_funded", "部分奖学金": "partial", "全奖": "full"}[kind]
    if any(k in text for k in ("带薪", "薪资", "工资", "salary", "stipend", "月薪", "年薪", "津贴", "补助", "/hr", "/yr")):
        return "salary"
    if any(k in text for k in ("差旅", "住宿", "travel", "机票", "visa support")):
        return "travel"
    if any(k in text for k in ("自费", "无资助", "unfunded", "self-funded", "unpaid")):
        return "self_funded"
    return "unknown"


def parse_datetime(raw: Any) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.astimezone(UTC) if raw.tzinfo else raw.replace(tzinfo=UTC)
    text = str(raw).strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(text)
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def normalize_deadline(raw: Any) -> str | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError):
        pass
    parsed = parse_datetime(text)
    if parsed:
        return parsed.date().isoformat()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    return m.group(0) if m else text[:40]


def normalize_category(value: str | None, default: str = "phd", valid_keys: set[str] | None = None) -> str:
    key = str(value or "").strip().lower()
    allowed = valid_keys if valid_keys is not None else set(category_map().keys())
    return key if key in allowed else default


def _valid_category_hint(source_config: dict[str, Any]) -> str:
    return normalize_category(str(source_config.get("category_hint") or "phd"))
