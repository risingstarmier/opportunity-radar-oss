from __future__ import annotations

import json
import logging
import re
import warnings
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlsplit

import feedparser
import httpx
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

from ..collectors.pi_watch import extract_pi_page_signals
from ..collectors.web_generic import extract_page_watch_snapshot, extract_web_list_candidates
from ..http import fetch_url, validate_public_url
from ..normalization import strip_html

logger = logging.getLogger(__name__)
GH_REPO_RE = re.compile(r"^/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)(?:/.*)?$")
BSKY_PROFILE_RE = re.compile(r"^/profile/([^/]+)/?$")
REDDIT_SUB_RE = re.compile(r"^/r/([A-Za-z0-9_]+)(?:/.*)?$")
PI_URL_HINT_RE = re.compile(r"(?:openings|join[-_]?us|prospective|recruiting|lab|group|faculty|people|~[a-z0-9])", re.IGNORECASE)
FEED_MIMES = {"application/rss+xml", "application/atom+xml", "application/xml", "text/xml"}


@dataclass(slots=True)
class ProbeResult:
    ok: bool
    input_url: str
    resolved_url: str = ""
    source_type: str = "rss"
    route_tier: str = "L1_protocol"  # L1_protocol | L2_web_list | L3_page_watch | L4_blocked | error
    alt_mode: str | None = None
    http_status: int | None = None
    suggested_slug: str = ""
    suggested_name: str = ""
    suggested_platform: str = ""
    config: dict[str, Any] = field(default_factory=dict)
    samples: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "input_url": self.input_url,
            "resolved_url": self.resolved_url,
            "source_type": self.source_type,
            "route_tier": self.route_tier,
            "alt_mode": self.alt_mode,
            "http_status": self.http_status,
            "suggested_slug": self.suggested_slug,
            "suggested_name": self.suggested_name,
            "suggested_platform": self.suggested_platform or self.suggested_name,
            "config": self.config,
            "samples": self.samples,
            "error": self.error,
        }


def _slug(prefix: str, text: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return f"{prefix}-{clean[:44]}" if clean else f"{prefix}-source"


def _host_label(host: str) -> str:
    h = host.lower().removeprefix("www.")
    return h.split(".", 1)[0].upper() if len(h.split(".", 1)[0]) <= 5 else h


def _validate_public_url(url: str) -> None:
    validate_public_url(url)


def _fetch(url: str, timeout: float = 15.0, *, max_redirects: int = 5, max_bytes: int = 5 * 1024 * 1024) -> httpx.Response:
    return fetch_url(
        url,
        timeout=timeout,
        max_retries=1,
        max_redirects=max_redirects,
        max_bytes=max_bytes,
        raise_for_status=False,
    )


def _parse_feed(xml: str, max_samples: int = 5) -> tuple[str, list[dict[str, Any]]]:
    parsed = feedparser.parse(xml)
    samples = []
    for e in parsed.entries[:max_samples]:
        samples.append(
            {
                "title": strip_html(e.get("title"), max_chars=220) or "(untitled)",
                "url": str(e.get("link") or ""),
                "summary": strip_html(e.get("summary") or e.get("description"), max_chars=260),
            }
        )
    return str(parsed.feed.get("title") or "").strip(), samples


def probe_source_url(raw_url: str, *, prefer_mode: str = "auto") -> ProbeResult:
    """Four-tier smart URL router: L1 protocol/RSS -> L2 web_list -> L3 page_watch -> L4 blocked."""
    url = raw_url.strip()
    if not url:
        return ProbeResult(ok=False, input_url=raw_url, route_tier="error", error="URL 不能为空")
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    path_slug = parsed.path.strip("/").replace("/", "-")[:24]

    try:
        # L1 fast-path: Greenhouse Company ATS Board
        if host in {"boards.greenhouse.io", "job-boards.greenhouse.io", "boards-api.greenhouse.io"} and prefer_mode == "auto":
            segs = [s for s in parsed.path.split("/") if s]
            token = segs[segs.index("boards") + 1] if "boards" in segs and segs.index("boards") + 1 < len(segs) else (segs[0] if segs else "")
            if token:
                api_url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
                resp = _fetch(api_url, max_bytes=16 * 1024 * 1024)
                if resp.status_code == 200:
                    data = json.loads(resp.text)
                    jobs = data.get("jobs") or []
                    samples = [
                        {
                            "title": strip_html(j.get("title"), max_chars=180),
                            "url": str(j.get("absolute_url") or ""),
                            "summary": strip_html((j.get("location") or {}).get("name"), max_chars=120),
                        }
                        for j in jobs[:5]
                    ]
                    return ProbeResult(
                        ok=True,
                        input_url=url,
                        resolved_url=f"https://boards.greenhouse.io/{token}",
                        source_type="greenhouse",
                        route_tier="L1_protocol",
                        http_status=200,
                        suggested_slug=_slug("gh-ats", token),
                        suggested_name=f"{token.title()} · 官方直招 (Greenhouse)",
                        suggested_platform=token.title(),
                        config={"board_token": token, "category_hint": "job"},
                        samples=samples,
                    )

        # L1 fast-path: Lever Company ATS Board
        if host in {"jobs.lever.co", "api.lever.co"} and prefer_mode == "auto":
            segs = [s for s in parsed.path.split("/") if s]
            token = segs[segs.index("postings") + 1] if "postings" in segs and segs.index("postings") + 1 < len(segs) else (segs[0] if segs else "")
            if token:
                api_url = f"https://api.lever.co/v0/postings/{token}?mode=json"
                resp = _fetch(api_url)
                if resp.status_code == 200:
                    jobs = json.loads(resp.text)
                    samples = [
                        {
                            "title": strip_html(j.get("text"), max_chars=180),
                            "url": str(j.get("hostedUrl") or ""),
                            "summary": strip_html((j.get("categories") or {}).get("location"), max_chars=120),
                        }
                        for j in (jobs if isinstance(jobs, list) else [])[:5]
                    ]
                    return ProbeResult(
                        ok=True,
                        input_url=url,
                        resolved_url=f"https://jobs.lever.co/{token}",
                        source_type="lever",
                        route_tier="L1_protocol",
                        http_status=200,
                        suggested_slug=_slug("lever", token),
                        suggested_name=f"{token.title()} · 官方直招 (Lever)",
                        suggested_platform=token.title(),
                        config={"board_token": token, "category_hint": "job"},
                        samples=samples,
                    )

        # L1 fast-path: Ashby Company ATS Board (OpenAI, Linear, Perplexity, Vercel...)
        if host in {"jobs.ashbyhq.com", "api.ashbyhq.com"} and prefer_mode == "auto":
            segs = [s for s in parsed.path.split("/") if s]
            token = segs[segs.index("job-board") + 1] if "job-board" in segs and segs.index("job-board") + 1 < len(segs) else (segs[0] if segs else "")
            if token:
                api_url = f"https://api.ashbyhq.com/posting-api/job-board/{token}"
                resp = _fetch(api_url, max_bytes=16 * 1024 * 1024)
                if resp.status_code == 200:
                    data = json.loads(resp.text)
                    jobs = data.get("jobs") or []
                    samples = [
                        {
                            "title": strip_html(j.get("title"), max_chars=180),
                            "url": str(j.get("jobUrl") or ""),
                            "summary": strip_html(j.get("location"), max_chars=120),
                        }
                        for j in jobs[:5]
                    ]
                    return ProbeResult(
                        ok=True,
                        input_url=url,
                        resolved_url=f"https://jobs.ashbyhq.com/{token}",
                        source_type="ashby",
                        route_tier="L1_protocol",
                        http_status=200,
                        suggested_slug=_slug("ashby", token),
                        suggested_name=f"{token.title()} · 官方直招 (Ashby)",
                        suggested_platform=token.title(),
                        config={"board_token": token, "category_hint": "job"},
                        samples=samples,
                    )

        # L1 fast-path: Bluesky PI / Creator profile native RSS
        if host in {"bsky.app", "www.bsky.app"} and prefer_mode == "auto":
            bm = BSKY_PROFILE_RE.match(parsed.path)
            if bm:
                handle = bm.group(1)
                rss_url = f"https://bsky.app/profile/{handle}/rss"
                resp = _fetch(rss_url)
                if resp.status_code == 200:
                    title, samples = _parse_feed(resp.text)
                    return ProbeResult(
                        ok=True,
                        input_url=url,
                        resolved_url=rss_url,
                        source_type="rss",
                        route_tier="L1_protocol",
                        http_status=200,
                        suggested_slug=_slug("bsky", handle),
                        suggested_name=(title or f"Bluesky · {handle}")[:180],
                        suggested_platform=f"Bluesky · {handle.split('.')[0]}",
                        config={"include_keywords": ["phd", "postdoc", "intern", "fellow", "hiring", "openings", "position", "summer", "scholarship", "招", "实习"]},
                        samples=samples,
                    )

        # L1 fast-path: Reddit subreddit native .rss
        if host in {"reddit.com", "www.reddit.com", "old.reddit.com"} and prefer_mode == "auto":
            rm = REDDIT_SUB_RE.match(parsed.path)
            if rm and not parsed.path.endswith(".rss"):
                sub = rm.group(1)
                rss_url = f"https://www.reddit.com/r/{sub}/.rss"
                resp = _fetch(rss_url)
                if resp.status_code == 200:
                    title, samples = _parse_feed(resp.text)
                    if samples:
                        return ProbeResult(
                            ok=True,
                            input_url=url,
                            resolved_url=rss_url,
                            source_type="rss",
                            route_tier="L1_protocol",
                            http_status=200,
                            suggested_slug=_slug("reddit", sub),
                            suggested_name=(title or f"Reddit r/{sub}")[:180],
                            suggested_platform=f"Reddit r/{sub}",
                            config={"include_keywords": ["phd", "intern", "fellowship", "summer", "hiring", "job", "position", "grant", "scholarship"]},
                            samples=samples,
                        )

        # L1 fast-path: GitHub repo releases Atom
        if host == "github.com" and prefer_mode == "auto":
            m = GH_REPO_RE.match(parsed.path)
            if m and not parsed.path.endswith(".atom"):
                owner, repo = m.group(1), m.group(2).removesuffix(".git")
                atom = f"https://github.com/{owner}/{repo}/releases.atom"
                resp = _fetch(atom)
                if resp.status_code == 200:
                    title, samples = _parse_feed(resp.text)
                    if samples:
                        return ProbeResult(
                            ok=True,
                            input_url=url,
                            resolved_url=atom,
                            source_type="rss",
                            route_tier="L1_protocol",
                            http_status=200,
                            suggested_slug=_slug("gh", f"{owner}-{repo}"),
                            suggested_name=title or f"GitHub Releases - {owner}/{repo}",
                            suggested_platform="GitHub",
                            samples=samples,
                        )

        # L1 fast-path: INSPIRE-HEP API (jobs & conferences)
        if host == "inspirehep.net" and parsed.path.startswith("/api/jobs"):
            resp = _fetch(url)
            if resp.status_code == 200:
                return ProbeResult(
                    ok=True,
                    input_url=url,
                    resolved_url=str(resp.url),
                    source_type="inspire_jobs",
                    route_tier="L1_protocol",
                    http_status=200,
                    suggested_slug=_slug("inspire", "jobs"),
                    suggested_name="INSPIRE-HEP 职位源",
                    suggested_platform="INSPIRE-HEP",
                )

        if host == "inspirehep.net" and parsed.path.startswith("/api/conferences"):
            resp = _fetch(url)
            if resp.status_code == 200:
                return ProbeResult(
                    ok=True,
                    input_url=url,
                    resolved_url=str(resp.url),
                    source_type="inspire_conf",
                    route_tier="L1_protocol",
                    http_status=200,
                    suggested_slug=_slug("inspire", "conferences"),
                    suggested_name="INSPIRE-HEP 国际会议与暑校",
                    suggested_platform="INSPIRE-HEP",
                )

        # L1 fast-path: AcademicJobsOnline
        if "academicjobsonline.org" in host and prefer_mode == "auto":
            ajo_rss = "https://academicjobsonline.org/ajo?joblst--------rss"
            resp = _fetch(ajo_rss)
            if resp.status_code == 200:
                title, samples = _parse_feed(resp.text)
                if samples:
                    return ProbeResult(
                        ok=True,
                        input_url=url,
                        resolved_url=ajo_rss,
                        source_type="ajo_rss",
                        route_tier="L1_protocol",
                        http_status=200,
                        suggested_slug="ajo-jobs",
                        suggested_name=title or "AcademicJobsOnline 岗位订阅",
                        suggested_platform="AcademicJobsOnline",
                        samples=samples,
                    )

        resp = _fetch(url)
        final_url = str(resp.url)
        final_host = (urlsplit(final_url).hostname or host).lower().removeprefix("www.")

        # L4 graceful fallback on login wall / anti-bot / rate limit
        if resp.status_code in {401, 403, 406, 429, 451, 503}:
            return ProbeResult(
                ok=False,
                input_url=url,
                resolved_url=final_url,
                source_type="external_link",
                route_tier="L4_blocked",
                http_status=resp.status_code,
                suggested_slug=_slug("ext", f"{final_host}-{path_slug}"),
                suggested_name=_host_label(final_host),
                suggested_platform=_host_label(final_host),
                error=(
                    f"该站点返回 HTTP {resp.status_code}（需登录或有防爬限制）。"
                    "建议一键加入「快捷外链墙」，或复制页面正文使用「粘贴文案 3 秒提炼」。"
                ),
            )
        resp.raise_for_status()

        # L1: direct RSS / Atom feed
        if prefer_mode == "auto":
            title, samples = _parse_feed(resp.text)
            if samples:
                return ProbeResult(
                    ok=True,
                    input_url=url,
                    resolved_url=final_url,
                    source_type="rss",
                    route_tier="L1_protocol",
                    http_status=resp.status_code,
                    suggested_slug=_slug("rss", final_host),
                    suggested_name=(title or final_host)[:180],
                    suggested_platform=_host_label(final_host),
                    samples=samples,
                )

            # L1b: HTML <link rel="alternate" type="application/rss+xml"> discovery
            soup = BeautifulSoup(resp.text, "html.parser")
            for link in soup.find_all("link", rel=True):
                rels = [str(r).lower() for r in (link.get("rel") or [])]
                mime = str(link.get("type") or "").lower().split(";", 1)[0].strip()
                href = str(link.get("href") or "").strip()
                if "alternate" in rels and href and (mime in FEED_MIMES or "rss" in mime or "atom" in mime):
                    feed_url = urljoin(final_url, href)
                    try:
                        c_resp = _fetch(feed_url, timeout=10.0)
                        if c_resp.status_code == 200:
                            c_title, c_samples = _parse_feed(c_resp.text)
                            if c_samples:
                                return ProbeResult(
                                    ok=True,
                                    input_url=url,
                                    resolved_url=str(c_resp.url),
                                    source_type="rss",
                                    route_tier="L1_protocol",
                                    alt_mode="web_list",
                                    http_status=200,
                                    suggested_slug=_slug("rss", final_host),
                                    suggested_name=(c_title or final_host)[:180],
                                    suggested_platform=_host_label(final_host),
                                    samples=c_samples,
                                )
                    except Exception as exc:  # noqa: BLE001
                        logger.debug('alternate feed skip: %s', exc)
                        continue

        # L2: Generic Web List extraction (any normal listing webpage with >= 3 opportunity links)
        if prefer_mode in {"auto", "web_list"}:
            page_title, list_items, inferred_regex = extract_web_list_candidates(
                resp.text, final_url, max_items=12
            )
            if len(list_items) >= 3 or (prefer_mode == "web_list" and len(list_items) >= 1):
                cfg: dict[str, Any] = {}
                if inferred_regex:
                    cfg["href_regex"] = inferred_regex
                return ProbeResult(
                    ok=True,
                    input_url=url,
                    resolved_url=final_url,
                    source_type="web_list",
                    route_tier="L2_web_list",
                    alt_mode="page_watch",
                    http_status=resp.status_code,
                    suggested_slug=_slug("web", f"{final_host}-{path_slug}"),
                    suggested_name=(page_title or final_host)[:180],
                    suggested_platform=_host_label(final_host),
                    config=cfg,
                    samples=list_items[:5],
                )

        # L3-PI: Explicit PI/Lab Semantic Diff Sentinel mode OR auto-detected academic openings page
        if prefer_mode == "pi_watch":
            sig = extract_pi_page_signals(resp.text, final_url)
            return ProbeResult(
                ok=True,
                input_url=url,
                resolved_url=final_url,
                source_type="pi_watch",
                route_tier="L3_page_watch",
                alt_mode="web_list",
                http_status=resp.status_code,
                suggested_slug=_slug("pi", f"{final_host}-{path_slug}"),
                suggested_name=(sig["title"] or final_host)[:180],
                suggested_platform=_host_label(final_host),
                config={
                    "display_title": sig["title"][:160],
                    "last_page_hash": sig["page_hash"],
                    "last_snapshot_text": sig["text"][:2400],
                    "last_recruit_state": sig["recruit_state"],
                    "category_hint": "phd",
                },
                samples=[
                    {
                        "title": f"[{sig['recruit_state']}] {sig['title']}",
                        "url": final_url,
                        "summary": (" | ".join(sig["open_highlights"][:2]) or sig["text"][:240]),
                        "deadline": sig["deadline"],
                    }
                ],
            )

        # L3: Single-Page Program Sentinel (page_watch) or auto-PI sentinel
        snap = extract_page_watch_snapshot(resp.text, final_url)
        if len(snap["summary"]) >= 25 or snap["title"]:
            pi_sig = extract_pi_page_signals(resp.text, final_url)
            is_pi_like = (
                prefer_mode == "auto"
                and (PI_URL_HINT_RE.search(final_url) is not None or pi_sig["recruit_state"] == "open")
                and any(k in final_host for k in (".edu", ".ac.", "mpg.de", "ethz.ch", "epfl.ch", "github.io", "uni-"))
            )
            if is_pi_like:
                return ProbeResult(
                    ok=True,
                    input_url=url,
                    resolved_url=final_url,
                    source_type="pi_watch",
                    route_tier="L3_page_watch",
                    alt_mode="page_watch",
                    http_status=resp.status_code,
                    suggested_slug=_slug("pi", f"{final_host}-{path_slug}"),
                    suggested_name=(pi_sig["title"] or final_host)[:180],
                    suggested_platform=_host_label(final_host),
                    config={
                        "display_title": pi_sig["title"][:160],
                        "last_page_hash": pi_sig["page_hash"],
                        "last_snapshot_text": pi_sig["text"][:2400],
                        "last_recruit_state": pi_sig["recruit_state"],
                        "category_hint": "phd",
                    },
                    samples=[
                        {
                            "title": pi_sig["title"],
                            "url": final_url,
                            "summary": (" | ".join(pi_sig["open_highlights"][:2]) or pi_sig["text"][:240]),
                            "deadline": pi_sig["deadline"],
                        }
                    ],
                )
            return ProbeResult(
                ok=True,
                input_url=url,
                resolved_url=final_url,
                source_type="page_watch",
                route_tier="L3_page_watch",
                alt_mode="pi_watch",
                http_status=resp.status_code,
                suggested_slug=_slug("watch", f"{final_host}-{path_slug}"),
                suggested_name=(snap["title"] or final_host)[:180],
                suggested_platform=_host_label(final_host),
                config={
                    "display_title": snap["title"][:160],
                    "last_page_hash": snap["page_hash"],
                },
                samples=[
                    {
                        "title": snap["title"],
                        "url": final_url,
                        "summary": snap["summary"][:260],
                        "deadline": snap["deadline"],
                    }
                ],
            )

        return ProbeResult(
            ok=False,
            input_url=url,
            resolved_url=final_url,
            route_tier="error",
            http_status=resp.status_code,
            error="未能从该页面提取到有效内容",
        )
    except Exception as exc:  # noqa: BLE001
        return ProbeResult(
            ok=False,
            input_url=url,
            route_tier="error",
            error=f"探测失败：{exc}",
        )
