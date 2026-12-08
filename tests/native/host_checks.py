"""Real mayapy contracts. These are separate from the mocked source suite."""

from __future__ import annotations

import threading
import time
import unittest

from maya import cmds
from maya.api import OpenMaya

try:
    from PySide6 import QtCore
except ImportError:
    from PySide2 import QtCore

from auroraview.core.signals import Signal

from auroraview_maya import MayaDispatcherBackend


class Receiver(QtCore.QObject):
    requested = QtCore.Signal(object)

    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.requested.connect(self.receive, QtCore.Qt.QueuedConnection)

    @QtCore.Slot(object)
    def receive(self, value):
        self.callback(value)


class MayaHostChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
        cls.owner = threading.get_ident()
        cls.dispatcher = MayaDispatcherBackend()

    def test_sync_returns_real_host_data_on_owner(self):
        result = self.dispatcher.run_sync(
            lambda prefix, *, suffix: (
                prefix + cmds.about(version=True) + suffix,
                threading.get_ident(),
            ),
            "Maya ",
            suffix=" host",
        )
        self.assertEqual(result, ("Maya " + cmds.about(version=True) + " host", self.owner))
        self.assertTrue(self.dispatcher.is_available())
        self.assertTrue(self.dispatcher.is_main_thread())

    def test_sync_preserves_callback_exception(self):
        def fail():
            raise ValueError("host callback failed")

        with self.assertRaisesRegex(ValueError, "host callback failed"):
            self.dispatcher.run_sync(fail)

    def test_queued_qt_signal_from_worker_reaches_owner_and_core_signal(self):
        signal = Signal("maya.host.result")
        seen = []
        connection = signal.connect(lambda value: seen.append((value, threading.get_ident())))
        receiver = Receiver(lambda value: self.dispatcher.run_sync(signal.emit, value))
        worker = threading.Thread(target=lambda: receiver.requested.emit({"answer": 42}))
        worker.start()
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(seen, [])
        deadline = time.monotonic() + 5
        while not seen and time.monotonic() < deadline:
            self.app.processEvents()
        self.assertEqual(seen, [({"answer": 42}, self.owner)])
        signal.disconnect(connection)
        receiver.requested.emit({"answer": 43})
        self.app.processEvents()
        self.assertEqual(len(seen), 1)

    def test_core_signal_once_and_disconnect_in_real_host(self):
        signal = Signal("maya.host.once")
        persistent = []
        once = []
        connection = signal.connect(persistent.append)
        signal.connect_once(once.append)
        signal.emit(1)
        signal.emit(2)
        signal.disconnect(connection)
        signal.emit(3)
        self.assertEqual(persistent, [1, 2])
        self.assertEqual(once, [1])

    def test_native_maya_event_connects_and_disposes_signal(self):
        name = "AuroraViewHostContractEvent"
        signal = Signal(name)
        seen = []
        connection = signal.connect(lambda payload: seen.append((payload, threading.get_ident())))
        OpenMaya.MUserEventMessage.registerUserEvent(name)
        callback = None
        try:
            callback = OpenMaya.MUserEventMessage.addUserEventCallback(
                name, lambda payload: signal.emit(payload)
            )
            OpenMaya.MUserEventMessage.postUserEvent(name, {"revision": 1})
            self.assertEqual(seen, [({"revision": 1}, self.owner)])
            OpenMaya.MMessage.removeCallback(callback)
            callback = None
            signal.disconnect(connection)
            OpenMaya.MUserEventMessage.postUserEvent(name, {"revision": 2})
            self.assertEqual(len(seen), 1)
        finally:
            if callback is not None:
                OpenMaya.MMessage.removeCallback(callback)
            OpenMaya.MUserEventMessage.deregisterUserEvent(name)
