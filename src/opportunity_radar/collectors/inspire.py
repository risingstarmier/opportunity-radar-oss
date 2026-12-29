from __future__ import annotations

import json
from datetime import UTC, datetime

from ..http import fetch_url
from ..models import Source
from ..normalization import (
    RawOpportunity,
    is_china_location,
    normalize_category,
    normalize_deadline,
    parse_datetime,
    strip_html,
)
from .base import BaseCollector


class InspireJobsCollector(BaseCollector):
    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        cfg = source.config or {}
        query = str(cfg.get("query") or "astrophysics OR astronomy OR cosmology")
        rank = str(cfg.get("rank") or "").strip().upper()
        max_results = int(cfg.get("max_results") or 25)
        exclude_china = bool(cfg.get("exclude_china", False))
        only_china = bool(cfg.get("only_china", False))
        only_hk_mo_tw = bool(cfg.get("only_hk_mo_tw", False))
        category_hint = normalize_category(str(cfg.get("category_hint") or "phd"))
        params = {"q": query, "status": "open", "size": min(max(max_results, 10), 50)}
        if rank:
            params["rank"] = rank
        payload = json.loads(fetch_url(source.url, params=params).text)
        hits = payload.get("hits", {}).get("hits", [])
        items: list[RawOpportunity] = []
        for hit in hits:
            rec_id = str(hit.get("id") or "")
            meta = hit.get("metadata") or {}
            position = str(meta.get("position") or "").strip()
            if not position:
                continue
            ranks = [str(r).upper() for r in (meta.get("ranks") or [])]
            if not rank and set(ranks) <= {"SENIOR", "FACULTY"} and "student" not in position.lower():
                continue
            insts = [
                str(i.get("value") or "").strip()
                for i in (meta.get("institutions") or [])
                if isinstance(i, dict) and i.get("value")
            ]
            regions = [str(r).strip() for r in (meta.get("regions") or []) if str(r).strip()]
            desc = strip_html(meta.get("description"), max_chars=1500)
            check = f"{position} {' '.join(insts)} {' '.join(regions)} {desc[:500]}"
            is_cn = is_china_location(text_blob=check)
            if exclude_china and is_cn:
                continue
            if only_china and not is_cn:
                continue
            if only_hk_mo_tw and not any(
                k in check.lower()
                for k in ("hong kong", "hku", "hkust", "cuhk", "cityu", "polyu", "taiwan", "taipei", "sinica", "macau", "macao", "香港", "台湾", "澳门")
            ):
                continue
            deadline = normalize_deadline(meta.get("deadline_date"))
            portal = f"https://inspirehep.net/jobs/{rec_id}" if rec_id else source.url
            urls = [
                str(u.get("value") or "").strip()
                for u in (meta.get("urls") or [])
                if isinstance(u, dict) and str(u.get("value") or "").startswith("http")
            ]
            apply_url = urls[0] if urls else portal
            inst_str = ", ".join(insts[:2]) if insts else ("国内科研机构" if only_china else "海外科研机构")
            reg_str = ", ".join(regions) if regions else ("中国大陆" if only_china else "海外")
            low = position.lower()
            category = category_hint
            if "phd" in low or "doctoral" in low or "ph.d" in low or "PHD" in ranks:
                category = "phd"
            elif "master" in low or "m.sc" in low or "MASTER" in ranks:
                category = "master"
            elif any(k in low for k in ("summer", "intern", "studentship", "undergrad")):
                category = "summer_intern"
            items.append(
                RawOpportunity(
                    external_id=f"inspire-job-{rec_id}",
                    url=portal,
                    title=f"{position} — {inst_str}",
                    summary=f"机构：{inst_str} | 地区：{reg_str} | 级别：{', '.join(ranks) or category} | 截止：{deadline or '见官网'}\n{desc}",
                    category=category,
                    institution=inst_str,
                    location=reg_str,
                    funding="详见官网",
                    deadline=deadline,
                    apply_url=apply_url,
                    eligibility="面向天文 / 物理相关专业国际申请者",
                    published_at=parse_datetime(hit.get("created")) or datetime.now(UTC),
                    tags=list(dict.fromkeys([category, *source.topic_tags])),
                    raw={"ranks": ranks, "regions": regions},
                )
            )
            if len(items) >= max_results:
                break
        return items


class InspireConferencesCollector(BaseCollector):
    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        cfg = source.config or {}
        query = str(cfg.get("query") or "astrophysics OR astronomy OR cosmology")
        max_results = int(cfg.get("max_results") or 20)
        exclude_china = bool(cfg.get("exclude_china", False))
        only_china = bool(cfg.get("only_china", False))
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        payload = json.loads(fetch_url(source.url, params={"q": query, "sort": "datedesc", "size": 50}).text)
        hits = payload.get("hits", {}).get("hits", [])
        items: list[RawOpportunity] = []
        for hit in hits:
            rec_id = str(hit.get("id") or "")
            meta = hit.get("metadata") or {}
            titles = meta.get("titles") or []
            title = str(titles[0].get("title") or "").strip() if titles else ""
            if not title:
                continue
            opening = str(meta.get("opening_date") or "").strip()
            closing = str(meta.get("closing_date") or "").strip()
            end_date = closing or opening
            if end_date and end_date < today:
                continue
            addrs = meta.get("addresses") or []
            addr = addrs[0] if addrs and isinstance(addrs[0], dict) else {}
            cc = str(addr.get("country_code") or "").strip()
            cities = [str(c) for c in (addr.get("cities") or []) if str(c).strip()]
            loc = ", ".join([*cities[:1], cc]) if (cities or cc) else ("中国" if only_china else "海外")
            short = meta.get("short_description")
            desc = strip_html(short.get("value") if isinstance(short, dict) else "", max_chars=1200)
            is_cn = is_china_location(text_blob=f"{title} {loc} {desc[:400]}", country_code=cc)
            if exclude_china and is_cn:
                continue
            if only_china and not is_cn:
                continue
            portal = f"https://inspirehep.net/conferences/{rec_id}" if rec_id else source.url
            urls = [
                str(u.get("value") or "").strip()
                for u in (meta.get("urls") or [])
                if isinstance(u, dict) and str(u.get("value") or "").startswith("http")
            ]
            apply_url = urls[0] if urls else portal
            items.append(
                RawOpportunity(
                    external_id=f"inspire-conf-{rec_id}",
                    url=portal,
                    title=title,
                    summary=f"国际会议/暑期学校 | 时间：{opening or '待定'} ~ {closing or '待定'} | 地点：{loc}\n{desc}",
                    category="conference",
                    institution=loc,
                    location=loc,
                    funding="详见官网",
                    # INSPIRE only provides conference start/end dates, not an
                    # application deadline; leave deadline empty and show the
                    # dates in the summary instead of mislabelling opening_date.
                    deadline=None,
                    apply_url=apply_url,
                    eligibility="面向天文 / 天体物理研究者与学生",
                    published_at=parse_datetime(opening) or datetime.now(UTC),
                    tags=list(dict.fromkeys(["conference", *source.topic_tags])),
                    raw={"opening": opening, "closing": closing},
                )
            )
            if len(items) >= max_results:
                break
        return items
