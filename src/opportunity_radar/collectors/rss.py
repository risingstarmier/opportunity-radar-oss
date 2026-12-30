from __future__ import annotations

from datetime import datetime

import feedparser

from ..http import fetch_url
from ..models import Source
from ..normalization import (
    RawOpportunity,
    is_china_location,
    normalize_category,
    strip_html,
)
from .base import BaseCollector


class RSSCollector(BaseCollector):
    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        cfg = source.config or {}
        keywords = [str(k).strip().lower() for k in cfg.get("include_keywords", []) if str(k).strip()]
        title_keywords = [str(k).strip().lower() for k in cfg.get("title_keywords", []) if str(k).strip()]
        exclude_keywords = [str(k).strip().lower() for k in cfg.get("exclude_keywords", []) if str(k).strip()]
        category_hint = normalize_category(str(cfg.get("category_hint") or "summer_intern"))
        exclude_china = bool(cfg.get("exclude_china", False))
        resp = fetch_url(source.url, timeout=25)
        feed = feedparser.parse(resp.text)
        items: list[RawOpportunity] = []
        for entry in feed.entries:
            link = str(entry.get("link") or "").strip()
            title = strip_html(entry.get("title"), max_chars=400)
            if not link or not title:
                continue
            summary = strip_html(entry.get("summary") or entry.get("description"), max_chars=1500)
            title_low = title.lower()
            blob_low = f"{title} {summary}".lower()
            if title_keywords and not any(k in title_low for k in title_keywords):
                continue
            if keywords and not any(k in blob_low for k in keywords):
                continue
            if exclude_keywords and any(k in blob_low for k in exclude_keywords):
                continue
            if exclude_china and is_china_location(text_blob=f"{title} {summary}"):
                continue
            items.append(
                RawOpportunity(
                    external_id=str(entry.get("id") or link)[:512],
                    url=link,
                    title=title,
                    summary=summary,
                    category=category_hint,
                    institution=str(cfg.get("institution") or source.name),
                    location=str(cfg.get("location") or "海外"),
                    funding=str(cfg.get("funding") or "详见官网"),
                    apply_url=link,
                    tags=list(source.topic_tags or []),
                    raw={"feed_title": str(feed.feed.get("title") or "")},
                )
            )
        return items
