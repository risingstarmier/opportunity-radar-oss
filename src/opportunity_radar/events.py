"""Read-side event projection. Only link records after strict identity checks."""

import re
from array import array
from collections import defaultdict
from difflib import SequenceMatcher
from math import sqrt
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import joinedload

from .models import Opportunity, RadarEvent, RadarEvidence, RadarMember
from .radar_scope import choices, classify


def observe(db, owner_url, source, item):
    """Preserve the pre-dedupe link and changes to decisive facts, not scraped documents."""
    original = item.url or item.apply_url
    key = (owner_url, source.id, original)
    current = (item.title, item.deadline or "", item.funding or "")
    previous = db.scalar(
        select(RadarEvidence)
        .filter_by(owner_url=key[0], source_id=key[1], url=key[2])
        .order_by(RadarEvidence.id.desc())
        .limit(1)
    )
    if not previous or (previous.title, previous.deadline, previous.funding) != current:
        db.add(
            RadarEvidence(
                owner_url=key[0],
                source_id=key[1],
                url=key[2],
                title=current[0],
                deadline=current[1],
                funding=current[2],
            )
        )


def normal(value):
    return re.sub(r"[^\w]+", " ", value.casefold()).strip()


def version(title):
    return tuple(re.findall(r"(?<!\w)v?\d+(?:\.\d+)*\b", title.casefold()))


def action(title):
    for kind, pattern in (
        ("close", "closed|expired|已关闭|已截止"),
        ("extend", "延长|延期|extended"),
        ("results", "获奖名单|results|winners"),
        ("review", "评测|review|benchmark"),
        ("launch", "上线|发布|release|launch"),
    ):
        if re.search(pattern, title, re.IGNORECASE):
            return kind
    return "announcement"


def clean(title):
    return normal(
        re.sub(
            r"^(?:转载|通知|公告|招聘公告|repost|announcement|news)\s*[：:|·-]\s*",
            "",
            title.strip(),
            flags=re.IGNORECASE,
        )
    )


def observed_date(x):
    # Some conference feeds put the future event date in their publication field.
    if x.first_seen_at and x.published_at and x.published_at.date() > x.first_seen_at.date():
        return x.first_seen_at
    return x.published_at or x.first_seen_at


def compatible(a, b, semantic=False):
    dates = [observed_date(x) for x in (a, b)]
    if not all(dates) or abs((dates[0].date() - dates[1].date()).days) > 14:
        return False
    if a.source_id == b.source_id or a.category != b.category or a.location != b.location:
        return False
    if (
        a.deadline != b.deadline
        or version(a.title) != version(b.title)
        or action(a.title) != action(b.title)
    ):
        return False
    if (
        not a.institution
        or normal(a.institution) != normal(b.institution)
        or a.institution in {"待确认", "未知", "见官网"}
    ):
        return False
    x, y = clean(a.title), clean(b.title)
    if min(len(x), len(y)) < 10 and action(a.title) != "launch":
        return False
    if action(a.title) == "launch" and version(a.title):

        def product(name):
            return normal(
                re.sub(
                    r"\b(?:announces?|announcing|release[ds]?|launch(?:ed|es)?)\b|正式发布|发布|上线",
                    " ",
                    name,
                )
            )

        if product(x) == product(y) and len(product(x)) >= 6:
            return True
    if x == y:
        return True
    # Numeric, place, role and version differences are never resolved by cosine alone.
    return (
        semantic
        and sorted(x.split()) == sorted(y.split())
        and SequenceMatcher(None, x, y).ratio() >= 0.9
    )


def vectors(db):
    if not db.execute(
        text("SELECT 1 FROM sqlite_master WHERE type='table' AND name='radar_vectors'")
    ).scalar():
        return {}
    from .semantic import CLOUD, LOCAL, config

    mode, _ = config(db)
    if mode == "off":
        return {}
    rows = db.execute(
        text("SELECT id,vector FROM radar_vectors WHERE model=:model"),
        {"model": LOCAL if mode == "local" else CLOUD},
    )
    return {i: array("f", v) for i, v in rows if v and len(v) % 4 == 0}


def similar(a, b):
    if not a or not b or len(a) != len(b):
        return False
    return sum(x * y for x, y in zip(a, b, strict=True)) > 0.92 * sqrt(
        sum(x * x for x in a) * sum(y * y for y in b)
    )


def project(db, ids, split=None):
    overrides = choices(db)
    rows = db.scalars(
        select(Opportunity)
        .options(joinedload(Opportunity.source))
        .where(Opportunity.id.in_(ids))
        .order_by(Opportunity.id)
    ).all()
    stored = {m.opportunity_id: m for m in db.scalars(select(RadarMember))}
    embeddings = vectors(db)
    groups = {}
    buckets = defaultdict(list)
    used = set()
    links = defaultdict(list)
    from .models import Source

    for edge, slug in db.execute(
        select(RadarEvidence, Source.slug)
        .join(Source, Source.id == RadarEvidence.source_id)
        .where(Source.enabled.is_(True), Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]))
        .order_by(RadarEvidence.id.desc())
    ):
        if len(links[edge.owner_url]) < 20:
            links[edge.owner_url].append(
                {
                    "source": slug,
                    "title": edge.title,
                    "url": edge.url,
                    "at": edge.seen.isoformat(),
                    "deadline": edge.deadline,
                    "funding": edge.funding,
                }
            )
    # Reserve existing IDs of remaining groups when the anchor was split manually.
    for row in rows:
        member = stored.get(row.id)
        valid = member and member.url == row.canonical_url
        isolated = row.id == split or bool(valid and member.separated)
        track, _ = classify(row, overrides)
        key = (
            track,
            normal(row.institution),
            row.category,
            version(row.title),
            action(row.title),
            row.location,
            row.deadline,
        )
        match = None
        if not isolated and track != "pending":
            for event_id in buckets[key]:
                peers = groups[event_id]
                if all(
                    compatible(
                        row,
                        p,
                        clean(row.title) != clean(p.title)
                        and similar(embeddings.get(row.id), embeddings.get(p.id)),
                    )
                    for p in peers
                ):
                    match = event_id
                    break
        if not match:
            if valid and member.event_id not in used and row.id != split:
                match = member.event_id
            else:
                match = uuid4().hex
                db.add(RadarEvent(id=match))
            groups[match] = []
            used.add(match)
            if not isolated:
                buckets[key].append(match)
        groups[match].append(row)
        if not member:
            member = RadarMember(opportunity_id=row.id)
            db.add(member)
        member.url = row.canonical_url
        member.event_id = match
        member.separated = isolated
    output = []
    for event_id, group in groups.items():
        ordered = sorted(group, key=lambda x: observed_date(x).isoformat(), reverse=True)
        members = [
            {
                "id": x.id,
                "at": observed_date(x).isoformat(),
                "separated": bool(stored.get(x.id) and stored[x.id].separated),
                "history": links[x.canonical_url],
            }
            for x in ordered
        ]
        output.append(
            {
                "id": event_id,
                "members": members,
                "at": max(
                    [members[0]["at"]] + [m["history"][0]["at"] for m in members if m["history"]]
                ),
            }
        )
    db.commit()
    return sorted(output, key=lambda r: r["at"], reverse=True)
