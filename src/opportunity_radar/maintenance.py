"""Offline data operations for the Windows installer. Never import the API here."""

import ctypes
import hashlib
import os
import shutil
import stat
import tempfile
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from .runtime import windows_profile


def check_tree(path: Path):
    """Do not traverse junctions, symlinks, or unexpected device files."""
    info = path.lstat()
    if (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError("Refusing redirected path")
    if stat.S_ISDIR(info.st_mode):
        for child in path.iterdir():
            check_tree(child)
    elif not stat.S_ISREG(info.st_mode):
        raise ValueError("Unsupported file")


def owned_folders(home: Path, include_backups=False):
    if (
        home.is_symlink()
        or getattr(home.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError("Refusing redirected profile")
    names = ["data", "source-packs"]
    if include_backups:
        names.append("upgrade-backups")
        if os.getenv("OR_NATIVE_HOST")=="1":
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


def digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def verified_copy(src, dest):
    shutil.copy2(src, dest)
    if digest(src) != digest(dest):
        raise OSError("Failed to verify data backup")
    return dest


def backup(home: Path):
    folders = owned_folders(home)
    if not folders:
        return
    parent = home / "upgrade-backups"
    parent.mkdir(exist_ok=True)
    if getattr(parent.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Refusing redirected backup destination")
    name = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8]
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage = Path(tmp) / "profile"
        for source in folders:
            shutil.copytree(source, stage / source.name, copy_function=verified_copy)
        stage.rename(parent / name)


def confirm_removal(home: Path):
    folders = owned_folders(home, include_backups=True)
    if not folders:
        return
    answer = ctypes.windll.user32.MessageBoxW(
        None,
        f"即将永久删除以下目录中的数据库、密钥、信源和所有本地备份。此操作无法撤销。\n\n{home}\n\n确定永久删除吗？",
        "机会雷达 · 最后确认",
        0x104 | 0x30 | 0x10000,  # Yes/No, default No, warning, foreground
    )
    if answer == 6:
        for path in folders:
            shutil.rmtree(path)


def main(action):
    # Setup holds an exclusive handle to instance.lock for this entire operation.
    profile = windows_profile()
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.restype = ctypes.c_void_p
        handle = kernel.CreateFileW(str(profile / "instance.lock"), 0x80000000, 7, None, 3, 0, None)
        if handle != ctypes.c_void_p(-1).value:
            kernel.CloseHandle(ctypes.c_void_p(handle))
            return 2
        if ctypes.get_last_error() != 32:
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
