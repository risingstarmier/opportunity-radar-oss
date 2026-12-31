"""Unified Mobile Access module for Opportunity Radar.

Supports three user-selectable mobile delivery modes:
  A) Same-Wi-Fi LAN direct access (with WSL2 portproxy helper & instant local SVG QR)
  B) Tailscale / Cloudflare Tunnel 5G remote access (with HTTPS & pairing ticket)
  C) Offline / 24x7 Cloud Read-Only Snapshot (sanitized JSON feed + standalone HTML reader)

Enforces localhost-zero-friction access while gating all remote IPs / tunneled requests
with configurable Read-Only, PIN-Required, or Local-Only policies.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import ipaddress
import json
import logging
import os
import secrets
import socket
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import DATA_DIR, DESKTOP_HOME
from .models import AppSetting, Opportunity, Source
from .normalization import infer_funding_tier, matches_region_policy
from .runtime import is_wsl, windows_addresses
from .settings import get_effective_categories, get_profile

logger = logging.getLogger(__name__)
MOBILE_SETTING_KEY = "mobile_access"
MOBILE_COOKIE_NAME = "or_mobile_session"
SESSION_TTL_SECONDS = 30 * 86400  # 30 days
PAIR_TICKET_TTL_SECONDS = 600     # 10 minutes

# In-memory brute-force rate limiter: ip -> list[timestamp]
_FAILED_ATTEMPTS: dict[str, list[float]] = {}
_MAX_FAILS = 6
_FAIL_WINDOW = 300.0

DEFAULT_MOBILE_SETTINGS: dict[str, Any] = {
    "remote_mode": "local_only" if DESKTOP_HOME else "readonly",        # "readonly" | "pin_required" | "local_only"
    "pin_salt": "",
    "pin_hash": "",
    "session_secret": "",
    "allow_remote_admin": False,      # Keep destructive/settings mutations desktop-only by default
    "auto_export_snapshot": True,     # Auto-refresh data/mobile-site/ after autopilot runs
    "snapshot_include_status": True,  # Include saved/preparing/applied badges (never private notes)
    "custom_public_url": "",          # Optional user-configured Tailscale / Cloudflare URL
}


# ---------------------------------------------------------------------------
# 1. Pure-Python Zero-Dependency QR Code SVG Generator (Byte Mode, ECC-L, v1..v10)
# ---------------------------------------------------------------------------

_QR_V_CAP: dict[int, tuple[int, int]] = {
    1: (26, 7),
    2: (44, 10),
    3: (70, 15),
    4: (100, 20),
    5: (134, 26),
    6: (172, 18),
    7: (196, 20),
    8: (242, 24),
    9: (292, 30),
    10: (346, 18),
}

_QR_BLOCKS_L: dict[int, list[tuple[int, int]]] = {
    1: [(1, 19)],
    2: [(1, 34)],
    3: [(1, 55)],
    4: [(1, 80)],
    5: [(1, 108)],
    6: [(2, 68)],
    7: [(2, 78)],
    8: [(2, 97)],
    9: [(2, 116)],
    10: [(2, 68), (2, 69)],
}

_QR_ALIGN_POS: dict[int, list[int]] = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50],
}

_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_gen_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        root = _GF_EXP[i]
        for j, coeff in enumerate(poly):
            nxt[j] ^= coeff
            nxt[j + 1] ^= _gf_mul(coeff, root)
        poly = nxt
    return poly


def _rs_encode(data: list[int], ecc_len: int) -> list[int]:
    gen = _rs_gen_poly(ecc_len)
    rem = [0] * ecc_len
    for b in data:
        factor = b ^ rem.pop(0)
        rem.append(0)
        if factor != 0:
            for j in range(ecc_len):
                rem[j] ^= _gf_mul(gen[j + 1], factor)
    return rem


def generate_qr_svg(text: str, *, border: int = 2) -> str:
    """Encode an ASCII/UTF-8 URL (up to ~260 bytes) into a clean, standalone inline SVG QR code."""
    payload = text.encode("utf-8")
    ver = 0
    for v in range(1, 11):
        data_cap = sum(nb * dc for nb, dc in _QR_BLOCKS_L[v])
        len_bits = 8 if v <= 9 else 16
        needed = (4 + len_bits + len(payload) * 8 + 7) // 8
        if needed <= data_cap:
            ver = v
            break
    if ver == 0:
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">'
            '<rect width="120" height="120" rx="12" fill="#f5f5f7"/>'
            '<text x="60" y="64" text-anchor="middle" font-size="11" fill="#6e6e73">链接过长，请直接复制</text>'
            "</svg>"
        )

    _, ecc_per_block = _QR_V_CAP[ver]
    data_cap = sum(nb * dc for nb, dc in _QR_BLOCKS_L[ver])
    len_bits = 8 if ver <= 9 else 16

    bits: list[int] = [0, 1, 0, 0]  # Byte mode (0100)
    for shift in range(len_bits - 1, -1, -1):
        bits.append((len(payload) >> shift) & 1)
    for byte in payload:
        for shift in range(7, -1, -1):
            bits.append((byte >> shift) & 1)

    max_bits = data_cap * 8
    bits.extend([0] * min(4, max_bits - len(bits)))
    while len(bits) % 8 != 0:
        bits.append(0)

    codewords = [
        sum(bits[i + k] << (7 - k) for k in range(8))
        for i in range(0, len(bits), 8)
    ]
    pad_seq = (0xEC, 0x11)
    idx = 0
    while len(codewords) < data_cap:
        codewords.append(pad_seq[idx % 2])
        idx += 1

    data_blocks: list[list[int]] = []
    ecc_blocks: list[list[int]] = []
    pos = 0
    for nb, dc in _QR_BLOCKS_L[ver]:
        for _ in range(nb):
            blk = codewords[pos : pos + dc]
            pos += dc
            data_blocks.append(blk)
            ecc_blocks.append(_rs_encode(blk, ecc_per_block))

    interleaved: list[int] = []
    max_dc = max(len(b) for b in data_blocks)
    for i in range(max_dc):
        for b in data_blocks:
            if i < len(b):
                interleaved.append(b[i])
    for i in range(ecc_per_block):
        for b in ecc_blocks:
            interleaved.append(b[i])

    stream_bits: list[int] = []
    for cw in interleaved:
        for shift in range(7, -1, -1):
            stream_bits.append((cw >> shift) & 1)
    stream_bits.extend([0] * 7)

    size = ver * 4 + 17
    modules: list[list[int]] = [[0] * size for _ in range(size)]
    is_func: list[list[bool]] = [[False] * size for _ in range(size)]

    def set_fn(r: int, c: int, val: int) -> None:
        if 0 <= r < size and 0 <= c < size:
            modules[r][c] = val
            is_func[r][c] = True

    def place_finder(top: int, left: int) -> None:
        for dy in range(-1, 8):
            for dx in range(-1, 8):
                r, c = top + dy, left + dx
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dx <= 6 and 0 <= dy <= 6 and (dx in (0, 6) or dy in (0, 6))
                    in_inner = 2 <= dx <= 4 and 2 <= dy <= 4
                    set_fn(r, c, 1 if (in_outer or in_inner) else 0)

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    for i in range(8, size - 8):
        set_fn(6, i, 1 if i % 2 == 0 else 0)
        set_fn(i, 6, 1 if i % 2 == 0 else 0)

    coords = _QR_ALIGN_POS[ver]
    for cy in coords:
        for cx in coords:
            if (cx == 6 and cy == 6) or (cx == 6 and cy == coords[-1]) or (cx == coords[-1] and cy == 6):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    dist = max(abs(dx), abs(dy))
                    set_fn(cy + dy, cx + dx, 1 if dist in (0, 2) else 0)

    set_fn(size - 8, 8, 1)
    for i in range(9):
        if i != 6:
            if not is_func[8][i]:
                set_fn(8, i, 0)
            if not is_func[i][8]:
                set_fn(i, 8, 0)
    for i in range(8):
        set_fn(8, size - 1 - i, 0)
        if i < 7:
            set_fn(size - 1 - i, 8, 0)

    bit_idx = 0
    upward = True
    col = size - 1
    while col >= 1:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, 1):
                c = col - dc
                if not is_func[r][c]:
                    val = stream_bits[bit_idx] if bit_idx < len(stream_bits) else 0
                    bit_idx += 1
                    if (r + c) % 2 == 0:
                        val ^= 1
                    modules[r][c] = val
        upward = not upward
        col -= 2

    # Format info: Level L (01) + Mask 0 (000) -> BCH 15-bit = 0x77C4
    fmt = 0x77C4
    fmt_bits = [(fmt >> i) & 1 for i in range(15)]
    tl_coords = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    for i, (r, c) in enumerate(tl_coords):
        modules[r][c] = fmt_bits[14 - i]
    for i in range(7):
        modules[size - 1 - i][8] = fmt_bits[14 - i]
    for i in range(7, 15):
        modules[8][size - 15 + i] = fmt_bits[14 - i]

    dim = size + border * 2
    rects: list[str] = []
    for r in range(size):
        c = 0
        while c < size:
            if modules[r][c]:
                run = 1
                while c + run < size and modules[r][c + run]:
                    run += 1
                rects.append(f"M{c + border},{r + border}h{run}v1h-{run}z")
                c += run
            else:
                c += 1
    path_d = "".join(rects)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'shape-rendering="crispEdges" role="img" aria-label="手机扫码访问">'
        f'<rect width="{dim}" height="{dim}" rx="2.2" fill="#ffffff"/>'
        f'<path d="{path_d}" fill="#111827"/>'
        f"</svg>"
    )


# ---------------------------------------------------------------------------
# 2. Persistent Mobile Settings, PIN Hashing & Signed Session / Pairing Tokens
# ---------------------------------------------------------------------------

def _load_mobile_raw(db: Session) -> dict[str, Any]:
    row = db.get(AppSetting, MOBILE_SETTING_KEY)
    merged = dict(DEFAULT_MOBILE_SETTINGS)
    if row and isinstance(row.value, dict):
        merged.update(row.value)
    if not merged.get("session_secret"):
        merged["session_secret"] = secrets.token_hex(32)
        _save_mobile_raw(db, merged)
    return merged


def _save_mobile_raw(db: Session, cfg: dict[str, Any]) -> None:
    row = db.get(AppSetting, MOBILE_SETTING_KEY)
    if row is None:
        row = AppSetting(key=MOBILE_SETTING_KEY, value=cfg)
        db.add(row)
    else:
        row.value = dict(cfg)
    db.commit()


def _hash_pin(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()


def get_mobile_settings_public(db: Session) -> dict[str, Any]:
    cfg = _load_mobile_raw(db)
    return {
        "remote_mode": cfg.get("remote_mode", "readonly"),
        "has_pin": bool(cfg.get("pin_hash")),
        "allow_remote_admin": bool(cfg.get("allow_remote_admin", False)),
        "auto_export_snapshot": bool(cfg.get("auto_export_snapshot", True)),
        "snapshot_include_status": bool(cfg.get("snapshot_include_status", True)),
        "custom_public_url": str(cfg.get("custom_public_url") or ""),
    }


def update_mobile_settings(db: Session, patch: dict[str, Any]) -> dict[str, Any]:
    cfg = _load_mobile_raw(db)
    if "remote_mode" in patch:
        mode = str(patch["remote_mode"]).strip().lower()
        if mode not in ("readonly", "pin_required", "local_only"):
            raise ValueError("无效的远程访问模式")
        if mode == "pin_required" and not cfg.get("pin_hash") and not str(patch.get("pin") or "").strip():
            raise ValueError("开启「必须输入口令」模式前，请先设置 4–16 位访问口令")
        cfg["remote_mode"] = mode

    if patch.get("clear_pin"):
        cfg["pin_salt"] = ""
        cfg["pin_hash"] = ""
        cfg["session_secret"] = secrets.token_hex(32)
        if cfg.get("remote_mode") == "pin_required":
            cfg["remote_mode"] = "readonly"

    if "pin" in patch and patch["pin"] is not None:
        raw_pin = str(patch["pin"]).strip()
        if raw_pin:
            if not (4 <= len(raw_pin) <= 32):
                raise ValueError("访问口令长度需在 4 到 32 位之间")
            salt = secrets.token_hex(16)
            cfg["pin_salt"] = salt
            cfg["pin_hash"] = _hash_pin(raw_pin, salt)
            cfg["session_secret"] = secrets.token_hex(32)

    if "allow_remote_admin" in patch:
        cfg["allow_remote_admin"] = bool(patch["allow_remote_admin"])
    if "auto_export_snapshot" in patch:
        cfg["auto_export_snapshot"] = bool(patch["auto_export_snapshot"])
    if "snapshot_include_status" in patch:
        cfg["snapshot_include_status"] = bool(patch["snapshot_include_status"])
    if "custom_public_url" in patch:
        url = str(patch["custom_public_url"] or "").strip().rstrip("/")
        if url and not (url.startswith(("http://", "https://"))):
            raise ValueError("自定义访问地址需以 http:// 或 https:// 开头")
        cfg["custom_public_url"] = url

    _save_mobile_raw(db, cfg)
    return get_mobile_settings_public(db)


def _sign_token(secret: str, kind: str, exp: int) -> str:
    nonce = secrets.token_urlsafe(8)
    body = f"{kind}.{exp}.{nonce}"
    sig = hmac.new(secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()[:32]
    return f"{body}.{sig}"


def _verify_token(secret: str, token: str, expected_kind: str) -> bool:
    if not token or not secret:
        return False
    parts = token.split(".")
    if len(parts) != 4:
        return False
    kind, exp_s, nonce, sig = parts
    if kind != expected_kind or not exp_s.isdigit():
        return False
    if int(exp_s) < int(time.time()):
        return False
    body = f"{kind}.{exp_s}.{nonce}"
    expected_sig = hmac.new(secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()[:32]
    return hmac.compare_digest(sig, expected_sig)


def issue_pair_ticket(db: Session) -> dict[str, Any]:
    cfg = _load_mobile_raw(db)
    exp = int(time.time()) + PAIR_TICKET_TTL_SECONDS
    return {
        "ticket": _sign_token(cfg["session_secret"], "pair", exp),
        "expires_in": PAIR_TICKET_TTL_SECONDS,
    }


def issue_mobile_session_cookie(db: Session) -> str:
    cfg = _load_mobile_raw(db)
    exp = int(time.time()) + SESSION_TTL_SECONDS
    return _sign_token(cfg["session_secret"], "sess", exp)


def verify_pin_or_ticket(db: Session, *, client_key: str, pin: str = "", ticket: str = "") -> tuple[bool, str]:
    now = time.time()
    recent = [t for t in _FAILED_ATTEMPTS.get(client_key, []) if now - t < _FAIL_WINDOW]
    if len(recent) >= _MAX_FAILS:
        _FAILED_ATTEMPTS[client_key] = recent
        return False, "尝试次数过多，请 5 分钟后再试，或在电脑端重新生成扫码链接。"

    cfg = _load_mobile_raw(db)
    secret = cfg["session_secret"]

    if ticket.strip():
        if _verify_token(secret, ticket.strip(), "pair"):
            _FAILED_ATTEMPTS.pop(client_key, None)
            return True, "扫码配对成功"
        recent.append(now)
        _FAILED_ATTEMPTS[client_key] = recent
        return False, "配对二维码已过期（有效期 10 分钟），请在电脑端刷新二维码或输入口令。"

    pin_clean = pin.strip()
    if not cfg.get("pin_hash"):
        return False, "电脑端尚未设置访问口令，可在电脑「设置 → 手机访问」中设置口令或直接生成配对二维码。"
    if pin_clean and hmac.compare_digest(
        _hash_pin(pin_clean, cfg.get("pin_salt", "")),
        cfg.get("pin_hash", ""),
    ):
        _FAILED_ATTEMPTS.pop(client_key, None)
        return True, "解锁成功"

    recent.append(now)
    _FAILED_ATTEMPTS[client_key] = recent
    return False, "访问口令不正确"


# ---------------------------------------------------------------------------
# 3. Request Classification (Local Console vs. Remote Phone / Tunnel)
# ---------------------------------------------------------------------------

_FORWARDED_HEADERS = (
    "x-forwarded-for",
    "cf-connecting-ip",
    "x-real-ip",
    "forwarded",
    "true-client-ip",
    "tailscale-user-login",
)

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1", "testserver", "testclient"}


def is_local_console_request(request: Request) -> bool:
    """Return True ONLY if request originates directly from local loopback without tunnel/LAN Host headers."""
    if request.scope.get("radar_console") is True:
        return True
    client_host = (request.client.host if request.client else "") or ""
    if client_host not in ("127.0.0.1", "::1", "testclient"):
        return False
    hdrs = request.headers
    for fh in _FORWARDED_HEADERS:
        if hdrs.get(fh):
            return False
    raw_host = (hdrs.get("host") or "").strip().lower()
    if raw_host.startswith("["):
        host_only = raw_host.split("]")[0] + "]"
    else:
        host_only = raw_host.split(":")[0]
    return not (host_only and host_only not in _LOCAL_HOSTS)


def is_mobile_authenticated(request: Request, db: Session) -> bool:
    if is_local_console_request(request):
        return True
    token = request.cookies.get(MOBILE_COOKIE_NAME, "")
    if not token:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
    if not token:
        return False
    cfg = _load_mobile_raw(db)
    return _verify_token(cfg["session_secret"], token, "sess")


def client_rate_key(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip()
    return (request.client.host if request.client else "") or "unknown"


_REMOTE_USER_WRITE_PREFIXES = (
    "/api/v1/opportunities/",
    "/api/v1/events",
    "/api/v1/search/smart",
    "/api/v1/assistant/chat",
    "/api/v1/assistant/briefing-script",
    "/api/v1/assistant/history",
    "/api/v1/memory",
    "/api/v1/voice/tts",
    "/api/v1/voice/asr",
    "/api/v1/sync/check-auto",
)

_ALWAYS_PUBLIC_PATHS = {
    "/",
    "/index.html",
    "/favicon.svg",
    "/manifest.webmanifest",
    "/apple-touch-icon.png",
    "/icon-192.png",
    "/icon-512.png",
    "/api/v1/health",
    "/api/v1/mobile/session",
    "/api/v1/mobile/unlock",
    "/api/v1/mobile/logout",
}


def check_remote_request_gate(request: Request, db: Session) -> tuple[int, str] | None:
    """Return None if allowed, or (http_status, message) if blocked by mobile security policy."""
    if is_local_console_request(request):
        return None

    path = request.url.path
    method = request.method.upper()
    if path in _ALWAYS_PUBLIC_PATHS or path.startswith("/assets/"):
        return None

    cfg = _load_mobile_raw(db)
    mode = cfg.get("remote_mode", "readonly")
    if DESKTOP_HOME and os.getenv("OPPORTUNITY_RADAR_DESKTOP_LAN") and mode != "pin_required":
        return (403, "桌面端局域网访问需要启用口令。")
    if mode == "local_only":
        return (403, "电脑端已关闭远程手机访问。可在电脑「设置 → 手机访问」中开启。")

    authed = is_mobile_authenticated(request, db)

    admin_only_gets = (
        path.startswith(("/api/v1/settings", "/api/v1/system/", "/api/v1/recipes/", "/api/v1/recipe/", "/api/v1/mobile/network"))
    )
    if admin_only_gets and not (authed and cfg.get("allow_remote_admin", False)):
        return (403, "为保护模型密钥与系统配置，系统设置仅限在电脑本机（或开启远程管理权限后）查看。")

    if mode == "pin_required" and not authed:
        return (401, "请输入访问口令或在电脑端扫码配对后查看。")

    if method in ("GET", "HEAD", "OPTIONS"):
        if not authed and path not in {
            "/api/v1/briefing", "/api/v1/opportunities", "/api/v1/assistant/history",
            "/api/v1/mobile/snapshot.json", "/api/v1/mobile/reader.html",
        }:
            return (403, "请先在手机端解锁。")
        return None

    if not authed:
        return (403, "当前为手机只读浏览模式。点击顶部「解锁」输入口令（或在电脑端重新扫配对码）即可收藏和标记进度。")

    if cfg.get("allow_remote_admin", False):
        return None

    if any(path.startswith(p) for p in _REMOTE_USER_WRITE_PREFIXES):
        return None

    return (403, "该管理操作默认仅限电脑本机执行（如需在手机端增删信源或修改配置，可在电脑「设置 → 手机访问」开启远程管理权限）。")


def sanitize_briefing_for_unauthenticated_visitor(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip private notes, background brief, and key metadata when a remote visitor is in unauthenticated readonly mode."""
    out = dict(payload)
    if "profile" in out and isinstance(out["profile"], dict):
        out.update(voice=None, advisor=None, external_links=[], domain_name="机会雷达")
        prof = {"radar_name": "机会雷达"}
        prof["background_brief"] = ""
        prof["preferences_note"] = ""
        out["profile"] = prof
    if "llm" in out and isinstance(out["llm"], dict):
        out["llm"] = {
            "provider": out["llm"].get("provider", ""),
            "model": out["llm"].get("model", ""),
            "has_api_key": False,
            "api_key_masked": "",
        }
    if "notify" in out and isinstance(out["notify"], dict):
        out["notify"] = {"channel": "none", "configured": False}
    if "memory" in out:
        out["memory"] = None
    cleaned_opps = []
    for item in out.get("opportunities", []):
        if not isinstance(item, dict):
            continue
        it = dict(item)
        it["user_note"] = ""
        if isinstance(it.get("opportunity"), dict):
            opp = dict(it["opportunity"])
            opp["user_note"] = ""
            it["opportunity"] = opp
        cleaned_opps.append(it)
    out["opportunities"] = cleaned_opps
    return out


# ---------------------------------------------------------------------------
# 4. Network & Environment Discovery (Option A LAN + WSL2 + Option B Tailscale)
# ---------------------------------------------------------------------------

def _collect_local_ipv4s() -> tuple[list[str], list[str]]:
    """Return (lan_ips, tailscale_ips) across Linux/macOS and Windows host (when inside WSL2)."""
    lan: list[str] = []
    tailscale: list[str] = []
    cgnat = ipaddress.ip_network("100.64.0.0/10")
    tun_bench = ipaddress.ip_network("198.18.0.0/15")  # Clash / Sing-box / Mihomo virtual TUN range

    def classify(ip_str: str, *, from_wsl_guest: bool = False) -> None:
        try:
            addr = ipaddress.ip_address(ip_str.strip())
        except ValueError:
            return
        if not isinstance(addr, ipaddress.IPv4Address) or addr.is_loopback or addr.is_link_local:
            return
        if addr in tun_bench:
            return
        if addr in cgnat:
            if ip_str not in tailscale:
                tailscale.append(ip_str)
            return
        if addr.is_private:
            if from_wsl_guest and ip_str.startswith("172."):
                second = int(ip_str.split(".")[1])
                if 16 <= second <= 31:
                    return
            if ip_str not in lan:
                lan.append(ip_str)

    in_wsl = is_wsl()

    try:
        if os.name == "nt":
            addresses = windows_addresses()
        else:
            addresses = subprocess.check_output(["hostname", "-I"], text=True, timeout=1.5).split()
        for tok in addresses:
            classify(tok, from_wsl_guest=in_wsl)
    except Exception:  # noqa: BLE001
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("10.255.255.255", 1))
                classify(s.getsockname()[0], from_wsl_guest=in_wsl)
        except Exception as exc:  # noqa: BLE001
            logger.debug('network probe fallback: %s', exc)

    if in_wsl:
        ps_exe = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
        if os.path.exists(ps_exe):
            try:
                cmd = (
                    "[Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | "
                    "Where-Object { $_.OperationalStatus -eq 'Up' -and $_.Name -notmatch 'vEthernet|WSL|Loopback|Clash|Mihomo|Sing|Meta|TUN|TAP|VMware|VirtualBox' "
                    "-and $_.Description -notmatch 'Virtual|TUN|TAP|Loopback|Hyper-V|WireGuard|Wintun' } | "
                    "ForEach-Object { $_.GetIPProperties().UnicastAddresses } | "
                    "Where-Object { $_.Address.AddressFamily -eq 'InterNetwork' } | "
                    "ForEach-Object { $_.Address.IPAddressToString }"
                )
                w_out = subprocess.check_output([ps_exe, "-NoProfile", "-Command", cmd], text=True, timeout=2.5)
                for line in w_out.splitlines():
                    classify(line.strip(), from_wsl_guest=False)
            except Exception as exc:  # noqa: BLE001
                logger.debug('wsl host ip probe skipped: %s', exc)

    def _lan_priority(ip_s: str) -> tuple[int, str]:
        if ip_s.startswith("192.168."):
            return (0, ip_s)
        if ip_s.startswith("10."):
            return (1, ip_s)
        return (2, ip_s)

    lan.sort(key=_lan_priority)
    return lan, tailscale


def get_mobile_network_bundle(db: Session, *, port: int = 8010, issue_ticket: bool = False) -> dict[str, Any]:
    """Assemble live status, URLs, SVG QR codes, and helper commands for Options A, B, and C."""
    cfg = get_mobile_settings_public(db)
    in_wsl = is_wsl()
    native_ip = os.environ.get("OPPORTUNITY_RADAR_DESKTOP_LAN") if DESKTOP_HOME else None
    if DESKTOP_HOME:
        lan_ips = [native_ip] if native_ip and cfg["remote_mode"] != "local_only" else []
        ts_ips = []
    else:
        lan_ips, ts_ips = _collect_local_ipv4s()

    ticket = ""
    if issue_ticket and (not DESKTOP_HOME or cfg["remote_mode"] != "local_only"):
        ticket = issue_pair_ticket(db)["ticket"]

    def attach_url(base: str) -> str:
        clean = base.rstrip("/")
        if ticket:
            return f"{clean}/?view=simple&pair={quote(ticket)}"
        return f"{clean}/?view=simple"

    lan_primary = f"http://{lan_ips[0]}:{port}" if lan_ips else f"http://<你的电脑局域网IP>:{port}"
    lan_url = attach_url(lan_primary) if lan_ips else lan_primary

    custom_url = cfg["custom_public_url"]
    if custom_url:
        tunnel_primary = custom_url
    elif ts_ips:
        tunnel_primary = f"http://{ts_ips[0]}:{port}"
    else:
        tunnel_primary = ""
    tunnel_url = attach_url(tunnel_primary) if tunnel_primary else ""

    wsl_enable_cmd = (
        f"$wslIp = (wsl.exe -d Ubuntu-24.04 -- hostname -I).Trim().Split(' ')[0]; "
        f"netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport={port} connectaddress=$wslIp connectport={port}; "
        f"New-NetFirewallRule -DisplayName 'Opportunity Radar Mobile ({port})' -Direction Inbound -LocalPort {port} -Protocol TCP -Action Allow -ErrorAction SilentlyContinue"
    )
    wsl_disable_cmd = (
        f"netsh interface portproxy delete v4tov4 listenaddress=0.0.0.0 listenport={port}; "
        f"Remove-NetFirewallRule -DisplayName 'Opportunity Radar Mobile ({port})' -ErrorAction SilentlyContinue"
    )

    snapshot_dir = DATA_DIR / "mobile-site"
    snapshot_html = snapshot_dir / "index.html"

    return {
        "settings": cfg,
        "environment": {
            "is_wsl": in_wsl,
            "windows_desktop": bool(DESKTOP_HOME),
            "lan_listener": bool(native_ip),
            "port": port,
            "lan_ips": lan_ips,
            "tailscale_ips": ts_ips,
        },
        "paired_ticket_active": bool(ticket),
        "option_a_lan": {
            "ready": bool(lan_ips),
            "base_url": lan_primary,
            "scan_url": lan_url if lan_ips or not DESKTOP_HOME else "",
            "qr_svg": generate_qr_svg(lan_url) if lan_ips else "",
            "linux_mac_cmd": f"uv run opp-radar serve --host 0.0.0.0 --port {port}",
            "wsl_enable_ps1": wsl_enable_cmd if in_wsl else "",
            "wsl_disable_ps1": wsl_disable_cmd if in_wsl else "",
        },
        "option_b_tunnel": {
            "detected_tailscale": bool(ts_ips),
            "base_url": tunnel_primary,
            "scan_url": tunnel_url,
            "qr_svg": generate_qr_svg(tunnel_url) if tunnel_url else "",
            "tailscale_serve_cmd": f"tailscale serve --bg {port}",
            "cloudflared_cmd": f"cloudflared tunnel --url http://127.0.0.1:{port}",
        },
        "option_c_snapshot": {
            "json_feed_path": "/api/v1/mobile/snapshot.json",
            "standalone_html_path": "/api/v1/mobile/reader.html",
            "cli_export_cmd": "uv run opp-radar export-mobile --out ./mobile-site",
            "auto_exported_exists": snapshot_html.exists(),
            "auto_exported_updated_at": (
                datetime.fromtimestamp(snapshot_html.stat().st_mtime, UTC).isoformat()
                if snapshot_html.exists()
                else None
            ),
            "auto_exported_dir": str(snapshot_dir),
        },
    }


# ---------------------------------------------------------------------------
# 5. Option C: Sanitized Read-Only Mobile Snapshot & Standalone Offline HTML Reader
# ---------------------------------------------------------------------------

def build_sanitized_mobile_snapshot(db: Session, *, limit: int = 200) -> dict[str, Any]:
    """Export a 100% credential-free, private-note-free snapshot safe for cloud static hosting."""
    profile = get_profile(db)
    cfg = _load_mobile_raw(db)
    include_status = bool(cfg.get("snapshot_include_status", True))
    region_mode = profile.get("region_mode", "global")
    exclude_regions = profile.get("exclude_regions") or []
    categories = get_effective_categories(db)

    stmt = (
        select(Opportunity)
        .outerjoin(Source, Opportunity.source_id == Source.id)
        .where(
            Opportunity.active.is_(True),
            Opportunity.user_status != "hidden",
            Opportunity.fit_label != "irrelevant",
        )
        .order_by(Opportunity.fit_score.desc(), Opportunity.published_at.desc())
    )
    rows = list(db.scalars(stmt).all())

    items: list[dict[str, Any]] = []
    for opp in rows:
        if opp.source is not None and not opp.source.enabled:
            continue
        blob = " ".join(filter(None, [opp.location, opp.title, opp.zh_title, opp.institution]))
        if not matches_region_policy(
            text_blob=blob,
            region_mode=region_mode,
            exclude_regions=exclude_regions,
        ):
            continue
        url = (opp.apply_url or opp.url or "").strip()
        if not (url.startswith(("http://", "https://"))):
            url = ""
        items.append(
            {
                "id": opp.id,
                "title": opp.zh_title or opp.title,
                "raw_title": opp.title,
                "institution": opp.institution or "",
                "location": opp.location or "",
                "category": opp.category or "phd",
                "subfield_label": opp.subfield_label or "",
                "deadline": opp.deadline or "",
                "funding": opp.funding or "",
                "funding_tier": infer_funding_tier(opp.funding),
                "eligibility": opp.eligibility or "",
                "summary": opp.zh_oneliner or (opp.summary or "")[:240],
                "platform": (opp.source.platform if opp.source and opp.source.platform else "来源网站"),
                "url": url,
                "status": (opp.user_status if include_status and opp.user_status in ("saved", "preparing", "applied") else "new"),
            }
        )
        if len(items) >= limit:
            break

    return {
        "schema": "opportunity-radar.mobile-snapshot.v1",
        "radar_name": profile.get("radar_name") or "机会雷达",
        "generated_at": datetime.now(UTC).isoformat(),
        "region_mode": region_mode,
        "count": len(items),
        "categories": categories,
        "items": items,
    }


def render_standalone_mobile_html(snapshot: dict[str, Any]) -> str:
    """Render a sleek, zero-dependency, offline-capable single-file Apple-style mobile reader HTML."""
    radar_name = html.escape(str(snapshot.get("radar_name") or "机会雷达"))
    safe_json = json.dumps(snapshot, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-title" content="{radar_name}" />
  <meta name="theme-color" content="#f5f5f7" media="(prefers-color-scheme: light)" />
  <meta name="theme-color" content="#0c0e12" media="(prefers-color-scheme: dark)" />
  <title>{radar_name} · 手机速览</title>
  <style>
    :root {{
      color-scheme: light dark;
      --bg: #f5f5f7; --card: #ffffff; --soft: #ebedf0; --text: #1d1d1f; --muted: #6e6e73;
      --border: rgba(0,0,0,0.08); --accent: #0066cc; --accent-btn: #0066cc; --accent-bg: rgba(0,102,204,0.10);
      --ok: #1d8f4e; --warn: #b86500;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #0c0e12; --card: #16181d; --soft: #22252c; --text: #f5f5f7; --muted: #98989f;
        --border: rgba(255,255,255,0.11); --accent: #64d2ff; --accent-btn: #0066cc; --accent-bg: rgba(100,210,255,0.15);
        --ok: #30d158; --warn: #ff9f0a;
      }}
    }}
    * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
    body {{
      margin: 0; background: var(--bg); color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "HarmonyOS Sans SC", "PingFang SC", "Microsoft YaHei UI", sans-serif;
      line-height: 1.65; padding-bottom: env(safe-area-inset-bottom, 24px);
    }}
    header {{
      position: sticky; top: 0; z-index: 10; backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
      background: color-mix(in srgb, var(--bg) 84%, transparent); border-bottom: 1px solid var(--border);
      padding: 14px 16px 10px;
    }}
    .top {{ display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }}
    h1 {{ margin: 0; font-size: 19px; font-weight: 700; letter-spacing: -0.01em; }}
    .stamp {{ font-size: 12px; color: var(--muted); }}
    .controls {{ display: flex; gap: 8px; margin-top: 10px; }}
    input, select {{
      background: var(--card); color: var(--text); border: 1px solid var(--border);
      border-radius: 11px; padding: 9px 12px; font-size: 14px; outline: none;
    }}
    input {{ flex: 1; min-width: 0; }}
    .cats {{
      display: flex; gap: 6px; overflow-x: auto; margin-top: 10px; padding-bottom: 2px;
      scrollbar-width: none;
    }}
    .cats::-webkit-scrollbar {{ display: none; }}
    .pill {{
      border: 1px solid var(--border); background: var(--card); color: var(--text);
      border-radius: 999px; padding: 5px 12px; font-size: 12.5px; font-weight: 550;
      white-space: nowrap; cursor: pointer;
    }}
    .pill.active {{ background: var(--text); color: var(--bg); border-color: var(--text); }}
    main {{
      max-width: 680px; width: 100%; margin: 0 auto; padding: 12px 14px 36px;
      display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px;
    }}
    article {{
      background: var(--card); border: 1px solid var(--border); border-radius: 16px;
      padding: 14px 16px; cursor: pointer; transition: transform 0.12s ease;
      min-width: 0; overflow-wrap: anywhere; word-break: break-word;
    }}
    article:active {{ transform: scale(0.992); }}
    .meta {{ display: flex; flex-wrap: wrap; gap: 6px; font-size: 11.5px; margin-bottom: 6px; }}
    .tag {{ background: var(--soft); padding: 2px 8px; border-radius: 999px; color: var(--muted); }}
    .tag.accent {{ background: var(--accent-bg); color: var(--accent); font-weight: 600; }}
    .tag.ok {{ color: var(--ok); }}
    .tag.warn {{ color: var(--warn); }}
    h2 {{ margin: 0 0 4px; font-size: 15.5px; line-height: 1.45; }}
    .inst {{ font-size: 13px; color: var(--muted); }}
    .sum {{ font-size: 13.5px; margin: 8px 0 0; color: var(--text); opacity: 0.9; }}
    .detail {{ display: none; margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border); font-size: 13.5px; }}
    article.open .detail {{ display: block; }}
    .dl-row {{ margin: 4px 0; }}
    .dl-row b {{ color: var(--muted); font-weight: 500; margin-right: 6px; }}
    .go {{
      display: inline-block; margin-top: 10px; background: var(--accent-btn); color: #fff;
      text-decoration: none; padding: 7px 14px; border-radius: 999px; font-size: 13px; font-weight: 600;
    }}
    .empty {{ text-align: center; color: var(--muted); padding: 48px 16px; font-size: 14px; }}
  </style>
</head>
<body>
  <header>
    <div class="top">
      <h1>{radar_name}</h1>
      <span class="stamp" id="stamp"></span>
    </div>
    <div class="controls">
      <input id="q" type="search" placeholder="搜索项目、学校、地区或方向…" />
      <select id="sort" aria-label="排序">
        <option value="fit">按匹配度</option>
        <option value="deadline">按截止日</option>
      </select>
    </div>
    <div class="cats" id="cats"></div>
  </header>
  <main id="list"></main>
  <script id="or-data" type="application/json">{safe_json}</script>
  <script>
    const SNAP = JSON.parse(document.getElementById('or-data').textContent);
    const catMap = Object.fromEntries((SNAP.categories || []).map(c => [c.key, c.label]));
    const statusMap = {{ saved: '已收藏', preparing: '准备中', applied: '已投递' }};
    const dt = SNAP.generated_at ? new Date(SNAP.generated_at).toLocaleString('zh-CN', {{ month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }}) : '';
    document.getElementById('stamp').textContent = `${{SNAP.count}} 条 · 更新于 ${{dt}}`;

    let activeCat = 'all';
    const qEl = document.getElementById('q');
    const sortEl = document.getElementById('sort');
    const catsEl = document.getElementById('cats');
    const listEl = document.getElementById('list');

    function esc(s) {{
      const d = document.createElement('div');
      d.textContent = s || '';
      return d.innerHTML;
    }}

    function renderCats() {{
      const counts = {{ all: SNAP.items.length }};
      let tracked = 0;
      for (const it of SNAP.items) {{
        counts[it.category] = (counts[it.category] || 0) + 1;
        if (it.status && it.status !== 'new') tracked++;
      }}
      const tabs = [['all', `全部 (${{counts.all}})`]];
      if (tracked > 0) tabs.push(['_tracked', `已收藏/跟进 (${{tracked}})`]);
      for (const c of (SNAP.categories || [])) {{
        if (counts[c.key]) tabs.push([c.key, `${{c.label}} (${{counts[c.key]}})`]);
      }}
      catsEl.innerHTML = '';
      for (const [k, label] of tabs) {{
        const b = document.createElement('button');
        b.className = 'pill' + (activeCat === k ? ' active' : '');
        b.textContent = label;
        b.onclick = () => {{ activeCat = k; renderCats(); renderList(); }};
        catsEl.appendChild(b);
      }}
    }}

    const SYNS = {{
      '法国': ['法国','france','paris','巴黎','cnrs','inria','saclay','iap'],
      '德国': ['德国','germany','munich','慕尼黑','garching','heidelberg','max planck','马普','desy'],
      '瑞士': ['瑞士','switzerland','zurich','苏黎世','geneva','eth','epfl','cern'],
      '英国': ['英国','uk','united kingdom','oxford','cambridge','london','edinburgh','imperial'],
      '欧洲': ['europe','uk','germany','switzerland','france','netherlands','sweden','italy','spain','eso','cern','英国','德国','瑞士','法国','荷兰','瑞典','意大利','西班牙'],
      '日本': ['日本','japan','tokyo','东京','oist','naoj','ipmu','utrip','mext','kyoto'],
      '韩国': ['韩国','korea','seoul','kaist','kasi','ibs','gks'],
      '美国': ['美国','usa','united states','mit','harvard','cfa','caltech','stsci','princeton','stanford'],
      '澳洲': ['澳洲','澳大利亚','australia','anu','csiro','sydney','melbourne','ozgrav'],
      '全奖': ['全奖','全额','奖学金','免学费','full','fellowship','scholarship','tuition','stipend'],
      '暑研': ['暑研','暑期','夏令营','实习','summer','intern','reu','utrip','vsrp','ospp','gsoc'],
      '博士': ['博士','phd','ph.d','doctoral','studentship'],
      '硕士': ['硕士','master','msc'],
      '天文': ['天文','天体','宇宙学','astronomy','astrophysics','astro-ph','cosmology','eso','alma'],
      '物理': ['物理','量子','高能','physics','quantum','hep','particle','cern'],
    }};
    function cleanQ(raw) {{
      return raw.trim()
        .replace(/^(?:呃+|嗯+|啊+|那个|请问|帮我|我想|找一下|搜一下|看看|有没有|关于|\\s|[，。！？,!?])+/g, '')
        .replace(/(?:的(?:项目|机会|岗位)|有哪些|[呢吗吧呀啊。！？!?])+$/g, '')
        .trim();
    }}
    function matchItem(it, rawKw) {{
      const q = cleanQ(rawKw).toLowerCase();
      if (!q) return true;
      const hay = [it.title, it.raw_title, it.institution, it.location, it.category, it.subfield_label, it.funding, it.eligibility, it.summary, it.platform].join(' ').toLowerCase();
      const parts = q.split(/[\\s,，、+]+/).filter(Boolean);
      return parts.every(p => {{
        for (const [k, aliases] of Object.entries(SYNS)) {{
          if (p === k) return aliases.some(a => hay.includes(a));
        }}
        return hay.includes(p);
      }});
    }}

    function renderList() {{
      const kw = qEl.value.trim();
      let arr = SNAP.items.filter(it => {{
        if (activeCat === '_tracked' && (!it.status || it.status === 'new')) return false;
        if (activeCat !== 'all' && activeCat !== '_tracked' && it.category !== activeCat) return false;
        return matchItem(it, kw);
      }});
      if (sortEl.value === 'deadline') {{
        arr = [...arr].sort((a, b) => {{
          const da = /^\\d{{4}}-\\d{{2}}-\\d{{2}}/.test(a.deadline || '') ? a.deadline : '9999-99-99';
          const db = /^\\d{{4}}-\\d{{2}}-\\d{{2}}/.test(b.deadline || '') ? b.deadline : '9999-99-99';
          return da.localeCompare(db);
        }});
      }}
      if (!arr.length) {{
        listEl.innerHTML = '<div class="empty">没有匹配的机会</div>';
        return;
      }}
      listEl.innerHTML = arr.map(it => `
        <article onclick="this.classList.toggle('open')">
          <div class="meta">
            <span class="tag accent">${{esc(catMap[it.category] || it.category)}}</span>
            ${{it.subfield_label ? `<span class="tag">${{esc(it.subfield_label)}}</span>` : ''}}
            <span class="tag ${{it.deadline ? 'warn' : ''}}">${{esc(it.deadline || '日期待核实')}}</span>
            ${{it.status && it.status !== 'new' ? `<span class="tag ok">${{esc(statusMap[it.status] || it.status)}}</span>` : ''}}
          </div>
          <h2>${{esc(it.title)}}</h2>
          <div class="inst">${{esc([it.institution, it.location, it.funding].filter(Boolean).join(' · '))}}</div>
          ${{it.summary ? `<p class="sum">${{esc(it.summary)}}</p>` : ''}}
          <div class="detail">
            <div class="dl-row"><b>申请条件</b>${{esc(it.eligibility || '见官网原文')}}</div>
            <div class="dl-row"><b>资助说明</b>${{esc(it.funding || '见官网原文')}}</div>
            <div class="dl-row"><b>信息来源</b>${{esc(it.platform)}}</div>
            ${{it.url ? `<a class="go" href="${{esc(it.url)}}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()">查看官网 ↗</a>` : ''}}
          </div>
        </article>
      `).join('');
    }}

    qEl.oninput = renderList;
    sortEl.onchange = renderList;
    renderCats();
    renderList();
  </script>
</body>
</html>
"""


def export_mobile_static_site(db: Session, out_dir: Path | None = None, *, limit: int = 200) -> dict[str, Any]:
    """Write sanitized mobile static site bundle (`index.html` + `snapshot.json`) to disk."""
    target = (out_dir or (DATA_DIR / "mobile-site")).resolve()
    target.mkdir(parents=True, exist_ok=True)
    snap = build_sanitized_mobile_snapshot(db, limit=limit)
    html_doc = render_standalone_mobile_html(snap)
    (target / "snapshot.json").write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    (target / "index.html").write_text(html_doc, encoding="utf-8")
    return {
        "out_dir": str(target),
        "index_html": str(target / "index.html"),
        "snapshot_json": str(target / "snapshot.json"),
        "count": snap["count"],
        "generated_at": snap["generated_at"],
    }
