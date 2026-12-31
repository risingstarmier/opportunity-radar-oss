"""Protect settings with the current Windows user's DPAPI key."""

import base64
import ctypes as ct
import json
import sqlite3
from contextlib import closing
from ctypes import wintypes
from pathlib import Path

from sqlalchemy import JSON, TypeDecorator

MARKER = "__or_dpapi_v1__"


class Blob(ct.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ct.c_void_p)]


def transform(raw: bytes, *, decrypt=False) -> bytes:
    storage = ct.create_string_buffer(raw)
    src = Blob(len(raw), ct.addressof(storage))
    dest = Blob()
    api = ct.windll.crypt32
    fn = api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not fn(ct.byref(src), None, None, None, None, 1, ct.byref(dest)):
        raise RuntimeError("Windows 无法处理加密设置，请使用原 Windows 账户。")
    try:
        return ct.string_at(dest.data, dest.size)
    finally:
        ct.memset(dest.data, 0, dest.size)
        ct.windll.kernel32.LocalFree(ct.c_void_p(dest.data))


def seal(value):
    raw = json.dumps(value, ensure_ascii=False).encode()
    return {MARKER: base64.b64encode(transform(raw)).decode("ascii")}


def unseal(value):
    return json.loads(transform(base64.b64decode(value[MARKER], validate=True), decrypt=True))


class ProtectedSettings(TypeDecorator):
    impl = JSON
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return seal(value)

    def process_result_value(self, value, dialect):
        return unseal(value)


def protect_existing(path: Path):
    """Validate before use, convert legacy rows transactionally and truncate the WAL."""
    if not path.is_file():
        return
    with closing(sqlite3.connect(path, timeout=5)) as conn:
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='app_settings'"
        ).fetchone():
            return
        conn.execute("PRAGMA secure_delete=ON")
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            for key, raw in conn.execute("SELECT key, value FROM app_settings").fetchall():
                value = json.loads(raw)
                if MARKER in value:
                    unseal(value)
                else:
                    protected = seal(value)
                    if unseal(protected) != value:
                        raise RuntimeError("密钥迁移校验失败")
                    conn.execute(
                        "UPDATE app_settings SET value=? WHERE key=?", (json.dumps(protected), key)
                    )
        if conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
            raise RuntimeError("请关闭其他占用数据库的程序。")
