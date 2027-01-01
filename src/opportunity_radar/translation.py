"""Optional, offline EN→ZH preview. Never modifies source records or calls a provider."""

import hashlib
import logging
import os
import re
import threading
from functools import lru_cache
from pathlib import Path

from sqlalchemy import text

FILES = {
    "encoder_model_quantized.onnx": "d3b7912bf6a9bd27e4c074c2df91d4ff3d5b4bc5f7f6c8d7cc9c805c98fbafee",
    "decoder_model_merged_quantized.onnx": "023be4f841f4c47cd65fffcbaa81c0d99d7f7e0138f7ba0e03fa220a4e688aff",
    "source.spm": "5775ddc9e3ff2fae91554da56468ad35ff56edaba870fea74447bc7234bfdaa8",
    "vocab.json": "22c957348eed495ee925afc40a36da3e387c8a34a734c8486967c2dca271613e",
}
REV = "046f55aec303cdee3e0318604406d4df20f1e8ea"


def chinese(s):
    return bool(re.search(r"[\u4e00-\u9fff]", s or ""))


def subject(title):
    return re.sub(r"^ESO 会议：| F/M\b", "", title.split(" — ")[0]).strip()


_ROLE = re.compile(
    r"\b(?:you will|you.ll|this (?:role|position)|we (?:expect|seek|are looking)|responsible for|"
    r"experience (?:in|with)|applicants?|candidates?|project aims|applications|focuses on|discuss)\b",
    re.IGNORECASE,
)


def excerpt(summary):
    """Prefer a complete sentence on duties or eligibility over an employer introduction."""
    fallback = ""
    for line in (summary or "").splitlines():
        if "|" in line or len(line) < 22:
            continue
        line = re.sub(
            r"^(?:about (?:the|our) (?:team|role|position|job)|the role|job description)\b[:\s-]*",
            "",
            line.strip(),
            flags=re.IGNORECASE,
        )
        line = re.sub(r"^ABOUT [A-Z0-9_-]+ ", "", line)
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line):
            if (
                len(sentence) > 245
                or len(sentence.split()) < 5
                or chinese(sentence)
                or "http" in sentence
                or not sentence.endswith((".", "!", "?"))
                or sentence.endswith(("...", "e.g.", "Dr.", "Prof."))
            ):
                continue
            if _ROLE.search(sentence):
                return sentence
            fallback = fallback or sentence
    return fallback


def checked(source, target):
    if (
        not source
        or not chinese(target)
        or re.search(r"(.{2,10})\1{2,}|(.)\2{4,}|<unk>|�", target)
        or sorted(re.findall(r"\d+", target)) != sorted(re.findall(r"\d+", source))
    ):
        return ""
    if "top quark" in source.lower():
        target = re.sub("顶层夸克|顶夸石|顶层夸石", "顶夸克", target)
    target = (
        target.replace("大赦国际", "AI") if " AI " in source and "Amnesty" not in source else target
    )
    if any(
        name in source and name not in target
        for name in ("React", "TypeScript", "JavaScript", "Python", "C++")
    ):
        return ""
    return target.strip()


@lru_cache(maxsize=1)
def model(folder):
    for name, sha in FILES.items():
        with (folder / name).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != sha:
                raise ValueError("Translation file mismatch: " + name)
    return Translator(folder)


class Translator:
    def __init__(self, folder):
        import json

        import onnxruntime as ort
        import sentencepiece as sp

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2

        def session(m):
            return ort.InferenceSession(
                str(folder / (m + "_quantized.onnx")), opts, providers=["CPUExecutionProvider"]
            )

        self.encoder = session("encoder_model")
        self.decoder = session("decoder_model_merged")
        self.sp = sp.SentencePieceProcessor(model_file=str(folder / "source.spm"))
        self.vocab = json.loads((folder / "vocab.json").read_text("utf8"))
        self.reverse = {v: k for k, v in self.vocab.items()}

    def translate(self, texts):
        import numpy as np

        tokens = [
            [self.vocab.get(s, 1) for s in self.sp.encode(t, out_type=str)[:108]] + [0]
            for t in texts
        ]
        n = len(tokens)
        size = max(map(len, tokens))
        ids = np.full((n, size), 65000, dtype=np.int64)
        for i, t in enumerate(tokens):
            ids[i, : len(t)] = t
        mask = (ids != 65000).astype(np.int64)
        state = self.encoder.run(None, {"input_ids": ids, "attention_mask": mask})[0]
        data = {
            "encoder_attention_mask": mask,
            "input_ids": np.full((n, 1), 65000, dtype=np.int64),
            "encoder_hidden_states": state,
            "use_cache_branch": np.array([False]),
        }
        names = [x.name for x in self.decoder.get_inputs()[3:-1]]
        for k in names:
            data[k] = np.zeros((n, 8, 0, 64), np.float32)
        results = [""] * n
        done = set()
        for step in range(min(115, 2 * size + 10)):
            scores, *cache = self.decoder.run(None, data)
            current = scores[:, -1, :65000].argmax(axis=1)
            for i, tok in enumerate(current):
                if tok == 0:
                    done.add(i)
                if i not in done:
                    results[i] += self.reverse.get(int(tok), "")
            if len(done) == n:
                break
            data["input_ids"] = current[:, None].astype(np.int64)
            data["use_cache_branch"] = np.array([True])
            for k, v in zip(names, cache, strict=True):
                if step == 0 or ".decoder." in k:
                    data[k] = v
        return [
            text.replace("▁", " ").strip() if i in done else "" for i, text in enumerate(results)
        ]


def initialize(engine):
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS radar_translations (id INTEGER PRIMARY KEY, title TEXT, line TEXT)"
        )
        for event, action in (("change", "UPDATE OF title,summary"), ("remove", "DELETE")):
            conn.exec_driver_sql(f"""CREATE TRIGGER IF NOT EXISTS translated_{event}
            AFTER {action} ON opportunities BEGIN DELETE FROM radar_translations WHERE id=old.id; END""")


def cached(db, ids=None):
    if not db.scalar(
        text("SELECT 1 FROM sqlite_master WHERE type='table' AND name='radar_translations'")
    ):
        return {}
    stmt = "SELECT id,title,line FROM radar_translations"
    params = {}
    if ids is not None:
        import json

        stmt += " WHERE id IN (SELECT value FROM json_each(:ids))"
        params["ids"] = json.dumps(ids)
    return {i: (t, s) for i, t, s in db.execute(text(stmt), params)}


def refresh(factory, folder, stop=None):
    count = 0
    while not stop or not stop.is_set():
        with factory() as db:
            rows = db.execute(
                text("""SELECT o.id,o.title,o.summary FROM opportunities o JOIN sources s ON s.id=o.source_id
            WHERE o.active=1 AND s.enabled=1 AND o.user_status!='hidden' AND o.fit_label!='irrelevant'
            AND NOT EXISTS (SELECT 1 FROM radar_translations t WHERE t.id=o.id)
            ORDER BY o.id DESC LIMIT 12""")
            ).all()
        if not rows:
            break
        pairs = [(subject(t), excerpt(s)) for _, t, s in rows]
        inputs = sorted(
            {
                x
                for pair in pairs
                for x in pair
                if x and not chinese(x) and re.search("[a-z]{2}", x)
            },
            key=len,
        )
        out = {}
        for first in range(0, len(inputs), 12):
            batch = inputs[first : first + 12]
            for x, y in zip(batch, model(folder).translate(batch), strict=True):
                out[x] = checked(x, y)
        with factory() as db:
            db.execute(
                text("""INSERT OR IGNORE INTO radar_translations(id,title,line)
            SELECT id,:t,:l FROM opportunities WHERE id=:id AND title=:a AND summary IS :b"""),
                [
                    {"id": i, "a": a, "b": b, "t": out.get(t, ""), "l": out.get(l, "")}
                    for (i, a, b), (t, l) in zip(rows, pairs, strict=True)
                ],
            )
            db.commit()
        count += len(rows)
    return count


def start(factory, engine):
    folder = os.getenv("OPPORTUNITY_RADAR_TRANSLATION_DIR")
    if not folder:
        return lambda: None
    stop = threading.Event()

    def worker():
        try:
            initialize(engine)
            while not stop.is_set():
                refresh(factory, Path(folder), stop)
                stop.wait(60)
        except Exception:  # noqa: BLE001  optional native runtimes raise vendor errors
            logging.getLogger(__name__).warning(
                "Offline translation unavailable. Check model files and translation dependencies."
            )

    thread = threading.Thread(target=worker, name="card-translator", daemon=True)
    thread.start()

    def close():
        stop.set()
        thread.join(timeout=2)

    return close
