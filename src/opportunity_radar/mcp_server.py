from __future__ import annotations

import json
import sys
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .advisor import compute_profile_match
from .daily_report import generate_daily_report, get_latest_daily_report
from .db import SessionLocal, init_db
from .discovery import clip_opportunity, discover_sources
from .enrichment import enrich_opportunities
from .heat import compute_opportunity_heat
from .ingestion.sync import run_sync
from .memory import get_memory
from .models import Opportunity, Source
from .normalization import matches_region_policy
from .notify import send_digest_notification
from .search_engine import normalize_spoken_query, score_opportunity_against_parsed
from .settings import get_effective_categories, get_profile
from .system_health import get_system_health

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "opportunity-radar", "version": "1.0.0"}

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_opportunities",
        "description": "Search local curated opportunities by keyword, category (phd/master/summer_intern/job/conference), arXiv subfield (e.g. astro-ph.CO, astro-ph.GA, cs.AI), min_match score, or hot_only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional search keyword in Chinese or English"},
                "category": {"type": "string", "description": "Optional category filter"},
                "subfield": {"type": "string", "description": "Optional arXiv subfield code (e.g. astro-ph.CO)"},
                "min_match": {"type": "integer", "description": "Minimum profile match score (0-100)", "default": 0},
                "hot_only": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "default": 15, "maximum": 50},
            },
        },
    },
    {
        "name": "get_opportunity_detail",
        "description": "Retrieve full extracted details for a single opportunity ID including funding, eligibility, red flags, evidence quote, deep-crawled webpage text, and user notes.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "integer", "description": "Opportunity ID"}},
            "required": ["id"],
        },
    },
    {
        "name": "get_daily_report",
        "description": "Fetch the latest AI daily intelligence briefing (Top picks, urgent deadlines, source health audit & recommended new sources), or generate a fresh one.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "generate": {"type": "boolean", "description": "Generate a brand-new report right now", "default": False},
                "push": {"type": "boolean", "description": "Push the generated report to configured channel", "default": False},
            },
        },
    },
    {
        "name": "list_sources",
        "description": "List all configured intelligence sources with their type, enabled state, error diagnostics, and active opportunity counts.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "discover_sources",
        "description": "Use AI + live HTTP content-signal verification to discover real, high-signal opportunity sources for any goal and region.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "goal": {"type": "string", "description": "Target opportunity goal, e.g. '日本+韩国全额奖学金硕博'"},
                "region_mode": {"type": "string", "enum": ["global", "overseas_only", "china_only"]},
            },
            "required": ["goal"],
        },
    },
    {
        "name": "clip_opportunity",
        "description": "Clip and structure a single opportunity from a webpage URL or pasted text into the local database.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "default": ""},
                "raw_text": {"type": "string", "default": ""},
                "category_hint": {"type": "string", "default": ""},
            },
        },
    },
    {
        "name": "sync_and_refresh",
        "description": "Sync all active sources (or one slug), deduplicate, recompute heat tiers, and optionally run incremental AI enrichment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_slug": {"type": "string", "description": "Optional single source slug"},
                "run_enrich": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "get_system_health",
        "description": "Check SQLite database integrity, errored sources, recoverable mis-hidden items, junk counts, and available WAL hot backups.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "send_push_digest",
        "description": "Push today's top matched opportunities and urgent deadlines to the user's configured notification channel (Email/ntfy/Bark/Discord/Slack/Telegram/Feishu/DingTalk/WeCom/Webhook).",
        "inputSchema": {"type": "object", "properties": {}},
    },
]

MCP_RESOURCES: list[dict[str, str]] = [
    {
        "uri": "radar://opportunities/top",
        "name": "Top Matched Opportunities",
        "description": "Top 20 opportunities ranked by user profile match and heat score",
        "mimeType": "application/json",
    },
    {
        "uri": "radar://reports/daily/latest",
        "name": "Latest Daily Intelligence Report",
        "description": "Latest AI daily briefing with source audit and recommendations in Markdown",
        "mimeType": "text/markdown",
    },
]


def _search_opps(db: Session, args: dict[str, Any]) -> dict[str, Any]:
    profile = get_profile(db)
    memory = get_memory(db)
    q = str(args.get("query") or "").strip().lower()
    cat = str(args.get("category") or "").strip()
    sf = str(args.get("subfield") or "").strip()
    min_match = int(args.get("min_match") or 0)
    hot_only = bool(args.get("hot_only", False))
    limit = max(1, min(50, int(args.get("limit") or 15)))

    stmt = (
        select(Opportunity)
        .join(Source, Source.id == Opportunity.source_id)
        .where(
            Opportunity.active.is_(True),
            Opportunity.user_status != "hidden",
            Opportunity.fit_label != "irrelevant",
            Source.enabled.is_(True),
            Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
        )
    )
    if cat:
        stmt = stmt.where(Opportunity.category == cat)
    if sf:
        stmt = stmt.where(Opportunity.subfield == sf)

    region_mode = str(profile.get("region_mode") or "global")
    exclude_regions = list(profile.get("exclude_regions") or [])
    cats = {c["key"]: c["label"] for c in get_effective_categories(db)}
    parsed_q = normalize_spoken_query(q) if q else None
    full_matched: list[dict[str, Any]] = []
    partial_matched: list[dict[str, Any]] = []

    for opp in db.execute(stmt).scalars().all():
        blob = f"{opp.zh_title or ''} {opp.title or ''} {opp.institution or ''} {opp.location or ''} {opp.subfield} {opp.subfield_label} {opp.funding} {(opp.summary or '')[:350]}"
        if not matches_region_policy(text_blob=blob, region_mode=region_mode, exclude_regions=exclude_regions):
            continue
        lex_score = 0.0
        coverage = 1.0
        if parsed_q is not None:
            lex_score, coverage, _ = score_opportunity_against_parsed(
                opp, parsed_q, category_label=cats.get(opp.category, opp.category)
            )
            if lex_score <= 0:
                continue
        ms, _ = compute_profile_match(opp, profile, memory=memory)
        hs, ht, _, _ = compute_opportunity_heat(opp, match_score=ms)
        if ms < min_match:
            continue
        if hot_only and ht != "L3_hot":
            continue
        entry = {
            "id": opp.id,
            "title": opp.zh_title or opp.title,
            "category": opp.category,
            "subfield": opp.subfield,
            "subfield_label": opp.subfield_label,
            "institution": opp.institution,
            "location": opp.location,
            "funding": opp.funding,
            "deadline": opp.deadline or "见官网",
            "match_score": ms,
            "heat_score": hs,
            "heat_tier": ht,
            "user_status": opp.user_status,
            "apply_url": opp.apply_url or opp.url,
            "oneliner": opp.zh_oneliner,
            "_rank": lex_score + ms * 0.3 + hs * 0.1,
        }
        if parsed_q is None or coverage >= 0.999 or len(parsed_q["clauses"]) <= 1:
            full_matched.append(entry)
        elif coverage >= 0.5:
            partial_matched.append(entry)

    matched = full_matched if full_matched else partial_matched
    matched.sort(key=lambda x: (x["_rank"], x["match_score"], x["heat_score"]), reverse=True)
    for it in matched:
        it.pop("_rank", None)
    return {"total_matched": len(matched), "items": matched[:limit]}


def _execute_tool(db: Session, name: str, args: dict[str, Any]) -> Any:
    if name == "search_opportunities":
        return _search_opps(db, args)
    if name == "get_opportunity_detail":
        oid = int(args["id"])
        opp = db.get(Opportunity, oid)
        if opp is None:
            raise ValueError(f"Opportunity not found: {oid}")
        return {
            "id": opp.id,
            "title": opp.title,
            "zh_title": opp.zh_title,
            "category": opp.category,
            "subfield": opp.subfield,
            "subfield_label": opp.subfield_label,
            "institution": opp.institution,
            "location": opp.location,
            "funding": opp.funding,
            "funding_tier": opp.funding_tier,
            "deadline": opp.deadline or "见官网",
            "eligibility": opp.eligibility,
            "zh_oneliner": opp.zh_oneliner,
            "red_flags": opp.red_flags,
            "evidence_quote": opp.evidence_quote,
            "action_checklist": opp.action_checklist,
            "user_status": opp.user_status,
            "apply_url": opp.apply_url or opp.url,
            "detail_text": (opp.detail_text or opp.summary or "")[:3000],
        }
    if name == "get_daily_report":
        if args.get("generate"):
            return generate_daily_report(db, use_llm=True, push=bool(args.get("push", False)))
        latest = get_latest_daily_report(db)
        return latest or generate_daily_report(db, use_llm=False, push=False)
    if name == "list_sources":
        rows = db.execute(select(Source).order_by(Source.platform, Source.slug)).scalars().all()
        return [
            {
                "slug": s.slug,
                "name": s.name,
                "platform": s.platform,
                "source_type": s.source_type,
                "enabled": s.enabled,
                "lifecycle_status": s.lifecycle_status,
                "last_error": s.last_error,
                "url": s.url,
            }
            for s in rows
        ]
    if name == "discover_sources":
        return discover_sources(db, goal=str(args["goal"]), region_mode=args.get("region_mode"))
    if name == "clip_opportunity":
        return clip_opportunity(
            db,
            url=str(args.get("url") or ""),
            raw_text=str(args.get("raw_text") or ""),
            category_hint=str(args.get("category_hint") or ""),
        )
    if name == "sync_and_refresh":
        summary = run_sync(db, source_slug=args.get("source_slug"))
        out = {
            "fetched": summary.fetched,
            "inserted": summary.inserted,
            "updated": summary.updated,
            "deduped": summary.deduped,
            "failed": summary.failed,
        }
        if args.get("run_enrich"):
            out["enrich"] = enrich_opportunities(db, limit=25)
        return out
    if name == "get_system_health":
        return get_system_health(db)
    if name == "send_push_digest":
        return send_digest_notification(db)
    raise ValueError(f"Unknown MCP tool: {name}")


def handle_mcp_request(msg: dict[str, Any], db: Session) -> dict[str, Any] | None:
    """Pure JSON-RPC 2.0 MCP handler (returns None for notifications)."""
    req_id = msg.get("id")
    method = str(msg.get("method") or "")
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}
    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": MCP_RESOURCES}}
    if method == "resources/read":
        uri = str(params.get("uri") or "")
        if uri == "radar://opportunities/top":
            data = _search_opps(db, {"limit": 20})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(data, ensure_ascii=False, indent=2)}]
                },
            }
        if uri == "radar://reports/daily/latest":
            rep = get_latest_daily_report(db) or generate_daily_report(db, use_llm=False, push=False)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "contents": [{"uri": uri, "mimeType": "text/markdown", "text": str(rep.get("markdown") or "")}]
                },
            }
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown resource: {uri}"}}

    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            result = _execute_tool(db, tname, targs)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    if req_id is None:
        return None
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def run_mcp_stdio_server() -> None:
    """Run line-delimited JSON-RPC 2.0 MCP server over stdin/stdout."""
    init_db()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        with SessionLocal() as db:
            resp = handle_mcp_request(msg, db)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
