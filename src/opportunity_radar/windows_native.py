"""Windows source-mode entry point. Configure paths before importing the shared API."""

import argparse
import os
import socket
import sys
from contextlib import ExitStack
from pathlib import Path

import uvicorn

from .runtime import private_ipv4, windows_profile


def main() -> None:
    parser = argparse.ArgumentParser(description="机会雷达 Windows 本地服务")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--lan-ip", type=private_ipv4, help="额外监听指定的本机私网地址")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("此入口适用于 Windows。其他平台请使用 opp-radar serve。")
    if not 1 <= args.port <= 65535:
        parser.error("端口必须在 1 至 65535 之间。")
    resources = Path(__file__).resolve().parents[2]
    if not (resources / "frontend" / "dist" / "index.html").is_file():
        parser.error("缺少前端资源，请先构建 frontend。")
    os.environ["OPPORTUNITY_RADAR_ROOT"] = str(resources)
    os.environ["OPPORTUNITY_RADAR_DESKTOP_HOME"] = str(windows_profile())
    os.environ["OPPORTUNITY_RADAR_DESKTOP_LAN"] = args.lan_ip or ""
    config = uvicorn.Config(
        "opportunity_radar.api.main:app", port=args.port, proxy_headers=False, access_log=False
    )
    with ExitStack() as stack:
        listeners = []
        for ip in filter(None, ("127.0.0.1", args.lan_ip)):
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                sock.bind((ip, args.port))
            except OSError as exc:
                parser.error(f"无法监听 {ip}:{args.port}，请检查端口和本机地址。{exc}")
            listeners.append(sock)
        print(f"本机地址 http://127.0.0.1:{args.port}/", flush=True)
        server = uvicorn.Server(config)
        server.run(sockets=listeners)
        if not server.started:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
