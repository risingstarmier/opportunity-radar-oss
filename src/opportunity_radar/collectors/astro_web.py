from __future__ import annotations

import re
from datetime import UTC, datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..http import fetch_url
from ..models import Source
from ..normalization import RawOpportunity, is_china_location, normalize_category
from .base import BaseCollector


def _program_catalog(source: Source, cfg: dict, now: datetime) -> list[RawOpportunity]:
    exclude_china = bool(cfg.get("exclude_china", False))
    items: list[RawOpportunity] = []
    portal_name = str(cfg.get("portal_name") or source.platform or source.name).strip()
    default_location = str(cfg.get("location") or "海外").strip()
    default_funding = str(cfg.get("funding") or "详见官网").strip()
    default_eligibility = str(cfg.get("default_eligibility") or "详见官方申请说明").strip()
    for raw in cfg.get("programs") or []:
        if not isinstance(raw, dict) or raw.get("disabled"):
            continue
        pid = str(raw.get("id") or "").strip()
        title = str(raw.get("title") or "").strip()
        url = str(raw.get("url") or "").strip()
        if not pid or not title or not url.startswith("http"):
            continue
        category = normalize_category(str(raw.get("category") or cfg.get("category_hint") or "summer_intern"), "summer_intern")
        institution = str(raw.get("institution") or source.name).strip()
        location = str(raw.get("location") or default_location).strip()
        deadline = str(raw.get("deadline") or "见官网").strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", deadline) and deadline < now.date().isoformat():
            continue
        description = str(raw.get("description") or "").strip()
        if exclude_china and is_china_location(text_blob=f"{title} {institution} {location} {description}"):
            continue
        raw_tags = [str(t).strip().lower() for t in (raw.get("tags") or []) if str(t).strip()]
        items.append(
            RawOpportunity(
                external_id=f"program-{pid}"[:512],
                url=url,
                title=title,
                summary=f"预置目录，开放状态请查官网。机构：{institution} | 地区：{location} | 截止：{deadline}\n{description}",
                category=category,
                institution=institution,
                location=location,
                funding=str(raw.get("funding") or default_funding),
                deadline=deadline,
                apply_url=url,
                eligibility=str(raw.get("eligibility") or default_eligibility),
                published_at=now,
                tags=list(dict.fromkeys([category, *raw_tags, *list(source.topic_tags or [])])),
                raw={"source_portal": portal_name},
            )
        )
    return items


class AstroWebCollector(BaseCollector):
    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        cfg = source.config or {}
        mode = str(cfg.get("mode") or "eso_meetings")
        exclude_china = bool(cfg.get("exclude_china", False))
        now = datetime.now(UTC)
        if mode == "program_catalog":
            return _program_catalog(source, cfg, now)
        html = fetch_url(source.url).text
        soup = BeautifulSoup(html, "html.parser")
        items: list[RawOpportunity] = []
        if mode == "eso_meetings":
            seen: set[str] = set()
            for a in soup.find_all("a", href=True):
                href = str(a["href"]).strip()
                text = " ".join(a.get_text(" ", strip=True).split())
                if len(text) < 12 or "mailto:" in href or not re.search(r"/sci/meetings/202[6-9]/", href):
                    continue
                full_url = urljoin(source.url, href)
                if full_url in seen:
                    continue
                seen.add(full_url)
                parent_txt = " ".join(a.parent.get_text(" ", strip=True).split())[:320] if a.parent else text
                if exclude_china and is_china_location(text_blob=f"{text} {parent_txt}"):
                    continue
                items.append(
                    RawOpportunity(
                        external_id=f"eso-meet-{href.strip('/').split('/')[-1]}",
                        url=full_url,
                        title=f"ESO 会议：{text}",
                        summary=f"欧洲南方天文台 (ESO) 官方国际会议/研讨会 | 地点：欧洲/智利\n{parent_txt}",
                        category="conference",
                        institution="ESO (欧洲南方天文台)",
                        location="德国加兴 / 智利圣地亚哥",
                        deadline="见官网",
                        apply_url=full_url,
                        tags=["conference", "europe", "eso"],
                        raw={"source_portal": "ESO Meetings"},
                    )
                )
            return items[:15]
        if mode == "eso_studentships":
            programs = [
                ("eso-phd-studentship", "ESO PhD Studentship Programme (Garching & Chile)", "https://www.eso.org/sci/activities/fellowships-and-studentships/studentship-programme.html", "phd", "面向全球在读博士生的 1–2 年全额资助联合培养项目，在德国加兴或智利圣地亚哥 ESO 总部开展研究，提供月津贴、机票与医保。"),
                ("eso-summer-research", "ESO Summer Research Programme (Garching, Germany)", "https://www.eso.org/sci/meetings/2027/SummerResearch2027.html", "summer_intern", "欧洲南方天文台每年暑期在德国加兴举办的 6 周全额资助本科/硕士暑研项目（覆盖往返机票、住宿与生活津贴），国际生可申。"),
                ("eso-fellowship", "ESO Fellowship Programme (Garching & Chile)", "https://www.eso.org/sci/activities/fellowships-and-studentships/fellowship-programme.html", "job", "ESO 官方 3–4 年青年研究员资助项目，面向天体物理博士毕业生。"),
            ]
            page_text = " ".join(soup.get_text(" ", strip=True).split())[:600]
            for eid, title, purl, cat, desc in programs:
                items.append(
                    RawOpportunity(
                        external_id=eid,
                        url=purl,
                        title=title,
                        summary=f"{desc}\n官网说明摘要：{page_text[:400]}",
                        category=normalize_category(cat),
                        institution="ESO (欧洲南方天文台)",
                        location="德国 · 欧洲 / 智利",
                        funding="全额资助 + 津贴/差旅",
                        deadline="见官网",
                        apply_url=purl,
                        eligibility="面向天文 / 天体物理学生与青年研究者",
                        tags=[cat, "europe", "eso"],
                        raw={"source_portal": "ESO Official"},
                    )
                )
            return items
        return items
