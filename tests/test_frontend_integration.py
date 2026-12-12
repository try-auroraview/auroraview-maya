"""Existing frontends mount through Maya's thread and the public Core API."""

from __future__ import annotations

import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from auroraview.utils.file_protocol import get_auroraview_entry_url
from test_native_maya_capabilities import FakeMayaCmds, FakeSlider, FakeWebView, FakeWidget

from auroraview_maya import create_frontend, embed_frontend, show_frontend
from auroraview_maya.docking import close_all_docks, dock_webview, get_dock
from auroraview_maya.hybrid import QtObjectBridge
from auroraview_maya.qt_utils import wrap_maya_widget
from auroraview_maya.scene_events import MayaScriptJobManager


class FrontendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.html = self.root / "my panel.html"
        self.html.write_text("<h1>Existing UI</h1>", encoding="utf-8")
        self.container = FakeWidget("container")
        self.cmds = FakeMayaCmds()
        maya = types.ModuleType("maya")
        maya.cmds = self.cmds
        self.in_main_thread = False
        owner = self

        class View(FakeWebView):
            def __init__(self, **options):
                owner.assertTrue(owner.in_main_thread)
                super().__init__()
                self.options = options

        core = types.ModuleType("auroraview")
        core.QtWebView = View
        modules = patch.dict(
            "sys.modules", {"auroraview": core, "maya": maya, "maya.cmds": self.cmds}
        )
        modules.start()
        self.addCleanup(modules.stop)
        for target in (
            "auroraview_maya.docking.find_maya_widget",
            "auroraview_maya.frontend.find_maya_widget",
        ):
            mock = patch(target, return_value=self.container)
            mock.start()
            self.addCleanup(mock.stop)
        register = patch("auroraview_maya.register")
        self.register = register.start()
        self.addCleanup(register.stop)

        class Runtime:
            def submit(_self, callback):
                return _self.call(callback)

            def call(_self, callback, *args, **kwargs):
                previous = owner.in_main_thread
                owner.in_main_thread = True
                try:
                    return callback(*args, **kwargs)
                finally:
                    owner.in_main_thread = previous

        dispatcher = patch("auroraview_maya.frontend.create_runtime", Runtime)
        self.runtime_type = Runtime
        dispatcher.start()
        self.addCleanup(dispatcher.stop)
        self.addCleanup(close_all_docks)

    def test_built_frontend_and_api_bind_before_the_view_is_shown(self):
        api = object()

        def callback(value):
            return value + 1

        dock = show_frontend(
            "FrontendTest", frontend=self.html, api=api, bindings={"tools.apply": callback}
        )
        self.assertEqual(dock.widget.options["url"], get_auroraview_entry_url("my%20panel.html"))
        self.assertTrue(Path(dock.widget.options["asset_root"]).samefile(self.root))
        self.assertIs(dock.widget.bound_api, api)
        self.assertEqual(dock.widget.calls["tools.apply"](2), 3)
        self.assertTrue(dock.widget.shown)
        self.register.assert_called_once()

    def test_create_frontend_returns_an_unshown_child_on_the_maya_executor(self):
        (self.root / "index.html").write_text("<div>Panel</div>", encoding="utf-8")
        runtime = self.runtime_type()
        view = create_frontend(
            parent=self.container,
            frontend=self.root,
            embed_mode="child",
            context_menu=False,
            allow_file_protocol=False,
            capture_file_drop=False,
            allow_new_window=False,
            executor=runtime,
        )
        self.register.assert_called_once_with()
        self.assertFalse(view.shown)
        self.assertIs(view.dispatcher.__self__, runtime)
        self.assertIs(view.options["parent"], self.container)
        self.assertEqual(view.options["url"], get_auroraview_entry_url())
        self.assertTrue(Path(view.options["asset_root"]).samefile(self.root))
        self.assertEqual(view.options["embed_mode"], "child")
        for name in (
            "dev_tools",
            "context_menu",
            "capture_file_drop",
            "allow_file_protocol",
            "allow_new_window",
        ):
            self.assertFalse(view.options[name])
        view.close()
        self.assertTrue(view.closed)

    def test_create_frontend_rejects_invalid_inputs_before_registration(self):
        for parent in (None, "namedControl"):
            with self.assertRaises(ValueError):
                create_frontend(parent=parent, html="<p>child</p>")
        with self.assertRaises(ValueError):
            create_frontend(parent=self.container, frontend=self.html, html="<p>child</p>")
        self.register.assert_not_called()

    def test_main_window_can_be_wrapped_as_a_dock_owner(self):
        import maya

        from auroraview_maya import get_maya_main_window

        class MainWindow:
            pass

        ui = types.SimpleNamespace(MQtUtil=types.SimpleNamespace(mainWindow=lambda: 211))
        with patch.object(maya, "OpenMayaUI", ui, create=True), patch(
            "auroraview_maya.qt_utils.create_runtime", self.runtime_type
        ), patch("auroraview_maya.qt_utils.wrap_maya_widget") as wrap:
            self.assertIs(get_maya_main_window(MainWindow), wrap.return_value)
            wrap.assert_called_once_with(211, base_type=MainWindow)
            ui.MQtUtil.mainWindow = lambda: 0
            with self.assertRaises(RuntimeError):
                get_maya_main_window(MainWindow)
            wrap.assert_called_once()

    def test_multiple_panels_can_share_an_explicit_runtime(self):
        runtime = self.runtime_type()
        with patch("auroraview_maya.frontend.create_runtime", side_effect=AssertionError):
            dock = show_frontend("SharedRuntime", html="<p>Shared</p>", executor=runtime)
            view = embed_frontend("NativeControl", html="<p>Embedded</p>", executor=runtime)
        self.assertIs(dock.widget.dispatcher.__self__, runtime)
        self.assertIs(view.dispatcher.__self__, runtime)

    def test_directory_entry_and_native_control_embedding(self):
        (self.root / "index.html").write_text("<div>Panel</div>", encoding="utf-8")
        view = embed_frontend("NativeControl", frontend=self.root)
        self.assertEqual(view.options["url"], get_auroraview_entry_url())
        self.assertTrue(Path(view.options["asset_root"]).samefile(self.root))
        self.assertIn(view, self.container.layout().widgets)

    def test_dock_webview_accepts_an_existing_frontend(self):
        dock = dock_webview("FrontendTest", "Existing frontend", frontend=self.html)
        self.assertEqual(dock.widget.options["url"], get_auroraview_entry_url("my%20panel.html"))
        self.assertNotIn("html", dock.widget.options)

    def test_reopening_a_named_panel_disposes_its_previous_view(self):
        first = show_frontend("FrontendTest", html="<p>First</p>")
        second = show_frontend("FrontendTest", url="http://localhost:5173")
        self.assertTrue(first.widget.closed)
        self.assertIs(get_dock("FrontendTest"), second)
        first.close()
        self.assertIn("FrontendTest", self.cmds.controls)
        self.assertFalse(second.widget.closed)

    def test_same_dock_show_is_idempotent_and_reopen_uses_a_fresh_view(self):
        dock = show_frontend("FrontendTest", frontend=self.html)
        original = dock.widget
        dock.show()
        self.assertIs(dock.widget, original)
        dock.close()
        self.in_main_thread = True
        dock.show()
        self.assertIsNot(dock.widget, original)
        self.assertTrue(original.closed)
        self.assertFalse(dock.widget.closed)

    def test_native_close_runs_the_same_cleanup_once(self):
        closed = []
        dock = show_frontend(
            "FrontendTest", frontend=self.html, on_close=lambda: closed.append(True)
        )
        self.cmds.controls["FrontendTest"]["closeCommand"]()
        dock.close()
        self.assertEqual(closed, [True])
        self.assertTrue(dock.widget.closed)
        self.assertIsNone(get_dock("FrontendTest"))

    def test_invalid_source_and_bindings_fail_before_touching_maya(self):
        for options in (
            {},
            {"url": "http://localhost", "html": "x"},
            {"frontend": self.root},
            {"html": "x", "bindings": {"bad": 3}},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                show_frontend("FrontendTest", **options)
        self.register.assert_not_called()

    def test_failed_binding_removes_partial_native_control(self):
        with patch.object(FakeWebView, "bind_api", side_effect=RuntimeError("binding failed")):
            with self.assertRaisesRegex(RuntimeError, "binding failed"):
                show_frontend("FrontendTest", frontend=self.html, api=object())
        self.assertEqual(self.cmds.controls, {})
        self.assertIsNone(get_dock("FrontendTest"))


class BridgeContractTests(unittest.TestCase):
    def test_pointer_wrapper_matches_the_active_qt_binding(self):
        expected = object()
        shiboken2 = types.ModuleType("shiboken2")
        shiboken2.wrapInstance = lambda pointer, base: expected
        shiboken6 = types.ModuleType("shiboken6")
        shiboken6.wrapInstance = lambda pointer, base: self.fail("Mixed Qt runtimes")
        with patch.dict("sys.modules", {"shiboken2": shiboken2, "shiboken6": shiboken6}):
            with patch(
                "auroraview.integration.qt.appearance.get_qt_binding", return_value=("PySide2", 5)
            ):
                self.assertIs(wrap_maya_widget(123, object), expected)

    def test_core_keyword_payloads_reach_qt_properties_and_methods(self):
        webview = FakeWebView()
        slider = FakeSlider(10)
        bridge = QtObjectBridge(webview)
        bridge.bind("slider", slider, properties=("value",), methods=("reset_to_default",))
        self.assertEqual(
            webview.calls["qt.get_property"](object_id="slider", property="value")["value"], 10
        )
        webview.calls["qt.set_property"](object_id="slider", property="value", value=28)
        self.assertEqual(slider.value(), 28)
        self.assertEqual(
            webview.calls["qt.invoke"](object_id="slider", method="reset_to_default")["result"], 42
        )

    def test_only_declared_properties_are_readable_or_writable(self):
        bridge = QtObjectBridge()
        slider = FakeSlider(10)
        bridge.bind("slider", slider, properties=("value",))
        with self.assertRaises(KeyError):
            bridge.get_property("slider", "_value")
        with self.assertRaises(KeyError):
            bridge.set_property("slider", "_value", 20)
        self.assertEqual(slider.value(), 10)

    def test_a_bridge_cannot_silently_attach_to_a_different_webview(self):
        first, second = FakeWebView(), FakeWebView()
        bridge = QtObjectBridge(first)
        with self.assertRaises(ValueError):
            bridge.attach(second)
        bridge.dispose()
        with self.assertRaises(RuntimeError):
            bridge.bind("slider", FakeSlider())

    def test_repeated_event_watch_does_not_duplicate_jobs_or_callbacks(self):
        cmds = FakeMayaCmds()
        maya = types.ModuleType("maya")
        maya.cmds = cmds
        with patch.dict("sys.modules", {"maya": maya, "maya.cmds": cmds}):
            manager = MayaScriptJobManager()
            seen = []
            first = manager.watch("SelectionChanged", seen.append, coalesce=False)
            second = manager.watch("SelectionChanged", seen.append, coalesce=False)
            self.assertEqual(first, second)
            self.assertEqual(len(cmds.jobs), 1)
            cmds.jobs[first][1]()
            self.assertEqual(seen, ["SelectionChanged"])
            manager.kill_all()
            self.assertEqual(cmds.jobs, {})
