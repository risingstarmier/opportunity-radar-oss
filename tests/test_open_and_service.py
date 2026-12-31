import base64
import json
import socket
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from typing import ClassVar

import pytest
from typer.testing import CliRunner

from opportunity_radar import launcher
from opportunity_radar.cli import app

runner = CliRunner()


class _HealthHandler(BaseHTTPRequestHandler):
    payload: ClassVar[object] = {"status": "ok", "version": "9.9.9"}

    def do_GET(self):
        body = json.dumps(self.payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


@contextmanager
def _running_handler(handler_cls):
    server = HTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def _result(returncode=0, stdout="", stderr=""):
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def test_probe_health_reads_live_health_endpoint():
    with _running_handler(_HealthHandler) as port:
        assert launcher.probe_health("127.0.0.1", port) == {"status": "ok", "version": "9.9.9"}
        assert launcher.port_in_use("127.0.0.1", port) is True


def test_probe_health_rejects_non_radar_payload():
    class Degraded(_HealthHandler):
        payload: ClassVar[object] = {"status": "degraded"}

    with _running_handler(Degraded) as port:
        assert launcher.probe_health("127.0.0.1", port) is None


def test_probe_health_returns_none_when_port_closed():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    assert launcher.probe_health("127.0.0.1", port, timeout=0.2) is None
    assert launcher.port_in_use("127.0.0.1", port, timeout=0.1) is False


def test_resolve_port_prefers_argument_then_env(monkeypatch):
    monkeypatch.delenv("RADAR_PORT", raising=False)
    assert launcher.resolve_port(None) == 8010
    monkeypatch.setenv("RADAR_PORT", "8123")
    assert launcher.resolve_port(None) == 8123
    assert launcher.resolve_port(9000) == 9000
    monkeypatch.setenv("RADAR_PORT", "not-a-port")
    assert launcher.resolve_port(None) == 8010


def test_dashboard_url_uses_loopback_for_public_hosts():
    assert launcher.dashboard_url("0.0.0.0", 8010) == "http://127.0.0.1:8010/"
    assert launcher.dashboard_url("127.0.0.1", 8011) == "http://127.0.0.1:8011/"


def test_wait_for_health_returns_when_server_answers(monkeypatch):
    replies = iter([None, {"status": "ok", "version": "1.8.0"}])
    monkeypatch.setattr(launcher, "probe_health", lambda *a, **k: next(replies))
    health = launcher.wait_for_health("127.0.0.1", 9, timeout=5, interval=0.01)
    assert health == {"status": "ok", "version": "1.8.0"}


def test_wait_for_health_stops_when_process_exits(monkeypatch):
    calls = []
    monkeypatch.setattr(launcher, "probe_health", lambda *a, **k: calls.append(1))
    proc = SimpleNamespace(poll=lambda: 1)
    assert launcher.wait_for_health("127.0.0.1", 9, timeout=5, proc=proc, interval=0.01) is None
    assert len(calls) == 1


def test_open_in_browser_uses_windows_interop_on_wsl(monkeypatch):
    monkeypatch.setattr(launcher, "is_wsl", lambda: True)
    monkeypatch.setattr(
        launcher, "_windows_interop_exe", lambda name: "C:/cmd.exe" if name == "cmd.exe" else None
    )
    calls = []

    def fake_run(args, timeout=60.0):
        calls.append(args)
        return _result()

    monkeypatch.setattr(launcher, "run_command", fake_run)
    opened = []
    monkeypatch.setattr(launcher.webbrowser, "open", lambda url: opened.append(url) or True)
    assert launcher.open_in_browser("http://127.0.0.1:8010/") is True
    assert calls == [["C:/cmd.exe", "/c", "start", "", "http://127.0.0.1:8010/"]]
    assert opened == []


def test_open_in_browser_falls_back_when_interop_fails(monkeypatch):
    monkeypatch.setattr(launcher, "is_wsl", lambda: True)
    monkeypatch.setattr(
        launcher, "_windows_interop_exe", lambda name: "C:/cmd.exe" if name == "cmd.exe" else None
    )
    monkeypatch.setattr(launcher, "run_command", lambda args, timeout=60.0: _result(returncode=1))
    opened = []
    monkeypatch.setattr(launcher.webbrowser, "open", lambda url: opened.append(url) or True)
    assert launcher.open_in_browser("http://127.0.0.1:8010/") is True
    assert opened == ["http://127.0.0.1:8010/"]


def test_open_in_browser_uses_webbrowser_outside_wsl(monkeypatch):
    monkeypatch.setattr(launcher, "is_wsl", lambda: False)
    opened = []
    monkeypatch.setattr(launcher.webbrowser, "open", lambda url: opened.append(url) or True)
    assert launcher.open_in_browser("http://127.0.0.1:8010/") is True
    assert opened == ["http://127.0.0.1:8010/"]


def test_render_systemd_unit_quotes_paths_and_binds_port(tmp_path):
    root = tmp_path / "my radar"
    unit = launcher.render_systemd_unit(root, "/opt/venv/bin/python", port=8033)
    assert f"WorkingDirectory={root}\n" in unit
    escaped_root = str(root).replace("\\", "\\\\")
    assert f'Environment="OPPORTUNITY_RADAR_ROOT={escaped_root}"' in unit
    assert (
        'ExecStart="/opt/venv/bin/python" -m uvicorn opportunity_radar.api.main:app '
        "--host 127.0.0.1 --port 8033" in unit
    )
    assert "WantedBy=default.target" in unit


def test_install_service_writes_unit_and_enables(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(launcher, "systemd_available", lambda: True)
    monkeypatch.setattr(
        launcher.shutil, "which", lambda name: "/usr/bin/loginctl" if name == "loginctl" else None
    )
    calls = []

    def fake_run(args, timeout=60.0):
        calls.append(args)
        return _result()

    monkeypatch.setattr(launcher, "run_command", fake_run)
    monkeypatch.setattr(
        launcher, "wait_for_health", lambda host, port, timeout=20.0: {"status": "ok", "version": "1.8.0"}
    )
    root = tmp_path / "app"
    res = launcher.install_service(root=root, python="/usr/bin/python3", port=8123)
    unit_path = tmp_path / "systemd" / "user" / "opportunity-radar.service"
    assert unit_path.is_file()
    assert f"WorkingDirectory={root}\n" in unit_path.read_text(encoding="utf-8")
    assert res["ok"] is True
    assert res["linger"] is True
    assert res["port"] == 8123
    assert calls[0] == ["systemctl", "--user", "daemon-reload"]
    assert calls[1] == ["systemctl", "--user", "enable", "--now", "opportunity-radar.service"]
    assert calls[2][:2] == ["loginctl", "enable-linger"]


def test_install_service_reports_systemctl_failure(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(launcher, "systemd_available", lambda: True)

    def fake_run(args, timeout=60.0):
        if "enable" in args:
            return _result(returncode=1, stderr="bus error")
        return _result()

    monkeypatch.setattr(launcher, "run_command", fake_run)
    with pytest.raises(launcher.LauncherError, match="enable --now"):
        launcher.install_service(root=tmp_path / "app", python="/usr/bin/python3", port=8123)


def test_install_service_requires_systemd(monkeypatch):
    monkeypatch.setattr(launcher, "systemd_available", lambda: False)
    with pytest.raises(launcher.LauncherError):
        launcher.install_service()


def test_install_service_wraps_command_errors(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(launcher, "systemd_available", lambda: True)

    def broken(args, timeout=60.0):
        raise OSError("systemctl exploded")

    monkeypatch.setattr(launcher, "run_command", broken)
    with pytest.raises(launcher.LauncherError, match="systemctl exploded"):
        launcher.install_service(root=tmp_path / "app", python="/usr/bin/python3", port=8123)


def test_uninstall_service_removes_unit(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    unit_path = tmp_path / "systemd" / "user" / "opportunity-radar.service"
    unit_path.parent.mkdir(parents=True)
    unit_path.write_text("unit", encoding="utf-8")
    monkeypatch.setattr(launcher, "systemd_available", lambda: True)
    calls = []

    def fake_run(args, timeout=60.0):
        calls.append(args)
        return _result()

    monkeypatch.setattr(launcher, "run_command", fake_run)
    res = launcher.uninstall_service()
    assert res["removed"] is True
    assert not unit_path.exists()
    assert ["systemctl", "--user", "disable", "--now", "opportunity-radar.service"] in calls
    assert ["systemctl", "--user", "daemon-reload"] in calls


def test_service_status_reports_unit_and_health(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(launcher, "systemd_available", lambda: True)
    monkeypatch.setattr(
        launcher, "run_command", lambda args, timeout=60.0: _result(stdout="active\n")
    )
    monkeypatch.setattr(
        launcher, "probe_health", lambda host, port, timeout=1.0: {"status": "ok", "version": "1.8.0"}
    )
    res = launcher.service_status(port=8010)
    assert res["installed"] is False
    assert res["active"] == "active"
    assert res["health"]["status"] == "ok"


def test_start_background_spawns_detached_uvicorn(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher.config, "DATA_DIR", tmp_path)
    captured = {}

    def fake_popen(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return SimpleNamespace(poll=lambda: None, pid=4242)

    monkeypatch.setattr(launcher.subprocess, "Popen", fake_popen)
    bg = launcher.start_background("127.0.0.1", 8099)
    assert captured["cmd"] == [
        sys.executable,
        "-m",
        "uvicorn",
        "opportunity_radar.api.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8099",
    ]
    kwargs = captured["kwargs"]
    assert kwargs["env"]["OPPORTUNITY_RADAR_ROOT"] == str(launcher.config.PROJECT_ROOT)
    assert kwargs["cwd"] == str(launcher.config.PROJECT_ROOT)
    if sys.platform == "win32":
        import subprocess
        assert kwargs["creationflags"] == subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    else:
        assert kwargs["start_new_session"] is True
    assert bg.log_path == tmp_path / "logs" / "server.log"
    assert bg.log_path.is_file()
    assert bg.proc.pid == 4242


def test_open_dashboard_reuses_running_server(monkeypatch):
    monkeypatch.setattr(
        launcher, "probe_health", lambda host, port, timeout=1.0: {"status": "ok", "version": "1.8.0"}
    )
    opened = []
    monkeypatch.setattr(launcher, "open_in_browser", lambda url: opened.append(url) or True)
    res = launcher.open_dashboard(port=8010)
    assert res["status"] == "already_running"
    assert res["version"] == "1.8.0"
    assert opened == ["http://127.0.0.1:8010/"]


def test_open_dashboard_no_browser_still_reports_url(monkeypatch):
    monkeypatch.setattr(
        launcher, "probe_health", lambda host, port, timeout=1.0: {"status": "ok", "version": "1.8.0"}
    )
    opened = []
    monkeypatch.setattr(launcher, "open_in_browser", lambda url: opened.append(url) or True)
    res = launcher.open_dashboard(port=8010, launch_browser=False)
    assert res["status"] == "already_running"
    assert opened == []


def test_open_dashboard_reports_busy_port(monkeypatch):
    monkeypatch.setattr(launcher, "probe_health", lambda host, port, timeout=1.0: None)
    monkeypatch.setattr(launcher, "systemd_available", lambda: False)
    monkeypatch.setattr(launcher, "port_in_use", lambda host, port, timeout=0.5: True)
    res = launcher.open_dashboard(port=8010)
    assert res["status"] == "port_busy"
    assert res["port"] == 8010


def test_open_dashboard_starts_background_server(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "probe_health", lambda host, port, timeout=1.0: None)
    monkeypatch.setattr(launcher, "systemd_available", lambda: False)
    monkeypatch.setattr(launcher, "port_in_use", lambda host, port, timeout=0.5: False)
    fake_proc = SimpleNamespace(poll=lambda: None, pid=4242)
    monkeypatch.setattr(
        launcher,
        "start_background",
        lambda host, port: launcher.BackgroundServer(proc=fake_proc, log_path=tmp_path / "server.log"),
    )
    seen = {}

    def fake_wait(host, port, timeout=30.0, proc=None, interval=0.25):
        seen["proc"] = proc
        return {"status": "ok", "version": "1.8.0"}

    monkeypatch.setattr(launcher, "wait_for_health", fake_wait)
    opened = []
    monkeypatch.setattr(launcher, "open_in_browser", lambda url: opened.append(url) or True)
    res = launcher.open_dashboard(port=8022)
    assert res["status"] == "started"
    assert res["via"] == "background"
    assert res["version"] == "1.8.0"
    assert seen["proc"] is fake_proc
    assert opened == ["http://127.0.0.1:8022/"]


def test_systemd_unit_port_reads_exec_start_port(tmp_path):
    unit_path = tmp_path / "unit.service"
    assert launcher.systemd_unit_port(unit_path) is None
    unit_path.write_text(
        "ExecStart=/usr/bin/python -m uvicorn opportunity_radar.api.main:app --host 127.0.0.1 --port 8234\n",
        encoding="utf-8",
    )
    assert launcher.systemd_unit_port(unit_path) == 8234


def test_open_dashboard_starts_installed_systemd_service(monkeypatch, tmp_path):
    unit_path = tmp_path / "opportunity-radar.service"
    unit_path.write_text(
        "ExecStart=/usr/bin/python -m uvicorn opportunity_radar.api.main:app --port 8010\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(launcher, "probe_health", lambda host, port, timeout=1.0: None)
    monkeypatch.setattr(launcher, "systemd_available", lambda: True)
    monkeypatch.setattr(launcher, "systemd_unit_path", lambda: unit_path)
    calls = []

    def fake_run(args, timeout=60.0):
        calls.append(args)
        return _result()

    monkeypatch.setattr(launcher, "run_command", fake_run)
    monkeypatch.setattr(
        launcher, "wait_for_health", lambda host, port, timeout=20.0: {"status": "ok", "version": "1.8.0"}
    )

    def boom(*args, **kwargs):
        raise AssertionError("background start should not be used")

    monkeypatch.setattr(launcher, "start_background", boom)
    opened = []
    monkeypatch.setattr(launcher, "open_in_browser", lambda url: opened.append(url) or True)
    res = launcher.open_dashboard(port=8010)
    assert res["status"] == "started"
    assert res["via"] == "systemd"
    assert calls == [["systemctl", "--user", "start", "opportunity-radar.service"]]
    assert opened == ["http://127.0.0.1:8010/"]


def test_open_dashboard_ignores_unit_for_other_port(monkeypatch, tmp_path):
    unit_path = tmp_path / "opportunity-radar.service"
    unit_path.write_text(
        "ExecStart=/usr/bin/python -m uvicorn opportunity_radar.api.main:app --port 8010\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(launcher, "probe_health", lambda host, port, timeout=1.0: None)
    monkeypatch.setattr(launcher, "systemd_available", lambda: True)
    monkeypatch.setattr(launcher, "systemd_unit_path", lambda: unit_path)

    def fail_run(args, timeout=60.0):
        raise AssertionError("systemctl should not be used for another port")

    monkeypatch.setattr(launcher, "run_command", fail_run)
    monkeypatch.setattr(launcher, "port_in_use", lambda host, port, timeout=0.5: False)
    fake_proc = SimpleNamespace(poll=lambda: None, pid=4242)
    starts = []

    def fake_background(host, port):
        starts.append(port)
        return launcher.BackgroundServer(proc=fake_proc, log_path=tmp_path / "server.log")

    monkeypatch.setattr(launcher, "start_background", fake_background)
    monkeypatch.setattr(
        launcher, "wait_for_health", lambda host, port, timeout=30.0, proc=None: {"status": "ok", "version": "1.8.0"}
    )
    monkeypatch.setattr(launcher, "open_in_browser", lambda url: True)
    res = launcher.open_dashboard(port=8123)
    assert res["status"] == "started"
    assert res["via"] == "background"
    assert starts == [8123]


def test_open_dashboard_reports_systemd_start_timeout(monkeypatch, tmp_path):
    unit_path = tmp_path / "opportunity-radar.service"
    unit_path.write_text(
        "ExecStart=/usr/bin/python -m uvicorn opportunity_radar.api.main:app --port 8010\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(launcher, "probe_health", lambda host, port, timeout=1.0: None)
    monkeypatch.setattr(launcher, "systemd_available", lambda: True)
    monkeypatch.setattr(launcher, "systemd_unit_path", lambda: unit_path)
    monkeypatch.setattr(launcher, "run_command", lambda args, timeout=60.0: _result())
    monkeypatch.setattr(launcher, "wait_for_health", lambda host, port, timeout=20.0: None)
    opened = []
    monkeypatch.setattr(launcher, "open_in_browser", lambda url: opened.append(url) or True)
    res = launcher.open_dashboard(port=8010)
    assert res["status"] == "failed"
    assert res["via"] == "systemd"
    assert opened == []


def test_open_dashboard_falls_back_when_systemd_start_fails(monkeypatch, tmp_path):
    unit_path = tmp_path / "opportunity-radar.service"
    unit_path.write_text(
        "ExecStart=/usr/bin/python -m uvicorn opportunity_radar.api.main:app --port 8010\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(launcher, "probe_health", lambda host, port, timeout=1.0: None)
    monkeypatch.setattr(launcher, "systemd_available", lambda: True)
    monkeypatch.setattr(launcher, "systemd_unit_path", lambda: unit_path)
    monkeypatch.setattr(launcher, "run_command", lambda args, timeout=60.0: _result(returncode=1))
    monkeypatch.setattr(launcher, "port_in_use", lambda host, port, timeout=0.5: False)
    fake_proc = SimpleNamespace(poll=lambda: None, pid=4242)
    monkeypatch.setattr(
        launcher,
        "start_background",
        lambda host, port: launcher.BackgroundServer(proc=fake_proc, log_path=tmp_path / "server.log"),
    )
    monkeypatch.setattr(
        launcher, "wait_for_health", lambda host, port, timeout=30.0, proc=None: {"status": "ok", "version": "1.8.0"}
    )
    monkeypatch.setattr(launcher, "open_in_browser", lambda url: True)
    res = launcher.open_dashboard(port=8010)
    assert res["status"] == "started"
    assert res["via"] == "background"


def test_open_dashboard_reports_background_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "probe_health", lambda host, port, timeout=1.0: None)
    monkeypatch.setattr(launcher, "systemd_available", lambda: False)
    monkeypatch.setattr(launcher, "port_in_use", lambda host, port, timeout=0.5: False)
    fake_proc = SimpleNamespace(poll=lambda: 1, pid=4242)
    log_path = tmp_path / "server.log"
    monkeypatch.setattr(
        launcher,
        "start_background",
        lambda host, port: launcher.BackgroundServer(proc=fake_proc, log_path=log_path),
    )
    monkeypatch.setattr(launcher, "wait_for_health", lambda host, port, timeout=30.0, proc=None: None)
    opened = []
    monkeypatch.setattr(launcher, "open_in_browser", lambda url: opened.append(url) or True)
    res = launcher.open_dashboard(port=8010)
    assert res["status"] == "failed"
    assert res["via"] == "background"
    assert res["log"] == str(log_path)
    assert opened == []


def test_build_shortcut_script_escapes_single_quotes(tmp_path):
    root = tmp_path / "bob's radar"
    script = launcher.build_shortcut_script("Opportunity Radar.lnk", "Ubuntu-24.04", root)
    assert "bob''s radar" in script
    assert "-d Ubuntu-24.04 --cd" in script
    assert '-d "Ubuntu-24.04"' not in script
    assert "scripts/start-wsl.sh" in script
    assert "$sc.Save()" in script
    assert "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8" in script


def test_build_shortcut_script_quotes_distro_with_spaces(tmp_path):
    script = launcher.build_shortcut_script("Opportunity Radar.lnk", "Ubuntu 24.04", tmp_path / "app")
    assert '-d "Ubuntu 24.04" --cd' in script


def test_run_command_tolerates_non_utf8_output():
    res = launcher.run_command(
        [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'\\xa3ok'); sys.exit(0)"]
    )
    assert res.returncode == 0
    assert res.stdout.endswith("ok")


def test_create_desktop_shortcut_requires_wsl(monkeypatch):
    monkeypatch.setattr(launcher, "is_wsl", lambda: False)
    called = []
    monkeypatch.setattr(launcher, "run_command", lambda args, timeout=60.0: called.append(args))
    res = launcher.create_desktop_shortcut()
    assert res["ok"] is False
    assert called == []


def test_create_desktop_shortcut_uses_powershell(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "is_wsl", lambda: True)
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu-24.04")
    monkeypatch.setattr(
        launcher, "_windows_interop_exe", lambda name: "powershell.exe" if name == "powershell.exe" else None
    )
    calls = []

    def fake_run(args, timeout=60.0):
        calls.append(args)
        return _result(stdout="C:\\Users\\dev\\Desktop\\Opportunity Radar.lnk\r\n")

    monkeypatch.setattr(launcher, "run_command", fake_run)
    res = launcher.create_desktop_shortcut(root=tmp_path / "app")
    assert res == {"ok": True, "path": "C:\\Users\\dev\\Desktop\\Opportunity Radar.lnk"}
    assert calls[0][:2] == ["powershell.exe", "-NoProfile"]
    decoded = base64.b64decode(calls[0][3]).decode("utf-16-le")
    assert "-d Ubuntu-24.04 --cd" in decoded
    assert '-d "Ubuntu-24.04"' not in decoded
    assert "scripts/start-wsl.sh" in decoded


def _combined_output(result):
    return result.output + (getattr(result, "stderr", "") or "")


def test_cli_open_reports_running_server(monkeypatch):
    monkeypatch.setattr(
        launcher,
        "open_dashboard",
        lambda **kwargs: {
            "status": "already_running",
            "version": "1.8.0",
            "url": "http://127.0.0.1:8010/",
            "port": 8010,
        },
    )
    result = runner.invoke(app, ["open", "--no-browser"])
    assert result.exit_code == 0
    assert "已在运行" in result.output
    assert "1.8.0" in result.output


def test_cli_open_exits_nonzero_for_busy_port(monkeypatch):
    monkeypatch.setattr(
        launcher,
        "open_dashboard",
        lambda **kwargs: {"status": "port_busy", "url": "http://127.0.0.1:8010/", "port": 8010},
    )
    result = runner.invoke(app, ["open"])
    assert result.exit_code == 1
    assert "占用" in _combined_output(result)


def test_cli_open_reports_started_with_background_log(monkeypatch):
    monkeypatch.setattr(
        launcher,
        "open_dashboard",
        lambda **kwargs: {
            "status": "started",
            "via": "background",
            "version": "1.8.0",
            "url": "http://127.0.0.1:8010/",
            "port": 8010,
            "log": "/tmp/server.log",
        },
    )
    result = runner.invoke(app, ["open"])
    assert result.exit_code == 0
    assert "已启动" in result.output and "background" in result.output


def test_cli_open_reports_failure_with_log(monkeypatch):
    monkeypatch.setattr(
        launcher,
        "open_dashboard",
        lambda **kwargs: {
            "status": "failed",
            "detail": "后台进程未能就绪。",
            "url": "http://127.0.0.1:8010/",
            "port": 8010,
            "log": "/tmp/server.log",
        },
    )
    result = runner.invoke(app, ["open"])
    assert result.exit_code == 1
    text = _combined_output(result)
    assert "启动失败" in text and "/tmp/server.log" in text


def test_cli_service_install_prints_started_and_creates_shortcut(monkeypatch):
    monkeypatch.setattr(
        launcher,
        "install_service",
        lambda **kwargs: {
            "ok": True,
            "unit_path": "/tmp/unit.service",
            "port": 8010,
            "url": "http://127.0.0.1:8010/",
            "linger": True,
            "health": {"status": "ok", "version": "1.8.0"},
        },
    )
    shortcut_calls = []

    def fake_shortcut(name=None):
        shortcut_calls.append(name)
        return {"ok": True, "path": "C:/Desktop/Opportunity Radar.lnk"}

    monkeypatch.setattr(launcher, "create_desktop_shortcut", fake_shortcut)
    result = runner.invoke(app, ["service", "install", "--shortcut"])
    assert result.exit_code == 0
    assert "系统服务已安装" in result.output
    assert "已创建桌面快捷方式" in result.output
    assert shortcut_calls == ["Opportunity Radar.lnk"]


def test_cli_service_install_handles_missing_systemd(monkeypatch):
    def fail(**kwargs):
        raise launcher.LauncherError("no systemd here")

    monkeypatch.setattr(launcher, "install_service", fail)
    result = runner.invoke(app, ["service", "install"])
    assert result.exit_code == 1
    assert "no systemd here" in _combined_output(result)


def test_cli_service_status_prints_json(monkeypatch):
    monkeypatch.setattr(
        launcher,
        "service_status",
        lambda host=None, port=None: {"installed": True, "active": "active", "port": 8010},
    )
    result = runner.invoke(app, ["service", "status"])
    assert result.exit_code == 0
    assert json.loads(result.output)["active"] == "active"
