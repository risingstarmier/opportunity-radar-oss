"""Exercise only the QA uninstaller and its confirmation dialog, on disposable data."""

import ctypes as ct
import os
import shutil
import subprocess
import time
from pathlib import Path

base = Path(os.environ["LOCALAPPDATA"]) / "OR-Phase4-Sandbox"
profile = base / "OpportunityRadar"
install = base / "Programs/OpportunityRadar"
test_copy = base / "qa-uninstall.exe"
setup = Path("dist/Setup-QA.exe").resolve()
u = ct.windll.user32
enum_callback = ct.WINFUNCTYPE(ct.c_int, ct.c_void_p, ct.c_void_p)


def windows(parent=0):
    items = []
    callback = enum_callback(lambda hwnd, _: items.append(hwnd) or 1)
    if parent:
        u.EnumChildWindows(parent, callback, 0)
    else:
        u.EnumWindows(callback, 0)
    return items


def pid(hwnd):
    result = ct.c_uint()
    u.GetWindowThreadProcessId(hwnd, ct.byref(result))
    return result.value


def title(hwnd):
    buf = ct.create_unicode_buffer(1024)
    u.SendMessageTimeoutW(hwnd, 13, len(buf), buf, 2, 300, None)
    return buf.value


def respond(delete):
    if not (install / "radar.install").read_bytes().startswith(b"OpportunityRadar-Phase4-QA"):
        raise RuntimeError("Only run on QA")
    if (profile / "opportunity-radar.cmd").read_text(encoding="utf8").strip() != "legacy":
        raise RuntimeError("Missing disposable profile marker")
    shutil.copyfile(install / "Uninstall.exe", test_copy)
    process = subprocess.Popen([test_copy, "_?=" + str(install)])
    first = second = False
    last_click = 0
    deadline = time.monotonic() + 60
    while process.poll() is None:
        time.sleep(0.2)
        if time.monotonic() > deadline:
            raise RuntimeError("Uninstaller did not finish")
        for hwnd in windows():
            if not u.IsWindowVisible(hwnd) or not u.IsWindowEnabled(hwnd):
                continue
            if pid(hwnd) == process.pid:
                text = " ".join(title(child) for child in windows(hwnd))
                if "是否同时删除个人数据" in text and not first:
                    first = True
                    print("First confirmation: request deletion", flush=True)
                    u.PostMessageW(u.GetDlgItem(hwnd, 6), 245, 0, 0)
                elif "机会雷达 QA" in title(hwnd) and time.monotonic() - last_click > 1:
                    btn = u.GetDlgItem(hwnd, 1)
                    if btn and u.IsWindowEnabled(btn) and u.IsWindowVisible(btn):
                        print("Wizard:", title(btn), flush=True)
                        u.PostMessageW(btn, 245, 0, 0)
                        last_click = time.monotonic()
            elif (
                first and not second and u.GetWindowTextLengthW(hwnd) == len("机会雷达 · 最后确认")
            ):
                if title(hwnd) != "机会雷达 · 最后确认":
                    continue
                text = " ".join(title(child) for child in windows(hwnd))
                if str(profile) not in text or "确定永久删除" not in text:
                    raise RuntimeError("Refusing to act on a different profile")
                second = True
                print("Final confirmation:", delete, flush=True)
                u.PostMessageW(u.GetDlgItem(hwnd, 6 if delete else 7), 245, 0, 0)
    assert first and second and process.returncode == 0
    assert not install.exists()
    for name in ["source-packs", "data", "upgrade-backups"]:
        assert (profile / name).exists() != delete
    assert (profile / "opportunity-radar.cmd").read_text(encoding="utf8").strip() == "legacy"
    test_copy.unlink()
    print("PASS second decision and preservation of unrelated files", flush=True)


if __name__ == "__main__":
    respond(False)
    subprocess.run([setup, "/S"], check=True)
    respond(True)
