# -*- coding: utf-8 -*-
"""Opt-in Maya adapter. Importing this package never registers a backend."""

from __future__ import annotations

from .dispatcher import MayaDispatcherBackend
from .docking import (
    DOCK_AREAS,
    MayaWorkspaceDock,
    close_all_docks,
    close_dock,
    dock_webview,
    get_dock,
    list_docks,
)
from .frontend import embed_frontend, show_frontend
from .host import MayaHostAdapter
from .hybrid import (
    MayaHybridPanel,
    QtObjectBridge,
    embed_in_maya_control,
    embed_in_widget,
)
from .qt_utils import (
    find_maya_widget,
    get_maya_main_window,
    get_maya_theme_tokens,
    get_qt_binding,
    wrap_maya_widget,
)
from .scene_events import MayaScriptJobManager, maya_undo_chunk

__all__ = [
    "DOCK_AREAS",
    "MayaDispatcherBackend",
    "MayaHostAdapter",
    "MayaHybridPanel",
    "MayaScriptJobManager",
    "MayaWorkspaceDock",
    "QtObjectBridge",
    "close_all_docks",
    "close_dock",
    "dock_webview",
    "embed_frontend",
    "show_frontend",
    "embed_in_maya_control",
    "embed_in_widget",
    "find_maya_widget",
    "get_dock",
    "get_maya_main_window",
    "get_maya_theme_tokens",
    "get_qt_binding",
    "list_docks",
    "maya_undo_chunk",
    "register",
    "wrap_maya_widget",
]


def register() -> None:
    """Select this implementation in AuroraView's existing registries.

    The bundled implementation remains available through legacy imports.
    Initialize builtins before replacing their Maya entries; otherwise the
    first discovery call would restore the bundled backend over this one.
    Repeated calls are safe. Other DCC registrations remain intact.
    """
    from auroraview.adapter import AdapterPriority, get_host_registry
    from auroraview.utils.thread_dispatcher import registry
    from auroraview.utils.thread_dispatcher.backends.maya import (
        MayaDispatcherBackend as BundledMaya,
    )

    registry.list_dispatcher_backends()
    for spec in (
        BundledMaya,
        "auroraview.utils.thread_dispatcher.backends.maya:MayaDispatcherBackend",
        "auroraview_maya.dispatcher:MayaDispatcherBackend",
    ):
        while registry.unregister_dispatcher_backend(spec):
            pass
    registry.register_dispatcher_backend(
        MayaDispatcherBackend, priority=registry.DispatcherPriority.MAYA, name="Maya"
    )
    hosts = get_host_registry()
    hosts.register(MayaHostAdapter, priority=AdapterPriority.MAYA, name="maya")
