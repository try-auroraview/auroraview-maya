"""Run no-SDK contracts against an explicit public Core feature checkout."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import sys
import unittest
from pathlib import Path


def bind_core(core):
    root = Path(__file__).resolve().parents[1]
    provenance = json.loads((root / "PROVENANCE.json").read_text(encoding="utf-8"))
    license_bytes = (core / "LICENSE").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(license_bytes).hexdigest() == provenance["source_files"]["LICENSE"]
    # Extraction history stays immutable even as the source contract evolves.
    original = (
        (root / "src/auroraview_maya/dispatcher.py")
        .read_text(encoding="utf-8")
        .replace(
            "from auroraview.utils.thread_dispatcher.base import ThreadDispatcherBackend",
            "from ..base import ThreadDispatcherBackend",
        )
    )
    assert (
        hashlib.sha256(original.encode()).hexdigest()
        == provenance["source_files"]["python/auroraview/utils/thread_dispatcher/backends/maya.py"]
    )
    required = core / "python/auroraview/integration/qt/bridge.py"
    if not required.is_file():
        raise RuntimeError("Core feature checkout must provide shared Qt bindings and HostRuntime")
    sys.path.insert(0, str(core / "python"))
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", required=True, type=Path)
    parser.add_argument("--installed", action="store_true")
    args = parser.parse_args()
    root = bind_core(args.core.resolve())
    for directory in ("src", "tests", "scripts", "examples"):
        for path in sorted((root / directory).rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            if sys.version_info >= (3, 8):
                ast.parse(source, filename=path.name, feature_version=7)
            else:
                ast.parse(source, filename=path.name)
    paths = [str(args.core.resolve() / "python")]
    if not args.installed:
        sys.path.insert(0, str(root / "src"))
        paths.insert(0, str(root / "src"))
    os.environ["PYTHONPATH"] = os.pathsep.join(paths)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.dont_write_bytecode = True
    print("Gate: explicit Core feature source + mocked Maya scheduling; no native host acceptance")
    print("Python runtime: " + sys.version.split()[0])
    suite = unittest.defaultTestLoader.discover(str(root / "tests"))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {
        "accepted": result.wasSuccessful(),
        "python": sys.version.split()[0],
        "tests": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skips": len(result.skipped),
        "installed_adapter": args.installed,
        "migration_base": json.loads((root / "PROVENANCE.json").read_text())["source_commit"],
        "source_core": os.environ.get("AURORAVIEW_CORE_REV", "explicit-feature-checkout"),
        "real_maya": False,
        "native_webview": False,
        "published_core_dependency": False,
    }
    print("RESULT_JSON=" + json.dumps(report, sort_keys=True))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
