"""Validate the exact ZIP, launch the normal GUI, then exercise its frozen controls."""
import ctypes
from ctypes import wintypes
import hashlib
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile


def wait_for_window(pid):
    user = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    found = []
    @callback_type
    def visit(hwnd, unused):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(128)
            user.GetWindowTextW(hwnd, title, len(title))
            if title.value == "FocusTime":
                found.append(hwnd)
        return True
    for _ in range(120):
        user.EnumWindows(visit, 0)
        if found:
            return found[0]
        time.sleep(0.5)
    raise RuntimeError("FocusTime window did not appear")


def main():
    archive = Path(__file__).resolve().parents[1] / "dist/FocusTime-1.0.0-windows-x64.zip"
    with archive.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == archive.with_suffix(".zip.sha256").read_text().split()[0]
    with TemporaryDirectory(prefix="FocusTime extracted package ") as folder:
        with ZipFile(archive) as zip_file:
            zip_file.extractall(folder)
        exe = Path(folder) / "FocusTime/FocusTime.exe"
        profile = Path(folder) / "Test User"
        profile.mkdir()
        env = dict(os.environ, USERPROFILE=str(profile), MPLCONFIGDIR=str(profile / "mpl"),
                   PATH=str(Path(os.environ["SystemRoot"]) / "System32"))
        for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
            env.pop(key, None)
        process = subprocess.Popen([exe], cwd=profile, env=env)
        try:
            hwnd = wait_for_window(process.pid)
            ctypes.windll.user32.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0)
            assert process.wait(timeout=30) == 0
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        subprocess.run([exe, "--smoke-test"], env=env, cwd=profile, check=True, timeout=180)
    print("Verified ZIP checksum, normal window launch, timer controls, history, charts, CSV, themes and restart.")


if __name__ == "__main__":
    main()
