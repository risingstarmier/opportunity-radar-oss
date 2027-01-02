"""Cross-platform desktop sidecar (Windows & macOS).

Anonymous pipes own its lifetime, only the embedded WebView receives a session cookie.
"""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
import signal
import socket
import sys
import threading
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse

from . import __version__
from .runtime import desktop_addresses, desktop_profile, private_ipv4
from .updater import (
    UpdateVerificationError,
    check_github_updates,
    current_platform_key,
    download_and_verify_update,
    prepare_and_launch_staged_update,
)

_log = logging.getLogger("radar.host")


def bind_loopback(host: str, port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        return sock
    except OSError:
        sock.close()
        raise


class SidecarWorker:
    def __init__(self, app, sock: socket.socket, *, local: bool):
        self.sock = sock
        self.server = uvicorn.Server(
            uvicorn.Config(
                app,
                log_config=None,
                access_log=False,
                proxy_headers=False,
                ws="none",
                lifespan="on" if local else "off",
                loop="asyncio",
                http="h11",
            )
        )
        self.thread = threading.Thread(target=self.run, name="sidecar-api", daemon=True)
        self.thread.start()

    def run(self) -> None:
        try:
            self.server.run(sockets=[self.sock])
        except (OSError, RuntimeError, SystemExit) as exc:
            _log.error("Service failed: %s", type(exc).__name__)
        finally:
            self.sock.close()

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join()


def _pin_enabled() -> bool:
    from .db import SessionLocal
    from .mobile_access import get_mobile_settings_public

    with SessionLocal() as db:
        cfg = get_mobile_settings_public(db)
        return bool(cfg.get("has_pin") and cfg.get("remote_mode") == "pin_required")


def _revoke_mobile() -> None:
    from .db import SessionLocal
    from .mobile_access import _load_mobile_raw, _save_mobile_raw

    with SessionLocal() as db:
        cfg = _load_mobile_raw(db)
        cfg["session_secret"] = secrets.token_hex(32)
        _save_mobile_raw(db, cfg)


@contextmanager
def acquire_instance_lock(lock_path: Path):
    """Cross-platform non-blocking exclusive instance lock (msvcrt on Windows, flock on macOS/POSIX)."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as lock:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                yield lock
            finally:
                try:
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                yield lock
            finally:
                try:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass


def copy_stable(stable: Path, target: Path) -> None:
    """Copy business records into an empty beta profile. No settings, scheduler or secrets."""
    import sqlite3
    from contextlib import closing

    with (
        closing(sqlite3.connect(stable.resolve().as_uri() + "?mode=ro", uri=True)) as old,
        closing(sqlite3.connect(target)) as new,
    ):
        old.row_factory = sqlite3.Row
        old.execute("BEGIN")
        new.execute("BEGIN IMMEDIATE")
        for table in ("sources", "opportunities"):
            if new.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                raise ValueError("not empty")
            columns = [r[1] for r in new.execute("PRAGMA table_info(" + table + ")")]
            if not set(columns) <= {r[1] for r in old.execute("PRAGMA table_info(" + table + ")")}:
                raise ValueError("incompatible stable schema")
            # Use the known destination schema, keep the original IDs and status values.
            names = ",".join('"' + name + '"' for name in columns)
            marks = ",".join("?" for _ in columns)
            rows = old.execute(f"SELECT {names} FROM {table}")
            new.executemany(f"INSERT INTO {table} ({names}) VALUES ({marks})", rows)
            if (
                old.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                != new.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            ):
                raise ValueError("count mismatch")
        if (
            new.execute("PRAGMA foreign_key_check").fetchone()
            or new.execute("PRAGMA quick_check").fetchone()[0] != "ok"
        ):
            raise ValueError("validation failed")
        new.commit()


class WindowGate:
    def __init__(self, app, port: int, home: Path):
        self.app = app
        self.port = port
        self.home = home
        self.ticket: str | None = secrets.token_urlsafe(32)
        self.session = secrets.token_urlsafe(32)
        self.lan: SidecarWorker | None = None
        self.address = ""

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        req = Request(scope, receive)
        host = f"127.0.0.1:{self.port}"
        deny = JSONResponse({"detail": "请在机会雷达窗口中打开"}, 403)
        path = scope["path"]
        if (
            req.headers.get("host") != host
            or req.headers.get("origin", "http://" + host) != "http://" + host
        ):
            return await deny(scope, receive, send)
        if self.ticket and path == "/_open/" + self.ticket and req.method == "GET":
            self.ticket = None
            res = RedirectResponse(
                "/", 303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
            )
            res.set_cookie("or_native", self.session, httponly=True, samesite="strict")
        elif not secrets.compare_digest(
            req.cookies.get("or_native", "").encode(), self.session.encode()
        ):
            res = deny
        elif path == "/api/v1/desktop/update/check" and req.method == "POST":
            if req.headers.get("content-type", "").split(";")[0] != "application/json":
                return await deny(scope, receive, send)
            try:
                body = await req.json()
                channel = str(body.get("channel") or "stable")
                result = await asyncio.to_thread(check_github_updates, channel=channel)
                res = JSONResponse(result)
            except Exception:  # noqa: BLE001
                res = JSONResponse({"detail": "暂时无法连接 GitHub 检查更新，当前版本可继续正常使用。"}, 502)
        elif path == "/api/v1/desktop/update/download" and req.method == "POST":
            if req.headers.get("content-type", "").split(";")[0] != "application/json":
                return await deny(scope, receive, send)
            try:
                body = await req.json()
                manifest = body.get("manifest")
                channel = str(body.get("channel") or "stable")
                result = await asyncio.to_thread(
                    download_and_verify_update,
                    manifest,
                    staging_dir=self.home / "updates" / "staging",
                    channel=channel,
                )
                res = JSONResponse(result)
            except UpdateVerificationError as exc:
                res = JSONResponse({"detail": str(exc)}, 422)
            except Exception:  # noqa: BLE001
                res = JSONResponse({"detail": "更新包下载中断，已清理临时文件，当前版本未受影响。"}, 502)
        elif path == "/api/v1/desktop/update/install" and req.method == "POST":
            if req.headers.get("content-type", "").split(";")[0] != "application/json":
                return await deny(scope, receive, send)
            try:
                body = await req.json()
                if body.get("confirm") is not True:
                    return await JSONResponse({"detail": "需要用户明确确认后才可启动安装更新。"}, 400)(
                        scope, receive, send
                    )
                filename = str(body.get("filename") or "").strip()
                result = await asyncio.to_thread(
                    prepare_and_launch_staged_update,
                    home_dir=self.home,
                    filename=filename,
                    launch=True,
                )
                # Request clean shutdown so the verified installer can replace binaries cleanly.
                (self.home / "stop.request").touch()
                res = JSONResponse(result)
            except UpdateVerificationError as exc:
                res = JSONResponse({"detail": str(exc)}, 422)
            except (OSError, ValueError) as exc:
                res = JSONResponse({"detail": f"无法完成更新前备份或启动安装器：{exc}"}, 500)
        elif path == "/api/v1/desktop":
            from .scheduler import paused

            stable = self.home.parent / "OpportunityRadar" / "data" / "opportunity_radar.db"
            if req.method == "POST":
                try:
                    if req.headers.get("content-type", "").split(";")[0] != "application/json":
                        return await deny(scope, receive, send)
                    options = await req.json()
                    if options.get("copy_stable") is True:
                        import sqlite3

                        try:
                            await asyncio.to_thread(
                                copy_stable, stable, self.home / "data" / "opportunity_radar.db"
                            )
                        except (sqlite3.Error, ValueError, OSError):
                            return await JSONResponse(
                                {"detail": "只能导入到空的测试资料库，请确认正式版数据可用。"}, 409
                            )(scope, receive, send)
                    if "close_exits" in options:
                        flag = self.home / "close-exits"
                        if options["close_exits"] is True:
                            flag.touch()
                        else:
                            flag.unlink(missing_ok=True)
                    if "lan" in options:
                        ip = options["lan"]
                        if self.lan:
                            self.lan.stop()
                            self.lan = None
                            self.address = ""
                            os.environ["OPPORTUNITY_RADAR_DESKTOP_LAN"] = ""
                            _revoke_mobile()
                        if ip:
                            if not _pin_enabled() or ip not in desktop_addresses():
                                raise ValueError
                            _revoke_mobile()
                            self.lan = SidecarWorker(
                                self.app, bind_loopback(private_ipv4(ip), self.port), local=False
                            )
                            self.address = ip
                            os.environ["OPPORTUNITY_RADAR_DESKTOP_LAN"] = ip
                except (OSError, ValueError, TypeError):
                    return await JSONResponse(
                        {"detail": "请先设置手机访问 PIN，再选择可用的局域网地址。"}, 400
                    )(scope, receive, send)
            ips = []
            for ip in desktop_addresses():
                try:
                    ips.append(private_ipv4(ip))
                except ValueError:
                    continue
            marker = Path(sys.executable).with_name("build-id.txt")
            res = JSONResponse(
                {
                    "version": __version__,
                    "platform": current_platform_key(),
                    "stable": stable.is_file(),
                    "build": marker.read_text().strip() if marker.is_file() else "local",
                    "close_exits": (self.home / "close-exits").exists(),
                    "paused": paused(),
                    "lan": self.address,
                    "addresses": ips,
                    "port": self.port,
                }
            )
        else:
            return await self.app(scope, receive, send)
        await res(scope, receive, send)


def main() -> int:
    home = desktop_profile()
    logs = home / "data/logs"
    logs.mkdir(parents=True, exist_ok=True)
    root_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    os.environ.update(
        OPPORTUNITY_RADAR_ROOT=str(root_dir),
        OPPORTUNITY_RADAR_DESKTOP_HOME=str(home),
        OPPORTUNITY_RADAR_DESKTOP_LAN="",
    )
    log = logging.getLogger("radar.host")
    log.setLevel(logging.INFO)
    log.addHandler(
        RotatingFileHandler(logs / "host.log", maxBytes=500000, backupCount=2, encoding="utf8")
    )
    with acquire_instance_lock(home / "instance.lock"):
        request = home / "stop.request"
        request.unlink(missing_ok=True)
        from .api.main import app, refresh_opportunities
        from .db import engine
        from .scheduler import paused

        try:
            sock = bind_loopback("127.0.0.1", 18192)
        except OSError:
            sock = bind_loopback("127.0.0.1", 0)
        gate = WindowGate(app, sock.getsockname()[1], home)
        worker = SidecarWorker(gate, sock, local=True)
        closed = threading.Event()

        def _handle_term(_signum, _frame):
            closed.set()

        for sig_name in ("SIGTERM", "SIGINT"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                try:
                    signal.signal(sig, _handle_term)
                except (ValueError, OSError):
                    pass

        def commands():
            try:
                for line in sys.stdin:
                    if line.strip() == "sync" and not paused():
                        try:
                            refresh_opportunities(background=True)
                        except Exception as exc:  # noqa: BLE001 - isolate commands and redact logs
                            log.warning("Sync unavailable: %s", type(exc).__name__)
            finally:
                closed.set()

        threading.Thread(target=commands, daemon=True).start()
        try:
            for _ in range(500):
                if worker.server.started:
                    break
                if closed.wait(0.1) or request.exists():
                    return 0
                if not worker.thread.is_alive():
                    raise RuntimeError("backend unavailable")
            else:
                raise TimeoutError
            log.info("Ready %s (%s) port %d", __version__, current_platform_key(), gate.port)
            print(f"RADAR http://127.0.0.1:{gate.port}/_open/{gate.ticket}", flush=True)
            while not closed.wait(0.3) and not request.exists():
                if not worker.thread.is_alive():
                    raise RuntimeError("backend ended")
            return 0
        except (RuntimeError, OSError) as exc:
            log.error("Service failure %s", type(exc).__name__)
            return 1
        finally:
            if gate.lan:
                gate.lan.stop()
            worker.stop()
            engine.dispose()
            log.info("Stopped")
