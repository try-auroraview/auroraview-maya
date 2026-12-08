"""Execute installed-wheel Sync/Signal contracts in a real Maya standalone host."""

from __future__ import annotations

import argparse
import json
import sys
import unittest
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", required=True, type=Path)
    parser.add_argument("--core", required=True, type=Path)
    parser.add_argument("--dependencies", type=Path)
    parser.add_argument("--maya-version", required=True)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    wheel = args.wheel.resolve(strict=True)
    core = args.core.resolve(strict=True)
    sys.path.insert(0, str(core / "python"))
    sys.path.insert(0, str(wheel))
    if args.dependencies:
        sys.path.insert(0, str(args.dependencies.resolve(strict=True)))

    import maya.standalone

    maya.standalone.initialize(name="python")
    try:
        from maya import cmds

        import auroraview_maya

        if not str(auroraview_maya.__file__).startswith(str(wheel)):
            raise RuntimeError("Native gate must import the candidate wheel")
        if cmds.about(version=True) != args.maya_version:
            raise RuntimeError("Unexpected Maya version: " + cmds.about(version=True))
        suite = unittest.defaultTestLoader.discover(
            str(Path(__file__).resolve().parents[1] / "tests" / "native"), pattern="*_checks.py"
        )
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        accepted = result.wasSuccessful() and result.testsRun == 5 and not result.skipped
        report = {
            "accepted": accepted,
            "maya": cmds.about(version=True),
            "python": sys.version.split()[0],
            "batch": cmds.about(batch=True),
            "tests": result.testsRun,
            "skips": len(result.skipped),
            "installed_adapter": True,
            "real_maya": True,
            "native_qt_signals": True,
            "core_source": True,
            "native_webview": False,
            "ui_idle_dispatch": False,
        }
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print("RESULT_JSON=" + json.dumps(report, sort_keys=True), flush=True)
        return 0 if accepted else 1
    finally:
        maya.standalone.uninitialize()


if __name__ == "__main__":
    sys.exit(main())
