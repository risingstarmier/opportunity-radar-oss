"""Windows-only integration coverage, no LAN exposure or external accounts."""

import json
import sqlite3
import sys
from contextlib import closing

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI and sockets")


def test_protection_failure_rolls_back(tmp_path):
    from opportunity_radar.desktop_secrets import MARKER, protect_existing

    path = tmp_path / "legacy.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE app_settings(key TEXT, value TEXT)")
        db.executemany(
            "INSERT INTO app_settings VALUES (?,?)",
            [
                ("llm", '{"api_key":"dummy"}'),
                ("bad", json.dumps({MARKER: "broken"})),
            ],
        )
        db.commit()
        with pytest.raises((ValueError, RuntimeError)):
            protect_existing(path)
        assert (
            db.execute("SELECT value FROM app_settings WHERE key='llm'").fetchone()[0]
            == '{"api_key":"dummy"}'
        )


def test_secondary_listener_revocation(tmp_path):
    import os
    import subprocess

    code = """
import os, time
import httpx
from opportunity_radar.api.main import app
from opportunity_radar.desktop import Worker, bind, pin_enabled, revoke_mobile
from opportunity_radar.db import init_db, SessionLocal
from opportunity_radar.mobile_access import update_mobile_settings, get_mobile_network_bundle
init_db()
assert not pin_enabled()
with SessionLocal() as db:
    update_mobile_settings(db, {"remote_mode":"pin_required","pin":"123456"})
assert pin_enabled()
sock=bind("127.0.0.2",0)
port=sock.getsockname()[1]
worker=Worker(app,sock,local=False)
try:
    for _ in range(100):
        if worker.server.started: break
        time.sleep(.05)
    assert worker.server.started
    with httpx.Client(base_url=f"http://127.0.0.2:{port}/api/v1/",trust_env=False) as c:
        assert c.get("briefing").status_code==401
        with SessionLocal() as db:
            os.environ["OPPORTUNITY_RADAR_DESKTOP_LAN"]="127.0.0.2"
            url=get_mobile_network_bundle(db,port=port,issue_ticket=True)["option_a_lan"]["scan_url"]
        assert c.post("mobile/unlock",json={"ticket":url.split("pair=")[1]}).status_code==200
        assert c.get("briefing").status_code==200
        assert c.get("settings").status_code==403
        revoke_mobile()
        assert c.get("briefing").status_code==401
finally:
    worker.stop()
assert not worker.thread.is_alive()
"""
    env = dict(os.environ, OPPORTUNITY_RADAR_DESKTOP_HOME=str(tmp_path), PYTHONUTF8="1")
    subprocess.run([sys.executable, "-c", code], env=env, check=True, timeout=30)


def test_window_activates_only_after_health(tmp_path, monkeypatch):
    from unittest.mock import Mock

    from opportunity_radar import desktop

    panel = desktop.Controller.__new__(desktop.Controller)
    panel.home = tmp_path
    panel.root = Mock()
    panel.worker = Mock()
    panel.status = Mock()
    panel.open_btn = Mock()
    panel.switch = Mock()
    panel.addresses = Mock()
    panel.port = 8010
    panel.url = "http://127.0.0.1:8010/"
    panel.lan = None
    panel.ready = panel.closing = panel.background = False
    panel.deadline = float("inf")
    browser = Mock(return_value=True)
    monkeypatch.setattr(desktop.webbrowser, "open", browser)
    monkeypatch.setattr(desktop, "health", Mock(side_effect=[False, True]))
    panel.poll()
    browser.assert_not_called()
    panel.poll()
    browser.assert_called_once_with(panel.url)
    (tmp_path / "open.request").touch()
    panel.poll()
    panel.poll()
    assert browser.call_count == 2
    assert panel.root.deiconify.call_count == 2
