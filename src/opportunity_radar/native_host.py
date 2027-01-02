"""Windows sidecar. Anonymous pipes own its lifetime, only the WebView gets a session."""

import logging
import os
import secrets
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse

from . import __version__
from .runtime import private_ipv4, windows_addresses, windows_profile


def copy_stable(stable, target):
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
    def __init__(self, app, port, home):
        self.app = app
        self.port = port
        self.home = home
        self.ticket = secrets.token_urlsafe(32)
        self.session = secrets.token_urlsafe(32)
        self.lan = None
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
        elif path == "/api/v1/desktop":
            from .desktop import Worker, bind, pin_enabled, revoke_mobile
            from .scheduler import paused

            stable = self.home.parent / "OpportunityRadar" / "data" / "opportunity_radar.db"
            if req.method == "POST":
                try:
                    if req.headers.get("content-type", "").split(";")[0] != "application/json":
                        return await deny(scope, receive, send)
                    options = await req.json()
                    if options.get("copy_stable") is True:
                        import asyncio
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
                            revoke_mobile()
                        if ip:
                            if not pin_enabled() or ip not in windows_addresses():
                                raise ValueError
                            revoke_mobile()
                            self.lan = Worker(
                                self.app, bind(private_ipv4(ip), self.port), local=False
                            )
                            self.address = ip
                            os.environ["OPPORTUNITY_RADAR_DESKTOP_LAN"] = ip
                except (OSError, ValueError, TypeError):
                    return await JSONResponse(
                        {"detail": "请先设置手机访问 PIN，再选择可用的局域网地址。"}, 400
                    )(scope, receive, send)
            ips = []
            try:
                addresses = windows_addresses()
            except OSError:
                addresses = []
            for ip in addresses:
                try:
                    ips.append(private_ipv4(ip))
                except ValueError:
                    continue
            marker = Path(sys.executable).with_name("build-id.txt")
            res = JSONResponse(
                {
                    "version": __version__,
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


def main():
    import msvcrt

    from .desktop import Worker, bind

    home = windows_profile()
    logs = home / "data/logs"
    logs.mkdir(parents=True, exist_ok=True)
    os.environ.update(
        OPPORTUNITY_RADAR_ROOT=str(Path(sys._MEIPASS)),
        OPPORTUNITY_RADAR_DESKTOP_HOME=str(home),
        OPPORTUNITY_RADAR_DESKTOP_LAN="",
    )
    log = logging.getLogger("radar.host")
    log.setLevel(logging.INFO)
    log.addHandler(
        RotatingFileHandler(logs / "host.log", maxBytes=500000, backupCount=2, encoding="utf8")
    )
    with (home / "instance.lock").open("a+b") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        request = home / "stop.request"
        request.unlink(missing_ok=True)
        from .api.main import app, refresh_opportunities
        from .db import engine
        from .scheduler import paused

        try:
            sock = bind("127.0.0.1", 18192)
        except OSError:
            sock = bind("127.0.0.1", 0)
        gate = WindowGate(app, sock.getsockname()[1], home)
        worker = Worker(gate, sock, local=True)
        closed = threading.Event()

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
            log.info("Ready %s port %d", __version__, gate.port)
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
