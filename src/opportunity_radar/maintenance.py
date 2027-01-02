"""Offline data operations for desktop installers (Windows & macOS). Never import the API here."""

from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from .runtime import desktop_profile


def _is_reparse(info: os.stat_result) -> bool:
    return bool(getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def check_tree(path: Path):
    """Do not traverse junctions, symlinks, or unexpected device files."""
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or _is_reparse(info):
        raise ValueError("Refusing redirected path")
    if stat.S_ISDIR(info.st_mode):
        for child in path.iterdir():
            check_tree(child)
    elif not stat.S_ISREG(info.st_mode):
        raise ValueError("Unsupported file")


def owned_folders(home: Path, include_backups: bool = False):
    if home.is_symlink() or _is_reparse(home.lstat()):
        raise ValueError("Refusing redirected profile")
    names = ["data", "source-packs"]
    if include_backups:
        names.append("upgrade-backups")
        if os.getenv("OR_NATIVE_HOST") == "1":
            names.append("webview")
    folders = []
    for name in names:
        path = home / name
        if os.path.lexists(path):
            check_tree(path)
            if not path.is_dir():
                raise ValueError("Invalid profile layout")
            folders.append(path)
    return folders


def digest(path: Path) -> bytes:
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def verified_copy(src, dest):
    shutil.copy2(src, dest)
    if digest(Path(src)) != digest(Path(dest)):
        raise OSError("Failed to verify data backup")
    return dest


def backup(home: Path):
    folders = owned_folders(home)
    if not folders:
        return
    parent = home / "upgrade-backups"
    parent.mkdir(exist_ok=True)
    if parent.is_symlink() or _is_reparse(parent.lstat()):
        raise ValueError("Refusing redirected backup destination")
    name = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8]
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage = Path(tmp) / "profile"
        for source in folders:
            shutil.copytree(source, stage / source.name, copy_function=verified_copy)
        stage.rename(parent / name)


def _confirm_prompt(home: Path) -> bool:
    prompt = (
        f"即将永久删除以下目录中的数据库、密钥、信源和所有本地备份。此操作无法撤销。\n\n{home}\n\n确定永久删除吗？"
    )
    if sys.platform == "win32":
        answer = ctypes.windll.user32.MessageBoxW(
            None,
            prompt,
            "机会雷达 · 最后确认",
            0x104 | 0x30 | 0x10000,  # Yes/No, default No, warning, foreground
        )
        return answer == 6
    if sys.platform == "darwin":
        script = (
            'display dialog "即将永久删除机会雷达的数据库、信源和所有本地备份，此操作无法撤销。确定继续？" '
            'with title "机会雷达 · 最后确认" buttons {"取消", "永久删除"} default button "取消" with icon caution'
        )
        res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=False)
        return res.returncode == 0 and "永久删除" in res.stdout
    return False


def confirm_removal(home: Path):
    folders = owned_folders(home, include_backups=True)
    if not folders:
        return
    if _confirm_prompt(home):
        for path in folders:
            shutil.rmtree(path)


def _lock_held_externally(profile: Path) -> bool:
    lock_file = profile / "instance.lock"
    if sys.platform == "win32":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.restype = ctypes.c_void_p
        handle = kernel.CreateFileW(str(lock_file), 0x80000000, 7, None, 3, 0, None)
        if handle != ctypes.c_void_p(-1).value:
            kernel.CloseHandle(ctypes.c_void_p(handle))
            return False
        return ctypes.get_last_error() == 32
    import fcntl

    if not lock_file.exists():
        return False
    with lock_file.open("r+b") as f:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            return False
        except OSError:
            return True


def main(action: str) -> int:
    profile = desktop_profile()
    try:
        if sys.platform == "win32" and not _lock_held_externally(profile):
            # Windows NSIS setup holds an exclusive handle to instance.lock for this entire operation.
            return 2
        if action == "--setup-backup":
            backup(profile)
        elif action == "--uninstall-personal-data":
            confirm_removal(profile)
        else:
            return 2
    except (OSError, ValueError):
        return 1
    return 0
