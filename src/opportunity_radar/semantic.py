"""Optional multilingual title retrieval. No remote requests without explicit opt-in."""

import hashlib
import logging
import math
import os
import re
import threading
from array import array
from functools import lru_cache
from pathlib import Path

import httpx
from sqlalchemy import text

from .settings import _read_setting, _write_setting

log = logging.getLogger(__name__)
REV = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
FILES = {
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}
CLOUD = "BAAI/bge-m3"
LOCAL = "e5-small-" + REV[:8]
WAKE = threading.Event()
_state = {}
_VALID = """o.active=1 AND o.user_status != 'hidden' AND o.fit_label!='irrelevant'
    AND s.enabled=1 AND s.lifecycle_status IN ('ACTIVE','PROBATION')"""
_JOIN = "opportunities o JOIN sources s ON s.id=o.source_id"


# Model/tokenizer failures are nonfatal. Never include a request or API key in logs.
def local_dir():
    return os.getenv("OPPORTUNITY_RADAR_SEMANTIC_DIR", "").strip()


def config(db):
    setting = _read_setting(db, "semantic") or {}
    mode = setting.get("mode", "local" if local_dir() else "off")
    return mode, setting.get("api_key") or os.getenv("SILICONFLOW_API_KEY", "").strip()


def public_config(db):
    mode, key = config(db)
    return {
        "mode": mode,
        "has_key": bool(key),
        "stored_key": bool((_read_setting(db, "semantic") or {}).get("api_key")),
        "local_available": bool(local_dir()),
        "state": _state.get(mode, "waiting") if mode != "off" else "off",
    }


def update(db, mode, key=None, clear=False):
    old = _read_setting(db, "semantic") or {}
    secret = "" if clear else (key or "").strip() or old.get("api_key", "")
    if mode not in {"off", "local", "cloud"}:
        raise ValueError("未知的检索方式。")
    if mode == "cloud" and not (secret or os.getenv("SILICONFLOW_API_KEY", "").strip()):
        raise ValueError("请填写硅基流动 API Key。")
    if mode == "local" and not local_dir():
        raise ValueError("本机尚未配置 E5 模型目录。")
    _write_setting(db, "semantic", {"mode": mode, "api_key": secret})
    _state.pop(mode, None)
    _query_vector.cache_clear()
    WAKE.set()
    return public_config(db)


def initialize(engine):
    with engine.begin() as conn:
        sql = conn.exec_driver_sql
        sql("""CREATE TABLE IF NOT EXISTS radar_vectors (
            model TEXT, id INTEGER, vector BLOB NOT NULL, PRIMARY KEY(model,id)) WITHOUT ROWID""")
        sql("CREATE INDEX IF NOT EXISTS radar_vectors_id ON radar_vectors(id)")
        for event, clause in (
            ("delete", ""),
            ("update", "WHEN old.title IS NOT new.title OR old.zh_title IS NOT new.zh_title"),
        ):
            sql(f"""CREATE TRIGGER IF NOT EXISTS vector_{event} AFTER {event} ON opportunities
                {clause} BEGIN DELETE FROM radar_vectors WHERE id=old.id; END""")


@lru_cache(maxsize=1)
def _model(folder):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    for file, digest in FILES.items():
        path = Path(folder) / Path(file).name
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("Unexpected model file")
    encoder = Tokenizer.from_file(str(Path(folder) / "tokenizer.json"))
    encoder.enable_truncation(max_length=96)
    encoder.enable_padding(pad_id=1, pad_token="<pad>")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    model = ort.InferenceSession(
        str(Path(folder) / "model_quantized.onnx"), opts, providers=["CPUExecutionProvider"]
    )

    def encode(items):
        parts = encoder.encode_batch(items)
        ids = np.asarray([p.ids for p in parts], dtype=np.int64)
        mask = np.asarray([p.attention_mask for p in parts], dtype=np.int64)
        output = model.run(
            None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        )[0]
        return (output * mask[:, :, None]).sum(axis=1)

    return encode


def encode(mode, key, texts, *, query=False):
    if mode == "local":
        prefix = "query: " if query else "passage: "
        rows = _model(local_dir())([prefix + t for t in texts])
        dim = 384
    elif mode == "cloud" and key:
        response = httpx.post(
            "https://api.siliconflow.cn/v1/embeddings",
            headers={"Authorization": "Bearer " + key},
            timeout=4 if query else 20,
            json={"model": CLOUD, "input": texts},
            follow_redirects=False,
            trust_env=False,
        )
        data = sorted(response.raise_for_status().json()["data"], key=lambda x: x["index"])
        if [r["index"] for r in data] != list(range(len(texts))):
            raise ValueError("Incomplete embedding response")
        rows = [r["embedding"] for r in data]
        dim = 1024
    else:
        raise ValueError("No encoder")
    vectors = []
    for row in rows:
        length = math.hypot(*row)
        if len(row) != dim or not math.isfinite(length) or length <= 0:
            raise ValueError("Invalid vector")
        vectors.append(array("f", (float(x) / length for x in row)))
    return vectors


def refresh(factory, stop=None):
    """Do inference outside the DB transaction. Revalidate titles before writing."""
    total = 0
    while not stop or not stop.is_set():
        with factory() as db:
            mode, key = config(db)
            if mode == "off":
                return total
            model = CLOUD if mode == "cloud" else LOCAL
            rows = db.execute(
                text(f"""SELECT o.id,o.title,o.zh_title FROM {_JOIN}
                WHERE {_VALID} AND NOT EXISTS (SELECT 1 FROM radar_vectors v
                WHERE v.model=:model AND v.id=o.id) ORDER BY o.id DESC LIMIT 12"""),
                {"model": model},
            ).all()
        if not rows:
            _state[mode] = "ready"
            return total
        _state[mode] = "building"
        vectors = encode(mode, key, [f"{t} {z}".strip()[:380] for _, t, z in rows])
        with factory() as db:
            if config(db) != (mode, key):
                continue
            db.execute(
                text("""INSERT OR IGNORE INTO radar_vectors(model,id,vector)
              SELECT :m,id,:v FROM opportunities WHERE id=:i AND title=:t AND zh_title=:z"""),
                [
                    {"m": model, "i": i, "v": v.tobytes(), "t": t, "z": z}
                    for (i, t, z), v in zip(rows, vectors, strict=True)
                ],
            )
            db.commit()
        total += len(rows)
    return total


def start(factory, engine):
    stop = threading.Event()

    def worker():
        while not stop.is_set():
            mode = "off"
            WAKE.clear()
            try:
                with factory() as db:
                    mode, _ = config(db)
                if mode != "off":
                    initialize(engine)
                    if mode == "local":
                        _model(local_dir())
                    refresh(factory, stop)
            except Exception:  # noqa: BLE001  optional native runtimes use vendor-specific errors
                _state[mode] = "error"
                log.warning("Semantic index unavailable; using lexical search")
            if not stop.is_set():
                WAKE.wait(60 if _state.get(mode) != "error" else 300)

    thread = threading.Thread(target=worker, name="semantic-index", daemon=True)
    thread.start()

    def close():
        stop.set()
        WAKE.set()
        thread.join(timeout=2)

    return close


@lru_cache(maxsize=96)
def _query_vector(folder, query):
    return encode("local", "", [query], query=True)[0]


def similarities(db, parsed, pool_ids):
    if not any(not c.get("facet") for c in parsed["clauses"]):
        return {}
    q = parsed["cleaned"].strip()
    if len(q) < 2 or re.fullmatch(r"[a-zA-Z\d_.-]+", q):
        return {}
    # Give multilingual encoders a precise domain term alongside the spoken text.
    # Avoid geography expansions, generic categories and unconstrained n-grams.
    anchors = []
    for clause in parsed["clauses"]:
        if not clause.get("is_concept") or clause.get("facet"):
            continue
        for term in clause["aliases"][:4]:
            if term.isascii() and (" " in term or "-" in term) and term not in q.lower():
                anchors.append(term)
                break
    if anchors:
        q += " " + " ".join(anchors[:3])
    mode, key = config(db)
    if mode == "off":
        return {}
    model = CLOUD if mode == "cloud" else LOCAL
    try:
        params = {"model": model}
        scope = ""
        if pool_ids is not None:
            import json

            scope = " AND v.id IN (SELECT value FROM json_each(:pool))"
            params["pool"] = json.dumps(pool_ids)
        # Keep only scores in memory. No transaction is held during a cloud request.
        if not db.execute(
            text("SELECT 1 FROM radar_vectors WHERE model=:model LIMIT 1"), {"model": model}
        ).scalar():
            return {}
        vec = (
            _query_vector(local_dir(), q)
            if mode == "local"
            else encode(mode, key, [q], query=True)[0]
        )
        records = db.execute(
            text(f"""SELECT v.id,v.vector FROM radar_vectors v
           JOIN opportunities o ON o.id=v.id JOIN sources s ON s.id=o.source_id
           WHERE v.model=:model AND {_VALID} {scope}"""),
            params,
        )
        try:
            import numpy as np
        except ImportError:
            np = None
        result = {}
        for batch in records.partitions(512):
            if np is not None:
                matrix = np.frombuffer(b"".join(b for _, b in batch), dtype=np.float32).reshape(
                    len(batch), len(vec)
                )
                scores = np.einsum("ij,j->i", matrix, np.asarray(vec)).tolist()
            else:
                scores = [sum(map(float.__mul__, vec, array("f", b))) for _, b in batch]
            result.update((r.id, s) for r, s in zip(batch, scores, strict=True) if math.isfinite(s))
        return result
    except Exception:  # noqa: BLE001  optional native runtimes use vendor-specific errors
        _state[mode] = "error"
        log.warning("Semantic query unavailable; using lexical search")
        return {}


def blend(db, stmt, parsed, vectors, full, partial, region, exclusions):
    """Fuse within match tiers. Permit a few semantic-only alternatives on weak recall."""
    import statistics

    from .models import Opportunity
    from .normalization import matches_region_policy
    from .search_engine import allowed

    median = statistics.median(vectors.values())
    spread = max(0.012, statistics.pstdev(vectors.values()))

    def boost(o):
        return max(0, min(4, (vectors.get(o.id, median) - median) / spread)) * 16

    full = [(o, sc + boost(o), ms, hs, labels) for o, sc, ms, hs, labels in full]
    partial = [(o, cov, sc + boost(o), ms, hs, labels) for o, cov, sc, ms, hs, labels in partial]
    if full or len(vectors) < 6 or not re.search(r"[\u3400-\u9fff]|\s", parsed["cleaned"]):
        return full, partial, []
    known = {x[0].id for x in partial}
    best = sorted(vectors, key=vectors.get, reverse=True)[:20]
    cutoff = max(median + 2.25 * spread, vectors[best[0]] - 0.024)
    novel = [i for i in best if i not in known and vectors[i] >= cutoff]
    extra = []
    if novel:
        valid = {o.id: o for o in db.scalars(stmt.where(Opportunity.id.in_(novel)))}
        for i in novel:
            o = valid.get(i)
            if not o or not allowed(o, parsed):
                continue
            blob = f"{o.zh_title} {o.title} {o.institution} {o.location} {(o.summary or '')[:300]}"
            if not matches_region_policy(
                text_blob=blob, region_mode=region, exclude_regions=exclusions
            ):
                continue
            extra.append(i)
            partial.append((o, 0.5, boost(o) * 2, 0, 0, ["语义相近"]))
            if len(extra) == 3:
                break
    return full, partial, extra
