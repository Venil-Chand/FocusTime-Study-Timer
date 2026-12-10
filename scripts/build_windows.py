"""Build a Windows x64 one-folder release from the locked packaging environment."""
import hashlib
from pathlib import Path
import platform
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def main():
    if sys.platform != "win32" or platform.machine().upper() != "AMD64":
        raise SystemExit("Use Windows x64 for this build.")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--onedir", "--windowed", "--noupx", "--name", "FocusTime",
                    "--specpath", "build", "--collect-data", "customtkinter",
                    "--icon", str(ROOT / "packaging/FocusTime.ico"),
                    "--add-data", f"{ROOT / 'packaging/FocusTime.ico'};.",
                    "--version-file", str(ROOT / "packaging/version.txt"),
                    str(ROOT / "desktop.py")], cwd=ROOT, check=True)
    package = DIST / "FocusTime"
    for name in ("FocusTime.exe", "_internal/FocusTime.ico"):
        if not (package / name).is_file():
            raise RuntimeError(f"Missing packaged file: {name}")
    archive = DIST / "FocusTime-1.0.0-windows-x64.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as out:
        for path in sorted(package.rglob("*")):
            if path.is_file():
                out.write(path, path.relative_to(DIST))
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")


if __name__ == "__main__":
    main()
