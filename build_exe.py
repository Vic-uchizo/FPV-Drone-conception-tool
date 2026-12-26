"""Build the FPV Drone Conception Tool as a Windows-friendly one-file executable.

Usage:
    python build_exe.py

This script uses only the Python standard library. It will install PyInstaller
from requirements.txt if it is not already available.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path


APP_NAME = "FPVDroneConceptionTool"


def main() -> None:
    project_root = Path(__file__).resolve().parent
    main_script = project_root / "main.py"
    requirements = project_root / "requirements.txt"
    docs_dir = project_root / "docs"
    dist_exe = project_root / "dist" / f"{APP_NAME}.exe"

    if not main_script.exists():
        raise FileNotFoundError(f"Missing entry point: {main_script}")
    if not docs_dir.exists():
        raise FileNotFoundError(f"Missing docs directory: {docs_dir}")

    # Ensure PyInstaller is available (build-time dependency only).
    if importlib.util.find_spec("PyInstaller") is None:
        if not requirements.exists():
            raise FileNotFoundError(
                "PyInstaller is not installed and requirements.txt was not found."
            )
        print("PyInstaller not found. Installing build dependency from requirements.txt...")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", str(requirements)],
            check=True,
            cwd=str(project_root),
        )

    # PyInstaller expects "src;dest" on Windows and "src:dest" elsewhere.
    add_data = f"docs{os.pathsep}docs"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        APP_NAME,
        "--add-data",
        add_data,
        "main.py",
    ]

    print("Building executable with PyInstaller...")
    print("Command:", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=str(project_root))

    print("")
    print("Build complete.")
    print(f"Executable: {dist_exe}")


if __name__ == "__main__":
    main()
