"""Phased, non-blocking real-Maya acceptance probes; never modify scene content."""

from __future__ import annotations

import importlib.util
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict

_state: Dict[str, Any] = globals().get("_state", {})

_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
body{background:#20232a;color:#f5f7fa;font:16px sans-serif;padding:24px}
h1{font-size:23px} #status{padding:16px;background:#303641;border-radius:8px}
</style></head><body><h1>AuroraView native acceptance</h1>
<p>Maya owner-thread RPC and Qt binding lifecycle</p><div id="status">Connecting...</div>
<script>
let started=false;
async function probe(){
 if(started||!window.auroraview||!window.auroraview.call)return;
 started=true;
 try {
  const owner=await auroraview.call('accept.owner', {value:37});
  const written=await auroraview.call('qt.set_property',
   {object_id:'amount',property:'value',value:37});
  const read=await auroraview.call('qt.get_property',
   {object_id:'amount',property:'value'});
  await auroraview.call('accept.report',{owner:owner,written:written,read:read});
  document.getElementById('status').textContent='PASS: host RPC and Qt property = 37';
 } catch(error) {
  document.getElementById('status').textContent='FAIL: '+error;
  await auroraview.call('accept.report',{error:String(error)});
 }
}
window.addEventListener('auroraviewready',probe);
setInterval(probe,100);
</script></body></html>"""


def _panel_resources(dock: Any) -> None:
    from auroraview.integration.qt.bridge import QtObjectBridge
    from qtpy.QtWidgets import QSpinBox

    from auroraview_maya.scene_events import MayaScriptJobManager

    execution = _state["_panel_runtime"].execution
    spin = QSpinBox(dock._container_widget)
    spin.setObjectName("AuroraViewAcceptanceAmount")
    spin.setRange(0, 100)
    dock._container_widget.layout().addWidget(spin)
    bridge = QtObjectBridge(dock.widget, executor=execution)
    bridge.bind("amount", spin, properties=["value"], signals=["valueChanged"])
    jobs = MayaScriptJobManager(parent_control=dock.control_name, executor=execution)
    jobs.watch("SelectionChanged", lambda _name: None)
    dock.add_cleanup(jobs.kill_all)
    dock.add_cleanup(bridge.dispose)
    _state["_panel_bridge"] = bridge
    _state["_panel_jobs"] = jobs
    _state["_panel_spin"] = spin
    _state["_panel_view"] = dock.widget
    _state["panel"]["job_ids"] = jobs.job_ids


def start_panel() -> Dict[str, Any]:
    """Create one native workspaceControl with actual WebView2 and Qt bindings."""
    from auroraview_maya import show_frontend
    from auroraview_maya.runtime import MayaRuntime

    state = {"owner": threading.get_ident(), "closes": 0, "rpc": [], "browser": []}
    _state["panel"] = state

    def owner(value: int) -> Dict[str, Any]:
        result = {"thread": threading.get_ident(), "value": value}
        state["rpc"].append(result)
        return result

    def report(**result: Any) -> bool:
        state["browser"].append(result)
        return True

    def closed() -> None:
        state["closes"] += 1

    runtime = MayaRuntime({})
    _state["_panel_runtime"] = runtime
    dock = show_frontend(
        "AuroraViewNativeAcceptance",
        html=_HTML,
        title="AuroraView native acceptance",
        initial_width=440,
        initial_height=500,
        bindings={"accept.owner": owner, "accept.report": report},
        on_close=closed,
        executor=runtime.execution,
    )
    _state["_panel"] = dock
    _panel_resources(dock)
    return panel_status()


def panel_status() -> Dict[str, Any]:
    """Read native cleanup evidence, retaining old view references only for tests."""
    from maya import cmds

    dock = _state["_panel"]
    state = dict(_state["panel"])
    state["open"] = dock.is_open()
    state["view_alive"] = _state["_panel_view"].is_alive
    state["jobs_alive"] = [job for job in state["job_ids"] if cmds.scriptJob(exists=job)]
    state["bridge_disposed"] = _state["_panel_bridge"]._disposed
    state["bound_qt_methods"] = [
        name
        for name in ("qt.list_objects", "qt.get_property", "qt.set_property", "qt.invoke")
        if _state["_panel_view"].is_method_bound(name)
    ]
    return state


def reopen_panel() -> Dict[str, Any]:
    """Check a previous opening's native close callback cannot close its successor."""
    dock = _state["_panel"]
    old = dock._session
    dock.show()
    _panel_resources(dock)
    dock._release_widget(old)
    assert dock.is_open(), "Stale close callback closed the reopened control"
    _state["panel"]["stale_close_ignored"] = True
    return panel_status()


def native_close_panel() -> Dict[str, Any]:
    """Exercise Maya's own close command, including its registered callback."""
    from maya import cmds

    cmds.workspaceControl(_state["_panel"].control_name, edit=True, close=True)
    return panel_status()


def reload_panel_code() -> Dict[str, Any]:
    import importlib

    import auroraview_maya.docking
    import auroraview_maya.frontend

    if "_panel" in _state:
        _state["_panel"].close()
    importlib.reload(auroraview_maya.docking)
    importlib.reload(auroraview_maya.frontend)
    return {"reloaded": True}


def close_borrowed_panel() -> Dict[str, Any]:
    """Retain a borrowed native widget across destruction of its Maya container."""
    from qtpy.QtWidgets import QLabel, QWidget

    from auroraview_maya.docking import MayaWorkspaceDock

    original = QWidget()
    child = QLabel("Borrowed native widget", original)
    dock = MayaWorkspaceDock(
        "AuroraViewBorrowedAcceptance",
        "Borrowed widget acceptance",
        widget=child,
        owns_widget=False,
        executor=_state["_panel_runtime"].execution,
    ).show()
    dock.close()
    _state["_borrowed"] = (original, child)
    return {"close_requested": True}


def verify_borrowed_panel() -> Dict[str, Any]:
    try:
        import shiboken6 as shiboken
    except ImportError:
        import shiboken2 as shiboken

    original, child = _state.pop("_borrowed")
    result = {"alive": shiboken.isValid(child), "parent_restored": child.parent() is original}
    assert all(result.values()), result
    original.deleteLater()
    _state["borrowed"] = result
    return result


def close_panel_worker() -> Dict[str, Any]:
    """Close through the public API from a worker, leaving Maya's loop unblocked."""
    dock = _state["_panel"]

    def worker() -> None:
        try:
            dock.close()
            _state["panel"]["worker_close_done"] = True
        except Exception as error:
            _state["panel"]["worker_close_error"] = repr(error)

    threading.Thread(target=worker, daemon=True, name="auroraview-native-close").start()
    return {"started": True}


def start_threads() -> Dict[str, Any]:
    """Start real host-dispatch work; return so Maya can service its event loop."""
    from maya import cmds

    from auroraview_maya._execution import create_runtime
    from auroraview_maya.scene_events import maya_undo_chunk

    runtime = create_runtime()
    owner = threading.get_ident()
    state = {"owner": owner, "results": [], "errors": [], "done": False}
    _state["threads"] = state
    assert runtime.is_host_thread()
    assert runtime.call(threading.get_ident) == owner

    def oracle() -> Dict[str, Any]:
        return {"thread": threading.get_ident(), "maya": str(cmds.about(version=True))}

    def worker() -> None:
        try:
            assert not runtime.is_host_thread()
            for _index in range(20):
                state["results"].append(runtime.call(oracle, timeout=3))
            try:
                with maya_undo_chunk("AuroraViewNativeRejectedWorker"):
                    raise AssertionError("Worker entered an undo chunk")
            except RuntimeError as error:
                state["undo_rejected"] = "owner thread" in str(error)
        except Exception as error:
            state["errors"].append(repr(error))
        finally:
            runtime.close()
            state["done"] = True

    threading.Thread(target=worker, name="auroraview-native-dispatch", daemon=True).start()
    return {"started": True, "owner": owner}


def start_sidecar(executable: str) -> Dict[str, Any]:
    """Exercise the real Rust relay and guardian while Maya services host RPC."""
    import signal

    from auroraview.runtime import RuntimeClient
    from maya import cmds

    from auroraview_maya.runtime import MayaRuntime

    owner = threading.get_ident()
    state = {"done": False, "owner": owner, "calls": [], "errors": []}
    _state["sidecar"] = state

    def owner_query() -> Dict[str, Any]:
        return {"thread": threading.get_ident(), "maya": str(cmds.about(version=True))}

    runtime = MayaRuntime({"owner": owner_query})
    endpoint = runtime.start_sidecar(executable)
    client = RuntimeClient(endpoint)
    state["first_pid"] = client.call("runtime.sidecar_health")["sidecar_pid"]
    _state["_runtime"] = runtime

    def worker() -> None:
        try:
            for _index in range(10):
                state["calls"].append(client.call("owner", timeout=3))
            assert all(item["thread"] == owner for item in state["calls"])
            os.kill(state["first_pid"], signal.SIGTERM)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                try:
                    health = client.call("runtime.sidecar_health", timeout=0.25)
                    if health["sidecar_pid"] != state["first_pid"]:
                        state["restarted_pid"] = health["sidecar_pid"]
                        break
                except (OSError, RuntimeError):
                    pass
                time.sleep(0.05)
            assert state.get("restarted_pid"), "Guardian did not restart its child"
            state["after_restart"] = client.call("owner", timeout=3)
            assert state["after_restart"]["thread"] == owner
            assert client.call("runtime.health")["owner_pid"] == os.getpid()
            state["same_host"] = True
            runtime.close()
            state["execution_closed"] = runtime.execution.closed
            try:
                client.call("runtime.sidecar_health", timeout=0.25)
            except (OSError, RuntimeError):
                state["endpoint_closed"] = True
            else:
                raise AssertionError("Sidecar still accepts calls after close")
        except Exception as error:
            state["errors"].append(repr(error))
        finally:
            runtime.close()
            state["done"] = True

    threading.Thread(target=worker, name="auroraview-native-sidecar", daemon=True).start()
    return {"started": True, "first_pid": state["first_pid"], "owner": owner}


def sidecarkit_probe(test_source: str) -> Dict[str, Any]:
    """Run the packaged native binding tests inside this Maya interpreter."""
    import io
    import unittest

    spec = importlib.util.spec_from_file_location("native_sidecarkit_tests", test_source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=2).run(suite)
    report = {
        "passed": result.wasSuccessful(),
        "tests": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "python": sys.version.split()[0],
    }
    _state["python_extension"] = report
    return report


def deadline_probe() -> Dict[str, Any]:
    """Hold host admission briefly to prove timed-out work never executes later."""
    from auroraview.runtime import RuntimeDeadline

    from auroraview_maya._execution import create_runtime

    runtime = create_runtime()
    state = {"effects": [], "done": False}
    _state["deadline"] = state
    finished = threading.Event()

    def worker() -> None:
        try:
            runtime.call(lambda: state["effects"].append("late"), timeout=0.05)
            state["error"] = "Deadline did not expire"
        except RuntimeDeadline as error:
            state["cancelled_before_start"] = not error.started
        except Exception as error:
            state["error"] = repr(error)
        finally:
            state["done"] = True
            finished.set()

    threading.Thread(target=worker, name="auroraview-native-deadline", daemon=True).start()
    assert finished.wait(0.5), "Deadline worker did not finish"
    runtime.close()
    return dict(state)


def status() -> Dict[str, Any]:
    """Read only serializable probe results; no joins inside the Maya callback."""
    return {name: value for name, value in _state.items() if not name.startswith("_")}


def finish() -> Dict[str, Any]:
    """Assert all host gates and release the fixture's shared execution session."""
    from maya import cmds

    panel = panel_status()
    assert not panel["open"] and not panel["view_alive"], panel
    assert panel["bridge_disposed"] and not panel["bound_qt_methods"], panel
    assert not panel["jobs_alive"] and panel["closes"] == 2, panel
    assert panel["stale_close_ignored"] and panel["worker_close_done"], panel
    threads = _state["threads"]
    assert threads["done"] and not threads["errors"] and threads["undo_rejected"], threads
    assert len(threads["results"]) == 20, threads
    assert all(item["thread"] == threads["owner"] for item in threads["results"]), threads
    assert _state["deadline"]["cancelled_before_start"] and not _state["deadline"]["effects"]
    assert all(_state["borrowed"].values())
    sidecar = _state["sidecar"]
    assert sidecar["done"] and not sidecar["errors"] and sidecar["same_host"], sidecar
    assert sidecar["first_pid"] != sidecar["restarted_pid"], sidecar
    assert sidecar["execution_closed"] and sidecar["endpoint_closed"], sidecar
    binding_tests = _state["python_extension"]
    assert binding_tests["passed"] and binding_tests["tests"] > 0, binding_tests
    _state["_panel_runtime"].close()
    report = {
        "accepted": True,
        "maya": str(cmds.about(version=True)),
        "python": sys.version.split()[0],
        "browser_rpc": True,
        "owner_thread": True,
        "no_late_mutation": True,
        "native_close_cleanup": True,
        "stale_close_ignored": True,
        "worker_close": True,
        "borrowed_widget_restored": True,
        "sidecar_restart": True,
        "sidecarkit_native_tests": binding_tests["tests"],
    }
    _state["result"] = report
    return report


def window_binding() -> Dict[str, Any]:
    """Read only the native main-window identity needed for a CUA grant."""
    from maya import OpenMayaUI

    try:
        import shiboken6 as shiboken
        from PySide6 import QtWidgets
    except ImportError:
        import shiboken2 as shiboken
        from PySide2 import QtWidgets

    pointer = OpenMayaUI.MQtUtil.mainWindow()
    window = shiboken.wrapInstance(int(pointer), QtWidgets.QWidget) if pointer else None
    result = {
        "pid": os.getpid(),
        "qt_main_window_pointer": int(pointer) if pointer else None,
        "hwnd": int(window.winId()) if window else None,
        "thread": threading.get_ident(),
    }
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32.GetThreadDesktop.argtypes = [wintypes.DWORD]
        user32.GetThreadDesktop.restype = wintypes.HANDLE
        user32.GetProcessWindowStation.restype = wintypes.HANDLE
        user32.GetUserObjectInformationW.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
        ]
        for name, handle in (
            ("desktop", user32.GetThreadDesktop(kernel32.GetCurrentThreadId())),
            ("window_station", user32.GetProcessWindowStation()),
        ):
            buffer = ctypes.create_unicode_buffer(256)
            size = wintypes.DWORD()
            if user32.GetUserObjectInformationW(
                handle, 2, buffer, ctypes.sizeof(buffer), ctypes.byref(size)
            ):
                result[name] = buffer.value
    return result


def configure(core_source: str, dependencies: str) -> Dict[str, Any]:
    """Use candidate Python code and an isolated release-native dependency dir."""
    if "auroraview" in sys.modules:
        raise RuntimeError("Core is already loaded; do not replace modules in a live host")
    import hashlib
    import shutil

    package = Path(core_source) / "python" / "auroraview"
    native = Path(dependencies) / "auroraview" / "_core.pyd"
    destination = package / native.name
    if destination.exists():
        if (
            hashlib.sha256(destination.read_bytes()).digest()
            != hashlib.sha256(native.read_bytes()).digest()
        ):
            raise RuntimeError("Candidate native extension differs from the selected wheel")
    else:
        shutil.copy2(str(native), str(destination))
    sys.path.insert(0, str(dependencies))
    sys.path.insert(0, str(package.parent))
    import auroraview
    import auroraview._core
    import qtpy

    result = environment()
    result["core_import_error"] = getattr(auroraview, "_CORE_IMPORT_ERROR", None)
    result["qtpy_version"] = qtpy.__version__
    return result


def environment() -> Dict[str, Any]:
    """Identify the actual host/interpreter before selecting UI tests."""
    from maya import cmds

    modules = {}
    for name in ("auroraview", "auroraview._core", "auroraview_maya", "PySide2", "PySide6"):
        module = sys.modules.get(name)
        if module is not None:
            modules[name] = {
                "file": getattr(module, "__file__", None),
                "version": getattr(module, "__version__", None),
            }
    return {
        "pid": os.getpid(),
        "python": sys.version,
        "executable": sys.executable,
        "maya_version": str(cmds.about(version=True)),
        "batch": bool(cmds.about(batch=True)),
        "thread": threading.get_ident(),
        "modules": modules,
        "qt_platform": os.environ.get("QT_QPA_PLATFORM"),
        "core_spec": str(importlib.util.find_spec("auroraview")),
    }
