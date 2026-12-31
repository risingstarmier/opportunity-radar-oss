"""Run on Windows with a built frontend, Playwright and Chrome. Only uses test data."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright


def check(directory: Path, output: Path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def api(path, data=None):
        with opener.open(url + "/api/v1/" + path, data=data, timeout=5) as response:
            return json.load(response)

    env = dict(os.environ, LOCALAPPDATA=str(directory), PYTHONUTF8="1")
    command = [sys.executable, "-m", "opportunity_radar.windows_native", "--port", str(port)]
    for attempt in range(2):
        proc = subprocess.Popen(command, env=env, cwd=directory)
        try:
            for _ in range(80):
                if proc.poll() is not None:
                    raise RuntimeError("Startup failed")
                try:
                    assert api("health")["status"] == "ok"
                    break
                except OSError:
                    time.sleep(0.2)
            else:
                raise TimeoutError("Health check failed")
            addresses = subprocess.check_output(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-Command",
                    f"(Get-NetTCPConnection -LocalPort {port} -State Listen).LocalAddress",
                ],
                text=True,
            ).split()
            assert addresses == ["127.0.0.1"], addresses
            print("listener", addresses, "health", api("health"))
            mobile = api("mobile/network")
            assert mobile["settings"]["remote_mode"] == "local_only"
            assert not mobile["option_a_lan"]["qr_svg"]
            assert mobile["environment"]["port"] == port
            assert len(api("source-packs")) >= 15
            if attempt:
                assert "demo-showcase" in json.dumps(api("sources"))
                print("Restart retained demo source")
                continue
            assert (directory / "OpportunityRadar/data/opportunity_radar.db").is_file()
            print("Seed", api("demo/seed", b""))
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True)
                page = browser.new_page(viewport={"width": 1440, "height": 960})
                errors = []
                page.on("pageerror", errors.append)
                for mode, title in [
                    ("research", "科研机会"),
                    ("jobs", "就业机会"),
                    ("jobs&tab=sources", "来源"),
                ]:
                    page.goto(url + "/?mode=" + mode, wait_until="networkidle")
                    page.get_by_text(title, exact=True).filter(visible=True).first.wait_for(
                        timeout=5000
                    )
                    if title == "来源":
                        assert "初始组合" in page.locator("body").inner_text(), page.locator(
                            "body"
                        ).inner_text()[:220]
                    print(title, "rendered")
                    page.screenshot(path=output / (mode.split("&")[-1] + ".png"))
                browser.close()
                assert not errors, errors
        finally:
            # The Windows venv redirector may own a separate Python worker.
            if proc.poll() is None:
                subprocess.run(
                    ["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    check=True,
                )
            proc.wait(timeout=10)
        with socket.socket() as probe:
            probe.settimeout(1)
            assert probe.connect_ex(("127.0.0.1", port)) != 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="雷达 测试 ") as folder:
        check(Path(folder), Path(sys.argv[1]).resolve())
