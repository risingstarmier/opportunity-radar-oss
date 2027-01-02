"""Protect desktop settings with Windows DPAPI or macOS Login Keychain."""

from __future__ import annotations

import base64
import ctypes as ct
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

from sqlalchemy import JSON, TypeDecorator

MARKER = "__or_dpapi_v1__"
KEYCHAIN_MARKER = "__or_keychain_v1__"
_KEYCHAIN_ACCOUNT = "settings-master-key"


def _keychain_service() -> str:
    return (
        "com.risingstarmier.opportunityradar.beta"
        if os.getenv("OR_NATIVE_HOST") == "1"
        else "com.risingstarmier.opportunityradar"
    )


# ---------------------------------------------------------------------------
# Windows DPAPI backend
# ---------------------------------------------------------------------------


def transform(raw: bytes, *, decrypt: bool = False) -> bytes:
    if sys.platform != "win32":
        raise RuntimeError("DPAPI 仅在 Windows 上可用。")
    from ctypes import wintypes

    class Blob(ct.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ct.c_void_p)]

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


# ---------------------------------------------------------------------------
# macOS Keychain backend (Encrypt-then-MAC with SHA-256 CTR + HMAC-SHA256)
# ---------------------------------------------------------------------------


def _keychain_get_key(*, security_bin: str = "/usr/bin/security") -> bytes:
    """Read-only Keychain lookup used by unseal(); never creates or overwrites a master key."""
    service = _keychain_service()
    found = subprocess.run(
        [security_bin, "find-generic-password", "-s", service, "-a", _KEYCHAIN_ACCOUNT, "-w"],
        capture_output=True,
        text=True,
        check=False,
    )
    if found.returncode == 0 and found.stdout.strip():
        key = base64.b64decode(found.stdout.strip(), validate=True)
        if len(key) == 32:
            return key
    raise RuntimeError("macOS 钥匙串无法读取应用加密密钥（未找到或访问被拒绝），请解锁钥匙串并使用原用户账户。")


def _keychain_get_or_create_key(*, security_bin: str = "/usr/bin/security") -> bytes:
    """Read existing master key or create ONLY when errSecItemNotFound (rc=44); never overwrites (-U omitted)."""
    service = _keychain_service()
    found = subprocess.run(
        [security_bin, "find-generic-password", "-s", service, "-a", _KEYCHAIN_ACCOUNT, "-w"],
        capture_output=True,
        text=True,
        check=False,
    )
    if found.returncode == 0 and found.stdout.strip():
        key = base64.b64decode(found.stdout.strip(), validate=True)
        if len(key) == 32:
            return key
    if found.returncode != 44:
        raise RuntimeError(
            f"macOS 钥匙串访问受限或已锁定（状态码 {found.returncode}），已拒绝覆盖现有密钥。"
        )
    key = secrets.token_bytes(32)
    encoded = base64.b64encode(key).decode("ascii")
    added = subprocess.run(
        [
            security_bin,
            "add-generic-password",
            "-s",
            service,
            "-a",
            _KEYCHAIN_ACCOUNT,
            "-w",
            encoded,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if added.returncode != 0:
        raise RuntimeError("macOS 钥匙串无法保存应用加密密钥，请检查钥匙串权限。")
    return key


def _stream_xor(enc_key: bytes, nonce: bytes, data: bytes) -> bytes:
    out = bytearray(len(data))
    offset = 0
    counter = 0
    while offset < len(data):
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(8, "big")).digest()
        chunk = data[offset : offset + 32]
        for i, b in enumerate(chunk):
            out[offset + i] = b ^ block[i]
        offset += len(chunk)
        counter += 1
    return bytes(out)


def seal_with_key(value, master_key: bytes) -> dict[str, str]:
    raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
    enc_key = hashlib.sha256(master_key + b"enc").digest()
    mac_key = hashlib.sha256(master_key + b"mac").digest()
    nonce = secrets.token_bytes(16)
    ctext = _stream_xor(enc_key, nonce, raw)
    tag = hmac.new(mac_key, nonce + ctext, hashlib.sha256).digest()
    return {KEYCHAIN_MARKER: base64.b64encode(nonce + tag + ctext).decode("ascii")}


def unseal_with_key(value: dict, master_key: bytes):
    blob = base64.b64decode(value[KEYCHAIN_MARKER], validate=True)
    if len(blob) < 48:
        raise RuntimeError("钥匙串加密数据格式已损坏。")
    nonce, tag, ctext = blob[:16], blob[16:48], blob[48:]
    enc_key = hashlib.sha256(master_key + b"enc").digest()
    mac_key = hashlib.sha256(master_key + b"mac").digest()
    expected = hmac.new(mac_key, nonce + ctext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise RuntimeError("macOS 钥匙串设置校验失败，请使用原用户账户。")
    return json.loads(_stream_xor(enc_key, nonce, ctext).decode("utf-8"))


# ---------------------------------------------------------------------------
# Unified public seal/unseal API
# ---------------------------------------------------------------------------


def seal(value):
    if sys.platform == "darwin":
        return seal_with_key(value, _keychain_get_or_create_key())
    raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
    return {MARKER: base64.b64encode(transform(raw)).decode("ascii")}


def unseal(value):
    if isinstance(value, dict) and KEYCHAIN_MARKER in value:
        return unseal_with_key(value, _keychain_get_key())
    return json.loads(transform(base64.b64decode(value[MARKER], validate=True), decrypt=True))


def is_sealed(value) -> bool:
    return isinstance(value, dict) and (MARKER in value or KEYCHAIN_MARKER in value)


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
                if is_sealed(value):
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
