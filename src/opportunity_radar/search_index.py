"""SQLite-only acceleration. The authoritative records and final gates stay in the ORM."""

import hashlib
import json
import logging
import re
from contextlib import contextmanager
from datetime import date
from functools import lru_cache
from types import SimpleNamespace

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from .employment import build_employment_view
from .models import Opportunity
from .quality import deadline_days
from .search_policy import FACET, PAT, RULES

log = logging.getLogger(__name__)
# Bump the prefix when tokenization, search zones or facet derivation change.
VERSION = "2:" + hashlib.sha256(json.dumps(RULES, sort_keys=True).encode()).hexdigest()
FIELDS = [
    "source_id",
    "title",
    "zh_title",
    "location",
    "institution",
    "platform",
    "category",
    "subfield",
    "subfield_label",
    "funding_tier",
    "tags",
    "employment_meta",
    "funding",
    "eligibility",
    "zh_oneliner",
    "stage_tags",
    "user_note",
    "summary",
    "detail_text",
    "evidence_quote",
    "deadline",
]
WORDS = re.compile(r"[a-z0-9\u3400-\u9fff]+")
GEO = [k for k, v in FACET.items() if v in {"region", "city"}]


def id_set(ids):
    # One bound parameter even for pools exceeding SQLite's variable limit.
    return Opportunity.id.in_(select(func.json_each(json.dumps(ids)).table_valued("value").c.value))


@lru_cache(maxsize=4096)
def _pairs(word):
    return " ".join(word[i : i + 2] for i in range(len(word) - 1))


def tokens(text):
    # Overlapping pairs make two-character Chinese terms and Latin substrings searchable.
    return " ".join(_pairs(w) for w in WORDS.findall(text) if len(w) > 1)


@lru_cache(maxsize=4096)
def _places(place):
    from .search_engine import place_matches

    return tuple(k for k in GEO if place_matches(k, place))


@contextmanager
def _atomic(sql):
    # RELEASE persists standalone maintenance but never commits an outer application write.
    sql("SAVEPOINT or_index")
    try:
        yield
    except Exception:
        sql("ROLLBACK TO or_index")
        sql("RELEASE or_index")
        raise
    sql("RELEASE or_index")


def initialize(engine):
    if engine.dialect.name != "sqlite":
        return False
    try:
        with engine.begin() as conn:
            sql = conn.exec_driver_sql
            with _atomic(sql):
                sql("CREATE TABLE IF NOT EXISTS radar_version (version TEXT PRIMARY KEY)")
                version = sql("SELECT version FROM radar_version").scalar()
                complete = (
                    sql("""SELECT count(*) FROM sqlite_master WHERE name IN
                    ('radar_fts','radar_facets','radar_dates','radar_dirty',
                     'radar_source','radar_insert','radar_update','radar_delete')""").scalar()
                    == 8
                )
                if version != VERSION or not complete:
                    for name in ("fts", "facets", "dates", "dirty"):
                        sql(f"DROP TABLE IF EXISTS radar_{name}")
                    sql("""CREATE VIRTUAL TABLE radar_fts USING fts5(
                        title, meta, conditions, body, tokenize='unicode61 remove_diacritics 0')""")
                    sql("CREATE TABLE radar_dirty (id INTEGER PRIMARY KEY)")
                    sql("CREATE TABLE radar_dates (id INTEGER PRIMARY KEY, deadline TEXT)")
                    sql("CREATE INDEX radar_open ON radar_dates(deadline)")
                    sql(
                        "CREATE TABLE radar_facets (label TEXT, id INTEGER, PRIMARY KEY(label,id)) WITHOUT ROWID"
                    )
                    sql("CREATE INDEX radar_by_id ON radar_facets(id)")
                    changed = " OR ".join(f"old.{field} IS NOT new.{field}" for field in FIELDS)
                    for action in ("insert", "update", "delete"):
                        ref = "old" if action == "delete" else "new"
                        guard = f"WHEN {changed}" if action == "update" else ""
                        sql(f"DROP TRIGGER IF EXISTS radar_{action}")
                        sql(f"""CREATE TRIGGER radar_{action} AFTER {action} ON opportunities
                            {guard} BEGIN INSERT INTO radar_dirty(id) VALUES({ref}.id)
                            ON CONFLICT(id) DO NOTHING; END""")
                    sql("DROP TRIGGER IF EXISTS radar_source")
                    sql("""CREATE TRIGGER radar_source AFTER UPDATE OF slug ON sources
                           WHEN old.slug IS NOT new.slug BEGIN
                           INSERT INTO radar_dirty SELECT id FROM opportunities WHERE source_id=new.id
                           ON CONFLICT(id) DO NOTHING; END""")
                    sql("INSERT INTO radar_dirty SELECT id FROM opportunities")
                    sql("DELETE FROM radar_version")
                    sql("INSERT INTO radar_version VALUES(?)", (VERSION,))
                _refresh(sql)
        return True
    except (SQLAlchemyError, ValueError, TypeError):
        log.warning("SQLite index unavailable. Using direct search.", exc_info=True)
        return False


def _refresh(sql):
    from .search_engine import facet_value, place_text, search_zones

    if not sql("SELECT 1 FROM radar_dirty LIMIT 1").scalar():
        return
    # Acquire the writer lock before reading changes. No lock on clean searches.
    sql("UPDATE radar_dirty SET id=id WHERE 0")
    sources = dict(sql("SELECT id,slug FROM sources").all())
    while ids := sql("SELECT id FROM radar_dirty LIMIT 500").scalars().all():
        args = [(i,) for i in ids]
        for table, key in (("fts", "rowid"), ("facets", "id"), ("dates", "id")):
            sql(f"DELETE FROM radar_{table} WHERE {key}=?", args)
        docs, labels, dates = [], [], []
        rows = sql(
            f"SELECT id,{','.join(FIELDS)} FROM opportunities WHERE id IN "
            "(SELECT id FROM radar_dirty LIMIT 500)"
        ).mappings()
        for row in rows:
            opp = SimpleNamespace(**row)
            for name in ("employment_meta", "tags", "stage_tags"):
                setattr(opp, name, json.loads(row[name] or "null"))
            opp._index_view = build_employment_view(opp)
            opp.source = SimpleNamespace(slug=sources.get(opp.source_id, ""))
            docs.append((opp.id, *map(tokens, search_zones(opp))))
            values = [facet_value(opp, k) for k in ("stage", "work", "funding")]
            if PAT["jointPostdoc"].search(opp.title or "") and "博士" not in values:
                values.append("博士")
            labels.extend(
                (label, opp.id) for label in (*values, *_places(place_text(opp))) if label
            )
            raw = (opp.deadline or "").strip()
            if PAT["rolling"].fullmatch(raw):
                dates.append((opp.id, "9999-12-31"))
            elif deadline_days(raw) is not None:
                dates.append((opp.id, raw))
        if docs:
            sql("INSERT INTO radar_fts(rowid,title,meta,conditions,body) VALUES(?,?,?,?,?)", docs)
        if labels:
            sql("INSERT INTO radar_facets VALUES(?,?)", labels)
        if dates:
            sql("INSERT INTO radar_dates VALUES(?,?)", dates)
        sql("DELETE FROM radar_dirty WHERE id=?", args)


def _lookup(sql, parsed, cats, include_partial):
    filters, args, aliases = [], [], []
    for clause in parsed["clauses"]:
        if clause.get("facet"):
            choices = clause["choices"]
            marks = ",".join("?" for _ in choices)
            filters.append(f"SELECT id FROM radar_facets WHERE label IN ({marks})")
            args.extend(choices)
        else:
            aliases.extend(clause["aliases"])
    if parsed.get("only_open"):
        filters.append("SELECT id FROM radar_dates WHERE deadline >= ?")
        args.append(date.today().isoformat())
    if not filters and not aliases:
        return None
    pool = " INTERSECT ".join(filters)
    if pool and parsed.get("excluded_facets"):
        marks = ",".join("?" for _ in parsed["excluded_facets"])
        pool += f" EXCEPT SELECT id FROM radar_facets WHERE label IN ({marks})"
        args.extend(parsed["excluded_facets"])
    ranks = {}
    # Every positive facet contributes to coverage. Keep facet-only candidates for
    # partial fallback when there are no full matches, including dynamic category labels.
    has_facet = any(c.get("facet") for c in parsed["clauses"])
    if pool and ((include_partial and has_facet) or not aliases):
        ranks = dict.fromkeys(sql(pool, tuple(args)).scalars(), 0.0)
        if not ranks:
            return {}
    phrases = set()
    for alias in aliases:
        word = max(WORDS.findall(alias), key=len, default="")
        if len(word) < 2:
            return ranks if has_facet and include_partial else None
        phrases.add('"' + _pairs(word) + '"')
    if phrases:
        query = "SELECT rowid, -bm25(radar_fts,8,5,2,1) FROM radar_fts WHERE radar_fts MATCH ?"
        if pool:
            query += f" AND rowid IN ({pool})"
        ranks.update(sql(query, (" OR ".join(sorted(phrases)), *args)).all())
        if not has_facet or not include_partial:
            for key, label in cats.items():
                if any(a in label.lower() for a in aliases):
                    by_category = "SELECT id FROM opportunities WHERE category=?"
                    if pool:
                        by_category += f" AND id IN ({pool})"
                    for i in sql(by_category, (key, *args)).scalars():
                        ranks.setdefault(i, 0.0)
    return ranks


def candidates(db, parsed, cats, *, include_partial=True):
    if db.get_bind().dialect.name != "sqlite":
        return None
    db.flush()
    sql = db.connection().exec_driver_sql
    try:
        if not sql("SELECT 1 FROM sqlite_master WHERE name='radar_version'").scalar():
            return None
        with _atomic(sql):
            if sql("SELECT version FROM radar_version").scalar() != VERSION:
                return None
            _refresh(sql)
            return _lookup(sql, parsed, cats, include_partial)
    except (SQLAlchemyError, ValueError, TypeError):
        log.warning("Index lookup failed. Using direct search.", exc_info=True)
        return None
