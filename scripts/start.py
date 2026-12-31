"""Build changed UI assets, start the local service and open it when ready."""

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

import uvicorn

from opportunity_radar import __version__

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / "frontend"
HOST = "127.0.0.1"
PORT = int(os.environ.get("RADAR_PORT", "8010"))
URL = f"http://{HOST}:{PORT}/"


def fingerprint(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        if path.is_file():
            digest.update(path.relative_to(FRONT).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def prepare_frontend() -> None:
    manifest = [FRONT / "package.json", FRONT / "package-lock.json"]
    deps = fingerprint(manifest)
    code = fingerprint([
        *manifest, FRONT / "index.html", FRONT / "tsconfig.json", FRONT / "vite.config.ts",
        *(FRONT / "src").rglob("*"), *(FRONT / "public").rglob("*"),
    ])
    built = FRONT / "dist" / ".build-id"
    if (built.is_file() and built.read_text(encoding="utf-8") == code and
            (built.parent / "index.html").is_file() and any((built.parent / "assets").glob("*.js"))):
        return
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise RuntimeError("请安装 Node.js LTS（含 npm），重新打开终端后再运行。")
    installed = FRONT / "node_modules" / ".radar-lock"
    if not installed.is_file() or installed.read_text(encoding="utf-8") != deps:
        print("正在安装页面依赖…", flush=True)
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=FRONT, check=True)
        installed.write_text(deps, encoding="utf-8")
    print("正在构建页面…", flush=True)
    subprocess.run([npm, "run", "build"], cwd=FRONT, check=True)
    built.write_text(code, encoding="utf-8")


def ready() -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(URL + "api/v1/health", timeout=1) as res:
            health = json.load(res)
        with opener.open(URL, timeout=1) as res:
            return health.get("status") == "ok" and b'id="root"' in res.read(8192)
    except (OSError, ValueError, AttributeError):
        return False


def open_when_ready() -> None:
    for _ in range(120):
        if ready():
            print(f"机会雷达已启动。打开 {URL}", flush=True)
            if not os.environ.get("RADAR_NO_BROWSER"):
                webbrowser.open(URL)
            return
        time.sleep(0.25)
    print("页面仍未就绪。请检查服务日志。", file=sys.stderr)


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    os.chdir(ROOT)
    if "--prepare-only" in args:
        prepare_frontend()
        return
    with socket.socket() as sock:
        sock.settimeout(1)
        if sock.connect_ex((HOST, PORT)) == 0:
            if ready():
                print("服务已在运行。如刚更新过代码，请先停止原服务再启动。")
                open_when_ready()
                return
            raise RuntimeError(f"端口 {PORT} 正在使用，请检查占用该端口的程序。")
    prepare_frontend()
    print(f"正在启动机会雷达 {__version__}，按 Ctrl+C 退出。", flush=True)
    threading.Thread(target=open_when_ready, daemon=True).start()
    uvicorn.run("opportunity_radar.api.main:app", host=HOST, port=PORT)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"启动已停止。{exc}")
