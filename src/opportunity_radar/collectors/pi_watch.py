from __future__ import annotations

import difflib
import hashlib
import re
import warnings
from datetime import UTC, datetime
from typing import Any

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

from ..http import fetch_url
from ..models import Source
from ..normalization import RawOpportunity, normalize_category, strip_html
from .base import BaseCollector
from .web_generic import extract_first_date

_RECRUIT_OPEN_RE = re.compile(
    r"(?:recruiting|open position|openings|accepting application|looking for|"
    r"seeking (?:motivated |a )?(?:phd|ph\.d|master|student|intern|postdoc|researcher)|"
    r"funded phd|fully funded|join (?:our|my) (?:group|lab)|apply now|prospective student|"
    r"招收|招聘|课题组招|名额|博士生|硕士生|实习生|暑研|全额奖学金|欢迎联系|套磁)",
    re.IGNORECASE,
)
_RECRUIT_CLOSED_RE = re.compile(
    r"(?:not accepting|no open position|no openings|currently full|no longer accepting|暂不招收|已招满)",
    re.IGNORECASE,
)


def extract_pi_page_signals(html: str, page_url: str) -> dict[str, Any]:
    """Extract semantic lines and recruitment-status signals from a PI / Lab homepage."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "nav", "footer"]):
        tag.decompose()
    raw_title = (
        soup.title.get_text(" ", strip=True)
        if soup.title
        else (soup.find("h1").get_text(" ", strip=True) if soup.find("h1") else page_url)
    )
    title = strip_html(raw_title, max_chars=180) or page_url
    main = soup.find("main") or soup.find("article") or soup.body or soup

    lines: list[str] = []
    seen: set[str] = set()
    for el in main.find_all(["h1", "h2", "h3", "p", "li"]):
        txt = strip_html(el.get_text(" ", strip=True), max_chars=320)
        if len(txt) < 12:
            continue
        key = txt[:70].lower()
        if key in seen:
            continue
        seen.add(key)
        lines.append(txt)
        if len(lines) >= 60:
            break

    if not lines:
        body = strip_html(main.get_text(" ", strip=True), max_chars=2400)
        lines = [body] if body else []

    full_text = "\n".join(lines)[:2800]
    open_hits = [ln for ln in lines if _RECRUIT_OPEN_RE.search(ln)]
    closed_hits = [ln for ln in lines if _RECRUIT_CLOSED_RE.search(ln)]

    if open_hits and not closed_hits:
        recruit_state = "open"
    elif open_hits and closed_hits:
        recruit_state = "mixed"
    elif closed_hits:
        recruit_state = "closed"
    else:
        recruit_state = "neutral"

    norm = re.sub(r"\s+", " ", full_text).strip().lower()
    page_hash = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]
    deadline = extract_first_date(f"{title}\n{full_text[:1800]}")
    return {
        "title": title,
        "lines": lines,
        "text": full_text,
        "page_hash": page_hash,
        "recruit_state": recruit_state,
        "open_highlights": open_hits[:4],
        "deadline": deadline,
    }


def compute_added_lines(prev_text: str, new_text: str) -> list[str]:
    prev_lines = [ln.strip() for ln in (prev_text or "").splitlines() if ln.strip()]
    new_lines = [ln.strip() for ln in (new_text or "").splitlines() if ln.strip()]
    if not prev_lines:
        return []
    diff = difflib.unified_diff(prev_lines, new_lines, lineterm="", n=0)
    added: list[str] = []
    for row in diff:
        if row.startswith("+") and not row.startswith("+++"):
            clean = row[1:].strip()
            if len(clean) >= 12:
                added.append(clean)
    return added[:6]


class PIWatchCollector(BaseCollector):
    """Semantic Diff Sentinel for Principal Investigator (PI) & Lab Openings pages."""

    def collect(self, source: Source, *, since: datetime) -> list[RawOpportunity]:
        cfg = dict(source.config or {})
        resp = fetch_url(source.url, timeout=18.0)
        sig = extract_pi_page_signals(resp.text, str(resp.url))

        prev_hash = str(cfg.get("last_page_hash") or "")
        prev_text = str(cfg.get("last_snapshot_text") or "")
        changed = bool(prev_hash and prev_hash != sig["page_hash"])
        added_lines = compute_added_lines(prev_text, sig["text"]) if changed else []
        added_has_open = any(_RECRUIT_OPEN_RE.search(ln) for ln in added_lines)

        if sig["page_hash"] != prev_hash or not prev_text:
            cfg["last_page_hash"] = sig["page_hash"]
            cfg["last_snapshot_text"] = sig["text"][:2400]
            cfg["last_recruit_state"] = sig["recruit_state"]
            cfg["last_snapshot_at"] = datetime.now(UTC).isoformat()
            source.config = cfg

        cat = normalize_category(str(cfg.get("category_hint") or "phd"), default="phd")
        pi_name = str(cfg.get("pi_name") or source.platform or source.name).strip()
        title = str(cfg.get("display_title") or source.name or sig["title"]).strip()

        tags = list(dict.fromkeys([cat, "pi_watch", *list(source.topic_tags or [])]))
        fit_score = 8.0
        prefix_parts: list[str] = []

        if changed and added_has_open:
            tags.extend(["page_updated", "pi_openings"])
            fit_score = 9.4
            prefix_parts.append(f"【大PI主页新放出招人变动】{' | '.join(added_lines[:2])}")
        elif changed and added_lines:
            tags.append("page_updated")
            fit_score = 8.8
            prefix_parts.append(f"【主页内容更新】{' | '.join(added_lines[:2])}")
        elif sig["recruit_state"] == "open":
            tags.append("pi_openings")
            fit_score = 8.7
            prefix_parts.append(f"【检测到正在招人】{' | '.join(sig['open_highlights'][:2])}")
        elif sig["recruit_state"] == "closed":
            fit_score = 5.5
            prefix_parts.append("【主页提示当前暂满/暂停招收，继续盯守变动】")

        summary_body = "\n".join(sig["open_highlights"][:3]) if sig["open_highlights"] else sig["text"][:900]
        summary = "\n".join([*prefix_parts, summary_body]).strip()[:1600]

        return [
            RawOpportunity(
                external_id=f"pi-{source.slug}",
                url=str(resp.url),
                title=title,
                summary=summary or title,
                category=cat,
                institution=str(cfg.get("institution") or pi_name).strip(),
                location=str(cfg.get("location") or "待确认").strip(),
                funding=str(cfg.get("funding") or "课题组资助 / 详见PI主页").strip(),
                deadline=str(cfg.get("deadline") or sig["deadline"] or "见官网"),
                apply_url=str(resp.url),
                eligibility=str(cfg.get("eligibility") or "直接套磁课题组 PI / 详见主页要求"),
                published_at=datetime.now(UTC),
                tags=list(dict.fromkeys(tags)),
                fit_score=fit_score,
                raw={
                    "collector": "pi_watch",
                    "recruit_state": sig["recruit_state"],
                    "page_changed": changed,
                    "added_lines": added_lines,
                },
            )
        ]
