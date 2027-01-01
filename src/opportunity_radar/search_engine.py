"""Hybrid Bilingual Search + Spoken-Intent Parser + LLM Semantic Reranker.

Solves four core search failures:
1. Conversational / voice queries ("呃，帮我找一下法国的项目") failing literal substring search.
2. Greedy CJK regex slicing ("帮我找一下法" + "国的项目") splitting country/topic names in half.
3. Cross-lingual & geographic hierarchy gaps ("欧洲 全奖博士" -> France/Germany/Switzerland/UK + PhD + full funding).
4. Configured LLM API key not being leveraged for deep semantic query understanding & reranking.
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections import OrderedDict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, contains_eager

from .advisor import _deadline_days, compute_profile_match
from .employment import build_employment_view
from .heat import compute_opportunity_heat
from .llm import LLMClient, extract_json_object
from .memory import get_memory
from .models import Opportunity, Source
from .normalization import infer_funding_tier, matches_region_policy
from .search_policy import ALIASES as CONCEPT_SYNONYMS
from .search_policy import (
    CANONICAL,
    FACET,
    PAT,
    RULES,
    funding_kind,
    grouped,
    stage_kind,
    work_kind,
)
from .settings import get_effective_categories, get_llm_raw, get_profile

logger = logging.getLogger(__name__)

# Bounded LRU cache for LLM semantic search so repeat queries cost 0ms & 0 tokens
_SMART_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()
_SMART_CACHE_MAX = 64

# ---------------------------------------------------------------------------
# 1. Comprehensive Bilingual Geographic + Academic + Career Synonym Graph
# ---------------------------------------------------------------------------

_MACRO_REGION_KEYS = frozenset(RULES["macro"])
_SORTED_CONCEPT_KEYS = sorted(dict.fromkeys([*CONCEPT_SYNONYMS, *CANONICAL]), key=len, reverse=True)

_FILLER_PREFIX_RE = re.compile(
    r"^(?:[\s,，。！？!?、；;：:…~～\-—]+|"
    r"呃+|嗯+|啊+|噢+|哦+|诶+|唉+|那个|就是说?|请问一下|请问|麻烦你?|劳驾|你好|嗨|哈喽|"
    r"请?帮我|给我|替我|能不能|可不可以|可以帮我|麻烦帮我|"
    r"我想|我想要|我希望|我需要|我打算|我准备|正在|"
    r"找一下|搜一下|查一下|看一下|筛一下|筛选一下|盘点一下|整理一下|列一下|列出|"
    r"找一找|搜一搜|查一查|看一看|找找|搜搜|查查|看看|寻找|查找|搜索|查询|检索|筛选|"
    r"推荐一下|推荐几个|推荐一些|推荐点|介绍几个|介绍一些|"
    r"有没有什么|有没有|有啥|有什么|有哪些|哪里有|哪儿有|库里有|这里有|"
    r"关于|有关|针对|面向)+",
    re.IGNORECASE,
)

_FILLER_SUFFIX_RE = re.compile(
    r"(?:[\s,，。！？!?、；;：:…~～]+|"
    r"方面的(?:机会|项目|岗位|职位|招生|信息)|"
    r"相关的?(?:机会|项目|岗位|职位|招生|信息)|"
    r"有关的?(?:机会|项目|岗位|职位|招生|信息)|"
    r"这一类(?:的)?(?:机会|项目)?|"
    r"之类的?(?:机会|项目)?|"
    r"的(?:机会|项目|岗位|职位|工作|招生|申请|信息|列表|推荐|汇总)|"
    r"有哪些|有什么|有吗|好吗|可以吗|行吗|怎么样|如何|谢谢你?|多谢|"
    r"[呢吗吧呀啊哦噢哇啦哈呐])+?$",
    re.IGNORECASE,
)

_NEG_CLAUSE_RE = PAT["negative"]
_EXCEPT = re.compile(
    "("
    + "|".join(re.escape(k) for k in _SORTED_CONCEPT_KEYS if CANONICAL.get(k, k) in FACET)
    + r")\s*除外",
    re.IGNORECASE,
)
# Do NOT treat "不要雅思/托福/日语/GRE/申请费" as excluding a country/opportunity!
_NEG_FALSE_POSITIVE_RE = re.compile(
    r"^(?:雅思|托福|语言|日语|法语|德语|韩语|英语|gre|gmat|toefl|ielts|申请费|版面费|推荐信|面试|套磁)",
    re.IGNORECASE,
)

_OPEN_ONLY_RE = PAT["open"]
_NATURAL_LANG_HINT_RE = re.compile(
    r"(?:帮我|我想|有没有|哪些|什么|怎么|如何|适合|不需要|无需|免|友好|推荐|或者|还是|比较|最|包机票|包住宿|低gpa)",
    re.IGNORECASE,
)
_CJK_PARTICLE_SPLIT_RE = re.compile(
    r"[\s,，。！？!?、；;：:/\\|()（）\[\]【】「」『』《》<>\"'“”‘’+＋&＆]+|"
    r"(?:不需要|无需|不用|不限|适合于?|面向|针对|友好|要求|条件|可以申|能申)+|"
    r"[的地得和与跟及或以及在去到里中内上下个条项类种些]+"
)
_LATIN_TOK_RE = re.compile(r"[a-zA-Z0-9+#.*-]{2,28}")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")

_SPOKEN = [(re.compile(k, re.IGNORECASE), v) for k,v in RULES["spoken"]]
_STOP_TOKENS = frozenset(RULES["stop"])


def normalize_spoken_query(raw_query: str) -> dict[str, Any]:
    """Clean spoken fillers, extract negative constraints & decompose into bilingual intent clauses."""
    raw = (raw_query or "").strip()
    if not raw:
        return {
            "raw": "",
            "cleaned": "",
            "clauses": [],
            "flat_tokens": [],
            "exclude_terms": [],
            "only_open": False,
            "is_natural_language": False,
        }

    is_nl = bool(_NATURAL_LANG_HINT_RE.search(raw)) or len(raw) >= 10
    only_open = bool(_OPEN_ONLY_RE.search(raw))

    # 1. Extract explicit exclusions ("不含美国", "不要自费", "排除英国") before stripping text
    excluded_facets = []
    exclude_terms: list[str] = []
    working = _EXCEPT.sub(r" 不含\1 ", raw)
    if only_open:
        working = _OPEN_ONLY_RE.sub(" ", working)
    for m in list(_NEG_CLAUSE_RE.finditer(working)):
        neg_target = m.group(1).strip().lower()
        if not neg_target or _NEG_FALSE_POSITIVE_RE.search(neg_target):
            continue
        # Trim trailing particles like "的"
        neg_target = re.sub(r"[的呢吗吧呀啊]+$", "", neg_target)
        if not neg_target:
            continue
        # Keep trailing clauses in connected speech, e.g. 不要自费的博士.
        suffix = ""
        for token in _SORTED_CONCEPT_KEYS:
            if (
                not token.isascii()
                and neg_target.startswith(token)
                and CANONICAL.get(token, token) in FACET
            ):
                suffix, neg_target = neg_target[len(token) :], token
                break
        neg_target = CANONICAL.get(neg_target, neg_target)
        if neg_target in FACET:
            excluded_facets.append(neg_target)
        elif neg_target in CONCEPT_SYNONYMS:
            exclude_terms.extend([neg_target, *CONCEPT_SYNONYMS[neg_target][:8]])
        else:
            exclude_terms.append(neg_target)
        working = working.replace(m.group(0), " " + suffix + " ", 1)
    exclude_terms = list(dict.fromkeys(t.lower() for t in exclude_terms if t))

    # 2. Strip conversational spoken prefixes & suffixes (up to 3 passes for nested phrasing)
    cleaned = working.strip()
    for _ in range(3):
        nxt = _FILLER_PREFIX_RE.sub("", cleaned).strip()
        nxt = _FILLER_SUFFIX_RE.sub("", nxt).strip()
        if nxt == cleaned:
            break
        cleaned = nxt

    # Fallback if query was purely "有哪些项目" -> cleaned became empty
    if not cleaned:
        cleaned = re.sub(
            r"^[\s,，。！？!?呃嗯啊噢哦]+|[\s,，。！？!?呢吗吧呀啊]+$", "", working
        ).strip()

    for pattern, replacement in _SPOKEN:
        cleaned = pattern.sub(replacement, cleaned).strip() or cleaned
    low_clean = cleaned.lower()

    # 3. Concept-first extraction (longest-match covering so "博士后" doesn't also trigger "博士")
    clauses: list[dict[str, Any]] = []
    residual = low_clean
    seen_concepts: set[str] = set()

    for ckey in _SORTED_CONCEPT_KEYS:
        ck_low = ckey.lower()
        # Word-boundary guard for short ASCII keys like "ai", "gap"
        if ck_low.isascii():
            pat = re.compile(rf"(?<![a-z0-9]){re.escape(ck_low)}(?![a-z0-9])", re.IGNORECASE)
            if not pat.search(residual):
                continue
            residual = pat.sub(" ", residual)
        else:
            if ck_low not in residual:
                continue
            residual = residual.replace(ck_low, " ")

        ckey = CANONICAL.get(ckey, ckey)
        ck_low = ckey.lower()
        if ckey not in seen_concepts:
            seen_concepts.add(ckey)
            aliases = list(dict.fromkeys([ck_low, *[s.lower() for s in CONCEPT_SYNONYMS[ckey]]]))
            clauses.append({"label": ckey, "aliases": aliases, "is_concept": True})

    # 4. Also check if raw English alias words (like "france", "cern", "oist", "astrophysics", "phd") were typed directly!
    for seg in _CJK_PARTICLE_SPLIT_RE.split(residual):
        seg = seg.strip()
        if not seg:
            continue
        for lat in _LATIN_TOK_RE.findall(seg):
            lat_l = lat.lower().strip(".-")
            if len(lat_l) < 2 or lat_l in _STOP_TOKENS:
                continue
            # Expand if it matches a primary English synonym (e.g. "france" -> "法国" synonyms),
            # without expanding a country upward into an entire continent ("uk" must not expand to "欧洲")
            matched_aliases = [lat_l]
            for ckey, syns in CONCEPT_SYNONYMS.items():
                syns_l = [s.lower() for s in syns]
                if (
                    lat_l == ckey.lower()
                    or (syns_l and lat_l == syns_l[0])
                    or (ckey not in _MACRO_REGION_KEYS and lat_l in syns_l[:4])
                ):
                    matched_aliases.extend([ckey.lower(), *syns_l])
            clauses.append(
                {
                    "label": lat,
                    "aliases": list(dict.fromkeys(matched_aliases)),
                    "is_concept": len(matched_aliases) > 1,
                }
            )

        # Remaining CJK runs not in CONCEPT_SYNONYMS (e.g. "西湖", "多信使", "脉冲星", "津贴")
        only_cjk = _LATIN_TOK_RE.sub(" ", seg)
        for cjk in _CJK_RUN_RE.findall(only_cjk):
            if cjk in _STOP_TOKENS or len(cjk) < 2:
                continue
            if len(cjk) <= 3:
                clauses.append({"label": cjk, "aliases": [cjk], "is_concept": False})
            else:
                # Keep full phrase + 2-char overlapping bigrams (excluding stop bigrams) so long CJK phrases never fail
                bigrams = [
                    cjk[i : i + 2]
                    for i in range(len(cjk) - 1)
                    if cjk[i : i + 2] not in _STOP_TOKENS
                ]
                clauses.append(
                    {
                        "label": cjk,
                        "aliases": list(dict.fromkeys([cjk, *bigrams])),
                        "is_concept": False,
                    }
                )

    # Deduplicate clauses preserving order
    unique_clauses: list[dict[str, Any]] = []
    seen_labels: set[str] = set()
    for cl in clauses:
        lbl = str(cl["label"]).lower()
        if lbl not in seen_labels:
            seen_labels.add(lbl)
            unique_clauses.append(cl)

    unique_clauses = grouped(unique_clauses)
    flat_tokens: list[str] = []
    for cl in unique_clauses:
        flat_tokens.extend(cl["aliases"])
    flat_tokens = list(dict.fromkeys(flat_tokens))

    return {
        "raw": raw,
        "cleaned": raw if only_open or excluded_facets or exclude_terms else cleaned,
        "clauses": unique_clauses,
        "flat_tokens": flat_tokens,
        "exclude_terms": exclude_terms,
        "excluded_facets": excluded_facets,
        "only_open": only_open,
        "is_natural_language": is_nl,
    }


def _alias_in_text(alias: str, text_low: str) -> bool:
    if not alias:
        return False
    if alias == "尼斯":
        # Guard against "突尼斯" (Tunisia) and "威尼斯" (Venice, Italy)
        return bool(re.search(r"(?<![突威])尼斯", text_low))
    # All ASCII words <= 8 chars ("paris", "rome", "bern", "uk", "ai", "cern", "ista") use word boundaries
    # so "paris" never matches "comparison", "rome" never matches "spectrometer", and "uk" never matches "tsukuba"!
    if alias.isascii() and not alias.endswith(".") and len(alias) <= 8:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", text_low))
    return alias in text_low


def search_zones(opp: Opportunity, category_label: str = "") -> tuple[str, str, str, str]:
    title_zone = f"{opp.zh_title or ''} {opp.title or ''}".lower()
    meta_zone = (
        f"{opp.location or ''} {opp.institution or ''} {opp.platform or ''} "
        f"{opp.category or ''} {category_label} {opp.subfield or ''} {opp.subfield_label or ''} "
        f"{opp.funding_tier or ''} {' '.join(opp.tags or [])}"
    ).lower()
    view = getattr(opp, "_index_view", None) or build_employment_view(opp)
    employment = " ".join(str(v) for v in {**view, **(opp.employment_meta or {})}.values())
    source = getattr(opp, "source", None)
    cond_zone = (
        f"{employment} {getattr(source, 'slug', '')} "
        f"{opp.funding or ''} {opp.eligibility or ''} {opp.zh_oneliner or ''} "
        f"{' '.join(opp.stage_tags or [])} {opp.user_note or ''}"
    ).lower()
    body_zone = f"{(opp.summary or '')[:900]} {(opp.detail_text or '')[:1000]} {opp.evidence_quote or ''}".lower()

    return title_zone, meta_zone, cond_zone, body_zone


def place_text(opp: Opportunity) -> str:
    location = (opp.location or "").lower().strip()
    if location not in {"", "待确认", "未知", "unknown", "见官网"}:
        return location
    return f"{opp.title or ''} {opp.zh_title or ''} {opp.institution}".lower()


def place_matches(label: str, place: str) -> bool:
    return any(_alias_in_text(a.lower(), place) for a in [label, *CONCEPT_SYNONYMS[label]])


def facet_value(opp: Opportunity, facet: str) -> str:
    title = f"{opp.title or ''} {opp.zh_title or ''}".lower()
    meta = opp.employment_meta or {}
    if facet == "stage":
        return stage_kind(title, opp.category, meta.get("kind", ""))
    if facet == "funding":
        if opp.funding_tier == "self_funded":
            return "自费"
        return funding_kind(f"{opp.funding or ''} {title}")
    if facet == "work":
        return work_kind(
            meta.get("work_mode") or (getattr(opp, "_index_view", None) or build_employment_view(opp)).get("work_mode", ""),
            f"{title} {(opp.location or '').lower().strip()} {opp.summary or ''}",
        )
    raise ValueError(facet)


def allowed(opp: Opportunity, parsed: dict[str, Any]) -> bool:
    if parsed.get("only_open"):
        days = _deadline_days(opp.deadline)
        if days is None:
            if not PAT["rolling"].fullmatch((opp.deadline or "").strip()):
                return False
        elif days < 0:
            return False

    title = f"{opp.title or ''} {opp.zh_title or ''}".lower()
    location = (opp.location or "").lower().strip()
    mode = (opp.employment_meta or {}).get("work_mode") or ""
    primary = f"{title} {location} {opp.institution} {opp.category} {opp.platform} {opp.subfield} {opp.subfield_label} {opp.funding} {opp.funding_tier} {' '.join(opp.tags or [])} {mode}".lower()
    if any(_alias_in_text(term, primary) for term in parsed.get("exclude_terms", [])):
        return False

    def matches(label: str) -> bool:
        facet = FACET[label]
        if facet in {"city", "region"}:
            return place_matches(label, place_text(opp))
        return facet_value(opp, facet) == label

    return not any(matches(k) for k in parsed.get("excluded_facets", [])) and all(
        any(matches(k) for k in cl["choices"]) for cl in parsed["clauses"] if cl.get("facet")
    )


def score_opportunity_against_parsed(
    opp: Opportunity,
    parsed: dict[str, Any],
    *,
    category_label: str = "",
) -> tuple[float, float, list[str]]:
    """Return (weighted_score, clause_coverage_0_to_1, matched_clause_labels).

    Returns (-1.0, 0.0, []) when excluded by negative constraints or expired under `only_open`.
    """
    if not allowed(opp, parsed):
        return (-1.0, 0.0, [])

    title_zone, meta_zone, cond_zone, body_zone = search_zones(opp, category_label)
    primary_blob = f"{title_zone} {meta_zone} {opp.funding or ''}".lower()
    clauses: list[dict[str, Any]] = parsed.get("clauses") or []
    if not clauses:
        # Pure open-only or generic query ("有哪些未截止的项目")
        if parsed.get("only_open") or parsed.get("exclude_terms") or parsed.get("excluded_facets"):
            return (10.0, 1.0, ["符合筛选条件"])
        raw_low = str(parsed.get("cleaned") or parsed.get("raw") or "").lower()
        if raw_low and raw_low in f"{primary_blob} {cond_zone} {body_zone}":
            return (15.0, 1.0, [raw_low])
        return (0.0, 0.0, [])

    total_score = 0.0
    matched_labels: list[str] = []

    for cl in clauses:
        if cl.get("facet"):
            matched_labels.append(cl["label"])
            total_score += 62
            continue
        aliases: list[str] = cl["aliases"]
        clause_best = 0.0
        for idx, al in enumerate(aliases):
            # Primary concept label / top synonyms get slightly higher specificity than distant city aliases
            spec = 1.0 if idx < 3 else 0.85
            if _alias_in_text(al, title_zone):
                clause_best = max(clause_best, 68.0 * spec)
            if _alias_in_text(al, meta_zone):
                clause_best = max(clause_best, 62.0 * spec)
            if clause_best < 30.0 and _alias_in_text(al, cond_zone):
                clause_best = max(clause_best, 22.0 * spec)
            if clause_best < 16.0 and _alias_in_text(al, body_zone):
                clause_best = max(clause_best, 12.0 * spec)
        if clause_best > 0:
            total_score += clause_best
            matched_labels.append(str(cl["label"]))

    coverage = len(matched_labels) / len(clauses)
    # Strong bonus when every single intent clause in a multi-clause query is satisfied
    if len(clauses) >= 2 and coverage >= 0.999:
        total_score += 45.0 * len(clauses)

    return (round(total_score, 2), coverage, matched_labels)


def hybrid_search_opportunities(
    db: Session,
    *,
    query: str,
    respect_region_policy: bool = True,
    limit: int = 80,
    pool_ids: list[int] | None = None,
    _include_partial: bool = False,
) -> dict[str, Any]:
    """Fast deterministic bilingual search across all active opportunities (0ms LLM cost)."""
    parsed = normalize_spoken_query(query)
    profile = get_profile(db)
    memory = get_memory(db)
    cats = {c["key"]: c["label"] for c in get_effective_categories(db)}
    region_mode = str(profile.get("region_mode") or "global")
    exclude_regions = list(profile.get("exclude_regions") or [])

    from .search_index import candidates, id_set

    filters = [
        Opportunity.active.is_(True),
        Opportunity.user_status != "hidden",
        Opportunity.fit_label != "irrelevant",
        Source.enabled.is_(True),
        Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
    ]
    if pool_ids is not None:
        filters.append(id_set(pool_ids))
    stmt = select(Opportunity).options(contains_eager(Opportunity.source)).join(Source).where(*filters)
    # Intersect text with facets first. Facet-only hits can qualify as partial
    # only when they cover at least half the clauses and no exact result exists.
    n = len(parsed["clauses"])
    facets = sum(bool(c.get("facet")) for c in parsed["clauses"])
    defer_partial = not _include_partial and n / 2 <= facets < n
    ranks = candidates(db, parsed, cats, include_partial=not defer_partial)
    total_pool = None
    if ranks is not None:
        total_pool = db.scalar(select(func.count(Opportunity.id)).join(Source).where(*filters))

    full_hits: list[tuple[Opportunity, float, int, int, list[str]]] = []
    partial_hits: list[tuple[Opportunity, float, float, int, int, list[str]]] = []
    cross_region_hits: list[tuple[Opportunity, float, int, list[str]]] = []

    inspected = 0
    region_check = respect_region_policy and (region_mode != "global" or bool(exclude_regions))
    batch_size = max(400, limit * 6)
    shortlist = bool(
        ranks and len(ranks) > max(2048, batch_size) and not region_check
        and pool_ids is None and limit > 0 and any(ranks.values())
    )

    def iter_candidates():
        if ranks is None:
            yield from db.scalars(stmt)
        elif not shortlist:
            yield from db.scalars(stmt.where(id_set(list(ranks))))
        else:
            # Only bounded top-k queries use two-stage ranking. Expand past disabled,
            # excluded and partial results until enough fully verified hits exist.
            ordered = sorted(ranks, key=lambda i: (ranks[i], i), reverse=True)
            for start in range(0, len(ordered), batch_size):
                batch = ordered[start : start + batch_size]
                yield from db.scalars(stmt.where(id_set(batch)))
                if len(full_hits) >= limit:
                    break

    for opp in iter_candidates():
        inspected += 1
        blob = f"{opp.zh_title or ''} {opp.title or ''} {opp.institution or ''} {opp.location or ''} {(opp.summary or '')[:300]}"
        in_region = not region_check or matches_region_policy(
            text_blob=blob,
            region_mode=region_mode,
            exclude_regions=exclude_regions,
        )
        cat_lbl = cats.get(opp.category, opp.category)
        lex_score, coverage, matched_lbls = score_opportunity_against_parsed(
            opp, parsed, category_label=cat_lbl
        )
        if lex_score <= 0:
            continue

        ms, _ = compute_profile_match(opp, profile, memory=memory)
        hs, _ht, _sc, _hr = compute_opportunity_heat(opp, match_score=ms)
        # Keep the exact-match gate and bound BM25's contribution to the final score.
        relevance = ranks.get(opp.id, 0.0) if ranks else 0.0
        combined = lex_score + ms * 0.25 + hs * 0.1 + 12 * relevance / (1 + relevance)

        if respect_region_policy and not in_region:
            if coverage >= 0.999 or (len(parsed["clauses"]) <= 1 and coverage > 0):
                cross_region_hits.append((opp, combined, ms, matched_lbls))
            continue

        if coverage >= 0.999 or len(parsed["clauses"]) <= 1:
            full_hits.append((opp, combined, ms, hs, matched_lbls))
        elif coverage >= 0.5:
            partial_hits.append((opp, coverage, combined, ms, hs, matched_lbls))

    if defer_partial and ranks is not None and not full_hits:
        return hybrid_search_opportunities(
            db, query=query, respect_region_policy=respect_region_policy,
            limit=limit, pool_ids=pool_ids, _include_partial=True,
        )

    from .semantic import blend, similarities

    vectors = similarities(db, parsed, pool_ids)
    semantic_ids = []
    if vectors:
        full_hits, partial_hits, semantic_ids = blend(
            db, stmt, parsed, vectors, full_hits, partial_hits,
            region_mode if region_check else "global", exclude_regions if region_check else [],
        )

    full_hits.sort(key=lambda x: (x[1], x[2], x[3], x[0].id), reverse=True)
    partial_hits.sort(key=lambda x: (x[1], x[2], x[3], x[0].id), reverse=True)
    cross_region_hits.sort(key=lambda x: (x[1], x[2], x[0].id), reverse=True)

    # Prefer strict AND matches; only blend partial matches when strict AND yields 0
    selected: list[dict[str, Any]] = []
    exact_mode = True
    if full_hits:
        for opp, sc, ms, hs, lbls in full_hits[:limit]:
            selected.append(
                {
                    "opp": opp,
                    "score": round(sc, 1),
                    "match_score": ms,
                    "heat_score": hs,
                    "highlights": lbls,
                    "exact": True,
                }
            )
    elif partial_hits:
        exact_mode = False
        for opp, _cov, sc, ms, hs, lbls in partial_hits[: min(limit, 15)]:
            selected.append(
                {
                    "opp": opp,
                    "score": round(sc, 1),
                    "match_score": ms,
                    "heat_score": hs,
                    "highlights": lbls,
                    "exact": False,
                }
            )

    return {
        "parsed": parsed,
        "results": selected,
        "exact_mode": exact_mode,
        "cross_region_count": len(cross_region_hits),
        "cross_region_samples": [x[0] for x in cross_region_hits[:5]],
        "total_pool": total_pool if ranks is not None else inspected,
        "engine": "sqlite_fts5" if ranks is not None else "scan",
        "candidate_count": inspected,
        "shortlist": shortlist,
        "semantic": bool(vectors),
        "semantic_ids": [r["opp"].id for r in selected if r["opp"].id in semantic_ids],
    }


def smart_search_opportunities(
    db: Session,
    *,
    query: str,
    use_llm: bool = True,
    limit: int = 40,
    client_override: LLMClient | None = None,
) -> dict[str, Any]:
    """Two-tier Smart Search: instant bilingual hybrid engine + LLM semantic understanding & reranking."""
    clean_q = (query or "").strip()
    if not clean_q:
        return {
            "ok": True,
            "mode": "empty",
            "query": "",
            "cleaned_query": "",
            "matched_ids": [],
            "reasons_by_id": {},
            "summary": "",
            "cross_region_count": 0,
            "suggest_discover_goal": "",
        }

    hybrid = hybrid_search_opportunities(
        db, query=clean_q, respect_region_policy=True, limit=max(limit, 48)
    )
    parsed = hybrid["parsed"]
    local_results = hybrid["results"]
    cross_cnt = hybrid["cross_region_count"]
    cleaned_q = parsed["cleaned"] or clean_q

    matched_ids = [r["opp"].id for r in local_results[:limit]]
    reasons_by_id: dict[str, str] = {
        str(r["opp"].id): ("命中：" + " · ".join(r["highlights"][:3]))
        if r["highlights"]
        else "关键词相关"
        for r in local_results[:limit]
    }

    clause_str = " + ".join(c["label"] for c in parsed["clauses"]) or cleaned_q
    if local_results:
        if hybrid["exact_mode"]:
            local_summary = f"已为你检索「{clause_str}」，匹配到 {len(matched_ids)} 条相关机会。"
        else:
            local_summary = f"未找到同时满足全部条件的条目，已展示 {len(matched_ids)} 条部分匹配「{clause_str}」的机会。"
    else:
        local_summary = f"本地库暂未找到匹配「{clause_str}」的机会。"
    if cross_cnt > 0 and len(matched_ids) == 0:
        local_summary += (
            f"（另有 {cross_cnt} 条匹配项目因当前地区范围设置被过滤，可在偏好设置切换为「全球」）"
        )

    suggest_goal = cleaned_q if len(matched_ids) < 3 and len(cleaned_q) >= 2 else ""

    llm_cfg = get_llm_raw(db)
    client = client_override
    if client is None and use_llm and llm_cfg["has_api_key"]:
        client = LLMClient(
            base_url=llm_cfg["base_url"],
            api_key=llm_cfg["effective_api_key"],
            model=llm_cfg["model"],
            timeout=18.0,
        )

    if client is None:
        return {
            "ok": True,
            "mode": "hybrid_local",
            "query": clean_q,
            "cleaned_query": cleaned_q,
            "interpreted_tags": [c["label"] for c in parsed["clauses"]],
            "matched_ids": matched_ids,
            "reasons_by_id": reasons_by_id,
            "summary": local_summary,
            "cross_region_count": cross_cnt,
            "suggest_discover_goal": suggest_goal,
        }

    # Build candidate pool for LLM semantic reranking:
    # Include top local matches + top overall items (when local hits < 15) so pure semantic queries
    # like "不需要日语适合本科低GPA的亚洲项目" can still discover implicit matches!
    cand_opps: list[Opportunity] = [r["opp"] for r in local_results[:36]]
    seen_cids = {o.id for o in cand_opps}

    if len(cand_opps) < 28:
        profile = get_profile(db)
        region_mode = str(profile.get("region_mode") or "global")
        exclude_regions = list(profile.get("exclude_regions") or [])
        extra_rows = (
            db.execute(
                select(Opportunity)
                .join(Source, Source.id == Opportunity.source_id)
                .where(
                    Opportunity.active.is_(True),
                    Opportunity.user_status != "hidden",
                    Opportunity.fit_label != "irrelevant",
                    Source.enabled.is_(True),
                    Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
                )
                .order_by(Opportunity.fit_score.desc(), Opportunity.id.desc())
                .limit(60)
            )
            .scalars()
            .all()
        )
        for eo in extra_rows:
            if eo.id in seen_cids or not allowed(eo, parsed):
                continue
            blob = (
                f"{eo.zh_title or ''} {eo.title or ''} {eo.institution or ''} {eo.location or ''}"
            )
            if not matches_region_policy(
                text_blob=blob, region_mode=region_mode, exclude_regions=exclude_regions
            ):
                continue
            cand_opps.append(eo)
            seen_cids.add(eo.id)
            if len(cand_opps) >= 38:
                break

    cand_opps = [o for o in cand_opps if allowed(o, parsed)]
    if not cand_opps:
        return {
            "ok": True,
            "mode": "ai_semantic",
            "query": clean_q,
            "cleaned_query": cleaned_q,
            "interpreted_tags": [c["label"] for c in parsed["clauses"]],
            "matched_ids": [],
            "reasons_by_id": {},
            "summary": local_summary,
            "cross_region_count": cross_cnt,
            "suggest_discover_goal": cleaned_q,
        }

    # Check in-memory LRU cache
    fp_raw = "|".join(
        f"{o.id}:{o.content_hash}:{o.deadline}:{o.funding}:{o.eligibility}:{o.employment_meta}"
        for o in cand_opps
    )
    cache_key = hashlib.sha256(
        f"{clean_q.lower()}|{llm_cfg.get('model')}|{cross_cnt}|{fp_raw}".encode()
    ).hexdigest()[:32]
    if client_override is None and cache_key in _SMART_CACHE:
        _SMART_CACHE.move_to_end(cache_key)
        cached = dict(_SMART_CACHE[cache_key])
        by_id = {o.id: o for o in cand_opps}
        if all(i in by_id and allowed(by_id[i], parsed) for i in cached["matched_ids"]):
            return cached

    cand_lines = []
    candidates = {o.id: o for o in cand_opps}
    for o in cand_opps:
        ft = (
            o.funding_tier
            if o.funding_tier and o.funding_tier != "unknown"
            else infer_funding_tier(o.funding)
        )
        cand_lines.append(
            f"id={o.id} | cat={o.category} | sf={o.subfield_label or o.subfield or ''} | "
            f"title={o.zh_title or o.title} | orig={o.title[:65]} | inst={o.institution[:45]} | "
            f"loc={o.location[:36]} | dl={o.deadline or '见官网'} | fund={ft}:{o.funding[:48]} | "
            f"elig={o.eligibility[:60]} | flags={o.red_flags} | note={(o.zh_oneliner or o.summary or '')[:80]}"
        )

    sys_prompt = (
        "你是「机会雷达」的 AI 语义检索引擎。用户可能输入自然语言或口语语音转写（如「呃帮我找一下法国的项目」「不需要日语包机票的亚洲暑研」）。\n"
        "请从 `<candidates>` 中精准挑出**真正符合用户真实意图**的机会 ID（按相关性从高到低排序，最多选前 24 条），严禁把不相关的国家或错位阶段凑数选入！\n"
        "规则：\n"
        "1. 严格核对国家/地区归属（如搜「法国」只选法国或明确含法国机构的欧洲联合项目；搜「欧洲」可选英国/德国/瑞士/法国/荷兰/北欧/南欧及 ESO/CERN）。\n"
        "2. 严格核对阶段、方向、资助与排除条件（如「不要自费」则剔除 self_funded；「不含英国」剔除英国项目；「未截止」剔除已过期项目）。\n"
        "3. `reasons` 仅需为排名前 8 的 ID 写极简命中点（≤12字），其余 ID 无需写进 `reasons` 以保持极速响应！\n"
        "4. 如果候选里确实没有符合条件的项目，`matched_ids` 返回 `[]`，并在 `discover_goal` 给出简短补源关键词（如 `法国 天体物理 全奖博士`）。\n"
        "5. 只输出严格合法 JSON：\n"
        '{"interpreted_tags": ["法国", "天体物理"], '
        '"matched_ids": [12, 8], '
        '"reasons": {"12": "≤12字命中理由"}, '
        '"summary": "1句干练中文总结筛出结果与分布(≤50字)", '
        '"discover_goal": "若结果少于3条给出补源方向词，否则留空"}'
    )

    try:
        resp = client.chat(
            [
                {"role": "system", "content": sys_prompt},
                {
                    "role": "user",
                    "content": (
                        f"用户原始搜索：「{clean_q}」（归一化意图：{clause_str}）\n"
                        "<candidates>\n" + "\n".join(cand_lines) + "\n</candidates>"
                    ),
                },
            ],
            json_mode=True,
            temperature=0.1,
            max_tokens=1400,
        )
        obj = extract_json_object(resp.content)
        ai_ids: list[int] = []
        for raw_id in obj.get("matched_ids") or []:
            try:
                oid = int(raw_id)
            except (TypeError, ValueError):
                continue
            if oid in candidates and oid not in ai_ids and allowed(candidates[oid], parsed):
                ai_ids.append(oid)

        raw_reasons = obj.get("reasons") if isinstance(obj.get("reasons"), dict) else {}
        ai_reasons: dict[str, str] = {}
        for oid in ai_ids:
            r_txt = str(
                raw_reasons.get(str(oid))
                or raw_reasons.get(oid)
                or reasons_by_id.get(str(oid))
                or ""
            ).strip()[:36]
            if r_txt:
                ai_reasons[str(oid)] = r_txt

        ai_tags = [
            str(t).strip()[:18] for t in (obj.get("interpreted_tags") or []) if str(t).strip()
        ][:5]
        if not ai_tags:
            ai_tags = [c["label"] for c in parsed["clauses"]]

        ai_summary = str(obj.get("summary") or "").strip()[:140] or local_summary
        if len(ai_ids) != len(obj.get("matched_ids") or []):
            ai_summary = f"按检索条件复核后，保留 {len(ai_ids)} 条机会。"
        if cross_cnt > 0 and len(ai_ids) == 0 and "地区" not in ai_summary:
            ai_summary += f"（另有 {cross_cnt} 条匹配项目因当前地区范围设置被隐藏）"

        disc_goal = str(obj.get("discover_goal") or "").strip()[:80]
        if not disc_goal and len(ai_ids) < 3:
            disc_goal = " ".join(ai_tags) or cleaned_q

        out = {
            "ok": True,
            "mode": "ai_semantic",
            "query": clean_q,
            "cleaned_query": cleaned_q,
            "interpreted_tags": ai_tags,
            "matched_ids": ai_ids[:limit],
            "reasons_by_id": ai_reasons,
            "summary": ai_summary,
            "cross_region_count": cross_cnt,
            "suggest_discover_goal": disc_goal if len(ai_ids) < 3 else "",
        }
        if client_override is None:
            _SMART_CACHE[cache_key] = out
            while len(_SMART_CACHE) > _SMART_CACHE_MAX:
                _SMART_CACHE.popitem(last=False)
        return out
    except Exception as exc:  # noqa: BLE001
        logger.debug("smart_search llm fallback to hybrid_local: %s", exc)
        return {
            "ok": True,
            "mode": "hybrid_local",
            "query": clean_q,
            "cleaned_query": cleaned_q,
            "interpreted_tags": [c["label"] for c in parsed["clauses"]],
            "matched_ids": matched_ids,
            "reasons_by_id": reasons_by_id,
            "summary": local_summary,
            "cross_region_count": cross_cnt,
            "suggest_discover_goal": suggest_goal,
        }
