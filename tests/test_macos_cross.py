"""Cross-platform macOS & desktop card/headline/lock/Keychain regression tests."""

from __future__ import annotations

import base64
import secrets
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient

from opportunity_radar import card_facts, card_headlines, desktop_secrets, runtime
from opportunity_radar.native_host import WindowGate, acquire_instance_lock


def test_macos_and_linux_desktop_profile_paths(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("OR_NATIVE_HOST", "1")
    monkeypatch.setenv("OR_MACOS_APP_SUPPORT", str(tmp_path / "AppSupport"))
    mac = runtime.desktop_profile(platform_name="darwin")
    assert mac == tmp_path / "AppSupport" / "OpportunityRadarBeta"

    monkeypatch.delenv("OR_NATIVE_HOST", raising=False)
    mac_stable = runtime.desktop_profile(platform_name="darwin")
    assert mac_stable == tmp_path / "AppSupport" / "OpportunityRadar"

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    lin = runtime.desktop_profile(platform_name="linux")
    assert lin == tmp_path / "xdg" / "OpportunityRadar"


def test_macos_keychain_seal_unseal_and_tamper_detection():
    master = secrets.token_bytes(32)
    payload = {"provider": "deepseek", "api_key": "sk-test-secret-1234", "nested": [1, "中文"]}
    sealed = desktop_secrets.seal_with_key(payload, master)
    assert desktop_secrets.KEYCHAIN_MARKER in sealed
    assert "sk-test-secret-1234" not in str(sealed)
    assert desktop_secrets.unseal_with_key(sealed, master) == payload

    # Wrong key must fail authentication tag
    with pytest.raises(RuntimeError, match="钥匙串"):
        desktop_secrets.unseal_with_key(sealed, secrets.token_bytes(32))

    # 1-bit ciphertext tamper must fail authentication tag
    raw = bytearray(base64.b64decode(sealed[desktop_secrets.KEYCHAIN_MARKER]))
    raw[-1] ^= 0x01
    tampered = {desktop_secrets.KEYCHAIN_MARKER: base64.b64encode(bytes(raw)).decode("ascii")}
    with pytest.raises(RuntimeError, match="钥匙串"):
        desktop_secrets.unseal_with_key(tampered, master)


def test_macos_keychain_never_overwrites_on_locked_or_denied(monkeypatch):
    """Transient Keychain deny/lock (rc != 44) must never overwrite an existing master key."""
    import subprocess

    calls: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        calls.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 128, "", "User interaction is not allowed")

    monkeypatch.setattr(desktop_secrets.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="拒绝覆盖"):
        desktop_secrets._keychain_get_or_create_key()
    assert len(calls) == 1 and calls[0][1] == "find-generic-password"

    calls.clear()
    with pytest.raises(RuntimeError, match="无法读取"):
        desktop_secrets._keychain_get_key()
    assert len(calls) == 1 and calls[0][1] == "find-generic-password"


def test_cross_platform_instance_lock(tmp_path: Path):
    lock_file = tmp_path / "instance.lock"
    with (
        acquire_instance_lock(lock_file),
        pytest.raises(OSError),
        acquire_instance_lock(lock_file),
    ):
        pass
    # After release, re-acquiring must succeed cleanly.
    with acquire_instance_lock(lock_file):
        assert lock_file.exists()


def test_window_gate_update_endpoints_require_session_and_confirm(tmp_path: Path):
    async def core(scope, receive, send):
        await PlainTextResponse("ok")(scope, receive, send)

    gate = WindowGate(core, 18998, tmp_path)
    client = TestClient(gate, base_url="http://127.0.0.1:18998")
    # Unauthenticated blocked
    assert client.post("/api/v1/desktop/update/check", json={"channel": "stable"}).status_code == 403
    # Authenticate via one-time ticket
    assert client.get("/_open/" + gate.ticket).status_code == 200
    # Install without confirm=True rejected
    res = client.post("/api/v1/desktop/update/install", json={"filename": "OpportunityRadar-2.3.0-x64.exe"})
    assert res.status_code == 400
    # Invalid filename rejected
    res2 = client.post(
        "/api/v1/desktop/update/install", json={"filename": "../evil.exe", "confirm": True}
    )
    assert res2.status_code == 422


def test_hn_and_mlh_card_headlines_are_clean_and_localized():
    hn = SimpleNamespace(
        title='New comment by user in "Ask HN: Who is hiring? (December 2026)"',
        summary="Acme AI | Senior Backend Engineer (Postgres) | Remote | $190K",
        institution="Hacker News",
        location="Global",
        category="job",
        funding="",
        eligibility="",
        url="https://news.ycombinator.com/item?id=1",
        source=SimpleNamespace(slug="media-hn-whoishiring-rss"),
    )
    card = {"headline": "job", "headline_kind": "原文"}
    f = card_facts.facts(hn, "employment", {}, card)
    assert card["headline"] == "高级后端工程师"
    assert card["headline_kind"] == "关键词提炼"
    assert f["pay"] == "$190K"

    mlh = SimpleNamespace(
        title="Tampa , Florida Hackabull VII APR 25 - 26 Tampa, Florida, US In-Person",
        summary="",
        institution="MLH",
        location="Tampa, FL",
        category="competition",
        funding="",
        eligibility="",
        url="https://events.mlh.io/1",
        source=SimpleNamespace(slug="mlh-global-hackathons"),
    )
    card2 = {"headline": mlh.title, "headline_kind": "原文"}
    card_facts.facts(mlh, "employment", {}, card2)
    assert card2["headline"] == "Hackabull VII"

    # Research fallback refinement
    msr = SimpleNamespace(
        title="Microsoft Research (MSR) · Global Research Internships",
        institution="Microsoft Research",
        platform="Microsoft",
        category="summer_intern",
        subfield_label="",
    )
    out = card_headlines.headline(msr, msr.title, "原文", track="research")
    assert "微软研究院（MSR）" in out["headline"]

    # Dotted brand names like A.Team must never be mistranslated as A.团队
    from opportunity_radar.card_language import gloss

    assert "A.Team" in gloss("A.Team: Senior Independent AI Engineer")

    # Ensure Rust host uses cross-platform cfg guards (not Windows-only top-level import)
    rs = Path("src-tauri/src/main.rs").read_text(encoding="utf-8")
    assert '#[cfg(target_os = "macos")]' in rs
    assert '#[cfg(target_os = "windows")]' in rs
    assert "RunEvent::Reopen" in rs
    assert sys.platform in {"win32", "darwin", "linux"}
