"""Platform boundaries. Importing this module does not initialize the database."""

import ipaddress
import os
import shutil
import socket
import sys
import tempfile
from pathlib import Path


def is_wsl() -> bool:
    if not sys.platform.startswith("linux"):
        return False
    if os.environ.get("WSL_DISTRO_NAME"):
        return True
    try:
        return "microsoft" in Path("/proc/version").read_text(errors="ignore").lower()
    except OSError:
        return False


def windows_profile() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", ""))
    if not base.is_absolute():
        raise RuntimeError("无法定位 Windows 用户数据目录 LOCALAPPDATA。")
    return base / ("OpportunityRadarBeta" if os.getenv("OR_NATIVE_HOST")=="1" else "OpportunityRadar")


def prepare_packs(resources: Path, profile: Path) -> Path:
    """Publish a complete first-run copy. Never replace edits or resurrect deletions."""
    target = profile / "source-packs"
    if not target.is_dir():
        originals = sorted((resources / "config" / "source-packs").glob("*.yaml"))
        if not originals:
            raise RuntimeError("缺少内置信源包，请检查程序文件。")
        profile.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=profile) as scratch:
            staged = Path(scratch) / "packs"
            staged.mkdir()
            for source in originals:
                shutil.copyfile(source, staged / source.name)
            try:
                staged.rename(target)
            except OSError:
                if not target.is_dir():
                    raise
    return target


def private_ipv4(value: str) -> str:
    ip = ipaddress.IPv4Address(value)
    if not any(
        ip in ipaddress.ip_network(cidr)
        for cidr in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")
    ):
        raise ValueError("请选择本机的私有局域网 IPv4 地址。")
    return str(ip)


def windows_addresses() -> list[str]:
    return socket.gethostbyname_ex(socket.gethostname())[2]
