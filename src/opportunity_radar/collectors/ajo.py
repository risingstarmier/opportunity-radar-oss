from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

import feedparser

from ..http import fetch_url
from ..models import Source
from ..normalization import (
    RawOpportunity,
    is_china_location,
    normalize_deadline,
    parse_datetime,
    strip_html,
)
from .base import BaseCollector

ASTRO_DISCIPLINES = {
    "astronomy",
    "astrophysics",
    "cosmology",
    "planetary science",
    "planetary sciences",
    "space science",
    "solar physics",
    "heliophysics",
    "astroparticle physics",
    "high-energy astrophysics",
}
ASTRO_RE = re.compile(
    r"\b(?:astronom\w*|astrophys\w*|cosmolog\w*|exoplanet\w*|planetary|observatory|"
    r"telescope|space science|solar physics|heliophys\w*|astrochemistry|"
    r"interstellar medium|event horizon telescope|hubble|webb|jwst|lsst|vera rubin)\b",
    re.IGNORECASE,
)
SENIOR_RE = re.compile(
    r"\b(?:full professor|tenured|tenure[- ]track|faculty|department chair|director|dean|professor)\b",
    re.IGNORECASE,
)


def _disciplines(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    if isinstance(raw, str):
        return [x.strip() for x in re.split(r"[;,]", raw) if x.strip()]
    return []


class AJOCollector(BaseCollector):
    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        cfg = source.config or {}
        max_results = int(cfg.get("max_results") or 40)
        exclude_china = bool(cfg.get("exclude_china", False))
        exclude_senior = bool(cfg.get("exclude_senior", True))
        extra_keywords = [str(x).strip().lower() for x in cfg.get("extra_keywords", []) if str(x).strip()]
        resp = fetch_url(source.url, timeout=30)
        feed = feedparser.parse(resp.text)
        items: list[RawOpportunity] = []
        for entry in feed.entries:
            title = strip_html(entry.get("title"), max_chars=400)
            dept = str(entry.get("ads_dept") or "").strip()
            university = str(entry.get("ads_univ") or "").strip()
            disciplines = _disciplines(entry.get("ads_disciplines"))
            description = strip_html(entry.get("summary"), max_chars=1800)
            blob = " ".join([title, dept, university, description[:600], " ".join(disciplines)])
            if not title:
                continue
            is_astro = any(d.lower() in ASTRO_DISCIPLINES for d in disciplines) or bool(ASTRO_RE.search(blob))
            if not is_astro:
                continue
            if extra_keywords and not any(k in blob.lower() for k in extra_keywords):
                continue
            country = str(entry.get("ads_country") or "").strip().upper()
            city = str(entry.get("ads_city") or "").strip()
            state = str(entry.get("ads_state") or "").strip()
            location = ", ".join(
                dict.fromkeys([p for p in (city.title() if city else "", state, country) if p])
            ) or "海外"
            if exclude_china and is_china_location(text_blob=blob, country_code=country):
                continue
            job_type = str(entry.get("ads_type") or "").strip()
            if exclude_senior and (
                SENIOR_RE.search(title)
                or any(k in job_type.lower() for k in ("faculty", "tenured", "professor"))
            ):
                continue
            apply_url = str(entry.get("link") or "").strip().split("?", 1)[0]
            if not apply_url:
                continue
            ext_id = str(entry.get("ads_id") or entry.get("id") or apply_url).strip()
            institution = " · ".join(p for p in (university, dept) if p) or "海外天文机构"
            deadline = normalize_deadline(entry.get("ads_deadline"))
            published_at = (
                parse_datetime(entry.get("ads_postdate"))
                or parse_datetime(entry.get("updated"))
                or datetime.now(UTC)
            )
            items.append(
                RawOpportunity(
                    external_id=f"ajo-{ext_id}"[:512],
                    url=apply_url,
                    title=f"{title} — {university}" if university and university not in title else title,
                    summary=f"机构：{institution} | 地区：{location} | 类型：{job_type or '科研岗位'} | 截止：{deadline or '见官网'}\n{description[:1200]}",
                    category="job",
                    institution=institution,
                    location=location,
                    funding="详见官网",
                    deadline=deadline,
                    apply_url=apply_url,
                    eligibility="面向天文 / 天体物理相关背景申请者",
                    published_at=published_at,
                    tags=list(dict.fromkeys(["job", "astronomy", *source.topic_tags])),
                    raw={"ads_deadline": entry.get("ads_deadline"), "ads_type": job_type, "disciplines": disciplines},
                )
            )
            if len(items) >= max_results:
                break
        return items
