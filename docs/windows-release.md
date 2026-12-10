# FocusTime 1.0.0 Windows release candidate

This first Windows x64 package includes the timer dashboard, Analytics, History and Settings in light and dark themes. The download includes Python, Tk, CustomTkinter assets, Matplotlib fonts and Pillow. The version appears under Settings → Appearance.

## Build and verify

Use 64-bit CPython 3.14.11 in a fresh Windows virtual environment. From the repository root run:

```powershell
python -m pip install --only-binary=:all: -r requirements.txt -r packaging/requirements-windows.txt
python -m pip check
python -m unittest discover -s tests -v
python scripts/build_windows.py
python scripts/check_windows.py
```

The check extracts the ZIP to a temporary path containing spaces, launches the executable with an isolated home and system-only PATH, exercises its controls with a simulated clock and sample records, and starts a second process to verify saved state. It substitutes a temporary destination for the CSV file picker.

## Review and publication

The Windows package workflow attaches the tested ZIP and matching SHA-256 file to the run. Download and extract the Actions artifact to get both files. After merge, run the workflow on the approved main commit, compare the checksum with `Get-FileHash .\FocusTime-1.0.0-windows-x64.zip`, and review the package on the target Windows system. Once the maintainer approves publication, create the v1.0.0 tag at that tested commit and attach that run's ZIP and checksum to the release. Each build has its own checksum.

## Installation and troubleshooting

Extract the whole application ZIP and open FocusTime.exe inside the FocusTime folder. Keep the executable and its adjacent _internal directory together. If launching fails, extract again into a writable folder and check the checksum against the file from the same build. Windows SmartScreen may warn because this candidate is unsigned. Verify the download source and checksum and follow your device administrator's policy.

History, settings and rotating desktop diagnostics live under `%USERPROFILE%\.focustime`. Existing installations and the optional study-summary plugin use this same location. Back up this folder with the app closed. Replacing the extracted program folder preserves your data. If a settings file is damaged, close FocusTime and rename preferences.json to keep a copy before starting again. If history cannot be read, back up the folder before inspecting the JSON records. The desktop error log is under logs\desktop.log.
