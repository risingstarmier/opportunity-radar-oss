"""Exercise the distribution with a temporary profile, offline samples and synthetic keys."""

import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

import httpx

from opportunity_radar.desktop_secrets import MARKER, unseal


def exercise(tmp, exe):
    home = tmp / "OpportunityRadar"
    state = home / "running.json"
    data = home / "data"
    db = data / "opportunity_radar.db"
    env = dict(os.environ, LOCALAPPDATA=str(tmp), PATH=os.environ["SystemRoot"] + r"\System32")
    for key in list(env):
        if key.upper().startswith(("PYTHON", "OPPORTUNITY_RADAR_", "VIRTUAL_ENV")):
            del env[key]
    markers = [secrets.token_hex(19) for _ in range(5)]
    data.mkdir(parents=True)
    # Seed a real legacy row, including a legacy snapshot.
    with closing(sqlite3.connect(db)) as con:
        con.execute(
            "CREATE TABLE app_settings(key VARCHAR(64) PRIMARY KEY,value JSON NOT NULL,updated_at DATETIME NOT NULL)"
        )
        con.execute(
            "INSERT INTO app_settings VALUES ('legacy',?,CURRENT_TIMESTAMP)",
            (json.dumps({"test": markers[0]}),),
        )
        con.commit()
    (data / "backups").mkdir()
    (data / "backups/radar-20260101-120000-legacy.db").write_bytes(db.read_bytes())
    with socket.socket() as blocker:
        blocker.bind(("127.0.0.1", 0))
        blocker.listen()
        taken = blocker.getsockname()[1]

        def invoke(*args):
            return subprocess.Popen([exe, *args], env=env, cwd=tmp)

        # Stop a fresh profile as soon as the controller starts, before it is ready.
        early = invoke("--background", "--port", str(taken))
        deadline = time.monotonic() + 30
        while not (data / "logs/desktop.log").exists():
            assert early.poll() is None and time.monotonic() < deadline
            time.sleep(0.02)
        assert invoke("--stop").wait(15) == 0
        assert early.wait(30) == 0
        assert not state.exists()
        print("early shutdown OK", flush=True)
        for attempt in range(2):
            start = time.monotonic()
            process = invoke("--background", "--port", str(taken))
            try:
                while not state.exists():
                    if process.poll() is not None or time.monotonic() - start > 60:
                        raise RuntimeError((data / "logs/desktop.log").read_text())
                    time.sleep(0.1)
                info = json.loads(state.read_text())
                port = info["port"]
                assert port != taken and process.pid == info["pid"]
                print("ready", round(time.monotonic() - start, 2), "seconds", info, flush=True)
                with httpx.Client(
                    base_url=f"http://127.0.0.1:{port}/api/v1/", trust_env=False, timeout=15
                ) as client:

                    def call(path, body=None, method="PUT"):
                        res = (
                            client.get(path)
                            if body is None
                            else client.request(method, path, json=body)
                        )
                        assert res.status_code == 200, (path, res.status_code)
                        assert all(k not in res.text for k in markers)
                        return res.json()

                    assert call("health")["version"] == "2.2.0-beta.1"
                    assert len(call("source-packs")) >= 15
                    assert not call("mobile/network")["option_a_lan"]["ready"]
                    if attempt == 0:
                        other = [invoke("--background") for _ in range(3)]
                        assert all(p.wait(20) == 0 for p in other)
                        assert json.loads(state.read_text()) == info
                        assert call("demo/seed", {}, "POST")["inserted"] == 6
                        call("settings/llm", {"provider": "deepseek", "api_key": markers[1]})
                        call("settings/voice", {"provider": "openai", "api_key": markers[2]})
                        call("settings/notify", {"channel": "email", "smtp_password": markers[3]})
                        call(
                            "mobile/settings",
                            {"remote_mode": "pin_required", "pin": markers[4][:12]},
                        )
                        snap = call("system/backup", {"tag": "test"}, "POST")
                        assert snap["ok"]
                        call("settings/llm", {"clear_api_key": True})
                        assert not call("settings")["llm"]["has_api_key"]
                        assert call("system/restore", {"filename": snap["filename"]}, "POST")["ok"]
                    settings = call("settings")
                    assert (
                        settings["llm"]["has_api_key"] and settings["notify"]["has_smtp_password"]
                    )
                    assert "demo-showcase" in json.dumps(call("sources"))
                    call("recipe/export")
                    call("mobile/snapshot.json")
                    assert (
                        client.get("briefing", headers={"Host": "phone.local"}).status_code == 401
                    )
                    print("settings, backup, export, access checks OK", flush=True)
                    if sys.argv[2:] and attempt == 0:
                        from playwright.sync_api import sync_playwright

                        with sync_playwright() as pw:
                            browser = pw.chromium.launch(channel="chrome")
                            page = browser.new_page(viewport={"width": 1400, "height": 930})
                            errors = []
                            page.on("pageerror", errors.append)
                            for mode, title in [("research", "科研机会"), ("jobs", "就业机会")]:
                                page.goto(
                                    f"http://127.0.0.1:{port}/?mode={mode}",
                                    wait_until="networkidle",
                                )
                                page.locator("h1").get_by_text(title, exact=True).or_(
                                    page.get_by_role("heading", name=title, exact=True)
                                ).first.wait_for(timeout=5000)
                                page.screenshot(path=Path(sys.argv[2]) / (mode + "-exe.png"))
                            browser.close()
                            assert not errors
                            print("Chrome: both boards OK")
                    usage = subprocess.check_output(
                        [
                            "powershell.exe",
                            "-NoProfile",
                            "-Command",
                            f"$p=Get-Process -Id {process.pid}; $p.WorkingSet64; (Get-NetTCPConnection -State Listen -OwningProcess $p.Id).LocalAddress",
                        ],
                        text=True,
                    ).split()
                    assert usage[1:] == ["127.0.0.1"], usage
                    print("Working set MiB", round(int(usage[0]) / 1048576, 1), usage[1:])
            finally:
                if process.poll() is None:
                    assert invoke("--stop").wait(20) == 0
                    assert process.wait(25) == 0
            assert not state.exists()
            with socket.socket() as probe:
                assert probe.connect_ex(("127.0.0.1", port)) != 0
            for name in [db, *data.glob("backups/*.db")]:
                with closing(sqlite3.connect(name)) as con:
                    rows = [
                        json.loads(raw) for (raw,) in con.execute("SELECT value FROM app_settings")
                    ]
                    assert all(MARKER in r for r in rows)
                    plain = json.dumps([unseal(r) for r in rows])
                    assert markers[0] in plain
                    if name == db:
                        assert all(k in plain for k in markers[:4])
            for path in home.rglob("*"):
                if path.is_file():
                    raw = path.read_bytes()
                    assert all(k.encode() not in raw for k in markers[:4] + [markers[4][:12]]), (
                        path.name
                    )
            print("stop, restart boundary and DPAPI scan OK", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="雷达 EXE ") as folder:
        exercise(Path(folder), Path(sys.argv[1]).resolve())
