"""Per-user Windows desktop controller. Keep API imports after profile selection."""

import argparse
import json
import logging
import msvcrt
import os
import socket
import sys
import threading
import time
import tkinter as tk
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tkinter import messagebox, ttk

import uvicorn

from .runtime import private_ipv4, windows_addresses, windows_profile

log = logging.getLogger("radar.desktop")


def bind(host, port):
    sock = socket.socket()
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((host, port))
        return sock
    except OSError:
        sock.close()
        raise


class Worker:
    def __init__(self, app, sock, *, local):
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
        self.thread = threading.Thread(target=self.run, name="desktop-api", daemon=True)
        self.thread.start()

    def run(self):
        try:
            self.server.run(sockets=[self.sock])
        except (OSError, RuntimeError, SystemExit) as exc:
            log.error("Service failed: %s", type(exc).__name__)
        finally:
            self.sock.close()

    def stop(self):
        self.server.should_exit = True
        self.thread.join()


def health(url):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url + "api/v1/health", timeout=0.5) as res:
            return json.load(res).get("status") == "ok"
    except (OSError, ValueError):
        return False


def revoke_mobile():
    import secrets

    from .db import SessionLocal
    from .mobile_access import _load_mobile_raw, _save_mobile_raw

    with SessionLocal() as db:
        cfg = _load_mobile_raw(db)
        cfg["session_secret"] = secrets.token_hex(32)
        _save_mobile_raw(db, cfg)


def pin_enabled():
    from .db import SessionLocal
    from .mobile_access import get_mobile_settings_public

    with SessionLocal() as db:
        cfg = get_mobile_settings_public(db)
        return cfg["remote_mode"] == "pin_required" and cfg["has_pin"]


class Controller:
    def __init__(self, root, app, home, worker, port, background):
        self.root, self.app, self.home = root, app, home
        self.worker, self.port = worker, port
        self.url = f"http://127.0.0.1:{port}/"
        self.lan = None
        self.closing = False
        self.ready = False
        self.background = background
        self.deadline = time.monotonic() + 60
        root.title("机会雷达 · 控制中心")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", root.iconify)
        root.iconbitmap(str(Path(os.environ["OPPORTUNITY_RADAR_ROOT"]) / "radar.ico"))
        panel = ttk.Frame(root, padding=24)
        panel.pack()
        ttk.Label(panel, text="机会雷达", font=("Microsoft YaHei UI", 18, "bold")).pack(anchor="w")
        self.status = tk.StringVar(value="正在启动本机服务…")
        ttk.Label(panel, textvariable=self.status).pack(anchor="w", pady=(6, 14))
        self.open_btn = ttk.Button(panel, text="打开机会雷达", command=self.open, state="disabled")
        self.open_btn.pack(fill="x", ipady=5)
        ttk.Separator(panel).pack(fill="x", pady=16)
        ttk.Label(panel, text="手机访问  ·  仅限可信网络").pack(anchor="w")
        ttk.Label(panel, text="请先在网页的手机访问设置中启用口令。").pack(anchor="w", pady=6)
        row = ttk.Frame(panel)
        row.pack(fill="x")
        self.address = ttk.Combobox(row, state="readonly", width=19, postcommand=self.addresses)
        self.address.pack(side="left", padx=(0, 8))
        self.switch = ttk.Button(row, text="开启手机访问", command=self.toggle, state="disabled")
        self.switch.pack(side="right")
        self.lan_status = tk.StringVar(value="已关闭 · 仅本机可用")
        ttk.Label(panel, textvariable=self.lan_status).pack(anchor="w", pady=8)
        ttk.Separator(panel).pack(fill="x", pady=12)
        row = ttk.Frame(panel)
        row.pack(fill="x")
        ttk.Button(
            row, text="查看日志", command=lambda: os.startfile(home / "data/logs/desktop.log")
        ).pack(side="left")
        ttk.Button(row, text="最小化", command=root.iconify).pack(side="left", padx=8)
        ttk.Button(row, text="停止并退出", command=self.stop).pack(side="right")
        ttk.Label(panel, text="关窗后服务继续运行。再次双击程序可返回。").pack(
            anchor="w", pady=(12, 0)
        )
        if not background:
            root.deiconify()
        root.after(100, self.poll)

    def addresses(self):
        ips = []
        try:
            for value in windows_addresses():
                try:
                    ips.append(private_ipv4(value))
                except ValueError:
                    pass
        except OSError:
            pass
        self.address["values"] = ips
        if self.address.get() not in ips:
            self.address.set(ips[0] if ips else "")

    def toggle(self):
        if self.lan:
            self.close_lan()
            return
        if not pin_enabled():
            messagebox.showinfo(
                "请设置口令", "在网页的手机访问中选择必须输入口令，设置口令并保存。"
            )
            return
        ip = self.address.get()
        if not ip:
            self.addresses()
            return
        if not messagebox.askokcancel(
            "开启手机访问",
            f"仅本次运行监听 {ip}:{self.port}。局域网 HTTP 未加密，请仅在可信网络中使用。",
        ):
            return
        try:
            revoke_mobile()
            self.lan = Worker(self.app, bind(private_ipv4(ip), self.port), local=False)
        except (OSError, ValueError):
            messagebox.showerror("无法开启", "请检查所选地址是否有效，或端口是否被占用。")
            return
        os.environ["OPPORTUNITY_RADAR_DESKTOP_LAN"] = ip
        self.lan_status.set(f"http://{ip}:{self.port}/  ·  刷新网页后扫码")
        self.address.configure(state="disabled")
        self.switch.configure(text="关闭手机访问")
        log.info("LAN enabled")

    def close_lan(self):
        if self.lan:
            os.environ["OPPORTUNITY_RADAR_DESKTOP_LAN"] = ""
            self.lan.stop()
            self.lan = None
            revoke_mobile()
            self.switch.configure(text="开启手机访问")
            self.address.configure(state="readonly")
            self.lan_status.set("已关闭 · 配对已撤销")
            log.info("LAN disabled")

    def open(self):
        self.root.deiconify()
        self.root.lift()
        if self.ready and not webbrowser.open(self.url):
            messagebox.showinfo("请在浏览器中打开", self.url)

    def stop(self):
        if self.closing:
            return
        self.closing = True
        self.status.set("正在停止服务，请稍候…")
        self.root.update_idletasks()
        self.close_lan()
        self.switch.configure(state="disabled")
        self.open_btn.configure(state="disabled")
        self.wait_stop()

    def wait_stop(self):
        from . import scheduler

        # Let ASGI finish startup before requesting lifespan shutdown.
        if self.worker.server.started:
            self.worker.server.should_exit = True
        if not self.worker.thread.is_alive():
            scheduler.stop_autopilot_scheduler()
        task = scheduler._THREAD
        if self.worker.thread.is_alive() or (task and task.is_alive()):
            self.root.after(150, self.wait_stop)
        else:
            self.root.quit()

    def poll(self):
        if self.closing:
            return
        if (self.home / "stop.request").exists():
            self.stop()
            return
        if not self.worker.thread.is_alive() or (
            not self.ready and time.monotonic() > self.deadline
        ):
            log.error("Service startup or runtime failure")
            if not self.background:
                messagebox.showerror(
                    "服务未就绪",
                    "请检查用户目录权限、程序资源及原 Windows 账户。日志位于 "
                    + str(self.home / "data/logs"),
                )
            self.stop()
            return
        if not self.ready and self.worker.server.started and health(self.url):
            self.ready = True
            self.status.set("正在运行  ·  " + self.url)
            self.open_btn.configure(state="normal")
            self.switch.configure(state="normal")
            self.addresses()
            state = self.home / "running.tmp"
            state.write_text(json.dumps({"pid": os.getpid(), "port": self.port}))
            state.replace(self.home / "running.json")
            log.info("Ready on loopback port %d", self.port)
            if not self.background:
                (self.home / "open.request").unlink(missing_ok=True)
                self.open()
        if self.ready and (self.home / "open.request").exists():
            (self.home / "open.request").unlink(missing_ok=True)
            self.open()
        if self.lan and (not self.lan.thread.is_alive() or not pin_enabled()):
            self.close_lan()
        self.root.after(650 if self.ready else 120, self.poll)


def run(args, home, resources):
    from .api.main import app
    from .db import engine

    if not (resources / "frontend/dist/index.html").is_file():
        raise FileNotFoundError("Missing dashboard")
    try:
        sock = bind("127.0.0.1", args.port)
    except OSError:
        log.info("Port busy, selecting a free port")
        sock = bind("127.0.0.1", 0)
    port = sock.getsockname()[1]
    root = tk.Tk()
    root.withdraw()
    worker = Worker(app, sock, local=True)
    try:

        def callback_error(kind, value, traceback):
            log.error("Controller failure: %s", kind.__name__)
            if not args.background:
                messagebox.showerror("控制中心异常", "服务将退出。请查看用户目录中的 desktop.log。")
            root.quit()

        root.report_callback_exception = callback_error
        Controller(root, app, home, worker, port, args.background)
        root.mainloop()
    finally:
        worker.stop()
        engine.dispose()
        root.destroy()
        (home / "running.json").unlink(missing_ok=True)
        log.info("Stopped")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--port", type=int, default=8010)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        raise SystemExit(2)
    try:
        home = windows_profile()
        home.mkdir(parents=True, exist_ok=True)
        resources = Path(sys._MEIPASS)
        os.environ.update(
            OPPORTUNITY_RADAR_ROOT=str(resources),
            OPPORTUNITY_RADAR_DESKTOP_HOME=str(home),
            OPPORTUNITY_RADAR_DESKTOP_LAN="",
        )
        with (home / "instance.lock").open("a+b") as lock:
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                if args.stop or not args.background:
                    (home / ("stop.request" if args.stop else "open.request")).touch()
                return
            if args.stop:
                return
            for name in ("running.json", "stop.request", "open.request"):
                (home / name).unlink(missing_ok=True)
            folder = home / "data/logs"
            folder.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(
                folder / "desktop.log", maxBytes=512000, backupCount=3, encoding="utf8"
            )
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            log.addHandler(handler)
            log.setLevel(logging.INFO)
            log.propagate = False
            logging.getLogger().addHandler(logging.NullHandler())
            log.info("Starting desktop")
            run(args, home, resources)
    except Exception as exc:  # noqa: BLE001 - never expose secrets from startup exceptions
        log.error("Startup failure: %s", type(exc).__name__)
        if not args.background:
            messagebox.showerror(
                "机会雷达无法启动",
                "请检查程序目录是否完整，用户数据是否可写，以及是否使用原 Windows 帐户。错误类型 "
                + type(exc).__name__,
            )
        raise SystemExit(1)
