from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from .search_policy import PAT, work_kind

EMPLOYMENT_KIND_LABELS: dict[str, str] = {
    "internship": "实习机会",
    "recruitment": "招聘机会",
    "venture": "创业机会",
    "project": "项目机会",
    "other": "其他",
}
VALID_EMPLOYMENT_KINDS = frozenset(EMPLOYMENT_KIND_LABELS)

FIELD_LIMITS: dict[str, int] = {
    "salary": 160,
    "treatment": 180,
    "benefits": 180,
    "work_hours": 120,
    "duration": 120,
    "work_mode": 80,
}

_VAGUE_VALUES = {
    "",
    "-",
    "—",
    "n/a",
    "na",
    "none",
    "null",
    "unknown",
    "未知",
    "无",
    "暂无",
    "未提及",
    "未说明",
    "原文未说明",
    "原文未提及",
    "原文未明说",
    "未标明",
}

_VENTURE_RE = re.compile(
    r"创业|创始人|联合创始人|孵化|加速器|创业营|创业基金|创业大赛|startup\s*school|founder|incubator|accelerator|entrepreneur|venture\s*(?:program|studio|capital)",
    re.IGNORECASE,
)
_PROJECT_RE = re.compile(
    r"黑客松|hackathon|编程竞赛|算法竞赛|开源项目|开源之夏|开源激励|开源实习|夏校项目|科研项目|合作项目|项目机会|gsoc|summer\s+of\s+code|outreachy|lfx\s+mentorship|mlh\b",
    re.IGNORECASE,
)
_INTERNSHIP_RE = re.compile(r"实习|暑期实习|日常实习|research\s+intern|intern\b|internship|暑研", re.IGNORECASE)
_RECRUITMENT_RE = re.compile(
    r"校招|社招|应届|全职|招聘|岗位|职位|工程师|研究员|科学家|工程岗|研究岗|new\s+grad|graduate|full[-\s]?time|hiring|career|engineer|scientist",
    re.IGNORECASE,
)
_SALARY_RE = re.compile(
    r"(?:薪资|薪酬|工资|月薪|年薪|日薪|时薪|基本工资|总包|待遇|补贴|津贴|奖金|股权|期权|salary|stipend|compensation|pay|equity|\$\s*\d|¥\s*\d|￥\s*\d)",
    re.IGNORECASE,
)
_SALARY_ABSENT_RE = re.compile(r"原文未(?:明说|说明|提及)|详见官网|以官网为准")
_BENEFIT_TERMS: list[tuple[str, str]] = [
    ("五险一金", "五险一金"),
    ("六险一金", "六险一金"),
    ("补充医疗", "补充医疗"),
    ("医疗保险", "医疗保险"),
    ("健康保险", "健康保险"),
    ("health insurance", "健康保险"),
    ("体检", "体检"),
    ("餐补", "餐补"),
    ("免费三餐", "免费三餐"),
    ("食堂", "员工食堂"),
    ("房补", "住房补贴"),
    ("住房补贴", "住房补贴"),
    ("免费住宿", "免费住宿"),
    ("宿舍", "住宿"),
    ("班车", "班车"),
    ("带薪年假", "带薪年假"),
    ("年假", "年假"),
    ("节日礼金", "节日礼金"),
    ("节日福利", "节日福利"),
    ("签证支持", "签证支持"),
    ("工作签证", "工作签证"),
    ("visa sponsorship", "签证支持"),
    ("提供签证", "签证支持"),
    ("搬迁补贴", "搬迁补贴"),
    ("relocation", "搬迁支持"),
    ("401k", "401(k)"),
]
_TREATMENT_TERMS: list[tuple[str, str]] = [
    ("转正", "实习转正"),
    ("期权", "期权"),
    ("股权", "股权激励"),
    ("股票", "股票激励"),
    ("算力", "算力资源"),
    ("顶会", "顶会论文支持"),
    ("论文发表", "论文发表支持"),
    ("论文", "论文支持"),
    ("导师", "导师指导"),
    ("培训", "培训"),
    ("晋升", "晋升通道"),
    ("成长", "成长空间"),
    ("项目资源", "项目资源"),
    ("实习津贴", "实习津贴"),
    ("研究实习", "研究实习"),
]
_WORK_HOURS_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?:每周|一周)\s*[0-9一二三四五六七八九十]+\s*天(?:\s*[0-9一二三四五六七八九十]+\s*小时)?"),
    re.compile(r"(?:每天|每日)\s*[0-9一二三四五六七八九十]+\s*小时"),
    re.compile(r"([0-9]{1,2}[:：][0-9]{2}\s*[-–~至到]\s*[0-9]{1,2}[:：][0-9]{2})"),
    re.compile(r"弹性工作(?:制)?|弹性上下班|弹性打卡"),
    re.compile(r"双休|周末双休|大小周|单休|996|1075|965"),
    re.compile(r"(?:工作时间|作息|工作时长)[：:]?\s*[^。；;\n]{2,40}"),
]
_DURATION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(
        r"(?:实习|项目|合同|周期|持续时间|时长|至少|不少于|为期)[^。；;\n]{0,18}"
        r"(?:[0-9一二三四五六七八九十]+\s*[-–~至到]?\s*[0-9]*\s*(?:个月|月|周|天|年))"
    ),
    re.compile(r"[0-9]+\s*[-–~至到]\s*[0-9]+\s*(?:个月|周|天|年)(?:以上)?"),
    re.compile(r"每年\s*[0-9一二三四五六七八九十]+\s*期"),
    re.compile(r"(?:春季|秋季|暑期|寒假)\s*(?:批次|入学|入职)"),
]
def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _normalize_value(value: Any, limit: int) -> str:
    text = _clean_text(value)
    if text.lower() in _VAGUE_VALUES:
        return ""
    return text[:limit]


def normalize_employment_meta(raw: Any) -> dict[str, str]:
    """Validate an LLM/JSON employment_meta object into fixed, bounded string fields."""
    if not isinstance(raw, dict):
        return {}
    out: dict[str, str] = {}
    kind = str(raw.get("kind") or raw.get("employment_kind") or "").strip().lower()
    if kind in VALID_EMPLOYMENT_KINDS:
        out["kind"] = kind
    for key, limit in FIELD_LIMITS.items():
        if key in raw:
            val = _normalize_value(raw.get(key), limit)
            if val:
                out[key] = val
    return out


def infer_employment_kind(
    *,
    category: str = "",
    title: str = "",
    summary: str = "",
    tags: list[str] | tuple[str, ...] | None = None,
    config_kind: str = "",
) -> str:
    """Conservative fallback classifier used before/without LLM enrichment."""
    if config_kind in VALID_EMPLOYMENT_KINDS:
        return config_kind
    cat = (category or "").strip().lower()
    tag_set = {str(t).strip().lower() for t in (tags or []) if str(t).strip()}
    text = f"{title or ''} {summary or ''}"
    title_text = str(title or "")
    if _VENTURE_RE.search(text) or tag_set & {"venture", "startup", "entrepreneurship", "founder"}:
        return "venture"
    if cat in {"competition"} or _PROJECT_RE.search(text) or tag_set & {"competition", "hackathon", "opensource_project", "contest"}:
        return "project"
    if cat in {"phd", "master", "conference"}:
        return "other"
    if cat == "summer_intern" or _INTERNSHIP_RE.search(title_text) or tag_set & {"intern", "internship", "summer_intern"}:
        return "internship"
    if cat == "job" or _RECRUITMENT_RE.search(text) or tag_set & {"job", "career", "recruitment"}:
        return "recruitment"
    if _INTERNSHIP_RE.search(text):
        return "internship"
    return "other"


def _find_first(patterns: list[re.Pattern[str]], text: str) -> str:
    for pattern in patterns:
        match = pattern.search(text)
        if match:
            return _clean_text(match.group(0)).strip("：: ")
    return ""


def _join_terms(text: str, terms: list[tuple[str, str]], limit: int = 6) -> str:
    low = text.lower()
    found: list[str] = []
    for needle, label in terms:
        if needle.lower() in low and label not in found:
            found.append(label)
        if len(found) >= limit:
            break
    return "、".join(found)


def infer_employment_fallback(
    *,
    category: str = "",
    title: str = "",
    summary: str = "",
    funding: str = "",
    eligibility: str = "",
    tags: list[str] | tuple[str, ...] | None = None,
    detail_text: str = "",
) -> dict[str, str]:
    """Best-effort extraction from existing fields; never fabricates numbers."""
    kind = infer_employment_kind(category=category, title=title, summary=summary, tags=tags)
    corpus = " ".join(
        part
        for part in (
            _clean_text(title),
            _clean_text(summary)[:1200],
            _clean_text(funding),
            _clean_text(eligibility),
            _clean_text(detail_text)[:1800],
        )
        if part
    )
    salary = ""
    funding_clean = _clean_text(funding)
    if funding_clean and not _SALARY_ABSENT_RE.search(funding_clean) and _SALARY_RE.search(funding_clean):
        salary = funding_clean[: FIELD_LIMITS["salary"]]
    if not salary:
        match = _SALARY_RE.search(corpus)
        if match:
            start = max(0, match.start() - 18)
            end = min(len(corpus), match.end() + 90)
            salary = corpus[start:end].strip(" ，,;；")
            salary = _clean_text(salary)[: FIELD_LIMITS["salary"]]
        elif _SALARY_RE.search(_clean_text(summary) + " " + funding_clean) and funding_clean and not _SALARY_ABSENT_RE.search(funding_clean):
            salary = funding_clean[: FIELD_LIMITS["salary"]]

    work_hours = _find_first(_WORK_HOURS_PATTERNS, corpus)[: FIELD_LIMITS["work_hours"]]
    duration = _find_first(_DURATION_PATTERNS, corpus)[: FIELD_LIMITS["duration"]]
    benefits = _join_terms(corpus, _BENEFIT_TERMS)[: FIELD_LIMITS["benefits"]]
    treatment = _join_terms(corpus, _TREATMENT_TERMS)[: FIELD_LIMITS["treatment"]]
    work_mode = work_kind("", corpus)

    out = {
        "kind": kind,
        "salary": salary,
        "treatment": treatment,
        "benefits": benefits,
        "work_hours": work_hours,
        "duration": duration,
        "work_mode": work_mode,
    }
    return {k: v for k, v in out.items() if v}


# Only cache the pure extraction. User state, manual overrides and location
# checks are reapplied on each read. Bypass the cache for very long descriptions.
_cached_fallback = lru_cache(maxsize=1024)(infer_employment_fallback)


def build_employment_view(opp: Any) -> dict[str, str]:
    """Merge stored LLM-employable meta with conservative fallbacks for the API."""
    stored_raw = getattr(opp, "employment_meta", None)
    stored = normalize_employment_meta(stored_raw)
    summary = str(getattr(opp, "summary", "") or "")
    detail = str(getattr(opp, "detail_text", "") or "")
    extract = _cached_fallback if len(summary) + len(detail) <= 8000 else infer_employment_fallback
    fallback = extract(
        category=str(getattr(opp, "category", "") or ""),
        title=str(getattr(opp, "title", "") or ""),
        summary=summary,
        funding=str(getattr(opp, "funding", "") or ""),
        eligibility=str(getattr(opp, "eligibility", "") or ""),
        tags=tuple(map(str, getattr(opp, "tags", None) or [])),
        detail_text=detail,
    )
    view: dict[str, str] = {}
    for key in ("kind", *FIELD_LIMITS.keys()):
        view[key] = stored.get(key) or fallback.get(key, "")
    if view["kind"] not in VALID_EMPLOYMENT_KINDS:
        view["kind"] = "other"
    context = " ".join(str(getattr(opp,k,"") or "") for k in ("title","summary","location"))
    if PAT["noRemote"].search(context + " " + view["work_mode"]):
        view["work_mode"] = "现场" if work_kind(view["work_mode"], context) == "现场" else ""
    view["kind_label"] = EMPLOYMENT_KIND_LABELS.get(view["kind"], "其他")
    return view
