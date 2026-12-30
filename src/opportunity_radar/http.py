from __future__ import annotations

import ipaddress
import socket
import threading
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (compatible; OpportunityRadar/1.0; +https://github.com/risingstarmier/opportunity-radar-oss)"
)
MAX_RESPONSE_BYTES = 8 * 1024 * 1024  # 8 MB hard cap against memory DoS
_TUN_FAKE_IP_NET = ipaddress.ip_network("198.18.0.0/15")

# DNS validation cache: repeated fetches/redirects/retries reuse the last resolution.
# Negative lookups are never cached; TTL is short so SSRF protection stays fresh.
_DNS_CACHE_TTL = 60.0
_DNS_CACHE_MAX = 512
_DNS_CACHE: dict[tuple[str, int], tuple[float, list[str]]] = {}
_DNS_CACHE_LOCK = threading.Lock()

# Shared keep-alive client for all fetch_url calls (connection reuse across requests/sources).
_SHARED_CLIENT_LOCK = threading.Lock()
_SHARED_CLIENT: httpx.Client | None = None


@dataclass(slots=True)
class _CachedResponse:
    etag: str
    last_modified: str
    content: bytes
    headers: httpx.Headers
    status_code: int


# Transparent ETag / Last-Modified conditional-request cache (per URL+query, in-memory).
_VALIDATOR_CACHE: dict[str, _CachedResponse] = {}
_VALIDATOR_LOCK = threading.Lock()
_VALIDATOR_CACHE_MAX = 64
_VALIDATOR_MAX_BYTES = 2 * 1024 * 1024


def _cache_key(url: str, params: dict[str, Any] | None) -> str:
    if not params:
        return url
    try:
        items = sorted((str(k), str(v)) for k, v in params.items())
    except Exception:  # noqa: BLE001
        items = [(str(k), repr(v)) for k, v in params.items()]
    return url + "?" + "&".join(f"{k}={v}" for k, v in items)


def _lookup_cached(key: str) -> _CachedResponse | None:
    with _VALIDATOR_LOCK:
        return _VALIDATOR_CACHE.get(key)


def _store_cached(key: str, entry: _CachedResponse) -> None:
    with _VALIDATOR_LOCK:
        if len(_VALIDATOR_CACHE) >= _VALIDATOR_CACHE_MAX:
            _VALIDATOR_CACHE.pop(next(iter(_VALIDATOR_CACHE)))
        _VALIDATOR_CACHE[key] = entry


def _get_shared_client() -> httpx.Client:
    global _SHARED_CLIENT
    with _SHARED_CLIENT_LOCK:
        if _SHARED_CLIENT is None or _SHARED_CLIENT.is_closed:
            _SHARED_CLIENT = httpx.Client(
                timeout=20.0,
                follow_redirects=False,
                limits=httpx.Limits(
                    max_connections=48,
                    max_keepalive_connections=24,
                    keepalive_expiry=30.0,
                ),
            )
        return _SHARED_CLIENT


def _resolve_validated_addrs(host: str, port: int) -> list[str]:
    key = (host, port)
    now = time.monotonic()
    with _DNS_CACHE_LOCK:
        hit = _DNS_CACHE.get(key)
        if hit is not None and hit[0] > now:
            return hit[1]
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, ValueError) as exc:
        raise ValueError(f"无法解析主机：{host}") from exc
    if not infos:
        raise ValueError(f"无法解析主机：{host}")
    addrs = [str(info[4][0]) for info in infos]
    with _DNS_CACHE_LOCK:
        if len(_DNS_CACHE) >= _DNS_CACHE_MAX:
            _DNS_CACHE.clear()
        _DNS_CACHE[key] = (now + _DNS_CACHE_TTL, addrs)
    return addrs


def _parse_literal_ip(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Detect standard, IPv6-mapped, decimal, hex, or octal literal IPs."""
    clean = host.strip().strip("[]")
    try:
        ip = ipaddress.ip_address(clean)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            return ip.ipv4_mapped
        return ip
    except ValueError:
        pass
    # Catch non-standard IPv4 forms such as 2130706433 or 0x7f000001 or 0177.0.0.1
    try:
        packed = socket.inet_aton(clean)
        return ipaddress.IPv4Address(packed)
    except OSError:
        return None


def validate_url_syntax_and_host(url: str, *, allow_local: bool = False) -> str:
    """Fast synchronous URL guard (scheme + hostname + literal non-global IP block)."""
    clean = (url or "").strip()
    if not clean:
        raise ValueError("网址不能为空")
    if any(ch in clean for ch in ("\r", "\n", "\x00")):
        raise ValueError("网址包含非法控制字符")
    parsed = urlsplit(clean)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("网址必须以 http:// 或 https:// 开头")
    host = parsed.hostname.rstrip(".").lower()
    if not host:
        raise ValueError("缺少有效主机名")
    if allow_local:
        return clean
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("禁止访问本地或内网主机（localhost / .local / .internal）")
    literal = _parse_literal_ip(host)
    if literal is not None and not literal.is_global:
        raise ValueError(f"禁止访问非公网地址：{literal}")
    return clean


def validate_public_url(url: str) -> str:
    """Full SSRF guard: syntax/host check + live DNS resolution check."""
    clean = validate_url_syntax_and_host(url, allow_local=False)
    parsed = urlsplit(clean)
    host = (parsed.hostname or "").rstrip(".").lower()
    is_literal_ip = _parse_literal_ip(host) is not None
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise ValueError(f"无法解析主机：{host}") from exc
    addrs = _resolve_validated_addrs(host, port)
    for addr in addrs:
        try:
            ip = ipaddress.ip_address(addr)
            if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
                ip = ip.ipv4_mapped
        except ValueError as exc:
            raise ValueError(f"非法地址：{host}") from exc
        # Allow RFC 2544 TUN Fake-IP (198.18.0.0/15) ONLY for public hostnames (e.g. Clash/Mihomo TUN),
        # while strictly blocking loopback, link-local metadata, LAN RFC1918, and literal non-global IPs.
        if (
            not is_literal_ip
            and isinstance(ip, ipaddress.IPv4Address)
            and ip in _TUN_FAKE_IP_NET
        ):
            continue
        if not ip.is_global:
            raise ValueError(f"禁止访问非公网地址：{ip}")
    return clean


def _read_bounded_response(
    http: httpx.Client,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    max_bytes: int = MAX_RESPONSE_BYTES,
    timeout: float | None = None,
) -> httpx.Response:
    req_kwargs: dict[str, Any] = {}
    if timeout is not None:
        req_kwargs["timeout"] = timeout
    with http.stream("GET", url, params=params, headers=headers, **req_kwargs) as resp:
        cl = resp.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > max_bytes:
            raise ValueError(f"响应体积超过安全上限（>{max_bytes // (1024 * 1024)} MB）")
        chunks: list[bytes] = []
        total = 0
        for chunk in resp.iter_bytes():
            total += len(chunk)
            if total > max_bytes:
                raise ValueError(f"响应体积超过安全上限（>{max_bytes // (1024 * 1024)} MB）")
            chunks.append(chunk)
        # iter_bytes() yields decoded (decompressed) bytes; strip content-encoding so httpx won't double-decode
        clean_headers = httpx.Headers(
            [
                (k, v)
                for k, v in resp.headers.multi_items()
                if k.lower() not in {"content-encoding", "content-length", "transfer-encoding"}
            ]
        )
        return httpx.Response(
            status_code=resp.status_code,
            headers=clean_headers,
            content=b"".join(chunks),
            request=resp.request,
        )


def fetch_url(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 20.0,
    max_retries: int = 3,
    max_redirects: int = 5,
    max_bytes: int = MAX_RESPONSE_BYTES,
    raise_for_status: bool = True,
    client: httpx.Client | None = None,
) -> httpx.Response:
    """SSRF-safe, redirect-validated, size-bounded HTTP GET with backoff retries."""
    merged_headers = {
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
        **(headers or {}),
    }
    http = client or _get_shared_client()
    cache_key = _cache_key(url, params)
    cached = _lookup_cached(cache_key)
    cond_headers: dict[str, str] = {}
    if cached is not None:
        if cached.etag:
            cond_headers["If-None-Match"] = cached.etag
        if cached.last_modified:
            cond_headers["If-Modified-Since"] = cached.last_modified
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            current = url
            cur_params = params
            resp: httpx.Response | None = None
            is_initial = True
            for _ in range(max_redirects + 1):
                validate_public_url(current)
                hop_headers = {**merged_headers, **cond_headers} if is_initial and cond_headers else merged_headers
                resp = _read_bounded_response(
                    http,
                    current,
                    params=cur_params,
                    headers=hop_headers,
                    max_bytes=max_bytes,
                    timeout=timeout,
                )
                if is_initial and resp.status_code == 304 and cached is not None:
                    return httpx.Response(
                        status_code=cached.status_code,
                        headers=cached.headers,
                        content=cached.content,
                        request=resp.request,
                    )
                is_initial = False
                cur_params = None  # only apply query params on initial request
                if resp.is_redirect:
                    location = resp.headers.get("location")
                    if not location:
                        raise ValueError("重定向缺少 Location")
                    current = urljoin(current, location)
                    continue
                break
            else:
                raise ValueError("重定向次数过多")

            assert resp is not None
            if resp.status_code in {429, 500, 502, 503, 504} and attempt < max_retries - 1:
                retry_after = resp.headers.get("Retry-After")
                delay = (
                    min(float(retry_after), 15.0)
                    if retry_after and retry_after.isdigit()
                    else 1.5 * (2**attempt)
                )
                time.sleep(delay)
                continue
            if raise_for_status:
                resp.raise_for_status()
            if resp.status_code == 200 and len(resp.content) <= _VALIDATOR_MAX_BYTES:
                etag = resp.headers.get("etag") or ""
                last_mod = resp.headers.get("last-modified") or ""
                if etag or last_mod:
                    _store_cached(
                        cache_key,
                        _CachedResponse(
                            etag=etag,
                            last_modified=last_mod,
                            content=resp.content,
                            headers=resp.headers,
                            status_code=resp.status_code,
                        ),
                    )
            return resp
        except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
            last_exc = exc
            if attempt < max_retries - 1:
                # Shared keep-alive pool drops broken sockets itself; just back off and retry.
                time.sleep(1.2 * (2**attempt))
                continue
            raise
    assert last_exc is not None
    raise last_exc
