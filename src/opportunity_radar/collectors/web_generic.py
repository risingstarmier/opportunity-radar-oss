from __future__ import annotations

import hashlib
import re
import warnings
from collections import Counter
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

from ..http import fetch_url
from ..models import Source
from ..normalization import RawOpportunity, normalize_category, strip_html
from .base import BaseCollector

_DATE_PATTERNS = [
    re.compile(r"\b(20(?:2[5-9]|3[0-9]))-(\d{2})-(\d{2})\b"),
    re.compile(r"\b(\d{1,2})/(\d{1,2})/(20(?:2[5-9]|3[0-9]))\b"),
    re.compile(r"(20(?:2[5-9]|3[0-9]))\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日"),
    re.compile(
        r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
        r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
        r"\s+(\d{1,2}),?\s+(20(?:2[5-9]|3[0-9]))\b",
        re.IGNORECASE,
    ),
]

_MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

_SKIP_HREF_RE = re.compile(
    r"^(?:mailto:|tel:|javascript:|#)|"
    r"(?:/login|/signin|/signup|/register|/privacy|/terms|/cookie|/contact|/about/?$|"
    r"/bus[-_]?service|/student[-_]?profiles|/campus[-_]?life|/housing|/facilities|/faq/?$|"
    r"/sitemap|/directory|/alumni|/donate|/giving|/library|/accessibility|/conditions/?$|"
    r"/current[-_]?employees|/work[-_]?experience|/news[-_]?events|/prog/thesis/|/selectBoardList|"
    r"twitter\.com|x\.com|facebook\.com|instagram\.com|youtube\.com|linkedin\.com/share)",
    re.IGNORECASE,
)

_JUNK_URL_OR_TITLE_RE = re.compile(
    r"(?:bus[-_ ]?service|stromlo[- ]?bus|student[-_ ]?profiles?|campus[-_ ]?life|"
    r"employment conditions|current[-_ ]?employees|work[-_ ]?experience|cost of attendance|"
    r"research facilities|admissions? timeline|校园生活|班车|学生档案|雇佣条件|内部候选人|招生时间线|"
    r"师资与科研设施|最新研究概览|科研成果与岗位信息页|研究中心列表|差旅助理|科学讲解员|travel assistant|"
    r"science presenter|cookie policy|privacy policy|sign in|log in|404 not found|page not found)",
    re.IGNORECASE,
)


def is_junk_opportunity_entry(title: str, url: str = "", summary: str = "") -> bool:
    """Detect site navigation chrome, bus schedules, HR policy pages, or non-opportunity filler."""
    t = (title or "").strip()
    u = (url or "").strip()
    if not t or len(t) < 4:
        return True
    if _JUNK_URL_OR_TITLE_RE.search(f"{t} {u}"):
        return True
    if _SKIP_HREF_RE.search(u):
        return True
    # Reject generic portal overview links with no program substance
    return bool(
        re.fullmatch(
            r"(?:home|about|study|jobs|careers|admissions|apply|more|read more|view all|overview)",
            t,
            re.IGNORECASE,
        )
    )

_OPP_SIGNAL_RE = re.compile(
    r"(?:job|jobs|career|intern|summer|fellow|scholar|phd|master|msc|grant|fund|award|"
    r"program|programme|position|vacanc|opportunit|openings|apply|admission|conference|"
    r"workshop|school|call|competition|hackathon|postdoc|postbac|research|"
    r"招聘|实习|校招|暑研|夏令营|奖学金|硕士|博士|竞赛|资助|项目|申请|通知|公告)",
    re.IGNORECASE,
)


def _valid_iso(yyyy: int, mm: int, dd: int) -> str | None:
    try:
        datetime(yyyy, mm, dd, tzinfo=UTC)
    except ValueError:
        return None
    return f"{yyyy:04d}-{mm:02d}-{dd:02d}"


def extract_first_date(text: str) -> str | None:
    if not text:
        return None
    m0 = _DATE_PATTERNS[0].search(text)
    if m0:
        iso = _valid_iso(int(m0.group(1)), int(m0.group(2)), int(m0.group(3)))
        if iso:
            return iso
    m1 = _DATE_PATTERNS[1].search(text)
    if m1:
        a, b, yyyy = int(m1.group(1)), int(m1.group(2)), int(m1.group(3))
        if a > 12:
            iso = _valid_iso(yyyy, b, a)
        elif b > 12:
            iso = _valid_iso(yyyy, a, b)
        else:
            iso = _valid_iso(yyyy, b, a) or _valid_iso(yyyy, a, b)
        if iso:
            return iso
    m2 = _DATE_PATTERNS[2].search(text)
    if m2:
        iso = _valid_iso(int(m2.group(1)), int(m2.group(2)), int(m2.group(3)))
        if iso:
            return iso
    m3 = _DATE_PATTERNS[3].search(text)
    if m3:
        mm = _MONTH_MAP.get(m3.group(1)[:3].lower())
        if mm:
            iso = _valid_iso(int(m3.group(3)), mm, int(m3.group(2)))
            if iso:
                return iso
    return None


def _clean_soup(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
        tag.decompose()
    return soup


def _infer_common_href_regex(urls: list[str], base_host: str) -> str:
    """Find a crisp path prefix regex if >= 3 extracted links share a clear path stem."""
    prefixes: Counter[str] = Counter()
    for u in urls:
        sp = urlsplit(u)
        if sp.hostname and sp.hostname.lower() != base_host:
            continue
        segs = [s for s in sp.path.split("/") if s]
        if len(segs) >= 2:
            prefixes[f"/{segs[0]}/"] += 1
    if not prefixes:
        return ""
    top_prefix, count = prefixes.most_common(1)[0]
    if count >= 3 and len(top_prefix) >= 4:
        return re.escape(top_prefix)
    return ""


def extract_web_list_candidates(
    html: str,
    base_url: str,
    *,
    css_selector: str = "",
    href_regex: str = "",
    include_keywords: list[str] | None = None,
    exclude_keywords: list[str] | None = None,
    max_items: int = 25,
) -> tuple[str, list[dict[str, Any]], str]:
    """Extract clean opportunity-like link items from any regular HTML listing page."""
    soup = _clean_soup(html)
    page_title = (
        strip_html(soup.title.get_text(" ", strip=True), max_chars=160)
        if soup.title
        else urlsplit(base_url).hostname or ""
    )

    # Prefer semantic main container when no explicit CSS selector is given
    if css_selector:
        try:
            anchors = soup.select(css_selector)
        except Exception:  # noqa: BLE001
            anchors = []
    else:
        for chrome in soup.find_all(["nav", "footer", "header"]):
            chrome.decompose()
        main_el = soup.find("main") or soup.find("article") or soup.body or soup
        anchors = main_el.find_all("a", href=True)

    href_re = None
    if href_regex and len(href_regex) <= 200:
        try:
            href_re = re.compile(href_regex, re.IGNORECASE)
        except re.error:
            href_re = None
    inc = [k.strip().lower() for k in (include_keywords or []) if k.strip()]
    exc = [k.strip().lower() for k in (exclude_keywords or []) if k.strip()]
    base_host = (urlsplit(base_url).hostname or "").lower()
    base_clean = base_url.rstrip("/")

    seen_urls: set[str] = set()
    scored: list[tuple[int, dict[str, Any]]] = []

    for a in anchors:
        if a.name != "a":
            a = a.find("a", href=True)
            if not a:
                continue
        raw_href = str(a.get("href") or "").strip()
        if not raw_href or _SKIP_HREF_RE.search(raw_href):
            continue
        full_url = urljoin(base_url, raw_href).split("#", 1)[0]
        if not full_url.startswith(("http://", "https://")) or full_url.rstrip("/") == base_clean:
            continue
        if full_url in seen_urls:
            continue

        title = strip_html(a.get_text(" ", strip=True), max_chars=200)
        if len(title) < 6 or len(title) > 200 or is_junk_opportunity_entry(title, full_url):
            continue
        if href_re and not href_re.search(full_url):
            continue

        container = a.find_parent(["li", "tr", "article", "section", "div"]) or a.parent
        ctx = (
            strip_html(container.get_text(" ", strip=True), max_chars=360)
            if container
            else title
        )
        blob = f"{title} {ctx} {full_url}".lower()
        if inc and not any(k in blob for k in inc):
            continue
        if exc and any(k in blob for k in exc):
            continue

        seen_urls.add(full_url)
        score = 0
        if _OPP_SIGNAL_RE.search(f"{title} {full_url}"):
            score += 4
        elif _OPP_SIGNAL_RE.search(ctx):
            score += 2
        dl = extract_first_date(f"{title} {ctx}")
        if dl:
            score += 3
        if 12 <= len(title) <= 130:
            score += 2
        if (urlsplit(full_url).hostname or "").lower() == base_host:
            score += 1
        if len(urlsplit(full_url).path.strip("/").split("/")) >= 2:
            score += 1

        # When no explicit selector/regex is configured, require a reasonable signal score
        if not css_selector and not href_re and score < 4:
            continue

        scored.append(
            (
                score,
                {
                    "title": title,
                    "url": full_url,
                    "summary": ctx,
                    "deadline": dl,
                },
            )
        )

    scored.sort(key=lambda pair: pair[0], reverse=True)
    picked = [item for _, item in scored[:max_items]]
    inferred_regex = href_regex or _infer_common_href_regex([i["url"] for i in picked], base_host)
    return page_title, picked, inferred_regex


def extract_page_watch_snapshot(html: str, page_url: str) -> dict[str, Any]:
    """Extract clean readable snapshot + semantic hash from a single program/opportunity webpage."""
    soup = _clean_soup(html)
    raw_title = (
        soup.title.get_text(" ", strip=True)
        if soup.title
        else (soup.find("h1").get_text(" ", strip=True) if soup.find("h1") else page_url)
    )
    title = strip_html(raw_title, max_chars=200) or page_url
    for chrome in soup.find_all(["nav", "footer"]):
        chrome.decompose()
    main_el = soup.find("main") or soup.find("article") or soup.body or soup
    body_text = strip_html(main_el.get_text(" ", strip=True), max_chars=2400)
    deadline = extract_first_date(f"{title} {body_text[:1500]}")
    # Semantic hash over normalized main text (ignores transient whitespace)
    norm_body = re.sub(r"\s+", " ", body_text[:1800]).strip().lower()
    page_hash = hashlib.sha256(norm_body.encode("utf-8")).hexdigest()[:24]
    return {
        "title": title,
        "url": page_url,
        "summary": body_text[:1400],
        "deadline": deadline,
        "page_hash": page_hash,
    }


class WebListCollector(BaseCollector):
    """Universal 0-token rule-driven collector for regular web listing pages (no RSS needed)."""

    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        cfg = source.config or {}
        resp = fetch_url(source.url, timeout=18.0)
        _page_title, candidates, _inferred = extract_web_list_candidates(
            resp.text,
            str(resp.url),
            css_selector=str(cfg.get("css_selector") or ""),
            href_regex=str(cfg.get("href_regex") or ""),
            include_keywords=list(cfg.get("include_keywords") or []),
            exclude_keywords=list(cfg.get("exclude_keywords") or []),
            max_items=int(cfg.get("max_results") or 25),
        )
        cat = normalize_category(str(cfg.get("category_hint") or "job"), default="job")
        inst_default = str(cfg.get("institution") or source.platform or source.name).strip()
        loc_default = str(cfg.get("location") or "待确认").strip()
        fund_default = str(cfg.get("funding") or "详见官网").strip()
        now = datetime.now(UTC)

        items: list[RawOpportunity] = []
        for cand in candidates:
            url = str(cand["url"])
            ext_id = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
            items.append(
                RawOpportunity(
                    external_id=f"web-{ext_id}",
                    url=url,
                    title=str(cand["title"]),
                    summary=str(cand["summary"] or cand["title"]),
                    category=cat,
                    institution=inst_default,
                    location=loc_default,
                    funding=fund_default,
                    deadline=cand.get("deadline"),
                    apply_url=url,
                    eligibility=str(cfg.get("eligibility") or "详见官方申请说明"),
                    published_at=now,
                    tags=list(dict.fromkeys([cat, *list(source.topic_tags or [])])),
                    raw={"collector": "web_list", "source_url": source.url},
                )
            )
        return items


class PageWatchCollector(BaseCollector):
    """Single-page program sentinel that tracks webpage content updates & deadline changes."""

    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        cfg = dict(source.config or {})
        resp = fetch_url(source.url, timeout=18.0)
        snap = extract_page_watch_snapshot(resp.text, str(resp.url))
        prev_hash = str(cfg.get("last_page_hash") or "")
        changed = bool(prev_hash and prev_hash != snap["page_hash"])

        if snap["page_hash"] != prev_hash:
            cfg["last_page_hash"] = snap["page_hash"]
            cfg["last_snapshot_at"] = datetime.now(UTC).isoformat()
            source.config = cfg

        cat = normalize_category(str(cfg.get("category_hint") or "summer_intern"), default="summer_intern")
        title = str(cfg.get("display_title") or source.name or snap["title"]).strip()
        summary = snap["summary"] or title
        tags = list(dict.fromkeys([cat, "page_watch", *list(source.topic_tags or [])]))
        if changed:
            summary = f"【官网页面有更新】{summary}"
            tags.append("page_updated")

        return [
            RawOpportunity(
                external_id=f"watch-{source.slug}",
                url=str(resp.url),
                title=title,
                summary=summary,
                category=cat,
                institution=str(cfg.get("institution") or source.platform or source.name).strip(),
                location=str(cfg.get("location") or "待确认").strip(),
                funding=str(cfg.get("funding") or "详见官网").strip(),
                deadline=str(cfg.get("deadline") or snap["deadline"] or "见官网"),
                apply_url=str(resp.url),
                eligibility=str(cfg.get("eligibility") or "详见官网最新通知"),
                published_at=datetime.now(UTC),
                tags=tags,
                fit_score=8.6 if changed else 8.0,
                raw={
                    "collector": "page_watch",
                    "page_hash": snap["page_hash"],
                    "page_changed": changed,
                },
            )
        ]


class ManualClipCollector(BaseCollector):
    """Placeholder collector for user-clipped opportunities (added via paste URL/text)."""

    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        return []
