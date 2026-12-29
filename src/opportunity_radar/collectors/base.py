from __future__ import annotations

from datetime import datetime
from typing import Protocol

from ..models import Source
from ..normalization import RawOpportunity


class BaseCollector(Protocol):
    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]: ...


def build_collector(source_type: str) -> BaseCollector:
    from .ajo import AJOCollector
    from .astro_web import AstroWebCollector
    from .ats import AshbyCollector, GreenhouseCollector, LeverCollector
    from .inspire import InspireConferencesCollector, InspireJobsCollector
    from .pi_watch import PIWatchCollector
    from .rss import RSSCollector
    from .web_generic import ManualClipCollector, PageWatchCollector, WebListCollector

    registry: dict[str, type] = {
        "rss": RSSCollector,
        "ajo_rss": AJOCollector,
        "inspire_jobs": InspireJobsCollector,
        "inspire_conf": InspireConferencesCollector,
        "astro_web": AstroWebCollector,
        "web_list": WebListCollector,
        "page_watch": PageWatchCollector,
        "pi_watch": PIWatchCollector,
        "greenhouse": GreenhouseCollector,
        "lever": LeverCollector,
        "ashby": AshbyCollector,
        "manual_clip": ManualClipCollector,
    }
    cls = registry.get(source_type)
    if cls is None:
        raise ValueError(f"Unsupported source_type: {source_type}")
    return cls()
