"""Docker bridge console. A host label alone never grants administrative access."""

import os
import re
import secrets
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse

from .mobile_access import _FORWARDED_HEADERS

TOKEN = Path("/tmp/radar-console-code")
TTL = 12 * 3600
PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>机会雷达 · Docker</title>
<style>
body{margin:0;background:#f5f6fa;color:#16213d;font:16px/1.65 system-ui}
main{margin:10vh auto;max-width:480px;background:white;padding:32px;border-radius:22px}
code,input,button{box-sizing:border-box;display:block;width:100%;padding:12px;border-radius:10px}
code{background:#f3f5fb;font-size:14px;overflow-wrap:anywhere;user-select:all}
input{font-size:18px;border:1px solid #c6cddd;margin:8px 0 14px}
button{background:#06c;color:white;font:inherit;cursor:pointer;border:0}
small{color:#5d6a7e}strong{color:#bc330d}</style>
<main><small>机会雷达　/　Docker</small><h1>连接本机看板</h1>
<p>在项目目录运行下面的命令，复制显示的一次性管理码。请勿分享给他人。</p>
<code>docker compose exec opportunity-radar python -m opportunity_radar.docker_console</code>
<p><small>管理码 5 分钟内有效。容器重启或登录满 12 小时后需重新连接。</small></p>
<strong>ERROR_TEXT</strong>
<form method="post" action="/console"><label>管理码
<input type="password" autocomplete="one-time-code" name="code" required autofocus></label>
<button>打开看板</button></form></main></html>"""


def issue_code():
    code = secrets.token_urlsafe(18)
    with tempfile.NamedTemporaryFile(dir=TOKEN.parent, delete=False) as f:
        f.write(code.encode())
    os.replace(f.name, TOKEN)
    return code


def consume(code):
    try:
        if (
            not code.isascii()
            or time.time() - TOKEN.stat().st_mtime > 300
            or not secrets.compare_digest(code, TOKEN.read_text())
        ):
            return False
        TOKEN.unlink()
        return True
    except FileNotFoundError:
        return False


class Console:
    def __init__(self, api):
        self.api = api
        self.sessions = {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] == "/api/v1/health":
            return await self.api(scope, receive, send)
        request = Request(scope, receive)
        headers = request.headers
        host = headers.get("host", "").lower()
        if not re.fullmatch(r"(localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?", host) or any(
            h in headers for h in _FORWARDED_HEADERS
        ):
            return await self.api(scope, receive, send)
        port = request.url.port or 80
        cookie = f"or_console_{port}"
        now = time.monotonic()
        self.sessions = {k: v for k, v in self.sessions.items() if v > now}
        key = request.cookies.get(cookie, "")
        path = scope["path"]
        if headers.get("origin", "http://" + host) != "http://" + host:
            response = JSONResponse({"detail": "仅允许同源请求"}, status_code=403)
        elif path == "/console" and request.method == "POST":
            code = ""
            if headers.get("content-type", "").split(";")[0] == "application/x-www-form-urlencoded":
                raw = bytearray()
                async for block in request.stream():
                    raw.extend(block)
                    if len(raw) > 512:
                        break
                if len(raw) <= 512:
                    code = parse_qs(raw.decode(errors="replace")).get("code", [""])[0].strip()
            if consume(code):
                key = secrets.token_urlsafe(32)
                self.sessions[key] = now + TTL
                response = RedirectResponse("/", status_code=303)
                response.set_cookie(cookie, key, max_age=TTL, httponly=True, samesite="strict")
            else:
                response = HTMLResponse(
                    PAGE.replace("ERROR_TEXT", "管理码无效或已过期，请重新获取。"), status_code=401
                )
        elif key in self.sessions:
            if path == "/api/v1/mobile/logout" and request.method == "POST":
                self.sessions.pop(key, None)
            scope["radar_console"] = True
            return await self.api(scope, receive, send)
        elif path in ("/", "/console", "/index.html"):
            response = HTMLResponse(PAGE.replace("ERROR_TEXT", ""))
        else:
            response = JSONResponse({"detail": "请刷新页面并输入 Docker 管理码"}, status_code=401)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        await response(scope, receive, send)


if __name__ == "__main__":
    print(issue_code())
else:
    from .api.main import app as api

    app = Console(api)
