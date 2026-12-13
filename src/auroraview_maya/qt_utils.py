"""Maya MQtUtil adaptation; general Qt behavior belongs to Core."""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable, Optional

from auroraview.integration.qt.appearance import (
    get_qt_binding,
)
from auroraview.integration.qt.appearance import (
    get_theme_tokens as _get_theme_tokens,
)
from auroraview.integration.qt.appearance import (
    wrap_widget as _wrap_widget,
)

from ._execution import create_runtime

__all__ = [
    "find_maya_widget",
    "get_maya_main_window",
    "get_maya_theme_tokens",
    "get_qt_binding",
    "wrap_maya_widget",
]


def _on_maya_thread(function: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(function)
    def invoke(*args: Any, **kwargs: Any) -> Any:
        return create_runtime().call(function, *args, **kwargs)

    return invoke


@_on_maya_thread
def wrap_maya_widget(ptr: int, base_type: Any = None) -> Any:
    return _wrap_widget(ptr, base_type=base_type)


@_on_maya_thread
def get_maya_theme_tokens(widget: Any = None) -> Any:
    return _get_theme_tokens(widget)


@_on_maya_thread
def get_maya_main_window(base_type: Any = None) -> Any:
    """Wrap Maya's main window as a QWidget or a requested Qt base such as QMainWindow."""
    from maya import OpenMayaUI as omui

    ptr = omui.MQtUtil.mainWindow()
    if not ptr:
        raise RuntimeError("Maya main window is not available (headless or uninitialized UI).")
    return wrap_maya_widget(int(ptr), base_type=base_type)


@_on_maya_thread
def find_maya_widget(control_name: str, base_type: Any = None) -> Optional[Any]:
    """Find an existing native Maya UI control or layout and return it as a ``QWidget``.

    Supports ``workspaceControl`` panels, Maya shelves, layouts, and named UI
    controls via ``MQtUtil.findControl`` and ``MQtUtil.findLayout``.
    """
    if not control_name:
        return None
    from maya import OpenMayaUI as omui

    ptr = omui.MQtUtil.findControl(control_name)
    if ptr is None:
        ptr = omui.MQtUtil.findLayout(control_name)
    if ptr is None:
        ptr = omui.MQtUtil.findWindow(control_name)
    if ptr is None:
        return None
    return wrap_maya_widget(int(ptr), base_type=base_type)
