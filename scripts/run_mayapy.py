"""Launch a bounded, isolated mayapy process without touching Maya's user setup."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--mayapy")
    target.add_argument("--docker-image")
    args, arguments = parser.parse_known_args()
    if args.docker_image:
        root = Path(__file__).resolve().parents[1]
        command = [
            "docker",
            "run",
            "--rm",
            "--init",
            "-v",
            str(root) + ":/workspace",
            "-w",
            "/workspace",
            "-e",
            "MAYA_APP_DIR=/tmp/auroraview-mayapy",
            "-e",
            "PYTHONNOUSERSITE=1",
            "-e",
            "PYTHONIOENCODING=utf-8",
            "--entrypoint",
            "/usr/autodesk/maya/bin/mayapy",
            args.docker_image,
            "scripts/mayapy_checks.py",
        ]
        return subprocess.run(command + arguments, timeout=300).returncode
    with tempfile.TemporaryDirectory(prefix="auroraview-mayapy-") as directory:
        environment = os.environ.copy()
        for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "CONDA_PREFIX"):
            environment.pop(key, None)
        environment["MAYA_APP_DIR"] = directory
        environment["PYTHONNOUSERSITE"] = "1"
        environment["PYTHONIOENCODING"] = "utf-8"
        command = [args.mayapy, str(Path(__file__).with_name("mayapy_checks.py"))]
        command.extend(arguments)
        completed = subprocess.run(command, env=environment, timeout=120)
        return completed.returncode


if __name__ == "__main__":
    sys.exit(main())
