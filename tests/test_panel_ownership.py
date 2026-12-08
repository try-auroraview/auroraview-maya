"""Panel ownership and threading through the real Core execution contract."""

import sys
import threading
import unittest
from unittest.mock import patch

from test_dispatcher import FakeMaya
from test_native_maya_capabilities import FakeMayaCmds, FakeWebView, FakeWidget

from auroraview_maya.docking import MayaWorkspaceDock, close_all_docks
from auroraview_maya.host import MayaHostAdapter
from auroraview_maya.scene_events import MayaScriptJobManager, maya_undo_chunk


class PanelOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.sdk = FakeMaya()
        self.cmds = FakeMayaCmds()
        self.sdk.maya.cmds = self.cmds
        self.modules = patch.dict(
            sys.modules,
            {
                "maya": self.sdk.maya,
                "maya.cmds": self.cmds,
                "maya.utils": self.sdk.utils,
            },
        )
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.container = patch(
            "auroraview_maya.docking.find_maya_widget", return_value=FakeWidget("container")
        )
        self.container.start()
        self.addCleanup(self.container.stop)
        self.addCleanup(close_all_docks)

    def dock(self, **options):
        return MayaWorkspaceDock("OwnershipTest", "Test", **options).show()

    def test_close_from_worker_mutates_ui_only_on_host(self):
        owners = []
        original = self.cmds.deleteUI

        def delete(*args, **kwargs):
            owners.append(threading.get_ident())
            original(*args, **kwargs)

        self.cmds.deleteUI = delete
        view = FakeWebView()
        dock = self.dock(widget=view)
        worker = threading.Thread(target=dock.close)
        worker.start()
        self.assertTrue(self.sdk.enqueued.wait(2))
        self.assertFalse(view.closed)
        self.sdk.pump()
        worker.join(2)
        self.assertEqual(owners, [self.sdk.owner])
        self.assertTrue(view.closed)

    def test_old_native_close_cannot_close_a_reopened_panel(self):
        dock = self.dock(widget_factory=lambda _: FakeWebView())
        stale_callback = self.cmds.controls[dock.control_name]["closeCommand"]
        dock.close()
        dock.show()
        current = dock.widget
        stale_callback()
        self.assertTrue(dock.is_open())
        self.assertFalse(current.closed)

    def test_version_query_from_worker_runs_on_the_host(self):
        self.cmds.about = lambda **_kwargs: threading.get_ident()
        results = []
        host = MayaHostAdapter()
        worker = threading.Thread(target=lambda: results.append(host.version()))
        worker.start()
        self.assertTrue(self.sdk.enqueued.wait(2))
        self.sdk.pump()
        worker.join(2)
        self.assertEqual(results, [str(self.sdk.owner)])

    def test_undo_context_rejects_a_worker_before_opening_a_chunk(self):
        errors = []

        def request():
            try:
                with maya_undo_chunk():
                    self.fail("The body must not run on the worker")
            except RuntimeError as error:
                errors.append(error)

        worker = threading.Thread(target=request)
        worker.start()
        worker.join(2)
        self.assertEqual(len(errors), 1)
        self.assertEqual(self.cmds.undo_events, [])

    def test_borrowed_widget_is_not_disposed(self):
        view = FakeWebView()
        dock = self.dock(widget=view, owns_widget=False)
        dock.close()
        self.assertFalse(view.closed)
        self.assertFalse(view.disposed)

    def test_native_container_destruction_releases_bindings_without_close_command(self):
        view = FakeWebView()
        dock = self.dock(widget=view)
        cleanups = []
        dock.add_cleanup(lambda: cleanups.append("released"))
        dock._container_widget.destroyed.emit()
        dock._container_widget.destroyed.emit()
        self.assertTrue(view.closed)
        self.assertEqual(cleanups, ["released"])
        self.assertFalse(dock.is_open())

    def test_closing_panel_cancels_owned_scene_subscriptions(self):
        dock = self.dock(widget=FakeWebView())
        jobs = MayaScriptJobManager(executor=dock._executor)
        seen = []
        job = jobs.watch("SelectionChanged", seen.append)
        dock.add_cleanup(jobs.kill_all)
        self.cmds.jobs[job][1]()
        dock.close()
        self.sdk.pump()
        self.assertEqual(self.cmds.jobs, {})
        self.assertEqual(seen, [])


if __name__ == "__main__":
    unittest.main()
