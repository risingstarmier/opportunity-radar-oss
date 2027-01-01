"""Reproducible, isolated search timing and result-set check (no network or app data)."""

import argparse
import json
import statistics
import tempfile
import time
from pathlib import Path

from sqlalchemy import insert
from sqlalchemy.orm import Session

from opportunity_radar.db import Base, _make_engine
from opportunity_radar.models import Opportunity, Source
from opportunity_radar.search_engine import hybrid_search_opportunities

QUERIES = ["欧洲未截止的天体物理全奖博士", "上海 AI 实习", "引力波", "星云"]
ROWS = [
    ("Astrophysics PhD", "France", "phd", "Fully funded"),
    ("AI Internship", "Shanghai", "summer_intern", "Salary"),
    ("Gravitational Waves 引力波", "Japan", "job", "Salary"),
    ("星云观测", "北京", "job", "Salary"),
]


def seed(session, size):
    session.add(
        Source(
            id=1,
            slug="fixture",
            name="Example",
            platform="Synthetic",
            source_type="rss",
            url="https://example.org",
            enabled=True,
            lifecycle_status="ACTIVE",
        )
    )
    session.flush()
    for start in range(1, size + 1, 500):
        rows = []
        for i in range(start, min(start + 500, size + 1)):
            title, location, category, funding = (
                ROWS[i % 200]
                if i % 200 < len(ROWS)
                else ("Embedded Software Engineer", "Tokyo", "job", "Salary")
            )
            url = f"https://example.org/{i}"
            rows.append(
                {
                    "id": i,
                    "source_id": 1,
                    "external_id": str(i),
                    "url": url,
                    "canonical_url": url,
                    "apply_url": url,
                    "title": f"{title} {i}",
                    "location": location,
                    "category": category,
                    "institution": f"Example {i % 103}",
                    "deadline": "2099-01-01",
                    "funding": funding,
                    "summary": "Technical description. " * 10,
                    "active": True,
                }
            )
        session.execute(insert(Opportunity), rows)
    session.commit()


def run(size, repeats, scan):
    with tempfile.TemporaryDirectory() as folder:
        engine = _make_engine("sqlite:///" + str(Path(folder) / "bench.db"))
        Base.metadata.create_all(engine)
        try:
            with Session(engine) as session:
                seed(session, size)
            if not scan:
                from opportunity_radar.search_index import initialize

                start = time.perf_counter()
                assert initialize(engine)
                print(
                    json.dumps(
                        {"size": size, "build_ms": round((time.perf_counter() - start) * 1000)}
                    ),
                    flush=True,
                )
            for j, query in enumerate(QUERIES):
                times = []
                expected = {i for i in range(1, size + 1) if i % 200 == j}
                for _ in range(repeats):
                    with Session(engine) as session:
                        start = time.perf_counter()
                        res = hybrid_search_opportunities(session, query=query, limit=size)
                        times.append(round((time.perf_counter() - start) * 1000, 1))
                        assert scan or res["engine"] == "sqlite_fts5"
                        ids = {x["opp"].id for x in res["results"]}
                        if ids != expected:
                            raise AssertionError(
                                (query, len(ids), len(expected), list(ids ^ expected)[:5])
                            )
                print(
                    json.dumps(
                        {
                            "query": query,
                            "size": size,
                            "mode": res.get("engine", "scan"),
                            "hits": len(ids),
                            "median_ms": statistics.median(times),
                            "samples_ms": times,
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
            if not scan:
                with Session(engine) as session:
                    session.get(Opportunity, 1).user_note = "量子星尘"
                    session.commit()
                    start = time.perf_counter()
                    res = hybrid_search_opportunities(session, query="星尘")
                    elapsed = round((time.perf_counter() - start) * 1000, 1)
                    assert res["engine"] == "sqlite_fts5" and [
                        x["opp"].id for x in res["results"]
                    ] == [1]
                    sql = session.connection().exec_driver_sql
                    size_mb = (
                        sql("PRAGMA page_count").scalar()
                        * sql("PRAGMA page_size").scalar()
                        / 1048576
                    )
                    print(
                        json.dumps(
                            {
                                "size": size,
                                "update_and_query_ms": elapsed,
                                "total_db_mib": round(size_mb, 1),
                            }
                        ),
                        flush=True,
                    )
                    start = time.perf_counter()
                    broad = hybrid_search_opportunities(session, query="Engineer", limit=80)
                    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
                    expected_hits = sum(i % 200 >= 4 for i in range(1, size + 1))
                    assert len(broad["results"]) == min(80, expected_hits)
                    assert all("Engineer" in row["opp"].title for row in broad["results"])
                    print(
                        json.dumps(
                            {
                                "size": size,
                                "reranked": broad["candidate_count"],
                                "broad_top80_ms": elapsed_ms,
                                "expected_hits": expected_hits,
                            }
                        ),
                        flush=True,
                    )
        finally:
            engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scan", action="store_true")
    parser.add_argument("--sizes", nargs="+", type=int, default=[5000, 50000])
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    for size in args.sizes:
        run(size, args.repeat, args.scan)
