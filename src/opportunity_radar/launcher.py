"""One-click dashboard opener and background service helpers.

``opp-radar open`` starts the local server in the background when it is not
already running and opens the dashboard in the default browser.  On WSL the
browser is opened through Windows interop, so no X server or terminal is
needed.  ``opp-radar service install`` registers a ``systemd --user`` unit so
the dashboard can be reached without keeping a terminal open.
"""

from __future__ import annotations

import base64
import getpass
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from dataclasses import dataclass
from pathlib import Path

from . import config

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8010
SERVICE_NAME = "opportunity-radar.service"
SHORTCUT_NAME = "Opportunity Radar.lnk"


class LauncherError(RuntimeError):
    """Raised when launching or service management cannot proceed."""


@dataclass
class BackgroundServer:
    proc: subprocess.Popen
    log_path: Path


def resolve_port(port: int | None = None) -> int:
    """Resolve the port from an explicit value, ``RADAR_PORT`` or the default."""
    if port:
        return int(port)
    raw = os.environ.get("RADAR_PORT", "").strip()
    if raw:
        try:
            return int(raw)
        except ValueError:
            pass
    return DEFAULT_PORT


def local_host(host: str) -> str:
    """Return an address that can be dialed locally for a bind host."""
    return "127.0.0.1" if host in ("", "0.0.0.0", "::") else host


def dashboard_url(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> str:
    return f"http://{local_host(host)}:{port}/"


def probe_health(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, timeout: float = 1.0) -> dict | None:
    """Return the ``/api/v1/health`` payload when Opportunity Radar answers."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://{local_host(host)}:{port}/api/v1/health", timeout=timeout) as res:
            data = json.load(res)
    except (OSError, ValueError):
        return None
    if isinstance(data, dict) and data.get("status") == "ok":
        return data
    return None


def port_in_use(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((local_host(host), port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_for_health(host: str, port: int, timeout: float = 30.0, proc=None, interval: float = 0.25) -> dict | None:
    """Poll the health endpoint until it answers, the process exits or time is up."""
    deadline = time.monotonic() + timeout
    while True:
        health = probe_health(host, port)
        if health is not None:
            return health
        if proc is not None and proc.poll() is not None:
            return None
        if time.monotonic() >= deadline:
            return None
        time.sleep(interval)


def is_wsl() -> bool:
    if os.environ.get("WSL_DISTRO_NAME"):
        return True
    try:
        return "microsoft" in Path("/proc/version").read_text(encoding="utf-8", errors="ignore").lower()
    except OSError:
        return False


def _windows_interop_exe(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    if Path("/mnt/c/Windows").is_dir():
        for cand in (
            Path("/mnt/c/Windows/System32") / name,
            Path("/mnt/c/Windows/System32/WindowsPowerShell/v1.0") / name,
        ):
            if cand.is_file():
                return str(cand)
    return None


def run_command(args: list[str], timeout: float = 60.0) -> subprocess.CompletedProcess[str]:
    """Run a helper command and capture its output; never raises on non-zero exit."""
    return subprocess.run(
        args,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _wsl_browser_commands(url: str) -> list[list[str]]:
    commands: list[list[str]] = []
    cmd = _windows_interop_exe("cmd.exe")
    if cmd:
        commands.append([cmd, "/c", "start", "", url])
    powershell = _windows_interop_exe("powershell.exe")
    if powershell:
        commands.append([powershell, "-NoProfile", "-Command", f"Start-Process '{url}'"])
    return commands


def open_in_browser(url: str) -> bool:
    """Open *url* in the user's browser; on WSL try Windows interop first."""
    if is_wsl():
        for argv in _wsl_browser_commands(url):
            try:
                res = run_command(argv, timeout=20)
            except (OSError, subprocess.SubprocessError):
                continue
            if res.returncode == 0:
                return True
    try:
        return bool(webbrowser.open(url))
    except webbrowser.Error:
        return False


def server_log_path() -> Path:
    return config.DATA_DIR / "logs" / "server.log"


def start_background(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> BackgroundServer:
    """Spawn a detached uvicorn server that survives the current terminal."""
    log_path = server_log_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "opportunity_radar.api.main:app",
        "--host",
        host,
        "--port",
        str(port),
    ]
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["OPPORTUNITY_RADAR_ROOT"] = str(config.PROJECT_ROOT)
    with log_path.open("ab") as log:
        if os.name == "nt":
            proc = subprocess.Popen(
                cmd,
                cwd=str(config.PROJECT_ROOT),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                close_fds=True,
                creationflags=(
                    getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                    | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                    | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                ),
            )
        else:
            proc = subprocess.Popen(
                cmd,
                cwd=str(config.PROJECT_ROOT),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                close_fds=True,
                start_new_session=True,
            )
    return BackgroundServer(proc=proc, log_path=log_path)


def systemd_unit_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "systemd" / "user" / SERVICE_NAME


def systemd_available() -> bool:
    return sys.platform.startswith("linux") and shutil.which("systemctl") is not None


def _systemd_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_systemd_unit(root: Path, python: str, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> str:
    """Render the ``systemd --user`` unit that serves the dashboard."""
    root_s = str(root)
    exec_start = (
        f"{_systemd_quote(python)} -m uvicorn opportunity_radar.api.main:app "
        f"--host {host} --port {port}"
    )
    env_root = f"OPPORTUNITY_RADAR_ROOT={root_s}".replace("\\", "\\\\").replace('"', '\\"')
    return (
        "[Unit]\n"
        "Description=Opportunity Radar — local opportunity radar workbench\n"
        "After=network-online.target\n"
        "Wants=network-online.target\n"
        "\n"
        "[Service]\n"
        "Type=simple\n"
        f"WorkingDirectory={root_s}\n"
        "Environment=PYTHONUNBUFFERED=1\n"
        f'Environment="{env_root}"\n'
        f"ExecStart={exec_start}\n"
        "Restart=on-failure\n"
        "RestartSec=5\n"
        "\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def _current_user() -> str:
    return os.environ.get("USER") or os.environ.get("USERNAME") or getpass.getuser()


def install_service(
    root: Path | None = None,
    python: str | None = None,
    host: str = DEFAULT_HOST,
    port: int | None = None,
    enable_linger: bool = True,
    wait_timeout: float = 20.0,
) -> dict:
    """Install or refresh the systemd --user unit and start it now."""
    if not systemd_available():
        raise LauncherError(
            "未检测到可用的 systemd 用户服务（需要 Linux 或启用了 systemd 的 WSL）。"
            "可以改用 `opp-radar open` 在后台启动。"
        )
    port = resolve_port(port)
    root = Path(root or config.PROJECT_ROOT)
    python = python or sys.executable
    unit_path = systemd_unit_path()
    unit_path.parent.mkdir(parents=True, exist_ok=True)
    unit_path.write_text(render_systemd_unit(root, python, host, port), encoding="utf-8")
    for args, action in (
        (["systemctl", "--user", "daemon-reload"], "daemon-reload"),
        (["systemctl", "--user", "enable", "--now", SERVICE_NAME], "enable --now"),
    ):
        try:
            res = run_command(args)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise LauncherError(f"systemctl {action} 失败：{str(exc)[:300]}") from exc
        if res.returncode != 0:
            detail = (res.stderr or res.stdout or "").strip()[:400]
            raise LauncherError(f"systemctl {action} 失败：{detail}")
    linger = False
    if enable_linger and shutil.which("loginctl"):
        try:
            res = run_command(["loginctl", "enable-linger", _current_user()])
            linger = res.returncode == 0
        except (OSError, subprocess.SubprocessError):
            linger = False
    health = wait_for_health(host, port, timeout=wait_timeout)
    return {
        "ok": health is not None,
        "unit_path": str(unit_path),
        "port": port,
        "url": dashboard_url(host, port),
        "linger": linger,
        "health": health,
    }


def uninstall_service() -> dict:
    """Stop the systemd --user service and remove its unit file."""
    unit_path = systemd_unit_path()
    removed = unit_path.is_file()
    if removed:
        if systemd_available():
            try:
                run_command(["systemctl", "--user", "disable", "--now", SERVICE_NAME])
            except (OSError, subprocess.SubprocessError, ValueError):
                pass
        unit_path.unlink()
        if systemd_available():
            try:
                run_command(["systemctl", "--user", "daemon-reload"])
            except (OSError, subprocess.SubprocessError, ValueError):
                pass
    return {"ok": True, "removed": removed, "unit_path": str(unit_path)}


def service_status(host: str = DEFAULT_HOST, port: int | None = None) -> dict:
    """Return unit state plus the live health check."""
    port = resolve_port(port)
    unit_path = systemd_unit_path()
    active = None
    if systemd_available():
        try:
            res = run_command(["systemctl", "--user", "is-active", SERVICE_NAME])
            active = (res.stdout or res.stderr).strip() or None
        except (OSError, subprocess.SubprocessError):
            active = None
    return {
        "unit_path": str(unit_path),
        "installed": unit_path.is_file(),
        "active": active,
        "port": port,
        "url": dashboard_url(host, port),
        "health": probe_health(host, port),
    }


def build_shortcut_script(lnk_name: str, distro: str, root: Path) -> str:
    """Return the PowerShell script that writes the Windows desktop shortcut."""

    def ps_quote(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    # wsl.exe rejects a quoted distro name (WSL_E_DISTRO_NOT_FOUND); only quote when needed.
    distro_arg = f'"{distro}"' if any(ch.isspace() for ch in distro) else distro
    arguments = f'-d {distro_arg} --cd "{root}" -- bash scripts/start-wsl.sh'
    return (
        "$OutputEncoding = [System.Text.Encoding]::UTF8\n"
        "try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}\n"
        "$ws = New-Object -ComObject WScript.Shell\n"
        f"$path = Join-Path ([Environment]::GetFolderPath('Desktop')) {ps_quote(lnk_name)}\n"
        "$sc = $ws.CreateShortcut($path)\n"
        "$sc.TargetPath = Join-Path $env:SystemRoot 'System32\\wsl.exe'\n"
        f"$sc.Arguments = {ps_quote(arguments)}\n"
        "$sc.WorkingDirectory = Join-Path $env:SystemRoot 'System32'\n"
        "$sc.Description = 'Opportunity Radar'\n"
        "$sc.Save()\n"
        "Write-Output $path\n"
    )


def create_desktop_shortcut(root: Path | None = None, name: str = SHORTCUT_NAME) -> dict:
    """Create a Windows desktop shortcut (WSL only) that relaunches via start-wsl.sh."""
    if not is_wsl():
        return {"ok": False, "detail": "仅 WSL 环境支持自动创建 Windows 桌面快捷方式。"}
    powershell = _windows_interop_exe("powershell.exe")
    if not powershell:
        return {"ok": False, "detail": "未找到 powershell.exe，无法创建快捷方式。"}
    distro = os.environ.get("WSL_DISTRO_NAME") or ""
    if not distro:
        return {"ok": False, "detail": "未找到 WSL_DISTRO_NAME，无法确定发行版名称。"}
    root = Path(root or config.PROJECT_ROOT)
    script = build_shortcut_script(name, distro, root)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        res = run_command([powershell, "-NoProfile", "-EncodedCommand", encoded], timeout=30)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return {"ok": False, "detail": str(exc)[:200]}
    if res.returncode != 0:
        return {"ok": False, "detail": (res.stderr or res.stdout or "").strip()[:200]}
    lines = (res.stdout or "").strip().splitlines()
    return {"ok": True, "path": lines[-1] if lines else name}


def systemd_unit_port(unit_path: Path) -> int | None:
    """Return the port baked into an installed unit file, when it can be read."""
    try:
        text = unit_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    match = re.search(r"--port[= ]+(\d+)", text)
    if match is None:
        return None
    return int(match.group(1))


def open_dashboard(
    host: str = DEFAULT_HOST,
    port: int | None = None,
    timeout: float = 30.0,
    launch_browser: bool = True,
) -> dict:
    """Open the dashboard, starting the local server in the background if needed."""
    port = resolve_port(port)
    url = dashboard_url(host, port)
    health = probe_health(host, port)
    if health is not None:
        if launch_browser:
            open_in_browser(url)
        return {"status": "already_running", "version": health.get("version"), "url": url, "port": port}
    unit_path = systemd_unit_path()
    if systemd_available() and unit_path.is_file() and systemd_unit_port(unit_path) == port:
        try:
            res = run_command(["systemctl", "--user", "start", SERVICE_NAME])
        except (OSError, subprocess.SubprocessError):
            res = None
        if res is not None and res.returncode == 0:
            health = wait_for_health(host, port, timeout=min(timeout, 20.0))
            if health is not None:
                if launch_browser:
                    open_in_browser(url)
                return {
                    "status": "started",
                    "via": "systemd",
                    "version": health.get("version"),
                    "url": url,
                    "port": port,
                }
            return {
                "status": "failed",
                "via": "systemd",
                "url": url,
                "port": port,
                "detail": f"系统服务启动超时，请查看 systemctl --user status {SERVICE_NAME}",
            }
    if port_in_use(host, port):
        return {"status": "port_busy", "url": url, "port": port}
    bg = start_background(host, port)
    health = wait_for_health(host, port, timeout=timeout, proc=bg.proc)
    if health is None:
        return {
            "status": "failed",
            "via": "background",
            "url": url,
            "port": port,
            "log": str(bg.log_path),
            "detail": "后台进程未能就绪。",
        }
    if launch_browser:
        open_in_browser(url)
    return {
        "status": "started",
        "via": "background",
        "version": health.get("version"),
        "url": url,
        "port": port,
        "log": str(bg.log_path),
    }
