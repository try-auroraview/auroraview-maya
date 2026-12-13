"""Opt-in Maya integration with lazy optional UI capabilities."""

from __future__ import annotations

from importlib import import_module

from .bootstrap import register
from .dispatcher import MayaDispatcherBackend
from .host import MayaHostAdapter

__all__ = [
    "DOCK_AREAS",
    "MayaDispatcherBackend",
    "MayaHostAdapter",
    "MayaRuntime",
    "MayaHybridPanel",
    "MayaScriptJobManager",
    "MayaWorkspaceDock",
    "QtObjectBridge",
    "close_all_docks",
    "close_dock",
    "dock_webview",
    "create_frontend",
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

_EXPORTS = {
    "MayaRuntime": "runtime",
    "DOCK_AREAS": "docking",
    "MayaWorkspaceDock": "docking",
    "close_all_docks": "docking",
    "close_dock": "docking",
    "dock_webview": "docking",
    "get_dock": "docking",
    "list_docks": "docking",
    "create_frontend": "frontend",
    "embed_frontend": "frontend",
    "show_frontend": "frontend",
    "MayaHybridPanel": "hybrid",
    "QtObjectBridge": "hybrid",
    "embed_in_maya_control": "hybrid",
    "embed_in_widget": "hybrid",
    "find_maya_widget": "qt_utils",
    "get_maya_main_window": "qt_utils",
    "get_maya_theme_tokens": "qt_utils",
    "get_qt_binding": "qt_utils",
    "wrap_maya_widget": "qt_utils",
    "MayaScriptJobManager": "scene_events",
    "maya_undo_chunk": "scene_events",
}


def __getattr__(name):
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(name)
    value = getattr(import_module("." + module, __name__), name)
    globals()[name] = value
    return value
