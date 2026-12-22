"""Unit tests for native Maya Qt, docking, hybrid bridge, and scene-event modules."""

from __future__ import annotations

import os
import subprocess
import sys
import types
import unittest
from unittest.mock import patch

from auroraview_maya.docking import (
    MayaWorkspaceDock,
    close_all_docks,
    close_dock,
    get_dock,
    list_docks,
)
from auroraview_maya.hybrid import QtObjectBridge, embed_in_maya_control, embed_in_widget
from auroraview_maya.qt_utils import find_maya_widget, get_maya_theme_tokens
from auroraview_maya.scene_events import MayaScriptJobManager, maya_undo_chunk


class FakeSignal:
    def __init__(self) -> None:
        self._slots = []

    def connect(self, slot) -> None:
        self._slots.append(slot)

    def disconnect(self, slot) -> None:
        self._slots.remove(slot)

    def emit(self, *args) -> None:
        for slot in list(self._slots):
            slot(*args)


class FakeSlider:
    def __init__(self, initial: int = 10) -> None:
        self._value = initial
        self._min = 0
        self._max = 100
        self._enabled = True
        self.valueChanged = FakeSignal()

    def value(self) -> int:
        return self._value

    def setValue(self, val: int) -> None:
        self._value = int(val)
        self.valueChanged.emit(self._value)

    def minimum(self) -> int:
        return self._min

    def maximum(self) -> int:
        return self._max

    def isEnabled(self) -> bool:
        return self._enabled

    def setEnabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)

    def reset_to_default(self) -> int:
        self.setValue(42)
        return 42


class FakeLayout:
    def __init__(self) -> None:
        self.widgets = []
        self.margins = None
        self.spacing = None

    def setContentsMargins(self, left: int, top: int, right: int, bottom: int) -> None:
        self.margins = (left, top, right, bottom)

    def setSpacing(self, spacing: int) -> None:
        self.spacing = spacing

    def addWidget(self, widget) -> None:
        self.widgets.append(widget)


class FakeWidget:
    def __init__(self, name: str = "widget") -> None:
        self.name = name
        self.parent = None
        self.shown = False
        self.closed = False
        self.disposed = False
        self.destroyed = FakeSignal()
        self._layout = FakeLayout()

    def layout(self):
        return self._layout

    def setParent(self, parent) -> None:
        self.parent = parent

    def show(self) -> None:
        self.shown = True

    def close(self) -> None:
        self.closed = True

    def dispose(self) -> None:
        self.disposed = True


class FakeWebView(FakeWidget):
    def __init__(self) -> None:
        super().__init__("webview")
        self.calls = {}
        self.emitted = []
        self.bound_api = None

    def bind_call(self, name: str, handler) -> None:
        self.calls[name] = handler

    def is_method_bound(self, name: str) -> bool:
        return name in self.calls

    def unbind_call(self, name: str, handler=None) -> bool:
        if name not in self.calls or (handler is not None and self.calls[name] is not handler):
            return False
        del self.calls[name]
        return True

    def bind_api(self, api) -> None:
        self.bound_api = api

    def set_call_dispatcher(self, dispatcher) -> None:
        self.dispatcher = dispatcher

    def emit(self, event: str, payload) -> None:
        self.emitted.append((event, payload))


class FakeMayaCmds:
    def __init__(self) -> None:
        self.controls = {}
        self.jobs = {}
        self._next_job = 100
        self.undo_events = []

    def workspaceControl(self, name: str, **kwargs):
        if kwargs.get("query") and kwargs.get("exists"):
            return name in self.controls
        if kwargs.get("edit"):
            self.controls[name].update(kwargs)
            return name
        self.controls[name] = dict(kwargs)
        return name

    def deleteUI(self, name: str, **_kwargs) -> None:
        self.controls.pop(name, None)

    def undoInfo(self, **kwargs) -> None:
        if kwargs.get("openChunk"):
            self.undo_events.append(("open", kwargs.get("chunkName")))
        elif kwargs.get("closeChunk"):
            self.undo_events.append(("close", None))

    def scriptJob(self, **kwargs):
        if "exists" in kwargs:
            return kwargs["exists"] in self.jobs
        if "kill" in kwargs:
            self.jobs.pop(kwargs["kill"], None)
            return True
        self._next_job += 1
        self.jobs[self._next_job] = kwargs["event"]
        return self._next_job


class LazyImportTests(unittest.TestCase):
    def test_import_package_never_loads_maya_or_qt(self):
        script = (
            "import sys\n"
            "import auroraview_maya\n"
            "assert 'auroraview' not in sys.modules\n"
            "for mod in ('maya', 'maya.cmds', 'maya.utils', 'qtpy', 'PySide2', 'PySide6'):\n"
            "    assert mod not in sys.modules, f'Unexpectedly imported {mod}'\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            env=os.environ.copy(),
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class QtBridgeTests(unittest.TestCase):
    def test_bidirectional_property_sync_and_loop_guard(self):
        webview = FakeWebView()
        slider = FakeSlider(15)
        bridge = QtObjectBridge(webview)
        snap = bridge.bind("light_slider", slider, methods=("reset_to_default",))

        self.assertEqual(snap["class_name"], "FakeSlider")
        self.assertEqual(snap["values"]["value"], 15)
        self.assertIn("qt.list_objects", webview.calls)
        self.assertIn("qt.set_property", webview.calls)

        # Native Qt signal -> emitted to WebView
        slider.setValue(30)
        self.assertEqual(len(webview.emitted), 1)
        event_name, payload = webview.emitted[0]
        self.assertEqual(event_name, "qt.signal")
        self.assertEqual(payload["object_id"], "light_slider")
        self.assertEqual(payload["signal"], "valueChanged")
        self.assertEqual(payload["values"]["value"], 30)

        # WebView -> Qt mutation must NOT echo a duplicate qt.signal back to WebView
        res = webview.calls["qt.set_property"](
            {"object_id": "light_slider", "property": "value", "value": 45}
        )
        self.assertTrue(res["ok"])
        self.assertEqual(slider.value(), 45)
        self.assertEqual(len(webview.emitted), 1)

        # Allowlisted method invocation works; unlisted method is blocked
        inv = webview.calls["qt.invoke"](
            {"object_id": "light_slider", "method": "reset_to_default"}
        )
        self.assertEqual(inv["result"], 42)
        with self.assertRaises(PermissionError):
            bridge.invoke("light_slider", "setEnabled", [False])

        # Dispose disconnects signals cleanly
        bridge.dispose()
        slider.setValue(99)
        self.assertEqual(len(webview.emitted), 2)  # Only the earlier reset_to_default emitted

    def test_embed_in_widget_and_maya_control(self):
        parent = FakeWidget("custom_qt_panel")
        view = FakeWebView()
        mounted = embed_in_widget(parent, webview=view, margins=4)
        self.assertIs(mounted, view)
        self.assertIs(view.parent, parent)
        self.assertTrue(view.shown)
        self.assertEqual(parent.layout().margins, (4, 4, 4, 4))
        self.assertEqual(parent.layout().widgets, [view])

        maya_ctrl = FakeWidget("MayaOutliner")
        with patch("auroraview_maya.hybrid.find_maya_widget", return_value=maya_ctrl):
            view2 = FakeWebView()
            embed_in_maya_control("outlinerPanel1", webview=view2)
            self.assertIs(view2.parent, maya_ctrl)
            self.assertIn(view2, maya_ctrl.layout().widgets)

        with patch("auroraview_maya.hybrid.find_maya_widget", return_value=None):
            with self.assertRaises(LookupError):
                embed_in_maya_control("missingControl")


class DockingTests(unittest.TestCase):
    def setUp(self):
        close_all_docks()
        self.cmds = FakeMayaCmds()
        self.maya_mod = types.ModuleType("maya")
        self.maya_mod.cmds = self.cmds
        self.patcher = patch.dict(
            sys.modules,
            {"maya": self.maya_mod, "maya.cmds": self.cmds},
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.addCleanup(close_all_docks)

    def test_workspace_control_lifecycle_and_redock(self):
        container = FakeWidget("workspaceControlContainer")
        widget = FakeWebView()
        closed_flag = []

        with patch("auroraview_maya.docking.find_maya_widget", return_value=container):
            dock = MayaWorkspaceDock(
                "AVTestDock",
                "AuroraView Test",
                widget,
                area="left",
                on_close=lambda: closed_flag.append(True),
            ).show()

            self.assertTrue(dock.is_open())
            self.assertIs(get_dock("AVTestDock"), dock)
            self.assertEqual(list_docks(), ["AVTestDock"])
            self.assertEqual(self.cmds.controls["AVTestDock"]["dockToMainWindow"], ["left", False])
            self.assertIn(widget, container.layout().widgets)

            dock.redock(tab_to_control=("Outliner", -1))
            self.assertEqual(self.cmds.controls["AVTestDock"]["tabToControl"], ["Outliner", -1])

            dock.redock(area="floating")
            self.assertTrue(self.cmds.controls["AVTestDock"]["floating"])

            self.assertTrue(close_dock("AVTestDock"))
            self.assertFalse(dock.is_open())
            self.assertTrue(widget.closed)
            self.assertTrue(widget.disposed)
            self.assertEqual(closed_flag, [True])
            self.assertEqual(list_docks(), [])


class SceneEventsAndThemeTests(unittest.TestCase):
    def test_undo_chunk_closes_even_on_exception(self):
        cmds = FakeMayaCmds()
        maya_mod = types.ModuleType("maya")
        maya_mod.cmds = cmds
        with patch.dict(sys.modules, {"maya": maya_mod, "maya.cmds": cmds}):
            with maya_undo_chunk("TestChunk"):
                pass
            with self.assertRaises(RuntimeError):
                with maya_undo_chunk("FailChunk"):
                    raise RuntimeError("boom")
        self.assertEqual(
            cmds.undo_events,
            [("open", "TestChunk"), ("close", None), ("open", "FailChunk"), ("close", None)],
        )

    def test_script_job_manager_coalesces_and_cleans_up(self):
        cmds = FakeMayaCmds()
        deferred = []
        utils_mod = types.ModuleType("maya.utils")
        utils_mod.executeDeferred = deferred.append
        maya_mod = types.ModuleType("maya")
        maya_mod.cmds = cmds
        maya_mod.utils = utils_mod

        seen = []
        with patch.dict(
            sys.modules,
            {"maya": maya_mod, "maya.cmds": cmds, "maya.utils": utils_mod},
        ):
            mgr = MayaScriptJobManager()
            job_id = mgr.watch("SelectionChanged", seen.append, coalesce=True)
            self.assertIn(job_id, mgr.job_ids)

            handler = cmds.jobs[job_id][1]
            handler()
            handler()
            handler()
            self.assertEqual(len(deferred), 1)
            deferred.pop(0)()
            self.assertEqual(seen, ["SelectionChanged"])

            killed = mgr.kill_all()
            self.assertEqual(killed, 1)
            self.assertTrue(mgr.is_disposed)
            self.assertEqual(cmds.jobs, {})

    def test_theme_tokens_and_find_maya_widget_fallback(self):
        tokens = get_maya_theme_tokens()
        self.assertTrue(tokens["bg"].startswith("#"))
        self.assertIn("accent", tokens)

        omui = types.ModuleType("maya.OpenMayaUI")

        class FakeMQtUtil:
            @staticmethod
            def findControl(_name):
                return None

            @staticmethod
            def findLayout(_name):
                return None

            @staticmethod
            def findWindow(_name):
                return None

        omui.MQtUtil = FakeMQtUtil
        maya_mod = types.ModuleType("maya")
        maya_mod.OpenMayaUI = omui
        with patch.dict(sys.modules, {"maya": maya_mod, "maya.OpenMayaUI": omui}):
            self.assertIsNone(find_maya_widget("nonExistent"))
