"""Offline Ed25519 key generation, release manifest signing, and signature verification CLI.

Never commit private signing keys into Git. Keep the 32-byte seed in a secure offline
vault or CI secret (`OR_RELEASE_SIGNING_KEY`).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import secrets
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from opportunity_radar.updater import (
    MANIFEST_SCHEMA,
    canonical_manifest_bytes,
    ed25519_public_key,
    ed25519_sign,
    ed25519_verify,
    is_prerelease,
)


def sha256_file(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest().lower(), size


def cmd_keygen(args: argparse.Namespace) -> int:
    seed = secrets.token_bytes(32)
    pub = ed25519_public_key(seed)
    seed_b64 = base64.b64encode(seed).decode("ascii")
    pub_b64 = base64.b64encode(pub).decode("ascii")
    if args.private_out:
        out = Path(args.private_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(seed_b64 + "\n", encoding="utf-8")
        print(f"Private seed saved to {out} (KEEP SECRET, NEVER COMMIT)")
    else:
        print(f"PRIVATE_SEED_B64={seed_b64}")
    print(f"PUBLIC_KEY_B64={pub_b64}")
    return 0


def cmd_sign(args: argparse.Namespace) -> int:
    if args.key_file:
        seed_b64 = Path(args.key_file).read_text(encoding="utf-8").strip()
    elif args.key_env:
        seed_b64 = (os.environ.get(args.key_env) or "").strip()
        if not seed_b64:
            sys.exit(f"Environment variable {args.key_env} is empty or unset")
    else:
        seed_b64 = args.key_env_value.strip()
    seed = base64.b64decode(seed_b64, validate=True)
    pub = ed25519_public_key(seed)

    version = args.version.lstrip("v")
    tag = args.tag or f"v{version}"
    channel = args.channel or ("beta" if is_prerelease(version) else "stable")
    notes = Path(args.notes_file).read_text(encoding="utf-8").strip() if args.notes_file else ""
    assets: dict[str, dict[str, object]] = {}
    for spec in args.asset:
        platform_key, raw_path = spec.split("=", 1)
        path = Path(raw_path).resolve()
        if not path.is_file():
            sys.exit(f"Asset file not found: {path}")
        digest, size = sha256_file(path)
        assets[platform_key.strip()] = {
            "filename": path.name,
            "url": f"https://github.com/{args.repo}/releases/download/{tag}/{path.name}",
            "sha256": digest,
            "size": size,
        }
    manifest: dict[str, object] = {
        "schema": MANIFEST_SCHEMA,
        "version": version,
        "channel": channel,
        "published_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "min_compatible_version": args.min_compatible,
        "notes": notes,
        "assets": assets,
    }
    sig = ed25519_sign(seed, canonical_manifest_bytes(manifest))
    manifest["signature"] = base64.b64encode(sig).decode("ascii")

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Signed {out} for {version} ({channel}) with public key {base64.b64encode(pub).decode('ascii')}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    pub = base64.b64decode(args.public_key.strip(), validate=True)
    sig = base64.b64decode(str(manifest.get("signature") or "").strip(), validate=True)
    ok = ed25519_verify(pub, canonical_manifest_bytes(manifest), sig)
    if not ok:
        sys.exit("SIGNATURE VERIFICATION FAILED")
    print(f"SIGNATURE OK: version={manifest.get('version')} channel={manifest.get('channel')} assets={list((manifest.get('assets') or {}).keys())}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_kg = sub.add_parser("keygen", help="Generate a new Ed25519 release signing keypair")
    p_kg.add_argument("--private-out", help="Optional path to save base64 private seed")
    p_kg.set_defaults(func=cmd_keygen)

    p_sign = sub.add_parser("sign", help="Build and sign release-manifest.json")
    p_sign.add_argument("--version", required=True, help="Release version (e.g. 2.2.0-beta.1)")
    p_sign.add_argument("--tag", help="GitHub tag (defaults to v<version>)")
    p_sign.add_argument("--channel", choices=["stable", "beta"])
    p_sign.add_argument("--min-compatible", default="2.0.0")
    p_sign.add_argument("--repo", default="risingstarmier/opportunity-radar-oss")
    p_sign.add_argument("--notes-file", help="Markdown file with release notes")
    p_sign.add_argument(
        "--asset",
        action="append",
        required=True,
        help="Platform asset mapping: <platform-arch>=<path> (e.g. windows-x64=dist/OpportunityRadar-2.2.0-beta.1-x64.exe)",
    )
    group = p_sign.add_mutually_exclusive_group(required=True)
    group.add_argument("--key-file", help="Path to base64 32-byte Ed25519 private seed")
    group.add_argument(
        "--key-env",
        help="Environment variable name holding base64 32-byte Ed25519 private seed (recommended for CI)",
    )
    group.add_argument("--key-env-value", help="Base64 32-byte Ed25519 private seed string")
    p_sign.add_argument("-o", "--output", default="dist/release-manifest.json")
    p_sign.set_defaults(func=cmd_sign)

    p_ver = sub.add_parser("verify", help="Verify a signed release-manifest.json")
    p_ver.add_argument("manifest")
    p_ver.add_argument("--public-key", required=True, help="Base64 32-byte Ed25519 public key")
    p_ver.set_defaults(func=cmd_verify)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
