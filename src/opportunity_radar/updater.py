"""Cryptographically verified desktop update protocol (RFC 8032 Ed25519 + SHA-256).

Security invariants:
1. Only HTTPS URLs on trusted GitHub release hosts are accepted.
2. Stable channel strictly ignores prereleases; downgrades are blocked.
3. Automated download & install launch require a valid Ed25519 signature over the
   canonical release manifest AND a streaming SHA-256 + byte-size match.
4. Before handing off to any verified installer, a SHA-256-verified backup of the
   user profile is created and recorded for rollback.
5. Unsigned or unverified releases degrade safely to manual GitHub inspection.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from . import __version__

REPO = "risingstarmier/opportunity-radar-oss"
MANIFEST_SCHEMA = "or-release-v1"
MANIFEST_FILENAME = "release-manifest.json"
MAX_INSTALLER_BYTES = 512 * 1024 * 1024  # 512 MiB hard ceiling
TRUSTED_HOSTS = frozenset(
    {
        "github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
        "github-releases.githubusercontent.com",
    }
)
SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,127}\.(?:exe|dmg|pkg|zip)$")
SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?$")

# Embedded Ed25519 release public keys (base64-encoded 32-byte keys).
# Maintainers generate the private key offline (`scripts/release/sign_manifest.py keygen`),
# store the private key exclusively in GitHub Actions Secret `OR_RELEASE_SIGNING_KEY`,
# and register the corresponding 32-byte public key here before publishing signed builds.
TRUSTED_RELEASE_PUBLIC_KEYS: tuple[str, ...] = ()


class UpdateVerificationError(ValueError):
    """Raised when a manifest, signature, URL, version, or downloaded installer fails verification."""


# ---------------------------------------------------------------------------
# Pure-Python RFC 8032 Ed25519 (zero external crypto dependencies)
# ---------------------------------------------------------------------------

_P = (1 << 255) - 19
_L = (1 << 252) + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _P - 2, _P)) % _P
_I = pow(2, (_P - 1) // 4, _P)


def _ed_recover_x(y: int, sign: int) -> int | None:
    if y >= _P:
        return None
    x2 = ((y * y - 1) * pow(_D * y * y + 1, _P - 2, _P)) % _P
    if x2 == 0:
        return 0 if sign == 0 else None
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = (x * _I) % _P
    if (x * x - x2) % _P != 0:
        return None
    if (x & 1) != sign:
        x = _P - x
    return x


_BY = (4 * pow(5, _P - 2, _P)) % _P
_BX = _ed_recover_x(_BY, 0)
assert _BX is not None
_BASE = (_BX, _BY, 1, (_BX * _BY) % _P)
_NEUTRAL = (0, 1, 1, 0)


def _ed_add(p1: tuple[int, int, int, int], p2: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    x1, y1, z1, t1 = p1
    x2, y2, z2, t2 = p2
    a = ((y1 - x1) * (y2 - x2)) % _P
    b = ((y1 + x1) * (y2 + x2)) % _P
    c = (2 * _D * t1 * t2) % _P
    d = (2 * z1 * z2) % _P
    e = (b - a) % _P
    f = (d - c) % _P
    g = (d + c) % _P
    h = (b + a) % _P
    return ((e * f) % _P, (g * h) % _P, (f * g) % _P, (e * h) % _P)


def _ed_scalarmult(point: tuple[int, int, int, int], scalar: int) -> tuple[int, int, int, int]:
    acc = _NEUTRAL
    cur = point
    k = scalar
    while k > 0:
        if k & 1:
            acc = _ed_add(acc, cur)
        cur = _ed_add(cur, cur)
        k >>= 1
    return acc


def _ed_encode_point(point: tuple[int, int, int, int]) -> bytes:
    x, y, z, _ = point
    zi = pow(z, _P - 2, _P)
    x = (x * zi) % _P
    y = (y * zi) % _P
    bits = y | ((x & 1) << 255)
    return bits.to_bytes(32, "little")


def _ed_decode_point(raw: bytes) -> tuple[int, int, int, int] | None:
    if len(raw) != 32:
        return None
    bits = int.from_bytes(raw, "little")
    y = bits & ((1 << 255) - 1)
    sign = bits >> 255
    x = _ed_recover_x(y, sign)
    if x is None:
        return None
    return (x, y, 1, (x * y) % _P)


def _ed_point_equal(p1: tuple[int, int, int, int], p2: tuple[int, int, int, int]) -> bool:
    x1, y1, z1, _ = p1
    x2, y2, z2, _ = p2
    return (x1 * z2 - x2 * z1) % _P == 0 and (y1 * z2 - y2 * z1) % _P == 0


def _ed_expand_seed(seed: bytes) -> tuple[int, bytes]:
    if len(seed) != 32:
        raise ValueError("Ed25519 private seed must be 32 bytes")
    h = hashlib.sha512(seed).digest()
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def ed25519_public_key(seed: bytes) -> bytes:
    """Derive 32-byte Ed25519 public key from a 32-byte private seed (RFC 8032)."""
    a, _ = _ed_expand_seed(seed)
    return _ed_encode_point(_ed_scalarmult(_BASE, a))


def ed25519_sign(seed: bytes, message: bytes) -> bytes:
    """Produce a 64-byte RFC 8032 Ed25519 signature."""
    a, prefix = _ed_expand_seed(seed)
    pub = _ed_encode_point(_ed_scalarmult(_BASE, a))
    r = int.from_bytes(hashlib.sha512(prefix + message).digest(), "little") % _L
    r_enc = _ed_encode_point(_ed_scalarmult(_BASE, r))
    k = int.from_bytes(hashlib.sha512(r_enc + pub + message).digest(), "little") % _L
    s = (r + k * a) % _L
    return r_enc + s.to_bytes(32, "little")


def ed25519_verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """Verify a 64-byte RFC 8032 Ed25519 signature against a 32-byte public key."""
    if len(public_key) != 32 or len(signature) != 64:
        return False
    a_pt = _ed_decode_point(public_key)
    r_pt = _ed_decode_point(signature[:32])
    if a_pt is None or r_pt is None:
        return False
    s = int.from_bytes(signature[32:], "little")
    if s >= _L:
        return False
    k = int.from_bytes(hashlib.sha512(signature[:32] + public_key + message).digest(), "little") % _L
    lhs = _ed_scalarmult(_BASE, s)
    rhs = _ed_add(r_pt, _ed_scalarmult(a_pt, k))
    return _ed_point_equal(lhs, rhs)


# ---------------------------------------------------------------------------
# SemVer, Platform & Manifest Verification
# ---------------------------------------------------------------------------


def parse_semver(version: str) -> tuple[int, int, int, int] | None:
    m = SEMVER_RE.match((version or "").strip())
    if not m:
        return None
    major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3))
    beta = int(m.group(4)) if m.group(4) is not None else 10**9
    return (major, minor, patch, beta)


def is_prerelease(version: str) -> bool:
    parsed = parse_semver(version)
    return bool(parsed and parsed[3] < 10**9)


def is_newer(candidate: str, current: str) -> bool:
    a, b = parse_semver(candidate), parse_semver(current)
    return bool(a and b and a > b)


def is_at_least(current: str, minimum: str) -> bool:
    a, b = parse_semver(current), parse_semver(minimum)
    return bool(a and b and a >= b)


def current_platform_key() -> str:
    machine = platform.machine().lower()
    is_arm = machine in {"arm64", "aarch64"}
    if sys.platform == "win32":
        return "windows-arm64" if is_arm else "windows-x64"
    if sys.platform == "darwin":
        return "macos-arm64" if is_arm else "macos-x64"
    return "linux-arm64" if is_arm else "linux-x64"


def canonical_manifest_bytes(manifest: dict[str, Any]) -> bytes:
    unsigned = {k: v for k, v in manifest.items() if k != "signature"}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def configured_public_keys(override: tuple[str, ...] | list[str] | None = None) -> list[bytes]:
    raw_keys: list[str] = []
    if override is not None:
        raw_keys.extend(override)
    else:
        raw_keys.extend(TRUSTED_RELEASE_PUBLIC_KEYS)
        env_key = os.getenv("OPPORTUNITY_RADAR_UPDATE_PUBKEY", "").strip()
        if env_key:
            raw_keys.extend(k.strip() for k in env_key.split(",") if k.strip())
    decoded: list[bytes] = []
    for k in raw_keys:
        try:
            b = base64.b64decode(k, validate=True)
            if len(b) == 32:
                decoded.append(b)
        except ValueError:
            continue
    return decoded


def validate_https_asset_url(url: str) -> str:
    parts = urlsplit((url or "").strip())
    if parts.scheme != "https":
        raise UpdateVerificationError("更新地址必须使用 HTTPS 协议。")
    host = (parts.hostname or "").lower()
    if host not in TRUSTED_HOSTS:
        raise UpdateVerificationError(f"不受信任的更新域名：{host or '空'}")
    if parts.username or parts.password:
        raise UpdateVerificationError("更新地址不允许包含凭据。")
    return url.strip()


def verify_manifest(
    manifest: dict[str, Any],
    *,
    current_version: str = __version__,
    channel: str = "stable",
    platform_key: str | None = None,
    public_keys: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Validate schema, Ed25519 signature, channel rules, SemVer compatibility, and platform asset."""
    if not isinstance(manifest, dict):
        raise UpdateVerificationError("发布清单格式无效。")
    if manifest.get("schema") != MANIFEST_SCHEMA:
        raise UpdateVerificationError(f"不支持的发布清单版本：{manifest.get('schema')}")
    version = str(manifest.get("version") or "").strip().lstrip("v")
    if not parse_semver(version):
        raise UpdateVerificationError(f"发布清单版本号无效：{version}")
    if channel not in {"stable", "beta"}:
        raise UpdateVerificationError("更新频道必须为 stable 或 beta。")
    if channel == "stable" and (is_prerelease(version) or manifest.get("channel") == "beta"):
        raise UpdateVerificationError("稳定版频道已拒绝测试版（Beta）清单。")
    if not is_newer(version, current_version):
        raise UpdateVerificationError(f"目标版本 {version} 不高于当前版本 {current_version}。")
    min_ver = str(manifest.get("min_compatible_version") or "").strip()
    if min_ver and not is_at_least(current_version, min_ver):
        raise UpdateVerificationError(
            f"当前版本 {current_version} 低于最低直升级版本 {min_ver}，请先查看发布页手动升级指引。"
        )

    keys = configured_public_keys(public_keys)
    if not keys:
        raise UpdateVerificationError("尚未配置可信发布公钥，仅允许前往 GitHub 手动核对下载。")
    sig_b64 = str(manifest.get("signature") or "").strip()
    try:
        sig = base64.b64decode(sig_b64, validate=True)
    except ValueError as exc:
        raise UpdateVerificationError("发布清单签名编码无效。") from exc
    payload = canonical_manifest_bytes(manifest)
    if not any(ed25519_verify(pub, payload, sig) for pub in keys):
        raise UpdateVerificationError("发布清单 Ed25519 签名校验失败，已拒绝此更新包。")

    pkey = platform_key or current_platform_key()
    assets = manifest.get("assets")
    if not isinstance(assets, dict) or pkey not in assets:
        raise UpdateVerificationError(f"当前平台（{pkey}）暂无对应安装包。")
    asset = assets[pkey]
    if not isinstance(asset, dict):
        raise UpdateVerificationError("平台资产字段无效。")
    filename = str(asset.get("filename") or "").strip()
    if not SAFE_FILENAME_RE.fullmatch(filename):
        raise UpdateVerificationError(f"安装包文件名不合规：{filename}")
    url = validate_https_asset_url(str(asset.get("url") or ""))
    digest = str(asset.get("sha256") or "").strip().lower()
    if not SHA256_HEX_RE.fullmatch(digest):
        raise UpdateVerificationError("安装包 SHA-256 摘要格式无效。")
    size = int(asset.get("size") or 0)
    if size <= 0 or size > MAX_INSTALLER_BYTES:
        raise UpdateVerificationError("安装包体积超出安全限制。")

    return {
        "version": version,
        "channel": str(manifest.get("channel") or ("beta" if is_prerelease(version) else "stable")),
        "published_at": str(manifest.get("published_at") or ""),
        "notes": str(manifest.get("notes") or "")[:4000],
        "min_compatible_version": min_ver,
        "platform": pkey,
        "asset": {
            "filename": filename,
            "url": url,
            "sha256": digest,
            "size": size,
        },
        "verified": True,
    }


def check_github_updates(
    *,
    channel: str = "stable",
    current_version: str = __version__,
    platform_key: str | None = None,
    public_keys: list[str] | tuple[str, ...] | None = None,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Query GitHub Releases, select the highest matching SemVer, and verify signed manifest if present."""
    if channel not in {"stable", "beta"}:
        channel = "stable"
    pkey = platform_key or current_platform_key()
    own_client = client is None
    http = client or httpx.Client(timeout=12.0, follow_redirects=True, trust_env=False)
    try:
        resp = http.get(
            f"https://api.github.com/repos/{REPO}/releases?per_page=30",
            headers={"Accept": "application/vnd.github+json", "User-Agent": f"OpportunityRadar/{current_version}"},
        )
        resp.raise_for_status()
        releases = resp.json()
        best: dict[str, Any] | None = None
        best_ver = current_version
        for rel in releases:
            if not isinstance(rel, dict) or rel.get("draft"):
                continue
            tag = str(rel.get("tag_name") or "").strip()
            if channel == "stable" and (rel.get("prerelease") or is_prerelease(tag)):
                continue
            if is_newer(tag, best_ver):
                best = rel
                best_ver = tag

        if best is None:
            return {
                "ok": True,
                "has_update": False,
                "current_version": current_version,
                "channel": channel,
                "platform": pkey,
                "verified": False,
                "can_install": False,
                "release_url": f"https://github.com/{REPO}/releases",
                "message": "当前已是此频道最新版本。",
            }

        tag = str(best.get("tag_name") or "").strip()
        release_url = f"https://github.com/{REPO}/releases/tag/{tag}"
        notes = str(best.get("body") or "")[:3000]
        manifest_asset = next(
            (a for a in (best.get("assets") or []) if isinstance(a, dict) and a.get("name") == MANIFEST_FILENAME),
            None,
        )
        if not manifest_asset:
            return {
                "ok": True,
                "has_update": True,
                "current_version": current_version,
                "latest_version": tag.lstrip("v"),
                "tag": tag,
                "channel": channel,
                "platform": pkey,
                "verified": False,
                "can_install": False,
                "release_url": release_url,
                "notes": notes,
                "message": f"发现新版本 {tag}（未附带签名更新清单，请前往 GitHub 手动核对下载）。",
            }

        m_url = validate_https_asset_url(str(manifest_asset.get("browser_download_url") or ""))
        m_resp = http.get(m_url, headers={"User-Agent": f"OpportunityRadar/{current_version}"})
        m_resp.raise_for_status()
        raw_manifest = m_resp.json()
        try:
            verified = verify_manifest(
                raw_manifest,
                current_version=current_version,
                channel=channel,
                platform_key=pkey,
                public_keys=public_keys,
            )
            return {
                "ok": True,
                "has_update": True,
                "current_version": current_version,
                "latest_version": verified["version"],
                "tag": tag,
                "channel": channel,
                "platform": pkey,
                "verified": True,
                "can_install": True,
                "release_url": release_url,
                "notes": verified["notes"] or notes,
                "asset": verified["asset"],
                "manifest": raw_manifest,
                "message": f"发现已签名验证的新版本 {verified['version']}，可安全下载并校验安装。",
            }
        except UpdateVerificationError as exc:
            return {
                "ok": True,
                "has_update": True,
                "current_version": current_version,
                "latest_version": tag.lstrip("v"),
                "tag": tag,
                "channel": channel,
                "platform": pkey,
                "verified": False,
                "can_install": False,
                "release_url": release_url,
                "notes": notes,
                "verification_error": str(exc),
                "message": f"发现版本 {tag}，但自动更新校验未通过：{exc}",
            }
    finally:
        if own_client:
            http.close()


def download_and_verify_update(
    manifest: dict[str, Any],
    *,
    staging_dir: Path,
    current_version: str = __version__,
    channel: str = "stable",
    platform_key: str | None = None,
    public_keys: list[str] | tuple[str, ...] | None = None,
    client: httpx.Client | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """Re-verify signed manifest, stream-download installer, verify SHA-256 & size, and stage cleanly."""
    verified = verify_manifest(
        manifest,
        current_version=current_version,
        channel=channel,
        platform_key=platform_key,
        public_keys=public_keys,
    )
    asset = verified["asset"]
    staging_dir.mkdir(parents=True, exist_ok=True)
    part_path = staging_dir / (asset["filename"] + ".part")
    final_path = staging_dir / asset["filename"]
    part_path.unlink(missing_ok=True)

    own_client = client is None
    http = client or httpx.Client(timeout=120.0, follow_redirects=True, trust_env=False)
    hasher = hashlib.sha256()
    downloaded = 0
    try:
        with http.stream(
            "GET",
            asset["url"],
            headers={"User-Agent": f"OpportunityRadar/{current_version}"},
        ) as resp:
            resp.raise_for_status()
            # Re-check final redirected URL host as well!
            validate_https_asset_url(str(resp.url))
            with part_path.open("wb") as out:
                for chunk in resp.iter_bytes(chunk_size=65536):
                    downloaded += len(chunk)
                    if downloaded > asset["size"] or downloaded > MAX_INSTALLER_BYTES:
                        raise UpdateVerificationError("下载文件体积超过清单声明，已中止并删除。")
                    hasher.update(chunk)
                    out.write(chunk)
                    if progress_cb:
                        progress_cb(downloaded, asset["size"])
        if downloaded != asset["size"]:
            raise UpdateVerificationError(
                f"下载不完整（实际 {downloaded} 字节，预期 {asset['size']} 字节），已丢弃。"
            )
        actual_sha = hasher.hexdigest().lower()
        if actual_sha != asset["sha256"]:
            raise UpdateVerificationError("安装包 SHA-256 校验不匹配，文件已损坏或被篡改，已丢弃。")
        os.replace(part_path, final_path)
        meta_path = staging_dir / (asset["filename"] + ".verified.json")
        meta_path.write_text(
            json.dumps(
                {
                    "version": verified["version"],
                    "channel": verified["channel"],
                    "platform": verified["platform"],
                    "filename": asset["filename"],
                    "sha256": actual_sha,
                    "size": downloaded,
                    "downloaded_at": datetime.now(UTC).isoformat(),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return {
            "ok": True,
            "path": str(final_path),
            "filename": asset["filename"],
            "version": verified["version"],
            "sha256": actual_sha,
            "size": downloaded,
        }
    except Exception:
        part_path.unlink(missing_ok=True)
        raise
    finally:
        if own_client:
            http.close()


def prepare_and_launch_staged_update(
    *,
    home_dir: Path,
    filename: str,
    launch: bool = True,
) -> dict[str, Any]:
    """Re-verify staged installer SHA-256, create verified profile backup, record rollback metadata, and launch."""
    if not SAFE_FILENAME_RE.fullmatch(filename):
        raise UpdateVerificationError("无效的安装包文件名。")
    staging = home_dir / "updates" / "staging"
    installer = staging / filename
    meta_path = staging / (filename + ".verified.json")
    if not installer.is_file() or not meta_path.is_file():
        raise UpdateVerificationError("未找到已校验的更新包，请先重新下载校验。")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    expected_sha = str(meta.get("sha256") or "").lower()
    h = hashlib.sha256()
    with installer.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest().lower() != expected_sha:
        installer.unlink(missing_ok=True)
        meta_path.unlink(missing_ok=True)
        raise UpdateVerificationError("暂存安装包二次校验失败，已拒绝启动安装。")

    # Flush SQLite WAL (best-effort) before taking a SHA-256 verified profile backup.
    db_file = home_dir / "data" / "opportunity_radar.db"
    if db_file.is_file():
        import sqlite3

        try:
            with sqlite3.connect(str(db_file), timeout=10) as con:
                con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass

    from .maintenance import backup as create_verified_backup

    backups_dir = home_dir / "upgrade-backups"
    before = {p.name for p in backups_dir.iterdir()} if backups_dir.is_dir() else set()
    create_verified_backup(home_dir)
    after = sorted(p.name for p in backups_dir.iterdir()) if backups_dir.is_dir() else []
    created = [name for name in after if name not in before]
    backup_name = created[-1] if created else ""

    record = {
        "from_version": __version__,
        "to_version": str(meta.get("version") or ""),
        "filename": filename,
        "sha256": expected_sha,
        "backup": backup_name,
        "launched_at": datetime.now(UTC).isoformat(),
    }
    (home_dir / "updates" / "last-upgrade.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    if launch:
        if sys.platform == "win32":
            subprocess.Popen([str(installer)], close_fds=True)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(installer)], close_fds=True)
        else:
            raise UpdateVerificationError("当前平台不支持直接启动桌面安装器，请手动安装。")
    return {"ok": True, **record}
