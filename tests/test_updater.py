"""Tests for RFC 8032 Ed25519 verification, signed release manifests, and staged updates."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

import httpx
import pytest

from opportunity_radar import updater


# Official RFC 8032 Section 7.1 Test Vectors 1, 2, 3
@pytest.mark.parametrize(
    "seed_hex,pub_hex,msg_hex,sig_hex",
    [
        (
            "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
            "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
            "",
            (
                "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
                "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
            ),
        ),
        (
            "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
            "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
            "72",
            (
                "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
                "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"
            ),
        ),
        (
            "c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
            "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025",
            "af82",
            (
                "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac"
                "18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"
            ),
        ),
    ],
)
def test_rfc8032_ed25519_vectors(seed_hex: str, pub_hex: str, msg_hex: str, sig_hex: str):
    seed = bytes.fromhex(seed_hex)
    expected_pub = bytes.fromhex(pub_hex)
    msg = bytes.fromhex(msg_hex)
    expected_sig = bytes.fromhex(sig_hex)

    pub = updater.ed25519_public_key(seed)
    assert pub == expected_pub
    sig = updater.ed25519_sign(seed, msg)
    assert sig == expected_sig
    assert updater.ed25519_verify(pub, msg, sig) is True
    # Flip 1 bit in signature or message -> must reject
    bad_sig = bytes([sig[0] ^ 1]) + sig[1:]
    assert updater.ed25519_verify(pub, msg, bad_sig) is False
    assert updater.ed25519_verify(pub, msg + b"x", sig) is False


def _make_signed_manifest(
    seed: bytes,
    *,
    version: str = "2.3.0",
    channel: str = "stable",
    min_compatible: str = "2.0.0",
    platform_key: str = "windows-x64",
    filename: str = "OpportunityRadar-2.3.0-x64.exe",
    url: str = "https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.3.0/OpportunityRadar-2.3.0-x64.exe",
    payload: bytes = b"fake-signed-installer-payload",
) -> tuple[dict, str, bytes]:
    pub_b64 = base64.b64encode(updater.ed25519_public_key(seed)).decode("ascii")
    manifest: dict = {
        "schema": updater.MANIFEST_SCHEMA,
        "version": version,
        "channel": channel,
        "published_at": "2027-01-10T00:00:00Z",
        "min_compatible_version": min_compatible,
        "notes": "Signed release notes",
        "assets": {
            platform_key: {
                "filename": filename,
                "url": url,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size": len(payload),
            }
        },
    }
    sig = updater.ed25519_sign(seed, updater.canonical_manifest_bytes(manifest))
    manifest["signature"] = base64.b64encode(sig).decode("ascii")
    return manifest, pub_b64, payload


def test_verify_manifest_security_gates():
    seed = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
    manifest, pub_b64, _ = _make_signed_manifest(seed)

    # Valid stable upgrade passes
    ok = updater.verify_manifest(
        manifest,
        current_version="2.2.0-beta.1",
        channel="stable",
        platform_key="windows-x64",
        public_keys=[pub_b64],
    )
    assert ok["verified"] is True and ok["version"] == "2.3.0"

    # Tampered notes breaks signature
    tampered = {**manifest, "notes": "Injected notes"}
    with pytest.raises(updater.UpdateVerificationError, match="签名校验失败"):
        updater.verify_manifest(
            tampered, current_version="2.2.0-beta.1", channel="stable", platform_key="windows-x64", public_keys=[pub_b64]
        )

    # Beta manifest rejected on stable channel
    beta_m, _, _ = _make_signed_manifest(seed, version="2.3.0-beta.1", channel="beta")
    with pytest.raises(updater.UpdateVerificationError, match="稳定版频道"):
        updater.verify_manifest(
            beta_m, current_version="2.2.0-beta.1", channel="stable", platform_key="windows-x64", public_keys=[pub_b64]
        )
    assert updater.verify_manifest(
        beta_m, current_version="2.2.0-beta.1", channel="beta", platform_key="windows-x64", public_keys=[pub_b64]
    )["verified"]

    # Downgrade rejected
    with pytest.raises(updater.UpdateVerificationError, match="不高于当前版本"):
        updater.verify_manifest(
            manifest, current_version="2.3.0", channel="stable", platform_key="windows-x64", public_keys=[pub_b64]
        )

    # Non-HTTPS URL rejected even if signed
    http_m, _, _ = _make_signed_manifest(
        seed, url="http://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.3.0/OpportunityRadar-2.3.0-x64.exe"
    )
    with pytest.raises(updater.UpdateVerificationError, match="HTTPS"):
        updater.verify_manifest(
            http_m, current_version="2.2.0-beta.1", channel="stable", platform_key="windows-x64", public_keys=[pub_b64]
        )

    # Untrusted host rejected even if signed
    evil_m, _, _ = _make_signed_manifest(seed, url="https://evil.example.com/OpportunityRadar-2.3.0-x64.exe")
    with pytest.raises(updater.UpdateVerificationError, match="不受信任"):
        updater.verify_manifest(
            evil_m, current_version="2.2.0-beta.1", channel="stable", platform_key="windows-x64", public_keys=[pub_b64]
        )

    # Minimum compatible version enforced
    min_m, _, _ = _make_signed_manifest(seed, min_compatible="2.2.5")
    with pytest.raises(updater.UpdateVerificationError, match="低于最低直升级版本"):
        updater.verify_manifest(
            min_m, current_version="2.2.0-beta.1", channel="stable", platform_key="windows-x64", public_keys=[pub_b64]
        )


def test_download_verify_and_pre_upgrade_backup(tmp_path: Path):
    seed = bytes.fromhex("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb")
    payload = b"MZ-real-verified-installer-bytes" * 64
    manifest, pub_b64, _ = _make_signed_manifest(seed, payload=payload)

    # 1. Corrupted download must be rejected and temp file deleted
    bad_transport = httpx.MockTransport(lambda req: httpx.Response(200, content=b"X" * len(payload)))
    with httpx.Client(transport=bad_transport) as bad_client, pytest.raises(
        updater.UpdateVerificationError, match="SHA-256"
    ):
        updater.download_and_verify_update(
            manifest,
            staging_dir=tmp_path / "updates" / "staging",
            current_version="2.2.0-beta.1",
            channel="stable",
            platform_key="windows-x64",
            public_keys=[pub_b64],
            client=bad_client,
        )
    assert list((tmp_path / "updates" / "staging").glob("*")) == []

    # 2. Valid download succeeds and stages verified installer
    good_transport = httpx.MockTransport(lambda req: httpx.Response(200, content=payload))
    with httpx.Client(transport=good_transport) as good_client:
        dl = updater.download_and_verify_update(
            manifest,
            staging_dir=tmp_path / "updates" / "staging",
            current_version="2.2.0-beta.1",
            channel="stable",
            platform_key="windows-x64",
            public_keys=[pub_b64],
            client=good_client,
        )
    assert dl["ok"] is True and dl["size"] == len(payload)
    assert Path(dl["path"]).read_bytes() == payload

    # 3. Prepare launch creates verified backup & rollback metadata (launch=False for unit test)
    (tmp_path / "data").mkdir(parents=True)
    (tmp_path / "data" / "opportunity_radar.db").write_bytes(b"sqlite-test-bytes")
    (tmp_path / "source-packs").mkdir(parents=True)
    (tmp_path / "source-packs" / "custom.yaml").write_text("sources: []\n", encoding="utf-8")

    staged = updater.prepare_and_launch_staged_update(
        home_dir=tmp_path, filename=dl["filename"], launch=False
    )
    assert staged["ok"] is True and staged["backup"]
    bkp_dir = tmp_path / "upgrade-backups" / staged["backup"]
    assert (bkp_dir / "data" / "opportunity_radar.db").read_bytes() == b"sqlite-test-bytes"
    assert (bkp_dir / "source-packs" / "custom.yaml").read_text("utf-8") == "sources: []\n"
    meta = json.loads((tmp_path / "updates" / "last-upgrade.json").read_text("utf-8"))
    assert meta["to_version"] == "2.3.0" and meta["backup"] == staged["backup"]


def test_check_github_updates_handles_unsigned_and_signed():
    seed = bytes.fromhex("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7")
    manifest, pub_b64, _ = _make_signed_manifest(seed, version="2.4.0", platform_key="macos-arm64")

    def handler(request: httpx.Request) -> httpx.Response:
        if "api.github.com" in str(request.url):
            return httpx.Response(
                200,
                json=[
                    {"tag_name": "v2.5.0-beta.1", "draft": False, "prerelease": True, "assets": []},
                    {
                        "tag_name": "v2.4.0",
                        "draft": False,
                        "prerelease": False,
                        "body": "Release 2.4.0",
                        "assets": [
                            {
                                "name": "release-manifest.json",
                                "browser_download_url": "https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.4.0/release-manifest.json",
                            }
                        ],
                    },
                ],
            )
        return httpx.Response(200, json=manifest)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        # Stable ignores v2.5.0-beta.1 and verifies v2.4.0 manifest for macos-arm64
        res = updater.check_github_updates(
            channel="stable",
            current_version="2.2.0-beta.1",
            platform_key="macos-arm64",
            public_keys=[pub_b64],
            client=client,
        )
        assert res["has_update"] is True and res["latest_version"] == "2.4.0"
        assert res["verified"] is True and res["can_install"] is True

        # Beta selects v2.5.0-beta.1 which has no manifest -> degrades gracefully to manual
        res_beta = updater.check_github_updates(
            channel="beta",
            current_version="2.2.0-beta.1",
            platform_key="macos-arm64",
            public_keys=[pub_b64],
            client=client,
        )
        assert res_beta["has_update"] is True and res_beta["latest_version"] == "2.5.0-beta.1"
        assert res_beta["verified"] is False and res_beta["can_install"] is False
