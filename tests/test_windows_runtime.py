import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from opportunity_radar import runtime


def test_private_addresses_only():
    assert runtime.private_ipv4("192.168.1.23") == "192.168.1.23"
    for bad in ["::", "0.0.0.0", "203.0.113.9", "127.0.0.1", "example.org", "172.32.0.1"]:
        with pytest.raises(ValueError):
            runtime.private_ipv4(bad)


def test_windows_profile(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert runtime.windows_profile() == tmp_path / "OpportunityRadar"
    monkeypatch.delenv("LOCALAPPDATA")
    with pytest.raises(RuntimeError):
        runtime.windows_profile()
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    assert not runtime.is_wsl()


def test_first_run_and_upgrade(tmp_path):
    sources = tmp_path / "app" / "config" / "source-packs"
    sources.mkdir(parents=True)
    profile = tmp_path / "测试 数据"
    with pytest.raises(RuntimeError):
        runtime.prepare_packs(tmp_path / "app", profile)
    for name in ["one.yaml", "two.yaml"]:
        (sources / name).write_text("original")
    dest = runtime.prepare_packs(tmp_path / "app", profile)
    (dest / "one.yaml").write_text("edited")
    (dest / "two.yaml").unlink()
    (dest / "custom.yaml").write_text("custom")
    (sources / "one.yaml").write_text("update")
    runtime.prepare_packs(tmp_path / "app", profile)
    assert (dest / "one.yaml").read_text() == "edited"
    assert (dest / "custom.yaml").read_text() == "custom"
    assert not (dest / "two.yaml").exists()


def test_desktop_isolation(tmp_path):
    home = tmp_path / "Windows 用户"
    env = dict(
        os.environ,
        OPPORTUNITY_RADAR_DESKTOP_HOME=str(home),
        OPPORTUNITY_RADAR_ROOT=str(Path(__file__).resolve().parents[1]),
        OPPORTUNITY_RADAR_DESKTOP_LAN="",
        PYTHONUTF8="1",
    )
    code = """
import json
from opportunity_radar.db import init_db, SessionLocal
from opportunity_radar.mobile_access import get_mobile_network_bundle
from opportunity_radar.system_health import _sqlite_db_path
init_db()
with SessionLocal() as db:
    info = get_mobile_network_bundle(db, issue_ticket=True)
    assert info["settings"]["remote_mode"] == "local_only"
    assert not info["paired_ticket_active"]
    assert not info["option_a_lan"]["ready"]
    assert not info["option_a_lan"]["scan_url"]
    print(json.dumps(str(_sqlite_db_path())))
"""
    out = subprocess.check_output([sys.executable, "-c", code], env=env)
    path = home / "data" / "opportunity_radar.db"
    assert Path(json.loads(out.splitlines()[-1])) == path
    assert path.is_file()
    assert list((home / "source-packs").glob("*.yaml"))
