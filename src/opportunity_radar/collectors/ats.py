from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from ..http import fetch_url
from ..models import Source
from ..normalization import RawOpportunity, normalize_category, parse_datetime, strip_html
from .base import BaseCollector

_INTERN_RE = re.compile(r"\b(?:intern|internship|co-op|summer|student|fellow|fellowship|new grad|graduate)\b", re.IGNORECASE)
_PHD_RE = re.compile(r"\b(?:phd|ph\.d|doctoral|research scientist|researcher)\b", re.IGNORECASE)


def _infer_ats_category(title: str, default_cat: str) -> str:
    if _INTERN_RE.search(title):
        return "summer_intern"
    if _PHD_RE.search(title) and default_cat == "phd":
        return "phd"
    return default_cat


def _passes_kw_filter(blob: str, include_kws: list[str], exclude_kws: list[str]) -> bool:
    low = blob.lower()
    if include_kws and not any(k in low for k in include_kws):
        return False
    return not (exclude_kws and any(k in low for k in exclude_kws))


def _extract_board_token(url: str, cfg: dict[str, Any], known_hosts: tuple[str, ...]) -> str:
    if cfg.get("board_token"):
        return str(cfg["board_token"]).strip()
    sp = urlsplit(url)
    segs = [s for s in sp.path.split("/") if s]
    if "boards-api.greenhouse.io" in (sp.hostname or "") and "boards" in segs:
        idx = segs.index("boards")
        if idx + 1 < len(segs):
            return segs[idx + 1]
    if "api.lever.co" in (sp.hostname or "") and "postings" in segs:
        idx = segs.index("postings")
        if idx + 1 < len(segs):
            return segs[idx + 1]
    if "api.ashbyhq.com" in (sp.hostname or "") and "job-board" in segs:
        idx = segs.index("job-board")
        if idx + 1 < len(segs):
            return segs[idx + 1]
    if segs:
        return segs[0]
    raise ValueError(f"无法从网址识别公司标识（支持 {', '.join(known_hosts)}）：{url}")


class GreenhouseCollector(BaseCollector):
    """Direct public JSON collector for Greenhouse company career boards (zero scraping/login)."""

    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        cfg = source.config or {}
        token = _extract_board_token(source.url, cfg, ("boards.greenhouse.io", "job-boards.greenhouse.io"))
        api_url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
        include_kws = [str(k).strip().lower() for k in cfg.get("include_keywords", []) if str(k).strip()]
        exclude_kws = [str(k).strip().lower() for k in cfg.get("exclude_keywords", []) if str(k).strip()]
        max_results = int(cfg.get("max_results") or 35)
        cat_default = normalize_category(str(cfg.get("category_hint") or "job"), default="job")
        company = str(cfg.get("institution") or source.platform or token.title()).strip()

        payload = json.loads(
            fetch_url(api_url, params={"content": "true"}, timeout=20.0, max_bytes=16 * 1024 * 1024).text
        )
        jobs = payload.get("jobs") or []
        items: list[RawOpportunity] = []
        for job in jobs:
            title = strip_html(job.get("title"), max_chars=260)
            link = str(job.get("absolute_url") or "").strip()
            if not title or not link.startswith("http"):
                continue
            loc = strip_html((job.get("location") or {}).get("name"), max_chars=120) or "待确认"
            depts = [str(d.get("name") or "") for d in (job.get("departments") or []) if isinstance(d, dict)]
            dept_str = ", ".join(d for d in depts if d)[:100]
            content = strip_html(job.get("content"), max_chars=1800)
            blob = f"{title} {loc} {dept_str}"
            if not _passes_kw_filter(blob, include_kws, exclude_kws):
                continue
            cat = _infer_ats_category(title, cat_default)
            pub = parse_datetime(job.get("updated_at") or job.get("first_published")) or datetime.now(UTC)
            items.append(
                RawOpportunity(
                    external_id=f"gh-{token}-{job.get('id')}",
                    url=link,
                    title=f"{title} — {company}",
                    summary=f"公司：{company} | 部门：{dept_str or '综合'} | 地点：{loc}\n{content[:1200]}",
                    category=cat,
                    institution=company,
                    location=loc,
                    funding=str(cfg.get("funding") or "带薪岗位 / 详见官网"),
                    deadline="滚动 / 见官网",
                    apply_url=link,
                    eligibility=f"官方 Greenhouse 直招（{dept_str or company}）",
                    published_at=pub,
                    tags=list(dict.fromkeys([cat, "ats", "greenhouse", *list(source.topic_tags or [])])),
                    raw={"collector": "greenhouse", "board": token, "departments": depts},
                )
            )
            if len(items) >= max_results:
                break
        return items


class LeverCollector(BaseCollector):
    """Direct public JSON collector for Lever company career boards."""

    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        cfg = source.config or {}
        token = _extract_board_token(source.url, cfg, ("jobs.lever.co",))
        api_url = f"https://api.lever.co/v0/postings/{token}"
        include_kws = [str(k).strip().lower() for k in cfg.get("include_keywords", []) if str(k).strip()]
        exclude_kws = [str(k).strip().lower() for k in cfg.get("exclude_keywords", []) if str(k).strip()]
        max_results = int(cfg.get("max_results") or 35)
        cat_default = normalize_category(str(cfg.get("category_hint") or "job"), default="job")
        company = str(cfg.get("institution") or source.platform or token.title()).strip()

        jobs = json.loads(fetch_url(api_url, params={"mode": "json"}, timeout=20.0).text)
        if not isinstance(jobs, list):
            return []
        items: list[RawOpportunity] = []
        for job in jobs:
            if not isinstance(job, dict):
                continue
            title = strip_html(job.get("text"), max_chars=260)
            link = str(job.get("hostedUrl") or job.get("applyUrl") or "").strip()
            if not title or not link.startswith("http"):
                continue
            cats = job.get("categories") or {}
            loc = strip_html(cats.get("location") or cats.get("allLocations"), max_chars=120) or "待确认"
            team = strip_html(cats.get("team") or cats.get("department"), max_chars=100)
            commitment = strip_html(cats.get("commitment"), max_chars=60)
            desc = strip_html(job.get("descriptionPlain") or job.get("description"), max_chars=1500)
            blob = f"{title} {loc} {team} {commitment}"
            if not _passes_kw_filter(blob, include_kws, exclude_kws):
                continue
            cat = _infer_ats_category(f"{title} {commitment}", cat_default)
            created_ms = job.get("createdAt")
            pub = (
                datetime.fromtimestamp(int(created_ms) / 1000, tz=UTC)
                if isinstance(created_ms, (int, float)) and created_ms > 0
                else datetime.now(UTC)
            )
            items.append(
                RawOpportunity(
                    external_id=f"lever-{token}-{job.get('id')}",
                    url=link,
                    title=f"{title} — {company}",
                    summary=f"公司：{company} | 团队：{team or '综合'} | 类型：{commitment or '全职/实习'} | 地点：{loc}\n{desc[:1200]}",
                    category=cat,
                    institution=company,
                    location=loc,
                    funding=str(cfg.get("funding") or "带薪岗位 / 详见官网"),
                    deadline="滚动 / 见官网",
                    apply_url=link,
                    eligibility=f"官方 Lever 直招（{team or company}）",
                    published_at=pub,
                    tags=list(dict.fromkeys([cat, "ats", "lever", *list(source.topic_tags or [])])),
                    raw={"collector": "lever", "company": token, "team": team},
                )
            )
            if len(items) >= max_results:
                break
        return items


class AshbyCollector(BaseCollector):
    """Direct public JSON collector for Ashby company career boards (OpenAI, Linear, Perplexity, Vercel, etc.)."""

    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        cfg = source.config or {}
        token = _extract_board_token(source.url, cfg, ("jobs.ashbyhq.com",))
        api_url = f"https://api.ashbyhq.com/posting-api/job-board/{token}"
        include_kws = [str(k).strip().lower() for k in cfg.get("include_keywords", []) if str(k).strip()]
        exclude_kws = [str(k).strip().lower() for k in cfg.get("exclude_keywords", []) if str(k).strip()]
        max_results = int(cfg.get("max_results") or 35)
        cat_default = normalize_category(str(cfg.get("category_hint") or "job"), default="job")
        company = str(cfg.get("institution") or source.platform or token.title()).strip()

        payload = json.loads(
            fetch_url(
                api_url,
                params={"includeCompensation": "true"},
                timeout=20.0,
                max_bytes=16 * 1024 * 1024,
            ).text
        )
        jobs = payload.get("jobs") or []
        items: list[RawOpportunity] = []
        for job in jobs:
            if not isinstance(job, dict):
                continue
            title = strip_html(job.get("title"), max_chars=260)
            link = str(job.get("jobUrl") or job.get("applyUrl") or "").strip()
            if not title or not link.startswith("http"):
                continue
            loc = strip_html(job.get("location") or ("Remote" if job.get("isRemote") else ""), max_chars=120) or "待确认"
            dept = strip_html(job.get("department") or job.get("team"), max_chars=100)
            emp_type = strip_html(job.get("employmentType"), max_chars=60)
            workplace = strip_html(job.get("workplaceType"), max_chars=40)
            comp_obj = job.get("compensation") if isinstance(job.get("compensation"), dict) else {}
            comp_summary = strip_html(
                comp_obj.get("compensationTierSummary")
                or comp_obj.get("scrapeableCompensationSalarySummary"),
                max_chars=200,
            )
            desc = strip_html(job.get("descriptionPlain") or job.get("descriptionHtml"), max_chars=1500)
            blob = f"{title} {loc} {dept} {emp_type} {workplace}"
            if not _passes_kw_filter(blob, include_kws, exclude_kws):
                continue
            cat = _infer_ats_category(f"{title} {emp_type}", cat_default)
            pub = parse_datetime(job.get("publishedAt")) or datetime.now(UTC)
            funding = comp_summary or str(cfg.get("funding") or "带薪岗位 / 详见官网")
            summary_lines = [f"公司：{company} | 部门：{dept or '综合'} | 地点：{loc}"]
            if workplace:
                summary_lines.append(f"工作方式：{workplace}")
            if comp_summary:
                summary_lines.append(f"薪酬：{comp_summary}")
            summary_lines.append(desc[:1200])
            items.append(
                RawOpportunity(
                    external_id=f"ashby-{token}-{job.get('id')}",
                    url=link,
                    title=f"{title} — {company}",
                    summary="\n".join(summary_lines),
                    category=cat,
                    institution=company,
                    location=loc,
                    funding=funding,
                    deadline="滚动 / 见官网",
                    apply_url=link,
                    eligibility=f"官方 Ashby 直招（{dept or company}）",
                    published_at=pub,
                    tags=list(dict.fromkeys([cat, "ats", "ashby", *list(source.topic_tags or [])])),
                    raw={
                        "collector": "ashby",
                        "company": token,
                        "department": dept,
                        "workplace_type": workplace,
                        "compensation": comp_summary,
                    },
                )
            )
            if len(items) >= max_results:
                break
        return items
